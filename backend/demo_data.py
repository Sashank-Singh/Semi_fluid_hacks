from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any


MARKET_SCENARIOS: dict[tuple[str, str], dict[str, object]] = {
    ("H100", "us-east-1"): {
        "label": "Frontier fine-tune lane",
        "prices": [4.62, 4.49, 4.34, 4.21, 4.08, 3.94, 3.78, 3.61, 3.84, 4.02, 4.18, 4.37],
    },
    ("A100", "us-west-2"): {
        "label": "Budget training queue",
        "prices": [2.96, 2.92, 2.89, 2.87, 2.84, 2.81, 2.78, 2.76, 2.74, 2.78, 2.83, 2.88],
    },
    ("H100", "eu-central-1"): {
        "label": "Latency hedge lane",
        "prices": [4.88, 4.73, 4.58, 4.43, 4.29, 4.17, 4.05, 3.98, 4.11, 4.26, 4.42, 4.57],
    },
    ("L40S", "us-south-1"): {
        "label": "Night-shift overflow market",
        "prices": [1.44, 1.42, 1.41, 1.39, 1.36, 1.34, 1.33, 1.31, 1.35, 1.38, 1.4, 1.43],
    },
}


def build_demo_seed(now: datetime) -> list[dict[str, Any]]:
    return [
        {
            "job": {
                "name": "Launch-week fine-tune",
                "workload_type": "fine-tune",
                "description": "Bought on target and already staged on the east-coast cluster.",
                "sku": "H100",
                "region": "us-east-1",
                "estimated_gpu_hours": 420.0,
                "estimated_runtime_hours": 14.0,
                "estimated_power_kw": 17.0,
                "max_budget_usd": 2450.0,
                "deadline_at": now + timedelta(hours=2),
                "launch_payload": {
                    "cluster": "fluid-east-01",
                    "entrypoint": "train_llama_ft.py",
                    "project": "launch-week-finetune",
                },
            },
            "rule": {
                "buy_target_total_cost": 2220.0,
                "fallback_buy_cap_total_cost": 2420.0,
                "sell_target_total_cost": 2360.0,
                "status": "TRIGGERED",
            },
            "state": {
                "job_status": "SCHEDULED",
                "rule_status": "TRIGGERED",
                "last_event": "Bought on target and scheduled immediately.",
                "fired_minutes_ago": 72,
                "reservation": {
                    "status": "SCHEDULED",
                    "reason": "BUY_TARGET",
                    "minutes_ago": 74,
                    "unit_price_per_gpu_hour": 3.61,
                    "total_cost_usd": 2204.0,
                    "provider_trade_id": "trade-east-01",
                },
                "runs": [
                    {
                        "action": "BUY",
                        "trigger_reason": "BUY_TARGET",
                        "status": "SUCCESS",
                        "minutes_ago": 74,
                        "provider_id": "trade-east-01",
                        "provider_response": {"cluster": "fluid-east-01"},
                    },
                    {
                        "action": "SCHEDULE",
                        "trigger_reason": "AUTO_LAUNCH",
                        "status": "SUCCESS",
                        "minutes_ago": 73,
                        "provider_id": "job-east-01",
                        "provider_response": {"cluster": "fluid-east-01"},
                    },
                ],
            },
        },
        {
            "job": {
                "name": "Vision burst before the deadline",
                "workload_type": "pretraining",
                "description": "The target never hit, so the desk used the fallback cap and still made the training window.",
                "sku": "A100",
                "region": "us-west-2",
                "estimated_gpu_hours": 280.0,
                "estimated_runtime_hours": 10.0,
                "estimated_power_kw": 12.0,
                "max_budget_usd": 950.0,
                "deadline_at": now + timedelta(minutes=22),
                "launch_payload": {
                    "cluster": "fluid-west-02",
                    "entrypoint": "train_vision_pt.py",
                    "project": "vision-burst",
                },
            },
            "rule": {
                "buy_target_total_cost": 840.0,
                "fallback_buy_cap_total_cost": 930.0,
                "sell_target_total_cost": None,
                "status": "TRIGGERED",
            },
            "state": {
                "job_status": "SCHEDULED",
                "rule_status": "TRIGGERED",
                "last_event": "Fallback cap hit with 18 minutes left, then the job was launched.",
                "fired_minutes_ago": 19,
                "reservation": {
                    "status": "SCHEDULED",
                    "reason": "FALLBACK_CAP",
                    "minutes_ago": 20,
                    "unit_price_per_gpu_hour": 2.74,
                    "total_cost_usd": 922.0,
                    "provider_trade_id": "trade-west-01",
                },
                "runs": [
                    {
                        "action": "BUY",
                        "trigger_reason": "FALLBACK_CAP",
                        "status": "SUCCESS",
                        "minutes_ago": 20,
                        "provider_id": "trade-west-01",
                        "provider_response": {"cluster": "fluid-west-02"},
                    },
                    {
                        "action": "SCHEDULE",
                        "trigger_reason": "AUTO_LAUNCH",
                        "status": "SUCCESS",
                        "minutes_ago": 19,
                        "provider_id": "job-west-01",
                        "provider_response": {"cluster": "fluid-west-02"},
                    },
                ],
            },
        },
        {
            "job": {
                "name": "Europe canary unwind",
                "workload_type": "refresh",
                "description": "The scheduler failed to claim the cluster, so the reserved inventory was later unwound.",
                "sku": "H100",
                "region": "eu-central-1",
                "estimated_gpu_hours": 144.0,
                "estimated_runtime_hours": 6.0,
                "estimated_power_kw": 6.5,
                "max_budget_usd": 900.0,
                "deadline_at": now + timedelta(minutes=95),
                "launch_payload": {
                    "cluster": "fluid-eu-01",
                    "entrypoint": "refresh_canary.py",
                    "project": "eu-refresh",
                },
            },
            "rule": {
                "buy_target_total_cost": 805.0,
                "fallback_buy_cap_total_cost": 880.0,
                "sell_target_total_cost": 860.0,
                "status": "TRIGGERED",
            },
            "state": {
                "job_status": "UNWOUND",
                "rule_status": "TRIGGERED",
                "last_event": "Scheduling failed, then the unused reservation was sold back into strength.",
                "fired_minutes_ago": 41,
                "reservation": {
                    "status": "UNWOUND",
                    "reason": "BUY_TARGET",
                    "minutes_ago": 45,
                    "unit_price_per_gpu_hour": 3.98,
                    "total_cost_usd": 827.0,
                    "provider_trade_id": "trade-eu-01",
                    "provider_response": {
                        "buy_cluster": "fluid-eu-01",
                        "sell_result": {"provider_trade_id": "sell-eu-01"},
                    },
                },
                "runs": [
                    {
                        "action": "BUY",
                        "trigger_reason": "BUY_TARGET",
                        "status": "SUCCESS",
                        "minutes_ago": 45,
                        "provider_id": "trade-eu-01",
                        "provider_response": {"cluster": "fluid-eu-01"},
                    },
                    {
                        "action": "SCHEDULE",
                        "trigger_reason": "AUTO_LAUNCH",
                        "status": "FAILED",
                        "minutes_ago": 44,
                        "error_message": "Scheduler could not claim the EU cluster window.",
                    },
                    {
                        "action": "SELL",
                        "trigger_reason": "SELL_TARGET",
                        "status": "SUCCESS",
                        "minutes_ago": 41,
                        "provider_id": "sell-eu-01",
                        "provider_response": {"desk": "eu-secondary"},
                    },
                ],
            },
        },
        {
            "job": {
                "name": "Night-shift L40S watch",
                "workload_type": "batch-refresh",
                "description": "Still armed and waiting for a cheaper overnight pocket before reserving compute.",
                "sku": "L40S",
                "region": "us-south-1",
                "estimated_gpu_hours": 320.0,
                "estimated_runtime_hours": 16.0,
                "estimated_power_kw": 8.0,
                "max_budget_usd": 760.0,
                "deadline_at": now + timedelta(hours=3),
                "launch_payload": {
                    "cluster": "fluid-south-03",
                    "entrypoint": "night_refresh.py",
                    "project": "night-watch",
                },
            },
            "rule": {
                "buy_target_total_cost": 565.0,
                "fallback_buy_cap_total_cost": 710.0,
                "sell_target_total_cost": None,
                "status": "ACTIVE",
            },
            "state": {
                "job_status": "ARMED",
                "rule_status": "ACTIVE",
                "last_event": "Watching for L40S inventory to soften before buying.",
            },
        },
        {
            "job": {
                "name": "Partner eval refresh",
                "workload_type": "eval-refresh",
                "description": "Paused until procurement confirms whether this run should use H100 or stay on cached capacity.",
                "sku": "H100",
                "region": "us-east-1",
                "estimated_gpu_hours": 96.0,
                "estimated_runtime_hours": 4.0,
                "estimated_power_kw": 4.8,
                "max_budget_usd": 620.0,
                "deadline_at": now + timedelta(hours=5),
                "launch_payload": {
                    "cluster": "fluid-east-02",
                    "entrypoint": "partner_eval_refresh.py",
                    "project": "partner-refresh",
                },
            },
            "rule": {
                "buy_target_total_cost": 510.0,
                "fallback_buy_cap_total_cost": 590.0,
                "sell_target_total_cost": None,
                "status": "PAUSED",
            },
            "state": {
                "job_status": "DRAFT",
                "rule_status": "PAUSED",
                "last_event": "Paused pending procurement review.",
            },
        },
        {
            "job": {
                "name": "Manual recovery queue",
                "workload_type": "rerun",
                "description": "Reserved compute is still sitting on the book after an earlier schedule failure.",
                "sku": "L40S",
                "region": "us-south-1",
                "estimated_gpu_hours": 240.0,
                "estimated_runtime_hours": 12.0,
                "estimated_power_kw": 7.2,
                "max_budget_usd": 690.0,
                "deadline_at": now + timedelta(minutes=80),
                "launch_payload": {
                    "cluster": "fluid-south-03",
                    "entrypoint": "manual_recovery.py",
                    "project": "manual-recovery",
                },
            },
            "rule": {
                "buy_target_total_cost": 470.0,
                "fallback_buy_cap_total_cost": 600.0,
                "sell_target_total_cost": 650.0,
                "status": "ACTIVE",
            },
            "state": {
                "job_status": "RESERVED",
                "rule_status": "ACTIVE",
                "last_event": "Launch failed; holding the reservation for operator recovery.",
                "error_message": "Previous schedule attempt timed out while waiting for the cluster.",
                "reservation": {
                    "status": "RESERVED",
                    "reason": "BUY_TARGET",
                    "minutes_ago": 29,
                    "unit_price_per_gpu_hour": 1.31,
                    "total_cost_usd": 468.0,
                    "provider_trade_id": "trade-south-01",
                },
                "runs": [
                    {
                        "action": "BUY",
                        "trigger_reason": "BUY_TARGET",
                        "status": "SUCCESS",
                        "minutes_ago": 29,
                        "provider_id": "trade-south-01",
                        "provider_response": {"cluster": "fluid-south-03"},
                    },
                    {
                        "action": "SCHEDULE",
                        "trigger_reason": "AUTO_LAUNCH",
                        "status": "FAILED",
                        "minutes_ago": 27,
                        "error_message": "Cluster handoff timed out; reservation kept for manual retry.",
                    },
                ],
            },
        },
    ]
