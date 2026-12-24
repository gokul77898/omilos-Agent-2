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
