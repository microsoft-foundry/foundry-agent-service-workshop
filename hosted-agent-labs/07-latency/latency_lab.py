"""Interactive Hosted Agent latency measurements for workshop Lab 07."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import statistics
import sys
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlparse

import requests
from azure.identity import DefaultAzureCredential
from dotenv import load_dotenv

HERE = Path(__file__).resolve().parent
load_dotenv(HERE / ".env")

SHORT_PROMPT = "Help me understand how to return a daypack. Give guidance only and do not execute a refund."
LONG_CONTEXT_SENTENCE = (
    "Return-policy context: unused items may be returned after the customer confirms the order, "
    "item condition, and preferred return method. "
)
DEBUG_HEADERS = {
    "session_start_type": "x-ms-debug-latency-session-start-type",
    "platform_preprocessing_ms": "x-ms-debug-latency-platform-preprocessing-ms",
    "infra_setup_ms": "x-ms-debug-latency-infra-setup-ms",
    "container_readiness_ms": "x-ms-debug-latency-container-readiness-ms",
    "container_response_ms": "x-ms-debug-latency-container-response-ms",
    "response_begin_ms": "x-ms-debug-latency-response-begin-ms",
}
REQUEST_ID_HEADERS = {
    "agent_invocation_id": "x-agent-invocation-id",
    "request_id": "x-request-id",
    "apim_request_id": "apim-request-id",
    "azure_request_id": "x-ms-request-id",
}
STAGE_FIELDS = (
    "platform_preprocessing_ms",
    "infra_setup_ms",
    "container_readiness_ms",
    "container_response_ms",
)
NUMERIC_FIELDS = (
    "session_create_ms",
    "headers_ms",
    "first_content_ms",
    "post_headers_to_first_text_ms",
    "complete_ms",
    "input_tokens",
    "output_tokens",
    *STAGE_FIELDS,
    "response_begin_ms",
)


@dataclass(frozen=True)
class RuntimeConfig:
    project_endpoint: str
    agent_name: str
    model: str
    no_snapshot_agent_name: str | None
    samples: int
    timeout_seconds: float
    output_dir: Path
    long_context_repeat: int
    snapshot_version: str | None = None
    no_snapshot_version: str | None = None


class TokenProvider:
    def __init__(self) -> None:
        self.credential = DefaultAzureCredential()
        self.access_token = None

    def authorization(self) -> str:
        if self.access_token is None or self.access_token.expires_on <= time.time() + 300:
            self.access_token = self.credential.get_token("https://ai.azure.com/.default")
        return "Bearer " + self.access_token.token

    def close(self) -> None:
        self.credential.close()


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _sha256(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str) and value.strip():
        try:
            return float(value)
        except ValueError:
            return None
    return None


def _nearest_rank(values: list[float], probability: float) -> float:
    if not values:
        raise ValueError("values cannot be empty")
    return sorted(values)[max(0, math.ceil(len(values) * probability) - 1)]


def _summary(values: list[float]) -> dict[str, Any]:
    if not values:
        return {
            "samples": 0,
            "mean": None,
            "p50": None,
            "p95": None,
            "minimum": None,
            "maximum": None,
        }
    return {
        "samples": len(values),
        "mean": round(statistics.mean(values), 3),
        "p50": round(statistics.median(values), 3),
        "p95": round(_nearest_rank(values, 0.95), 3),
        "minimum": round(min(values), 3),
        "maximum": round(max(values), 3),
    }


def _sse_payloads(lines: Iterable[str | bytes]) -> Iterable[tuple[str | None, dict[str, Any]]]:
    event_name: str | None = None
    data: list[str] = []

    def decode() -> tuple[str | None, dict[str, Any]] | None:
        nonlocal data
        if not data:
            return None
        encoded = "\n".join(data)
        data = []
        if encoded == "[DONE]":
            return None
        payload = json.loads(encoded)
        if not isinstance(payload, dict):
            raise ValueError("Responses SSE data must be a JSON object")
        return payload.get("type") or event_name, payload

    for raw_line in lines:
        line = raw_line.decode("utf-8") if isinstance(raw_line, bytes) else raw_line
        if not line:
            decoded = decode()
            if decoded is not None:
                yield decoded
            event_name = None
        elif line.startswith("event:"):
            event_name = line.split(":", 1)[1].strip()
        elif line.startswith("data:"):
            data.append(line.split(":", 1)[1].lstrip())
    decoded = decode()
    if decoded is not None:
        yield decoded


def consume_response_stream(
    lines: Iterable[str | bytes],
    *,
    started: float,
    clock: Callable[[], float] = time.perf_counter,
    on_session_id: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    result: dict[str, Any] = {
        "response_id": None,
        "session_id": None,
        "boot_id": None,
        "model": None,
        "text": "",
        "first_content_ms": None,
        "complete_ms": None,
        "terminal": None,
        "usage": None,
        "error": None,
    }
    chunks: list[str] = []
    for event_type, payload in _sse_payloads(lines):
        response = payload.get("response")
        if event_type == "response.created" and isinstance(response, dict):
            result["response_id"] = response.get("id")
            result["session_id"] = response.get("agent_session_id")
            metadata = response.get("metadata")
            if isinstance(metadata, dict):
                result["session_id"] = result["session_id"] or metadata.get("session_id")
                result["boot_id"] = metadata.get("boot_id")
            if on_session_id and isinstance(result["session_id"], str) and result["session_id"]:
                on_session_id(result["session_id"])
        elif event_type == "response.output_text.delta":
            delta = payload.get("delta")
            if not isinstance(delta, str):
                raise ValueError("response.output_text.delta is missing a string delta")
            if delta:
                if result["first_content_ms"] is None:
                    result["first_content_ms"] = (clock() - started) * 1000
                chunks.append(delta)
        elif event_type in {"response.completed", "response.failed", "response.incomplete"}:
            if result["terminal"] is not None:
                raise ValueError("Responses stream contains multiple terminal events")
            result["terminal"] = event_type
            result["complete_ms"] = (clock() - started) * 1000
            if isinstance(response, dict):
                result["response_id"] = response.get("id") or result["response_id"]
                result["session_id"] = response.get("agent_session_id") or result["session_id"]
                result["model"] = response.get("model")
                result["usage"] = response.get("usage")
                result["error"] = response.get("error") or response.get("incomplete_details")
                metadata = response.get("metadata")
                if isinstance(metadata, dict):
                    result["session_id"] = metadata.get("session_id") or result["session_id"]
                    result["boot_id"] = metadata.get("boot_id") or result["boot_id"]
                if on_session_id and isinstance(result["session_id"], str) and result["session_id"]:
                    on_session_id(result["session_id"])
        elif event_type == "error":
            result["terminal"] = "error"
            result["complete_ms"] = (clock() - started) * 1000
            result["error"] = payload.get("error") or {
                "code": payload.get("code"),
                "message": payload.get("message"),
            }
    result["text"] = "".join(chunks)
    if result["complete_ms"] is None:
        result["complete_ms"] = (clock() - started) * 1000
    return result


def _debug_values(headers: requests.structures.CaseInsensitiveDict[str]) -> dict[str, Any]:
    values: dict[str, Any] = {}
    for output_name, header_name in DEBUG_HEADERS.items():
        raw = headers.get(header_name)
        values[output_name] = raw if output_name == "session_start_type" else _number(raw)
    return values


def _usage_value(usage: Any, name: str) -> float | None:
    return _number(usage.get(name)) if isinstance(usage, dict) else None


def _persisted_row(row: dict[str, Any], session_id: str | None) -> dict[str, Any]:
    persisted = dict(row)
    persisted["session_id_sha256"] = _sha256(session_id) if session_id else None
    return persisted


def _long_prompt(repeat: int) -> str:
    return LONG_CONTEXT_SENTENCE * repeat + "\nCustomer request: " + SHORT_PROMPT


def _cohort_summary(rows: list[dict[str, Any]], cohort: str) -> dict[str, Any]:
    selected = [row for row in rows if row["cohort"] == cohort]
    successful = [row for row in selected if row.get("ok") is True]
    metrics = {
        field: _summary([value for row in successful if (value := _number(row.get(field))) is not None])
        for field in NUMERIC_FIELDS
    }
    stage_means = {field: metrics[field]["mean"] for field in STAGE_FIELDS if metrics[field]["mean"] is not None}
    dominant = max(stage_means, key=stage_means.get) if stage_means else None
    start_types: dict[str, int] = {}
    for row in selected:
        start_type = row.get("session_start_type") or "not-reported"
        start_types[start_type] = start_types.get(start_type, 0) + 1
    return {
        "cohort": cohort,
        "offered": len(selected),
        "successful": len(successful),
        "start_types": start_types,
        "metrics": metrics,
        "dominant_platform_stage": dominant,
    }


def summarize_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    cohorts = list(dict.fromkeys(row["cohort"] for row in rows))
    return [_cohort_summary(rows, cohort) for cohort in cohorts]


def _paired_comparison(
    rows: list[dict[str, Any]],
    *,
    left: str,
    right: str,
    metric: str,
    label: str,
) -> dict[str, Any]:
    by_pair: dict[int, dict[str, dict[str, Any]]] = {}
    for row in rows:
        if row["cohort"] in {left, right}:
            by_pair.setdefault(int(row["pair"]), {})[row["cohort"]] = row
    deltas = []
    for pair in sorted(by_pair):
        cells = by_pair[pair]
        left_row = cells.get(left) or {}
        right_row = cells.get(right) or {}
        if left_row.get("ok") is not True or right_row.get("ok") is not True:
            continue
        left_value = _number(left_row.get(metric))
        right_value = _number(right_row.get(metric))
        if left_value is not None and right_value is not None:
            deltas.append(right_value - left_value)
    return {
        "label": label,
        "definition": f"{right} minus {left}",
        "metric": metric,
        "delta": _summary(deltas),
    }


def comparisons_for(scenario: str, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if scenario == "sessions":
        return [
            _paired_comparison(
                rows,
                left="fresh_session",
                right="reused_session",
                metric=metric,
                label=f"Reused minus fresh {metric}",
            )
            for metric in ("headers_ms", "first_content_ms", "complete_ms")
        ]
    if scenario == "prompt-size":
        return [
            _paired_comparison(
                rows,
                left="short_prompt",
                right="long_prompt",
                metric=metric,
                label=f"Long minus short {metric}",
            )
            for metric in ("input_tokens", "first_content_ms", "complete_ms")
        ]
    if scenario == "snapshots":
        return [
            _paired_comparison(
                rows,
                left="snapshot_off",
                right="snapshot_on",
                metric=metric,
                label=f"Snapshot on minus off {metric}",
            )
            for metric in ("container_readiness_ms", "first_content_ms", "complete_ms")
        ]
    return []


def _fmt(value: Any) -> str:
    if value is None:
        return "N/A"
    if isinstance(value, float):
        return f"{value:,.1f}"
    return str(value)


def _print_table(headers: list[str], rows: list[list[Any]]) -> None:
    rendered = [[_fmt(value) for value in row] for row in rows]
    widths = [max(len(headers[index]), *(len(row[index]) for row in rendered)) for index in range(len(headers))]
    print(" | ".join(headers[index].ljust(widths[index]) for index in range(len(headers))))
    print("-+-".join("-" * width for width in widths))
    for row in rendered:
        print(" | ".join(row[index].ljust(widths[index]) for index in range(len(headers))))


def print_report(artifact: dict[str, Any]) -> None:
    print(f"\n{artifact['scenario'].replace('-', ' ').title()} — {artifact['created_at']}")
    rows = []
    for cohort in artifact["cohorts"]:
        metrics = cohort["metrics"]
        start_types = ", ".join(f"{key}:{value}" for key, value in sorted(cohort["start_types"].items()))
        rows.append(
            [
                cohort["cohort"],
                f"{cohort['successful']}/{cohort['offered']}",
                start_types,
                metrics["session_create_ms"]["p50"],
                metrics["headers_ms"]["p50"],
                metrics["first_content_ms"]["p50"],
                metrics["complete_ms"]["p50"],
                metrics["complete_ms"]["p95"],
                metrics["input_tokens"]["mean"],
                cohort["dominant_platform_stage"] or "N/A",
            ]
        )
    _print_table(
        [
            "Cohort",
            "Success",
            "Start type",
            "Create P50",
            "Headers P50",
            "TTFT P50",
            "Total P50",
            "Total P95*",
            "Mean input",
            "Largest platform stage",
        ],
        rows,
    )
    if artifact["comparisons"]:
        print("\nPaired deltas")
        _print_table(
            ["Comparison", "Samples", "Mean", "P50", "P95*"],
            [
                [
                    item["label"],
                    item["delta"]["samples"],
                    item["delta"]["mean"],
                    item["delta"]["p50"],
                    item["delta"]["p95"],
                ]
                for item in artifact["comparisons"]
            ],
        )
    print("* Small workshop cohorts make P95 directional; it is not an SLA estimate.")


class HostedLatencyRunner:
    def __init__(self, config: RuntimeConfig):
        self.config = config
        self.tokens = TokenProvider()
        self.client = requests.Session()
        self.client.headers.update({"User-Agent": "foundry-agents-workshop-latency-lab/1.0"})
        self.active_sessions: set[tuple[str, str]] = set()

    def close(self) -> None:
        if self.active_sessions:
            emergency = self.cleanup_all()
            debt = [item for item in emergency if not item["ok"]]
            state = "PASS" if not debt else "FAIL"
            print(
                f"{state}: emergency cleanup attempted for {len(emergency)} active session(s)",
                file=sys.stderr,
            )
        self.client.close()
        self.tokens.close()

    def _headers(self, *, debug: bool = False) -> dict[str, str]:
        headers = {
            "Authorization": self.tokens.authorization(),
            "Accept": "application/json, text/event-stream",
            "Content-Type": "application/json",
            "Foundry-Features": "HostedAgents=V1Preview",
        }
        if debug:
            headers["x-ms-debug-latency-enabled"] = "true"
        return headers

    def inspect_agent(self, agent_name: str, agent_version: str | None = None) -> dict[str, Any]:
        url = f"{self.config.project_endpoint.rstrip('/')}/agents/{quote(agent_name, safe='')}"
        if agent_version:
            url += f"/versions/{quote(agent_version, safe='')}"
        response = self.client.get(
            url,
            params={"api-version": "v1"},
            headers=self._headers(),
            timeout=self.config.timeout_seconds,
        )
        if response.status_code >= 400:
            raise RuntimeError(f"Agent inspection failed with HTTP {response.status_code}: {response.text[:1000]}")
        payload = response.json()
        selected = payload if agent_version else (payload.get("versions") or {}).get("latest") or {}
        definition = selected.get("definition") or {}
        resolved_version = str(selected.get("version") or "")
        if agent_version and resolved_version != agent_version:
            raise RuntimeError(f"Agent inspection returned version {resolved_version!r}, expected {agent_version!r}")
        return {
            "agent": agent_name,
            "version": resolved_version,
            "status": selected.get("status"),
            "memory_snapshot_enabled": definition.get("enable_memory_snapshot") is True,
            "protocol_versions": definition.get("protocol_versions") or [],
        }

    def create_session(
        self,
        *,
        agent_name: str,
        agent_version: str,
        headers: dict[str, str],
    ) -> str:
        url = f"{self.config.project_endpoint.rstrip('/')}/agents/{quote(agent_name, safe='')}/endpoint/sessions"
        response = self.client.post(
            url,
            params={"api-version": "v1"},
            headers=headers,
            json={
                "version_indicator": {
                    "type": "version_ref",
                    "agent_version": agent_version,
                }
            },
            timeout=self.config.timeout_seconds,
        )
        if response.status_code >= 400:
            raise RuntimeError(f"Version-pinned session creation failed with HTTP {response.status_code}")
        payload = response.json()
        session_id = payload.get("agent_session_id")
        if not isinstance(session_id, str) or not session_id:
            raise RuntimeError("Version-pinned session creation returned no session ID")
        self.active_sessions.add((agent_name, session_id))
        version_indicator = payload.get("version_indicator")
        resolved_version = version_indicator.get("agent_version") if isinstance(version_indicator, dict) else None
        if resolved_version != agent_version:
            raise RuntimeError(
                f"Version-pinned session resolved version {resolved_version!r}, expected {agent_version!r}"
            )
        return session_id

    def invoke(
        self,
        *,
        agent_name: str,
        prompt: str,
        requested_session_id: str | None = None,
        agent_version: str | None = None,
    ) -> tuple[dict[str, Any], str | None]:
        if requested_session_id and agent_version:
            raise ValueError("requested_session_id and agent_version cannot be combined")
        url = (
            f"{self.config.project_endpoint.rstrip('/')}/agents/{quote(agent_name, safe='')}"
            "/endpoint/protocols/openai/responses"
        )
        headers = self._headers(debug=True)
        started_at = _utc_now()
        started = time.perf_counter()
        session_create_ms = None
        if agent_version:
            requested_session_id = self.create_session(
                agent_name=agent_name,
                agent_version=agent_version,
                headers=headers,
            )
            session_create_ms = (time.perf_counter() - started) * 1000
        body: dict[str, Any] = {
            "model": self.config.model,
            "input": prompt,
            "store": True,
            "stream": True,
        }
        if requested_session_id:
            body["agent_session_id"] = requested_session_id

        reported_session_ids: set[str] = set()

        def register_session(session_id: str | None) -> None:
            if isinstance(session_id, str) and session_id:
                reported_session_ids.add(session_id)
                self.active_sessions.add((agent_name, session_id))

        with self.client.post(
            url,
            params={"api-version": "v1"},
            headers=headers,
            json=body,
            stream=True,
            timeout=self.config.timeout_seconds,
        ) as response:
            headers_ms = (time.perf_counter() - started) * 1000
            header_session_id = response.headers.get("foundry-agent-session-id") or response.headers.get(
                "x-agent-session-id"
            )
            register_session(header_session_id)
            if response.status_code >= 400:
                raise RuntimeError(f"Agent invocation failed with HTTP {response.status_code}: {response.text[:2000]}")
            try:
                streamed = consume_response_stream(
                    response.iter_lines(chunk_size=1, decode_unicode=True),
                    started=started,
                    on_session_id=register_session,
                )
                stream_error = None
            except (json.JSONDecodeError, UnicodeDecodeError, ValueError, requests.RequestException) as error:
                streamed = {
                    "response_id": None,
                    "session_id": header_session_id,
                    "boot_id": None,
                    "model": None,
                    "text": "",
                    "first_content_ms": None,
                    "complete_ms": (time.perf_counter() - started) * 1000,
                    "terminal": "stream_error",
                    "usage": None,
                    "error": f"{type(error).__name__}: {error}",
                }
                stream_error = streamed["error"]

            body_session_id = streamed.get("session_id")
            register_session(body_session_id)
            session_id = header_session_id or body_session_id
            if not session_id and len(reported_session_ids) == 1:
                session_id = next(iter(reported_session_ids))
            session_ids_consistent = len(reported_session_ids) <= 1
            requested_session_matches = requested_session_id is None or reported_session_ids == {requested_session_id}
            first_content_ms = _number(streamed.get("first_content_ms"))
            usage = streamed.get("usage")
            row = {
                "ok": (
                    streamed.get("terminal") == "response.completed"
                    and bool(streamed.get("text"))
                    and isinstance(session_id, str)
                    and bool(session_id)
                    and session_ids_consistent
                    and requested_session_matches
                ),
                "http_status": response.status_code,
                "started_at": started_at,
                "completed_at": _utc_now(),
                "response_id": streamed.get("response_id"),
                "boot_id": streamed.get("boot_id"),
                "model": streamed.get("model"),
                "agent_version": agent_version,
                "session_create_ms": round(session_create_ms, 3) if session_create_ms is not None else None,
                "headers_ms": round(headers_ms, 3),
                "first_content_ms": round(first_content_ms, 3) if first_content_ms is not None else None,
                "post_headers_to_first_text_ms": (
                    round(first_content_ms - headers_ms, 3) if first_content_ms is not None else None
                ),
                "complete_ms": round(float(streamed["complete_ms"]), 3),
                "input_tokens": _usage_value(usage, "input_tokens"),
                "output_tokens": _usage_value(usage, "output_tokens"),
                "text_chars": len(streamed.get("text") or ""),
                "terminal": streamed.get("terminal"),
                "error": stream_error or streamed.get("error"),
                **_debug_values(response.headers),
                **{
                    output_name: response.headers.get(header_name)
                    for output_name, header_name in REQUEST_ID_HEADERS.items()
                },
            }
            if not session_ids_consistent:
                row["error"] = "Response headers and body reported conflicting session IDs"
            elif not requested_session_matches:
                row["error"] = "Response did not preserve the requested session ID"
            elif not row["ok"] and not row["error"]:
                row["error"] = "Response did not complete with text in the requested session"
            return _persisted_row(row, session_id), session_id

    def delete_session(self, agent_name: str, session_id: str) -> dict[str, Any]:
        url = (
            f"{self.config.project_endpoint.rstrip('/')}/agents/{quote(agent_name, safe='')}"
            f"/endpoint/sessions/{quote(session_id, safe='')}"
        )
        record = {
            "agent": agent_name,
            "session_id_sha256": _sha256(session_id),
            "status": None,
            "ok": False,
        }
        for attempt in range(1, 6):
            try:
                response = self.client.delete(
                    url,
                    params={"api-version": "v1"},
                    headers=self._headers(),
                    timeout=self.config.timeout_seconds,
                )
                record["status"] = response.status_code
                if response.status_code in {200, 202, 204}:
                    record["ok"] = True
                    self.active_sessions.discard((agent_name, session_id))
                    return record
                record["error"] = response.text[:1000]
                retryable = response.status_code in {429, 500, 502, 503, 504}
            except requests.RequestException as error:
                record["error"] = f"{type(error).__name__}: {error}"
                retryable = True
            if not retryable or attempt == 5:
                return record
            time.sleep(0.5 * (2 ** (attempt - 1)))
        return record

    def cleanup_all(self) -> list[dict[str, Any]]:
        return [self.delete_session(agent_name, session_id) for agent_name, session_id in sorted(self.active_sessions)]

    def _fresh_request(
        self,
        *,
        agent_name: str,
        prompt: str,
        cohort: str,
        pair: int,
        order: int,
        agent_version: str | None = None,
    ) -> tuple[dict[str, Any], dict[str, Any] | None]:
        row, session_id = self.invoke(
            agent_name=agent_name,
            prompt=prompt,
            agent_version=agent_version,
        )
        row.update(cohort=cohort, pair=pair, order=order, agent=agent_name)
        cleanup = self.delete_session(agent_name, session_id) if session_id else None
        return row, cleanup

    def baseline(self) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        rows, cleanup = [], []
        for pair in range(1, self.config.samples + 1):
            row, deleted = self._fresh_request(
                agent_name=self.config.agent_name,
                prompt=SHORT_PROMPT,
                cohort="fresh_session",
                pair=pair,
                order=1,
            )
            rows.append(row)
            if deleted:
                cleanup.append(deleted)
        return rows, cleanup

    def sessions(self) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        rows, cleanup = [], []
        for pair in range(1, self.config.samples + 1):
            fresh, session_id = self.invoke(agent_name=self.config.agent_name, prompt=SHORT_PROMPT)
            fresh.update(cohort="fresh_session", pair=pair, order=1, agent=self.config.agent_name)
            rows.append(fresh)
            session_ids = {session_id} if session_id else set()
            if session_id and fresh["ok"]:
                reused, returned_session_id = self.invoke(
                    agent_name=self.config.agent_name,
                    prompt=SHORT_PROMPT,
                    requested_session_id=session_id,
                )
                reused.update(cohort="reused_session", pair=pair, order=2, agent=self.config.agent_name)
                rows.append(reused)
                if returned_session_id:
                    session_ids.add(returned_session_id)
            for current in session_ids:
                cleanup.append(self.delete_session(self.config.agent_name, current))
        return rows, cleanup

    def prompt_size(self) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        rows, cleanup = [], []
        prompts = {
            "short_prompt": SHORT_PROMPT,
            "long_prompt": _long_prompt(self.config.long_context_repeat),
        }
        for pair in range(1, self.config.samples + 1):
            order = ("short_prompt", "long_prompt") if pair % 2 else ("long_prompt", "short_prompt")
            for position, cohort in enumerate(order, start=1):
                row, deleted = self._fresh_request(
                    agent_name=self.config.agent_name,
                    prompt=prompts[cohort],
                    cohort=cohort,
                    pair=pair,
                    order=position,
                )
                row["prompt_chars"] = len(prompts[cohort])
                row["prompt_sha256"] = _sha256(prompts[cohort])
                rows.append(row)
                if deleted:
                    cleanup.append(deleted)
        return rows, cleanup

    def snapshots(self) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        version_mode = bool(self.config.snapshot_version and self.config.no_snapshot_version)
        if not self.config.no_snapshot_agent_name and not version_mode:
            raise ValueError(
                "Configure FOUNDRY_AGENT_NO_SNAPSHOT_NAME or both snapshot-version settings for the snapshot comparison"
            )
        rows, cleanup = [], []
        targets = {
            "snapshot_on": (
                self.config.agent_name,
                self.config.snapshot_version if version_mode else None,
            ),
            "snapshot_off": (
                self.config.agent_name if version_mode else self.config.no_snapshot_agent_name,
                self.config.no_snapshot_version if version_mode else None,
            ),
        }
        for pair in range(1, self.config.samples + 1):
            order = ("snapshot_on", "snapshot_off") if pair % 2 else ("snapshot_off", "snapshot_on")
            for position, cohort in enumerate(order, start=1):
                agent_name, agent_version = targets[cohort]
                if not agent_name:
                    raise ValueError(f"No agent configured for {cohort}")
                row, deleted = self._fresh_request(
                    agent_name=agent_name,
                    prompt=SHORT_PROMPT,
                    cohort=cohort,
                    pair=pair,
                    order=position,
                    agent_version=agent_version,
                )
                rows.append(row)
                if deleted:
                    cleanup.append(deleted)
        return rows, cleanup


def _write_artifact(
    config: RuntimeConfig, scenario: str, rows: list[dict[str, Any]], cleanup: list[dict[str, Any]]
) -> Path:
    cohorts = summarize_rows(rows)
    artifact = {
        "schema_version": 1,
        "kind": "hosted-agent-latency-lab",
        "scenario": scenario,
        "created_at": _utc_now(),
        "configuration": {
            "project_endpoint_host": urlparse(config.project_endpoint).netloc,
            "project_endpoint_sha256": _sha256(config.project_endpoint),
            "agent_name": config.agent_name,
            "no_snapshot_agent_name": config.no_snapshot_agent_name,
            "snapshot_version": config.snapshot_version,
            "no_snapshot_version": config.no_snapshot_version,
            "model": config.model,
            "samples_per_cohort": config.samples,
            "timeout_seconds": config.timeout_seconds,
            "token_acquisition_included_in_latency": False,
            "latency_debug_header_enabled": True,
            "prompts_contain_only_synthetic_data": True,
            "responses_store": True,
        },
        "rows": rows,
        "cohorts": cohorts,
        "comparisons": comparisons_for(scenario, rows),
        "cleanup": cleanup,
        "passed": bool(rows)
        and all(row.get("ok") is True for row in rows)
        and all(item.get("ok") is True for item in cleanup),
        "limitations": [
            "Workshop cohorts are small and directional; their P95 values are not SLA estimates.",
            "Latency debug headers are diagnostic signals, not billing metrics or an SLA.",
            "Client TTFT and total latency include the complete caller-to-service path from this machine.",
            "Session reuse preserves the sandbox, not conversation history; each request uses an independent prompt.",
            (
                "Version-pinned snapshot comparisons include explicit session creation in headers, TTFT, "
                "and total latency; session_create_ms reports that portion separately."
            ),
        ],
    }
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    config.output_dir.mkdir(parents=True, exist_ok=True)
    json_path = config.output_dir / f"{timestamp}-{scenario}.json"
    csv_path = config.output_dir / f"{timestamp}-{scenario}.csv"
    json_path.write_text(json.dumps(artifact, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    csv_fields = sorted({key for row in rows for key in row})
    with csv_path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=csv_fields)
        writer.writeheader()
        writer.writerows(rows)
    print_report(artifact)
    print(f"\nJSON: {json_path}")
    print(f"CSV:  {csv_path}")
    if not artifact["passed"]:
        raise RuntimeError("One or more requests or session cleanups failed; inspect the JSON artifact")
    return json_path


def _required(value: str | None, name: str) -> str:
    if value and value.strip():
        return value.strip()
    raise ValueError(f"{name} is required; set it in .env or pass the corresponding option")


def _config(args: argparse.Namespace) -> RuntimeConfig:
    samples = args.samples if args.samples is not None else int(os.getenv("LAB_LATENCY_SAMPLES", "5"))
    if not 1 <= samples <= 50:
        raise ValueError("samples must be between 1 and 50")
    timeout = (
        args.timeout_seconds
        if args.timeout_seconds is not None
        else float(os.getenv("LAB_LATENCY_TIMEOUT_SECONDS", "180"))
    )
    if not 5 <= timeout <= 600:
        raise ValueError("timeout-seconds must be between 5 and 600")
    output = args.output_dir or os.getenv("LAB_LATENCY_OUTPUT_DIR", "results")
    output_dir = Path(output)
    if not output_dir.is_absolute():
        output_dir = HERE / output_dir
    no_snapshot_agent_name = args.no_snapshot_agent or os.getenv("FOUNDRY_AGENT_NO_SNAPSHOT_NAME") or None
    snapshot_version = args.snapshot_version or os.getenv("FOUNDRY_AGENT_SNAPSHOT_VERSION") or None
    no_snapshot_version = args.no_snapshot_version or os.getenv("FOUNDRY_AGENT_NO_SNAPSHOT_VERSION") or None
    if bool(snapshot_version) != bool(no_snapshot_version):
        raise ValueError("snapshot-version and no-snapshot-version must be configured together")
    if no_snapshot_agent_name and snapshot_version:
        raise ValueError("Use either a no-snapshot agent or a snapshot version pair, not both")
    if snapshot_version and snapshot_version == no_snapshot_version:
        raise ValueError("snapshot-version and no-snapshot-version must be different")
    return RuntimeConfig(
        project_endpoint=_required(args.project_endpoint or os.getenv("FOUNDRY_PROJECT_ENDPOINT"), "project endpoint"),
        agent_name=_required(args.agent or os.getenv("FOUNDRY_AGENT_NAME"), "agent name"),
        model=_required(args.model or os.getenv("FOUNDRY_MODEL"), "model deployment"),
        no_snapshot_agent_name=no_snapshot_agent_name,
        samples=samples,
        timeout_seconds=timeout,
        output_dir=output_dir,
        long_context_repeat=args.long_context_repeat,
        snapshot_version=snapshot_version,
        no_snapshot_version=no_snapshot_version,
    )


def _snapshot_comparator_configured(config: RuntimeConfig) -> bool:
    return bool(config.no_snapshot_agent_name or (config.snapshot_version and config.no_snapshot_version))


def _preflight(runner: HostedLatencyRunner, include_comparator: bool) -> None:
    targets = [(runner.config.agent_name, None)]
    if include_comparator:
        if runner.config.snapshot_version and runner.config.no_snapshot_version:
            targets = [
                (runner.config.agent_name, runner.config.snapshot_version),
                (runner.config.agent_name, runner.config.no_snapshot_version),
            ]
        elif runner.config.no_snapshot_agent_name:
            targets.append((runner.config.no_snapshot_agent_name, None))
        else:
            raise ValueError("Snapshot comparison requested but no comparator is configured")
    details = [runner.inspect_agent(agent, version) for agent, version in targets]
    _print_table(
        ["Agent", "Version", "Status", "Snapshot", "Protocols"],
        [
            [
                item["agent"],
                item["version"],
                item["status"],
                item["memory_snapshot_enabled"],
                json.dumps(item["protocol_versions"], separators=(",", ":")),
            ]
            for item in details
        ],
    )
    inactive = [f"{item['agent']}:v{item['version']}" for item in details if item["status"] != "active"]
    if inactive:
        raise RuntimeError("These agents are not active: " + ", ".join(inactive))
    if include_comparator:
        if details[0]["memory_snapshot_enabled"] is not True:
            raise RuntimeError(f"{details[0]['agent']} must have memory snapshots enabled")
        if details[1]["memory_snapshot_enabled"] is not False:
            raise RuntimeError(f"{details[1]['agent']} must have memory snapshots disabled")


def _report_paths(paths: list[str]) -> None:
    if not paths:
        raise ValueError("report requires at least one JSON artifact path")
    for value in paths:
        artifact = json.loads(Path(value).read_text(encoding="utf-8"))
        if artifact.get("kind") != "hosted-agent-latency-lab":
            raise ValueError(f"{value} is not a latency lab artifact")
        print_report(artifact)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Measure and explain Microsoft Foundry Hosted Agent latency.")
    parser.add_argument(
        "scenario",
        choices=("preflight", "baseline", "sessions", "prompt-size", "snapshots", "all", "report"),
    )
    parser.add_argument("artifacts", nargs="*", help="JSON artifacts for the report scenario")
    parser.add_argument("--project-endpoint")
    parser.add_argument("--agent")
    parser.add_argument("--no-snapshot-agent")
    parser.add_argument("--snapshot-version")
    parser.add_argument("--no-snapshot-version")
    parser.add_argument("--model")
    parser.add_argument("--samples", type=int)
    parser.add_argument("--timeout-seconds", type=float)
    parser.add_argument("--output-dir")
    parser.add_argument("--long-context-repeat", type=int, default=30)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.scenario == "report":
            _report_paths(args.artifacts)
            return 0
        if not 1 <= args.long_context_repeat <= 200:
            raise ValueError("long-context-repeat must be between 1 and 200")
        config = _config(args)
        runner = HostedLatencyRunner(config)
        try:
            include_comparator = (
                _snapshot_comparator_configured(config)
                if args.scenario in {"preflight", "all"}
                else args.scenario == "snapshots"
            )
            _preflight(
                runner,
                include_comparator=include_comparator,
            )
            if args.scenario == "preflight":
                print("\nReady for Lab 07.")
                return 0
            scenarios = (
                ("baseline", "sessions", "prompt-size", "snapshots")
                if args.scenario == "all" and _snapshot_comparator_configured(config)
                else ("baseline", "sessions", "prompt-size")
                if args.scenario == "all"
                else (args.scenario,)
            )
            methods = {
                "baseline": runner.baseline,
                "sessions": runner.sessions,
                "prompt-size": runner.prompt_size,
                "snapshots": runner.snapshots,
            }
            for scenario in scenarios:
                rows, cleanup = methods[scenario]()
                cleanup.extend(runner.cleanup_all())
                _write_artifact(config, scenario, rows, cleanup)
            if args.scenario == "all" and not _snapshot_comparator_configured(config):
                print("\nSkipped snapshots: no agent or version comparator is configured.")
            return 0
        finally:
            runner.close()
    except KeyboardInterrupt:
        print("FAIL: interrupted; active-session cleanup was attempted", file=sys.stderr)
        return 130
    except (OSError, ValueError, RuntimeError, requests.RequestException) as error:
        print(f"FAIL: {type(error).__name__}: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
