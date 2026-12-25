"""India-only direct official-news discovery; independent of social tokens."""
from __future__ import annotations
import argparse, datetime as dt, hashlib, json, os, re, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urljoin, urlsplit, urlunsplit, quote
import httpx
from lxml import html
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill, Alignment
from agent import IST, safe_host, write_json
from autonomous import fetch_bytes, fetch_document, safe_excel
from official_match import check_robots, same_date

COURTS="https://ecourts.gov.in/ecourts_home/static/highcourts.php"
POLICE="https://www.ncrb.mha.gov.in/state-policecpo-links.html"
CENTRAL=[
 ("Enforcement Directorate","https://enforcementdirectorate.gov.in/media/press-release/"),
 ("National Investigation Agency","https://nia.mha.gov.in/en/press-releases"),
 ("Central Bureau of Investigation","https://www.cbi.gov.in/"),
 ("Ministry of Home Affairs","https://www.mha.gov.in/en/media/press-releases"),
 ("PIB law-enforcement announcements","https://www.pib.gov.in/AllRelease.aspx?lang=1&reg=3"),
]
OVERRIDES={
 "Allahabad High Court":"https://www.allahabadhighcourt.in/",
 "Delhi High Court":"https://www.delhihighcourt.nic.in/web/judgement/fetch-data",
 "National Investigation Agency":"https://nia.mha.gov.in/en/press-releases",
}
NEWS=re.compile(r"\b(?:press releases?|media releases?|latest (?:news|judg(?:e)?ments?|orders?)|judg(?:e)?ments? and orders|news and updates|press notes?)\b", re.I)
COURT_DOC=re.compile(r"\b(?:judg(?:e)?ment|order)\b",re.I)
DATE_FORMATS=("%d/%m/%Y","%d-%m-%Y","%d.%m.%Y","%d %b %Y","%d %B %Y","%Y-%m-%d")
PRIVATE=re.compile(r"login|citizenportal|cctns|fir[-_ ]?search|complaint|missing[-_ ]?person|wanted[-_ ]?person|victim|tender|recruitment|cause[-_ ]?list",re.I)

def clean(s):return " ".join(s.split())
def day_matches(s,day):
    if same_date(s,day):return True
    d=dt.date.fromisoformat(day)
    return any(re.search(r"(?<!\d)"+re.escape(d.strftime(fmt))+r"(?!\d)",s,re.I) for fmt in DATE_FORMATS)
def indian_host(url,allow_court=False):
    h=safe_host(url)
    return bool(h and (h.endswith(".gov.in") or h.endswith(".nic.in") or (allow_court and h in {"allahabadhighcourt.in","www.allahabadhighcourt.in"})))
def https_directory(url,allow_court=False):
    # Only public Indian government hosts listed by official directories; no nonstandard port or credentials.
    p=urlsplit(url)
    if p.scheme not in {"http","https"}:return None
    try:
        if p.port not in (None,80,443) or p.username or p.password:return None
    except ValueError:return None
    u=urlunsplit(("https",p.hostname or "",p.path or "/",p.query,""))
    return u if indian_host(u,allow_court) else None
def host_key(url):return (safe_host(url) or "").removeprefix("www.")
def related(url,base,kind):
    return indian_host(url,kind=="court") and host_key(url)==host_key(base) and not PRIVATE.search(urlsplit(url).path)
def fetch_index(client,url,cache):
    check_robots(client,url,cache)
    b,_=fetch_bytes(client,url);return html.fromstring(b)

