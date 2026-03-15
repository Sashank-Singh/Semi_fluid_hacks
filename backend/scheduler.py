from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
from typing import Any

from config import AppConfig
from demo_data import MARKET_SCENARIOS, build_demo_seed
from models import (
    CostEstimate,
    DemoResetResponse,
    ExecutionRunRecord,
    JobEstimatePreview,
    JobIntentCreate,
    JobIntentPatch,
    JobIntentRecord,
    JobStatus,
    MarketSnapshot,
    PricePoint,
    ReservationRecord,
    ReservationStatus,
    RuleStatus,
    RunAction,
    RunStatus,
    SchedulerStatusResponse,
    TradeRuleSuggestion,
    TradeRuleCreate,
    TradeRulePatch,
    TradeRuleRecord,
)
from providers import (
    JobLauncher,
    MarketProvider,
    ProviderError,
    TradeExecutor,
    utc_now,
)
from store import SchedulerStore


def _round2(value: float) -> float:
    return round(value, 2)


def crossed_below(previous: float | None, current: float, target: float) -> bool:
    return previous is not None and previous > target >= current


def crossed_above(previous: float | None, current: float, target: float) -> bool:
    return previous is not None and previous < target <= current


def suggest_trade_rule_targets(current_estimate: float, budget: float) -> TradeRuleSuggestion:
    buy = max(1.0, round(current_estimate * 0.96))
    fallback = max(buy, round(min(budget, current_estimate * 1.04)))
    sell = max(fallback, round(current_estimate * 1.09))
    return TradeRuleSuggestion(
        buy_target_total_cost=_round2(buy),
        fallback_buy_cap_total_cost=_round2(fallback),
        sell_target_total_cost=_round2(sell),
    )


class CostEstimator:
    def __init__(self, config: AppConfig):
        self._config = config

    def estimate(self, job: dict[str, Any], market_price_per_gpu_hour: float, observed_at: datetime, now: datetime) -> CostEstimate:
        compute_cost = market_price_per_gpu_hour * float(job["estimated_gpu_hours"])
        power_cost = (
            float(job["estimated_power_kw"])
            * float(job["estimated_runtime_hours"])
            * self._config.power_rate_per_kwh
        )
        subtotal = compute_cost + power_cost + self._config.flat_platform_fee_usd
        overhead_cost = subtotal * self._config.overhead_fraction
        safety_buffer = subtotal * self._config.safety_buffer_fraction
        total_cost = subtotal + overhead_cost + safety_buffer
        quote_age_seconds = max((now - observed_at).total_seconds(), 0.0)
        stale = quote_age_seconds > self._config.stale_quote_seconds
        return CostEstimate(
            market_price_per_gpu_hour=_round2(market_price_per_gpu_hour),
            compute_cost_usd=_round2(compute_cost),
            power_cost_usd=_round2(power_cost),
            overhead_cost_usd=_round2(overhead_cost),
            safety_buffer_usd=_round2(safety_buffer),
            flat_platform_fee_usd=_round2(self._config.flat_platform_fee_usd),
            estimated_total_cost_usd=_round2(total_cost),
            quote_observed_at=observed_at,
            quote_age_seconds=_round2(quote_age_seconds),
            stale=stale,
            actionable=not stale,
        )


