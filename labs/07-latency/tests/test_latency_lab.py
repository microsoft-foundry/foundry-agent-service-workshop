from __future__ import annotations

import csv
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from latency_lab import (  # noqa: E402
    HostedLatencyRunner,
    RuntimeConfig,
    _cohort_summary,
    _long_prompt,
    _paired_comparison,
    _persisted_row,
    _write_artifact,
    comparisons_for,
    consume_response_stream,
    main,
)


class FakeClock:
    def __init__(self, *values: float):
        self.values = iter(values)

    def __call__(self) -> float:
        return next(self.values)


def make_runner(
    samples: int = 2,
    *,
    snapshot_version: str | None = None,
    no_snapshot_version: str | None = None,
) -> HostedLatencyRunner:
    runner = HostedLatencyRunner.__new__(HostedLatencyRunner)
    runner.config = RuntimeConfig(
        project_endpoint="https://example.test/api/projects/workshop",
        agent_name="snapshot-on",
        model="model",
        no_snapshot_agent_name=None if snapshot_version else "snapshot-off",
        samples=samples,
        timeout_seconds=30,
        output_dir=Path("results"),
        long_context_repeat=10,
        snapshot_version=snapshot_version,
        no_snapshot_version=no_snapshot_version,
    )
    runner.active_sessions = set()
    return runner


class InterruptedStreamResponse:
    status_code = 200
    headers = requests.structures.CaseInsensitiveDict()

    def __init__(self, error: BaseException):
        self.error = error

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def iter_lines(self, **_kwargs):
        yield "event: response.created"
        yield 'data: {"type":"response.created","response":{"agent_session_id":"session-1"}}'
        yield ""
        raise self.error


class InterruptedStreamClient:
    def __init__(self, error: BaseException):
        self.error = error
        self.deleted_urls: list[str] = []

    def post(self, *_args, **_kwargs):
        return InterruptedStreamResponse(self.error)

    def delete(self, url, **_kwargs):
        self.deleted_urls.append(url)
        return SimpleNamespace(status_code=204)

    def close(self):
        pass