def registry():
    sources=[]; notes=[]
    with httpx.Client(timeout=httpx.Timeout(14,connect=8),follow_redirects=False) as c:
        try:
            root=fetch_index(c,COURTS,{})
            for a in root.xpath("//a[@href]"):
                label=clean(a.text_content())
                if "High Court" not in label or label=="High Courts":continue
                original=a.get("href")
                if not original.startswith(("http://","https://")):continue
                url=OVERRIDES.get(label) or https_directory(original,True)
                sources.append({"name":label,"kind":"court","url":url,"directory_url":COURTS})
            notes.append({"source":"eCourts directory","status":"retrieved","count":len(sources),"url":COURTS})
        except Exception as exc:notes.append({"source":"eCourts directory","status":"blocked","count":0,"url":COURTS,"detail":type(exc).__name__})
        try:
            root=fetch_index(c,POLICE,{})
            tables=[t for t in root.xpath("//table") if len(t.xpath(".//tr[td]"))>=5]
            # Current official listing splits state and union territory tables before central organisations.
            for table in tables[:2]:
                for row in table.xpath(".//tr[td]"):
                    cells=row.xpath("./td");links=row.xpath(".//a/@href")
                    if len(cells)<3 or not links:continue
                    label=clean(cells[1].text_content());url=https_directory(links[0])
                    if not label:continue
                    # Directory sometimes points at citizen login, generic state-government pages or old HTTP portals.
                    if url and PRIVATE.search(url):url=None
                    sources.append({"name":label,"kind":"state_police","url":url,"directory_url":POLICE})
            notes.append({"source":"NCRB police directory","status":"retrieved","count":sum(s["kind"]=="state_police" for s in sources),"url":POLICE})
        except Exception as exc:notes.append({"source":"NCRB police directory","status":"blocked","count":0,"url":POLICE,"detail":type(exc).__name__})
    # The NCRB directory predates some jurisdiction changes; explicit independently identified Ladakh public portal.
    if not any("Ladakh" in s["name"] for s in sources):
        sources.append({"name":"Ladakh Police","kind":"state_police","url":"https://police.ladakh.gov.in/","directory_url":"https://citizenportal.hppolice.gov.in/citizen/webListStatesUts.htm"})
    sources += [{"name":name,"kind":"central_enforcement","url":url,"directory_url":url} for name,url in CENTRAL]
    return list({(s["kind"],s["name"]):s for s in sources}.values()),notes

def candidates(root,url,source,day):
    name,kind=source["name"],source["kind"]
    result=[]
    for a in root.xpath("//a[@href]"):
        href=a.get("href")
        if not href or href.startswith(("#","javascript:","mailto:")):continue
        link=quote(urljoin(url,href),safe=":/?=&%()._-~")
        if not related(link,url,kind) or link.rstrip("/")==url.rstrip("/"):continue
        text=clean(a.text_content())
        if not text:continue
        tr=a.xpath("ancestor::tr[1]")
        cells=[clean(x.text_content()) for x in tr[0].xpath("./td")] if tr else []
        # Strict row date for known table formats; never infer date from unrelated navigation/footer.
        if name=="Delhi High Court" and len(cells)>=6 and day_matches(cells[2],day) and "download" in text.lower():
            result.append({"url":link,"topic":f"Delhi High Court judgment: {cells[1]}","source_date":day,"type":"court judgment"})
        elif kind=="court" and COURT_DOC.search(text) and day_matches(text,day) and (link.lower().endswith(".pdf") or "judg" in link.lower()):
            # Date-pinned court publication; no guess about operative outcome.
            result.append({"url":link,"topic":f"{name}: dated judgment/order publication ({urlsplit(link).path.rsplit(chr(47),1)[-1][:70]})","source_date":day,"type":"court publication"})
        elif kind!="court" and len(cells)>=3 and any(day_matches(x,day) and len(x)<35 for x in cells) and (link.lower().endswith(".pdf") or "press-release" in link.lower() or "secure-pdf" in link.lower()):
            # Report official announcement topic, not allegation as adjudicated fact.
            full=clean(" ".join(cells))
            if not re.search(r"press|charge.?sheet|prosecution|arrest|court|attachment|convict|advisory|policy",full,re.I):continue
            result.append({"url":link,"topic":enforcement_topic(name,full),"source_date":day,"type":"agency statement"})
    return list({x["url"]:x for x in result}.values())

def enforcement_topic(name,text):
    patterns=[("prosecution complaint",r"prosecution complaint"),("charge sheet",r"charge.?sheet"),("property attachment",r"attach(?:ed|ment)"),("court outcome announcement",r"convict|sentenc"),("arrest announcement",r"arrest"),("public advisory",r"advisory"),("policy update",r"policy")]
    action=next((label for label,p in patterns if re.search(p,text,re.I)),"official release")
    statutes=[x for x in ("PMLA","FEMA","FEOA","BNS","BNSS","UAPA","NDPS") if re.search(r"\b"+x+r"\b",text,re.I)]
    return f"{name}: {action}"+(" ("+", ".join(statutes)+")" if statutes else "")

def ed_public_entries(client,root,cache,day):
    # Public front-end's own release feed, only if advertised in current page and robots allows.
    endpoint="/umbraco/backoffice/api/PressReleaseApi/GetPublic"
    if not any(endpoint in x.text_content() for x in root.xpath("//script[not(@src)]")):
        raise RuntimeError("Public release feed not advertised")
    url="https://enforcementdirectorate.gov.in"+endpoint+"?language=en"
    check_robots(client,url,cache)
    raw,_=fetch_bytes(client,url,4_000_000)
    data=json.loads(raw)
    if not isinstance(data,list):raise ValueError("Invalid public release feed")
    result=[]
    for item in data:
        if not isinstance(item,dict):continue
        date=item.get("ReleaseDate","")
        if not isinstance(date,str) or date[:10]!=day:continue
        link=quote(urljoin(url,str(item.get("PdfUrl",""))),safe=":/?=&%()._-~")
        if not related(link,url,"central_enforcement") or not link.lower().endswith(".pdf"):continue
        result.append({"url":link,"topic":enforcement_topic("Enforcement Directorate",str(item.get("Description",""))),"source_date":day,"type":"agency statement"})
    return list({x["url"]:x for x in result}.values())

