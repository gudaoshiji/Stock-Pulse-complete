from dataclasses import asdict, dataclass, field


@dataclass(frozen=True)
class Security:
    stock_code: str
    company_name: str
    org_id: str
    column: str
    market: str = 'CN_A'
    exchange: str = 'UNKNOWN'
    security_id: str = ''
    aliases: tuple[str, ...] = ()
    query_alias: str = ''
    alias_exchanges: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class Announcement:
    announcement_id: str
    stock_code: str
    company_name: str
    source: str
    title: str
    announcement_type: str
    raw_text: str
    clean_text: str
    source_url: str
    published_at: str
    fetched_at: str
    parse_status: str

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class IntelContent:
    source_item_id: str
    stock_code: str
    company_name: str
    source: str
    title: str
    raw_content: str
    clean_content: str
    url: str
    published_at: str | None
    fetched_at: str
    parse_status: str
    published_raw: str = ''
    time_precision: str = 'unknown'
    time_zone: str | None = None
    content_kind: str = 'pdf'
    announcement_type: str = '其他公告'
    labels: list[dict] = field(default_factory=list)
    cleaning_actions: list[dict] = field(default_factory=list)
    metadata_hash: str = ''
    market: str = ''
    exchange: str = ''
    security_id: str = ''
    security_aliases: list[str] = field(default_factory=list)
    security_alias_exchanges: dict[str, str] = field(default_factory=dict)
    quality_report: dict = field(default_factory=dict)
