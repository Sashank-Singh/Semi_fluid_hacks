from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class JobStatus(str, Enum):
    DRAFT = "DRAFT"
    ARMED = "ARMED"
    RESERVED = "RESERVED"
    SCHEDULED = "SCHEDULED"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    UNWOUND = "UNWOUND"
    EXPIRED = "EXPIRED"
    FAILED = "FAILED"


class RuleStatus(str, Enum):
    ACTIVE = "ACTIVE"
    PAUSED = "PAUSED"
    TRIGGERED = "TRIGGERED"
    ERROR = "ERROR"


class ReservationStatus(str, Enum):
    RESERVED = "RESERVED"
    SCHEDULED = "SCHEDULED"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    UNWOUND = "UNWOUND"


class RunAction(str, Enum):
    BUY = "BUY"
    SELL = "SELL"
    SCHEDULE = "SCHEDULE"


class RunStatus(str, Enum):
    PENDING = "PENDING"
    SUCCESS = "SUCCESS"
    FAILED = "FAILED"


class CostEstimate(BaseModel):
    market_price_per_gpu_hour: float
    compute_cost_usd: float
    power_cost_usd: float
    overhead_cost_usd: float
    safety_buffer_usd: float
    flat_platform_fee_usd: float
    estimated_total_cost_usd: float
    quote_observed_at: datetime
    quote_age_seconds: float
    stale: bool
    actionable: bool


class JobIntentBase(BaseModel):
    name: str = Field(min_length=3, max_length=80)
    workload_type: str = Field(min_length=2, max_length=40)
    description: str | None = Field(default=None, max_length=240)
    sku: str = Field(min_length=2, max_length=40)
    region: str = Field(min_length=2, max_length=40)
    estimated_gpu_hours: float = Field(gt=0)
    estimated_runtime_hours: float = Field(gt=0)
    estimated_power_kw: float = Field(ge=0)
    max_budget_usd: float = Field(gt=0)
    deadline_at: datetime
    launch_payload: dict[str, Any] = Field(default_factory=dict)


class InlineTradeRuleInput(BaseModel):
    buy_target_total_cost: float = Field(gt=0)
    fallback_buy_cap_total_cost: float = Field(gt=0)
    sell_target_total_cost: float | None = Field(default=None, gt=0)


class TradeRuleSuggestion(BaseModel):
    buy_target_total_cost: float
    fallback_buy_cap_total_cost: float
    sell_target_total_cost: float | None = None


class JobIntentCreate(JobIntentBase):
    trade_rule: InlineTradeRuleInput | None = None
    arm_now: bool = True


class JobIntentPatch(BaseModel):
    name: str | None = Field(default=None, min_length=3, max_length=80)
    workload_type: str | None = Field(default=None, min_length=2, max_length=40)
    description: str | None = Field(default=None, max_length=240)
    sku: str | None = Field(default=None, min_length=2, max_length=40)
    region: str | None = Field(default=None, min_length=2, max_length=40)
    estimated_gpu_hours: float | None = Field(default=None, gt=0)
    estimated_runtime_hours: float | None = Field(default=None, gt=0)
    estimated_power_kw: float | None = Field(default=None, ge=0)
    max_budget_usd: float | None = Field(default=None, gt=0)
    deadline_at: datetime | None = None
    status: JobStatus | None = None
    launch_payload: dict[str, Any] | None = None


class JobIntentRecord(JobIntentBase):
    id: int
    status: JobStatus
    created_at: datetime
    updated_at: datetime
    rule_id: int | None = None
    current_estimate: CostEstimate | None = None


class JobEstimatePreview(BaseModel):
    sku: str
    region: str
    market_label: str | None = None
    estimate: CostEstimate
    within_budget: bool
    budget_gap_usd: float
    suggested_trade_rule: TradeRuleSuggestion


class TradeRuleBase(BaseModel):
    job_id: int
    buy_target_total_cost: float = Field(gt=0)
    fallback_buy_cap_total_cost: float = Field(gt=0)
    sell_target_total_cost: float | None = Field(default=None, gt=0)
    status: RuleStatus = RuleStatus.ACTIVE


class TradeRuleCreate(TradeRuleBase):
    pass


class TradeRulePatch(BaseModel):
    buy_target_total_cost: float | None = Field(default=None, gt=0)
    fallback_buy_cap_total_cost: float | None = Field(default=None, gt=0)
    sell_target_total_cost: float | None = Field(default=None, gt=0)
    status: RuleStatus | None = None


class TradeRuleRecord(BaseModel):
    id: int
    job_id: int
    buy_target_total_cost: float
    fallback_buy_cap_total_cost: float
    sell_target_total_cost: float | None = None
    status: RuleStatus
    last_estimated_total_cost: float | None = None
    last_market_price: float | None = None
    last_seen_at: datetime | None = None
    last_event: str | None = None
    error_message: str | None = None
    fired_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
    current_estimate: CostEstimate | None = None
    job_name: str | None = None
    job_status: JobStatus | None = None
    sku: str | None = None
    region: str | None = None


class ReservationRecord(BaseModel):
    id: int
    job_id: int
    rule_id: int
    sku: str
    region: str
    reserved_gpu_hours: float
    unit_price_per_gpu_hour: float
    total_cost_usd: float
    status: ReservationStatus
    reason: str
    provider_trade_id: str | None = None
    provider_response: dict[str, Any] | None = None
    created_at: datetime
    updated_at: datetime


class ExecutionRunRecord(BaseModel):
    id: int
    job_id: int
    rule_id: int
    reservation_id: int | None = None
    action: RunAction
    trigger_reason: str
    status: RunStatus
    idempotency_key: str
    provider_id: str | None = None
    provider_response: dict[str, Any] | None = None
    error_message: str | None = None
    created_at: datetime
    updated_at: datetime


class MarketSnapshot(BaseModel):
    sku: str
    region: str
    current_price_per_gpu_hour: float
    observed_at: datetime
    quote_age_seconds: float
    stale: bool
    active_rule_count: int
    armed_job_count: int


class SchedulerStatusResponse(BaseModel):
    running: bool
    data_mode: str
    poll_seconds: int
    last_poll_at: datetime | None = None
    next_poll_at: datetime | None = None
    last_poll_error: str | None = None
    active_rule_count: int
    reserved_count: int
    pending_run_count: int
    failed_run_count: int
    market_snapshots: list[MarketSnapshot]


class DemoResetResponse(BaseModel):
    ok: bool
    jobs_seeded: int
    rules_seeded: int
    reservations_seeded: int = 0
    runs_seeded: int = 0
    epoch: datetime


class PricePoint(BaseModel):
    timestamp: float
    price: float


class Portfolio(BaseModel):
    compute_assets: dict[str, float]
    expected_return: float
    risk_score: float


class Signal(BaseModel):
    name: str
    category: str
    value: float
    direction: str
    description: str


class AlphaScore(BaseModel):
    score: float
    action: str
    confidence: float
