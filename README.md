# Stock Surge Radar AI v19 Live Memory

Research scanner for stocks and options that ranks possible surge candidates using live/near-live market data, catalysts, SEC/news signals, VWAP, relative volume, option-chain signals, and self-learning memory from prior picks.

## New in v19

- Fixes the option watchlist crash caused by NaN option volume/open-interest formatting.
- Uses Alpaca latest trade/quote with a short cache for live/near-live price display.
- Adds optional Alpaca feed selector: `iex` for free/paper compatibility or `sip` if your plan supports consolidated real-time data.
- Adds price target research levels: Target 1, Target 2, stop-loss/invalidation, and target confidence.
- Auto-saves previous Top 20 scans by default so the memory engine starts learning without manual CSV uploads.
- Adds memory count/status to the dashboard.
- Shows price source, bar source, data quality, bid/ask, and price age seconds.

## Streamlit Secrets

Use this TOML format in Streamlit Cloud > App > Settings > Secrets:

```toml
FINNHUB_API_KEY = "your_finnhub_key"
ALPACA_API_KEY = "your_alpaca_key_id"
ALPACA_SECRET_KEY = "your_alpaca_secret_key"
ALPACA_PAPER = true
ALPACA_DATA_FEED = "iex"
```

Use `ALPACA_DATA_FEED = "sip"` only if your Alpaca plan has SIP permission.

## Run locally

```bash
pip install -r requirements.txt
streamlit run app.py
```

## Important note

The dashboard is a research tool, not financial advice. Price targets are research levels estimated from live price, ATR/range, volume, surge score, and risk score. They are not guaranteed outcomes.
