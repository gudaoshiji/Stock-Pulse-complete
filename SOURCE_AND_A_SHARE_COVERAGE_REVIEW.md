# Information source and A-share resolution review

Date: 2026-12-10

Branch: `feature/a-share-intel`

## Findings

### Information-source controls

- The only source supported by the normal security-selection flow is CNINFO (巨潮资讯网): it resolves source-backed securities and then lists their announcements by code, issuer ID, and source column.
- The JuFlow page adapter remains in the backend and its research/tests are preserved. Its public API accepts one pre-supplied article URL and only permits the two validated URL patterns in `backend/app/intel/juflow_adapter.py`; it has no dynamic per-security discovery method. Its single historical sample remains in SQLite but does not make it a live per-security source. The frontend source filter was therefore hidden. Article-level source names remain visible on individual records.
- With a particular security selected, the market control is hidden and the query always uses that candidate's `market` plus full `security_id`. The page count explicitly shows market and exchange. Changing to ordinary keyword search clears a previously selected market and information-type filter.

### Pagination and empty states

The application set the `hidden` attribute correctly, but the base style `#intel-more { display:block }` overrode the browser's default hidden style. Added an explicit hidden rule for the button and the conditionally hidden filters. An empty result now has no visible “加载更多” button; the button remains available only when stored rows or the source reports another page.

## Sampling method

Used 70 securities absent from the current local database before this run. Each sample was checked by code and by the exact company name returned for that code by CNINFO (two throttled `topSearch/query` requests per security). The test compared raw source fields (`code`, `zwjc`, `category`, `orgId`) with the adapter's candidate (`stock_code`, `company_name`, `market`, `exchange`, `security_id`). It did not call the announcement listing or download PDFs. The sample definitions and repeatable script are in `research/a_share_coverage_sample.py`; compact output is in ignored `.run/a-share-coverage/coverage.json`.

Success means that both code and name queries produced the sampled code and the adapter market/exchange matched the board expectation. This measures the selected sample only; it is not a census or proof that every listed security in a board is resolvable.

| Board sample | Count | Code lookup | Name lookup | Both and correct identity |
|---|---:|---:|---:|---:|
| Shanghai main board | 20 | 20/20 | 20/20 | 20/20 (100%) |
| Shenzhen main board | 20 | 20/20 | 20/20 | 20/20 (100%) |
| ChiNext | 10 | 10/10 | 10/10 | 10/10 (100%) |
| STAR Market | 10 | 10/10 | 10/10 | 10/10 (100%) |
| Beijing Stock Exchange | 10 | 10/10 | 10/10 | 10/10 (100%) |
| **Total** | **70** | **70/70** | **70/70** | **70/70 (100%)** |

There were no failed securities in this sample, so there is no failed-code case to compare to CNINFO's original response. Each board was identified through the source-returned code and source category plus the established exchange rules: SSE (`60`/`68`), SZSE (`00`/`30`), and BSE (`92`). For BSE, the source returned category `A股` and codes `920xxx`; the adapter assigned exchange `BSE` and security IDs such as `CN_A:BSE:920000`. The PDF/announcement endpoint was intentionally not called.

Mean time for the paired code/name lookups was about 1.96–2.04 seconds per security, with one peak of 2.45 seconds, under CNINFO's existing one-second request pacing. The source-backed candidate names and organization IDs are included in the ignored sample output for audit; sample code/name definitions are versioned in the script.

## Browser verification

`tests/source_scope_pagination_e2e.py` passed against the local service and actual local database:

- the source selector is hidden;
- selecting `HK:HKEX:02899` hides the market selector, shows “港股 · 港交所”, and returns only the 10 matching local rows;
- request URLs carry `market=HK` and the full market-qualified `security_id`;
- a zero-result keyword query clears the selected security's market/type filters and displays no “加载更多” button;
- no uncaught browser errors.

Screenshots in ignored `.run/actual-source-filter/`:

- `selected-security-market-identity.png`
- `empty-no-more-button.png`
- `browser-results.json`

The live source-filter behavior and underlying adapters remain available for course validation and research. No source or PDF collection was added during coverage sampling; the browser test only used the already populated local sample for Zijin HK.

## Scope and limits

CNINFO returned and the adapter resolved every selected sample. This does not establish full board coverage, complete or continuous market synchronization, PDF extraction quality, or public redistribution rights. The HK listing and other market behavior remain dependent on the source's current index and response. JuFlow remains an explicit-link capture path, not a per-security discovery source.
