#!/usr/bin/env python3
"""Unit tests for worklog.py (active effort + Antigravity & Gemini CLI token/cost telemetry)."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import worklog as wl


class TestWorklogTelemetry(unittest.TestCase):
    def test_pricing_exact_prefix_and_unknown(self) -> None:
        pricing = wl.load_model_pricing()
        self.assertIn("gemini-4", pricing)

        # Prefix match: gemini-4-neon-medium -> gemini-4 (in: 2.0, out: 12.0, cache: 0.20 per 1M)
        cost, priced = wl.compute_token_cost(
            "gemini-4-neon-medium",
            input_tokens=500_000,
            output_tokens=100_000,
            cache_read_tokens=1_000_000,
            pricing=pricing,
        )
        self.assertTrue(priced)
        # 0.5*2.0 + 0.1*12.0 + 1.0*0.2 = 1.0 + 1.2 + 0.2 = 2.4
        self.assertAlmostEqual(cost, 2.4, places=5)

        # Unknown model gracefully returns 0.0, False
        u_cost, u_priced = wl.compute_token_cost("unknown-future-model-x", 10_000, 5_000, 20_000, pricing=pricing)
        self.assertFalse(u_priced)
        self.assertEqual(u_cost, 0.0)

    def test_extract_antigravity_transcript_tokens_and_cost(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            session_dir = Path(tmp) / "sess-abc" / ".system_generated" / "logs"
            session_dir.mkdir(parents=True)
            tpath = session_dir / "transcript.jsonl"
            lines = [
                {"type": "user", "created_at": "2026-12-10T10:00:00Z", "content": "/dev start 14"},
                {
                    "type": "assistant",
                    "created_at": "2026-12-10T10:05:00Z",
                    "model": "gemini-4-neon-medium",
                    "input_tokens": 100_000,
                    "output_tokens": 10_000,
                    "cache_read_tokens": 200_000,
                },
                {
                    "type": "assistant",
                    "created_at": "2026-12-10T10:10:00Z",
                    "model": "unpriced-model-v9",
                    "input_tokens": 5_000,
                    "output_tokens": 1_000,
                    "cache_read_tokens": 0,
                },
            ]
            tpath.write_text("\n".join(json.dumps(x) for x in lines), encoding="utf-8")

            entries = wl.extract_sessions_from_transcript(tpath, issue_iid=14, member="alice")
            self.assertEqual(len(entries), 1)
            e = entries[0]
            self.assertEqual(e["role"], "Dev")
            self.assertEqual(e["stage"], "Development")
            self.assertEqual(e["active_minutes"], 10.0)
            self.assertEqual(e["input_tokens"], 105_000)
            self.assertEqual(e["output_tokens"], 11_000)
            self.assertEqual(e["cache_read_tokens"], 200_000)
            self.assertEqual(e["total_tokens"], 316_000)
            # Cost only from gemini-4 turn: 0.1*2 + 0.01*12 + 0.2*0.2 = 0.2 + 0.12 + 0.04 = 0.36
            self.assertAlmostEqual(e["cost_usd"], 0.36, places=4)
            self.assertEqual(e["unpriced_models"], ["unpriced-model-v9"])

            summary = wl.summarize_worklog(entries)
            self.assertEqual(summary["total_tokens"], 316_000)
            self.assertAlmostEqual(summary["total_cost_usd"], 0.36, places=4)
            self.assertEqual(summary["by_issue_tokens"]["14"], 316_000)
            self.assertEqual(summary["unpriced_models"], ["unpriced-model-v9"])

    def test_extract_gemini_cli_chat_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            gpath = Path(tmp) / "chat-01.json"
            payload = {
                "sessionId": "gem-sess-1",
                "messages": [
                    {"type": "user", "timestamp": "2026-12-10T14:00:00Z", "content": "/qa check 14"},
                    {
                        "type": "gemini",
                        "timestamp": "2026-12-10T14:06:00Z",
                        "model": "gemini-2.5-flash",
                        "tokens": {"input": 200_000, "output": 50_000, "cached": 400_000, "thoughts": 10_000},
                    },
                ],
            }
            gpath.write_text(json.dumps(payload), encoding="utf-8")

            entries = wl.extract_sessions_from_gemini_cli(gpath, issue_iid=14, member="bob")
            self.assertEqual(len(entries), 1)
            e = entries[0]
            self.assertEqual(e["source"], "gemini_cli")
            self.assertEqual(e["role"], "QA")
            self.assertEqual(e["stage"], "QA")
            self.assertEqual(e["active_minutes"], 6.0)
            self.assertEqual(e["input_tokens"], 200_000)
            self.assertEqual(e["output_tokens"], 60_000)
            self.assertEqual(e["cache_read_tokens"], 400_000)
            self.assertEqual(e["total_tokens"], 660_000)
            # gemini-2.5-flash: 0.2*0.15 + 0.06*0.60 + 0.4*0.015 = 0.03 + 0.036 + 0.006 = 0.072
            self.assertAlmostEqual(e["cost_usd"], 0.072, places=5)

    def test_load_subscription_config(self) -> None:
        sub = wl.load_subscription_config()
        self.assertIsNotNone(sub)
        assert sub is not None
        self.assertEqual(sub["currency"], "BRL")
        self.assertAlmostEqual(sub["monthly_cost"], 200.0, places=2)
        self.assertAlmostEqual(sub["hourly_rate"], 1.25, places=4)

    def test_lean_inception_phase_detection(self) -> None:
        self.assertEqual(wl.resolve_phase("Inception"), "inception")
        self.assertEqual(wl.resolve_phase("Refin"), "delivery")
        self.assertEqual(wl.resolve_phase("Refin", "inception"), "inception")

        with tempfile.TemporaryDirectory() as tmp:
            session_dir = Path(tmp) / "sess-inc" / ".system_generated" / "logs"
            session_dir.mkdir(parents=True)
            tpath = session_dir / "transcript.jsonl"
            lines = [
                {"type": "user", "created_at": "2026-12-16T09:00:00Z", "content": "/lean-inception setup demo"},
                {
                    "type": "assistant",
                    "created_at": "2026-12-16T09:08:00Z",
                    "model": "gemini-4-neon-medium",
                    "input_tokens": 10_000,
                    "output_tokens": 2_000,
                    "cache_read_tokens": 0,
                },
            ]
            tpath.write_text("\n".join(json.dumps(x) for x in lines), encoding="utf-8")
            entries = wl.extract_sessions_from_transcript(tpath, issue_iid=0, member="alice")
            self.assertEqual(len(entries), 1)
            self.assertEqual(entries[0]["stage"], "Inception")
            self.assertEqual(entries[0]["phase"], "inception")


if __name__ == "__main__":
    unittest.main()
