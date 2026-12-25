"""Adatlekérés (yfinance) gyorsítótárazással."""
from datetime import date, datetime
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st
import yfinance as yf

# ticker: (név, szektor, rövid magyar jellemzés)
COMPANIES = {
    "AAPL": ("Apple", "Technológia", "iPhone, Mac és digitális szolgáltatások; a prémium okoseszközök piacának egyik vezetője."),
    "MSFT": ("Microsoft", "Technológia", "Szoftver és felhő (Azure, Office, Windows); meghatározó szereplő a vállalati IT-ban."),
    "NVDA": ("NVIDIA", "Technológia", "GPU-k és AI-gyorsítók; piacvezető az adatközponti AI-chipekben."),
    "AMZN": ("Amazon", "Ciklikus fogyasztás", "Online kereskedelem és felhőszolgáltatás (AWS)."),
    "GOOGL": ("Alphabet", "Kommunikáció", "Google kereső, YouTube, felhő; a digitális hirdetés egyik vezetője."),
    "META": ("Meta Platforms", "Kommunikáció", "Facebook, Instagram, WhatsApp; bevétele főleg hirdetésből származik."),
    "TSLA": ("Tesla", "Ciklikus fogyasztás", "Elektromos autók és energiatárolás; erősen ingadozó részvény."),
    "AVGO": ("Broadcom", "Technológia", "Félvezetők és infrastruktúra-szoftver."),
    "AMD": ("AMD", "Technológia", "Processzorok és GPU-k; az Intel és az NVIDIA versenytársa."),
    "NFLX": ("Netflix", "Kommunikáció", "Előfizetéses videostreaming, világszinten az egyik legnagyobb."),
    "COST": ("Costco", "Alapvető fogyasztás", "Tagsági rendszerű nagykereskedelmi áruházlánc."),
    "JPM": ("JPMorgan Chase", "Pénzügy", "Az USA egyik legnagyobb univerzális bankja."),
    "V": ("Visa", "Pénzügy", "Globális kártyás fizetési hálózat."),
    "LLY": ("Eli Lilly", "Egészségügy", "Gyógyszergyártó, erős a cukorbetegség és elhízás elleni szerekben."),
    "UNH": ("UnitedHealth", "Egészségügy", "Egészségbiztosítás és egészségügyi szolgáltatások."),
    "XOM": ("ExxonMobil", "Energia", "Integrált olaj- és gázvállalat."),
    "WMT": ("Walmart", "Alapvető fogyasztás", "A világ egyik legnagyobb kiskereskedője."),
    "JNJ": ("Johnson & Johnson", "Egészségügy", "Gyógyszerek és orvostechnikai eszközök."),
    "OTP.BD": ("OTP Bank", "Pénzügy", "Magyarország legnagyobb bankja, erős közép- és kelet-európai jelenléttel."),
    "MOL.BD": ("MOL", "Energia", "Regionális olaj-, gáz- és vegyipari csoport töltőállomás-hálózattal."),
    "RICHTER.BD": ("Richter Gedeon", "Egészségügy", "Magyar gyógyszergyártó, erős nőgyógyászati és specialty portfólióval."),
    "MTELEKOM.BD": ("Magyar Telekom", "Kommunikáció", "Mobil, internet és TV szolgáltatások Magyarországon."),
    "4IG.BD": ("4iG", "Technológia", "Magyar informatikai és távközlési csoport."),
    "OPUS.BD": ("Opus Global", "Ipar", "Magyar holding ipari, energetikai és turisztikai érdekeltségekkel."),
}
PRESETS = {
    "Saját watchlist": [],
    "NASDAQ top": ["AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "TSLA", "AVGO", "AMD", "NFLX", "COST"],
    "S&P 500 top": ["AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "JPM", "V", "LLY", "UNH", "XOM", "WMT", "JNJ"],
    "BÉT (magyar)": ["OTP.BD", "MOL.BD", "RICHTER.BD", "MTELEKOM.BD", "4IG.BD", "OPUS.BD"],
    "Teljes S&P 500 (lassabb)": [],
}
SP500_URL = "https://raw.githubusercontent.com/datasets/s-and-p-500-companies/main/data/constituents.csv"


@st.cache_data(ttl=86400, show_spinner=False)
def sp500() -> dict:
    t = pd.read_csv(SP500_URL)
    return {r["Symbol"].replace(".", "-"): (r["Security"], r["GICS Sector"]) for _, r in t.iterrows()}


@st.cache_data(ttl=300, show_spinner="Árfolyamok letöltése…")
def prices(tickers: tuple) -> tuple[dict, str]:
    raw = yf.download(list(tickers), period="2y", interval="1d", group_by="ticker",
                      auto_adjust=False, progress=False, threads=True)
    out = {}
    for t in tickers:
        if raw is not None and not raw.empty and t in raw.columns.get_level_values(0):
            df = raw[t].dropna(subset=["Close"])
            if not df.empty:
                out[t] = df
    return out, datetime.now(ZoneInfo("Europe/Budapest")).strftime("%Y-%m-%d %H:%M:%S")


def drop_open_day(t: str, df: pd.DataFrame) -> pd.DataFrame:
    """Eltávolítja a még nem lezárt mai gyertyát."""
    zone, close_h = ("Europe/Budapest", 17.5) if t.endswith(".BD") else ("America/New_York", 16.25)
    now = datetime.now(ZoneInfo(zone))
    if df.index[-1].date() == now.date() and now.hour + now.minute / 60 < close_h:
        return df.iloc[:-1]
    return df


@st.cache_data(ttl=3600, show_spinner=False)
def details(t: str) -> dict:
    """Cégadatok, hírek, következő gyorsjelentés. Ami nem elérhető, az üres marad."""
    res = {"info": {}, "news": [], "earnings": None, "errors": []}
    tk = yf.Ticker(t)
    try:
        res["info"] = tk.info or {}
    except Exception as e:
        res["errors"].append(f"cégadat: {type(e).__name__}")
    try:
        for item in tk.get_news(count=5):
            c = item.get("content") or {}
            url = (c.get("canonicalUrl") or c.get("clickThroughUrl") or {}).get("url", "")
            if c.get("title"):
                res["news"].append({"title": c["title"], "url": url, "date": (c.get("pubDate") or "")[:10]})
    except Exception as e:
        res["errors"].append(f"hírek: {type(e).__name__}")
    try:
        dates = (tk.calendar or {}).get("Earnings Date") or []
        future = sorted(d for d in dates if d >= date.today())
        res["earnings"] = future[0] if future else None
    except Exception as e:
        res["errors"].append(f"naptár: {type(e).__name__}")
    return res
