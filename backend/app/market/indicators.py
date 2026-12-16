"""End-of-bar features. All windows are trailing and include this close unless noted."""
from statistics import fmean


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


def features(bars):
    closes = [b["close"] for b in bars]
    dif = [a-b if b is not None else None
           for a, b in zip(ema(closes, 12), ema(closes, 26))]
    for i, (bar, d, signal) in enumerate(zip(bars, dif, ema(dif, 9))):
        close = closes[i]
        prev = closes[i-1] if i else None
        fields = {f"ma{n}": fmean(closes[i+1-n:i+1]) if i+1 >= n else None
                  for n in (5, 10, 20, 60)}
        fields.update(
            prev_close=prev, change=close-prev if prev else None,
            change_pct=(close/prev-1)*100 if prev else None,
            amplitude=(bar["high"]-bar["low"])/prev*100 if prev else None,
            dif=d, dea=signal, macd=2*(d-signal) if signal is not None else None,
        )
        yield {**bar, **{k: round(v, 6) if v is not None else None for k, v in fields.items()}}
