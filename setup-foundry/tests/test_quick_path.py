import contextlib
import copy
import http.client
import http.server
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
from argparse import Namespace
from pathlib import Path
from unittest import mock
from urllib.error import HTTPError
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import hooks
import setup_foundry.shared as shared
from setup_foundry.shared import (
    chat_model_options,
    embedding_model_options,
    monitoring_names,
    quick_account_name,
    quick_owner_token,
    quick_project_name,
    quick_resource_group,
    search_name,
)

HOOK = Path(__file__).resolve().parents[1] / "hooks.py"
SUBSCRIPTION = "00000000-0000-0000-0000-000000000001"
PRINCIPAL_ID = "00000000-0000-0000-0000-000000000003"
OWNER_TOKEN = (
    f"workshop-{SUBSCRIPTION.replace('-', '')[:24]}-workshop-test-"
    f"{PRINCIPAL_ID.replace('-', '')[:8]}"
)


def catalog_entry(name, version, chat=True, skus=("GlobalStandard",)):
    return {
        "model": {
            "name": name,
            "version": version,
            "format": "OpenAI",
            "capabilities": {"chatCompletion": "true" if chat else "false"},
            "skus": [{"name": sku} for sku in skus],
        }
    }


def quota(**limits):
    return [
        {"name": {"value": f"OpenAI.{key}"}, "currentValue": 0, "limit": value}
        for key, value in limits.items()
    ]


CATALOG = [
    catalog_entry("gpt-6-luna", "2026-09-22"),
    catalog_entry("gpt-4o", "2024-08-06"),
    catalog_entry("gpt-4o", "2024-11-20"),
    catalog_entry("gpt-4.1", "2025-04-14", skus=("DataZoneStandard",)),
    catalog_entry("gpt-4o-realtime-preview", "2024-12-17"),
    catalog_entry("gpt-5", "2025-08-07"),
    catalog_entry("text-embedding-3-small", "1", chat=False),
]
USAGE = quota(
    **{
        "GlobalStandard.gpt-6-luna": 1000,
        "GlobalStandard.gpt-4o": 4,
        "DataZoneStandard.gpt-4.1": 50,
        "GlobalStandard.gpt-4o-realtime-preview": 50,
        "GlobalStandard.gpt-5": 0,
        "GlobalStandard.text-embedding-3-small": 50,
    }
)


def default_plan():
    return Namespace(
        model="gpt-6-luna",
        model_deployment="gpt-6-luna",
        model_version="2026-09-22",
        sku="GlobalStandard",
        capacity=10,
    )


class ChatModelPickerTests(unittest.TestCase):
    def pick(self, answers, plan=None, deployed=False):
        plan = plan or default_plan()
        with mock.patch("builtins.input", side_effect=answers), mock.patch(
            "sys.stdout"
        ):
            chosen = hooks.choose_chat_model(plan, CATALOG, USAGE, deployed)
        return chosen, plan

    def test_options_list_newest_text_chat_models_with_quota(self):
        self.assertEqual(
            chat_model_options(CATALOG, USAGE),
            [
                ("gpt-4.1", "2025-04-14", "DataZoneStandard", 50),
                ("gpt-4o", "2024-11-20", "GlobalStandard", 4),
                ("gpt-6-luna", "2026-09-22", "GlobalStandard", 1000),
            ],
        )

    def test_enter_keeps_the_planned_model(self):
        chosen, plan = self.pick([""])

        self.assertTrue(chosen)
        self.assertEqual(vars(plan), vars(default_plan()))

    def test_listed_model_with_short_quota_asks_for_lower_capacity(self):
        # Option 3 is gpt-4o: the planned model is first, then the sorted list.
        chosen, plan = self.pick(["3", "20", ""])

        self.assertTrue(chosen)
        self.assertEqual(
            (plan.model, plan.model_deployment, plan.model_version, plan.capacity),
            ("gpt-4o", "gpt-4o", "2024-11-20", 4),
        )

    def test_another_model_can_be_typed(self):
        chosen, plan = self.pick(["o", "gpt-5-mini", "2025-08-07", "datazonestandard"])

        self.assertTrue(chosen)
        self.assertEqual(
            (plan.model, plan.model_deployment, plan.model_version, plan.sku),
            ("gpt-5-mini", "gpt-5-mini", "2025-08-07", "DataZoneStandard"),
        )


EMBEDDING_CATALOG = [
    catalog_entry("text-embedding-3-small", "1", chat=False),
    catalog_entry("text-embedding-3-large", "1", chat=False, skus=("DataZoneStandard",)),
    catalog_entry("text-embedding-ada-002", "2", chat=False),
]
EMBEDDING_USAGE = quota(
    **{
        "GlobalStandard.text-embedding-3-small": 0,
        "DataZoneStandard.text-embedding-3-large": 6,
        "GlobalStandard.text-embedding-ada-002": 100,
    }
)


def default_embedding_plan():
    return Namespace(
        embedding_model="text-embedding-3-small",
        embedding_model_version="1",
        embedding_sku="GlobalStandard",
        embedding_capacity=10,
    )


class EmbeddingModelPickerTests(unittest.TestCase):
    def pick(self, answers, deployed=False):
        plan = default_embedding_plan()
        with mock.patch("builtins.input", side_effect=answers), mock.patch(
            "sys.stdout"
        ):
            chosen = hooks.choose_embedding_model(
                plan, EMBEDDING_CATALOG, EMBEDDING_USAGE, deployed
            )
        return chosen, plan

    def test_options_list_only_supported_models_with_quota(self):
        self.assertEqual(
            embedding_model_options(EMBEDDING_CATALOG, EMBEDDING_USAGE),
            [("text-embedding-3-large", "1", "DataZoneStandard", 6)],
        )

    def test_enter_keeps_the_planned_model(self):
        chosen, plan = self.pick([""])

        self.assertTrue(chosen)
        self.assertEqual(vars(plan), vars(default_embedding_plan()))

    def test_listed_model_with_short_quota_asks_for_lower_capacity(self):
        chosen, plan = self.pick(["2", "7", "5"])

        self.assertTrue(chosen)
        self.assertEqual(
            vars(plan),
            {
                "embedding_model": "text-embedding-3-large",
                "embedding_model_version": "1",
                "embedding_sku": "DataZoneStandard",
                "embedding_capacity": 5,
            },
        )


