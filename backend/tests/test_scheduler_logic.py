from __future__ import annotations

import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from config import AppConfig
from models import JobIntentCreate, ReservationStatus, RuleStatus, TradeRuleCreate
from providers import LaunchResult, MarketQuote, ProviderError, TradeExecutionResult
from scheduler import CostEstimator, SchedulerService
from store import SchedulerStore


def build_test_config(db_path: str) -> AppConfig:
    return AppConfig(
        data_mode="demo",
        scheduler_db_path=db_path,
        scheduler_poll_seconds=30,
        scheduler_autostart=False,
        stale_quote_seconds=90,
        fallback_window_minutes=20,
        power_rate_per_kwh=0.14,
        overhead_fraction=0.08,
        safety_buffer_fraction=0.12,
        flat_platform_fee_usd=42.0,
        schedule_retry_count=3,
        schedule_retry_base_seconds=0.001,
        demo_step_seconds=30,
        demo_schedule_to_running_seconds=10,
        demo_running_to_complete_seconds=20,
        price_api_base_url=None,
        price_api_key=None,
        trading_api_base_url=None,
        trading_api_token=None,
        training_api_base_url=None,
        training_api_token=None,
    )


class SequenceMarketProvider:
    def __init__(self, sequences: dict[tuple[str, str], list[float]], observed_at: datetime):
        self._sequences = sequences
        self._observed_at = observed_at
        self._indexes = {key: 0 for key in sequences}

    async def get_current_quote(self, sku: str, region: str, now: datetime | None = None) -> MarketQuote:
        key = (sku, region)
        sequence = self._sequences[key]
        index = min(self._indexes[key], len(sequence) - 1)
        self._indexes[key] += 1
        return MarketQuote(
            sku=sku,
            region=region,
            price_per_gpu_hour=sequence[index],
            observed_at=now or self._observed_at,
            raw={"sequence_index": index},
        )

    async def get_price_feed(
        self,
        sku: str,
        region: str,
        points: int,
        now: datetime | None = None,
    ) -> list[MarketQuote]:
        quote = await self.get_current_quote(sku, region, now)
        return [quote for _ in range(points)]


class StubTradeExecutor:
    def __init__(self):
        self.buy_count = 0
        self.sell_count = 0

    async def buy(
        self,
        job: dict[str, object],
        estimate_total_cost: float,
        unit_price_per_gpu_hour: float,
        reason: str,
    ) -> TradeExecutionResult:
        self.buy_count += 1
        return TradeExecutionResult(
            provider_trade_id=f"buy-{self.buy_count}",
            raw_response={"reason": reason, "estimate_total_cost": estimate_total_cost},
        )

    async def sell(
        self,
        reservation: dict[str, object],
        current_total_cost: float,
        reason: str,
    ) -> TradeExecutionResult:
        self.sell_count += 1
        return TradeExecutionResult(
            provider_trade_id=f"sell-{self.sell_count}",
            raw_response={"reason": reason, "current_total_cost": current_total_cost},
        )


class StubLauncher:
    def __init__(self, should_fail: bool = False):
        self.should_fail = should_fail
        self.launch_count = 0

    async def launch(self, job: dict[str, object], reservation: dict[str, object]) -> LaunchResult:
        self.launch_count += 1
        if self.should_fail:
            raise ProviderError("scheduler unavailable")
        return LaunchResult(
            provider_job_id=f"job-{self.launch_count}",
            raw_response={"reservation_id": reservation["id"]},
        )


class SchedulerLogicTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = str(Path(self.temp_dir.name) / "scheduler.db")
        self.now = datetime(2026, 3, 15, 18, 0, tzinfo=timezone.utc)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def make_service(
        self,
        sequences: dict[tuple[str, str], list[float]],
        launcher: StubLauncher | None = None,
    ) -> SchedulerService:
        config = build_test_config(self.db_path)
        store = SchedulerStore(config.scheduler_db_path)
        store.init_db()
        return SchedulerService(
            config=config,
            store=store,
            market_provider=SequenceMarketProvider(sequences, self.now),
            trade_executor=StubTradeExecutor(),
            job_launcher=launcher or StubLauncher(),
        )

    async def create_job_and_rule(
        self,
        service: SchedulerService,
        *,
        buy_target: float,
        fallback_cap: float,
        sell_target: float | None = None,
        deadline_minutes: int = 90,
    ) -> tuple[int, int]:
        job = await service.create_job(
            JobIntentCreate(
                name="Test job",
                workload_type="fine-tune",
                description="",
                sku="H100",
                region="us-east-1",
                estimated_gpu_hours=100,
                estimated_runtime_hours=10,
                estimated_power_kw=8,
                max_budget_usd=4000,
                deadline_at=self.now + timedelta(minutes=deadline_minutes),
                launch_payload={"cluster": "demo"},
            ),
            created_at=self.now,
        )
        rule = await service.create_rule(
            TradeRuleCreate(
                job_id=job.id,
                buy_target_total_cost=buy_target,
                fallback_buy_cap_total_cost=fallback_cap,
                sell_target_total_cost=sell_target,
                status=RuleStatus.ACTIVE,
            ),
            created_at=self.now,
        )
        return job.id, rule.id

    def test_cost_estimator_breakdown_and_staleness(self) -> None:
        config = build_test_config(self.db_path)
        estimator = CostEstimator(config)
        estimate = estimator.estimate(
            {
                "estimated_gpu_hours": 120,
                "estimated_runtime_hours": 8,
                "estimated_power_kw": 10,
            },
            4.0,
            self.now - timedelta(minutes=3),
            self.now,
        )
        self.assertGreater(estimate.compute_cost_usd, 0)
        self.assertGreater(estimate.power_cost_usd, 0)
        self.assertGreater(estimate.overhead_cost_usd, 0)
        self.assertTrue(estimate.stale)
        self.assertFalse(estimate.actionable)

    async def test_buy_only_fires_on_crossing_and_schedules_once(self) -> None:
        service = self.make_service({("H100", "us-east-1"): [5.0, 3.0, 2.8]})
        job_id, _ = await self.create_job_and_rule(service, buy_target=420.0, fallback_cap=520.0)

        await service.poll_once(now=self.now + timedelta(minutes=1))
        await service.poll_once(now=self.now + timedelta(minutes=1, seconds=5))

        runs = service.store.list_runs()
        buy_runs = [run for run in runs if run["action"] == "BUY"]
        self.assertEqual(len(buy_runs), 1)
        job = service.store.get_job(job_id)
        self.assertIsNotNone(job)
        self.assertEqual(job["status"], "SCHEDULED")

    async def test_demo_jobs_advance_from_scheduled_to_running_to_completed(self) -> None:
        service = self.make_service({("H100", "us-east-1"): [5.0, 3.0, 2.9, 2.9, 2.9]})
        job_id, _ = await self.create_job_and_rule(service, buy_target=420.0, fallback_cap=520.0)

        await service.poll_once(now=self.now + timedelta(minutes=1))
        scheduled_job = service.store.get_job(job_id)
        self.assertEqual(scheduled_job["status"], "SCHEDULED")

        await service.poll_once(now=self.now + timedelta(minutes=1, seconds=11))
        running_job = service.store.get_job(job_id)
        self.assertEqual(running_job["status"], "RUNNING")

        await service.poll_once(now=self.now + timedelta(minutes=1, seconds=32))
        completed_job = service.store.get_job(job_id)
        self.assertEqual(completed_job["status"], "COMPLETED")
        reservations = service.store.list_reservations()
        self.assertEqual(len(reservations), 1)
        self.assertEqual(reservations[0]["status"], ReservationStatus.COMPLETED.value)

    async def test_fallback_buy_triggers_inside_deadline_window(self) -> None:
        service = self.make_service({("H100", "us-east-1"): [5.2, 5.2, 4.88]})
        job_id, _ = await self.create_job_and_rule(
            service,
            buy_target=350.0,
            fallback_cap=650.0,
            deadline_minutes=10,
        )

        await service.poll_once(now=self.now + timedelta(minutes=2))

        job = service.store.get_job(job_id)
        self.assertIsNotNone(job)
        self.assertEqual(job["status"], "SCHEDULED")
        buy_runs = [run for run in service.store.list_runs() if run["action"] == "BUY"]
        self.assertEqual(buy_runs[0]["trigger_reason"], "FALLBACK_CAP")

    async def test_schedule_failure_leaves_reserved_inventory_and_sell_can_unwind(self) -> None:
        service = self.make_service(
            {("H100", "us-east-1"): [5.4, 5.4, 3.2, 5.8]},
            launcher=StubLauncher(should_fail=True),
        )
        job_id, rule_id = await self.create_job_and_rule(
            service,
            buy_target=460.0,
            fallback_cap=620.0,
            sell_target=620.0,
        )

        await service.poll_once(now=self.now + timedelta(minutes=1))
        job_after_buy = service.store.get_job(job_id)
        self.assertEqual(job_after_buy["status"], "RESERVED")
        reservation = service.store.get_active_reservation_for_job(job_id)
        self.assertIsNotNone(reservation)
        self.assertEqual(reservation["status"], ReservationStatus.RESERVED.value)
        self.assertEqual(service.store.get_rule(rule_id)["status"], "ACTIVE")

        await service.poll_once(now=self.now + timedelta(minutes=2))

        updated_job = service.store.get_job(job_id)
        updated_reservation = service.store.get_reservation(reservation["id"])
        self.assertEqual(updated_job["status"], "UNWOUND")
        self.assertEqual(updated_reservation["status"], "UNWOUND")
        sell_runs = [run for run in service.store.list_runs() if run["action"] == "SELL"]
        self.assertEqual(len(sell_runs), 1)

    async def test_demo_reset_seeds_rich_visible_state(self) -> None:
        service = self.make_service(
            {
                ("H100", "us-east-1"): [4.62],
                ("A100", "us-west-2"): [2.96],
                ("H100", "eu-central-1"): [4.88],
                ("L40S", "us-south-1"): [1.44],
            }
        )
        response = await service.reset_demo_state(now=self.now)

        self.assertGreaterEqual(response.jobs_seeded, 6)
        self.assertGreaterEqual(response.reservations_seeded, 4)
        self.assertGreaterEqual(response.runs_seeded, 8)

        jobs = service.store.list_jobs()
        rules = service.store.list_rules()
        reservations = service.store.list_reservations()
        runs = service.store.list_runs()

        self.assertTrue(any(job["status"] == "ARMED" for job in jobs))
        self.assertTrue(any(job["status"] == "SCHEDULED" for job in jobs))
        self.assertTrue(any(job["status"] == "UNWOUND" for job in jobs))
        self.assertTrue(any(rule["status"] == RuleStatus.ACTIVE.value for rule in rules))
        self.assertTrue(any(rule["status"] == RuleStatus.PAUSED.value for rule in rules))
        self.assertTrue(any(rule["status"] == RuleStatus.TRIGGERED.value for rule in rules))
        self.assertGreaterEqual(len(reservations), 4)
        self.assertGreaterEqual(len(runs), 8)
