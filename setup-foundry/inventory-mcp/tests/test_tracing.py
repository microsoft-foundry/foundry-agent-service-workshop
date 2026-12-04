import pytest
from mcp import Client
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import SpanKind, StatusCode

pytestmark = pytest.mark.anyio


@pytest.mark.parametrize(
    ("tool", "arguments", "is_error"),
    [
        ("get_stock", {"sku": "SA-0001-INK-M"}, False),
        ("search_products", {"query": "tee"}, False),
        ("get_stock", {"sku": " "}, True),
    ],
)
async def test_tool_spans_are_exported_in_the_callers_trace(
    client: Client,
    telemetry: tuple[TracerProvider, InMemorySpanExporter],
    tool: str,
    arguments: dict[str, str],
    is_error: bool,
) -> None:
    provider, exporter = telemetry
    with trace.get_tracer("test-agent").start_as_current_span(
        "agent-request"
    ) as caller:
        result = await client.call_tool(tool, arguments)
        caller_context = caller.get_span_context()
    provider.force_flush()

    spans = [
        span
        for span in exporter.get_finished_spans()
        if span.kind == SpanKind.SERVER
        and span.name == f"tools/call {tool}"
        and span.context is not None
        and span.context.trace_id == caller_context.trace_id
    ]
    assert result.is_error is is_error
    assert len(spans) == 1
    span = spans[0]
    assert span.parent is not None
    assert span.attributes is not None
    assert span.attributes["gen_ai.operation.name"] == "execute_tool"
    assert span.attributes["gen_ai.tool.name"] == tool
    assert (span.status.status_code == StatusCode.ERROR) is is_error
