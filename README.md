# Omilos Agent 2 | LegalSnaps legal-topic intelligence

A **real**, read-only automation for discovering Indian legal-news topics from eligible public Instagram professional accounts, corroborating topics against original public-authority documents, and producing a professionally formatted Excel workbook. No hardcoded mock posts, no automated publishing of blogs/snaps, no passwords or tokens in source.

## What is working

- Meta Graph API Business Discovery: eligible, configured public professional-account watchlist.
- Date-scoped collection in Asia/Kolkata; normalized post permalinks and duplicate detection.
- Public official-source discovery: the actual PIB release index, Supreme Court press-release index, and Allahabad High Court date-pinned order index.
- Bounded primary-document fetching and conservative topic-level matching. Original HTML/PDF text, document date, distinctive shared terminology and relevant official source must agree; otherwise the candidate stays held.
- Excel output with a run summary, verified topics, clickable social and official source links, held candidates and coverage. All official fetches are logged with SHA-256 in the private run audit.
- A recorded terminal-run command: capture actual subprocess output and render a silent, time-condensed MP4. The token is hidden and excluded from the recording.

**Scope:** This is a one-day Instagram pilot, not a crawler of every public profile on Meta. All-source visibility is not provided by Business Discovery. The included Facebook Page adapter requires separately approved Page Public Content Access and has not passed an authenticated third-party source test. No scheduled deployment is activated. Topic corroboration is not comprehensive legal fact checking or legal advice; an editor reviews any future article.

## Architecture

```
Meta Graph API → dated social candidates → official public indexes → actual official HTML/PDF
→ conservative topic corroboration / hold queue → deduplication → Excel + audit JSON
```

`official_match.py` is the one-command **key-minimal** verified entry point: it uses the approved Meta token and live public official indexes, with no paid search or AI/model API needed. It matches the supported topic; it intentionally holds captions that require a more extensive legal review. For broader semantic review, `autonomous.py` supports an approved search API and an authorized OpenAI-compatible review provider with source-text anchoring; this optional path is not claimed live-tested.

## Setup

Python 3.11 or newer, and FFmpeg on PATH only for recording.

```sh
git clone https://github.com/gokul77898/omilos-Agent-2.git
cd omilos-Agent-2
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
```

Meta requirements:

1. A Meta developer app with Instagram API using Facebook Login/Business Discovery.
2. A connected Instagram Business or Creator account with the appropriate admin/developer authorization.
3. Read permissions `instagram_basic`, `instagram_manage_insights`, `pages_read_engagement` and `pages_show_list`. Depending on how your Page role was granted, Meta may require additional scopes; request only the necessary approved permissions.
4. Valid user access token. Use the hidden prompt for testing or a secret manager/environment variable for production. Never commit, print, message, or record a token.

