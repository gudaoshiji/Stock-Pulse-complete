from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class Security:
    stock_code: str
    company_name: str
    org_id: str
    column: str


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
