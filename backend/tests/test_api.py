from __future__ import annotations

import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient

from config import AppConfig
from main import create_app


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
        schedule_retry_count=2,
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


class SchedulerApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        db_path = str(Path(self.temp_dir.name) / "api-test.db")
        self.client = TestClient(create_app(build_test_config(db_path)))
        self.client.__enter__()

    def tearDown(self) -> None:
        self.client.__exit__(None, None, None)
        self.temp_dir.cleanup()

    def test_seeded_demo_endpoints_and_reset(self) -> None:
        jobs_response = self.client.get("/scheduler/jobs")
        self.assertEqual(jobs_response.status_code, 200)
        jobs = jobs_response.json()
        self.assertGreaterEqual(len(jobs), 6)
        self.assertIn("current_estimate", jobs[0])

        rules_response = self.client.get("/scheduler/rules")
        self.assertEqual(rules_response.status_code, 200)
        rules = rules_response.json()
        self.assertGreaterEqual(len(rules), 6)
        self.assertTrue(any(rule["status"] == "ACTIVE" for rule in rules))
        self.assertTrue(any(rule["status"] == "PAUSED" for rule in rules))
        self.assertTrue(any(rule["status"] == "TRIGGERED" for rule in rules))

        reservations_response = self.client.get("/scheduler/reservations")
        self.assertEqual(reservations_response.status_code, 200)
        self.assertGreaterEqual(len(reservations_response.json()), 4)

        runs_response = self.client.get("/scheduler/runs")
        self.assertEqual(runs_response.status_code, 200)
        self.assertGreaterEqual(len(runs_response.json()), 8)

        status_response = self.client.get("/scheduler/status")
        self.assertEqual(status_response.status_code, 200)
        self.assertGreaterEqual(len(status_response.json()["market_snapshots"]), 4)

        reset_response = self.client.post("/scheduler/demo/reset")
        self.assertEqual(reset_response.status_code, 200)
        self.assertTrue(reset_response.json()["ok"])
        self.assertGreaterEqual(reset_response.json()["jobs_seeded"], 6)
        self.assertGreaterEqual(reset_response.json()["reservations_seeded"], 4)
        self.assertGreaterEqual(reset_response.json()["runs_seeded"], 8)

    def test_create_and_patch_job_and_rule(self) -> None:
        deadline = datetime(2026, 3, 15, 18, 0, tzinfo=timezone.utc) + timedelta(hours=2)
        create_job_response = self.client.post(
            "/scheduler/jobs",
            json={
                "name": "API-created job",
                "workload_type": "fine-tune",
                "description": "test path",
                "sku": "H100",
                "region": "us-east-1",
                "estimated_gpu_hours": 180,
                "estimated_runtime_hours": 6,
                "estimated_power_kw": 9,
                "max_budget_usd": 1600,
                "deadline_at": deadline.isoformat(),
                "launch_payload": {"cluster": "api-cluster"},
            },
        )
        self.assertEqual(create_job_response.status_code, 200)
        job = create_job_response.json()

        create_rule_response = self.client.post(
            "/scheduler/rules",
            json={
                "job_id": job["id"],
                "buy_target_total_cost": 1200,
                "fallback_buy_cap_total_cost": 1450,
                "sell_target_total_cost": 1500,
                "status": "ACTIVE",
            },
        )
        self.assertEqual(create_rule_response.status_code, 200)
        rule = create_rule_response.json()

        patch_rule_response = self.client.patch(
            f"/scheduler/rules/{rule['id']}",
            json={
                "buy_target_total_cost": 1180,
                "fallback_buy_cap_total_cost": 1400,
                "status": "PAUSED",
            },
        )
        self.assertEqual(patch_rule_response.status_code, 200)
        updated_rule = patch_rule_response.json()
        self.assertEqual(updated_rule["status"], "PAUSED")
        self.assertEqual(updated_rule["buy_target_total_cost"], 1180)

        patch_job_response = self.client.patch(
            f"/scheduler/jobs/{job['id']}",
            json={"max_budget_usd": 1700, "workload_type": "refresh"},
        )
        self.assertEqual(patch_job_response.status_code, 200)
        updated_job = patch_job_response.json()
        self.assertEqual(updated_job["max_budget_usd"], 1700)
        self.assertEqual(updated_job["workload_type"], "refresh")

        status_response = self.client.get("/scheduler/status")
        self.assertEqual(status_response.status_code, 200)
        self.assertIn("market_snapshots", status_response.json())

    def test_create_job_with_inline_trade_rule_and_arm_options(self) -> None:
        deadline = datetime(2026, 3, 15, 18, 0, tzinfo=timezone.utc) + timedelta(hours=2)

        armed_response = self.client.post(
            "/scheduler/jobs",
            json={
                "name": "Inline armed job",
                "workload_type": "fine-tune",
                "description": "inline create",
                "sku": "H100",
                "region": "us-east-1",
                "estimated_gpu_hours": 180,
                "estimated_runtime_hours": 6,
                "estimated_power_kw": 9,
                "max_budget_usd": 1600,
                "deadline_at": deadline.isoformat(),
                "launch_payload": {"cluster": "api-cluster"},
                "arm_now": True,
                "trade_rule": {
                    "buy_target_total_cost": 1200,
                    "fallback_buy_cap_total_cost": 1450,
                    "sell_target_total_cost": 1500,
                },
            },
        )
        self.assertEqual(armed_response.status_code, 200)
        armed_job = armed_response.json()
        self.assertEqual(armed_job["status"], "ARMED")
        self.assertIsNotNone(armed_job["rule_id"])

        paused_response = self.client.post(
            "/scheduler/jobs",
            json={
                "name": "Inline paused job",
                "workload_type": "refresh",
                "description": "paused inline create",
                "sku": "A100",
                "region": "us-west-2",
                "estimated_gpu_hours": 140,
                "estimated_runtime_hours": 5,
                "estimated_power_kw": 7,
                "max_budget_usd": 900,
                "deadline_at": deadline.isoformat(),
                "launch_payload": {"cluster": "api-west"},
                "arm_now": False,
                "trade_rule": {
                    "buy_target_total_cost": 650,
                    "fallback_buy_cap_total_cost": 760,
                    "sell_target_total_cost": 810,
                },
            },
        )
        self.assertEqual(paused_response.status_code, 200)
        paused_job = paused_response.json()
        self.assertEqual(paused_job["status"], "DRAFT")
        self.assertIsNotNone(paused_job["rule_id"])

        rules_response = self.client.get("/scheduler/rules")
        self.assertEqual(rules_response.status_code, 200)
        rules_by_job = {rule["job_id"]: rule for rule in rules_response.json()}
        self.assertEqual(rules_by_job[armed_job["id"]]["status"], "ACTIVE")
        self.assertEqual(rules_by_job[paused_job["id"]]["status"], "PAUSED")

    def test_invalid_inline_trade_rule_does_not_create_partial_job(self) -> None:
        before_jobs = self.client.get("/scheduler/jobs").json()
        deadline = datetime(2026, 3, 15, 18, 0, tzinfo=timezone.utc) + timedelta(hours=2)

        invalid_response = self.client.post(
            "/scheduler/jobs",
            json={
                "name": "Broken inline job",
                "workload_type": "fine-tune",
                "description": "invalid thresholds",
                "sku": "H100",
                "region": "us-east-1",
                "estimated_gpu_hours": 180,
                "estimated_runtime_hours": 6,
                "estimated_power_kw": 9,
                "max_budget_usd": 1600,
                "deadline_at": deadline.isoformat(),
                "launch_payload": {"cluster": "api-cluster"},
                "arm_now": True,
                "trade_rule": {
                    "buy_target_total_cost": 1450,
                    "fallback_buy_cap_total_cost": 1200,
                    "sell_target_total_cost": 1500,
                },
            },
        )
        self.assertEqual(invalid_response.status_code, 400)

        after_jobs = self.client.get("/scheduler/jobs").json()
        self.assertEqual(len(after_jobs), len(before_jobs))

    def test_preview_and_manual_tick_endpoints(self) -> None:
        deadline = datetime(2026, 3, 15, 18, 0, tzinfo=timezone.utc) + timedelta(hours=1)
        preview_response = self.client.post(
            "/scheduler/estimate",
            json={
                "name": "Preview job",
                "workload_type": "fine-tune",
                "description": "preview path",
                "sku": "H100",
                "region": "us-east-1",
                "estimated_gpu_hours": 120,
                "estimated_runtime_hours": 6,
                "estimated_power_kw": 8,
                "max_budget_usd": 1400,
                "deadline_at": deadline.isoformat(),
                "launch_payload": {"cluster": "preview-cluster"},
            },
        )
        self.assertEqual(preview_response.status_code, 200)
        preview = preview_response.json()
        self.assertIn("estimate", preview)
        self.assertIn("suggested_trade_rule", preview)
        self.assertEqual(preview["sku"], "H100")

        tick_response = self.client.post("/scheduler/tick")
        self.assertEqual(tick_response.status_code, 200)
        self.assertIn("market_snapshots", tick_response.json())
