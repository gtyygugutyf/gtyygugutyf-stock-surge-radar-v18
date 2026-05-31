import math
import os
import re
import time
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Tuple, Optional

import numpy as np
import pandas as pd
import requests
import urllib.parse
import xml.etree.ElementTree as ET
import streamlit as st
import yfinance as yf
import plotly.graph_objects as go

st.set_page_config(page_title="Stock Surge Radar AI v19 Live Memory", page_icon="📈", layout="wide")

DISCLAIMER = """
**Important:** Stock Surge Radar AI is a research scanner only. It does not provide financial advice, does not guarantee future performance, and does not place trades. 
High-momentum small-cap stocks and short-dated options can lose value quickly. Always verify news, liquidity, spreads, filings, and risk before making any trading decision.
"""

DEFAULT_TICKERS = [
    "IWM", "SPY", "QQQ", "DIA", "XBI", "SMH", "XLE", "XLF", "TLT", "GLD", "USO",
    "SOUN", "PLTR", "NVDA", "AMD", "GME", "AMC", "MARA", "RIOT", "IONQ", "HOOD"
]
BIOTECH_WATCH = ["XBI", "IBB", "MRNA", "BNTX", "NVAX", "SAVA", "CYTK", "VKTX", "ALT", "CRSP", "EDIT", "BEAM"]
MACRO_ETFS = ["IWM", "SPY", "QQQ", "DIA", "XBI", "SMH", "XLE", "XLF", "TLT", "GLD", "USO", "VXX"]

GLOBAL_NEWS_FEEDS = [
    {"source": "Yahoo Finance", "url": "https://finance.yahoo.com/news/rssindex"},
    {"source": "CNBC Markets", "url": "https://www.cnbc.com/id/100003114/device/rss/rss.html"},
    {"source": "MarketWatch Top Stories", "url": "https://feeds.content.dowjones.io/public/rss/mw_topstories"},
    {"source": "MarketWatch Market Pulse", "url": "https://feeds.marketwatch.com/marketwatch/marketpulse/"},
    {"source": "CNN Business", "url": "http://rss.cnn.com/rss/money_latest.rss"},
    {"source": "Nasdaq News", "url": "https://www.nasdaq.com/feed/rssoutbound?category=Markets"},
    {"source": "GlobeNewswire", "url": "https://www.globenewswire.com/RssFeed/subjectcode/17-News%20Releases/feedTitle/GlobeNewswire%20-%20News%20Releases"},
    {"source": "PR Newswire Financial", "url": "https://www.prnewswire.com/rss/news-releases-list.rss"},
]

SOURCE_COVERAGE = [
    {"source": "Yahoo/yfinance", "coverage": "ticker news, charts, options chain demo data", "status": "built in"},
    {"source": "Yahoo-style screeners", "coverage": "gainers, most active, small caps, trending tickers", "status": "built in"},
    {"source": "Google News RSS", "coverage": "broad web news, ticker-specific headlines, macro topics", "status": "built in"},
    {"source": "SEC EDGAR", "coverage": "8-K, S-1, 424B, Form 4, reverse split/offering clues", "status": "built in"},
    {"source": "StockTwits", "coverage": "trending retail tickers", "status": "built in"},
    {"source": "Finnhub", "coverage": "company news feed", "status": "optional API key"},
    {"source": "NewsAPI", "coverage": "broad news search", "status": "optional API key"},
    {"source": "Polygon/Massive", "coverage": "paid real-time news/options/market data", "status": "optional API key placeholder"},
    {"source": "Alpaca", "coverage": "paper/live API bars, latest trade, latest quote, and movers when enabled", "status": "optional API key"},
    {"source": "Benzinga", "coverage": "premium fast breaking market news", "status": "optional API key placeholder"},
]

SCREENER_SOURCES = [
    ("day_gainers", "Yahoo day gainers"),
    ("most_actives", "Yahoo most active"),
    ("small_cap_gainers", "Yahoo small-cap gainers"),
    ("undervalued_growth_stocks", "Yahoo undervalued growth"),
    ("aggressive_small_caps", "Yahoo aggressive small caps"),
    ("trending_tickers", "Yahoo trending tickers"),
]

PAST_EVENT_LIBRARY = [
    {"event": "Geopolitical de-escalation / ceasefire", "assets": "IWM, SPY, QQQ", "typical_reaction": "Risk-on move; small caps and growth can jump, oil/defense may react differently", "tags": "ceasefire, peace, de-escalation, truce, war pause"},
    {"event": "Geopolitical escalation", "assets": "USO, XLE, GLD, VXX", "typical_reaction": "Oil, gold, volatility and defense names may rise; broad market can weaken", "tags": "attack, missile, war, escalation, conflict"},
    {"event": "Fed dovish / rate cut signal", "assets": "IWM, QQQ, SPY, TLT", "typical_reaction": "Risk assets, small caps, long-duration tech, and bonds can rise", "tags": "rate cut, dovish, lower rates, fed pivot, yields fall"},
    {"event": "Hot inflation / hawkish Fed", "assets": "DXY, yields, puts on SPY/QQQ", "typical_reaction": "Broad market can sell off; puts and volatility may rise", "tags": "cpi hot, inflation rises, hawkish, rate hike"},
    {"event": "FDA approval / positive trial data", "assets": "Small biotech stocks, XBI", "typical_reaction": "Single-name biotech can surge 50-200%; options may move if liquid", "tags": "fda approval, pdufa, phase 2, phase 3, clinical trial, topline data"},
    {"event": "Buyout / merger agreement", "assets": "Target company calls", "typical_reaction": "Target stock can gap toward offer price; options can reprice sharply", "tags": "acquisition, merger, buyout, definitive agreement"},
    {"event": "Offering / dilution", "assets": "Small cap single-name", "typical_reaction": "Often negative or fade risk after initial spike", "tags": "public offering, registered direct, atm offering, warrant"},
    {"event": "AI partnership / contract", "assets": "AI/tech small caps", "typical_reaction": "Can trigger momentum if paired with volume and low float", "tags": "ai, artificial intelligence, nvidia, partnership, contract"},
    {"event": "Crypto rally / bitcoin breakout", "assets": "MARA, RIOT, COIN, HOOD", "typical_reaction": "Crypto-linked equities and calls can react fast", "tags": "bitcoin, ethereum, crypto, blockchain"},
]

CATALYST_KEYWORDS = {
    "Biotech/FDA/Clinical": ["fda", "pdufa", "clinical", "phase 1", "phase 2", "phase 3", "trial", "topline", "drug", "therapy", "biotech", "approval", "orphan", "endpoint"],
    "Macro/Geopolitical": ["ceasefire", "iran", "israel", "war", "peace", "tariff", "fed", "powell", "cpi", "inflation", "rates", "jobs report", "treasury", "yields", "de-escalation"],
    "AI/Technology": ["ai", "artificial intelligence", "nvidia", "semiconductor", "cloud", "data center", "robotics", "quantum"],
    "Crypto/Blockchain": ["bitcoin", "crypto", "blockchain", "ethereum", "mining", "btc"],
    "Merger/Acquisition": ["acquisition", "merger", "buyout", "takeover", "definitive agreement", "strategic combination"],
    "Earnings/Guidance": ["earnings", "guidance", "revenue", "profit", "eps", "outlook", "raises forecast"],
    "Contract/Partnership": ["contract", "partnership", "collaboration", "award", "purchase order", "customer win"],
    "Offering/Dilution Risk": ["offering", "warrant", "atm", "registered direct", "s-1", "424b", "dilution"],
    "Compliance/Reverse Split": ["nasdaq compliance", "reverse split", "delisting", "minimum bid"],
    "Analyst/Upgrade": ["upgrade", "price target", "initiates", "buy rating", "overweight"],
    "Retail/Meme Momentum": ["meme", "short squeeze", "reddit", "wallstreetbets", "gamma squeeze", "retail traders"],
    "Energy/Oil Shock": ["oil", "opec", "crude", "natural gas", "pipeline", "drilling", "energy"],
    "Defense/Aerospace": ["defense", "aerospace", "drone", "missile", "military", "pentagon", "navy", "air force"],
    "Regulatory/Legal": ["lawsuit", "settlement", "approval", "investigation", "court", "patent", "ban lifted"],
}

SECTOR_RESEARCH_QUERIES = [
    "premarket stock movers breaking news",
    "stock market futures breaking news fed cpi inflation jobs report",
    "biotech FDA approval clinical trial stock surges",
    "small cap stock surges after news",
    "AI stock partnership contract shares surge",
    "crypto bitcoin stocks surge premarket",
    "oil energy stocks surge geopolitical news",
    "defense stocks surge geopolitical news",
    "retail meme stock short squeeze unusual volume",
    "Nasdaq compliance reverse split offering small cap stock",
]


MEMORY_FILE = "surge_memory.csv"
OPTION_MEMORY_FILE = "option_surge_memory.csv"

OPTION_OUTCOME_COLS = [
    "option_return_latest_pct", "option_max_return_pct", "option_hit_50pct",
    "option_hit_100pct", "option_hit_250pct", "option_hit_500pct",
    "option_reached_50_dollars", "option_outcome_checked_at"
]

def _empty_option_memory() -> pd.DataFrame:
    cols = [
        "scan_id", "scan_date", "scan_time_utc", "ticker", "contractSymbol",
        "contract_type", "bias", "expiration", "strike", "underlying_price_at_scan",
        "option_price_at_scan", "bid_at_scan", "ask_at_scan", "volume", "openInterest",
        "impliedVolatility", "spread_pct", "distance_pct", "option_surge_score",
        "option_50_signal", "why_contract", "contract_risk", "stock_catalyst",
        "stock_surge_score", "stock_risk_score"
    ] + OPTION_OUTCOME_COLS
    return pd.DataFrame(columns=cols)

def load_option_memory(uploaded_file=None) -> pd.DataFrame:
    frames = []
    if os.path.exists(OPTION_MEMORY_FILE):
        try:
            frames.append(pd.read_csv(OPTION_MEMORY_FILE))
        except Exception:
            pass
    if uploaded_file is not None:
        try:
            frames.append(pd.read_csv(uploaded_file))
        except Exception:
            pass
    if not frames:
        return _empty_option_memory()
    df = pd.concat(frames, ignore_index=True)
    for c in _empty_option_memory().columns:
        if c not in df.columns:
            df[c] = np.nan
    return df[_empty_option_memory().columns].drop_duplicates(subset=["scan_id", "contractSymbol"], keep="last").reset_index(drop=True)

def save_option_memory(df: pd.DataFrame) -> None:
    try:
        df.to_csv(OPTION_MEMORY_FILE, index=False)
    except Exception:
        pass

def append_options_to_memory(option_memory_df: pd.DataFrame, opt_df: pd.DataFrame, rows_to_save: int = 30) -> pd.DataFrame:
    if opt_df is None or opt_df.empty:
        return option_memory_df
    now = datetime.utcnow()
    scan_id = now.strftime("OPT_%Y%m%d_%H%M%S")
    rows = []
    for _, r in opt_df.head(rows_to_save).iterrows():
        rows.append({
            "scan_id": scan_id,
            "scan_date": now.date().isoformat(),
            "scan_time_utc": now.strftime("%Y-%m-%d %H:%M:%S"),
            "ticker": r.get("ticker"),
            "contractSymbol": r.get("contractSymbol"),
            "contract_type": r.get("contract_type"),
            "bias": r.get("bias"),
            "expiration": r.get("expiration"),
            "strike": r.get("strike"),
            "underlying_price_at_scan": r.get("underlying_price"),
            "option_price_at_scan": r.get("option_price"),
            "bid_at_scan": r.get("bid"),
            "ask_at_scan": r.get("ask"),
            "volume": r.get("volume"),
            "openInterest": r.get("openInterest"),
            "impliedVolatility": r.get("impliedVolatility"),
            "spread_pct": r.get("spread_pct"),
            "distance_pct": r.get("distance_pct"),
            "option_surge_score": r.get("option_surge_score"),
            "option_50_signal": r.get("option_50_signal"),
            "why_contract": r.get("why_contract"),
            "contract_risk": r.get("contract_risk"),
            "stock_catalyst": r.get("stock_catalyst"),
            "stock_surge_score": r.get("stock_surge_score"),
            "stock_risk_score": r.get("stock_risk_score"),
        })
    new_df = pd.concat([option_memory_df, pd.DataFrame(rows)], ignore_index=True)
    new_df = new_df.drop_duplicates(subset=["scan_id", "contractSymbol"], keep="last").reset_index(drop=True)
    save_option_memory(new_df)
    return new_df

def update_option_outcomes(option_memory_df: pd.DataFrame) -> pd.DataFrame:
    """Track how saved option contracts are performing after the scan.
    Yahoo/yfinance does not always provide historical option candles, so this checks current chain values
    for contracts that still exist. For institutional accuracy, connect a real options API with historical bars.
    """
    if option_memory_df.empty:
        return option_memory_df
    df = option_memory_df.copy()
    checked_at = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
    chain_cache = {}
    for idx, row in df.iterrows():
        ticker = str(row.get("ticker", "")).upper().strip()
        exp = str(row.get("expiration", "")).strip()
        ctype = str(row.get("contract_type", "call")).lower().strip()
        symbol = str(row.get("contractSymbol", "")).strip()
        try:
            entry = float(row.get("option_price_at_scan"))
        except Exception:
            continue
        if not ticker or not exp or not symbol or not entry or pd.isna(entry) or entry <= 0:
            continue
        key = (ticker, exp)
        if key not in chain_cache:
            chain_cache[key] = fetch_option_chain(ticker, exp)
        calls, puts = chain_cache.get(key, (pd.DataFrame(), pd.DataFrame()))
        chain = calls if ctype == "call" else puts
        if chain is None or chain.empty or "contractSymbol" not in chain.columns:
            continue
        match = chain[chain["contractSymbol"].astype(str) == symbol]
        if match.empty:
            continue
        r = match.iloc[0]
        current = r.get("lastPrice")
        try:
            current = float(current)
        except Exception:
            current = np.nan
        if pd.isna(current) or current <= 0:
            bid = float(r.get("bid") or 0)
            ask = float(r.get("ask") or 0)
            current = (bid + ask) / 2 if bid and ask else np.nan
        if pd.isna(current) or current <= 0:
            continue
        ret = (current / entry - 1) * 100
        # Without historical option bars, current return is the best available proxy.
        prior_max = pd.to_numeric(pd.Series([df.at[idx, "option_max_return_pct"]]), errors="coerce").iloc[0]
        max_ret = max(ret, prior_max if not pd.isna(prior_max) else ret)
        df.at[idx, "option_return_latest_pct"] = round(ret, 2)
        df.at[idx, "option_max_return_pct"] = round(max_ret, 2)
        df.at[idx, "option_hit_50pct"] = bool(max_ret >= 50)
        df.at[idx, "option_hit_100pct"] = bool(max_ret >= 100)
        df.at[idx, "option_hit_250pct"] = bool(max_ret >= 250)
        df.at[idx, "option_hit_500pct"] = bool(max_ret >= 500)
        df.at[idx, "option_reached_50_dollars"] = bool(current >= 50)
        df.at[idx, "option_outcome_checked_at"] = checked_at
    save_option_memory(df)
    return df


HISTORICAL_OPTION_SURGE_FILE = "historical_option_surges.csv"

HISTORICAL_OPTION_SCHEMA = [
    "date", "ticker", "contractSymbol", "contract_type", "expiration", "strike",
    "entry_price", "max_price", "close_price", "underlying_price_at_entry",
    "underlying_max_price", "catalyst", "sector", "headline", "relative_volume",
    "vwap_signal", "minutes_to_peak", "dte", "source"
]

def _empty_historical_option_surges() -> pd.DataFrame:
    return pd.DataFrame(columns=HISTORICAL_OPTION_SCHEMA + [
        "return_pct", "reached_50", "entry_1_to_10", "exploder", "surge_bucket"
    ])

def normalize_historical_option_df(df: pd.DataFrame) -> pd.DataFrame:
    """Normalize an uploaded or saved historical options dataset.
    Best format: one row per past option contract that moved, including entry price and later max price.
    This is how the app learns what $1-$10 contracts exploded to $50+.
    """
    if df is None or df.empty:
        return _empty_historical_option_surges()
    out = df.copy()
    lower_map = {c.lower().strip(): c for c in out.columns}
    aliases = {
        "ticker": ["ticker", "symbol", "underlying"],
        "contractSymbol": ["contractsymbol", "contract", "option_symbol", "option"],
        "contract_type": ["contract_type", "type", "call_put", "side"],
        "entry_price": ["entry_price", "start_price", "open_price", "price_before", "option_price_at_scan", "entry"],
        "max_price": ["max_price", "high_price", "peak_price", "option_high", "max_contract_price"],
        "close_price": ["close_price", "end_price", "last_price"],
        "catalyst": ["catalyst", "stock_catalyst", "news_type", "event_type"],
        "headline": ["headline", "top_news", "news", "title"],
        "relative_volume": ["relative_volume", "relvol", "rel_volume"],
        "vwap_signal": ["vwap_signal", "vwap"],
        "dte": ["dte", "days_to_expiration"],
        "date": ["date", "scan_date", "event_date"],
        "expiration": ["expiration", "expiry", "exp"],
        "strike": ["strike"],
        "sector": ["sector", "industry"],
        "source": ["source"],
    }
    for canonical, keys in aliases.items():
        if canonical not in out.columns:
            for k in keys:
                if k.lower() in lower_map:
                    out[canonical] = out[lower_map[k.lower()]]
                    break
    for c in HISTORICAL_OPTION_SCHEMA:
        if c not in out.columns:
            out[c] = np.nan
    out["ticker"] = out["ticker"].astype(str).str.upper().str.strip()
    out["contract_type"] = out["contract_type"].astype(str).str.lower().str.replace("calls", "call").str.replace("puts", "put")
    for c in ["entry_price", "max_price", "close_price", "underlying_price_at_entry", "underlying_max_price", "relative_volume", "minutes_to_peak", "dte", "strike"]:
        out[c] = pd.to_numeric(out[c], errors="coerce")
    out["return_pct"] = np.where(out["entry_price"] > 0, (out["max_price"] / out["entry_price"] - 1) * 100, np.nan)
    out["reached_50"] = out["max_price"] >= 50
    out["entry_1_to_10"] = out["entry_price"].between(1, 10, inclusive="both")
    out["exploder"] = out["entry_1_to_10"] & ((out["max_price"] >= 50) | (out["return_pct"] >= 400))
    def bucket(ret):
        if pd.isna(ret): return "unknown"
        if ret >= 900: return "10x+"
        if ret >= 400: return "5x+"
        if ret >= 100: return "2x+"
        if ret >= 50: return "+50%"
        return "under +50%"
    out["surge_bucket"] = out["return_pct"].apply(bucket)
    return out[HISTORICAL_OPTION_SCHEMA + ["return_pct", "reached_50", "entry_1_to_10", "exploder", "surge_bucket"]]

