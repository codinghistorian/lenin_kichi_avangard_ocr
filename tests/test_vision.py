"""Check that changing visual evidence cannot silently refresh a coverage check."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from tools import vision, corpus


class EvidenceTests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.job = Path(tmp.name)
        self.page = {"id":"lenin_kichi-1952-01-04-2","width":30,"height":40,"image_sha256":"a"*64}
        self.layout = [{"id":"r01","kind":"body","direction":"horizontal-tb","bbox":[0,0,30,40]}]
        self.work = self.job/"check"
        self.folder = self.work/"reviews"/self.page["id"]
        self.folder.mkdir(parents=True)
        self.drafts = {role:self.job/role for role in ("a","b")}
        for role, path in self.drafts.items():
            corpus.write(path/"r01.txt","하엿다.\n")
        self.description = "Checked the single column and the torn upper and lower margins using the mask."
        workspace = patch.object(vision,"workspace",return_value=(self.work,self.folder))
        workspace.start()
        self.addCleanup(workspace.stop)
        session = patch.object(vision,"session",side_effect=self.mock_check)
        self.session = session.start()
        self.addCleanup(session.stop)

    def mock_check(self,work,page,role):
        self.assertEqual(role,"check")
        corpus.write(self.folder/"final/r01.txt","하엿다.\n")
        corpus.write(self.work/"coverage.txt",self.description)

    def check(self):
        return vision.reconcile(self.page,self.layout,self.drafts)

    def test_reuse_requires_unchanged_evidence(self):
        self.check()
        self.assertEqual(self.check(),self.folder)
        self.session.assert_called_once()
        for path in [self.folder/"final/r01.txt",self.folder/"a/r01.txt",self.work/"coverage.txt",
                     self.drafts["b"]/"r01.txt",self.folder/"verified.txt"]:
            original = path.read_text()
            path.write_text("changed\n")
            with self.assertRaises((ValueError,vision.Remap)):
                self.check()
            path.write_text(original)
        self.page["image_sha256"]="b"*64
        with self.assertRaises(vision.Remap):
            self.check()
        self.session.assert_called_once()

    def test_layout_change_requires_new_reading(self):
        marker=self.job/"a.done"
        vision.seal(marker,self.page,self.layout,{"r01":"하엿다."})
        self.layout[0]["bbox"][2]-=1
        with self.assertRaises(vision.Remap):
            vision.recorded(marker,self.page,self.layout,{"r01":"하엿다."})

    def test_missed_photo_text_not_attested(self):
        self.layout.append(dict(self.layout[0],id="r02",kind="photo"))
        for path in self.drafts.values():
            corpus.write(path/"r02.txt","⟦…⟧\n")
        with self.assertRaises(ValueError):
            self.check()
        self.assertFalse((self.folder/"verified.txt").exists())
        self.assertFalse((self.job/"check.done").exists())
