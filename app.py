"""Tőzsdefigyelő és részvényelemző. Indítás: streamlit run app.py"""
import os
import re

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

import ai
import data
from analysis import analyze

GREEN, RED = "#22c55e", "#ef4444"
st.set_page_config(page_title="Tőzsdefigyelő", page_icon="📈", layout="wide")


def num(v, d=2):
    return "n/a" if v is None or pd.isna(v) else f"{v:,.{d}f}".replace(",", " ")


def chart(a, kind, key):
    df = a["df"].tail(260)
    fig = make_subplots(rows=3, cols=1, shared_xaxes=True, row_heights=[0.6, 0.2, 0.2], vertical_spacing=0.03)
    if kind == "Gyertya":
        fig.add_trace(go.Candlestick(x=df.index, open=df.Open, high=df.High, low=df.Low, close=df.Close,
                                     name="Árfolyam", increasing_line_color=GREEN,
                                     decreasing_line_color=RED), 1, 1)
    else:
        fig.add_trace(go.Scatter(x=df.index, y=df.Close, name="Záróár", line=dict(color="#e5e7eb")), 1, 1)
    for n, c in ((20, "#3b82f6"), (50, "#f59e0b"), (200, "#a855f7")):
        fig.add_trace(go.Scatter(x=df.index, y=df[f"MA{n}"], name=f"MA{n}", line=dict(color=c, width=1.3)), 1, 1)
    for level, color, label in ((a["support"], GREEN, "Támasz"), (a["resistance"], RED, "Ellenállás")):
        if level:
            fig.add_hline(y=level, line_dash="dot", line_color=color, annotation_text=label, row=1, col=1)
    colors = [GREEN if c >= o else RED for o, c in zip(df.Open, df.Close)]
    fig.add_trace(go.Bar(x=df.index, y=df.Volume, name="Forgalom", marker_color=colors), 2, 1)
    fig.add_trace(go.Scatter(x=df.index, y=df.RSI, name="RSI", line=dict(color="#38bdf8")), 3, 1)
    for y in (35, 70):
        fig.add_hline(y=y, line_dash="dash", line_color="#6b7280", row=3, col=1)
    fig.update_layout(template="plotly_dark", height=620, margin=dict(l=10, r=10, t=10, b=10),
                      paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                      xaxis_rangeslider_visible=False, legend=dict(orientation="h", y=1.04))
    fig.update_xaxes(rangebreaks=[dict(bounds=["sat", "mon"])])
    st.plotly_chart(fig, width="stretch", key=key)


