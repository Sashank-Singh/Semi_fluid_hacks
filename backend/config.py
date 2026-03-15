from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _env_bool(name: str, default: bool) -> bool:
    raw_value = os.getenv(name)
    if raw_value is None:
        return default
    return raw_value.strip().lower() not in {"0", "false", "no", "off"}


@dataclass(slots=True)
class AppConfig:
    data_mode: str
    scheduler_db_path: str
    scheduler_poll_seconds: int
    scheduler_autostart: bool
    stale_quote_seconds: int
    fallback_window_minutes: int
    power_rate_per_kwh: float
    overhead_fraction: float
    safety_buffer_fraction: float
    flat_platform_fee_usd: float
    schedule_retry_count: int
    schedule_retry_base_seconds: float
    demo_step_seconds: int
    demo_schedule_to_running_seconds: int
    demo_running_to_complete_seconds: int
    price_api_base_url: str | None
    price_api_key: str | None
    trading_api_base_url: str | None
    trading_api_token: str | None
    training_api_base_url: str | None
    training_api_token: str | None

    @classmethod
    def from_env(cls) -> "AppConfig":
        backend_dir = Path(__file__).resolve().parent
        data_mode = os.getenv("DATA_MODE", "demo")
        default_poll_seconds = "5" if data_mode == "demo" else "30"
        default_demo_step_seconds = "10" if data_mode == "demo" else "30"
        return cls(
            data_mode=data_mode,
            scheduler_db_path=os.getenv(
                "SCHEDULER_DB_PATH",
                str(backend_dir / "scheduler.db"),
            ),
            scheduler_poll_seconds=int(os.getenv("SCHEDULER_POLL_SECONDS", default_poll_seconds)),
            scheduler_autostart=_env_bool("SCHEDULER_AUTOSTART", True),
            stale_quote_seconds=int(os.getenv("STALE_QUOTE_SECONDS", "90")),
            fallback_window_minutes=int(os.getenv("FALLBACK_WINDOW_MINUTES", "20")),
            power_rate_per_kwh=float(os.getenv("POWER_RATE_PER_KWH", "0.14")),
            overhead_fraction=float(os.getenv("OVERHEAD_FRACTION", "0.08")),
            safety_buffer_fraction=float(os.getenv("SAFETY_BUFFER_FRACTION", "0.12")),
            flat_platform_fee_usd=float(os.getenv("FLAT_PLATFORM_FEE_USD", "42")),
            schedule_retry_count=int(os.getenv("SCHEDULE_RETRY_COUNT", "3")),
            schedule_retry_base_seconds=float(os.getenv("SCHEDULE_RETRY_BASE_SECONDS", "0.25")),
            demo_step_seconds=int(os.getenv("DEMO_STEP_SECONDS", default_demo_step_seconds)),
            demo_schedule_to_running_seconds=int(os.getenv("DEMO_SCHEDULE_TO_RUNNING_SECONDS", "12")),
            demo_running_to_complete_seconds=int(os.getenv("DEMO_RUNNING_TO_COMPLETE_SECONDS", "28")),
            price_api_base_url=os.getenv("PRICE_API_BASE_URL"),
            price_api_key=os.getenv("PRICE_API_KEY"),
            trading_api_base_url=os.getenv("COMPUTE_TRADING_API_BASE_URL"),
            trading_api_token=os.getenv("COMPUTE_TRADING_API_TOKEN"),
            training_api_base_url=os.getenv("TRAINING_API_BASE_URL"),
            training_api_token=os.getenv("TRAINING_API_TOKEN"),
        )
