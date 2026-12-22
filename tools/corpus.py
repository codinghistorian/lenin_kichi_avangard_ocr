"""Build the archival corpus from the Git inventory and local review records.

Uses only the Python standard library. Originals are never opened by this tool.
The reviewed PNGs and their release records come from the separate image review.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import date
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PILOT = {
    "seonbong-1932-01-10-1", "seonbong-1932-02-08-2", "seonbong-1932-04-18-4",
    "lenin_kichi-1952-01-03-1", "lenin_kichi-1952-03-05-3", "lenin_kichi-1953-03-06-5",
}
PAPERS = {"seonbong": "Seonbong", "lenin_kichi": "Lenin Kichi"}
DIRECTIONS = {"vertical-rl", "vertical-lr", "horizontal-tb"}
MARK = re.compile(r"⟦(?:…|[^⟦⟧\n]*\?)⟧")
ID = re.compile(r"(?:seonbong|lenin_kichi)-[0-9]{4}-[0-9]{2}-[0-9]{2}-[1-9][0-9]*(?:-f[0-9]+)?")
HASH = re.compile(r"[a-f0-9]{64}")


def require(ok, message):
    if not ok:
        raise ValueError(str(message))


def encode(data, pretty=False):
    return json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2 if pretty else None,
                      allow_nan=False) + "\n"


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def local(root, relative):
    """No absolute paths, parent traversal or symlinks in review and export paths."""
    path = Path(relative)
    require(not path.is_absolute() and ".." not in path.parts, f"Unsafe path {path}")
    for part in path.parts:
        root = root / part
        require(not root.is_symlink(), f"Symlink rejected at {root}")
    return root


def inventory(root):
    staged = subprocess.check_output(
        ["git", "ls-files", "--stage", "-z", "--", *PAPERS], cwd=root)
    files, issues, ids = {}, defaultdict(list), set()
    for record in staged.decode("utf-8").split("\0"):
        if not record:
            continue
        header, source = record.split("\t", 1)
        mode, blob, stage = header.split()
        match = re.fullmatch(r"seonbong/([0-9]{4}\.[0-9]{2}\.[0-9]{2})-([0-9]+)\.jpg", source)
        if match:
            day, number = match.groups()
            day = day.replace(".", "-")
        else:
            match = re.fullmatch(r"lenin_kichi/([0-9]{4})/(\1-[0-9]{2}-[0-9]{2})-([0-9]+)\.tif", source)
            if not match and source.lower().endswith((".jpg", ".jpeg", ".tif", ".tiff", ".png")):
                raise ValueError(f"Unexpected scan name {source}")
            if not match:
                continue
            _, day, number = match.groups()
        date.fromisoformat(day)
        paper, page = source.split("/")[0], int(number)
        key = f"{paper}-{day}-{page}"
        require(mode == "100644" and stage == "0" and page > 0 and key not in ids,
                f"Ambiguous or invalid index entry {source}")
        ids.add(key)
        files[source] = dict(id=key, source=source, paper=paper, date=day, page=page,
                             git_blob=blob, pilot=key in PILOT)
        issues[paper, day].append(page)
    require(files, "No staged scan paths found")
    coverage = [
        dict(paper=paper, date=day, pages=sorted(pages),
             unrepresented=sorted(set(range(1, max(4, max(pages)) + 1)) - set(pages)))
        for (paper, day), pages in sorted(issues.items(), key=lambda x: x[0][1])
    ]
    return files, coverage


def release(root, key, files):
    require(ID.fullmatch(key), f"Invalid release id {key}")
    record = json.loads(local(root, f"reports/releases/{key}.json").read_text("utf-8"))
    entry = files[record["source"]]
    frame = record["frame"]
    require(type(frame) is int and frame > 0 and
            key == entry["id"] + (f"-f{frame}" if frame > 1 else ""), f"Invalid frame in {key}")
    require(entry["git_blob"] == record["git_blob"], f"Git source changed for {key}")
    require(record["image"] == f"reviewed/{key}.png", f"Unexpected image path for {key}")
    require(all(type(record[f]) is int and record[f] > 0 for f in ("width", "height"))
            and all(HASH.fullmatch(record[f]) for f in ("sha256", "image_sha256")),
            f"Invalid release record for {key}")
    sha = hashlib.sha256()
    with local(root, record["image"]).open("rb") as image:
        header = image.read(24)
        sha.update(header)
        for chunk in iter(lambda: image.read(1024 * 1024), b""):
            sha.update(chunk)
    require(sha.hexdigest() == record["image_sha256"], f"Derivative digest changed for {key}")
    require(header == b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" +
            struct.pack(">II", record["width"], record["height"]), f"PNG dimensions differ for {key}")
    return {**entry, "id": key, **{k: record[k] for k in
            ("frame", "sha256", "image_sha256", "width", "height", "image")}}


def reading(path):
    text = path.read_text("utf-8").removesuffix("\n")
    require(text.strip() and "\x00" not in text and "�" not in text, f"Invalid reading in {path}")
    require(not re.search("[⟦⟧]", MARK.sub("", text)), f"Malformed uncertainty marker in {path}")
    return text


def validate_layout(layout, page):
    require(isinstance(layout, list) and layout, f"Expected a nonempty layout for {page['id']}")
    seen = set()
    for region in layout:
        rid = region["id"]
        require(re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*", rid) and rid.lower() not in seen,
                f"Invalid or duplicate region id {rid}")
        seen.add(rid.lower())
        require(region["direction"] in DIRECTIONS and re.fullmatch(r"[a-z][a-z0-9_-]*", region["kind"]),
                f"Invalid direction or kind at {page['id']}/{rid}")
        x, y, w, h = region["bbox"]
        require(all(type(n) is int for n in (x, y, w, h)) and x >= 0 and y >= 0 and
                w > 0 and h > 0 and x + w <= page["width"] and y + h <= page["height"],
                f"Out-of-bounds box at {page['id']}/{rid}")


def review(root, page, note=None):
    """Only reconciled passages enter the viewer. Drafts live in reviews/."""
    key = page["id"]
    folder = local(root, f"reviews/{key}")
    layout_path = local(folder, "layout.json")
    layout = []
    if layout_path.exists():
        layout = json.loads(layout_path.read_text("utf-8"))
        validate_layout(layout, page)
    regions = {r["id"]: r for r in layout if r["kind"] != "nontext"}
    observations = local(folder, "observations.json")
    annotations = json.loads(observations.read_text("utf-8")) if observations.exists() else {}
    damage = annotations.get("damage", {})
    require(isinstance(damage, dict) and damage.keys() <= regions.keys()
            and all(isinstance(v, str) and v.strip() for v in damage.values())
            and isinstance(annotations.get("page_note", ""), str),
            f"Invalid observations for {key}")
    records = {rid: {} for rid in regions}
    for section in ("a", "b", "final", "notes"):
        for path in local(folder, section).glob("*.txt"):
            require(path.stem in records, f"Orphan reading {path}")
            records[path.stem][section] = reading(local(folder, path.relative_to(folder)))
    counts = Counter(text=len(regions), nontext=len(layout) - len(regions))
    published = []
    for rid, region in regions.items():
        rec = records[rid]
        a, b, final = (rec.get(k) for k in ("a", "b", "final"))
        counts["a"] += int(a is not None)
        counts["b"] += int(b is not None)
        counts["paired"] += int(a is not None and b is not None)
        counts["disputed"] += int(a is not None and b is not None and a != b)
        if final is None:
            continue
        require(a and b, f"Both readings required at {key}/{rid}")
        require(a == b == final or "notes" in rec, f"Reconciliation note required at {key}/{rid}")
        counts["final"] += 1
        marks = []
        for match in MARK.finditer(final):
            label = {"⟦?⟧": "unreadable", "⟦…⟧": "spans"}.get(match[0], "tentative")
            counts[label] += 1
            marks.append({"offset": match.start(), "mark": match[0]})
        published.append({**region, "text": final, "marks": marks, "disputed": a != b,
                          **({"damage": damage[rid]} if rid in damage else {})})
    stamp = local(folder, "verified.txt")
    evidence = [page, layout, records]
    if annotations:
        evidence.append(annotations)
    signature = "sha256 " + digest(encode(evidence))
    complete = bool(layout) and len(published) == len(regions)
    if note is not None:
        require(complete and note.strip(), f"Finish every region and supply a coverage note for {key}")
        write(stamp, signature + "\n" + note.strip() + "\n")
    verified = False
    if stamp.exists():
        signed, _, reason = stamp.read_text("utf-8").partition("\n")
        verified = complete and signed == signature and bool(reason.strip())
    status = "reviewed" if verified else "in_progress" if layout else "prepared"
    return {**page, "status": status, "regions": published, "counts": counts,
            "page_note": annotations.get("page_note", ""),
            "stale": stamp.exists() and not verified}


def progress(files, issues, pages):
    pilot = sum(f["pilot"] for f in files.values())
    lines = ["# OCR progress", "",
             f"{len(files)} tracked scans across {len(issues)} issue dates. "
             f"{pilot} scans are in the pilot.", "",
             f"{len({p['source'] for p in pages})} source files have released images. "
             f"{sum(p['status'] == 'reviewed' for p in pages)} of {len(pages)} released frames "
             "have a current coverage check.", "",
             "## Source coverage", "",
             "| Newspaper | Year | Files | OCR reviewed | Dates | Dates with page gaps |",
             "|---|---|---:|---:|---:|---:|"]
    grouped = defaultdict(list)
    for issue in issues:
        grouped[issue["paper"], issue["date"][:4]].append(issue)
    for (paper, year), group in grouped.items():
        reviewed = sum(p["status"] == "reviewed" and p["paper"] == paper
                       and p["date"].startswith(year) for p in pages)
        lines.append(f"| {PAPERS[paper]} | {year} | {sum(len(i['pages']) for i in group)} | {reviewed} | "
                     f"{len(group)} | {sum(bool(i['unrepresented']) for i in group)} |")
    lines += ["", "Gaps describe numbers absent from filenames between page 1 and the greater of "
              "4 or the highest supplied page. Actual issue lengths are unverified.", "",
              "## Transcription", "",
              "| Page | Status | Text regions | A | B | Final | Disputed / paired | Tentative | "
              "Unreadable characters | Unreadable spans |",
              "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    total = Counter()
    for page in pages:
        total.update(page["counts"])
    for page in pages + [dict(id="Total", status="—", counts=total, stale=False)]:
        c = page["counts"]
        state = "Recheck required" if page["stale"] else page["status"]
        lines.append(f"| {page['id']} | {state} | {c['text']} | {c['a']} | {c['b']} | {c['final']} | "
                     f"{c['disputed']} / {c['paired']} | {c['tentative']} | {c['unreadable']} | {c['spans']} |")
    if total["paired"]:
        lines += ["", f"Readings differ on {total['disputed'] / total['paired']:.1%} of paired regions. "
                  "This measures disagreement, not transcription accuracy."]
    lines += ["", "Page files include only reconciled passages. Issue and newspaper text includes "
              "only pages with a current coverage check. A changed check requires a new visual review.", ""]
    return "\n".join(lines)


def uncertainty(pages):
    """A direct link to each tentative or missing reading in printed order."""
    lines = ["# Readings to check", "",
             "Open the local viewer links to compare each marked passage with the scan. "
             "Line numbers count from the start of the cited region. The viewer highlights "
             "the whole passage and scrolls toward the selected line.", ""]
    for page in pages:
        if not page["regions"] and not page["page_note"]:
            continue
        lines += [f"## {PAPERS[page['paper']]} · {page['date']} · file page {page['page']}", ""]
        if page["page_note"]:
            lines.extend([page["page_note"], ""])
        for region in page["regions"]:
            if region.get("damage"):
                lines.extend([f"**{region['id']}** {region['damage']}", ""])
            for i, mark in enumerate(region["marks"], 1):
                text, offset = region["text"], mark["offset"]
                number = text.count("\n", 0, offset) + 1
                url = f"../viewer/index.html#{page['id']}/{region['id']}/{i}"
                line = text.split("\n")[number-1].replace("`", "ˋ")
                lines.append(f"- [{region['id']} · line {number} · {mark['mark']}]({url}) `{line}`")
        lines.append("")
    return "\n".join(lines)


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
        temp = Path(out.name)
        out.write(text.encode("utf-8"))
    temp.replace(path)


def export(root, files, issues, pages):
    outputs, combined, viewer = {}, defaultdict(list), []
    for page in pages:
        paper, day = page["paper"], page["date"]
        year = f"ocr/{paper}/{day[:4]}"
        name = f"{year}/{page['id']}"
        viewer.append({**page, "image": "../" + page["image"]})
        if not page["regions"] and page["status"] != "reviewed":
            continue
        text = "\n\n".join(r["text"] for r in page["regions"]) + "\n"
        outputs[name + ".json"] = encode(page, pretty=True)
        outputs[name + ".txt"] = text
        if page["status"] == "reviewed":
            combined[f"{year}/{day}.txt"].append(text)
            combined[f"ocr/{paper}/{paper}.txt"].append(text)
    for name, texts in combined.items():
        outputs[name] = "\f\n".join(texts)

    # Only prune previously generated transcripts whose bytes still match the ledger.
    manifest = local(root, "reports/inventory.json")
    old = json.loads(manifest.read_text("utf-8")).get("generated", {}) if manifest.exists() else {}
    generated = {k: digest(v) for k, v in outputs.items()}
    remove = []
    for name in old.keys() | outputs.keys():
        require(re.fullmatch(r"ocr/(?:seonbong|lenin_kichi)/(?:[0-9]{4}/)?[a-z0-9_-]+\.(?:txt|json)", name),
                f"Invalid generated path {name}")
        path = local(root, name)
        if path.exists():
            sha = hashlib.sha256(path.read_bytes()).hexdigest()
            require(sha in (old.get(name), generated.get(name)), f"Edited output at {name}, preserve edits before rebuilding")
            if name not in outputs:
                remove.append(path)
    data = encode(dict(pages=viewer, totalFiles=len(files), pilotFiles=sum(f["pilot"] for f in files.values())))
    data = data.replace("<", "\\u003c").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    outputs["viewer/data.js"] = "window.ARCHIVE = " + data.rstrip() + ";\n"
    outputs["reports/progress.md"] = progress(files, issues, pages)
    outputs["reports/uncertainty.md"] = uncertainty(pages)
    frames = [{k: p[k] for k in ("id", "source", "frame", "sha256", "image_sha256", "status", "stale", "counts")}
              for p in pages]
    outputs["reports/inventory.json"] = encode(dict(files=list(files.values()), issues=issues,
                                                   frames=frames, generated=generated), pretty=True)
    for path in remove:
        path.unlink()
    for name, text in outputs.items():
        write(local(root, name), text)


def build(root):
    files, issues = inventory(root)
    pages = [review(root, release(root, path.stem, files))
             for path in local(root, "reports/releases").glob("*.json")]
    pages.sort(key=lambda p: (p["date"], p["paper"], p["page"], p["frame"]))
    export(root, files, issues, pages)
    return pages


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("build", help="Rebuild the inventory, viewer, progress and transcripts")
    verify = sub.add_parser("verify", help="Attest coverage after visual review, then run build separately")
    verify.add_argument("id")
    verify.add_argument("--note", required=True, help="What was checked against the print")
    args = parser.parse_args()
    try:
        if args.command == "verify":
            files, _ = inventory(ROOT)
            review(ROOT, release(ROOT, args.id, files), note=args.note)
            print(f"Coverage recorded for {args.id}. Run build to refresh exports.")
        else:
            pages = build(ROOT)
            print(f"Exported {len(pages)} released frames. See reports/progress.md.")
            for page in pages:
                if page["stale"]:
                    print(f"Recheck required for {page['id']}")
    except (ValueError, OSError, KeyError, TypeError, subprocess.CalledProcessError) as e:
        parser.error(f"Corpus validation failed, do not use stale exports. {e}")


if __name__ == "__main__":
    main()
