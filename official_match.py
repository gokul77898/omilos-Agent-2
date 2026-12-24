"""No search/model keys needed: live official indexes, conservative topic-only matching.
This does not establish every allegation or legal conclusion in a social caption."""
from __future__ import annotations
import argparse, datetime as dt, getpass, hashlib, json, os, re, time, math
from collections import Counter
from urllib.parse import urljoin, urlsplit, urlunsplit, quote
from pathlib import Path
import httpx
from lxml import html
from autonomous import fetch_bytes, fetch_document, workbook, AGENT_NAME
from urllib.robotparser import RobotFileParser
from agent import graph_collect,meta_preflight,write_json,read_json,post_id,build_report,govt,IST
PIB="https://www.pib.gov.in/AllRelease.aspx?lang=1&reg=3"
SCI="https://www.sci.gov.in/press-release/"
AHC="https://www.allahabadhighcourt.in/"
INDEXES=[("PIB",PIB),("Supreme Court",SCI),("Allahabad High Court",AHC)]
STOP=set("the a an in of to from by for and on with that this it as is has have was were be at into all more read link bio india government court high supreme today recently day december dec news report new official minister union state states said held".split())
LEGAL=re.compile(r"\b(?:court|law|legal|judg(?:e|ment)|tribunal|rights|consumer|act|legislation|rules|regulation|consultation|grievance|constitutional|statutory|policy|reservation|appeal|arbitration|tax|pesa|collegium)\b|अधिनियम|कानून|पेसा|न्याय|ऑनलाइन सुरक्षा",re.I)
def tokens(s):
    s=re.sub(r"([a-z])([A-Z])",r"\1 \2",s)
    s=re.sub(r"([A-Za-z])([0-9])",r"\1 \2",s);s=re.sub(r"([0-9])([A-Za-z])",r"\1 \2",s)
    s=re.sub(r"([A-Z]+)([A-Z][a-z])",r"\1 \2",s)
    s=re.sub(r"\b(?:[A-Za-z]\.){2,}[A-Za-z]?\b",lambda m:m.group().replace(".",""),s)
    return re.findall(r"[\w]+",s.casefold(),re.UNICODE)
def terms(s):return {w for w in tokens(s) if w not in STOP and len(w)>=3}
def phrases(s,n=3):
    t=tokens(s);return {" ".join(t[i:i+n]) for i in range(len(t)-n+1) if sum(w not in STOP and len(w)>=3 for w in t[i:i+n])>=2}
def date_patterns(day):
    d=dt.date.fromisoformat(day)
    return [f"{d.day} {d.strftime('%b')} {d.year}",f"{d.day} {d.strftime('%B')} {d.year}",d.strftime("%d.%m.%Y"),d.strftime("%d-%m-%Y"),d.isoformat(),f"{d.strftime('%B')} {d.day}, {d.year}",f"{d.strftime('%b')} {d.day}, {d.year}"]
def same_date(s,day):
    return any(re.search(r"(?<!\d)"+re.escape(x)+r"(?!\d)",s,re.I) for x in date_patterns(day))
def check_robots(client,url,cache):
    p=urlsplit(url);origin=f"https://{p.hostname}"
    if origin not in cache:
        try:b,_=fetch_bytes(client,origin+"/robots.txt",256*1024)
        except RuntimeError as e:
            if str(e)!="HTTP 404":raise
            # A confirmed absent robots.txt is not a deny directive. Other failures stop.
            b=b"User-agent: *\nDisallow:"
        r=RobotFileParser();r.parse(b.decode("utf-8","replace").splitlines());cache[origin]=r
    if not cache[origin].can_fetch(AGENT_NAME,url):raise RuntimeError("Portal robots disallows retrieval")
