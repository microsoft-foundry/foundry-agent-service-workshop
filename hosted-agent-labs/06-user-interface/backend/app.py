"""Local API that forwards the signed-in user's Foundry token to their agent."""

import json
import os
import re
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal
from urllib.parse import quote, urlsplit
from uuid import uuid4

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

LAB_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(LAB_ROOT / ".env")
DEFAULT_WEBCHAT_ORIGIN = "http://localhost:5173"
LOCAL_WEBCHAT_HOSTS = {"localhost", "127.0.0.1"}


def normalize_webchat_origin(raw: str | None) -> str:
    value = (raw or "").strip().rstrip("/") or DEFAULT_WEBCHAT_ORIGIN
    parsed = urlsplit(value)
    if (
        parsed.scheme not in {"http", "https"}
        or parsed.hostname not in LOCAL_WEBCHAT_HOSTS
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path not in {"", "/"}
        or parsed.query
        or parsed.fragment
    ):
        raise RuntimeError(
            "WEBCHAT_ORIGIN must be a local http:// or https:// localhost origin "
            "(for example http://localhost:5173 or https://localhost:5173)."
        )
    try:
        port = parsed.port
    except ValueError as error:
        raise RuntimeError("WEBCHAT_ORIGIN has an invalid port.") from error
    host = parsed.hostname
    netloc = f"{host}:{port}" if port is not None else host
    return f"{parsed.scheme}://{netloc}"


def cors_origins_for(origin: str) -> list[str]:
    normalized = normalize_webchat_origin(origin)
    parsed = urlsplit(normalized)
    sibling_host = "127.0.0.1" if parsed.hostname == "localhost" else "localhost"
    sibling_netloc = f"{sibling_host}:{parsed.port}" if parsed.port is not None else sibling_host
    return [normalized, f"{parsed.scheme}://{sibling_netloc}"]


@dataclass(frozen=True)
class Settings:
    project_endpoint: str
    agent_name: str
    webchat_origin: str = DEFAULT_WEBCHAT_ORIGIN

    @classmethod
    def from_environment(cls) -> "Settings":
        endpoint = os.environ.get("FOUNDRY_PROJECT_ENDPOINT", "").strip().rstrip("/")
        agent_name = os.environ.get("FOUNDRY_AGENT_NAME", "").strip()
        webchat_origin = normalize_webchat_origin(os.environ.get("WEBCHAT_ORIGIN"))
        if not endpoint:
            raise RuntimeError("FOUNDRY_PROJECT_ENDPOINT is missing from the web chat .env file.")
        if not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?", agent_name):
            raise RuntimeError("FOUNDRY_AGENT_NAME is missing or invalid in the web chat .env file.")
        return cls(
            project_endpoint=endpoint,
            agent_name=agent_name,
            webchat_origin=webchat_origin,
        )


AgentKind = Literal["hosted", "prompt"]


class ChatRequest(BaseModel):
    text: str = Field(min_length=1, max_length=8000)
    agent_version: str = Field(min_length=1, max_length=32)
    agent_kind: AgentKind = "hosted"
    session_id: str | None = None
    previous_response_id: str | None = None


class ApprovalRequest(BaseModel):
    agent_version: str = Field(min_length=1, max_length=32)
    agent_kind: AgentKind = "hosted"
    # Prompt agents have no hosted session; they continue from previous_response_id.
    session_id: str | None = Field(default=None, min_length=1)
    previous_response_id: str = Field(min_length=1)
    approval_request_id: str = Field(min_length=1)
    approve: bool


class AnnotationRequest(BaseModel):
    trace_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    agent_version: str = Field(min_length=1, max_length=32)
    good: bool
    tags: dict[str, str] = Field(default_factory=dict, max_length=10)
    comment: str = Field(default="", max_length=2000)


def event_stream(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=True)}\n\n"


def agent_url(settings: Settings, suffix: str) -> str:
    return f"{settings.project_endpoint}/agents/{quote(settings.agent_name, safe='')}/{suffix}"


def require_bearer_token(authorization: str | None) -> str:
    scheme, separator, token = (authorization or "").partition(" ")
    if not separator or scheme.lower() != "bearer" or not token.strip():
        raise HTTPException(status_code=401, detail="Sign in with your workshop Entra account.")
    return token.strip()


