import contextlib
import io
import json
import unittest
from unittest.mock import patch

import verify

PROJECT = (
    "/subscriptions/sub/resourceGroups/rg/providers/"
    "Microsoft.CognitiveServices/accounts/account/projects/project"
)


class VerifyTests(unittest.TestCase):
    def run_verify(self, grant_scope=PROJECT, ttl=2592000):
        settings = {
            "LAB_ID": "test", "FOUNDRY_PROJECT_ENDPOINT": "https://example.test",
            "MEMORY_STORE_NAME": "store", "AZURE_AI_PROJECT_ID": PROJECT,
        }

        def run(*command):
            if command[1:3] == ("env", "get-value"):
                return settings[command[3]]
            if command[1] == "rest":
                return json.dumps({"definition": {"options": {
                    "user_profile_enabled": True, "chat_summary_enabled": True,
                    "default_ttl_seconds": ttl,
                }}})
            if command[1:4] == ("ai", "agent", "show"):
                return json.dumps({
                    "instance_identity": {"principal_id": "agent-id"},
                    "definition": {"environment_variables": {"MEMORY_STORE_NAME": "store"}},
                })
            if command[1:4] == ("role", "assignment", "list"):
                self.assertIn(PROJECT, command)
                return json.dumps([{
                    "principalId": "agent-id", "scope": grant_scope,
                    "roleDefinitionId": "/roles/" + verify.FOUNDRY_USER_ROLE_ID,
                }])
            self.fail(f"Unexpected command: {command[:4]}")

        output = io.StringIO()
        with (
            patch.object(verify, "run", side_effect=run),
            patch.object(verify.Path, "read_text", return_value=(
                f"    shopping-assistant-test:\n      project: {verify.AGENT_FOLDER}\n"
                "      env:\n        MEMORY_STORE_NAME: ${MEMORY_STORE_NAME}\n"
            )),
            contextlib.redirect_stdout(output),
        ):
            result = verify.main()
        return result, output.getvalue()

    def test_requires_project_grant_not_account_grant(self):
        self.assertEqual(self.run_verify()[0], 0)
        code, output = self.run_verify(grant_scope=PROJECT.rsplit("/projects/", 1)[0])
        self.assertEqual(code, 1)
        self.assertIn("FAIL: Agent identity has Foundry User assigned on this project", output)

    def test_rejects_an_existing_store_with_no_expiration(self):
        code, output = self.run_verify(ttl=0)
        self.assertEqual(code, 1)
        self.assertIn("FAIL: Memory store has 30-day default retention", output)


if __name__ == "__main__":
    unittest.main()
