"""Independent daily public-authority job; no Meta token or paid API needed."""
from pathlib import Path
import argparse, datetime as dt, fcntl, os, subprocess, sys, uuid
from agent import IST
def main():
    os.umask(0o077)
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",required=True);a=p.parse_args()
    day=(dt.datetime.now(IST).date()-dt.timedelta(days=1)).isoformat()
    root=Path(a.root).resolve();root.mkdir(parents=True,exist_ok=True,mode=0o700)
    with (root/"worker.lock").open("a") as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:return 3
        dayroot=root/day;dayroot.mkdir(exist_ok=True)
        # Retain all failed attempts, don't rerun a previously completed bounded scan automatically.
        if any((x/"report.json").is_file() and (x/"official-news.xlsx").is_file() for x in dayroot.iterdir() if x.is_dir()):
            print("Existing bounded report",day,flush=True);return 2
        out=dayroot/uuid.uuid4().hex
        return subprocess.call([sys.executable,str(Path(__file__).with_name("india_news.py")),"--date",day,"--out",str(out)])
if __name__=="__main__":raise SystemExit(main())
