"""Durable, opt-in daily operations for the verified topic pipeline."""
from __future__ import annotations
import argparse, contextlib, datetime as dt, fcntl, hashlib, json, os, re
import sqlite3, stat, sys, uuid
from pathlib import Path

from agent import IST, graph_collect, meta_preflight, read_json, write_json, validated_post
from official_match import run

MAX_ATTEMPTS = 3
DEFAULT_ACCOUNTS = ["pibindia", "livelaw.in", "barandbench"]

def timestamp():
    return dt.datetime.now(dt.timezone.utc).isoformat()

def yesterday():
    return dt.datetime.now(IST).date() - dt.timedelta(days=1)

def config(path):
    cfg = read_json(path)
    ig = cfg.get("instagram_accounts", [])
    fb = cfg.get("facebook_pages", [])
    if not isinstance(ig, list) or not isinstance(fb, list) or not (ig or fb):
        raise ValueError("Configure at least one source")
    if len(ig) > 100 or len(fb) > 100 or any(not isinstance(x,str) or not re.fullmatch(r"[A-Za-z0-9_.]{1,30}",x) for x in ig):
        raise ValueError("Invalid Instagram watchlist")
    if any(not re.fullmatch(r"\d+",str(x)) for x in fb):
        raise ValueError("Invalid Facebook Page identifier")
    if fb and cfg.get("facebook_access_approved") is not True:
        raise ValueError("Facebook read access must be approved before enabling")
    if not re.fullmatch(r"v\d+\.\d+",cfg.get("graph_version","v27.0")):
        raise ValueError("Invalid Graph API version")
    cfg["instagram_accounts"] = list(dict.fromkeys(ig))
    cfg["facebook_pages"] = list(dict.fromkeys(map(str,fb)))
    return cfg

def token():
    if os.getenv("META_TOKEN_FILE"):
        path = Path(os.environ["META_TOKEN_FILE"])
        # No symlinks, no reading through a world-readable secret.
        with os.fdopen(os.open(path,os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK),"r") as f:
            mode=os.fstat(f.fileno()).st_mode
            if not stat.S_ISREG(mode) or mode & 0o077:
                raise ValueError("Token file must be a private regular file (0600 or 0400)")
            value=f.read(16385).strip()
    else:
        value=os.getenv("META_ACCESS_TOKEN","").strip()
    if not value or len(value)>16384 or any(c.isspace() for c in value):
        raise ValueError("Valid META_TOKEN_FILE or META_ACCESS_TOKEN required")
    return value

