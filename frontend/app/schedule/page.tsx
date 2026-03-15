"use client";

import Link from "next/link";
import { startTransition, useCallback, useEffect, useMemo, useState } from "react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "http://localhost:8000";

type JobStatus =
  | "DRAFT"
  | "ARMED"
  | "RESERVED"
  | "SCHEDULED"
  | "RUNNING"
  | "COMPLETED"
  | "UNWOUND"
  | "EXPIRED"
  | "FAILED";

type RuleStatus = "ACTIVE" | "PAUSED" | "TRIGGERED" | "ERROR";

interface CostEstimate {
  market_price_per_gpu_hour: number;
  compute_cost_usd: number;
  power_cost_usd: number;
  overhead_cost_usd: number;
  safety_buffer_usd: number;
  flat_platform_fee_usd: number;
  estimated_total_cost_usd: number;
  quote_observed_at: string;
  quote_age_seconds: number;
  stale: boolean;
  actionable: boolean;
}

interface JobIntentRecord {
  id: number;
  name: string;
  workload_type: string;
  description: string | null;
  sku: string;
  region: string;
  estimated_gpu_hours: number;
  estimated_runtime_hours: number;
  estimated_power_kw: number;
  max_budget_usd: number;
  deadline_at: string;
  launch_payload: Record<string, unknown>;
  created_at: string;
  updated_at: string;
  status: JobStatus;
  rule_id: number | null;
  current_estimate: CostEstimate | null;
}

interface JobEstimatePreview {
  sku: string;
  region: string;
  market_label: string | null;
  estimate: CostEstimate;
  within_budget: boolean;
  budget_gap_usd: number;
  suggested_trade_rule: {
    buy_target_total_cost: number;
    fallback_buy_cap_total_cost: number;
    sell_target_total_cost: number | null;
  };
}

interface TradeRuleRecord {
  id: number;
  job_id: number;
  buy_target_total_cost: number;
  fallback_buy_cap_total_cost: number;
  sell_target_total_cost: number | null;
  status: RuleStatus;
  last_estimated_total_cost: number | null;
  last_market_price: number | null;
  last_seen_at: string | null;
  last_event: string | null;
  error_message: string | null;
  fired_at: string | null;
  created_at: string;
  updated_at: string;
  current_estimate: CostEstimate | null;
  job_name: string | null;
  job_status: JobStatus | null;
  sku: string | null;
  region: string | null;
}

interface ReservationRecord {
  id: number;
  job_id: number;
  rule_id: number;
  sku: string;
  region: string;
  reserved_gpu_hours: number;
  unit_price_per_gpu_hour: number;
  total_cost_usd: number;
  status: string;
  reason: string;
  provider_trade_id: string | null;
  provider_response: Record<string, unknown> | null;
  created_at: string;
  updated_at: string;
}

interface ExecutionRunRecord {
  id: number;
  job_id: number;
  rule_id: number;
  reservation_id: number | null;
  action: "BUY" | "SELL" | "SCHEDULE";
  trigger_reason: string;
  status: "PENDING" | "SUCCESS" | "FAILED";
  idempotency_key: string;
  provider_id: string | null;
  provider_response: Record<string, unknown> | null;
  error_message: string | null;
  created_at: string;
  updated_at: string;
}

interface MarketSnapshot {
  sku: string;
  region: string;
  current_price_per_gpu_hour: number;
  observed_at: string;
  quote_age_seconds: number;
  stale: boolean;
  active_rule_count: number;
  armed_job_count: number;
}

interface SchedulerStatusResponse {
  running: boolean;
  data_mode: string;
  poll_seconds: number;
  last_poll_at: string | null;
  next_poll_at: string | null;
  last_poll_error: string | null;
  active_rule_count: number;
  reserved_count: number;
  pending_run_count: number;
  failed_run_count: number;
  market_snapshots: MarketSnapshot[];
}

interface PricePoint {
  timestamp: number;
  price: number;
}

interface JobFormState {
  name: string;
  workloadType: string;
  description: string;
  sku: string;
  region: string;
  estimatedGpuHours: string;
  estimatedRuntimeHours: string;
  estimatedPowerKw: string;
  maxBudgetUsd: string;
  deadlineAt: string;
  launchPayloadText: string;
  buyTargetTotalCost: string;
  fallbackBuyCapTotalCost: string;
  sellTargetTotalCost: string;
  armNow: boolean;
}

const defaultJobForm: JobFormState = {
  name: "",
  workloadType: "fine-tune",
  description: "",
  sku: "H100",
  region: "us-east-1",
  estimatedGpuHours: "240",
  estimatedRuntimeHours: "8",
  estimatedPowerKw: "12",
  maxBudgetUsd: "1800",
  deadlineAt: toInputDate(new Date(Date.now() + 90 * 60_000).toISOString()),
  launchPayloadText: JSON.stringify(
    {
      cluster: "fluid-east-01",
      entrypoint: "train_job.py",
      project: "alpha-demo",
    },
    null,
    2,
  ),
  buyTargetTotalCost: "",
  fallbackBuyCapTotalCost: "",
  sellTargetTotalCost: "",
  armNow: true,
};