def pib_enforcement(root,url,day):
    entries=[]
    for a in root.xpath("//a[@href]"):
        title=clean(a.text_content())
        match=re.search(r"[?&]PRID=(\d+)",a.get("href",""))
        if not match or not day_matches(a.getparent().text_content(),day):continue
        if not re.search(r"\b(?:police|law enforcement|cybercrime|home affairs|criminal justice|investigation|forensic|prison|narcotics|enforcement directorate|border security|national investigation agency)\b",title,re.I):continue
        link=f"https://www.pib.gov.in/PressReleseDetailm.aspx?PRID={match.group(1)}&lang=1&reg=3"
        entries.append({"url":link,"topic":"PIB: "+title[:160],"source_date":day,"type":"government announcement"})
    return list({x["url"]:x for x in entries}.values())

def scan(source,day,limit):
    name,kind,url=source["name"],source["kind"],source["url"]
    cov={**source,"status":"not_scanned","index_candidates":0,"verified_items":0,"detail":""};rows=[]
    if not url:
        cov["detail"]="Directory link unsuitable for public news; approved source needed";return cov,rows
    cache={}
    with httpx.Client(timeout=httpx.Timeout(12,connect=7),follow_redirects=False) as c:
        try:
            root=fetch_index(c,url,cache)
            entries=candidates(root,url,source,day)
            if name=="Enforcement Directorate":entries=ed_public_entries(c,root,cache,day)
            if name=="PIB law-enforcement announcements":entries=pib_enforcement(root,url,day)
            # Only one explicit same-authority news/judgments link, never a general site crawler.
            if not entries and name not in {"Delhi High Court","Enforcement Directorate","National Investigation Agency","PIB law-enforcement announcements"}:
                for a in root.xpath("//a[@href]"):
                    text=clean(a.text_content());link=urljoin(url,a.get("href"))
                    if NEWS.search(text) and related(link,url,kind) and not PRIVATE.search(text) and link.rstrip("/")!=url.rstrip("/"):
                        time.sleep(.7);page=fetch_index(c,link,cache);entries=candidates(page,link,source,day);break
            cov["index_candidates"]=len(entries)
            cov["capped_candidates"]=max(0,len(entries)-limit)
            cov["attempted_documents"]=min(len(entries),limit)
            cov["status"]="partial_index_only" if not entries else "partial_bounded"
            cov["detail"]="No target-date document links recognized; not proof there is no news" if not entries else f"Bounded index scan; document cap {limit}"
            for entry in entries[:limit]:
                try:
                    time.sleep(.7)
                    check_robots(c,entry["url"],cache)
                    doc=fetch_document(c,entry["url"],cache)
                    if not day_matches(doc["text"] if kind=="court" else doc["text"][:8000],day):
                        continue
                    rows.append({**entry,"issuer":name,"kind":kind,"sha256":doc["sha256"],
                        "status":"Official index date matched; date text found in document. Decision date and merits not independently established.",
                        "index_date":day,"date_evidence":"Date-pinned index and date occurrence in original document; not necessarily decision date",
                        "reference":doc["url"]})
                except Exception:continue
            cov["verified_items"]=len(rows)
            cov["unverified_attempted"]=cov["attempted_documents"]-len(rows)
        except Exception as exc:
            cov["status"]="blocked";cov["detail"]=type(exc).__name__+" "+(str(exc) if re.fullmatch(r"HTTP \d{3}",str(exc)) else "")
    return cov,rows

