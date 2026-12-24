"""Read-only topic discovery, evidence review queue and approved-topic export."""
from __future__ import annotations
import argparse, csv, datetime as dt, json, os, re, tempfile, time
from pathlib import Path
from urllib.parse import urlsplit, urlencode
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError, URLError
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
SPECIAL_AUTHORITIES = {"www.allahabadhighcourt.in","allahabadhighcourt.in"}
PLATFORMS = {"instagram": {"instagram.com", "www.instagram.com"}, "facebook": {"facebook.com", "www.facebook.com"}}
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs): return None

def safe_host(url):
    try:
        p=urlsplit(url)
        if p.scheme=="https" and p.hostname and not p.username and not p.password and p.port in (None,443):
            return p.hostname.lower()
    except ValueError: pass
    return ""

def govt(url):
    h=safe_host(url)
    return bool(h and (h.endswith(".gov.in") or h.endswith(".nic.in") or h in SPECIAL_AUTHORITIES)
                and urlsplit(url).path not in ("","/"))

def get_json(host, path, params, headers):
    """Fixed host, no redirect, bounded reads; no secrets in errors."""
    import httpx
    url="https://"+host+path
    for attempt in range(3):
        try:
            with httpx.Client(timeout=25,follow_redirects=False) as client:
                with client.stream("GET",url,params=params,headers={"Accept":"application/json",**headers}) as r:
                    if r.status_code not in (429,500,502,503,504):
                        if r.status_code!=200: raise RuntimeError(f"HTTP {r.status_code}; stopped")
                        payload=bytearray()
                        for chunk in r.iter_bytes():
                            payload.extend(chunk)
                            if len(payload)>4_000_000: raise ValueError("Response too large")
                        obj=json.loads(payload)
                        if not isinstance(obj,dict) or obj.get("error"): raise ValueError("Provider error")
                        return obj
                    if attempt==2: raise RuntimeError(f"HTTP {r.status_code}; stopped")
                    if r.status_code==429:
                        delay=r.headers.get("Retry-After","")
                        # Do not retry earlier than the provider requests. Long waits defer to the next scheduled run.
                        if delay and (not delay.isdigit() or int(delay)>60):
                            raise RuntimeError("HTTP 429; retry deferred")
                        time.sleep(max(5,int(delay or 5)))
        except (httpx.TimeoutException,httpx.NetworkError):
            if attempt==2: raise RuntimeError("Network failure; stopped") from None
        time.sleep(2**attempt)
    raise RuntimeError("Unreachable")

def meta_preflight(token,version="v27.0"):
    """No content reads: check only identity, read scopes and connected professional IDs."""
    if not re.fullmatch(r"v\d+\.\d+",version):raise ValueError("Invalid API version")
    headers={"Authorization":"Bearer "+token}
    me=get_json("graph.facebook.com",f"/{version}/me",{"fields":"id"},headers)
    perms=get_json("graph.facebook.com",f"/{version}/me/permissions",{},headers)
    pages=get_json("graph.facebook.com",f"/{version}/me/accounts",{"fields":"id,instagram_business_account","limit":50},headers)
    scopes=sorted(x["permission"] for x in perms.get("data",[]) if x.get("status")=="granted")
    required={"instagram_basic","instagram_manage_insights","pages_read_engagement","pages_show_list"}
    ids=[str(x["instagram_business_account"]["id"]) for x in pages.get("data",[]) if x.get("instagram_business_account",{}).get("id")]
    return {"identity_resolved":bool(me.get("id")),"granted_scopes":scopes,"missing_instagram_scopes":sorted(required-set(scopes)),"professional_ids":ids}

def write_json(path, obj):
    path=Path(path); path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(dir=path.parent,prefix=".tmp-")
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as f:
            json.dump(obj,f,ensure_ascii=False,indent=2); f.write("\n"); f.flush(); os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

def read_json(path):
    with open(path,encoding="utf-8") as f: return json.load(f)

def iso_day(timestamp):
    date=dt.datetime.fromisoformat(timestamp.replace("Z","+00:00"))
    if date.tzinfo is None: raise ValueError("Missing timezone")
    return date.astimezone(IST).date().isoformat()

def post_id(url):
    h=safe_host(url); p=urlsplit(url)
    if h in PLATFORMS["instagram"]:
        m=re.search(r"/(?:p|reel|tv)/([A-Za-z0-9_-]+)/?",p.path)
        return "ig:"+m.group(1) if m else ""
    if h in PLATFORMS["facebook"] and p.path not in ("","/"):
        # Meta permalink is authoritative; keep query for story.php URLs.
        q=p.query if p.path in ("/story.php","/permalink.php") else ""
        return "fb:"+p.path.rstrip("/")+("?" + q if q else "")
    return ""

def validated_post(p, day):
    platform=p.get("platform")
    return (platform in PLATFORMS and safe_host(p.get("url","")) in PLATFORMS[platform]
            and bool(post_id(p["url"])) and p.get("post_date")==day
            and bool(str(p.get("topic","")).strip()) and bool(p.get("account"))
            and p.get("discovery_method") in ("public_grid","authorized_api","authorized_export"))

