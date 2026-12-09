import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SETUP = Path(__file__).resolve().parents[1] / "setup.py"
SETUP_PACKAGE = SETUP.parent / "setup_foundry"


def copy_setup(root: Path) -> Path:
    setup = root / "setup.py"
    shutil.copy2(SETUP, setup)
    shutil.copytree(SETUP_PACKAGE, root / "setup_foundry")
    return setup


USAGE_JSON = json.dumps(
    [
        {
            "name": {"value": "OpenAI.GlobalStandard.text-embedding-3-small"},
            "currentValue": 0,
            "limit": 1000,
        }
    ]
)
# One payload answers both Search offerings and name-availability requests.
REST_JSON = json.dumps(
    {
        "regions": [
            {
                "regionName": "swedencentral",
                "features": [{"name": "SemanticSearch"}],
                "skus": [{"sku": {"name": "basic"}}],
            }
        ],
        "nameAvailable": True,
    }
)
KNOWLEDGE_ARGS = [
    "--search-location",
    "swedencentral",
    "--embedding-model",
    "text-embedding-3-small",
    "--embedding-model-version",
    "1",
    "--embedding-sku",
    "GlobalStandard",
    "--embedding-capacity",
    "50",
]


class SetupCommandTests(unittest.TestCase):
    def test_infrastructure_templates_do_not_declare_resources_twice(self):
        if shutil.which("az") is None:
            self.skipTest("Azure CLI is required to compile the Bicep templates")
        probe = subprocess.run(
            ["az", "bicep", "version"],
            capture_output=True,
            text=True,
            check=False,
        )
        if probe.returncode:
            self.skipTest("Bicep CLI is required to compile the Bicep templates")

        def find_duplicates(template):
            resources = template.get("resources", {})
            entries = resources.values() if isinstance(resources, dict) else resources
            seen = set()
            duplicates = []
            for resource in entries:
                if not isinstance(resource, dict):
                    continue
                identity = (resource.get("type"), resource.get("name"))
                if identity in seen:
                    duplicates.append(identity)
                seen.add(identity)
                nested = (resource.get("properties") or {}).get("template")
                if isinstance(nested, dict):
                    duplicates.extend(find_duplicates(nested))
            return duplicates

        for name in ("monitoring.bicep", "knowledge.bicep"):
            result = subprocess.run(
                [
                    "az",
                    "bicep",
                    "build",
                    "--file",
                    str(SETUP.parent / "infra" / name),
                    "--stdout",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, f"{name} did not compile")
            template = json.loads(result.stdout)
            if isinstance(template, str):
                template = json.loads(template)
            self.assertEqual(
                find_duplicates(template),
                [],
                f"{name} contains duplicate resource declarations",
            )

    @unittest.skipIf(os.name == "nt", "POSIX command stubs require a POSIX host")
    def test_cleanup_retains_foundry_project_when_dependencies_are_unverified(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            setup = copy_setup(root)
            state_dir = root / ".azure/workshop-test"
            state_dir.mkdir(parents=True)
            state_dir.joinpath("foundation.json").write_text(json.dumps({
                "owner_token": "owner-token",
                "plan": {
                    "environment": "workshop-test",
                    "subscription": "00000000-0000-0000-0000-000000000001",
                    "resource_group": "rg-workshop-test",
                    "account": "workshop-test-account",
                    "project": "workshop-test-project",
                    "model_deployment": "gpt-4o",
                    "embedding_model": "text-embedding-3-small",
                    "reuse_resource_group": True,
                    "reuse_foundry_project": False,
                    "reuse_chat_deployment": False,
                },
                "runs": [{
                    "id": "run-one",
                    "resource_group_preexisting": True,
                    "preexisting": [],
                }],
                "role_assignments": [],
            }))
            fake_az = root / "az"
            fake_az.write_text(
                "#!/usr/bin/env python3\n"
                "import json, os, pathlib, sys\n"
                "a=sys.argv[1:]\n"
                "tags={'workshop-setup-owner':'owner-token','workshop-setup-run':'run-one'}\n"
                "if a[:2]==['resource','list']:\n"
                " print(json.dumps([{'name':'workshop-test-account',"
                "'type':'Microsoft.CognitiveServices/accounts'}]))\n"
                "elif a[:4]==['cognitiveservices','account','project','list']:\n"
                " print(json.dumps([{'name':'workshop-test-project','tags':tags}]))\n"
                "elif a[:4]==['cognitiveservices','account','deployment','list']:\n"
                " print(json.dumps([{'name':'gpt-4o','tags':tags}]))\n"
                "elif a[:4]==['cognitiveservices','account','connection','list'] or "
                "a[:5]==['cognitiveservices','account','project','connection','list']:\n"
                " print('[]')\n"
                "elif a[:2]==['resource','show']:\n"
                " rid=a[a.index('--ids')+1]\n"
                " if '/searchServices/' in rid: print('ResourceNotFound',file=sys.stderr); sys.exit(1)\n"
                " print(json.dumps({'id':rid,'tags':tags}))\n"
                "elif a[:1]==['rest']: print(json.dumps({'data':[]}))\n"
                "elif a[:2]==['resource','delete']:\n"
                " with open(os.environ['DELETE_MARKER'],'a') as log: "
                "log.write(a[a.index('--ids')+1]+'\\n')\n"
                "elif a[:2]==['group','delete']:\n"
                " pathlib.Path(os.environ['GROUP_MARKER']).touch(); sys.exit(0)\n"
                "else: sys.exit(1)\n"
            )
            fake_az.chmod(0o755)
            fake_azd = root / "azd"
            fake_azd.write_text(
                "#!/usr/bin/env python3\n"
                "print('https://workshop-test-account.services.ai.azure.com/"
                "api/projects/workshop-test-project')\n"
            )
            fake_azd.chmod(0o755)
            result = subprocess.run(
                [sys.executable, str(setup), "--cleanup", "--environment", "workshop-test"],
                input="yes\n",
                capture_output=True,
                text=True,
                env={
                    **os.environ,
                    "PATH": temp + os.pathsep + os.environ["PATH"],
                    "DELETE_MARKER": str(root / "deleted"),
                    "GROUP_MARKER": str(root / "group-deleted"),
                },
            )
            deleted = (root / "deleted").read_text() if (root / "deleted").exists() else ""
            group_deleted = (root / "group-deleted").exists()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("project", result.stdout.lower())
        self.assertEqual(deleted, "")
        self.assertFalse(group_deleted)

    @unittest.skipIf(os.name == "nt", "POSIX command stubs require a POSIX host")
    def test_cleanup_removes_run_owned_search_but_retains_reused_group(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            setup = copy_setup(root)
            state_dir = root / ".azure/workshop-test"
            state_dir.mkdir(parents=True)
            state_dir.joinpath("foundation.json").write_text(json.dumps({
                "owner_token": "owner-token",
                "plan": {
                    "environment": "workshop-test",
                    "subscription": "00000000-0000-0000-0000-000000000001",
                    "resource_group": "rg-workshop-test",
                    "account": "workshop-test-account",
                    "project": "workshop-test-project",
                    "model_deployment": "gpt-4o",
                    "embedding_model": "text-embedding-3-small",
                    "reuse_resource_group": True,
                    "reuse_foundry_project": False,
                    "reuse_chat_deployment": False,
                },
                "runs": [{
                    "id": "run-one",
                    "resource_group_preexisting": True,
                    "preexisting": [],
                }],
                "role_assignments": [],
            }))
            fake_az = root / "az"
            fake_az.write_text(
                "#!/usr/bin/env python3\n"
                "import json, os, pathlib, sys\n"
                "a=sys.argv[1:]\n"
                "if a[:2]==['resource','list']:\n"
                " items=[{'name':'workshop-test-account-search',"
                "'type':'Microsoft.Search/searchServices'}]\n"
                " if os.environ.get('RACE'):\n"
                "  counter=pathlib.Path(os.environ['RACE']); count=int(counter.read_text())+1 "
                "if counter.exists() else 1; counter.write_text(str(count))\n"
                "  if count>=3: items.append({'name':'lesson-storage',"
                "'type':'Microsoft.Storage/storageAccounts'})\n"
                " print(json.dumps(items))\n"
                "elif a[:2]==['resource','show']:\n"
                " print(json.dumps({'tags':{'workshop-setup-owner':os.environ.get('OWNER','owner-token'),"
                "'workshop-setup-run':'run-one'}}))\n"
                "elif a[:1]==['rest']:\n"
                " url=a[a.index('--url')+1]\n"
                " print(json.dumps({'value':[{'name':'lesson-index'}] "
                "if os.environ.get('HAS_INDEX') and '/indexes?' in url else []}))\n"
                "elif a[:2]==['resource','delete']:\n"
                " pathlib.Path(os.environ['DELETE_MARKER']).write_text(a[a.index('--ids')+1])\n"
                "elif a[:2]==['group','delete']:\n"
                " pathlib.Path(os.environ['GROUP_MARKER']).touch(); sys.exit(0)\n"
                "else: sys.exit(1)\n"
            )
            fake_az.chmod(0o755)
            command = [sys.executable, str(setup), "--cleanup", "--environment", "workshop-test"]
            env = {
                **os.environ,
                "PATH": temp + os.pathsep + os.environ["PATH"],
                "DELETE_MARKER": str(root / "deleted"),
                "GROUP_MARKER": str(root / "group-deleted"),
            }
            declined = subprocess.run(command, input="no\n", capture_output=True, text=True, env=env)
            foreign = subprocess.run(command, input="yes\n", capture_output=True, text=True, env={**env, "OWNER": "foreign"})
            lesson = subprocess.run(command, input="yes\n", capture_output=True, text=True, env={**env, "HAS_INDEX": "1"})
            state_path = state_dir / "foundation.json"
            state = json.loads(state_path.read_text())
            state["runs"][0]["preexisting"] = [
                "/subscriptions/00000000-0000-0000-0000-000000000001/"
                "resourcegroups/rg-workshop-test/providers/microsoft.search/"
                "searchservices/workshop-test-account-search"
            ]
            state_path.write_text(json.dumps(state))
            prior = subprocess.run(command, input="yes\n", capture_output=True, text=True, env=env)
            state["runs"][0]["preexisting"] = []
            state_path.write_text(json.dumps(state))
            race = subprocess.run(
                command, input="yes\n", capture_output=True, text=True,
                env={**env, "RACE": str(root / "race-counter")},
            )
            blocked_delete = (root / "deleted").exists()
            result = subprocess.run(command, input="yes\n", capture_output=True, text=True, env=env)
            deleted = (root / "deleted").read_text() if (root / "deleted").exists() else ""
            group_deleted = (root / "group-deleted").exists()
        self.assertFalse(blocked_delete)
        for blocked in (declined, foreign, lesson, prior, race):
            self.assertNotEqual(blocked.returncode, 0)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("/searchServices/workshop-test-account-search", deleted)
        self.assertFalse(group_deleted)

    @unittest.skipIf(os.name == "nt", "POSIX command stubs require a POSIX host")
    def test_cleanup_of_empty_setup_group_requires_confirmation(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            setup = copy_setup(root)
            state_dir = root / ".azure/workshop-test"
            state_dir.mkdir(parents=True)
            state_dir.joinpath("foundation.json").write_text(json.dumps({
                "owner_token": "owner-token",
                "plan": {
                    "environment": "workshop-test",
                    "subscription": "00000000-0000-0000-0000-000000000001",
                    "resource_group": "rg-workshop-test",
                    "account": "workshop-test-account",
                    "project": "workshop-test-project",
                    "model_deployment": "gpt-4o",
                    "embedding_model": "text-embedding-3-small",
                    "reuse_resource_group": False,
                    "reuse_foundry_project": False,
                    "reuse_chat_deployment": False,
                },
                "runs": [{
                    "id": "run-one",
                    "resource_group_preexisting": False,
                    "preexisting": [],
                }],
                "role_assignments": [],
            }))
            fake_az = root / "az"
            fake_az.write_text(
                "#!/usr/bin/env python3\n"
                "import json, os, pathlib, sys\n"
                "a=sys.argv[1:]\n"
                "if a[:2]==['resource','list']: print('[]')\n"
                "elif a[:2]==['group','show']:\n"
                " print(json.dumps({'workshop-setup-owner':'owner-token',"
                "'workshop-setup-run':os.environ.get('GROUP_RUN','run-one')}))\n"
                "elif a[:2]==['group','delete']:\n"
                " pathlib.Path(os.environ['DELETE_MARKER']).touch(); sys.exit(0)\n"
                "else: sys.exit(1)\n"
            )
            fake_az.chmod(0o755)
            cmd = [sys.executable, str(setup), "--cleanup", "--environment", "workshop-test"]
            env = {
                **os.environ,
                "PATH": temp + os.pathsep + os.environ["PATH"],
                "DELETE_MARKER": str(root / "deleted"),
            }
            declined = subprocess.run(cmd, input="no\n", capture_output=True, text=True, env=env)
            deleted_after_decline = (root / "deleted").exists()
            foreign_run = subprocess.run(
                cmd, input="yes\n", capture_output=True, text=True,
                env={**env, "GROUP_RUN": "different-run"},
            )
            deleted_after_foreign_run = (root / "deleted").exists()
            accepted = subprocess.run(cmd, input="yes\n", capture_output=True, text=True, env=env)
            deleted_after_approval = (root / "deleted").exists()
        self.assertFalse(deleted_after_decline, declined.stdout)
        self.assertNotEqual(foreign_run.returncode, 0)
        self.assertFalse(deleted_after_foreign_run)
        self.assertEqual(accepted.returncode, 0, accepted.stdout + accepted.stderr)
        self.assertTrue(deleted_after_approval)
        self.assertIn("RESULT: CLEANUP COMPLETE", accepted.stdout)
        self.assertNotIn("PROVISIONED", accepted.stdout)

    @unittest.skipIf(os.name == "nt", "POSIX command stubs require a POSIX host")
    def test_cleanup_refuses_resource_group_with_unrelated_resources(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            setup = copy_setup(root)
            state_dir = root / ".azure/workshop-test"
            state_dir.mkdir(parents=True)
            state_dir.joinpath("foundation.json").write_text(json.dumps({
                "owner_token": "owner-token",
                "plan": {
                    "environment": "workshop-test",
                    "subscription": "00000000-0000-0000-0000-000000000001",
                    "resource_group": "rg-workshop-test",
                    "account": "workshop-test-account",
                    "project": "workshop-test-project",
                    "model_deployment": "gpt-4o",
                    "embedding_model": "text-embedding-3-small",
                    "reuse_resource_group": False,
                    "reuse_foundry_project": False,
                    "reuse_chat_deployment": False,
                },
                "runs": [{
                    "id": "run-one",
                    "resource_group_preexisting": False,
                    "preexisting": [],
                }],
            }))
            fake_az = root / "az"
            fake_az.write_text(
                "#!/usr/bin/env python3\n"
                "import json, os, pathlib, sys\n"
                "a=sys.argv[1:]\n"
                "if a[:2]==['resource','list']:\n"
                " print(json.dumps([{'name':'lesson-storage',"
                "'type':'Microsoft.Storage/storageAccounts'}]))\n"
                "elif 'delete' in a:\n"
                " pathlib.Path(os.environ['DELETE_MARKER']).touch(); sys.exit(0)\n"
                "else: sys.exit(1)\n"
            )
            fake_az.chmod(0o755)
            result = subprocess.run(
                [sys.executable, str(setup), "--cleanup", "--environment", "workshop-test"],
                input="yes\n",
                capture_output=True,
                text=True,
                env={
                    **os.environ,
                    "PATH": temp + os.pathsep + os.environ["PATH"],
                    "DELETE_MARKER": str(root / "deleted"),
                },
            )
            deleted = (root / "deleted").exists()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("unauthorized", result.stdout.lower())
        self.assertFalse(deleted)

    @unittest.skipIf(os.name == "nt", "POSIX command stubs require a POSIX host")
    def test_existing_resource_group_reuse_does_not_adopt_matching_resources(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            setup = copy_setup(root)
            fake_az = root / "az"
            fake_az.write_text(
                "#!/usr/bin/env python3\n"
                "import json, os, sys\n"
                "a=sys.argv[1:]\n"
                "if a[:2]==['account','show']: print('selected')\n"
                "elif a[:3]==['cognitiveservices','model','list']:\n"
                " print(json.dumps([\n"
                "  {'model':{'name':'gpt-4o','version':'2024-11-20','format':'OpenAI',"
                "'skus':[{'name':'GlobalStandard'}]}},\n"
                "  {'model':{'name':'text-embedding-3-small','version':'1','format':'OpenAI',"
                "'skus':[{'name':'GlobalStandard'}]}}]))\n"
                "elif a[:1]==['rest']:\n"
                " url=a[a.index('--url')+1]\n"
                " if 'fetchOfferings' in url: print(json.dumps(json.loads("
                + repr(REST_JSON)
                + ")))\n"
                " elif 'checkNameAvailability' in url: "
                "print(json.dumps({'nameAvailable':True}))\n"
                " else: sys.exit(1)\n"
                "elif a[:2]==['group','exists']: print('true')\n"
                "elif a[:2]==['resource','list']:\n"
                " print(json.dumps([{'name':'workshop-test-account',"
                "'type':'Microsoft.CognitiveServices/accounts'}]))\n"
                "elif a[:4]==['cognitiveservices','account','deployment','list']:\n"
                " print('[]')\n"
                "elif a[:4]==['cognitiveservices','account','project','list']:\n"
                " print('[]')\n"
                "else: sys.exit(1)\n"
            )
            fake_az.chmod(0o755)
            marker = root / "azd-called"
            fake_azd = root / "azd"
            fake_azd.write_text(
                "#!/usr/bin/env python3\n"
                "import os, pathlib, sys\n"
                "if sys.argv[1:2]==['provision']:\n"
                " pathlib.Path(os.environ['MARKER']).touch()\n"
            )
            fake_azd.chmod(0o755)
            result = subprocess.run(
                [
                    sys.executable,
                    str(setup),
                    "--environment", "workshop-test",
                    "--subscription", "00000000-0000-0000-0000-000000000001",
                    "--location", "eastus2",
                    "--resource-group", "rg-workshop-test",
                    "--reuse-resource-group",
                    "--account", "workshop-test-account",
                    "--project", "workshop-test-project",
                    "--model", "gpt-4o",
                    "--model-version", "2024-11-20",
                    "--sku", "GlobalStandard",
                    "--capacity", "10",
                    *KNOWLEDGE_ARGS,
                ],
                input="yes\n",
                capture_output=True,
                text=True,
                check=False,
                env={
                    **os.environ,
                    "PATH": temp + os.pathsep + os.environ["PATH"],
                    "MARKER": str(marker),
                },
            )

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("already exists in the selected group", result.stdout)
        self.assertIn("select it explicitly for reuse", result.stdout)
        self.assertFalse(marker.exists())

    @unittest.skipIf(os.name == "nt", "POSIX command stubs require a POSIX host")
    def test_existing_empty_resource_group_is_kept_and_passed_to_provisioner(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            setup = copy_setup(root)
            fake_az = root / "az"
            fake_az.write_text(
                "#!/usr/bin/env python3\n"
                "import json, os, sys\n"
                "a=sys.argv[1:]\n"
                "if a[:2]==['account','show']: print('selected')\n"
                "elif a[:3]==['cognitiveservices','model','list']:\n"
                " print(json.dumps([\n"
                "  {'model':{'name':'gpt-4o','version':'2024-11-20','format':'OpenAI',"
                "'skus':[{'name':'GlobalStandard'}]}},\n"
                "  {'model':{'name':'text-embedding-3-small','version':'1','format':'OpenAI',"
                "'skus':[{'name':'GlobalStandard'}]}}]))\n"
                "elif a[:3]==['cognitiveservices','usage','list']:\n"
                " print(json.dumps(json.loads("
                + repr(USAGE_JSON)
                + ")))\n"
                "elif a[:1]==['rest']:\n"
                " url=a[a.index('--url')+1]\n"
                " if 'fetchOfferings' in url: print(json.dumps(json.loads("
                + repr(REST_JSON)
                + ")))\n"
                " elif 'checkNameAvailability' in url: "
                "print(json.dumps({'nameAvailable':True}))\n"
                " else: sys.exit(1)\n"
                "elif a[:2]==['group','exists']: print('true')\n"
                "elif a[:2]==['resource','list']: print('[]')\n"
                "elif a[:4]==['cognitiveservices','account','project','list']: "
                "print('[]')\n"
                "else: sys.exit(1)\n"
            )
            fake_az.chmod(0o755)
            settings_log = root / "azd-settings"
            fake_azd = root / "azd"
            fake_azd.write_text(
                "#!/usr/bin/env python3\n"
                "import os, pathlib, sys\n"
                "a=sys.argv[1:]\n"
                "if a[:2]==['env','new']: sys.exit(0)\n"
                "if a[:2]==['env','set']:\n"
                " with open(os.environ['SETTINGS_LOG'],'a') as f: "
                "f.write(a[2]+'='+a[3]+'\\n')\n"
                " sys.exit(0)\n"
                "if a[:1]==['provision']:\n"
                " pathlib.Path(os.environ['PROVISION_LOG']).touch(); sys.exit(1)\n"
                "else: sys.exit(1)\n"
            )
            fake_azd.chmod(0o755)
            result = subprocess.run(
                [
                    sys.executable,
                    str(setup),
                    "--environment", "workshop-test",
                    "--subscription", "00000000-0000-0000-0000-000000000001",
                    "--location", "eastus2",
                    "--resource-group", "rg-workshop-test",
                    "--reuse-resource-group",
                    "--account", "workshop-test-account",
                    "--project", "workshop-test-project",
                    "--model", "gpt-4o",
                    "--model-version", "2024-11-20",
                    "--sku", "GlobalStandard",
                    "--capacity", "10",
                    *KNOWLEDGE_ARGS,
                ],
                input="yes\nno\n",
                capture_output=True,
                text=True,
                check=False,
                env={
                    **os.environ,
                    "PATH": temp + os.pathsep + os.environ["PATH"],
                    "SETTINGS_LOG": str(settings_log),
                    "PROVISION_LOG": str(root / "provision-called"),
                },
            )
            settings = settings_log.read_text() if settings_log.exists() else ""
            provision_called = (root / "provision-called").exists()
            state = json.loads(
                (root / ".azure/workshop-test/foundation.json").read_text()
            )

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Reuse existing resource group rg-workshop-test", result.stdout)
        self.assertIn(
            "WORKSHOP_REUSE_RESOURCE_GROUP=true", settings, result.stdout + result.stderr
        )
        self.assertTrue(provision_called)
        self.assertIn("Run-created resources are retained", result.stdout)
        self.assertEqual(len(state["runs"]), 1)
        self.assertTrue(state["runs"][0]["resource_group_preexisting"])
        self.assertEqual(state["runs"][0]["preexisting"], [])
        self.assertTrue(state["runs"][0]["id"])

    @unittest.skipIf(os.name == "nt", "POSIX command stubs require a POSIX host")
    def test_setup_provisions_monitoring_assigns_access_and_reuses_it(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            setup = copy_setup(root)
            fake_az = root / "az"
            fake_az.write_text(
                "#!/usr/bin/env python3\n"
                "import json, os, pathlib, sys\n"
                "a=sys.argv[1:]\n"
                "state=json.loads(pathlib.Path(os.environ['STATE_FILE']).read_text()) "
                "if pathlib.Path(os.environ['STATE_FILE']).exists() else {}\n"
                "owner=state.get('owner_token','owner-token')\n"
                "app='/subscriptions/00000000-0000-0000-0000-000000000001/"
                "resourceGroups/rg-workshop-test/providers/Microsoft.Insights/"
                "components/workshop-test-account-appi'\n"
                "law='/subscriptions/00000000-0000-0000-0000-000000000001/"
                "resourceGroups/rg-workshop-test/providers/Microsoft.OperationalInsights/"
                "workspaces/workshop-test-account-law'\n"
                "assignments_path=pathlib.Path(os.environ['ASSIGNMENTS_FILE'])\n"
                "assignments=json.loads(assignments_path.read_text()) "
                "if assignments_path.exists() else []\n"
                "run_id=pathlib.Path(os.environ['DEPLOYMENT_ID_FILE']).read_text() "
                "if pathlib.Path(os.environ['DEPLOYMENT_ID_FILE']).exists() else 'run-id'\n"
                "if os.environ.get('PREVIOUS_MONITORING'): run_id='previous-run'\n"
                "search='/subscriptions/00000000-0000-0000-0000-000000000001/"
                "resourceGroups/rg-workshop-test/providers/Microsoft.Search/"
                "searchServices/workshop-test-account-search'\n"
                "if a[:2]==['account','show']: print('selected')\n"
                "elif a[:2]==['cognitiveservices','model']:\n"
                " print(json.dumps([{'model':{'name':'gpt-4o','version':'2024-11-20',"
                "'format':'OpenAI','skus':[{'name':'GlobalStandard'}]}},"
                "{'model':{'name':'text-embedding-3-small','version':'1',"
                "'format':'OpenAI','skus':[{'name':'GlobalStandard'}]}}]))\n"
                "elif a[:3]==['cognitiveservices','usage','list']:\n"
                " print(json.dumps([{'name':{'value':"
                "'OpenAI.GlobalStandard.text-embedding-3-small'},"
                "'currentValue':0,'limit':1000}]))\n"
                "elif a[:1]==['rest']:\n"
                " url=a[a.index('--url')+1]\n"
                " with open(os.environ['REST_LOG'],'a') as log: "
                "log.write(url+' '+(a[a.index('--resource')+1] if '--resource' in a else '')+'\\n')\n"
                " if 'fetchOfferings' in url: print(json.dumps({'regions':[{"
                "'regionName':'swedencentral','features':[{'name':'SemanticSearch'}],"
                "'skus':[{'sku':{'name':'basic'}}]}]}))\n"
                " elif 'checkNameAvailability' in url: print(json.dumps({'nameAvailable':True}))\n"
                " elif '/indexes' in url:\n"
                "  if os.environ.get('SEARCH_DENIED'): sys.exit(1)\n"
                "  print(json.dumps({'value':[{'name':'lesson-index'}] "
                "if os.environ.get('HAS_SEARCH_INDEX') else []}))\n"
                " elif any('/'+x in url for x in ('aliases','datasources','indexers',"
                "'skillsets','synonymmaps','knowledgebases','knowledgesources')):\n"
                "  print(json.dumps({'value':[]}))\n"
                " elif '/agents?' in url:\n"
                "  print(json.dumps({'data':[{'name':'lesson-agent'}] "
                "if os.environ.get('HAS_AGENTS') else []}))\n"
                " elif '/evaluators?' in url:\n"
                "  if 'type=custom' not in url or "
                "'Foundry-Features=Evaluations=V1Preview' not in a: sys.exit(1)\n"
                "  print(json.dumps({'value':[]}))\n"
                " elif '/memory_stores?' in url:\n"
                "  if 'Foundry-Features=MemoryStores=V1Preview' not in a: sys.exit(1)\n"
                "  print(json.dumps({'data':[]}))\n"
                " elif '/redTeams/runs?' in url:\n"
                "  if 'Foundry-Features=RedTeams=V1Preview' not in a: sys.exit(1)\n"
                "  print(json.dumps({'value':[]}))\n"
                " elif '/schedules?' in url:\n"
                "  if 'Foundry-Features=Schedules=V1Preview' not in a: sys.exit(1)\n"
                "  print(json.dumps({'value':[]}))\n"
                " elif any('/'+x in url for x in ('datasets?','evaluationrules?',"
                "'openai/v1/conversations','openai/v1/responses')):\n"
                "  print(json.dumps({'data':[]}))\n"
                " elif '/openai/v1/embeddings' in url: print(json.dumps({'data':[{'embedding':[0.1]}]}))\n"
                " elif '/openai/v1/chat/completions' in url:\n"
                "  if os.environ.get('JUDGE_DENIED'): sys.exit(1)\n"
                "  request=json.load(open(a[a.index('--body')+1][1:]))\n"
                "  if request.get('model')!='judge-gpt4o': sys.exit(1)\n"
                "  print(json.dumps({'choices':[{'message':{'content':'OK'}}]}))\n"
                " elif '/openai/v1/evals' in url: print(json.dumps({'object':'list','data':[]}))\n"
                " else: sys.exit(1)\n"
                "elif a[:2]==['group','exists']:\n"
                " print(str(pathlib.Path(os.environ['GROUP_MARKER']).exists()).lower())\n"
                "elif a[:2]==['group','show']: print(owner)\n"
                "elif a[:2]==['resource','list']:\n"
                " print(json.dumps([\n"
                "  {'name':'workshop-test-account','type':'Microsoft.CognitiveServices/accounts',"
                "'tags':{'workshop-setup-owner':owner}},\n"
                "  {'name':'workshop-test-account-appi','type':'Microsoft.Insights/components',"
                "'tags':{'workshop-setup-owner':owner}},\n"
                "  {'name':'workshop-test-account-law',"
                "'type':'Microsoft.OperationalInsights/workspaces',"
                "'tags':{'workshop-setup-owner':owner}},\n"
                "  {'name':'workshop-test-account-search',"
                "'type':'Microsoft.Search/searchServices',"
                "'tags':{'workshop-setup-owner':owner}}]))\n"
                "elif a[:4]==['cognitiveservices','account','project','list']:\n"
                " print(json.dumps([{'name':'workshop-test-project',"
                "'tags':{'workshop-setup-owner':owner}}]))\n"
                "elif a[:5]==['cognitiveservices','account','project','connection','list']:\n"
                " if os.environ.get('CONNECTION_LIST_DENIED') and '--query' in a: sys.exit(1)\n"
                " connections=[{'name':'workshop-monitoring','properties':"
                "{'category':'AppInsights','target':app,"
                "'authType':'ProjectManagedIdentity','metadata':"
                "{'WorkshopSetupOwner':owner,"
                "'WorkshopSetupRun':run_id,"
                "'ApplicationInsightsConnectionString':'CONNECTION-STRING-SENTINEL'}}}]\n"
                " if os.environ.get('HAS_EXTRA_CONNECTION'):\n"
                "  connections.append({'name':'lesson-search','properties':"
                "{'category':'CognitiveSearch'}})\n"
                " print(json.dumps(connections))\n"
                "elif a[:4]==['cognitiveservices','account','deployment','list']:\n"
                " print(json.dumps([{'name':'judge-gpt4o','tags':{'workshop-setup-owner':owner}},"
                "{'name':'text-embedding-3-small','tags':{'workshop-setup-owner':owner}}]))\n"
                "elif a[:3]==['ad','signed-in-user','show']: "
                "print('00000000-0000-0000-0000-000000000003')\n"
                "elif a[:3]==['role','assignment','list']:\n"
                " if '--all' in a and '--scope' in a: sys.exit(1)\n"
                " if os.environ.get('DROP_WORKSPACE_ROLE'):\n"
                "  assignments=[x for x in assignments if not "
                "(x.get('scope')==law and x.get('roleDefinitionId','').endswith("
                "'/73c42c96-874c-492b-b04d-ab87d138a893'))]\n"
                " if os.environ.get('DROP_FOUNDRY_USER'):\n"
                "  assignments=[x for x in assignments if not "
                "x.get('roleDefinitionId','').endswith('/53ca6127-db72-4b80-b1b0-d745d6d5456d')]\n"
                " if '--include-inherited' in a: assignments=assignments+[{"
                "'principalId':'00000000-0000-0000-0000-000000000003',"
                "'roleDefinitionId':'/subscriptions/00000000-0000-0000-0000-000000000001/"
                "providers/Microsoft.Authorization/roleDefinitions/53ca6127-db72-4b80-b1b0-d745d6d5456d',"
                "'scope':'/subscriptions/00000000-0000-0000-0000-000000000001'}]\n"
                " print(json.dumps(assignments))\n"
                "elif a[:3]==['role','assignment','create']:\n"
                " get=lambda k:a[a.index(k)+1]\n"
                " if os.environ.get('FAIL_FOUNDRY_USER') and "
                "get('--role')=='53ca6127-db72-4b80-b1b0-d745d6d5456d': sys.exit(1)\n"
                " if os.environ.get('FAIL_READER_ROLE') and "
                "get('--role')=='73c42c96-874c-492b-b04d-ab87d138a893': sys.exit(1)\n"
                " item={'id':get('--scope').rstrip('/')+'/providers/"
                "Microsoft.Authorization/roleAssignments/'+get('--name'),"
                "'scope':get('--scope'),"
                "'principalId':get('--assignee-object-id'),"
                "'roleDefinitionId':'/subscriptions/00000000-0000-0000-0000-000000000001/"
                "providers/Microsoft.Authorization/roleDefinitions/'+get('--role')}\n"
                " assignments.append(item); assignments_path.write_text(json.dumps(assignments))\n"
                " print(json.dumps(item))\n"
                "elif a[:2]==['resource','show']:\n"
                " resource_id=a[a.index('--ids')+1]\n"
                " if '/searchServices/' in resource_id:\n"
                "  search_run='previous-run' if os.environ.get('PREVIOUS_SEARCH') else run_id\n"
                "  print(json.dumps({'id':search,'tags':"
                "{'workshop-setup-owner':owner,'workshop-setup-run':search_run},"
                "'sku':{'name':'basic'},'identity':{'principalId':"
                "'00000000-0000-0000-0000-000000000004'},'properties':"
                "{'disableLocalAuth':not bool(os.environ.get('BAD_SEARCH')),"
                "'publicNetworkAccess':'Enabled'}}))\n"
                " elif '/deployments/' in resource_id:\n"
                "  print(json.dumps({'tags':"
                "{'workshop-setup-owner':owner,'workshop-setup-run':run_id},"
                "'properties':{'provisioningState':'Succeeded','model':"
                "{'format':'OpenAI','name':'text-embedding-3-small' "
                "if 'embedding' in resource_id else 'gpt-4o',"
                "'version':'1' if 'embedding' in resource_id else '2024-11-20'}}}))\n"
                " elif '/connections/' in resource_id:\n"
                "  target='wrong-target' if os.environ.get('BAD_CONNECTION') else app\n"
                "  print(json.dumps({'properties':{'category':'AppInsights','target':target,"
                "'authType':'ProjectManagedIdentity','metadata':"
                "{'WorkshopSetupOwner':owner,'WorkshopSetupRun':run_id,"
                "'ApplicationInsightsConnectionString':'CONNECTION-STRING-SENTINEL'}}}))\n"
                " elif '/components/' in resource_id:\n"
                "  print(json.dumps({'id':app,'tags':"
                "{'workshop-setup-owner':owner,'workshop-setup-run':run_id},"
                "'properties':{'WorkspaceResourceId':law,'DisableLocalAuth':"
                "not bool(os.environ.get('BAD_MONITORING_RESOURCE')),"
                "'AppId':'app-id'}}))\n"
                " else:\n"
                "  if os.environ.get('WORKSPACE_UNREADABLE'): sys.exit(1)\n"
                "  print(json.dumps({'id':law,'tags':"
                "{'workshop-setup-owner':owner,'workshop-setup-run':run_id},"
                "'properties':{'sku':{'name':'PerGB2018'},'retentionInDays':30}}))\n"
                "elif a[:2]==['resource','delete']:\n"
                " with open(os.environ['DELETE_MARKER'],'a') as log: "
                "log.write(a[a.index('--ids')+1]+'\\n')\n"
                " sys.exit(0)\n"
                "elif a[:3]==['role','assignment','delete']:\n"
                " ident=a[a.index('--ids')+1]\n"
                " assignments=[x for x in assignments if x.get('id')!=ident]\n"
                " assignments_path.write_text(json.dumps(assignments))\n"
                " pathlib.Path(os.environ['DELETE_MARKER']).touch(); sys.exit(0)\n"
                "else: sys.exit(1)\n"
            )
            fake_az.chmod(0o755)
            fake_azd = root / "azd"
            fake_azd.write_text(
                "#!/usr/bin/env python3\n"
                "import os, pathlib, sys\n"
                "a=sys.argv[1:]\n"
                "if a[:2]==['env','new']: sys.exit(0)\n"
                "if a[:2]==['env','set']:\n"
                " if a[2]=='WORKSHOP_DEPLOYMENT_ID':\n"
                "  pathlib.Path(os.environ['DEPLOYMENT_ID_FILE']).write_text(a[3])\n"
                " sys.exit(0)\n"
                "if a[:1]==['provision']:\n"
                " pathlib.Path(os.environ['GROUP_MARKER']).touch(); sys.exit(0)\n"
                "if a[:2]==['env','get-value']:\n"
                " values={\n"
                " 'FOUNDRY_PROJECT_ENDPOINT':'https://workshop-test-account.services.ai.azure.com/api/projects/workshop-test-project',\n"
                " 'FOUNDRY_MODEL':'judge-gpt4o',\n"
                " 'AZURE_AI_PROJECT_IDENTITY_PRINCIPAL_ID':'00000000-0000-0000-0000-000000000002',\n"
                " 'AZURE_APPLICATION_INSIGHTS_RESOURCE_ID':'/subscriptions/00000000-0000-0000-0000-000000000001/resourceGroups/rg-workshop-test/providers/Microsoft.Insights/components/workshop-test-account-appi',\n"
                " 'AZURE_APPLICATION_INSIGHTS_APP_ID':'app-id',\n"
                " 'AZURE_LOG_ANALYTICS_WORKSPACE_RESOURCE_ID':'/subscriptions/00000000-0000-0000-0000-000000000001/resourceGroups/rg-workshop-test/providers/Microsoft.OperationalInsights/workspaces/workshop-test-account-law',\n"
                " 'AZURE_AI_PROJECT_ID':'/subscriptions/00000000-0000-0000-0000-000000000001/resourceGroups/rg-workshop-test/providers/Microsoft.CognitiveServices/accounts/workshop-test-account/projects/workshop-test-project',\n"
                " 'AZURE_AI_SEARCH_SERVICE_ID':'/subscriptions/00000000-0000-0000-0000-000000000001/resourceGroups/rg-workshop-test/providers/Microsoft.Search/searchServices/workshop-test-account-search',\n"
                " 'AZURE_AI_SEARCH_ENDPOINT':'https://workshop-test-account-search.search.windows.net',\n"
                " 'AZURE_AI_SEARCH_PRINCIPAL_ID':'00000000-0000-0000-0000-000000000004',\n"
                " 'AZURE_AI_EMBEDDING_DEPLOYMENT':'text-embedding-3-small',\n"
                " 'AZURE_MONITORING_CONNECTION_ID':'/subscriptions/00000000-0000-0000-0000-000000000001/resourceGroups/rg-workshop-test/providers/Microsoft.CognitiveServices/accounts/workshop-test-account/projects/workshop-test-project/connections/workshop-monitoring'}\n"
                " print(values[a[2]])\n"
                "else: sys.exit(1)\n"
            )
            fake_azd.chmod(0o755)
            cmd = [
                sys.executable,
                str(setup),
                "--environment",
                "workshop-test",
                "--subscription",
                "00000000-0000-0000-0000-000000000001",
                "--location",
                "eastus2",
                "--resource-group",
                "rg-workshop-test",
                "--account",
                "workshop-test-account",
                "--project",
                "workshop-test-project",
                "--model",
                "gpt-4o",
                "--model-deployment",
                "judge-gpt4o",
                "--model-version",
                "2024-11-20",
                "--sku",
                "GlobalStandard",
                "--capacity",
                "10",
                *KNOWLEDGE_ARGS,
            ]
            env = {
                **os.environ,
                "PATH": temp + os.pathsep + os.environ["PATH"],
                "STATE_FILE": str(root / ".azure/workshop-test/foundation.json"),
                "ASSIGNMENTS_FILE": str(root / "assignments.json"),
                "GROUP_MARKER": str(root / "group-created"),
                "DEPLOYMENT_ID_FILE": str(root / "deployment-id"),
                "DELETE_MARKER": str(root / "deleted"),
                "REST_LOG": str(root / "rest.log"),
                "WORKSHOP_SETUP_ACCESS_ATTEMPTS": "1",
            }
            agent_dependency = subprocess.run(
                cmd,
                input="yes\nyes\n",
                capture_output=True,
                text=True,
                env={**env, "FAIL_READER_ROLE": "1", "HAS_AGENTS": "1"},
            )
            agent_deletes = (root / "deleted").exists()
            (root / "group-created").unlink(missing_ok=True)
            (root / "assignments.json").unlink(missing_ok=True)
            connection_dependency = subprocess.run(
                cmd,
                input="yes\nyes\n",
                capture_output=True,
                text=True,
                env={**env, "FAIL_READER_ROLE": "1", "HAS_EXTRA_CONNECTION": "1"},
            )
            connection_deletes = (root / "deleted").exists()
            (root / "deleted").unlink(missing_ok=True)
            (root / "group-created").unlink(missing_ok=True)
            (root / "assignments.json").unlink(missing_ok=True)
            unverified_connection = subprocess.run(
                cmd,
                input="yes\nyes\n",
                capture_output=True,
                text=True,
                env={**env, "FAIL_READER_ROLE": "1", "CONNECTION_LIST_DENIED": "1"},
            )
            unverified_connection_deletes = (root / "deleted").exists()
            (root / "deleted").unlink(missing_ok=True)
            (root / "group-created").unlink(missing_ok=True)
            (root / "assignments.json").unlink(missing_ok=True)
            lesson_dependency = subprocess.run(
                cmd,
                input="yes\nyes\n",
                capture_output=True,
                text=True,
                env={**env, "FAIL_READER_ROLE": "1", "HAS_SEARCH_INDEX": "1"},
            )
            lesson_deletes = (root / "deleted").exists()
            (root / "group-created").unlink(missing_ok=True)
            (root / "assignments.json").unlink(missing_ok=True)
            uncertain_rollback = subprocess.run(
                cmd,
                input="yes\nyes\n",
                capture_output=True,
                text=True,
                env={**env, "FAIL_READER_ROLE": "1", "PREVIOUS_SEARCH": "1"},
            )
            uncertain_deletes = (root / "deleted").read_text()
            (root / "deleted").unlink(missing_ok=True)
            (root / "group-created").unlink(missing_ok=True)
            failed_and_rolled_back = subprocess.run(
                cmd,
                input="yes\nyes\n",
                capture_output=True,
                text=True,
                env={**env, "FAIL_READER_ROLE": "1"},
            )
            rollback_deleted = (root / "deleted").read_text()
            rollback_assignments = json.loads((root / "assignments.json").read_text())
            (root / "deleted").unlink(missing_ok=True)
            first = subprocess.run(
                cmd, input="yes\n", capture_output=True, text=True, env=env
            )
            self.assertEqual(
                first.returncode,
                0,
                first.stdout + first.stderr,
            )
            second = subprocess.run(
                cmd, input="yes\n", capture_output=True, text=True, env=env
            )
            rest_log = (root / "rest.log").read_text()
            search_denied = subprocess.run(
                cmd,
                input="yes\nyes\n",
                capture_output=True,
                text=True,
                env={**env, "SEARCH_DENIED": "1"},
            )
            search_denied_deletes = (root / "deleted").exists()
            judge_denied = subprocess.run(
                cmd,
                input="yes\n",
                capture_output=True,
                text=True,
                env={**env, "JUDGE_DENIED": "1"},
            )
            evaluation_handoff = subprocess.run(
                cmd,
                input="yes\n",
                capture_output=True,
                text=True,
                env={**env, "DROP_FOUNDRY_USER": "1", "FAIL_FOUNDRY_USER": "1"},
            )
            evaluation_deletes = (root / "deleted").exists()
            bad_search = subprocess.run(
                cmd,
                input="yes\nno\n",
                capture_output=True,
                text=True,
                env={**env, "BAD_SEARCH": "1"},
            )
            bad_connection = subprocess.run(
                cmd,
                input="yes\nno\n",
                capture_output=True,
                text=True,
                env={**env, "BAD_CONNECTION": "1", "PREVIOUS_MONITORING": "1"},
            )
            bad_monitoring_resource = subprocess.run(
                cmd,
                input="yes\nno\n",
                capture_output=True,
                text=True,
                env={**env, "BAD_MONITORING_RESOURCE": "1"},
            )
            missing_role = subprocess.run(
                cmd,
                input="yes\nyes\n",
                capture_output=True,
                text=True,
                env={
                    **env,
                    "DROP_WORKSPACE_ROLE": "1",
                    "FAIL_READER_ROLE": "1",
                    "PREVIOUS_MONITORING": "1",
                },
            )
            assignments_file = root / "assignments.json"
            assignments = (
                json.loads(assignments_file.read_text())
                if assignments_file.exists()
                else []
            )
            later_deletes = (root / "deleted").exists()
            unreadable_file = root / "unreadable-assignments.json"
            unreadable_workspace = subprocess.run(
                cmd,
                input="yes\nno\n",
                capture_output=True,
                text=True,
                env={
                    **env,
                    "WORKSPACE_UNREADABLE": "1",
                    "ASSIGNMENTS_FILE": str(unreadable_file),
                },
            )
            unreadable_assignments = (
                json.loads(unreadable_file.read_text())
                if unreadable_file.exists()
                else []
            )

        self.assertNotEqual(agent_dependency.returncode, 0)
        self.assertFalse(agent_deletes, agent_dependency.stdout)
        self.assertIn("project assets", agent_dependency.stdout)
        self.assertNotEqual(connection_dependency.returncode, 0)
        self.assertFalse(connection_deletes, connection_dependency.stdout)
        self.assertIn("project assets", connection_dependency.stdout)
        self.assertNotEqual(unverified_connection.returncode, 0)
        self.assertFalse(unverified_connection_deletes, unverified_connection.stdout)
        self.assertIn("project assets", unverified_connection.stdout)
        self.assertNotEqual(lesson_dependency.returncode, 0)
        self.assertFalse(lesson_deletes, lesson_dependency.stdout)
        self.assertIn("Search assets", lesson_dependency.stdout)
        self.assertNotEqual(uncertain_rollback.returncode, 0)
        self.assertNotIn("/searchServices/", uncertain_deletes)
        self.assertIn("could not be verified and was retained", uncertain_rollback.stdout)
        self.assertNotIn(
            "Run-created monitoring and knowledge resources and grants were rolled back.",
            uncertain_rollback.stdout,
        )
        self.assertNotEqual(failed_and_rolled_back.returncode, 0)
        self.assertIn("Azure AI Search service created by this run", failed_and_rolled_back.stdout)
        self.assertIn(
            "Run-created monitoring and knowledge resources and grants were rolled back.",
            failed_and_rolled_back.stdout,
        )
        self.assertIn("/searchServices/workshop-test-account-search", rollback_deleted)
        self.assertIn("/deployments/text-embedding-3-small", rollback_deleted)
        self.assertEqual(rollback_assignments, [])
        self.assertIn("Application Insights connection: ready", first.stdout)
        for check in (
            "Azure AI Search service: ready",
            "Embedding deployment: ready",
            "Search data access: ready",
            "Embedding access: ready",
        ):
            self.assertIn(check, first.stdout)
        for check in (
            "Judge model deployment: ready",
            "Judge model access: ready",
            "Evaluation list access: ready",
            "Evaluation creation and runs: unverified",
        ):
            self.assertIn(check, first.stdout)
        self.assertIn(
            "RESULT: FOUNDATION, MONITORING, KNOWLEDGE, AND EVALUATION ACCESS "
            "PROVISIONED; WORKSHOP NOT READY",
            first.stdout,
        )
        self.assertEqual(second.returncode, 0, second.stdout)
        self.assertEqual(
            len(assignments),
            12,
            first.stdout + second.stdout,
        )
        granted = {
            (
                item["principalId"],
                item["roleDefinitionId"].split("/")[-1],
                item["scope"].split("/providers/")[-1],
            )
            for item in assignments
        }
        learner = "00000000-0000-0000-0000-000000000003"
        project_identity = "00000000-0000-0000-0000-000000000002"
        search_identity = "00000000-0000-0000-0000-000000000004"
        search_scope = "Microsoft.Search/searchServices/workshop-test-account-search"
        for expected in (
            (learner, "7ca78c08-252a-4471-8644-bb5ff32d4ba0", search_scope),
            (learner, "8ebe5a00-799e-43f5-93ac-243d3dce84a7", search_scope),
            (learner, "1407120a-92aa-4202-b7e9-c0e197c71c8f", search_scope),
            (project_identity, "1407120a-92aa-4202-b7e9-c0e197c71c8f", search_scope),
            (
                search_identity,
                "5e0bd9bd-7b93-4f28-af87-19fc36ad61bd",
                "Microsoft.CognitiveServices/accounts/workshop-test-account",
            ),
            (
                learner,
                "5e0bd9bd-7b93-4f28-af87-19fc36ad61bd",
                "Microsoft.CognitiveServices/accounts/workshop-test-account"
                "/projects/workshop-test-project",
            ),
            (
                project_identity,
                "53ca6127-db72-4b80-b1b0-d745d6d5456d",
                "Microsoft.CognitiveServices/accounts/workshop-test-account",
            ),
            (
                learner,
                "eadc314b-1a2d-4efa-be10-5d325db5065e",
                "Microsoft.CognitiveServices/accounts/workshop-test-account"
                "/projects/workshop-test-project",
            ),
        ):
            self.assertIn(expected, granted)
        # The learner's inherited Foundry User is reused, not duplicated.
        self.assertNotIn(
            (
                learner,
                "53ca6127-db72-4b80-b1b0-d745d6d5456d",
                "Microsoft.CognitiveServices/accounts/workshop-test-account",
            ),
            granted,
        )
        self.assertIn(
            "https://workshop-test-account.services.ai.azure.com/openai/v1/chat/completions https://ai.azure.com",
            rest_log,
        )
        self.assertIn(
            "https://workshop-test-account.services.ai.azure.com/api/projects/workshop-test-project/openai/v1/evals", rest_log
        )
        self.assertIn(
            "https://workshop-test-account.services.ai.azure.com/openai/v1/embeddings "
            "https://ai.azure.com",
            rest_log,
        )
        self.assertIn(
            "https://workshop-test-account-search.search.windows.net/indexes",
            rest_log,
        )
        self.assertIn("https://search.azure.com", rest_log)
        for name in (
            "AZURE_APPLICATION_INSIGHTS_RESOURCE_ID",
            "AZURE_LOG_ANALYTICS_WORKSPACE_RESOURCE_ID",
            "AZURE_AI_SEARCH_SERVICE_ID",
            "AZURE_AI_SEARCH_ENDPOINT",
            "AZURE_AI_EMBEDDING_DEPLOYMENT",
        ):
            self.assertIn(f"{name}: set", second.stdout)
        self.assertNotEqual(search_denied.returncode, 0)
        self.assertIn("Search data access: not ready", search_denied.stdout)
        self.assertFalse(search_denied_deletes, search_denied.stdout)
        self.assertNotEqual(judge_denied.returncode, 0)
        self.assertIn("Judge model access: not ready", judge_denied.stdout)
        self.assertIn("Roll back", judge_denied.stdout)
        self.assertIn("ongoing costs", judge_denied.stdout)
        self.assertNotEqual(evaluation_handoff.returncode, 0)
        self.assertIn(
            "Could not assign Foundry User; ask an administrator to run:",
            evaluation_handoff.stdout,
        )
        self.assertIn('--role "Foundry User"', evaluation_handoff.stdout)
        self.assertIn("Evaluation list access: not verified", evaluation_handoff.stdout)
        self.assertIn("Evaluation creation and runs: unverified", evaluation_handoff.stdout)
        self.assertIn("Roll back", evaluation_handoff.stdout)
        self.assertFalse(evaluation_deletes)
        self.assertNotEqual(bad_search.returncode, 0)
        self.assertIn("Azure AI Search service: not ready", bad_search.stdout)
        self.assertNotIn(
            "CONNECTION-STRING-SENTINEL",
            first.stdout + second.stdout + bad_connection.stdout + missing_role.stdout
            + failed_and_rolled_back.stdout + uncertain_rollback.stdout
            + lesson_dependency.stdout + judge_denied.stdout,
        )
        self.assertNotEqual(bad_connection.returncode, 0)
        self.assertIn("Application Insights connection: not ready", bad_connection.stdout)
        self.assertNotEqual(bad_monitoring_resource.returncode, 0)
        self.assertIn(
            "Application Insights resource: not ready", bad_monitoring_resource.stdout
        )
        self.assertNotEqual(missing_role.returncode, 0)
        self.assertIn("ask an administrator to run", missing_role.stdout)
        self.assertIn("project existed before this run", missing_role.stdout.lower())
        self.assertFalse(later_deletes)
        # An unreadable workspace leaves its access mode unknown, so setup makes
        # no workspace-wide grant and reports trace access as not ready.
        self.assertNotEqual(unreadable_workspace.returncode, 0)
        self.assertIn(
            "The Log Analytics workspace access mode could not be verified.",
            unreadable_workspace.stdout,
        )
        workspace_scope = (
            "/subscriptions/00000000-0000-0000-0000-000000000001/resourceGroups/"
            "rg-workshop-test/providers/Microsoft.OperationalInsights/workspaces/"
            "workshop-test-account-law"
        )
        self.assertTrue(unreadable_assignments, unreadable_workspace.stdout)
        self.assertEqual(
            [
                item for item in unreadable_assignments
                if item["scope"].lower() == workspace_scope.lower()
            ],
            [],
        )

    def test_monitoring_costs_and_roles_are_reviewed_before_approval(self):
        with tempfile.TemporaryDirectory() as temp:
            fake_az = Path(temp) / "az"
            fake_az.write_text(
                "#!/usr/bin/env python3\n"
                "import json, sys\n"
                "a=sys.argv[1:]\n"
                "if a[:2]==['account','show']: print('selected')\n"
                "elif a[:3]==['cognitiveservices','model','list']:\n"
                " print(json.dumps([\n"
                "  {'model':{'name':'gpt-4o','version':'2024-11-20','format':'OpenAI',"
                "'skus':[{'name':'GlobalStandard'}]}},\n"
                "  {'model':{'name':'text-embedding-3-small','version':'1','format':'OpenAI',"
                "'skus':[{'name':'GlobalStandard'}]}}]))\n"
                "elif a[:1]==['rest']:\n"
                " print(json.dumps({'regions':[{'regionName':'swedencentral',"
                "'features':[{'name':'SemanticSearch'}],"
                "'skus':[{'sku':{'name':'basic'}}]}]}))\n"
                "else: sys.exit(1)\n"
            )
            fake_az.chmod(0o755)
            result = subprocess.run(
                [
                    sys.executable,
                    str(SETUP),
                    "--environment", "workshop-test",
                    "--subscription", "00000000-0000-0000-0000-000000000001",
                    "--location", "eastus2",
                    "--resource-group", "rg-workshop-test",
                    "--account", "workshop-test-account",
                    "--project", "workshop-test-project",
                    "--model", "gpt-4o",
                    "--model-version", "2024-11-20",
                    "--sku", "GlobalStandard",
                    "--capacity", "10",
                    *KNOWLEDGE_ARGS,
                ],
                input="no\n",
                capture_output=True,
                text=True,
                check=False,
                env={
                    **os.environ,
                    "PATH": temp + os.pathsep + os.environ["PATH"],
                },
            )

        review = result.stdout.split("Approve these changes?")[0]
        self.assertIn("Application Insights", review)
        self.assertIn("Log Analytics", review)
        self.assertIn("Monitoring Metrics Publisher", review)
        self.assertIn("Log Analytics Reader", review)
        self.assertIn("cost", review.lower())
        for text in (
            "Azure AI Search workshop-test-account-search",
            "Basic",
            "swedencentral",
            "even when idle",
            "https://azure.microsoft.com/pricing/details/search/",
            "text-embedding-3-small version 1",
            "Search Service Contributor",
            "Search Index Data Contributor",
            "Search Index Data Reader",
            "Cognitive Services OpenAI User",
            "Proposed evaluation grants: Foundry User",
            "Proposed deployment grant: Foundry Project Manager",
            "only if the workspace requires workspace permissions",
            "Search logs include query text",
            "Reused resources keep their own log settings",
            "judge-model request",
            "does not create datasets, evaluators, or evaluations",
        ):
            self.assertIn(text, review)
        self.assertIn("No resources were changed", result.stdout)

    @unittest.skipIf(os.name == "nt", "POSIX command stubs require a POSIX host")
    def test_knowledge_availability_failures_stop_before_provisioning(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            setup = copy_setup(root)
            fake_az = root / "az"
            fake_az.write_text(
                "#!/usr/bin/env python3\n"
                "import json, os, sys\n"
                "a=sys.argv[1:]; flag=os.environ.get('FLAG','')\n"
                "if a[:2]==['account','show']: print('selected')\n"
                "elif a[:2]==['cognitiveservices','model']:\n"
                " models=[{'model':{'name':'gpt-4o','version':'2024-11-20',"
                "'format':'OpenAI','skus':[{'name':'GlobalStandard'}]}}]\n"
                " if flag!='NO_EMBEDDING': models.append({'model':{"
                "'name':'text-embedding-3-small','version':'1','format':'OpenAI',"
                "'skus':[{'name':'GlobalStandard'}]}})\n"
                " print(json.dumps(models))\n"
                "elif a[:3]==['cognitiveservices','usage','list']:\n"
                " print(json.dumps([{'name':{'value':"
                "'OpenAI.GlobalStandard.text-embedding-3-small'},"
                "'currentValue':0,'limit':10 if flag=='LOW_QUOTA' else 1000}]))\n"
                "elif a[:1]==['rest']:\n"
                " url=a[a.index('--url')+1]\n"
                " if 'fetchOfferings' in url: print(json.dumps({'regions':[{"
                "'regionName':'swedencentral','features':[{'name':'SemanticSearch'}],"
                "'skus':[{'sku':{'name':'standard' if flag=='NO_BASIC' else 'basic'}}]}]}))\n"
                " elif 'checkNameAvailability' in url: "
                "print(json.dumps({'nameAvailable':flag!='NAME_TAKEN'}))\n"
                " else: sys.exit(1)\n"
                "elif a[:2]==['group','exists']: print('false')\n"
                "else: sys.exit(1)\n"
            )
            fake_az.chmod(0o755)
            marker = root / "unexpected-azd"
            fake_azd = root / "azd"
            fake_azd.write_text('#!/bin/sh\ntouch "$MARKER_PATH"\nexit 1\n')
            fake_azd.chmod(0o755)
            base = [
                sys.executable,
                str(setup),
                "--environment",
                "workshop-test",
                "--subscription",
                "00000000-0000-0000-0000-000000000001",
                "--location",
                "eastus2",
                "--resource-group",
                "rg-workshop-test",
                "--account",
                "workshop-test-account",
                "--project",
                "workshop-test-project",
                "--model",
                "gpt-4o",
                "--model-version",
                "2024-11-20",
                "--sku",
                "GlobalStandard",
                "--capacity",
                "10",
            ]
            cases = (
                ("", ["--search-location", "norwayeast"], "not a supported Search region"),
                ("", ["--embedding-model", "gpt-4o"], "supported embedding model"),
                ("NO_BASIC", [], "Basic tier is not available"),
                ("NO_EMBEDDING", [], "embedding model, version, or SKU is not available"),
                ("LOW_QUOTA", [], "embedding quota"),
                ("NAME_TAKEN", [], "Search service name"),
            )
            for flag, overrides, expected in cases:
                with self.subTest(flag=flag or overrides):
                    args = list(KNOWLEDGE_ARGS)
                    for index in range(0, len(overrides), 2):
                        position = args.index(overrides[index])
                        args[position + 1] = overrides[index + 1]
                    result = subprocess.run(
                        [*base, *args],
                        input="yes\n",
                        capture_output=True,
                        text=True,
                        check=False,
                        env={
                            **os.environ,
                            "PATH": temp + os.pathsep + os.environ["PATH"],
                            "MARKER_PATH": str(marker),
                            "FLAG": flag,
                        },
                    )
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn(expected, result.stdout)
                    self.assertFalse(marker.exists(), result.stdout)

    def test_interactive_selection_can_be_reviewed_and_declined(self):
        with tempfile.TemporaryDirectory() as temp:
            fake_az = Path(temp) / "az"
            fake_az.write_text(
                "#!/usr/bin/env python3\n"
                "import json, sys\n"
                "a=sys.argv[1:]\n"
                "if a[:2]==['group','list']:\n"
                " print(json.dumps([{'name':'shared-workshop','location':'eastus2'}]))\n"
                "elif a[:2]==['account','show']: print('selected')\n"
                "elif a[:3]==['cognitiveservices','account','list']: print('[]')\n"
                "elif a[:3]==['cognitiveservices','model','list']:\n"
                " print(json.dumps([\n"
                "  {'model':{'name':'gpt-4o','version':'2024-11-20','format':'OpenAI',"
                "'skus':[{'name':'GlobalStandard'}]}},\n"
                "  {'model':{'name':'text-embedding-3-small','version':'1','format':'OpenAI',"
                "'skus':[{'name':'GlobalStandard'}]}}]))\n"
                "elif a[:1]==['rest']:\n"
                " print(json.dumps({'regions':[{'regionName':'swedencentral',"
                "'features':[{'name':'SemanticSearch'}],"
                "'skus':[{'sku':{'name':'basic'}}]}]}))\n"
                "else: sys.exit(1)\n"
            )
            fake_az.chmod(0o755)
            result = subprocess.run(
                [sys.executable, str(SETUP)],
                input=(
                    "workshop-test\n00000000-0000-0000-0000-000000000001\n"
                    "eastus2\n1\nworkshop-test-account\nworkshop-test-project\n"
                    "gpt-4o\n2024-11-20\nGlobalStandard\n10\n"
                    "swedencentral\ntext-embedding-3-small\n1\nGlobalStandard\n50\nno\n"
                ),
                capture_output=True,
                text=True,
                check=False,
                env={
                    **os.environ,
                    "PATH": temp + os.pathsep + os.environ["PATH"],
                },
            )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("1. shared-workshop (eastus2)", result.stdout)
        self.assertIn("Reuse existing resource group shared-workshop", result.stdout)
        self.assertIn("Approve these changes", result.stdout)
        self.assertIn("No resources were changed", result.stdout)

    @unittest.skipIf(os.name == "nt", "POSIX command stubs require a POSIX host")
    def test_interactive_flow_lists_and_selects_existing_foundry_project(self):
        with tempfile.TemporaryDirectory() as temp:
            fake_az = Path(temp) / "az"
            fake_az.write_text(
                "#!/usr/bin/env python3\n"
                "import json, sys\n"
                "a=sys.argv[1:]\n"
                "if a[:2]==['group','list']:\n"
                " print(json.dumps([{'name':'shared-workshop','location':'eastus2'}]))\n"
                "elif a[:3]==['cognitiveservices','account','list']:\n"
                " print(json.dumps([{'name':'foundry-account','kind':'AIServices',"
                "'location':'eastus2','resourceGroup':'shared-workshop'}]))\n"
                "elif a[:4]==['cognitiveservices','account','project','list']:\n"
                " print(json.dumps([{'name':'broken-project','provisioningState':'Failed'},"
                "{'name':'foundry-project','provisioningState':'Succeeded'}]))\n"
                "elif a[:4]==['cognitiveservices','account','deployment','list']:\n"
                " print(json.dumps([{'name':'judge-gpt4o','model':'gpt-4o',"
                "'version':'2024-11-20','state':'Succeeded','sku':'GlobalStandard',"
                "'capacity':10}]))\n"
                "elif a[:2]==['account','show']: print('selected')\n"
                "elif a[:3]==['cognitiveservices','model','list']:\n"
                " print(json.dumps([\n"
                "  {'model':{'name':'gpt-4o','version':'2024-11-20','format':'OpenAI',"
                "'skus':[{'name':'GlobalStandard'}]}},\n"
                "  {'model':{'name':'text-embedding-3-small','version':'1','format':'OpenAI',"
                "'skus':[{'name':'GlobalStandard'}]}}]))\n"
                "elif a[:1]==['rest']:\n"
                " print(json.dumps({'regions':[{'regionName':'swedencentral',"
                "'features':[{'name':'SemanticSearch'}],"
                "'skus':[{'sku':{'name':'basic'}}]}]}))\n"
                "else: sys.exit(1)\n"
            )
            fake_az.chmod(0o755)
            result = subprocess.run(
                [sys.executable, str(SETUP)],
                input=(
                    "workshop-test\n00000000-0000-0000-0000-000000000001\n"
                    "eastus2\n1\n1\n1\n"
                    "swedencentral\ntext-embedding-3-small\n1\nGlobalStandard\n50\nno\n"
                ),
                capture_output=True,
                text=True,
                check=False,
                env={
                    **os.environ,
                    "PATH": temp + os.pathsep + os.environ["PATH"],
                },
            )

        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("broken-project", result.stdout)
        self.assertIn("foundry-account/foundry-project", result.stdout)
        self.assertIn(
            "reuse Foundry project foundry-account/foundry-project", result.stdout
        )
        self.assertIn("judge-gpt4o", result.stdout)
        self.assertIn("No resources were changed", result.stdout)

    @unittest.skipIf(os.name == "nt", "POSIX command stubs require a POSIX host")
    def test_interactive_flow_finds_foundry_projects_across_subscription(self):
        with tempfile.TemporaryDirectory() as temp:
            fake_az = Path(temp) / "az"
            fake_az.write_text(
                "#!/usr/bin/env python3\n"
                "import json, sys\n"
                "a=sys.argv[1:]\n"
                "if a[:2]==['group','list']:\n"
                " print(json.dumps([{'name':'companion-rg','location':'eastus2'}]))\n"
                "elif a[:3]==['cognitiveservices','account','list']:\n"
                " print(json.dumps([{'name':'shared-account','kind':'AIServices',"
                "'location':'eastus2','resourceGroup':'foundry-rg'}]))\n"
                "elif a[:4]==['cognitiveservices','account','project','list']:\n"
                " print(json.dumps([{'name':'shared-project','provisioningState':'Succeeded'}]))\n"
                "elif a[:4]==['cognitiveservices','account','deployment','list']:\n"
                " if a[a.index('--resource-group')+1]!='foundry-rg': sys.exit(1)\n"
                " print(json.dumps([{'name':'judge-gpt4o','model':'gpt-4o',"
                "'version':'2024-11-20','state':'Succeeded','sku':'GlobalStandard',"
                "'capacity':10}]))\n"
                "elif a[:2]==['account','show']: print('selected')\n"
                "elif a[:3]==['cognitiveservices','model','list']:\n"
                " print(json.dumps([\n"
                "  {'model':{'name':'gpt-4o','version':'2024-11-20','format':'OpenAI',"
                "'skus':[{'name':'GlobalStandard'}]}},\n"
                "  {'model':{'name':'text-embedding-3-small','version':'1','format':'OpenAI',"
                "'skus':[{'name':'GlobalStandard'}]}}]))\n"
                "elif a[:1]==['rest']:\n"
                " print(json.dumps({'regions':[{'regionName':'swedencentral',"
                "'features':[{'name':'SemanticSearch'}],"
                "'skus':[{'sku':{'name':'basic'}}]}]}))\n"
                "else: sys.exit(1)\n"
            )
            fake_az.chmod(0o755)
            result = subprocess.run(
                [sys.executable, str(SETUP)],
                input=(
                    "workshop-test\n00000000-0000-0000-0000-000000000001\n"
                    "eastus2\n1\n1\nyes\n1\n"
                    "swedencentral\ntext-embedding-3-small\n1\nGlobalStandard\n50\nno\n"
                ),
                capture_output=True,
                text=True,
                check=False,
                env={
                    **os.environ,
                    "PATH": temp + os.pathsep + os.environ["PATH"],
                },
            )

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("shared-account/shared-project", result.stdout)
        self.assertIn("foundry-rg", result.stdout)
        self.assertIn("No resources were changed", result.stdout)

    @unittest.skipIf(os.name == "nt", "POSIX command stubs require a POSIX host")
    def test_interactive_flow_selects_compatible_monitoring_resources(self):
        with tempfile.TemporaryDirectory() as temp:
            fake_az = Path(temp) / "az"
            fake_az.write_text(
                "#!/usr/bin/env python3\n"
                "import json, sys\n"
                "a=sys.argv[1:]\n"
                "workspace='/subscriptions/00000000-0000-0000-0000-000000000001/"
                "resourceGroups/shared-workshop/providers/Microsoft.OperationalInsights/"
                "workspaces/shared-law'\n"
                "app=workspace.replace('Microsoft.OperationalInsights/workspaces/shared-law',"
                "'Microsoft.Insights/components/shared-appi')\n"
                "if a[:2]==['group','list']:\n"
                " print(json.dumps([{'name':'shared-workshop','location':'eastus2'}]))\n"
                "elif a[:3]==['cognitiveservices','account','list']: print('[]')\n"
                "elif a[:2]==['resource','list']:\n"
                " print(json.dumps([\n"
                "  {'name':'shared-law','type':'Microsoft.OperationalInsights/workspaces',"
                "'location':'eastus2'},\n"
                "  {'name':'shared-appi','type':'Microsoft.Insights/components',"
                "'location':'eastus2'}]))\n"
                "elif a[:2]==['resource','show']:\n"
                " rid=a[a.index('--ids')+1]\n"
                " if '/workspaces/' in rid:\n"
                "  print(json.dumps({'id':workspace,'location':'eastus2','properties':"
                "{'provisioningState':'Succeeded','sku':{'name':'PerGB2018'},"
                "'retentionInDays':30,'customerId':'00000000-0000-0000-0000-000000000002'}}))\n"
                " elif '/components/' in rid:\n"
                "  print(json.dumps({'id':app,'location':'eastus2','kind':'web',"
                "'provisioningState':'Succeeded','properties':{'workspaceResourceId':workspace,"
                "'disableLocalAuth':True,'appId':'00000000-0000-0000-0000-000000000003'}}))\n"
                " else: sys.exit(1)\n"
                "elif a[:1]==['rest']: print(json.dumps({'value':[]}))\n"
                "else: sys.exit(1)\n"
            )
            fake_az.chmod(0o755)
            result = subprocess.run(
                [sys.executable, str(SETUP)],
                input=(
                    "workshop-test\n00000000-0000-0000-0000-000000000001\n"
                    "eastus2\n1\nnew-account\nnew-project\ngpt-4o\n2024-11-20\n"
                    "GlobalStandard\n10\nswedencentral\ntext-embedding-3-small\n"
                    "1\nGlobalStandard\n50\n1\n1\nno\n"
                ),
                capture_output=True,
                text=True,
                check=False,
                env={
                    **os.environ,
                    "PATH": temp + os.pathsep + os.environ["PATH"],
                },
            )

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("reuse Log Analytics workspace shared-law", result.stdout)
        self.assertIn("reuse workspace-based Application Insights shared-appi", result.stdout)
        self.assertIn("No resources were changed", result.stdout)

    @unittest.skipIf(os.name == "nt", "POSIX command stubs require a POSIX host")
    def test_incompatible_explicit_search_reuse_stops_before_approval(self):
        with tempfile.TemporaryDirectory() as temp:
            fake_az = Path(temp) / "az"
            fake_az.write_text(
                "#!/usr/bin/env python3\n"
                "import json, sys\n"
                "a=sys.argv[1:]\n"
                "if a[:2]==['resource','list']: print('[]')\n"
                "elif a[:2]==['resource','show']:\n"
                " rid=a[a.index('--ids')+1]\n"
                " print(json.dumps({'id':rid,'location':'swedencentral',"
                "'sku':{'name':'free'},'identity':{'principalId':"
                "'00000000-0000-0000-0000-000000000002'},'properties':"
                "{'provisioningState':'Failed','disableLocalAuth':True,"
                "'semanticSearch':'free'}}))\n"
                "else: sys.exit(1)\n"
            )
            fake_az.chmod(0o755)
            result = subprocess.run(
                [
                    sys.executable,
                    str(SETUP),
                    "--environment", "workshop-test",
                    "--subscription", "00000000-0000-0000-0000-000000000001",
                    "--location", "eastus2",
                    "--resource-group", "shared-workshop",
                    "--account", "foundry-account",
                    "--project", "foundry-project",
                    "--model", "gpt-4o",
                    "--model-version", "2024-11-20",
                    "--sku", "GlobalStandard",
                    "--capacity", "10",
                    "--search-location", "swedencentral",
                    "--embedding-model", "text-embedding-3-small",
                    "--embedding-model-version", "1",
                    "--embedding-sku", "GlobalStandard",
                    "--embedding-capacity", "50",
                    "--search-service-name", "existing-search",
                    "--reuse-search-service",
                ],
                capture_output=True,
                text=True,
                check=False,
                env={
                    **os.environ,
                    "PATH": temp + os.pathsep + os.environ["PATH"],
                },
            )

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("not compatible or reachable", result.stdout)
        self.assertNotIn("Approve these changes", result.stdout)

    @unittest.skipIf(os.name == "nt", "POSIX command stubs require a POSIX host")
    def test_interactive_flow_selects_existing_embedding_deployment(self):
        with tempfile.TemporaryDirectory() as temp:
            fake_az = Path(temp) / "az"
            fake_az.write_text(
                "#!/usr/bin/env python3\n"
                "import json, sys\n"
                "a=sys.argv[1:]\n"
                "if a[:2]==['group','list']:\n"
                " print(json.dumps([{'name':'shared-workshop','location':'eastus2'}]))\n"
                "elif a[:3]==['cognitiveservices','account','list']:\n"
                " print(json.dumps([{'name':'foundry-account','kind':'AIServices',"
                "'location':'eastus2','resourceGroup':'shared-workshop'}]))\n"
                "elif a[:4]==['cognitiveservices','account','project','list']:\n"
                " print(json.dumps([{'name':'foundry-project','provisioningState':'Succeeded'}]))\n"
                "elif a[:4]==['cognitiveservices','account','deployment','list']:\n"
                " print(json.dumps([\n"
                "  {'name':'judge-gpt4o','model':'gpt-4o','version':'2024-11-20',"
                "'state':'Succeeded','sku':'GlobalStandard','capacity':10},\n"
                "  {'name':'shared-embedding','model':'text-embedding-3-small',"
                "'version':'1','format':'OpenAI','state':'Succeeded','sku':'Standard',"
                "'capacity':25}]))\n"
                "elif a[:2]==['resource','list']: print('[]')\n"
                "elif a[:2]==['resource','show']:\n"
                " rid=a[a.index('--ids')+1]\n"
                " print(json.dumps({'id':rid,'sku':{'name':'Standard','capacity':25},"
                "'properties':{'provisioningState':'Succeeded','model':{'format':'OpenAI',"
                "'name':'text-embedding-3-small','version':'1'}}}))\n"
                "else: sys.exit(1)\n"
            )
            fake_az.chmod(0o755)
            result = subprocess.run(
                [
                    sys.executable,
                    str(SETUP),
                    "--environment", "workshop-test",
                    "--subscription", "00000000-0000-0000-0000-000000000001",
                    "--location", "eastus2",
                    "--resource-group", "shared-workshop",
                    "--reuse-resource-group",
                    "--account", "foundry-account",
                    "--project", "foundry-project",
                    "--reuse-foundry-project",
                    "--model", "gpt-4o",
                    "--model-deployment", "judge-gpt4o",
                    "--model-version", "2024-11-20",
                    "--sku", "GlobalStandard",
                    "--capacity", "10",
                    "--search-location", "swedencentral",
                    "--search-service-name", "new-search-service",
                    "--embedding-sku", "GlobalStandard",
                    "--embedding-capacity", "50",
                ],
                input="1\nno\n",
                capture_output=True,
                text=True,
                check=False,
                env={
                    **os.environ,
                    "PATH": temp + os.pathsep + os.environ["PATH"],
                },
            )

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("shared-embedding", result.stdout)
        self.assertIn("reuse embedding deployment shared-embedding", result.stdout)
        self.assertIn("Standard, capacity 25", result.stdout)
        self.assertIn("No resources were changed", result.stdout)

    @unittest.skipIf(os.name == "nt", "POSIX command stubs require a POSIX host")
    def test_incompatible_reused_foundry_account_stops_before_provisioning(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            setup = copy_setup(root)
            fake_az = root / "az"
            fake_az.write_text(
                "#!/usr/bin/env python3\n"
                "import json, os, pathlib, sys\n"
                "a=sys.argv[1:]\n"
                "account='/subscriptions/00000000-0000-0000-0000-000000000001/"
                "resourceGroups/rg-workshop-test/providers/Microsoft.CognitiveServices/"
                "accounts/existing-account'\n"
                "project=account+'/projects/existing-project'\n"
                "state_file=pathlib.Path(__file__).parent/'.azure'/'workshop-test'/"
                "'foundation.json'\n"
                "owner=json.loads(state_file.read_text())['owner_token'] "
                "if state_file.exists() else None\n"
                "tag={'workshop-setup-owner':owner}\n"
                "done=pathlib.Path(os.environ['PROVISION_MARKER']).exists()\n"
                "if a[:2]==['account','show']: print('selected')\n"
                "elif a[:3]==['cognitiveservices','model','list']:\n"
                " print(json.dumps([\n"
                "  {'model':{'name':'gpt-4o','version':'2024-11-20','format':'OpenAI',"
                "'skus':[{'name':'GlobalStandard'}]}},\n"
                "  {'model':{'name':'text-embedding-3-small','version':'1','format':'OpenAI',"
                "'skus':[{'name':'GlobalStandard'}]}}]))\n"
                "elif a[:3]==['cognitiveservices','usage','list']:\n"
                " print(json.dumps([{'name':{'value':"
                "'OpenAI.GlobalStandard.text-embedding-3-small'},"
                "'currentValue':0,'limit':1000}]))\n"
                "elif a[:1]==['rest']:\n"
                " url=a[a.index('--url')+1]\n"
                " if 'fetchOfferings' in url: print(json.dumps(json.loads("
                + repr(REST_JSON)
                + ")))\n"
                " elif 'checkNameAvailability' in url: "
                "print(json.dumps({'nameAvailable':True}))\n"
                " else: sys.exit(1)\n"
                "elif a[:2]==['group','exists']: print('true')\n"
                "elif a[:2]==['resource','list']:\n"
                " items=[{'name':'existing-account',"
                "'type':'Microsoft.CognitiveServices/accounts'}]\n"
                " if done: items+=[\n"
                "  {'name':'existing-account-appi','type':'Microsoft.Insights/components',"
                "'tags':tag},\n"
                "  {'name':'existing-account-law',"
                "'type':'Microsoft.OperationalInsights/workspaces','tags':tag},\n"
                "  {'name':'existing-account-search',"
                "'type':'Microsoft.Search/searchServices','tags':tag}]\n"
                " print(json.dumps(items))\n"
                "elif a[:4]==['cognitiveservices','account','deployment','list']:\n"
                " items=[{'name':'gpt-4o'}]\n"
                " if done: items.append({'name':'text-embedding-3-small','tags':tag})\n"
                " print(json.dumps(items))\n"
                "elif a[:4]==['cognitiveservices','account','project','list']:\n"
                " print(json.dumps([{'name':'existing-project'}]))\n"
                "elif a[:5]==['cognitiveservices','account','project','connection','list']: "
                "print('[]')\n"
                "elif a[:2]==['resource','show']:\n"
                " resource_id=a[a.index('--ids')+1]\n"
                " if resource_id.lower()==account.lower(): print(json.dumps({'kind':'AIServices',"
                "'location':'eastus2','identity':{"
                "'principalId':'00000000-0000-0000-0000-000000000004'},"
                "'properties':{'provisioningState':'Succeeded',"
                "'allowProjectManagement':os.environ.get('GOOD_ACCOUNT')=='1'}}))\n"
                " elif resource_id.lower()==project.lower(): print(json.dumps({'location':'eastus2','properties':"
                "{'provisioningState':'Succeeded'},'identity':"
                "{'principalId':'00000000-0000-0000-0000-000000000005'}}))\n"
                " elif '/deployments/' in resource_id: print(json.dumps({"
                "'properties':{'provisioningState':'Succeeded','model':"
                "{'name':'gpt-4o','version':'2024-08-06' if "
                "os.environ.get('BAD_CHAT_DEPLOYMENT') else '2024-11-20'}},"
                "'sku':{'name':'GlobalStandard','capacity':10}}))\n"
                " else: sys.exit(1)\n"
                "else: sys.exit(1)\n"
            )
            fake_az.chmod(0o755)
            provisioned = root / "provisioned"
            settings_log = root / "settings"
            fake_azd = root / "azd"
            fake_azd.write_text(
                "#!/usr/bin/env python3\n"
                "import os, pathlib, sys\n"
                "if sys.argv[1:3]==['env','set']:\n"
                " with open(os.environ['SETTINGS_LOG'],'a') as f: "
                "f.write(sys.argv[3]+'='+sys.argv[4]+'\\n')\n"
                " sys.exit(0)\n"
                "if sys.argv[1:2]==['provision']:\n"
                " pathlib.Path(os.environ['PROVISION_MARKER']).touch(); sys.exit(0)\n"
                "sys.exit(0)\n"
            )
            fake_azd.chmod(0o755)
            result = subprocess.run(
                [
                    sys.executable,
                    str(setup),
                    "--environment", "workshop-test",
                    "--subscription", "00000000-0000-0000-0000-000000000001",
                    "--location", "eastus2",
                    "--resource-group", "rg-workshop-test",
                    "--reuse-resource-group",
                    "--reuse-foundry-project",
                    "--reuse-chat-deployment",
                    "--account", "existing-account",
                    "--project", "existing-project",
                    "--model", "gpt-4o",
                    "--model-version", "2024-11-20",
                    "--sku", "GlobalStandard",
                    "--capacity", "10",
                    *KNOWLEDGE_ARGS,
                ],
                input="yes\n",
                capture_output=True,
                text=True,
                check=False,
                env={
                    **os.environ,
                    "PATH": temp + os.pathsep + os.environ["PATH"],
                    "PROVISION_MARKER": str(provisioned),
                },
            )
            chat_result = subprocess.run(
                [
                    sys.executable,
                    str(setup),
                    "--environment", "workshop-test",
                    "--subscription", "00000000-0000-0000-0000-000000000001",
                    "--location", "eastus2",
                    "--resource-group", "rg-workshop-test",
                    "--reuse-resource-group",
                    "--reuse-foundry-project",
                    "--reuse-chat-deployment",
                    "--account", "existing-account",
                    "--project", "existing-project",
                    "--model", "gpt-4o",
                    "--model-version", "2024-11-20",
                    "--sku", "GlobalStandard",
                    "--capacity", "10",
                    *KNOWLEDGE_ARGS,
                ],
                input="yes\n",
                capture_output=True,
                text=True,
                check=False,
                env={
                    **os.environ,
                    "PATH": temp + os.pathsep + os.environ["PATH"],
                    "GOOD_ACCOUNT": "1",
                    "BAD_CHAT_DEPLOYMENT": "1",
                    "PROVISION_MARKER": str(provisioned),
                },
            )
            compatible_result = subprocess.run(
                [
                    sys.executable,
                    str(setup),
                    "--environment", "workshop-test",
                    "--subscription", "00000000-0000-0000-0000-000000000001",
                    "--location", "eastus2",
                    "--resource-group", "rg-workshop-test",
                    "--reuse-resource-group",
                    "--reuse-foundry-project",
                    "--reuse-chat-deployment",
                    "--account", "existing-account",
                    "--project", "existing-project",
                    "--model", "gpt-4o",
                    "--model-version", "2024-11-20",
                    "--sku", "GlobalStandard",
                    "--capacity", "10",
                    *KNOWLEDGE_ARGS,
                ],
                input="yes\nno\n",
                capture_output=True,
                text=True,
                check=False,
                env={
                    **os.environ,
                    "PATH": temp + os.pathsep + os.environ["PATH"],
                    "GOOD_ACCOUNT": "1",
                    "SETTINGS_LOG": str(settings_log),
                    "PROVISION_MARKER": str(provisioned),
                },
            )
            settings = settings_log.read_text() if settings_log.exists() else ""

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Foundry account compatibility: not ready", result.stdout)
        self.assertIn("No resources were changed", result.stdout)
        self.assertIn("Chat deployment compatibility: not ready", chat_result.stdout)
        self.assertIn("No resources were changed", chat_result.stdout)
        self.assertIn("Chat deployment compatibility: ready", compatible_result.stdout)
        self.assertNotIn("Resource ownership could not be verified", compatible_result.stdout)
        # Ownership passes for the reused resources; the fake azd returns no outputs.
        self.assertIn("FOUNDRY_PROJECT_ENDPOINT: missing", compatible_result.stdout)
        self.assertIn("WORKSHOP_REUSE_FOUNDRY_PROJECT=true", settings)

    def test_bash_and_powershell_can_start_and_decline_setup(self):
        args = [
            "--environment",
            "workshop-test",
            "--subscription",
            "00000000-0000-0000-0000-000000000001",
            "--location",
            "eastus2",
            "--resource-group",
            "rg-workshop-test",
            "--account",
            "workshop-test-account",
            "--project",
            "workshop-test-project",
            "--model",
            "gpt-4o",
            "--model-version",
            "2024-11-20",
            "--sku",
            "GlobalStandard",
            "--capacity",
            "10",
            *KNOWLEDGE_ARGS,
        ]
        shells = []
        if shutil.which("bash"):
            command = " ".join(
                shlex.quote(s) for s in [sys.executable, str(SETUP), *args]
            )
            shells.append(["bash", "-c", command])
        if shutil.which("pwsh"):
            command = " ".join(
                "'" + s.replace("'", "''") + "'"
                for s in [sys.executable, str(SETUP), *args]
            )
            shells.append(["pwsh", "-NoProfile", "-Command", f"& {command}"])
        if not shells:
            self.skipTest("Neither supported shell is available")
        for command in shells:
            with self.subTest(shell=command[0]):
                result = subprocess.run(
                    command, input="no\n", capture_output=True, text=True, check=False
                )
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("No resources were changed", result.stdout)
                self.assertIn("RESULT: NOT READY", result.stdout)

    def test_declining_review_does_not_provision(self):
        result = subprocess.run(
            [
                sys.executable,
                str(SETUP),
                "--environment",
                "workshop-test",
                "--subscription",
                "00000000-0000-0000-0000-000000000001",
                "--location",
                "eastus2",
                "--resource-group",
                "rg-workshop-test",
                "--account",
                "workshop-test-account",
                "--project",
                "workshop-test-project",
                "--model",
                "gpt-4o",
                "--model-version",
                "2024-11-20",
                "--sku",
                "GlobalStandard",
                "--capacity",
                "10",
                *KNOWLEDGE_ARGS,
            ],
            input="no\n",
            capture_output=True,
            text=True,
            check=False,
        )

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Foundry User", result.stdout)
        self.assertIn("cost", result.stdout.lower())
        self.assertIn("GlobalStandard", result.stdout)
        self.assertIn("2024-11-20", result.stdout)
        self.assertIn("public endpoints", result.stdout.lower())
        self.assertIn("project identity", result.stdout.lower())
        self.assertIn("No resources were changed", result.stdout)

    def test_unsupported_hosted_agent_region_is_rejected(self):
        result = subprocess.run(
            [
                sys.executable,
                str(SETUP),
                "--environment",
                "workshop-test",
                "--subscription",
                "00000000-0000-0000-0000-000000000001",
                "--location",
                "moonbase",
                "--resource-group",
                "rg-workshop-test",
                "--account",
                "workshop-test-account",
                "--project",
                "workshop-test-project",
                "--model",
                "gpt-4o",
                "--model-version",
                "2024-11-20",
                "--sku",
                "GlobalStandard",
                "--capacity",
                "10",
                *KNOWLEDGE_ARGS,
            ],
            input="yes\n",
            capture_output=True,
            text=True,
            check=False,
        )

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("not a supported hosted-agent region", result.stdout)
        self.assertNotIn("Approve these changes", result.stdout)

    def test_embedding_model_is_not_accepted_as_the_chat_model(self):
        result = subprocess.run(
            [
                sys.executable,
                str(SETUP),
                "--environment",
                "workshop-test",
                "--subscription",
                "00000000-0000-0000-0000-000000000001",
                "--location",
                "eastus2",
                "--resource-group",
                "rg-workshop-test",
                "--account",
                "workshop-test-account",
                "--project",
                "workshop-test-project",
                "--model",
                "text-embedding-3-large",
                "--model-version",
                "1",
                "--sku",
                "GlobalStandard",
                "--capacity",
                "10",
                *KNOWLEDGE_ARGS,
            ],
            input="yes\n",
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("supported chat model", result.stdout)
        self.assertNotIn("Approve these changes", result.stdout)

    @unittest.skipIf(os.name == "nt", "POSIX command stubs require a POSIX host")
    def test_authentication_failure_does_not_expose_command_output(self):
        with tempfile.TemporaryDirectory() as temp:
            fake_az = Path(temp) / "az"
            fake_az.write_text("#!/bin/sh\nprintf 'SECRET-SENTINEL' >&2\nexit 1\n")
            fake_az.chmod(0o755)
            result = subprocess.run(
                [
                    sys.executable,
                    str(SETUP),
                    "--environment",
                    "workshop-test",
                    "--subscription",
                    "00000000-0000-0000-0000-000000000001",
                    "--location",
                    "eastus2",
                    "--resource-group",
                    "rg-workshop-test",
                    "--account",
                    "workshop-test-account",
                    "--project",
                    "workshop-test-project",
                    "--model",
                    "gpt-4o",
                    "--model-version",
                    "2024-11-20",
                    "--sku",
                    "GlobalStandard",
                    "--capacity",
                    "10",
                    *KNOWLEDGE_ARGS,
                ],
                input="yes\n",
                capture_output=True,
                text=True,
                check=False,
                env={**os.environ, "PATH": temp + os.pathsep + os.environ["PATH"]},
            )

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("az login", result.stdout)
        self.assertNotIn("SECRET-SENTINEL", result.stdout + result.stderr)

    @unittest.skipIf(os.name == "nt", "POSIX command stubs require a POSIX host")
    def test_unavailable_model_stops_before_provisioning(self):
        with tempfile.TemporaryDirectory() as temp:
            fake_az = Path(temp) / "az"
            fake_az.write_text(
                "#!/bin/sh\n"
                "if [ \"$1 $2\" = 'account show' ]; then echo selected; "
                "else echo '[]'; fi\n"
            )
            fake_az.chmod(0o755)
            fake_azd = Path(temp) / "azd"
            fake_azd.write_text("#!/bin/sh\necho 'UNEXPECTED-PROVISION'\nexit 1\n")
            fake_azd.chmod(0o755)
            result = subprocess.run(
                [
                    sys.executable,
                    str(SETUP),
                    "--environment",
                    "workshop-test",
                    "--subscription",
                    "00000000-0000-0000-0000-000000000001",
                    "--location",
                    "eastus2",
                    "--resource-group",
                    "rg-workshop-test",
                    "--account",
                    "workshop-test-account",
                    "--project",
                    "workshop-test-project",
                    "--model",
                    "gpt-4o",
                    "--model-version",
                    "2024-11-20",
                    "--sku",
                    "GlobalStandard",
                    "--capacity",
                    "10",
                    *KNOWLEDGE_ARGS,
                ],
                input="yes\n",
                capture_output=True,
                text=True,
                check=False,
                env={**os.environ, "PATH": temp + os.pathsep + os.environ["PATH"]},
            )

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("not available", result.stdout)
        self.assertNotIn("UNEXPECTED-PROVISION", result.stdout + result.stderr)

    @unittest.skipIf(os.name == "nt", "POSIX command stubs require a POSIX host")
    def test_available_model_reaches_azd_and_reports_initialization_failure(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            setup = copy_setup(root)
            fake_az = root / "az"
            fake_az.write_text(
                "#!/bin/sh\n"
                'case "$1 $2 $3" in\n'
                "  'account show --subscription') echo selected ;;\n"
                "  'cognitiveservices model list') "
                'echo \'[{"kind":"AIServices","skuName":"S0",'
                '"model":{"name":"gpt-4o","version":"2024-11-20",'
                '"format":"OpenAI","skus":[{"name":"GlobalStandard"}]}},'
                '{"model":{"name":"text-embedding-3-small","version":"1",'
                '"format":"OpenAI","skus":[{"name":"GlobalStandard"}]}}]\' ;;\n'
                "  'cognitiveservices usage list') echo '" + USAGE_JSON + "' ;;\n"
                "  'rest --method post') echo '" + REST_JSON + "' ;;\n"
                "  'group exists --name') echo false ;;\n"
                "  *) exit 1 ;;\n"
                "esac\n"
            )
            fake_az.chmod(0o755)
            fake_azd = root / "azd"
            fake_azd.write_text("#!/bin/sh\necho 'SECRET-SENTINEL' >&2\nexit 1\n")
            fake_azd.chmod(0o755)
            result = subprocess.run(
                [
                    sys.executable,
                    str(setup),
                    "--environment",
                    "workshop-test",
                    "--subscription",
                    "00000000-0000-0000-0000-000000000001",
                    "--location",
                    "eastus2",
                    "--resource-group",
                    "rg-workshop-test",
                    "--account",
                    "workshop-test-account",
                    "--project",
                    "workshop-test-project",
                    "--model",
                    "gpt-4o",
                    "--model-version",
                    "2024-11-20",
                    "--sku",
                    "GlobalStandard",
                    "--capacity",
                    "10",
                    *KNOWLEDGE_ARGS,
                ],
                input="yes\n",
                capture_output=True,
                text=True,
                check=False,
                env={**os.environ, "PATH": temp + os.pathsep + os.environ["PATH"]},
            )

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Unable to initialize the azd environment", result.stdout)
        self.assertNotIn("SECRET-SENTINEL", result.stdout + result.stderr)

    @unittest.skipIf(os.name == "nt", "POSIX command stubs require a POSIX host")
    def test_existing_unowned_group_is_not_adopted(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            setup = copy_setup(root)
            fake_az = root / "az"
            fake_az.write_text(
                "#!/bin/sh\n"
                'case "$1 $2" in\n'
                "  'account show') echo selected ;;\n"
                "  'cognitiveservices model') "
                'echo \'[{"model":{"name":"gpt-4o","version":"2024-11-20",'
                '"format":"OpenAI","skus":[{"name":"GlobalStandard"}]}},'
                '{"model":{"name":"text-embedding-3-small","version":"1",'
                '"format":"OpenAI","skus":[{"name":"GlobalStandard"}]}}]\' ;;\n'
                "  'cognitiveservices usage') echo '" + USAGE_JSON + "' ;;\n"
                "  'rest --method') echo '" + REST_JSON + "' ;;\n"
                "  'group exists') echo true ;;\n"
                "  *) exit 1 ;;\n"
                "esac\n"
            )
            fake_az.chmod(0o755)
            fake_azd = root / "azd"
            fake_azd.write_text('#!/bin/sh\ntouch "$MARKER_PATH"\nexit 0\n')
            fake_azd.chmod(0o755)
            marker = root / "unexpected-azd"
            result = subprocess.run(
                [
                    sys.executable,
                    str(setup),
                    "--environment",
                    "workshop-test",
                    "--subscription",
                    "00000000-0000-0000-0000-000000000001",
                    "--location",
                    "eastus2",
                    "--resource-group",
                    "rg-workshop-test",
                    "--account",
                    "workshop-test-account",
                    "--project",
                    "workshop-test-project",
                    "--model",
                    "gpt-4o",
                    "--model-version",
                    "2024-11-20",
                    "--sku",
                    "GlobalStandard",
                    "--capacity",
                    "10",
                    *KNOWLEDGE_ARGS,
                ],
                input="yes\n",
                capture_output=True,
                text=True,
                check=False,
                env={
                    **os.environ,
                    "PATH": temp + os.pathsep + os.environ["PATH"],
                    "MARKER_PATH": str(marker),
                },
            )
            self.assertFalse(marker.exists())

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("not proven to belong", result.stdout)

    @unittest.skipIf(os.name == "nt", "POSIX command stubs require a POSIX host")
    def test_partial_provision_reports_resources_and_keeps_them(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            setup = copy_setup(root)
            fake_az = root / "az"
            fake_az.write_text(
                "#!/bin/sh\n"
                'case "$1 $2" in\n'
                "  'account show') echo selected ;;\n"
                "  'cognitiveservices model') "
                'echo \'[{"kind":"AIServices","skuName":"S0",'
                '"model":{"name":"gpt-4o","version":"2024-11-20",'
                '"format":"OpenAI","skus":[{"name":"GlobalStandard"}]}},'
                '{"model":{"name":"text-embedding-3-small","version":"1",'
                '"format":"OpenAI","skus":[{"name":"GlobalStandard"}]}}]\' ;;\n'
                "  'cognitiveservices usage') echo '" + USAGE_JSON + "' ;;\n"
                "  'rest --method') echo '" + REST_JSON + "' ;;\n"
                "  'group exists') if [ -f \"$MARKER_PATH\" ]; then echo true; "
                "else echo false; fi ;;\n"
                "  'resource list') "
                'echo \'[{"name":"WORKSHOP-TEST-ACCOUNT",'
                '"type":"Microsoft.CognitiveServices/accounts"}]\' ;;\n'
                "  'cognitiveservices account') "
                'case "$3" in project) echo \'[{"name":"WORKSHOP-TEST-PROJECT"}]\' ;; '
                'deployment) echo \'[{"name":"GPT-4O"}]\' ;; esac ;;\n'
                "  *) exit 1 ;;\n"
                "esac\n"
            )
            fake_az.chmod(0o755)
            fake_azd = root / "azd"
            fake_azd.write_text(
                "#!/bin/sh\n"
                'if [ "$1" = provision ]; then touch "$MARKER_PATH"; '
                "echo QuotaExceeded-SECRET-SENTINEL >&2; exit 1; fi\n"
                "exit 0\n"
            )
            fake_azd.chmod(0o755)
            result = subprocess.run(
                [
                    sys.executable,
                    str(setup),
                    "--environment",
                    "workshop-test",
                    "--subscription",
                    "00000000-0000-0000-0000-000000000001",
                    "--location",
                    "eastus2",
                    "--resource-group",
                    "rg-workshop-test",
                    "--account",
                    "workshop-test-account",
                    "--project",
                    "workshop-test-project",
                    "--model",
                    "gpt-4o",
                    "--model-version",
                    "2024-11-20",
                    "--sku",
                    "GlobalStandard",
                    "--capacity",
                    "10",
                    *KNOWLEDGE_ARGS,
                ],
                input="yes\n",
                capture_output=True,
                text=True,
                check=False,
                env={
                    **os.environ,
                    "PATH": temp + os.pathsep + os.environ["PATH"],
                    "MARKER_PATH": str(root / "provisioned"),
                },
            )

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("rg-workshop-test", result.stdout)
        self.assertIn("Foundry account present: workshop-test-account", result.stdout)
        self.assertIn("Foundry project present: workshop-test-project", result.stdout)
        self.assertIn("Model deployment present: gpt-4o", result.stdout)
        self.assertIn("ongoing", result.stdout.lower())
        self.assertIn("not deleted", result.stdout.lower())
        self.assertIn("quota", result.stdout.lower())
        self.assertNotIn("SECRET-SENTINEL", result.stdout + result.stderr)

    @unittest.skipIf(os.name == "nt", "POSIX command stubs require a POSIX host")
    def test_repeat_run_reconciles_the_same_owned_resources(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            setup = copy_setup(root)
            fake_az = root / "az"
            fake_az.write_text(
                "#!/usr/bin/env python3\n"
                "import json, os, pathlib, sys\n"
                "a=sys.argv[1:]; marker=pathlib.Path(os.environ['MARKER_PATH'])\n"
                "if a[:2] == ['account','show']: print('selected')\n"
                "elif a[:2] == ['cognitiveservices','model']:\n"
                " print(json.dumps([{'model':{'name':'gpt-4o','version':'2024-11-20',"
                "'format':'OpenAI','skus':[{'name':'GlobalStandard'}]}},"
                "{'model':{'name':'text-embedding-3-small','version':'1',"
                "'format':'OpenAI','skus':[{'name':'GlobalStandard'}]}}]))\n"
                "elif a[:3] == ['cognitiveservices','usage','list']:\n"
                " print(json.dumps([{'name':{'value':"
                "'OpenAI.GlobalStandard.text-embedding-3-small'},"
                "'currentValue':0,'limit':1000}]))\n"
                "elif a[:1] == ['rest']:\n"
                " url=a[a.index('--url')+1]\n"
                " if 'fetchOfferings' in url: print(json.dumps({'regions':[{"
                "'regionName':'swedencentral','features':[{'name':'SemanticSearch'}],"
                "'skus':[{'sku':{'name':'basic'}}]}]}))\n"
                " elif 'checkNameAvailability' in url: print(json.dumps({'nameAvailable':True}))\n"
                " else: print(json.dumps({'value':[],'data':[{'embedding':[0.1]}],"
                "'choices':[{'message':{'content':'OK'}}]}))\n"
                "elif a[:2] == ['group','exists']: print(str(marker.exists()).lower())\n"
                "elif a[:2] == ['group','show']:\n"
                " token=json.load(open(os.environ['STATE_FILE']))['owner_token']\n"
                " print('someone-else' if pathlib.Path(os.environ['RACE_PATH']).exists() else token)\n"
                "elif a[:2] == ['resource','list']:\n"
                " token=json.load(open(os.environ['STATE_FILE']))['owner_token']\n"
                " if os.environ.get('FOREIGN_ACCOUNT'): token='someone-else'\n"
                " monitor_token='someone-else' if "
                "os.environ.get('FOREIGN_MONITORING') else token\n"
                " resources=[]\n"
                " if not os.environ.get('MISSING_ACCOUNT'): resources.append("
                "{'name':'WORKSHOP-TEST-ACCOUNT',"
                "'type':'Microsoft.CognitiveServices/accounts',"
                "'tags':{'workshop-setup-owner':token}})\n"
                " resources.extend([{'name':'workshop-test-account-appi',"
                "'type':'Microsoft.Insights/components',"
                "'tags':{'workshop-setup-owner':monitor_token}},"
                "{'name':'workshop-test-account-LaW',"
                "'type':'Microsoft.OperationalInsights/workspaces',"
                "'tags':{'workshop-setup-owner':monitor_token}},"
                "{'name':'workshop-test-account-search',"
                "'type':'Microsoft.Search/searchServices',"
                "'tags':{'workshop-setup-owner':'someone-else' if "
                "os.environ.get('FOREIGN_SEARCH') else token}}])\n"
                " print(json.dumps(resources))\n"
                "elif a[:4] == ['cognitiveservices','account','project','list']:\n"
                " token=json.load(open(os.environ['STATE_FILE']))['owner_token']\n"
                " if os.environ.get('FOREIGN_PROJECT'): token='someone-else'\n"
                " print(json.dumps([{'name':'WORKSHOP-TEST-PROJECT',"
                "'tags':{'workshop-setup-owner':token}}]))\n"
                "elif a[:4] == ['cognitiveservices','account','deployment','list']:\n"
                " token=json.load(open(os.environ['STATE_FILE']))['owner_token']\n"
                " print(json.dumps([{'name':'gpt-4o',"
                "'tags':{'workshop-setup-owner':token}},"
                "{'name':'text-embedding-3-small',"
                "'tags':{'workshop-setup-owner':token}}]))\n"
                "elif a[:3] == ['ad','signed-in-user','show']:\n"
                " print('00000000-0000-0000-0000-000000000003')\n"
                "elif a[:3] == ['role','assignment','list']:\n"
                " app='/subscriptions/00000000-0000-0000-0000-000000000001/"
                "resourceGroups/rg-workshop-test/providers/Microsoft.Insights/"
                "components/workshop-test-account-appi'\n"
                " law='/subscriptions/00000000-0000-0000-0000-000000000001/"
                "resourceGroups/rg-workshop-test/providers/Microsoft.OperationalInsights/"
                "workspaces/workshop-test-account-LaW'\n"
                " base='/subscriptions/00000000-0000-0000-0000-000000000001/"
                "providers/Microsoft.Authorization/roleDefinitions/'\n"
                " scope=a[a.index('--scope')+1]\n"
                " if '/searchServices/' in scope or '/accounts/' in scope:\n"
                "  roles={'/searchServices/':[('3','7ca78c08-252a-4471-8644-bb5ff32d4ba0'),"
                "('3','8ebe5a00-799e-43f5-93ac-243d3dce84a7'),"
                "('3','1407120a-92aa-4202-b7e9-c0e197c71c8f'),"
                "('2','1407120a-92aa-4202-b7e9-c0e197c71c8f')],"
                "'/projects/':[('3','5e0bd9bd-7b93-4f28-af87-19fc36ad61bd'),"
                "('3','eadc314b-1a2d-4efa-be10-5d325db5065e')],"
                "'/accounts/':[('4','5e0bd9bd-7b93-4f28-af87-19fc36ad61bd'),"
                "('3','53ca6127-db72-4b80-b1b0-d745d6d5456d'),('2','53ca6127-db72-4b80-b1b0-d745d6d5456d')]}\n"
                "  key=next(k for k in roles if k in scope)\n"
                "  print(json.dumps([{'principalId':'00000000-0000-0000-0000-00000000000'+p,"
                "'roleDefinitionId':base+r,'scope':scope} for p,r in roles[key]]))\n"
                "  sys.exit(0)\n"
                " print(json.dumps([\n"
                "  {'principalId':'00000000-0000-0000-0000-000000000002',"
                "'roleDefinitionId':base+'3913510d-42f4-4e42-8a64-420c390055eb',"
                "'scope':app},\n"
                "  {'principalId':'00000000-0000-0000-0000-000000000003',"
                "'roleDefinitionId':base+'73c42c96-874c-492b-b04d-ab87d138a893',"
                "'scope':app},\n"
                "  {'principalId':'00000000-0000-0000-0000-000000000003',"
                "'roleDefinitionId':base+'3913510d-42f4-4e42-8a64-420c390055eb',"
                "'scope':app},\n"
                "  {'principalId':'00000000-0000-0000-0000-000000000003',"
                "'roleDefinitionId':base+'73c42c96-874c-492b-b04d-ab87d138a893',"
                "'scope':law}]))\n"
                "elif a[:5] == ['cognitiveservices','account','project','connection','list']:\n"
                " app='/subscriptions/00000000-0000-0000-0000-000000000001/"
                "resourceGroups/rg-workshop-test/providers/Microsoft.Insights/"
                "components/workshop-test-account-appi'\n"
                " print(json.dumps([{'name':'workshop-monitoring','properties':"
                "{'category':'AppInsights','target':app,"
                "'authType':'ProjectManagedIdentity','metadata':"
                "{'WorkshopSetupOwner':json.load(open(os.environ['STATE_FILE']))"
                "['owner_token']}}}]))\n"
                "elif a[:2] == ['resource','show']:\n"
                " resource_id=a[a.index('--ids')+1]\n"
                " token=json.load(open(os.environ['STATE_FILE']))['owner_token']\n"
                " app='/subscriptions/00000000-0000-0000-0000-000000000001/"
                "resourceGroups/rg-workshop-test/providers/Microsoft.Insights/"
                "components/workshop-test-account-appi'\n"
                " law='/subscriptions/00000000-0000-0000-0000-000000000001/"
                "resourceGroups/rg-workshop-test/providers/Microsoft.OperationalInsights/"
                "workspaces/workshop-test-account-LaW'\n"
                " if '/searchServices/' in resource_id:\n"
                "  print(json.dumps({'id':resource_id,'tags':{'workshop-setup-owner':token},"
                "'sku':{'name':'basic'},'identity':{'principalId':"
                "'00000000-0000-0000-0000-000000000004'},"
                "'properties':{'disableLocalAuth':True}}))\n"
                " elif '/deployments/' in resource_id:\n"
                "  print(json.dumps({'tags':{'workshop-setup-owner':token},"
                "'properties':{'provisioningState':'Succeeded','model':"
                "{'format':'OpenAI','name':resource_id.split('/')[-1],"
                "'version':'1' if 'embedding' in resource_id else '2024-11-20'}}}))\n"
                " elif '/connections/' in resource_id:\n"
                "  print(json.dumps({'properties':{'category':'AppInsights',"
                "'target':app,'authType':'ProjectManagedIdentity','metadata':"
                "{'WorkshopSetupOwner':token}}}))\n"
                " elif '/components/' in resource_id:\n"
                "  print(json.dumps({'id':app,'tags':{'workshop-setup-owner':token},"
                "'properties':{'WorkspaceResourceId':law,'DisableLocalAuth':True,"
                "'AppId':'app-id'}}))\n"
                " else: print(json.dumps({'id':law,'tags':{'workshop-setup-owner':token},"
                "'properties':{'sku':{'name':'PerGB2018'},'retentionInDays':30}}))\n"
                "else: sys.exit(1)\n"
            )
            fake_az.chmod(0o755)
            fake_azd = root / "azd"
            fake_azd.write_text(
                "#!/bin/sh\n"
                'printf \'%s\\n\' "$1 $2" >> "$LOG_PATH"\n'
                'if [ "$1 $2" = "env set" ] && [ -n "$FAIL_SET" ]; then '
                "echo SECRET-SENTINEL >&2; exit 1; fi\n"
                "if [ \"$1 $2\" = 'env get-value' ]; then "
                'case "$3" in FOUNDRY_PROJECT_ENDPOINT) '
                "echo 'https://private-value.example/api/projects/project' ;; "
                "FOUNDRY_MODEL) echo 'gpt-4o' ;; "
                "AZURE_AI_PROJECT_IDENTITY_PRINCIPAL_ID) "
                "echo '00000000-0000-0000-0000-000000000002' ;; "
                "AZURE_APPLICATION_INSIGHTS_RESOURCE_ID) "
                "echo '/subscriptions/00000000-0000-0000-0000-000000000001/"
                "resourceGroups/rg-workshop-test/providers/Microsoft.Insights/"
                "components/workshop-test-account-appi' ;; "
                "AZURE_APPLICATION_INSIGHTS_APP_ID) echo 'app-id' ;; "
                "AZURE_LOG_ANALYTICS_WORKSPACE_RESOURCE_ID) "
                "echo '/subscriptions/00000000-0000-0000-0000-000000000001/"
                "resourceGroups/rg-workshop-test/providers/Microsoft.OperationalInsights/"
                "workspaces/workshop-test-account-LaW' ;; "
                "AZURE_MONITORING_CONNECTION_ID) "
                "echo '/subscriptions/00000000-0000-0000-0000-000000000001/"
                "resourceGroups/rg-workshop-test/providers/Microsoft.CognitiveServices/"
                "accounts/workshop-test-account/projects/workshop-test-project/"
                "connections/workshop-monitoring' ;; "
                "AZURE_AI_PROJECT_ID) echo '/subscriptions/00000000-0000-0000-0000-000000000001/"
                "resourceGroups/rg-workshop-test/providers/Microsoft.CognitiveServices/"
                "accounts/workshop-test-account/projects/workshop-test-project' ;; "
                "AZURE_AI_SEARCH_SERVICE_ID) echo '/subscriptions/00000000-0000-0000-0000-000000000001/"
                "resourceGroups/rg-workshop-test/providers/Microsoft.Search/"
                "searchServices/workshop-test-account-search' ;; "
                "AZURE_AI_SEARCH_ENDPOINT) "
                "echo 'https://workshop-test-account-search.search.windows.net' ;; "
                "AZURE_AI_SEARCH_PRINCIPAL_ID) "
                "echo '00000000-0000-0000-0000-000000000004' ;; "
                "AZURE_AI_EMBEDDING_DEPLOYMENT) echo 'text-embedding-3-small' ;; "
                "esac; fi\n"
                'if [ "$1" = provision ]; then touch "$MARKER_PATH"; '
                'if [ -n "$SIMULATE_RACE" ]; then touch "$RACE_PATH"; fi; fi\n'
                "exit 0\n"
            )
            fake_azd.chmod(0o755)
            cmd = [
                sys.executable,
                str(setup),
                "--environment",
                "workshop-test",
                "--subscription",
                "00000000-0000-0000-0000-000000000001",
                "--location",
                "eastus2",
                "--resource-group",
                "rg-workshop-test",
                "--account",
                "workshop-test-account",
                "--project",
                "workshop-test-project",
                "--model",
                "gpt-4o",
                "--model-version",
                "2024-11-20",
                "--sku",
                "GlobalStandard",
                "--capacity",
                "10",
                "--log-analytics-workspace-name",
                "workshop-test-account-LaW",
                *KNOWLEDGE_ARGS,
            ]
            env = {
                **os.environ,
                "PATH": temp + os.pathsep + os.environ["PATH"],
                "MARKER_PATH": str(root / "provisioned"),
                "LOG_PATH": str(root / "calls"),
                "WORKSHOP_SETUP_ACCESS_ATTEMPTS": "1",
                "RACE_PATH": str(root / "foreign-group"),
                "STATE_FILE": str(
                    root / ".azure" / "workshop-test" / "foundation.json"
                ),
            }
            first = subprocess.run(
                cmd, input="yes\n", capture_output=True, text=True, env=env
            )
            second = subprocess.run(
                cmd, input="yes\n", capture_output=True, text=True, env=env
            )
            foreign = subprocess.run(
                cmd,
                input="yes\n",
                capture_output=True,
                text=True,
                env={**env, "FOREIGN_ACCOUNT": "1"},
            )
            retry_failure = subprocess.run(
                cmd,
                input="yes\n",
                capture_output=True,
                text=True,
                env={**env, "FAIL_SET": "1"},
            )
            foreign_project = subprocess.run(
                cmd,
                input="yes\n",
                capture_output=True,
                text=True,
                env={**env, "FOREIGN_PROJECT": "1"},
            )
            missing = subprocess.run(
                cmd,
                input="yes\n",
                capture_output=True,
                text=True,
                env={**env, "MISSING_ACCOUNT": "1"},
            )
            foreign_monitoring = subprocess.run(
                cmd,
                input="yes\n",
                capture_output=True,
                text=True,
                env={
                    **env,
                    "MISSING_ACCOUNT": "1",
                    "FOREIGN_MONITORING": "1",
                },
            )
            foreign_search = subprocess.run(
                cmd,
                input="yes\n",
                capture_output=True,
                text=True,
                env={**env, "MISSING_ACCOUNT": "1", "FOREIGN_SEARCH": "1"},
            )
            raced = subprocess.run(
                cmd,
                input="yes\n",
                capture_output=True,
                text=True,
                env={**env, "SIMULATE_RACE": "1"},
            )
            calls = (root / "calls").read_text()

        self.assertEqual(first.returncode, 0, first.stdout)
        self.assertEqual(second.returncode, 0, second.stdout)
        self.assertNotEqual(foreign.returncode, 0)
        self.assertIn("not proven to belong", foreign.stdout)
        self.assertNotEqual(retry_failure.returncode, 0)
        self.assertIn(
            "Foundry account present: workshop-test-account", retry_failure.stdout
        )
        self.assertIn("ongoing costs", retry_failure.stdout)
        self.assertNotIn("SECRET-SENTINEL", retry_failure.stdout + retry_failure.stderr)
        self.assertNotEqual(foreign_project.returncode, 0)
        self.assertIn("not proven to belong", foreign_project.stdout)
        self.assertNotEqual(missing.returncode, 0)
        self.assertIn("ownership", missing.stdout.lower())
        self.assertIn(
            "account, project, and model deployment status is unverified",
            missing.stdout,
        )
        self.assertNotEqual(foreign_monitoring.returncode, 0)
        self.assertIn("not proven to belong", foreign_monitoring.stdout)
        self.assertNotEqual(foreign_search.returncode, 0)
        self.assertIn("not proven to belong", foreign_search.stdout)
        self.assertNotEqual(raced.returncode, 0)
        self.assertIn("ownership", raced.stdout.lower())
        self.assertEqual(calls.count("env new"), 1)
        self.assertEqual(calls.count("provision "), 4)
        self.assertIn("not ready", second.stdout)
        self.assertIn("FOUNDRY_PROJECT_ENDPOINT: set", second.stdout)
        self.assertIn("FOUNDRY_MODEL: set", second.stdout)
        self.assertIn("Evaluation list access: ready", second.stdout)
        self.assertNotIn("https://private-value.example", first.stdout + second.stdout)


class SetupIdentityResolutionTests(unittest.TestCase):
    def _load_setup(self):
        import importlib.util

        sys.path.insert(0, str(SETUP.parent))
        spec = importlib.util.spec_from_file_location("workshop_setup_test", SETUP)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_setup_respects_azure_principal_id_without_graph_call(self):
        import argparse
        import contextlib
        import io
        from unittest import mock

        setup = self._load_setup()
        learner_id = "00000000-0000-0000-0000-000000000042"
        args = argparse.Namespace(
            subscription="00000000-0000-0000-0000-000000000001",
            resource_group="rg-workshop-test",
            account="workshop-test-account",
            project="workshop-test-project",
        )
        output = io.StringIO()
        with mock.patch.dict(
            os.environ, {"AZURE_PRINCIPAL_ID": learner_id}, clear=False
        ), mock.patch.object(
            setup, "ensure_role_assignment", return_value=True
        ) as ensure_role, mock.patch(
            "setup_foundry.shared.subprocess.run",
            side_effect=AssertionError("CLI should not be called when AZURE_PRINCIPAL_ID is valid"),
        ), contextlib.redirect_stdout(output):
            ready = setup.verify_agent_deployment_access(
                args, {}, Path("unused-state.json"), "run-1"
            )

        self.assertTrue(ready)
        ensure_role.assert_called_once()
        self.assertEqual(ensure_role.call_args.args[1], learner_id)
        self.assertIn("Agent deployment access: ready", output.getvalue())

    def test_setup_uses_arm_token_when_graph_lookup_is_blocked(self):
        import argparse
        import base64
        import contextlib
        import io
        from unittest import mock

        setup = self._load_setup()
        learner_id = "00000000-0000-0000-0000-000000000043"
        header = (
            base64.urlsafe_b64encode(b'{"alg":"RS256","typ":"JWT"}')
            .decode("ascii")
            .rstrip("=")
        )
        payload = (
            base64.urlsafe_b64encode(
                json.dumps({"oid": learner_id}).encode("utf-8")
            )
            .decode("ascii")
            .rstrip("=")
        )
        fake_token = f"{header}.{payload}.SETUP-TOKEN-SENTINEL"

        def run_side_effect(cmd, **kwargs):
            if cmd[1:3] == ["account", "get-access-token"]:
                return subprocess.CompletedProcess(
                    cmd, 0, stdout=json.dumps({"accessToken": fake_token}), stderr=""
                )
            if cmd[1:4] == ["ad", "signed-in-user", "show"]:
                return subprocess.CompletedProcess(
                    cmd,
                    1,
                    stdout="",
                    stderr="AADSTS530084: Token Protection required for Microsoft Graph",
                )
            return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="")

        args = argparse.Namespace(
            subscription="00000000-0000-0000-0000-000000000001",
            resource_group="rg-workshop-test",
            account="workshop-test-account",
            project="workshop-test-project",
        )
        output = io.StringIO()
        env = {k: v for k, v in os.environ.items() if k != "AZURE_PRINCIPAL_ID"}
        with mock.patch.dict(os.environ, env, clear=True), mock.patch(
            "setup_foundry.shared.subprocess.run", side_effect=run_side_effect
        ), mock.patch.object(
            setup, "ensure_role_assignment", return_value=True
        ) as ensure_role, contextlib.redirect_stdout(output), contextlib.redirect_stderr(
            output
        ):
            ready = setup.verify_agent_deployment_access(
                args, {}, Path("unused-state.json"), "run-1"
            )

        self.assertTrue(ready)
        ensure_role.assert_called_once()
        self.assertEqual(ensure_role.call_args.args[1], learner_id)
        self.assertNotIn(fake_token, output.getvalue())
        self.assertNotIn("SETUP-TOKEN-SENTINEL", output.getvalue())

    def test_setup_reports_sanitized_message_for_invalid_azure_principal_id(self):
        import argparse
        import contextlib
        import io
        from unittest import mock

        setup = self._load_setup()
        args = argparse.Namespace(
            subscription="00000000-0000-0000-0000-000000000001",
            resource_group="rg-workshop-test",
            account="workshop-test-account",
            project="workshop-test-project",
        )
        output = io.StringIO()
        with mock.patch.dict(
            os.environ, {"AZURE_PRINCIPAL_ID": "bad-value"}, clear=False
        ), contextlib.redirect_stdout(output):
            ready = setup.verify_agent_deployment_access(
                args, {}, Path("unused-state.json"), "run-1"
            )

        self.assertFalse(ready)
        self.assertIn("AZURE_PRINCIPAL_ID is not a valid GUID", output.getvalue())


if __name__ == "__main__":
    unittest.main()
