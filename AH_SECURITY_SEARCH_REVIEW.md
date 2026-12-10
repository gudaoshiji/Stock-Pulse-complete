# A/H security search verification

Date: 2026-12-10

Branch base: `274b84a`

Scope: CNINFO securities search, Hong Kong code normalization, A/H issuer candidates, and the information-type filter on security changes.

## Findings

The data source does cover the Zijin and BYD Hong Kong listings. The observed failure was in local matching:

1. CNINFO's security index returns simplified company names. A traditional-name query such as `紫金礦業` returned no source row when sent verbatim.
2. Four-digit `2899` was not padded as a possible Hong Kong code unless the user explicitly supplied `.HK`. The source returned both the H-share `02899` and mainland `002899`; the adapter discarded both because neither equaled `2899`.
3. BYD's A share name is `比亚迪` while its H share name is `比亚迪股份`. The old exact-name narrowing kept only `002594`, despite CNINFO returning the H line `01211` under the same issuer `orgId`.
4. Selecting a security already resets `intel-scope` to `stock`; it also sets the market from the selected candidate. This behavior was verified in the browser and required no code change.

## Minimal changes

- Added a general, data-source-independent character fold for common traditional company-name characters. It normalizes the search text, not a list of securities; candidates still come only from the live CNINFO response.
- Exact company-name matches now retain all A/H candidates sharing the matched CNINFO issuer ID, while excluding similarly named but different issuers (for example BYD Electronic).
- Short numeric codes are matched against both five-digit HK and six-digit mainland zero-padded forms. If both are present, the UI displays both candidates and requires an explicit market/security choice.
- No source, collection range, announcement content, or database schema changed.

## Real CNINFO requests

These five live source queries were run after the change:

| Input | CNINFO-backed candidates |
|---|---|
| `紫金矿业` | `601899` SSE and `02899` HKEX |
| `紫金礦業` | `601899` SSE and `02899` HKEX |
| `02899` | `02899` HKEX |
| `2899` | `002899` SZSE and `02899` HKEX; intentionally ambiguous |
| `02899.HK` | `02899` HKEX |

CNINFO returned Zijin A/H rows with issuer ID `9900004143`. Resolving `02899.HK` used `HKEX` identity `HK:HKEX:02899` and the `hke` announcement column. Its 180-day source query returned 78 records; the browser acquisition fetched one page of 10, stored 10 new rows and 0 duplicates. Seven PDFs were marked low quality by the existing PDF-quality rules (not source or transport failures); three had extracted text. The source response and announcement metadata were present.

BYD's simplified-name query returned `002594` SZSE and `01211` HKEX with issuer ID `gshk0001211`; the similarly named BYD Electronic line `00285` has a different issuer ID and was excluded from the exact-issuer candidate group. Separate 365-day source checks returned 108 A-share and 112 H-share announcements. The HK-share browser fetch stored 10 new rows, 0 duplicates; five PDFs were marked low quality and five had extracted text. No low-quality text was presented as valid body content.

## HKEX comparison

The HKEX official title-search autocomplete returned stock ID `6898`, code `02899`, name `紫金礦業`. The official title-search page, filtered to that stock ID, returned 3,453 records over its default all-history range. Its latest entries on 2026-12-09 included the next-day disclosure return and the H-share registration-suspension announcement. CNINFO's 365-day query returned 221 entries; the same two latest titles and dates were present. The totals are not directly comparable because the HKEX query was all-history and CNINFO was explicitly limited to one year. This verifies source coverage for current records without implying the two sources have equal history or completeness.

Official records were checked at:

- HKEX stock search: `https://www1.hkexnews.hk/search/partial.do?lang=ZH&type=A&name=02899&market=SEHK&callback=callback`
- HKEX announcement search: `https://www1.hkexnews.hk/search/titlesearch.xhtml?lang=zh&stockId=6898`

## Browser and regression results

`tests/zijin_byd_search_e2e.py` used the running local service and real CNINFO responses. It passed four checks: all five Zijin spellings/codes, BYD A/H candidate retention, retrieval of the selected Zijin H-share feed with exact HK security identity, and resetting a deliberately changed `industry` filter to `stock` when selecting BYD H. There were no browser page errors.

Screenshots and machine-readable results are retained locally under the ignored `.run/ah-security-search/` directory:

- `zijin-hk-results.png`
- `byd-hk-filter-reset.png`
- `results.json`

The source is not fully clean or complete: in these small first pages, 7/10 Zijin H-share and 5/10 BYD H-share PDF extractions were withheld as low quality. They remain visible as announcement metadata with their original PDF links. The local matching fix does not claim to repair those PDF extraction cases or guarantee that CNINFO includes every HKEX publication. The built-in character fold covers common company-name characters used by the tested names; it is not a complete Traditional-to-Simplified dictionary.