TOOLBOX_SOURCES = {
    "inventory_api": "Toolbox · API",
    "inventory": "Toolbox · MCP",
    "refund_policies": "Toolbox · Foundry IQ",
}

DIRECT_TOOL_SOURCES = {
    "lookup_order": "Local function",
    "create_return": "Local function",
    "knowledge_base_retrieve": "Direct Foundry IQ",
    "search_outdoor_products": "Direct API",
    "get_outdoor_product": "Direct API",
    "search_products": "Direct MCP",
    "get_product": "Direct MCP",
    "get_stock": "Direct MCP",
    "list_locations": "Direct MCP",
    "web_search": "Toolbox · Web search",
}


# Built-in tools that a prompt agent runs on the server report their own item type.
BUILT_IN_TOOL_SOURCES = {
    "web_search_call": "Web search",
    "openapi_call": "OpenAPI",
    "file_search_call": "File search",
}

TOOL_ITEM_TYPES = {
    "mcp_call",
    "function_call",
    "function_call_output",
    "tool_call",
    *BUILT_IN_TOOL_SOURCES,
}


def tool_source(item: dict[str, Any], agent_kind: AgentKind = "hosted") -> str | None:
    item_type = item.get("type")
    if item_type in BUILT_IN_TOOL_SOURCES:
        return BUILT_IN_TOOL_SOURCES[item_type]
    if agent_kind == "prompt" and item_type in {"mcp_call", "mcp_approval_request"}:
        label = item.get("server_label")
        return f"MCP · {label}" if label else "MCP"
    if item_type == "mcp_call":
        return "Direct MCP"

    name = item.get("name")
    if not isinstance(name, str) or not name:
        return None

    namespace, separator, _tool_name = name.partition("___")
    if separator and namespace in TOOLBOX_SOURCES:
        return TOOLBOX_SOURCES[namespace]
    return DIRECT_TOOL_SOURCES.get(name, "Unknown source")


def tool_payload(item: dict[str, Any], status: str, agent_kind: AgentKind = "hosted") -> dict[str, Any]:
    payload = {
        "id": item.get("call_id") or item.get("id") or item.get("name") or "tool",
        "status": status,
    }
    source = tool_source(item, agent_kind)
    if source is not None:
        payload["source"] = source
    for field in ("name", "arguments"):
        if field in item:
            payload[field] = item[field]
    if "name" not in payload and item.get("type") in BUILT_IN_TOOL_SOURCES:
        payload["name"] = BUILT_IN_TOOL_SOURCES[item["type"]]
    if "arguments" not in payload and "action" in item:
        payload["arguments"] = item["action"]
    if "output" in item:
        payload["result"] = item["output"]
    elif "result" in item:
        payload["result"] = item["result"]
    return payload


async def response_data(response: httpx.Response) -> AsyncIterator[str]:
    lines: list[str] = []
    async for line in response.aiter_lines():
        if line.startswith("data:"):
            lines.append(line[5:].strip())
        elif not line and lines:
            yield "\n".join(lines)
            lines.clear()
    if lines:
        yield "\n".join(lines)


def approval_actions(item: dict[str, Any]) -> list[dict[str, Any]]:
    arguments = item.get("arguments")
    if isinstance(arguments, str):
        try:
            arguments = json.loads(arguments)
        except json.JSONDecodeError:
            arguments = None
    actions: list[dict[str, Any]] = []
    if isinstance(arguments, dict):
        value = arguments.get("value", arguments)
        raw_actions = value.get("action_requests", []) if isinstance(value, dict) else []
        actions = [action for action in raw_actions if isinstance(action, dict)]
    if not actions and item.get("name"):
        # A prompt agent asks to approve one MCP tool call at a time.
        actions = [{"name": item["name"], "server_label": item.get("server_label")}]
    return actions


