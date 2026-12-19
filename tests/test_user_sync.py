"""User sync isolation and ownership contract, using disposable homes only."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from academic_paper_workflow import cli, syncer
from academic_paper_workflow.syncer import ENTRIES, SHARED, USER_LINKS
from academic_paper_workflow.user_sync import MANIFEST, sync_user


class UserSyncTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)

    def sync(self, target="all", check=False):
        with contextlib.redirect_stdout(io.StringIO()) as output:
            code = sync_user(target, check, home=self.home)
        if code == 2:
            print(output.getvalue().strip())
        return code

    def test_check_writes_nothing_then_install_is_idempotent(self):
        self.assertEqual(self.sync(check=True), 1)
        self.assertEqual(list(self.home.iterdir()), [])
        self.assertEqual(self.sync(), 0)
        for root in (SHARED, *USER_LINKS.values()):
            for skill in ENTRIES:
                entry = self.home / root / f"{skill}/SKILL.md"
                self.assertTrue(entry.is_file())
                self.assertTrue(entry.samefile(self.home / SHARED / skill / "SKILL.md"))
                self.assertEqual(syncer._is_link(entry.parent), root != SHARED)
                self.assertIn("-m academic_paper_workflow", entry.read_text(encoding="utf-8"))
        self.assertFalse((self.home / "Templates").exists())
        self.assertFalse((self.home / ".paper-flow/manifest.json").exists())
        before = {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in self.home.rglob("*") if p.is_file()}
        self.assertEqual(self.sync(), 0)
        self.assertEqual(self.sync(check=True), 0)
        self.assertEqual(before, {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in self.home.rglob("*") if p.is_file()})
        self.assertEqual(set(json.loads((self.home / MANIFEST).read_text())["files"]),
                         {f"{SHARED}/{skill}/SKILL.md" for skill in ENTRIES})

    def test_existing_one_pager_collision_is_preserved(self):
        entry = self.home / SHARED / "paper-one-pager/SKILL.md"
        entry.parent.mkdir(parents=True)
        entry.write_text("my custom entry", encoding="utf-8")
        self.assertEqual(self.sync(), 2)
        self.assertEqual(entry.read_text(encoding="utf-8"), "my custom entry")
        self.assertFalse((entry.parent.parent / "paper-note/SKILL.md").exists())

    def test_unrelated_custom_skills_are_untouched(self):
        custom = self.home / SHARED / "custom-skill/SKILL.md"
        custom.parent.mkdir(parents=True)
        custom.write_text("third-party skill", encoding="utf-8")
        self.assertEqual(self.sync(), 0)
        self.assertEqual(custom.read_text(encoding="utf-8"), "third-party skill")

    def test_owned_entry_local_edits_are_preserved(self):
        self.assertEqual(self.sync("antigravity"), 0)
        for skill in ENTRIES:
            entry = self.home / USER_LINKS["antigravity"] / f"{skill}/SKILL.md"
            entry.write_text("local changes", encoding="utf-8")
        self.assertEqual(self.sync("antigravity"), 2)
        for skill in ENTRIES:
            entry = self.home / USER_LINKS["antigravity"] / f"{skill}/SKILL.md"
            self.assertEqual(entry.read_text(encoding="utf-8"), "local changes")
        self.assertEqual(self.sync("agents"), 2)
        self.assertFalse((self.home / USER_LINKS["claude"]).exists())

    def legacy(self, client="claude", skill="paper-note"):
        name = f"{USER_LINKS[client]}/{skill}/SKILL.md"
        entry = self.home / name
        entry.parent.mkdir(parents=True, exist_ok=True)
        entry.write_bytes(b"previously distributed\r\n")
        manifest = self.home / MANIFEST
        manifest.parent.mkdir(exist_ok=True)
        data = json.loads(manifest.read_text()) if manifest.exists() else {"schema_version": 1, "files": {}}
        data["files"][name] = {"sha256": syncer._digest(entry.read_bytes())}
        manifest.write_text(json.dumps(data))
        return entry

    def test_agents_only_and_legacy_codex_names_use_no_private_roots(self):
        self.assertEqual(self.sync("agents"), 0)
        self.assertEqual(self.sync("codex", check=True), 0)
        for skill in ENTRIES:
            self.assertTrue((self.home / SHARED / skill / "SKILL.md").is_file())
        for private in (".codex", ".claude", ".gemini"):
            self.assertFalse((self.home / private).exists())

    def test_upgrade_backs_up_old_versions_and_aliases_survive_atomic_updates(self):
        legacy = [self.legacy(client, skill) for client in USER_LINKS for skill in ENTRIES]
        manifest = self.home / MANIFEST
        before = manifest.read_bytes()
        self.assertEqual(self.sync(check=True), 1)
        self.assertEqual(manifest.read_bytes(), before)
        self.assertFalse((self.home / SHARED).exists())
        self.assertEqual(self.sync(), 0)
        backups = list(manifest.parent.glob("previous-skill-*/*/SKILL.md"))
        self.assertEqual(len(backups), len(legacy))
        self.assertTrue(all(p.read_bytes() == b"previously distributed\r\n" for p in backups))
        self.assertEqual(len(json.loads(manifest.read_text())["files"]), 2)
        with patch("academic_paper_workflow.user_sync._entry", return_value=b"new engine\n"):
            self.assertEqual(self.sync("agents"), 0)
            for entry in legacy:
                shared = self.home / SHARED / entry.parent.name / entry.name
                self.assertTrue(entry.samefile(shared))
                self.assertEqual(entry.read_bytes(), b"new engine\n")
            self.assertEqual(self.sync(check=True), 0)

    def test_migration_preflights_edits_extra_files_and_unmanaged_entries(self):
        first = self.legacy()
        second = self.legacy("antigravity")
        original = second.read_bytes()
        second.write_text("hand edited")
        self.assertEqual(self.sync(check=True), 2)
        self.assertEqual(self.sync(), 2)
        self.assertEqual(second.read_text(), "hand edited")
        second.write_bytes(original)
        extra = second.with_name("my notes.md")
        extra.write_text("keep")
        self.assertEqual(self.sync(), 2)
        self.assertEqual(extra.read_text(), "keep")
        self.assertFalse(syncer._is_link(first.parent))
        self.assertFalse((self.home / SHARED).exists())
        (self.home / MANIFEST).unlink()
        self.assertEqual(self.sync("claude"), 2)
        self.assertEqual(first.read_bytes(), original)

    def test_wrong_link_is_never_followed(self):
        wrong = self.home / "unrelated"
        wrong.mkdir()
        alias = self.home / USER_LINKS["claude"] / "paper-note"
        alias.parent.mkdir(parents=True)
        syncer._make_link(wrong, alias, alias.parent)
        self.assertEqual(self.sync(), 2)
        self.assertEqual(list(wrong.iterdir()), [])
        self.assertEqual(alias.resolve(), wrong.resolve())
        self.assertFalse((self.home / SHARED).exists())

    def test_failed_link_creation_leaves_legacy_in_place(self):
        old = self.legacy()
        with patch.object(syncer, "_make_link", side_effect=OSError("no links")):
            self.assertEqual(self.sync("claude"), 2)
        self.assertEqual(old.read_bytes(), b"previously distributed\r\n")
        self.assertFalse(syncer._is_link(old.parent))

    def test_failed_publication_restores_original_client_directory(self):
        old = self.legacy()
        rename = Path.rename

        def publish(src, dst):
            if src.parent.name.startswith("link-"):
                raise PermissionError("publication interrupted")
            return rename(src, dst)

        with patch.object(Path, "rename", publish):
            self.assertEqual(self.sync("claude"), 2)
        self.assertEqual(old.read_bytes(), b"previously distributed\r\n")
        self.assertFalse(syncer._is_link(old.parent))
        self.assertEqual(self.sync("claude", check=True), 1)

    def test_interrupted_manifest_cleanup_retries_without_relinking(self):
        self.assertEqual(self.sync("agents"), 0)
        old = self.legacy()
        with patch.object(syncer, "_replace", side_effect=OSError("interrupted")):
            self.assertEqual(self.sync("claude"), 2)
        self.assertTrue(syncer._is_link(old.parent))
        self.assertEqual(self.sync("claude"), 0)
        self.assertEqual(self.sync("claude", check=True), 0)
        self.assertEqual(len(list((self.home / ".paper-flow").glob("previous-skill-*"))), 1)

    def test_cli_defaults_and_explicit_project_compatibility(self):
        with patch.object(cli, "sync_user", return_value=0) as user, patch.object(cli, "sync", return_value=0) as project, patch.object(cli, "resolve_vault", return_value=self.home):
            self.assertEqual(cli.main(["sync"]), 0)
            user.assert_called_once_with("all", False)
            self.assertEqual(cli.main(["--vault", str(self.home), "sync"]), 2)
            self.assertEqual(cli.main(["--vault", str(self.home), "sync", "--scope", "project"]), 0)
            project.assert_called_once_with(self.home, "all", False)
            self.assertEqual(cli.main(["--vault", str(self.home), "sync", "--scope", "user"]), 2)
            self.assertEqual(user.call_count, 1)


if __name__ == "__main__":
    unittest.main()
