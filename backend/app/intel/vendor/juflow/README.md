# JuFlow adapter core (MIT)

Upstream: https://github.com/rockbenben/juflow

Pinned commit: `70164d573cd4937c7ee4940f56cf69c3488c4cd7`.

Files: `backend/app/adapters/base.py`, `backend/app/adapters/scraper_base.py`.
Copyright and permission notice: [LICENSE](LICENSE).

Local changes: make the import relative; factor the original network request
into `get_page_html()` so the application subclass can enforce host/path policy,
robots checks, response size limits, pacing, and capture the original HTML.
The upstream resolve/selectors/fetch article extraction algorithm is retained.

The application does not use the scraper's placeholder URL or current-time
publication fallback as evidence. It takes canonical URL, raw HTML and original
date/precision from the captured response. No Cookie, login, RSSHub bypass,
plugin loading, or source credentials are used. The MIT code license does not
grant redistribution rights over website content.