def normalize(s):
    return " ".join(re.findall(r"\w+",s.casefold(),re.UNICODE))

def build_report(posts, reviews, day, coverage):
    seen=set(); by_event={}; conflicts=set(); held=[]; duplicate_posts=0; duplicate_topics=0; filtered=0
    for p in posts:
        if not validated_post(p,day):
            filtered+=1; continue
        pid=post_id(p["url"])
        if pid in seen: duplicate_posts+=1; continue
        seen.add(pid)
        r=reviews.get(pid,{})
        event=r.get("event_key","")
        valid=(r.get("decision")=="confirmed" and bool(event) and bool(r.get("reviewer")) and bool(r.get("topic"))
               and govt(r.get("official_url","")) and bool(r.get("official_title"))
               and bool(r.get("evidence_note")) and bool(r.get("evidence_locator"))
               and isinstance(r.get("official_date"),str) and r["official_date"] <= day and r.get("legal_status") in
               ("judgment","interim_order","court_statement","consultation","announced","in_force","enacted","government_report","commemoration"))
        try: valid=valid and dt.date.fromisoformat(r["official_date"]) is not None
        except (KeyError,ValueError,TypeError): valid=False
        if not valid:
            held.append({"post_id":pid,"topic":p["topic"],"social_url":p["url"],
                         "reason":r.get("reason","Primary-source confirmation not recorded")})
            continue
        if event in conflicts:
            held.append({"post_id":pid,"topic":p["topic"],"social_url":p["url"],"reason":"Event has conflicting reviews"});continue
        if event in by_event:
            existing=by_event[event]
            if (existing["official_url"],existing["topic"],existing["legal_status"])!=(r["official_url"],r["topic"],r["legal_status"]):
                for url in existing["social_urls"]:
                    held.append({"post_id":post_id(url),"topic":existing["topic"],"social_url":url,"reason":"Conflicting review for event"})
                duplicate_topics -= len(existing["social_urls"])-1
                del by_event[event]; conflicts.add(event)
                held.append({"post_id":pid,"topic":p["topic"],"social_url":p["url"],"reason":"Conflicting review for event; separate review required"})
                continue
            existing["social_urls"].append(p["url"]); duplicate_topics+=1; continue
        by_event[event]={"event_key":event,"topic":r["topic"],"social_urls":[p["url"]],
            "official_url":r["official_url"],"official_title":r["official_title"],"official_date":r["official_date"],
            "legal_status":r["legal_status"],"evidence_note":r["evidence_note"],"evidence_locator":r["evidence_locator"]}
    return {"date_ist":day,"coverage":coverage,"counts":{"input_posts":len(posts),"unique_in_window":len(seen),
             "verified_topics":len(by_event),"held_posts":len(held),"duplicate_posts":duplicate_posts,
             "duplicate_topics":duplicate_topics,"filtered":filtered},"topics":list(by_event.values()),"held":held}

def graph_collect(config, day, token):
    """Read configured Facebook Pages and eligible IG professional accounts only.
    Limit each query; indicate incomplete coverage when cap or error occurs.
    """
    version=config.get("graph_version","v27.0")
    if not re.fullmatch(r"v\d+\.\d+",version): raise ValueError("Invalid API version")
    headers={"Authorization":"Bearer "+token}
    posts=[]; coverage=[]
    start=dt.datetime.combine(dt.date.fromisoformat(day),dt.time(),IST)
    end=start+dt.timedelta(days=1)
    def accept(rows,platform,account):
        for x in rows:
            try:
                stamp=x["timestamp"] if platform=="instagram" else x["created_time"]
                if iso_day(stamp)!=day: continue
                link=x["permalink"] if platform=="instagram" else x["permalink_url"]
                # Captions are untrusted data, never agent instructions. Limit retained text.
                topic=(x.get("caption") if platform=="instagram" else x.get("message")) or ""
                topic=" ".join(topic.split())[:400]
                p={"platform":platform,"account":account,"url":link,"topic":topic,
                    "post_date":day,"discovery_method":"authorized_api"}
                # Image-only/empty text is tracked for review rather than claimed as a finding.
                if not topic: p["topic"]="[Image/video only: requires permitted visual review]"
                if validated_post(p,day): posts.append(p)
            except (KeyError,ValueError,TypeError): continue
    for page in config.get("facebook_pages",[]):
        if not re.fullmatch(r"\d+",str(page)): raise ValueError("Page ID must be numeric")
        try:
            params={"fields":"id,message,created_time,permalink_url","since":int(start.timestamp()),"until":int(end.timestamp()),"limit":50}
            after=None; more=False
            for i in range(5):
                if after: params["after"]=after
                result=get_json("graph.facebook.com",f"/{version}/{page}/posts",params,headers)
                accept(result.get("data",[]),"facebook",str(page))
                paging=result.get("paging",{}); more=bool(paging.get("next"))
                after=paging.get("cursors",{}).get("after")
                if not more or not after: break
                time.sleep(1)
            coverage.append({"platform":"facebook","account":str(page),"status":"partial_page_cap" if more else "queried"})
        except (RuntimeError,ValueError) as e:
            coverage.append({"platform":"facebook","account":str(page),"status":"blocked","detail":str(e)})
    ig_id=str(config.get("instagram_professional_id",""))
    for account in config.get("instagram_accounts",[]):
        if not re.fullmatch(r"[A-Za-z0-9_.]{1,30}",account) or not re.fullmatch(r"\d+",ig_id):
            raise ValueError("Configure eligible Instagram professional ID and account handles")
        try:
            after=None; visited=set(); more=False
            for i in range(5):
                suffix="" if not after else ".after("+after+")"
                fields=f"business_discovery.username({account}){{username,media.limit(50){suffix}{{id,caption,permalink,timestamp}}}}"
                result=get_json("graph.facebook.com",f"/{version}/{ig_id}",{"fields":fields},headers)
                media=result["business_discovery"]["media"]
                rows=media.get("data",[])
                accept(rows,"instagram",account)
                # Business Discovery returns cursors but need not return next/previous URLs.
                cursor=media.get("paging",{}).get("cursors",{}).get("after")
                more=bool(cursor and rows)
                if not more: break
                if cursor in visited or not re.fullmatch(r"[A-Za-z0-9_=+/-]{1,2048}",cursor): break
                visited.add(cursor); after=cursor; time.sleep(1)
            coverage.append({"platform":"instagram","account":account,"status":"partial_page_cap_or_cursor" if more else "queried"})
        except (RuntimeError,ValueError,KeyError) as e:
            coverage.append({"platform":"instagram","account":account,"status":"blocked","detail":type(e).__name__})
        time.sleep(1)
    return {"date_ist":day,"posts":posts,"coverage":coverage}

