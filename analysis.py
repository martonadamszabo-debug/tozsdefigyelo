"""Technikai indikátorok és jelzéslogika (felülettől független)."""
import pandas as pd


def rsi(close: pd.Series, n: int = 14) -> pd.Series:
    """Wilder-féle RSI."""
    d = close.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, min_periods=n, adjust=False).mean()
    down = (-d.clip(upper=0)).ewm(alpha=1 / n, min_periods=n, adjust=False).mean()
    return 100 - 100 / (1 + up / down)


def add_indicators(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    for n in (20, 50, 200):
        df[f"MA{n}"] = df["Close"].rolling(n).mean()
    df["RSI"] = rsi(df["Close"])
    # az átlagba a vizsgált nap nem számít bele
    df["VolAvg"] = df["Volume"].shift(1).rolling(20).mean()
    return df


def recent_cross(df: pd.DataFrame, days: int = 10) -> str | None:
    both = df[["MA50", "MA200"]].dropna()
    above = (both["MA50"] > both["MA200"]).tail(days + 1).tolist()
    for prev, cur in zip(reversed(above[:-1]), reversed(above[1:])):
        if prev != cur:
            return "golden" if cur else "death"
    return None


def divergence(df: pd.DataFrame) -> str | None:
    """Az utolsó 20 nap és az azt megelőző 20 nap szélsőértékeit hasonlítja össze."""
    if len(df) < 60:
        return None
    a, b = df.iloc[-40:-20], df.iloc[-20:]
    hi_a, hi_b = a["Close"].idxmax(), b["Close"].idxmax()
    if b.at[hi_b, "Close"] > a.at[hi_a, "Close"] and b.at[hi_b, "RSI"] < a.at[hi_a, "RSI"] - 3:
        return "bear"
    lo_a, lo_b = a["Close"].idxmin(), b["Close"].idxmin()
    if b.at[lo_b, "Close"] < a.at[lo_a, "Close"] and b.at[lo_b, "RSI"] > a.at[lo_a, "RSI"] + 3:
        return "bull"
    return None


def levels(df: pd.DataFrame) -> tuple[float | None, float | None]:
    """Legközelebbi támasz és ellenállás a korábbi csúcsokból, mélypontokból és átlagokból."""
    price = df["Close"].iloc[-1]
    past, year = df.iloc[:-1], df.iloc[-253:-1]
    cands = [df["MA20"].iloc[-1], df["MA50"].iloc[-1], df["MA200"].iloc[-1],
             year["High"].max(), year["Low"].min()]
    for n in (20, 60, 120):
        cands += [past["High"].tail(n).max(), past["Low"].tail(n).min()]
    cands = [float(c) for c in cands if pd.notna(c)]
    support = max((c for c in cands if c < price * 0.995), default=None)
    resistance = min((c for c in cands if c > price * 1.005), default=None)
    return support, resistance


def analyze(raw: pd.DataFrame) -> dict | None:
    raw = raw.dropna(subset=["Open", "High", "Low", "Close"])
    if len(raw) < 30:
        return None
    df = add_indicators(raw)
    last, prev = df.iloc[-1], df.iloc[-2]
    price = float(last["Close"])
    change = (price / prev["Close"] - 1) * 100
    vol_ratio = float(last["Volume"] / last["VolAvg"]) if last["VolAvg"] > 0 else 0.0
    r = float(last["RSI"])
    mom = (price / df["Close"].iloc[-21] - 1) * 100
    cross, div = recent_cross(df), divergence(df)
    support, resistance = levels(df)
    broke_down = price < df["Low"].iloc[-21:-1].min()
    broke_up = price > df["High"].iloc[-21:-1].max()

    bull, bear = [], []  # (pontszám, indoklás)
    if r < 35:
        bull.append((2, f"Túladott állapot (RSI {r:.0f}): technikai visszapattanás jöhet."))
    if r > 70:
        bear.append((2, f"Túlvett állapot (RSI {r:.0f}): nő a korrekció esélye."))
    if cross == "golden":
        bull.append((3, "Friss Golden Cross: az MA50 alulról metszette az MA200-at."))
    if cross == "death":
        bear.append((3, "Friss Death Cross: az MA50 felülről metszette az MA200-at."))
    if vol_ratio > 1.5 and change > 0:
        bull.append((2, f"Szokatlan forgalom ({vol_ratio:.1f}x) emelkedő árfolyam mellett."))
    if vol_ratio > 1.5 and change < 0:
        bear.append((2, f"Szokatlan forgalom ({vol_ratio:.1f}x) eső árfolyam mellett."))
    if broke_up:
        bull.append((2, "Kitörés a 20 napos csúcs fölé."))
    if broke_down:
        bear.append((2, "Letört a 20 napos támasz."))
    if div == "bull":
        bull.append((2, "Pozitív divergencia: alacsonyabb mélypont, de magasabb RSI."))
    if div == "bear":
        bear.append((2, "Negatív divergencia: magasabb csúcs, de gyengébb RSI."))
    if mom > 5 and price > last["MA20"]:
        bull.append((1, f"Pozitív momentum: {mom:+.1f}% 20 nap alatt, ár az MA20 felett."))
    if mom < -5 and price < last["MA20"]:
        bear.append((1, f"Negatív momentum: {mom:+.1f}% 20 nap alatt, ár az MA20 alatt."))
    if pd.notna(last["MA200"]):
        if price > last["MA200"]:
            bull.append((1, "Hosszú távú emelkedő trend (ár az MA200 felett)."))
        else:
            bear.append((1, "Hosszú távú gyenge trend (ár az MA200 alatt)."))

    bs, ms = sum(p for p, _ in bull), sum(p for p, _ in bear)
    net = bs - ms
    if net >= 4:
        verdict = "🟢 Erős vétel"
    elif net <= -3:
        verdict = "🔴 Esés veszélye"
    elif max(bs, ms) >= 3:
        verdict = "🟡 Figyelőlista"
    else:
        verdict = "⚪ Semleges"

    volat = float(df["Close"].pct_change().tail(60).std() * (252 ** 0.5) * 100)
    risk = "Alacsony" if volat < 25 else "Közepes" if volat < 45 else "Magas"
    year = df.tail(252)
    return dict(
        df=df, date=df.index[-1].date(), price=price, change=float(change),
        volume=float(last["Volume"]), vol_ratio=vol_ratio, spike=vol_ratio > 1.5,
        high52=float(year["High"].max()), low52=float(year["Low"].min()),
        rsi=r, ma20=float(last["MA20"]), ma50=float(last["MA50"]), ma200=float(last["MA200"]),
        momentum=float(mom), support=support, resistance=resistance,
        bull=[t for _, t in bull], bear=[t for _, t in bear], bull_score=bs, bear_score=ms,
        verdict=verdict, volatility=volat, risk=risk,
    )
