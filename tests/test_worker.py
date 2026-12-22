"""Exercise the page worker on synthetic reviews without starting any processes."""
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import call, patch

from tools import corpus, run_ocr as worker


KEY = "lenin_kichi-1952-01-04-2"
PARENT, HEAD = "a" * 40, "b" * 40
RECORD = {"id": KEY, "parent": PARENT}
REPORTS = {"reports/progress.md", "reports/inventory.json", "reports/comparison.md",
           "reports/uncertainty.md", "viewer/data.js"}


class WorkerTests(unittest.TestCase):
    def patched(self, obj, name, **kwargs):
        mock = patch.object(obj, name, **kwargs)
        self.addCleanup(mock.stop)
        return mock.start()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = self.root = Path(tmp.name)
        work = root / ".work/continuous"
        self.scratch = work / "pages" / KEY
        self.ledger = work / "current.json"
        self.page = {"id": KEY, "width": 20, "height": 20}
        (root / "reviews").mkdir()
        paths = patch.multiple(worker, ROOT=root, WORK=work, JOBS=work / "pages", LEDGER=self.ledger)
        paths.start()
        self.addCleanup(paths.stop)
        # Bound the simulated commands so a broken retry loop fails promptly.
        self.run_cmd = self.patched(subprocess, "run", side_effect=[None] * 3)
        self.patched(subprocess, "check_output", side_effect=AssertionError("Unexpected process"))
        self.patched(corpus, "inventory", return_value=({}, []))
        self.patched(corpus, "release", return_value=self.page)
        self.git = self.patched(worker, "git")
        self.generate = self.patched(worker, "generated")
        self.wait = self.patched(worker, "wait")
        self.patched(worker, "log")
        corpus.write(self.ledger, corpus.encode(RECORD))

    def review(self):
        check = self.scratch / "check"
        folder = check / "reviews" / KEY
        region = dict(id="r01", kind="body", direction="horizontal-tb", bbox=[0, 0, 20, 20])
        corpus.write(folder / "layout.json", corpus.encode([region]))
        for role in ("a", "b", "final"):
            corpus.write(folder / role / "r01.txt", "글\n")
        corpus.review(check, self.page, note="Checked one line and all four margins.")
        (self.scratch / "check.done").touch()
        return folder

    def git_history(self, paths, *, parent=PARENT, subject=worker.message(KEY), staged=()):
        replies = {
            ("rev-parse", "HEAD^"): parent,
            ("log", "-1", "--format=%s"): subject,
            ("diff", "--name-only", PARENT, HEAD): "\n".join(paths),
            ("rev-parse", "--short", "HEAD"): HEAD[:7],
        }
        snapshots = iter(staged)

        def git(*args):
            if args == ("diff", "--staged", "--name-only"):
                return "\n".join(next(snapshots))
            return replies[args]

        self.git.side_effect = git

    def test_one_page_exports(self):
        for key, paper, day in [(KEY, "lenin_kichi", "1952-01-04"),
                                ("seonbong-1932-02-08-2-f2", "seonbong", "1932-02-08")]:
            base = f"ocr/{paper}/{day[:4]}"
            expected = REPORTS | {f"ocr/{paper}/{paper}.txt", f"{base}/{day}.txt",
                                  f"{base}/{key}.txt", f"{base}/{key}.json"}
            self.assertCountEqual(worker.output_paths(key), expected)

    def test_only_this_pages_outputs_and_review_components_are_allowed(self):
        prefix = f"reviews/{KEY}/"
        allowed = worker.output_paths(KEY) + [prefix + name for name in
                  ("layout.json", "verified.txt", "observations.json", "a/r01.txt",
                   "b/r01.txt", "final/line_2.txt", "notes/part-1.txt")]
        worker.validate_paths(KEY, allowed)
        for other in ("reviews/seonbong-1932-01-10-1/a/r01.txt", "ocr/seonbong/seonbong.txt",
                      "ocr/lenin_kichi/1952/lenin_kichi-1952-01-04-3.json", "viewer/index.html",
                      prefix + "a/../a/r01.txt", prefix + "final/r01.txt.bak",
                      prefix + "coverage.txt", prefix + "a/file.py"):
            with self.subTest(other=other), self.assertRaises(ValueError):
                worker.validate_paths(KEY, [*allowed, other])
        with self.assertRaises(ValueError):
            worker.validate_paths("../" + KEY, [])

    def test_branch_and_push_destination(self):
        for replies in (["feature"], ["main", "other"], ["main", worker.REMOTE + "\nother"]):
            with self.subTest(replies=replies), self.assertRaises(ValueError):
                self.git.side_effect = replies
                worker.branch()
        self.git.side_effect = ["main", worker.REMOTE, HEAD, PARENT]
        self.assertEqual(worker.branch(), (HEAD, PARENT))
        self.run_cmd.assert_not_called()

    def test_dirty_worktree_or_pending_commit_prevents_starting_another_page(self):
        branch = self.patched(worker, "branch", return_value=(HEAD, PARENT))
        with self.assertRaisesRegex(ValueError, "unpushed"):
            worker.current()
        branch.return_value = PARENT, PARENT
        self.git.return_value = " M viewer/index.html"
        with self.assertRaisesRegex(ValueError, "Working tree"):
            worker.current()
        self.run_cmd.assert_not_called()

    def test_publish_one_verified_review(self):
        folder = self.review()
        files = [f"reviews/{KEY}/{name}" for name in worker.review_tree(folder)]
        files += worker.output_paths(KEY)
        manifest = {"frames": [dict(id=KEY, status="reviewed", stale=False)]}
        corpus.write(self.root / "reports/inventory.json", corpus.encode(manifest))
        self.patched(worker, "branch", side_effect=[(PARENT, PARENT), (PARENT, PARENT),
                                                    (HEAD, PARENT), (HEAD, HEAD)])
        self.git_history(files, staged=[[], files])
        worker.publish(RECORD)
        self.generate.assert_called_once_with()
        add, commit, push = [c.args[0] for c in self.run_cmd.call_args_list]
        self.assertEqual(add[:3], ["git", "add", "--"])
        self.assertCountEqual(add[3:], files)
        self.assertEqual(commit[:2], ["git", "commit"])
        self.assertIn(worker.message(KEY), commit)
        self.assertCountEqual(commit[commit.index("--") + 1:], files)
        self.assertEqual(push[-4:], ["push", "--porcelain", "origin", "HEAD:refs/heads/main"])
        self.assertFalse(self.ledger.exists())
        self.assertFalse(self.scratch.exists())
        self.assertEqual(corpus.review(self.root, self.page)["status"], "reviewed")

    def test_review_with_extra_file_is_not_copied(self):
        folder = self.review()
        (folder / "scratch.txt").write_text("Unrelated work")
        self.patched(worker, "branch", return_value=(PARENT, PARENT))
        with self.assertRaisesRegex(ValueError, "Unexpected file"):
            worker.publish(RECORD)
        self.assertFalse((self.root / "reviews" / KEY).exists())
        self.generate.assert_not_called()
        self.run_cmd.assert_not_called()
        self.assertTrue(self.ledger.exists())

    def test_incomplete_or_invalidated_review_never_reaches_export(self):
        folder = self.review()
        self.patched(worker, "branch", return_value=(PARENT, PARENT))
        for path in (self.scratch / "check.done", folder / "verified.txt", folder / "final/r01.txt"):
            original = path.read_bytes()
            path.unlink()
            with self.subTest(missing=path.name), self.assertRaises(ValueError):
                worker.publish(RECORD)
            path.write_bytes(original)
        (folder / "layout.json").write_text((folder / "layout.json").read_text().replace("20", "19"))
        with self.assertRaises(ValueError):
            worker.publish(RECORD)
        self.assertFalse((self.root / "reviews" / KEY).exists())
        self.assertTrue(self.ledger.exists())
        self.generate.assert_not_called()
        self.run_cmd.assert_not_called()

    def test_unrelated_staged_files_refused_before_and_after_generation(self):
        self.review()
        self.patched(worker, "branch", return_value=(PARENT, PARENT))
        self.git.return_value = "unrelated.txt"
        with self.assertRaisesRegex(ValueError, "Unrelated staged"):
            worker.publish(RECORD)
        self.generate.assert_not_called()
        self.run_cmd.assert_not_called()
        manifest = {"frames": [dict(id=KEY, status="reviewed", stale=False)]}
        corpus.write(self.root / "reports/inventory.json", corpus.encode(manifest))
        self.git.side_effect = ["", "\n".join(REPORTS | {"unrelated.txt"})]
        with self.assertRaisesRegex(ValueError, "Unexpected file"):
            worker.publish(RECORD)
        self.run_cmd.assert_called_once()
        self.assertEqual(self.run_cmd.call_args.args[0][:2], ["git", "add"])
        self.assertTrue(self.ledger.exists())

    def test_incomplete_exports_block_commit(self):
        self.review()
        self.patched(worker, "branch", return_value=(PARENT, PARENT))
        self.git.return_value = ""
        good = dict(id=KEY, status="reviewed", stale=False)
        for frames in ([dict(good, status="prepared")], [dict(good, stale=True)],
                       [good, dict(good, id="another", status="in_progress")]):
            corpus.write(self.root / "reports/inventory.json", corpus.encode({"frames": frames}))
            with self.subTest(frames=frames), self.assertRaisesRegex(ValueError, "Unfinished"):
                worker.publish(RECORD)
        self.run_cmd.assert_not_called()
        self.assertTrue(self.ledger.exists())

    def test_refuse_unrecognized_local_commit_or_changed_remote(self):
        branch = self.patched(worker, "branch")
        for parent, subject, remote in [("other", worker.message(KEY), PARENT),
                                        (PARENT, "Other change", HEAD),
                                        (PARENT, worker.message(KEY), "other")]:
            branch.return_value = HEAD, remote
            self.git_history(REPORTS, parent=parent, subject=subject)
            with self.subTest(parent=parent, subject=subject, remote=remote), self.assertRaises(ValueError):
                worker.publish(RECORD)
        self.generate.assert_not_called()
        self.run_cmd.assert_not_called()
        self.assertTrue(self.ledger.exists())

    def test_pending_commit_with_matching_subject_but_unrelated_file_is_not_pushed(self):
        self.patched(worker, "branch", return_value=(HEAD, PARENT))
        self.git_history(REPORTS | {"unrelated.txt"})
        self.run_cmd.side_effect = AssertionError("Unexpected push")
        with self.assertRaisesRegex(ValueError, "Unexpected file"):
            worker.publish(RECORD)
        self.assertTrue(self.ledger.exists())

    def test_retry_pending_commit_then_stop_on_confirmation(self):
        self.patched(worker, "branch", side_effect=[(HEAD, PARENT)] * 4 + [(HEAD, HEAD)])
        self.git_history(REPORTS)
        self.run_cmd.side_effect = [subprocess.CalledProcessError(1, "git"),
                                    subprocess.TimeoutExpired("git", 240), None]
        worker.publish(RECORD)
        self.assertEqual(self.wait.call_args_list, [call(60), call(120)])
        self.assertEqual(self.run_cmd.call_count, 3)
        for command in self.run_cmd.call_args_list:
            self.assertEqual(command.args[0][-4:], ["push", "--porcelain", "origin", "HEAD:refs/heads/main"])
        self.generate.assert_not_called()
        self.assertFalse(self.ledger.exists())

    def test_resume_already_confirmed_commit_without_duplicate_push(self):
        self.patched(worker, "branch", return_value=(HEAD, HEAD))
        self.git_history(REPORTS)
        worker.publish(RECORD)
        self.generate.assert_not_called()
        self.run_cmd.assert_not_called()
        self.assertFalse(self.ledger.exists())

    def test_timeout_followed_by_confirmation_does_not_repeat_push(self):
        self.patched(worker, "branch", side_effect=[(HEAD, PARENT), (HEAD, PARENT), (HEAD, HEAD)])
        self.git_history(REPORTS)
        self.run_cmd.side_effect = [subprocess.TimeoutExpired("git", 240)]
        worker.publish(RECORD)
        self.run_cmd.assert_called_once()
        self.assertIn("push", self.run_cmd.call_args.args[0])
        self.wait.assert_called_once_with(60)
        self.assertFalse(self.ledger.exists())