async function fetchJSON<T>(path: string): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`);
  if (!response.ok) {
    const detail = await readError(response);
    throw new Error(detail);
  }
  return response.json();
}

async function sendJSON<T>(path: string, method: "POST" | "PATCH", body?: unknown): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    method,
    headers: {
      "Content-Type": "application/json",
    },
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!response.ok) {
    const detail = await readError(response);
    throw new Error(detail);
  }
  return response.json();
}

async function readError(response: Response): Promise<string> {
  try {
    const payload = await response.json();
    return typeof payload.detail === "string" ? payload.detail : `Request failed with ${response.status}`;
  } catch {
    return `Request failed with ${response.status}`;
  }
}

function formatCurrency(value: number | null | undefined): string {
  if (value == null) return "--";
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    maximumFractionDigits: 0,
  }).format(value);
}

function formatCompactCurrency(value: number | null | undefined): string {
  if (value == null) return "--";
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    maximumFractionDigits: 2,
  }).format(value);
}

function formatTimestamp(value: number): string {
  const date = new Date(value * 1000);
  return `${date.getHours()}:${String(date.getMinutes()).padStart(2, "0")}`;
}

function formatDate(value: string | null): string {
  if (!value) return "--";
  return new Intl.DateTimeFormat("en-US", {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  }).format(new Date(value));
}

function toInputDate(isoValue: string): string {
  const date = new Date(isoValue);
  const local = new Date(date.getTime() - date.getTimezoneOffset() * 60_000);
  return local.toISOString().slice(0, 16);
}

function parseInputDate(value: string): string {
  return new Date(value).toISOString();
}

function parsePositiveNumber(value: string): number {
  return Number.parseFloat(value);
}

function parseOptionalPositiveNumber(value: string): number | null {
  const trimmed = value.trim();
  if (!trimmed) return null;
  return Number.parseFloat(trimmed);
}

function isFormNumberReady(value: string): boolean {
  return Number.isFinite(Number.parseFloat(value)) && Number.parseFloat(value) >= 0;
}

function buildJobBasePayload(form: JobFormState) {
  return {
    name: form.name.trim(),
    workload_type: form.workloadType.trim(),
    description: form.description.trim() || null,
    sku: form.sku.trim(),
    region: form.region.trim(),
    estimated_gpu_hours: parsePositiveNumber(form.estimatedGpuHours),
    estimated_runtime_hours: parsePositiveNumber(form.estimatedRuntimeHours),
    estimated_power_kw: parsePositiveNumber(form.estimatedPowerKw),
    max_budget_usd: parsePositiveNumber(form.maxBudgetUsd),
    deadline_at: parseInputDate(form.deadlineAt),
    launch_payload: JSON.parse(form.launchPayloadText),
  };
}

function buildInlineTradeRule(form: JobFormState) {
  const buy = parseOptionalPositiveNumber(form.buyTargetTotalCost);
  const fallback = parseOptionalPositiveNumber(form.fallbackBuyCapTotalCost);
  const sell = parseOptionalPositiveNumber(form.sellTargetTotalCost);
  const hasAnyStop = buy !== null || fallback !== null || sell !== null;

  if (!hasAnyStop) {
    return null;
  }
  if (buy === null || fallback === null) {
    throw new Error("Buy at and Deadline cap are required when you use price stops.");
  }

  return {
    buy_target_total_cost: buy,
    fallback_buy_cap_total_cost: fallback,
    sell_target_total_cost: sell,
  };
}

function buildJobCreatePayload(form: JobFormState) {
  return {
    ...buildJobBasePayload(form),
    arm_now: form.armNow,
    trade_rule: buildInlineTradeRule(form),
  };
}

function buildJobFormState(job: JobIntentRecord, rule: TradeRuleRecord | null): JobFormState {
  return {
    name: job.name,
    workloadType: job.workload_type,
    description: job.description ?? "",
    sku: job.sku,
    region: job.region,
    estimatedGpuHours: String(job.estimated_gpu_hours),
    estimatedRuntimeHours: String(job.estimated_runtime_hours),
    estimatedPowerKw: String(job.estimated_power_kw),
    maxBudgetUsd: String(job.max_budget_usd),
    deadlineAt: toInputDate(job.deadline_at),
    launchPayloadText: JSON.stringify(job.launch_payload, null, 2),
    buyTargetTotalCost: rule ? String(rule.buy_target_total_cost) : "",
    fallbackBuyCapTotalCost: rule ? String(rule.fallback_buy_cap_total_cost) : "",
    sellTargetTotalCost: rule?.sell_target_total_cost ? String(rule.sell_target_total_cost) : "",
    armNow: rule?.status === "ACTIVE",
  };
}

const queueLaneDefinitions: Array<{
  key: string;
  title: string;
  description: string;
  statuses: JobStatus[];
  emptyLabel: string;
}> = [
  {
    key: "watching",
    title: "Watching prices",
    description: "Armed jobs waiting for a better entry.",
    statuses: ["ARMED"],
    emptyLabel: "No jobs are actively waiting on a buy target.",
  },
  {
    key: "queued",
    title: "Queued",
    description: "Compute is reserved or the run is staged.",
    statuses: ["RESERVED", "SCHEDULED"],
    emptyLabel: "No jobs are reserved or staged right now.",
  },
  {
    key: "running",
    title: "Running",
    description: "Training is consuming inventory right now.",
    statuses: ["RUNNING"],
    emptyLabel: "No jobs are currently running.",
  },
  {
    key: "paused",
    title: "Paused / manual",
    description: "Drafts, expiries, and jobs needing intervention.",
    statuses: ["DRAFT", "FAILED", "EXPIRED", "UNWOUND"],
    emptyLabel: "No paused or manual-recovery jobs.",
  },
  {
    key: "done",
    title: "Done",
    description: "Completed runs and closed-out inventory.",
    statuses: ["COMPLETED"],
    emptyLabel: "No completed runs yet.",
  },
];

const statusClassMap: Record<string, string> = {
  DRAFT: "chip-neutral",
  ARMED: "chip-live",
  RESERVED: "chip-warn",
  SCHEDULED: "chip-accent",
  RUNNING: "chip-accent",
  COMPLETED: "chip-live",
  UNWOUND: "chip-neutral",
  EXPIRED: "chip-danger",
  FAILED: "chip-danger",
  ACTIVE: "chip-live",
  PAUSED: "chip-neutral",
  TRIGGERED: "chip-accent",
  ERROR: "chip-danger",
  SUCCESS: "chip-live",
  PENDING: "chip-warn",
};

export default function SchedulePage() {
  // Demo data
  const demoJobs: JobIntentRecord[] = [
    {
      id: 1,
      name: "Llama 3 Fine-tune Sprint",
      workload_type: "fine-tune",
      description: "Targeted LoRA updates for domain adaptation",
      sku: "H100",
      region: "us-east-1",
      estimated_gpu_hours: 240,
      estimated_runtime_hours: 8,
      estimated_power_kw: 12,
      max_budget_usd: 1800,
      deadline_at: new Date(Date.now() + 90 * 60_000).toISOString(),
      status: "ARMED",
      launch_payload: { cluster: "fluid-east-01", entrypoint: "train_job.py", project: "alpha-demo" },
      created_at: new Date(Date.now() - 3600000).toISOString(),
      updated_at: new Date().toISOString(),
      rule_id: 1,
      current_estimate: {
        market_price_per_gpu_hour: 3.13,
        compute_cost_usd: 751.2,
        power_cost_usd: 37.44,
        overhead_cost_usd: 75.12,
        safety_buffer_usd: 75.12,
        flat_platform_fee_usd: 25.0,
        estimated_total_cost_usd: 963.9,
        quote_observed_at: new Date().toISOString(),
        quote_age_seconds: 12,
        stale: false,
        actionable: true,
      },
    },
    {
      id: 2,
      name: "Diffusion Model Generation",
      workload_type: "training",
      description: "Stable Diffusion v2 training on LAION dataset",
      sku: "H100",
      region: "us-east-1",
      estimated_gpu_hours: 96,
      estimated_runtime_hours: 24,
      estimated_power_kw: 15,
      max_budget_usd: 1200,
      deadline_at: new Date(Date.now() + 120 * 60_000).toISOString(),
      status: "RUNNING",
      launch_payload: { cluster: "fluid-east-01", entrypoint: "diffusion_train.py", project: "genai-lab" },
      created_at: new Date(Date.now() - 7200000).toISOString(),
      updated_at: new Date().toISOString(),
      rule_id: 2,
      current_estimate: {
        market_price_per_gpu_hour: 3.08,
        compute_cost_usd: 296.64,
        power_cost_usd: 36.0,
        overhead_cost_usd: 29.66,
        safety_buffer_usd: 29.66,
        flat_platform_fee_usd: 25.0,
        estimated_total_cost_usd: 417.0,
        quote_observed_at: new Date().toISOString(),
        quote_age_seconds: 8,
        stale: false,
        actionable: true,
      },
    },
    {
      id: 3,
      name: "BERT Base Fine-tuning",
      workload_type: "fine-tune",
      description: "Question answering model fine-tuning",
      sku: "A100",
      region: "us-west-2",
      estimated_gpu_hours: 48,
      estimated_runtime_hours: 6,
      estimated_power_kw: 8,
      max_budget_usd: 400,
      deadline_at: new Date(Date.now() + 60 * 60_000).toISOString(),
      status: "COMPLETED",
      launch_payload: { cluster: "fluid-west-01", entrypoint: "bert_train.py", project: "nlp-team" },
      created_at: new Date(Date.now() - 10800000).toISOString(),
      updated_at: new Date().toISOString(),
      rule_id: null,
      current_estimate: {
        market_price_per_gpu_hour: 2.45,
        compute_cost_usd: 117.6,
        power_cost_usd: 9.6,
        overhead_cost_usd: 11.76,
        safety_buffer_usd: 11.76,
        flat_platform_fee_usd: 25.0,
        estimated_total_cost_usd: 175.72,
        quote_observed_at: new Date(Date.now() - 300000).toISOString(),
        quote_age_seconds: 300,
        stale: true,
        actionable: false,
      },
    },
    {
      id: 4,
      name: "ResNet-50 Classification",
      workload_type: "training",
      description: "Image classification on ImageNet",
      sku: "A100",
      region: "us-west-2",
      estimated_gpu_hours: 72,
      estimated_runtime_hours: 12,
      estimated_power_kw: 10,
      max_budget_usd: 600,
      deadline_at: new Date(Date.now() + 180 * 60_000).toISOString(),
      status: "DRAFT",
      launch_payload: { cluster: "fluid-west-01", entrypoint: "resnet_train.py", project: "vision-team" },
      created_at: new Date(Date.now() - 1800000).toISOString(),
      updated_at: new Date().toISOString(),
      rule_id: null,
      current_estimate: {
        market_price_per_gpu_hour: 2.52,
        compute_cost_usd: 181.44,
        power_cost_usd: 12.0,
        overhead_cost_usd: 18.14,
        safety_buffer_usd: 18.14,
        flat_platform_fee_usd: 25.0,
        estimated_total_cost_usd: 254.72,
        quote_observed_at: new Date().toISOString(),
        quote_age_seconds: 15,
        stale: false,
        actionable: true,
      },
    },
  ];

  const demoRules: TradeRuleRecord[] = [
    {
      id: 1,
      job_id: 1,
      buy_target_total_cost: 850,
      fallback_buy_cap_total_cost: 950,
      sell_target_total_cost: 1100,
      status: "ACTIVE",
      last_estimated_total_cost: 963.9,
      last_market_price: 3.13,
      last_seen_at: new Date().toISOString(),
      last_event: "BUY_TRIGGERED",
      error_message: null,
      fired_at: new Date(Date.now() - 1800000).toISOString(),
      created_at: new Date(Date.now() - 3600000).toISOString(),
      updated_at: new Date().toISOString(),
      current_estimate: {
        market_price_per_gpu_hour: 3.13,
        compute_cost_usd: 751.2,
        power_cost_usd: 37.44,
        overhead_cost_usd: 75.12,
        safety_buffer_usd: 75.12,
        flat_platform_fee_usd: 25.0,
        estimated_total_cost_usd: 963.9,
        quote_observed_at: new Date().toISOString(),
        quote_age_seconds: 12,
        stale: false,
        actionable: true,
      },
      job_name: "Llama 3 Fine-tune Sprint",
      job_status: "ARMED",
      sku: "H100",
      region: "us-east-1",
    },
    {
      id: 2,
      job_id: 2,
      buy_target_total_cost: 350,
      fallback_buy_cap_total_cost: 450,
      sell_target_total_cost: null,
      status: "ACTIVE",
      last_estimated_total_cost: 417.0,
      last_market_price: 3.08,
      last_seen_at: new Date().toISOString(),
      last_event: "BUY_TRIGGERED",
      error_message: null,
      fired_at: new Date(Date.now() - 3600000).toISOString(),
      created_at: new Date(Date.now() - 7200000).toISOString(),
      updated_at: new Date().toISOString(),
      current_estimate: {
        market_price_per_gpu_hour: 3.08,
        compute_cost_usd: 296.64,
        power_cost_usd: 36.0,
        overhead_cost_usd: 29.66,
        safety_buffer_usd: 29.66,
        flat_platform_fee_usd: 25.0,
        estimated_total_cost_usd: 417.0,
        quote_observed_at: new Date().toISOString(),
        quote_age_seconds: 8,
        stale: false,
        actionable: true,
      },
      job_name: "Diffusion Model Generation",
      job_status: "RUNNING",
      sku: "H100",
      region: "us-east-1",
    },
  ];

  const demoReservations: ReservationRecord[] = [
    {
      id: 1,
      job_id: 2,
      rule_id: 2,
      sku: "H100",
      region: "us-east-1",
      reserved_gpu_hours: 96,
      unit_price_per_gpu_hour: 3.08,
      total_cost_usd: 296.64,
      status: "active",
      reason: "buy_target_triggered",
      provider_trade_id: "prov-trade-001",
      provider_response: { confirmation_id: "abc123" },
      created_at: new Date(Date.now() - 3600000).toISOString(),
      updated_at: new Date().toISOString(),
    },
  ];

  const demoRuns: ExecutionRunRecord[] = [
    {
      id: 1,
      job_id: 1,
      rule_id: 1,
      reservation_id: null,
      action: "BUY",
      trigger_reason: "buy_target_reached",
      status: "SUCCESS",
      idempotency_key: "buy-001",
      provider_id: "fluid-compute",
      provider_response: { reservation_id: "res-001" },
      error_message: null,
      created_at: new Date(Date.now() - 1800000).toISOString(),
      updated_at: new Date(Date.now() - 1800000).toISOString(),
    },
    {
      id: 2,
      job_id: 2,
      rule_id: 2,
      reservation_id: 1,
      action: "BUY",
      trigger_reason: "buy_target_reached",
      status: "SUCCESS",
      idempotency_key: "buy-002",
      provider_id: "fluid-compute",
      provider_response: { reservation_id: "res-002" },
      error_message: null,
      created_at: new Date(Date.now() - 3600000).toISOString(),
      updated_at: new Date(Date.now() - 3600000).toISOString(),
    },
    {
      id: 3,
      job_id: 3,
      rule_id: null,
      reservation_id: null,
      action: "SCHEDULE",
      trigger_reason: "manual_launch",
      status: "SUCCESS",
      idempotency_key: "schedule-001",
      provider_id: "fluid-compute",
      provider_response: { job_id: "job-003" },
      error_message: null,
      created_at: new Date(Date.now() - 10800000).toISOString(),
      updated_at: new Date(Date.now() - 10800000).toISOString(),
    },
  ];

  const demoStatus: SchedulerStatusResponse = {
    running: true,
    data_mode: "demo",
    poll_seconds: 5,
    last_poll_at: new Date(Date.now() - 120000).toISOString(),
    next_poll_at: new Date(Date.now() + 88000).toISOString(),
    last_poll_error: null,
    active_rule_count: 2,
    reserved_count: 1,
    pending_run_count: 0,
    failed_run_count: 0,
    market_snapshots: [
      {
        sku: "H100",
        region: "us-east-1",
        current_price_per_gpu_hour: 3.13,
        observed_at: new Date().toISOString(),
        quote_age_seconds: 12,
        stale: false,
        active_rule_count: 2,
        armed_job_count: 1,
      },
      {
        sku: "A100",
        region: "us-west-2",
        current_price_per_gpu_hour: 2.45,
        observed_at: new Date().toISOString(),
        quote_age_seconds: 8,
        stale: false,
        active_rule_count: 0,
        armed_job_count: 0,
      },
    ],
  };

  const [jobs, setJobs] = useState<JobIntentRecord[]>(demoJobs);
  const [rules, setRules] = useState<TradeRuleRecord[]>(demoRules);
  const [reservations, setReservations] = useState<ReservationRecord[]>(demoReservations);
  const [runs, setRuns] = useState<ExecutionRunRecord[]>(demoRuns);
  const [status, setStatus] = useState<SchedulerStatusResponse | null>(demoStatus);
  const [priceFeed, setPriceFeed] = useState<PricePoint[]>([]);
  const [selectedMarket, setSelectedMarket] = useState<{ sku: string; region: string } | null>({ sku: "H100", region: "us-east-1" });
  const [jobForm, setJobForm] = useState<JobFormState>(defaultJobForm);
  const [editingJobId, setEditingJobId] = useState<number | null>(null);
  const [editingRuleId, setEditingRuleId] = useState<number | null>(null);
  const [jobPreview, setJobPreview] = useState<JobEstimatePreview | null>(null);
  const [previewError, setPreviewError] = useState<string | null>(null);
  const [isPreviewing, setIsPreviewing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [isTicking, setIsTicking] = useState(false);

  const jobsById = useMemo(() => new Map(jobs.map((job) => [job.id, job])), [jobs]);
  const rulesByJobId = useMemo(() => new Map(rules.map((rule) => [rule.job_id, rule])), [rules]);
  const editingJobRule = editingJobId == null ? null : rulesByJobId.get(editingJobId) ?? null;

  const refreshDashboard = useCallback(async () => {
    setIsRefreshing(true);
    setError(null);
    setIsRefreshing(false);
  }, [selectedMarket]);

  useEffect(() => {
    refreshDashboard();
    const interval = setInterval(refreshDashboard, 5_000);
    return () => clearInterval(interval);
  }, [refreshDashboard]);

  useEffect(() => {
    if (!selectedMarket) return;
    fetchJSON<PricePoint[]>(
      `/price-feed?sku=${encodeURIComponent(selectedMarket.sku)}&region=${encodeURIComponent(selectedMarket.region)}&points=24`,
    )
      .then(setPriceFeed)
      .catch((priceError) => {
        console.error(priceError);
      });
  }, [selectedMarket, jobs.length, rules.length]);

  const selectedMarketSnapshot = useMemo(
    () =>
      status?.market_snapshots.find(
        (snapshot) =>
          snapshot.sku === selectedMarket?.sku && snapshot.region === selectedMarket?.region,
      ) ?? null,
    [selectedMarket, status],
  );

  const selectedMarketJobs = useMemo(
    () =>
      jobs.filter(
        (job) => job.sku === selectedMarket?.sku && job.region === selectedMarket?.region,
      ),
    [jobs, selectedMarket],
  );

  const activeRuleCount = rules.filter((rule) => rule.status === "ACTIVE").length;
  const marketCount = status?.market_snapshots.length ?? 0;
  const latestPrice = priceFeed.length ? priceFeed[priceFeed.length - 1].price : null;
  const queueLanes = useMemo(
    () =>
      queueLaneDefinitions.map((lane) => ({
        ...lane,
        jobs: jobs.filter((job) => lane.statuses.includes(job.status)),
      })),
    [jobs],
  );
  const composerHasStops = Boolean(
    jobForm.buyTargetTotalCost.trim() ||
      jobForm.fallbackBuyCapTotalCost.trim() ||
      jobForm.sellTargetTotalCost.trim(),
  );
  const composerSuggestedRule = jobPreview?.suggested_trade_rule ?? null;

  function resetComposer() {
    setEditingJobId(null);
    setEditingRuleId(null);
    setJobForm(defaultJobForm);
    setJobPreview(null);
    setPreviewError(null);
  }

  function loadSuggestedStops() {
    if (!jobPreview) return;
    setJobForm((current) => ({
      ...current,
      buyTargetTotalCost: String(jobPreview.suggested_trade_rule.buy_target_total_cost),
      fallbackBuyCapTotalCost: String(jobPreview.suggested_trade_rule.fallback_buy_cap_total_cost),
      sellTargetTotalCost: jobPreview.suggested_trade_rule.sell_target_total_cost
        ? String(jobPreview.suggested_trade_rule.sell_target_total_cost)
        : "",
    }));
    setNotice("Suggested price stops loaded.");
  }

  async function handleResetDemo() {
    try {
      await sendJSON("/scheduler/demo/reset", "POST");
      setNotice("Demo state reset to the seeded scenarios.");
      resetComposer();
      await refreshDashboard();
    } catch (resetError) {
      setError(resetError instanceof Error ? resetError.message : "Unable to reset demo data.");
    }
  }

  async function handleSchedulerTick() {
    try {
      setIsTicking(true);
      await sendJSON<SchedulerStatusResponse>("/scheduler/tick", "POST");
      setNotice("Scheduler tick processed.");
      await refreshDashboard();
    } catch (tickError) {
      setError(tickError instanceof Error ? tickError.message : "Unable to advance the scheduler.");
    } finally {
      setIsTicking(false);
    }
  }

  async function handleJobSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    try {
      const inlineTradeRule = buildInlineTradeRule(jobForm);
      const payload = buildJobBasePayload(jobForm);
      
      if (editingJobId) {
        const jobIndex = jobs.findIndex(j => j.id === editingJobId);
        if (jobIndex !== -1) {
          const updatedJob = { ...jobs[jobIndex], ...payload, updated_at: new Date().toISOString() };
          setJobs([...jobs.slice(0, jobIndex), updatedJob, ...jobs.slice(jobIndex + 1)]);
        }
        
        if (editingJobRule && inlineTradeRule) {
          const ruleIndex = rules.findIndex(r => r.id === editingJobRule.id);
          if (ruleIndex !== -1) {
            const updatedRule = {
              ...rules[ruleIndex],
              ...inlineTradeRule,
              status: (jobForm.armNow ? "ACTIVE" : "PAUSED") as RuleStatus,
              updated_at: new Date().toISOString()
            };
            setRules([...rules.slice(0, ruleIndex), updatedRule, ...rules.slice(ruleIndex + 1)]);
          }
        } else if (inlineTradeRule) {
          const newRule: TradeRuleRecord = {
            id: Math.max(...rules.map(r => r.id), 0) + 1,
            job_id: editingJobId,
            ...inlineTradeRule,
            status: (jobForm.armNow ? "ACTIVE" : "PAUSED") as RuleStatus,
            last_estimated_total_cost: null,
            last_market_price: null,
            last_seen_at: null,
            last_event: null,
            error_message: null,
            fired_at: null,
            created_at: new Date().toISOString(),
            updated_at: new Date().toISOString(),
            current_estimate: null,
            job_name: jobForm.name,
            job_status: "ARMED" as JobStatus,
            sku: jobForm.sku,
            region: jobForm.region
          };
          setRules([...rules, newRule]);
        }
        setNotice("Job workflow updated.");
      } else {
        const newJobId = Math.max(...jobs.map(j => j.id), 0) + 1;
        const newJob: JobIntentRecord = {
          id: newJobId,
          ...payload,
          status: (jobForm.armNow && inlineTradeRule ? "ARMED" : "DRAFT") as JobStatus,
          created_at: new Date().toISOString(),
          updated_at: new Date().toISOString(),
          rule_id: null,
          current_estimate: null
        };
        setJobs([...jobs, newJob]);
        
        if (inlineTradeRule) {
          const newRule: TradeRuleRecord = {
            id: Math.max(...rules.map(r => r.id), 0) + 1,
            job_id: newJobId,
            ...inlineTradeRule,
            status: (jobForm.armNow ? "ACTIVE" : "PAUSED") as RuleStatus,
            last_estimated_total_cost: null,
            last_market_price: null,
            last_seen_at: null,
            last_event: null,
            error_message: null,
            fired_at: null,
            created_at: new Date().toISOString(),
            updated_at: new Date().toISOString(),
            current_estimate: null,
            job_name: jobForm.name,
            job_status: newJob.status,
            sku: jobForm.sku,
            region: jobForm.region
          };
          setRules([...rules, newRule]);
          newJob.rule_id = newRule.id;
        }
        
        setSelectedMarket({ sku: newJob.sku, region: newJob.region });
        setNotice(
          inlineTradeRule
            ? jobForm.armNow
              ? "Job created and price rule armed."
              : "Job created with paused price stops."
            : "Job created.",
        );
      }
      resetComposer();
    } catch (submitError) {
      setError(
        submitError instanceof Error ? submitError.message : "Unable to save the job.",
      );
    }
  }

  function beginJobEdit(job: JobIntentRecord) {
    setEditingJobId(job.id);
    setEditingRuleId(rulesByJobId.get(job.id)?.id ?? null);
    setJobForm(buildJobFormState(job, rulesByJobId.get(job.id) ?? null));
    setSelectedMarket({ sku: job.sku, region: job.region });
  }

  function beginRuleEdit(rule: TradeRuleRecord) {
    const job = jobsById.get(rule.job_id);
    if (!job) return;
    setEditingJobId(job.id);
    setEditingRuleId(rule.id);
    setJobForm(buildJobFormState(job, rule));
    setSelectedMarket({ sku: job.sku, region: job.region });
  }

  async function handleJobStatus(jobId: number, nextStatus: JobStatus, successMessage: string) {
    try {
      await sendJSON<JobIntentRecord>(`/scheduler/jobs/${jobId}`, "PATCH", { status: nextStatus });
      setNotice(successMessage);
      await refreshDashboard();
    } catch (statusError) {
      setError(statusError instanceof Error ? statusError.message : "Unable to update the job stage.");
    }
  }

  async function handleRuleStatus(rule: TradeRuleRecord, nextStatus: RuleStatus) {
    try {
      await sendJSON(`/scheduler/rules/${rule.id}`, "PATCH", { status: nextStatus });
      setNotice(nextStatus === "PAUSED" ? "Rule paused." : "Rule re-armed.");
      await refreshDashboard();
    } catch (updateError) {
      setError(updateError instanceof Error ? updateError.message : "Unable to update the rule.");
    }
  }

  async function handleRuleReset(ruleId: number) {
    try {
      await sendJSON(`/scheduler/rules/${ruleId}/reset`, "POST");
      setNotice("Rule reset and re-armed.");
      await refreshDashboard();
    } catch (resetError) {
      setError(
        resetError instanceof Error ? resetError.message : "Unable to reset the rule.",
      );
    }
  }

  return (
    <>
      <section className="hero panel">
        <div className="hero-copy">
          <span className="section-title">SemiAnalysis Add-On</span>
          <h1>Compute trading scheduler</h1>
          <p className="muted hero-text">
            Model each training run as a tradable intent, estimate its full cost, then
            reserve compute only when the market crosses your target. The demo now loads
            seeded jobs, rules, reservations, and execution history immediately, so the
            whole system is visible before real SemiAnalysis data is wired in.
          </p>
          <p className="muted hero-subline">
            {jobs.length} seeded jobs across {marketCount} markets, with repeatable reset-ready demo data and an
            active queue that advances in the background.
          </p>
        </div>
        <div className="hero-actions">
          <button className="button" type="button" onClick={handleResetDemo}>
            Reset Demo
          </button>
          <button className="button secondary" type="button" onClick={handleSchedulerTick}>
            Run Tick
          </button>
          <button className="button secondary" type="button" onClick={refreshDashboard}>
            Refresh
          </button>
        </div>
      </section>

      <section className="metric-grid">
        <article className="metric-card panel soft">
          <span className="metric-label">Scheduler</span>
          <strong className="metric-value">{status?.running ? "RUNNING" : "IDLE"}</strong>
          <p className="muted">{(status?.data_mode ?? "demo").toUpperCase()} mode</p>
        </article>
        <article className="metric-card panel soft">
          <span className="metric-label">Seeded Jobs</span>
          <strong className="metric-value">{jobs.length}</strong>
          <p className="muted">Visible without manual setup</p>
        </article>
        <article className="metric-card panel soft">
          <span className="metric-label">Markets</span>
          <strong className="metric-value">{marketCount}</strong>
          <p className="muted">Tracked by SKU and region</p>
        </article>
        <article className="metric-card panel soft">
          <span className="metric-label">Active Rules</span>
          <strong className="metric-value">{activeRuleCount}</strong>
          <p className="muted">Still watching thresholds</p>
        </article>
        <article className="metric-card panel soft">
          <span className="metric-label">Reserved Compute</span>
          <strong className="metric-value">{status?.reserved_count ?? 0}</strong>
          <p className="muted">Inventory still on the book</p>
        </article>
      </section>

      {(error || notice) && (
        <section className={`notice panel ${error ? "notice-error" : "notice-ok"}`}>
          {error ?? notice}
        </section>
      )}

      <section className="dashboard-grid">
        <article className="panel chart-shell">
          <div className="toolbar">
            <div>
              <span className="section-title">Market Watch</span>
              <h2>
                {selectedMarket?.sku ?? "--"} / {selectedMarket?.region ?? "--"}
              </h2>
            </div>
            <div className="toolbar-meta">
              <span className="pill">
                Spot {latestPrice ? formatCompactCurrency(latestPrice) : "--"}/hr
              </span>
              <span className="pill muted-pill">
                Last poll {formatDate(status?.last_poll_at ?? null)}
              </span>
              <span className="pill muted-pill">
                Every {status?.poll_seconds ?? 5}s
              </span>
            </div>
          </div>
          <div className="market-switcher">
            {status?.market_snapshots.map((snapshot) => (
              <button
                key={`${snapshot.sku}-${snapshot.region}`}
                className={`market-button ${
                  selectedMarket?.sku === snapshot.sku && selectedMarket?.region === snapshot.region
                    ? "is-active"
                    : ""
                }`}
                type="button"
                onClick={() => setSelectedMarket({ sku: snapshot.sku, region: snapshot.region })}
              >
                <span>{snapshot.sku}</span>
                <small>{snapshot.region}</small>
              </button>
            ))}
          </div>
          <div className="chart-meta-grid">
            <div className="stat-strip">
              <span className="muted">Active rules</span>
              <strong>{selectedMarketSnapshot?.active_rule_count ?? 0}</strong>
            </div>
            <div className="stat-strip">
              <span className="muted">Armed jobs</span>
              <strong>{selectedMarketSnapshot?.armed_job_count ?? 0}</strong>
            </div>
            <div className="stat-strip">
              <span className="muted">Quote age</span>
              <strong>{selectedMarketSnapshot?.quote_age_seconds ?? 0}s</strong>
            </div>
          </div>
          <div className="chart-height">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={priceFeed} margin={{ top: 12, right: 12, left: -18, bottom: 0 }}>
                <defs>
                  <linearGradient id="marketGradient" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="#f5f5f5" stopOpacity={0.35} />
                    <stop offset="100%" stopColor="#f5f5f5" stopOpacity={0.03} />
                  </linearGradient>
                </defs>
                <CartesianGrid stroke="rgba(255,255,255,0.06)" vertical={false} />
                <XAxis
                  dataKey="timestamp"
                  tickFormatter={formatTimestamp}
                  stroke="#4d4d4d"
                  tick={{ fill: "#8a8a8a", fontSize: 12 }}
                />
                <YAxis
                  stroke="#4d4d4d"
                  tick={{ fill: "#8a8a8a", fontSize: 12 }}
                  domain={["dataMin - 0.2", "dataMax + 0.2"]}
                />
                <Tooltip
                  labelFormatter={(value) => `Time ${formatTimestamp(Number(value))}`}
                  formatter={(value) => [`$${Number(value).toFixed(2)}/hr`, "Spot"]}
                  contentStyle={{
                    background: "#090909",
                    border: "1px solid rgba(255,255,255,0.08)",
                    borderRadius: "16px",
                    color: "#f5f5f5",
                  }}
                />
                <Area
                  type="monotone"
                  dataKey="price"
                  stroke="#f5f5f5"
                  fill="url(#marketGradient)"
                  strokeWidth={2.75}
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
          <div className="selected-market-jobs">
            {selectedMarketJobs.map((job) => (
              <div className="mini-card" key={job.id}>
                <div>
                  <p className="mini-title">{job.name}</p>
                  <p className="muted">
                    {job.workload_type} · {job.estimated_gpu_hours} GPUh
                  </p>
                </div>
                <strong>{formatCurrency(job.current_estimate?.estimated_total_cost_usd)}</strong>
              </div>
            ))}
          </div>
        </article>

        <aside className="panel control-stack">
          <div className="stack-block">
            <div className="stack-header">
              <div>
                <span className="section-title">{editingJobId ? "Edit Workflow" : "New Job"}</span>
                <h2>{editingJobId ? "Job + price stops" : "Create job"}</h2>
              </div>
              {editingJobId && (
                <button className="button ghost" type="button" onClick={resetComposer}>
                  Cancel
                </button>
              )}
            </div>
            <form className="form-grid compact-form" onSubmit={handleJobSubmit}>
              <label className="field">
                <span>Name</span>
                <input
                  value={jobForm.name}
                  onChange={(event) =>
                    setJobForm((current) => ({ ...current, name: event.target.value }))
                  }
                  placeholder="Llama 3 fine-tune sprint"
                  required
                />
              </label>
              <label className="field">
                <span>SKU</span>
                <input
                  value={jobForm.sku}
                  onChange={(event) =>
                    setJobForm((current) => ({ ...current, sku: event.target.value }))
                  }
                  required
                />
              </label>
              <label className="field">
                <span>Region</span>
                <input
                  value={jobForm.region}
                  onChange={(event) =>
                    setJobForm((current) => ({ ...current, region: event.target.value }))
                  }
                  required
                />
              </label>
              <label className="field">
                <span>GPU hours</span>
                <input
                  type="number"
                  min="1"
                  step="0.1"
                  value={jobForm.estimatedGpuHours}
                  onChange={(event) =>
                    setJobForm((current) => ({ ...current, estimatedGpuHours: event.target.value }))
                  }
                  required
                />
              </label>
              <label className="field">
                <span>Max budget</span>
                <input
                  type="number"
                  min="1"
                  step="1"
                  value={jobForm.maxBudgetUsd}
                  onChange={(event) =>
                    setJobForm((current) => ({ ...current, maxBudgetUsd: event.target.value }))
                  }
                  required
                />
              </label>
              <label className="field">
                <span>Deadline</span>
                <input
                  type="datetime-local"
                  value={jobForm.deadlineAt}
                  onChange={(event) =>
                    setJobForm((current) => ({ ...current, deadlineAt: event.target.value }))
                  }
                  required
                />
              </label>

              <div className="field-wide estimate-strip">
                <div className="estimate-strip-header">
                  <span className="section-title">Live estimate</span>
                  <span className="pill muted-pill">{isPreviewing ? "Updating..." : "Live"}</span>
                </div>
                {jobPreview ? (
                  <>
                    <div className="estimate-grid">
                      <div className="estimate-stat">
                        <span className="metric-label">Spot</span>
                        <strong>{formatCompactCurrency(jobPreview.estimate.market_price_per_gpu_hour)}/hr</strong>
                      </div>
                      <div className="estimate-stat">
                        <span className="metric-label">Total</span>
                        <strong>{formatCurrency(jobPreview.estimate.estimated_total_cost_usd)}</strong>
                      </div>
                      <div className="estimate-stat">
                        <span className="metric-label">Budget gap</span>
                        <strong>{formatCurrency(jobPreview.budget_gap_usd)}</strong>
                      </div>
                    </div>
                    <div className="estimate-footer">
                      <p className="muted estimate-copy">
                        Suggested stops: Buy at {formatCurrency(composerSuggestedRule?.buy_target_total_cost)} · Deadline
                        cap {formatCurrency(composerSuggestedRule?.fallback_buy_cap_total_cost)} · Sell if unused{" "}
                        {formatCurrency(composerSuggestedRule?.sell_target_total_cost)}
                      </p>
                      <button className="button ghost tiny" type="button" onClick={loadSuggestedStops}>
                        Use suggested
                      </button>
                    </div>
                  </>
                ) : (
                  <p className="muted estimate-copy">
                    {previewError ?? "Fill in the job essentials to see current cost and suggested stop levels."}
                  </p>
                )}
              </div>

              <div className="field field-wide compact-section">
                <div className="compact-section-header">
                  <div>
                    <span>Price stops</span>
                    <p className="muted field-help">
                      Buy at reserves compute. Deadline cap is the highest total cost we will still accept near the
                      deadline. Sell if unused unwinds idle reserved inventory.
                    </p>
                  </div>
                  <label className="checkbox-field">
                    <input
                      type="checkbox"
                      checked={jobForm.armNow}
                      onChange={(event) =>
                        setJobForm((current) => ({ ...current, armNow: event.target.checked }))
                      }
                    />
                    <span>Arm now</span>
                  </label>
                </div>
                <div className="inline-stop-grid">
                  <label className="field">
                    <span>Buy at</span>
                    <input
                      type="number"
                      min="1"
                      step="1"
                      value={jobForm.buyTargetTotalCost}
                      onChange={(event) =>
                        setJobForm((current) => ({
                          ...current,
                          buyTargetTotalCost: event.target.value,
                        }))
                      }
                      placeholder="Optional"
                    />
                  </label>
                  <label className="field">
                    <span>Deadline cap</span>
                    <input
                      type="number"
                      min="1"
                      step="1"
                      value={jobForm.fallbackBuyCapTotalCost}
                      onChange={(event) =>
                        setJobForm((current) => ({
                          ...current,
                          fallbackBuyCapTotalCost: event.target.value,
                        }))
                      }
                      placeholder="Optional"
                    />
                  </label>
                  <label className="field">
                    <span>Sell if unused</span>
                    <input
                      type="number"
                      min="1"
                      step="1"
                      value={jobForm.sellTargetTotalCost}
                      onChange={(event) =>
                        setJobForm((current) => ({
                          ...current,
                          sellTargetTotalCost: event.target.value,
                        }))
                      }
                      placeholder="Optional"
                    />
                  </label>
                </div>
                <p className="muted field-help">
                  Leave all three stop fields blank to save a normal job without auto-trading.
                  {composerHasStops && !jobForm.armNow ? " The stops will be saved in a paused state." : ""}
                </p>
              </div>

              <details className="field-wide advanced-panel">
                <summary className="advanced-summary">Advanced</summary>
                <div className="advanced-grid">
                  <label className="field">
                    <span>Workload type</span>
                    <input
                      value={jobForm.workloadType}
                      onChange={(event) =>
                        setJobForm((current) => ({ ...current, workloadType: event.target.value }))
                      }
                      required
                    />
                  </label>
                  <label className="field">
                    <span>Runtime hours</span>
                    <input
                      type="number"
                      min="1"
                      step="0.1"
                      value={jobForm.estimatedRuntimeHours}
                      onChange={(event) =>
                        setJobForm((current) => ({
                          ...current,
                          estimatedRuntimeHours: event.target.value,
                        }))
                      }
                      required
                    />
                  </label>
                  <label className="field">
                    <span>Power draw (kW)</span>
                    <input
                      type="number"
                      min="0"
                      step="0.1"
                      value={jobForm.estimatedPowerKw}
                      onChange={(event) =>
                        setJobForm((current) => ({ ...current, estimatedPowerKw: event.target.value }))
                      }
                      required
                    />
                  </label>
                  <label className="field field-wide">
                    <span>Description</span>
                    <textarea
                      rows={2}
                      value={jobForm.description}
                      onChange={(event) =>
                        setJobForm((current) => ({ ...current, description: event.target.value }))
                      }
                    />
                  </label>
                  <label className="field field-wide">
                    <span>Launch payload</span>
                    <textarea
                      rows={5}
                      value={jobForm.launchPayloadText}
                      onChange={(event) =>
                        setJobForm((current) => ({
                          ...current,
                          launchPayloadText: event.target.value,
                        }))
                      }
                      required
                    />
                  </label>
                </div>
              </details>

              <div className="button-row field-wide composer-actions">
                <button className="button" type="submit">
                  {editingJobId ? "Save workflow" : "Create job"}
                </button>
                {(editingJobId || editingRuleId) && (
                  <button className="button ghost" type="button" onClick={resetComposer}>
                    Cancel
                  </button>
                )}
              </div>
            </form>
          </div>
        </aside>
      </section>

      <section className="panel queue-board">
        <div className="stack-header">
          <div>
            <span className="section-title">Job Queue</span>
            <h2>Live scheduling pipeline</h2>
          </div>
          <span className="pill muted-pill">
            {status?.running ? "Backend active" : "Backend idle"}
          </span>
        </div>
        <div className="queue-lanes">
          {queueLanes.map((lane) => (
            <article key={lane.key} className="queue-lane">
              <div className="lane-header">
                <div>
                  <h3>{lane.title}</h3>
                  <p className="muted lane-copy">{lane.description}</p>
                </div>
                <span className="status-chip chip-neutral">{lane.jobs.length}</span>
              </div>
              <div className="lane-body">
                {lane.jobs.length === 0 ? (
                  <p className="empty-inline">{lane.emptyLabel}</p>
                ) : (
                  lane.jobs.map((job) => {
                    const rule = rulesByJobId.get(job.id) ?? null;
                    return (
                      <div key={`${lane.key}-${job.id}`} className="queue-card">
                        <div className="card-topline">
                          <div className="queue-card-head">
                            <span className={`status-chip ${statusClassMap[job.status] ?? "chip-neutral"}`}>
                              {job.status}
                            </span>
                            {rule && (
                              <span className={`status-chip ${statusClassMap[rule.status] ?? "chip-neutral"}`}>
                                {rule.status}
                              </span>
                            )}
                          </div>
                          <button className="button ghost tiny" type="button" onClick={() => beginJobEdit(job)}>
                            Edit
                          </button>
                        </div>
                        <div className="queue-card-main">
                          <strong>{job.name}</strong>
                          <p className="muted">
                            {job.sku}/{job.region} · {job.estimated_gpu_hours} GPUh ·{" "}
                            {formatCompactCurrency(job.current_estimate?.market_price_per_gpu_hour)}/hr
                          </p>
                          <p className="muted">
                            Est. {formatCurrency(job.current_estimate?.estimated_total_cost_usd)} against{" "}
                            {formatCurrency(job.max_budget_usd)}
                          </p>
                        </div>
                        <div className="action-row">
                          {job.status === "SCHEDULED" && (
                            <button
                              className="button ghost tiny"
                              type="button"
                              onClick={() => handleJobStatus(job.id, "RUNNING", "Job moved into the running queue.")}
                            >
                              Start now
                            </button>
                          )}
                          {job.status === "RUNNING" && (
                            <button
                              className="button ghost tiny"
                              type="button"
                              onClick={() => handleJobStatus(job.id, "COMPLETED", "Job marked complete.")}
                            >
                              Complete
                            </button>
                          )}
                          {rule?.status === "ACTIVE" && job.status === "ARMED" && (
                            <button
                              className="button ghost tiny"
                              type="button"
                              onClick={() => handleRuleStatus(rule, "PAUSED")}
                            >
                              Pause
                            </button>
                          )}
                          {rule?.status === "PAUSED" && (
                            <button
                              className="button ghost tiny"
                              type="button"
                              onClick={() => handleRuleStatus(rule, "ACTIVE")}
                            >
                              Resume
                            </button>
                          )}
                          {rule && ["FAILED", "UNWOUND", "EXPIRED"].includes(job.status) && (
                            <button
                              className="button ghost tiny"
                              type="button"
                              onClick={() => handleRuleReset(rule.id)}
                            >
                              Re-arm
                            </button>
                          )}
                        </div>
                      </div>
                    );
                  })
                )}
              </div>
            </article>
          ))}
        </div>
      </section>

      <section className="cards-grid">
        {jobs.map((job) => {
          const rule = rulesByJobId.get(job.id) ?? null;
          return (
            <article className="panel job-card" key={job.id}>
              <div className="card-topline">
                <span className={`status-chip ${statusClassMap[job.status] ?? "chip-neutral"}`}>
                  {job.status}
                </span>
                <button className="button ghost tiny" type="button" onClick={() => beginJobEdit(job)}>
                  Edit
                </button>
              </div>
              <h3>{job.name}</h3>
              <p className="muted card-copy">{job.description ?? "No description"}</p>
              <div className="card-metrics">
                <div>
                  <span className="metric-label">Market</span>
                  <strong>
                    {job.sku} / {job.region}
                  </strong>
                </div>
                <div>
                  <span className="metric-label">Est. total cost</span>
                  <strong>{formatCurrency(job.current_estimate?.estimated_total_cost_usd)}</strong>
                </div>
                <div>
                  <span className="metric-label">Spot now</span>
                  <strong>{formatCompactCurrency(job.current_estimate?.market_price_per_gpu_hour)}/hr</strong>
                </div>
                <div>
                  <span className="metric-label">Budget</span>
                  <strong>{formatCurrency(job.max_budget_usd)}</strong>
                </div>
                <div>
                  <span className="metric-label">Deadline</span>
                  <strong>{formatDate(job.deadline_at)}</strong>
                </div>
              </div>
              <div className="budget-bar">
                <span
                  style={{
                    width: `${Math.min(
                      ((job.current_estimate?.estimated_total_cost_usd ?? 0) / job.max_budget_usd) * 100,
                      100,
                    )}%`,
                  }}
                />
              </div>
              {rule ? (
                <div className="card-rule">
                  <span className={`status-chip ${statusClassMap[rule.status] ?? "chip-neutral"}`}>
                    {rule.status}
                  </span>
                  <p className="muted">
                    Buy {formatCurrency(rule.buy_target_total_cost)} · Fallback{" "}
                    {formatCurrency(rule.fallback_buy_cap_total_cost)}
                    {rule.sell_target_total_cost
                      ? ` · Sell ${formatCurrency(rule.sell_target_total_cost)}`
                      : ""}
                  </p>
                </div>
              ) : (
                <div className="card-rule empty-inline">No trade rule armed yet.</div>
              )}
            </article>
          );
        })}
      </section>

      <section className="grid grid-2-columns">
        <article className="panel">
          <div className="stack-header">
            <div>
              <span className="section-title">Rules</span>
              <h2>Trading book</h2>
            </div>
          </div>
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Job</th>
                  <th>Market</th>
                  <th>Estimate</th>
                  <th>Status</th>
                  <th>Targets</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {rules.map((rule) => (
                  <tr key={rule.id}>
                    <td>{rule.job_name}</td>
                    <td>
                      {rule.sku}/{rule.region}
                    </td>
                    <td>{formatCurrency(rule.current_estimate?.estimated_total_cost_usd)}</td>
                    <td>
                      <span className={`status-chip ${statusClassMap[rule.status] ?? "chip-neutral"}`}>
                        {rule.status}
                      </span>
                    </td>
                    <td>
                      {formatCurrency(rule.buy_target_total_cost)} /{" "}
                      {formatCurrency(rule.fallback_buy_cap_total_cost)}
                    </td>
                    <td>
                      <div className="action-row">
                        <button className="button ghost tiny" type="button" onClick={() => beginRuleEdit(rule)}>
                          Edit
                        </button>
                        {rule.status === "ACTIVE" ? (
                          <button
                            className="button ghost tiny"
                            type="button"
                            onClick={() => handleRuleStatus(rule, "PAUSED")}
                          >
                            Pause
                          </button>
                        ) : (
                          <button
                            className="button ghost tiny"
                            type="button"
                            onClick={() => handleRuleStatus(rule, "ACTIVE")}
                          >
                            Resume
                          </button>
                        )}
                        <button className="button ghost tiny" type="button" onClick={() => handleRuleReset(rule.id)}>
                          Reset
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </article>

        <article className="panel">
          <div className="stack-header">
            <div>
              <span className="section-title">Reservations</span>
              <h2>Inventory + execution tape</h2>
            </div>
          </div>
          <div className="split-stack">
            <div>
              <h3 className="subheading">Reservations</h3>
              <ul className="tape-list">
                {reservations.length === 0 && <li className="empty-inline">No reserved inventory yet.</li>}
                {reservations.map((reservation) => (
                  <li key={reservation.id} className="tape-item">
                    <div>
                      <strong>
                        {reservation.sku}/{reservation.region}
                      </strong>
                      <p className="muted">
                        {reservation.reason} · {reservation.reserved_gpu_hours} GPUh
                      </p>
                    </div>
                    <div className="align-right">
                      <span className={`status-chip ${statusClassMap[reservation.status] ?? "chip-neutral"}`}>
                        {reservation.status}
                      </span>
                      <p className="muted">{formatCurrency(reservation.total_cost_usd)}</p>
                    </div>
                  </li>
                ))}
              </ul>
            </div>
            <div>
              <h3 className="subheading">Execution runs</h3>
              <ul className="tape-list">
                {runs.length === 0 && <li className="empty-inline">No execution runs yet.</li>}
                {runs.slice(0, 8).map((run) => (
                  <li key={run.id} className="tape-item">
                    <div>
                      <strong>
                        {run.action} · {run.trigger_reason}
                      </strong>
                      <p className="muted">
                        Job {jobsById.get(run.job_id)?.name ?? run.job_id} · {formatDate(run.updated_at)}
                      </p>
                    </div>
                    <div className="align-right">
                      <span className={`status-chip ${statusClassMap[run.status] ?? "chip-neutral"}`}>
                        {run.status}
                      </span>
                      {run.error_message && <p className="muted danger-copy">{run.error_message}</p>}
                    </div>
                  </li>
                ))}
              </ul>
            </div>
          </div>
        </article>
      </section>
    </>
  );
}
