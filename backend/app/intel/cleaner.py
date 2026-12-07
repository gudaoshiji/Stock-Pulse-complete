import re
import unicodedata
from html import unescape


_DISCLAIMER_PATTERNS = (
    re.compile(r"免责声明\s*[：:].{0,160}$", re.I | re.S),
    re.compile(r"以上内容(?:仅供参考|不构成投资建议).{0,120}$", re.I | re.S),
)
_PAGE_NOISE = re.compile(r"(?:第\s*\d+\s*页\s*共\s*\d+\s*页|\bPage\s+\d+\s+of\s+\d+\b)", re.I)


def clean_pdf_text(raw_text: str) -> str:
    """Conservatively normalize PDF extraction artifacts without rewriting facts."""
    text = unicodedata.normalize("NFKC", unescape(raw_text or ""))
    text = text.replace("\x00", "").replace("\ufeff", "")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = _PAGE_NOISE.sub(" ", text)
    lines = [re.sub(r"[\t\f\v ]+", " ", line).strip() for line in text.split("\n")]
    lines = [line for line in lines if not re.fullmatch(r"\d{1,4}", line)]
    text = "\n".join(line for line in lines if line)
    for pattern in _DISCLAIMER_PATTERNS:
        text = pattern.sub("", text).rstrip()
    return text


def classify_announcement(title: str) -> str:
    text = title.casefold()
    rules = (
        ("定期报告", ("年度报告", "半年度报告", "季度报告", "年报", "半年报", "季报")),
        ("业绩预告", ("业绩预告", "业绩快报", "业绩说明会")),
        ("权益分派", ("分红", "派息", "利润分配", "权益分派", "转增")),
        ("股东与股份", ("股东", "股份", "减持", "增持", "回购", "质押")),
        ("公司治理", ("董事会", "监事会", "股东大会", "章程", "选举", "聘任")),
        ("重大事项", ("重大", "收购", "关联交易", "诉讼", "担保", "投资")),
    )
    for category, keywords in rules:
        if any(word in text for word in keywords):
            return category
    return "其他公告"
