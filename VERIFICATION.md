# Actual live verification

**Requested report date:** 24 December 2026 IST  
**Recorded execution:** 25 December 2026 IST  
**Entrypoint:** `record_run.py --date 2026-12-24` invoked `official_match.py` without any fixture input.  
**Result:** exit code 0, elapsed 114.6 seconds; time-condensed real terminal playback 39.8 seconds, 1440×900 H.264.

## Live data and output

| Source | Actual unique Instagram posts |
|---|---:|
| PIB India | 8 |
| LiveLaw | 15 |
| Bar & Bench | 30 |
| Total | 53 |

All three Meta sources returned actual API content. The API reported cursors/page caps, so this is a bounded watchlist sample rather than full account or platform coverage.
Official discovery produced 127 PIB date-linked index rows, four Supreme Court press-release candidates, and one Allahabad High Court order candidate. The agent retrieved candidate official documents and used actual PDF/HTML text and date/evidence matching. Actual outcome: **four confirmed topics, one duplicate merged, 48 held**. Five matched social post observations contributed to four topics. No mocked response was used.

| Verified topic | Primary source |
|---|---|
| Online safety of citizens/consultation | https://www.pib.gov.in/PressReleseDetailm.aspx?PRID=2354876&lang=1&reg=3 |
| 30 years of the PESA Act | https://www.pib.gov.in/PressReleseDetailm.aspx?PRID=2354919&lang=1&reg=3 |
| Consumer protection / digital grievance redressal | https://www.pib.gov.in/PressReleseDetailm.aspx?PRID=2354786&lang=1&reg=3 |
| Allahabad High Court public service commission recruitment appeals | https://www.allahabadhighcourt.in/new/SPLA(A)_1418_2026_24_12_2026.pdf |

This is topic-level corroboration; for example the online-safety initiative is a consultation, not an enacted law. Each Excel verified row has a clickable original social post and a clickable governing authority document. The source-link sheet retains the second UPPSC social link. Excel was reopened using openpyxl and all verified hyperlinks were validated. The terminal capture was checked for redaction and video decode. No third-party messages or publishing occurred.

## Development and tests

- Initial tokens were actually rejected by Meta OAuth #10 owing to missing `instagram_manage_insights`; corrected token passed preflight and real Business Discovery.
- 11 source-only repository tests passed; additional 17 earlier internal regression tests passed. Isolated fixtures in unit tests are not presented as live data.
- Live credentials are intentionally excluded. Raw posts, reports and recordings are delivered privately, not published.
- Facebook third-party Page discovery is not verified. No claims of all-personal-account or platform-wide scanning, legal adjudication accuracy beyond the matched topics, or always-on deployment.

The next production gate is authorized Facebook source access (if required), broader official retrieval with appropriate approvals, renewable credentials, and a successful unattended run on the target company-controlled host before scheduling.

## Operations hardening (25 December 2026)

The original live result above remains unchanged. The next release adds a durable SQLite run journal, single-worker lock, separate live/replay paths, atomic report directories, artifact hashes and recovery, protected credential-file support, bounded catch-up, explicit partial-coverage exit codes, a health command, bounded rate-limit retry, and Linux systemd templates. It does not enable deployment or new Meta scopes.

The new offline regression tests exercise operational invariants (not fabricated live source results). A separate real-capture verification run uses the prior actual 53 Meta observations and retrieves the primary authority documents again. It is explicitly identified as a replay of real observations, not a fresh Meta run.

**Results:** 18/18 local regression tests passed. The actual captured-post rerun fetched live primary documents and reproduced 53 unique observations, four corroborated topics, one merged duplicate and 48 held. Its six report artifact hashes verified; the workbook reopened with eight clickable source links in the verified-topic sheet. The source coverage was bounded, so the new operations runner correctly exited 2 (partial), not 0. A separate copy of that real report was used for an induced journal-interruption recovery check and a deliberate corruption check; recovery restored the partial status and the corrupted report was rejected. The first attempt was recorded as failed because the cloud runtime lacked the declared SOCKS dependency; installing that dependency enabled the successful rerun. systemd calendar syntax validated locally; actual service installation, Facebook ingestion, fresh authenticated Meta run of the new wrapper and external alert delivery remain unverified.

## Direct India official-news extension (25 December 2026 IST)

Actual agent execution for 24 December 2026 used the official eCourts directory (25 High Court entries), NCRB directory (36 legacy state/UT police links, plus documented Ladakh portal = 37 entries), and five central sources. The first broad pass tested 66 source entries; a targeted recheck of four sources added PIB and corrected the court date check. Merging the two actual runs yielded **67 source entries, 25 public indexes retrieved, 42 blocked/unsuitable, five verified dated publications**. Court coverage: 12 of 25 public indexes reached, 13 blocked. Police: 11 of 37 entries reached, 26 blocked/unsuitable. Central: 2 of 5 reached, 3 blocked. No machine-readable target-day links were recognized for most reachable indexes. The merged report contains three Delhi High Court documents, one Allahabad High Court document, and one PIB clarification about the Delhi Police constable examination. Each has an original source hyperlink; the workbook was reopened and all five hyperlinks were counted. This is not exhaustive judgment collection or full law-enforcement coverage.

Blocked/unsuitable results comprise 18 HTTP 503, six read timeouts, four HTTP 403, four HTTP 302, three HTTP 301, two unsuitable citizen-portal links, two HTTP 204, one other runtime policy/error, one HTTP 400 and one HTTP 500. Those are observed access results, not statements about legal permission or site outages for all users. No blocked site was bypassed. All 25 local regression tests passed, including seven new direct-source parsing and scope checks. The timer schedule syntax was validated but no service was installed, and the direct and social collectors have not been deployed as a live daily service.

A separate live ED check for 23 December 2026 found four date-matched public-feed entries, downloaded and validated three actual dated PDF releases (the per-source cap), including prosecution-complaint and property-attachment topics under PMLA. This demonstrates direct enforcement ingestion, but those older releases were not mixed into the 24 December report.

### Daily worker preflight hardening

29/29 offline regression tests passed. An actual archived nationwide report was copied into a staged directory, its source registry, workbook and SHA-256 artifacts verified, and its completed folder recovered. The old four-central-source scope was correctly flagged as outdated, rather than passed as a current complete watchlist. A deliberately damaged copy was rejected. The four new offline control tests cover valid bounded recovery, directory failure, missing manifest and wrong date. The India service now declares SuccessExitStatus=2; actual systemd service activation, external alerts and three daily runs remain pending. No new network observations are asserted by these tests. Original live results and source-scope limits above are unchanged.
