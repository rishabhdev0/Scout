import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from indexer import index_path
from explorer import clean_index, index_stats, preview_file, recent_files, workspace_suggestions
from history import clear_history, search_history
from search import normalize_extension, query_intent, query_terms, search_files
from explorer import security_audit
from user_config import configured_folders, load_config, set_folders


class SearchTests(unittest.TestCase):
    def test_query_terms_remove_command_noise(self):
        self.assertEqual(query_terms("find all python files this week"), ["python"])

    def test_extension_normalization(self):
        self.assertEqual(normalize_extension("py"), ".py")
        self.assertEqual(normalize_extension(".ts"), ".ts")
        self.assertIsNone(normalize_extension(None))

    def test_natural_language_intents(self):
        self.assertEqual(query_intent("React components")["extensions"], [".jsx", ".tsx"])
        self.assertEqual(query_intent("recent screenshots")["kind"], "screenshots/images")
        self.assertEqual(query_intent("large files")["sort"], "size")
        self.assertEqual(query_intent("env files")["kind"], "environment files")

    def test_index_and_search(self):
        with tempfile.TemporaryDirectory() as home, tempfile.TemporaryDirectory() as root:
            target = Path(root)
            (target / "app_config.py").write_text("DATABASE_URL and API settings", encoding="utf-8")
            (target / "notes.md").write_text("meeting notes", encoding="utf-8")
            db = Path(home) / "scout.db"
            with patch.dict("os.environ", {"SCOUT_DB_PATH": str(db)}):
                stats = index_path(root)
                self.assertEqual(stats["indexed"], 2)
                result = search_files("database config", limit=5, extension=".py")
                self.assertEqual(result["count"], 1)
                self.assertEqual(result["results"][0]["name"], "app_config.py")
                self.assertEqual(result["results"][0]["matched_terms"], ["database", "config"])
                self.assertIn("filename", result["results"][0]["reason"])

    def test_private_files_are_skipped_by_default(self):
        with tempfile.TemporaryDirectory() as home, tempfile.TemporaryDirectory() as root:
            target = Path(root)
            (target / ".env").write_text("SECRET_TOKEN=hidden", encoding="utf-8")
            (target / ".env.example").write_text("API_URL=http://localhost", encoding="utf-8")
            db = Path(home) / "scout.db"
            with patch.dict("os.environ", {"SCOUT_DB_PATH": str(db)}):
                stats = index_path(root)
                self.assertEqual(stats["indexed"], 1)
                self.assertEqual(stats["skipped_private"], 1)
                result = search_files("env files", limit=5)
                self.assertEqual(result["results"][0]["name"], ".env.example")
                audit = security_audit(root)
                self.assertTrue(audit["safe"])
                self.assertEqual(audit["indexed_private_count"], 0)

    def test_scoutignore_skips_matching_files(self):
        with tempfile.TemporaryDirectory() as home, tempfile.TemporaryDirectory() as root:
            target = Path(root)
            (target / ".scoutignore").write_text("ignored.txt\nignored_dir\n", encoding="utf-8")
            (target / "keep.txt").write_text("visible content", encoding="utf-8")
            (target / "ignored.txt").write_text("hidden content", encoding="utf-8")
            (target / "ignored_dir").mkdir()
            (target / "ignored_dir" / "nested.txt").write_text("nested hidden", encoding="utf-8")
            db = Path(home) / "scout.db"
            with patch.dict("os.environ", {"SCOUT_DB_PATH": str(db)}):
                stats = index_path(root)
                self.assertEqual(stats["indexed"], 2)
                self.assertEqual(stats["skipped_ignored"], 1)
                result = search_files("hidden", limit=5)
                self.assertEqual(result["count"], 0)

    def test_search_history_records_queries(self):
        with tempfile.TemporaryDirectory() as home, tempfile.TemporaryDirectory() as root:
            target = Path(root)
            (target / "history_note.md").write_text("search history target", encoding="utf-8")
            db = Path(home) / "scout.db"
            with patch.dict("os.environ", {"SCOUT_DB_PATH": str(db)}):
                index_path(root)
                search_files("history target", limit=5)
                history = search_history(limit=5)
                self.assertEqual(history["results"][0]["query"], "history target")
                cleared = clear_history()
                self.assertEqual(cleared["removed"], 1)

    def test_explorer_features(self):
        with tempfile.TemporaryDirectory() as home, tempfile.TemporaryDirectory() as root:
            target = Path(root)
            source = target / "feature_notes.md"
            source.write_text("Scout preview can focus around useful lines.\nSecond line.", encoding="utf-8")
            db = Path(home) / "scout.db"
            with patch.dict("os.environ", {"SCOUT_DB_PATH": str(db)}):
                index_path(root)
                stats = index_stats()
                self.assertEqual(stats["summary"]["files"], 1)
                recent = recent_files(limit=5)
                self.assertEqual(recent["results"][0]["name"], "feature_notes.md")
                preview = preview_file(str(source), query="preview", lines=3)
                self.assertEqual(preview["line_start"], 1)
                suggestions = workspace_suggestions()
                self.assertTrue(suggestions["suggestions"])
                source.unlink()
                cleaned = clean_index()
                self.assertEqual(cleaned["removed"], 1)

    def test_user_config_stores_folders(self):
        with tempfile.TemporaryDirectory() as home, tempfile.TemporaryDirectory() as root:
            config = Path(home) / "config.json"
            with patch.dict("os.environ", {"SCOUT_CONFIG_PATH": str(config)}):
                saved = set_folders([root], watch_interval_seconds=7)
                self.assertEqual(saved["watch_interval_seconds"], 7)
                self.assertEqual(load_config()["folders"], [str(Path(root).resolve())])
                self.assertEqual(configured_folders(), [str(Path(root).resolve())])


if __name__ == "__main__":
    unittest.main()
