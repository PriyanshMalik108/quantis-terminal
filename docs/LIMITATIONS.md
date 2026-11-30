# What Quantis cannot do yet on free sources — and what it would take

Quantis runs as a static site on GitHub Pages plus a free GitHub Actions data pipeline. Everything below needs
either a paid data licence, a server, or a manual step by the site owner. Costs are indicative (December 2026)
and must be confirmed with each vendor before buying.

| # | Feature (platform that has it) | Why we cannot do it today | Cost | Practical solution |
|---|---|---|---|---|
| 1 | Google sign-in and cloud sync | Code is built; needs the owner's own Firebase project and its web config in `site-config.js` | Free (Firebase Spark plan) | Owner creates the project (10 min, docs/GOOGLE-SIGN-IN.md) |
| 2 | US insider trades (SEC Form 4) | SEC requires a real contact e-mail in every request | Free | Add repository variable `SEC_CONTACT` with the owner's e-mail |
| 3 | 10-year Screener-grade statements for *every* Indian company (P&L, balance sheet, cash flow line items) | Free sources cover about 1,300 companies in detail; full coverage needs exchange XBRL parsing or a vendor | Free with XBRL parsing work, or ₹40k–2 lakh/yr (vendor API) | Extend the pipeline to parse NSE/BSE XBRL filings (large job, no fee) |
| 4 | Mutual-fund portfolio holdings and overlap (Moneycontrol, Tickertape, Kuvera) | Free NAV APIs carry no holdings; AMCs publish monthly Excel files in different formats | Free (parsing work) or ~₹1–3 lakh/yr (Value Research / MFI feed) | Pipeline job that downloads each AMC's monthly portfolio file |
| 5 | Superstar investor portfolios (Trendlyne) | Built from quarterly shareholding XBRL (holders above 1%); needs a full parser | Free (parsing work) | Extend the new `holdings` job to read the public-shareholder lists |
| 6 | Segment and operating data — units sold, store counts, market share (Tijori) | Hand-collected from annual reports and presentations; no free feed | Tijori-type data: paid licence (price on request) | Manual entry for chosen companies, or licence |
| 7 | Tick-by-tick real-time data, market depth (Level 2) and true live F&O open interest (TradingView, StockEdge) | Exchanges license real-time feeds; free sources are delayed snapshots | NSE real-time via a vendor: ~₹50k–5 lakh/yr; global: US$100–2,000/month | Quantis refreshes the last bar every 15–20 s; for true real time, a broker API (Zerodha Kite Connect, roughly ₹500–2,000 a month) plus a small server |
| 8 | OI build-up for every F&O stock, intraday (StockEdge) | NSE blocks browsers; the pipeline runs only every few hours | Free (pipeline) / server ~US$5/month for intraday | Add an NSE OI job to the pipeline (end-of-day); intraday needs a server or Cloudflare Worker |
| 9 | Bloomberg-grade news, fixed-income pricing, CDS, chat (Bloomberg Terminal) | Proprietary data | ~US$32,000 per user per year | Not reproducible; Quantis uses free RSS / GDELT news and government bond yields |
| 10 | Price and screener alerts while the site is closed (all platforms) | A static site cannot run when no one has it open | Free tier (Cloudflare Worker cron or GitHub Actions) + e-mail/Telegram | Scheduled job that checks saved alerts and sends a Telegram message |
| 11 | Instant AI answers without the visitor's own key | Free AI endpoints are slow or rate-limited | US$5–20/month (Groq/Gemini/OpenAI paid tier) behind a proxy | Small Cloudflare Worker that holds the key (free tier) |
| 12 | Brokerage integration — place orders, sync holdings (Tickertape, StockEdge) | Needs broker API approval, OAuth and a server to hold secrets | Kite Connect roughly ₹500–2,000 a month; server ~US$5/month | Later phase |
| 13 | ® mark on QUANTIS | Using ® without a registration is an offence (Trade Marks Act 1999, s.107) | ₹4,500 (individual / startup e-filing per class) + attorney fees | File at ipindia.gov.in in class 9 and/or 36; use ™ until the certificate is issued |

## Already solved without paying
* NSE pages that block browsers (IPO, options, shareholding, FII/DII, results calendar) are fetched by the free GitHub Actions pipeline and published to the `quantis-data` branch.
* Live prices and full history use free public endpoints (TradingView scanner, CNBC, Yahoo) with automatic fallbacks.
* Voice search works offline with an on-device speech model when the browser's speech service fails.
