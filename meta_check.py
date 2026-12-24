"""Live Meta preflight only. Never reads posts, sends or changes anything."""
import argparse,getpass,os,json
from agent import meta_preflight
p=argparse.ArgumentParser(description=__doc__)
p.add_argument("--version",default="v27.0")
a=p.parse_args()
token=os.getenv("META_ACCESS_TOKEN") or getpass.getpass("Meta token (hidden): ")
try:
 r=meta_preflight(token,a.version)
 print(json.dumps(r,indent=2))
 if r["missing_instagram_scopes"]: print("BLOCKED: missing required Instagram read scopes");raise SystemExit(2)
except Exception as exc:
 print("Preflight blocked:",type(exc).__name__);raise SystemExit(2)