@unittest.skipIf(os.name == "nt", "POSIX command stubs require a POSIX host")
class QuickPathHookTests(unittest.TestCase):
    def test_inventory_deploys_without_storage_access(self):
        registry = "/subscriptions/test/registries/test"
        settings = {
            "WORKSHOP_INVENTORY_REGISTRY_ID": registry,
            "WORKSHOP_INVENTORY_IDENTITY_PRINCIPAL_ID": PRINCIPAL_ID,
            "INVENTORY_API_URL": "https://example.invalid",
            "INVENTORY_MCP_URL": "https://mcp.example.invalid",
        }
        assignments = [{
            "principalId": PRINCIPAL_ID,
            "roleDefinitionId": (
                "/providers/Microsoft.Authorization/roleDefinitions/"
                "7f951dda-4ed3-4680-a7ca-43fe172d538d"
            ),
            "scope": registry,
        }]

        commands = []

        def run_command(command, **_):
            commands.append(command)
            if command[1:3] == ["env", "get-value"]:
                value = settings.get(command[3], "")
            elif command[1:4] == ["role", "assignment", "list"]:
                value = json.dumps(assignments)
            else:
                value = ""
            return subprocess.CompletedProcess(command, 0, stdout=value, stderr="")

        def response(url, **_):
            body = b'{"status":"ok"}' if url.endswith("/health") else b'{"openapi":"3.0.3"}'
            result = io.BytesIO(body)
            result.status = 200
            return result

        output = io.StringIO()
        with mock.patch.dict(
            os.environ,
            {"AZURE_ENV_NAME": "workshop-test", "AZURE_SUBSCRIPTION_ID": SUBSCRIPTION},
        ), mock.patch("subprocess.run", side_effect=run_command), mock.patch(
            "hooks.urlopen", side_effect=response
        ), mock.patch.object(
            hooks, "grant_inventory_mcp_access", return_value=True
        ), mock.patch.object(
            hooks, "allow_inventory_project_client", return_value=True
        ), mock.patch.object(
            hooks, "verify_inventory_mcp_call", return_value=True
        ), mock.patch.object(
            hooks, "ensure_shopping_toolbox", return_value=True
        ), contextlib.redirect_stdout(output):
            status = hooks.main(["deployinventory"])

        self.assertEqual(status, 0)
        self.assertEqual(
            [command[2] for command in commands if command[1:2] == ["deploy"]],
            ["inventoryapi", "inventorymcp"],
        )
        self.assertFalse(any(command[1:3] == ["resource", "show"] for command in commands))
        self.assertIn("Inventory API readiness: ready", output.getvalue())

    def test_inventory_readiness_reports_each_service_separately(self):
        registry = "/subscriptions/test/registries/test"
        settings = {
            "WORKSHOP_DEPLOY_INVENTORY_APPS": "true",
            "WORKSHOP_INVENTORY_REGISTRY_ID": registry,
            "WORKSHOP_INVENTORY_IDENTITY_PRINCIPAL_ID": PRINCIPAL_ID,
            "INVENTORY_API_URL": "https://example.invalid",
            "INVENTORY_MCP_URL": "https://mcp.example.invalid",
        }

        def run_command(command, **_):
            if command[1:3] == ["env", "get-value"]:
                return subprocess.CompletedProcess(
                    command, 0, stdout=settings.get(command[3], ""), stderr=""
                )
            if command[1:4] == ["role", "assignment", "list"]:
                assignments = [{
                    "principalId": PRINCIPAL_ID,
                    "roleDefinitionId": (
                        "/providers/Microsoft.Authorization/roleDefinitions/"
                        "7f951dda-4ed3-4680-a7ca-43fe172d538d"
                    ),
                    "scope": registry,
                }]
                return subprocess.CompletedProcess(
                    command, 0, stdout=json.dumps(assignments), stderr=""
                )
            return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

        for failing in ("API", "MCP"):
            with self.subTest(failing=failing):
                def response(url, **_):
                    name = "MCP" if url.endswith("/health") else "API"
                    body = (
                        b'{"message":"placeholder"}' if name == failing
                        else b'{"status":"ok"}' if name == "MCP"
                        else b'{"openapi":"3.0.3"}'
                    )
                    result = io.BytesIO(body)
                    result.status = 200
                    return result

                output = io.StringIO()
                with mock.patch.dict(
                    os.environ,
                    {"AZURE_ENV_NAME": "workshop-test", "AZURE_SUBSCRIPTION_ID": SUBSCRIPTION},
                ), mock.patch("subprocess.run", side_effect=run_command), mock.patch(
                    "hooks.urlopen", side_effect=response
                ), mock.patch.object(
                    hooks, "grant_inventory_mcp_access", return_value=True
                ), mock.patch.object(
                    hooks, "allow_inventory_project_client", return_value=True
                ), mock.patch.object(
                    hooks, "verify_inventory_mcp_call", return_value=True
                ), mock.patch.object(
                    hooks, "ensure_shopping_toolbox", return_value=True
                ), mock.patch("hooks.time.monotonic", side_effect=[0, 181]), contextlib.redirect_stdout(output):
                    status = hooks.main(["deployinventory"])

                self.assertNotEqual(status, 0)
                self.assertIn(f"Inventory {failing} readiness: not ready", output.getvalue())
                passing = "MCP" if failing == "API" else "API"
                self.assertIn(f"Inventory {passing} readiness: ready", output.getvalue())
                self.assertIn("rerun azd up after checking the app", output.getvalue())

    def test_inventory_readiness_retries_a_truncated_response(self):
        registry = "/subscriptions/test/registries/test"
        settings = {
            "WORKSHOP_INVENTORY_REGISTRY_ID": registry,
            "WORKSHOP_INVENTORY_IDENTITY_PRINCIPAL_ID": PRINCIPAL_ID,
            "INVENTORY_API_URL": "https://example.invalid",
            "INVENTORY_MCP_URL": "https://mcp.example.invalid",
        }

        def run_command(command, **_):
            if command[1:3] == ["env", "get-value"]:
                return subprocess.CompletedProcess(
                    command, 0, stdout=settings.get(command[3], ""), stderr=""
                )
            if command[1:4] == ["role", "assignment", "list"]:
                assignments = [{
                    "principalId": PRINCIPAL_ID,
                    "roleDefinitionId": (
                        "/providers/Microsoft.Authorization/roleDefinitions/"
                        "7f951dda-4ed3-4680-a7ca-43fe172d538d"
                    ),
                    "scope": registry,
                }]
                return subprocess.CompletedProcess(
                    command, 0, stdout=json.dumps(assignments), stderr=""
                )
            return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

        def response(body):
            result = io.BytesIO(body)
            result.status = 200
            return result

        output = io.StringIO()
        with mock.patch.dict(
            os.environ,
            {"AZURE_ENV_NAME": "workshop-test", "AZURE_SUBSCRIPTION_ID": SUBSCRIPTION},
        ), mock.patch("subprocess.run", side_effect=run_command), mock.patch(
            "hooks.urlopen",
            side_effect=[
                http.client.IncompleteRead(b'{"openapi":'),
                response(b'{"status":"ok"}'),
                response(b'{"openapi":"3.0.3"}'),
            ],
        ) as request, mock.patch("hooks.time.sleep"), mock.patch.object(
            hooks, "grant_inventory_mcp_access", return_value=True
        ), mock.patch.object(
            hooks, "allow_inventory_project_client", return_value=True
        ), mock.patch.object(
            hooks, "verify_inventory_mcp_call", return_value=True
        ), mock.patch.object(
            hooks, "ensure_shopping_toolbox", return_value=True
        ), contextlib.redirect_stdout(output):
            status = hooks.main(["deployinventory"])

        self.assertEqual(status, 0)
        self.assertEqual(request.call_count, 3)
        self.assertIn("Inventory API readiness: ready", output.getvalue())
        self.assertIn("Inventory MCP readiness: ready", output.getvalue())

    def test_inventory_role_opt_out_reports_handoff_without_deploying(self):
        settings = {
            "WORKSHOP_DEPLOY_INVENTORY_APPS": "true",
            "WORKSHOP_GRANT_ROLES": "false",
            "WORKSHOP_INVENTORY_REGISTRY_ID": "/subscriptions/test/registries/test",
            "WORKSHOP_INVENTORY_IDENTITY_PRINCIPAL_ID": PRINCIPAL_ID,
            "INVENTORY_API_URL": "https://example.invalid",
            "INVENTORY_MCP_URL": "https://mcp.example.invalid",
        }
        deploy_calls = []

        def run_command(command, **_):
            if command[1:3] == ["env", "get-value"]:
                return subprocess.CompletedProcess(
                    command, 0, stdout=settings.get(command[3], ""), stderr=""
                )
            if command[1:4] == ["role", "assignment", "list"]:
                return subprocess.CompletedProcess(command, 0, stdout="[]", stderr="")
            deploy_calls.append(command)
            return subprocess.CompletedProcess(command, 1, stdout="", stderr="")

        output = io.StringIO()
        with mock.patch.dict(
            os.environ,
            {"AZURE_ENV_NAME": "workshop-test", "AZURE_SUBSCRIPTION_ID": SUBSCRIPTION},
        ), mock.patch("subprocess.run", side_effect=run_command), contextlib.redirect_stdout(output):
            status = hooks.main(["deployinventory"])

        self.assertEqual(status, 0)
        self.assertFalse(deploy_calls)
        self.assertIn("Inventory API readiness: not ready", output.getvalue())
        self.assertIn("administrator", output.getvalue())
        self.assertIn("AcrPull", output.getvalue())

    def test_inventory_deployment_failure_identifies_the_service_without_exposing_output(self):
        registry = "/subscriptions/test/registries/test"
        settings = {
            "WORKSHOP_INVENTORY_REGISTRY_ID": registry,
            "WORKSHOP_INVENTORY_IDENTITY_PRINCIPAL_ID": PRINCIPAL_ID,
            "INVENTORY_API_URL": "https://example.invalid",
            "INVENTORY_MCP_URL": "https://mcp.example.invalid",
        }
        private_output = "test-sensitive-deployment-output"

        for failing, code in (("API", ""), ("MCP", "AuthorizationFailed")):
            with self.subTest(failing=failing):
                def run_command(command, **_):
                    if command[1:3] == ["env", "get-value"]:
                        return subprocess.CompletedProcess(
                            command, 0, stdout=settings.get(command[3], ""), stderr=""
                        )
                    if command[1:4] == ["role", "assignment", "list"]:
                        assignments = [{
                            "principalId": PRINCIPAL_ID,
                            "roleDefinitionId": (
                                "/providers/Microsoft.Authorization/roleDefinitions/"
                                "7f951dda-4ed3-4680-a7ca-43fe172d538d"
                            ),
                            "scope": registry,
                        }]
                        return subprocess.CompletedProcess(
                            command, 0, stdout=json.dumps(assignments), stderr=""
                        )
                    failed = command[2] in ("--all", f"inventory{failing.lower()}")
                    return subprocess.CompletedProcess(
                        command, int(failed), stdout=private_output,
                        stderr=f"{code} {private_output}",
                    )

                output = io.StringIO()
                with mock.patch.dict(
                    os.environ,
                    {"AZURE_ENV_NAME": "workshop-test", "AZURE_SUBSCRIPTION_ID": SUBSCRIPTION},
                ), mock.patch("subprocess.run", side_effect=run_command), mock.patch(
                    "hooks.urlopen"
                ) as request, contextlib.redirect_stdout(output):
                    status = hooks.main(["deployinventory"])

                self.assertNotEqual(status, 0)
                self.assertIn(f"Inventory {failing} deployment: failed", output.getvalue())
                self.assertIn("Inventory API readiness: not checked", output.getvalue())
                self.assertIn("Inventory MCP readiness: not checked", output.getvalue())
                self.assertIn("azd exited with code 1", output.getvalue())
                if code:
                    self.assertIn(f"({code})", output.getvalue())
                    self.assertIn("Check the deployer's Azure permissions", output.getvalue())
                else:
                    self.assertIn("remote build or deployment failed", output.getvalue())
                self.assertNotIn(private_output, output.getvalue())
                request.assert_not_called()

    def test_inventory_deployment_never_falls_back_to_local_docker(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            fake_azd = root / "azd"
            fake_azd.write_text(
                "#!/usr/bin/env python3\n"
                "import os, subprocess, sys\n"
                "a=sys.argv[1:]\n"
                "if a[:2]==['env','get-value']:\n"
                " print(os.environ.get('TEST_AZD_'+a[2], ''))\n"
                "elif a[:1]==['deploy']:\n"
                " subprocess.run(['docker', '--version'], check=False)\n"
                " subprocess.run(['podman', '--version'], check=False)\n"
                " print('TasksOperationsNotAllowed test-private-output', file=sys.stderr)\n"
                " sys.exit(1)\n"
                "else: sys.exit(1)\n"
            )
            fake_azd.chmod(0o755)
            fake_az = root / "az"
            fake_az.write_text(
                "#!/usr/bin/env python3\n"
                "import os, sys\n"
                "if sys.argv[1:3]==['resource','show']:\n"
                " print('{\"shared\": true, \"public\": \"Enabled\"}')\n"
                "else: print(os.environ['TEST_ROLE_ASSIGNMENTS'])\n"
            )
            fake_az.chmod(0o755)
            for engine in ("docker", "podman"):
                executable = root / engine
                executable.write_text(
                    "#!/bin/sh\n"
                    "touch \"$LOCAL_DOCKER_CALLED\"\n"
                    "exit 1\n"
                )
                executable.chmod(0o755)
            registry = "/subscriptions/test/registries/test"
            marker = root / "local-docker-called"
            result = subprocess.run(
                [sys.executable, str(HOOK), "deployinventory"],
                capture_output=True,
                text=True,
                cwd=HOOK.parent,
                env={
                    **os.environ,
                    "PATH": str(root) + os.pathsep + os.environ["PATH"],
                    "AZURE_ENV_NAME": "workshop-test",
                    "AZURE_SUBSCRIPTION_ID": SUBSCRIPTION,
                    "TEST_AZD_WORKSHOP_INVENTORY_REGISTRY_ID": registry,
                    "TEST_AZD_WORKSHOP_INVENTORY_IDENTITY_PRINCIPAL_ID": PRINCIPAL_ID,
                    "TEST_AZD_INVENTORY_API_URL": "https://example.invalid",
                    "TEST_AZD_INVENTORY_MCP_URL": "https://mcp.example.invalid",
                    "TEST_ROLE_ASSIGNMENTS": json.dumps([{
                        "principalId": PRINCIPAL_ID,
                        "roleDefinitionId": (
                            "/providers/Microsoft.Authorization/roleDefinitions/"
                            "7f951dda-4ed3-4680-a7ca-43fe172d538d"
                        ),
                        "scope": registry,
                    }]),
                    "LOCAL_DOCKER_CALLED": str(marker),
                },
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(marker.exists(), "Local Docker must not be used")
            self.assertIn("Container Registry Tasks", result.stdout)
            self.assertNotIn("test-private-output", result.stdout + result.stderr)

    def test_inventory_deploy_checks_both_services_and_redacts_command_output(self):
        requests = []

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                requests.append(self.path)
                self.send_response(200)
                self.end_headers()
                self.wfile.write(
                    b'{"status":"ok"}' if self.path == "/health"
                    else b'{"openapi":"3.0.3"}'
                )

            def do_POST(self):
                requests.append(self.path)
                message = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if message["method"] == "notifications/initialized":
                    self.send_response(202)
                    self.end_headers()
                    return
                if message["method"] == "tools/list":
                    result = {"tools": [
                        {"name": name} for name in (
                            "search_products", "get_product", "get_stock", "list_locations"
                        )
                    ]}
                elif message["method"] == "tools/call":
                    result = {"content": [{"type": "text", "text": "locations"}]}
                else:
                    result = {}
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps({"result": result}).encode())

            def log_message(self, *_):
                pass

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                fake_azd = root / "azd"
                fake_azd.write_text(
                    "#!/usr/bin/env python3\n"
                    "import os, pathlib, sys\n"
                    "a=sys.argv[1:]\n"
                    "if a[:2]==['env','get-value']:\n"
                    " print(os.environ.get('TEST_AZD_'+a[2], ''))\n"
                    "elif a[:1]==['deploy']:\n"
                    " pathlib.Path(os.environ['DEPLOY_LOG']).write_text('\\n'.join(a))\n"
                    " print(os.environ['TEST_PRIVATE_OUTPUT'])\n"
                    " print(os.environ['TEST_AZD_INVENTORY_API_URL'])\n"
                    "else: sys.exit(1)\n"
                )
                fake_azd.chmod(0o755)
                fake_az = root / "az"
                fake_az.write_text(
                    "#!/usr/bin/env python3\n"
                    "import json, os, sys\n"
                    "a=sys.argv[1:]\n"
                    "if a[:3]==['role','assignment','list']:\n"
                    " print(os.environ['TEST_ROLE_ASSIGNMENTS'])\n"
                    "elif a[:3]==['ad','sp','show']:\n"
                    " print(json.dumps(os.environ['TEST_RESOURCE_CLIENT']))\n"
                    "elif a[:2]==['cloud','show']:\n"
                    " print(json.dumps('https://login.microsoftonline.com/'))\n"
                    "elif a[:2]==['account','get-access-token']:\n"
                    " print(json.dumps({'accessToken':'test-token'}))\n"
                    "elif a[:1]==['rest']:\n"
                    " url=a[a.index('--url')+1]\n"
                    " if 'appRoleAssignedTo' in url:\n"
                    "  print(json.dumps({'value':[{'principalId':os.environ['AZURE_PRINCIPAL_ID'],"
                    "'appRoleId':os.environ['TEST_AZD_INVENTORY_MCP_READ_ROLE_ID']}]}))\n"
                    " elif 'graph.microsoft.com' in url:\n"
                    "  print(json.dumps({'appId':os.environ['TEST_PROJECT_CLIENT']}))\n"
                    " else: print(os.environ['TEST_AUTH_CONFIG'])\n"
                    "else: sys.exit(1)\n"
                )
                fake_az.chmod(0o755)
                registry = (
                    f"/subscriptions/{SUBSCRIPTION}/resourceGroups/rg-workshop-test"
                    "/providers/Microsoft.ContainerRegistry/registries/inventory"
                )
                tenant = "00000000-0000-0000-0000-000000000010"
                resource_client = "00000000-0000-0000-0000-000000000011"
                project_client = "00000000-0000-0000-0000-000000000012"
                audience = f"api://{tenant}/street-archive-inventory-test"
                auth_config = {
                    "properties": {
                        "platform": {"enabled": True},
                        "globalValidation": {
                            "unauthenticatedClientAction": "Return401",
                            "excludedPaths": ["/health", "/images/*"],
                        },
                        "identityProviders": {
                            "azureActiveDirectory": {
                                "enabled": True,
                                "registration": {
                                    "clientId": resource_client,
                                    "openIdIssuer": f"https://login.microsoftonline.com/{tenant}/v2.0",
                                },
                                "validation": {
                                    "allowedAudiences": [resource_client, audience],
                                    "defaultAuthorizationPolicy": {
                                        "allowedApplications": [
                                            hooks.AZURE_CLI_CLIENT_ID, project_client
                                        ],
                                    },
                                },
                            },
                        },
                    },
                }
                url = f"http://127.0.0.1:{server.server_port}"
                private_output = "test-sensitive-deployment-output"
                deployment_log = root / "deployed"
                result = subprocess.run(
                    [sys.executable, str(HOOK), "deployinventory"],
                    capture_output=True,
                    text=True,
                    cwd=HOOK.parent,
                    env={
                        **os.environ,
                        "PATH": str(root) + os.pathsep + os.environ["PATH"],
                        "AZURE_ENV_NAME": "workshop-test",
                        "AZURE_SUBSCRIPTION_ID": SUBSCRIPTION,
                        "AZURE_PRINCIPAL_ID": PRINCIPAL_ID,
                        "TEST_AZD_WORKSHOP_GRANT_ROLES": "true",
                        "TEST_AZD_WORKSHOP_INVENTORY_REGISTRY_ID": registry,
                        "TEST_AZD_WORKSHOP_INVENTORY_IDENTITY_PRINCIPAL_ID": PRINCIPAL_ID,
                        "TEST_AZD_INVENTORY_API_URL": url,
                        "TEST_AZD_INVENTORY_MCP_URL": url,
                        "TEST_AZD_INVENTORY_MCP_AUDIENCE": audience,
                        "TEST_AZD_INVENTORY_MCP_SP_ID": resource_client,
                        "TEST_AZD_INVENTORY_MCP_READ_ROLE_ID": "read-role",
                        "TEST_AZD_AZURE_AI_PROJECT_IDENTITY_PRINCIPAL_ID": PRINCIPAL_ID,
                        "TEST_AZD_AZURE_SUBSCRIPTION_ID": SUBSCRIPTION,
                        "TEST_AZD_AZURE_RESOURCE_GROUP": "rg-workshop-test",
                        "TEST_AZD_SERVICE_INVENTORYMCP_RESOURCE_NAME": "mcp-inventory-test",
                        "TEST_RESOURCE_CLIENT": resource_client,
                        "TEST_PROJECT_CLIENT": project_client,
                        "TEST_AUTH_CONFIG": json.dumps(auth_config),
                        "TEST_ROLE_ASSIGNMENTS": json.dumps([{
                            "principalId": PRINCIPAL_ID,
                            "roleDefinitionId": (
                                "/providers/Microsoft.Authorization/roleDefinitions/"
                                "7f951dda-4ed3-4680-a7ca-43fe172d538d"
                            ),
                            "scope": registry,
                        }]),
                        "TEST_PRIVATE_OUTPUT": private_output,
                        "DEPLOY_LOG": str(deployment_log),
                    },
                )
                self.assertEqual(result.returncode, 0, "Inventory deployment should succeed")
                self.assertTrue(deployment_log.exists())
                self.assertIn("--environment\nworkshop-test", deployment_log.read_text())
                self.assertIn("Inventory API URL: set", result.stdout)
                self.assertIn("Inventory API readiness: ready", result.stdout)
                self.assertIn("Inventory MCP URL: set", result.stdout)
                self.assertIn("Inventory MCP readiness: ready", result.stdout)
                self.assertIn("Inventory MCP authenticated call: ready", result.stdout)
                self.assertFalse(any(
                    value in result.stdout + result.stderr
                    for value in (url, private_output, "test-token")
                ), "Deployment output exposed a protected value")
        finally:
            server.shutdown()
            server.server_close()
            thread.join()
        self.assertEqual(requests, ["/openapi.json", "/health", *["/mcp"] * 4])

    def test_api_redeployment_drains_active_and_inactive_instances(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            fake_azd = root / "azd"
            fake_azd.write_text(
                "#!/usr/bin/env python3\n"
                "import os, sys\n"
                "if sys.argv[1:3]==['env','get-value']:\n"
                " print(os.environ.get('TEST_AZD_'+sys.argv[3], ''))\n"
                "else: sys.exit(1)\n"
            )
            fake_azd.chmod(0o755)
            fake_az = root / "az"
            fake_az.write_text(
                "#!/usr/bin/env python3\n"
                "import json, os, pathlib, sys\n"
                "a=sys.argv[1:]\n"
                "method=a[a.index('--method')+1]\n"
                "url=a[a.index('--url')+1]\n"
                "with open(os.environ['AZ_LOG'],'a') as log: "
                "log.write(method+' '+url.split('?')[0]+'\\n')\n"
                "marker=pathlib.Path(os.environ['DRAINED'])\n"
                "if method=='post': marker.touch()\n"
                "elif '/replicas?' in url: print(json.dumps({'value':[]}))\n"
                "elif '/revisions?' in url: print(json.dumps({'value':[\n"
                " {'name':'api--old','properties':{'active':not marker.exists()}},\n"
                " {'name':'api--older','properties':{'active':False}}]}))\n"
                "else: print(json.dumps({'state':'Succeeded','latest':'api--old',"
                "'template':{'containers':[{'name':'api','env':[]}]}}))\n"
            )
            fake_az.chmod(0o755)
            log = root / "az.log"
            result = subprocess.run(
                [sys.executable, str(HOOK), "draininventory"],
                capture_output=True,
                text=True,
                cwd=HOOK.parent,
                env={
                    **os.environ,
                    "PATH": str(root) + os.pathsep + os.environ["PATH"],
                    "AZURE_ENV_NAME": "workshop-test",
                    "AZURE_SUBSCRIPTION_ID": SUBSCRIPTION,
                    "TEST_AZD_AZURE_RESOURCE_GROUP": "rg-workshop-test",
                    "TEST_AZD_SERVICE_INVENTORYAPI_RESOURCE_NAME": "inventory-api",
                    "AZ_LOG": str(log),
                    "DRAINED": str(root / "drained"),
                },
            )
            self.assertEqual(result.returncode, 0, "API drain should succeed")
            calls = log.read_text().splitlines()

        deactivated = [line for line in calls if line.startswith("post ")]
        replicas = [line for line in calls if "/replicas" in line]
        self.assertEqual(len(deactivated), 1)
        self.assertIn("/api--old/deactivate", deactivated[0])
        self.assertEqual(len(replicas), 2)
        self.assertTrue(any("/api--old/replicas" in line for line in replicas))
        self.assertTrue(any("/api--older/replicas" in line for line in replicas))

    def test_api_drain_stops_if_another_revision_becomes_active(self):
        settings = {
            "AZURE_RESOURCE_GROUP": "rg-workshop-test",
            "SERVICE_INVENTORYAPI_RESOURCE_NAME": "inventory-api",
        }
        revisions = iter([
            [{"name": "api--old", "properties": {"active": True}}],
            [
                {"name": "api--old", "properties": {"active": False}},
                {"name": "api--other", "properties": {"active": True}},
            ],
        ])

        def run_command(command, **_):
            if command[1:3] == ["env", "get-value"]:
                return subprocess.CompletedProcess(
                    command, 0, stdout=settings.get(command[3], ""), stderr=""
                )
            if "--method" in command and command[command.index("--method") + 1] == "get":
                return subprocess.CompletedProcess(
                    command, 0, stdout=json.dumps({"value": next(revisions)}), stderr=""
                )
            return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

        output = io.StringIO()
        with mock.patch.dict(
            os.environ,
            {"AZURE_ENV_NAME": "workshop-test", "AZURE_SUBSCRIPTION_ID": SUBSCRIPTION},
        ), mock.patch("subprocess.run", side_effect=run_command), contextlib.redirect_stdout(output):
            status = hooks.main(["draininventory"])

        self.assertNotEqual(status, 0)
        self.assertIn("Another inventory revision became active", output.getvalue())

    def test_api_retry_removes_legacy_mount_after_draining_without_deleting_storage(self):
        settings = {
            "AZURE_RESOURCE_GROUP": "rg-workshop-test",
            "SERVICE_INVENTORYAPI_RESOURCE_NAME": "inventory-api",
        }
        state = {
            "active": {"inventory-api--old"},
            "latest": "inventory-api--old",
            "template": {
                "volumes": [
                    {"name": "snapshots", "storageType": "AzureFile", "storageName": "snapshots"},
                    {"name": "cache", "storageType": "EmptyDir"},
                ],
                "containers": [{
                    "name": "api",
                    "image": "example.invalid/api",
                    "env": [
                        {"name": "STATE_FILE", "value": "/data/state.json"},
                        {"name": "API_KEY", "secretRef": "api-key"},
                    ],
                    "volumeMounts": [
                        {"volumeName": "snapshots", "mountPath": "/data"},
                        {"volumeName": "cache", "mountPath": "/cache"},
                    ],
                }],
            },
        }
        events = []
        patches = []

        def fake_json(*args):
            url = args[args.index("--url") + 1]
            if "/replicas?" in url:
                return {"value": []}
            if "/revisions?" in url:
                names = {"inventory-api--old", state["latest"]}
                return {"value": [
                    {"name": name, "properties": {"active": name in state["active"]}}
                    for name in sorted(names)
                ]}
            return {
                "state": "Succeeded",
                "latest": state["latest"],
                "template": state["template"],
            }

        def fake_patch(method, _url, *, body):
            events.append("patch")
            patches.append(body)
            template = body["properties"]["template"]
            state["template"] = template
            state["latest"] = "inventory-api--" + template["revisionSuffix"]
            state["active"].add(state["latest"])
            return {"properties": {"provisioningState": "InProgress"}}

        def run_command(command, **_):
            if command[1:3] == ["env", "get-value"]:
                value = settings.get(command[3], "")
            elif "--method" in command and command[command.index("--method") + 1] == "post":
                url = command[command.index("--url") + 1]
                revision = url.split("/revisions/")[1].split("/")[0]
                events.append("stop:" + revision)
                state["active"].discard(revision)
                value = ""
            elif "--method" in command and command[command.index("--method") + 1] == "patch":
                body_path = command[command.index("--body") + 1].removeprefix("@")
                fake_patch("patch", "", body=json.loads(Path(body_path).read_text()))
                value = ""
            else:
                self.fail(f"Unexpected command: {command[1:3]}")
            return subprocess.CompletedProcess(command, 0, stdout=value, stderr="")

        output = io.StringIO()
        with mock.patch.dict(
            os.environ,
            {"AZURE_ENV_NAME": "workshop-test", "AZURE_SUBSCRIPTION_ID": SUBSCRIPTION},
        ), mock.patch("subprocess.run", side_effect=run_command), mock.patch(
            "hooks.az_json", side_effect=fake_json
        ), contextlib.redirect_stdout(output):
            status = hooks.main(["draininventory"])

        self.assertEqual(status, 0)
        self.assertEqual(len(patches), 1)
        template = patches[0]["properties"]["template"]
        self.assertEqual([volume["name"] for volume in template["volumes"]], ["cache"])
        self.assertEqual(template["containers"][0]["volumeMounts"], [
            {"volumeName": "cache", "mountPath": "/cache"},
        ])
        self.assertEqual(template["containers"][0]["env"], [
            {"name": "API_KEY", "secretRef": "api-key"},
        ])
        self.assertEqual(set(patches[0]["properties"]), {"template"})
        self.assertEqual(events[0:2], ["stop:inventory-api--old", "patch"])
        self.assertEqual(events[-1], "stop:" + state["latest"])
        self.assertFalse(state["active"])
        self.assertNotIn("api-key", output.getvalue())

    def test_api_retry_stops_when_legacy_mount_update_fails(self):
        settings = {
            "AZURE_RESOURCE_GROUP": "rg-workshop-test",
            "SERVICE_INVENTORYAPI_RESOURCE_NAME": "inventory-api",
        }

        def fake_json(*args):
            url = args[args.index("--url") + 1]
            if "/revisions?" in url:
                return {"value": []}
            return {
                "state": "Succeeded",
                "latest": "inventory-api--old",
                "template": {
                    "volumes": [
                        {"name": "snapshots", "storageType": "AzureFile", "storageName": "snapshots"}
                    ],
                    "containers": [{"name": "api", "env": []}],
                },
            }

        def run_command(command, **_):
            if command[1:3] == ["env", "get-value"]:
                return subprocess.CompletedProcess(
                    command, 0, stdout=settings.get(command[3], ""), stderr=""
                )
            if "--method" in command and command[command.index("--method") + 1] == "patch":
                return subprocess.CompletedProcess(command, 1, stdout="", stderr="private error")
            self.fail(f"Unexpected command: {command[1:3]}")

        output = io.StringIO()
        with mock.patch.dict(
            os.environ,
            {"AZURE_ENV_NAME": "workshop-test", "AZURE_SUBSCRIPTION_ID": SUBSCRIPTION},
        ), mock.patch("subprocess.run", side_effect=run_command), mock.patch(
            "hooks.az_json", side_effect=fake_json
        ), contextlib.redirect_stdout(output):
            status = hooks.main(["draininventory"])

        self.assertNotEqual(status, 0)
        self.assertIn("Could not update the inventory API template", output.getvalue())
        self.assertNotIn("private error", output.getvalue())

    def test_mcp_retry_stops_old_revision_before_deploying(self):
        settings = {
            "AZURE_RESOURCE_GROUP": "rg-workshop-test",
            "SERVICE_INVENTORYMCP_RESOURCE_NAME": "inventory-mcp",
        }
        active = {"inventory-mcp--old"}
        stopped = []

        def fake_json(*args):
            url = args[args.index("--url") + 1]
            if "/replicas?" in url:
                return {"value": []}
            return {"value": [{
                "name": "inventory-mcp--old",
                "properties": {"active": bool(active)},
            }]}

        def run_command(command, **_):
            if command[1:3] == ["env", "get-value"]:
                value = settings.get(command[3], "")
            elif "--method" in command and command[command.index("--method") + 1] == "post":
                stopped.append(command[command.index("--url") + 1])
                active.clear()
                value = ""
            else:
                self.fail(f"Unexpected command: {command[1:3]}")
            return subprocess.CompletedProcess(command, 0, stdout=value, stderr="")

        with mock.patch.dict(
            os.environ,
            {"AZURE_ENV_NAME": "workshop-test", "AZURE_SUBSCRIPTION_ID": SUBSCRIPTION},
        ), mock.patch("subprocess.run", side_effect=run_command), mock.patch(
            "hooks.az_json", side_effect=fake_json
        ), contextlib.redirect_stdout(io.StringIO()):
            status = hooks.main(["drainmcp"])

        self.assertEqual(status, 0)
        self.assertEqual(len(stopped), 1)
        self.assertIn("/inventory-mcp--old/deactivate", stopped[0])
        self.assertFalse(active)

    def test_inventory_opt_out_skips_build_and_deployment(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            fake_azd = root / "azd"
            fake_azd.write_text(
                "#!/usr/bin/env python3\n"
                "import os, pathlib, sys\n"
                "if sys.argv[1:3]==['env','get-value']:\n"
                " print('false')\n"
                "else:\n"
                " pathlib.Path(os.environ['AZD_LOG']).write_text('called')\n"
                " sys.exit(1)\n"
            )
            fake_azd.chmod(0o755)
            log = root / "deployment.log"
            result = subprocess.run(
                [sys.executable, str(HOOK), "deployinventory"],
                capture_output=True,
                text=True,
                cwd=HOOK.parent,
                env={
                    **os.environ,
                    "PATH": str(root) + os.pathsep + os.environ["PATH"],
                    "AZURE_ENV_NAME": "workshop-test",
                    "AZD_LOG": str(log),
                },
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("Inventory API readiness: skipped", result.stdout)
            self.assertIn("Inventory MCP readiness: skipped", result.stdout)
            self.assertIn("Inventory MCP access: skipped", result.stdout)
            self.assertIn("Inventory MCP client authorization: skipped", result.stdout)
            self.assertIn("Inventory MCP authenticated call: skipped", result.stdout)
            self.assertIn("Shopping Toolbox inventory call: skipped", result.stdout)
            self.assertFalse(log.exists())

    def run_preprovision(
        self,
        approval: str,
        explicit_approval: str | None = None,
        grant_roles: str = "",
        existing_resource_group: str = "",
        existing_name_id: str = "",
        existing_legacy_names: bool = False,
        group_exists: bool = False,
        group_owner: str = OWNER_TOKEN,
        group_location: str = "swedencentral",
        location: str = "swedencentral",
        principal_id: str | None = PRINCIPAL_ID,
        domain_available: bool = True,
        usage: dict[str, int] | None = None,
        deploy_inventory: str = "",
        deploy_webchat_auth: str = "",
        webchat_origin: str = "",
        app_regions: list[str] | None = None,
        registry_regions: list[str] | None = None,
        existing_resources: list[dict] | None = None,
        registry_name_available: bool = True,
        service_reference: str = "",
    ):
        temp = tempfile.TemporaryDirectory()
        root = Path(temp.name)
        fake_az = root / "az"
        fake_az.write_text(
            "#!/usr/bin/env python3\n"
            "import json, os, sys\n"
            "a=sys.argv[1:]\n"
            "if a[:2]==['account','show']: "
            "print('Workshop Test Subscription' if 'name' in a else '" + SUBSCRIPTION + "')\n"
            "elif a[:3]==['ad','signed-in-user','show']: print('" + PRINCIPAL_ID + "')\n"
            "elif a[:3]==['cognitiveservices','model','list']:\n"
            " print(json.dumps([\n"
            "  {'model':{'name':'gpt-6-luna','version':'2026-09-22','format':'OpenAI',"
            "'skus':[{'name':'GlobalStandard'}]}},\n"
            "  {'model':{'name':'text-embedding-3-small','version':'1','format':'OpenAI',"
            "'skus':[{'name':'GlobalStandard'}]}},\n"
            "  {'model':{'name':'text-embedding-3-large','version':'1','format':'OpenAI',"
            "'skus':[{'name':'GlobalStandard'}]}}]))\n"
            "elif a[:3]==['cognitiveservices','usage','list']:\n"
            " print(json.dumps([{'name':{'value':name},'currentValue':0,'limit':limit}"
            " for name,limit in json.loads(os.environ['TEST_USAGE']).items()]))\n"
            "elif a[:2]==['group','exists']: "
            "print(os.environ['TEST_GROUP_EXISTS'])\n"
            "elif a[:2]==['group','show']: "
            "print(json.dumps({'tags':{'workshop-setup-owner':"
            "os.environ['TEST_GROUP_OWNER']},"
            "'location':os.environ['TEST_GROUP_LOCATION']}))\n"
            "elif a[:2]==['resource','list']: print(os.environ['TEST_RESOURCES'])\n"
            "elif a[:2]==['provider','show']:\n"
            " name=a[a.index('--namespace')+1]\n"
            " print(os.environ['TEST_REGISTRY_REGIONS'] if name=='Microsoft.ContainerRegistry'"
            " else os.environ['TEST_APP_REGIONS'])\n"
            "elif a[:2]==['acr','check-name']:\n"
            " print(json.dumps({'nameAvailable':os.environ['TEST_REGISTRY_NAME_AVAILABLE']=='true'}))\n"
            "elif a[:3]==['storage','account','check-name']:\n"
            " print(json.dumps({'nameAvailable':True}))\n"
            "elif a[:1]==['rest']:\n"
            " url=a[a.index('--url')+1]\n"
            " if 'fetchOfferings' in url:\n"
            "  print(json.dumps({'regions':[{'regionName':'swedencentral',"
            "'features':[{'name':'SemanticSearch'}],"
            "'skus':[{'sku':{'name':'basic'}}]}]}))\n"
            " elif 'Microsoft.Search/checkNameAvailability' in url: "
            "print(json.dumps({'nameAvailable':True}))\n"
            " elif 'Microsoft.CognitiveServices/checkDomainAvailability"
            "?api-version=2017-04-18' in url:\n"
            "  body=json.load(open(a[a.index('--body')+1][1:]))\n"
            "  if not body.get('subdomainName') or "
            "body.get('type')!='Microsoft.CognitiveServices/accounts': sys.exit(1)\n"
            "  print(json.dumps({'isSubdomainAvailable':"
            "os.environ['TEST_DOMAIN_AVAILABLE']=='true'}))\n"
            " else: sys.exit(1)\n"
            "else: sys.exit(1)\n"
        )
        fake_az.chmod(0o755)
        fake_azd = root / "azd"
        fake_azd.write_text(
            "#!/usr/bin/env python3\n"
            "import os, pathlib, sys\n"
            "a=sys.argv[1:]\n"
            "if a[:2]==['env','set']:\n"
            " with open(os.environ['AZD_LOG'],'a') as log: "
            "log.write(a[2]+'='+a[3]+'\\n')\n"
            "elif a[:2]==['env','get-value']: "
            "print(os.environ.get('TEST_AZD_'+a[2], "
            "os.environ.get('TEST_GRANT_ROLES','') "
            "if a[2]=='WORKSHOP_GRANT_ROLES' else ''))\n"
            "else: sys.exit(1)\n"
        )
        fake_azd.chmod(0o755)
        process_env = {
            **os.environ,
            "PATH": str(root) + os.pathsep + os.environ["PATH"],
            "AZURE_ENV_NAME": "workshop-test",
            "AZURE_SUBSCRIPTION_ID": SUBSCRIPTION,
            "AZURE_LOCATION": location,
            "AZURE_PRINCIPAL_TYPE": "User",
            "AZURE_RESOURCE_GROUP": "rg-workshop-test",
            "AZD_LOG": str(root / "azd.log"),
            "TEST_GRANT_ROLES": grant_roles,
            "TEST_GROUP_EXISTS": str(group_exists).lower(),
            "TEST_GROUP_OWNER": group_owner,
            "TEST_GROUP_LOCATION": group_location,
            "TEST_DOMAIN_AVAILABLE": str(domain_available).lower(),
            "TEST_REGISTRY_NAME_AVAILABLE": str(registry_name_available).lower(),
            "TEST_RESOURCES": json.dumps(existing_resources or []),
            "TEST_APP_REGIONS": json.dumps(
                app_regions if app_regions is not None else ["Sweden Central"]
            ),
            "TEST_REGISTRY_REGIONS": json.dumps(
                registry_regions if registry_regions is not None else ["Sweden Central"]
            ),
            "TEST_USAGE": json.dumps(
                usage
                if usage is not None
                else {
                    "OpenAI.GlobalStandard.gpt-6-luna": 1000,
                    "OpenAI.GlobalStandard.text-embedding-3-small": 1000,
                    "OpenAI.GlobalStandard.text-embedding-3-large": 1000,
                }
            ),
            "TEST_AZD_AZURE_RESOURCE_GROUP": existing_resource_group,
            "TEST_AZD_WORKSHOP_DEPLOY_INVENTORY_APPS": deploy_inventory,
            "TEST_AZD_WORKSHOP_DEPLOY_WEBCHAT_AUTH": deploy_webchat_auth,
            "TEST_AZD_WORKSHOP_WEBCHAT_ORIGIN": webchat_origin,
            "TEST_AZD_WORKSHOP_SERVICE_MANAGEMENT_REFERENCE": service_reference,
            "TEST_AZD_WORKSHOP_NAME_ID": existing_name_id,
            "TEST_AZD_WORKSHOP_RESOURCE_GROUP": (
                "rg-workshop-test-00000000" if existing_legacy_names else ""
            ),
            "TEST_AZD_WORKSHOP_ACCOUNT": (
                "fa000000000000000000000000workshoptest00000000"
                if existing_legacy_names
                else ""
            ),
            "TEST_AZD_WORKSHOP_PROJECT": (
                "project-workshop-test" if existing_legacy_names else ""
            ),
        }
        if principal_id is None:
            process_env.pop("AZURE_PRINCIPAL_ID", None)
        else:
            process_env["AZURE_PRINCIPAL_ID"] = principal_id
        if explicit_approval is not None:
            process_env["WORKSHOP_APPROVE_PROVISION"] = explicit_approval
        result = subprocess.run(
            [sys.executable, str(HOOK), "preprovision"],
            input=approval,
            capture_output=True,
            text=True,
            cwd=HOOK.parent,
            env=process_env,
        )
        log = (root / "azd.log").read_text() if (root / "azd.log").exists() else ""
        temp.cleanup()
        return result, log

    def test_preprovision_requires_confirmation_before_azd_provision(self):
        result, environment_changes = self.run_preprovision("no\n")

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Approve these changes?", result.stdout)
        self.assertIn("No Azure resources were changed", result.stdout)
        self.assertIn("Azure AI Search Basic bills hourly", result.stdout)
        self.assertNotIn("WORKSHOP_SETUP_MODE=quick", environment_changes)

    def test_preprovision_plan_discloses_inventory_resources_roles_and_costs(self):
        result, _ = self.run_preprovision("no\n")

        self.assertNotEqual(result.returncode, 0)
        plan = result.stdout.split("Approve these changes?")[0]
        self.assertIn("Container Apps environment", plan)
        self.assertIn("Container Registry Basic", plan)
        self.assertNotIn("Azure Files", plan)
        self.assertIn("reset on restart", plan)
        self.assertIn("independent inventories", plan)
        self.assertIn("MCP server", plan)
        self.assertIn("requires a Microsoft Entra token", plan)
        self.assertIn("Inventory.Read", plan)
        self.assertIn("read-only catalog", plan)
        self.assertIn("scale to zero", plan)
        self.assertIn("AcrPull", plan)
        self.assertIn("one running API replica", plan)
        self.assertIn("user profiles and chat summaries, 30-day default retention", plan)
        self.assertIn("without the workspace key", plan)
        self.assertIn("An existing environment keeps its current log routing", plan)
        self.assertIn("that setup creates send resource logs", plan)
        self.assertIn("Search logs include query text", plan)

    def test_preprovision_plan_respects_inventory_opt_out(self):
        result, environment_changes = self.run_preprovision(
            "yes\n", deploy_inventory="false"
        )

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("dedicated infrastructure: skipped", result.stdout)
        self.assertNotIn("AcrPull", result.stdout)
        self.assertNotIn("Inventory.Read", result.stdout)
        self.assertNotIn("one running API replica", result.stdout)
        self.assertIn("WORKSHOP_DEPLOY_INVENTORY_APPS=false", environment_changes)

    def test_preprovision_creates_the_local_web_chat_app_registration_by_default(self):
        result, environment_changes = self.run_preprovision(
            "yes\n", deploy_inventory="false"
        )

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        plan = result.stdout.split("Approve these changes?")[0]
        self.assertIn("Local web chat: single-tenant SPA app registration", plan)
        self.assertIn("Foundry delegated user_impersonation permission", plan)
        self.assertIn("Log Analytics Data.Read and Azure Monitor AMA.Ingest", plan)
        self.assertIn("Consent may require an administrator", plan)
        self.assertIn("has no Azure resource or runtime charge", plan)
        self.assertIn("WORKSHOP_DEPLOY_WEBCHAT_AUTH=true", environment_changes)
        self.assertIn("Inventory apps and their dedicated infrastructure: skipped", plan)

    def test_preprovision_respects_web_chat_registration_opt_out(self):
        result, environment_changes = self.run_preprovision(
            "yes\n", deploy_inventory="false", deploy_webchat_auth="false"
        )

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        plan = result.stdout.split("Approve these changes?")[0]
        self.assertIn("Local web chat app registration: skipped", plan)
        self.assertNotIn("Local web chat: single-tenant SPA", plan)
        self.assertIn("WORKSHOP_DEPLOY_WEBCHAT_AUTH=false", environment_changes)

    def test_preprovision_rejects_invalid_web_chat_registration_setting(self):
        result, environment_changes = self.run_preprovision(
            "yes\n", deploy_webchat_auth="invalid"
        )

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("WORKSHOP_DEPLOY_WEBCHAT_AUTH must be true or false", result.stdout)
        self.assertNotIn("WORKSHOP_SETUP_MODE=quick", environment_changes)

    def test_preprovision_supports_https_web_chat_origin_and_rejects_invalid_values(self):
        default_result, default_changes = self.run_preprovision("yes\n")
        self.assertEqual(default_result.returncode, 0, default_result.stdout + default_result.stderr)
        self.assertIn("redirect URI http://localhost:5173/", default_result.stdout)
        self.assertIn("WORKSHOP_WEBCHAT_ORIGIN=http://localhost:5173", default_changes)

        https_result, https_changes = self.run_preprovision(
            "yes\n", webchat_origin="https://localhost:5173/"
        )
        self.assertEqual(https_result.returncode, 0, https_result.stdout + https_result.stderr)
        self.assertIn("redirect URI https://localhost:5173/", https_result.stdout)
        self.assertIn("WORKSHOP_WEBCHAT_ORIGIN=https://localhost:5173", https_changes)

        invalid_result, invalid_changes = self.run_preprovision(
            "yes\n", webchat_origin="https://example.com"
        )
        self.assertNotEqual(invalid_result.returncode, 0)
        self.assertIn(
            "WORKSHOP_WEBCHAT_ORIGIN must be http://localhost:5173 or https://localhost:5173.",
            invalid_result.stdout,
        )
        self.assertNotIn("WORKSHOP_SETUP_MODE=quick", invalid_changes)

    def test_preprovision_plan_shows_service_management_reference_only_when_set(self):
        unset, _ = self.run_preprovision("no\n")
        result, _ = self.run_preprovision(
            "no\n", service_reference="00000000-0000-0000-0000-000000000001"
        )

        self.assertNotIn("service management reference", unset.stdout)
        plan = result.stdout.split("Approve these changes?")[0]
        self.assertIn(
            "service management reference 00000000-0000-0000-0000-000000000001", plan
        )

    def test_interactive_setup_warns_when_registration_metadata_is_unset(self):
        class InteractiveInput(io.StringIO):
            def isatty(self):
                return True

        output = io.StringIO()
        with (
            mock.patch.object(hooks.sys, "stdin", InteractiveInput()),
            mock.patch.object(hooks.sys, "stdout", output),
            mock.patch.dict(os.environ),
        ):
            os.environ.pop("WORKSHOP_APPROVE_PROVISION", None)
            hooks.show_app_registration_metadata_notice("true", "true", "__none__")

        self.assertIn(
            "Some organizations require a service management reference",
            output.getvalue(),
        )
        self.assertIn("WORKSHOP_SERVICE_MANAGEMENT_REFERENCE", output.getvalue())
        self.assertIn("billable resources", output.getvalue())

    def test_app_registration_metadata_notice_is_skipped_when_not_applicable(self):
        class NonInteractiveInput(io.StringIO):
            def isatty(self):
                return False

        class InteractiveInput(io.StringIO):
            def isatty(self):
                return True

        for stdin, environment, inventory, webchat, reference in (
            (NonInteractiveInput(), {}, "true", "true", "__none__"),
            (
                InteractiveInput(),
                {"WORKSHOP_APPROVE_PROVISION": "yes"},
                "true",
                "true",
                "__none__",
            ),
            (InteractiveInput(), {}, "false", "false", "__none__"),
            (InteractiveInput(), {}, "true", "true", "tenant-reference"),
        ):
            with self.subTest(environment=environment, reference=reference):
                output = io.StringIO()
                with (
                    mock.patch.object(hooks.sys, "stdin", stdin),
                    mock.patch.object(hooks.sys, "stdout", output),
                    mock.patch.dict(os.environ, environment),
                ):
                    if not environment:
                        os.environ.pop("WORKSHOP_APPROVE_PROVISION", None)
                    hooks.show_app_registration_metadata_notice(
                        inventory, webchat, reference
                    )

                self.assertEqual(output.getvalue(), "")

    def test_preprovision_rejects_malformed_service_management_reference(self):
        result, environment_changes = self.run_preprovision(
            "yes\n", service_reference='abc" def'
        )

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("WORKSHOP_SERVICE_MANAGEMENT_REFERENCE must be one ID", result.stdout)
        self.assertNotIn("Approve these changes?", result.stdout)
        self.assertNotIn("WORKSHOP_SETUP_MODE=quick", environment_changes)

    def test_preprovision_refuses_unowned_inventory_resources(self):
        registry_id = (
            f"/subscriptions/{SUBSCRIPTION}/resourceGroups/rg-workshop-test-re4bk"
            "/providers/Microsoft.ContainerRegistry/registries/crb3d6a33d92910"
        )
        result, environment_changes = self.run_preprovision(
            "yes\n", group_exists=True,
            existing_resources=[{"id": registry_id, "tags": {}}],
        )

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("not owned by this setup", result.stdout)
        self.assertNotIn("Approve these changes?", result.stdout)
        self.assertNotIn("WORKSHOP_SETUP_MODE=quick", environment_changes)

    def test_preprovision_stops_when_inventory_registry_name_is_taken(self):
        result, environment_changes = self.run_preprovision(
            "yes\n", registry_name_available=False
        )

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Container Registry name is unavailable", result.stdout)
        self.assertNotIn("Approve these changes?", result.stdout)
        self.assertNotIn("WORKSHOP_SETUP_MODE=quick", environment_changes)

    def test_preprovision_reuses_an_owned_inventory_registry_on_retry(self):
        registry_id = (
            f"/subscriptions/{SUBSCRIPTION}/resourceGroups/rg-workshop-test-re4bk"
            "/providers/Microsoft.ContainerRegistry/registries/crb3d6a33d92910"
        )
        result, environment_changes = self.run_preprovision(
            "yes\n", group_exists=True, registry_name_available=False,
            existing_resources=[{
                "id": registry_id,
                "tags": {"workshop-setup-owner": OWNER_TOKEN},
            }],
        )

        self.assertEqual(result.returncode, 0, "Owned registry retry should succeed")
        self.assertIn("WORKSHOP_INVENTORY_SUFFIX=b3d6a33d92910", environment_changes)

    def test_preprovision_stops_before_approval_if_container_apps_region_is_unavailable(self):
        result, environment_changes = self.run_preprovision(
            "yes\n", app_regions=["East US"]
        )

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Container Apps", result.stdout)
        self.assertIn("swedencentral", result.stdout)
        self.assertNotIn("Approve these changes?", result.stdout)
        self.assertNotIn("WORKSHOP_SETUP_MODE=quick", environment_changes)

    def test_preprovision_stops_before_approval_if_registry_region_is_unavailable(self):
        result, environment_changes = self.run_preprovision(
            "yes\n", registry_regions=["East US"]
        )

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Container Registry", result.stdout)
        self.assertNotIn("Approve these changes?", result.stdout)
        self.assertNotIn("WORKSHOP_SETUP_MODE=quick", environment_changes)

    def test_preprovision_accepts_the_reviewed_default_plan(self):
        result, environment_changes = self.run_preprovision("yes\n")

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("gpt-6-luna", result.stdout)
        self.assertIn("Search Index Data Contributor", result.stdout)
        self.assertIn("WORKSHOP_SETUP_MODE=quick", environment_changes)
        self.assertNotIn("WORKSHOP_SEARCH_LOCATION=", environment_changes)
        self.assertIn("rg-workshop-test", result.stdout)
        self.assertNotIn("WORKSHOP_RESOURCE_GROUP=", environment_changes)

    def test_preprovision_uses_short_type_prefixed_names_for_new_environment(self):
        result, environment_changes = self.run_preprovision("yes\n")

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Resource group: rg-workshop-test-re4bk", result.stdout)
        self.assertIn(
            "Foundry account/project: aif-workshop-test-re4bk/proj-workshop-test-re4bk",
            result.stdout,
        )
        self.assertIn(
            "Azure AI Search Basic in swedencentral: srch-workshop-test-re4bk",
            result.stdout,
        )
        self.assertIn(
            "Monitoring: appin-workshop-test-re4bk and log-workshop-test-re4bk",
            result.stdout,
        )
        self.assertIn("WORKSHOP_NAME_ID=re4bk", environment_changes)
        self.assertIn("WORKSHOP_NAME_LABEL=workshop-test", environment_changes)

    def test_preprovision_shows_subscription_in_plan_before_approval(self):
        result, _ = self.run_preprovision("no\n")

        plan = result.stdout.split("Approve these changes?")[0]
        self.assertIn(f"Subscription: Workshop Test Subscription ({SUBSCRIPTION})", plan)
        self.assertIn("azd env set AZURE_SUBSCRIPTION_ID <subscription-id>", plan)

    def test_preprovision_reasks_when_approval_answer_is_blank(self):
        result, environment_changes = self.run_preprovision("\nyes\n")

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("WORKSHOP_SETUP_MODE=quick", environment_changes)

    def test_preprovision_stops_when_owned_group_is_in_another_region(self):
        result, environment_changes = self.run_preprovision(
            "yes\n", group_exists=True, group_location="westus"
        )

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("already exists in westus, not swedencentral", result.stdout)
        self.assertNotIn("Approve these changes?", result.stdout)
        self.assertNotIn("WORKSHOP_SETUP_MODE=quick", environment_changes)

    def test_preprovision_reuses_name_id_on_retry(self):
        result, environment_changes = self.run_preprovision(
            "yes\n", existing_name_id="re4bk"
        )

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Resource group: rg-workshop-test-re4bk", result.stdout)
        self.assertIn("WORKSHOP_NAME_ID=re4bk", environment_changes)

    def test_preprovision_preserves_legacy_names_for_existing_environment(self):
        result, environment_changes = self.run_preprovision(
            "yes\n", existing_resource_group="rg-workshop-test-00000000"
        )

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Resource group: rg-workshop-test-00000000", result.stdout)
        self.assertIn(
            "Foundry account/project: "
            "fa000000000000000000000000workshoptest00000000/"
            "project-workshop-test",
            result.stdout,
        )
        self.assertNotIn("WORKSHOP_NAME_ID=", environment_changes)
        self.assertNotIn("WORKSHOP_NAME_LABEL=", environment_changes)

    def test_preprovision_preserves_legacy_names_for_partial_existing_environment(self):
        result, environment_changes = self.run_preprovision(
            "yes\n", existing_legacy_names=True
        )

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Resource group: rg-workshop-test-00000000", result.stdout)
        self.assertIn(
            "Foundry account/project: "
            "fa000000000000000000000000workshoptest00000000/"
            "project-workshop-test",
            result.stdout,
        )
        self.assertIn(
            "Azure AI Search Basic in swedencentral: "
            "fa000000000000000000000000workshoptest00000000-search",
            result.stdout,
        )
        self.assertNotIn("WORKSHOP_NAME_ID=", environment_changes)
        self.assertNotIn("WORKSHOP_NAME_LABEL=", environment_changes)

    def test_preprovision_resolves_user_before_azd_sets_principal(self):
        result, environment_changes = self.run_preprovision("yes\n", principal_id=None)

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("rg-workshop-test-re4bk", result.stdout)
        self.assertIn("WORKSHOP_SETUP_MODE=quick", environment_changes)

    def test_preprovision_asks_for_region_on_first_run(self):
        result, environment_changes = self.run_preprovision(
            "swedencentral\nyes\n", location=""
        )

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Azure region for the workshop resources", result.stdout)
        self.assertIn("AZURE_LOCATION=swedencentral", environment_changes)
        self.assertIn(f"AZURE_SUBSCRIPTION_ID={SUBSCRIPTION}", environment_changes)
        self.assertIn("WORKSHOP_SETUP_MODE=quick", environment_changes)

    def test_preprovision_explains_how_to_set_region_without_a_prompt(self):
        result, environment_changes = self.run_preprovision("", location="")

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("azd env set AZURE_LOCATION <region>", result.stdout)
        self.assertNotIn("AZURE_LOCATION=", environment_changes)

    def test_preprovision_refuses_unavailable_foundry_domain(self):
        result, environment_changes = self.run_preprovision(
            "yes\n", domain_available=False
        )

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Foundry account name is unavailable", result.stdout)
        self.assertEqual(environment_changes, "")

    def test_preprovision_plans_default_embedding_capacity(self):
        result, _ = self.run_preprovision("yes\n")

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("(GlobalStandard, capacity 50)", result.stdout)

    def test_preprovision_refuses_when_chat_model_quota_is_short(self):
        result, environment_changes = self.run_preprovision(
            "yes\n",
            usage={
                "OpenAI.GlobalStandard.gpt-6-luna": 5,
                "OpenAI.GlobalStandard.text-embedding-3-small": 1000,
            },
        )

        self.assertNotEqual(result.returncode, 0)
        self.assertIn(
            "Not enough chat model quota for OpenAI.GlobalStandard.gpt-6-luna in "
            "swedencentral: 5 available, 50 requested.",
            result.stdout,
        )
        self.assertNotIn("Approve these changes?", result.stdout)
        self.assertEqual(environment_changes, "")

    def test_preprovision_suggests_other_embedding_model_when_quota_is_short(self):
        result, environment_changes = self.run_preprovision(
            "yes\n",
            usage={
                "OpenAI.GlobalStandard.gpt-6-luna": 1000,
                "OpenAI.GlobalStandard.text-embedding-3-small": 0,
                "OpenAI.GlobalStandard.text-embedding-3-large": 1000,
            },
        )

        self.assertNotEqual(result.returncode, 0)
        self.assertIn(
            "Not enough embedding quota for "
            "OpenAI.GlobalStandard.text-embedding-3-small",
            result.stdout,
        )
        self.assertIn(
            "set WORKSHOP_EMBEDDING_MODEL to text-embedding-3-large",
            result.stdout,
        )
        self.assertEqual(environment_changes, "")

    def test_preprovision_accepts_explicit_noninteractive_approval(self):
        result, environment_changes = self.run_preprovision("", "true")

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn("Approve these changes?", result.stdout)
        self.assertIn("WORKSHOP_SETUP_MODE=quick", environment_changes)

    def test_preprovision_preserves_role_grant_opt_out(self):
        result, environment_changes = self.run_preprovision("yes\n", grant_roles="false")

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Automatic role assignments: disabled", result.stdout)
        self.assertIn("WORKSHOP_GRANT_ROLES=false", environment_changes)

    def test_preprovision_allows_repeating_owned_environment(self):
        result, environment_changes = self.run_preprovision(
            "yes\n", group_exists=True
        )

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Approve these changes?", result.stdout)
        self.assertIn("WORKSHOP_SETUP_MODE=quick", environment_changes)

    def test_preprovision_refuses_existing_unowned_environment(self):
        result, environment_changes = self.run_preprovision(
            "yes\n", group_exists=True, group_owner="someone-else"
        )

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("not owned by this quick setup", result.stdout)
        self.assertEqual(environment_changes, "")

    def test_preprovision_refuses_unsupported_hosted_agent_region(self):
        result, environment_changes = self.run_preprovision(
            "yes\n", location="northpolaris"
        )

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("not a supported hosted-agent region", result.stdout)
        self.assertEqual(environment_changes, "")

    def test_preprovision_names_are_unique_to_signed_in_principal(self):
        first, _ = self.run_preprovision("yes\n")
        second, _ = self.run_preprovision(
            "yes\n", principal_id="11111111-1111-1111-1111-111111111111"
        )

        self.assertIn("rg-workshop-test-re4bk", first.stdout)
        self.assertIn("rg-workshop-test-5qjbd", second.stdout)
        self.assertNotEqual(first.stdout, second.stdout)

    def test_postprovision_reports_opted_out_roles_without_failing(self):
        environment = f"quick-test-{uuid4().hex[:8]}"
        principal_id = "00000000-0000-0000-0000-000000000005"
        account = quick_account_name(SUBSCRIPTION, environment, principal_id)
        project = quick_project_name(environment)
        resource_group = quick_resource_group(environment, principal_id)
        workspace, app_insights = monitoring_names(account)
        account_id = (
            f"/subscriptions/{SUBSCRIPTION}/resourceGroups/{resource_group}"
            f"/providers/Microsoft.CognitiveServices/accounts/{account}"
        )
        search_id = (
            f"/subscriptions/{SUBSCRIPTION}/resourceGroups/{resource_group}"
            f"/providers/Microsoft.Search/searchServices/{search_name(account)}"
        )
        settings = {
            "WORKSHOP_SETUP_MODE": "quick",
            "WORKSHOP_GRANT_ROLES": "false",
            "WORKSHOP_ACCOUNT": account,
            "WORKSHOP_PROJECT": project,
            "WORKSHOP_OWNER_TOKEN": quick_owner_token(
                SUBSCRIPTION, environment, principal_id
            ),
            "WORKSHOP_DEPLOYMENT_ID": "test-run",
            "WORKSHOP_EMBEDDING_MODEL": "text-embedding-3-small",
            "WORKSHOP_EMBEDDING_MODEL_VERSION": "1",
            "WORKSHOP_MODEL_NAME": "gpt-4o",
            "WORKSHOP_MODEL_VERSION": "2024-11-20",
            "AZURE_RESOURCE_GROUP": resource_group,
            "FOUNDRY_PROJECT_ENDPOINT": "https://example.test/api/projects/project",
            "FOUNDRY_MODEL": "gpt-4o",
            "AZURE_AI_PROJECT_ID": f"{account_id}/projects/{project}",
            "AZURE_AI_PROJECT_IDENTITY_PRINCIPAL_ID": (
                "00000000-0000-0000-0000-000000000003"
            ),
            "AZURE_AI_SEARCH_SERVICE_ID": search_id,
            "AZURE_AI_SEARCH_ENDPOINT": f"https://{search_name(account)}.search.windows.net",
            "AZURE_AI_SEARCH_PRINCIPAL_ID": "00000000-0000-0000-0000-000000000004",
            "AZURE_AI_EMBEDDING_DEPLOYMENT": "text-embedding-3-small",
            "AZURE_APPLICATION_INSIGHTS_RESOURCE_ID": (
                f"/subscriptions/{SUBSCRIPTION}/resourceGroups/{resource_group}"
                f"/providers/Microsoft.Insights/components/{app_insights}"
            ),
            "AZURE_APPLICATION_INSIGHTS_APP_ID": "app-insights-id",
            "AZURE_LOG_ANALYTICS_WORKSPACE_RESOURCE_ID": (
                f"/subscriptions/{SUBSCRIPTION}/resourceGroups/{resource_group}"
                f"/providers/Microsoft.OperationalInsights/workspaces/{workspace}"
            ),
            "AZURE_MONITORING_CONNECTION_ID": (
                f"{account_id}/projects/{project}/connections/workshop-monitoring"
            ),
        }
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            fake_az = root / "az"
            fake_az.write_text(
                "#!/usr/bin/env python3\n"
                "import json, sys\n"
                "a=sys.argv[1:]\n"
                "if a[:3]==['ad','signed-in-user','show']:\n"
                " print('00000000-0000-0000-0000-000000000005')\n"
                "elif a[:3]==['role','assignment','list']: print('[]')\n"
                "elif a[:2]==['resource','show'] and '/workspaces/' in a[a.index('--ids')+1]:\n"
                " print(json.dumps({'properties':{'features':"
                "{'enableLogAccessUsingOnlyResourcePermissions':True}}}))\n"
                "else: sys.exit(1)\n"
            )
            fake_az.chmod(0o755)
            fake_azd = root / "azd"
            fake_azd.write_text(
                "#!/usr/bin/env python3\n"
                "import json, os, sys\n"
                f"settings={settings!r}\n"
                "a=sys.argv[1:]\n"
                "if a[:2]==['env','get-value']:\n"
                " print(settings.get(a[2],''))\n"
                "elif a[:2]==['env','set']:\n"
                " with open(os.environ['AZD_LOG'],'a') as log: "
                "log.write(a[2]+'\\n')\n"
                "else: sys.exit(1)\n"
            )
            fake_azd.chmod(0o755)
            process_env = {
                **os.environ,
                "PATH": str(root) + os.pathsep + os.environ["PATH"],
                "AZURE_ENV_NAME": environment,
                "AZURE_SUBSCRIPTION_ID": SUBSCRIPTION,
                "AZD_LOG": str(root / "azd.log"),
            }
            process_env.pop("AZURE_PRINCIPAL_ID", None)
            result = subprocess.run(
                [sys.executable, str(HOOK), "postprovision"],
                capture_output=True,
                text=True,
                cwd=HOOK.parent,
                env=process_env,
            )
            log_file = root / "azd.log"
            aliases = log_file.read_text() if log_file.exists() else ""

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Monitoring readiness: not ready", result.stdout)
        self.assertIn("az role assignment create", result.stdout)
        # The workspace allows resource-context access, so trace reads need
        # Log Analytics Reader on Application Insights only.
        reader_commands = [
            line for line in result.stdout.splitlines()
            if '--role "Log Analytics Reader"' in line
        ]
        self.assertEqual(len(reader_commands), 1, result.stdout)
        self.assertIn(
            f'--scope "{settings["AZURE_APPLICATION_INSIGHTS_RESOURCE_ID"]}"',
            reader_commands[0],
        )
        self.assertNotIn(
            settings["AZURE_LOG_ANALYTICS_WORKSPACE_RESOURCE_ID"], result.stdout
        )
        self.assertIn("Agent deployment readiness: not ready", result.stdout)
        self.assertIn('--role "Foundry Project Manager"', result.stdout)
        self.assertIn(f"{account_id}/projects/{project}", result.stdout)
        self.assertIn("readiness checks not ready", result.stdout)
        self.assertIn("MEMORY_STORE_EMBEDDING_MODEL_DEPLOYMENT_NAME", aliases)


@unittest.skipUnless(shutil.which("azd"), "Azure Developer CLI is required")
class QuickPathHookOutputTests(unittest.TestCase):
    def test_postprovision_displays_readiness_in_both_shells(self):
        config = (HOOK.parent / "azure.yaml").read_text()
        parts = config.split("  postprovision:\n", 1)
        self.assertEqual(len(parts), 2)
        runtime_platform = "windows" if os.name == "nt" else "posix"

        for platform in ("posix", "windows"):
            with self.subTest(platform=platform):
                match = re.search(
                    rf"(?m)^    {platform}:\n((?:^      [^\n]*\n?)*)", parts[1]
                )
                self.assertIsNotNone(match)
                section = match.group(1)
                shell = re.search(r"(?m)^      shell: (\S+)$", section)
                self.assertIsNotNone(shell)
                if not shutil.which(shell.group(1)):
                    self.skipTest(f"{shell.group(1)} is not available")
                section, count = re.subn(
                    r"(?m)^      run: .*$",
                    "      run: echo READINESS_SENTINEL",
                    section,
                )
                self.assertEqual(count, 1)
                with tempfile.TemporaryDirectory() as temp:
                    root = Path(temp)
                    (root / "azure.yaml").write_text(
                        "name: hook-output-test\n"
                        "hooks:\n"
                        "  postrestore:\n"
                        f"    {runtime_platform}:\n"
                        f"{section}"
                    )
                    initialized = subprocess.run(
                        ["azd", "-C", temp, "env", "new", "hook-test", "--no-prompt"],
                        capture_output=True,
                        text=True,
                        check=False,
                    )
                    self.assertEqual(initialized.returncode, 0)
                    result = subprocess.run(
                        ["azd", "-C", temp, "restore", "--all", "--no-prompt"],
                        capture_output=True,
                        text=True,
                        check=False,
                    )
                self.assertEqual(result.returncode, 0)
                self.assertTrue(
                    "READINESS_SENTINEL" in result.stdout + result.stderr,
                    "azd suppressed the post-provision readiness output",
                )


class QuickPathInfrastructureTests(unittest.TestCase):
    @unittest.skipUnless(
        os.name != "nt" and shutil.which("azd") and shutil.which("uv"),
        "The offline azd hook check needs azd, uv, and a POSIX shell",
    )
    def test_real_azd_opt_out_hook_skips_both_configured_services(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            project = root / "setup-foundry"
            project.mkdir()
            package = project / "setup_foundry"
            package.mkdir()
            shutil.copyfile(HOOK, project / "hooks.py")
            for name in ("__init__.py", "shared.py"):
                shutil.copyfile(HOOK.parent / "setup_foundry" / name, package / name)

            api_project = project / "inventory-api"
            api_project.mkdir(parents=True)
            (api_project / "Dockerfile").write_text("FROM scratch\n")
            (project / "inventory-mcp").mkdir()
            (project / "inventory-mcp" / "Dockerfile").write_text("FROM scratch\n")
            shutil.copyfile(HOOK.parent / "azure.yaml", project / "azure.yaml")
            home = root / "home"
            home.mkdir()
            bin_dir = root / "bin"
            bin_dir.mkdir()
            for name in ("az", "docker", "podman"):
                executable = bin_dir / name
                executable.write_text("#!/bin/sh\ntouch \"$UNEXPECTED_COMMAND\"\nexit 1\n")
                executable.chmod(0o755)
            process_env = {
                **{
                    name: value for name, value in os.environ.items()
                    if not name.startswith(("AZURE_", "AZD_", "WORKSHOP_"))
                },
                "HOME": str(home),
                "XDG_CONFIG_HOME": str(root / "config"),
                "AZURE_CONFIG_DIR": str(root / "azure-config"),
                "AZURE_DEV_COLLECT_TELEMETRY": "no",
                "AZURE_DEV_USER_AGENT": "microsoft_foundry_skill",
                "CI": "true",
                "PATH": str(bin_dir) + os.pathsep + os.environ["PATH"],
                "UNEXPECTED_COMMAND": str(root / "unexpected-command"),
            }

            def azd(*args):
                return subprocess.run(
                    [shutil.which("azd"), "-C", str(project), *args, "--no-prompt"],
                    capture_output=True,
                    text=True,
                    env=process_env,
                    check=False,
                    timeout=45,
                )

            self.assertEqual(
                azd("env", "new", "optout-test", "--subscription", SUBSCRIPTION,
                    "--location", "swedencentral").returncode,
                0, "Could not initialize the isolated azd environment",
            )
            self.assertEqual(
                azd("env", "set", "WORKSHOP_DEPLOY_INVENTORY_APPS", "false").returncode,
                0, "Could not set the isolated opt-out",
            )
            hook = azd("hooks", "run", "postup")
            self.assertEqual(hook.returncode, 0, "The isolated opt-out hook failed")
            self.assertIn("Inventory API readiness: skipped", hook.stdout)
            self.assertIn("Inventory MCP readiness: skipped", hook.stdout)
            self.assertFalse((root / "unexpected-command").exists())

    @unittest.skipUnless(shutil.which("az"), "Azure CLI is required to compile Bicep")
    def test_retry_does_not_replace_a_running_api_before_draining(self):
        result = subprocess.run(
            [
                "az", "bicep", "build", "--file",
                str(HOOK.parent / "infra" / "main.bicep"), "--stdout",
                "--only-show-errors",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

        def find_resource(value, resource_type):
            if isinstance(value, dict):
                if value.get("type") == resource_type:
                    return value
                for child in value.values():
                    found = find_resource(child, resource_type)
                    if found is not None:
                        return found
            elif isinstance(value, list):
                for child in value:
                    found = find_resource(child, resource_type)
                    if found is not None:
                        return found
            return None

        template = json.loads(result.stdout)
        app = find_resource(template, "Microsoft.App/containerApps")
        self.assertIsNotNone(app)
        self.assertIn("onlyIfNotExists", app.get("@options", {}))
        auth = find_resource(template, "Microsoft.App/containerApps/authConfigs")
        self.assertIsNotNone(auth)
        self.assertIn("onlyIfNotExists", auth.get("@options", {}))
        clients = auth["properties"]["identityProviders"]["azureActiveDirectory"][
            "validation"
        ]["defaultAuthorizationPolicy"]["allowedApplications"]
        self.assertEqual(len(clients), 1)
        self.assertIn("azureCliClientId", clients[0])

    @unittest.skipUnless(shutil.which("az"), "Azure CLI is required for Bicep snapshots")
    def test_inventory_setup_uses_single_replica_without_snapshot_storage(self):
        version = subprocess.run(
            ["az", "bicep", "version"], capture_output=True, text=True, check=False
        )
        match = re.search(r"Bicep CLI version (\d+)\.(\d+)\.(\d+)", version.stdout)
        if not match or tuple(map(int, match.groups())) < (0, 41, 2):
            self.skipTest("Bicep CLI 0.41.2 or later is required for snapshots")
        with tempfile.TemporaryDirectory() as temp:
            parameters = Path(temp) / "inventory.bicepparam"
            template = Path(os.path.relpath(HOOK.parent / "infra" / "main.bicep", temp))
            parameters.write_text(
                f"using '{template.as_posix()}'\n"
                "param location = 'swedencentral'\n"
                "param environmentName = 'workshop-test'\n"
                f"param principalId = '{PRINCIPAL_ID}'\n"
                "param reuseResourceGroup = 'true'\n"
                "param grantRoles = 'True'\n"
            )
            result = subprocess.run(
                [
                    "az", "bicep", "snapshot", "--file", str(parameters),
                    "--subscription-id", SUBSCRIPTION, "--location",
                    "swedencentral", "--only-show-errors",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            snapshot = json.loads(parameters.with_suffix(".snapshot.json").read_text())
            resources = {
                resource["type"]: resource for resource in snapshot["predictedResources"]
            }

        self.assertEqual(resources["Microsoft.ContainerRegistry/registries"]["sku"]["name"], "Basic")
        self.assertIn("Microsoft.ManagedIdentity/userAssignedIdentities", resources)
        self.assertNotIn("Microsoft.Storage/storageAccounts", set(resources))
        self.assertNotIn("Microsoft.App/managedEnvironments/storages", set(resources))
        registrations = [
            resource
            for resource in snapshot["predictedResources"]
            if resource["type"] == "Microsoft.Graph/applications@v1.0"
        ]
        self.assertEqual(len(registrations), 2)
        self.assertTrue(
            all(
                "serviceManagementReference" not in registration["properties"]
                for registration in registrations
            )
        )
        self.assertTrue(any(
            resource["type"] == "Microsoft.Authorization/roleAssignments"
            and str(resource.get("properties", {}).get("roleDefinitionId", "")).endswith(
                "7f951dda-4ed3-4680-a7ca-43fe172d538d"
            )
            for resource in snapshot["predictedResources"]
        ), "Case-insensitive role approval should include the registry pull grant")
        apps = [
            resource for resource in snapshot["predictedResources"]
            if resource["type"] == "Microsoft.App/containerApps"
        ]
        app = next(item for item in apps if item["name"].startswith("api-inventory-"))
        self.assertEqual(app["identity"]["type"], "UserAssigned")
        self.assertEqual(app["properties"]["template"]["scale"]["minReplicas"], 1)
        self.assertEqual(app["properties"]["template"]["scale"]["maxReplicas"], 1)
        self.assertFalse(app["properties"]["template"].get("volumes"))
        api = app["properties"]["template"]["containers"][0]
        self.assertFalse(api.get("volumeMounts"))
        self.assertNotIn("STATE_FILE", {item["name"] for item in api["env"]})
        mcp = next(
            (item for item in apps if item["name"].startswith("mcp-inventory-")), None
        )
        self.assertIsNotNone(mcp)
        self.assertEqual(mcp["identity"]["type"], "UserAssigned")
        self.assertTrue(mcp["properties"]["configuration"]["ingress"]["external"])
        self.assertEqual(mcp["properties"]["configuration"]["ingress"]["targetPort"], 8080)
        self.assertEqual(mcp["properties"]["template"]["scale"]["minReplicas"], 0)
        self.assertEqual(mcp["properties"]["template"]["scale"]["maxReplicas"], 1)

    @unittest.skipUnless(shutil.which("az"), "Azure CLI is required for Bicep snapshots")
    def test_inventory_infrastructure_is_on_by_default_and_absent_when_disabled(self):
        version = subprocess.run(
            ["az", "bicep", "version"], capture_output=True, text=True, check=False
        )
        match = re.search(r"Bicep CLI version (\d+)\.(\d+)\.(\d+)", version.stdout)
        if not match or tuple(map(int, match.groups())) < (0, 41, 2):
            self.skipTest("Bicep CLI 0.41.2 or later is required for snapshots")
        dedicated_types = {
            "Microsoft.App/managedEnvironments",
            "Microsoft.App/containerApps",
            "Microsoft.ContainerRegistry/registries",
            "Microsoft.Storage/storageAccounts",
            "Microsoft.ManagedIdentity/userAssignedIdentities",
        }
        with tempfile.TemporaryDirectory() as temp:
            template = Path(os.path.relpath(HOOK.parent / "infra" / "main.bicep", temp))
            for mode in ("default", "disabled", "advanced"):
                with self.subTest(mode=mode):
                    parameters = Path(temp) / f"inventory-{mode}.bicepparam"
                    parameters.write_text(
                        f"using '{template.as_posix()}'\n"
                        "param location = 'swedencentral'\n"
                        "param environmentName = 'workshop-test'\n"
                        f"param principalId = '{PRINCIPAL_ID}'\n"
                        "param reuseResourceGroup = 'true'\n"
                        + (
                            "param deployInventoryApps = 'false'\n"
                            if mode == "disabled"
                            else "param setupMode = 'advanced'\n"
                            if mode == "advanced"
                            else ""
                        )
                    )
                    result = subprocess.run(
                        [
                            "az", "bicep", "snapshot", "--file", str(parameters),
                            "--subscription-id", SUBSCRIPTION, "--location",
                            "swedencentral", "--only-show-errors",
                        ],
                        capture_output=True,
                        text=True,
                        check=False,
                    )
                    self.assertEqual(result.returncode, 0, result.stderr)
                    snapshot = json.loads(
                        parameters.with_suffix(".snapshot.json").read_text()
                    )
                    types = {resource["type"] for resource in snapshot["predictedResources"]}
                    if mode == "default":
                        self.assertIn("Microsoft.App/managedEnvironments", types)
                    else:
                        self.assertTrue(types.isdisjoint(dedicated_types), types)

    @unittest.skipUnless(shutil.which("az"), "Azure CLI is required for Bicep snapshots")
    def test_web_chat_registration_is_on_by_default_and_absent_when_skipped(self):
        az = shutil.which("az")
        assert az is not None
        version = subprocess.run(
            [az, "bicep", "version"], capture_output=True, text=True, check=False
        )
        match = re.search(r"Bicep CLI version (\d+)\.(\d+)\.(\d+)", version.stdout)
        if not match or tuple(map(int, match.groups())) < (0, 41, 2):
            self.skipTest("Bicep CLI 0.41.2 or later is required for snapshots")
        azd_parameters = json.loads(
            (HOOK.parent / "infra" / "main.parameters.json").read_text()
        )["parameters"]
        self.assertEqual(
            azd_parameters["deployWebChatAuth"]["value"],
            "${WORKSHOP_DEPLOY_WEBCHAT_AUTH=true}",
        )
        self.assertEqual(
            azd_parameters["webChatOrigin"]["value"],
            "${WORKSHOP_WEBCHAT_ORIGIN=http://localhost:5173}",
        )
        with tempfile.TemporaryDirectory() as temp:
            template = Path(os.path.relpath(HOOK.parent / "infra" / "main.bicep", temp))
            for mode in ("default", "https", "disabled", "advanced", "configured"):
                with self.subTest(mode=mode):
                    use_https = mode in {"https", "configured"}
                    parameters = Path(temp) / f"webchat-{mode}.bicepparam"
                    parameters.write_text(
                        f"using '{template.as_posix()}'\n"
                        "param location = 'swedencentral'\n"
                        "param environmentName = 'workshop-test'\n"
                        f"param principalId = '{PRINCIPAL_ID}'\n"
                        "param reuseResourceGroup = 'true'\n"
                        + (
                            "param serviceManagementReference = 'test-reference'\n"
                            if mode == "configured"
                            else "param deployInventoryApps = 'false'\n"
                        )
                        + (
                            "param webChatOrigin = 'https://localhost:5173'\n"
                            if use_https
                            else "param deployWebChatAuth = 'false'\n"
                            if mode == "disabled"
                            else "param setupMode = 'advanced'\n"
                            if mode == "advanced"
                            else ""
                        )
                    )
                    result = subprocess.run(
                        [
                            az, "bicep", "snapshot", "--file", str(parameters),
                            "--subscription-id", SUBSCRIPTION, "--location",
                            "swedencentral", "--only-show-errors",
                        ],
                        capture_output=True,
                        text=True,
                        check=False,
                    )
                    self.assertEqual(result.returncode, 0, result.stderr)
                    snapshot = json.loads(
                        parameters.with_suffix(".snapshot.json").read_text()
                    )
                    types = {resource["type"] for resource in snapshot["predictedResources"]}
                    for resource_type in (
                        "Microsoft.Graph/applications@v1.0",
                        "Microsoft.Graph/servicePrincipals@v1.0",
                    ):
                        self.assertEqual(
                            resource_type in types,
                            mode in {"default", "https", "configured"},
                            types,
                        )
                    if mode in {"default", "https", "configured"}:
                        apps = [
                            resource for resource in snapshot["predictedResources"]
                            if resource["type"] == "Microsoft.Graph/applications@v1.0"
                        ]
                        app = next(
                            resource
                            for resource in apps
                            if "foundry-workshop-webchat-"
                            in resource["properties"]["uniqueName"]
                        )
                        expected_redirect = (
                            "https://localhost:5173/"
                            if use_https
                            else "http://localhost:5173/"
                        )
                        self.assertEqual(app["properties"]["signInAudience"], "AzureADMyOrg")
                        if mode == "configured":
                            self.assertEqual(len(apps), 2)
                            self.assertTrue(
                                all(
                                    item["properties"]["serviceManagementReference"]
                                    == "test-reference"
                                    for item in apps
                                )
                            )
                        else:
                            self.assertEqual(len(apps), 1)
                            self.assertNotIn(
                                "serviceManagementReference", app["properties"]
                            )
                        self.assertEqual(
                            app["properties"]["spa"]["redirectUris"], [expected_redirect]
                        )
                        self.assertEqual(
                            app["properties"]["requiredResourceAccess"],
                            [
                                {
                                    "resourceAppId": "18a66f5f-dbdf-4c17-9dd7-1634712a9cbe",
                                    "resourceAccess": [{
                                        "id": "1a7925b5-f871-417a-9b8b-303f9f29fa10",
                                        "type": "Scope",
                                    }],
                                },
                                {
                                    "resourceAppId": "ca7f3f0b-7d91-482c-8e09-c5d840d0eac5",
                                    "resourceAccess": [{
                                        "id": "e8dac03d-d467-4a7e-9293-9cca7df08b31",
                                        "type": "Scope",
                                    }],
                                },
                                {
                                    "resourceAppId": "e933bd07-d2ee-4f1d-933c-3752b819567b",
                                    "resourceAccess": [{
                                        "id": "8a4fc8e7-d346-4d67-a1d3-e83b55cf3659",
                                        "type": "Scope",
                                    }],
                                },
                            ],
                        )

    @unittest.skipUnless(shutil.which("az"), "Azure CLI is required to compile Bicep")
    def test_app_registrations_precede_foundation_provisioning(self):
        result = subprocess.run(
            [
                "az",
                "bicep",
                "build",
                "--file",
                str(HOOK.parent / "infra" / "guarded-foundation.bicep"),
                "--stdout",
                "--only-show-errors",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        resources = json.loads(result.stdout)["resources"]
        if isinstance(resources, dict):
            resources = list(resources.values())

        foundation = next(
            resource
            for resource in resources
            if resource.get("type") == "Microsoft.Resources/deployments"
            and "foundation-{0}" in resource.get("name", "")
        )
        dependencies = foundation.get("dependsOn", [])
        for module_name in ("inventory-entra", "webchat-entra"):
            self.assertTrue(
                any(module_name in dependency for dependency in dependencies),
                f"The foundation deployment must wait for {module_name}.",
            )

    @unittest.skipUnless(shutil.which("az"), "Azure CLI is required for Bicep snapshots")
    def test_web_chat_registration_requires_an_owned_group(self):
        version = subprocess.run(
            ["az", "bicep", "version"], capture_output=True, text=True, check=False
        )
        match = re.search(r"Bicep CLI version (\d+)\.(\d+)\.(\d+)", version.stdout)
        if not match or tuple(map(int, match.groups())) < (0, 41, 2):
            self.skipTest("Bicep CLI 0.41.2 or later is required for snapshots")
        template = HOOK.parent / "infra" / "guarded-foundation.bicep"
        build = subprocess.run(
            ["az", "bicep", "build", "--file", str(template), "--stdout", "--only-show-errors"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(build.returncode, 0, build.stderr)
        definitions = json.loads(build.stdout)["parameters"]
        values = {
            "groupOwner": "someone-else",
            "ownerToken": "workshop-owner",
            "setupMode": "quick",
            "deployInventoryApps": "false",
            "deployWebChatAuth": "true",
            "modelCapacity": "50",
            "embeddingCapacity": "50",
        }
        with tempfile.TemporaryDirectory() as temp:
            parameters = Path(temp) / "unowned.bicepparam"
            relative_template = Path(os.path.relpath(template, temp)).as_posix()
            parameters.write_text(
                f"using '{relative_template}'\n"
                + "".join(
                    f"param {name} = '{values.get(name, 'test')}'\n"
                    for name, definition in definitions.items()
                    if "defaultValue" not in definition or name in values
                )
            )
            result = subprocess.run(
                [
                    "az", "bicep", "snapshot", "--file", str(parameters),
                    "--subscription-id", SUBSCRIPTION, "--location",
                    "swedencentral", "--only-show-errors",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            snapshot = json.loads(parameters.with_suffix(".snapshot.json").read_text())
        types = {resource["type"] for resource in snapshot["predictedResources"]}
        self.assertNotIn("Microsoft.Graph/applications@v1.0", types)
        self.assertNotIn("Microsoft.Graph/servicePrincipals@v1.0", types)

    @unittest.skipUnless(shutil.which("az"), "Azure CLI is required to compile Bicep")
    def test_account_child_writes_are_serialized(self):
        result = subprocess.run(
            [
                "az",
                "bicep",
                "build",
                "--file",
                str(HOOK.parent / "infra" / "foundation-children.bicep"),
                "--stdout",
                "--only-show-errors",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        resources = json.loads(result.stdout)["resources"]

        def resource_entries(items):
            return items.values() if isinstance(items, dict) else items

        def contains_resource_type(resource, resource_type):
            if resource["type"] == resource_type:
                return True
            nested = (resource.get("properties") or {}).get("template")
            return bool(
                nested
                and any(
                    contains_resource_type(child, resource_type)
                    for child in resource_entries(nested.get("resources", []))
                )
            )

        project = next(
            name for name, resource in resources.items()
            if resource["type"] == "Microsoft.CognitiveServices/accounts/projects"
        )
        model = next(
            name for name, resource in resources.items()
            if resource["type"] == "Microsoft.CognitiveServices/accounts/deployments"
        )
        monitoring = next(
            name for name, resource in resources.items()
            if resource["type"] == "Microsoft.Resources/deployments"
            and contains_resource_type(
                resource,
                "Microsoft.CognitiveServices/accounts/projects/connections",
            )
        )

        def follows(name, target):
            pending = list(resources[name].get("dependsOn", []))
            seen = set()
            while pending:
                dependency = pending.pop()
                if dependency == target:
                    return True
                if dependency in resources and dependency not in seen:
                    seen.add(dependency)
                    pending.extend(resources[dependency].get("dependsOn", []))
            return False

        self.assertTrue(
            follows(project, model) or follows(model, project),
            "The project and chat deployment must not write the account concurrently.",
        )
        self.assertTrue(
            follows(monitoring, project) and follows(monitoring, model),
            "The monitoring connection must wait for both account writes.",
        )

    @unittest.skipUnless(shutil.which("az"), "Azure CLI is required for Bicep snapshots")
    def test_default_template_produces_valid_resource_names(self):
        version = subprocess.run(
            ["az", "bicep", "version"], capture_output=True, text=True, check=False
        )
        match = re.search(r"Bicep CLI version (\d+)\.(\d+)\.(\d+)", version.stdout)
        if not match or tuple(map(int, match.groups())) < (0, 41, 2):
            self.skipTest("Bicep CLI 0.41.2 or later is required for snapshots")
        snapshot_help = subprocess.run(
            ["az", "bicep", "snapshot", "--help"],
            capture_output=True,
            text=True,
            check=False,
        )
        if snapshot_help.returncode:
            self.skipTest("Azure CLI does not support Bicep snapshots")
        with tempfile.TemporaryDirectory() as temp:
            parameters = Path(temp) / "quick.bicepparam"
            template = Path(os.path.relpath(HOOK.parent / "infra" / "main.bicep", temp))
            parameters.write_text(
                f"using '{template.as_posix()}'\n"
                "param location = 'swedencentral'\n"
                "param environmentName = 'workshop-test'\n"
                f"param principalId = '{PRINCIPAL_ID}'\n"
            )
            result = subprocess.run(
                [
                    "az",
                    "bicep",
                    "snapshot",
                    "--file",
                    str(parameters),
                    "--subscription-id",
                    SUBSCRIPTION,
                    "--location",
                    "swedencentral",
                    "--only-show-errors",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            snapshot = json.loads(parameters.with_suffix(".snapshot.json").read_text())
            resources = {
                resource["type"]: resource for resource in snapshot["predictedResources"]
            }
            self.assertEqual(
                resources["Microsoft.CognitiveServices/accounts"]["name"],
                quick_account_name(SUBSCRIPTION, "workshop-test", PRINCIPAL_ID),
            )
            self.assertTrue(
                resources["Microsoft.Resources/resourceGroups"]["tags"]["workshop-setup-owner"]
                == quick_owner_token(SUBSCRIPTION, "workshop-test", PRINCIPAL_ID),
                "The provisioned resource-group owner must match preflight.",
            )

    @unittest.skipUnless(
        shutil.which("az"), "Azure CLI is required for Bicep snapshots"
    )
    def test_short_name_id_generates_type_prefixed_resource_names(self):
        version = subprocess.run(
            ["az", "bicep", "version"], capture_output=True, text=True, check=False
        )
        match = re.search(r"Bicep CLI version (\d+)\.(\d+)\.(\d+)", version.stdout)
        if not match or tuple(map(int, match.groups())) < (0, 41, 2):
            self.skipTest("Bicep CLI 0.41.2 or later is required for snapshots")
        snapshot_help = subprocess.run(
            ["az", "bicep", "snapshot", "--help"],
            capture_output=True,
            text=True,
            check=False,
        )
        if snapshot_help.returncode:
            self.skipTest("Azure CLI does not support Bicep snapshots")
        with tempfile.TemporaryDirectory() as temp:
            parameters = Path(temp) / "quick.bicepparam"
            template = Path(os.path.relpath(HOOK.parent / "infra" / "main.bicep", temp))
            parameters.write_text(
                f"using '{template.as_posix()}'\n"
                "param location = 'swedencentral'\n"
                "param environmentName = 'workshop-test'\n"
                f"param principalId = '{PRINCIPAL_ID}'\n"
                "param resourceNameId = 're4bk'\n"
                "param resourceNameLabel = 'workshop-test'\n"
            )
            result = subprocess.run(
                [
                    "az",
                    "bicep",
                    "snapshot",
                    "--file",
                    str(parameters),
                    "--subscription-id",
                    SUBSCRIPTION,
                    "--location",
                    "swedencentral",
                    "--only-show-errors",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            snapshot = json.loads(parameters.with_suffix(".snapshot.json").read_text())
            names = {
                resource["type"]: resource["name"]
                for resource in snapshot["predictedResources"]
                if "name" in resource
            }

        expected_names = {
            "Microsoft.Resources/resourceGroups": "rg-workshop-test-re4bk",
            "Microsoft.CognitiveServices/accounts": "aif-workshop-test-re4bk",
            "Microsoft.Search/searchServices": "srch-workshop-test-re4bk",
            "Microsoft.OperationalInsights/workspaces": "log-workshop-test-re4bk",
            "Microsoft.Insights/components": "appin-workshop-test-re4bk",
        }
        for resource_type, expected_name in expected_names.items():
            with self.subTest(resource_type=resource_type):
                self.assertEqual(names[resource_type], expected_name)
        self.assertTrue(
            names["Microsoft.CognitiveServices/accounts/projects"].endswith(
                "/proj-workshop-test-re4bk"
            )
        )

    _snapshots: dict[str, list[dict]] = {}

    def quick_snapshot(self, extra_parameters: str = "") -> list[dict]:
        cached = QuickPathInfrastructureTests._snapshots.get(extra_parameters)
        if cached is not None:
            return cached
        version = subprocess.run(
            ["az", "bicep", "version"], capture_output=True, text=True, check=False
        )
        match = re.search(r"Bicep CLI version (\d+)\.(\d+)\.(\d+)", version.stdout)
        if not match or tuple(map(int, match.groups())) < (0, 41, 2):
            self.skipTest("Bicep CLI 0.41.2 or later is required for snapshots")
        with tempfile.TemporaryDirectory() as temp:
            parameters = Path(temp) / "quick.bicepparam"
            template = Path(os.path.relpath(HOOK.parent / "infra" / "main.bicep", temp))
            parameters.write_text(
                f"using '{template.as_posix()}'\n"
                "param location = 'swedencentral'\n"
                "param environmentName = 'workshop-test'\n"
                f"param principalId = '{PRINCIPAL_ID}'\n"
                + extra_parameters
            )
            result = subprocess.run(
                [
                    "az", "bicep", "snapshot", "--file", str(parameters),
                    "--subscription-id", SUBSCRIPTION, "--location",
                    "swedencentral", "--only-show-errors",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            snapshot = json.loads(parameters.with_suffix(".snapshot.json").read_text())
        QuickPathInfrastructureTests._snapshots[extra_parameters] = (
            snapshot["predictedResources"]
        )
        return snapshot["predictedResources"]

    @staticmethod
    def role_grants(resources: list[dict]) -> set[tuple[str, str, str]]:
        """Return (principal, role ID, scope below the subscription) per grant."""
        return {
            (
                resource["properties"]["principalId"],
                resource["properties"]["roleDefinitionId"].rsplit("/", 1)[-1],
                resource["id"]
                .split("/providers/Microsoft.Authorization/")[0]
                .split("/providers/", 1)[-1],
            )
            for resource in resources
            if resource["type"] == "Microsoft.Authorization/roleAssignments"
        }

    @unittest.skipUnless(shutil.which("az"), "Azure CLI is required for Bicep snapshots")
    def test_quick_template_grants_project_manager_on_the_project_only(self):
        grants = self.role_grants(self.quick_snapshot())
        managers = [
            grant for grant in grants
            if grant[1] == "eadc314b-1a2d-4efa-be10-5d325db5065e"
        ]
        self.assertEqual(len(managers), 1, grants)
        principal, _, scope = managers[0]
        self.assertEqual(principal, PRINCIPAL_ID)
        self.assertRegex(
            scope, r"^Microsoft\.CognitiveServices/accounts/[^/]+/projects/[^/]+$"
        )

    @unittest.skipUnless(shutil.which("az"), "Azure CLI is required for Bicep snapshots")
    def test_quick_template_reads_traces_through_application_insights_only(self):
        resources = self.quick_snapshot()
        workspaces = [
            resource for resource in resources
            if resource["type"] == "Microsoft.OperationalInsights/workspaces"
        ]
        self.assertEqual(len(workspaces), 1)
        self.assertIs(
            workspaces[0]["properties"]["features"][
                "enableLogAccessUsingOnlyResourcePermissions"
            ],
            True,
        )
        reader_scopes = {
            scope for _, role, scope in self.role_grants(resources)
            if role == "73c42c96-874c-492b-b04d-ab87d138a893"
        }
        self.assertEqual(len(reader_scopes), 1, reader_scopes)
        self.assertRegex(
            reader_scopes.pop(), r"^Microsoft\.Insights/components/[^/]+$"
        )

    @unittest.skipUnless(shutil.which("az"), "Azure CLI is required for Bicep snapshots")
    def test_quick_template_routes_inventory_logs_without_the_workspace_key(self):
        resources = self.quick_snapshot()
        environment = next(
            resource for resource in resources
            if resource["type"] == "Microsoft.App/managedEnvironments"
        )
        self.assertEqual(
            environment["properties"]["appLogsConfiguration"],
            {"destination": "azure-monitor"},
        )
        workspace = next(
            resource for resource in resources
            if resource["type"] == "Microsoft.OperationalInsights/workspaces"
        )
        settings = [
            resource for resource in resources
            if resource["type"] == "Microsoft.Insights/diagnosticSettings"
            and resource["id"].startswith(environment["id"] + "/providers/")
        ]
        self.assertEqual(len(settings), 1, settings)
        self.assertEqual(settings[0]["properties"]["workspaceId"], workspace["id"])
        self.assertEqual(
            {
                item["category"] for item in settings[0]["properties"]["logs"]
                if item["enabled"]
            },
            {"ContainerAppConsoleLogs", "ContainerAppSystemLogs"},
        )
        # Older environments keep Log Analytics routing, so the setting is
        # created only when the live environment reports Azure Monitor.
        self.assertIn("appLogsConfiguration", settings[0]["condition"])
        self.assertIn("'azure-monitor'", settings[0]["condition"])

    @unittest.skipUnless(shutil.which("az"), "Azure CLI is required for Bicep snapshots")
    def test_quick_template_sends_audit_logs_only_from_resources_it_creates(self):
        def audit_logs(resources, resource_type):
            settings = [
                resource for resource in resources
                if resource["type"] == "Microsoft.Insights/diagnosticSettings"
                and resource["id"].split("/providers/")[1].startswith(resource_type + "/")
            ]
            return {
                item["category"]
                for setting in settings
                for item in setting["properties"]["logs"]
                if item["enabled"]
            }, settings

        resources = self.quick_snapshot()
        account_logs, account_settings = audit_logs(
            resources, "Microsoft.CognitiveServices/accounts"
        )
        search_logs, search_settings = audit_logs(
            resources, "Microsoft.Search/searchServices"
        )
        self.assertEqual(account_logs, {"Audit", "RequestResponse"})
        self.assertEqual(search_logs, {"OperationLogs"})
        for setting in account_settings + search_settings:
            self.assertIn(
                "AZURE_LOG_ANALYTICS_WORKSPACE_RESOURCE_ID",
                setting["properties"]["workspaceId"],
            )

        # A reused Foundry project's account keeps its owner's log settings.
        reused = self.quick_snapshot(
            "param setupMode = 'advanced'\n"
            "param reuseFoundryProject = 'true'\n"
            "param grantRoles = 'false'\n"
        )
        self.assertEqual(
            audit_logs(reused, "Microsoft.CognitiveServices/accounts")[1], []
        )


def fake_token(claims):
    def encode(value):
        raw = json.dumps(value).encode()
        return shared.base64.urlsafe_b64encode(raw).decode().rstrip("=")

    return {"accessToken": f"{encode({'alg': 'none'})}.{encode(claims)}.signature"}


def completed(returncode=0, stdout=""):
    return subprocess.CompletedProcess([], returncode, stdout=stdout, stderr="")


class LearnerIdentityTests(unittest.TestCase):
    USER_TOKEN = fake_token({"oid": PRINCIPAL_ID, "scp": "user_impersonation"})

    def resolve(self, token, graph=None, account=None, configured=None):
        def az_json(*args, **_):
            if args[:2] == ("account", "get-access-token"):
                return token
            if args[:2] == ("account", "show"):
                return account
            return None

        graph = graph or completed(1)
        with mock.patch.object(shared, "az_json", side_effect=az_json), \
                mock.patch.object(shared.subprocess, "run", return_value=graph) as run:
            return shared.resolve_learner_identity(configured), run

    def test_token_claim_is_used_when_the_directory_lookup_is_blocked(self):
        identity, run = self.resolve(self.USER_TOKEN)

        self.assertEqual(identity, shared.LearnerIdentity(PRINCIPAL_ID, "token", None))
        run.assert_not_called()

    def test_graph_is_the_last_fallback(self):
        identity, _ = self.resolve({"accessToken": "opaque"}, completed(0, PRINCIPAL_ID + "\n"))

        self.assertEqual(identity, shared.LearnerIdentity(PRINCIPAL_ID, "graph", None))

    def test_configured_principal_id_wins_without_calling_azure_cli(self):
        identity, run = self.resolve(None, configured=PRINCIPAL_ID)

        self.assertEqual(identity.source, "AZURE_PRINCIPAL_ID")
        run.assert_not_called()

    def test_each_failure_has_its_own_message(self):
        cases = {
            "not_signed_in": self.resolve(None)[0],
            "service_principal": self.resolve(fake_token({"oid": PRINCIPAL_ID, "idtyp": "app"}))[0],
            "directory_lookup_blocked": self.resolve(fake_token({"scp": "user_impersonation"}))[0],
            "invalid_principal_id": self.resolve(None, configured="someone@example.com")[0],
        }
        for failure, identity in cases.items():
            with self.subTest(failure=failure):
                self.assertIsNone(identity.principal_id)
                self.assertEqual(identity.failure, failure)
        self.assertEqual(len({identity.message for identity in cases.values()}), len(cases))

    def test_service_principal_sign_in_is_detected_when_token_and_graph_fail(self):
        identity, _ = self.resolve(None, account={"user": {"type": "servicePrincipal"}})

        self.assertEqual(identity.failure, "service_principal")

    def resolve_for_subscription(self, token, tenants, can_use_subscription=True):
        calls = []

        def az_json(*args, **_):
            calls.append(args)
            if args[:2] == ("account", "get-access-token"):
                return token
            if args[:2] == ("account", "show"):
                if "--subscription" in args and not can_use_subscription:
                    return None
                if "tenantId" in args:
                    return tenants["selected" if "--subscription" in args else "current"]
                return {}
            return None

        with mock.patch.object(shared, "az_json", side_effect=az_json), \
                mock.patch.object(shared.subprocess, "run", return_value=completed(1)) as run:
            identity = shared.resolve_learner_identity(subscription=SUBSCRIPTION)
        return identity, calls, run

    def test_token_is_requested_for_the_selected_subscription(self):
        identity, calls, _ = self.resolve_for_subscription(self.USER_TOKEN, {})

        self.assertEqual(identity.principal_id, PRINCIPAL_ID)
        self.assertIn(
            ("account", "get-access-token", "--resource", shared.ARM_RESOURCE,
             "--subscription", SUBSCRIPTION),
            calls,
        )

    def test_graph_is_not_used_for_a_subscription_in_another_tenant(self):
        tenants = {
            "selected": "00000000-0000-0000-0000-0000000000aa",
            "current": "00000000-0000-0000-0000-0000000000bb",
        }
        identity, _, run = self.resolve_for_subscription({"accessToken": "opaque"}, tenants)

        self.assertEqual(identity.failure, "other_tenant")
        run.assert_not_called()

    def test_subscription_that_azure_cli_cannot_use_is_reported(self):
        identity, _, _ = self.resolve_for_subscription(None, {}, can_use_subscription=False)

        self.assertEqual(identity.failure, "subscription_not_in_cli")

    def test_signed_out_cli_is_not_blamed_on_the_subscription(self):
        with mock.patch.object(shared, "az_json", return_value=None), \
                mock.patch.object(shared.subprocess, "run", return_value=completed(1)):
            identity = shared.resolve_learner_identity(subscription=SUBSCRIPTION)

        self.assertEqual(identity.failure, "not_signed_in")

    def test_mismatched_az_and_azd_accounts_are_detected(self):
        az_account = {"user": {"name": "Learner@Example.com", "type": "user"}}
        cases = (
            ("learner@example.com", 0, False),
            ("other@example.com", 0, True),
            ("other@example.com", 1, False),
        )
        for email, returncode, expected in cases:
            status = json.dumps({"status": "authenticated", "type": "user", "email": email})
            with self.subTest(email=email, returncode=returncode), \
                    mock.patch.object(shared, "az_json", return_value=az_account), \
                    mock.patch.object(
                        shared.subprocess, "run", return_value=completed(returncode, status)
                    ):
                self.assertIs(shared.signed_in_accounts_differ(), expected)

    def run_preprovision(self, identity=None, accounts_differ=False):
        output = io.StringIO()
        identity_patch = (
            mock.patch.object(hooks, "learner_identity", return_value=identity)
            if identity else contextlib.nullcontext()
        )
        with tempfile.TemporaryDirectory() as temp, \
                mock.patch.object(hooks, "ROOT", Path(temp)), \
                mock.patch.dict(os.environ, {"AZURE_ENV_NAME": "workshop-test"}), \
                mock.patch.dict(os.environ, {"AZURE_PRINCIPAL_ID": ""}), \
                mock.patch.object(hooks, "setting", side_effect=lambda name, fallback=None: fallback), \
                mock.patch.object(hooks, "current_subscription", return_value=SUBSCRIPTION), \
                identity_patch, \
                mock.patch.object(hooks, "signed_in_accounts_differ", return_value=accounts_differ), \
                mock.patch.object(hooks, "ask_for_location", return_value=None), \
                contextlib.redirect_stdout(output):
            code = hooks.preprovision()
        return code, output.getvalue()

    def test_preprovision_prints_the_specific_failure_without_token_values(self):
        token = fake_token({"scp": "user_impersonation"})
        with mock.patch.object(shared, "az_json", return_value=token), \
                mock.patch.object(shared.subprocess, "run", return_value=completed(1)):
            code, output = self.run_preprovision()

        self.assertEqual(code, 1)
        self.assertIn(shared.LEARNER_IDENTITY_MESSAGES["directory_lookup_blocked"], output)
        self.assertNotIn(token["accessToken"], output)

    def test_preprovision_stops_when_az_and_azd_accounts_differ(self):
        identity = shared.LearnerIdentity(PRINCIPAL_ID, "token", None)
        code, output = self.run_preprovision(identity, accounts_differ=True)

        self.assertEqual(code, 1)
        self.assertIn(shared.ACCOUNT_MISMATCH, output)

    def test_setup_uses_the_configured_principal_id(self):
        spec = importlib.util.spec_from_file_location("setup_under_test", HOOK.parent / "setup.py")
        setup = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(setup)
        args = Namespace(environment="workshop-test")
        with mock.patch.object(setup, "get_setting", return_value=PRINCIPAL_ID), \
                mock.patch.dict(os.environ, {"AZURE_PRINCIPAL_ID": ""}), \
                mock.patch.object(shared.subprocess, "run") as run:
            identity = setup.learner_identity(args)

        self.assertEqual(identity, shared.LearnerIdentity(PRINCIPAL_ID, "AZURE_PRINCIPAL_ID", None))
        run.assert_not_called()


class InventoryMcpAccessTests(unittest.TestCase):
    SETTINGS = {
        "INVENTORY_MCP_SP_ID": "resource-sp",
        "INVENTORY_MCP_READ_ROLE_ID": "read-role",
        "AZURE_AI_PROJECT_IDENTITY_PRINCIPAL_ID": "project-principal",
    }

    def grant(self, az_rest, grant_roles="true"):
        settings = {**self.SETTINGS, "WORKSHOP_GRANT_ROLES": grant_roles}
        output = io.StringIO()
        with mock.patch.object(
            hooks, "setting", side_effect=lambda name, fallback=None: settings.get(name, fallback)
        ), mock.patch.object(hooks, "current_principal_id", return_value=PRINCIPAL_ID), \
                mock.patch.object(hooks, "az_rest", side_effect=az_rest) as rest, \
                mock.patch.object(hooks.time, "sleep"), contextlib.redirect_stdout(output):
            hooks.grant_inventory_mcp_access()
        return output.getvalue(), rest

    def test_assigns_the_read_role_to_the_user_and_project_identity(self):
        def az_rest(method, url, **_):
            return {"value": []} if method == "GET" else {}

        output, rest = self.grant(az_rest)

        self.assertIn("Inventory.Read assigned to you", output)
        self.assertIn("Inventory.Read assigned to the project identity", output)
        post = [call for call in rest.call_args_list if call.args[0] == "POST"]
        self.assertEqual(
            [call.kwargs["body"]["principalId"] for call in post],
            [PRINCIPAL_ID, "project-principal"],
        )

    def test_denied_assignment_hands_off_to_an_administrator(self):
        def az_rest(method, url, **kwargs):
            if url.endswith("/owners"):
                return {"value": []}
            if method == "GET":
                return {"value": []}
            if kwargs["body"]["principalId"] == "project-principal":
                kwargs["on_error"]("ERROR: (Authorization_RequestDenied) denied")
                return None
            return {}

        output, _ = self.grant(az_rest)

        self.assertIn("Inventory MCP access for the project identity: not ready", output)
        self.assertIn("Cloud Application Administrator", output)
        self.assertIn("Application Administrator", output)
        self.assertNotIn("app's owner", output)
        self.assertNotIn("person who ran setup", output)
        self.assertNotIn("Authorization_RequestDenied", output)
        self.assertIn(
            "az rest --method post --url https://graph.microsoft.com/v1.0/"
            "servicePrincipals/resource-sp/appRoleAssignedTo --body "
            "'{\"principalId\": \"project-principal\", \"resourceId\": \"resource-sp\", "
            "\"appRoleId\": \"read-role\"}'",
            output,
        )

    def test_owner_user_assignment_failure_reports_likely_replication_delay(self):
        def az_rest(method, url, **kwargs):
            if url.endswith("/owners"):
                return {"value": [{"id": PRINCIPAL_ID}]}
            if method == "GET":
                return {"value": []}
            if kwargs["body"]["principalId"] == PRINCIPAL_ID:
                kwargs["on_error"]("ERROR: (Authorization_RequestDenied) denied")
                return None
            return {}

        output, _ = self.grant(az_rest)

        self.assertIn("your app ownership was confirmed", output)
        self.assertIn("may not have replicated yet", output)
        self.assertIn("Inventory.Read assigned to the project identity", output)
        self.assertNotIn("Authorization_RequestDenied", output)
        self.assertNotIn("Insufficient privileges", output)

    def test_non_owner_user_assignment_failure_hands_off_to_owner_or_admin(self):
        def az_rest(method, url, **kwargs):
            if url.endswith("/owners"):
                return {"value": []}
            if method == "GET":
                return {"value": []}
            if kwargs["body"]["principalId"] == PRINCIPAL_ID:
                kwargs["on_error"]("ERROR: (Authorization_RequestDenied) denied")
                return None
            return {}

        output, _ = self.grant(az_rest)

        self.assertIn("you aren't an owner of the app", output)
        self.assertIn("a current app owner or a Cloud Application Administrator", output)
        self.assertIn(f'"principalId": "{PRINCIPAL_ID}"', output)
        self.assertNotIn("Authorization_RequestDenied", output)

    def test_unknown_service_principal_failure_is_sanitized(self):
        def az_rest(method, url, **kwargs):
            if method == "GET":
                return {"value": []}
            if kwargs["body"]["principalId"] == "project-principal":
                kwargs["on_error"]("ERROR: private raw Graph response")
                return None
            return {}

        output, _ = self.grant(az_rest)

        self.assertIn("the cause couldn't be verified", output)
        self.assertIn("Cloud Application Administrator or Application Administrator", output)
        self.assertNotIn("private raw Graph response", output)

    def test_az_rest_error_callback_receives_failure_without_printing_it(self):
        detail = "ERROR: (Authorization_RequestDenied) private Graph response"
        received = []
        output = io.StringIO()
        with mock.patch.object(
            shared.subprocess,
            "run",
            return_value=subprocess.CompletedProcess([], 1, "", detail),
        ), contextlib.redirect_stderr(output):
            result = shared.az_rest(
                "POST",
                "https://graph.microsoft.com/v1.0/servicePrincipals/resource-sp/appRoleAssignedTo",
                body={"principalId": "principal", "resourceId": "resource", "appRoleId": "role"},
                on_error=received.append,
            )

        self.assertIsNone(result)
        self.assertEqual(received, [detail])
        self.assertNotIn(detail, output.getvalue())

    def test_role_opt_out_only_checks_the_assignment(self):
        output, rest = self.grant(lambda method, url, **_: {"value": []}, grant_roles="false")

        self.assertIn("Inventory MCP access for you: not ready", output)
        self.assertFalse(any(call.args[0] == "POST" for call in rest.call_args_list))

    def test_existing_role_on_a_later_page_does_not_get_assigned_again(self):
        base = f"{hooks.GRAPH}/servicePrincipals/resource-sp/appRoleAssignedTo"
        with mock.patch.object(hooks, "az_rest", side_effect=[
            {"value": [], "@odata.nextLink": f"{base}?%24skiptoken=next"},
            {"value": [{"principalId": PRINCIPAL_ID, "appRoleId": "read-role"}]},
        ]) as rest:
            self.assertEqual(
                hooks.assign_app_role("resource-sp", PRINCIPAL_ID, "read-role"),
                "assigned",
            )
        self.assertEqual([call.args[0] for call in rest.call_args_list], ["GET", "GET"])

    def test_untrusted_or_repeated_role_assignment_page_is_not_followed(self):
        base = f"{hooks.GRAPH}/servicePrincipals/resource-sp/appRoleAssignedTo"
        for next_page in ("https://example.invalid/page", f"{base}?page=1"):
            with self.subTest(next_page=next_page), mock.patch.object(
                hooks, "az_rest",
                return_value={"value": [], "@odata.nextLink": next_page},
            ) as rest:
                self.assertIsNone(hooks.has_app_role("resource-sp", PRINCIPAL_ID, "read-role"))
                self.assertLessEqual(rest.call_count, 2)

    def test_app_registration_check_reads_policy_then_directory_roles(self):
        cases = (
            ([{"defaultUserRolePermissions": {"allowedToCreateApps": True}}], True),
            ([{"defaultUserRolePermissions": {"allowedToCreateApps": False}},
              {"value": [{"roleTemplateId": "cf1c38e5-3621-4004-a7cb-879624dced7c"}]}], True),
            ([{"defaultUserRolePermissions": {"allowedToCreateApps": False}},
              {"value": []}], False),
            ([None], None),
        )
        for responses, expected in cases:
            with self.subTest(expected=expected), mock.patch.object(
                hooks, "az_rest", side_effect=responses
            ):
                self.assertIs(hooks.can_register_apps(), expected)


class InventoryMcpClientPolicyTests(unittest.TestCase):
    TENANT = "00000000-0000-0000-0000-000000000010"
    RESOURCE_CLIENT = "00000000-0000-0000-0000-000000000011"
    PROJECT_CLIENT = "00000000-0000-0000-0000-000000000012"
    AGENT_ONE = "00000000-0000-0000-0000-000000000013"
    AGENT_TWO = "00000000-0000-0000-0000-000000000014"
    AUDIENCE = f"api://{TENANT}/street-archive-inventory-test"
    ISSUER = f"https://login.microsoftonline.com/{TENANT}/v2.0"
    SENSITIVE = "synthetic-token-in-cli-or-http-error"

    def setUp(self):
        self.config = {
            "properties": {
                "platform": {"enabled": True},
                "globalValidation": {
                    "unauthenticatedClientAction": "Return401",
                    "excludedPaths": ["/health", "/images/*"],
                },
                "identityProviders": {
                    "azureActiveDirectory": {
                        "enabled": True,
                        "registration": {
                            "clientId": self.RESOURCE_CLIENT,
                            "openIdIssuer": self.ISSUER,
                        },
                        "validation": {
                            "allowedAudiences": [self.RESOURCE_CLIENT, self.AUDIENCE],
                            "defaultAuthorizationPolicy": {
                                "allowedApplications": [],
                                "allowedPrincipals": {"groups": [], "identities": []},
                            },
                        },
                    },
                },
            },
        }
        settings = {
            "AZURE_SUBSCRIPTION_ID": SUBSCRIPTION,
            "AZURE_RESOURCE_GROUP": "rg-workshop-test",
            "SERVICE_INVENTORYMCP_RESOURCE_NAME": "mcp-inventory-test",
            "INVENTORY_MCP_AUDIENCE": self.AUDIENCE,
            "AZURE_AI_PROJECT_IDENTITY_PRINCIPAL_ID": PRINCIPAL_ID,
        }
        self.puts = []
        self.output = io.StringIO()
        self.errors = io.StringIO()
        self.enterContext(contextlib.redirect_stdout(self.output))
        self.enterContext(contextlib.redirect_stderr(self.errors))
        self.enterContext(mock.patch.object(
            hooks, "setting", side_effect=lambda name, fallback=None: settings.get(name, fallback)
        ))
        self.tenant = self.TENANT
        self.app_id = self.RESOURCE_CLIENT
        self.authority = "https://login.microsoftonline.com/"
        self.cli = self.enterContext(mock.patch.object(
            shared.subprocess, "run", side_effect=self.run_az
        ))
        self.rest = self.enterContext(mock.patch.object(hooks, "az_rest", side_effect=self.request))

    def run_az(self, command, **_):
        match command[1:3]:
            case ["account", "get-access-token"]:
                value = {"accessToken": self.SENSITIVE}
            case ["account", "show"]:
                value = self.tenant
            case ["ad", "sp"]:
                value = self.app_id
            case ["cloud", "show"]:
                value = self.authority
            case _:
                self.fail("Unexpected Azure CLI call")
        if value is None:
            return subprocess.CompletedProcess(command, 1, "", self.SENSITIVE)
        return subprocess.CompletedProcess(command, 0, json.dumps(value), "")

    def request(self, method, url, **kwargs):
        if url.startswith(hooks.GRAPH):
            return {"appId": self.PROJECT_CLIENT}
        if method == "GET":
            return copy.deepcopy(self.config)
        if method == "PUT":
            self.puts.append(copy.deepcopy(kwargs["body"]))
            self.config = copy.deepcopy(kwargs["body"])
            return {}
        self.fail(f"Unexpected auth method: {method}")

    def check_reuse(self):
        with mock.patch.object(
            hooks, "urlopen", return_value=io.BytesIO(json.dumps(self.config).encode())
        ):
            return hooks.check_existing_inventory_auth(SUBSCRIPTION, "rg", "test")

    def assert_sanitized(self):
        diagnostics = self.output.getvalue() + self.errors.getvalue()
        self.assertNotIn(self.SENSITIVE, diagnostics)
        self.assertNotIn("Authorization:", diagnostics)

    def test_first_setup_and_multiple_agent_updates_preserve_existing_clients(self):
        self.assertTrue(hooks.allow_inventory_project_client())
        self.assertTrue(hooks.allow_inventory_mcp_clients([self.AGENT_ONE]))
        self.assertTrue(hooks.allow_inventory_mcp_clients([self.AGENT_TWO]))
        self.assertTrue(hooks.allow_inventory_mcp_clients([self.AGENT_ONE]))
        policy = self.config["properties"]["identityProviders"]["azureActiveDirectory"][
            "validation"
        ]["defaultAuthorizationPolicy"]
        self.assertEqual(policy["allowedApplications"], [
            hooks.AZURE_CLI_CLIENT_ID, self.PROJECT_CLIENT, self.AGENT_ONE, self.AGENT_TWO,
        ])
        self.assertEqual(policy["allowedPrincipals"], {"groups": [], "identities": []})
        self.assertEqual(len(self.puts), 3)

    def test_changed_configuration_is_not_overwritten(self):
        changed = copy.deepcopy(self.config)
        changed["properties"]["identityProviders"]["azureActiveDirectory"]["validation"][
            "defaultAuthorizationPolicy"
        ]["allowedApplications"].append(self.AGENT_TWO)
        self.rest.side_effect = [copy.deepcopy(self.config), changed]

        self.assertFalse(hooks.allow_inventory_mcp_clients([self.AGENT_ONE]))
        self.assertEqual([call.args[0] for call in self.rest.call_args_list], ["GET", "GET"])
        self.assertIn("changed or could not be reread", self.output.getvalue())

    def test_update_failure_and_failed_readback_are_not_reported_ready(self):
        for responses in (
            [copy.deepcopy(self.config), copy.deepcopy(self.config), None],
            [copy.deepcopy(self.config), copy.deepcopy(self.config), {}, copy.deepcopy(self.config)],
        ):
            with self.subTest(responses=len(responses)):
                self.output.seek(0)
                self.output.truncate()
                self.rest.reset_mock()
                self.rest.side_effect = responses
                self.assertFalse(hooks.allow_inventory_mcp_clients([self.AGENT_ONE]))
                self.assertIn("not ready", self.output.getvalue())
                self.assertNotIn("authorization: ready", self.output.getvalue())

    def test_unsafe_or_malformed_authentication_is_not_modified(self):
        def mutate(path, value):
            config = copy.deepcopy(self.config)
            target = config["properties"]
            for key in path[:-1]:
                target = target[key]
            target[path[-1]] = value
            return config

        cases = (
            (["platform", "enabled"], False),
            (["globalValidation", "unauthenticatedClientAction"], "AllowAnonymous"),
            (["globalValidation", "excludedPaths"], ["/health", "/images/*", "/mcp"]),
            (["identityProviders", "azureActiveDirectory", "enabled"], False),
            (["identityProviders", "azureActiveDirectory", "registration", "openIdIssuer"],
             "https://example.invalid/v2.0"),
            (["identityProviders", "azureActiveDirectory", "validation", "allowedAudiences"],
             [self.RESOURCE_CLIENT, self.AUDIENCE, "other"]),
            (["identityProviders", "azureActiveDirectory", "validation",
              "defaultAuthorizationPolicy", "allowedApplications"], ["not-a-client-id"]),
        )
        for path, value in cases:
            with self.subTest(path=path):
                self.rest.side_effect = lambda method, url, **kwargs: mutate(path, value)
                self.assertFalse(hooks.allow_inventory_mcp_clients([self.AGENT_ONE]))
        self.assertFalse(any(call.args[0] == "PUT" for call in self.rest.call_args_list))

    def test_missing_partial_auth_config_is_distinguished_from_an_unreadable_one(self):
        for code, expected in ((404, True), (403, False)):
            self.cli.reset_mock()
            with self.subTest(code=code), mock.patch.object(
                hooks, "urlopen",
                side_effect=HTTPError("https://example.invalid", code, self.SENSITIVE, {}, None),
            ):
                self.assertIs(hooks.check_existing_inventory_auth(SUBSCRIPTION, "rg", "test"), expected)
            self.assertEqual([call.args[0][1:3] for call in self.cli.call_args_list],
                             [["account", "get-access-token"]])
        self.assertIn("Could not read the existing", self.output.getvalue())
        self.assertNotIn("does not match", self.output.getvalue())
        self.assert_sanitized()

    def test_preprovision_accepts_matching_auth_and_reports_confirmed_drift(self):
        self.assertTrue(self.check_reuse())
        self.config["properties"]["platform"]["enabled"] = False
        self.assertFalse(self.check_reuse())
        self.assertIn("does not match the setup's Entra security settings", self.output.getvalue())
        self.assertIn("No Azure resources were changed", self.output.getvalue())

    def test_unresolved_expectations_block_preprovision_without_claiming_drift(self):
        for field, value in (
            ("tenant", None),
            ("app_id", None),
            ("app_id", self.SENSITIVE),
            ("authority", None),
            ("authority", "https://" + self.SENSITIVE + "@login.microsoftonline.com/"),
        ):
            with self.subTest(field=field, missing=value is None), mock.patch.object(self, field, value):
                self.output.seek(0)
                self.output.truncate()
                self.assertFalse(self.check_reuse())
                diagnostic = self.output.getvalue()
                self.assertIn("Could not verify existing inventory MCP authentication", diagnostic)
                self.assertIn("Ask the setup operator", diagnostic)
                self.assertNotIn("does not match", diagnostic)
                self.assertIn("No Azure resources were changed", diagnostic)
                self.assert_sanitized()

    def test_unresolved_expectations_block_client_authorization_without_writes(self):
        self.app_id = None

        self.assertFalse(hooks.allow_inventory_mcp_clients([self.AGENT_ONE]))
        self.assertFalse(any(call.args[0] == "PUT" for call in self.rest.call_args_list))
        self.assertIn("authentication could not be verified", self.output.getvalue())
        self.assertNotIn("does not match", self.output.getvalue())
        self.assert_sanitized()


class InventoryMcpCommandTests(unittest.TestCase):
    def test_manual_helper_uses_selected_setup_environment(self):
        client = str(uuid4())
        with mock.patch.dict(os.environ, {"AZURE_ENV_NAME": "agent-environment"}), \
                mock.patch.object(hooks, "get_setting", return_value="setup-value") as get, \
                mock.patch.object(
                    hooks, "allow_inventory_mcp_clients",
                    side_effect=lambda _: hooks.setting("AZURE_RESOURCE_GROUP") == "setup-value",
                ):
            self.assertEqual(hooks.main(["allow-mcp-client", client]), 0)
            get.assert_called_once_with("AZURE_RESOURCE_GROUP", "")
            self.assertEqual(os.environ["AZURE_ENV_NAME"], "agent-environment")


class InventoryMcpReadinessTests(unittest.TestCase):
    def mcp_response(self, result=None):
        body = b"" if result is None else json.dumps({"result": result}).encode()
        response = io.BytesIO(body)
        response.headers = {}
        return response

    def test_discovery_alone_is_not_enough_the_tool_is_called(self):
        tools = [
            {"name": name}
            for name in ("search_products", "get_product", "get_stock", "list_locations")
        ]
        responses = [
            self.mcp_response({}), self.mcp_response(), self.mcp_response({"tools": tools}),
            self.mcp_response({"content": [{"type": "text", "text": "locations"}]}),
        ]
        with mock.patch.object(hooks, "urlopen", side_effect=responses) as request:
            names = hooks.inspect_mcp_tools(
                "https://example.invalid/mcp", "test-token",
                {tool["name"] for tool in tools}, "list_locations",
            )
        self.assertEqual(len(names), 4)
        message = json.loads(request.call_args_list[-1].args[0].data)
        self.assertEqual(message["method"], "tools/call")
        self.assertEqual(message["params"], {"name": "list_locations", "arguments": {}})

    def test_tool_error_and_forbidden_authentication_do_not_pass_readiness(self):
        settings = {
            "INVENTORY_MCP_AUDIENCE": "api://audience",
            "INVENTORY_MCP_URL": "https://example.invalid",
        }
        output = io.StringIO()
        with mock.patch.object(
            hooks, "get_setting", side_effect=lambda name, _: settings.get(name)
        ), mock.patch.object(
            hooks, "az_json", return_value={"accessToken": "test-token"}
        ), mock.patch.object(
            hooks, "urlopen",
            side_effect=[
                HTTPError("https://example.invalid", 403, "", {}, None)
                for _ in range(13)
            ],
        ) as probe, mock.patch.object(hooks.time, "sleep"), contextlib.redirect_stdout(output):
            self.assertEqual(hooks.main(["verify-inventory-mcp", "workshop"]), 1)
        self.assertEqual(probe.call_count, 13)
        self.assertIn("initialize: HTTP 403", output.getvalue())
        self.assertNotIn("test-token", output.getvalue())

        responses = [
            self.mcp_response({}), self.mcp_response(),
            self.mcp_response({"tools": [{"name": "inventory___list_locations"}]}),
            self.mcp_response({"isError": True, "content": [{"type": "text", "text": "error"}]}),
        ]
        with mock.patch.object(
            hooks, "az_json", return_value={"accessToken": "test-token"}
        ), mock.patch.object(hooks, "urlopen", side_effect=responses):
            result = hooks.list_toolbox_tools("https://example.invalid", "1")
        self.assertIsInstance(result, str)
        self.assertIn("tools/call: the inventory MCP tool call failed", result)

    def test_inventory_probe_recovers_after_the_old_retry_window(self):
        settings = {
            "INVENTORY_MCP_AUDIENCE": "api://audience",
            "INVENTORY_MCP_URL": "https://example.invalid",
        }
        rejected = [
            HTTPError(
                "https://example.invalid/mcp", 403, "", {},
                io.BytesIO(b'{"error":"forbidden","required_role":"Inventory.Read"}'),
            )
            for _ in range(6)
        ]
        tools = [
            {"name": name}
            for name in ("search_products", "get_product", "get_stock", "list_locations")
        ]
        responses = rejected + [
            self.mcp_response({}), self.mcp_response(), self.mcp_response({"tools": tools}),
            self.mcp_response({"content": [{"type": "text", "text": "locations"}]}),
        ]
        output = io.StringIO()
        with mock.patch.object(
            hooks, "get_setting", side_effect=lambda name, _: settings.get(name)
        ) as setting, mock.patch.object(
            hooks, "az_json",
            side_effect=[{"accessToken": "stale-token"}] * 6 + [{"accessToken": "new-token"}],
        ), mock.patch.object(
            hooks, "urlopen", side_effect=responses
        ) as request, mock.patch.object(hooks.time, "sleep"), contextlib.redirect_stdout(output):
            self.assertEqual(hooks.main(["verify-inventory-mcp", "workshop"]), 0)
        self.assertEqual(setting.call_args_list, [
            mock.call("INVENTORY_MCP_AUDIENCE", "workshop"),
            mock.call("INVENTORY_MCP_URL", "workshop"),
        ])
        self.assertEqual(
            request.call_args.args[0].get_header("Authorization"), "Bearer new-token"
        )
        self.assertIn("Inventory MCP did not receive the Inventory.Read role", output.getvalue())
        self.assertIn("Inventory MCP authenticated call: ready", output.getvalue())
        self.assertNotIn("stale-token", output.getvalue())
        self.assertNotIn("new-token", output.getvalue())

    def test_toolbox_json_rpc_error_reports_step_and_code_without_response_details(self):
        private_output = "test-sensitive-mcp-response"
        for code, expected in (
            (-32603, "JSON-RPC error (code -32603)"),
            (private_output, "JSON-RPC error"),
        ):
            with self.subTest(expected=expected):
                error = self.mcp_response()
                error.write(
                    b"data: " + json.dumps(
                        {"error": {"code": code, "message": private_output,
                                   "data": {"credential": private_output}}}
                    ).encode() + b"\n\n"
                )
                error.seek(0)
                responses = [self.mcp_response({}), self.mcp_response(), error]
                with mock.patch.object(
                    hooks, "az_json", return_value={"accessToken": "test-token"}
                ), mock.patch.object(hooks, "urlopen", side_effect=responses):
                    result = hooks.list_toolbox_tools("https://example.invalid", "2")
                self.assertEqual(result, f"tools/list: MCP server returned a {expected}")
                self.assertNotIn(private_output, result)


class ShoppingToolboxTests(unittest.TestCase):
    SETTINGS = {
        "AZURE_SUBSCRIPTION_ID": SUBSCRIPTION,
        "AZURE_AI_PROJECT_ID": "/subscriptions/s/resourceGroups/rg/providers/x/projects/p",
        "AZURE_RESOURCE_GROUP": "rg",
        "SERVICE_INVENTORYAPI_RESOURCE_NAME": "api-inventory",
        "FOUNDRY_PROJECT_ENDPOINT": "https://foundry.test/api/projects/p/",
        "AZURE_AI_SEARCH_ENDPOINT": "https://search.test",
        "INVENTORY_MCP_URL": "https://mcp.test",
        "INVENTORY_API_URL": "https://api.test",
    }
    SECRET = "test-inventory-key-not-real"

    def publish(self, toolbox=None, version=None, tools=None):
        calls = []

        def az_rest(method, url, **kwargs):
            calls.append((method, url, kwargs.get("body")))
            if url.endswith("/listSecrets?api-version=2024-03-01"):
                return {"value": [{"name": "api-key", "value": self.SECRET}]}
            if method == "GET" and "/versions/" in url:
                return version
            if method == "GET":
                return toolbox
            if method == "POST":
                return {"version": "2"}
            return {}

        output = io.StringIO()
        with mock.patch.dict(os.environ, {"AZURE_ENV_NAME": "workshop-test"}), \
                mock.patch.object(
                    hooks, "setting",
                    side_effect=lambda name, fallback=None: self.SETTINGS.get(name, fallback),
                ), mock.patch.object(hooks, "az_rest", side_effect=az_rest), \
                mock.patch.object(hooks, "set_settings", return_value=True) as saved, \
                mock.patch.object(
                    hooks, "list_toolbox_tools",
                    return_value=["findProducts", "get_stock"] if tools is None else tools,
                ), contextlib.redirect_stdout(output):
            ready = hooks.ensure_shopping_toolbox()
        return ready, calls, output.getvalue(), saved

    def test_failed_inventory_call_reports_toolbox_not_ready(self):
        ready, _, output, _ = self.publish(tools="tools/call: HTTP 403")
        self.assertFalse(ready)
        self.assertIn(
            "Shopping Toolbox inventory call: not ready; version 2: tools/call: HTTP 403",
            output,
        )
        self.assertNotIn("Shopping Toolbox inventory call: ready", output)

    def test_first_run_publishes_three_governed_targets_without_printing_the_key(self):
        ready, calls, output, saved = self.publish()

        self.assertTrue(ready)
        connection = next(body for method, _, body in calls if method == "PUT")
        self.assertEqual(connection["properties"]["credentials"]["keys"]["X-API-Key"], self.SECRET)
        self.assertNotIn(self.SECRET, output)
        tools = next(body for method, _, body in calls if method == "POST" and body)["tools"]
        self.assertEqual(
            [tool.get("server_label") or tool["openapi"]["name"] for tool in tools],
            ["refund_policies", "inventory", "inventory_api"],
        )
        spec = tools[2]["openapi"]["spec"]
        self.assertEqual(spec["servers"], [{"url": "https://api.test"}])
        self.assertNotIn("/openapi.json", spec["paths"])
        self.assertFalse(any(method == "PATCH" for method, _, _ in calls))
        self.assertIn("Shopping Toolbox tools (2)", output)
        saved.assert_called_once()

    def test_rerun_keeps_a_current_version_and_promotes_a_changed_one(self):
        _, calls, _, _ = self.publish()
        digest = next(
            body for method, _, body in calls if method == "POST" and body
        )["metadata"]["workshop_definition"]

        _, calls, output, _ = self.publish(
            {"default_version": "1"}, {"metadata": {"workshop_definition": digest}}
        )
        self.assertIn("version 1 is current", output)
        self.assertFalse(any(
            method == "PATCH" or url.endswith("/versions?api-version=v1")
            for method, url, _ in calls
        ))

        _, calls, output, _ = self.publish(
            {"default_version": "1"}, {"metadata": {"workshop_definition": "old"}}
        )
        self.assertIn(("PATCH", "https://foundry.test/api/projects/p/toolboxes/"
                       "shopping-assistant-toolbox?api-version=v1", {"default_version": "2"}),
                      calls)
        self.assertIn("published version 2", output)


class ChatModelSyncLifecycleTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        repo = Path(temp.name)
        root = repo / "setup-foundry"
        root.mkdir()
        self.lab_env = repo / "labs" / "example" / ".env"
        self.lab_env.parent.mkdir(parents=True)
        self.lab_env.write_text("FOUNDRY_MODEL=gpt-4o\n")
        self.settings = {
            "AZURE_RESOURCE_GROUP": "rg-workshop-test",
            "AZURE_AI_MODEL_DEPLOYMENT_NAME": "gpt-4o",
        }

        def save_settings(values, environment):
            self.settings.update(values)
            return True

        setup = mock.Mock()
        for name in (
            "verify_monitoring",
            "verify_knowledge",
            "verify_evaluation",
            "verify_agent_deployment_access",
            "ensure_policy_knowledge_base",
            "ensure_memory_store",
        ):
            getattr(setup, name).return_value = True
        setup.KNOWLEDGE_BASE = "refund-policies"
        setup.MEMORY_STORE = "shopping-assistant-memory"
        self.setup = setup
        patches = (
            mock.patch.object(hooks, "ROOT", root),
            mock.patch.object(hooks, "REPO", repo),
            mock.patch.dict(os.environ, {
                "AZURE_ENV_NAME": "workshop-test",
                "AZURE_SUBSCRIPTION_ID": SUBSCRIPTION,
                "AZURE_LOCATION": "swedencentral",
            }),
            mock.patch.object(
                hooks, "get_setting",
                side_effect=lambda name, environment: self.settings.get(name),
            ),
            mock.patch.object(hooks, "set_settings", side_effect=save_settings),
            mock.patch.object(hooks, "current_subscription", return_value=SUBSCRIPTION),
            mock.patch.object(hooks, "current_principal_id", return_value=PRINCIPAL_ID),
            mock.patch.object(
                hooks, "learner_identity",
                return_value=shared.LearnerIdentity(PRINCIPAL_ID, "token", None),
            ),
            mock.patch.object(hooks, "signed_in_accounts_differ", return_value=False),
            mock.patch.object(hooks, "subscription_name", return_value="Workshop Test"),
            mock.patch.object(
                hooks, "az_json",
                side_effect=lambda *args: (
                    ["Sweden Central"] if args[:2] == ("provider", "show")
                    else {"nameAvailable": True}
                    if args[:2] == ("acr", "check-name")
                    or args[:3] == ("storage", "account", "check-name")
                    else False
                ),
            ),
            mock.patch.object(hooks, "az_rest", return_value={"isSubdomainAvailable": True}),
            mock.patch.object(hooks, "validate_search_region", return_value=True),
            mock.patch.object(hooks, "validate_model_and_search", return_value=True),
            mock.patch.object(hooks, "prompt_for_approval", return_value=True),
            mock.patch.object(sys.stdin, "isatty", return_value=False),
            mock.patch.object(hooks.importlib.util, "spec_from_file_location"),
            mock.patch.object(hooks.importlib.util, "module_from_spec", return_value=setup),
            mock.patch("sys.stdout"),
        )
        for patch in patches:
            self.enterContext(patch)
        self.update_root = self.enterContext(
            mock.patch.object(hooks, "update_root_model_setting", return_value=True)
        )

    def provision_outputs(self):
        # azd overwrites Bicep outputs before invoking the postprovision hook.
        self.settings.update({
            "FOUNDRY_PROJECT_ENDPOINT": "https://example.test/api/projects/project",
            "FOUNDRY_MODEL": "gpt-6-luna",
            "AZURE_AI_MODEL_DEPLOYMENT_NAME": "gpt-6-luna",
            "AZURE_AI_PROJECT_ID": "project-id",
            "AZURE_AI_PROJECT_IDENTITY_PRINCIPAL_ID": PRINCIPAL_ID,
            "AZURE_AI_SEARCH_SERVICE_ID": "search-id",
            "AZURE_AI_SEARCH_ENDPOINT": "https://example.test",
            "AZURE_AI_SEARCH_PRINCIPAL_ID": PRINCIPAL_ID,
            "AZURE_AI_EMBEDDING_DEPLOYMENT": "text-embedding-3-small",
        })

    def test_model_switch_survives_azd_overwriting_outputs(self):
        self.assertEqual(hooks.preprovision(), 0)
        self.provision_outputs()

        self.assertEqual(hooks.postprovision(), 0)

        self.assertEqual(self.lab_env.read_text(), "FOUNDRY_MODEL=gpt-6-luna\n")
        self.update_root.assert_called_once_with("gpt-4o", "gpt-6-luna", hooks.REPO)
        self.assertEqual(self.settings["WORKSHOP_LAST_SYNCED_MODEL"], "gpt-6-luna")
        self.update_root.reset_mock()
        self.assertEqual(hooks.preprovision(), 0)
        self.provision_outputs()
        self.assertEqual(hooks.postprovision(), 0)
        self.update_root.assert_not_called()

    def test_interrupted_sync_keeps_the_previous_model_for_a_retry(self):
        self.assertEqual(hooks.preprovision(), 0)
        self.provision_outputs()
        with mock.patch.object(hooks, "sync_chat_model", side_effect=OSError):
            self.assertEqual(hooks.postprovision(), 1)

        self.assertEqual(hooks.preprovision(), 0)
        self.provision_outputs()
        self.assertEqual(hooks.postprovision(), 0)

        self.assertEqual(self.lab_env.read_text(), "FOUNDRY_MODEL=gpt-6-luna\n")
        self.update_root.assert_called_once_with("gpt-4o", "gpt-6-luna", hooks.REPO)

    def test_root_update_failure_keeps_the_previous_model_for_a_retry(self):
        self.assertEqual(hooks.preprovision(), 0)
        self.provision_outputs()
        self.update_root.side_effect = [RuntimeError, True]

        self.assertEqual(hooks.postprovision(), 1)
        self.assertEqual(self.settings["WORKSHOP_LAST_SYNCED_MODEL"], "gpt-4o")
        self.assertEqual(hooks.preprovision(), 0)
        self.provision_outputs()
        self.assertEqual(hooks.postprovision(), 0)

        self.assertEqual(self.lab_env.read_text(), "FOUNDRY_MODEL=gpt-6-luna\n")
        self.assertEqual(self.update_root.call_count, 2)
        self.assertEqual(self.settings["WORKSHOP_LAST_SYNCED_MODEL"], "gpt-6-luna")

    def test_first_provision_records_the_model_without_rewriting_labs(self):
        self.settings.pop("AZURE_AI_MODEL_DEPLOYMENT_NAME")
        self.assertEqual(hooks.preprovision(), 0)
        self.provision_outputs()

        self.assertEqual(hooks.postprovision(), 0)

        self.assertEqual(self.settings["WORKSHOP_LAST_SYNCED_MODEL"], "gpt-6-luna")
        self.assertEqual(self.lab_env.read_text(), "FOUNDRY_MODEL=gpt-4o\n")
        self.update_root.assert_not_called()


    def test_policy_knowledge_base_is_handed_off_only_when_ready(self):
        self.assertEqual(hooks.preprovision(), 0)
        self.provision_outputs()
        self.assertEqual(hooks.postprovision(), 0)
        self.assertEqual(self.settings["AZURE_AI_SEARCH_KNOWLEDGE_BASE"], "refund-policies")

        self.settings.pop("AZURE_AI_SEARCH_KNOWLEDGE_BASE")
        self.setup.ensure_policy_knowledge_base.return_value = False
        self.assertEqual(hooks.preprovision(), 0)
        self.provision_outputs()
        self.assertEqual(hooks.postprovision(), 1)
        self.assertNotIn("AZURE_AI_SEARCH_KNOWLEDGE_BASE", self.settings)

    def test_memory_store_is_handed_off_independently_of_evaluation_readiness(self):
        self.assertEqual(hooks.preprovision(), 0)
        self.provision_outputs()
        self.setup.verify_evaluation.return_value = False
        self.assertEqual(hooks.postprovision(), 1)
        self.assertEqual(self.settings["MEMORY_STORE_NAME"], "shopping-assistant-memory")
        self.setup.ensure_memory_store.assert_called_once_with(
            mock.ANY, "https://example.test/api/projects/project", "text-embedding-3-small"
        )

    def test_memory_store_failure_is_not_handed_off(self):
        self.assertEqual(hooks.preprovision(), 0)
        self.provision_outputs()
        self.settings.pop("MEMORY_STORE_NAME", None)
        self.setup.ensure_memory_store.return_value = False
        self.assertEqual(hooks.postprovision(), 1)
        self.assertNotIn("MEMORY_STORE_NAME", self.settings)


class MemoryStoreTests(unittest.TestCase):
    def setUp(self):
        spec = importlib.util.spec_from_file_location("setup_module", HOOK.parent / "setup.py")
        self.setup = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.setup)
        self.args = Namespace(model_deployment="chat")

    def http_error(self, status, code, message):
        body = json.dumps({"error": {"code": code, "message": message}}).encode()
        return urllib.error.HTTPError("https://p.test", status, "", {}, io.BytesIO(body))

    def response(self):
        response = mock.MagicMock()
        response.__enter__.return_value = io.BytesIO(
            json.dumps({
                "name": self.setup.MEMORY_STORE,
                "definition": {
                    "chat_model": "chat",
                    "embedding_model": "embed",
                    "options": {
                        "user_profile_enabled": True,
                        "chat_summary_enabled": True,
                        "procedural_memory_enabled": False,
                        "default_ttl_seconds": 2592000,
                        "user_profile_details": self.setup.MEMORY_PROFILE_DETAILS,
                    },
                },
            }).encode()
        )
        return response

    def test_creates_a_profile_and_summary_store_with_30_day_retention(self):
        with (
            mock.patch.object(self.setup.subprocess, "run", return_value=mock.Mock(returncode=0, stdout="token")),
            mock.patch.object(self.setup.urllib.request, "urlopen", side_effect=[
                self.http_error(404, "not_found", "Not found"), self.response()
            ]) as urlopen,
            mock.patch("sys.stdout"),
        ):
            self.assertTrue(self.setup.ensure_memory_store(self.args, "https://p.test/", "embed"))

        create = urlopen.call_args_list[1].args[0]
        self.assertEqual(create.method, "POST")
        definition = json.loads(create.data)["definition"]
        self.assertEqual((definition["chat_model"], definition["embedding_model"]), ("chat", "embed"))
        self.assertEqual(definition["options"]["default_ttl_seconds"], 30 * 24 * 60 * 60)
        self.assertTrue(definition["options"]["user_profile_enabled"])
        self.assertTrue(definition["options"]["chat_summary_enabled"])

    def test_keeps_an_existing_store(self):
        with (
            mock.patch.object(self.setup.subprocess, "run", return_value=mock.Mock(returncode=0, stdout="token")),
            mock.patch.object(self.setup.urllib.request, "urlopen", return_value=self.response()) as urlopen,
            mock.patch("sys.stdout"),
        ):
            self.assertTrue(self.setup.ensure_memory_store(self.args, "https://p.test", "embed"))
        urlopen.assert_called_once()

    def test_existing_store_with_different_settings_is_not_ready(self):
        response = self.response()
        response.__enter__.return_value = io.BytesIO(json.dumps({
            "name": self.setup.MEMORY_STORE,
            "definition": {"chat_model": "old-chat", "embedding_model": "embed", "options": {}},
        }).encode())
        output = io.StringIO()
        with (
            mock.patch.object(self.setup.subprocess, "run", return_value=mock.Mock(returncode=0, stdout="token")),
            mock.patch.object(self.setup.urllib.request, "urlopen", return_value=response) as urlopen,
            contextlib.redirect_stdout(output),
        ):
            self.assertFalse(self.setup.ensure_memory_store(self.args, "https://p.test", "embed"))
        urlopen.assert_called_once()
        self.assertIn("options differ", output.getvalue())

    def test_existing_store_keeps_its_original_model_deployments(self):
        response = self.response()
        response.__enter__.return_value = io.BytesIO(json.dumps({
            "name": self.setup.MEMORY_STORE,
            "definition": {
                "chat_model": "previous-chat",
                "embedding_model": "previous-embed",
                "options": {
                    "user_profile_enabled": True,
                    "chat_summary_enabled": True,
                    "procedural_memory_enabled": False,
                    "default_ttl_seconds": 2592000,
                    "user_profile_details": self.setup.MEMORY_PROFILE_DETAILS,
                },
            },
        }).encode())
        output = io.StringIO()
        with (
            mock.patch.object(self.setup.subprocess, "run", return_value=mock.Mock(returncode=0, stdout="token")),
            mock.patch.object(self.setup.urllib.request, "urlopen", return_value=response) as urlopen,
            contextlib.redirect_stdout(output),
        ):
            self.assertTrue(self.setup.ensure_memory_store(self.args, "https://p.test", "embed"))
        urlopen.assert_called_once()
        self.assertIn("original chat and embedding deployments", output.getvalue())

    def test_lookup_error_is_reported_without_attempting_creation(self):
        output = io.StringIO()
        with (
            mock.patch.object(self.setup.subprocess, "run", return_value=mock.Mock(returncode=0, stdout="token")),
            mock.patch.object(self.setup.urllib.request, "urlopen", side_effect=self.http_error(
                403, "Forbidden", "Access to chat is denied. [Request ID: 123]"
            )) as urlopen,
            contextlib.redirect_stdout(output),
        ):
            self.assertFalse(self.setup.ensure_memory_store(self.args, "https://p.test", "embed"))
        urlopen.assert_called_once()
        self.assertIn("HTTP 403 (Forbidden)", output.getvalue())
        self.assertIn("Access to [chat deployment] is denied. [Request ID: 123]", output.getvalue())

    def test_unknown_404_does_not_create_a_store(self):
        output = io.StringIO()
        with (
            mock.patch.object(self.setup.subprocess, "run", return_value=mock.Mock(returncode=0, stdout="token")),
            mock.patch.object(self.setup.urllib.request, "urlopen", side_effect=self.http_error(
                404, "UnknownRoute", "Route not found."
            )) as urlopen,
            contextlib.redirect_stdout(output),
        ):
            self.assertFalse(self.setup.ensure_memory_store(self.args, "https://p.test", "embed"))
        urlopen.assert_called_once()
        self.assertIn("HTTP 404 (UnknownRoute)", output.getvalue())

    def test_creation_error_is_reported_without_leaking_sensitive_details(self):
        output = io.StringIO()
        with (
            mock.patch.object(self.setup.subprocess, "run", return_value=mock.Mock(returncode=0, stdout="token")),
            mock.patch.object(self.setup.urllib.request, "urlopen", side_effect=[
                self.http_error(404, "not_found", "Not found"),
                self.http_error(400, "InvalidRequest", "Invalid token mysecret"),
            ]),
            contextlib.redirect_stdout(output),
        ):
            self.assertFalse(self.setup.ensure_memory_store(self.args, "https://p.test", "embed"))
        self.assertIn("HTTP 400 (InvalidRequest)", output.getvalue())
        self.assertNotIn("mysecret", output.getvalue())
        self.assertIn("Service message withheld", output.getvalue())


class RoleAssignmentVerificationTests(unittest.TestCase):
    SCOPE = f"/subscriptions/{SUBSCRIPTION}"
    ROLE = "7f951dda-4ed3-4680-a7ca-43fe172d538d"
    ASSIGNMENT = {
        "id": SCOPE + "/providers/Microsoft.Authorization/roleAssignments/"
        "00000000-0000-0000-0000-000000000005",
        "principalId": PRINCIPAL_ID,
        "roleDefinitionId": SCOPE + "/providers/Microsoft.Authorization/roleDefinitions/" + ROLE,
        "scope": SCOPE,
    }

    def check_id_only_listing(self, command):
        self.assertEqual(command[1:4], ["role", "assignment", "list"])
        for flag in ("--fill-principal-name", "--fill-role-definition-name"):
            self.assertIn(flag, command)
            self.assertEqual(command[command.index(flag) + 1], "false")

    def test_inherited_role_is_verified_without_name_expansion(self):
        child = self.SCOPE + "/resourceGroups/rg-test"
        result = subprocess.CompletedProcess([], 0, json.dumps([self.ASSIGNMENT]))
        with mock.patch.object(shared.subprocess, "run", return_value=result) as run:
            self.assertIs(shared.has_role_assignment(SUBSCRIPTION, PRINCIPAL_ID, self.ROLE, child), True)
        command = run.call_args.args[0]
        self.check_id_only_listing(command)
        self.assertIn("--include-inherited", command)
        self.assertEqual(command[command.index("--scope") + 1], child)

    def test_rollback_deletes_only_a_verified_assignment(self):
        spec = importlib.util.spec_from_file_location("setup_module", HOOK.parent / "setup.py")
        setup = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(setup)
        args = Namespace(
            subscription=SUBSCRIPTION, resource_group="rg-test", account="aif-test",
            project="project-test", reuse_foundry_project=False,
            log_analytics_workspace_name=None, application_insights_name=None,
            embedding_deployment="embedding", search_service_name="search-test",
        )
        record = {
            "id": self.ASSIGNMENT["id"], "principal_id": PRINCIPAL_ID,
            "role_id": self.ROLE, "scope": self.SCOPE, "run_id": "current",
        }
        cases = [
            ("matching", 0, json.dumps([self.ASSIGNMENT]), None),
            ("failed listing", 1, json.dumps([self.ASSIGNMENT]), "verification was unavailable"),
            ("invalid JSON", 0, "{", "verification was unavailable"),
            ("invalid fields", 0, json.dumps([{**self.ASSIGNMENT, "principalId": None}]),
             "verification was unavailable"),
            ("missing ID", 0, json.dumps([{**self.ASSIGNMENT, "id": None}]),
             "verification was unavailable"),
            ("duplicate", 0, json.dumps([self.ASSIGNMENT, self.ASSIGNMENT]),
             "No unique role assignment matched"),
        ]
        cases.extend(
            (field, 0, json.dumps([{**self.ASSIGNMENT, field: value}]),
             "No unique role assignment matched")
            for field, value in (
                ("id", self.ASSIGNMENT["id"].rsplit("/", 1)[0] + "/" + PRINCIPAL_ID),
                ("principalId", SUBSCRIPTION),
                ("roleDefinitionId", self.ASSIGNMENT["roleDefinitionId"].rsplit("/", 1)[0] + "/" + SUBSCRIPTION),
                ("scope", self.SCOPE + "/resourceGroups/rg-other"),
            )
        )
        for label, returncode, body, message in cases:
            with self.subTest(label=label), tempfile.TemporaryDirectory() as directory:
                output = io.StringIO()
                state = {"owner_token": "synthetic-owner", "role_assignments": [record]}
                state_file = Path(directory) / "state.json"

                def run_command(command, **_):
                    if command[1:4] == ["role", "assignment", "list"]:
                        self.check_id_only_listing(command)
                        self.assertNotIn("--include-inherited", command)
                        return subprocess.CompletedProcess(command, returncode, body)
                    if command[1:3] == ["resource", "show"]:
                        return subprocess.CompletedProcess(command, 1, "", "NotFound")
                    self.assertEqual(command[1:4], ["role", "assignment", "delete"])
                    self.assertEqual(command[command.index("--ids") + 1], record["id"])
                    return subprocess.CompletedProcess(command, 0)

                with (
                    mock.patch("builtins.input", return_value="yes"),
                    mock.patch.object(setup, "search_has_no_assets", return_value=True),
                    mock.patch.object(setup, "project_has_no_assets", return_value=True),
                    mock.patch.object(setup.subprocess, "run", side_effect=run_command) as run,
                    contextlib.redirect_stdout(output),
                ):
                    setup.rollback_run(args, state, state_file, "current", set())
                deletes = [
                    call for call in run.call_args_list
                    if call.args[0][1:4] == ["role", "assignment", "delete"]
                ]
                self.assertEqual(len(deletes), 1 if message is None else 0)
                saved = json.loads(state_file.read_text(encoding="utf-8"))
                self.assertEqual(saved["role_assignments"], [] if message is None else [record])
                if message is not None:
                    self.assertIn(message, output.getvalue())


class PolicyKnowledgeBaseTests(unittest.TestCase):
    def test_uploads_only_missing_customer_documents(self):
        spec = importlib.util.spec_from_file_location("setup_module", HOOK.parent / "setup.py")
        setup = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(setup)
        documents = sorted(setup.POLICY_DOCUMENTS.glob("*.pdf"))
        self.assertEqual(len(documents), 5)
        listing = {"value": [{"fileName": documents[0].name}]}
        args = Namespace(
            account="aif-test",
            embedding_model="text-embedding-3-small",
            model_deployment="chat",
            model="gpt-6-luna",
        )
        with (
            mock.patch.object(
                setup, "az_rest", side_effect=[{"name": "source"}, listing, {"name": "base"}]
            ) as rest,
            mock.patch.object(setup, "upload_policy_document", return_value=True) as upload,
            mock.patch("sys.stdout"),
        ):
            self.assertTrue(setup.ensure_policy_knowledge_base(args, "https://search.test/"))

        self.assertEqual(
            [call.args[1].name for call in upload.call_args_list],
            [path.name for path in documents[1:]],
        )
        self.assertTrue(all("internal" not in str(path) for path in documents))
        self.assertEqual(
            [(call.args[0], call.args[1].split("?")[0]) for call in rest.call_args_list],
            [
                ("put", "https://search.test/knowledgesources/refund-policies-source"),
                ("get", "https://search.test/knowledgesources/refund-policies-source/files"),
                ("put", "https://search.test/knowledgebases/refund-policies"),
            ],
        )
        self.assertTrue(all(call.kwargs["report_error"] for call in rest.call_args_list))
        base = rest.call_args_list[2].kwargs["body"]
        self.assertEqual(base["outputMode"], "answerSynthesis")
        self.assertEqual(base["knowledgeSources"], [{"name": setup.KNOWLEDGE_SOURCE}])

    @unittest.skipUnless(os.name == "nt", "Windows batch launcher regression")
    def test_policy_requests_pass_through_windows_az_launcher(self):
        spec = importlib.util.spec_from_file_location("setup_under_test", HOOK.parent / "setup.py")
        setup = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(setup)
        args = Namespace(
            account="aif-test",
            embedding_model="text-embedding-3-small",
            model_deployment="chat",
            model="gpt-6-luna",
        )
        with tempfile.TemporaryDirectory() as directory:
            az = Path(directory) / "az.cmd"
            az.write_text(
                '@echo off\nif exist "%~dp0" (\n'
                '  echo %* >nul\n  echo {"name":"exists","value":[]}\n)\n'
            )
            with (
                mock.patch.object(shared, "AZ", str(az)),
                mock.patch.object(setup, "upload_policy_document", return_value=True),
                contextlib.redirect_stdout(io.StringIO()),
                contextlib.redirect_stderr(io.StringIO()),
            ):
                self.assertTrue(setup.ensure_policy_knowledge_base(args, "https://search.test"))

    def test_policy_request_reports_cli_error_without_printing_stdout(self):
        failure = subprocess.CompletedProcess(
            [], 1, stdout="PRIVATE-STDOUT", stderr="ERROR: Forbidden"
        )
        for method, body in (("get", None), ("put", {"name": "source"})):
            with self.subTest(method=method):
                output = io.StringIO()
                with (
                    mock.patch.object(shared.subprocess, "run", return_value=failure),
                    contextlib.redirect_stderr(output),
                ):
                    result = shared.az_rest(
                        method, "https://search.test", body=body, report_error=True
                    )
                self.assertIsNone(result)
                self.assertIn("ERROR: Forbidden", output.getvalue())
                self.assertNotIn("PRIVATE-STDOUT", output.getvalue())

        output = io.StringIO()
        with (
            mock.patch.object(shared.subprocess, "run", return_value=failure),
            contextlib.redirect_stderr(output),
        ):
            result = shared.az_rest("get", "https://search.test")
        self.assertIsNone(result)
        self.assertEqual(output.getvalue(), "")

    def test_upload_retries_while_new_source_is_not_ready(self):
        spec = importlib.util.spec_from_file_location("setup_under_test", HOOK.parent / "setup.py")
        setup = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(setup)
        document = sorted(setup.POLICY_DOCUMENTS.glob("*.pdf"))[0]
        not_ready = setup.urllib.error.HTTPError("url", 400, "Bad Request", {}, io.BytesIO(b"{}"))
        response = mock.MagicMock(status=201)
        response.__enter__.return_value = response
        with (
            mock.patch.object(setup.subprocess, "run", return_value=mock.Mock(returncode=0, stdout="t")),
            mock.patch.object(setup.urllib.request, "urlopen", side_effect=[not_ready, response]) as post,
            mock.patch.object(setup.time, "sleep"),
        ):
            self.assertTrue(setup.upload_policy_document("https://search.test", document))
        self.assertEqual(post.call_count, 2)

    def test_upload_waits_a_minute_after_embedding_rate_limit(self):
        spec = importlib.util.spec_from_file_location("setup_under_test", HOOK.parent / "setup.py")
        setup = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(setup)
        document = sorted(setup.POLICY_DOCUMENTS.glob("*.pdf"))[0]
        limited = setup.urllib.error.HTTPError("url", 429, "Too Many", {}, io.BytesIO(b"{}"))
        response = mock.MagicMock(status=201)
        response.__enter__.return_value = response
        with (
            mock.patch.object(setup.subprocess, "run", return_value=mock.Mock(returncode=0, stdout="t")),
            mock.patch.object(setup.urllib.request, "urlopen", side_effect=[limited, response]),
            mock.patch.object(setup.time, "sleep") as sleep,
            contextlib.redirect_stdout(io.StringIO()),
        ):
            self.assertTrue(setup.upload_policy_document("https://search.test", document))
        sleep.assert_called_once_with(setup.RATE_LIMIT_RETRY_SECONDS)


@unittest.skipUnless(shutil.which("azd"), "Azure Developer CLI is required")
class ChatModelRootEnvironmentTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.repo = Path(temp.name)
        (self.repo / "azure.yaml").write_text("name: model-sync-test\n")
        self.azd_env = os.environ.copy()
        self.azd_env.pop("AZURE_ENV_NAME", None)
        self.azd("env", "new", "root-test")
        self.azd("env", "set", "AZURE_AI_MODEL_DEPLOYMENT_NAME", "old-model")

    def azd(self, *args):
        return subprocess.run(
            [hooks.AZD, *args, "--no-prompt"],
            cwd=self.repo,
            env=self.azd_env,
            capture_output=True,
            text=True,
            check=True,
        )

    def test_setup_environment_name_does_not_override_root_default(self):
        self.azd("env", "new", "setup-test")
        self.azd("env", "set", "AZURE_AI_MODEL_DEPLOYMENT_NAME", "old-model")
        self.azd("env", "select", "root-test")

        with mock.patch.dict(os.environ, {"AZURE_ENV_NAME": "setup-test"}):
            updated = hooks.update_root_model_setting("old-model", "new-model", self.repo)

        self.assertTrue(updated)
        root = self.azd(
            "env", "get-value", "AZURE_AI_MODEL_DEPLOYMENT_NAME", "-e", "root-test"
        )
        setup = self.azd(
            "env", "get-value", "AZURE_AI_MODEL_DEPLOYMENT_NAME", "-e", "setup-test"
        )
        self.assertTrue(root.stdout.strip() == "new-model")
        self.assertTrue(setup.stdout.strip() == "old-model")

    def test_missing_setup_name_in_root_still_updates_root_default(self):
        with mock.patch.dict(os.environ, {"AZURE_ENV_NAME": "setup-test"}):
            updated = hooks.update_root_model_setting("old-model", "new-model", self.repo)

        self.assertTrue(updated)
        root = self.azd("env", "get-value", "AZURE_AI_MODEL_DEPLOYMENT_NAME")
        self.assertTrue(root.stdout.strip() == "new-model")


class ChatModelSyncTests(unittest.TestCase):
    def test_lab_env_files_follow_the_new_setup_model(self):
        with tempfile.TemporaryDirectory() as temp:
            labs = Path(temp)
            first = labs / "01-hosted-agent" / "app" / ".env"
            memory = labs / "04-memory" / ".env"
            custom = labs / "07-latency" / ".env"
            ignored = labs / "01-hosted-agent" / "app" / ".venv" / ".env"
            for path in (first, memory, custom, ignored):
                path.parent.mkdir(parents=True, exist_ok=True)
            first.write_bytes(
                b"FOUNDRY_PROJECT_ENDPOINT=https://example.test\r\n"
                b"MODEL_DEPLOYMENT_NAME=gpt-6-luna\r\n"
            )
            memory.write_text('FOUNDRY_MODEL="gpt-6-luna"\nLAB_ID=1234\n')
            custom.write_text("FOUNDRY_MODEL=my-own-deployment\n")
            ignored.write_text("MODEL_DEPLOYMENT_NAME=gpt-6-luna\n")

            updated = hooks.update_lab_env_files("gpt-6-luna", "gpt-4o", labs)

            self.assertEqual(updated, [first, memory])
            self.assertEqual(
                first.read_bytes(),
                b"FOUNDRY_PROJECT_ENDPOINT=https://example.test\r\n"
                b"MODEL_DEPLOYMENT_NAME=gpt-4o\r\n",
            )
            self.assertEqual(memory.read_text(), "FOUNDRY_MODEL=gpt-4o\nLAB_ID=1234\n")
            self.assertEqual(custom.read_text(), "FOUNDRY_MODEL=my-own-deployment\n")
            self.assertEqual(ignored.read_text(), "MODEL_DEPLOYMENT_NAME=gpt-6-luna\n")

    def test_root_environment_follows_only_the_previous_setup_model(self):
        with tempfile.TemporaryDirectory() as temp:
            repo = Path(temp)
            self.assertFalse(hooks.update_root_model_setting("old", "new", repo))
            (repo / "azure.yaml").write_text("name: workshop\n")
            calls = []

            def fake_run(command, **kwargs):
                calls.append(command[1:])
                return subprocess.CompletedProcess(command, 0, stdout=current, stderr="")

            with mock.patch.object(hooks.subprocess, "run", side_effect=fake_run):
                current = "someone-elses-model\n"
                self.assertFalse(hooks.update_root_model_setting("old", "new", repo))
                current = "old\n"
                self.assertTrue(hooks.update_root_model_setting("old", "new", repo))

            self.assertEqual(
                calls[-1],
                ["env", "set", "AZURE_AI_MODEL_DEPLOYMENT_NAME", "new", "--no-prompt"],
            )
            self.assertEqual(len(calls), 3)

    def test_failed_root_update_is_reported_for_retry(self):
        with tempfile.TemporaryDirectory() as temp:
            repo = Path(temp)
            (repo / "azure.yaml").write_text("name: workshop\n")
            get_value = subprocess.CompletedProcess([], 0, stdout="old\n", stderr="")
            failed_set = subprocess.CompletedProcess([], 1, stdout="", stderr="")
            with mock.patch.object(
                hooks.subprocess, "run", side_effect=[get_value, failed_set]
            ):
                with self.assertRaises(RuntimeError):
                    hooks.update_root_model_setting("old", "new", repo)


class SearchRegionTests(unittest.TestCase):
    def run_mocked_preprovision(
        self,
        *,
        settings: dict[str, str] | None = None,
        offerings: dict | None = None,
        group_exists: bool = False,
        existing_resources: list[dict] | None = None,
        isatty: bool = True,
    ):
        saved: dict[str, str] = {}
        env_settings = {
            "WORKSHOP_DEPLOY_INVENTORY_APPS": "false",
            "WORKSHOP_DEPLOY_WEBCHAT_AUTH": "false",
            **(settings or {}),
        }

        def fake_az_json(*args):
            if args[:2] == ("group", "exists"):
                return group_exists
            if args[:2] == ("group", "show"):
                return {
                    "tags": {"workshop-setup-owner": OWNER_TOKEN},
                    "location": "swedencentral",
                }
            if args[:2] == ("resource", "list"):
                return existing_resources or []
            if args[:3] == ("cognitiveservices", "model", "list"):
                return CATALOG
            if args[:3] == ("cognitiveservices", "usage", "list"):
                return USAGE
            return None

        def fake_az_rest(method, url, **_):
            if "fetchOfferings" in url:
                return offerings
            if "checkNameAvailability" in url:
                return {"nameAvailable": True}
            if "checkDomainAvailability" in url:
                return {"isSubdomainAvailable": True}
            return None

        output = io.StringIO()
        env = {
            "AZURE_ENV_NAME": "workshop-test",
            "AZURE_LOCATION": "swedencentral",
        }
        with (
            mock.patch.dict(os.environ, env, clear=False),
            mock.patch.object(
                hooks,
                "get_setting",
                side_effect=lambda name, environment: env_settings.get(name),
            ),
            mock.patch.object(
                hooks,
                "set_settings",
                side_effect=lambda values, environment: saved.update(values) or True,
            ) as set_settings_mock,
            mock.patch.object(hooks, "current_subscription", return_value=SUBSCRIPTION),
            mock.patch.object(
                hooks, "learner_identity",
                return_value=shared.LearnerIdentity(PRINCIPAL_ID, "token", None),
            ),
            mock.patch.object(hooks, "signed_in_accounts_differ", return_value=False),
            mock.patch.object(hooks, "subscription_name", return_value="Workshop Test"),
            mock.patch.object(hooks, "az_json", side_effect=fake_az_json),
            mock.patch.object(shared, "az_json", side_effect=fake_az_json),
            mock.patch.object(hooks, "az_rest", side_effect=fake_az_rest),
            mock.patch.object(shared, "az_rest", side_effect=fake_az_rest),
            mock.patch.object(hooks, "choose_chat_model", return_value=True) as chat_prompt,
            mock.patch.object(
                hooks, "choose_embedding_model", return_value=True
            ) as embed_prompt,
            mock.patch.object(hooks, "prompt_for_approval", return_value=True) as approval,
            mock.patch.object(sys.stdin, "isatty", return_value=isatty),
            contextlib.redirect_stdout(output),
        ):
            os.environ.pop("WORKSHOP_APPROVE_PROVISION", None)
            status = hooks.preprovision()
        return status, output.getvalue(), saved, {
            "set_settings": set_settings_mock,
            "chat_prompt": chat_prompt,
            "embed_prompt": embed_prompt,
            "approval": approval,
        }

    def test_unavailable_search_region_reports_setting_and_stops_before_model_prompts(self):
        offerings = {
            "regions": [
                {
                    "regionName": "Sweden Central",
                    "skus": [{"sku": {"name": "standard"}}],
                    "features": [{"name": "SemanticSearch"}],
                },
                {
                    "regionName": "East US 2",
                    "skus": [{"sku": {"name": "basic"}}],
                    "features": [{"name": "SemanticSearch"}],
                },
            ]
        }
        status, output, saved, mocks = self.run_mocked_preprovision(
            offerings=offerings, isatty=True
        )

        self.assertEqual(status, 1)
        self.assertIn("Basic tier is not available in swedencentral", output)
        self.assertIn("WORKSHOP_SEARCH_LOCATION", output)
        self.assertIn(
            "azd -C setup-foundry env set WORKSHOP_SEARCH_LOCATION <region>", output
        )
        self.assertIn("does not choose a different region for you", output)
        self.assertIn("eastus2", output)
        mocks["chat_prompt"].assert_not_called()
        mocks["embed_prompt"].assert_not_called()
        mocks["approval"].assert_not_called()
        self.assertEqual(saved, {})

    def test_missing_semantic_ranker_surfaces_search_location_setting(self):
        offerings = {
            "regions": [
                {
                    "regionName": "swedencentral",
                    "skus": [{"sku": {"name": "basic"}}],
                    "features": [],
                },
                {
                    "regionName": "eastus2",
                    "skus": [{"sku": {"name": "basic"}}],
                    "features": [{"name": "SemanticSearch"}],
                },
            ]
        }
        output = io.StringIO()
        with (
            mock.patch.object(shared, "az_rest", return_value=offerings),
            contextlib.redirect_stdout(output),
        ):
            ok = shared.validate_search_region("swedencentral")

        self.assertFalse(ok)
        text = output.getvalue()
        self.assertIn("Semantic ranker is not available in swedencentral", text)
        self.assertIn("WORKSHOP_SEARCH_LOCATION", text)
        self.assertIn(
            "azd -C setup-foundry env set WORKSHOP_SEARCH_LOCATION <region>", text
        )
        self.assertIn("eastus2", text)

    def test_conflicting_existing_search_location_blocks_provisioning(self):
        name_id = shared.quick_name_id(SUBSCRIPTION, "workshop-test", PRINCIPAL_ID)
        group_name = shared.quick_resource_group("workshop-test", PRINCIPAL_ID, name_id)
        account_name = shared.quick_account_name(
            SUBSCRIPTION, "workshop-test", PRINCIPAL_ID, name_id
        )
        search_svc = shared.quick_search_name(account_name, "workshop-test", name_id)
        search_id = (
            f"/subscriptions/{SUBSCRIPTION}/resourceGroups/{group_name}"
            f"/providers/Microsoft.Search/searchServices/{search_svc}"
        )
        status, output, saved, mocks = self.run_mocked_preprovision(
            settings={"WORKSHOP_SEARCH_LOCATION": "swedencentral"},
            offerings={
                "regions": [
                    {
                        "regionName": "swedencentral",
                        "skus": [{"sku": {"name": "basic"}}],
                        "features": [{"name": "SemanticSearch"}],
                    }
                ]
            },
            group_exists=True,
            existing_resources=[
                {
                    "id": search_id,
                    "tags": {"workshop-setup-owner": OWNER_TOKEN},
                    "location": "eastus2",
                }
            ],
            isatty=True,
        )

        self.assertEqual(status, 1)
        self.assertIn(search_svc, output)
        self.assertIn("already exists in eastus2, not swedencentral", output)
        self.assertIn(
            "azd -C setup-foundry env set WORKSHOP_SEARCH_LOCATION eastus2", output
        )
        self.assertIn("azd -C setup-foundry down --purge", output)
        self.assertIn("No Azure resources were changed.", output)
        mocks["chat_prompt"].assert_not_called()
        mocks["embed_prompt"].assert_not_called()
        mocks["approval"].assert_not_called()
        self.assertEqual(saved, {})

    def test_matching_existing_search_location_continues(self):
        name_id = shared.quick_name_id(SUBSCRIPTION, "workshop-test", PRINCIPAL_ID)
        group_name = shared.quick_resource_group("workshop-test", PRINCIPAL_ID, name_id)
        account_name = shared.quick_account_name(
            SUBSCRIPTION, "workshop-test", PRINCIPAL_ID, name_id
        )
        search_svc = shared.quick_search_name(account_name, "workshop-test", name_id)
        search_id = (
            f"/subscriptions/{SUBSCRIPTION}/resourceGroups/{group_name}"
            f"/providers/Microsoft.Search/searchServices/{search_svc}"
        )
        status, output, saved, mocks = self.run_mocked_preprovision(
            settings={"WORKSHOP_SEARCH_LOCATION": "eastus2"},
            offerings={
                "regions": [
                    {
                        "regionName": "East US 2",
                        "skus": [{"sku": {"name": "basic"}}],
                        "features": [{"name": "SemanticSearch"}],
                    }
                ]
            },
            group_exists=True,
            existing_resources=[
                {
                    "id": search_id,
                    "tags": {"workshop-setup-owner": OWNER_TOKEN},
                    "location": "East US 2",
                }
            ],
            isatty=False,
        )

        self.assertEqual(status, 0, output)
        self.assertEqual(saved["WORKSHOP_SEARCH_LOCATION"], "eastus2")
        mocks["approval"].assert_called_once()

    def test_new_search_service_in_supported_region_continues(self):
        status, output, saved, mocks = self.run_mocked_preprovision(
            settings={"WORKSHOP_SEARCH_LOCATION": "eastus2"},
            offerings={
                "regions": [
                    {
                        "regionName": "East US 2",
                        "skus": [{"sku": {"name": "basic"}}],
                        "features": [{"name": "SemanticSearch"}],
                    }
                ]
            },
            group_exists=False,
            isatty=False,
        )

        self.assertEqual(status, 0, output)
        self.assertEqual(saved["WORKSHOP_SEARCH_LOCATION"], "eastus2")
        self.assertIn("Azure AI Search Basic in eastus2:", output)
        mocks["approval"].assert_called_once()

