"""Bounded public-page collection via the already validated JuFlow scraper core."""
import asyncio
import re
from datetime import datetime, timezone
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

import httpx
from bs4 import BeautifulSoup

from .adapter import SourceError
from .models import IntelContent
from .processing import clean_content, classify, normalize_time, quality_status
from .vendor.juflow.scraper_base import ScraperBaseAdapter, ScraperSelectors


class JuFlowPageAdapter(ScraperBaseAdapter):
    platform = 'juflow'
    name = 'JuFlow validated public pages'
    url_pattern = r'https://(?:youzhiyouxing\.cn/n/materials/|www\.tgb\.cn/a/)([A-Za-z0-9]+)$'

    def __init__(self, url: str):
        parts = urlsplit(url)
        if not re.fullmatch(self.url_pattern, url) or parts.query or parts.fragment or parts.port or parts.username:
            raise ValueError('仅支持已验证的有知有行公开文章 /n/materials/ 和淘股吧公开帖 /a/ 的 HTTPS 链接')
        self.profile_url_template = url
        self.platform = 'youzhiyouxing' if parts.hostname == 'youzhiyouxing.cn' else 'taoguba'
        self.source = '有知有行' if self.platform == 'youzhiyouxing' else '淘股吧'
        self.selectors = ScraperSelectors(
            item='.content-container' if self.platform == 'youzhiyouxing' else '.article-content',
            title='h2' if self.platform == 'youzhiyouxing' else '#stockTitle',
            summary='#zx-material-marker-root' if self.platform == 'youzhiyouxing' else '#first',
            url_prefix=f'https://{parts.hostname}')
        self.last_html = ''

    async def _read(self, client, url):
        # Sequential, two seconds between all requests including policy checks.
        await asyncio.sleep(2)
        try:
            async with client.stream('GET', url, headers={'User-Agent': 'LocalCourseResearch/1.0'}) as response:
                if response.status_code != 200:
                    raise SourceError(f'公开页面返回 HTTP {response.status_code}，未重试或绕过')
                data = bytearray()
                async for chunk in response.aiter_bytes():
                    data.extend(chunk)
                    if len(data) > 2 * 1024 * 1024:
                        raise SourceError('公开页面超过 2 MiB 限制')
                return bytes(data).decode('utf-8', errors='strict')
        except (httpx.HTTPError, UnicodeDecodeError) as exc:
            raise SourceError(f'公开页面网络或编码失败：{type(exc).__name__}') from exc

    async def get_page_html(self, url, headers):
        async with httpx.AsyncClient(timeout=20, follow_redirects=False) as client:
            parts = urlsplit(url)
            policy = await self._read(client, f'https://{parts.hostname}/robots.txt')
            # Treat a SPA/login HTML response as unverified policy, not permission.
            if '<html' in policy.lower() or 'user-agent' not in policy.lower():
                raise SourceError('未能确认 robots 策略，停止本次采集')
            parser = RobotFileParser()
            parser.parse(policy.splitlines())
            if not parser.can_fetch('LocalCourseResearch', url):
                raise SourceError('来源 robots 禁止此路径，停止采集')
            self.last_html = await self._read(client, url)
            return self.last_html

    async def fetch_content(self) -> IntelContent:
        source = await self.resolve(self.profile_url_template)
        articles = await super().fetch(source)
        if len(articles) != 1:
            raise SourceError('JuFlow 选择器未命中唯一文章，不能视为采集成功')
        soup = BeautifulSoup(self.last_html, 'html.parser')
        body = soup.select_one(self.selectors.summary)
        if not body or not body.get_text(strip=True):
            raise SourceError('页面没有可用正文，可能是登录/验证页面')
        raw = str(body)
        clean, actions = clean_content(raw, 'html')
        status = quality_status(clean)
        published_raw = ''
        if self.platform == 'youzhiyouxing':
            meta = soup.select_one('meta[property="article:published_time"]')
            published_raw = meta.get('content', '') if meta else ''
            if not published_raw:
                block = soup.select_one('.content-container > div:first-child')
                published_raw = block.get_text(' ', strip=True) if block else ''
        else:
            meta = soup.select_one('.article-data')
            text = meta.get_text(' ', strip=True) if meta else ''
            match = re.search(r'\d{4}-\d{2}-\d{2} \d{2}:\d{2}(?::\d{2})?', text)
            published_raw = match[0] if match else text
        published, precision, zone = normalize_time(published_raw)
        title = articles[0].title
        return IntelContent(source_item_id=self.profile_url_template.rsplit('/', 1)[1], stock_code='',
            company_name='', source=self.source, title=title, raw_content=raw,
            clean_content=clean if status == 'extracted' else '', url=self.profile_url_template,
            published_at=published, fetched_at=datetime.now(timezone.utc).isoformat(), parse_status=status,
            published_raw=published_raw, time_precision=precision, time_zone=zone, content_kind='html',
            labels=classify(title, clean, raw_html=raw), cleaning_actions=actions, announcement_type='社交/投资文章')