def card(t, a, name, sector, ctx, cfg):
    d = data.details(t)
    info = d["info"]
    st.markdown(f"### {name} ({t}) · {a['verdict']}")
    color = "green" if a["change"] >= 0 else "red"
    st.markdown(f"**{num(a['price'])} {info.get('currency', '')}** :{color}[{a['change']:+.2f}%] "
                f"· adat: {a['date']} · kockázat: **{a['risk']}** (évesített volatilitás {a['volatility']:.0f}%)")
    if a["spike"]:
        st.warning(f"⚡ Volume spike: a forgalom a 20 napos átlag {a['vol_ratio']:.1f}-szerese.")

    st.markdown("#### Rövid cégjellemzés")
    if t in data.COMPANIES:
        st.write(data.COMPANIES[t][2])
    else:
        st.write(f"Szektor: {sector or 'n/a'} · iparág: {info.get('industry', 'n/a')}")
    if info.get("marketCap"):
        st.caption(f"Piaci kapitalizáció: {info['marketCap'] / 1e9:,.1f} milliárd {info.get('currency', '')}")
    if info.get("longBusinessSummary"):
        st.caption("Yahoo-leírás (angol): " + info["longBusinessSummary"][:600] + "…")

    st.markdown("#### Aktuális technikai kép")
    rsi_text = "túladott" if a["rsi"] < 35 else "túlvett" if a["rsi"] > 70 else "semleges tartomány"
    rows = [f"- **RSI(14):** {a['rsi']:.1f} ({rsi_text})"]
    for n in (20, 50, 200):
        ma = a[f"ma{n}"]
        rel = "nincs elég adat" if pd.isna(ma) else f"{num(ma)}, az ár {'felette' if a['price'] > ma else 'alatta'}"
        rows.append(f"- **MA{n}:** {rel}")
    rows.append(f"- **Forgalom:** {num(a['volume'], 0)} ({a['vol_ratio']:.2f}x átlag)")
    rows.append(f"- **52 hetes sáv:** {num(a['low52'])} – {num(a['high52'])}")
    st.markdown("\n".join(rows))

    st.markdown("#### Indoklás")
    left, right = st.columns(2)
    left.success("**🐂 Bika érvek**\n\n" + ("\n".join(f"- {x}" for x in a["bull"]) or "Nincs erős jelzés."))
    right.error("**🐻 Medve érvek**\n\n" + ("\n".join(f"- {x}" for x in a["bear"]) or "Nincs erős jelzés."))

    st.markdown("#### Katalizátorok és hírek")
    st.write(f"Következő gyorsjelentés: **{d['earnings'] or 'nincs elérhető adat'}**")
    for n in d["news"]:
        title = re.sub(r"([\[\]*_`$])", r"\\\1", n["title"])
        link = f"[{title}]({n['url']})" if n["url"].startswith("https://") else title
        st.markdown(f"- {n['date']} · {link}")
    if not d["news"]:
        st.caption("Nincs elérhető friss hír.")
    if d["errors"]:
        st.caption("Nem sikerült lekérni: " + ", ".join(d["errors"]))

    st.markdown("#### Kulcsszintek")
    c1, c2 = st.columns(2)
    c1.metric("Legközelebbi támasz", num(a["support"]))
    c2.metric("Legközelebbi ellenállás", num(a["resistance"]))

    if cfg["key"] and cfg["model"]:
        store = f"ai_{t}_{a['date']}_{cfg['provider']}"
        if st.button("🤖 AI-elemzés készítése", key=f"btn_{ctx}_{t}"):
            facts = {k: v for k, v in a.items() if k != "df"}
            facts.update(ticker=t, nev=name, szektor=sector, gyorsjelentes=d["earnings"], hirek=d["news"])
            try:
                with st.spinner("Elemzés…"):
                    st.session_state[store] = ai.ask(cfg["provider"], cfg["key"], cfg["model"], facts)
            except Exception as e:
                st.error(f"AI-hiba: {e}")
        if store in st.session_state:
            st.markdown(st.session_state[store])


# ---------- Oldalsáv ----------
with st.sidebar:
    st.header("⚙️ Beállítások")
    preset = st.selectbox("Részvénylista", list(data.PRESETS))
    watch = st.text_area("Watchlist (vesszővel)", "AAPL, NVDA, TSLA, OTP.BD")
    search = st.text_input("🔎 Ticker keresése", placeholder="pl. AMD vagy MOL.BD")
    closed_only = st.checkbox("Csak lezárt napok", value=False,
                              help="Napközben a mai forgalom még részleges, ez torzítja a spike-jelzést.")
    if st.button("🔄 Frissítés", width="stretch", type="primary"):
        st.cache_data.clear()
    st.divider()
    provider = st.selectbox("AI-szolgáltató (opcionális)", ["Claude", "OpenAI"])
    env = "ANTHROPIC" if provider == "Claude" else "OPENAI"
    api_key = st.text_input("API-kulcs", type="password", key=f"key_{env}") or os.getenv(f"{env}_API_KEY", "")
    model = st.text_input("Modell neve", os.getenv(f"{env}_MODEL", "claude-sonnet-5-6" if provider == "Claude" else ""),
                          key=f"model_{env}")
cfg = {"provider": provider, "key": api_key, "model": model}

st.title("📈 Tőzsdefigyelő és részvényelemző")
st.caption("⚠️ Az alkalmazás tájékoztató jellegű, **nem minősül befektetési tanácsadásnak**. A jelzések egyszerű, "
           "vissza nem tesztelt szabályokon alapulnak; az adatok késhetnek vagy hibásak lehetnek.")

meta = {t: (v[0], v[1]) for t, v in data.COMPANIES.items()}
if preset == "Teljes S&P 500 (lassabb)":
    try:
        sp = data.sp500()
        meta.update({t: v for t, v in sp.items() if t not in meta})
        tickers = list(sp)
    except Exception as e:
        st.error(f"Az S&P 500 lista nem tölthető le: {e}")
        tickers = []
elif preset == "Saját watchlist":
    tickers = [x.strip().upper() for x in watch.split(",")]
else:
    tickers = data.PRESETS[preset]