class LatencyLabTests(unittest.TestCase):
    def test_stream_parser_captures_text_session_and_usage(self):
        lines = [
            "event: response.created",
            'data: {"type":"response.created","response":{"id":"resp-1","agent_session_id":"session-1"}}',
            "",
            "event: response.output_text.delta",
            'data: {"type":"response.output_text.delta","delta":"Hello"}',
            "",
            "event: response.completed",
            (
                'data: {"type":"response.completed","response":{"id":"resp-1",'
                '"agent_session_id":"session-1","model":"model-1",'
                '"usage":{"input_tokens":12,"output_tokens":3}}}'
            ),
            "",
        ]

        result = consume_response_stream(
            lines,
            started=10.0,
            clock=FakeClock(10.2, 10.5),
        )

        self.assertEqual(result["response_id"], "resp-1")
        self.assertEqual(result["session_id"], "session-1")
        self.assertEqual(result["model"], "model-1")
        self.assertEqual(result["text"], "Hello")
        self.assertAlmostEqual(result["first_content_ms"], 200.0)
        self.assertAlmostEqual(result["complete_ms"], 500.0)
        self.assertEqual(result["usage"]["input_tokens"], 12)

    def test_stream_parser_accepts_metadata_session_identity(self):
        lines = [
            "event: response.created",
            (
                'data: {"type":"response.created","response":{"id":"resp-1",'
                '"metadata":{"session_id":"session-1","boot_id":"boot-1"}}}'
            ),
            "",
            "event: response.output_text.delta",
            'data: {"type":"response.output_text.delta","delta":"Hello"}',
            "",
            "event: response.completed",
            'data: {"type":"response.completed","response":{"id":"resp-1"}}',
            "",
        ]

        result = consume_response_stream(
            lines,
            started=10.0,
            clock=FakeClock(10.2, 10.5),
        )

        self.assertEqual(result["session_id"], "session-1")
        self.assertEqual(result["boot_id"], "boot-1")

    def test_cohort_summary_uses_nearest_rank_and_dominant_stage(self):
        rows = [
            {
                "cohort": "fresh",
                "ok": True,
                "complete_ms": value,
                "platform_preprocessing_ms": 100,
                "infra_setup_ms": 500,
                "container_readiness_ms": 50,
                "container_response_ms": 25,
                "session_start_type": "cold",
            }
            for value in (1000, 1100, 1200, 1300, 1400)
        ]

        result = _cohort_summary(rows, "fresh")

        self.assertEqual(result["metrics"]["complete_ms"]["p50"], 1200)
        self.assertEqual(result["metrics"]["complete_ms"]["p95"], 1400)
        self.assertEqual(result["dominant_platform_stage"], "infra_setup_ms")
        self.assertEqual(result["start_types"], {"cold": 5})

    def test_paired_comparison_uses_matching_pairs(self):
        rows = [
            {"cohort": "short", "pair": 1, "ok": True, "complete_ms": 1000},
            {"cohort": "long", "pair": 1, "ok": True, "complete_ms": 1300},
            {"cohort": "long", "pair": 2, "ok": True, "complete_ms": 1600},
            {"cohort": "short", "pair": 2, "ok": True, "complete_ms": 1200},
        ]

        result = _paired_comparison(
            rows,
            left="short",
            right="long",
            metric="complete_ms",
            label="Long minus short",
        )

        self.assertEqual(result["delta"]["samples"], 2)
        self.assertEqual(result["delta"]["mean"], 350)

    def test_failed_requests_are_excluded_from_summaries_and_pairs(self):
        rows = [
            {"cohort": "short", "pair": 1, "ok": True, "complete_ms": 1000},
            {"cohort": "long", "pair": 1, "ok": True, "complete_ms": 1300},
            {"cohort": "short", "pair": 2, "ok": True, "complete_ms": 1200},
            {"cohort": "long", "pair": 2, "ok": False, "complete_ms": 100},
        ]

        cohort = _cohort_summary(rows, "long")
        comparison = _paired_comparison(
            rows, left="short", right="long", metric="complete_ms", label="Long minus short"
        )

        self.assertEqual((cohort["offered"], cohort["successful"]), (2, 1))
        self.assertEqual(cohort["metrics"]["complete_ms"]["mean"], 1300)
        self.assertEqual(comparison["delta"]["samples"], 1)
        self.assertEqual(comparison["delta"]["mean"], 300)

    def test_long_prompt_is_materially_larger(self):
        self.assertGreater(len(_long_prompt(10)), 10 * 100)

    def test_persisted_row_hashes_session_id(self):
        persisted = _persisted_row({"ok": True}, "session-1")

        self.assertNotIn("session_id", persisted)
        self.assertEqual(len(persisted["session_id_sha256"]), 64)

    def test_artifact_round_trip_writes_json_csv_and_report(self):
        row = {
            "cohort": "fresh_session",
            "pair": 1,
            "ok": True,
            "complete_ms": 1200,
            "first_content_ms": 900,
            "headers_ms": 400,
            "input_tokens": 25,
            "session_start_type": "cold",
        }
        with tempfile.TemporaryDirectory() as directory:
            config = RuntimeConfig(
                project_endpoint="https://example.test/api/projects/workshop",
                agent_name="snapshot-on",
                model="model",
                no_snapshot_agent_name=None,
                samples=1,
                timeout_seconds=30,
                output_dir=Path(directory),
                long_context_repeat=10,
            )
            output = StringIO()
            with redirect_stdout(output):
                json_path = _write_artifact(
                    config,
                    "baseline",
                    [row],
                    [{"ok": True}],
                )
                with patch("latency_lab.HostedLatencyRunner") as runner_class:
                    self.assertEqual(main(["report", str(json_path)]), 0)
                    runner_class.assert_not_called()

            artifact_text = json_path.read_text(encoding="utf-8")
            artifact = json.loads(artifact_text)
            self.assertTrue(artifact["passed"])
            self.assertEqual(artifact["schema_version"], 1)
            self.assertTrue(artifact["configuration"]["prompts_contain_only_synthetic_data"])
            self.assertNotIn(
                "prompts_contain_only_sample_data",
                artifact["configuration"],
            )
            self.assertNotIn(config.project_endpoint, artifact_text)
            with json_path.with_suffix(".csv").open(encoding="utf-8", newline="") as stream:
                self.assertEqual(next(csv.DictReader(stream))["cohort"], "fresh_session")
            self.assertIn("fresh_session", output.getvalue())

    def test_sessions_reuse_each_fresh_session_and_clean_up(self):
        runner = make_runner()
        runner.invoke = Mock(
            side_effect=[
                ({"ok": True}, "session-1"),
                ({"ok": True}, "session-1"),
                ({"ok": True}, "session-2"),
                ({"ok": True}, "session-2"),
            ]
        )
        runner.delete_session = Mock(return_value={"ok": True})

        rows, cleanup = runner.sessions()

        self.assertEqual([row["cohort"] for row in rows], ["fresh_session", "reused_session"] * 2)
        self.assertEqual(
            [call.kwargs.get("requested_session_id") for call in runner.invoke.call_args_list],
            [None, "session-1", None, "session-2"],
        )
        self.assertEqual(
            [call.args for call in runner.delete_session.call_args_list],
            [("snapshot-on", "session-1"), ("snapshot-on", "session-2")],
        )
        self.assertEqual(len(cleanup), 2)

    def test_prompt_size_alternates_and_compares_paired_requests(self):
        runner = make_runner()
        calls = []

        def invoke(*, agent_name, prompt, agent_version=None):
            calls.append((agent_name, prompt))
            self.assertIsNone(agent_version)
            return {"ok": True, "input_tokens": len(prompt)}, f"session-{len(calls)}"

        runner.invoke = Mock(side_effect=invoke)
        runner.delete_session = Mock(return_value={"ok": True})

        rows, cleanup = runner.prompt_size()

        self.assertEqual(
            [row["cohort"] for row in rows], ["short_prompt", "long_prompt", "long_prompt", "short_prompt"]
        )
        self.assertGreater(len(calls[1][1]), len(calls[0][1]))
        self.assertEqual(comparisons_for("prompt-size", rows)[0]["delta"]["samples"], 2)
        self.assertGreater(comparisons_for("prompt-size", rows)[0]["delta"]["mean"], 0)
        self.assertEqual(len(cleanup), 4)

    def test_snapshots_compare_both_agents_with_the_same_prompt(self):
        runner = make_runner()
        calls = []

        def invoke(*, agent_name, prompt, agent_version=None):
            calls.append((agent_name, prompt))
            self.assertIsNone(agent_version)
            readiness = 50 if agent_name == "snapshot-on" else 100
            return {"ok": True, "container_readiness_ms": readiness}, f"session-{len(calls)}"

        runner.invoke = Mock(side_effect=invoke)
        runner.delete_session = Mock(return_value={"ok": True})

        rows, cleanup = runner.snapshots()

        self.assertEqual([agent for agent, _ in calls], ["snapshot-on", "snapshot-off", "snapshot-off", "snapshot-on"])
        self.assertEqual(len({prompt for _, prompt in calls}), 1)
        self.assertEqual(comparisons_for("snapshots", rows)[0]["delta"]["mean"], -50)
        self.assertEqual(len(cleanup), 4)

    def test_snapshots_can_compare_two_versions_of_the_same_agent(self):
        runner = make_runner(snapshot_version="11", no_snapshot_version="10")
        calls = []

        def invoke(*, agent_name, prompt, agent_version=None):
            calls.append((agent_name, agent_version, prompt))
            readiness = 50 if agent_version == "11" else 100
            return {"ok": True, "container_readiness_ms": readiness}, f"session-{len(calls)}"

        runner.invoke = Mock(side_effect=invoke)
        runner.delete_session = Mock(return_value={"ok": True})

        rows, cleanup = runner.snapshots()

        self.assertEqual(
            [(agent, version) for agent, version, _prompt in calls],
            [
                ("snapshot-on", "11"),
                ("snapshot-on", "10"),
                ("snapshot-on", "10"),
                ("snapshot-on", "11"),
            ],
        )
        self.assertEqual(len({prompt for _agent, _version, prompt in calls}), 1)
        self.assertEqual(comparisons_for("snapshots", rows)[0]["delta"]["mean"], -50)
        self.assertEqual(len(cleanup), 4)

    def test_agent_inspection_treats_missing_snapshot_setting_as_disabled(self):
        runner = make_runner(snapshot_version="11", no_snapshot_version="10")
        response = Mock(status_code=200)
        response.json.return_value = {
            "version": "10",
            "status": "active",
            "definition": {
                "protocol_versions": [{"protocol": "responses", "version": "2.0.0"}],
            },
        }
        runner.client = Mock()
        runner.client.get.return_value = response
        runner._headers = Mock(return_value={})

        details = runner.inspect_agent("snapshot-on", "10")

        self.assertFalse(details["memory_snapshot_enabled"])
        self.assertEqual(details["version"], "10")
        self.assertTrue(runner.client.get.call_args.args[0].endswith("/agents/snapshot-on/versions/10"))

    def test_version_pinned_invoke_includes_session_creation_in_latency(self):
        class CreatedSessionResponse:
            status_code = 201

            @staticmethod
            def json():
                return {
                    "agent_session_id": "session-1",
                    "version_indicator": {
                        "type": "version_ref",
                        "agent_version": "11",
                    },
                }

        class StreamResponse:
            status_code = 200
            headers = requests.structures.CaseInsensitiveDict({"foundry-agent-session-id": "session-1"})

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            @staticmethod
            def iter_lines(**_kwargs):
                return []

        class PinnedClient:
            def __init__(self):
                self.calls = []

            def post(self, url, **kwargs):
                self.calls.append((url, kwargs))
                return CreatedSessionResponse() if url.endswith("/endpoint/sessions") else StreamResponse()

        runner = make_runner(snapshot_version="11", no_snapshot_version="10")
        runner.client = PinnedClient()
        runner._headers = Mock(return_value={})
        streamed = {
            "response_id": "response-1",
            "session_id": "session-1",
            "boot_id": "boot-1",
            "model": "model",
            "text": "Hello",
            "first_content_ms": 600,
            "complete_ms": 800,
            "terminal": "response.completed",
            "usage": {"input_tokens": 10, "output_tokens": 2},
            "error": None,
        }

        with (
            patch("latency_lab.time.perf_counter", side_effect=[10.0, 10.2, 10.4]),
            patch("latency_lab.consume_response_stream", return_value=streamed),
        ):
            row, session_id = runner.invoke(
                agent_name="snapshot-on",
                agent_version="11",
                prompt="Hello",
            )

        self.assertEqual(session_id, "session-1")
        self.assertEqual(row["agent_version"], "11")
        self.assertAlmostEqual(row["session_create_ms"], 200)
        self.assertAlmostEqual(row["headers_ms"], 400)
        self.assertEqual(
            runner.client.calls[0][1]["json"]["version_indicator"]["agent_version"],
            "11",
        )
        self.assertEqual(runner.client.calls[1][1]["json"]["agent_session_id"], "session-1")
        self.assertTrue(runner.client.calls[1][1]["json"]["store"])
        self.assertIn(("snapshot-on", "session-1"), runner.active_sessions)

    def test_stream_error_cleans_up_session_discovered_in_body(self):
        runner = make_runner()
        runner.client = InterruptedStreamClient(requests.ConnectionError("stream interrupted"))
        runner._headers = Mock(return_value={})

        row, cleanup = runner._fresh_request(
            agent_name="snapshot-on", prompt="Hello", cohort="fresh_session", pair=1, order=1
        )

        self.assertFalse(row["ok"])
        self.assertIn("ConnectionError", row["error"])
        self.assertTrue(cleanup["ok"])
        self.assertEqual(row["session_id_sha256"], cleanup["session_id_sha256"])
        self.assertTrue(runner.client.deleted_urls[0].endswith("/endpoint/sessions/session-1"))
        self.assertFalse(runner.active_sessions)

    def test_interruption_triggers_emergency_cleanup_for_stream_session(self):
        runner = make_runner()
        runner.client = InterruptedStreamClient(KeyboardInterrupt())
        runner.tokens = Mock()
        runner._headers = Mock(return_value={})

        with self.assertRaises(KeyboardInterrupt):
            runner.invoke(agent_name="snapshot-on", prompt="Hello")
        with redirect_stderr(StringIO()):
            runner.close()

        self.assertTrue(runner.client.deleted_urls[0].endswith("/endpoint/sessions/session-1"))
        self.assertFalse(runner.active_sessions)

    def test_session_cleanup_retries_transient_failures(self):
        runner = make_runner()
        runner.client = Mock()
        runner.client.delete.side_effect = [
            SimpleNamespace(status_code=503, text="unavailable"),
            SimpleNamespace(status_code=204),
        ]
        runner._headers = Mock(return_value={})
        runner.active_sessions.add(("snapshot-on", "session-1"))

        with patch("latency_lab.time.sleep") as sleep:
            result = runner.delete_session("snapshot-on", "session-1")

        self.assertTrue(result["ok"])
        self.assertEqual(runner.client.delete.call_count, 2)
        sleep.assert_called_once()
        self.assertFalse(runner.active_sessions)

    def test_authentication_happens_before_latency_timer(self):
        events = []

        class FakeResponse:
            status_code = 200
            headers = requests.structures.CaseInsensitiveDict(
                {
                    "foundry-agent-session-id": "session-1",
                    "X-MS-Debug-Latency-Session-Start-Type": "cold",
                    "X-MS-Debug-Latency-Platform-Preprocessing-Ms": "12.5",
                    "X-MS-Debug-Latency-Response-Begin-Ms": "45",
                }
            )

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            def iter_lines(self, **_kwargs):
                return []

        class FakeClient:
            def post(self, *_args, **_kwargs):
                events.append("post")
                return FakeResponse()

        runner = HostedLatencyRunner.__new__(HostedLatencyRunner)
        runner.config = RuntimeConfig(
            project_endpoint="https://example.test/api/projects/workshop",
            agent_name="agent",
            model="model",
            no_snapshot_agent_name=None,
            samples=1,
            timeout_seconds=30,
            output_dir=Path("results"),
            long_context_repeat=10,
        )
        runner.client = FakeClient()
        runner.active_sessions = set()

        def fake_headers(*, debug=False):
            self.assertTrue(debug)
            events.append("auth")
            return {}

        runner._headers = fake_headers
        streamed = {
            "response_id": "response-1",
            "session_id": "session-1",
            "boot_id": "boot-1",
            "model": "model",
            "text": "Hello",
            "first_content_ms": 200,
            "complete_ms": 500,
            "terminal": "response.completed",
            "usage": {"input_tokens": 10, "output_tokens": 2},
            "error": None,
        }

        def fake_clock():
            events.append("clock")
            return 10.0 + events.count("clock") / 10

        with (
            patch("latency_lab.time.perf_counter", side_effect=fake_clock),
            patch("latency_lab.consume_response_stream", return_value=streamed),
        ):
            row, _session_id = runner.invoke(agent_name="agent", prompt="Hello")

        self.assertTrue(row["ok"])
        self.assertLess(events.index("auth"), events.index("clock"))
        self.assertEqual(row["session_start_type"], "cold")
        self.assertEqual(row["platform_preprocessing_ms"], 12.5)
        self.assertEqual(row["response_begin_ms"], 45)


if __name__ == "__main__":
    unittest.main()
