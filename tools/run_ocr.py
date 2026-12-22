"""Resume one reviewed scan per commit and stop after a complete audit."""
import argparse
from collections import Counter
import fcntl
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools import batch, corpus, vision

ROOT, WORK, JOBS = corpus.ROOT, vision.WORK, vision.JOBS
REMOTE = "https://github.com/codinghistorian/lenin_kichi_avangard_ocr.git"
REPORTS = ["reports/progress.md", "reports/inventory.json", "reports/comparison.md",
           "reports/uncertainty.md", "viewer/data.js"]
LEDGER = WORK/"current.json"
log = vision.log


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


def branch():
    corpus.require(git("branch","--show-current")=="main", "Expected main")
    corpus.require(git("remote","get-url","--push","--all","origin")==REMOTE, "Unexpected push destination")
    return git("rev-parse","HEAD"), git("rev-parse","refs/remotes/origin/main")


def wait(seconds):
    end = time.monotonic()+seconds
    while time.monotonic()<end:
        if (WORK/"stop").exists():
            raise SystemExit("Stopped by local request")
        time.sleep(min(20,max(0,end-time.monotonic())))


def push(parent, key):
    delay = 60
    while True:
        head, remote = branch()
        corpus.require(git("rev-parse","HEAD^")==parent and git("log","-1","--format=%s")==message(key),
                       "Refusing to push unrecognized commits")
        validate_paths(key,git("diff","--name-only",parent,head).splitlines())
        if head==remote:
            log(f"{key} verified origin/main {head}")
            return
        corpus.require(remote==parent, "Remote tracking branch changed")
        try:
            subprocess.run(["git","-c","http.followRedirects=false","-c","http.version=HTTP/1.1",
                            "push","--porcelain","origin","HEAD:refs/heads/main"],
                           check=True, cwd=ROOT,timeout=240,env={**os.environ,"GIT_TERMINAL_PROMPT":"0"})
        except (subprocess.CalledProcessError,subprocess.TimeoutExpired):
            log(f"Push not confirmed. Retaining local commit. Retrying in {delay}s")
            wait(delay)
            delay = min(3600,delay*2)


def message(key):
    return "Review and index "+key


def output_paths(key):
    paper, year, month, day, *_ = key.split("-")
    base = f"ocr/{paper}/{year}"
    return [*REPORTS, f"ocr/{paper}/{paper}.txt", f"{base}/{year}-{month}-{day}.txt",
            f"{base}/{key}.txt", f"{base}/{key}.json"]


def validate_paths(key, paths):
    corpus.require(corpus.ID.fullmatch(key), "Invalid page ID")
    prefix = f"reviews/{key}/"
    allowed = set(output_paths(key)) | {prefix + name for name in
                                       ("layout.json","verified.txt","observations.json")}
    for name in paths:
        corpus.require(name in allowed or re.fullmatch(
            re.escape(prefix)+r"(a|b|final|notes)/[A-Za-z][A-Za-z0-9_-]*\.txt",name),
            f"Unexpected file for {key}: {name}")


def tests():
    subprocess.run([sys.executable,"-B","-m","unittest","discover","-s","tests","-q"],
                   cwd=ROOT, check=True)
    subprocess.run(["node","--test",*sorted((ROOT/"viewer").glob("*.test.js"))],
                   cwd=ROOT,check=True,stdout=subprocess.DEVNULL)


def generated():
    subprocess.run([sys.executable,"-IB","tools/corpus.py","build"], cwd=ROOT,check=True)
    subprocess.run([sys.executable,"-IB","tools/metrics.py"], cwd=ROOT,check=True)
    tests()


def review_tree(path):
    return {p.relative_to(path).as_posix():p.read_bytes() for p in path.rglob("*") if p.is_file()}


def stage(page):
    key = page["id"]
    src = JOBS/key/"check"/"reviews"/key
    dest = ROOT/"reviews"/key
    corpus.require((JOBS/key/"check.done").exists(), "No completed visual check")
    corpus.require(not any(p.is_symlink() for p in src.rglob("*")), "Symlink in review")
    validate_paths(key,[f"reviews/{key}/{p.relative_to(src).as_posix()}" for p in src.rglob("*") if p.is_file()])
    corpus.require(corpus.review(JOBS/key/"check",page)["status"]=="reviewed", "Stale review")
    if not dest.exists():
        temp = WORK/("ready-"+key)
        if temp.exists():
            corpus.require(review_tree(temp)==review_tree(src), "Check interrupted copy")
        else:
            shutil.copytree(src,temp)
        temp.rename(dest)
    corpus.require(review_tree(src)==review_tree(dest), "Other changes to this review")
    corpus.require(corpus.review(ROOT,page)["status"]=="reviewed","Review changed at handoff")
    return [f"reviews/{key}/{name}" for name in review_tree(dest)]


