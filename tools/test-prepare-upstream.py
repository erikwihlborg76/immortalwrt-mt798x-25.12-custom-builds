#!/usr/bin/env python3
"""Exercise upstream preparation with local repositories, without network access."""

from contextlib import contextmanager, redirect_stderr, redirect_stdout
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

SPEC = importlib.util.spec_from_file_location("prepare_upstream", Path(__file__).with_name("prepare-upstream.py"))
PREP = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(PREP)


class PreparationTests(unittest.TestCase):
    def setUp(self):
        fixtures = PREP.PROJECT / "logs/upstream-preparation"
        fixtures.mkdir(parents=True, exist_ok=True)
        self.root = Path(tempfile.mkdtemp(prefix="test-", dir=fixtures))
        self.feed = self.new_repo("feed", "feed-release")
        self.feed_commit = self.commit(self.feed, "package.txt", "first\n")
        self.source = self.new_repo("source", "25.12")
        for path in PREP.LOCK.HOST_PACKAGES.values():
            target = self.source / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("PKG_SOURCE_URL=" + self.feed.as_posix() + "\nPKG_SOURCE_VERSION:=" + self.feed_commit + "\n", encoding="utf-8")
        (self.source / "feeds.conf.default").write_text("src-git packages " + self.feed.as_posix() + ";feed-release\n", encoding="utf-8")
        (self.source / ".gitignore").write_text("feeds/\nfeeds.conf\n", encoding="utf-8")
        self.first = self.commit(self.source, "readme.txt", "first\n")
        self.output = self.root / "workspace"
        self.patches = self.root / "patches"
        self.patches.mkdir()
        self.patch("second")

    @staticmethod
    def git(*args, cwd=None):
        result = subprocess.run(["git", "-c", "core.autocrlf=false", *args], cwd=cwd,
                                text=True, capture_output=True, check=True)
        return result.stdout.strip()

    def new_repo(self, name, branch):
        path = self.root / name
        path.mkdir()
        self.git("init", "--quiet", str(path))
        self.git("config", "user.name", "Preparation fixture", cwd=path)
        self.git("config", "user.email", "fixture@example.invalid", cwd=path)
        self.git("checkout", "--quiet", "-b", branch, cwd=path)
        return path

    def commit(self, path, filename, content):
        (path / filename).write_text(content, encoding="utf-8")
        self.git("add", ".", cwd=path)
        self.git("commit", "--quiet", "-m", "Fixture revision", cwd=path)
        return self.git("rev-parse", "HEAD", cwd=path)

    def patch(self, replacement):
        (self.patches / "001-change.patch").write_text("--- a/readme.txt\n+++ b/readme.txt\n@@ -1 +1 @@\n-first\n+" + replacement + "\n", encoding="utf-8")

    def prepare(self, *args, output=None):
        with redirect_stdout(io.StringIO()):
            return PREP.main(["--root", str(output or self.output), "--repository", str(self.source),
                              "--patch-dir", str(self.patches), *map(str, args)])

    def state(self, output=None):
        return json.loads(((output or self.output) / ".prepare-upstream/state.json").read_text())

    def lock(self):
        return self.output / ".prepare-upstream/source-lock.json"

    @contextmanager
    def offline(self):
        original = PREP.LOCK.git

        def guarded(*args, **kwargs):
            if "fetch" in args or "ls-remote" in args:
                raise AssertionError("Unexpected network operation: " + repr(args))
            return original(*args, **kwargs)
        with mock.patch.object(PREP.LOCK, "git", side_effect=guarded):
            yield

    def test_initial_checkout_complete_and_offline_repeat(self):
        self.assertEqual(self.prepare(), 0)
        self.assertTrue((self.output / "chasey-dev/package/system/uci/Makefile").is_file())
        self.assertEqual(self.state()["trees"]["chasey-dev"]["head"], self.first)
        self.assertEqual(self.git("rev-parse", "--is-shallow-repository", cwd=self.output / "chasey-dev"), "true")
        with self.offline():
            self.prepare()
            self.prepare("--ref", "25.12")
        self.assertFalse((self.output / "superkali").exists())

    def test_branch_advances_only_on_refresh(self):
        self.prepare()
        old_lock = self.lock().read_bytes()
        second = self.commit(self.source, "new.txt", "new source\n")
        new_feed = self.commit(self.feed, "new.txt", "new feed\n")
        with self.offline():
            self.prepare()
        self.assertEqual(self.lock().read_bytes(), old_lock)
        self.prepare("--refresh")
        self.assertEqual(self.state()["trees"]["chasey-dev"]["head"], second)
        self.assertEqual(json.loads(self.lock().read_text())["feeds"][0]["commit"], new_feed)

    def test_explicit_sha_and_locked_feed_reproduction(self):
        self.prepare()
        saved = self.root / "release-lock.json"
        shutil.copyfile(self.lock(), saved)
        self.commit(self.source, "future.txt", "future\n")
        self.commit(self.feed, "future.txt", "future feed\n")
        other = self.root / "locked-workspace"
        with mock.patch.object(PREP.LOCK, "resolve_feed", side_effect=AssertionError("Must not re-resolve feeds")):
            self.prepare("--lock", saved, "--effective", "--feeds", output=other)
        self.assertEqual(self.git("rev-parse", "HEAD", cwd=other / "chasey-dev"), self.first)
        self.assertEqual(self.git("rev-parse", "HEAD", cwd=other / "effective-build/feeds/packages"), self.feed_commit)
        self.assertEqual(json.loads((other / ".prepare-upstream/source-lock.json").read_text()), json.loads(saved.read_text()))
        with self.offline():
            self.prepare("--lock", saved, "--effective", "--feeds", output=other)
        self.prepare("--ref", self.first, output=self.root / "explicit-sha")

    def test_effective_patches_reused_and_owned_patch_changes_supported(self):
        self.prepare("--effective")
        source = self.output / "chasey-dev"
        effective = self.output / "effective-build"
        self.assertEqual((source / "readme.txt").read_text(), "first\n")
        self.assertEqual((effective / "readme.txt").read_text(), "second\n")
        head = self.git("rev-parse", "HEAD", cwd=effective)
        with self.offline():
            self.prepare("--effective")
        self.assertEqual(self.git("rev-parse", "HEAD", cwd=effective), head)
        self.patch("third")
        with self.offline():
            self.prepare("--effective")
        self.assertEqual((effective / "readme.txt").read_text(), "third\n")
        self.assertEqual(self.git("status", "--porcelain", cwd=effective), "")

    def test_refresh_rebuilds_effective_tree(self):
        self.prepare("--effective", "--feeds")
        second = self.commit(self.source, "new.txt", "new\n")
        self.prepare("--effective", "--feeds", "--refresh")
        self.assertEqual(self.state()["trees"]["effective-build"]["upstream_commit"], second)
        self.assertEqual((self.output / "effective-build/readme.txt").read_text(), "second\n")

    def test_dirty_tracked_and_untracked_files_are_preserved(self):
        self.prepare()
        target = self.output / "chasey-dev/readme.txt"
        target.write_text("my research\n")
        with self.assertRaisesRegex(ValueError, "Local changes"):
            self.prepare("--refresh")
        self.assertEqual(target.read_text(), "my research\n")
        target.write_text("first\n")
        personal = self.output / "chasey-dev/personal.txt"
        personal.write_text("keep\n")
        with self.assertRaisesRegex(ValueError, "untracked"):
            self.prepare()
        self.assertEqual(personal.read_text(), "keep\n")

    def test_effective_user_edits_and_unexpected_commits_preserved(self):
        self.prepare("--effective")
        effective = self.output / "effective-build"
        target = effective / "readme.txt"
        target.write_text("my patch\n")
        with self.assertRaisesRegex(ValueError, "Local changes"):
            self.prepare("--effective")
        self.assertEqual(target.read_text(), "my patch\n")
        with PREP.patch_author():
            self.git("add", "readme.txt", cwd=effective)
            self.git("commit", "--quiet", "-m", "User research", cwd=effective)
        changed = self.git("rev-parse", "HEAD", cwd=effective)
        with self.assertRaisesRegex(ValueError, "preparation record"):
            self.prepare("--effective")
        self.assertEqual(self.git("rev-parse", "HEAD", cwd=effective), changed)

    def test_wrong_origin_rejected(self):
        self.prepare()
        checkout = self.output / "chasey-dev"
        self.git("remote", "set-url", "origin", str(self.feed), cwd=checkout)
        with self.assertRaisesRegex(ValueError, "origin"):
            self.prepare()
        self.assertEqual(self.git("remote", "get-url", "origin", cwd=checkout), str(self.feed))

    def test_unrelated_directory_is_untouched(self):
        target = self.output / "chasey-dev"
        target.mkdir(parents=True)
        (target / "keep.txt").write_text("keep")
        with self.assertRaisesRegex(ValueError, "Not an independent Git checkout"):
            self.prepare()
        self.assertEqual((target / "keep.txt").read_text(), "keep")

    def test_reference_head_is_discovered_and_reused_offline(self):
        reference = self.new_repo("reference", "different-default")
        head = self.commit(reference, "ref.txt", "reference\n")
        options = ["--reference", "superkali", "--reference-repository", "superkali=" + str(reference)]
        self.prepare(*options)
        record = self.state()["trees"]["superkali"]
        self.assertEqual(record["head"], head)
        self.assertEqual(record["requested_ref"], "refs/heads/different-default")
        with self.offline():
            self.prepare(*options)
        self.assertFalse((self.output / "mediatek").exists())

    def test_unavailable_ref_fails_without_substitution(self):
        with self.assertRaises(subprocess.CalledProcessError):
            self.prepare("--ref", "refs/heads/missing")
        self.assertFalse((self.output / "chasey-dev").exists())

    def test_lock_validation_and_conflicting_refresh(self):
        self.prepare()
        bad = json.loads(self.lock().read_text())
        bad["feeds"][0]["commit"] = "not-a-commit"
        path = self.root / "bad-lock.json"
        path.write_text(json.dumps(bad))
        with self.assertRaisesRegex(ValueError, "full commit"):
            self.prepare("--lock", path)
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as result:
            self.prepare("--lock", self.lock(), "--refresh")
        self.assertEqual(result.exception.code, 2)

    def test_feeds_reuse_and_local_changes_protected(self):
        self.prepare("--feeds")
        with self.offline():
            self.prepare("--feeds")
        checkout = self.output / "chasey-dev"
        self.assertEqual(self.git("status", "--porcelain", cwd=checkout), "")
        config = checkout / "feeds.conf"
        config.write_text("my feed configuration\n")
        with self.assertRaisesRegex(ValueError, "feeds.conf"):
            self.prepare("--feeds")
        self.assertEqual(config.read_text(), "my feed configuration\n")

    def test_full_history_and_deepening(self):
        self.commit(self.source, "two.txt", "two\n")
        self.commit(self.source, "three.txt", "three\n")
        self.prepare()
        checkout = self.output / "chasey-dev"
        self.assertEqual(self.git("rev-list", "--count", "HEAD", cwd=checkout), "1")
        self.prepare("--deepen", "1")
        self.assertEqual(self.git("rev-list", "--count", "HEAD", cwd=checkout), "2")
        self.prepare("--full-history", "--effective")
        self.assertEqual(self.git("rev-parse", "--is-shallow-repository", cwd=checkout), "false")

    def test_failed_patch_is_marked_incomplete(self):
        (self.patches / "002-fail.patch").write_text("--- a/missing\n+++ b/missing\n@@ -1 +1 @@\n-no\n+yes\n")
        with self.assertRaisesRegex(ValueError, "Unable to apply"):
            self.prepare("--effective")
        self.assertEqual(self.state()["trees"]["effective-build"]["status"], "incomplete")
        self.assertEqual((self.output / "effective-build/readme.txt").read_text(), "second\n")
        with self.assertRaisesRegex(ValueError, "preparation record"):
            self.prepare("--effective")

    def test_project_source_root_must_be_ignored(self):
        self.assertIn("/upstream/", (PREP.PROJECT / ".gitignore").read_text().splitlines())
        result = subprocess.run(["git", "check-ignore", "--quiet", "upstream/.prepare-upstream/state.json"], cwd=PREP.PROJECT)
        self.assertEqual(result.returncode, 0)
        with self.assertRaises(ValueError):
            PREP.Preparation(PREP.PROJECT)
        with self.assertRaisesRegex(ValueError, "Git-ignored"):
            PREP.Preparation(PREP.PROJECT / "not-ignored-upstream-fixture")

    def test_cli_from_outside_project(self):
        result = subprocess.run([sys.executable, "-B", str(PREP.PROJECT / "tools/prepare-upstream.py"), "--help"],
                                cwd=self.root, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("--effective", result.stdout)

    def test_explicit_tag_resolves_to_commit(self):
        self.git("tag", "-a", "-m", "Fixture tag", "version-fixture", cwd=self.source)
        self.prepare("--ref", "version-fixture")
        self.assertEqual(self.state()["trees"]["chasey-dev"]["head"], self.first)
        with self.offline():
            self.prepare("--ref", "version-fixture")

    def test_feed_research_edits_are_preserved(self):
        self.prepare("--feeds")
        file = self.output / "chasey-dev/feeds/packages/package.txt"
        file.write_text("local research\n")
        with self.assertRaisesRegex(ValueError, "Local changes"):
            self.prepare("--feeds")
        self.assertEqual(file.read_text(), "local research\n")

    def test_unrelated_metadata_is_not_overwritten(self):
        directory = self.output / ".prepare-upstream"
        directory.mkdir(parents=True)
        (directory / "notes.txt").write_text("keep")
        with self.assertRaisesRegex(ValueError, "Unrecognized metadata"):
            self.prepare()
        self.assertEqual((directory / "notes.txt").read_text(), "keep")

    def test_lock_validation_rejects_duplicate_and_unpinned_inputs(self):
        self.prepare()
        original = json.loads(self.lock().read_text())
        for mutation in ("duplicate", "schema", "upstream"):
            invalid = json.loads(json.dumps(original))
            if mutation == "duplicate":
                invalid["feeds"].append(invalid["feeds"][0])
            elif mutation == "schema":
                invalid["schema_version"] = 999
            else:
                invalid["upstream"]["commit"] = "main"
            path = self.root / (mutation + ".json")
            path.write_text(json.dumps(invalid))
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                PREP.LOCK.load_lock(path)

    def test_cli_failure_has_nonzero_status_and_useful_message(self):
        result = subprocess.run([sys.executable, "-B", str(PREP.PROJECT / "tools/prepare-upstream.py"),
                                 "--root", str(self.output), "--repository", str(self.source),
                                 "--ref", "refs/heads/missing"], cwd=self.root, capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Upstream preparation failed", result.stderr)

    def test_stale_feed_checkouts_are_reported(self):
        self.prepare("--feeds")
        self.commit(self.feed, "next.txt", "next\n")
        self.prepare("--refresh")
        lock = PREP.LOCK.load_lock(self.lock())
        self.assertIn("differ from the current lock", PREP.describe_feeds(self.state()["trees"]["chasey-dev"], lock))

    def test_existing_clean_checkout_is_adopted_and_branch_refreshes(self):
        self.output.mkdir()
        target = self.output / "chasey-dev"
        PREP.LOCK.checkout(str(self.source), self.first, target)
        self.git("config", "core.autocrlf", "true", cwd=target)
        self.git("checkout", "--quiet", "-b", "25.12", cwd=target)
        with self.offline():
            self.prepare()
        self.assertFalse(self.lock().exists())
        self.assertEqual(self.state()["trees"]["chasey-dev"]["requested_ref"], "refs/heads/25.12")
        second = self.commit(self.source, "next.txt", "next\n")
        self.prepare("--refresh")
        self.assertEqual(self.git("rev-parse", "HEAD", cwd=target), second)

    def test_sparse_existing_checkout_is_rejected(self):
        self.prepare()
        checkout = self.output / "chasey-dev"
        self.git("config", "core.sparseCheckout", "1", cwd=checkout)
        with self.assertRaisesRegex(ValueError, "complete checkout"):
            self.prepare()

    @unittest.skipUnless(os.name != "nt" and shutil.which("sh"), "POSIX wrapper smoke test requires a native POSIX shell")
    def test_shell_entry_from_outside_project(self):
        result = subprocess.run(["sh", str(PREP.PROJECT / "tools/prepare-upstream.sh"), "--help"],
                                cwd=self.root, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("--lock", result.stdout)


if __name__ == "__main__":
    unittest.main()
