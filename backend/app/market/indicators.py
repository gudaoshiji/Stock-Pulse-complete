"""End-of-bar features. All windows are trailing and include this close unless noted."""
from datetime import date
from itertools import groupby
from statistics import fmean, pstdev


def ema(values, n):
    """SMA seed, then alpha = 2/(n+1). Leading nulls do not count."""
    seed = []
    current = None
    for v in values:
        if v is not None:
            if current is None:
                seed.append(v)
                if len(seed) == n:
                    current = fmean(seed)
            else:
                current += (v - current) * 2 / (n + 1)
        yield current


def cross(before, after):
    if before is None or after is None:
        return None
    if before <= 0 < after:
        return "golden"
    if before >= 0 > after:
        return "death"
    return "none"


def features(bars):
    closes = [b["close"] for b in bars]
    volumes = [b["volume"] for b in bars]
    gain = loss = 0.
    last_ma = last_macd = None
    dif = [a-b if b is not None else None
           for a, b in zip(ema(closes, 12), ema(closes, 26))]
    for i, (bar, d, signal) in enumerate(zip(bars, dif, ema(dif, 9))):
        close = closes[i]
        prev = closes[i-1] if i else None
        fields = {f"ma{n}": fmean(closes[i+1-n:i+1]) if i+1 >= n else None
                  for n in (5, 10, 20, 60)}
        if prev is not None:
            up, down = max(0., close-prev), max(0., prev-close)
            if i <= 14:
                gain += up/14
                loss += down/14
            else:
                gain, loss = (gain*13+up)/14, (loss*13+down)/14
        ma_gap = fields["ma5"]-fields["ma20"] if i >= 19 else None
        macd_gap = d-signal if signal is not None else None
        mid = fields["ma20"]
        width = 2*pstdev(closes[i-19:i+1]) if i >= 19 else None
        baseline = fmean(volumes[i-20:i]) if i >= 20 else None
        ratio = bar["volume"]/baseline if baseline else None
        fields.update(
            volume_ma5=fmean(volumes[i-4:i+1]) if i>=4 else None,
            volume_ma10=fmean(volumes[i-9:i+1]) if i>=9 else None,
            volume_ratio=ratio, rsi14=100*gain/(gain+loss) if i>=14 and gain+loss else None,
            boll_mid=mid, boll_upper=mid+width if width is not None else None,
            boll_lower=mid-width if width is not None else None,
            return5=(close/closes[i-5]-1)*100 if i>=5 else None,
            return20=(close/closes[i-20]-1)*100 if i>=20 else None,
            prev_close=prev, change=close-prev if prev else None,
            change_pct=(close/prev-1)*100 if prev else None,
            amplitude=(bar["high"]-bar["low"])/prev*100 if prev else None,
            dif=d, dea=signal, macd=2*(d-signal) if signal is not None else None,
        )
        events = dict(ma_cross=cross(last_ma, ma_gap), macd_cross=cross(last_macd, macd_gap),
                      volume_spike=ratio>=2 if ratio is not None else None)
        last_ma, last_macd = ma_gap, macd_gap
        yield {**bar, **events, **{k: round(v, 6) if v is not None else None for k, v in fields.items()}}


def compare(bars, index, sessions):
    by_date = {b['date']: b['close'] for b in index}
    if len(bars) <= sessions:
        return None
    a, b = bars[-sessions-1], bars[-1]
    start, end = a['date'], b['date']
    if start not in by_date or end not in by_date:
        return None
    stock = (b['close']/a['close']-1)*100
    benchmark = (by_date[end]/by_date[start]-1)*100
    return dict(start=start, end=end, stock_pct=round(stock, 6),
                index_pct=round(benchmark, 6), excess_pp=round(stock-benchmark, 6))


def aggregate(bars, period):
    """Label by last observed session, never by a future calendar end."""
    def key(b):
        d = date.fromisoformat(b["date"])
        return d.isocalendar()[:2] if period == "week" else (d.year, d.month)
    for _, group in groupby(bars, key):
        rows = list(group)
        amounts = [b["amount"] for b in rows]
        yield dict(date=rows[-1]["date"], open=rows[0]["open"], close=rows[-1]["close"],
                   high=max(b["high"] for b in rows), low=min(b["low"] for b in rows),
                   volume=sum(b["volume"] for b in rows),
                   amount=round(sum(amounts), 2) if None not in amounts else None,
                   turnover=None)
