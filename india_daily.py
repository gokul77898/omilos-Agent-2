"""Durable public-authority worker, separate from the Meta-token service."""
from __future__ import annotations
from pathlib import Path
import argparse, datetime as dt, fcntl, hashlib, json, os, subprocess, sys, uuid
from openpyxl import load_workbook
from agent import IST, write_json

ARTIFACTS=("source_registry.json","report.json","official-news.xlsx")
MAX_ATTEMPTS=3

def digest(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()

def inspect_report(folder,day):
    report=json.loads((folder/"report.json").read_text())
    registry=json.loads((folder/"source_registry.json").read_text())
    if report["date_ist"]!=day or report.get("merged_from"):raise ValueError("Wrong report identity")
    sources=registry["sources"];coverage=report["coverage"]
    expected={(x["kind"],x["name"]) for x in sources}
    observed={(x["kind"],x["name"]) for x in coverage}
    if expected!=observed or len(expected)!=len(sources) or len(observed)!=len(coverage):raise ValueError("Missing or duplicate coverage")
    counts=report["counts"]
    if counts["verified_publications"]!=len(report["topics"]):raise ValueError("Topic count mismatch")
    if counts["public_index_retrieved"]+counts["blocked_or_unsuitable"]!=len(coverage):raise ValueError("Coverage count mismatch")
    with (folder/"official-news.xlsx").open("rb") as f:
        wb=load_workbook(f)
        try:
            if wb["Summary"]["B1"].value!=day or wb["Official topics"].max_row!=len(report["topics"])+1 or wb["Source coverage"].max_row!=len(coverage)+1:raise ValueError("Workbook identity/count mismatch")
            if sum(c[4].hyperlink is not None for c in list(wb["Official topics"].iter_rows())[1:])!=len(report["topics"]):raise ValueError("Missing official link")
        finally:wb.close()
    checks={r["source"]:r for r in report["directory_checks"]}
    court=checks.get("eCourts directory",{});police=checks.get("NCRB police directory",{})
    directory_ok=(court.get("status")=="retrieved" and court.get("count")==25
                  and police.get("status")=="retrieved" and police.get("count",0)>=36)
    scope_ok=(sum(x["kind"]=="court" for x in sources)==25
              and sum(x["kind"]=="state_police" for x in sources)>=36
              and sum(x["kind"]=="central_enforcement" for x in sources)==5)
    # Valid bounded reports are not proof of complete coverage or successful discovery.
    return {"date_ist":day,"directory_ok":directory_ok,"scope_ok":scope_ok,
            "public_index_retrieved":counts["public_index_retrieved"],
            "blocked_or_unsuitable":counts["blocked_or_unsuitable"],
            "verified_publications":counts["verified_publications"],
            "sha256":{name:digest(folder/name) for name in ARTIFACTS}}

def verified(folder,day):
    try:
        manifest=json.loads((folder/"integrity.json").read_text())
        if manifest!=inspect_report(folder,day):return None
        return manifest
    except (OSError,ValueError,KeyError,TypeError,AttributeError):return None
    except Exception:return None # unreadable/corrupt workbook, never treat as success

def existing(dayroot,day):
    """Recover a fully written staged report; preserve incomplete attempts."""
    reports=[]
    for folder in sorted(dayroot.iterdir()):
        if not folder.is_dir():continue
        m=verified(folder,day)
        if m is None:continue
        if folder.name.endswith(".pending"):
            final=folder.with_name(folder.name.removesuffix(".pending"))
            if final.exists():continue
            os.replace(folder,final);folder=final
        reports.append((folder,m))
    return reports

def usable(manifest):
    return manifest["directory_ok"] and manifest["scope_ok"] and manifest["public_index_retrieved"]>0

def day_check(dayroot,day):
    reports=existing(dayroot,day)
    if any(usable(m) for _,m in reports):return 2
    return 1

def run_day(root,day,force=False):
    dayroot=root/day;dayroot.mkdir(exist_ok=True)
    reports=existing(dayroot,day)
    good=[m for _,m in reports if usable(m)]
    if good and not force:
        print("BOUNDED_REPORT_EXISTS",day,json.dumps(good[-1]),flush=True);return 2
    attempts=sum(x.is_dir() for x in dayroot.iterdir())
    if attempts>=MAX_ATTEMPTS and not force:
        print("OPERATIONAL_ALERT retry limit",day,flush=True);return 1
    stem=dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%S")+"-"+uuid.uuid4().hex
    out=dayroot/(stem+".pending")
    try:
        code=subprocess.call([sys.executable,str(Path(__file__).with_name("india_news.py")),"--date",day,"--out",str(out)])
        if code not in (0,2):
            print("OPERATIONAL_ALERT collector failed",day,code,flush=True);return 1
        manifest=inspect_report(out,day)
        write_json(out/"integrity.json",manifest)
        if verified(out,day) is None:raise ValueError("Artifact verification failed")
        os.replace(out,dayroot/stem)
        print("COVERAGE_ALERT bounded",day,json.dumps(manifest),flush=True)
        if not usable(manifest):
            print("OPERATIONAL_ALERT directory, configured scope, or retrieval failure",day,flush=True);return 1
        return 2
    except Exception as exc:
        print("OPERATIONAL_ALERT report invalid",day,type(exc).__name__,flush=True);return 1

def main():
    os.umask(0o077)
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",required=True)
    p.add_argument("--lookback",type=int,default=3,choices=range(1,8))
    p.add_argument("--date",help="Explicit completed IST day")
    p.add_argument("--retry",action="store_true",help="Explicit recheck; requires --date")
    p.add_argument("--health",action="store_true",help="Validate stored reports instead of collecting")
    a=p.parse_args();last=dt.datetime.now(IST).date()-dt.timedelta(days=1)
    if a.retry and (not a.date or a.health):p.error("--retry requires --date and cannot be used with --health")
    if a.date:
        day=dt.date.fromisoformat(a.date)
        if day>last:p.error("Choose a completed IST day")
        days=[day.isoformat()]
    else:days=[(last-dt.timedelta(days=i)).isoformat() for i in range(a.lookback)]
    root=Path(a.root).resolve();root.mkdir(parents=True,exist_ok=True,mode=0o700)
    with (root/"worker.lock").open("a") as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:return 3
        statuses=[]
        for day in days:
            if a.health:
                folder=root/day
                status=day_check(folder,day) if folder.is_dir() else 1
                print("HEALTH",day,"bounded_valid" if status==2 else "missing_or_invalid",flush=True)
            else:status=run_day(root,day,a.retry)
            statuses.append(status)
        return 1 if 1 in statuses else 2
if __name__=="__main__":raise SystemExit(main())
