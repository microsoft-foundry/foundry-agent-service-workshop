import socket
from collections.abc import AsyncIterator, Iterator

import anyio
import pytest
import uvicorn
from mcp import Client
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from inventory_mcp.server import create_app
from inventory_mcp.telemetry import configure_tracing


@pytest.fixture(scope="session", autouse=True)
def telemetry() -> Iterator[tuple[TracerProvider, InMemorySpanExporter]]:
    exporter = InMemorySpanExporter()
    provider = configure_tracing(exporter)
    yield provider, exporter
    provider.shutdown()


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
async def server_url() -> AsyncIterator[str]:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        url = f"http://127.0.0.1:{listener.getsockname()[1]}"
        server = uvicorn.Server(
            uvicorn.Config(
                create_app(public_base_url=url), log_level="warning", lifespan="on"
            )
        )
        async with anyio.create_task_group() as tasks:
            tasks.start_soon(server.serve, [listener])
            try:
                with anyio.fail_after(10):
                    while not server.started:
                        await anyio.sleep(0.01)
                yield url
            finally:
                server.should_exit = True


@pytest.fixture
async def client(server_url: str) -> AsyncIterator[Client]:
    async with Client(f"{server_url}/mcp") as connected:
        yield connected
