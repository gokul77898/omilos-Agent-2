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
