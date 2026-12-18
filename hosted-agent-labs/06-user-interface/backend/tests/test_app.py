import json
import unittest

import httpx
from app import (
    Settings,
    approval_actions,
    cors_origins_for,
    create_app,
    event_stream,
    normalize_webchat_origin,
    require_bearer_token,
    tool_payload,
)
from fastapi import HTTPException
from fastapi.testclient import TestClient

SETTINGS = Settings(
    project_endpoint="https://example.services.ai.azure.com/api/projects/workshop",
    agent_name="shopping-assistant-lab01",
)


TRACE_ID = "0123456789abcdef0123456789abcdef"
ANNOTATION_HEADERS = {
    "Authorization": "Bearer foundry-token",
    "X-Log-Analytics-Token": "logs-token",
    "X-Azure-Monitor-Token": "monitor-token",
}


def annotation_transport(calls: list[httpx.Request], rows: list[list[str]]) -> httpx.MockTransport:
    def respond(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        if request.url.path.endswith("/connections"):
            return httpx.Response(200, json={"value": [{
                "target": "/subscriptions/s/resourceGroups/rg/providers/microsoft.insights/components/appi",
                "metadata": {
                    "ApplicationInsightsConnectionString":
                        "InstrumentationKey=ikey;IngestionEndpoint=https://ingest.example/",
                },
            }]})
        if request.url.host == "api.loganalytics.io":
            return httpx.Response(200, json={"tables": [{"rows": rows}]})
        return httpx.Response(200, json={"itemsReceived": 1, "itemsAccepted": 1})

    return httpx.MockTransport(respond)


class ApiTests(unittest.TestCase):
    def test_requires_foundry_bearer_token_for_versions(self):
        client = TestClient(create_app(SETTINGS))
        response = client.get("/api/versions")
        self.assertEqual(response.status_code, 401)

    def test_versions_are_listed_with_caller_token(self):
        seen = {}

        def respond(request: httpx.Request) -> httpx.Response:
            seen["authorization"] = request.headers["authorization"]
            seen["url"] = str(request.url)
            seen["order"] = request.url.params.get("order")
            return httpx.Response(
                200,
                json={
                    "data": [
                        {"version": "4", "status": "active", "definition": {"kind": "prompt"}},
                        {"version": "3", "status": "inactive"},
                    ]
                },
            )

        client = TestClient(create_app(SETTINGS, httpx.MockTransport(respond)))
        response = client.get(
            "/api/versions",
            headers={"Authorization": "Bearer user-foundry-token"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual([item["version"] for item in response.json()["versions"]], ["4", "3"])
        self.assertEqual([item["kind"] for item in response.json()["versions"]], ["prompt", "hosted"])
        self.assertEqual(seen["authorization"], "Bearer user-foundry-token")
        self.assertIn("/agents/shopping-assistant-lab01/versions?api-version=v1", seen["url"])
        self.assertEqual(seen["order"], "desc")

    def test_versions_report_upstream_connection_errors(self):
        def fail(_request: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError("unavailable")

        client = TestClient(create_app(SETTINGS, httpx.MockTransport(fail)))
        response = client.get(
            "/api/versions",
            headers={"Authorization": "Bearer user-foundry-token"},
        )
        self.assertEqual(response.status_code, 502)
        self.assertIn("Could not reach Foundry", response.json()["detail"])

    def test_chat_creates_version_bound_session_and_forwards_token(self):
        calls = []

        def respond(request: httpx.Request) -> httpx.Response:
            calls.append(request)
            if request.url.path.endswith("/sessions"):
                return httpx.Response(200, json={"agent_session_id": "session-123"})
            stream = (
                'event: response.output_text.delta\ndata: {"type":"response.output_text.delta","delta":"Hi"}\n\n'
                'event: response.completed\ndata: {"type":"response.completed","response":{"id":"resp-1"}}\n\n'
            )
            return httpx.Response(
                200,
                headers={"content-type": "text/event-stream"},
                content=stream,
            )

        client = TestClient(create_app(SETTINGS, httpx.MockTransport(respond)))
        response = client.post(
            "/api/chat/stream",
            headers={"Authorization": "Bearer user-foundry-token"},
            json={"text": "Hello", "agent_version": "4"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("sessionId", response.text)
        self.assertIn('"responseId": "resp-1"', response.text)
        self.assertEqual(len(calls), 2)
        session_body = json.loads(calls[0].content)
        self.assertEqual(
            session_body["version_indicator"],
            {"type": "version_ref", "agent_version": "4"},
        )
        self.assertEqual(calls[1].headers["authorization"], "Bearer user-foundry-token")

    def test_approval_decision_continues_the_same_session(self):
        requests = []

        def respond(request: httpx.Request) -> httpx.Response:
            requests.append(request)
            stream = (
                'event: response.completed\ndata: {"type":"response.completed","response":{"id":"resp-next"}}\n\n'
            )
            return httpx.Response(
                200,
                headers={"content-type": "text/event-stream"},
                content=stream,
            )

        client = TestClient(create_app(SETTINGS, httpx.MockTransport(respond)))
        response = client.post(
            "/api/chat/approve",
            headers={"Authorization": "Bearer user-foundry-token"},
            json={
                "agent_version": "4",
                "session_id": "session-123",
                "previous_response_id": "resp-1",
                "approval_request_id": "approval-1",
                "approve": False,
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(requests), 1)
        body = json.loads(requests[0].content)
        self.assertEqual(body["agent_session_id"], "session-123")
        self.assertEqual(body["previous_response_id"], "resp-1")
        self.assertEqual(
            body["input"],
            [
                {
                    "type": "mcp_approval_response",
                    "approval_request_id": "approval-1",
                    "approve": False,
                }
            ],
        )
        self.assertEqual(requests[0].headers["authorization"], "Bearer user-foundry-token")

    def test_prompt_agent_chat_pins_version_without_a_session(self):
        calls = []
        items = [
            {"type": "response.output_item.done", "item": {
                "type": "web_search_call", "id": "ws-1", "status": "completed",
                "action": {"type": "search", "query": "return policy"},
            }},
            {"type": "response.completed", "response": {"id": "resp-2"}},
        ]

        def respond(request: httpx.Request) -> httpx.Response:
            calls.append(request)
            return httpx.Response(
                200, headers={"content-type": "text/event-stream"},
                content="\n\n".join(f"data: {json.dumps(item)}" for item in items),
            )

        client = TestClient(create_app(SETTINGS, httpx.MockTransport(respond)))
        response = client.post(
            "/api/chat/stream",
            headers={"Authorization": "Bearer user-foundry-token"},
            json={
                "text": "And for shoes?",
                "agent_version": "2",
                "agent_kind": "prompt",
                "previous_response_id": "resp-1",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(calls), 1)
        self.assertTrue(calls[0].url.path.endswith("/endpoint/protocols/openai/responses"))
        body = json.loads(calls[0].content)
        self.assertNotIn("agent_session_id", body)
        self.assertEqual(body["previous_response_id"], "resp-1")
        self.assertEqual(
            body["agent_reference"],
            {"type": "agent_reference", "name": "shopping-assistant-lab01", "version": "2"},
        )
        self.assertIn('"source": "Web search"', response.text)
        self.assertIn('"query": "return policy"', response.text)

    def test_prompt_agent_approval_needs_no_session(self):
        requests = []
        items = [
            {"type": "response.output_item.done", "item": {
                "type": "mcp_approval_request", "id": "mcpr-1", "name": "get_stock",
                "server_label": "toolbox", "arguments": '{"sku":"TENT-1"}',
            }},
            {"type": "response.completed", "response": {"id": "resp-3"}},
        ]

        def respond(request: httpx.Request) -> httpx.Response:
            requests.append(request)
            return httpx.Response(
                200, headers={"content-type": "text/event-stream"},
                content="\n\n".join(f"data: {json.dumps(item)}" for item in items),
            )

        client = TestClient(create_app(SETTINGS, httpx.MockTransport(respond)))
        response = client.post(
            "/api/chat/approve",
            headers={"Authorization": "Bearer user-foundry-token"},
            json={
                "agent_version": "2",
                "agent_kind": "prompt",
                "previous_response_id": "resp-1",
                "approval_request_id": "approval-1",
                "approve": True,
            },
        )
        self.assertEqual(response.status_code, 200)
        body = json.loads(requests[0].content)
        self.assertNotIn("agent_session_id", body)
        self.assertEqual(body["input"][0]["approve"], True)
        self.assertIn('"source": "MCP \\u00b7 toolbox"', response.text)
        self.assertIn('"actions": [{"name": "get_stock", "server_label": "toolbox"}]', response.text)

    def test_tool_event_keeps_arguments_and_result_expandable(self):
        payload = tool_payload(
            {
                "id": "tool-1",
                "name": "lookup_order",
                "arguments": '{"order_id":"ORD-1001"}',
                "output": '{"status":"shipped"}',
            },
            "completed",
        )
        self.assertEqual(payload["name"], "lookup_order")
        self.assertEqual(payload["status"], "completed")
        self.assertEqual(json.loads(payload["arguments"])["order_id"], "ORD-1001")
        self.assertEqual(json.loads(payload["result"])["status"], "shipped")

    def test_function_output_uses_call_id_and_preserves_empty_results(self):
        for output in (False, 0, "", [], {}, None):
            with self.subTest(output=output):
                payload = tool_payload(
                    {"id": "output-item", "call_id": "call-1", "output": output},
                    "completed",
                )
                self.assertEqual(payload["id"], "call-1")
                self.assertEqual(payload["result"], output)
                self.assertNotIn("arguments", payload)
                self.assertNotIn("name", payload)

    def test_tool_sources_follow_registered_workshop_namespaces(self):
        cases = {
            "inventory_api___findProducts": "Toolbox · API",
            "inventory___search_products": "Toolbox · MCP",
            "refund_policies___knowledge_base_retrieve": "Toolbox · Foundry IQ",
            "knowledge_base_retrieve": "Direct Foundry IQ",
            "search_outdoor_products": "Direct API",
            "get_product": "Direct MCP",
            "lookup_order": "Local function",
            "unregistered_tool": "Unknown source",
        }
        for name, source in cases.items():
            with self.subTest(name=name):
                self.assertEqual(tool_payload({"name": name}, "running")["source"], source)

        self.assertEqual(
            tool_payload({"type": "mcp_call", "server_label": "inventory"}, "running")["source"],
            "Direct MCP",
        )
        self.assertNotIn("source", tool_payload({"type": "function_call_output"}, "completed"))

    def test_chat_correlates_function_outputs_and_propagates_trace_context(self):
        seen = {}
        items = [
            {"type": "response.output_item.done", "item": {
                "type": "function_call", "id": "function-item", "call_id": "call-1",
                "name": "lookup_order", "arguments": '{"order_id":"ORD-1001"}', "status": "completed",
            }},
            {"type": "response.output_item.done", "item": {
                "type": "function_call_output", "id": "output-item", "call_id": "call-1",
                "output": '{"status":"found","amount_paid":69}',
            }},
            {"type": "response.completed", "response": {"id": "resp-tools"}},
        ]

        def respond(request: httpx.Request) -> httpx.Response:
            seen["traceparent"] = request.headers.get("traceparent")
            return httpx.Response(
                200, headers={"content-type": "text/event-stream"},
                content="\n\n".join(f"data: {json.dumps(item)}" for item in items),
            )

        client = TestClient(create_app(SETTINGS, httpx.MockTransport(respond)))
        response = client.post(
            "/api/chat/stream", headers={"Authorization": "Bearer user-foundry-token"},
            json={"text": "Look up ORD-1001", "agent_version": "4", "session_id": "session-1"},
        )
        events = [
            (frame.splitlines()[0][7:], json.loads(frame.splitlines()[1][6:]))
            for frame in response.text.strip().split("\n\n")
        ]
        tools = [value for name, value in events if name == "tool"]
        self.assertEqual(len(tools), 2)
        self.assertEqual([tool["id"] for tool in tools], ["call-1", "call-1"])
        self.assertEqual(tools[0]["source"], "Local function")
        self.assertEqual(tools[0]["status"], "running")
        self.assertEqual(json.loads(tools[1]["result"])["amount_paid"], 69)
        trace = next(value["traceId"] for name, value in events if name == "trace")
        self.assertRegex(trace, r"^[0-9a-f]{32}$")
        self.assertRegex(seen["traceparent"], rf"^00-{trace}-[0-9a-f]{{16}}-01$")
        self.assertEqual(events[-1][0], "done")

    def test_bearer_parser_rejects_non_bearer_headers(self):
        with self.assertRaises(HTTPException):
            require_bearer_token("Basic dXNlcg==")

    def test_event_stream_escapes_payload_as_json(self):
        event = event_stream("text", {"content": "a\nb"})
        self.assertTrue(event.startswith("event: text\n"))
        self.assertIn('"content": "a\\nb"', event)


    def test_annotation_is_saved_on_the_agent_span_as_the_signed_in_user(self):
        calls: list[httpx.Request] = []
        client = TestClient(create_app(SETTINGS, annotation_transport(calls, [["span-1", "shopping-assistant-lab01"]])))
        response = client.post(
            "/api/annotations",
            headers=ANNOTATION_HEADERS,
            json={
                "trace_id": TRACE_ID,
                "agent_version": "4",
                "good": False,
                "tags": {"Failure category": "tool use", "custom": ""},
                "comment": "Skipped the stock check.",
            },
        )
        self.assertEqual(response.status_code, 200, response.text)
        connections, query, track = calls
        self.assertEqual(connections.headers["authorization"], "Bearer foundry-token")
        self.assertEqual(query.headers["authorization"], "Bearer logs-token")
        kql = json.loads(query.content)["query"]
        self.assertIn(TRACE_ID, kql)
        self.assertIn("union requests, dependencies", kql)
        self.assertIn("name startswith 'invoke_agent '", kql)
        self.assertEqual(str(track.url), "https://ingest.example/v2.1/track")
        self.assertEqual(track.headers["authorization"], "Bearer monitor-token")
        [envelope] = json.loads(track.content)
        self.assertEqual(envelope["tags"], {"ai.operation.id": TRACE_ID, "ai.operation.parentId": "span-1"})
        data = envelope["data"]["baseData"]
        self.assertEqual(data["name"], "gen_ai.evaluation.result")
        properties = data["properties"]
        self.assertEqual(properties["gen_ai.evaluation.score.label"], "fail")
        self.assertEqual(properties["microsoft.gen_ai.human_evaluation.source"], "builder")
        self.assertEqual(json.loads(properties["microsoft.gen_ai.human_evaluation.tags"]), ["Failure category:tool use"])
        internal = json.loads(properties["internal_properties"])
        self.assertEqual(internal["gen_ai.agent.version"], "4")
        self.assertEqual(internal["gen_ai.evaluation.level"], "turn")

    def test_annotation_reports_a_trace_that_is_not_ingested_yet(self):
        calls: list[httpx.Request] = []
        client = TestClient(create_app(SETTINGS, annotation_transport(calls, [])))
        response = client.post(
            "/api/annotations",
            headers=ANNOTATION_HEADERS,
            json={"trace_id": TRACE_ID, "agent_version": "4", "good": True},
        )
        self.assertEqual(response.status_code, 404)
        self.assertIn("try again", response.json()["detail"])
        self.assertEqual(len(calls), 2)

    def test_cors_allowlist_matches_http_default_and_https_origin(self):
        self.assertEqual(
            cors_origins_for("http://localhost:5173/"),
            ["http://localhost:5173", "http://127.0.0.1:5173"],
        )
        self.assertEqual(
            cors_origins_for("https://localhost:5173/"),
            ["https://localhost:5173", "https://127.0.0.1:5173"],
        )

        http_client = TestClient(create_app(SETTINGS))
        allowed_http = http_client.get(
            "/api/health", headers={"Origin": "http://localhost:5173"}
        )
        self.assertEqual(
            allowed_http.headers.get("access-control-allow-origin"),
            "http://localhost:5173",
        )
        blocked_https = http_client.get(
            "/api/health", headers={"Origin": "https://localhost:5173"}
        )
        self.assertIsNone(blocked_https.headers.get("access-control-allow-origin"))

        https_settings = Settings(
            project_endpoint=SETTINGS.project_endpoint,
            agent_name=SETTINGS.agent_name,
            webchat_origin="https://localhost:5173",
        )
        https_client = TestClient(create_app(https_settings))
        allowed_https = https_client.get(
            "/api/health", headers={"Origin": "https://localhost:5173"}
        )
        self.assertEqual(
            allowed_https.headers.get("access-control-allow-origin"),
            "https://localhost:5173",
        )
        allowed_https_loopback = https_client.get(
            "/api/health", headers={"Origin": "https://127.0.0.1:5173"}
        )
        self.assertEqual(
            allowed_https_loopback.headers.get("access-control-allow-origin"),
            "https://127.0.0.1:5173",
        )
        blocked_http = https_client.get(
            "/api/health", headers={"Origin": "http://localhost:5173"}
        )
        self.assertIsNone(blocked_http.headers.get("access-control-allow-origin"))

    def test_approval_actions_falls_back_to_item_name_without_dict_arguments(self):
        for item in (
            {"name": "list_catalog", "server_label": "inventory"},
            {"name": "list_catalog", "server_label": "inventory", "arguments": None},
            {"name": "list_catalog", "server_label": "inventory", "arguments": ""},
            {"name": "list_catalog", "server_label": "inventory", "arguments": "not-json"},
        ):
            with self.subTest(item=item):
                self.assertEqual(
                    approval_actions(item),
                    [{"name": "list_catalog", "server_label": "inventory"}],
                )
        self.assertEqual(approval_actions({"arguments": ""}), [])

    def test_normalize_webchat_origin_rejects_non_local_origins(self):
        for bad in (
            "https://example.com",
            "ftp://localhost:5173",
            "http://localhost:5173/path",
            "http://localhost:5173?x=1",
        ):
            with self.subTest(bad=bad):
                with self.assertRaises(RuntimeError):
                    normalize_webchat_origin(bad)


if __name__ == "__main__":
    unittest.main()
