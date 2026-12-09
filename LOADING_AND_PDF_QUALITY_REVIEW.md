# Loading state and PDF quality review

Review date: 2026-12-10

Branch: `feature/a-share-intel`

Base commit: `dee9e3e`

This review covers only the asynchronous loading behavior and damaged PDF text handling requested for the current version. It does not add a data source or change the page design.

## Findings and changes

### Asynchronous loading

- Security lookup and information retrieval now show their busy state in the top search button (`正在搜索…` / `正在获取…`) with a spinner. Search-triggered quote loading no longer puts a separate “fetching” notice in the upper-left notice area.
- If there are no rows yet, the feed and detail area use skeletons while the request is active. The empty message is rendered only after the matching request completes. Existing rows remain visible during refresh.
- `requestSeq` is checked after each asynchronous list/fetch response. A result from an earlier selected security cannot replace the current selection. The browser check rapidly switched from delayed HK `01398` to SSE `601988`; the final list remained `CN_A:SSE:601988`.
- Screenshots: [initial skeleton and button state](.run/actual-icbc-quality/initial-skeleton.png), [rapid security switch](.run/actual-icbc-quality/rapid-switch-601988-final.png).

### PDF quality failure: ICBC HK `01398`

The failure was in the old quality gate, before classification. It only rejected a high ratio of replacement characters or control characters. The extracted PDF text had **0 replacement characters and 0 disallowed control characters**, so it passed despite local damage.

The pre-change database held 69,317 extracted characters and 66,744 cleaned characters for “海外监管公告”. The text included **52 unassigned Unicode code points** and **23 unrelated script groups** (130 letters outside the expected Chinese/Latin/Japanese/Korean/Bopomofo scripts). A corrupted sequence was normalized as a body keyword; the record consequently received an `artificial_intelligence` industry candidate with `basis=dictionary_mention` and `field=clean_content`, although the title contains no such topic.

The quality report now records unassigned/surrogate code points, private-use glyphs, format controls, invalid controls, replacement characters, unexpected script mixtures, and repeated Han glyphs. It uses absolute and relative thresholds together so an isolated unusual character does not automatically reject a document. It does not reject non-Chinese text wholesale.

For low-quality documents, the pipeline now leaves `clean_content` empty and calls classification without body text. Migration removes only labels supported by the damaged clean body, preserving title/security-derived candidates and the security identity. Body search and the body-keyword component of relevance scoring read `clean_content`, so a low-quality body contributes neither matches nor score; title, security identity, and valid publication time can still contribute. The original extraction remains in the local SQLite database for diagnostics, but the query API redacts it from the browser response and exposes `raw_content_available=true`. Headline, timestamp, source, PDF link, and market-qualified security identity remain available.

For the ICBC record, schema migration changed `parse_status` from `extracted` to `low_quality`; the extracted 69,317-character source remains stored locally, the cleaned body is empty, the false AI label is absent, and searching that security's body for “人工智能” returns zero matches. The screenshot is [ICBC detail after the fix](.run/actual-icbc-quality/icbc-01398-after.png); the earlier state is [the before screenshot](.run/actual-before-loading-quality/icbc01398-before.png).

## Sample checks

| Sample set | Result |
|---|---|
| 47 records already marked low quality in the pre-change database | All 47 remain marked low quality. The source extraction was not overwritten. |
| Previously documented 27-record low-quality sample | Checked by stable row/source identity: 27/27 retained the same raw extraction, remain `low_quality`, and have empty cleaned text. |
| Previously accepted but newly detected damaged records | 13 legacy rows were reclassified during schema-v3 backfill: IDs 91, 94, 95, 96, 162, 168, 172, 174, 180, 181, 189, 190, 191. This includes the target ICBC row 162. |
| Real simplified-Chinese disclosure, row 122 | `extracted`; quality recheck passed; 4,753 raw and cleaned characters. |
| Real Hong Kong bilingual/Traditional-Chinese disclosure, row 186 | `extracted`; quality recheck passed; 5,188 raw and 4,992 cleaned characters. |
| Real English disclosure, row 133 | `extracted`; quality recheck passed; 328,152 raw and cleaned characters. |
| Direct text checks | Normal simplified Chinese, Traditional Chinese with amounts/risk wording, and English all remain `extracted`. Mixed unrelated scripts are rejected. |

The current local test database has 211 documents: 142 `extracted`, 64 `low_quality`, 4 `empty_text`, and 1 `resource_limit:pdf_pages`. Relative to the saved pre-quality database (191 documents), the added 20 records came from the limited loading-state browser validation for SSE `601988` and `601288`; they are local-only and ignored by Git. The 64 low-quality records consist of 47 previously flagged, 13 newly reclassified legacy rows, and 4 low-quality records in that limited validation batch.

## Verification

- `python -m pytest -q`: **57 passed**, one upstream Starlette deprecation warning.
- `python tests/intel_ui_states.py .run/cp3/20261207T145151735070Z`: passed all 7 browser checks, including empty-search behavior, exact security identity, failure/retry, Mock quote independence, responsive layout, and unchanged hero/market pixels; no external source requests and no page errors.
- `python tests/intel_icbc_quality_e2e.py`: passed in Chromium against the running local service and actual local database. It verified `HK:HKEX:01398`, the retained title/time/PDF link, low-quality status, redacted raw body, empty clean body, removal of the false AI label, and zero body-keyword results; no page errors.
- `node --check frontend/src/app.js` and `node --check frontend/src/intel.js`: passed.
- `git diff --check`: passed.
- SQLite `PRAGMA integrity_check`: `ok`.

## Database and data handling

Before migration, the playable database was copied to `.run/manual-play-market-v2/stock_intel.sqlite3.pre-loading-quality-20261209.bak`; that backup remains intact. The original PDF text was not deleted from SQLite. The screenshot directory and local database are ignored by Git, and neither is included in the code commit.

The checks used the existing CNINFO adapter and small local test queries only. No new source, broad collection, server deployment, or remote publication was performed.

## Remaining limits

Text quality heuristics identify suspicious extraction patterns; they cannot prove that every remaining character is semantically correct. Some intact documents with unusual technical symbols may still need manual review. Low-quality originals are intentionally unavailable in browser responses; users must open the source PDF, while authorized local diagnostics can inspect the SQLite copy.
