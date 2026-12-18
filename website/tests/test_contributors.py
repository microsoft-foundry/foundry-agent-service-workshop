"""Verify that roster edits and their local avatars stay in sync."""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch
from urllib.error import URLError

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import manage


class Contributors(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.content = Path(temporary.name)
        self.roster = self.content / "contributors/index.md"
        self.roster.parent.mkdir()
        self.before = (
            '<div class="contributors" markdown="1">\n\n'
            "- [![](../assets/contributors/Example.png) "
            "<span>**Preferred Name** @wrong</span>](https://github.com/Example)\n\n"
            "</div>\n"
        )
        self.roster.write_text(self.before, encoding="utf-8")
        self.avatars = self.content / "assets/contributors"

    def test_repairs_an_existing_entry_and_adds_new_handles_without_duplicates(self):
        jpeg = MagicMock()
        jpeg.__enter__.return_value.headers.get_content_type.return_value = "image/jpeg"
        jpeg.__enter__.return_value.read.return_value = b"example avatar"
        with patch.object(manage, "urlopen", return_value=jpeg) as fetch:
            manage.add_contributors(["@Example", "Another", "another"], self.content)
        self.assertEqual(fetch.call_count, 2)
        roster = self.roster.read_text(encoding="utf-8")
        for handle in ("Example", "Another"):
            self.assertEqual(roster.count(f"](https://github.com/{handle})"), 1)
            self.assertEqual((self.avatars / f"{handle}.jpg").read_bytes(), b"example avatar")
        self.assertIn("Example.jpg) <span>**Preferred Name** @Example</span>]", roster)
        self.assertIn("Another.jpg) @Another]", roster)
        self.assertNotIn("@wrong", roster)

    def test_failed_download_leaves_roster_and_assets_untouched(self):
        png = MagicMock()
        png.__enter__.return_value.headers.get_content_type.return_value = "image/png"
        png.__enter__.return_value.read.return_value = b"example avatar"
        with (
            patch.object(manage, "urlopen", side_effect=[png, URLError("unavailable")]),
            self.assertRaisesRegex(ValueError, "@missing"),
        ):
            manage.add_contributors(["Example", "missing"], self.content)
        self.assertEqual(self.roster.read_text(encoding="utf-8"), self.before)
        self.assertFalse(self.avatars.exists())