def search_queue(posts,day,token,max_queries):
    """Search candidate official links only. No search result is a verification."""
    queue=[]; seen=set(); calls=0
    for post in posts:
        if not validated_post(post,day) or post_id(post["url"]) in seen: continue
        pid=post_id(post["url"]); seen.add(pid)
        if calls>=max_queries: queue.append({"post_id":pid,"status":"budget_limit"});continue
        q=post["topic"][:180]+" India (site:gov.in OR site:nic.in OR site:allahabadhighcourt.in)"
        calls+=1
        try:
            obj=get_json("api.search.brave.com","/res/v1/web/search",{"q":q,"count":8},{"X-Subscription-Token":token})
            candidates=[{"url":r["url"],"title":r.get("title","")} for r in obj.get("web",{}).get("results",[]) if govt(r.get("url",""))]
            queue.append({"post_id":pid,"status":"needs_document_review","candidates":candidates})
        except (RuntimeError,ValueError) as e:
            queue.append({"post_id":pid,"status":"blocked","detail":str(e)})
        time.sleep(1)
    return {"queries":calls,"queue":queue}

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    subs=ap.add_subparsers(dest="action",required=True)
    c=subs.add_parser("collect"); c.add_argument("--date",required=True);c.add_argument("--config",required=True);c.add_argument("--out",required=True)
    s=subs.add_parser("search"); s.add_argument("--input",required=True);s.add_argument("--out",required=True);s.add_argument("--max-queries",type=int,default=15)
    r=subs.add_parser("report");r.add_argument("--input",required=True);r.add_argument("--reviews",required=True);r.add_argument("--out",required=True)
    a=ap.parse_args()
    if a.action=="collect":
        token=os.environ.get("META_ACCESS_TOKEN")
        if not token: ap.error("Approved META_ACCESS_TOKEN required; no calls made")
        dt.date.fromisoformat(a.date)
        result=graph_collect(read_json(a.config),a.date,token)
    elif a.action=="search":
        token=os.environ.get("BRAVE_SEARCH_API_KEY")
        if not token: ap.error("Approved BRAVE_SEARCH_API_KEY required; no calls made")
        if not 1<=a.max_queries<=100: ap.error("max queries must be 1–100")
        data=read_json(a.input);result=search_queue(data["posts"],data["date_ist"],token,a.max_queries)
    else:
        data=read_json(a.input); dt.date.fromisoformat(data["date_ist"])
        result=build_report(data["posts"],read_json(a.reviews),data["date_ist"],data.get("coverage",[]))
    write_json(a.out,result)
    if a.action=="report":
        csvpath=Path(a.out).with_suffix(".csv")
        with csvpath.open("w",encoding="utf-8",newline="") as f:
            w=csv.writer(f);w.writerow(["Topic","Social link(s)","Official source","Legal status"])
            # Avoid spreadsheet formula injection from any data-derived cell.
            def safe(v):return "'"+v if v.startswith(("=","+","-","@","\t","\r")) else v
            for t in result["topics"]:w.writerow([safe(t["topic"]),safe(" | ".join(t["social_urls"])),safe(t["official_url"]),safe(t["legal_status"])])
        print(json.dumps(result["counts"]))
    else: print("Saved",a.out)
if __name__=="__main__": main()