def publish(record):
    key,parent = record["id"],record["parent"]
    head, remote = branch()
    if head==parent:
        corpus.require(head==remote, "Another commit is pending")
        page = corpus.release(ROOT,key,corpus.inventory(ROOT)[0])
        files = stage(page)+output_paths(key)
        staged = set(git("diff","--staged","--name-only").splitlines())
        corpus.require(staged<=set(files),"Unrelated staged changes")
        generated()
        frames = json.loads((ROOT/"reports/inventory.json").read_text())["frames"]
        by_id = {row["id"]:row for row in frames}
        corpus.require(by_id[key]["status"]=="reviewed" and all(
            f["status"]!="in_progress" and not f["stale"] for f in frames), "Unfinished page in exports")
        corpus.require(branch()==(parent,parent), "Another session moved HEAD")
        subprocess.run(["git","add","--",*files],cwd=ROOT,check=True)
        staged = set(git("diff","--staged","--name-only").splitlines())
        corpus.require(staged<=set(files) and set(REPORTS[:3]+["viewer/data.js"])<=staged,
                       "Unexpected file selection")
        subprocess.run(["git","commit","--quiet","-m",message(key),"--",*files],cwd=ROOT,check=True)
        log(f"{key} local commit {git('rev-parse','--short','HEAD')}")
    push(parent,key)
    LEDGER.unlink()
    # Reclaim only the private per-page scratch directory after publication.
    scratch = JOBS/key
    if scratch.is_dir() and not scratch.is_symlink():
        shutil.rmtree(scratch)


def current():
    corpus.require(branch()[0]==branch()[1], "Unrecognized unpushed changes")
    corpus.require(not git("status","--porcelain"),"Working tree changed, preserving edits")
    manifest = json.loads((ROOT/"reports/inventory.json").read_text())
    files,_ = corpus.inventory(ROOT)
    frames = [{**files[frame["source"]], **frame} for frame in manifest["frames"]]
    corpus.require(len(files)==len(frames)==len({x["source"] for x in frames})==329 and
                   not any(f["stale"] or f["status"]=="in_progress" for f in frames),
                   "Incomplete inventory or interrupted external work")
    return files,frames


def prepare(page):
    key=page["id"]
    # The two readers cannot see a completed page in their task directories.
    failures = 0
    while True:
        try:
            return vision.page_work(page)
        except vision.Quota as error:
            log(f"{error}. Retrying after one hour")
            wait(3600)
        except (RuntimeError, ValueError, KeyError, IndexError, TypeError, FileNotFoundError,
                subprocess.TimeoutExpired) as error:
            failures+=1
            log(f"{key} attempt {failures} incomplete: {str(error)[:350]}")
            if failures>=3:
                return None
            if isinstance(error,vision.Remap) or failures==2:
                scratch = JOBS/key
                scratch.rename(scratch.with_name(key+"-retry-"+str(time.time_ns())))
            wait(30)


def run(limit):
    os.chdir(ROOT)
    if LEDGER.exists():
        item = json.loads(LEDGER.read_text())
        corpus.require(corpus.ID.fullmatch(item["id"]), "Invalid job record")
        publish(item)
    failures=set()
    completed=0
    while not (WORK/"stop").exists():
        files,frames = current()
        done = Counter(f["paper"] for f in frames if f["status"]=="reviewed")
        log(f"Verified {sum(done.values())}/329, Seonbong {done['seonbong']}, Lenin Kichi {done['lenin_kichi']}")
        pending = [f for f in frames if f["status"]!="reviewed"]
        if not pending:
            subprocess.run([sys.executable,"-IB","tools/batch.py","--complete"],check=True)
            generated()
            current()
            log("Complete. Final audit passed. "+(ROOT/"reports/comparison.md").read_text().split("**Total**")[-1].splitlines()[0])
            return
        if limit and completed>=limit:
            return
        candidates = [f for f in pending if f["id"] not in failures]
        if not candidates or len(failures)>=3:
            log(f"Deferred {sorted(failures)}. Retrying after one hour.")
            wait(3600)
            failures.clear()
            continue
        # Resume prepared jobs before starting new scans, and alternate titles.
        last = git("log","-1","--format=%s")
        order = batch.queue(candidates,len(candidates))
        pick = min(order,key=lambda f:(not (JOBS/f["id"]).is_dir(), f["paper"] in last))
        key = pick["id"]
        parent = branch()[0]
        page = corpus.release(ROOT,key,files)
        if prepare(page) is None:
            failures.add(key)
            continue
        current()
        corpus.require(branch()==(parent,parent), "Repository changed while reading")
        item={"id":key,"parent":parent}
        corpus.write(LEDGER,corpus.encode(item))
        publish(item)
        completed+=1


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--push",action="store_true",required=True,help="publish to the existing project origin/main")
    parser.add_argument("--limit",type=int,help="maximum additional pages, otherwise run to completion")
    args=parser.parse_args()
    os.umask(0o077)
    WORK.mkdir(parents=True,exist_ok=True)
    with (WORK/"lock").open("w") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        (WORK/"pid").write_text(str(os.getpid())+"\n")
        log("Starting local page worker")
        try:
            run(args.limit)
        finally:
            (WORK/"pid").unlink(missing_ok=True)
            log("Worker stopped")