def excel(report,path):
    w=Workbook();s=w.active;s.title="Summary"
    s.append(["OMILOS | INDIA OFFICIAL NEWS",report["date_ist"]]);s.append(["Coverage","Bounded public-index checks, not exhaustive"] )
    for k,v in report["counts"].items():s.append([k,v])
    topics=w.create_sheet("Official topics");topics.append(["Date IST","Authority","Category","Topic","Official source","Verification"])
    for t in report["topics"]:
        topics.append([t["source_date"],t["issuer"],t["type"],safe_excel(t["topic"]),"Open original",t["status"]])
        topics.cell(topics.max_row,5).hyperlink=t["reference"];topics.cell(topics.max_row,5).style="Hyperlink"
    coverage=w.create_sheet("Source coverage");coverage.append(["Authority","Category","Status","Candidate links","Verified","Details","Official source"])
    for r in report["coverage"]:
        coverage.append([safe_excel(r["name"]),r["kind"],r["status"],r["index_candidates"],r["verified_items"],r["detail"],"Open index" if r["url"] else ""])
        if r["url"]:coverage.cell(coverage.max_row,7).hyperlink=r["url"];coverage.cell(coverage.max_row,7).style="Hyperlink"
    for sheet,widths in [(s,[43,72]),(topics,[17,34,23,66,22,75]),(coverage,[42,22,27,21,16,75,24])]:
        sheet.freeze_panes="A2";sheet.sheet_view.showGridLines=False
        for cell in sheet[1]:cell.fill=PatternFill("solid",fgColor="132B40");cell.font=Font(color="FFFFFF",bold=True)
        for col,width in zip("ABCDEFG",widths):sheet.column_dimensions[col].width=width
        if sheet.max_row>1:sheet.auto_filter.ref=sheet.dimensions
    w.save(path);load_workbook(path).close()

def summarize(day,all_cov,all_topics,registry_notes):
    seen=set();topics=[]
    for t in all_topics:
        if t["sha256"] not in seen:topics.append(t);seen.add(t["sha256"])
    counts={"court_registry_entries":sum(s["kind"]=="court" for s in all_cov),"state_police_directory_entries":sum(s["kind"]=="state_police" for s in all_cov),"central_sources":sum(s["kind"]=="central_enforcement" for s in all_cov),"public_index_retrieved":sum(r["status"].startswith("partial") for r in all_cov),"blocked_or_unsuitable":sum(not r["status"].startswith("partial") for r in all_cov),"verified_publications":len(topics)}
    return {"date_ist":day,"counts":counts,"topics":topics,"coverage":all_cov,"directory_checks":registry_notes}

def merge_reports(paths,day):
    # Combine actual run reports; last observation for a source controls coverage.
    latest={};topics={};notes={}
    for path in paths:
        data=json.loads(Path(path).read_text())
        if data["date_ist"]!=day:raise ValueError("Mixed dates cannot be merged")
        for row in data["coverage"]:
            latest[(row["kind"],row["name"])]=row
        for row in data["topics"]:
            if row["source_date"]!=day or not indian_host(row["reference"],row["kind"]=="court"):
                raise ValueError("Invalid publication in input report")
            topics[row["sha256"]]=row
        for row in data["directory_checks"]:notes[row["source"]]=row
    report=summarize(day,list(latest.values()),list(topics.values()),list(notes.values()))
    report["merged_from"]=[str(Path(x).name) for x in paths]
    return report

def main():
    os.umask(0o077)
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--date",default=(dt.datetime.now(IST).date()-dt.timedelta(days=1)).isoformat());p.add_argument("--out",required=True)
    p.add_argument("--documents-per-source",type=int,choices=range(1,11),default=3)
    p.add_argument("--only",nargs="+",help="Exact source names from official registry, for diagnostic runs")
    p.add_argument("--merge-reports",nargs="+",help="Combine existing actual same-date report JSON files without network requests")
    a=p.parse_args();day=dt.date.fromisoformat(a.date)
    if day>=dt.datetime.now(IST).date():p.error("Choose a completed IST date")
    out=Path(a.out);out.mkdir(parents=True,exist_ok=False)
    if a.merge_reports:
        report=merge_reports(a.merge_reports,a.date);write_json(out/"report.json",report);excel(report,out/"official-news.xlsx");print("MERGED REAL RUN COUNTS",json.dumps(report["counts"]));return 2
    sources,registry_notes=registry()
    if a.only:
        missing=set(a.only)-{s["name"] for s in sources}
        if missing:p.error("Unknown source name(s): "+", ".join(sorted(missing)))
        sources=[s for s in sources if s["name"] in a.only]
    write_json(out/"source_registry.json",{"sources":sources,"directory_checks":registry_notes})
    print("REGISTRY",json.dumps(registry_notes),flush=True)
    all_cov=[];all_topics=[]
    with ThreadPoolExecutor(max_workers=4) as pool:
        for cov,rows in pool.map(lambda s:scan(s,a.date,a.documents_per_source),sources):
            all_cov.append(cov);all_topics.extend(rows)
            print(cov["name"],cov["status"],cov["index_candidates"],cov["verified_items"],flush=True)
    report=summarize(a.date,all_cov,all_topics,registry_notes)
    write_json(out/"report.json",report);excel(report,out/"official-news.xlsx")
    print("ACTUAL COUNTS",json.dumps(report["counts"]),flush=True)
    return 2 # bounded sources and incomplete news coverage by design
if __name__=="__main__":raise SystemExit(main())