@contextlib.contextmanager
def store(root):
    root.mkdir(parents=True,exist_ok=True,mode=0o700)
    with (root/"worker.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        with sqlite3.connect(root/"runs.sqlite3",timeout=5) as db:
            db.row_factory=sqlite3.Row
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("""CREATE TABLE IF NOT EXISTS runs (
                id TEXT PRIMARY KEY, day TEXT NOT NULL, mode TEXT NOT NULL,
                started TEXT NOT NULL, ended TEXT, status TEXT NOT NULL,
                path TEXT NOT NULL, counts TEXT, detail TEXT)""")
            for row in db.execute("SELECT * FROM runs WHERE status='running'").fetchall():
                # Recover committed report directories only if their hashes and identity match.
                folder=root/row["path"]
                try:
                    integrity=verify_artifacts(folder)
                    if integrity["mode"]!=row["mode"] or integrity["day"]!=row["day"]:
                        raise ValueError("Artifact identity mismatch")
                    report=read_json(folder/"report.json")
                    db.execute("UPDATE runs SET status=?,ended=?,counts=?,detail=? WHERE id=?",
                        (integrity["status"],timestamp(),json.dumps(report["counts"]),"Recovered verified artifacts",row["id"]))
                except (OSError,ValueError,KeyError,TypeError):
                    db.execute("UPDATE runs SET status='interrupted',ended=?,detail='Previous worker exited before commit' WHERE id=?",(timestamp(),row["id"]))
            db.commit()
            yield db

def sha256_file(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()

def verify_artifacts(folder):
    integrity=read_json(folder/"integrity.json")
    expected={"posts.json","official_catalog.json","reviews.json","audit.json","report.json","topics.xlsx"}
    if set(integrity["sha256"])!=expected or integrity["status"] not in {"partial","complete"}:
        raise ValueError("Invalid artifact manifest")
    for name,digest in integrity["sha256"].items():
        if sha256_file(folder/name)!=digest:
            raise ValueError("Artifact checksum mismatch")
    return integrity

def report_status(report,cfg):
    coverage=report.get("coverage",[])
    expected={("instagram",x) for x in cfg.get("instagram_accounts",[])}
    expected |= {("facebook",str(x)) for x in cfg.get("facebook_pages",[])}
    expected |= {("official source catalog",x) for x in ("PIB","Supreme Court","Allahabad High Court")}
    seen={(x.get("platform"),str(x.get("account"))) for x in coverage if x.get("status")=="queried"}
    bad=[x for x in coverage if x.get("status")!="queried"]
    return "complete" if expected<=seen and not bad else "partial"

def collect(day,cfg):
    secret=token()
    pre=meta_preflight(secret,cfg.get("graph_version","v27.0"))
    if not pre["identity_resolved"]:
        raise ValueError("Meta identity unresolved")
    if cfg.get("instagram_accounts"):
        ids=pre["professional_ids"]
        selected=str(cfg.get("instagram_professional_id",""))
        if pre["missing_instagram_scopes"]:
            raise ValueError("Missing Instagram read scopes")
        if selected and selected not in ids:
            raise ValueError("Configured professional account not authorized")
        if not selected and len(ids)!=1:
            raise ValueError("Select an authorized Instagram professional ID")
        cfg={**cfg,"instagram_professional_id":selected or ids[0]}
    if cfg.get("facebook_pages") and "pages_read_engagement" not in pre["granted_scopes"]:
        raise ValueError("Missing Facebook read scope")
    return graph_collect(cfg,day,secret)

def process(db,root,day,cfg,replay=None,retry_partial=False):
    mode="replay" if replay else "live"
    previous=db.execute("SELECT * FROM runs WHERE day=? AND mode=? ORDER BY started DESC",(day,mode)).fetchall()
    if mode=="live":
        if previous and previous[0]["status"] in {"complete","partial"} and not retry_partial:
            print("SKIP",day,previous[0]["status"],flush=True); return previous[0]["status"]
        if len(previous)>=MAX_ATTEMPTS and not retry_partial:
            print("RETRY LIMIT",day,flush=True); return "failed"
    rid=uuid.uuid4().hex
    folder=root/mode/day/rid
    staging=folder.with_name(rid+".in-progress")
    db.execute("INSERT INTO runs(id,day,mode,started,status,path) VALUES(?,?,?,?,?,?)",
        (rid,day,mode,timestamp(),"running",str(folder.relative_to(root))))
    db.commit()
    try:
        data=read_json(replay) if replay else collect(day,cfg)
        if data["date_ist"]!=day or not all(validated_post(p,day) and p["discovery_method"]=="authorized_api" for p in data["posts"]):
            raise ValueError("Capture date/source validation failed")
        report=run(data,staging)
        report["run_mode"]=("Recorded real Meta capture + fresh official-source retrieval; no new Meta call"
                            if replay else "Fresh Meta + official source retrieval")
        status=report_status(report,cfg)
        report["operational_status"]=status
        # Re-export workbook to clearly label replay vs live; reopen before commit.
        from autonomous import workbook
        from openpyxl import load_workbook
        write_json(staging/"report.json",report)
        workbook(report,staging/"topics.xlsx")
        wb=load_workbook(staging/"topics.xlsx")
        if "Verified topics" not in wb.sheetnames:
            raise ValueError("Invalid workbook")
        wb.close()
        artifacts={p.name:sha256_file(p) for p in sorted(staging.iterdir()) if p.is_file()}
        write_json(staging/"integrity.json",{"sha256":artifacts,"mode":mode,"day":day,"status":status})
        os.replace(staging,folder)
        db.execute("UPDATE runs SET ended=?,status=?,counts=? WHERE id=?",
                   (timestamp(),status,json.dumps(report["counts"]),rid))
        db.commit()
        print("OPERATIONS",status,day,folder,flush=True)
        return status
    except Exception as exc:
        # No exception bodies or provider URLs in operational logs: credentials stay out.
        db.execute("UPDATE runs SET ended=?,status='failed',detail=? WHERE id=?",
                   (timestamp(),type(exc).__name__,rid));db.commit()
        print("OPERATIONS FAILED",day,type(exc).__name__,flush=True)
        if isinstance(exc,ValueError): print("Check configuration or token permissions; raw error suppressed.",flush=True)
        return "failed"

def status_rows(db):
    return [dict(row) for row in db.execute("SELECT day,mode,started,ended,status,path,counts,detail FROM runs ORDER BY started DESC LIMIT 100")]

def main():
    os.umask(0o077)
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root",default="runs/operations")
    ap.add_argument("--config",default="config.example.json")
    sub=ap.add_subparsers(dest="command",required=True)
    once=sub.add_parser("run");once.add_argument("--date",default=yesterday().isoformat())
    once.add_argument("--retry-partial",action="store_true",help="Explicitly reattempt a partial or completed date")
    once.add_argument("--replay",help="Private, previously captured real API posts; never counts as live")
    due=sub.add_parser("due");due.add_argument("--lookback",type=int,default=3,choices=range(1,8))
    sub.add_parser("status")
    sub.add_parser("health",help="Check the last completed IST day, excluding replays")
    a=ap.parse_args();root=Path(a.root).resolve()
    try:
        with store(root) as db:
            if a.command=="status":
                print(json.dumps(status_rows(db),indent=2));return 0
            if a.command=="health":
                row=db.execute("SELECT day,status,ended,counts,path FROM runs WHERE day=? AND mode='live' ORDER BY started DESC LIMIT 1",(yesterday().isoformat(),)).fetchone()
                print(json.dumps(dict(row) if row else {"day":yesterday().isoformat(),"status":"missing"},indent=2))
                if row and row["status"] in {"complete","partial"}:
                    try:
                        verified=verify_artifacts(root/row["path"])
                        if verified["mode"]!="live" or verified["day"]!=row["day"] or verified["status"]!=row["status"]:
                            raise ValueError("Artifact identity mismatch")
                    except (OSError,ValueError,KeyError,TypeError):
                        print("Report missing or damaged",file=sys.stderr);return 1
                    return 0 if row["status"]=="complete" else 2
                return 1
            cfg=config(a.config)
            if a.command=="run":
                day=dt.date.fromisoformat(a.date)
                if day>yesterday():ap.error("Use a completed IST day")
                states=[process(db,root,day.isoformat(),cfg,a.replay,a.retry_partial)]
            else:
                # Indexes are time-sensitive; bounded catch-up is best effort, never proof of coverage.
                states=[]
                # Prioritize the latest day; avoid repeated denied API requests on failure.
                for i in range(a.lookback):
                    states.append(process(db,root,(yesterday()-dt.timedelta(days=i)).isoformat(),cfg))
                    if states[-1]=="failed":break
            if "failed" in states:return 1
            if "partial" in states:return 2
            return 0
    except BlockingIOError:
        print("Another worker holds the lock; no concurrent run started.",file=sys.stderr); return 3
    except (OSError,ValueError,sqlite3.Error) as exc:
        print("OPERATIONS ERROR",type(exc).__name__,file=sys.stderr);return 1
if __name__=="__main__":raise SystemExit(main())
