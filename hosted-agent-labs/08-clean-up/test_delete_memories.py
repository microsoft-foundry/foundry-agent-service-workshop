import contextlib
import io
import unittest
from unittest.mock import MagicMock, patch

import delete_memories
from azure.core.exceptions import HttpResponseError

USER = "00000000-0000-0000-0000-000000000001"


class DeleteMemoriesTests(unittest.TestCase):
    def run_script(self, confirmation, error=None, deleted=True):
        client = MagicMock()
        stores = client.return_value.__enter__.return_value.beta.memory_stores
        stores.delete_scope.return_value.deleted = deleted
        stores.delete_scope.side_effect = error
        output = io.StringIO()
        with (
            patch.object(delete_memories, "setting", side_effect=["https://example.test", "store"]),
            patch.object(delete_memories.subprocess, "run", return_value=MagicMock(
                returncode=0, stdout=USER,
            )),
            patch.object(delete_memories, "AzureCliCredential"),
            patch.object(delete_memories, "AIProjectClient", client),
            patch("builtins.input", return_value=confirmation),
            contextlib.redirect_stdout(output),
        ):
            result = delete_memories.main()
        return result, client, output.getvalue()

    def test_cancellation_never_opens_a_memory_client(self):
        code, client, _ = self.run_script("yes")
        self.assertEqual(code, 0)
        client.assert_not_called()

    def test_confirmation_deletes_only_the_signed_in_scope(self):
        code, client, output = self.run_script("DELETE MY MEMORIES")
        self.assertEqual(code, 0)
        stores = client.return_value.__enter__.return_value.beta.memory_stores
        stores.delete_scope.assert_called_once_with(name="store", scope=USER)
        stores.delete.assert_not_called()
        self.assertIn("Your memories were deleted", output)

    def test_service_failure_is_not_reported_as_success(self):
        code, _, output = self.run_script(
            "DELETE MY MEMORIES", HttpResponseError(message="service error")
        )
        self.assertEqual(code, 1)
        self.assertIn("Memory deletion failed", output)
        self.assertNotIn("Your memories were deleted", output)

    def test_empty_scope_is_not_reported_as_deleted(self):
        code, _, output = self.run_script("DELETE MY MEMORIES", deleted=False)
        self.assertEqual(code, 0)
        self.assertIn("No memories were found for your account.", output)
        self.assertNotIn("Your memories were deleted", output)


if __name__ == "__main__":
    unittest.main()
