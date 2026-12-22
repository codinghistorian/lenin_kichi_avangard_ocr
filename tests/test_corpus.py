"""Offline tests use synthetic index entries, invented readings and a blank PNG."""
import hashlib
import json
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch
import zlib

from tools import corpus

SOURCE = "seonbong/1932.01.10-1.jpg"
KEY = "seonbong-1932-01-10-1"
OTHER = "lenin_kichi/1953/1953-03-06-05.tif"
KEY2 = "lenin_kichi-1953-03-06-5"
REGION = {"id": "r01", "kind": "body", "direction": "vertical-rl", "bbox": [0, 0, 10, 20]}
TEXT = "  글  ⟦자?⟧\n⟦…⟧⟦?⟧ 字 </script>"


def blank_png(width, height):
    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data)))
    return (b"\x89PNG\r\n\x1a\n" +
            chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0)) +
            chunk(b"IDAT", zlib.compress((b"\0" + b"\xff" * width) * height)) +
            chunk(b"IEND", b""))


class CorpusTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.folder = self.root / "reviews" / KEY
        self.page = self.root / "ocr/seonbong/1932" / KEY
        self.issue = self.page.parent / "1932-01-10.txt"
        self.paper = self.root / "ocr/seonbong/seonbong.txt"
        index = "".join(f"100644 {'a' * 40} 0\t{s}\0" for s in
                        [OTHER, SOURCE, "seonbong/1932.01.10-4.jpg"])
        git = patch.object(corpus.subprocess, "check_output", return_value=index.encode())
        git.start()
        self.addCleanup(git.stop)

    def prepare(self, key=KEY, source=SOURCE, frame=1, **edits):
        image = f"reviewed/{key}.png"
        data = blank_png(12, 20)
        path = self.root / image
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(data)
        record = dict(source=source, git_blob="a" * 40, frame=frame, image=image,
                      image_sha256=hashlib.sha256(data).hexdigest(), sha256="b" * 64,
                      width=12, height=20)
        record.update(edits)
        corpus.write(self.root / f"reports/releases/{key}.json", json.dumps(record))
        return path

    def layout(self, *regions):
        corpus.write(self.folder / "layout.json", json.dumps(regions))

    def record(self, role, text=TEXT, rid="r01"):
        corpus.write(self.folder / role / f"{rid}.txt", text + "\n")

    def attest(self):
        files, _ = corpus.inventory(self.root)
        page = corpus.release(self.root, KEY, files)
        corpus.review(self.root, page, note="All regions checked against the print.")

    def viewer(self):
        js = (self.root / "viewer/data.js").read_text("utf-8")
        self.assertNotIn("</script>", js)
        return json.loads(js.removeprefix("window.ARCHIVE = ").removesuffix(";\n"))

    def test_inventory_and_no_images_released(self):
        self.assertEqual([], corpus.build(self.root))
        self.assertEqual(self.viewer(), {"pages": [], "totalFiles": 3, "pilotFiles": 2})
        report = json.loads((self.root / "reports/inventory.json").read_text("utf-8"))
        self.assertEqual([i["unrepresented"] for i in report["issues"]], [[2, 3], [1, 2, 3, 4]])
        self.assertFalse((self.root / "ocr").exists())

    def test_frame_order_and_prepared_status(self):
        self.prepare(KEY2 + "-f2", OTHER, 2)
        self.prepare(KEY2, OTHER)
        self.prepare()
        corpus.build(self.root)
        pages = self.viewer()["pages"]
        self.assertEqual([p["id"] for p in pages], [KEY, KEY2, KEY2 + "-f2"])
        self.assertEqual(pages[0]["image"], "../reviewed/" + KEY + ".png")
        self.assertTrue(all(p["status"] == "prepared" and not p["regions"] for p in pages))

    def test_local_review_links_damage_and_changed_observations(self):
        self.prepare()
        self.layout(REGION)
        for role in ("a", "b", "final"):
            self.record(role)
        note = self.folder / "observations.json"
        corpus.write(note, json.dumps({"page_note":"Different folio", "damage":{"r01":"Crease"}}))
        self.attest()
        page = corpus.build(self.root)[0]
        self.assertEqual(page["regions"][0]["damage"], "Crease")
        report = (self.root / "reports/uncertainty.md").read_text("utf-8")
        self.assertIn(f"../viewer/index.html#{KEY}/r01/3", report)
        self.assertIn("line 2", report)
        corpus.write(note, json.dumps({"page_note":"Updated folio"}))
        self.assertTrue(corpus.build(self.root)[0]["stale"])
        corpus.write(note, json.dumps({"damage":{"r03":"Wrong region"}}))
        with self.assertRaisesRegex(ValueError,"Invalid observations"):
            corpus.build(self.root)

    def test_separate_drafts_and_partial_publication(self):
        self.prepare()
        self.layout(REGION, dict(REGION, id="r02", bbox=[10, 0, 2, 20]))
        self.record("b")
        corpus.build(self.root)
        self.assertFalse(self.page.with_suffix(".txt").exists())
        self.record("final")
        with self.assertRaisesRegex(ValueError, "Both readings"):
            corpus.build(self.root)
        self.record("a", "글")
        with self.assertRaisesRegex(ValueError, "Reconciliation note"):
            corpus.build(self.root)
        self.record("notes", "Edge of the printed page is obscured.")
        with self.assertRaisesRegex(ValueError, "Finish every region"):
            self.attest()
        corpus.build(self.root)
        page = self.viewer()["pages"][0]
        self.assertEqual(page["status"], "in_progress")
        self.assertEqual(page["regions"][0]["text"], TEXT)
        self.assertEqual([page["counts"][k] for k in ("disputed", "tentative", "spans", "unreadable")],
                         [1, 1, 1, 1])
        self.assertFalse(self.issue.exists())
        self.assertFalse(self.paper.exists())
        self.assertEqual(self.page.with_suffix(".txt").read_text("utf-8"), TEXT + "\n")
        self.assertIn("100.0%", (self.root / "reports/progress.md").read_text("utf-8"))

    def test_approval_becomes_stale_and_aggregates_withdrawn(self):
        self.prepare()
        self.layout(REGION, dict(REGION, id="photo", kind="nontext", bbox=[10, 0, 2, 20]))
        for role in ("a", "b", "final"):
            self.record(role)
        self.attest()
        for _ in range(2):
            page = corpus.build(self.root)[0]
            self.assertEqual(page["status"], "reviewed")
            self.assertEqual(self.issue.read_text("utf-8"), TEXT + "\n")
            self.assertEqual(self.paper.read_text("utf-8"), TEXT + "\n")
        self.layout(dict(REGION, bbox=[0, 0, 12, 20]))
        self.assertTrue(corpus.build(self.root)[0]["stale"])
        self.assertFalse(self.issue.exists())
        self.assertFalse(self.paper.exists())
        self.assertEqual(self.viewer()["pages"][0]["status"], "in_progress")
        self.attest()
        self.assertEqual(corpus.build(self.root)[0]["status"], "reviewed")
        (self.folder / "final/r01.txt").unlink()
        self.assertTrue(corpus.build(self.root)[0]["stale"])
        self.assertFalse(self.page.with_suffix(".txt").exists())
        self.assertFalse(self.page.with_suffix(".json").exists())

    def test_layout_bounds_identifiers_and_markers(self):
        self.prepare()
        for bad in (dict(REGION, bbox=[-1, 0, 10, 20]), dict(REGION, bbox=[3, 0, 10, 20]),
                    dict(REGION, id="../bad"), dict(REGION, direction="unknown")):
            self.layout(bad)
            with self.assertRaises(ValueError):
                corpus.build(self.root)
        self.layout(REGION, dict(REGION, id="R01"))
        with self.assertRaisesRegex(ValueError, "duplicate"):
            corpus.build(self.root)
        self.layout(REGION)
        self.record("a", "⟦글⟧")
        with self.assertRaisesRegex(ValueError, "marker"):
            corpus.build(self.root)

    def test_reject_bad_releases_and_symlinks(self):
        for edits in ({"image": "../outside.png"}, {"git_blob": "b" * 40},
                      {"width": 13}, {"frame": 2}, {"sha256": "bad"}):
            self.prepare(**edits)
            with self.assertRaises(ValueError):
                corpus.build(self.root)
        path = self.prepare()
        path.write_bytes(path.read_bytes() + b"x")
        with self.assertRaisesRegex(ValueError, "digest changed"):
            corpus.build(self.root)
        path.unlink()
        path.symlink_to("missing.png")
        with self.assertRaisesRegex(ValueError, "Symlink"):
            corpus.build(self.root)

    def test_changed_export_is_preserved(self):
        self.prepare()
        self.layout(REGION)
        for role in ("a", "b", "final"):
            self.record(role)
        corpus.build(self.root)
        out = self.page.with_suffix(".txt")
        out.write_text("Edited by hand", "utf-8")
        with self.assertRaisesRegex(ValueError, "Edited output"):
            corpus.build(self.root)
        self.assertEqual(out.read_text("utf-8"), "Edited by hand")


if __name__ == "__main__":
    unittest.main()