def load_historical_option_surges(uploaded_file=None) -> pd.DataFrame:
    frames = []
    if os.path.exists(HISTORICAL_OPTION_SURGE_FILE):
        try:
            frames.append(pd.read_csv(HISTORICAL_OPTION_SURGE_FILE))
        except Exception:
            pass
    if uploaded_file is not None:
        try:
            frames.append(pd.read_csv(uploaded_file))
        except Exception:
            pass
    if not frames:
        return _empty_historical_option_surges()
    df = normalize_historical_option_df(pd.concat(frames, ignore_index=True))
    try:
        df.to_csv(HISTORICAL_OPTION_SURGE_FILE, index=False)
    except Exception:
        pass
    return df.drop_duplicates(subset=["date", "ticker", "contractSymbol", "entry_price", "max_price"], keep="last").reset_index(drop=True)

def historical_options_learning_summary(hist_df: pd.DataFrame) -> pd.DataFrame:
    if hist_df is None or hist_df.empty:
        return pd.DataFrame()
    df = hist_df.copy()
    df["exploder"] = df["exploder"].astype(bool)
    summary = (df.groupby(["catalyst", "contract_type"], dropna=False)
               .agg(examples=("contractSymbol", "count"),
                    avg_return_pct=("return_pct", "mean"),
                    median_return_pct=("return_pct", "median"),
                    reached_50_rate=("reached_50", "mean"),
                    exploder_rate=("exploder", "mean"),
                    avg_rel_volume=("relative_volume", "mean"),
                    avg_dte=("dte", "mean"))
               .reset_index())
    for c in ["avg_return_pct", "median_return_pct", "reached_50_rate", "exploder_rate", "avg_rel_volume", "avg_dte"]:
        summary[c] = pd.to_numeric(summary[c], errors="coerce").round(2)
    return summary.sort_values(["exploder_rate", "reached_50_rate", "avg_return_pct", "examples"], ascending=[False, False, False, False])

def historical_option_adjustment(stock_row: Dict, hist_df: pd.DataFrame, contract_type: str) -> Tuple[float, str]:
    """Boost or penalize an option score based on last-month style historical option surges.
    Learns from past $1-$10 contracts that reached $50+ or returned 400%+.
    """
    if hist_df is None or hist_df.empty:
        return 0.0, "No historical option surge dataset loaded yet."
    ctype = str(contract_type).lower()
    cat = str(stock_row.get("catalyst", ""))
    ticker = str(stock_row.get("ticker", "")).upper()
    sector = str(stock_row.get("sector", ""))
    df = hist_df.copy()
    df = df[df["contract_type"].astype(str).str.lower().eq(ctype)]
    if df.empty:
        return 0.0, f"No historical {ctype} option surge examples loaded."
    matches = df[df["catalyst"].astype(str).str.lower().eq(cat.lower())]
    source = "same catalyst"
    if matches.empty:
        # fall back to broad category matching and ticker/ETF similarity
        tokens = [x.lower() for x in re.split(r"[^a-zA-Z0-9]+", cat + " " + sector) if len(x) > 3]
        pattern = "|".join(map(re.escape, tokens[:8]))
        matches = df[df["catalyst"].astype(str).str.lower().str.contains(pattern, na=False, regex=True) | df["sector"].astype(str).str.lower().str.contains(pattern, na=False, regex=True)] if pattern else pd.DataFrame()
        source = "similar catalyst/sector"
    if matches.empty:
        matches = df[df["ticker"].astype(str).str.upper().eq(ticker)]
        source = "same ticker"
    if matches.empty:
        return 0.0, f"Historical options loaded, but no close {ctype} match for {cat}."
    matches["exploder"] = matches["exploder"].astype(bool)
    avg_ret = pd.to_numeric(matches["return_pct"], errors="coerce").mean()
    reached50 = matches["reached_50"].astype(bool).mean()
    explode_rate = matches["exploder"].mean()
    sample = len(matches)
    adj = 0.0
    if sample >= 3: adj += 2
    if avg_ret >= 100: adj += 3
    if avg_ret >= 400: adj += 4
    if reached50 >= 0.15: adj += 4
    if explode_rate >= 0.20: adj += 5
    adj = min(15, adj)
    note = (f"Historical options memory ({source}): {sample} {ctype} examples; avg max return {avg_ret:.1f}%; "
            f"$50 hit rate {reached50:.0%}; $1-$10 exploder rate {explode_rate:.0%}.")
    return adj, note

def sample_historical_options_template() -> pd.DataFrame:
    return pd.DataFrame([
        {"date":"2026-05-01","ticker":"IWM","contractSymbol":"IWM_SAMPLE_CALL","contract_type":"call","expiration":"2026-05-08","strike":280,"entry_price":9.00,"max_price":50.00,"close_price":42.00,"underlying_price_at_entry":270,"underlying_max_price":280,"catalyst":"Macro/Geopolitical","sector":"ETF / Small Caps","headline":"Risk-on ceasefire/de-escalation headline","relative_volume":8.5,"vwap_signal":"Above VWAP","minutes_to_peak":3,"dte":7,"source":"manual example"},
        {"date":"2026-05-02","ticker":"XYZB","contractSymbol":"XYZB_SAMPLE_CALL","contract_type":"call","expiration":"2026-05-16","strike":5,"entry_price":1.25,"max_price":14.70,"close_price":9.20,"underlying_price_at_entry":4.10,"underlying_max_price":8.80,"catalyst":"Biotech/FDA/Clinical","sector":"Healthcare","headline":"Positive Phase 2 trial data","relative_volume":22.0,"vwap_signal":"Above VWAP","minutes_to_peak":45,"dte":14,"source":"manual example"},
        {"date":"2026-05-03","ticker":"ABCD","contractSymbol":"ABCD_SAMPLE_PUT","contract_type":"put","expiration":"2026-05-10","strike":3,"entry_price":1.10,"max_price":7.80,"close_price":6.50,"underlying_price_at_entry":3.25,"underlying_max_price":2.15,"catalyst":"Offering/Dilution Risk","sector":"Small Cap","headline":"Registered direct offering announced","relative_volume":12.0,"vwap_signal":"Below VWAP","minutes_to_peak":25,"dte":7,"source":"manual example"},
    ])

