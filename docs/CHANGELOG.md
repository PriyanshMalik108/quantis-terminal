# Changelog
## 5.9.0 — 2026-12-02
* Ask Quantis and voice answer with live data instead of only opening screens: "top 10 Indian IT stocks", "biggest US banks", "highest dividend FMCG stocks in India", "top gainers today in Japan", "best performing pharma stocks this year", "cheapest steel stocks", "top 20 stocks in Brazil" — any of 68 stock markets, 35 industries, ranked by market value, day change, 1-week to 5-year return, dividend yield, ROE, revenue growth, P/E or value traded, with extra conditions in the same sentence ("with low debt", "P/E under 20"). The answer is a live table (tap a row to open the company) and is read aloud.
* Single facts by voice or text: "PE of TCS", "Reliance market cap", "Infosys dividend yield", "52 week high of HDFC Bank", EPS, revenue, profit, ROE, ROCE, debt to equity, beta, analyst target, employees.
* Sector performance: "which sector did best today in India", "sector performance this month in the US" — weighted by company size.
* Anything else goes to the AI with live figures for every company named in the question; longer, formatted answers.
* Filings & corporate actions on every company page. India: every NSE announcement of the last 13 months sorted into 21 categories (results, orders, acquisitions, fund raising, rating, management change, dividends, buyback, bonus/split, litigation, pledge…), each analysed on demand — amounts found and sized against market value and revenue, dividend yield, buyback premium, dilution, rating action, red flags (auditor or CFO resignation, default, downgrade, raids, qualified opinion), what to check, plus an AI briefing. Results filings are compared with the same quarter last year and the previous quarter. Full-text analysis of the latest transcript, presentation, results and annual-report MD&A. Corporate actions history with trailing dividend yield, board meetings, insider trades. United States: every SEC filing (10-K, 10-Q, 8-K with its items explained and red items flagged, proxy, Form 4, 13D/13G, S-1/S-3) analysed from EDGAR; dividends and stock splits from Nasdaq. Other markets: dividend facts and the official filing portal of 30 exchanges.
* Shareholding like Screener.in: promoters, FIIs, DIIs, government and public, number of shareholders and promoter pledge, from the SEBI shareholding-pattern filing.
* Every country and currency everywhere: currency pickers list all 160+ currencies (popular first); market pickers list every one of the 68 stock markets; World Bank data for every country; news for every country; screener country filter scans each country's own market; government bond yields for 50 countries.
* "Analyse" for NSE documents: clear guidance when the exchange blocks a download; the data pipeline now extracts the text of results and annual reports too, not only transcripts and presentations.
* Data pipeline: NSE corporate actions for 13 months back and 4 months ahead, board meetings from 30 days back, US dividends and splits, announcement categories, shareholding category totals and pledge, diagnostics for the insider-trading and pledge feeds.
## 5.8.4 — 2026-12-01
* Results as filed with NSE (Screener.in style): the company page reads each quarterly results filing (XBRL) — revenue, other income, expenses, interest, depreciation, profit before tax, tax, net profit, EPS, margins and year-on-year growth. Consolidated figures when filed. Covers both NSE's older results filings and the integrated filings used since February 2025; the history grows with every data run.
* Phones: the Markets tab bar now scrolls sideways, so F&O build-up and Big investors are reachable.
* Test suite: a timing-dependent proxy test made deterministic.
* Big investors: precise investor types (pension funds, government, directors and key staff are labelled; promoters, government and insiders are left out of the investor list).

