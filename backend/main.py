from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import datetime
from typing import Any

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware

from config import AppConfig
from models import (
    AlphaScore,
    JobEstimatePreview,
    JobIntentCreate,
    JobIntentPatch,
    JobIntentRecord,
    Portfolio,
    PricePoint,
    ReservationRecord,
    SchedulerStatusResponse,
    ExecutionRunRecord,
    Signal,
    TradeRuleCreate,
    TradeRulePatch,
    TradeRuleRecord,
)
from providers import build_job_launcher, build_market_provider, build_trade_executor, utc_now
from scheduler import SchedulerService
from store import SchedulerStore


def create_app(config: AppConfig | None = None) -> FastAPI:
    app_config = config or AppConfig.from_env()
    store = SchedulerStore(app_config.scheduler_db_path)

    def epoch_provider() -> datetime:
        raw_epoch = store.get_metadata("demo_epoch")
        return datetime.fromisoformat(raw_epoch) if raw_epoch else utc_now()

    market_provider = build_market_provider(app_config, epoch_provider)
    trade_executor = build_trade_executor(app_config)
    job_launcher = build_job_launcher(app_config)
    service = SchedulerService(
        config=app_config,
        store=store,
        market_provider=market_provider,
        trade_executor=trade_executor,
        job_launcher=job_launcher,
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        await service.initialize()
        await service.start()
        yield
        await service.stop()

    app = FastAPI(title="Compute Alpha API", version="0.2.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.state.scheduler_service = service

    def get_service(request: Request) -> SchedulerService:
        return request.app.state.scheduler_service

    @app.get("/scheduler/jobs", response_model=list[JobIntentRecord])
    async def list_jobs(request: Request) -> list[JobIntentRecord]:
        return await get_service(request).list_jobs()

    @app.post("/scheduler/jobs", response_model=JobIntentRecord)
    async def create_job(request: Request, payload: JobIntentCreate) -> JobIntentRecord:
        try:
            return await get_service(request).create_job(payload)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.patch("/scheduler/jobs/{job_id}", response_model=JobIntentRecord)
    async def update_job(request: Request, job_id: int, payload: JobIntentPatch) -> JobIntentRecord:
        try:
            return await get_service(request).update_job(job_id, payload)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/scheduler/estimate", response_model=JobEstimatePreview)
    async def preview_job_estimate(request: Request, payload: JobIntentCreate) -> JobEstimatePreview:
        try:
            return await get_service(request).preview_job(payload)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/scheduler/rules", response_model=list[TradeRuleRecord])
    async def list_rules(request: Request) -> list[TradeRuleRecord]:
        return await get_service(request).list_rules()

    @app.post("/scheduler/rules", response_model=TradeRuleRecord)
    async def create_rule(request: Request, payload: TradeRuleCreate) -> TradeRuleRecord:
        try:
            return await get_service(request).create_rule(payload)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.patch("/scheduler/rules/{rule_id}", response_model=TradeRuleRecord)
    async def update_rule(request: Request, rule_id: int, payload: TradeRulePatch) -> TradeRuleRecord:
        try:
            return await get_service(request).update_rule(rule_id, payload)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/scheduler/rules/{rule_id}/reset", response_model=TradeRuleRecord)
    async def reset_rule(request: Request, rule_id: int) -> TradeRuleRecord:
        try:
            return await get_service(request).reset_rule(rule_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/scheduler/reservations", response_model=list[ReservationRecord])
    async def list_reservations(request: Request) -> list[ReservationRecord]:
        return await get_service(request).list_reservations()

    @app.get("/scheduler/runs", response_model=list[ExecutionRunRecord])
    async def list_runs(request: Request) -> list[ExecutionRunRecord]:
        return await get_service(request).list_runs()

    @app.get("/scheduler/status", response_model=SchedulerStatusResponse)
    async def scheduler_status(request: Request) -> SchedulerStatusResponse:
        return await get_service(request).get_status()

    @app.post("/scheduler/tick", response_model=SchedulerStatusResponse)
    async def scheduler_tick(request: Request) -> SchedulerStatusResponse:
        return await get_service(request).tick()

    @app.post("/scheduler/demo/reset")
    async def reset_demo(request: Request) -> dict[str, Any]:
        try:
            response = await get_service(request).reset_demo_state()
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return response.model_dump()

    @app.get("/price-feed", response_model=list[PricePoint])
    async def get_price_feed(
        request: Request,
        sku: str | None = Query(default=None),
        region: str | None = Query(default=None),
        points: int = Query(default=30, ge=5, le=120),
    ) -> list[PricePoint]:
        return await get_service(request).get_price_feed(sku, region, points)

    @app.get("/portfolio", response_model=Portfolio)
    async def get_portfolio(request: Request) -> Portfolio:
        jobs = await get_service(request).list_jobs()
        compute_assets: dict[str, float] = {}
        budget_total = 0.0
        estimated_total = 0.0
        risk_pressure = 0.0
        for job in jobs:
            compute_assets[job.sku] = _round(compute_assets.get(job.sku, 0.0) + job.estimated_gpu_hours)
            budget_total += job.max_budget_usd
            if job.current_estimate is not None:
                estimated_total += job.current_estimate.estimated_total_cost_usd
            if job.status in {"ARMED", "RESERVED"}:
                risk_pressure += 0.18
        expected_return = 0.0 if budget_total == 0 else max((budget_total - estimated_total) / budget_total, -0.5)
        return Portfolio(
            compute_assets=compute_assets,
            expected_return=_round(expected_return),
            risk_score=min(_round(0.24 + risk_pressure), 0.95),
        )

    @app.get("/signals", response_model=list[Signal])
    async def get_signals(request: Request) -> list[Signal]:
        status = await get_service(request).get_status()
        if not status.market_snapshots:
            return []
        signals: list[Signal] = []
        for snapshot in status.market_snapshots:
            signals.append(
                Signal(
                    name=f"{snapshot.sku} {snapshot.region}",
                    category="supply" if snapshot.current_price_per_gpu_hour < 4 else "demand",
                    value=_round(snapshot.current_price_per_gpu_hour * 20),
                    direction="down" if snapshot.current_price_per_gpu_hour < 4 else "up",
                    description=(
                        f"{snapshot.active_rule_count} active rules watching "
                        f"{snapshot.sku} in {snapshot.region} at ${snapshot.current_price_per_gpu_hour:.2f}/hr"
                    ),
                )
            )
        return signals

    @app.get("/alpha", response_model=AlphaScore)
    async def get_alpha(request: Request) -> AlphaScore:
        rules = await get_service(request).list_rules()
        positive = sum(
            1
            for rule in rules
            if rule.status == "ACTIVE"
            and rule.current_estimate
            and rule.current_estimate.estimated_total_cost_usd <= rule.buy_target_total_cost
        )
        negative = sum(
            1
            for rule in rules
            if rule.status == "ACTIVE"
            and rule.current_estimate
            and rule.sell_target_total_cost
            and rule.current_estimate.estimated_total_cost_usd >= rule.sell_target_total_cost
        )
        score = _round((positive - negative) * 3.4)
        action = "buy" if score > 0 else "sell" if score < 0 else "hold"
        confidence = min(max(abs(score) / 10, 0.12), 0.92)
        return AlphaScore(score=score, action=action, confidence=_round(confidence))

    @app.get("/health")
    async def health(request: Request) -> dict[str, Any]:
        status = await get_service(request).get_status()
        return {
            "status": "ok",
            "data_mode": status.data_mode,
            "scheduler_running": status.running,
            "active_rules": status.active_rule_count,
        }

    return app


def _round(value: float) -> float:
    return round(value, 3)


app = create_app()
