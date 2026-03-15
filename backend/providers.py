from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Protocol
from uuid import uuid4

import httpx

from config import AppConfig
from demo_data import MARKET_SCENARIOS


class ProviderError(RuntimeError):
    pass


@dataclass(slots=True)
class MarketQuote:
    sku: str
    region: str
    price_per_gpu_hour: float
    observed_at: datetime
    raw: dict[str, Any]


@dataclass(slots=True)
class TradeExecutionResult:
    provider_trade_id: str
    raw_response: dict[str, Any]


@dataclass(slots=True)
class LaunchResult:
    provider_job_id: str
    raw_response: dict[str, Any]


class MarketProvider(Protocol):
    async def get_current_quote(self, sku: str, region: str, now: datetime | None = None) -> MarketQuote:
        ...

    async def get_price_feed(
        self,
        sku: str,
        region: str,
        points: int,
        now: datetime | None = None,
    ) -> list[MarketQuote]:
        ...


class TradeExecutor(Protocol):
    async def buy(
        self,
        job: dict[str, Any],
        estimate_total_cost: float,
        unit_price_per_gpu_hour: float,
        reason: str,
    ) -> TradeExecutionResult:
        ...

    async def sell(
        self,
        reservation: dict[str, Any],
        current_total_cost: float,
        reason: str,
    ) -> TradeExecutionResult:
        ...


