# Quantis data pipeline (automatic)

Exchanges and regulators (NSE, SEBI, Nasdaq, SEC) refuse requests that come from a web page. Quantis
therefore collects that data with a small Python program that runs on **GitHub Actions in your own
repository** — free, no account to create, nothing to configure.

## How it works
1. You upload the site to GitHub as usual. The upload includes `.github/workflows/quantis-data.yml`
   and `pipeline/quantis_data.py`.
2. GitHub runs the workflow straight away (on every upload), then every 3 hours, and every 20 minutes
   during NSE market hours for option chains.
3. It publishes JSON files to a branch called `quantis-data` in the same repository.
4. The app reads them from `raw.githubusercontent.com/<you>/<repo>/quantis-data/…`. On GitHub Pages the
   address is worked out automatically from the page address. On a custom domain, set
   `dataRepo: "your-name/your-repo"` in `site-config.js`.

## What it collects
| File | Contents | Refresh |
|---|---|---|
| `ipo/india.json` | NSE current, upcoming, SME and past issues; SEBI DRHP / RHP list | 3 h |
| `ipo/us.json` | Nasdaq IPO calendar (this and last month); SEC S-1 / F-1 filings | 3 h |
| `ipo/global.json` | Finnhub IPO calendar (only if you add a free `FINNHUB_KEY` secret) | 3 h |
| `docs/nse/<SYMBOL>.json` | NIFTY 100 announcements: transcripts, annual reports, presentations; latest transcript text | 3 h |
| `options/nse/<INDEX>.json` | NIFTY, BANKNIFTY, FINNIFTY, MIDCPNIFTY option chains | 20 min in market hours |
| `insider/nse.json` | NSE insider trades (SEBI PIT disclosures, last 30 days) — Insider radar | 3 h |
| `deals/nse.json` | NSE bulk and block deals — Insider radar, lock-in & supply calendar | 3 h |
| `pledge/nse.json` | Promoter pledges, with the previous value for the change column | 3 h |
| `insider/us.json` | SEC EDGAR Form 4 open-market purchases and sales (latest filings) | 3 h |
| `corp/nse.json` | NSE corporate actions (dividends, bonus, splits, rights, buy-backs) and board meetings | 3 h |
| `meta.json` | Status of every job and the time of the last good run | every run |

These files are also a free read-only API: Studio → API & webhooks lists their addresses.

The IPO Centre also reads TradingView's worldwide IPO calendar directly in the browser, so it shows
data even before the first pipeline run.

## Checking it
Open your repository → **Actions** → **Quantis data**. A green tick means the last run worked. The
`quantis-data` branch shows the files.

## Notes
* If you upload with GitHub's web page on a Mac, Finder hides folders whose names start with a dot.
  Press **Cmd + Shift + .** to show `.github` before dragging the folder in.
* GitHub pauses scheduled workflows in public repositories after 60 days without any commit. Uploading
  anything, or pressing **Run workflow** once on the Actions page, starts them again.
* A source that is down keeps its previous file, so the app always shows the last good data.
* Optional: Settings → Secrets and variables → Actions → `FINNHUB_KEY` (secret) for more world IPOs,
  `SEC_CONTACT` (variable) with your e-mail for SEC requests.
