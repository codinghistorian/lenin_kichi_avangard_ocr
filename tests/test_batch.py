import unittest

from tools.batch import audit, queue


def page(n, paper="seonbong", status="prepared", **kwargs):
    return dict(date="1932" if paper == "seonbong" else "1952", page=n, paper=paper,
                status=status, stale=False, source=paper+str(n), frame=1) | kwargs


class BatchTests(unittest.TestCase):
    def test_resume_then_chronological_alternation(self):
        pages = [page(4), page(3), page(2, "lenin_kichi"), page(1, "lenin_kichi"),
                 page(1, status="reviewed"), page(2, status="in_progress", stale=True)]
        self.assertEqual(queue(pages, 4), [pages[i] for i in (5, 1, 3, 0)])
        self.assertEqual(queue(pages[:3], 8), [pages[i] for i in (1, 2, 0)])

    def test_extra_frames_cannot_cover_missing_source(self):
        files = {p["source"]: p for p in [page(1),page(2)]}
        first = page(1, status="reviewed")
        extra = page(1, frame=2)
        self.assertEqual(audit(files, [first, extra]), (["seonbong2"], [extra]))
        second = page(2, status="reviewed", stale=True)
        self.assertEqual(audit(files, [first, second]), ([], [second]))
        self.assertEqual(audit(files, [first, page(2, status="reviewed")]), ([], []))
