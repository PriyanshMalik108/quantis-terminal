# What Quantis cannot do yet on free sources — and what it would take

Quantis runs as a static site on GitHub Pages plus a free GitHub Actions data pipeline. Everything below needs
either a paid data licence, a server, or a manual step by the site owner. Costs are indicative (December 2026)
and must be confirmed with each vendor before buying.

| # | Feature (platform that has it) | Why we cannot do it today | Cost | Practical solution |
|---|---|---|---|---|
| 1 | ~~Google sign-in and cloud sync~~ **Done 1 Dec 2026** | Firebase project `quantis-terminal` (Spark plan, Firestore in Mumbai, rules published) | Free | — |
| 2 | ~~US insider trades (SEC Form 4)~~ **Done 1 Dec 2026** | `SEC_CONTACT` repository variable set; 45-day rolling history | Free | — |
| 3 | ~~Statements for every company~~ **Done 1 Dec 2026** | Full line-item statements (about 4 years annual, 5 quarters) now load for any listed company through the data proxy, plus up to 20 years of headline figures. A full 10-year line-by-line history like Screener.in still needs exchange XBRL parsing | Free (parsing work) | Extend the pipeline to parse NSE/BSE results XBRL |
| 4 | Mutual-fund portfolio holdings and overlap (Moneycontrol, Tickertape, Kuvera) | Free NAV APIs carry no holdings; AMCs publish monthly Excel files in different formats | Free (parsing work) or ~₹1–3 lakh/yr (Value Research / MFI feed) | Pipeline job that downloads each AMC's monthly portfolio file |
| 5 | ~~Superstar investor portfolios~~ **Done 1 Dec 2026** | Markets → Big investors, from shareholding-pattern XBRL (holders of 1%+), largest ~500 NSE companies; grows each pipeline run | Free | Widen to all listed companies (more pipeline runs) |
| 6 | Segment and operating data — units sold, store counts, market share (Tijori) | Hand-collected from annual reports and presentations; no free feed | Tijori-type data: paid licence (price on request) | Manual entry for chosen companies, or licence |
| 7 | Tick-by-tick real-time data, market depth (Level 2) and true live F&O open interest (TradingView, StockEdge) | Exchanges license real-time feeds; free sources are delayed snapshots | NSE real-time via a vendor: ~₹50k–5 lakh/yr; global: US$100–2,000/month | Quantis refreshes the last bar every 15–20 s; for true real time, a broker API (Zerodha Kite Connect, roughly ₹500–2,000 a month) plus a small server |
| 8 | OI build-up **intraday** (StockEdge) — end-of-day version **done 1 Dec 2026** | Intraday OI needs NSE's live API every few minutes; NSE refuses Cloudflare servers outright and answers GitHub runners only a few times a day (insider and pledge endpoints return nothing to them) | ~US$5/month for a small VPS in India, or a broker API | End-of-day build-up, PCR and max pain from the NSE bhavcopy are live (Markets → F&O build-up) |
| 9 | Bloomberg-grade news, fixed-income pricing, CDS, chat (Bloomberg Terminal) | Proprietary data | ~US$32,000 per user per year | Not reproducible; Quantis uses free RSS / GDELT news and government bond yields |
| 10 | ~~Alerts with the browser closed~~ **Done 1 Dec 2026** | Alerts server on Cloudflare checks every 5 minutes; phone push through the free ntfy app works now. Telegram needs a bot token only the owner can create (@BotFather); email needs a Resend account and a domain | Free | Send the Telegram bot token to switch Telegram on |
| 11 | Instant AI answers without the visitor's own key | Free AI endpoints are slow or rate-limited | US$5–20/month (Groq/Gemini/OpenAI paid tier) behind a proxy | Small Cloudflare Worker that holds the key (free tier) |
| 12 | Brokerage integration — place orders, sync holdings (Tickertape, StockEdge) | Needs broker API approval, OAuth and a server to hold secrets | Kite Connect roughly ₹500–2,000 a month; server ~US$5/month | Later phase |
| 13 | ® mark on QUANTIS | Using ® without a registration is an offence (Trade Marks Act 1999, s.107) | ₹4,500 (individual / startup e-filing per class) + attorney fees | File at ipindia.gov.in in class 9 and/or 36; use ™ until the certificate is issued |

## Infrastructure now in place (1 Dec 2026)
* Firebase project `quantis-terminal` — Google sign-in, Firestore (Mumbai), security rules.
* Cloudflare account with the Quantis data proxy (Worker, free plan) — used by the site for Nasdaq, SEC and SEBI data. NSE and BSE refuse Cloudflare's servers, so NSE data continues to come from the GitHub data pipeline.
* GitHub repository variable `SEC_CONTACT`.

## Already solved without paying
* NSE pages that block browsers (IPO, options, shareholding, FII/DII, results calendar) are fetched by the free GitHub Actions pipeline and published to the `quantis-data` branch.
* Live prices and full history use free public endpoints (TradingView scanner, CNBC, Yahoo) with automatic fallbacks.
* Voice search works offline with an on-device speech model when the browser's speech service fails.