async def stream_agent_response(
    settings: Settings,
    transport: httpx.AsyncBaseTransport | None,
    token: str,
    version: str,
    session_id: str | None,
    previous_response_id: str | None,
    user_text: str | None = None,
    approval: ApprovalRequest | None = None,
    agent_kind: AgentKind = "hosted",
) -> AsyncIterator[str]:
    async with httpx.AsyncClient(transport=transport, timeout=None) as client:
        # Hosted agents run in a session bound to one version. Prompt agents don't
        # use sessions, so each request names the version with agent_reference.
        if agent_kind == "hosted" and session_id is None:
            try:
                session_response = await client.post(
                    agent_url(settings, "endpoint/sessions"),
                    params={"api-version": "v1"},
                    headers={"Authorization": f"Bearer {token}"},
                    json={
                        "version_indicator": {
                            "type": "version_ref",
                            "agent_version": version,
                        }
                    },
                )
            except httpx.HTTPError as error:
                yield event_stream(
                    "error",
                    {"message": f"Could not start a Foundry session ({type(error).__name__})."},
                )
                return
            if session_response.is_error:
                yield event_stream(
                    "error",
                    {"message": f"Could not start a session (HTTP {session_response.status_code})."},
                )
                return
            try:
                session_body = session_response.json()
            except ValueError:
                yield event_stream("error", {"message": "Foundry returned an invalid session response."})
                return
            session_id = session_body.get("agent_session_id")
            if not session_id:
                yield event_stream("error", {"message": "Foundry did not return a session ID."})
                return
            yield event_stream("session", {"sessionId": session_id, "agentVersion": version})

        payload: dict[str, Any] = {"stream": True}
        if approval is None:
            payload["input"] = user_text
        else:
            payload["input"] = [
                {
                    "type": "mcp_approval_response",
                    "approval_request_id": approval.approval_request_id,
                    "approve": approval.approve,
                }
            ]
        if agent_kind == "hosted":
            payload["agent_session_id"] = session_id
        else:
            payload["agent_reference"] = {
                "type": "agent_reference",
                "name": settings.agent_name,
                "version": version,
            }
        if previous_response_id:
            payload["previous_response_id"] = previous_response_id

        trace_id = uuid4().hex
        traceparent = f"00-{trace_id}-{uuid4().hex[:16]}-01"
        try:
            async with client.stream(
                "POST",
                agent_url(settings, "endpoint/protocols/openai/responses"),
                params={"api-version": "v1"},
                headers={
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "application/json",
                    "Accept": "text/event-stream",
                    "traceparent": traceparent,
                },
                json=payload,
            ) as response:
                if response.is_error:
                    yield event_stream(
                        "error",
                        {"message": f"Foundry rejected the request (HTTP {response.status_code})."},
                    )
                    return

                yield event_stream("trace", {"traceId": trace_id})
                pending_approvals: list[tuple[str, list[dict[str, Any]]]] = []
                response_id: str | None = None
                async for raw in response_data(response):
                    if raw == "[DONE]":
                        continue
                    try:
                        item_event = json.loads(raw)
                    except json.JSONDecodeError:
                        yield event_stream("error", {"message": "Foundry returned an invalid stream event."})
                        return
                    if not isinstance(item_event, dict):
                        yield event_stream("error", {"message": "Foundry returned an invalid stream event."})
                        return
                    event_type = item_event.get("type")
                    if event_type == "response.output_text.delta":
                        yield event_stream("text", {"content": item_event.get("delta", "")})
                    elif event_type in {"response.output_item.added", "response.output_item.done"}:
                        item = item_event.get("item")
                        if not isinstance(item, dict):
                            continue
                        item_type = item.get("type")
                        if item_type == "mcp_approval_request":
                            request_id = item.get("id")
                            if request_id:
                                pending_approvals.append((request_id, approval_actions(item)))
                                yield event_stream(
                                    "tool",
                                    tool_payload(item, "waiting for your approval", agent_kind),
                                )
                        elif item_type in TOOL_ITEM_TYPES:
                            status = (
                                "running"
                                if event_type == "response.output_item.added"
                                else "completed"
                            )
                            status = item.get("status") or status
                            if item_type == "function_call" and status == "completed" and "output" not in item:
                                status = "running"
                            yield event_stream("tool", tool_payload(item, status, agent_kind))
                    elif event_type == "response.completed":
                        result = item_event.get("response", {})
                        response_id = result.get("id")
                        for item in result.get("output", []):
                            if isinstance(item, dict) and item.get("type") in {"function_call_output", "mcp_call"}:
                                yield event_stream(
                                    "tool",
                                    tool_payload(item, item.get("status") or "completed", agent_kind),
                                )
                        for request_id, actions in pending_approvals:
                            yield event_stream(
                                "approval_required",
                                {
                                    "approvalRequestId": request_id,
                                    "responseId": response_id,
                                    "sessionId": session_id,
                                    "agentVersion": version,
                                    "actions": actions,
                                },
                            )
                        yield event_stream(
                            "done",
                            {
                                "responseId": response_id,
                                "sessionId": session_id,
                                "agentVersion": version,
                            },
                        )
        except httpx.HTTPError as error:
            yield event_stream(
                "error",
                {"message": f"Could not reach Foundry ({type(error).__name__}). Check the endpoint and retry."},
            )