def catalog(client,day,cache):
    results=[];coverage=[]
    for name,url in INDEXES:
        try:
            check_robots(client,url,cache)
            b,_=fetch_bytes(client,url);root=html.fromstring(b);found=0
            for a in root.xpath("//a[@href]"):
                title=" ".join(a.text_content().split()); href=a.get("href","")
                if not title or len(title)<12:continue
                link=urljoin(url,href)
                if name=="PIB":
                    m=re.search(r"[?&]PRID=(\d+)",link)
                    if not m or not same_date(a.getparent().text_content(),day):continue
                    # The official PIB mobile-detail publication endpoint is verified to return the
                    # release text directly; the desktop index emits a legacy redirecting link.
                    link=f"https://www.pib.gov.in/PressReleseDetailm.aspx?PRID={m.group(1)}&lang=1&reg=3"
                elif name=="Allahabad High Court":
                    if not same_date(title,day) or not href.lower().endswith(".pdf"):continue
                    link=quote(link,safe=":/?=&%()._-")
                else:
                    if "press release" not in title.lower() or not govt(link):continue
                    # Press release detail is verified to have actual target date below.
                    if link.rstrip("/")==url.rstrip("/"):continue
                if not govt(link):continue
                results.append({"issuer":name,"url":link,"title":title});found+=1
            coverage.append({"platform":"official source catalog","account":name,"status":"queried","detail":f"{found} candidates; source dates checked on document"})
            print(f"OFFICIAL INDEX {name}: {found} candidates",flush=True)
        except Exception as exc:
            coverage.append({"platform":"official source catalog","account":name,"status":"blocked","detail":type(exc).__name__})
            print(f"OFFICIAL INDEX {name}: unavailable ({type(exc).__name__})",flush=True)
        time.sleep(0.5)
    return list({x["url"]:x for x in results}.values()),coverage
def choose_post_source(p):
    t=p["topic"].lower()
    if p.get("account")=="pibindia":return "PIB"
    if "allahabad high court" in t:return "Allahabad High Court"
    if "supreme court" in t:return "Supreme Court"
    return ""
def rank_candidates(p, entries):
    social=p["topic"]; st=terms(social); sp=phrases(social);issuer=choose_post_source(p)
    if not issuer or not LEGAL.search(" ".join(tokens(social))):return []
    rows=[]
    local=[x for x in entries if x["issuer"]==issuer]
    df=Counter(w for x in local for w in terms(x["title"]))
    for x in local:
        overlap=st&terms(x["title"])
        # Rare words identify specific named events better than generic governance vocabulary.
        score=sum(math.log((len(local)+1)/(df[w]+1))+1 for w in overlap)+3*len(sp&phrases(x["title"]))
        if issuer=="Allahabad High Court":score=max(1,score)  # small, exact date-pinned court list
        if score>=1:rows.append((score,x))
    return [x for _,x in sorted(rows,key=lambda z:-z[0])[:3]]
def verify_match(p,entry,doc,day):
    # Confirm scope only, not material claims in social text. Compare full primary text.
    social=p["topic"]; official=doc["text"]; title=entry["title"]; issuer=entry["issuer"]
    if not same_date(official,day):return None
    st=terms(social);dtoks=terms(official);title_terms=terms(title)
    common=st&dtoks; title_common=st&title_terms
    shared=phrases(social)&phrases(official)
    strong=sorted(shared,key=lambda a:(-sum(w not in STOP for w in a.split()),a))
    # Exactly corroborated multiword evidence plus title overlap. Judicial PDFs from
    # date-pinned official High Court listings also require multiple distinctive overlap phrases.
    if issuer=="PIB":
        if not LEGAL.search(title+" "+social):return None
        if not strong or len(common)<3 or not title_common:return None
        if len(title_common)<2 and not any(len(set(x.split())&title_common)>=1 and len(x.split())>=3 for x in strong):return None
        status="consultation" if re.search(r"consultation paper|comments invited",official[:4000],re.I) else "commemoration" if re.search(r"commemorat|national consumer day",title+" "+official[:3000],re.I) else "government_report"
        topic=title.strip()
    elif issuer=="Allahabad High Court":
        if len(common)<10 or len(strong)<2:return None
        # Confirm specific event/subject via unusually distinctive identifiers, not generic case vocabulary.
        distinctive=[x for x in strong if re.search(r"\b(?:up[pp]?sc|public service commission|recruitment|examination|examinations|pcs|apo)\b",x)]
        if not distinctive or not re.search(r"\bappeals?\b.{0,100}\ballowed\b",official[-6000:],re.I):return None
        status="judgment"
        if "public service commission" in shared and {"recruitment","appeals"}<=common:
            phrase="Public service commission recruitment appeals"
        else:return None
        topic=f"{issuer}: {phrase} — {title.replace('Click to download ','')}"
    else:
        if not strong or len(common)<6 or len(title_common)<2:return None
        status="court_statement";topic=title.replace("Press Release: ","")
    ref=re.search(r"[?&]PRID=(\d+)",entry["url"])
    key="official:"+hashlib.sha256(entry["url"].encode()).hexdigest()[:20]
    note="Topic-level match between social caption and original dated public-authority document. Shared phrase: "+strong[0]+". No wider legal claim is certified."
    # Keep one short text fragment; internally retain checksum, and no source text or media copies in reports.
    return {"decision":"confirmed","event_key":key,"topic":topic[:180],"official_url":doc["url"],"official_title":title,
            "official_date":day,"legal_status":status,"evidence_note":note,"evidence_locator":f"{issuer}; "+("release ID "+ref.group(1) if ref else "dated primary document"),
            "reviewer":"Deterministic primary-document topic matching","document_sha256":doc["sha256"]}