query = search.strip().upper()
tickers = tuple(dict.fromkeys([t for t in [*tickers, query] if t]))
if not tickers:
    st.info("Adj meg legalább egy tickert.")
    st.stop()

try:
    frames, fetched = data.prices(tickers)
except Exception as e:
    st.error(f"Az adatletöltés nem sikerült: {e}")
    st.stop()

results = {}
for t, df in frames.items():
    a = analyze(data.drop_open_day(t, df) if closed_only else df)
    if a:
        results[t] = a
missing = [t for t in tickers if t not in results]
if missing:
    st.warning(f"Nincs elég adat ({len(missing)} db): {', '.join(missing[:15])}")
if not results:
    data.prices.clear()
    st.error("Egyetlen tickerhez sem érkezett adat. Ellenőrizd az internetkapcsolatot, vagy próbáld később.")
    st.stop()
st.caption(f"Letöltve: {fetched} (Budapest) · a Yahoo-adatok késleltetettek lehetnek")


def name_sector(t):
    if t in meta:
        return meta[t]
    info = data.details(t)["info"]
    return info.get("shortName", t), info.get("sector", "Egyéb")


# A teljes indexnél nem kérünk le egyenként cégadatot
labels = {t: name_sector(t) for t in results}
chosen = st.multiselect("Szektorszűrő", sorted({s for _, s in labels.values()}), placeholder="Minden szektor")
shown = {t: a for t, a in results.items() if not chosen or labels[t][1] in chosen}
if not shown:
    st.stop()

market, alert, detail = st.tabs(["📊 Piac", "🚨 Hol várható nagy mozgás?", "🔍 Részvény részletei"])

with market:
    c1, c2, c3 = st.columns(3)
    c1.metric("Emelkedő", sum(a["change"] > 0 for a in shown.values()))
    c2.metric("Eső", sum(a["change"] < 0 for a in shown.values()))
    c3.metric("Volume spike", sum(a["spike"] for a in shown.values()))
    table = pd.DataFrame([{
        "Ticker": t, "Név": labels[t][0], "Szektor": labels[t][1], "Árfolyam": a["price"],
        "Napi %": a["change"], "Forgalom": a["volume"], "Forg./átlag": a["vol_ratio"],
        "Spike": "⚡" if a["spike"] else "", "52h mélypont": a["low52"], "52h csúcs": a["high52"],
        "RSI": a["rsi"], "Jelzés": a["verdict"], "Adat napja": str(a["date"]),
    } for t, a in shown.items()])
    styled = (table.style
              .map(lambda v: f"color: {GREEN if v > 0 else RED if v < 0 else 'inherit'}", subset=["Napi %"])
              .map(lambda v: "background-color: #713f12" if v > 1.5 else "", subset=["Forg./átlag"])
              .format({"Árfolyam": "{:,.2f}", "Napi %": "{:+.2f}%", "Forgalom": "{:,.0f}",
                       "Forg./átlag": "{:.2f}x", "52h mélypont": "{:,.2f}", "52h csúcs": "{:,.2f}",
                       "RSI": "{:.1f}"}))
    st.dataframe(styled, hide_index=True, width="stretch")

with alert:
    limit = st.slider("Kártyák száma irányonként", 1, 15, 5)
    up, down = st.tabs(["🚀 Lehetséges emelkedők", "📉 Esésveszélyben"])
    for tab, side, other, ctx in ((up, "bull_score", "bear_score", "up"), (down, "bear_score", "bull_score", "down")):
        hits = sorted((t for t, a in shown.items() if a[side] >= 3 and a[side] > a[other]),
                      key=lambda t: shown[t][side] - shown[t][other], reverse=True)
        with tab:
            st.write(f"{len(hits)} találat" + (f", az első {limit} látható" if len(hits) > limit else ""))
            for t in hits[:limit]:
                with st.container(border=True):
                    card(t, shown[t], *labels[t], ctx, cfg)
                    if st.toggle("Grafikon", key=f"g_{ctx}_{t}"):
                        chart(shown[t], "Gyertya", f"c_{ctx}_{t}")

with detail:
    options = list(shown)
    t = st.selectbox("Részvény", options, index=options.index(query) if query in options else 0,
                     key=f"sel_{query}")
    kind = st.radio("Grafikon típusa", ["Gyertya", "Vonal"], horizontal=True)
    chart(shown[t], kind, "c_detail")
    card(t, shown[t], *labels[t], "detail", cfg)