async def annotate_trace(
    settings: Settings,
    transport: httpx.AsyncBaseTransport | None,
    foundry_token: str,
    log_analytics_token: str,
    monitor_token: str,
    request: AnnotationRequest,
) -> dict[str, str]:
    """Save a review with the same event shape as Lab 02's annotate_trace.py, as the signed-in user."""
    async with httpx.AsyncClient(transport=transport, timeout=30) as client:
        # The project's default Application Insights connection says where traces live.
        response = await client.get(
            f"{settings.project_endpoint}/connections",
            params={"api-version": "v1", "connectionType": "AppInsights", "defaultConnection": "true"},
            headers={"Authorization": f"Bearer {foundry_token}"},
        )
        if response.is_error:
            raise HTTPException(response.status_code, f"Could not read the project's tracing connection (HTTP {response.status_code}).")
        connections = response.json().get("value", [])
        if not connections:
            raise HTTPException(404, "The Foundry project has no Application Insights connection.")
        app_insights_id = connections[0]["target"]
        connection_string = connections[0].get("metadata", {}).get("ApplicationInsightsConnectionString", "")
        parts = dict(part.split("=", 1) for part in connection_string.split(";") if "=" in part)
        if "InstrumentationKey" not in parts or "IngestionEndpoint" not in parts:
            raise HTTPException(502, "The tracing connection has no usable Application Insights connection string.")

        # Find the agent span that holds the response you reviewed. A hosted agent
        # records it as the request "invoke_agent"; a prompt agent records it as the
        # dependency "invoke_agent <name>:<version>".
        query = f"""union requests, dependencies
| where operation_Id == '{request.trace_id}'
| where name == 'invoke_agent' or name startswith 'invoke_agent '
| order by itemType desc
| project id, agent = tostring(customDimensions['gen_ai.agent.name'])
| take 1"""
        response = await client.post(
            f"https://api.loganalytics.io/v1{app_insights_id}/query",
            headers={"Authorization": f"Bearer {log_analytics_token}"},
            json={"query": query, "timespan": "P7D"},
        )
        if response.is_error:
            raise HTTPException(response.status_code, f"Could not query the trace (HTTP {response.status_code}).")
        rows = response.json()["tables"][0]["rows"]
        if not rows:
            raise HTTPException(404, "The trace isn't in Application Insights yet. Wait a minute and try again.")
        span_id, agent_name = rows[0]

        passed = request.good
        # The Foundry portal stores tags as one JSON list of "Category:Value" strings.
        tags = [f"{category.strip()}:{value.strip()}" for category, value in request.tags.items() if category.strip() and value.strip()]
        properties = {
            "gen_ai.evaluation.name": "task_completion",
            "gen_ai.evaluation.score.value": "1.0" if passed else "0.0",
            "gen_ai.evaluation.score.label": "pass" if passed else "fail",
            "gen_ai.evaluation.explanation": request.comment,
            "gen_ai.agent.name": agent_name,
            "microsoft.gen_ai.human_evaluation.source": "builder",
            "microsoft.gen_ai.evaluation.actor.type": "human",
            "microsoft.gen_ai.human_evaluation.id": str(uuid4()),
            "microsoft.gen_ai.human_evaluation.tags": json.dumps(tags),
            "internal_properties": json.dumps({
                "gen_ai.evaluation.level": "turn",
                "gen_ai.evaluation.type": "boolean",
                "gen_ai.evaluation.min_value": "0.0",
                "gen_ai.evaluation.max_value": "1.0",
                "gen_ai.evaluation.threshold": "1.0",
                "gen_ai.evaluation.desirable_direction": "increase",
                "gen_ai.agent.version": request.agent_version,
            }),
        }

        # Attach the review to the agent span so it shows on that trace.
        envelope = {
            "name": "Microsoft.ApplicationInsights.Event",
            "time": datetime.now(timezone.utc).isoformat(),
            "iKey": parts["InstrumentationKey"],
            "tags": {"ai.operation.id": request.trace_id, "ai.operation.parentId": span_id},
            "data": {
                "baseType": "EventData",
                "baseData": {"ver": 2, "name": "gen_ai.evaluation.result", "properties": properties},
            },
        }
        response = await client.post(
            f"{parts['IngestionEndpoint'].rstrip('/')}/v2.1/track",
            headers={"Authorization": f"Bearer {monitor_token}"},
            json=[envelope],
        )
        if response.is_error or response.json().get("itemsAccepted") != 1:
            raise HTTPException(502, f"Application Insights rejected the annotation (HTTP {response.status_code}).")
    return {"traceId": request.trace_id, "agent": agent_name}