Official docs: [Meta Business Discovery](https://developers.facebook.com/documentation/instagram-platform/instagram-graph-api/reference/ig-user/business_discovery), [setup](https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-facebook-login/get-started), [Graph API Explorer](https://developers.facebook.com/tools/explorer/), [Facebook Page feed permission requirements](https://developers.facebook.com/docs/graph-api/reference/page/feed/).

Check the token without scanning:

```sh
python meta_check.py
```

Run the real agent (default: previous completed IST day):

```sh
python official_match.py --date 2026-12-24 \
    --accounts pibindia livelaw.in barandbench \
    --out runs/2026-12-24
```

When no date is supplied, the previous completed day is calculated in IST. Each output directory must be new so an existing evidence record cannot be silently overwritten. The token is requested in a hidden prompt. The default watchlist can be expanded with eligible, approved accounts; the current pagination and official source coverage are reported, not assumed complete.

### Record a real run

```sh
python record_run.py --date 2026-12-24 \
    --out runs/2026-12-24-recorded \
    --recording runs/2026-12-24-terminal
```

This executes the same actual live agent and records its stdout timestamps. It exports a JSON event log and a silent MP4 of the **real terminal output**, with long network waiting periods condensed. It is not a simulation or a graphical browser capture.

### Outputs

| File | Content |
|---|---|
| posts.json | Actual normalized API observations and coverage |
| official_catalog.json | Actual date-filtered primary source discovery |
| reviews.json | Corroboration and withholding decisions |
| audit.json | Official URL, downloaded document SHA and match result |
| report.json | Deduplicated topic report, held queue and coverage |
| topics.xlsx | Professional, clickable Excel topic list |
| terminal.json / terminal.mp4 | Actual CLI run recording, if requested |

Run outputs, credentials and raw social content are excluded from this public repository. The report does not automatically send email or publish articles.

## Tests and failure behavior

`tests/test_core.py` exercises deterministic safety and formatting behavior with isolated test inputs; it is **not** used as the production data source. Live verification results are separate in VERIFICATION.md.

- Expired/incorrectly scoped token fails preflight; no mock data substitutes for denied API responses.
- Only approved account identifiers are used; no private DMs, comments, publishing or access-control workaround.
- Bounded Graph requests, timeout, retry for selected network/5xx failures, and explicit coverage caps. The Instagram API does not guarantee all public profiles or posts.
- Official matching restricts URLs to public-authority domains, checks robots policy, uses bounded downloads and rejects unrelated, unreadable or uncorroborated texts. A missing robots file (404) is distinguished from a denial; other errors stop. No private data access.
- All held topics must be reviewed before any downstream publishing. Conflicting duplicates are not silently accepted.
- Spreadsheet formulas are neutralized; URL links are opened from valid official/social domains only.

## Deployment

This is a working one-time mode, not a running 24/7 service. Before scheduling, arrange approved Meta permissions for any additional source, long-lived authorization and expiration monitoring, protected secrets, a company-approved always-on host, logs/alerting, persistent date-based output storage, coverage thresholds and an editorial approval gate. Facebook remains limited until its read permissions and actual page-level discovery are validated.

Optional semantic pipeline: see `autonomous.py --help`. It requires explicitly authorized Brave search and model provider credentials and budget. It retrieves candidate official references, fetches original texts, checks exact evidence anchors and status, and holds anything unsupported. It was not invoked with paid APIs in this live Instagram demonstration.

## Operations v2 — production hardening

The operational entry point keeps a durable private SQLite history, prevents overlapping jobs, preserves failed attempts, writes reports into unique staging folders, checks the Excel output, and commits each finished report with SHA-256 checksums. A restart recovers a committed report whose hashes match, and marks unfinished runs interrupted instead of pretending they succeeded. The bounded daily catch-up checks the last three completed IST days, newest first. Failed attempts are limited to three per day unless an operator explicitly retries. Partial runs stay visible and require review; a partial run is not full platform coverage. Historic indexes may no longer expose older releases, so catch-up is best effort.

```sh
cp deploy/config.production.example.json config.json
# Store a rotated token in a private secret file, using a secure editor or secret manager.
# Set permissions 0600; do not paste it into commands, logs, or commits.
export META_TOKEN_FILE=/path/to/private/meta_token
python operations.py --config config.json run
python operations.py --config config.json due --lookback 3
python operations.py status
python operations.py health
# Explicit operator retry after correcting authorization or coverage issues:
python operations.py --config config.json run --date 2026-12-24 --retry-partial
```

Exit codes: 0 configured checks reported successful (not a claim of platform coverage); 1 failed/missing or damaged report; 2 partial coverage; 3 worker lock held. The health command checks yesterday's LIVE run and report hashes; a replay never satisfies this check. All sources and counts remain visible in each workbook. No automatic emailing, social publishing or external messaging is enabled.

### Linux always-on deployment (not yet installed)

Requires an approved Linux host with systemd supporting LoadCredential and timezone calendar syntax, Python 3.11+, restricted service user, network access to authorized sources and sufficient persistent disk. Review the supplied units before activation. Example administrator setup (no cloud resources are provisioned by these commands):

```sh
sudo useradd --system --no-create-home --shell /usr/sbin/nologin omilos
# Install the reviewed checkout and its .venv in /opt/omilos-agent2.
sudo install -d -m 0750 -o root -g omilos /etc/omilos-agent2
sudo install -m 0640 -o root -g omilos deploy/config.production.example.json /etc/omilos-agent2/config.json
# Provision /etc/omilos-agent2/meta_token via your secret manager as root:root 0600.
sudo install -m 0644 deploy/omilos-agent2.service deploy/omilos-agent2.timer /etc/systemd/system/
sudo systemctl daemon-reload
# First run and check the real status BEFORE enabling unattended operation.
sudo systemctl start omilos-agent2.service
sudo journalctl -u omilos-agent2.service -n 100 --no-pager
sudo systemctl status omilos-agent2.service
# Enable ONLY after approval and successful host validation:
sudo systemctl enable --now omilos-agent2.timer
systemctl list-timers omilos-agent2.timer
```

The timer is scheduled for 07:00 IST plus bounded jitter and persists across restart. Credentials are scoped to the service process; reports and SQLite history are under /var/lib/omilos-agent2. Integrate journal/exit code monitoring with your approved alerting system. Back up and define retention for private output; no reports or credentials belong in GitHub.

### Remaining production gates

- Approved third-party Facebook Page Public Content Access, Page IDs, and a successful real authenticated Facebook run. Turning on a config flag cannot grant access.
- Confirm the complete intended Instagram watchlist and pagination/coverage requirements; no unrestricted Meta-wide scanning.
- Provision a new least-privilege long-lived Meta token and monitor its expiry. Rotation must use an approved credential provider or operator workflow; this release does not claim automatic refresh or store app secrets.
- Company-approved persistent host, operational monitoring destination, approved retention/backup policy, and several successful unattended daily runs. Test real source drift, authorization expiry and failure handling before declaring production readiness.
- Expand authoritative coverage and any optional paid semantic review only with approved access and budget. Human review remains required before downstream publication.

## India-only official court and law-enforcement news

This additional collector is part of Omilos Agent 2, independently executable even when Meta credentials expire. It retrieves the current official [eCourts High Court directory](https://ecourts.gov.in/ecourts_home/static/highcourts.php) and [NCRB state police directory](https://www.ncrb.mha.gov.in/state-policecpo-links.html), scans permitted public Indian-authority indexes and follows date-matched official-document links. A separate set covers ED, NIA, CBI, MHA and PIB enforcement announcements. No AI or additional API key is required.

```sh
python india_news.py --date 2026-12-24 --out runs/india-news-2026-12-24
# Diagnostic run on named sources:
python india_news.py --date 2026-12-24 --out runs/india-diagnostic --only "Delhi High Court" "Enforcement Directorate"
# Daily mode (previous completed IST day):
python india_daily.py --root runs/india-daily
```

Output includes source_registry.json, report.json and official-news.xlsx (summary, direct official topics, complete source-by-source coverage). Separate actual run reports for the same day can be combined using `--merge-reports PATH PATH`; the report retains per-source coverage and deduplicates document SHA-256. Direct publications need no social post; the earlier social verification pipeline remains unchanged.

The collector recognizes explicitly dated judgment links, the Delhi High Court judgment table, ED's public release feed when advertised on its visible public page and allowed by robots, and relevant PIB release links. It checks the original document and date before including a topic, not just the index headline. Court rows identify a publication/case, not an automated legal holding. Agency releases are attributed statements, not independent evidence of guilt. Public source reports never collect private police records, FIR searches, citizen accounts or CAPTCHA-protected data. Concurrency is limited to four authorities and document downloads are paced and capped (default three per source); no access-control or robots bypass and no redirects are automatically followed.

**Limitations:** Official directories do not equal working endpoints. NCRB's directory contains older administrative entries, including separate Daman/Dadra links; a Ladakh portal is added from an official police directory. The 37 police entries are not 37 current jurisdictions. Some sites expose no machine-readable dated links, need dedicated adapters, redirect or reject access. Missing dates or blocked portals are reported as gaps; no claim of comprehensive coverage. Exit 2 denotes bounded/partial coverage. Before enabling daily operation, review the report, establish approved source access and expand parsers for unsupported sites.

Optional Linux service/timer templates `deploy/omilos-india-news.service` and `deploy/omilos-india-news.timer` use the same reviewed repository/venv and restricted service user, writing private date-based reports at 07:15 IST. Install and manually test the service before enabling the timer; keep it separate from the token-dependent social job so public-source collection can continue independently. No service has been activated in this demonstration.

### Daily India job preflight hardening

The daily worker now checks a bounded three-day IST window, defaults to at most three attempts per date, retains incomplete attempts, verifies the source manifest, date, workbook, topic/link counts and SHA-256 for all three artifacts, and atomically commits a completed report. A staged report can recover after interruption only when its hashes match. A prior valid bounded full-watchlist run is skipped; a corrupt, missing, directory-failed or incomplete-watchlist report is retried within the attempt limit. Older indexes may no longer expose the requested day, so catch-up is best effort.

```sh
python india_daily.py --root runs/india-daily --lookback 3
python india_daily.py --root runs/india-daily --health
python india_daily.py --root runs/india-daily --date 2026-12-24 --retry
```

Exit 2 is accepted by the India systemd service as an intentionally bounded report, with a separate coverage warning in its journal; exit 1 indicates operational failure (including directory/scope failure, unavailable indexes or invalid output), exit 3 means another worker holds the lock. No external alert destination or timer has been installed. An original document containing a date from a dated index does not independently establish the judicial decision date or holding; downstream editorial review remains required. The report separately records capped, attempted and unverified document counts. Before unattended deployment, verify three daily runs including one recovery on the approved host.
