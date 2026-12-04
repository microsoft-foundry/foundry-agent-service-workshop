import os
import sys

from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import (
    BatchSpanProcessor,
    ConsoleSpanExporter,
    SpanExporter,
)


def configure_tracing(exporter: SpanExporter | None = None) -> TracerProvider:
    provider = TracerProvider(
        resource=Resource.create(
            {"service.name": os.getenv("OTEL_SERVICE_NAME", "workshop-inventory-mcp")}
        )
    )
    if exporter is None:
        selected = os.getenv("OTEL_TRACES_EXPORTER", "console")
        if selected == "console":
            exporter = ConsoleSpanExporter(out=sys.stderr)
        elif selected == "otlp":
            exporter = OTLPSpanExporter()
        elif selected != "none":
            raise ValueError("OTEL_TRACES_EXPORTER must be console, otlp, or none")
    if exporter is not None:
        provider.add_span_processor(BatchSpanProcessor(exporter))
    trace.set_tracer_provider(provider)
    return provider