def create_app(
    settings: Settings | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> FastAPI:
    app = FastAPI(title="Foundry workshop chat")
    app.state.settings = settings
    app.state.transport = transport
    origin = (
        settings.webchat_origin
        if settings is not None
        else normalize_webchat_origin(os.environ.get("WEBCHAT_ORIGIN"))
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins_for(origin),
        allow_methods=["GET", "POST"],
        allow_headers=["Authorization", "Content-Type", "X-Log-Analytics-Token", "X-Azure-Monitor-Token"],
    )

    def configured_settings() -> Settings:
        return app.state.settings or Settings.from_environment()

    @app.get("/api/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/versions")
    async def versions(authorization: str | None = Header(default=None)) -> dict[str, Any]:
        token = require_bearer_token(authorization)
        settings_value = configured_settings()
        try:
            async with httpx.AsyncClient(transport=app.state.transport, timeout=30) as client:
                response = await client.get(
                    agent_url(settings_value, "versions"),
                    params={"api-version": "v1", "order": "desc"},
                    headers={"Authorization": f"Bearer {token}"},
                )
        except httpx.HTTPError as error:
            raise HTTPException(
                status_code=502,
                detail=f"Could not reach Foundry ({type(error).__name__}). Check the endpoint and retry.",
            ) from error
        if response.is_error:
            raise HTTPException(
                status_code=response.status_code,
                detail=f"Foundry could not list agent versions (HTTP {response.status_code}).",
            )
        try:
            body = response.json()
        except ValueError as error:
            raise HTTPException(
                status_code=502,
                detail="Foundry returned an invalid agent versions response.",
            ) from error
        items = body.get("data", []) if isinstance(body, dict) else []
        versions_data = [
            {
                "version": str(item.get("version", "")),
                "status": item.get("status", "unknown"),
                "kind": "prompt" if (item.get("definition") or {}).get("kind") == "prompt" else "hosted",
            }
            for item in items
            if isinstance(item, dict) and item.get("version")
        ]
        return {"versions": versions_data}

    @app.post("/api/chat/stream")
    async def chat_stream(
        request: ChatRequest,
        authorization: str | None = Header(default=None),
    ) -> StreamingResponse:
        token = require_bearer_token(authorization)
        return StreamingResponse(
            stream_agent_response(
                configured_settings(),
                app.state.transport,
                token,
                request.agent_version,
                request.session_id,
                request.previous_response_id,
                user_text=request.text,
                agent_kind=request.agent_kind,
            ),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    @app.post("/api/chat/approve")
    async def approve(
        request: ApprovalRequest,
        authorization: str | None = Header(default=None),
    ) -> StreamingResponse:
        token = require_bearer_token(authorization)
        return StreamingResponse(
            stream_agent_response(
                configured_settings(),
                app.state.transport,
                token,
                request.agent_version,
                request.session_id,
                request.previous_response_id,
                approval=request,
                agent_kind=request.agent_kind,
            ),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    @app.post("/api/annotations")
    async def annotations(
        request: AnnotationRequest,
        authorization: str | None = Header(default=None),
        x_log_analytics_token: str | None = Header(default=None),
        x_azure_monitor_token: str | None = Header(default=None),
    ) -> dict[str, str]:
        foundry_token = require_bearer_token(authorization)
        if not x_log_analytics_token or not x_azure_monitor_token:
            raise HTTPException(401, "Sign in again so the app can read and annotate traces.")
        try:
            return await annotate_trace(
                configured_settings(),
                app.state.transport,
                foundry_token,
                x_log_analytics_token,
                x_azure_monitor_token,
                request,
            )
        except httpx.HTTPError as error:
            raise HTTPException(502, f"Could not save the annotation ({type(error).__name__}).") from error

    return app


app = create_app()
