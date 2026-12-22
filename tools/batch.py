"""Show the next double-reading batch from the live review files, or audit completion."""
import argparse
from collections import Counter, deque
from pathlib import Path
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import corpus
else:
    from tools import corpus


def queue(pages, size):
    """Resume interrupted work first. Alternate titles in chronological order."""
    partial = []
    todo = {paper: deque() for paper in corpus.PAPERS}
    for page in sorted(pages, key=lambda p: (p["date"], p["page"], p["frame"])):
        if page["status"] == "in_progress":
            partial.append(page)
        elif page["status"] == "prepared":
            todo[page["paper"]].append(page)
    while len(partial) < size and any(todo.values()):
        for items in todo.values():
            if items and len(partial) < size:
                partial.append(items.popleft())
    return partial[:size]


def audit(files, pages):
    """Compare source identities, never substitute a frame count for source coverage."""
    expected = {f["source"] for f in files.values()}
    released = {p["source"] for p in pages}
    missing = expected - released
    unverified = [p for p in pages if p["status"] != "reviewed" or p["stale"]]
    return sorted(missing), unverified


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--size", type=int, default=6)
    parser.add_argument("--complete", action="store_true", help="return failure if anything remains")
    args = parser.parse_args()
    if args.size < 1:
        parser.error("expected a positive batch size")
    files, _ = corpus.inventory(corpus.ROOT)
    pages = [corpus.review(corpus.ROOT, corpus.release(corpus.ROOT, path.stem, files))
             for path in sorted(corpus.local(corpus.ROOT, "reports/releases").glob("*.json"))]
    missing, pending = audit(files, pages)
    for paper, label in corpus.PAPERS.items():
        counts = Counter(p["status"] for p in pages if p["paper"] == paper)
        print(label, dict(counts))
    print(len(files), "sources,", len(missing), "unreleased,", len(pending), "frames without current review")
    for source in missing:
        print("No release:", source)
    for page in queue(pages, args.size):
        counts = page["counts"]
        line = " ".join(f"{k}={counts[k]}" for k in ("text", "a", "b", "final"))
        print(page["id"], "RECHECK" if page["stale"] else page["status"], line)
    if not pending and not missing:
        print("All source scans have current coverage checks.")
    return int(args.complete and bool(pending or missing))


if __name__ == "__main__":
    raise SystemExit(main())