def run(data,out):
    day=data["date_ist"];out.mkdir(parents=True,exist_ok=False);write_json(out/"posts.json",data)
    cache={};docs={};reviews={};audit=[]
    print("REAL POSTS:",len(data["posts"]),"date",day,flush=True)
    with httpx.Client(timeout=httpx.Timeout(24,connect=12),follow_redirects=False) as client:
        entries,coverage=catalog(client,day,cache);write_json(out/"official_catalog.json",entries)
        for p in data["posts"]:
            pid=post_id(p["url"]);candidates=rank_candidates(p,entries)
            reviews[pid]={"decision":"pending","reason":"No sufficiently matched date-pinned official document"} 
            if not candidates:
                reviews[pid]["reason"]="No relevant authoritative index match; needs further source review"
                continue
            for cand in candidates:
                url=cand["url"]
                try:
                    if url not in docs:
                        docs[url]=fetch_document(client,url,cache);time.sleep(0.35)
                    doc=docs[url];match=verify_match(p,cand,doc,day);audit.append({"post_id":pid,"url":url,"sha256":doc["sha256"],"matched":bool(match)})
                    if match:
                        reviews[pid]=match;print("PRIMARY SOURCE MATCH",p["account"],"|",match["topic"][:95],flush=True);break
                except Exception as err:
                    audit.append({"post_id":pid,"url":url,"matched":False,"error":type(err).__name__})
                    reviews[pid]["reason"]="Official document could not be read or matched"
        write_json(out/"reviews.json",reviews);write_json(out/"audit.json",audit)
    report=build_report(data["posts"],reviews,day,data["coverage"]+coverage);report["run_mode"]="Actual Meta API capture + live official-index verification (topic-only)"
    write_json(out/"report.json",report);workbook(report,out/"topics.xlsx")
    print("ACTUAL FINAL COUNTS",json.dumps(report["counts"]),flush=True)
    print("EXCEL SAVED",out/"topics.xlsx",flush=True)
    return report
def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument("--date",default=(dt.datetime.now(IST).date()-dt.timedelta(days=1)).isoformat())
    ap.add_argument("--out",required=True);ap.add_argument("--input",help="Previously collected real Meta posts")
    ap.add_argument("--accounts",nargs="+",default=["pibindia","livelaw.in","barandbench"])
    a=ap.parse_args()
    if a.input:
        data=read_json(a.input)
        if not all(x.get("discovery_method")=="authorized_api" for x in data["posts"]):ap.error("Requires real API capture")
    else:
        token=os.getenv("META_ACCESS_TOKEN") or getpass.getpass("Meta token (hidden): ")
        pre=meta_preflight(token)
        if pre["missing_instagram_scopes"] or len(pre["professional_ids"])!=1:ap.error("Token missing required scopes or account is ambiguous")
        print("META AUTH VERIFIED | approved scopes and professional account",flush=True)
        cfg={"graph_version":"v27.0","instagram_professional_id":pre["professional_ids"][0],"instagram_accounts":a.accounts,"facebook_pages":[]}
        data=graph_collect(cfg,a.date,token)
        print("META SOURCE COVERAGE",json.dumps(data["coverage"]),flush=True)
    run(data,Path(a.out))
if __name__=="__main__":main()