def option_learning_summary(option_memory_df: pd.DataFrame) -> pd.DataFrame:
    if option_memory_df.empty:
        return pd.DataFrame()
    df = option_memory_df.copy()
    for c in ["option_max_return_pct", "option_surge_score", "volume", "openInterest", "impliedVolatility", "spread_pct"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df["option_hit_100pct"] = df["option_hit_100pct"].astype(str).str.lower().isin(["true", "1", "yes"])
    df["option_hit_250pct"] = df["option_hit_250pct"].astype(str).str.lower().isin(["true", "1", "yes"])
    out = (df.groupby(["stock_catalyst", "contract_type", "bias"], dropna=False)
             .agg(contracts=("contractSymbol", "count"),
                  avg_option_score=("option_surge_score", "mean"),
                  avg_max_return_pct=("option_max_return_pct", "mean"),
                  hit_100_rate=("option_hit_100pct", "mean"),
                  hit_250_rate=("option_hit_250pct", "mean"),
                  avg_volume=("volume", "mean"),
                  avg_spread_pct=("spread_pct", "mean"))
             .reset_index())
    return out.sort_values(["hit_250_rate", "avg_max_return_pct", "contracts"], ascending=[False, False, False])

def option_memory_adjustment(stock_row: Dict, option_memory_df: pd.DataFrame, contract_type: str) -> Tuple[float, str]:
    if option_memory_df.empty:
        return 0.0, "No option memory yet."
    cat = str(stock_row.get("catalyst", ""))
    ctype = contract_type.lower()
    df = option_memory_df.copy()
    df = df[(df["stock_catalyst"].astype(str) == cat) & (df["contract_type"].astype(str).str.lower() == ctype)]
    if df.empty:
        return 0.0, f"No saved {ctype} contracts yet for catalyst {cat}."
    df["option_max_return_pct"] = pd.to_numeric(df["option_max_return_pct"], errors="coerce")
    avg = df["option_max_return_pct"].mean()
    hit250 = df["option_hit_250pct"].astype(str).str.lower().isin(["true", "1", "yes"]).mean()
    adj = 0
    if avg >= 100:
        adj += 5
    if hit250 >= 0.20:
        adj += 5
    return min(10, adj), f"Option memory: {ctype} contracts with {cat} averaged {avg:.1f}% max return; 250% hit rate {hit250:.0%}."

OUTCOME_COLS = [
    "return_latest_pct", "max_high_return_pct", "close_return_pct",
    "hit_10pct", "hit_25pct", "hit_50pct", "hit_100pct", "outcome_checked_at"
]


def safe_float(x, default=np.nan) -> float:
    """Convert API/CSV values to float without crashing on None, blanks, or NaN."""
    try:
        if x is None:
            return default
        if isinstance(x, str) and not x.strip():
            return default
        val = float(x)
        if pd.isna(val):
            return default
        return val
    except Exception:
        return default


def safe_int(x, default=0) -> int:
    try:
        val = safe_float(x, np.nan)
        if pd.isna(val):
            return default
        return int(val)
    except Exception:
        return default


def fmt_money(x) -> str:
    val = safe_float(x, np.nan)
    return "n/a" if pd.isna(val) else f"${val:.2f}"


def fmt_pct(x) -> str:
    val = safe_float(x, np.nan)
    return "n/a" if pd.isna(val) else f"{val:.1f}%"


def estimate_price_targets(row: Dict, daily: pd.DataFrame, intraday: pd.DataFrame) -> Dict:
    """Create practical watchlist targets from current price, ATR, intraday high, score, and risk.
    These are research levels, not predictions or guarantees.
    """
    price = safe_float(row.get("price"), np.nan)
    if pd.isna(price) or price <= 0:
        return {"target_1": np.nan, "target_2": np.nan, "stop_loss": np.nan, "target_confidence": 0, "target_reason": "No valid live price for target calculation."}
    atr = np.nan
    try:
        d = daily.copy()
        if len(d) >= 15:
            high = pd.to_numeric(d["High"], errors="coerce")
            low = pd.to_numeric(d["Low"], errors="coerce")
            close = pd.to_numeric(d["Close"], errors="coerce")
            prev_close = close.shift(1)
            tr = pd.concat([(high-low).abs(), (high-prev_close).abs(), (low-prev_close).abs()], axis=1).max(axis=1)
            atr = float(tr.rolling(14).mean().iloc[-1])
    except Exception:
        atr = np.nan
    if pd.isna(atr) or atr <= 0:
        atr = max(price * 0.025, 0.10)
    try:
        intraday_high = float(pd.to_numeric(intraday["High"], errors="coerce").max()) if not intraday.empty else price
    except Exception:
        intraday_high = price
    surge = safe_float(row.get("surge_score"), 0)
    risk = safe_float(row.get("risk_score"), 50)
    relvol = safe_float(row.get("relative_volume"), 0)
    multiplier = 1.0
    if surge >= 85: multiplier = 2.0
    elif surge >= 75: multiplier = 1.6
    elif surge >= 60: multiplier = 1.25
    t1 = max(price + atr * multiplier, intraday_high if intraday_high > price else price + atr)
    t2 = price + atr * (multiplier + 1.25)
    stop = max(0.01, price - atr * (0.85 if risk < 60 else 0.65))
    conf = max(0, min(100, round(surge * 0.55 + min(relvol, 10) * 3 - risk * 0.15, 1)))
    reason = f"Targets use live/near-live price, ATR/range, surge score {surge:.1f}, relative volume {relvol:.1f}x, and risk {risk:.1f}."
    return {"target_1": round(t1, 2), "target_2": round(t2, 2), "stop_loss": round(stop, 2), "target_confidence": conf, "target_reason": reason}

def _empty_memory() -> pd.DataFrame:
    cols = [
        "scan_id", "scan_date", "scan_time_utc", "ticker", "rank", "price_at_scan",
        "daily_change_pct", "relative_volume", "catalyst", "catalyst_confidence",
        "surge_score", "risk_score", "similarity_to_past_movers", "signal_label",
        "vwap_signal", "rsi", "macd", "source", "top_news", "why_it_might_move",
        "what_could_fail", "catalyst_match_note", "target_1", "target_2", "stop_loss", "target_confidence", "price_source", "bar_source", "data_quality"
    ] + OUTCOME_COLS
    return pd.DataFrame(columns=cols)

def load_memory(uploaded_file=None) -> pd.DataFrame:
    """Load local memory plus optional uploaded memory CSV. Streamlit Cloud may reset local files on redeploy, so download/upload is also supported."""
    frames = []
    if os.path.exists(MEMORY_FILE):
        try:
            frames.append(pd.read_csv(MEMORY_FILE))
        except Exception:
            pass
    if uploaded_file is not None:
        try:
            frames.append(pd.read_csv(uploaded_file))
        except Exception:
            pass
    if not frames:
        return _empty_memory()
    df = pd.concat(frames, ignore_index=True)
    # normalize columns
    for c in _empty_memory().columns:
        if c not in df.columns:
            df[c] = np.nan
    df = df[_empty_memory().columns]
    # de-duplicate exact scan ticker rows while keeping latest row values
    dedupe_cols = ["scan_id", "ticker"] if "scan_id" in df.columns else ["scan_date", "ticker"]
    return df.drop_duplicates(subset=dedupe_cols, keep="last").reset_index(drop=True)

def save_memory(df: pd.DataFrame) -> None:
    try:
        df.to_csv(MEMORY_FILE, index=False)
    except Exception:
        pass

def append_scan_to_memory(memory_df: pd.DataFrame, scan_df: pd.DataFrame, rows_to_save: int = 10) -> pd.DataFrame:
    if scan_df.empty:
        return memory_df
    now = datetime.utcnow()
    scan_id = now.strftime("%Y%m%d_%H%M%S")
    keep = scan_df.head(rows_to_save).copy()
    out_rows = []
    for _, r in keep.iterrows():
        out_rows.append({
            "scan_id": scan_id,
            "scan_date": now.date().isoformat(),
            "scan_time_utc": now.strftime("%Y-%m-%d %H:%M:%S"),
            "ticker": r.get("ticker"),
            "rank": r.get("rank"),
            "price_at_scan": r.get("price"),
            "daily_change_pct": r.get("daily_change_pct"),
            "relative_volume": r.get("relative_volume"),
            "catalyst": r.get("catalyst"),
            "catalyst_confidence": r.get("catalyst_confidence"),
            "surge_score": r.get("surge_score"),
            "risk_score": r.get("risk_score"),
            "similarity_to_past_movers": r.get("similarity_to_past_movers"),
            "signal_label": r.get("signal_label"),
            "vwap_signal": r.get("vwap_signal"),
            "rsi": r.get("rsi"),
            "macd": r.get("macd"),
            "source": r.get("source"),
            "top_news": r.get("top_news"),
            "why_it_might_move": r.get("why_it_might_move"),
            "what_could_fail": r.get("what_could_fail"),
            "catalyst_match_note": r.get("catalyst_match_note"),
            "target_1": r.get("target_1"),
            "target_2": r.get("target_2"),
            "stop_loss": r.get("stop_loss"),
            "target_confidence": r.get("target_confidence"),
            "price_source": r.get("price_source"),
            "bar_source": r.get("bar_source"),
            "data_quality": r.get("data_quality"),
        })
    new_df = pd.concat([memory_df, pd.DataFrame(out_rows)], ignore_index=True)
    new_df = new_df.drop_duplicates(subset=["scan_id", "ticker"], keep="last").reset_index(drop=True)
    save_memory(new_df)
    return new_df

def update_outcomes(memory_df: pd.DataFrame) -> pd.DataFrame:
    """Check how saved picks performed after the scan. This is the app's memory loop."""
    if memory_df.empty:
        return memory_df
    df = memory_df.copy()
    checked_at = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
    for idx, row in df.iterrows():
        ticker = str(row.get("ticker", "")).upper().strip()
        if not ticker or ticker == "NAN":
            continue
        try:
            scan_date = pd.to_datetime(row.get("scan_date")).date()
        except Exception:
            continue
        try:
            entry_price = float(row.get("price_at_scan"))
        except Exception:
            entry_price = np.nan
        # if no entry price was captured, skip until next scan can capture it
        if pd.isna(entry_price) or entry_price <= 0:
            continue
        try:
            end_date = (datetime.utcnow().date() + timedelta(days=1)).isoformat()
            hist = yf.download(ticker, start=scan_date.isoformat(), end=end_date, interval="1d", progress=False, auto_adjust=False)
            if isinstance(hist.columns, pd.MultiIndex):
                hist.columns = [c[0] for c in hist.columns]
            hist = hist.dropna()
            if hist.empty:
                continue
            latest_close = float(hist["Close"].iloc[-1])
            max_high = float(hist["High"].max())
            close_return = (latest_close / entry_price - 1) * 100
            max_high_return = (max_high / entry_price - 1) * 100
            df.at[idx, "return_latest_pct"] = round(close_return, 2)
            df.at[idx, "close_return_pct"] = round(close_return, 2)
            df.at[idx, "max_high_return_pct"] = round(max_high_return, 2)
            df.at[idx, "hit_10pct"] = bool(max_high_return >= 10)
            df.at[idx, "hit_25pct"] = bool(max_high_return >= 25)
            df.at[idx, "hit_50pct"] = bool(max_high_return >= 50)
            df.at[idx, "hit_100pct"] = bool(max_high_return >= 100)
            df.at[idx, "outcome_checked_at"] = checked_at
        except Exception:
            continue
    save_memory(df)
    return df

def build_learning_summary(memory_df: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Summarize which catalyst types and signal traits have worked best in saved memory."""
    if memory_df.empty:
        return pd.DataFrame(), pd.DataFrame()
    df = memory_df.copy()
    for c in ["max_high_return_pct", "surge_score", "risk_score", "relative_volume", "catalyst_confidence"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df["hit_10pct"] = df["hit_10pct"].astype(str).str.lower().isin(["true", "1", "yes"])
    df["hit_25pct"] = df["hit_25pct"].astype(str).str.lower().isin(["true", "1", "yes"])
    catalyst_summary = (
        df.dropna(subset=["catalyst"])
          .groupby("catalyst", dropna=False)
          .agg(
              picks=("ticker", "count"),
              avg_surge_score=("surge_score", "mean"),
              avg_max_return_pct=("max_high_return_pct", "mean"),
              hit_10_rate=("hit_10pct", "mean"),
              hit_25_rate=("hit_25pct", "mean"),
              avg_rel_volume=("relative_volume", "mean"),
              avg_catalyst_conf=("catalyst_confidence", "mean"),
          )
          .reset_index()
    )
    if not catalyst_summary.empty:
        catalyst_summary["hit_10_rate"] = (catalyst_summary["hit_10_rate"] * 100).round(1)
        catalyst_summary["hit_25_rate"] = (catalyst_summary["hit_25_rate"] * 100).round(1)
        for c in ["avg_surge_score", "avg_max_return_pct", "avg_rel_volume", "avg_catalyst_conf"]:
            catalyst_summary[c] = catalyst_summary[c].round(2)
        catalyst_summary = catalyst_summary.sort_values(["hit_25_rate", "avg_max_return_pct", "picks"], ascending=False)
    recent_cols = ["scan_date", "ticker", "rank", "catalyst", "surge_score", "price_at_scan", "max_high_return_pct", "hit_10pct", "hit_25pct", "top_news"]
    recent = df[recent_cols].sort_values(["scan_date", "rank"], ascending=[False, True]).head(50) if all(c in df.columns for c in recent_cols) else df.tail(50)
    return catalyst_summary, recent

def memory_adjustment_for_row(row: Dict, memory_df: pd.DataFrame) -> Tuple[float, str]:
    """Use saved history to lightly adjust current scores based on what has worked before."""
    if memory_df.empty or "catalyst" not in memory_df.columns:
        return 0.0, "No memory adjustment yet. Save scans and update outcomes to build pattern memory."
    df = memory_df.copy()
    df["max_high_return_pct"] = pd.to_numeric(df.get("max_high_return_pct"), errors="coerce")
    same = df[df["catalyst"].astype(str) == str(row.get("catalyst"))]
    same = same.dropna(subset=["max_high_return_pct"])
    if len(same) < 2:
        return 0.0, "Not enough saved outcomes for this catalyst type yet."
    avg_ret = same["max_high_return_pct"].mean()
    hit10 = (same["max_high_return_pct"] >= 10).mean()
    adj = 0.0
    if avg_ret >= 15 or hit10 >= 0.50:
        adj = 5.0
    elif avg_ret <= -5 and hit10 < 0.20:
        adj = -5.0
    note = f"Memory: past '{row.get('catalyst')}' picks averaged {avg_ret:.1f}% max move with {hit10*100:.0f}% hitting +10%."
    return adj, note


@st.cache_data(ttl=300)
def fetch_history(ticker: str, period: str = "5d", interval: str = "5m") -> pd.DataFrame:
    try:
        data = yf.download(ticker, period=period, interval=interval, progress=False, auto_adjust=False)
        if isinstance(data.columns, pd.MultiIndex):
            data.columns = [c[0] for c in data.columns]
        data = data.dropna()
        return data
    except Exception:
        return pd.DataFrame()

@st.cache_data(ttl=900)
def fetch_daily(ticker: str, period: str = "3mo") -> pd.DataFrame:
    try:
        data = yf.download(ticker, period=period, interval="1d", progress=False, auto_adjust=False)
        if isinstance(data.columns, pd.MultiIndex):
            data.columns = [c[0] for c in data.columns]
        return data.dropna()
    except Exception:
        return pd.DataFrame()

@st.cache_data(ttl=900)
def fetch_yf_news(ticker: str) -> List[Dict]:
    try:
        t = yf.Ticker(ticker)
        news = t.news or []
        out = []
        for n in news[:8]:
            title = n.get("title") or n.get("content", {}).get("title", "")
            link = n.get("link") or n.get("content", {}).get("canonicalUrl", {}).get("url", "")
            ts = n.get("providerPublishTime") or n.get("content", {}).get("pubDate", "")
            out.append({"title": title, "url": link, "published": ts, "source": "Yahoo/yfinance"})
        return out
    except Exception:
        return []

@st.cache_data(ttl=900)
def fetch_finnhub_news(ticker: str, key: str) -> List[Dict]:
    if not key:
        return []
    try:
        to_date = datetime.utcnow().date()
        from_date = to_date - timedelta(days=3)
        url = "https://finnhub.io/api/v1/company-news"
        params = {"symbol": ticker, "from": str(from_date), "to": str(to_date), "token": key}
        r = requests.get(url, params=params, timeout=8)
        if r.status_code != 200:
            return []
        data = r.json()[:10]
        return [{"title": x.get("headline", ""), "url": x.get("url", ""), "published": x.get("datetime", ""), "source": "Finnhub"} for x in data]
    except Exception:
        return []

@st.cache_data(ttl=900)
def fetch_newsapi(query: str, key: str) -> List[Dict]:
    if not key:
        return []
    try:
        url = "https://newsapi.org/v2/everything"
        params = {"q": query, "sortBy": "publishedAt", "language": "en", "pageSize": 10, "apiKey": key}
        r = requests.get(url, params=params, timeout=8)
        if r.status_code != 200:
            return []
        return [{"title": a.get("title", ""), "url": a.get("url", ""), "published": a.get("publishedAt", ""), "source": a.get("source", {}).get("name", "NewsAPI")} for a in r.json().get("articles", [])]
    except Exception:
        return []

@st.cache_data(ttl=300)
def fetch_benzinga_news(query: str, key: str) -> List[Dict]:
    """Optional premium Benzinga-style news hook. Safe to leave blank."""
    if not key:
        return []
    try:
        url = "https://api.benzinga.com/api/v2/news"
        params = {"token": key, "tickers": query, "items": 10, "displayOutput": "full"}
        r = requests.get(url, params=params, timeout=8)
        if r.status_code != 200:
            return []
        items = r.json() if isinstance(r.json(), list) else []
        return [{"title": x.get("title", ""), "url": x.get("url", ""), "published": x.get("created", ""), "source": "Benzinga"} for x in items]
    except Exception:
        return []

@st.cache_data(ttl=300)
def fetch_polygon_news(ticker: str, key: str) -> List[Dict]:
    """Optional Polygon/Massive news hook. Safe to leave blank."""
    if not key:
        return []
    try:
        url = "https://api.polygon.io/v2/reference/news"
        params = {"ticker": ticker, "limit": 10, "order": "desc", "sort": "published_utc", "apiKey": key}
        r = requests.get(url, params=params, timeout=8)
        if r.status_code != 200:
            return []
        data = r.json().get("results", [])
        return [{"title": x.get("title", ""), "url": x.get("article_url", ""), "published": x.get("published_utc", ""), "source": "Polygon/Massive"} for x in data]
    except Exception:
        return []

@st.cache_data(ttl=300)
def fetch_alpaca_movers(key: str, secret: str) -> List[str]:
    """Optional Alpaca movers hook. Safe to leave blank. Works only if your plan/data permissions support it."""
    if not key or not secret:
        return []
    try:
        url = "https://data.alpaca.markets/v1beta1/screener/stocks/movers"
        headers = {"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret}
        r = requests.get(url, headers=headers, timeout=8)
        if r.status_code != 200:
            return []
        js = r.json()
        movers = js.get("gainers", []) + js.get("losers", [])
        return [x.get("symbol", "").upper() for x in movers if x.get("symbol")]
    except Exception:
        return []

@st.cache_data(ttl=20)
def fetch_alpaca_bars(ticker: str, key: str, secret: str, timeframe: str = "5Min", days: int = 5, feed: str = "iex") -> pd.DataFrame:
    """Fetch recent bars from Alpaca and normalize to yfinance-style OHLCV columns.
    Uses the IEX feed by default because it is usually available to paper/free users.
    """
    if not key or not secret:
        return pd.DataFrame()
    try:
        end = datetime.now(timezone.utc)
        start = end - timedelta(days=days)
        url = f"https://data.alpaca.markets/v2/stocks/{ticker.upper()}/bars"
        params = {
            "timeframe": timeframe,
            "start": start.isoformat().replace("+00:00", "Z"),
            "end": end.isoformat().replace("+00:00", "Z"),
            "limit": 10000,
            "adjustment": "raw",
            "feed": feed,
            "sort": "asc",
        }
        headers = {"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret}
        r = requests.get(url, params=params, headers=headers, timeout=10)
        if r.status_code != 200:
            return pd.DataFrame()
        bars = r.json().get("bars", [])
        if not bars:
            return pd.DataFrame()
        df = pd.DataFrame(bars)
        rename = {"t": "Datetime", "o": "Open", "h": "High", "l": "Low", "c": "Close", "v": "Volume"}
        df = df.rename(columns=rename)
        df["Datetime"] = pd.to_datetime(df["Datetime"], utc=True, errors="coerce")
        df = df.dropna(subset=["Datetime"]).set_index("Datetime")
        for col in ["Open", "High", "Low", "Close", "Volume"]:
            df[col] = pd.to_numeric(df[col], errors="coerce")
        return df[["Open", "High", "Low", "Close", "Volume"]].dropna()
    except Exception:
        return pd.DataFrame()

@st.cache_data(ttl=5)
def fetch_alpaca_latest(ticker: str, key: str, secret: str, feed: str = "iex") -> Dict:
    """Fetch latest trade/quote from Alpaca. Returns an empty dict if the plan/feed blocks it."""
    if not key or not secret:
        return {}
    headers = {"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret}
    out = {"source": f"Alpaca {feed.upper()}", "feed": feed.upper()}
    try:
        base = f"https://data.alpaca.markets/v2/stocks/{ticker.upper()}"
        tr = requests.get(f"{base}/trades/latest", params={"feed": feed}, headers=headers, timeout=8)
        if tr.status_code == 200:
            trade = tr.json().get("trade", {})
            if trade.get("p") is not None:
                out["last_price"] = float(trade.get("p"))
                out["trade_time"] = trade.get("t")
        qt = requests.get(f"{base}/quotes/latest", params={"feed": feed}, headers=headers, timeout=8)
        if qt.status_code == 200:
            q = qt.json().get("quote", {})
            bp, ap = q.get("bp"), q.get("ap")
            if bp is not None and ap is not None and float(bp) > 0 and float(ap) > 0:
                out["bid"] = float(bp); out["ask"] = float(ap)
                out["mid_price"] = (float(bp) + float(ap)) / 2
                out["quote_time"] = q.get("t")
        try:
            ts = out.get("trade_time") or out.get("quote_time")
            if ts:
                age = (datetime.now(timezone.utc) - pd.to_datetime(ts, utc=True).to_pydatetime()).total_seconds()
                out["price_age_seconds"] = round(max(0, age), 1)
        except Exception:
            pass
        return out
    except Exception:
        return {}

def merge_market_data(ticker: str, yf_intraday: pd.DataFrame, yf_daily: pd.DataFrame, alpaca_key: str = "", alpaca_secret: str = "", alpaca_feed: str = "iex") -> Tuple[pd.DataFrame, pd.DataFrame, Dict]:
    """Prefer Alpaca bars when available; fall back to Yahoo/yfinance. Adds a data quality note."""
    intraday = yf_intraday.copy() if isinstance(yf_intraday, pd.DataFrame) else pd.DataFrame()
    daily = yf_daily.copy() if isinstance(yf_daily, pd.DataFrame) else pd.DataFrame()
    meta = {"price_source": "Yahoo/yfinance", "bar_source": "Yahoo/yfinance", "data_quality": "OK"}
    if alpaca_key and alpaca_secret:
        a_intraday = fetch_alpaca_bars(ticker, alpaca_key, alpaca_secret, timeframe="5Min", days=5, feed=alpaca_feed)
        a_daily = fetch_alpaca_bars(ticker, alpaca_key, alpaca_secret, timeframe="1Day", days=90, feed=alpaca_feed)
        if not a_intraday.empty:
            intraday = a_intraday
            meta["bar_source"] = f"Alpaca {alpaca_feed.upper()}"
        if not a_daily.empty:
            daily = a_daily
            meta["bar_source"] = f"Alpaca {alpaca_feed.upper()}"
        latest = fetch_alpaca_latest(ticker, alpaca_key, alpaca_secret, feed=alpaca_feed)
        if latest:
            meta.update({k: v for k, v in latest.items() if v is not None})
            if latest.get("last_price") or latest.get("mid_price"):
                meta["price_source"] = f"Alpaca {alpaca_feed.upper()}"
    if intraday.empty and daily.empty:
        meta["data_quality"] = "No price bars returned from Alpaca or Yahoo"
    elif intraday.empty:
        meta["data_quality"] = "Daily data only; intraday/VWAP signals limited"
    return intraday, daily, meta


def _rss_parse_items(xml_text: str, source: str, limit: int = 25) -> List[Dict]:
    out = []
    try:
        root = ET.fromstring(xml_text)
        items = root.findall(".//item")
        for it in items[:limit]:
            title = (it.findtext("title") or "").strip()
            link = (it.findtext("link") or "").strip()
            pub = (it.findtext("pubDate") or it.findtext("published") or "").strip()
            desc = re.sub(r"<[^>]+>", " ", it.findtext("description") or "").strip()
            if title:
                out.append({"title": title, "url": link, "published": pub, "source": source, "description": desc})
    except Exception:
        pass
    return out

@st.cache_data(ttl=600)
def fetch_rss_url(url: str, source: str, limit: int = 25) -> List[Dict]:
    try:
        r = requests.get(url, timeout=8, headers={"User-Agent": "StockSurgeRadarAI/1.0"})
        if r.status_code != 200:
            return []
        return _rss_parse_items(r.text, source, limit=limit)
    except Exception:
        return []

@st.cache_data(ttl=600)
def fetch_google_news_query(query: str, limit: int = 10) -> List[Dict]:
    try:
        q = urllib.parse.quote_plus(query)
        url = f"https://news.google.com/rss/search?q={q}&hl=en-US&gl=US&ceid=US:en"
        return fetch_rss_url(url, f"Google News: {query[:35]}", limit=limit)
    except Exception:
        return []

@st.cache_data(ttl=600)
def fetch_global_market_news(limit_per_feed: int = 15) -> List[Dict]:
    items = []
    for feed in GLOBAL_NEWS_FEEDS:
        items.extend(fetch_rss_url(feed["url"], feed["source"], limit=limit_per_feed))
    # add focused Google News feeds for market-moving topics across major sectors
    for q in SECTOR_RESEARCH_QUERIES:
        items.extend(fetch_google_news_query(q, limit=8))
    # de-duplicate by title
    seen, out = set(), []
    for n in items:
        title = (n.get("title") or "").strip()
        if title and title.lower() not in seen:
            out.append(n); seen.add(title.lower())
    return out[:250]

@st.cache_data(ttl=600)
def fetch_broad_news_for_ticker(ticker: str, company_name: str = "") -> List[Dict]:
    queries = [f"{ticker} stock news", f"{ticker} shares surge", f"{ticker} SEC filing", f"{ticker} FDA clinical trial"]
    if company_name:
        queries.append(f'"{company_name}" stock news')
    items = []
    for q in queries:
        items.extend(fetch_google_news_query(q, limit=6))
    seen, out = set(), []
    for n in items:
        title = (n.get("title") or "").strip()
        if title and title.lower() not in seen:
            out.append(n); seen.add(title.lower())
    return out[:20]

@st.cache_data(ttl=600)
def fetch_yahoo_screener(scr_id: str, count: int = 100) -> List[str]:
    try:
        url = "https://query1.finance.yahoo.com/v1/finance/screener/predefined/saved"
        params = {"formatted": "false", "scrIds": scr_id, "count": count}
        r = requests.get(url, params=params, timeout=10, headers={"User-Agent": "Mozilla/5.0"})
        if r.status_code != 200:
            return []
        quotes = r.json().get("finance", {}).get("result", [{}])[0].get("quotes", [])
        return [q.get("symbol", "").upper() for q in quotes if q.get("symbol")]
    except Exception:
        return []

@st.cache_data(ttl=600)
def fetch_stocktwits_trending() -> List[str]:
    try:
        r = requests.get("https://api.stocktwits.com/api/2/trending/symbols.json", timeout=8, headers={"User-Agent": "Mozilla/5.0"})
        if r.status_code != 200:
            return []
        syms = r.json().get("symbols", [])
        return [x.get("symbol", "").upper() for x in syms if x.get("symbol")]
    except Exception:
        return []

@st.cache_data(ttl=3600)
def fetch_sec_company_tickers() -> Dict[str, str]:
    try:
        r = requests.get("https://www.sec.gov/files/company_tickers.json", timeout=10, headers={"User-Agent": "StockSurgeRadarAI contact@example.com"})
        if r.status_code != 200:
            return {}
        data = r.json()
        out = {}
        for _, row in data.items():
            out[row.get("ticker", "").upper()] = str(row.get("cik_str", "")).zfill(10)
        return out
    except Exception:
        return {}

@st.cache_data(ttl=900)
def fetch_sec_recent_filings(ticker: str, user_agent_email: str = "contact@example.com") -> List[Dict]:
    try:
        mapping = fetch_sec_company_tickers()
        cik = mapping.get(ticker.upper())
        if not cik:
            return []
        headers = {"User-Agent": f"StockSurgeRadarAI {user_agent_email or 'contact@example.com'}"}
        url = f"https://data.sec.gov/submissions/CIK{cik}.json"
        r = requests.get(url, timeout=10, headers=headers)
        if r.status_code != 200:
            return []
        recent = r.json().get("filings", {}).get("recent", {})
        forms = recent.get("form", [])
        dates = recent.get("filingDate", [])
        accession = recent.get("accessionNumber", [])
        primary = recent.get("primaryDocument", [])
        out = []
        cutoff = datetime.utcnow().date() - timedelta(days=5)
        for form, fdate, acc, doc in zip(forms[:40], dates[:40], accession[:40], primary[:40]):
            try:
                dt = datetime.strptime(fdate, "%Y-%m-%d").date()
            except Exception:
                continue
            if dt >= cutoff:
                acc_clean = acc.replace("-", "")
                link = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc_clean}/{doc}"
                out.append({"form": form, "date": fdate, "title": f"SEC {form} filed {fdate}", "url": link, "source": "SEC EDGAR"})
        return out
    except Exception:
        return []

@st.cache_data(ttl=1800)
def fetch_quote_info(ticker: str) -> Dict:
    try:
        info = yf.Ticker(ticker).fast_info
        return dict(info)
    except Exception:
        return {}

@st.cache_data(ttl=1800)
def fetch_full_info(ticker: str) -> Dict:
    try:
        return yf.Ticker(ticker).info or {}
    except Exception:
        return {}

@st.cache_data(ttl=3600)
def fetch_options_expirations(ticker: str) -> List[str]:
    try:
        return list(yf.Ticker(ticker).options or [])
    except Exception:
        return []

@st.cache_data(ttl=900)
def fetch_option_chain(ticker: str, expiration: str) -> Tuple[pd.DataFrame, pd.DataFrame]:
    try:
        ch = yf.Ticker(ticker).option_chain(expiration)
        return ch.calls.copy(), ch.puts.copy()
    except Exception:
        return pd.DataFrame(), pd.DataFrame()

def classify_catalyst(news: List[Dict], extra_text: str = "") -> Tuple[str, int, str]:
    text = " ".join([n.get("title", "") for n in news] + [extra_text]).lower()
    if not text.strip():
        return "No clear catalyst found", 0, "No recent headline or filing text was available from the current data sources."
    best = ("News found — catalyst unclear", 15, "News exists, but the headline did not clearly match a known catalyst category.")
    for label, words in CATALYST_KEYWORDS.items():
        hits = [w for w in words if w in text]
        if hits:
            confidence = min(95, 45 + 10 * len(hits))
            why = f"Matched catalyst keywords: {', '.join(hits[:5])}."
            if label == "Biotech/FDA/Clinical":
                confidence += 5
            return label, min(confidence, 98), why
    return best

def compute_indicators(df: pd.DataFrame) -> Dict:
    if df.empty or len(df) < 3:
        return {"vwap_signal": "No intraday data", "rsi": np.nan, "macd": np.nan, "near_high": False, "accel_3m": 0.0, "accel_5m": 0.0, "above_vwap": False}
    d = df.copy()
    typical = (d["High"] + d["Low"] + d["Close"]) / 3
    vwap = (typical * d["Volume"]).cumsum() / d["Volume"].replace(0, np.nan).cumsum()
    d["VWAP"] = vwap.ffill()
    close = d["Close"]
    delta = close.diff()
    gain = delta.clip(lower=0).rolling(14).mean()
    loss = (-delta.clip(upper=0)).rolling(14).mean()
    rs = gain / loss.replace(0, np.nan)
    rsi = 100 - (100 / (1 + rs))
    ema12 = close.ewm(span=12, adjust=False).mean()
    ema26 = close.ewm(span=26, adjust=False).mean()
    macd = ema12 - ema26
    last = d.iloc[-1]
    high = d["High"].max()
    above_vwap = bool(last["Close"] > last["VWAP"]) if not pd.isna(last.get("VWAP")) else False
    near_high = bool(last["Close"] >= 0.98 * high) if high else False
    accel_3m = float((close.iloc[-1] / close.iloc[-min(4, len(close))] - 1) * 100) if len(close) >= 4 else 0.0
    accel_5m = float((close.iloc[-1] / close.iloc[-min(6, len(close))] - 1) * 100) if len(close) >= 6 else 0.0
    return {
        "vwap_signal": "Above VWAP" if above_vwap else "Below VWAP",
        "rsi": float(rsi.iloc[-1]) if not pd.isna(rsi.iloc[-1]) else np.nan,
        "macd": float(macd.iloc[-1]) if not pd.isna(macd.iloc[-1]) else np.nan,
        "near_high": near_high,
        "above_vwap": above_vwap,
        "accel_3m": accel_3m,
        "accel_5m": accel_5m,
    }

def relative_volume(ticker: str, intraday: pd.DataFrame, daily: pd.DataFrame) -> float:
    try:
        if intraday.empty or daily.empty or "Volume" not in intraday or "Volume" not in daily:
            return np.nan
        today_vol = float(intraday["Volume"].sum())
        avg = float(daily["Volume"].tail(20).mean())
        if avg <= 0:
            return np.nan
        return today_vol / avg
    except Exception:
        return np.nan

def daily_change(intraday: pd.DataFrame, daily: pd.DataFrame) -> float:
    try:
        if not intraday.empty and len(daily) > 1:
            last = float(intraday["Close"].iloc[-1])
            prev_close = float(daily["Close"].iloc[-2])
            if prev_close:
                return (last / prev_close - 1) * 100
        elif len(daily) > 1:
            return (float(daily["Close"].iloc[-1]) / float(daily["Close"].iloc[-2]) - 1) * 100
    except Exception:
        pass
    return np.nan

def score_stock(ticker: str, catalyst: str, catalyst_conf: int, relvol: float, chg: float, indicators: Dict, info: Dict, news: List[Dict]) -> Dict:
    sector = (info.get("sector") or info.get("industry") or "Unknown")
    price = np.nan
    market_cap = info.get("marketCap") or np.nan
    try:
        fast = fetch_quote_info(ticker)
        price = float(fast.get("last_price") or fast.get("lastPrice") or info.get("currentPrice") or np.nan)
    except Exception:
        pass

    relvol_clean = 0.0 if pd.isna(relvol) else float(relvol)
    chg_clean = 0.0 if pd.isna(chg) else float(chg)
    catalyst_score = min(30, catalyst_conf * 0.30)
    vol_score = min(25, relvol_clean * 4)
    momentum_score = min(18, max(0, chg_clean) * 0.7)
    tech_score = 0
    if indicators.get("above_vwap"):
        tech_score += 7
    if indicators.get("near_high"):
        tech_score += 6
    if indicators.get("macd", 0) and indicators.get("macd", 0) > 0:
        tech_score += 4
    if indicators.get("accel_5m", 0) > 0.5:
        tech_score += 4

    bio_boost = 0
    if "Biotech" in catalyst or "FDA" in catalyst or any(w in str(sector).lower() for w in ["health", "biotech", "pharma", "medical"]):
        bio_boost = 10

    macro_boost = 0
    if catalyst == "Macro/Geopolitical" or ticker.upper() in MACRO_ETFS:
        macro_boost = 7

    low_price_boost = 0
    if not math.isnan(price):
        if price < 5:
            low_price_boost = 8
        elif price < 10:
            low_price_boost = 4

    similarity = 0
    traits = []
    if catalyst_conf >= 50:
        similarity += 18; traits.append("fresh/clear catalyst")
    if relvol_clean >= 5:
        similarity += 18; traits.append("unusual volume")
    if chg_clean >= 10:
        similarity += 15; traits.append("strong early move")
    if bio_boost:
        similarity += 12; traits.append("biotech/healthcare pattern")
    if low_price_boost:
        similarity += 10; traits.append("low-price volatility profile")
    if indicators.get("above_vwap"):
        similarity += 10; traits.append("above VWAP")
    if indicators.get("near_high"):
        similarity += 8; traits.append("near high of day")
    similarity = min(100, similarity)

    risk = 0
    risk_notes = []
    if "Offering" in catalyst:
        risk += 25; risk_notes.append("possible offering/dilution risk")
    if "Reverse" in catalyst or "Compliance" in catalyst:
        risk += 20; risk_notes.append("reverse split/compliance volatility risk")
    if not indicators.get("above_vwap"):
        risk += 10; risk_notes.append("below VWAP")
    if relvol_clean < 1:
        risk += 10; risk_notes.append("volume not confirmed")
    if catalyst_conf < 30:
        risk += 15; risk_notes.append("unclear catalyst")
    if not math.isnan(price) and price < 1:
        risk += 20; risk_notes.append("sub-$1 stock risk")
    if chg_clean > 80:
        risk += 12; risk_notes.append("already extremely extended")
    risk = min(100, risk)

    surge = catalyst_score + vol_score + momentum_score + tech_score + bio_boost + macro_boost + low_price_boost + similarity * 0.15 - risk * 0.20
    surge = max(0, min(100, round(surge, 1)))

    if surge >= 80:
        label = "Strong watch"
    elif surge >= 60:
        label = "Watchlist candidate"
    elif surge >= 40:
        label = "Possible but weaker"
    else:
        label = "Low signal"

    return {
        "ticker": ticker.upper(), "price": price, "sector": sector, "daily_change_pct": round(chg_clean, 2) if not pd.isna(chg) else np.nan,
        "relative_volume": round(relvol_clean, 2) if not pd.isna(relvol) else np.nan, "catalyst": catalyst, "catalyst_confidence": catalyst_conf,
        "surge_score": surge, "signal_label": label, "risk_score": risk,
        "similarity_to_past_movers": round(similarity, 1), "similarity_traits": ", ".join(traits[:6]) or "limited pattern match",
        "fade_risk_notes": "; ".join(risk_notes) or "No major fade signal detected from available data",
        "vwap_signal": indicators.get("vwap_signal"), "rsi": round(indicators.get("rsi"), 1) if not pd.isna(indicators.get("rsi")) else np.nan,
        "macd": round(indicators.get("macd"), 4) if not pd.isna(indicators.get("macd")) else np.nan,
        "accel_3m_pct": round(indicators.get("accel_3m", 0), 2), "accel_5m_pct": round(indicators.get("accel_5m", 0), 2),
        "market_cap": market_cap,
        "why_it_might_move": make_why_might_move(ticker, catalyst, catalyst_conf, relvol, chg, indicators, sector, traits),
        "what_could_fail": make_fail_note(catalyst, catalyst_conf, relvol, chg, indicators, risk_notes),
        "top_news": news[0]["title"] if news else "No recent headline found",
    }

def make_why_might_move(ticker, catalyst, conf, relvol, chg, indicators, sector, traits):
    bits = []
    relvol_clean = 0.0 if pd.isna(relvol) else float(relvol)
    chg_clean = 0.0 if pd.isna(chg) else float(chg)
    if conf >= 50:
        bits.append(f"clear {catalyst.lower()} catalyst")
    elif conf > 0:
        bits.append("recent news, but catalyst needs verification")
    if relvol_clean >= 5:
        bits.append(f"{relvol_clean:.1f}x relative volume")
    if chg_clean >= 10:
        bits.append(f"{chg_clean:.1f}% current move")
    if indicators.get("above_vwap"):
        bits.append("price holding above VWAP")
    if indicators.get("near_high"):
        bits.append("near high of day")
    if indicators.get("accel_5m", 0) > 0.5:
        bits.append("short-term acceleration")
    if "Biotech" in catalyst or "health" in str(sector).lower():
        bits.append("healthcare/biotech surge pattern")
    if not bits:
        bits.append("limited confirmed signals")
    return f"{ticker} is on watch because it shows " + ", ".join(bits[:7]) + "."

def make_fail_note(catalyst, conf, relvol, chg, indicators, risk_notes):
    risks = list(risk_notes)
    relvol_clean = 0.0 if pd.isna(relvol) else float(relvol)
    chg_clean = 0.0 if pd.isna(chg) else float(chg)
    if conf < 40:
        risks.append("catalyst may not be strong enough")
    if relvol_clean < 3:
        risks.append("volume confirmation is weak")
    if not indicators.get("above_vwap"):
        risks.append("failure to reclaim VWAP could weaken the setup")
    if chg_clean > 50:
        risks.append("move may already be crowded")
    if not risks:
        risks.append("setup could fail if volume fades or the headline is already priced in")
    return "; ".join(risks[:5]) + "."

def classify_macro_news(text: str) -> Tuple[str, List[str]]:
    t = text.lower()
    matches = []
    for item in PAST_EVENT_LIBRARY:
        tags = [x.strip() for x in item["tags"].split(",")]
        if any(tag in t for tag in tags):
            matches.append(item)
    if not matches:
        return "No major macro event detected", []
    summary = matches[0]["event"] + " — " + matches[0]["typical_reaction"]
    assets = []
    for m in matches:
        assets.extend([a.strip() for a in m["assets"].split(",")])
    return summary, sorted(set(assets))

def sec_links(ticker: str) -> str:
    return f"https://www.sec.gov/edgar/search/#/q={ticker}&dateRange=custom&startdt={(datetime.utcnow()-timedelta(days=2)).date()}&enddt={datetime.utcnow().date()}"

def decide_option_bias(stock_row: Dict) -> Tuple[str, str]:
    """Return CALL, PUT, or WATCH based on catalyst, price action and risk signals."""
    catalyst = str(stock_row.get("catalyst", ""))
    change = float(stock_row.get("daily_change_pct") or 0)
    relvol = float(stock_row.get("relative_volume") or 0)
    above_vwap = str(stock_row.get("vwap_signal", "")).lower().startswith("above")
    risk = float(stock_row.get("risk_score") or 0)
    fail = str(stock_row.get("what_could_fail", "")).lower()
    bearish_words = ["offering", "dilution", "reverse", "compliance", "failed trial", "miss", "lawsuit", "bankruptcy"]
    bullish_words = ["biotech", "fda", "clinical", "buyout", "merger", "ai", "contract", "partnership", "crypto", "macro"]
    if any(w in (catalyst + " " + fail).lower() for w in bearish_words) and not above_vwap:
        return "PUT", "Bearish/risk catalyst plus weak VWAP confirmation. Puts may be more relevant if options are liquid."
    if change < -4 and relvol >= 2 and not above_vwap:
        return "PUT", "Downside momentum, elevated volume, and below-VWAP action."
    if any(w in catalyst.lower() for w in bullish_words) or (change > 2 and above_vwap):
        if risk < 85:
            return "CALL", "Bullish catalyst/price action setup. Calls may react if volume and liquidity confirm."
    return "WATCH", "Direction is not clean enough. Watch the stock first; avoid forcing a call/put idea."


def _prepare_option_side(df: pd.DataFrame, ctype: str, price: float, exp: str, stock_row: Dict, option_memory_df: Optional[pd.DataFrame], historical_option_df: Optional[pd.DataFrame] = None) -> pd.DataFrame:
    if df is None or df.empty:
        return pd.DataFrame()
    out = df.copy()
    for col in ["bid", "ask", "lastPrice", "volume", "openInterest", "impliedVolatility", "strike"]:
        if col not in out.columns:
            out[col] = np.nan
    out["mid"] = np.where((out["bid"].fillna(0) > 0) & (out["ask"].fillna(0) > 0), (out["bid"] + out["ask"]) / 2, out["lastPrice"])
    out["option_price"] = out["mid"].fillna(out["lastPrice"])
    out["spread_pct"] = np.where(out["mid"] > 0, (out["ask"] - out["bid"]) / out["mid"] * 100, np.nan)
    if ctype == "call":
        out["distance_pct"] = np.where(price > 0, (out["strike"] - price) / price * 100, np.nan)
        out["direction_alignment"] = "CALL"
        near = out[out["distance_pct"].between(-8, 15, inclusive="both")].copy()
    else:
        out["distance_pct"] = np.where(price > 0, (price - out["strike"]) / price * 100, np.nan)
        out["direction_alignment"] = "PUT"
        near = out[out["distance_pct"].between(-8, 15, inclusive="both")].copy()
    if near.empty:
        near = out.iloc[(out["strike"] - price).abs().argsort()[:12]].copy() if price > 0 else out.head(12).copy()
    # focus on cheaper contracts that can still be liquid; keep all but boost 1-10 dollar range
    def score_row(r):
        opt_price = r.get("option_price")
        opt_price = float(opt_price) if not pd.isna(opt_price) else 0.0
        base = float(stock_row.get("surge_score", 0)) * 0.32
        vol = 0 if pd.isna(r.get("volume")) else min(18, math.log1p(max(0, r.get("volume"))) * 3.5)
        oi = 0 if pd.isna(r.get("openInterest")) else min(14, math.log1p(max(0, r.get("openInterest"))) * 2.2)
        spread = r.get("spread_pct")
        spread_penalty = 0 if pd.isna(spread) else min(28, max(0, spread - 8) * 0.7)
        dist = r.get("distance_pct") or 0
        atm_bonus = max(0, 14 - abs(dist) * 0.9)
        cheap_surge_bonus = 0
        if 1 <= opt_price <= 10:
            cheap_surge_bonus = 18
        elif 0.25 <= opt_price < 1:
            cheap_surge_bonus = 8  # can move hard but often illiquid
        elif 10 < opt_price <= 20:
            cheap_surge_bonus = 6
        iv = r.get("impliedVolatility")
        iv_bonus = 0 if pd.isna(iv) else min(8, iv * 4)
        # memory boost for contract type and catalyst
        mem_adj, _ = option_memory_adjustment(stock_row, option_memory_df if option_memory_df is not None else _empty_option_memory(), ctype)
        hist_adj, _ = historical_option_adjustment(stock_row, historical_option_df if historical_option_df is not None else _empty_historical_option_surges(), ctype)
        return round(max(0, min(100, base + vol + oi + atm_bonus + cheap_surge_bonus + iv_bonus + mem_adj + hist_adj - spread_penalty)), 1)
    near["option_surge_score"] = near.apply(score_row, axis=1)
    near["ticker"] = stock_row.get("ticker")
    near["expiration"] = exp
    near["contract_type"] = ctype
    near["bias"] = ctype.upper()
    near["underlying_price"] = price
    near["stock_catalyst"] = stock_row.get("catalyst")
    near["stock_surge_score"] = stock_row.get("surge_score")
    near["stock_risk_score"] = stock_row.get("risk_score")
    def _hist_note_for_row(_r):
        adj, note = historical_option_adjustment(stock_row, historical_option_df if historical_option_df is not None else _empty_historical_option_surges(), ctype)
        return note
    near["historical_options_note"] = near.apply(_hist_note_for_row, axis=1)
    def signal_to_50(r):
        opt_price = r.get("option_price")
        opt_price = float(opt_price) if not pd.isna(opt_price) else 0.0
        if opt_price <= 0:
            return "No valid option price"
        multiple = 50 / opt_price
        if 1 <= opt_price <= 10 and r.get("option_surge_score", 0) >= 80:
            return f"High watch: ${opt_price:.2f} contract would need {multiple:.1f}x to reach $50; setup has strong stock/catalyst/liquidity score."
        if 1 <= opt_price <= 10 and r.get("option_surge_score", 0) >= 65:
            return f"Watch: ${opt_price:.2f} contract is in the $1-$10 explosive range; would need {multiple:.1f}x to reach $50."
        if opt_price > 10:
            return f"Higher premium: ${opt_price:.2f}; can still move, but less like the $1-$10 to $50 setup."
        return f"Speculative/cheap: ${opt_price:.2f}; could move fast but liquidity/spread risk is high."
    near["option_50_signal"] = near.apply(signal_to_50, axis=1)
    def why(r):
        opt_price = r.get("option_price")
        opt_price = opt_price if not pd.isna(safe_float(opt_price, np.nan)) else r.get("lastPrice")
        return (f"{ctype.upper()} contract near the stock price with stock Surge Score {safe_float(stock_row.get('surge_score'), 0):.1f}; "
                f"option price {fmt_money(opt_price)} if quoted; volume {safe_int(r.get('volume'))}; "
                f"open interest {safe_int(r.get('openInterest'))}; spread {fmt_pct(r.get('spread_pct'))} if quoted. "
                f"Designed to flag liquid $1-$10 contracts that could reprice sharply if the stock/ETF accelerates.")
    near["why_contract"] = near.apply(why, axis=1)
    def risk_note(r):
        notes=[]
        sp=r.get("spread_pct")
        if not pd.isna(sp) and sp>25: notes.append("wide spread")
        if (r.get("volume") or 0)<10: notes.append("low option volume")
        if (r.get("openInterest") or 0)<50: notes.append("low open interest")
        op=safe_float(r.get("option_price"), 0)
        if op<1: notes.append("very cheap/speculative contract")
        if op>20: notes.append("higher premium contract")
        return "; ".join(notes) if notes else "Liquidity/spread acceptable from available data; still monitor IV and time decay."
    near["contract_risk"] = near.apply(risk_note, axis=1)
    return near


def options_watchlist_for_ticker(ticker: str, stock_row: Dict, max_contracts: int = 5, option_memory_df: Optional[pd.DataFrame] = None, historical_option_df: Optional[pd.DataFrame] = None) -> pd.DataFrame:
    expirations = fetch_options_expirations(ticker)
    if not expirations:
        return pd.DataFrame()
    # use nearest two expirations because 0DTE/weeklies can explode, while next week can reduce theta risk
    expirations = expirations[:2]
    price = stock_row.get("price")
    if price is None or pd.isna(price) or price <= 0:
        try:
            q = fetch_quote_info(ticker)
            price = float(q.get("last_price") or q.get("lastPrice") or q.get("regularMarketPrice") or 0)
        except Exception:
            price = 0
    bias, bias_reason = decide_option_bias(stock_row)
    all_rows = []
    for exp in expirations:
        calls, puts = fetch_option_chain(ticker, exp)
        if bias in ["CALL", "WATCH"]:
            c = _prepare_option_side(calls, "call", price, exp, stock_row, option_memory_df, historical_option_df)
            if not c.empty:
                c["bias_reason"] = bias_reason
                all_rows.append(c)
        if bias in ["PUT", "WATCH"]:
            p = _prepare_option_side(puts, "put", price, exp, stock_row, option_memory_df, historical_option_df)
            if not p.empty:
                p["bias_reason"] = bias_reason
                all_rows.append(p)
    if not all_rows:
        return pd.DataFrame()
    near = pd.concat(all_rows, ignore_index=True)
    # Prefer $1-$10 contracts, but keep liquid higher premium contracts too
    near["explosive_price_range"] = near["option_price"].between(1, 10, inclusive="both")
    near = near.sort_values(["option_surge_score", "explosive_price_range"], ascending=[False, False])
    cols = ["ticker", "contractSymbol", "contract_type", "bias", "expiration", "strike", "underlying_price", "option_price", "lastPrice", "bid", "ask", "volume", "openInterest", "impliedVolatility", "spread_pct", "distance_pct", "option_surge_score", "option_50_signal", "why_contract", "contract_risk", "bias_reason", "historical_options_note", "stock_catalyst", "stock_surge_score", "stock_risk_score"]
    return near[[c for c in cols if c in near.columns]].head(max_contracts)

def discover_candidates(mode: str, manual: str, alpaca_key: str = "", alpaca_secret: str = "") -> Tuple[List[str], pd.DataFrame]:
    tickers = []
    source_rows = []
    if mode in ["Manual tickers", "Auto + manual"]:
        for x in [x.strip().upper() for x in manual.replace("\n", ",").split(",") if x.strip()]:
            tickers.append(x); source_rows.append({"ticker": x, "source": "manual"})
    if mode in ["Auto-discover candidates", "Auto + manual"]:
        tickers.extend(DEFAULT_TICKERS + BIOTECH_WATCH)
        for t in DEFAULT_TICKERS + BIOTECH_WATCH:
            source_rows.append({"ticker": t, "source": "built-in watch universe"})
        for scr_id, label in SCREENER_SOURCES:
            for t in fetch_yahoo_screener(scr_id, count=100):
                tickers.append(t); source_rows.append({"ticker": t, "source": label})
        for t in fetch_stocktwits_trending():
            tickers.append(t); source_rows.append({"ticker": t, "source": "StockTwits trending"})
        for t in fetch_alpaca_movers(alpaca_key, alpaca_secret):
            tickers.append(t); source_rows.append({"ticker": t, "source": "Alpaca movers"})
    out = []
    seen = set()
    for t in tickers:
        if re.match(r"^[A-Z.\-]{1,7}$", t) and t not in seen:
            out.append(t); seen.add(t)
    src_df = pd.DataFrame(source_rows).drop_duplicates() if source_rows else pd.DataFrame(columns=["ticker", "source"])
    return out[:250], src_df


# -----------------------------
# v11 live dashboard additions
# -----------------------------
try:
    from streamlit_autorefresh import st_autorefresh
except Exception:
    st_autorefresh = None

st.set_page_config(page_title="Stock Surge Radar AI v19 Live Memory", page_icon="📈", layout="wide") if False else None


def update_outcomes(memory_df: pd.DataFrame) -> pd.DataFrame:
    """Update saved pick performance using recent intraday data when possible.
    This checks how stocks performed after the scan price, including max high after prediction.
    """
    if memory_df.empty:
        return memory_df
    df = memory_df.copy()
    checked_at = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
    for idx, row in df.iterrows():
        ticker = str(row.get("ticker", "")).upper().strip()
        if not ticker or ticker == "NAN":
            continue
        try:
            entry_price = float(row.get("price_at_scan"))
        except Exception:
            continue
        if not entry_price or entry_price <= 0 or pd.isna(entry_price):
            continue
        try:
            scan_ts = pd.to_datetime(row.get("scan_time_utc"), utc=True, errors="coerce")
            if pd.isna(scan_ts):
                scan_ts = pd.to_datetime(row.get("scan_date"), utc=True, errors="coerce")
        except Exception:
            scan_ts = None
        try:
            intraday = fetch_history(ticker, period="5d", interval="5m")
            if intraday is None or intraday.empty:
                hist = yf.download(ticker, period="5d", interval="1d", progress=False, auto_adjust=False)
                if isinstance(hist.columns, pd.MultiIndex):
                    hist.columns = [c[0] for c in hist.columns]
                intraday = hist
            if intraday is None or intraday.empty:
                continue
            d = intraday.copy().dropna()
            if isinstance(d.index, pd.DatetimeIndex) and scan_ts is not None and not pd.isna(scan_ts):
                try:
                    if d.index.tz is None:
                        d.index = d.index.tz_localize("UTC")
                    else:
                        d.index = d.index.tz_convert("UTC")
                    after = d[d.index >= scan_ts]
                    if after.empty:
                        after = d
                except Exception:
                    after = d
            else:
                after = d
            latest_close = float(after["Close"].iloc[-1])
            max_high = float(after["High"].max())
            close_latest = latest_close
            return_latest = (latest_close / entry_price - 1) * 100
            max_high_return = (max_high / entry_price - 1) * 100
            close_return = (close_latest / entry_price - 1) * 100
            df.loc[idx, "return_latest_pct"] = round(return_latest, 2)
            df.loc[idx, "max_high_return_pct"] = round(max_high_return, 2)
            df.loc[idx, "close_return_pct"] = round(close_return, 2)
            df.loc[idx, "hit_10pct"] = max_high_return >= 10
            df.loc[idx, "hit_25pct"] = max_high_return >= 25
            df.loc[idx, "hit_50pct"] = max_high_return >= 50
            df.loc[idx, "hit_100pct"] = max_high_return >= 100
            df.loc[idx, "outcome_checked_at"] = checked_at
        except Exception:
            continue
    save_memory(df)
    return df


def run_surge_scan(tickers, *, finnhub_key="", newsapi_key="", polygon_key="", benzinga_key="", alpaca_key="", alpaca_secret="", alpaca_feed="iex", sec_email="contact@example.com", use_broad_news=True, use_sec_direct=True, macro_headline="", memory_df=None):
    """Run the core scan and return a ranked DataFrame plus supporting news data."""
    rows = []
    news_store = {}
    global_news = fetch_global_market_news() if use_broad_news else []
    memory_df = memory_df if memory_df is not None else _empty_memory()
    for t in tickers:
        t = str(t).upper().strip()
        if not t:
            continue
        try:
            yf_intraday = fetch_history(t, period="5d", interval="5m")
            yf_daily = fetch_daily(t)
            intraday, daily, market_meta = merge_market_data(t, yf_intraday, yf_daily, alpaca_key, alpaca_secret, alpaca_feed=alpaca_feed)
            info = fetch_full_info(t)
            company_name = info.get("shortName") or info.get("longName") or ""
            news = []
            news.extend(fetch_yf_news(t))
            news.extend(fetch_finnhub_news(t, finnhub_key))
            if newsapi_key:
                news.extend(fetch_newsapi(f"{t} stock OR {company_name}", newsapi_key))
            if polygon_key:
                news.extend(fetch_polygon_news(t, polygon_key))
            if benzinga_key:
                news.extend(fetch_benzinga_news(t, benzinga_key))
            if use_broad_news:
                news.extend(fetch_broad_news_for_ticker(t, company_name))
                for gn in global_news:
                    title = (gn.get("title") or "").lower()
                    if t.lower() in title or (company_name and company_name.lower().split()[0] in title) or any(w in title for w in ["fda", "clinical", "ceasefire", "fed", "cpi", "inflation", "premarket", "surge", "offering", "merger"]):
                        news.append(gn)
            if use_sec_direct:
                for f in fetch_sec_recent_filings(t, sec_email):
                    news.append({"title": f.get("title", ""), "url": f.get("url", ""), "published": f.get("date", ""), "source": f.get("source", "SEC EDGAR")})
            unique_news, seen_titles = [], set()
            for n in news:
                title = (n.get("title") or "").strip()
                if title and title not in seen_titles:
                    unique_news.append(n)
                    seen_titles.add(title)
            news = unique_news[:12]
            news_store[t] = news
            catalyst, conf, cwhy = classify_catalyst(news, macro_headline)
            ind = compute_indicators(intraday)
            relvol = relative_volume(t, intraday, daily)
            chg = daily_change(intraday, daily)
            row = score_stock(t, catalyst, conf, relvol, chg, ind, info, news)
            # Override price with the freshest Alpaca value when available, otherwise last intraday/daily close.
            best_price = market_meta.get("last_price") or market_meta.get("mid_price")
            if best_price is None or pd.isna(best_price):
                try:
                    best_price = float(intraday["Close"].iloc[-1]) if not intraday.empty else float(daily["Close"].iloc[-1])
                except Exception:
                    best_price = row.get("price")
            row["price"] = best_price
            row["price_source"] = market_meta.get("price_source", "Yahoo/yfinance")
            row["bar_source"] = market_meta.get("bar_source", "Yahoo/yfinance")
            row["data_quality"] = market_meta.get("data_quality", "OK")
            row["bid"] = market_meta.get("bid", np.nan)
            row["ask"] = market_meta.get("ask", np.nan)
            row["price_age_seconds"] = market_meta.get("price_age_seconds", np.nan)
            row.update(estimate_price_targets(row, daily, intraday))
            # Penalize incomplete data instead of showing misleading perfect/zero scores.
            if row["data_quality"] != "OK":
                row["risk_score"] = min(100, row.get("risk_score", 0) + 10)
                row["surge_score"] = max(0, round(row.get("surge_score", 0) - 5, 1))
            mem_adj, mem_note = memory_adjustment_for_row(row, memory_df)
            row["memory_adjustment"] = mem_adj
            row["memory_note"] = mem_note
            if mem_adj:
                row["surge_score"] = max(0, min(100, round(row.get("surge_score", 0) + mem_adj, 1)))
                row["why_it_might_move"] = row.get("why_it_might_move", "") + " " + mem_note
            row["sec_search"] = sec_links(t)
            row["catalyst_match_note"] = cwhy
            rows.append(row)
        except Exception as e:
            rows.append({
                "ticker": t, "price": np.nan, "daily_change_pct": np.nan, "relative_volume": np.nan,
                "catalyst": "Scan error", "catalyst_confidence": 0, "surge_score": 0, "risk_score": 100,
                "similarity_to_past_movers": 0, "signal_label": "Data issue", "source": "scan", 
                "why_it_might_move": f"Could not scan {t}: {e}", "what_could_fail": "Data unavailable.",
                "price_source": "none", "bar_source": "none", "data_quality": "scan error",
                "memory_adjustment": 0, "memory_note": "", "sec_search": sec_links(t), "catalyst_match_note": ""
            })
    df = pd.DataFrame(rows)
    if df.empty:
        return df, news_store, global_news
    df = df.sort_values("surge_score", ascending=False).reset_index(drop=True)
    if "rank" in df.columns:
        df = df.drop(columns=["rank"])
    df.insert(0, "rank", range(1, len(df) + 1))
    return df, news_store, global_news



def build_signal_memory_profile(stock_memory_df: pd.DataFrame, option_memory_df: pd.DataFrame, historical_option_df: pd.DataFrame) -> pd.DataFrame:
    """Summarize what has actually worked so the dashboard can explain the app's memory."""
    rows = []
    if stock_memory_df is not None and not stock_memory_df.empty:
        s = stock_memory_df.copy()
        s["max_high_return_pct"] = pd.to_numeric(s.get("max_high_return_pct"), errors="coerce")
        s["hit_10pct"] = s.get("hit_10pct", False).astype(str).str.lower().isin(["true", "1", "yes"])
        grp = s.groupby("catalyst", dropna=False).agg(
            examples=("ticker", "count"),
            avg_max_stock_return=("max_high_return_pct", "mean"),
            stock_10pct_hit_rate=("hit_10pct", "mean")
        ).reset_index()
        for _, r in grp.iterrows():
            rows.append({
                "pattern_type": "Stock watchlist memory",
                "catalyst_or_pattern": r.get("catalyst", "Unknown"),
                "examples": int(r.get("examples") or 0),
                "avg_result": round(float(r.get("avg_max_stock_return") or 0), 2),
                "success_rate": round(float(r.get("stock_10pct_hit_rate") or 0) * 100, 1),
                "what_it_means": "This catalyst has produced stock follow-through in saved watchlist picks."
            })
    if option_memory_df is not None and not option_memory_df.empty:
        o = option_memory_df.copy()
        o["option_max_return_pct"] = pd.to_numeric(o.get("option_max_return_pct"), errors="coerce")
        o["option_hit_250pct"] = o.get("option_hit_250pct", False).astype(str).str.lower().isin(["true", "1", "yes"])
        grp = o.groupby(["stock_catalyst", "contract_type"], dropna=False).agg(
            examples=("contractSymbol", "count"),
            avg_max_option_return=("option_max_return_pct", "mean"),
            option_250pct_hit_rate=("option_hit_250pct", "mean")
        ).reset_index()
        for _, r in grp.iterrows():
            rows.append({
                "pattern_type": "Saved option-pick memory",
                "catalyst_or_pattern": f"{r.get('stock_catalyst', 'Unknown')} / {r.get('contract_type', '')}",
                "examples": int(r.get("examples") or 0),
                "avg_result": round(float(r.get("avg_max_option_return") or 0), 2),
                "success_rate": round(float(r.get("option_250pct_hit_rate") or 0) * 100, 1),
                "what_it_means": "This catalyst/contract side has shown strong option follow-through in saved picks."
            })
    if historical_option_df is not None and not historical_option_df.empty:
        h = historical_option_df.copy()
        h["return_pct"] = pd.to_numeric(h.get("return_pct"), errors="coerce")
        h["exploder"] = h.get("exploder", False).astype(bool)
        grp = h.groupby(["catalyst", "contract_type"], dropna=False).agg(
            examples=("ticker", "count"),
            avg_historical_return=("return_pct", "mean"),
            historical_exploder_rate=("exploder", "mean")
        ).reset_index()
        for _, r in grp.iterrows():
            rows.append({
                "pattern_type": "Uploaded historical option exploders",
                "catalyst_or_pattern": f"{r.get('catalyst', 'Unknown')} / {r.get('contract_type', '')}",
                "examples": int(r.get("examples") or 0),
                "avg_result": round(float(r.get("avg_historical_return") or 0), 2),
                "success_rate": round(float(r.get("historical_exploder_rate") or 0) * 100, 1),
                "what_it_means": "Uploaded past $1-$10 contracts with similar pattern characteristics."
            })
    out = pd.DataFrame(rows)
    if out.empty:
        return out
    return out.sort_values(["success_rate", "avg_result", "examples"], ascending=[False, False, False]).reset_index(drop=True)


def build_upcoming_option_surge_matches(opt_df: pd.DataFrame, stock_df: pd.DataFrame, option_memory_df: pd.DataFrame, historical_option_df: pd.DataFrame) -> pd.DataFrame:
    """Create the main list the user asked for: upcoming call/put contracts that match past option explosions."""
    if opt_df is None or opt_df.empty:
        return pd.DataFrame()
    df = opt_df.copy()
    if stock_df is not None and not stock_df.empty:
        merge_cols = [c for c in ["ticker", "catalyst_confidence", "relative_volume", "vwap_signal", "similarity_to_past_movers", "signal_label", "why_it_might_move", "what_could_fail", "top_news"] if c in stock_df.columns]
        if "ticker" in merge_cols:
            df = df.merge(stock_df[merge_cols].drop_duplicates("ticker"), on="ticker", how="left", suffixes=("", "_stock"))
    # numeric cleanup
    for c in ["option_surge_score", "stock_surge_score", "stock_risk_score", "spread_pct", "volume", "openInterest", "option_price", "impliedVolatility", "relative_volume", "catalyst_confidence", "similarity_to_past_movers"]:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce").fillna(0)
    df["explosive_price_range"] = df["option_price"].between(1, 10, inclusive="both")
    df["liquidity_score"] = np.minimum(100, np.log1p(df.get("volume", 0).clip(lower=0)) * 18 + np.log1p(df.get("openInterest", 0).clip(lower=0)) * 12 - np.maximum(0, df.get("spread_pct", 0) - 10) * 1.4)
    df["liquidity_score"] = df["liquidity_score"].clip(0, 100).round(1)
    # Historical option pattern confidence from notes + direct adjustment helper
    hist_scores = []
    hist_notes = []
    for _, r in df.iterrows():
        stock_row = {
            "ticker": r.get("ticker"), "catalyst": r.get("stock_catalyst"), "sector": r.get("sector", ""),
            "surge_score": r.get("stock_surge_score"), "risk_score": r.get("stock_risk_score")
        }
        adj, note = historical_option_adjustment(stock_row, historical_option_df if historical_option_df is not None else _empty_historical_option_surges(), str(r.get("contract_type", "call")))
        hist_scores.append(round(adj * 6.67, 1))  # convert max 15 adjustment to 0-100-ish confidence component
        hist_notes.append(note)
    df["historical_pattern_match"] = hist_scores
    df["historical_match_note"] = hist_notes
    # Saved memory confidence
    mem_scores = []
    mem_notes = []
    for _, r in df.iterrows():
        stock_row = {"catalyst": r.get("stock_catalyst")}
        adj, note = option_memory_adjustment(stock_row, option_memory_df if option_memory_df is not None else _empty_option_memory(), str(r.get("contract_type", "call")))
        mem_scores.append(round(adj * 10, 1))
        mem_notes.append(note)
    df["saved_memory_match"] = mem_scores
    df["saved_memory_note"] = mem_notes
    # Upcoming Options Surge Score: rank cheap/liquid contracts with stock signal + history + catalyst + technical confirmation.
    df["upcoming_option_surge_score"] = (
        df.get("option_surge_score", 0) * 0.35 +
        df.get("stock_surge_score", 0) * 0.20 +
        df.get("catalyst_confidence", 0) * 0.10 +
        df.get("relative_volume", 0).clip(0, 25) * 1.0 +
        df.get("similarity_to_past_movers", 0) * 0.10 +
        df["historical_pattern_match"] * 0.10 +
        df["saved_memory_match"] * 0.05 +
        df["liquidity_score"] * 0.10 +
        np.where(df["explosive_price_range"], 8, 0) -
        np.maximum(0, df.get("spread_pct", 0) - 25) * 0.4 -
        np.maximum(0, df.get("stock_risk_score", 0) - 85) * 0.25
    ).clip(0, 100).round(1)
    def setup_stage(r):
        if r.get("upcoming_option_surge_score", 0) >= 85 and r.get("liquidity_score", 0) >= 40:
            return "High-priority watch"
        if r.get("upcoming_option_surge_score", 0) >= 70:
            return "Watch closely"
        if r.get("upcoming_option_surge_score", 0) >= 55:
            return "Early signal"
        return "Weak/monitor only"
    df["setup_stage"] = df.apply(setup_stage, axis=1)
    def action_text(r):
        side = str(r.get("contract_type", "option")).upper()
        return (f"Watch {side} only if the underlying confirms with volume, VWAP hold/break, and news confirmation. "
                f"Avoid chasing if spread widens, volume fades, or price breaks invalidation level.")
    df["watch_action"] = df.apply(action_text, axis=1)
    def why_match(r):
        parts = []
        if r.get("explosive_price_range", False): parts.append("$1-$10 contract range")
        if r.get("catalyst_confidence", 0) >= 60: parts.append("clear catalyst/news signal")
        if r.get("relative_volume", 0) >= 5: parts.append(f"{r.get('relative_volume'):.1f}x relative volume")
        if r.get("historical_pattern_match", 0) >= 30: parts.append("matches uploaded historical option exploders")
        if r.get("saved_memory_match", 0) >= 20: parts.append("matches prior saved option winners")
        if r.get("liquidity_score", 0) >= 50: parts.append("acceptable liquidity/spread score")
        if not parts: parts.append("low/early evidence only")
        return "; ".join(parts)
    df["why_it_matches_past_exploders"] = df.apply(why_match, axis=1)
    cols = [
        "ticker", "contractSymbol", "contract_type", "bias", "expiration", "strike", "underlying_price", "option_price",
        "upcoming_option_surge_score", "setup_stage", "stock_catalyst", "catalyst_confidence", "relative_volume",
        "liquidity_score", "option_surge_score", "historical_pattern_match", "saved_memory_match", "option_50_signal",
        "why_it_matches_past_exploders", "watch_action", "contract_risk", "historical_match_note", "saved_memory_note", "top_news"
    ]
    df = df.sort_values("upcoming_option_surge_score", ascending=False)
    return df[[c for c in cols if c in df.columns]].reset_index(drop=True)


def render_learning_summary(stock_memory_df: pd.DataFrame, option_memory_df: pd.DataFrame, historical_option_df: pd.DataFrame):
    st.subheader("🧠 Pattern Memory: What Has Actually Worked")
    st.caption("This summarizes stock picks, saved option picks, and uploaded last-month option exploders so the app can favor patterns that have worked before.")
    prof = build_signal_memory_profile(stock_memory_df, option_memory_df, historical_option_df)
    if prof.empty:
        st.info("No learning memory yet. Run scans, save picks, update performance, and upload historical option exploders to build the memory.")
    else:
        st.dataframe(prof.head(30), use_container_width=True, hide_index=True)
        best = prof.iloc[0]
        st.success(f"Strongest learned pattern so far: {best['catalyst_or_pattern']} | Success rate: {best['success_rate']}% | Avg result: {best['avg_result']} | Examples: {int(best['examples'])}")


def render_watchlist(df, title="Top 20 Live Next Surge Watchlist", top_n=20):
    st.subheader(title)
    st.caption("Ranks possible next surge candidates using news/catalysts, SEC filings, VWAP, volume, price acceleration, technicals, macro/biotech weighting, risk, and memory from previous picks.")
    if df.empty:
        st.info("No candidates found yet.")
        return
    cols = ["rank", "ticker", "price", "bid", "ask", "price_age_seconds", "price_source", "bar_source", "data_quality", "daily_change_pct", "relative_volume", "target_1", "target_2", "stop_loss", "target_confidence", "catalyst", "catalyst_confidence", "surge_score", "risk_score", "similarity_to_past_movers", "memory_adjustment", "signal_label", "why_it_might_move", "target_reason", "what_could_fail"]
    cols = [c for c in cols if c in df.columns]
    st.dataframe(df.head(top_n)[cols], use_container_width=True, hide_index=True)


def render_single_stock(ticker, settings, memory_df):
    ticker = str(ticker).upper().strip()
    if not ticker:
        return
    st.subheader(f"🔎 Individual Stock Research: {ticker}")
    with st.spinner(f"Researching {ticker}..."):
        df_one, news_store, _ = run_surge_scan([ticker], memory_df=memory_df, **settings)
    if df_one.empty:
        st.warning("No data found for this ticker.")
        return
    r = df_one.iloc[0]
    c1, c2, c3, c4, c5, c6 = st.columns(6)
    c1.metric("Live Price", fmt_money(r.get("price")))
    c2.metric("Surge Score", r.get("surge_score", 0))
    c3.metric("Target 1", fmt_money(r.get("target_1")))
    c4.metric("Target 2", fmt_money(r.get("target_2")))
    c5.metric("Risk Score", r.get("risk_score", 0))
    c6.metric("Rel Volume", r.get("relative_volume", 0))
    st.caption(f"Price source: {r.get('price_source', 'unknown')} | Bar source: {r.get('bar_source', 'unknown')} | Price age seconds: {r.get('price_age_seconds', 'n/a')}")
    st.write("**Catalyst:**", r.get("catalyst", "Unknown"))
    st.write("**Why it might move:**", r.get("why_it_might_move", ""))
    st.write("**What could make it fail:**", r.get("what_could_fail", ""))
    st.write("**Price target note:**", r.get("target_reason", ""))
    st.write("**Memory note:**", r.get("memory_note", ""))
    st.write("**SEC filing search:**", r.get("sec_search", ""))
    news = news_store.get(ticker, [])
    if news:
        st.write("**Recent headlines / research sources:**")
        for n in news[:8]:
            title = n.get("title") or "Untitled"
            url = n.get("url") or ""
            source = n.get("source") or "news"
            if url:
                st.markdown(f"- [{title}]({url}) — {source}")
            else:
                st.markdown(f"- {title} — {source}")
    chart_df = fetch_history(ticker, period="5d", interval="5m")
    if not chart_df.empty:
        d = chart_df.copy()
        typical = (d["High"] + d["Low"] + d["Close"]) / 3
        d["VWAP"] = ((typical * d["Volume"]).cumsum() / d["Volume"].replace(0, np.nan).cumsum()).ffill()
        fig = go.Figure()
        fig.add_trace(go.Candlestick(x=d.index, open=d["Open"], high=d["High"], low=d["Low"], close=d["Close"], name="Price"))
        fig.add_trace(go.Scatter(x=d.index, y=d["VWAP"], name="VWAP", mode="lines"))
        fig.update_layout(height=500, margin=dict(l=10, r=10, t=30, b=10), xaxis_rangeslider_visible=False)
        st.plotly_chart(fig, use_container_width=True)




# -------------------------------
# v15 Deep Learning / Memory Engine
# -------------------------------
def _pct_true(series):
    try:
        if len(series) == 0:
            return 0.0
        return round(float(pd.Series(series).fillna(False).astype(bool).mean() * 100), 1)
    except Exception:
        return 0.0


def build_catalyst_hit_rate_table(memory_df: pd.DataFrame) -> pd.DataFrame:
    """Summarize which catalyst types actually produced follow-through after being picked."""
    if memory_df is None or memory_df.empty or "catalyst" not in memory_df.columns:
        return pd.DataFrame()
    df = memory_df.copy()
    for col in ["max_high_return_pct", "return_latest_pct"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    rows = []
    for cat, g in df.groupby(df["catalyst"].fillna("Unknown")):
        picks = len(g)
        if picks == 0:
            continue
        rows.append({
            "catalyst_type": cat,
            "picks_saved": picks,
            "avg_max_stock_return_%": round(float(g.get("max_high_return_pct", pd.Series(dtype=float)).mean()), 2) if "max_high_return_pct" in g else np.nan,
            "avg_latest_stock_return_%": round(float(g.get("return_latest_pct", pd.Series(dtype=float)).mean()), 2) if "return_latest_pct" in g else np.nan,
            "hit_10%": _pct_true(g.get("hit_10pct", [])),
            "hit_25%": _pct_true(g.get("hit_25pct", [])),
            "hit_50%": _pct_true(g.get("hit_50pct", [])),
            "hit_100%": _pct_true(g.get("hit_100pct", [])),
            "fade_or_failed_%": round(float((pd.to_numeric(g.get("max_high_return_pct", pd.Series([0]*len(g))), errors="coerce").fillna(0) < 5).mean() * 100), 1),
        })
    out = pd.DataFrame(rows)
    if out.empty:
        return out
    return out.sort_values(["hit_25%", "avg_max_stock_return_%", "picks_saved"], ascending=[False, False, False]).reset_index(drop=True)


def build_option_hit_rate_table(option_memory_df: pd.DataFrame, historical_option_df: pd.DataFrame) -> pd.DataFrame:
    """Combine saved option outcomes and uploaded exploders to learn contract setups."""
    frames = []
    if option_memory_df is not None and not option_memory_df.empty:
        om = option_memory_df.copy()
        om["source"] = "saved_app_picks"
        om["entry_price"] = pd.to_numeric(om.get("option_price_at_scan"), errors="coerce")
        om["max_return_pct"] = pd.to_numeric(om.get("option_max_return_pct"), errors="coerce")
        om["reached_50"] = om.get("option_reached_50_dollars", False)
        om["exploder"] = pd.to_numeric(om.get("option_max_return_pct", 0), errors="coerce").fillna(0) >= 250
        om["dte_bucket"] = "saved_contract"
        frames.append(om)
    if historical_option_df is not None and not historical_option_df.empty:
        h = historical_option_df.copy()
        h["source"] = "uploaded_historical_exploders"
        h["entry_price"] = pd.to_numeric(h.get("entry_price"), errors="coerce")
        h["max_return_pct"] = pd.to_numeric(h.get("return_pct"), errors="coerce")
        h["reached_50"] = h.get("reached_50", False)
        h["contract_type"] = h.get("contract_type", "unknown")
        h["stock_catalyst"] = h.get("catalyst", "Unknown")
        h["dte_bucket"] = pd.cut(pd.to_numeric(h.get("dte", np.nan), errors="coerce"), bins=[-1,0,7,30,90,999], labels=["0DTE", "1-7D", "8-30D", "31-90D", "90D+"])
        frames.append(h)
    if not frames:
        return pd.DataFrame()
    df = pd.concat(frames, ignore_index=True, sort=False)
    df["contract_type"] = df.get("contract_type", "unknown").fillna("unknown").astype(str).str.lower()
    df["stock_catalyst"] = df.get("stock_catalyst", df.get("catalyst", "Unknown")).fillna("Unknown")
    df["price_bucket"] = pd.cut(pd.to_numeric(df["entry_price"], errors="coerce"), bins=[0,1,3,5,10,9999], labels=["<$1", "$1-$3", "$3-$5", "$5-$10", ">$10"])
    rows = []
    group_cols = ["contract_type", "price_bucket", "stock_catalyst"]
    for keys, g in df.dropna(subset=["price_bucket"]).groupby(group_cols):
        ctype, price_bucket, cat = keys
        examples = len(g)
        if examples < 1:
            continue
        max_ret = pd.to_numeric(g.get("max_return_pct"), errors="coerce")
        rows.append({
            "contract_type": ctype,
            "entry_price_bucket": str(price_bucket),
            "catalyst_type": cat,
            "examples": examples,
            "avg_max_option_return_%": round(float(max_ret.mean()), 2) if not max_ret.dropna().empty else np.nan,
            "hit_100%": round(float((max_ret.fillna(0) >= 100).mean() * 100), 1),
            "hit_250%": round(float((max_ret.fillna(0) >= 250).mean() * 100), 1),
            "hit_500%": round(float((max_ret.fillna(0) >= 500).mean() * 100), 1),
            "reached_$50_%": _pct_true(g.get("reached_50", [])),
        })
    out = pd.DataFrame(rows)
    if out.empty:
        return out
    return out.sort_values(["hit_250%", "avg_max_option_return_%", "examples"], ascending=[False, False, False]).reset_index(drop=True)


def add_v15_option_labels(opt_df: pd.DataFrame, option_patterns: pd.DataFrame) -> pd.DataFrame:
    """Add probability-style labels, avoid labels, and entry timing notes to current option contracts."""
    if opt_df is None or opt_df.empty:
        return pd.DataFrame()
    out = opt_df.copy()
    scores = pd.to_numeric(out.get("option_surge_score", 0), errors="coerce").fillna(0)
    def prob_label(score):
        if score >= 90: return "Extreme signal / extreme risk"
        if score >= 78: return "High signal"
        if score >= 62: return "Medium signal"
        return "Low/Watch only"
    out["option_explosion_signal"] = scores.apply(prob_label)
    avoid = []
    timing = []
    for _, r in out.iterrows():
        reasons=[]; time_notes=[]
        spread = pd.to_numeric(pd.Series([r.get("spread_pct")]), errors="coerce").iloc[0]
        vol = pd.to_numeric(pd.Series([r.get("volume")]), errors="coerce").fillna(0).iloc[0]
        oi = pd.to_numeric(pd.Series([r.get("openInterest")]), errors="coerce").fillna(0).iloc[0]
        dist = abs(pd.to_numeric(pd.Series([r.get("distance_pct")]), errors="coerce").fillna(999).iloc[0])
        price = pd.to_numeric(pd.Series([r.get("option_price")]), errors="coerce").fillna(0).iloc[0]
        if spread and spread > 20: reasons.append("spread too wide")
        if vol < 10: reasons.append("low option volume")
        if oi < 25: reasons.append("low open interest")
        if dist > 12: reasons.append("strike far from current price")
        if price <= 0: reasons.append("no valid option price")
        if str(r.get("contract_risk", "")).lower().find("wide") >= 0: reasons.append("liquidity risk")
        bias = str(r.get("bias", "watch")).lower()
        if "call" in bias or str(r.get("contract_type", "")).lower() == "call":
            time_notes.append("Confirm underlying holds above VWAP and breaks/holds high-of-day before chasing calls")
        elif "put" in bias or str(r.get("contract_type", "")).lower() == "put":
            time_notes.append("Confirm underlying loses VWAP/support with rising volume before chasing puts")
        else:
            time_notes.append("Watch only until direction confirms with volume and VWAP")
        if vol > 100 and oi > 100: time_notes.append("liquidity confirmation improving")
        avoid.append("Avoid: " + "; ".join(sorted(set(reasons))) if reasons else "No major avoid flag, still high risk")
        timing.append("; ".join(time_notes))
    out["avoid_warning"] = avoid
    out["entry_timing_note"] = timing
    if option_patterns is not None and not option_patterns.empty:
        out["historical_pattern_note"] = "Compared against saved/app and uploaded historical option exploder patterns."
    else:
        out["historical_pattern_note"] = "No historical option exploder dataset loaded yet; upload/save more outcomes for stronger learning."
    return out


def build_daily_review(memory_df: pd.DataFrame, option_memory_df: pd.DataFrame, historical_option_df: pd.DataFrame) -> Tuple[pd.DataFrame, List[str]]:
    """Create an after-market style review and tomorrow's learned rules."""
    rows = []
    rules = []
    if memory_df is not None and not memory_df.empty:
        m = memory_df.copy()
        m["max_high_return_pct"] = pd.to_numeric(m.get("max_high_return_pct"), errors="coerce")
        m["return_latest_pct"] = pd.to_numeric(m.get("return_latest_pct"), errors="coerce")
        if not m["max_high_return_pct"].dropna().empty:
            best = m.sort_values("max_high_return_pct", ascending=False).iloc[0]
            rows.append({"review_item":"Best saved stock pick", "result": f"{best.get('ticker')} max move {best.get('max_high_return_pct')}%", "lesson": f"Catalyst: {best.get('catalyst')} | Score at scan: {best.get('surge_score')}"})
        cat = build_catalyst_hit_rate_table(m)
        if not cat.empty:
            best_cat = cat.iloc[0]
            rules.append(f"Prioritize {best_cat['catalyst_type']} when volume/VWAP confirm; saved hit_25% rate {best_cat['hit_25%']}%.")
            weak = cat.sort_values("fade_or_failed_%", ascending=False).iloc[0]
            rules.append(f"Be careful with {weak['catalyst_type']} if volume does not confirm; fade/failed rate {weak['fade_or_failed_%']}%.")
            rows.append({"review_item":"Best catalyst type", "result": str(best_cat['catalyst_type']), "lesson": f"Avg max return {best_cat['avg_max_stock_return_%']}%, +25% hit rate {best_cat['hit_25%']}%"})
    opt_patterns = build_option_hit_rate_table(option_memory_df, historical_option_df)
    if not opt_patterns.empty:
        op = opt_patterns.iloc[0]
        rows.append({"review_item":"Best option pattern", "result": f"{op['contract_type']} {op['entry_price_bucket']} + {op['catalyst_type']}", "lesson": f"Avg max return {op['avg_max_option_return_%']}%, 250% hit rate {op['hit_250%']}%, reached $50 {op['reached_$50_%']}%"})
        rules.append(f"For options, watch {op['contract_type']} contracts in the {op['entry_price_bucket']} range when catalyst is {op['catalyst_type']} and liquidity is strong.")
    if not rules:
        rules = ["Build more memory: run scans, save Top 20, update outcomes, and upload historical $1-$10 option exploders."]
    return pd.DataFrame(rows), rules


def render_v15_learning_engine(memory_df: pd.DataFrame, option_memory_df: pd.DataFrame, historical_option_df: pd.DataFrame):
    st.subheader("🧠 v15 Learning Engine: What Worked, What Failed, What To Watch Next")
    st.caption("This section turns saved picks and historical option exploders into memory. It looks at winners, losers, catalyst hit rates, option contract patterns, avoid signals, and tomorrow's learned rules.")
    tab1, tab2, tab3, tab4, tab5 = st.tabs(["Stock Catalyst Hit Rates", "Option Exploder Patterns", "Current Option Signals", "Daily Review", "Memory Quality"])
    with tab1:
        cat = build_catalyst_hit_rate_table(memory_df)
        if cat.empty:
            st.info("No stock outcome memory yet. Save Top 20 picks and update performance later to build catalyst hit rates.")
        else:
            st.dataframe(cat, use_container_width=True, hide_index=True)
            st.download_button("Download catalyst hit-rate memory CSV", cat.to_csv(index=False), "catalyst_hit_rates.csv", "text/csv")
    with tab2:
        opt_patterns = build_option_hit_rate_table(option_memory_df, historical_option_df)
        if opt_patterns.empty:
            st.info("No option pattern memory yet. Save option picks and/or upload last-month $1-$10 option exploders.")
        else:
            st.dataframe(opt_patterns.head(100), use_container_width=True, hide_index=True)
            st.download_button("Download option exploder pattern memory CSV", opt_patterns.to_csv(index=False), "option_exploder_patterns.csv", "text/csv")
    with tab3:
        current_options = st.session_state.get("last_options_df", pd.DataFrame())
        opt_patterns = build_option_hit_rate_table(option_memory_df, historical_option_df)
        labeled = add_v15_option_labels(current_options, opt_patterns)
        if labeled.empty:
            st.info("Run a scan with Options Watchlist enabled to see current option explosion signals, avoid labels, and entry timing notes.")
        else:
            show = ["ticker", "contractSymbol", "contract_type", "bias", "option_price", "strike", "expiration", "volume", "openInterest", "spread_pct", "option_surge_score", "option_explosion_signal", "option_50_signal", "avoid_warning", "entry_timing_note", "why_contract"]
            st.dataframe(labeled[[c for c in show if c in labeled.columns]].head(50), use_container_width=True, hide_index=True)
            st.download_button("Download current option signals with avoid/timing labels", labeled.to_csv(index=False), "current_option_signals_v17.csv", "text/csv")
    with tab4:
        review, rules = build_daily_review(memory_df, option_memory_df, historical_option_df)
        if review.empty:
            st.info("No daily review yet. Build memory by saving scans and updating outcomes.")
        else:
            st.dataframe(review, use_container_width=True, hide_index=True)
        st.write("**Tomorrow's learned rules:**")
        for r in rules:
            st.markdown(f"- {r}")
    with tab5:
        stock_count = 0 if memory_df is None else len(memory_df)
        opt_count = 0 if option_memory_df is None else len(option_memory_df)
        hist_count = 0 if historical_option_df is None else len(historical_option_df)
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Saved stock picks", stock_count)
        c2.metric("Saved option picks", opt_count)
        c3.metric("Historical option exploders", hist_count)
        total = stock_count + opt_count + hist_count
        if total < 50:
            quality = "Early / needs more examples"
        elif total < 250:
            quality = "Developing memory"
        else:
            quality = "Stronger pattern memory"
        c4.metric("Memory quality", quality)
        st.caption("Accuracy improves when the app saves both winners and losers. Do not only upload winning contracts. Failed setups teach the app what to avoid.")



def get_secret_value(name: str, default: str = "") -> str:
    """Read a Streamlit secret safely without requiring it to exist."""
    try:
        value = st.secrets.get(name, default)
        return str(value) if value is not None else default
    except Exception:
        return default

st.title("📈 Stock Surge Radar AI v19 Live Memory")
st.caption("V19 live dashboard upgrade: lower-latency Alpaca prices, automatic memory, safer option formatting, live price targets, and clearer data freshness.")
st.caption("Live Top 20 watchlist + options surge matches + deeper learning/memory engine")
st.warning(DISCLAIMER)

with st.sidebar:
    st.header("Live Scan Settings")
    mode = st.radio("Ticker source", ["Auto-discover candidates", "Manual tickers", "Auto + manual"], index=0)
    manual = st.text_area("Manual tickers", "IWM, SPY, QQQ, XBI, SOUN, PLTR, NVDA, AMD, GME, AMC")
    max_names = st.slider("Max tickers to research per refresh", 10, 200, 60, step=10)
    top_n = st.slider("Top picks shown on dashboard", 10, 50, 20, step=5)
    st.subheader("Live Updating")
    live_auto = st.checkbox("Auto-refresh dashboard", value=False)
    refresh_seconds = st.slider("Refresh interval in seconds", 1, 300, 15, step=1)
    st.caption("1-second refresh is possible but can hit API/data limits. For web deployment, 15-60 seconds is more reliable unless you add paid real-time APIs.")
    st.subheader("Optional API Keys")
    default_finnhub = get_secret_value("FINNHUB_API_KEY")
    default_newsapi = get_secret_value("NEWSAPI_KEY")
    default_polygon = get_secret_value("POLYGON_API_KEY") or get_secret_value("MASSIVE_API_KEY")
    default_benzinga = get_secret_value("BENZINGA_API_KEY")
    default_alpaca_key = get_secret_value("ALPACA_API_KEY")
    default_alpaca_secret = get_secret_value("ALPACA_SECRET_KEY")
    default_alpaca_paper = get_secret_value("ALPACA_PAPER", "true")
    default_alpaca_feed = get_secret_value("ALPACA_DATA_FEED", "iex").lower()

    finnhub_key = st.text_input("Finnhub API key", value=default_finnhub, type="password", help="Best added in Streamlit Settings > Secrets as FINNHUB_API_KEY.")
    newsapi_key = st.text_input("NewsAPI key", value=default_newsapi, type="password")
    polygon_key = st.text_input("Polygon/Massive API key", value=default_polygon, type="password")
    benzinga_key = st.text_input("Benzinga API key", value=default_benzinga, type="password")
    alpaca_key = st.text_input("Alpaca API key", value=default_alpaca_key, type="password")
    alpaca_secret = st.text_input("Alpaca secret key", value=default_alpaca_secret, type="password")
    alpaca_feed = st.selectbox("Alpaca data feed", ["iex", "sip"], index=0 if default_alpaca_feed != "sip" else 1, help="IEX is usually available to free/paper accounts. SIP is consolidated real-time only if your Alpaca plan has permission.")
    st.caption("Live price mode uses Alpaca latest trade/quote with a 5-second cache. IEX is live for the IEX venue, not the full consolidated tape. Use SIP/Polygon for exchange-grade consolidated real-time.")
    active_sources = []
    if finnhub_key:
        active_sources.append("Finnhub")
    if newsapi_key:
        active_sources.append("NewsAPI")
    if polygon_key:
        active_sources.append("Polygon/Massive")
    if benzinga_key:
        active_sources.append("Benzinga")
    if alpaca_key and alpaca_secret:
        active_sources.append("Alpaca")
    st.caption("Active API sources: " + (", ".join(active_sources) if active_sources else "Yahoo/yfinance fallback only"))
    sec_email = st.text_input("SEC User-Agent email", "contact@example.com")
    use_broad_news = st.checkbox("Use broad RSS/Google News research", value=True)
    use_sec_direct = st.checkbox("Use direct SEC filing scanner", value=True)
    macro_headline = st.text_area("Paste breaking macro headline/news", "")
    include_options = st.checkbox("Build options watchlist", value=True)
    st.subheader("Memory / Learning")
    uploaded_memory = st.file_uploader("Optional: upload saved stock memory CSV", type=["csv"])
    uploaded_option_memory = st.file_uploader("Optional: upload saved options memory CSV", type=["csv"])
    uploaded_historical_options = st.file_uploader("Optional: upload last-month historical option surges CSV", type=["csv"], help="Use this to teach the app which $1-$10 call/put contracts actually exploded last month. Columns can include ticker, contract_type, entry_price, max_price, catalyst, headline, relative_volume, vwap_signal, dte.")
    auto_save_memory = st.checkbox("Save current Top 20 picks to memory", value=True)
    save_only_manual = st.checkbox("Only save memory on manual button click", value=False)
    update_memory_now = st.checkbox("Update previous-pick performance each run", value=True)
    run = st.button("Run Live Surge Scan", type="primary")

if live_auto and st_autorefresh is not None:
    st_autorefresh(interval=refresh_seconds * 1000, key="live_surge_refresh")
elif live_auto and st_autorefresh is None:
    st.info("Auto-refresh package is not installed yet. Add streamlit-autorefresh to requirements.txt, or click Run Live Surge Scan manually.")

settings = dict(
    finnhub_key=finnhub_key,
    newsapi_key=newsapi_key,
    polygon_key=polygon_key,
    benzinga_key=benzinga_key,
    alpaca_key=alpaca_key,
    alpaca_secret=alpaca_secret,
    alpaca_feed=alpaca_feed,
    sec_email=sec_email,
    use_broad_news=use_broad_news,
    use_sec_direct=use_sec_direct,
    macro_headline=macro_headline,
)

st.markdown("""
### What v19 adds
- Builds a **Top 20 live watchlist** of stocks most likely to surge based on news, catalysts, SEC filings, VWAP, relative volume, technicals, macro/biotech signals, and memory from previous scans.
- Includes a **single-stock research search box** so you can analyze any ticker instantly.
- Adds an **Options Call/Put Direction Engine** with contracts ranked by option surge potential.
- Focuses on **$1-$10 contracts** that could reprice aggressively toward large moves such as $50 if the underlying accelerates.
- Saves previous stock and option watchlist picks and tracks how they performed after the prediction.
- Learns which catalyst types, stock setups, and option setups have been working, then applies that memory to future scores.
- Adds **last-month historical options surge learning** so you can upload past calls/puts that went from $1-$10 to large prices like $50, then use those patterns to score current contracts.
- Adds **v15 Learning Engine**: pre-surge memory, winners + losers, catalyst hit rates, option-pattern hit rates, avoid labels, entry timing notes, daily review, and tomorrow's learned rules.
""")

with st.expander("News and data source coverage", expanded=False):
    st.dataframe(pd.DataFrame(SOURCE_COVERAGE), use_container_width=True, hide_index=True)
    st.caption("No web app can literally monitor every source on the internet without paid data feeds. This scanner combines public feeds, screeners, SEC data, Google News-style searches, social trending tickers, and optional premium APIs. For true second-by-second accuracy, add Alpaca/Polygon/Benzinga/Reuters-style feeds.")

memory_df = load_memory(uploaded_memory)
option_memory_df = load_option_memory(uploaded_option_memory)
historical_option_df = load_historical_option_surges(uploaded_historical_options)
st.caption(f"Memory loaded: {len(memory_df)} stock pick rows and {len(option_memory_df)} option pick rows. Memory auto-saves to app files during the current deployment; download backups from the Memory section for permanent storage.")

# Always show search section near the top
st.subheader("🔎 Search Any Stock")
search_ticker = st.text_input("Enter a ticker to research", placeholder="Example: IWM, NVDA, HUBC, XBI")
search_go = st.button("Research This Stock")
if search_go and search_ticker.strip():
    render_single_stock(search_ticker, settings, memory_df)

if macro_headline.strip():
    macro_summary, macro_assets = classify_macro_news(macro_headline)
    st.subheader("📰 Breaking News Impact Engine")
    st.write(macro_summary)
    if macro_assets:
        st.write("**Assets to monitor:**", ", ".join(macro_assets))

# Top 20 live dashboard scan
should_scan = run or live_auto
if should_scan:
    with st.spinner("Researching tickers, news, filings, VWAP, volume, options signals, and memory patterns..."):
        tickers_all, source_df = discover_candidates(mode, manual, alpaca_key, alpaca_secret)
        tickers = tickers_all[:max_names]
        if not tickers:
            st.error("No tickers found. Add manual tickers or choose auto-discover.")
            st.stop()
        df, news_store, global_news = run_surge_scan(tickers, memory_df=memory_df, **settings)
        if not source_df.empty and not df.empty:
            src_summary = source_df[source_df["ticker"].isin(df["ticker"].tolist())].groupby("ticker")["source"].apply(lambda x: ", ".join(sorted(set(x))[:4])).reset_index()
            df = df.merge(src_summary, on="ticker", how="left", suffixes=("", "_source"))
            if "source_source" in df.columns:
                df["source"] = df["source_source"].fillna(df.get("source", "auto"))
                df = df.drop(columns=["source_source"])
        st.session_state["last_scan_df"] = df
        st.session_state["last_news_store"] = news_store
        st.session_state["last_global_news"] = global_news
        st.session_state["last_scan_time"] = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC")
        if auto_save_memory and (run or not save_only_manual):
            memory_df = append_scan_to_memory(memory_df, df, rows_to_save=top_n)
            if update_memory_now:
                memory_df = update_outcomes(memory_df)
            st.session_state["memory_df"] = memory_df
else:
    df = st.session_state.get("last_scan_df", pd.DataFrame())
    news_store = st.session_state.get("last_news_store", {})
    global_news = st.session_state.get("last_global_news", [])
    if df.empty:
        st.info("Click **Run Live Surge Scan** to build the Top 20 watchlist. Turn on auto-refresh if you want the dashboard to update continuously.")

if "last_scan_df" in st.session_state and not st.session_state.get("last_scan_df", pd.DataFrame()).empty:
    df = st.session_state["last_scan_df"]
    last_time = st.session_state.get("last_scan_time", "")
    st.caption(f"Last scan: {last_time}")
    render_watchlist(df, top_n=top_n)
    st.download_button("Download current Top Watchlist CSV", df.head(top_n).to_csv(index=False), "top_surge_watchlist.csv", "text/csv")

    st.subheader("🧬 Healthcare / Biotech / FDA Focus")
    bio = df[df["catalyst"].astype(str).str.contains("Biotech|FDA|Clinical", case=False, na=False) | df["sector"].astype(str).str.contains("Health|Biotech|Pharma|Medical", case=False, na=False)]
    if not bio.empty:
        render_watchlist(bio, "Healthcare / Biotech / FDA Watchlist", top_n=min(20, len(bio)))
    else:
        st.info("No high-confidence biotech/FDA names found from the current candidate set.")

    st.subheader("🌎 Macro Options Radar")
    macro_df = df[df["ticker"].isin(MACRO_ETFS)].copy()
    if not macro_df.empty:
        cols = ["ticker", "price", "daily_change_pct", "relative_volume", "catalyst", "surge_score", "risk_score", "why_it_might_move"]
        st.dataframe(macro_df[[c for c in cols if c in macro_df.columns]], use_container_width=True, hide_index=True)

    if include_options:
        st.subheader("📊 Options Watchlist")
        st.caption("Ranks calls and puts, with special focus on liquid $1-$10 contracts that could reprice sharply if the underlying surges. For serious live options accuracy, connect Polygon/Massive or another real-time options-chain provider.")
        opt_rows = []
        for t in df.head(min(top_n, 20))["ticker"].tolist():
            stock_row = df[df["ticker"] == t].iloc[0].to_dict()
            opts = options_watchlist_for_ticker(t, stock_row, max_contracts=4, option_memory_df=option_memory_df, historical_option_df=historical_option_df)
            if not opts.empty:
                opt_rows.append(opts)
        if opt_rows:
            opt_df = pd.concat(opt_rows, ignore_index=True).sort_values("option_surge_score", ascending=False)
            st.session_state["last_options_df"] = opt_df.copy()
            st.dataframe(opt_df, use_container_width=True, hide_index=True)
            st.download_button("Download options watchlist CSV", opt_df.to_csv(index=False), "options_watchlist.csv", "text/csv")

            st.subheader("🚀 Upcoming Option Surge Matches")
            st.caption("Ranks call/put contracts that most closely match past $1-$10 option explosions and current news, volume, VWAP, catalyst, liquidity, and memory signals.")
            surge_match_df = build_upcoming_option_surge_matches(opt_df, df, option_memory_df, historical_option_df)
            if not surge_match_df.empty:
                st.dataframe(surge_match_df.head(25), use_container_width=True, hide_index=True)
                st.download_button("Download upcoming option surge matches CSV", surge_match_df.to_csv(index=False), "upcoming_option_surge_matches.csv", "text/csv")
                top_match = surge_match_df.iloc[0]
                st.info(f"Top option match: {top_match.get('ticker')} {str(top_match.get('contract_type')).upper()} | Score {top_match.get('upcoming_option_surge_score')} | {top_match.get('why_it_matches_past_exploders')}")
            else:
                st.info("No option-surge matches found from the current scan.")

            if auto_save_memory and (run or not save_only_manual):
                option_memory_df = append_options_to_memory(option_memory_df, opt_df, rows_to_save=40)
                option_memory_df = update_option_outcomes(option_memory_df)
                st.session_state["option_memory_df"] = option_memory_df
        else:
            st.info("No options data found for the current scan.")

    st.subheader("🔎 Detailed Research Notes")
    selected = st.selectbox("Choose ticker from current watchlist", df["ticker"].tolist())
    srow = df[df["ticker"] == selected].iloc[0]
    c1, c2, c3, c4, c5, c6 = st.columns(6)
    c1.metric("Live Price", fmt_money(srow.get("price")))
    c2.metric("Surge Score", srow.get("surge_score", 0))
    c3.metric("Target 1", fmt_money(srow.get("target_1")))
    c4.metric("Target 2", fmt_money(srow.get("target_2")))
    c5.metric("Risk Score", srow.get("risk_score", 0))
    c6.metric("Rel Volume", srow.get("relative_volume", 0))
    st.caption(f"Price source: {srow.get('price_source', 'unknown')} | Bar source: {srow.get('bar_source', 'unknown')} | Price age seconds: {srow.get('price_age_seconds', 'n/a')}")
    st.write("**Why it might move:**", srow.get("why_it_might_move", ""))
    st.write("**What could make it fail:**", srow.get("what_could_fail", ""))
    st.write("**Catalyst match note:**", srow.get("catalyst_match_note", ""))
    st.write("**Price target note:**", srow.get("target_reason", ""))
    st.write("**Memory note:**", srow.get("memory_note", ""))
    st.write("**SEC filing search:**", srow.get("sec_search", ""))
    st.write("**Top headline:**", srow.get("top_news", ""))
    news = st.session_state.get("last_news_store", {}).get(selected, [])
    if news:
        st.write("**Recent headlines:**")
        for n in news[:8]:
            title = n.get("title") or "Untitled"
            url = n.get("url") or ""
            source = n.get("source") or "news"
            if url:
                st.markdown(f"- [{title}]({url}) — {source}")
            else:
                st.markdown(f"- {title} — {source}")


st.subheader("📜 Last-Month Options Exploder Memory")
st.caption("Upload or save examples of past call/put contracts, especially $1-$10 contracts that later reached $50 or returned 400%+. The app uses this history to score current option contracts that look similar before they surge.")
if historical_option_df.empty:
    st.info("No historical options surge dataset loaded yet. Upload a CSV in the sidebar, or download the template below and fill it with last-month options that exploded.")
    template_df = sample_historical_options_template()
    st.download_button("Download historical options template CSV", template_df.to_csv(index=False), "historical_options_template.csv", "text/csv")
else:
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Historical contracts", len(historical_option_df))
    c2.metric("$1-$10 entries", int(historical_option_df["entry_1_to_10"].sum()))
    c3.metric("Reached $50+", int(historical_option_df["reached_50"].sum()))
    c4.metric("Exploder examples", int(historical_option_df["exploder"].sum()))
    show_cols = ["date", "ticker", "contract_type", "entry_price", "max_price", "return_pct", "reached_50", "catalyst", "headline", "relative_volume", "vwap_signal", "dte"]
    st.dataframe(historical_option_df[[c for c in show_cols if c in historical_option_df.columns]].sort_values("return_pct", ascending=False).head(100), use_container_width=True, hide_index=True)
    hist_summary = historical_options_learning_summary(historical_option_df)
    if not hist_summary.empty:
        st.write("**Patterns learned from last-month option explosions**")
        st.dataframe(hist_summary, use_container_width=True, hide_index=True)
    st.download_button("Download historical options memory CSV", historical_option_df.to_csv(index=False), "historical_option_surges.csv", "text/csv")

render_learning_summary(memory_df, option_memory_df, historical_option_df)
render_v15_learning_engine(memory_df, option_memory_df, historical_option_df)

st.subheader("🧠 Previous Picks Performance / Memory")
st.caption("This is the app's memory. It stores previous watchlist picks, checks how they performed after the prediction, and learns which catalysts are working.")
if st.button("Update previous-pick performance now"):
    memory_df = update_outcomes(memory_df)
    st.success("Previous-pick performance updated from available price data.")
if not memory_df.empty:
    catalyst_summary, recent_memory = build_learning_summary(memory_df)
    st.download_button("Download memory CSV", memory_df.to_csv(index=False), "stock_surge_memory.csv", "text/csv")
    perf_cols = ["scan_date", "scan_time_utc", "ticker", "rank", "price_at_scan", "surge_score", "catalyst", "return_latest_pct", "max_high_return_pct", "hit_10pct", "hit_25pct", "hit_50pct", "hit_100pct", "outcome_checked_at"]
    perf_cols = [c for c in perf_cols if c in recent_memory.columns]
    st.dataframe(recent_memory[perf_cols], use_container_width=True, hide_index=True)
    if not catalyst_summary.empty:
        st.write("**What the app is learning by catalyst type**")
        st.dataframe(catalyst_summary, use_container_width=True, hide_index=True)
        best = catalyst_summary.head(1).iloc[0]
        st.info(f"Current strongest saved catalyst type: {best['catalyst']} | Avg max move: {best['avg_max_return_pct']}% | +10% hit rate: {best['hit_10_rate']}% | sample size: {int(best['picks'])} picks.")
else:
    st.info("No previous picks saved yet. Run a scan with memory saving enabled, then come back later and update outcomes.")

with st.expander("📚 Past Event / Pattern Library", expanded=False):
    st.dataframe(pd.DataFrame(PAST_EVENT_LIBRARY), use_container_width=True, hide_index=True)

with st.expander("🌐 Market-Wide News Radar", expanded=False):
    global_news = st.session_state.get("last_global_news", [])
    if global_news:
        news_df = pd.DataFrame(global_news[:100])
        st.dataframe(news_df[[c for c in ["source", "published", "title", "url"] if c in news_df.columns]], use_container_width=True, hide_index=True)
    else:
        st.info("Run a scan to load broad market news headlines.")

st.markdown("---")
st.markdown("### Accuracy note")
st.markdown("""
This scanner is designed to identify high-signal watchlist candidates, not guarantee trades. For the closest possible live accuracy, add paid real-time APIs:
- Alpaca or Polygon/Massive for live stocks, movers, and 1-minute candles
- Polygon/Massive options snapshots for Greeks, IV, bid/ask, open interest, and volume
- Benzinga, Dow Jones, Reuters, or Bloomberg-style feeds for fastest breaking news
- A real database such as Supabase/Postgres so memory persists automatically across Streamlit redeploys
""")


# -----------------------------
# v17 Professional Intelligence Layer
# -----------------------------
def _safe_rate(num, den):
    try:
        den = float(den)
        if den == 0:
            return 0.0
        return round(float(num) / den * 100, 1)
    except Exception:
        return 0.0

def render_v17_business_accuracy_dashboard(memory_df: pd.DataFrame, option_memory_df: pd.DataFrame, historical_option_df: pd.DataFrame):
    st.subheader("🏢 Professional Accuracy & Memory Dashboard")
    st.caption("Built for selling the platform as a research product: this section shows what the scanner recommended, what happened after, which catalyst types worked, which option setups worked, and which signals should be trusted less. This is not a guarantee engine; it is a self-auditing decision-support system.")

    m = memory_df.copy() if isinstance(memory_df, pd.DataFrame) else pd.DataFrame()
    o = option_memory_df.copy() if isinstance(option_memory_df, pd.DataFrame) else pd.DataFrame()
    h = historical_option_df.copy() if isinstance(historical_option_df, pd.DataFrame) else pd.DataFrame()

    c1, c2, c3, c4, c5 = st.columns(5)
    total_stock = len(m) if not m.empty else 0
    total_options = len(o) if not o.empty else 0
    hit10 = int(pd.to_numeric(m.get('hit_10pct', pd.Series(dtype=float)), errors='coerce').fillna(0).sum()) if not m.empty else 0
    hit50o = int(pd.to_numeric(o.get('option_hit_50pct', pd.Series(dtype=float)), errors='coerce').fillna(0).sum()) if not o.empty else 0
    hit500o = int(pd.to_numeric(o.get('option_hit_500pct', pd.Series(dtype=float)), errors='coerce').fillna(0).sum()) if not o.empty else 0
    c1.metric("Saved stock picks", total_stock)
    c2.metric("Stock +10% hit rate", f"{_safe_rate(hit10,total_stock)}%")
    c3.metric("Saved option picks", total_options)
    c4.metric("Option +50% hit rate", f"{_safe_rate(hit50o,total_options)}%")
    c5.metric("Option +500% hits", hit500o)

    if not m.empty:
        m['max_high_return_pct_num'] = pd.to_numeric(m.get('max_high_return_pct', np.nan), errors='coerce')
        m['return_latest_pct_num'] = pd.to_numeric(m.get('return_latest_pct', np.nan), errors='coerce')
        m['surge_score_num'] = pd.to_numeric(m.get('surge_score', np.nan), errors='coerce')
        st.write("**Stock prediction audit**")
        st.caption("Shows whether high-scored picks actually followed through after the app identified them. Use this to prove performance and improve the scoring rules.")
        audit_cols = [c for c in ['scan_date','ticker','rank','surge_score','catalyst','price_at_scan','return_latest_pct','max_high_return_pct','hit_10pct','hit_25pct','hit_50pct','hit_100pct'] if c in m.columns]
        st.dataframe(m.sort_values('scan_time_utc', ascending=False).head(200)[audit_cols], use_container_width=True, hide_index=True)

        by_cat = m.groupby('catalyst', dropna=False).agg(
            picks=('ticker','count'),
            avg_max_return=('max_high_return_pct_num','mean'),
            median_max_return=('max_high_return_pct_num','median'),
            avg_score=('surge_score_num','mean'),
            winners_10=('hit_10pct','sum') if 'hit_10pct' in m.columns else ('ticker','count'),
            winners_25=('hit_25pct','sum') if 'hit_25pct' in m.columns else ('ticker','count'),
            winners_50=('hit_50pct','sum') if 'hit_50pct' in m.columns else ('ticker','count'),
            winners_100=('hit_100pct','sum') if 'hit_100pct' in m.columns else ('ticker','count'),
        ).reset_index()
        for col in ['avg_max_return','median_max_return','avg_score']:
            by_cat[col] = by_cat[col].round(2)
        by_cat['hit_10_rate'] = by_cat.apply(lambda r: _safe_rate(r.get('winners_10',0), r.get('picks',0)), axis=1)
        by_cat['hit_25_rate'] = by_cat.apply(lambda r: _safe_rate(r.get('winners_25',0), r.get('picks',0)), axis=1)
        by_cat['hit_50_rate'] = by_cat.apply(lambda r: _safe_rate(r.get('winners_50',0), r.get('picks',0)), axis=1)
        by_cat = by_cat.sort_values(['hit_25_rate','avg_max_return','picks'], ascending=False)
        st.write("**Catalyst hit-rate memory**")
        st.dataframe(by_cat, use_container_width=True, hide_index=True)

    if not o.empty:
        st.write("**Options prediction audit**")
        st.caption("Tracks past option contracts the app suggested, including whether they reached major return thresholds. This is the memory needed to learn which $1-$10 contracts can actually explode.")
        o['option_max_return_pct_num'] = pd.to_numeric(o.get('option_max_return_pct', np.nan), errors='coerce')
        o['option_surge_score_num'] = pd.to_numeric(o.get('option_surge_score', np.nan), errors='coerce')
        opts_cols = [c for c in ['scan_date','ticker','contractSymbol','contract_type','bias','expiration','strike','option_price_at_scan','option_surge_score','option_50_signal','stock_catalyst','option_max_return_pct','option_hit_50pct','option_hit_100pct','option_hit_250pct','option_hit_500pct','option_reached_50_dollars'] if c in o.columns]
        st.dataframe(o.sort_values('scan_time_utc', ascending=False).head(250)[opts_cols], use_container_width=True, hide_index=True)

        group_cols = [c for c in ['stock_catalyst','contract_type','bias'] if c in o.columns]
        if group_cols:
            opt_summary = o.groupby(group_cols, dropna=False).agg(
                contracts=('contractSymbol','count'),
                avg_option_score=('option_surge_score_num','mean'),
                avg_max_option_return=('option_max_return_pct_num','mean'),
                hit_50=('option_hit_50pct','sum') if 'option_hit_50pct' in o.columns else ('contractSymbol','count'),
                hit_100=('option_hit_100pct','sum') if 'option_hit_100pct' in o.columns else ('contractSymbol','count'),
                hit_250=('option_hit_250pct','sum') if 'option_hit_250pct' in o.columns else ('contractSymbol','count'),
                hit_500=('option_hit_500pct','sum') if 'option_hit_500pct' in o.columns else ('contractSymbol','count'),
                reached_50=('option_reached_50_dollars','sum') if 'option_reached_50_dollars' in o.columns else ('contractSymbol','count'),
            ).reset_index()
            opt_summary['avg_option_score'] = opt_summary['avg_option_score'].round(2)
            opt_summary['avg_max_option_return'] = opt_summary['avg_max_option_return'].round(2)
            opt_summary['hit_100_rate'] = opt_summary.apply(lambda r: _safe_rate(r.get('hit_100',0), r.get('contracts',0)), axis=1)
            opt_summary['hit_500_rate'] = opt_summary.apply(lambda r: _safe_rate(r.get('hit_500',0), r.get('contracts',0)), axis=1)
            opt_summary = opt_summary.sort_values(['hit_100_rate','avg_max_option_return','contracts'], ascending=False)
            st.write("**Options setup memory: which calls/puts worked**")
            st.dataframe(opt_summary, use_container_width=True, hide_index=True)

    if not h.empty:
        st.write("**Uploaded historical option exploder patterns**")
        st.caption("These are external examples from last month or prior periods. The app uses these to score new contracts that look like previous $1-$10 options that exploded.")
        show = [c for c in ['date','ticker','contract_type','entry_price','max_price','return_pct','reached_50','catalyst','headline','relative_volume','vwap_signal','dte'] if c in h.columns]
        st.dataframe(h.sort_values([c for c in ['return_pct'] if c in h.columns], ascending=False).head(200)[show], use_container_width=True, hide_index=True)

    st.write("**Prediction quality controls to improve reliability**")
    controls = pd.DataFrame([
        {"control":"News confirmation", "why":"Requires a real catalyst instead of vague price action.", "how_used":"Boosts catalyst confidence; unclear news is penalized."},
        {"control":"Volume confirmation", "why":"News without volume often fails.", "how_used":"Relative volume and acceleration increase signal quality."},
        {"control":"VWAP confirmation", "why":"Options can collapse if the stock loses VWAP.", "how_used":"Above VWAP improves setup; below VWAP increases fade risk."},
        {"control":"Option liquidity filter", "why":"Wide spreads and no volume make contracts dangerous.", "how_used":"Penalizes low volume/open interest and wide bid/ask spreads."},
        {"control":"Historical similarity", "why":"Finds setups matching previous winners.", "how_used":"Compares catalyst, sector, volume, VWAP, direction, and contract price range."},
        {"control":"Failure memory", "why":"Avoiding bad signals improves accuracy.", "how_used":"Tracks losers, fades, and invalid setups by catalyst and option type."},
        {"control":"Do-not-chase warning", "why":"Many surges fade after the easy move is gone.", "how_used":"Flags overextended stock/option moves and IV danger."},
    ])
    st.dataframe(controls, use_container_width=True, hide_index=True)

    st.info("No system can make perfect predictions. The sellable value is that this platform continuously researches catalysts, ranks setups, tracks its own picks, learns which signals worked, and warns when the risk of chasing is high.")


render_v17_business_accuracy_dashboard(memory_df, option_memory_df, historical_option_df)
