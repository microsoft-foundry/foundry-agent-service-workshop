import base64
import http.client
import json
import os
import shutil
import socket
import subprocess
import tempfile
import time
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SERVER = ROOT / "setup-foundry" / "inventory-mcp"
DATA = ROOT / "data" / "synthetic" / "records" / "inventory"
LAUNCHER = ROOT / "setup-foundry" / "inventory-mcp" / "launch.py"
PYTHON = SERVER / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


class InventoryMcpPackageTests(unittest.TestCase):
    def test_remote_build_context_is_a_fixed_asset_allowlist(self):
        rules = (LAUNCHER.parent / "Dockerfile.dockerignore").read_text().splitlines()
        self.assertEqual(rules[0], "**")
        allowed = {rule[1:] for rule in rules[1:] if rule.startswith("!")}
        self.assertEqual(len(allowed), len(rules) - 1)
        self.assertTrue(all(not any(char in name for char in "*?[") for name in allowed))
        server = SERVER.relative_to(ROOT).as_posix()
        required = {
            "setup-foundry/inventory-mcp/Dockerfile",
            "setup-foundry/inventory-mcp/Dockerfile.dockerignore",
            "setup-foundry/inventory-mcp/launch.py",
            f"{server}/pyproject.toml",
            f"{server}/uv.lock",
            *(
                f"{server}/inventory_mcp/{path.name}"
                for path in (SERVER / "inventory_mcp").iterdir()
                if path.is_file() and path.suffix == ".py"
            ),
            f"{DATA.relative_to(ROOT).as_posix()}/products.json",
            f"{DATA.relative_to(ROOT).as_posix()}/locations.json",
            f"{DATA.relative_to(ROOT).as_posix()}/stock.json",
            f"{DATA.relative_to(ROOT).as_posix()}/images",
        }
        self.assertEqual(allowed, required)

    def test_remote_build_dockerfile_sources_exist(self):
        for line in (LAUNCHER.parent / "Dockerfile").read_text().splitlines():
            if not line.startswith("COPY ") or line.startswith("COPY --from="):
                continue
            for source in line.split()[1:-1]:
                with self.subTest(source=source):
                    self.assertTrue((ROOT / source).exists(), source)

    def test_packaged_server_serves_public_host_and_rejects_untrusted_host(self):
        if not PYTHON.exists():
            self.skipTest("Run uv sync --locked in the inventory MCP server project first")
        with tempfile.TemporaryDirectory() as directory:
            package = Path(directory)
            shutil.copytree(
                SERVER / "inventory_mcp",
                package / "inventory_mcp",
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
            )
            shutil.copy2(LAUNCHER, package / "launch.py")
            with socket.socket() as listener:
                listener.bind(("127.0.0.1", 0))
                port = listener.getsockname()[1]
            process = subprocess.Popen(
                [str(PYTHON), str(package / "launch.py")],
                cwd=package,
                env={
                    **os.environ,
                    "PYTHONPATH": str(package),
                    "INVENTORY_DATA_DIR": str(DATA),
                    "CONTAINER_APP_NAME": "inventory-mcp",
                    "CONTAINER_APP_ENV_DNS_SUFFIX": "example.invalid",
                    "PORT": str(port),
                    "OTEL_TRACES_EXPORTER": "none",
                },
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            try:
                deadline = time.monotonic() + 15
                while True:
                    try:
                        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=1)
                        connection.request("GET", "/health")
                        response = connection.getresponse()
                        health = response.read()
                        connection.close()
                        if response.status == 200:
                            break
                    except OSError:
                        pass
                    if process.poll() is not None or time.monotonic() >= deadline:
                        self.fail("Packaged MCP server did not start")
                    time.sleep(0.1)
                self.assertEqual(json.loads(health), {"status": "ok"})

                # Container Apps auth adds this header after it validates the token.
                principal = base64.b64encode(json.dumps({
                    "claims": [{"typ": "roles", "val": "Inventory.Read"}],
                }).encode()).decode()

                def call(host, name="get_stock", arguments=None, authorized=True):
                    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                    connection.request(
                        "POST",
                        "/mcp",
                        body=json.dumps({
                            "jsonrpc": "2.0",
                            "id": 1,
                            "method": "tools/call",
                            "params": {
                                "name": name,
                                "arguments": arguments or {
                                    "sku": "SA-0001-INK-M",
                                    "location_id": "SA-LOC-0001",
                                },
                            },
                        }),
                        headers={
                            "Host": host,
                            "Content-Type": "application/json",
                            "Accept": "application/json, text/event-stream",
                            "Mcp-Protocol-Version": "2025-11-25",
                            **({"X-MS-CLIENT-PRINCIPAL": principal} if authorized else {}),
                        },
                    )
                    response = connection.getresponse()
                    result = response.status, response.read()
                    connection.close()
                    return result

                status, body = call("inventory-mcp.example.invalid")
                self.assertEqual(status, 200)
                record = json.loads(body)["result"]["structuredContent"]
                self.assertEqual(record["sku"], "SA-0001-INK-M")
                self.assertEqual(record["locations"][0]["quantity_available"], 33)
                status, body = call(
                    "inventory-mcp.example.invalid",
                    "get_product",
                    {"product_id": "SA-PROD-0001"},
                )
                self.assertEqual(status, 200)
                product = json.loads(body)["result"]["structuredContent"]["product"]
                self.assertEqual(
                    product["image_url"],
                    "https://inventory-mcp.example.invalid/images/SA-PROD-0001.webp",
                )
                self.assertNotEqual(call("untrusted.example.invalid")[0], 200)
                self.assertEqual(
                    call("inventory-mcp.example.invalid", authorized=False)[0], 403
                )
            finally:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()


if __name__ == "__main__":
    unittest.main()