class SchedulerService:
    def __init__(
        self,
        config: AppConfig,
        store: SchedulerStore,
        market_provider: MarketProvider,
        trade_executor: TradeExecutor,
        job_launcher: JobLauncher,
    ):
        self.config = config
        self.store = store
        self.market_provider = market_provider
        self.trade_executor = trade_executor
        self.job_launcher = job_launcher
        self.estimator = CostEstimator(config)
        self._lock = asyncio.Lock()
        self._task: asyncio.Task[None] | None = None
        self._last_poll_at: datetime | None = None
        self._last_poll_error: str | None = None

    async def initialize(self) -> None:
        self.store.init_db()
        if self.store.get_metadata("demo_epoch") is None:
            self.store.set_metadata("demo_epoch", utc_now().isoformat())
        if self.config.data_mode == "demo" and not self.store.list_jobs():
            await self.reset_demo_state()

    async def start(self) -> None:
        if self.config.scheduler_autostart and self._task is None:
            self._task = asyncio.create_task(self._run_loop(), name="compute-trading-scheduler")

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    async def _run_loop(self) -> None:
        while True:
            try:
                await self.poll_once()
            except Exception:
                pass
            await asyncio.sleep(self.config.scheduler_poll_seconds)

    def is_running(self) -> bool:
        return self._task is not None and not self._task.done()

    def demo_epoch(self) -> datetime:
        raw_value = self.store.get_metadata("demo_epoch")
        if raw_value is None:
            epoch = utc_now()
            self.store.set_metadata("demo_epoch", epoch.isoformat())
            return epoch
        return datetime.fromisoformat(raw_value)

    async def reset_demo_state(self, now: datetime | None = None) -> DemoResetResponse:
        if self.config.data_mode != "demo":
            raise ValueError("Demo reset is only available in demo mode.")
        async with self._lock:
            reference_time = now or utc_now()
            self.store.clear_scheduler_state()
            self.store.set_metadata("demo_epoch", reference_time.isoformat())
            jobs_seeded = 0
            rules_seeded = 0
            reservations_seeded = 0
            runs_seeded = 0
            for scenario_index, scenario in enumerate(build_demo_seed(reference_time), start=1):
                job_payload = scenario["job"]
                rule_payload = scenario["rule"]
                state = scenario.get("state", {})
                assert isinstance(job_payload, dict)
                assert isinstance(rule_payload, dict)
                assert isinstance(state, dict)

                job = await self.create_job(
                    JobIntentCreate.model_validate(job_payload),
                    created_at=reference_time,
                )
                jobs_seeded += 1
                rule = await self.create_rule(
                    TradeRuleCreate.model_validate({**rule_payload, "job_id": job.id}),
                    created_at=reference_time,
                )
                rules_seeded += 1
                reservation_count, run_count = self._seed_demo_state(
                    job_id=job.id,
                    rule_id=rule.id,
                    state=state,
                    scenario_index=scenario_index,
                    reference_time=reference_time,
                )
                reservations_seeded += reservation_count
                runs_seeded += run_count
            self._last_poll_at = None
            self._last_poll_error = None
            return DemoResetResponse(
                ok=True,
                jobs_seeded=jobs_seeded,
                rules_seeded=rules_seeded,
                reservations_seeded=reservations_seeded,
                runs_seeded=runs_seeded,
                epoch=reference_time,
            )

    async def create_job(self, payload: JobIntentCreate, created_at: datetime | None = None) -> JobIntentRecord:
        timestamp = created_at or utc_now()
        job_payload = payload.model_dump(exclude={"trade_rule", "arm_now"})
        row = self.store.create_job(
            {
                **job_payload,
                "status": JobStatus.DRAFT.value,
                "created_at": timestamp,
                "updated_at": timestamp,
            }
        )
        if payload.trade_rule is not None:
            try:
                await self.create_rule(
                    TradeRuleCreate(
                        job_id=row["id"],
                        buy_target_total_cost=payload.trade_rule.buy_target_total_cost,
                        fallback_buy_cap_total_cost=payload.trade_rule.fallback_buy_cap_total_cost,
                        sell_target_total_cost=payload.trade_rule.sell_target_total_cost,
                        status=RuleStatus.ACTIVE if payload.arm_now else RuleStatus.PAUSED,
                    ),
                    created_at=timestamp,
                )
            except Exception:
                self.store.delete_job(row["id"])
                raise
            row = self.store.get_job(row["id"])
            if row is None:
                raise ValueError("Job creation did not persist.")
        return await self._build_job_record(row, quotes=None, rules_by_job=None, now=timestamp)

    async def update_job(self, job_id: int, payload: JobIntentPatch) -> JobIntentRecord:
        job = self.store.get_job(job_id)
        if job is None:
            raise ValueError("Job not found.")
        changes = payload.model_dump(exclude_unset=True)
        now = utc_now()
        if not changes:
            return await self._build_job_record(job, now=now)
        if "status" in changes:
            changes["status"] = changes["status"].value
        changes["updated_at"] = now
        updated = self.store.update_job(job_id, changes)
        assert updated is not None
        reservation = self.store.get_active_reservation_for_job(job_id)
        if "status" in changes and reservation is not None:
            reservation_status = None
            if changes["status"] == JobStatus.RUNNING.value:
                reservation_status = ReservationStatus.RUNNING.value
            elif changes["status"] == JobStatus.COMPLETED.value:
                reservation_status = ReservationStatus.COMPLETED.value
            elif changes["status"] == JobStatus.SCHEDULED.value:
                reservation_status = ReservationStatus.SCHEDULED.value
            if reservation_status:
                self.store.update_reservation(
                    reservation["id"],
                    {"status": reservation_status, "updated_at": now},
                )
        rule = self.store.get_rule_for_job(job_id)
        if rule is not None and updated["status"] in {JobStatus.DRAFT.value, JobStatus.ARMED.value}:
            await self._rearm_rule(rule["id"], now=now)
        return await self._build_job_record(updated, now=now)

    async def list_jobs(self) -> list[JobIntentRecord]:
        jobs = self.store.list_jobs()
        if not jobs:
            return []
        now = utc_now()
        quotes = await self._get_quotes_for_jobs(jobs, now)
        rules_by_job = {rule["job_id"]: rule for rule in self.store.list_rules()}
        return [
            await self._build_job_record(job, quotes=quotes, rules_by_job=rules_by_job, now=now)
            for job in jobs
        ]

    async def create_rule(self, payload: TradeRuleCreate, created_at: datetime | None = None) -> TradeRuleRecord:
        self._validate_rule_thresholds(
            payload.buy_target_total_cost,
            payload.fallback_buy_cap_total_cost,
            payload.sell_target_total_cost,
        )
        job = self.store.get_job(payload.job_id)
        if job is None:
            raise ValueError("Job not found.")
        existing_rule = self.store.get_rule_for_job(payload.job_id)
        if existing_rule is not None:
            raise ValueError("Each job can only have one trade rule in v1.")
        now = created_at or utc_now()
        estimate = await self._estimate_for_job(job, now=now)
        row = self.store.create_rule(
            {
                **payload.model_dump(),
                "status": payload.status.value,
                "last_estimated_total_cost": estimate.estimated_total_cost_usd,
                "last_market_price": estimate.market_price_per_gpu_hour,
                "last_seen_at": estimate.quote_observed_at,
                "last_event": "Rule armed",
                "error_message": None,
                "fired_at": None,
                "created_at": now,
                "updated_at": now,
            }
        )
        next_status = JobStatus.ARMED.value if payload.status == RuleStatus.ACTIVE else JobStatus.DRAFT.value
        self.store.update_job(job["id"], {"status": next_status, "updated_at": now})
        return await self._build_rule_record(row, job=job, estimate=estimate, now=now)

    async def update_rule(self, rule_id: int, payload: TradeRulePatch) -> TradeRuleRecord:
        rule = self.store.get_rule(rule_id)
        if rule is None:
            raise ValueError("Rule not found.")
        job = self.store.get_job(rule["job_id"])
        assert job is not None
        changes = payload.model_dump(exclude_unset=True)
        if not changes:
            return await self._build_rule_record(rule, job=job, now=utc_now())
        if "fallback_buy_cap_total_cost" in changes:
            buy_target = changes.get("buy_target_total_cost", rule["buy_target_total_cost"])
            self._validate_rule_thresholds(
                buy_target,
                changes["fallback_buy_cap_total_cost"],
                changes.get("sell_target_total_cost", rule.get("sell_target_total_cost")),
            )
        if "buy_target_total_cost" in changes:
            fallback_cap = changes.get("fallback_buy_cap_total_cost", rule["fallback_buy_cap_total_cost"])
            self._validate_rule_thresholds(
                changes["buy_target_total_cost"],
                fallback_cap,
                changes.get("sell_target_total_cost", rule.get("sell_target_total_cost")),
            )
        elif "sell_target_total_cost" in changes:
            self._validate_rule_thresholds(
                rule["buy_target_total_cost"],
                rule["fallback_buy_cap_total_cost"],
                changes["sell_target_total_cost"],
            )
        now = utc_now()
        if "status" in changes:
            changes["status"] = changes["status"].value
        changes["updated_at"] = now
        updated = self.store.update_rule(rule_id, changes)
        assert updated is not None
        if updated["status"] == RuleStatus.ACTIVE.value:
            await self._rearm_rule(rule_id, now=now)
        elif updated["status"] == RuleStatus.PAUSED.value and job["status"] == JobStatus.ARMED.value:
            self.store.update_job(job["id"], {"status": JobStatus.DRAFT.value, "updated_at": now})
        return await self._build_rule_record(self.store.get_rule(rule_id), job=self.store.get_job(job["id"]), now=now)

    async def reset_rule(self, rule_id: int) -> TradeRuleRecord:
        active_rule = self.store.get_rule(rule_id)
        if active_rule is None:
            raise ValueError("Rule not found.")
        reservation = self.store.get_active_reservation_for_job(active_rule["job_id"])
        if reservation is not None and reservation["status"] in {
            ReservationStatus.RESERVED.value,
            ReservationStatus.SCHEDULED.value,
            ReservationStatus.RUNNING.value,
        }:
            raise ValueError("Cannot reset a rule while compute inventory is still reserved.")
        await self._rearm_rule(rule_id, now=utc_now(), clear_terminal_state=True)
        updated = self.store.get_rule(rule_id)
        job = self.store.get_job(active_rule["job_id"])
        assert updated is not None
        assert job is not None
        return await self._build_rule_record(updated, job=job, now=utc_now())

    async def list_rules(self) -> list[TradeRuleRecord]:
        rules = self.store.list_rules()
        if not rules:
            return []
        jobs = {job["id"]: job for job in self.store.list_jobs()}
        quotes = await self._get_quotes_for_jobs(jobs.values(), utc_now()) if jobs else {}
        records: list[TradeRuleRecord] = []
        for rule in rules:
            job = jobs.get(rule["job_id"])
            if job is None:
                continue
            quote = quotes.get((job["sku"], job["region"]))
            estimate = self.estimator.estimate(job, quote.price_per_gpu_hour, quote.observed_at, utc_now()) if quote else None
            records.append(await self._build_rule_record(rule, job=job, estimate=estimate, now=utc_now()))
        return records

    async def list_reservations(self) -> list[ReservationRecord]:
        reservations = self.store.list_reservations()
        return [ReservationRecord.model_validate(row) for row in reservations]

    async def list_runs(self) -> list[ExecutionRunRecord]:
        runs = self.store.list_runs()
        return [ExecutionRunRecord.model_validate(row) for row in runs]

    async def get_status(self) -> SchedulerStatusResponse:
        jobs = self.store.list_jobs()
        rules = self.store.list_rules()
        now = utc_now()
        quotes = await self._get_quotes_for_jobs(jobs, now) if jobs else {}
        active_rule_counts: dict[tuple[str, str], int] = {}
        armed_job_counts: dict[tuple[str, str], int] = {}
        jobs_by_id = {job["id"]: job for job in jobs}
        for rule in rules:
            job = jobs_by_id.get(rule["job_id"])
            if job is None:
                continue
            key = (job["sku"], job["region"])
            if rule["status"] == RuleStatus.ACTIVE.value:
                active_rule_counts[key] = active_rule_counts.get(key, 0) + 1
            if job["status"] in {JobStatus.ARMED.value, JobStatus.RESERVED.value}:
                armed_job_counts[key] = armed_job_counts.get(key, 0) + 1
        snapshots: list[MarketSnapshot] = []
        for (sku, region), quote in quotes.items():
            quote_age_seconds = _round2(max((now - quote.observed_at).total_seconds(), 0.0))
            snapshots.append(
                MarketSnapshot(
                    sku=sku,
                    region=region,
                    current_price_per_gpu_hour=_round2(quote.price_per_gpu_hour),
                    observed_at=quote.observed_at,
                    quote_age_seconds=quote_age_seconds,
                    stale=quote_age_seconds > self.config.stale_quote_seconds,
                    active_rule_count=active_rule_counts.get((sku, region), 0),
                    armed_job_count=armed_job_counts.get((sku, region), 0),
                )
            )
        next_poll_at = None
        if self.is_running():
            base_time = self._last_poll_at or now
            next_poll_at = base_time + timedelta(seconds=self.config.scheduler_poll_seconds)
        return SchedulerStatusResponse(
            running=self.is_running(),
            data_mode=self.config.data_mode,
            poll_seconds=self.config.scheduler_poll_seconds,
            last_poll_at=self._last_poll_at,
            next_poll_at=next_poll_at,
            last_poll_error=self._last_poll_error,
            active_rule_count=sum(1 for rule in rules if rule["status"] == RuleStatus.ACTIVE.value),
            reserved_count=sum(
                1
                for reservation in self.store.list_reservations()
                if reservation["status"] in {ReservationStatus.RESERVED.value, ReservationStatus.SCHEDULED.value}
            ),
            pending_run_count=self.store.count_by_status("runs", RunStatus.PENDING.value),
            failed_run_count=self.store.count_by_status("runs", RunStatus.FAILED.value),
            market_snapshots=sorted(snapshots, key=lambda snapshot: (snapshot.sku, snapshot.region)),
        )

    async def preview_job(self, payload: JobIntentCreate) -> JobEstimatePreview:
        now = utc_now()
        estimate = await self._estimate_for_job(payload.model_dump(exclude={"trade_rule", "arm_now"}), now=now)
        market_config = MARKET_SCENARIOS.get((payload.sku, payload.region), {})
        market_label = market_config.get("label") if isinstance(market_config, dict) else None
        return JobEstimatePreview(
            sku=payload.sku,
            region=payload.region,
            market_label=str(market_label) if market_label else None,
            estimate=estimate,
            within_budget=estimate.estimated_total_cost_usd <= payload.max_budget_usd,
            budget_gap_usd=_round2(payload.max_budget_usd - estimate.estimated_total_cost_usd),
            suggested_trade_rule=suggest_trade_rule_targets(
                estimate.estimated_total_cost_usd,
                payload.max_budget_usd,
            ),
        )

    async def get_price_feed(self, sku: str | None, region: str | None, points: int = 30) -> list[PricePoint]:
        target_sku, target_region = sku, region
        if not target_sku or not target_region:
            default_market = await self.default_market()
            target_sku, target_region = default_market
        quotes = await self.market_provider.get_price_feed(target_sku, target_region, points, now=utc_now())
        return [
            PricePoint(timestamp=quote.observed_at.timestamp(), price=_round2(quote.price_per_gpu_hour))
            for quote in quotes
        ]

    async def default_market(self) -> tuple[str, str]:
        jobs = self.store.list_jobs()
        if jobs:
            first_job = jobs[0]
            return first_job["sku"], first_job["region"]
        return next(iter(MARKET_SCENARIOS.keys()))

    async def tick(self) -> SchedulerStatusResponse:
        await self.poll_once()
        return await self.get_status()

    async def poll_once(self, now: datetime | None = None) -> None:
        async with self._lock:
            tick_now = now or utc_now()
            try:
                self._advance_active_jobs(tick_now)
                rules = self.store.list_rules()
                jobs = {job["id"]: job for job in self.store.list_jobs()}
                quotes = await self._get_quotes_for_jobs(jobs.values(), tick_now)
                for rule in rules:
                    await self._process_rule(rule, jobs, quotes, tick_now)
                self._last_poll_error = None
            except Exception as exc:
                self._last_poll_error = str(exc)
                raise
            finally:
                self._last_poll_at = tick_now

    async def _process_rule(
        self,
        rule: dict[str, Any],
        jobs: dict[int, dict[str, Any]],
        quotes: dict[tuple[str, str], Any],
        now: datetime,
    ) -> None:
        job = jobs.get(rule["job_id"])
        if job is None:
            return
        quote = quotes.get((job["sku"], job["region"]))
        if quote is None:
            return
        estimate = self.estimator.estimate(job, quote.price_per_gpu_hour, quote.observed_at, now)
        previous_estimate = rule.get("last_estimated_total_cost")
        self.store.update_rule(
            rule["id"],
            {
                "last_estimated_total_cost": estimate.estimated_total_cost_usd,
                "last_market_price": estimate.market_price_per_gpu_hour,
                "last_seen_at": estimate.quote_observed_at,
                "updated_at": now,
            },
        )
        if rule["status"] != RuleStatus.ACTIVE.value or not estimate.actionable:
            return
        reservation = self.store.get_active_reservation_for_job(job["id"])
        if reservation is not None and reservation["status"] == ReservationStatus.RESERVED.value:
            sell_target = rule.get("sell_target_total_cost")
            if sell_target and crossed_above(previous_estimate, estimate.estimated_total_cost_usd, sell_target):
                await self._execute_sell(rule, job, reservation, estimate, now)
            return
        if job["status"] != JobStatus.ARMED.value:
            return
        if estimate.estimated_total_cost_usd > job["max_budget_usd"]:
            return
        if crossed_below(previous_estimate, estimate.estimated_total_cost_usd, rule["buy_target_total_cost"]):
            await self._execute_buy(rule, job, estimate, quote.price_per_gpu_hour, "BUY_TARGET", now)
            return
        deadline: datetime = job["deadline_at"]
        fallback_window_start = deadline - timedelta(minutes=self.config.fallback_window_minutes)
        if now >= fallback_window_start and estimate.estimated_total_cost_usd <= rule["fallback_buy_cap_total_cost"]:
            await self._execute_buy(rule, job, estimate, quote.price_per_gpu_hour, "FALLBACK_CAP", now)
            return
        if now >= deadline:
            self.store.update_job(job["id"], {"status": JobStatus.EXPIRED.value, "updated_at": now})
            self.store.update_rule(
                rule["id"],
                {
                    "status": RuleStatus.ERROR.value,
                    "error_message": "Deadline expired before the buy cap was reachable.",
                    "last_event": "Expired before execution",
                    "updated_at": now,
                },
            )

    async def _execute_buy(
        self,
        rule: dict[str, Any],
        job: dict[str, Any],
        estimate: CostEstimate,
        unit_price_per_gpu_hour: float,
        reason: str,
        now: datetime,
    ) -> None:
        idempotency_key = f"buy:{rule['id']}:{reason}"
        buy_run = self.store.create_run(
            {
                "job_id": job["id"],
                "rule_id": rule["id"],
                "reservation_id": None,
                "action": RunAction.BUY.value,
                "trigger_reason": reason,
                "status": RunStatus.PENDING.value,
                "idempotency_key": idempotency_key,
                "provider_id": None,
                "provider_response": None,
                "error_message": None,
                "created_at": now,
                "updated_at": now,
            }
        )
        if buy_run["status"] == RunStatus.SUCCESS.value:
            return
        try:
            trade_result = await self.trade_executor.buy(
                job,
                estimate.estimated_total_cost_usd,
                unit_price_per_gpu_hour,
                reason,
            )
            self.store.update_run(
                buy_run["id"],
                {
                    "status": RunStatus.SUCCESS.value,
                    "provider_id": trade_result.provider_trade_id,
                    "provider_response": trade_result.raw_response,
                    "updated_at": now,
                },
            )
            reservation = self.store.create_reservation(
                {
                    "job_id": job["id"],
                    "rule_id": rule["id"],
                    "sku": job["sku"],
                    "region": job["region"],
                    "reserved_gpu_hours": job["estimated_gpu_hours"],
                    "unit_price_per_gpu_hour": unit_price_per_gpu_hour,
                    "total_cost_usd": estimate.estimated_total_cost_usd,
                    "status": ReservationStatus.RESERVED.value,
                    "reason": reason,
                    "provider_trade_id": trade_result.provider_trade_id,
                    "provider_response": trade_result.raw_response,
                    "created_at": now,
                    "updated_at": now,
                }
            )
            self.store.update_job(job["id"], {"status": JobStatus.RESERVED.value, "updated_at": now})
            self.store.update_rule(
                rule["id"],
                {
                    "last_event": f"Reserved compute via {reason}",
                    "error_message": None,
                    "updated_at": now,
                },
            )
            await self._schedule_reserved_job(rule, job, reservation, now)
        except ProviderError as exc:
            self.store.update_run(
                buy_run["id"],
                {
                    "status": RunStatus.FAILED.value,
                    "error_message": str(exc),
                    "updated_at": now,
                },
            )
            self.store.update_job(job["id"], {"status": JobStatus.FAILED.value, "updated_at": now})
            self.store.update_rule(
                rule["id"],
                {
                    "status": RuleStatus.ERROR.value,
                    "error_message": str(exc),
                    "last_event": "Buy failed",
                    "updated_at": now,
                },
            )

    async def _schedule_reserved_job(
        self,
        rule: dict[str, Any],
        job: dict[str, Any],
        reservation: dict[str, Any],
        now: datetime,
    ) -> None:
        schedule_run = self.store.create_run(
            {
                "job_id": job["id"],
                "rule_id": rule["id"],
                "reservation_id": reservation["id"],
                "action": RunAction.SCHEDULE.value,
                "trigger_reason": "AUTO_LAUNCH",
                "status": RunStatus.PENDING.value,
                "idempotency_key": f"schedule:{reservation['id']}",
                "provider_id": None,
                "provider_response": None,
                "error_message": None,
                "created_at": now,
                "updated_at": now,
            }
        )
        if schedule_run["status"] == RunStatus.SUCCESS.value:
            return
        last_error = "Scheduling failed."
        for attempt in range(1, self.config.schedule_retry_count + 1):
            try:
                launch_result = await self.job_launcher.launch(job, reservation)
                self.store.update_run(
                    schedule_run["id"],
                    {
                        "status": RunStatus.SUCCESS.value,
                        "provider_id": launch_result.provider_job_id,
                        "provider_response": {
                            **launch_result.raw_response,
                            "attempts": attempt,
                        },
                        "error_message": None,
                        "updated_at": now,
                    },
                )
                self.store.update_reservation(
                    reservation["id"],
                    {"status": ReservationStatus.SCHEDULED.value, "updated_at": now},
                )
                self.store.update_job(
                    job["id"],
                    {"status": JobStatus.SCHEDULED.value, "updated_at": now},
                )
                self.store.update_rule(
                    rule["id"],
                    {
                        "status": RuleStatus.TRIGGERED.value,
                        "last_event": "Job scheduled after reservation",
                        "error_message": None,
                        "fired_at": now,
                        "updated_at": now,
                    },
                )
                return
            except ProviderError as exc:
                last_error = str(exc)
                if attempt < self.config.schedule_retry_count:
                    delay_seconds = self.config.schedule_retry_base_seconds * (2 ** (attempt - 1))
                    await asyncio.sleep(delay_seconds)
        self.store.update_run(
            schedule_run["id"],
            {
                "status": RunStatus.FAILED.value,
                "error_message": last_error,
                "updated_at": now,
            },
        )
        self.store.update_rule(
            rule["id"],
            {
                "status": RuleStatus.ACTIVE.value,
                "last_event": "Launch failed; holding reservation for manual recovery or sell trigger",
                "error_message": last_error,
                "updated_at": now,
            },
        )

    async def _execute_sell(
        self,
        rule: dict[str, Any],
        job: dict[str, Any],
        reservation: dict[str, Any],
        estimate: CostEstimate,
        now: datetime,
    ) -> None:
        sell_run = self.store.create_run(
            {
                "job_id": job["id"],
                "rule_id": rule["id"],
                "reservation_id": reservation["id"],
                "action": RunAction.SELL.value,
                "trigger_reason": "SELL_TARGET",
                "status": RunStatus.PENDING.value,
                "idempotency_key": f"sell:{reservation['id']}",
                "provider_id": None,
                "provider_response": None,
                "error_message": None,
                "created_at": now,
                "updated_at": now,
            }
        )
        if sell_run["status"] == RunStatus.SUCCESS.value:
            return
        try:
            sell_result = await self.trade_executor.sell(
                reservation,
                estimate.estimated_total_cost_usd,
                "SELL_TARGET",
            )
            self.store.update_run(
                sell_run["id"],
                {
                    "status": RunStatus.SUCCESS.value,
                    "provider_id": sell_result.provider_trade_id,
                    "provider_response": sell_result.raw_response,
                    "updated_at": now,
                },
            )
            self.store.update_reservation(
                reservation["id"],
                {
                    "status": ReservationStatus.UNWOUND.value,
                    "provider_response": {
                        **(reservation.get("provider_response") or {}),
                        "sell_result": sell_result.raw_response,
                    },
                    "updated_at": now,
                },
            )
            self.store.update_job(job["id"], {"status": JobStatus.UNWOUND.value, "updated_at": now})
            self.store.update_rule(
                rule["id"],
                {
                    "status": RuleStatus.TRIGGERED.value,
                    "last_event": "Sold unused reservation into strength",
                    "error_message": None,
                    "fired_at": now,
                    "updated_at": now,
                },
            )
        except ProviderError as exc:
            self.store.update_run(
                sell_run["id"],
                {
                    "status": RunStatus.FAILED.value,
                    "error_message": str(exc),
                    "updated_at": now,
                },
            )
            self.store.update_rule(
                rule["id"],
                {
                    "status": RuleStatus.ERROR.value,
                    "last_event": "Sell failed",
                    "error_message": str(exc),
                    "updated_at": now,
                },
            )

    async def _rearm_rule(self, rule_id: int, now: datetime, clear_terminal_state: bool = False) -> None:
        rule = self.store.get_rule(rule_id)
        if rule is None:
            raise ValueError("Rule not found.")
        job = self.store.get_job(rule["job_id"])
        if job is None:
            raise ValueError("Job not found.")
        estimate = await self._estimate_for_job(job, now=now)
        updates = {
            "status": RuleStatus.ACTIVE.value,
            "last_estimated_total_cost": estimate.estimated_total_cost_usd,
            "last_market_price": estimate.market_price_per_gpu_hour,
            "last_seen_at": estimate.quote_observed_at,
            "last_event": "Rule armed",
            "updated_at": now,
        }
        if clear_terminal_state:
            updates["error_message"] = None
            updates["fired_at"] = None
        self.store.update_rule(rule_id, updates)
        if job["status"] in {
            JobStatus.DRAFT.value,
            JobStatus.ARMED.value,
            JobStatus.FAILED.value,
            JobStatus.EXPIRED.value,
            JobStatus.UNWOUND.value,
        }:
            self.store.update_job(job["id"], {"status": JobStatus.ARMED.value, "updated_at": now})

    async def _estimate_for_job(self, job: dict[str, Any], now: datetime | None = None) -> CostEstimate:
        reference_time = now or utc_now()
        quote = await self.market_provider.get_current_quote(job["sku"], job["region"], now=reference_time)
        return self.estimator.estimate(job, quote.price_per_gpu_hour, quote.observed_at, reference_time)

    async def _get_quotes_for_jobs(
        self,
        jobs: list[dict[str, Any]] | Any,
        now: datetime,
    ) -> dict[tuple[str, str], Any]:
        unique_markets = sorted({(job["sku"], job["region"]) for job in jobs})
        if not unique_markets:
            return {}
        quote_list = await asyncio.gather(
            *[self.market_provider.get_current_quote(sku, region, now=now) for sku, region in unique_markets]
        )
        return {(quote.sku, quote.region): quote for quote in quote_list}

    async def _build_job_record(
        self,
        row: dict[str, Any],
        quotes: dict[tuple[str, str], Any] | None = None,
        rules_by_job: dict[int, dict[str, Any]] | None = None,
        now: datetime | None = None,
    ) -> JobIntentRecord:
        reference_time = now or utc_now()
        rule = rules_by_job.get(row["id"]) if rules_by_job else self.store.get_rule_for_job(row["id"])
        if quotes is None:
            quotes = await self._get_quotes_for_jobs([row], reference_time)
        quote = quotes.get((row["sku"], row["region"]))
        estimate = None
        if quote is not None:
            estimate = self.estimator.estimate(row, quote.price_per_gpu_hour, quote.observed_at, reference_time)
        payload = {
            **row,
            "rule_id": None if rule is None else rule["id"],
            "current_estimate": None if estimate is None else estimate.model_dump(),
        }
        return JobIntentRecord.model_validate(payload)

    async def _build_rule_record(
        self,
        row: dict[str, Any] | None,
        job: dict[str, Any] | None = None,
        estimate: CostEstimate | None = None,
        now: datetime | None = None,
    ) -> TradeRuleRecord:
        if row is None:
            raise ValueError("Rule not found.")
        if job is None:
            job = self.store.get_job(row["job_id"])
        if job is None:
            raise ValueError("Job not found.")
        reference_time = now or utc_now()
        if estimate is None:
            estimate = await self._estimate_for_job(job, now=reference_time)
        payload = {
            **row,
            "job_name": job["name"],
            "job_status": job["status"],
            "sku": job["sku"],
            "region": job["region"],
            "current_estimate": estimate.model_dump(),
        }
        return TradeRuleRecord.model_validate(payload)

    def _seed_demo_state(
        self,
        *,
        job_id: int,
        rule_id: int,
        state: dict[str, Any],
        scenario_index: int,
        reference_time: datetime,
    ) -> tuple[int, int]:
        job = self.store.get_job(job_id)
        rule = self.store.get_rule(rule_id)
        if job is None or rule is None:
            raise ValueError("Unable to seed demo state for a missing job or rule.")

        reservation_count = 0
        run_count = 0
        reservation_id: int | None = None

        reservation_seed = state.get("reservation")
        if isinstance(reservation_seed, dict):
            created_at = self._minutes_ago(reference_time, int(reservation_seed.get("minutes_ago", 20)))
            reservation = self.store.create_reservation(
                {
                    "job_id": job_id,
                    "rule_id": rule_id,
                    "sku": job["sku"],
                    "region": job["region"],
                    "reserved_gpu_hours": job["estimated_gpu_hours"],
                    "unit_price_per_gpu_hour": reservation_seed["unit_price_per_gpu_hour"],
                    "total_cost_usd": reservation_seed["total_cost_usd"],
                    "status": reservation_seed["status"],
                    "reason": reservation_seed["reason"],
                    "provider_trade_id": reservation_seed.get("provider_trade_id"),
                    "provider_response": reservation_seed.get("provider_response"),
                    "created_at": created_at,
                    "updated_at": created_at,
                }
            )
            reservation_id = reservation["id"]
            reservation_count += 1

        runs_seed = state.get("runs", [])
        if isinstance(runs_seed, list):
            for run_index, run_seed in enumerate(runs_seed, start=1):
                if not isinstance(run_seed, dict):
                    continue
                created_at = self._minutes_ago(reference_time, int(run_seed.get("minutes_ago", 15)))
                action = str(run_seed["action"])
                run = self.store.create_run(
                    {
                        "job_id": job_id,
                        "rule_id": rule_id,
                        "reservation_id": reservation_id if action != RunAction.BUY.value else None,
                        "action": action,
                        "trigger_reason": run_seed["trigger_reason"],
                        "status": run_seed["status"],
                        "idempotency_key": f"seed:{scenario_index}:{action.lower()}:{run_index}",
                        "provider_id": run_seed.get("provider_id"),
                        "provider_response": run_seed.get("provider_response"),
                        "error_message": run_seed.get("error_message"),
                        "created_at": created_at,
                        "updated_at": created_at,
                    }
                )
                if action == RunAction.SCHEDULE.value and run["status"] == RunStatus.FAILED.value and reservation_id is not None:
                    self.store.update_run(
                        run["id"],
                        {"reservation_id": reservation_id, "updated_at": created_at},
                    )
                run_count += 1

        fired_at = None
        fired_minutes_ago = state.get("fired_minutes_ago")
        if isinstance(fired_minutes_ago, int):
            fired_at = self._minutes_ago(reference_time, fired_minutes_ago)

        job_updates = {
            "status": state.get("job_status", job["status"]),
            "updated_at": reference_time,
        }
        self.store.update_job(job_id, job_updates)

        rule_updates = {
            "status": state.get("rule_status", rule["status"]),
            "last_event": state.get("last_event", rule.get("last_event")),
            "error_message": state.get("error_message"),
            "fired_at": fired_at,
            "updated_at": reference_time,
        }
        self.store.update_rule(rule_id, rule_updates)

        return reservation_count, run_count

    def _advance_active_jobs(self, now: datetime) -> None:
        if self.config.data_mode != "demo":
            return
        for job in self.store.list_jobs():
            reservation = self.store.get_active_reservation_for_job(job["id"])
            if job["status"] == JobStatus.SCHEDULED.value:
                if self._elapsed_seconds(job["updated_at"], now) < self.config.demo_schedule_to_running_seconds:
                    continue
                self.store.update_job(job["id"], {"status": JobStatus.RUNNING.value, "updated_at": now})
                if reservation is not None:
                    self.store.update_reservation(
                        reservation["id"],
                        {"status": ReservationStatus.RUNNING.value, "updated_at": now},
                    )
                rule = self.store.get_rule_for_job(job["id"])
                if rule is not None:
                    self.store.update_rule(
                        rule["id"],
                        {
                            "last_event": "Training job is now running",
                            "updated_at": now,
                        },
                    )
            elif job["status"] == JobStatus.RUNNING.value:
                if self._elapsed_seconds(job["updated_at"], now) < self.config.demo_running_to_complete_seconds:
                    continue
                self.store.update_job(job["id"], {"status": JobStatus.COMPLETED.value, "updated_at": now})
                if reservation is not None:
                    self.store.update_reservation(
                        reservation["id"],
                        {"status": ReservationStatus.COMPLETED.value, "updated_at": now},
                    )
                rule = self.store.get_rule_for_job(job["id"])
                if rule is not None:
                    self.store.update_rule(
                        rule["id"],
                        {
                            "last_event": "Training job completed",
                            "updated_at": now,
                        },
                    )

    def _elapsed_seconds(self, earlier: datetime, later: datetime) -> float:
        return max((later - earlier).total_seconds(), 0.0)

    def _validate_rule_thresholds(
        self,
        buy_target: float,
        fallback_cap: float,
        sell_target: float | None,
    ) -> None:
        if fallback_cap < buy_target:
            raise ValueError("Deadline cap must be greater than or equal to Buy at.")
        if sell_target is not None and sell_target < buy_target:
            raise ValueError("Sell if unused must be above Buy at.")

    def _minutes_ago(self, reference_time: datetime, minutes: int) -> datetime:
        return reference_time - timedelta(minutes=minutes)
