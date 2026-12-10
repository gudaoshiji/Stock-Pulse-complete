# Search and module-state regression review

Date: 2026-12-10
Branch: `feature/a-share-intel`

## Root cause

After the CNINFO security picker identified a real security, `chooseSecurity()` emitted the outside-information selection and also called the market loader. The market loader always queried the Mock stock catalog first. A valid CNINFO security absent from that catalog then received HTTP 404 from the quote/history endpoints. The loader displayed a “行情未接入” card, but also sent the same quote failure to the global search notice, making successful security recognition look like a failed search. The previous successful quote could remain mounted behind that notice.

The search box also displays a selected security as `公司名称 代码`. Submitting that unchanged string previously sent the entire display value to CNINFO and Mock lookup instead of resolving the code.

## Changes

- A source-backed selected security now bypasses Mock-catalog resolution and calls quote/history only for its recognized code.
- Quote and history 404/network failures for a recognized security stay in the market module. The market panel explains that quotes are not connected or the quote service is unavailable, offers a retry, and hides quote/chart/metrics so another security's history cannot appear as this security's data.
- Selecting a recognized security clears stale global search/market notices. Its outside-information request and status remain managed by the existing independent information module.
- The top search normalizes a displayed `公司名称 + 代码` pair to the code before security lookup. An unrecognized string is identified as a non-security query and still searches locally collected information.
- An empty successful source response reports that CNINFO returned no announcements; an actual announcement request exception retains its separate failure message.

## Browser verification

`tests/search_module_states_e2e.py` used the running local service and the actual local SQLite database. All five checks passed without page errors:

1. Real CNINFO security `中国平安 / 601318` remains recognized; quote endpoints return Mock-catalog 404, the market module says quote data is not connected, the global red notice stays hidden, and the actual CNINFO information list remains visible.
2. Submitting the displayed `中国平安 601318` value again resolves the same security.
3. Another non-Mock security (`300750`) shows the same independent quote state and continues to its CNINFO list.
4. A deliberately failed announcement fetch is reported inside the intelligence module while the market status remains unchanged.
5. Existing Mock security `600519` still returns a quote and history.

The screenshot of the first case is [pingan-recognized-quote-unavailable.png](.run/search-module-states/pingan-recognized-quote-unavailable.png); browser request details are in the ignored `.run/search-module-states/results.json`.

Regression: `python -m pytest -q` passed **58 tests**; `python tests/e2e.py http://127.0.0.1:8000` passed the existing live-browser quote/history/chart/search/retry/mobile checks; JavaScript syntax checks passed.