## 5.8.3 — 2026-12-01
* Big investors (Trendlyne "superstar portfolios" style), Markets → Big investors: every named shareholder of 1% or more in the largest NSE companies, from the SEBI shareholding-pattern filings — individuals, mutual funds, foreign investors, insurers — with all the companies each one holds. The company page shows its major shareholders.
* Alerts with the browser closed are live: the alerts server runs every 5 minutes on Cloudflare (free). New phone-push channel through the free ntfy app — no sign-up, no bot, works on Android and iPhone. Telegram and email remain available once set up.
* Fixed: day change showed 0.00% for US shares after the market closed (the previous close was read as today's close).
* Fixed: US insider (Form 4) filings failed through the data proxy because the page tried to set a User-Agent header.
* Fixed: after an update the page could reload several times in a row (an old service worker from an earlier path was still registered); stray workers are now removed and the update reload happens once.
* StockTwits card: clear message for non-US shares instead of a proxy error; cards no longer stay on "LOADING" after a failure.

## 5.8.2 — 2026-12-01
* Google sign-in is switched on (Firebase project "quantis-terminal", Mumbai database, security rules published): one tap signs in and keeps watchlists, portfolio, alerts, screens and settings on every device.
* F&O build-up (StockEdge / Sensibull style), Markets → F&O build-up: long build-up, short build-up, short covering and long unwinding for every F&O stock and index, with put-call ratio, max pain and call / put walls, from NSE's daily derivatives bhavcopy. The company page shows the same line for F&O stocks.
* US insider trades (SEC Form 4) enabled: the SEC contact e-mail is set for the data pipeline, and trades now build up a 45-day history.
* Data proxy (Cloudflare Worker, free plan) is live for every visitor: Nasdaq, SEC and SEBI requests from the browser now work without any setup.
* F&O futures adjusted for a bonus or split that day are marked "Adjusted" instead of showing a false build-up signal.

## 5.8.1 — 2026-12-01
* Google sign-in button in the top bar with Google's mark; once signed in it shows your photo and an account menu (sync settings, sign out). Until the site owner switches sign-in on, visitors get a clear explanation instead of developer settings.
* Quarterly results table on the company page (last 12 quarters).
* docs/LIMITATIONS.md: what needs paid data, a server or an owner step, with costs and solutions.

## 5.8.0 — 2026-11-30
Features studied from Screener.in, TradingView, Bloomberg Terminal, Koyfin, Tijori, Trendlyne, Moneycontrol, Tickertape, Chartink and StockEdge and built into Quantis.

**Screener (Screener.in / Tickertape / Trendlyne style)**
* Query screener: write a screen in plain words ("ROCE > 25 AND Debt to equity < 0.3 AND Market cap > 5000"), with AND / OR / NOT, brackets and arithmetic between fields ("Current price > 52 week high * 0.9"); about 95 fields; Indian amounts in crore; 12 famous ready-made screens; save your own screens; sortable results open the company.
* Technical scanner (Chartink / StockEdge style): indicator conditions on 1m to monthly timeframes, crosses above / below, price against moving averages, 40 candlestick patterns and 14 preset scans.

**Company page (Screener.in / Tijori style)**
* Pros and cons worked out from the numbers; compounded sales, profit, EPS and price growth over 10 / 5 / 3 / 1 years.
* Quarterly results table for the last 12 quarters: sales, YoY growth, EBITDA and margin, net profit, YoY growth, net margin, EPS.
* Working capital: debtor, inventory and payable days and the cash conversion cycle.
* Valuation history: P/E at every year end for up to 20 years with median, range and where today sits.
* Street view: analyst targets, rating split, EPS estimate, next results date and last surprise.
* Promoter holding trend (from NSE shareholding filings) and raw-material exposure.

**Bloomberg / Koyfin style**
* Function codes in the command palette: "TCS DES", "RELIANCE FA", "AAPL HP", "ECO", "WEI", "FXC" and more than 30 others.
* Raw-material tracker: 38 commodity futures (CME, ICE, SGX, SHFE, MCX in rupees) with the listed companies each one helps or hurts.
* Graph any metric: plot total return, any annual figure, margins or year-end P/E for several companies, indexed to 100.
* FII / DII cash flows and an economic calendar on the Macro screen (filled by the data pipeline).

**Charts (TradingView style)**
* Bar replay: hide the future and step through the past bar by bar, play at several speeds.

## 5.7.5 — 2026-11-30
* Live charts: the last bar updates every few seconds with a "LIVE" time stamp; intraday charts refetch every 20 seconds.
* Changing 1D / 5D / 1M / 3M / 6M / YTD / 1Y / 5Y / All now changes the bar size as well, so every range really redraws.
* Volume bars at the foot of every price chart (on by default, switchable in chart settings).
* The chart logo no longer sits over the chart on phones; the credit moved into the bottom bar without overlapping.
* Charts no longer lock scrolling on touch screens.
* Voice: when the browser's speech service fails, an on-device speech model takes over (downloaded once, then works offline); choose the engine in Settings.
## 5.7.4 — 2026-11-30
**Phones and navigation**
* Back button and the phone's Back gesture: every screen and every company opened is a step back; Back first closes an open window, sheet or tour.
* Top bar rebuilt for phones: one tidy row of buttons plus search, nothing spilling sideways, no more jumping while scrolling (the bar no longer hides and re-appears under your finger).
* An (i) button explains every top-bar button step by step; the dot beside QUANTIS™ now shows the connection (green online, red offline).
* The owner's photo, name and a LinkedIn Follow button moved from the top bar to the foot of every screen, above a clearly readable © / ™ ownership line and the disclaimer (larger text, stronger contrast).

**Tours**
* A red ✕ and an "Exit tour" button on every step, a progress bar, Escape and Back to leave, arrow keys to move.
* Steps can no longer get stuck: the tip always stays on screen, a step whose item is not visible says so and moves on, "Try it" only waits for choices and tabs (never for buttons that open other screens).
* Tours sit above every window. The offer to take a tour appears only on the first visit to a screen.

**Export**
* Exports now contain exactly what is on screen, in the same order: headings, figures (label and value), text, tables (only visible rows, cells as shown) and charts (as images in PDF, Word, PowerPoint and the web page).
* Download buttons only where there are figures to download — none in Settings, forms or cards with just a button and a sentence. The buttons are easier to see.

**IPO centre**
* The calendar fills in as each source answers instead of waiting for the slowest; no more "no IPOs" message while sources are still answering; loading lines on every tab.
* A search started from an issue ("News about it", "Offer documents") shows as a chip with Clear, so other tabs are no longer silently filtered; the last tab is remembered; tabs no longer reload their data on every update.

**Ask Quantis and voice**
* Instant answers without AI for 80 market terms ("what is ROE", "GMP meaning", "explain DRHP") with the formula, and "how do I…" steps for every feature (the screen opens for you).
* Voice: one microphone session at a time (tap again to stop), no repeated words on Android phones, stops by itself after a pause, shows "Listening…" and what you said, clear messages when the microphone is blocked.
* AI answers use the faster free model, are formatted and cached; one paste of a free Groq or Gemini key makes them instant.

**ETFs, funds, crypto, currencies**
* Research → Fundamentals and Analysis show what matters for these instruments: issuer, index, expense ratio, assets, NAV premium/discount, fund flows (ETFs); rank, market value, supply, volume, categories (crypto); returns for every period with yearly figures since the first price; volatility, worst fall with dates, distance from the all-time high, best and worst day; and a plain-words summary — instead of company-statement messages.
* Institutional reports now work for every mutual fund (US funds and Indian schemes opened from search).

## 5.7.3 — 2026-11-30
**Ownership and intellectual property**
* A full ownership notice opens before anything else on the first visit: Quantis Terminal™ is the exclusive property of Priyansh Malik. It sets out permitted and prohibited use and the consequences of copying under Indian law (Copyright Act 1957 incl. computer-program and anti-circumvention sections, Trade Marks Act 1999, IT Act 2000, BNS 2023) and internationally (Berne Convention, TRIPS, WIPO Copyright Treaty, US Copyright Act and DMCA, Lanham Act, EU Software and Database Directives, UK CDPA). The visitor must tick and wait five seconds before continuing; the notice re-opens from the menu.
* Registration numbers (copyright, trade mark, design, patent) can be filled in the site settings; the wording switches from ™ to ® and "registered" only when a number is present.
* Long passages copied from the app carry the ownership line; every screen's footer names the owner.

**Guided tours for every screen and tab**
* 68 tours in simple words — one for each screen and each tab (Research tabs, IPO tabs, Insights, Studio, Markets…). A Tour button on every screen starts the tour of what is open; a small offer appears the first time a screen is visited.
* Interactive: steps that point at a button, tab, list or box wait for the user to try it ("Try it"), or "Show me" does it for them.

**Export anything**
* A download button on every card and an Export button on every screen: Excel, CSV, PDF, Word, PowerPoint, JSON, Markdown, HTML and text, with the watermark, preparer name and disclaimer.

**IPO centre**
* New Intermediaries tab: for every open, upcoming and recently filed Indian issue — book running lead managers (merchant bankers), registrar (RTA), statutory and peer-reviewed auditors, legal counsel (company, lead managers, selling shareholders), bankers to the offer, sponsor bank, syndicate members, monitoring agency, market maker, underwriters. Read from NSE's issue pages and from the offer documents themselves (General Information chapter and definitions). Filter by role; table of the busiest firms; the same panel inside each issue's detail window.
* New "All listed companies" tab: every listed company of the chosen market (all NSE + BSE companies for India — 6,000+ — and every market worldwide), loaded page by page as you scroll; order by size, name, newest or oldest listing (listing dates from NSE's list of securities and Nasdaq's US list) or by return since listing.

**Full history and full statements**
* Price history now goes back to listing (e.g. Reliance from 1994, TCS from 2004, Apple from 1980) instead of 10 years.
* Research → Fundamentals opens with full financial statements: income statement, balance sheet and cash flow line by line (about 150 items), yearly and quarterly, as amounts, growth or common-size, in ₹ crore for Indian companies; plus a long-history view up to 20 years.
* The data pipeline collects the statements for the largest listed companies in India, the US, the UK, Germany, Japan, Hong Kong, Canada and Australia, and the full lists of listed companies.

**Voice search**
* Understands Indian English and Hinglish ("Reliance ka price batao"), spoken numbers, common mis-hearings ("info sis"), close-but-wrong company names, and commands ("fundamentals of TCS", "open merchant bankers", "start tour"); picks the best of the recogniser's alternatives; uses the browser's built-in AI when available.

## 5.7.2 — 2026-11-29
* Live-site audit fixes: the published site was missing 17 files (chart, PDF, Excel, Word and PowerPoint libraries, fonts) and the data pipeline never ran because the site sat in a sub-folder. Site now at the repository root; the old address redirects.
* Missing library files now fall back to byte-identical, integrity-locked jsDelivr copies (charts and exports keep working after an incomplete upload); PDF fonts and the vector-PDF engine likewise.

**Data accuracy (found by testing the live site against the real sources)**
* TradingView's cross-market scanner returns market value, revenue, EPS, dividends, price targets and debt in US dollars while prices stay in the local currency (an ₹1,382 share showed a "16.89" price target). Ticker look-ups now go to each exchange's own scanner, so every figure is in the listing's currency; the cross-market comparison keeps US dollars on purpose and says so.
* Every Indian company appeared twice in screens (NSE and BSE listings); screens now keep the primary listing.
* Red-flag scanner: cash conversion mixed a US-dollar figure with a rupee one (Reliance showed 0.02×; correct ≈2.2×).
* "Banks" in plain-English screens now means banks, not every lender and insurer.
* US CPI: October 2025 was never published (federal shutdown), which left the card blank; it now uses the newest month with a year-earlier figure and says so.
* News tagging: "stocks to buy" lists are no longer tagged as M&A.

**IPO centre**
* NSE issue page for every open and upcoming Indian IPO: category-wise subscription (QIB / NII / retail / employees, with update time), bid lot, face value, lead managers, registrar, issue size, and NSE's documents (RHP, anchor allocation, basis of price).
* Subscription shown as 1.11× instead of 1.1099868933195647.
* SEBI offer-document list fixed (the parser missed every row because SEBI's markup leaves cells unclosed and nests a second link inside the title); three pages collected, with the abridged-prospectus link.
* Listing scorecard priced from TradingView (it was empty: CNBC does not carry new and SME listings).
* Lock-in calendar: India's new listings come from NSE's own list; listing returns computed in parallel.

**Filings and transcripts**
* Earnings-call "Find automatically" listed investor-meeting notices as transcripts and the pipeline extracted the text of a notice instead of the transcript. Real transcripts, audio links and meeting notices are now told apart; the latest transcript and investor presentation are extracted for instant analysis ("text ready").
* Documents feed widened from 46 to the 200 largest NSE companies.
* Files on NSE / BSE / SEBI / SEC servers are no longer tried directly (they never answer other websites): an instant, clear message instead of a 25-second wait.
* US filings (10-K, S-1…) found without a proxy: ticker → SEC number from Wikidata, filing list straight from data.sec.gov.

**Data pipeline (checked against the real sources from GitHub's servers)**
* NSE option chains: NSE retired the old endpoint (404); now read expiry by expiry from the current one.
* Sector history: Nifty Media and other late-starting indices were rejected as "too little history".
* SEC requests need a real contact e-mail (SEC refuses anonymous ones): set the repository variable SEC_CONTACT.

## 5.7.1 — 2026-11-29
**Data reliability — every live source now has a second route**
* TradingView, CNBC and other live calls: a dropped connection, a timeout, HTTP 429 or a 5xx is retried once, then sent through the data proxy (the site's or your own). A rejected request (bad field) is not retried and its reason is shown.
* Identical requests that are already on their way share one network call (ten cards asking for the same screen cost one request).
* Data proxy (Cloudflare worker): relays TradingView scanner POSTs (with a 60-second shared cache) and chat webhooks; adds CNBC, Wikidata, mfapi, GitHub hosts; retries the upstream once on a network error, 429 or 5xx.
* Pipeline files: when raw.githubusercontent.com is blocked (some ISPs), the files are read from the jsDelivr mirror, then the GitHub API, then through the data proxy; the working mirror is remembered; a file that is not published is answered at once without asking the mirrors; parallel reads share one download; a miss is re-checked after a minute.
* Insider radar and corporate actions: if the pipeline file is missing or out of date and a data proxy is set, the same data is read live from NSE.
* Pipeline: NSE through `DATA_PROXY` (repository variable) when NSE refuses GitHub's servers; corporate actions fall back to BSE (actions and results calendar); new `sectors` job — monthly history since 2006 for 12 NSE sector indices, 11 US sector ETFs and 16 country ETFs (Yahoo Finance, once a day).
* Slack and Microsoft Teams webhooks through the data proxy: a real JSON POST with a confirmed "delivered" status.

**Fixes**
* Earnings room: quarter labels from the real quarter-end date ("Quarter to Sep 2026"); a failed refresh keeps the last good figures and says so (the error replaces the room only after five failures in a row); refresh pauses while the screen or the browser tab is hidden; switching company mid-refresh no longer paints the old company.
* Red-flag scanner: Altman Z, Piotroski F, Sloan ratio and interest cover on a trailing-twelve-month basis (receivables turnover on the latest quarter) when TradingView has them, otherwise the annual figure; the basis is stated.
* Group family tree: a busy Wikidata (timeout, 429, 5xx) is retried; if the two-level query is too heavy, one level is used; parents / listings failing no longer blanks the tree.
* Sector time machine: reads the pipeline's history first (one file), fills gaps from CNBC; source named on the card; Play stops when you leave the screen.
* Every TradingView field the app requests was checked against the published field list (4,195 fields); the one unknown quarter-label field was replaced.

## 5.7.0 — 2026-11-29
**Legal disclaimers everywhere**
* First visit: the full disclaimer (16 plain-language sections — not advice, not SEBI-registered, market risk, F&O risk, data delays, models and back-tests, IPO / grey market, crypto, AI, community content, tax, your responsibility, no warranty, third parties, privacy, governing law) must be read and accepted with a tick box.
* Every screen: a one-line risk note under its title (specific to options, markets, IPOs, back-tests, AI, community, alerts, team, reports…) with a link to the full text, and a disclaimer footer at the end of the page. The full text is also in the More menu.
* Every new tool card carries its own risk note.
* Every export carries the disclaimer: PDF (every page), Word, PowerPoint, Excel (every sheet), CSV, Markdown, text, JSON, HTML, SVG, images and share cards.

**Insights (new screen) — ten research tools, each with an (i) guide**
* Ask the market: plain-English questions (“Indian mid caps with rising promoter buying and falling debt”) become a live screen; every condition shown as a removable chip; saved questions; CSV.
* Earnings room: results calendar for 12 markets (next 7 days, today, reported with EPS and revenue surprise) and a live room per company — 8 quarters with QoQ / YoY, margins, next date, your notes.
* Insider & promoter radar: NSE insider trades, bulk / block deals and promoter pledges; US SEC Form 4 purchases and sales; smart-money score per company.
* Group family tree: parents, subsidiaries two levels down, listed group companies with tickers and people on several boards (Wikidata).
* Annual report diff: two reports in (PDF or text) → new and dropped risks, auditor remarks (including changed opinions), contingent liabilities, litigation, related-party text and promises; tone and auditor change.
* Red-flag scanner: cash conversion, profit vs cash-flow growth, debt vs revenue growth, Altman Z, Piotroski F, Sloan accruals, interest cover, collections, dilution, payout, pledges, plus a Beneish M-score calculator.
* IPO anchor & grey-market tracker: anchor-book quality score from the allocation list, your GMP log with implied listing price, listing returns.
* Lock-in & supply calendar: anchor / pre-IPO / promoter lock-ins (India), 180-day lock-ups (US), cornerstone lock-ups (Hong Kong); new listings and large deals; price moves at past unlocks; .ics calendar file.
* Sector time machine: US sectors, India sector indices and 16 countries from about 2006 — slider, Play, ranking and history.
* Fund X-ray: CAMS / KFintech CAS import (password-protected PDF), look-through holdings across funds, overlap and yearly fees in rupees.

**Studio (new screen)**
* Strategy builder: rule blocks (moving averages, RSI, MACD, Bollinger, breakouts, volume) with stop-loss, target and costs; back-test vs buy-and-hold; save; alerts on new signals.
* Excel & Google Sheets: =QUANTIS() for Google Sheets (Apps Script), an Excel add-in (=QUANTIS.PRICE / CHANGE / FIELD; files in addin/), Power Query, and live table → Excel.
* API & webhooks: Slack, Discord, Microsoft Teams, any webhook, WhatsApp (CallMeBot) for alerts, strategy signals, insider buying in your watchlist, results days and IPO openings; delivery log; the data pipeline files listed as a free read-only API.
* Scenario engine: each holding's sensitivity to its market, USD/INR, oil, gold and interest rates from 3 years of weekly returns; presets; replay of real stress periods.
* Corporate-action calendar: dividends with amounts, bonus, splits, rights, buy-backs, board meetings and results for your holdings and watchlist (or every NSE company); cash due to you; .ics.
* White-label reports: your name, firm, logo, colours, contact line, registration and extra disclaimer on every output.
* Data packs: global IPO database, NSE option chains, mutual fund NAVs, market fundamentals, insider trades & deals, corporate actions, price history — Excel / CSV / JSON; optional “Pro” lock (site-config `pro`).
* Team: ideas with member voting (approved / rejected by majority) and a discussion on any security; Firestore rules updated.
* Share cards from every new tool.

**Data pipeline**
* New jobs `radar` (NSE insider trades, bulk / block deals, pledges; SEC Form 4) and `corp` (NSE corporate actions and board meetings).

**Fixes**
* TradingView requests now retry once per renamed column (was at most 4), so a screen with many columns survives several retired fields.
* Fields that re-render a panel when they lose focus no longer swallow the click on the next button.

## 5.6.0 — 2026-11-29
**IPO Centre — works with no setup at all**
* Worldwide IPO calendar from TradingView's IPO calendar, read straight from the browser: no proxy, no key, nothing to configure. Every market, including new Taiwan, South-East Asia and Latin America selections.
* New automatic data pipeline (`pipeline/quantis_data.py`, Python) that runs on GitHub Actions in the site's own repository (`.github/workflows/quantis-data.yml`) every 3 hours and publishes NSE issues (subscription, lot, dates), SEBI DRHP / RHP lists, Nasdaq calendar, SEC S-1 / F-1 filings and the listing scorecard to a `quantis-data` branch. The app reads it from raw.githubusercontent.com — found automatically on GitHub Pages.
* All "set up a proxy" notices removed. A visitor's own proxy is still used if they add one in Settings.
* Listing scorecard compares offer and current price in one currency (TradingView), so returns are no longer distorted by currency.

**Global Markets (new view)**
* ETFs worldwide (by assets, with 1M / YTD / 1Y returns and expense ratio), every Indian mutual fund (NAV, 1Y, 3Y and 5Y CAGR, volatility, worst fall) and global funds, crypto by market cap with share of the market and dominance, futures worldwide with open interest, option chains with IV, Greeks, volatility smile, open interest by strike, put/call ratios, max pain and expected move, and government yield curves by country with the 10y–2y slope.
* NSE index option chains (NIFTY, BANKNIFTY, FINNIFTY, MIDCPNIFTY) from the pipeline every 20 minutes in market hours.

**Speed — C++ quant core v2**
* Black–Scholes prices and all Greeks, an implied-volatility solver and max pain written in C++ and compiled to WebAssembly, running in a Web Worker: ~390 implied vols in about a millisecond. A line-for-line JavaScript twin is the fallback; tests check they agree to 1e-9 and against textbook values.

**Company Intelligence**
* Earnings-call transcripts for NIFTY 100 companies are fetched and converted to text by the pipeline, so "Find automatically" works without any proxy.

**Fixes**
* A TradingView column that has been renamed or retired no longer breaks whole screens: the field is dropped and the rest of the data still loads.
* Universal Search filter chips use the line-icon set.

## 5.5.1 — 2026-11-18
**Exports**
* All export libraries (charts, Chart.js, SheetJS, jsPDF, AutoTable, docx, PptxGenJS) are now bundled with the site instead of loaded from public CDNs, which ad-blockers, office networks and some Indian ISPs block. Every format exports with the CDNs blocked (tested).
* Downloads are no longer revoked in the same instant they start (Firefox and Safari could cancel them).
* Every output now carries the logo of the security it is about — PDF footer on every page, Word and PowerPoint footers, a band under chart images, HTML badge, Markdown / CSV / JSON / Excel stamp — next to the Quantis mark and the user's name. Logos come from TradingView, through the data service when the logo host sends no CORS headers, and a coloured monogram otherwise, so every security has one. Portfolio-wide outputs carry no single-company logo.
* New: your own logo (Settings → Your name on outputs → Upload logo) appears beside your name on every output.
* Report Studio no longer wipes the name set in Settings when its own field is empty.

**Automatic data service**
* `server/data-proxy` — a Cloudflare Worker the site owner deploys once and names in `site-config.js` (`dataProxy`). Every visitor then gets NSE, SEBI, Nasdaq, SEC EDGAR, Finnhub and logo data automatically; nobody pastes anything. A visitor's own proxy (Settings → Data service) still takes priority. Edge caching, NSE cookie handling, SEC contact header, server-side Finnhub key, optional origin allowlist. Guide: docs/DATA-PROXY.md.
* Messages that asked visitors to paste a proxy are gone.

**Chart volume**
* Volume parsed robustly (thousands separators no longer turn a bar into zero).
* Shanghai and Shenzhen volume converted from board lots (100 shares) to shares.
* Volume bars coloured by each bar's own close vs open, as on every charting platform.
* Securities that publish no volume (indices, FX) show no volume pane instead of flat bars.

**Light theme**
* Selected tabs, navigation, secondary / ghost buttons, switches, menus, badges, overlays and the new v5.5 screens were drawn with fixed dark-theme colours; all now have light-theme colours with readable contrast (tested ≥ 4.5:1).

**Phones**
* New phone stylesheet: one scrollable row of actions on the stock page, single-row chart toolbars, a taller chart, the chart legend on its own strip, card subtitles under their titles, sans-serif inputs, full-screen dialogs, scrollable tab rows. Every view tested at 390 px in both themes.
* One (i) per heading everywhere (some cards showed two).

## 5.5.0 — 2026-11-18
**Chart pattern analyser (Research → under the chart)**
* Reads the daily or weekly chart and names what it looks like: 21 candlestick patterns (hammer, hanging man, shooting star, doji family, engulfing, harami, piercing / dark cloud, morning / evening star, three soldiers / crows, tweezers, marubozu…), 20+ chart patterns (double / triple top and bottom, head and shoulders and inverse, ascending / descending / symmetrical triangles, rising / falling wedges, channels, rectangles, bull / bear flags, cup and handle, rounding bottom "U", rounding top "bell / dome", V-reversals, parabolic runs, 52-week breakouts) and whether daily returns are bell-shaped (skew, fat tails, Jarque–Bera).
* Each finding shows the textbook shape next to the real price section, a match %, its status (forming / confirmed), what it looks like, what it usually means, how reliable it is, and the confirm / invalid / target prices.

**IPO Centre (new view), country-wise or global**
* 13 markets: Global, India, US, UK, Europe, Hong Kong, China, Japan, South Korea, Middle East, Australia, Canada, Singapore.
* Calendar (open, upcoming, priced, filed, withdrawn) with price band, size, lot, subscription; offer documents (SEBI DRHP / RHP / addenda, SEC S-1 / F-1); IPO news for the market; listing scorecard (return since issue).
* "Highlights" reads an offer document and extracts the issue structure, objects of the issue, promoters, lead managers, registrar, risk factors, financial lines and litigation count.
* Sources: NSE, SEBI, Nasdaq, SEC EDGAR (through your proxy worker), Finnhub (free key), Google News and CNBC.

**Company Intelligence (Research → Intelligence tab)**
* Quick summary, news analysis (tone trend, event mix, themes, positive / negative stories), con-call analysis (guidance, key numbers, positives, concerns, analyst questions, management vs Q&A tone, speakers), MD&A analysis (outlook, opportunities, threats, numbers, industry) and DRHP / offer-document highlights.
* Documents: found automatically (NSE announcements for Indian companies, SEC filings for US companies), uploaded (PDF read in the browser with pdf.js), a link, or pasted text. Optional AI briefing; download or copy the summary.

**Community (new view, replaces the daily quiz)**
* Members post polls, quizzes (answer revealed after voting), market predictions (settled automatically from prices after the date) and short thoughts; vote, like, comment, share a link or image card, report (hidden after three reports), delete your own posts. Google sign-in to post publicly; without Firebase, posts stay on the device.

**More new features (each with an (i) guide)**
* Stock DNA (six-trait fingerprint), Should I worry? (market / sector / company split of a fall, history of similar falls, news), Portfolio doctor, What-if scenarios, Dividend income and ex-date calendar, Fund overlap checker, Watchlist digest (Telegram / e-mail draft / download), SIP vs lump sum, Same money different markets, Your year in markets, Guided tours.

**Design**
* Emoji replaced by a consistent line-icon set across buttons, menus, cards and toasts; premium styling and subtle motion for all new screens (reduced-motion respected); phone layouts checked at 390 px.

**Fixes**
* SEBI documents titled "Draft Red Herring Prospectus" are now labelled DRHP (not RHP).
* (i) guides now also appear on views whose guide is added after start-up.

## 5.4.0 — 2026-11-18
**Branding on every output**
* The Quantis Terminal logo mark is added to every file the app produces: PDF (every page), PNG/JPEG, SVG, HTML, Word, PowerPoint, Excel, CSV, Markdown, JSON, the one-page profile and share cards. There is no setting to turn it off.
* New Settings → "Your name on outputs" (name + organisation). This shows as "Prepared by" on outputs and is the default in the Report Studio and Profile studio.

**Phones**
* Settings, theme, sign-in, Ask and the live/sample status are now visible in the phone top bar (Settings and theme were hidden before).

**15 new features, each with an (i) guide**
* Ask Quantis: plain-language questions or voice for screens, comparisons, time machine, goals, alerts, quotes and stories, with AI for everything else.
* 30-second story, Time machine, Battle cards and Share cards: Research → ⚡ Quick tools.
* Explain this number: tap any dotted metric label to see its meaning, formula, your security's inputs and a verdict (40+ metrics).
* Home cards: Since your last visit, Ask Quantis, Market mood, Daily market quiz, Paper trading and Goal planner.
* Guided first visit (persona, market, currency, simple or detailed explanations).
* Plain-language alerts (Alerts view): % moves, price levels, RSI, crosses, whole-watchlist or whole-portfolio alerts, and results-date alerts. Delivery in-app, by browser notification and by Telegram.
* Tax view (India) in Folio: short-term or long-term status, estimated tax under FY 2026-27 rules, "wait N days to save ₹X" and tax-free LTCG headroom.

**Free AI and data**
* AI providers: Cerebras (free key) and Chrome's on-device AI (no key, private).
* alternative.me Crypto Fear & Greed, Telegram Bot API, Web Speech API.

**Fixes**
* Alert engine: alerts added while a check was running could be lost.
* Ask: sector-only questions such as "large US banks with high dividends" now open the screener.
## 5.3.1 — 2026-11-17
* New: the Company Profile studio has its own currency picker (~160 currencies). It restates whichever company you're profiling, including one you opened from Home that isn't open in Research. Research follows the same choice, and the studio no longer sends you away to change it.
* Fixed: a remembered display currency was cleared on reload when the open security's home currency was the same (e.g. INR on Reliance).
* Fixed: after switching back to the home currency, charts could briefly show cached restated prices labelled in the home currency (the chart cache now includes the display currency).
* Fixed: reports and the profile could pick up home-currency fundamentals from the cache while a restatement was active.
## 5.3.0 — 2026-11-17
* New: restate any security into any of ~160 currencies at today's rate (Research → currency button). Price, chart, key stats, statements, analysis, valuation, DCF, reports, the one-page profile and every export follow the chosen currency; home currency by default; a note shows the rate used.
* New: one-page Company Profile studio — logo, description, key facts, price vs benchmark, 5-year financials, revenue/margin chart, balance sheet, valuation vs peers, peers, consensus, technicals, news. Colour themes or your own colours; A4/A3/A2/Letter/Legal/Tabloid, portrait or landscape, auto-fit to one page; PDF (true vector, embedded Unicode font), PNG 300 dpi, JPEG, SVG, HTML, Word, PowerPoint, Excel, JSON, Markdown, print. On Home and in Research.
* Changed: Research "Export PDF" now offers the one-page profile PDF (with logo and theme), the profile studio, the full multi-page report and the quick data sheet.
* New: news engine — CNBC + Google News + publisher feeds + Yahoo per-ticker; de-duplicated into stories, tagged (earnings, M&A, ratings, regulatory, dividends, management, IPO, macro…), tone-scored, ranked by relevance, recency, source quality and coverage. New Home "Market News" card per market; Research → News rebuilt with filters and an AI summary.
* Fixed: price history for companies on Shanghai, Shenzhen, Taiwan, Singapore, Brazil, Saudi, Nordic, Spanish, Italian, Indonesian, Thai, Malaysian, Philippine, Mexican, Dubai, Israeli, NZ, Austrian, Czech, Egyptian and Greek exchanges, ~80 world indices, FX crosses, metals/energy/agri commodities and crypto (was "SAMPLE"). Second sources: Eastmoney (China/HK/US) and Binance/Coinbase (crypto); every mapped series is cross-checked against the live price.
* Fixed: exchanges with no free history (e.g. Istanbul, Warsaw, Qatar, Vietnam) now show a live snapshot (price, 1W–5Y performance, ranges, averages, RSI, volatility, rating) instead of simulated data.
* Fixed: "NIFTY" opened an options contract instead of the index.
* New: Research → Overview "Profile" card for every asset class (companies, ETFs with AUM/expense ratio/index tracked, crypto supply and rank, indices, FX, commodities).
* New: C++ quant core compiled to WebAssembly, running in a background thread — correlation matrices, rolling beta, VaR/CVaR, drawdown, Monte-Carlo (10,000 paths). JavaScript fallback; tested to agree to 1e-9.
* Faster: Excel and PDF libraries no longer block page load; connections to data hosts are opened early.
* Fixed: Macro comparison timing out (World Bank requests now per country, in parallel, with retry).
## 5.2.1 — 2026-11-12
* Fixed the real reason phones kept showing old bugs: the offline cache served the previous release's pages until the browser updated it. Pages are now always loaded fresh from the server (offline copy only when there is no connection); open tabs reload themselves once when a new release goes live; Settings shows the version and build, with a "Get latest version" button.
* Heatmap: tiles that can't be matched from the heatmap's own data are looked up worldwide (e.g. renamed listings such as ETERNAL) instead of showing an error.
* The same message no longer stacks up as repeated toasts.
## 5.2.0 — 2026-11-12
* Fixed: heatmap tiles for companies outside the built-in list (e.g. NSE:JIOFIN, NSE:BAJAJFINSV) now open in Research instead of showing "isn't in the built-in universe"; tile labels are sized to fit (no more "OTAKBAN" / "AJFINANC" clipping); taller heatmap on phones.
* Fixed: on phones the whole page scrolls (no pinned page header with content sliding under it); the top bar slides away while scrolling down and returns on scroll up; every view opens at the top.
* Fixed: any ticker typed into Charts, Portfolio (incl. CSV import), Alerts, AI Lab and Options is looked up worldwide instead of being refused when it isn't in the built-in list.
* New: alerts with the browser closed — a small server (server/alerts-worker, Cloudflare Workers, free) checks alerts every 5 minutes and sends Telegram messages and/or verified-email alerts; Alerts view card to turn on, link Telegram, verify email, test; alerts sync automatically.
* New: monthly & quarterly macro data for India and ~50 major economies (OECD short-term indicators): GDP y/y and q/q, CPI, unemployment, industrial production, retail sales, 3M/overnight/10Y rates, M1, leading indicator, trade, current account, confidence, share prices, earnings, FX — tiles, comparison chart (2/5/10Y) and CSV.
* New: saved chart layouts (grid + every chart's symbol, type, interval, indicators, settings) that sync with Google sign-in; chart settings and drawings sync too.
* New: Team workspace — create a team, invite colleagues by Google email, shared watchlists with live prices and a shared team note, updated live; access enforced by Firestore rules (config/firestore.rules — re-publish them).
## 5.0.0 — 2026-11-10
* Home rebuilt: every card configurable (show/hide, width, order); World Indices (93 indices, 68 countries, country labels, add/remove, any-index search, 1D–1Y, sorting); breadth/sectors/movers/heatmap for 67 markets + Global; regime for 10 indices; Market Hours for 40 exchanges with countdowns, your-time sessions, lunch breaks, Sun–Thu weeks and holidays; Live Market Pulse with 27 selectable instruments; converter with 160+ currencies, swap and quick pairs; watchlist add from Home.
* Search everywhere: one picker (any exchange, index, ETF, crypto, FX, commodity, ISIN) in Compare, Correlation, Watchlist, AI Lab, Home.
* Compare: worldwide add, remove chips, 7 extra metrics, best-in-row highlighting, rebased performance chart (1M–5Y).
* Correlation rebuilt: basket add/remove + presets, period/frequency/method/returns/order, date-aligned returns (fixes misaligned days), click-through pair detail with rolling correlation, beta and R², insights, CSV.
* Macro: any of 217 economies — 16 World Bank indicators with sparklines, country markets strip (index, 10Y yield, FX), multi-country comparison chart and CSV.
* Screener rebuilt: 16 min/max metrics, all countries, exchange filter, presets, sort by any column, paging, CSV; fixes duplicated ETF cross-listings.
* Charts: touch lock (no accidental zoom/stretch while scrolling), stable chart height on phones, settings menu (grid, price line, watermark, candle colours, spacing, auto-refresh, reset), indicator templates (save/apply + built-ins), SVG toolbar icons.
* AI Lab: handles the free tier's rate limit with a visible countdown and automatic retry; premium tool cards; step-by-step manual and examples per tool; compare any two companies.
* Google sign-in ready: owner fills site-config.js once; all user settings sync to their private Firestore record; CSP updated for Google sign-in.
* Accuracy: fiscal years labelled by year-end (Reliance FY ending Mar 2026 = FY2026); 52-week range from intraday highs/lows; beta labelled 5Y.
* Premium interaction layer: gold buttons with pointer-following sheen, cursor spotlight on cards and tiles, refined segmented controls, smooth entrance motion (respects reduce-motion).
* Richer ⓘ guides: numbered steps, every control explained, pro tips, data sources.
* Removed all external curriculum references; Formula Lab depth levels are Foundation / Intermediate / Advanced.
## 4.1.0 — 2026-11-10
* Search: top search box now queries TradingView's worldwide listings (every exchange incl. BSE-only small caps such as Taparia Tools) alongside CNBC; tolerant matching (Ltd/Limited, punctuation, hyphens), ISIN lookup, no bonds/futures mixed into stock results; securities opened from search are remembered across visits.
* Layout: new css/v5-responsive.css + js/app/layout.js — watchlist and AI assistant become toggleable drawers on laptops/tablets/phones; whole Research page scrolls on phones; score tiles in a tidy grid; two-row phone top bar; More menu as a tile grid; tables scroll inside their card; chart menus stay on-screen; nav rail fits 768 px-tall laptops; grid cards no longer overflow (Portfolio, Options, Report Studio, Data Sources, Tests).
* Fixes: readable quote timestamps; long watchlist tickers no longer overlap prices; drawers close on view change / Esc / outside tap.
## 4.0.0 — 2026-11-10
* Multi-file project with developer notes on every file, docs/, build tool, tests.
* Universal Search across 12 asset kinds; detail pages for bonds/debentures, crypto, futures, options, FX, mutual funds, indices/commodities; live option chains with IV & Greeks.
* Report Studio: 16 report types, 8 themes + custom colours/fonts/page size, logos, KPI tiles, football field, cash bridge, radar, gauge; PDF, Word, PowerPoint, Excel, CSV, Markdown, HTML, JSON, print.
* Formula Lab: 110+ professional finance formulas, auto-fill from live company data.
* Exact statement line items + quarterly cash flows (FMP / Alpha Vantage / Finnhub key or server key proxy).
* Peer comparison (Analysis tab + reports); indicator & drawn-line alerts; custom API connectors; source catalogue with live probes.
* PWA: installable, offline app shell, cached market data.
* Security: CSP, SRI, security headers for 4 hosts, key-proxy worker, Firestore rules.
## 3.0.0 — 2026-11-10
* Advanced charts, Financial Analyst tab, AI Lab, company report, ⓘ guides, heatmap.