class JobLauncher(Protocol):
    async def launch(self, job: dict[str, Any], reservation: dict[str, Any]) -> LaunchResult:
        ...


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class MockMarketProvider:
    def __init__(self, config: AppConfig, epoch_provider: Callable[[], datetime]):
        self._config = config
        self._epoch_provider = epoch_provider
        self._dynamic_scenarios: dict[tuple[str, str], dict[str, object]] = {}

    def _scenario(self, sku: str, region: str) -> dict[str, object]:
        scenario = MARKET_SCENARIOS.get((sku, region))
        if scenario is None:
            scenario = self._dynamic_scenarios.get((sku, region))
        if scenario is None:
            scenario = self._build_dynamic_scenario(sku, region)
            self._dynamic_scenarios[(sku, region)] = scenario
        return scenario

    def _build_dynamic_scenario(self, sku: str, region: str) -> dict[str, object]:
        sku_upper = sku.upper()
        if "H100" in sku_upper:
            anchor = 4.15
        elif "A100" in sku_upper:
            anchor = 2.85
        elif "L40" in sku_upper:
            anchor = 1.34
        else:
            anchor = 2.18

        region_bias = ((sum(ord(char) for char in region.lower()) % 9) - 4) * 0.06
        anchor = max(anchor + region_bias, 0.85)
        drift = [0.32, 0.22, 0.14, 0.05, -0.07, -0.16, -0.24, -0.31, -0.12, 0.04, 0.18, 0.27]
        prices = [round(max(anchor + delta, 0.65), 2) for delta in drift]
        return {
            "label": f"Synthetic demo lane for {sku}/{region}",
            "prices": prices,
        }

    def _step_index(self, now: datetime, epoch: datetime) -> int:
        delta_seconds = max((now - epoch).total_seconds(), 0)
        return int(delta_seconds // max(self._config.demo_step_seconds, 1))

    async def get_current_quote(self, sku: str, region: str, now: datetime | None = None) -> MarketQuote:
        reference_time = now or utc_now()
        epoch = self._epoch_provider()
        scenario = self._scenario(sku, region)
        prices = scenario["prices"]
        assert isinstance(prices, list)
        step_index = self._step_index(reference_time, epoch)
        price = float(prices[step_index % len(prices)])
        observed_at = epoch + timedelta(seconds=step_index * self._config.demo_step_seconds)
        return MarketQuote(
            sku=sku,
            region=region,
            price_per_gpu_hour=price,
            observed_at=observed_at,
            raw={
                "mode": "demo",
                "label": scenario["label"],
                "sequence_index": step_index,
            },
        )

    async def get_price_feed(
        self,
        sku: str,
        region: str,
        points: int,
        now: datetime | None = None,
    ) -> list[MarketQuote]:
        reference_time = now or utc_now()
        epoch = self._epoch_provider()
        scenario = self._scenario(sku, region)
        prices = scenario["prices"]
        assert isinstance(prices, list)
        current_step = self._step_index(reference_time, epoch)
        feed: list[MarketQuote] = []
        for offset in range(points):
            step_index = max(current_step - (points - offset - 1), 0)
            observed_at = epoch + timedelta(seconds=step_index * self._config.demo_step_seconds)
            feed.append(
                MarketQuote(
                    sku=sku,
                    region=region,
                    price_per_gpu_hour=float(prices[step_index % len(prices)]),
                    observed_at=observed_at,
                    raw={"mode": "demo", "sequence_index": step_index},
                )
            )
        return feed


class MockTradeExecutor:
    async def buy(
        self,
        job: dict[str, Any],
        estimate_total_cost: float,
        unit_price_per_gpu_hour: float,
        reason: str,
    ) -> TradeExecutionResult:
        return TradeExecutionResult(
            provider_trade_id=f"trade-{uuid4().hex[:10]}",
            raw_response={
                "ok": True,
                "action": "buy",
                "reason": reason,
                "job_name": job["name"],
                "estimate_total_cost": round(estimate_total_cost, 2),
                "unit_price_per_gpu_hour": round(unit_price_per_gpu_hour, 4),
            },
        )

    async def sell(
        self,
        reservation: dict[str, Any],
        current_total_cost: float,
        reason: str,
    ) -> TradeExecutionResult:
        return TradeExecutionResult(
            provider_trade_id=f"sell-{uuid4().hex[:10]}",
            raw_response={
                "ok": True,
                "action": "sell",
                "reason": reason,
                "reservation_id": reservation["id"],
                "current_total_cost": round(current_total_cost, 2),
            },
        )


class MockJobLauncher:
    async def launch(self, job: dict[str, Any], reservation: dict[str, Any]) -> LaunchResult:
        if job["launch_payload"].get("simulate_schedule_failure"):
            raise ProviderError("Mock scheduler rejected the workload for this scenario.")
        return LaunchResult(
            provider_job_id=f"job-{uuid4().hex[:10]}",
            raw_response={
                "ok": True,
                "cluster": job["launch_payload"].get("cluster"),
                "reservation_id": reservation["id"],
                "project": job["launch_payload"].get("project"),
            },
        )


class LiveMarketProvider:
    def __init__(self, config: AppConfig):
        self._config = config

    async def get_current_quote(self, sku: str, region: str, now: datetime | None = None) -> MarketQuote:
        if not self._config.price_api_base_url:
            raise ProviderError("PRICE_API_BASE_URL is required in live mode.")
        headers = {}
        if self._config.price_api_key:
            headers["Authorization"] = f"Bearer {self._config.price_api_key}"
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(
                f"{self._config.price_api_base_url.rstrip('/')}/prices/current",
                params={"sku": sku, "region": region},
                headers=headers,
            )
            response.raise_for_status()
            payload = response.json()
        observed_at = payload.get("observed_at")
        return MarketQuote(
            sku=sku,
            region=region,
            price_per_gpu_hour=float(payload["price_per_gpu_hour"]),
            observed_at=datetime.fromisoformat(observed_at) if observed_at else (now or utc_now()),
            raw=payload,
        )

    async def get_price_feed(
        self,
        sku: str,
        region: str,
        points: int,
        now: datetime | None = None,
    ) -> list[MarketQuote]:
        current = await self.get_current_quote(sku, region, now=now)
        return [current for _ in range(points)]


class LiveTradeExecutor:
    def __init__(self, config: AppConfig):
        self._config = config

    async def buy(
        self,
        job: dict[str, Any],
        estimate_total_cost: float,
        unit_price_per_gpu_hour: float,
        reason: str,
    ) -> TradeExecutionResult:
        if not self._config.trading_api_base_url:
            raise ProviderError("COMPUTE_TRADING_API_BASE_URL is required in live mode.")
        headers = {"Content-Type": "application/json"}
        if self._config.trading_api_token:
            headers["Authorization"] = f"Bearer {self._config.trading_api_token}"
        payload = {
            "sku": job["sku"],
            "region": job["region"],
            "gpu_hours": job["estimated_gpu_hours"],
            "unit_price_per_gpu_hour": unit_price_per_gpu_hour,
            "expected_total_cost": estimate_total_cost,
            "reason": reason,
            "job_name": job["name"],
        }
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(
                f"{self._config.trading_api_base_url.rstrip('/')}/trades/buy",
                json=payload,
                headers=headers,
            )
            response.raise_for_status()
            result = response.json()
        return TradeExecutionResult(
            provider_trade_id=str(result.get("trade_id") or result.get("id") or uuid4().hex[:10]),
            raw_response=result,
        )

    async def sell(
        self,
        reservation: dict[str, Any],
        current_total_cost: float,
        reason: str,
    ) -> TradeExecutionResult:
        if not self._config.trading_api_base_url:
            raise ProviderError("COMPUTE_TRADING_API_BASE_URL is required in live mode.")
        headers = {"Content-Type": "application/json"}
        if self._config.trading_api_token:
            headers["Authorization"] = f"Bearer {self._config.trading_api_token}"
        payload = {
            "reservation_id": reservation["id"],
            "current_total_cost": current_total_cost,
            "reason": reason,
        }
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(
                f"{self._config.trading_api_base_url.rstrip('/')}/trades/sell",
                json=payload,
                headers=headers,
            )
            response.raise_for_status()
            result = response.json()
        return TradeExecutionResult(
            provider_trade_id=str(result.get("trade_id") or result.get("id") or uuid4().hex[:10]),
            raw_response=result,
        )


class LiveJobLauncher:
    def __init__(self, config: AppConfig):
        self._config = config

    async def launch(self, job: dict[str, Any], reservation: dict[str, Any]) -> LaunchResult:
        if not self._config.training_api_base_url:
            raise ProviderError("TRAINING_API_BASE_URL is required in live mode.")
        headers = {"Content-Type": "application/json"}
        if self._config.training_api_token:
            headers["Authorization"] = f"Bearer {self._config.training_api_token}"
        payload = {
            "job_name": job["name"],
            "reservation_id": reservation["id"],
            "launch_payload": job["launch_payload"],
        }
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(
                f"{self._config.training_api_base_url.rstrip('/')}/jobs",
                json=payload,
                headers=headers,
            )
            response.raise_for_status()
            result = response.json()
        return LaunchResult(
            provider_job_id=str(result.get("job_id") or result.get("id") or uuid4().hex[:10]),
            raw_response=result,
        )


def build_market_provider(config: AppConfig, epoch_provider: Callable[[], datetime]) -> MarketProvider:
    if config.data_mode == "live":
        return LiveMarketProvider(config)
    return MockMarketProvider(config, epoch_provider)


def build_trade_executor(config: AppConfig) -> TradeExecutor:
    if config.data_mode == "live":
        return LiveTradeExecutor(config)
    return MockTradeExecutor()


def build_job_launcher(config: AppConfig) -> JobLauncher:
    if config.data_mode == "live":
        return LiveJobLauncher(config)
    return MockJobLauncher()
