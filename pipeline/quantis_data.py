#!/usr/bin/env python3
"""
Quantis data pipeline
─────────────────────────────────────────────────────────────────────────────
Runs on GitHub Actions in the website's own repository (.github/workflows/quantis-data.yml):
free, automatic, nothing to sign up for. It collects the data that exchanges and regulators will
not hand to a web page (they block cross-site browser requests) and publishes plain JSON files to
the repository's `quantis-data` branch, which the app reads through raw.githubusercontent.com.

Jobs
  ipo       India: NSE current / upcoming / SME / past issues + SEBI offer documents
            US:    Nasdaq IPO calendar (this and last month) + SEC EDGAR S-1 / F-1 filings
            World: Finnhub IPO calendar (only when the FINNHUB_KEY secret is set)
  docs      NSE announcements for NIFTY 100 companies: earnings-call transcripts, annual reports,
            investor presentations; the latest transcript's text is extracted for Company Intelligence
  options   NSE option chains for NIFTY, BANKNIFTY, FINNIFTY, MIDCPNIFTY (delayed snapshot)
  radar     India: NSE insider trades (SEBI PIT, last 30 days), bulk and block deals, promoter pledges
            US:    SEC EDGAR Form 4 insider purchases and sales (latest filings)
  corp      India: NSE corporate actions (dividends, bonus, splits, rights, buy-backs) and board meetings

Usage
  python pipeline/quantis_data.py --out out --jobs ipo,docs,options,radar,corp
Environment
  FINNHUB_KEY   optional  free key from finnhub.io (worldwide IPO calendar)
  SEC_CONTACT   optional  contact e-mail for SEC requests (the SEC asks for one)

Every job is independent: a source that fails leaves its previous file in place and is reported in
meta.json, so the app always has the last good data.
"""
from __future__ import annotations
import argparse, datetime as dt, html, io, json, os, re, sys, time
from html.parser import HTMLParser
from typing import Any, Callable, Optional
from urllib.parse import quote, urlencode, urljoin

UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36'
NOW = dt.datetime.now(dt.timezone.utc)
ISO_NOW = NOW.replace(microsecond=0).isoformat().replace('+00:00', 'Z')


# ─────────────────────────────── HTTP ───────────────────────────────
class Http:
    """requests.Session wrapper with retries; `fake` lets tests feed canned responses (url -> (content_type, body))."""
    def __init__(self, fake: Optional[Callable[[str], Any]] = None):
        self.fake = fake
        self.s = None
        if not fake:
            import requests
            self.s = requests.Session()
            self.s.headers.update({'User-Agent': UA, 'Accept-Language': 'en-US,en;q=0.9'})
        self._nse_ready = 0.0

    def get(self, url: str, headers: Optional[dict] = None, as_: str = 'json', tries: int = 3, timeout: int = 30):
        if self.fake:
            r = self.fake(url)
            if r is None:
                raise RuntimeError('no response for ' + url)
            ctype, body = r
            if as_ == 'bytes':
                return body if isinstance(body, bytes) else body.encode()
            text = body.decode('utf8', 'ignore') if isinstance(body, bytes) else body
            return json.loads(text) if as_ == 'json' else text
        last = None
        for i in range(tries):
            try:
                r = self.s.get(url, headers=headers or {}, timeout=timeout)
                if r.status_code in (401, 403) and 'nseindia' in url:
                    self._nse_ready = 0; self.nse_warm(); time.sleep(1 + i); continue
                if r.status_code >= 500 or r.status_code == 429:
                    time.sleep(2 * (i + 1)); last = RuntimeError(f'HTTP {r.status_code}'); continue
                r.raise_for_status()
                return r.json() if as_ == 'json' else (r.content if as_ == 'bytes' else r.text)
            except Exception as e:  # network blips, bad JSON
                last = e; time.sleep(1.5 * (i + 1))
        raise RuntimeError(f'{url.split("?")[0]}: {last}')

    # NSE serves its JSON API only to a browser-like session that has visited the site first
    def nse_warm(self):
        if self.fake or time.time() - self._nse_ready < 240:
            return
        for u in ('https://www.nseindia.com/', 'https://www.nseindia.com/market-data/all-upcoming-issues-ipo'):
            try:
                self.s.get(u, headers={'Accept': 'text/html'}, timeout=30)
            except Exception:
                pass
        self._nse_ready = time.time()

    def nse(self, path: str, as_: str = 'json'):
        self.nse_warm()
        url = 'https://www.nseindia.com/api/' + path
        try:
            return self.get(url, headers={'Referer': 'https://www.nseindia.com/', 'Accept': 'application/json, text/plain, */*'}, as_=as_)
        except Exception as e:
            # NSE sometimes refuses cloud (GitHub runner) addresses: the site's Cloudflare data proxy is a second route
            px = proxy_base()
            if not px:
                raise
            print(f'[nse] direct failed ({e}); retrying through DATA_PROXY', file=sys.stderr)
            return self.get(px + quote(url, safe=''), as_=as_, tries=2)

    def bse(self, path: str, params: dict):
        url = 'https://api.bseindia.com/BseIndiaAPI/api/' + path + '?' + urlencode(params)
        hd = {'Referer': 'https://www.bseindia.com/', 'Origin': 'https://www.bseindia.com', 'Accept': 'application/json, text/plain, */*'}
        try:
            return self.get(url, headers=hd)
        except Exception:
            px = proxy_base()
            if not px:
                raise
            return self.get(px + quote(url, safe=''), tries=2)


def proxy_base() -> str:
    """DATA_PROXY env (the Cloudflare worker address, as in site-config.js `dataProxy`) → '<base>/?url='"""
    v = (os.environ.get('DATA_PROXY') or '').strip()
    if not v.startswith('http'):
        return ''
    return re.sub(r'[?&]url=?.*$', '', v).rstrip('/') + '/?url='


# ─────────────────────────────── helpers ───────────────────────────────
def pick(o: dict, *pats: str):
    """tolerant field picker (NSE renames fields now and then): first key matching any pattern"""
    for p in pats:
        rx = re.compile(p, re.I)
        for k, v in (o or {}).items():
            if rx.search(k) and v not in (None, ''):
                return v
    return None


MONTHS = {m: i for i, m in enumerate(['jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec'], 1)}


def pdate(s) -> Optional[str]:
    """many date spellings → YYYY-MM-DD"""
    if s in (None, ''):
        return None
    if isinstance(s, (int, float)):
        return dt.datetime.fromtimestamp(s / (1000 if s > 1e11 else 1), dt.timezone.utc).strftime('%Y-%m-%d')
    s = str(s).strip()
    m = re.match(r'(\d{4})-(\d{2})-(\d{2})', s)
    if m:
        return m.group(0)
    m = re.match(r'(\d{1,2})[-\s/]([A-Za-z]{3})[A-Za-z]*[-\s/,]*(\d{4})', s)
    if m and m.group(2).lower() in MONTHS:
        return f'{int(m.group(3)):04d}-{MONTHS[m.group(2).lower()]:02d}-{int(m.group(1)):02d}'
    m = re.match(r'([A-Za-z]{3})[A-Za-z]*\.?\s+(\d{1,2}),?\s+(\d{4})', s)
    if m and m.group(1).lower() in MONTHS:
        return f'{int(m.group(3)):04d}-{MONTHS[m.group(1).lower()]:02d}-{int(m.group(2)):02d}'
    m = re.match(r'(\d{1,2})-(\d{1,2})-(\d{4})$', s)  # NSE dd-mm-yyyy (option-chain-v3)
    if m:
        return f'{int(m.group(3)):04d}-{int(m.group(2)):02d}-{int(m.group(1)):02d}'
    m = re.match(r'(\d{1,2})/(\d{1,2})/(\d{4})', s)  # US mm/dd/yyyy
    if m:
        return f'{int(m.group(3)):04d}-{int(m.group(1)):02d}-{int(m.group(2)):02d}'
    return None


def arr(x):
    if isinstance(x, list):
        return x
    if isinstance(x, dict):
        for k in ('data', 'rows', 'records'):
            if isinstance(x.get(k), list):
                return x[k]
    return []


def status_for(open_: Optional[str], close: Optional[str], kind: str, raw_status: str = '') -> str:
    today = NOW.strftime('%Y-%m-%d')
    if kind == 'past':
        return 'Listed'
    if open_ and close and open_ <= today <= close:
        return 'Open'
    if open_ and open_ > today:
        return 'Upcoming'
    return raw_status.strip().title() or ('Open' if kind == 'cur' else 'Closed')


def write(out: str, rel: str, obj: Any):
    p = os.path.join(out, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    if isinstance(obj, dict):
        obj = dict(obj, _generated=ISO_NOW)
    with open(p, 'w', encoding='utf8') as f:
        json.dump(obj, f, ensure_ascii=False, separators=(',', ':'), default=str)


def read(out: str, rel: str):
    try:
        with open(os.path.join(out, rel), encoding='utf8') as f:
            return json.load(f)
    except Exception:
        return None


# ─────────────────────────────── India ───────────────────────────────
def nse_ipos(h: Http) -> dict:
    res = {}
    for k, path in (('cur', 'ipo-current-issue'), ('up', 'all-upcoming-issues?category=ipo'), ('sme', 'all-upcoming-issues?category=sme'), ('past', 'public-past-issues')):
        try:
            res[k] = arr(h.nse(path))
        except Exception as e:
            res[k] = e
    if all(isinstance(v, Exception) for v in res.values()):
        raise RuntimeError('NSE did not respond: ' + str(res['cur']))

    def row(o: dict, kind: str) -> dict:
        op = pdate(pick(o, r'issueStartDate|ipoStartDate|startDate|openDate'))
        cl = pdate(pick(o, r'issueEndDate|ipoEndDate|endDate|closeDate'))
        seg = str(pick(o, r'series|segment|securityType|category') or '')
        return {'name': pick(o, r'companyName|^company$|^name$') or pick(o, r'symbol'), 'sym': pick(o, r'^symbol$'),
                'status': status_for(op, cl, kind, str(pick(o, r'^status$') or '')), 'open': op, 'close': cl,
                'list': pdate(pick(o, r'listingDate')), 'price': str(pick(o, r'issuePrice|priceRange|priceBand|^price$') or '').strip() or None,
                'size': pick(o, r'issueSize|^size$|totalIssue'), 'lot': pick(o, r'lotSize|minBid|bidLot|marketLot'),
                'sub': pick(o, r'noOfTime|subscri|times'), 'ex': 'NSE SME' if kind == 'sme' or re.search(r'sme|emerge', seg, re.I) else 'NSE',
                'type': pick(o, r'securityType|series|issueType'), 'src': 'NSE',
                'raw': {k: v for k, v in o.items() if isinstance(v, (str, int, float)) and v != ''}}

    live, seen = [], set()
    for k in ('cur', 'up', 'sme'):
        if isinstance(res[k], list):
            for o in res[k]:
                r = row(o, k)
                key = f"{r['sym'] or r['name']}|{r['open']}"
                if r['name'] and key not in seen:
                    seen.add(key); live.append(r)
    for r in live[:25]:                       # the full NSE issue page for every open / upcoming issue
        try:
            r['detail'] = nse_ipo_detail(h, r['sym'], 'SME' if r['ex'] == 'NSE SME' else 'EQ')
            d = r['detail']
            r['lot'] = r['lot'] or d.get('lot'); r['sub'] = d.get('times') or r['sub']
        except Exception as e:
            r['detailError'] = str(e)[:200]
    past = []
    if isinstance(res['past'], list):
        past = sorted([row(o, 'past') for o in res['past']], key=lambda r: r['list'] or '', reverse=True)
        past = [r for r in past if r['list']][:80]
    return {'live': live, 'past': past}


def _clean(v):
    v = html.unescape(str(v or '')).strip().strip('"').strip()
    m = re.search(r'<a\s+href=\s*[\'"]?([^\'" >]+)[^>]*>([^<]*)</a>', v)
    return (m.group(2).strip() or m.group(1), m.group(1)) if m else (re.sub(r'\s+', ' ', v), v if v.startswith('http') else None)


def nse_ipo_detail(h: Http, sym: str, series: str = 'EQ') -> dict:
    """NSE's issue page: issue information (lot, face value, lead managers, registrar, documents) and the
    category-wise subscription (QIB / NII / retail / employees), as NSE shows it."""
    j = h.nse(f'ipo-detail?symbol={quote(sym)}&series={series}')
    info, docs = [], []
    for o in ((j.get('issueInfo') or {}).get('dataList') or []):
        t = str(o.get('title') or '').strip()
        if not t or len(t) > 120:
            continue
        text, link = _clean(o.get('value'))
        if not text and not link:
            continue
        if link and re.search(r'\.(zip|pdf)$', link, re.I):
            docs.append({'title': t, 'url': link})
        elif not re.search(r'video link|mobile app|bidding cent|scsb|processing of asba|e-form', t, re.I):
            info.append({'k': t, 'v': text[:400]})
    cats = []
    src = ((j.get('activeCat') or {}).get('dataList') or [])[1:] or (j.get('bidDetails') or [])
    for o in src:
        c = str(o.get('category') or '').strip()
        if not c or c.lower() == 'category':
            continue
        cats.append({'cat': c, 'sr': o.get('srNo'), 'offered': num(pick(o, r'noOfShare(s)?Offered')), 'bid': num(pick(o, r'noOfShare(s)?Bid')),
                     'times': num(pick(o, r'noOfTotalMeant|noOfTime')), 'apps': num(pick(o, r'noofapplication'))})
    get = lambda rx: next((x['v'] for x in info if re.search(rx, x['k'], re.I)), None)
    tot = next((c for c in cats if c['cat'].lower() == 'total'), None)
    lot = get(r'^bid lot|^lot size|minimum order|market lot|minimum bid')
    m = re.search(r'([\d,]+)\s*Equity Shares', lot or '')
    return {'info': info, 'categories': cats, 'docs': docs, 'updated': (j.get('activeCat') or {}).get('updateTime'),
            'lot': m.group(1).replace(',', '') + ' shares' if m else lot, 'times': round(tot['times'], 2) if tot and tot.get('times') is not None else None,
            'faceValue': get(r'face value'), 'leadManagers': get(r'lead manager'), 'registrar': get(r'name of the registrar'), 'issueType': get(r'issue type'),
            'issueSize': get(r'^issue size'), 'priceRange': get(r'price range|issue price')}


class _Rows(HTMLParser):
    """collects table rows as (cells text, first link href, link title)"""
    def __init__(self):
        super().__init__(); self.rows = []; self._row = None; self._cell = None; self._a = None
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == 'tr': self._row = {'cells': [], 'href': None, 'title': None}
        elif tag in ('td', 'th') and self._row is not None: self._cell = []
        elif tag == 'a' and self._row is not None and self._row['href'] is None and a.get('href'):
            self._row['href'] = a.get('href'); self._row['title'] = a.get('title')
    def handle_endtag(self, tag):
        if tag in ('td', 'th') and self._row is not None and self._cell is not None:
            self._row['cells'].append(re.sub(r'\s+', ' ', ''.join(self._cell)).strip()); self._cell = None
        elif tag == 'tr' and self._row is not None:
            self.rows.append(self._row); self._row = None
    def handle_data(self, d):
        if self._cell is not None: self._cell.append(d)


def doc_kind(title: str) -> str:
    t = title.lower()
    if re.search(r'addendum|corrigendum', t): return 'Addendum'
    if re.search(r'\budrhp', t): return 'UDRHP'
    if re.search(r'draft|\bdrhp\b', t): return 'DRHP'
    if re.search(r'red herring|\brhp\b', t): return 'RHP'
    if 'prospectus' in t: return 'Prospectus'
    return 'Draft offer document'


SEBI_LIST = 'https://www.sebi.gov.in/sebiweb/home/HomeAction.do?doListing=yes&sid=3&ssid=15&smid=10'
SEBI_AJAX = 'https://www.sebi.gov.in/sebiweb/ajax/home/getnewslistinfo.jsp'
_SEBI_ROW = re.compile(r"<tr[^>]*>\s*<td>\s*([A-Z][a-z]{2} \d{1,2}, \d{4})\s*</td>\s*<td>\s*<a href=[\"']([^\"']+)[\"'].*?class=[\"']points[\"']\s*>(.*?)</tr>", re.S)


def sebi_parse(html_text: str) -> list:
    """rows of SEBI's 'Draft offer documents' listing. The link title can hold a second, unescaped <a> (the abridged
    prospectus), so rows are read with a pattern rather than an HTML parser."""
    out = []
    for date_s, href, rest in _SEBI_ROW.findall(html_text):
        rest = html.unescape(rest)
        title = re.sub(r'<[^>]+>', ' ', re.split(r'<br\s*/?>', rest, 1)[0]); title = re.sub(r'\s+', ' ', title).strip(' -')
        abr = re.search(r"href=\s*['\"]?([^'\" >]+\.pdf)", rest)
        if not title:
            continue
        href = href if href.startswith('http') else urljoin('https://www.sebi.gov.in/', href)
        out.append({'name': re.sub(r'\s*[-–_]\s*(Draft|DRHP|UDRHP|Red Herring|RHP|Addendum|Prospectus|Corrigendum).*$', '', title, flags=re.I).strip(),
                    'title': title, 'kind': doc_kind(title), 'date': pdate(date_s), 'url': href,
                    'abridged': abr.group(1) if abr else None, 'src': 'SEBI'})
    return out


def sebi_docs(h: Http, pages: int = 3) -> list:
    out = sebi_parse(h.get(SEBI_LIST, as_='text'))
    for pg in range(2, pages + 1):            # later pages come from the listing's own AJAX call
        if h.fake:
            break
        try:
            r = h.s.post(SEBI_AJAX, data={'nextValue': str(pg - 1), 'next': 'n', 'search': '', 'fromDate': '', 'toDate': '', 'fromYear': '', 'toYear': '', 'deptId': '-1',
                                          'sid': '3', 'ssid': '15', 'smid': '10', 'ssidhidden': '15', 'intmid': '-1', 'sText': 'Filings', 'ssText': 'Public Issues',
                                          'smText': 'Draft Offer Documents filed with SEBI', 'doDirect': '-1'},
                         headers={'Referer': SEBI_LIST, 'X-Requested-With': 'XMLHttpRequest'}, timeout=30)
            if r.ok:
                out.extend(sebi_parse(r.text))
        except Exception:
            break
    seen, uniq = set(), []
    for d in out:
        if d['url'] not in seen:
            seen.add(d['url']); uniq.append(d)
    if not uniq:
        raise RuntimeError('SEBI listing parsed no documents')
    return uniq


# ─────────────────────────────── United States ───────────────────────────────
def nasdaq_ipos(h: Http) -> list:
    this_m = NOW.strftime('%Y-%m'); prev = (NOW.replace(day=1) - dt.timedelta(days=2)).strftime('%Y-%m')
    hdr = {'Accept': 'application/json, text/plain, */*', 'Origin': 'https://www.nasdaq.com', 'Referer': 'https://www.nasdaq.com/'}
    rows, seen = [], set()
    for m in (this_m, prev):
        try:
            j = h.get('https://api.nasdaq.com/api/ipo/calendar?date=' + m, headers=hdr)
        except Exception:
            if m == this_m: raise
            continue
        d = (j or {}).get('data') or {}
        for bucket, label in (('priced', 'Priced'), ('upcoming', 'Upcoming'), ('filed', 'Filed'), ('withdrawn', 'Withdrawn')):
            b = d.get(bucket) or {}
            lst = (b.get('upcomingTable') or {}).get('rows') if bucket == 'upcoming' else b.get('rows')
            for o in lst or []:
                key = f"{o.get('companyName')}|{label}"
                if not o.get('companyName') or key in seen:
                    continue
                seen.add(key)
                rows.append({'name': o.get('companyName'), 'sym': o.get('proposedTickerSymbol'), 'status': label, 'ex': o.get('proposedExchange'),
                             'price': o.get('proposedSharePrice'), 'shares': o.get('sharesOffered'), 'size': o.get('dollarValueOfSharesOffered'),
                             'open': pdate(o.get('expectedPriceDate') or o.get('pricedDate') or o.get('filedDate')),
                             'list': pdate(o.get('pricedDate')) if bucket == 'priced' else None, 'src': 'Nasdaq',
                             'raw': {k: v for k, v in o.items() if isinstance(v, (str, int, float)) and v != ''}})
    return rows


def sec_contact() -> str:
    """SEC's fair-access rules require every automated request to name a real contact e-mail; requests without one
    are refused (HTTP 403). Set it once as the repository variable SEC_CONTACT."""
    c = (os.environ.get('SEC_CONTACT') or '').strip()
    if not re.match(r'^[^@\s]+@[^@\s]+\.[a-z]{2,}$', c, re.I) or c.endswith('noreply.github.com'):
        raise RuntimeError('SEC needs a contact e-mail: add the repository variable SEC_CONTACT (Settings → Secrets and variables → Actions → Variables)')
    return c


def edgar_filings(h: Http) -> list:
    start = (NOW - dt.timedelta(days=75)).strftime('%Y-%m-%d'); end = NOW.strftime('%Y-%m-%d')
    contact = sec_contact()
    j = h.get(f'https://efts.sec.gov/LATEST/search-index?forms=S-1,F-1&dateRange=custom&startdt={start}&enddt={end}',
              headers={'User-Agent': f'Quantis Terminal {contact}', 'Accept': 'application/json'})
    out, seen = [], set()
    for hit in ((j or {}).get('hits') or {}).get('hits') or []:
        s = hit.get('_source') or {}
        adsh, _, file = str(hit.get('_id', '')).partition(':')
        cik = str((s.get('ciks') or [''])[0]).lstrip('0')
        name = re.sub(r'\s*\(CIK.*$', '', str((s.get('display_names') or [''])[0]))
        name = re.sub(r'\s*\([A-Z.,\s]+\)\s*$', '', name).strip()
        if not name or name in seen:
            continue
        seen.add(name)
        out.append({'name': name, 'title': (s.get('display_names') or [''])[0], 'kind': s.get('form') or (s.get('root_forms') or [''])[0],
                    'date': pdate(s.get('file_date')), 'src': 'SEC EDGAR',
                    'url': f'https://www.sec.gov/Archives/edgar/data/{cik}/{adsh.replace("-", "")}/{file}' if cik and adsh else ''})
    return out


# ─────────────────────────────── World ───────────────────────────────
def finnhub_ipos(h: Http) -> list:
    key = os.environ.get('FINNHUB_KEY', '').strip()
    if not key:
        return []
    frm = (NOW - dt.timedelta(days=45)).strftime('%Y-%m-%d'); to = (NOW + dt.timedelta(days=90)).strftime('%Y-%m-%d')
    j = h.get(f'https://finnhub.io/api/v1/calendar/ipo?from={frm}&to={to}&token={quote(key)}')
    st = {'expected': 'Upcoming', 'priced': 'Priced', 'withdrawn': 'Withdrawn', 'filed': 'Filed'}
    return [{'name': o.get('name'), 'sym': o.get('symbol'), 'status': st.get(o.get('status'), str(o.get('status') or '').title()), 'ex': o.get('exchange'),
             'price': o.get('price'), 'shares': o.get('numberOfShares'), 'size': o.get('totalSharesValue'), 'open': pdate(o.get('date')), 'src': 'Finnhub'}
            for o in (j or {}).get('ipoCalendar') or [] if o.get('name')]


# ─────────────────────────────── NSE documents (Company Intelligence) ───────────────────────────────
# Order matters: the first match wins. Only real transcripts count as 'concall' — NSE files many intimations of
# investor meetings ("executives will be participating in…") and audio links under the same heading.
DOC_KINDS = [('concall', r'\btranscript'), ('audio', r'audio recording|audio/video recording|webcast|video recording'),
             ('meet', r'institutional investors?.? meet|analysts?.{0,30}meet|investor meet|con\.? ?call|conference call|earnings call|participating in'),
             ('annual', r'annual report'), ('presentation', r'investor presentation|earnings presentation|analyst presentation'),
             ('results', r'financial results|outcome of board meeting')]


def tv_top_india(h: Http, n: int = 200) -> list:
    """largest NSE listings by market value, from TradingView's public screener (works from GitHub's servers)"""
    body = {'filter': [{'left': 'exchange', 'operation': 'equal', 'right': 'NSE'}, {'left': 'type', 'operation': 'equal', 'right': 'stock'},
                       {'left': 'is_primary', 'operation': 'equal', 'right': True}],
            'columns': ['name', 'market_cap_basic'], 'sort': {'sortBy': 'market_cap_basic', 'sortOrder': 'desc'}, 'range': [0, n]}
    if h.fake:
        j = h.get('https://scanner.tradingview.com/india/scan#' + json.dumps(body))
    else:
        r = h.s.post('https://scanner.tradingview.com/india/scan', data=json.dumps(body), headers={'Content-Type': 'text/plain;charset=UTF-8', 'Origin': 'https://www.tradingview.com'}, timeout=30)
        r.raise_for_status(); j = r.json()
    return [str(d.get('s', '')).split(':', 1)[-1] for d in (j or {}).get('data') or [] if d.get('s')]


def nifty100(h: Http, n: int = 200) -> list:
    """companies covered by the documents feed: NIFTY 200 from NSE, else the 200 largest NSE listings from TradingView"""
    for idx in ('NIFTY 200', 'NIFTY 100'):
        try:
            j = h.nse('equity-stockIndices?index=' + quote(idx))
            syms = [d.get('symbol') for d in arr(j) if d.get('symbol') and not str(d.get('symbol')).startswith('NIFTY')]
            if len(syms) >= 50:
                return syms[:n]
        except Exception:
            pass
    try:
        syms = tv_top_india(h, n)
        if len(syms) >= 50:
            return syms
    except Exception as e:
        print(f'[docs] TradingView universe failed: {e}', file=sys.stderr)
    return ['RELIANCE', 'TCS', 'HDFCBANK', 'ICICIBANK', 'INFY', 'BHARTIARTL', 'ITC', 'SBIN', 'LT', 'HINDUNILVR', 'BAJFINANCE', 'KOTAKBANK',
            'AXISBANK', 'MARUTI', 'SUNPHARMA', 'HCLTECH', 'M&M', 'TITAN', 'ULTRACEMCO', 'NTPC', 'ASIANPAINT', 'ONGC', 'TATAMOTORS', 'WIPRO',
            'POWERGRID', 'NESTLEIND', 'ADANIENT', 'JSWSTEEL', 'TATASTEEL', 'COALINDIA', 'BAJAJFINSV', 'TECHM', 'GRASIM', 'HINDALCO', 'CIPLA',
            'DRREDDY', 'BRITANNIA', 'EICHERMOT', 'HEROMOTOCO', 'APOLLOHOSP', 'DIVISLAB', 'TATACONSUM', 'BPCL', 'INDUSINDBK', 'SBILIFE', 'HDFCLIFE']


def pdf_text(data: bytes, max_pages: int = 80) -> str:
    from pypdf import PdfReader
    r = PdfReader(io.BytesIO(data)); parts = []
    for i, pg in enumerate(r.pages):
        if i >= max_pages: break
        try: parts.append(pg.extract_text() or '')
        except Exception: pass
    return re.sub(r'[ \t]+', ' ', '\n'.join(parts)).strip()


# ─────────────────────────────── Full financial statements ───────────────────────────────
# Yahoo Finance's fundamentals time series: every line of the income statement, balance sheet and cash-flow
# statement — annual (about four years) and quarterly (about five quarters), for listings worldwide.
FIN_ITEMS = {
    'income': ['TotalRevenue', 'OperatingRevenue', 'CostOfRevenue', 'GrossProfit', 'OperatingExpense', 'SellingGeneralAndAdministration', 'GeneralAndAdministrativeExpense',
               'SellingAndMarketingExpense', 'ResearchAndDevelopment', 'DepreciationAndAmortizationInIncomeStatement', 'OtherOperatingExpenses', 'OperatingIncome',
               'InterestIncome', 'InterestExpense', 'NetInterestIncome', 'NetNonOperatingInterestIncomeExpense', 'OtherIncomeExpense', 'OtherNonOperatingIncomeExpenses',
               'SpecialIncomeCharges', 'TotalUnusualItems', 'PretaxIncome', 'TaxProvision', 'TaxRateForCalcs', 'NetIncomeContinuousOperations', 'NetIncomeDiscontinuousOperations',
               'MinorityInterests', 'NetIncome', 'NetIncomeCommonStockholders', 'BasicEPS', 'DilutedEPS', 'BasicAverageShares', 'DilutedAverageShares',
               'EBIT', 'EBITDA', 'NormalizedEBITDA', 'NormalizedIncome', 'ReconciledDepreciation', 'TotalExpenses'],
    'balance': ['TotalAssets', 'CurrentAssets', 'CashCashEquivalentsAndShortTermInvestments', 'CashAndCashEquivalents', 'OtherShortTermInvestments', 'Receivables', 'AccountsReceivable',
                'Inventory', 'PrepaidAssets', 'OtherCurrentAssets', 'TotalNonCurrentAssets', 'NetPPE', 'GrossPPE', 'AccumulatedDepreciation', 'GoodwillAndOtherIntangibleAssets',
                'Goodwill', 'OtherIntangibleAssets', 'InvestmentsAndAdvances', 'LongTermEquityInvestment', 'InvestmentinFinancialAssets', 'NonCurrentDeferredTaxesAssets',
                'OtherNonCurrentAssets', 'TotalLiabilitiesNetMinorityInterest', 'CurrentLiabilities', 'PayablesAndAccruedExpenses', 'AccountsPayable', 'CurrentProvisions',
                'CurrentDebtAndCapitalLeaseObligation', 'CurrentDebt', 'OtherCurrentLiabilities', 'TotalNonCurrentLiabilitiesNetMinorityInterest',
                'LongTermDebtAndCapitalLeaseObligation', 'LongTermDebt', 'LongTermCapitalLeaseObligation', 'LongTermProvisions', 'NonCurrentDeferredTaxesLiabilities',
                'OtherNonCurrentLiabilities', 'TotalEquityGrossMinorityInterest', 'StockholdersEquity', 'CommonStock', 'AdditionalPaidInCapital', 'RetainedEarnings',
                'TreasuryStock', 'OtherEquityInterest', 'MinorityInterest', 'TotalCapitalization', 'TotalDebt', 'NetDebt', 'WorkingCapital', 'InvestedCapital',
                'TangibleBookValue', 'CapitalLeaseObligations', 'ShareIssued', 'OrdinarySharesNumber'],
    'cashflow': ['OperatingCashFlow', 'NetIncomeFromContinuingOperations', 'DepreciationAndAmortization', 'DeferredTax', 'StockBasedCompensation', 'OtherNonCashItems',
                 'ChangeInWorkingCapital', 'ChangeInReceivables', 'ChangeInInventory', 'ChangeInPayable', 'ChangeInOtherCurrentAssets', 'ChangeInOtherCurrentLiabilities',
                 'TaxesRefundPaid', 'InvestingCashFlow', 'CapitalExpenditure', 'NetPPEPurchaseAndSale', 'PurchaseOfPPE', 'SaleOfPPE', 'NetBusinessPurchaseAndSale',
                 'PurchaseOfBusiness', 'NetInvestmentPurchaseAndSale', 'PurchaseOfInvestment', 'SaleOfInvestment', 'InterestReceivedCFI', 'DividendsReceivedCFI',
                 'NetOtherInvestingChanges', 'FinancingCashFlow', 'NetIssuancePaymentsOfDebt', 'IssuanceOfDebt', 'RepaymentOfDebt', 'NetCommonStockIssuance',
                 'IssuanceOfCapitalStock', 'RepurchaseOfCapitalStock', 'CashDividendsPaid', 'InterestPaidCFF', 'NetOtherFinancingCharges', 'ChangesInCash',
                 'EffectOfExchangeRateChanges', 'BeginningCashPosition', 'EndCashPosition', 'FreeCashFlow', 'IncomeTaxPaidSupplementalData', 'InterestPaidSupplementalData'],
}
YF_SUFFIX = {'NSE': '.NS', 'BSE': '.BO', 'NASDAQ': '', 'NYSE': '', 'AMEX': '', 'LSE': '.L', 'XETR': '.DE', 'TSE': '.T', 'HKEX': '.HK', 'TSX': '.TO', 'ASX': '.AX',
             'EURONEXT': '.PA', 'SIX': '.SW', 'KRX': '.KS', 'TWSE': '.TW', 'SGX': '.SI', 'BMFBOVESPA': '.SA', 'JSE': '.JO', 'MIL': '.MI', 'BME': '.MC'}


def yf_symbol(tv: str) -> Optional[str]:
    ex, _, t = str(tv).partition(':')
    if ex not in YF_SUFFIX or not t:
        return None
    if ex == 'HKEX': t = t.zfill(4)
    return t.replace('.', '-') + YF_SUFFIX[ex] if ex in ('NASDAQ', 'NYSE', 'AMEX') else t + YF_SUFFIX[ex]


def yahoo_statements(h: Http, ysym: str) -> dict:
    """{'annual': {stmt: {item: {date: value}}}, 'quarterly': {...}, 'currency'}"""
    out = {'annual': {}, 'quarterly': {}}; ccy = None
    p2 = int(NOW.timestamp()); p1 = p2 - 12 * 365 * 86400
    for freq in ('annual', 'quarterly'):
        types = ','.join(freq + it for st in FIN_ITEMS.values() for it in st)
        last = None
        for host in ('query2', 'query1'):
            try:
                j = h.get(f'https://{host}.finance.yahoo.com/ws/fundamentals-timeseries/v1/finance/timeseries/{quote(ysym)}?symbol={quote(ysym)}&type={types}&period1={p1}&period2={p2}&merge=false&padTimeSeries=false&lang=en-US&region=US',
                          headers={'Accept': 'application/json'}, tries=2)
                res = ((j or {}).get('timeseries') or {}).get('result') or []
                for r in res:
                    t = ((r.get('meta') or {}).get('type') or [''])[0]
                    vals = r.get(t) or []
                    item = t[len(freq):]
                    st = next((k for k, v in FIN_ITEMS.items() if item in v), None)
                    if not st: continue
                    series = {}
                    for v in vals:
                        if not v or v.get('reportedValue') is None: continue
                        series[v.get('asOfDate')] = (v['reportedValue'] or {}).get('raw')
                        ccy = ccy or v.get('currencyCode')
                    if series:
                        out[freq].setdefault(st, {})[item] = series
                last = None; break
            except Exception as e:
                last = e
        if last and not out[freq]:
            raise RuntimeError(f'{ysym}: {last}')
    out['currency'] = ccy
    return out


def financials_job(h: Http, out: str, budget_s: int = 420, per_run: int = 350) -> dict:
    """statements for the largest listings (NSE 500, US 500, other markets' leaders), oldest files first"""
    t0 = time.time()
    uni = []
    for market, n in (('india', 500), ('america', 500), ('uk', 60), ('germany', 40), ('japan', 60), ('hongkong', 40), ('canada', 40), ('australia', 40)):
        try:
            body = {'filter': [{'left': 'type', 'operation': 'equal', 'right': 'stock'}, {'left': 'is_primary', 'operation': 'equal', 'right': True}],
                    'columns': ['name'], 'sort': {'sortBy': 'market_cap_basic', 'sortOrder': 'desc'}, 'range': [0, n]}
            if h.fake:
                j = h.get(f'https://scanner.tradingview.com/{market}/scan#' + json.dumps(body))
            else:
                r = h.s.post(f'https://scanner.tradingview.com/{market}/scan', data=json.dumps(body), headers={'Content-Type': 'text/plain;charset=UTF-8', 'Origin': 'https://www.tradingview.com'}, timeout=30)
                r.raise_for_status(); j = r.json()
            uni += [d['s'] for d in (j or {}).get('data') or [] if d.get('s')]
        except Exception as e:
            print(f'[financials] universe {market}: {e}', file=sys.stderr)
    idx = read(out, 'fin/index.json') or {}
    have = idx.get('symbols') or {}
    todo = sorted([s for s in uni if yf_symbol(s)], key=lambda s: (have.get(s) or {}).get('at', ''))
    done = fail = 0
    for tv in todo[:per_run]:
        if time.time() - t0 > budget_s: break
        ys = yf_symbol(tv)
        try:
            d = yahoo_statements(h, ys)
            if not d['annual'] and not d['quarterly']:
                fail += 1; continue
            d.update({'symbol': tv, 'yahoo': ys, 'source': 'Yahoo Finance (fundamentals time series)', '_generated': ISO_NOW})
            write(out, f"fin/{tv.replace(':', '_')}.json", d)
            have[tv] = {'at': ISO_NOW, 'ccy': d.get('currency'), 'years': len(next(iter(d['annual'].get('income', {}).values()), {}))}
            done += 1
        except Exception as e:
            fail += 1
            if fail > 25 and done == 0: raise
    write(out, 'fin/index.json', {'symbols': have})
    if not have:
        raise RuntimeError('no statements collected')
    return {'updated': done, 'failed': fail, 'covered': len(have)}


# ─────────────────────────────── Every listed company, with its listing date ───────────────────────────────
def _csv_rows(text: str) -> list:
    import csv
    return [{(k or '').strip(): (v or '').strip() for k, v in r.items()} for r in csv.DictReader(io.StringIO(text))]


def listings_job(h: Http, out: str) -> dict:
    """NSE main board + SME (symbol, name, ISIN, listing date) and the US (Nasdaq screener: IPO year, sector)"""
    res, errs = {}, []
    nse = []
    for url, board in (('https://nsearchives.nseindia.com/content/equities/EQUITY_L.csv', 'Main board'), ('https://nsearchives.nseindia.com/emerge/corporates/content/SME_EQUITY_L.csv', 'SME')):
        try:
            t = h.get(url, headers={'Referer': 'https://www.nseindia.com/'}, as_='text', timeout=60)
            for r in _csv_rows(t):
                sym = r.get('SYMBOL'); name = r.get('NAME OF COMPANY') or r.get('NAME_OF_COMPANY')
                d = pdate(r.get('DATE OF LISTING') or r.get('DATE_OF_LISTING') or r.get(' DATE OF LISTING'))
                if sym and name:
                    nse.append({'sym': sym, 'name': name, 'isin': r.get('ISIN NUMBER') or r.get('ISIN_NUMBER'), 'listed': d, 'series': r.get('SERIES'), 'board': board,
                                'faceValue': num(r.get('FACE VALUE') or r.get('FACE_VALUE'))})
        except Exception as e:
            errs.append(f'NSE {board}: {e}')
    if nse:
        nse.sort(key=lambda r: r['listed'] or '9999')
        write(out, 'listings/nse.json', {'rows': nse, 'source': 'NSE list of securities (EQUITY_L, SME_EQUITY_L)'})
        res['nse'] = len(nse)
    try:
        j = h.get('https://api.nasdaq.com/api/screener/stocks?tableonly=true&limit=25000&download=true', headers={'Accept': 'application/json', 'Origin': 'https://www.nasdaq.com', 'Referer': 'https://www.nasdaq.com/'}, timeout=90)
        rows = (((j or {}).get('data') or {}).get('rows')) or []
        us = [{'sym': r.get('symbol', '').strip(), 'name': r.get('name'), 'ipoYear': int(r['ipoyear']) if str(r.get('ipoyear') or '').isdigit() else None,
               'country': r.get('country') or None, 'sector': r.get('sector') or None, 'industry': r.get('industry') or None} for r in rows if r.get('symbol')]
        if us:
            write(out, 'listings/us.json', {'rows': us, 'source': 'Nasdaq stock screener (all US-listed shares)'})
            res['us'] = len(us)
    except Exception as e:
        errs.append(f'Nasdaq: {e}')
    if not res:
        raise RuntimeError('; '.join(errs) or 'no listings')
    if errs: res['errors'] = errs
    return res


# ─────────────────────────────── IPO intermediaries (from the offer document) ───────────────────────────────
# Every Indian offer document has a "GENERAL INFORMATION" chapter naming everyone who works on the issue.
IPOI_ROLES = [
    ('brlm', 'Book running lead managers (merchant bankers)', r'book\s*running\s*lead\s*managers?|lead\s*managers?\s*to\s*the\s*(offer|issue)|merchant\s*bankers?'),
    ('registrar', 'Registrar to the issue (RTA)', r'registrar\s*to\s*the\s*(offer|issue)'),
    ('statutory_auditor', 'Statutory auditor', r'statutory\s*auditors?(\s*(of|to)\s*(our|the)\s*company)?'),
    ('peer_review_auditor', 'Peer-reviewed auditor', r'peer[\s-]*review(ed)?\s*auditors?'),
    ('legal_company', 'Legal counsel to the company', r'legal\s*(counsel|advisors?)\s*to\s*(our|the)\s*company'),
    ('legal_brlm', 'Legal counsel to the lead managers', r'legal\s*(counsel|advisors?)\s*to\s*the\s*(book\s*running\s*)?lead\s*managers?|legal\s*counsel\s*to\s*the\s*brlms?'),
    ('legal_offer', 'Legal counsel to the offer', r'legal\s*(counsel|advisors?)\s*to\s*the\s*(offer|issue)'),
    ('legal_selling', 'Legal counsel to the selling shareholders', r'legal\s*(counsel|advisors?)\s*to\s*(the\s*)?(promoter\s*)?selling\s*shareholders?'),
    ('bankers_offer', 'Bankers to the offer (escrow / refund / public-offer account)', r'bankers?\s*to\s*the\s*(offer|issue)|escrow\s*collection\s*bank|public\s*(offer|issue)\s*account\s*bank|refund\s*bank'),
    ('sponsor_bank', 'Sponsor bank (UPI)', r'sponsor\s*banks?'),
    ('company_bankers', 'Bankers to the company', r'bankers?\s*to\s*(our|the)\s*company'),
    ('syndicate', 'Syndicate members', r'syndicate\s*members?'),
    ('monitoring_agency', 'Monitoring agency', r'monitoring\s*agency'),
    ('market_maker', 'Market maker (SME)', r'market\s*makers?'),
    ('underwriter', 'Underwriters', r'underwriters?\b'),
    ('rating_agency', 'Credit rating / IPO grading agency', r'credit\s*rating\s*agency|ipo\s*grading|grading\s*agency'),
    ('trustee', 'Debenture trustee', r'debenture\s*trustees?'),
    ('expert', 'Experts (independent chartered accountant, valuers…)', r'independent\s*chartered\s*accountant|experts?\s*to\s*the\s*(offer|issue)'),
    ('cs', 'Company secretary and compliance officer', r'company\s*secretary\s*(and|&)\s*compliance\s*officer'),
]
_FIRM = re.compile(r'(limited|ltd\.?|llp|private|pvt\.?|& co\.?|and co\.?|associates|advocates|partners|solicitors|bank\b|capital|securities|chartered accountants|co\.\s*llp|legal|law\s*offices|cyril|khaitan|trilegal|azb|shardul|jsa\b|desai|amarchand|crawford|link intime|kfin|bigshare|skyline|cameo|purva|mufg|maashitla)', re.I)
_STOP = re.compile(r'^(address|tel|telephone|e-?mail|website|investor grievance|contact person|sebi registration|cin\b|registration no|fax|\+?\d|www\.|http)', re.I)


IPOI_PV = 3      # parser version: documents read by an older parser are read again
_NOT_FIRM = re.compile(r'(stock exchange|bse limited|national stock exchange|securities and exchange board|reserve bank|depository|npci|national payments|'
                       r'registrar of companies|ministry of|government of|\bsebi\b|our company|the company|selling shareholder|promoter|wilful|clearing member|'
                       r'as mentioned|see “|see "|page \d|section titled|in this case|which is|who has|who have|registered with)', re.I)
_BAD_START = re.compile(r'^(being|in |this |the |a |an |any |and |or |of |for |to |with |by |namely|together|for |\(|“|"|bank\(s\)|regulations|account|proceeds|offer|issue|'
                        r'parties|underwriter|registrar|syndicate|sponsor|escrow|refund|public|statutory|legal|bankers?|book|lead|merchant|monitoring|market maker|'
                        r'chartered|peer|company|stock|date|tel|e-?mail|website|contact|investor|sebi|cin|address)\b', re.I)
FIRM_NAME = re.compile(r"[A-Z][A-Za-z0-9&.,'’()\- ]{1,90}?(?:Private Limited|Pvt\.? Ltd\.?|Limited|Ltd\.?|LLP|& Co\.?|and Co\.?|& Associates|Associates|Advocates(?: & Solicitors)?|Partners|Solicitors)\b")
_TOC = re.compile(r'(table of contents|^\s*contents\s*$)', re.I | re.M)


def _clean_firm(n: str) -> str:
    n = re.sub(r'\s+', ' ', n or '').strip(' ,;:.*$#@')
    n = re.sub(r'^(?:name|firm name|m/s\.?)\s*:?\s*', '', n, flags=re.I)
    n = re.sub(r',?\s*chartered(?: accountants?)?$', '', n, flags=re.I)
    n = re.sub(r'^((?:\S+\s){2,3})\1', r'\1', n + ' ').strip()          # "Jefferies India Jefferies India Private Limited"
    if n.isupper() and len(n) > 6:
        n = ' '.join(w if len(w) <= 3 and w not in ('LIMITED',) else w.title() for w in n.split()).replace(' Private Limited', ' Private Limited')
    n = re.sub(r'\s*\((?:formerly|earlier)[^)]*\)?\s*$', '', n, flags=re.I)        # "(formerly known as …)"
    n = re.sub(r'^(?:and|namely|being|i\.e\.)\s+', '', n, flags=re.I)
    return n.strip(' ,;:.*')


def _ok_firm(n: str, issuer: str = '') -> bool:
    if not n or len(n) < 5 or len(n) > 85 or _BAD_START.match(n) or _NOT_FIRM.search(n):
        return False
    if not re.match(r'^[A-Z0-9]', n) or n.count(',') > 2 or (len(n.split()) < 2 and not re.match(r'^(trilegal|azb|jsa|khaitan|veritas|induslaw|samvad|argus|saraf|elp|luthra)\b', n, re.I)):
        return False
    if re.match(r'^(bank|banks|private|limited|capital|securities)\b', n, re.I) and len(n.split()) <= 2:
        return False
    if issuer and re.sub(r'\W', '', n.lower())[:18] == re.sub(r'\W', '', issuer.lower())[:18]:
        return False
    if re.search(r'\b(towers?|centres?|centers?|bhavan|plaza|mall|estate|heights|square|court|complex|house|road|floor)\b', n, re.I):
        return False
    low = [w for w in re.findall(r"[A-Za-z][\w'’-]*", n) if w[0].islower() and w not in ('of', 'and', 'the', 'for', 'de', 'da', 'in')]
    return len(low) == 0


_RTA = re.compile(r'(mufg intime|link intime|kfin|karvy|bigshare|skyline financial|cameo corporate|purva sharegistry|maashitla|integrated registry|alankit|beetal|adroit corporate|niche technologies|satellite corporate)', re.I)
_ROLE_OK = {
    'brlm': lambda n: not _RTA.search(n) and not re.search(r'\bbroker centres?\b', n, re.I),
    'registrar': lambda n: not re.search(r'\bbank\b', n, re.I),
    'bankers_offer': lambda n: bool(re.search(r'\bbank\b|state bank', n, re.I)),
    'sponsor_bank': lambda n: bool(re.search(r'\bbank\b', n, re.I)),
    'company_bankers': lambda n: bool(re.search(r'\bbank\b', n, re.I)),
    'monitoring_agency': lambda n: bool(re.search(r'rating|crisil|icra|\bcare\b|acuite|brickwork|infomerics|\bbank\b', n, re.I)),
    'rating_agency': lambda n: bool(re.search(r'rating|crisil|icra|\bcare\b|acuite|brickwork|infomerics', n, re.I)),
    'statutory_auditor': lambda n: not re.search(r'\bbank\b|limited$', n, re.I),
    'peer_review_auditor': lambda n: not re.search(r'\bbank\b|limited$', n, re.I),
    'syndicate': lambda n: not _RTA.search(n),
    'market_maker': lambda n: not _RTA.search(n),
    'underwriter': lambda n: not _RTA.search(n),
}


def clean_roles(roles: dict) -> dict:
    """keep plausible names per role; drop duplicates that differ only in case or a trailing suffix"""
    out = {}
    for k, v in (roles or {}).items():
        if k == 'cs':
            continue                      # a person, not a firm
        seen, keep = set(), []
        for n in v:
            n = _clean_firm(n)
            key = re.sub(r'\W|limited|ltd|private|pvt|llp', '', n.lower())
            single_law = k.startswith('legal') and re.match(r'^[A-Z][a-z]+$', n or '')
            if not n or key in seen or not _ROLE_OK.get(k, lambda x: True)(n) or not (single_law or _ok_firm(n)) or re.search(r'\bprivate$', n, re.I):
                continue
            if any(key and (key in s2 or s2 in key) for s2 in seen):
                continue
            seen.add(key); keep.append(n)
        if keep:
            out[k] = keep[:8]
    return out


def _is_toc(t: str) -> bool:
    return bool(_TOC.search(t or '')) or len(re.findall(r'\S\s+\d{1,3}\s*$', t or '', re.M)) >= 10


def _gi_start(pages: list) -> Optional[int]:
    """page index where the GENERAL INFORMATION chapter starts (not the table of contents)"""
    for k, t in enumerate(pages):
        if _is_toc(t):
            continue
        if re.search(r'^\s*(?:SECTION\s+[IVX]+\s*[-–:]?\s*)?GENERAL\s+INFORMATION\s*$', t or '', re.M):
            near = '\n'.join(pages[k:k + 3])
            if re.search(r'registrar\s*to\s*the\s*(offer|issue)|book\s*running|lead\s*managers?', near, re.I):
                return k
    return None


def _gi_text(pages: list) -> str:
    """the GENERAL INFORMATION chapter (start page + following pages)"""
    start = _gi_start(pages)
    if start is None:     # some documents have no chapter heading on its own line: the page that lists the parties
        for k, t in enumerate(pages):
            if _is_toc(t) or re.search(r'term\s+description|definitions\s+and\s+abbreviations|conventional\s+and\s+general\s+terms|offer\s+related\s+terms|issue\s+related\s+terms', t or '', re.I):
                continue
            if re.search(r'^\s*registrar\s*to\s*the\s*(offer|issue)\b', t or '', re.I | re.M) and re.search(r'^\s*(statutory\s*auditors?|legal\s*counsel|bankers?\s*to)', t or '', re.I | re.M):
                start = k; break
    if start is None:
        return ''
    return '\n'.join(pages[start:start + 9])


# the definitions table ("Offer related terms") names most parties in one sentence each
DEF_TERMS = [
    ('brlm', r'(?:“|")?(?:Book Running Lead Managers?|BRLMs?|Lead Managers?)(?:”|")?[^\n]{0,60}?(?:\n[^\n]{0,120}){0,2}?'),
    ('registrar', r'(?:“|")?Registrar to the (?:Offer|Issue)(?:”|")?'),
    ('sponsor_bank', r'(?:“|")?Sponsor Banks?(?:\(s\))?(?:”|")?'),
    ('bankers_offer', r'(?:“|")?(?:Escrow Collection Banks?|Public (?:Offer|Issue) Account Banks?|Refund Banks?|Bankers? to the (?:Offer|Issue))(?:\(s\))?(?:”|")?'),
    ('syndicate', r'(?:“|")?Syndicate Members?(?:”|")?'),
    ('monitoring_agency', r'(?:“|")?Monitoring Agency(?:”|")?'),
    ('statutory_auditor', r'(?:“|")?(?:Statutory )?Auditors?(?: of our Company| to our Company)?(?:”|")?'),
    ('market_maker', r'(?:“|")?Market Makers?(?:”|")?'),
    ('underwriter', r'(?:“|")?Underwriters?(?:”|")?'),
]


def _defs_roles(text: str, issuer: str = '') -> dict:
    flat = re.sub(r'[ \t]+', ' ', text or '')
    out = {}
    for key, term in DEF_TERMS:
        for m in re.finditer(r'(?m)^\s*' + term + r'(?:\s+or\s+(?:“|")?[A-Za-z’\' ]{2,30}(?:”|")?)?\s', flat):
            win = re.split(r'\n\s*[“"]', flat[m.end():m.end() + 420])[0].replace('\n', ' ')
            win = re.split(r'(?<=[a-z\)])\.\s+[A-Z]|\s(?:Term|Description)\s', win)[0]
            win = re.sub(r'\((?:formerly|earlier)[^)]*\)', ' ', win, flags=re.I)
            anchor = re.search(r'(?:namely|in this case being|in this case|being|i\.e\.|viz\.?)[,:]?\s+', win, re.I)
            if re.match(r'\s*[A-Z][\w&.\' ]{2,60}?(?:Limited|LLP|Ltd)', win):
                seg = win           # the definition is just the firm's name
            elif anchor:
                seg = win[anchor.end():]
            else:
                continue
            names = [_clean_firm(x) for x in FIRM_NAME.findall(seg[:300])]
            names = [n for n in names if _ok_firm(n, issuer)]
            if names:
                out.setdefault(key, [])
                out[key] += [n for n in names if n.lower() not in [y.lower() for y in out[key]]]
    return out


def parse_intermediaries(text: str, issuer: str = '') -> dict:
    """role → list of firm names read from the chapter (firm-like lines after each heading)"""
    lines = [re.sub(r'\s+', ' ', l).strip() for l in (text or '').splitlines()]
    lines = [l for l in lines if l]
    head = lambda l, rx: re.match(r'^(the\s+)?(' + rx + r')\b[\s:*()a-z,/&-]*$', l, re.I)
    out = {}
    for i, l in enumerate(lines):
        if len(l) > 140:
            continue
        for key, label, rx in IPOI_ROLES:
            if not head(l, rx):
                continue
            names = []
            for nxt in lines[i + 1:i + 16]:
                if any(head(nxt, r2) for _, _, r2 in IPOI_ROLES):
                    break
                if _STOP.match(nxt) or len(nxt) > 110 or len(nxt) < 4:
                    continue
                if re.match(r'^(chartered accountants?|advocates?( (and|&) solicitors)?|solicitors|statutory auditors?|peer review(ed)? auditors?|legal counsel.*|firm registration.*|icai firm.*)$', nxt, re.I):
                    continue
                if _FIRM.search(nxt) and not re.search(r'\b(road|floor|tower|building|nagar|marg|street|plot|sector|lane|park|complex|chambers|house|mumbai\s*[-–]?\s*\d|delhi\s*[-–]?\s*\d|india\s*\d|maharashtra|karnataka|gujarat|telangana|tamil nadu|west bengal|haryana)\b', nxt, re.I):
                    whole = re.sub(r'\((?:formerly|earlier)[^)]*\)?', ' ', re.sub(r',?\s*chartered accountants?$', '', nxt, flags=re.I), flags=re.I)
                    parts = FIRM_NAME.findall(whole) if re.search(r'(limited|llp|ltd)\W.*\b(and|,)\b.*(limited|llp|ltd)', whole, re.I) else [whole]
                    for nm in parts:
                        nm = _clean_firm(nm)
                        if (_ok_firm(nm, issuer) or (len(nm.split()) == 1 and re.match(r'^[A-Z][a-z]+$', nm) and key.startswith('legal'))) and nm not in names:
                            names.append(nm)
                if len(names) >= 6:
                    break
            if names:
                out.setdefault(key, [])
                out[key] += [n for n in names if n not in out[key]]
            break
    return out


def offer_doc_pdf(h: Http, url: str) -> Optional[bytes]:
    """PDF bytes of an offer document: a SEBI filing page (PDF in its viewer frame), a PDF, or an NSE .zip"""
    if url.lower().endswith('.pdf'):
        b = h.get(url, as_='bytes', timeout=120); return b if b[:4] == b'%PDF' else None
    if url.lower().endswith('.zip'):
        import zipfile
        z = zipfile.ZipFile(io.BytesIO(h.get(url, headers={'Referer': 'https://www.nseindia.com/'}, as_='bytes', timeout=120)))
        names = sorted([n for n in z.namelist() if n.lower().endswith('.pdf')], key=lambda n: -z.getinfo(n).file_size)
        return z.read(names[0]) if names else None
    page = h.get(url, as_='text')
    m = re.search(r"file=(https?://[^'\"&]+\.pdf)", page) or re.search(r"(https?://www\.sebi\.gov\.in/sebi_data/attachdocs/[^'\"]+\.pdf)", page)
    if not m:
        return None
    b = h.get(m.group(1), as_='bytes', timeout=120)
    return b if b[:4] == b'%PDF' else None


def intermediaries_from_pdf(data: bytes, issuer: str = '') -> dict:
    from pypdf import PdfReader
    r = PdfReader(io.BytesIO(data)); pages = []
    for k, pg in enumerate(r.pages):
        if k >= 220: break
        try: pages.append(pg.extract_text() or '')
        except Exception: pages.append('')
        if k >= 40 and k % 5 == 0:       # stop once the chapter (and the pages after its start) are in hand
            st = _gi_start(pages)
            if st is not None and len(pages) >= st + 9: break
    g = _gi_text(pages)
    roles = parse_intermediaries(g, issuer)
    for key, v in _defs_roles('\n'.join(pages[:40]), issuer).items():      # definitions fill the gaps
        roles.setdefault(key, [])
        low = [y.lower() for y in roles[key]]
        roles[key] += [x for x in v if x.lower() not in low and not any(x.lower() in y or y in x.lower() for y in low)]
    roles = clean_roles(roles)
    return {'roles': roles, 'pages': len(r.pages), 'found': bool(g) or bool(roles), 'pv': IPOI_PV, '_text': g, '_defs': '\n'.join(pages[:40])}


def ipo_intermediaries(h: Http, out: str, live: list, filings: list, budget_s: int = 420) -> dict:
    """intermediaries for every open / upcoming NSE issue (NSE page + RHP) and for recent SEBI filings (DRHP)"""
    t0 = time.time(); prev = read(out, 'ipo/intermediaries.json') or {}; old = {d.get('url'): d for d in prev.get('docs', []) if d.get('url')}
    docs, fails = [], []
    todo = []
    for r in live:
        d = r.get('detail') or {}
        rhp = next((x['url'] for x in d.get('docs', []) if re.search(r'red herring|rhp|prospectus', x.get('title', ''), re.I)), None)
        nse_roles = {}
        if d.get('leadManagers'): nse_roles['brlm'] = [x.strip() for x in re.split(r'\s*(?:,|\band\b|;)\s*(?=[A-Z])', d['leadManagers']) if len(x.strip()) > 3]
        if d.get('registrar'): nse_roles['registrar'] = [d['registrar']]
        sb = next((x['v'] for x in d.get('info', []) if re.search(r'sponsor bank', x['k'], re.I)), None)
        if sb: nse_roles['sponsor_bank'] = [x.strip() for x in re.split(r'\s*(?:,|;|\band\b)\s*', sb) if len(x.strip()) > 3]
        mm = next((x['v'] for x in d.get('info', []) if re.search(r'market maker', x['k'], re.I)), None)
        if mm: nse_roles['market_maker'] = [mm]
        todo.append({'name': r['name'], 'sym': r.get('sym'), 'status': r.get('status'), 'ex': r.get('ex'), 'kind': 'RHP' if rhp else None, 'date': r.get('open'), 'url': rhp, 'nse': nse_roles})
    for f in filings[:60]:
        todo.append({'name': f['name'], 'sym': None, 'status': 'Filed with SEBI', 'ex': None, 'kind': f.get('kind'), 'date': f.get('date'), 'url': f['url'], 'nse': {}})
    for t in todo:
        o = old.get(t['url']) if t['url'] else None
        if o and o.get('found') is not None and o.get('pv') == IPOI_PV:
            roles = dict(o.get('docRoles') or {}); t['found'] = o.get('found'); t['pages'] = o.get('pages'); t['pv'] = IPOI_PV
        elif t['url'] and time.time() - t0 < budget_s:
            roles = {}
            try:
                b = offer_doc_pdf(h, t['url'])
                if b:
                    r = intermediaries_from_pdf(b, re.sub(r'\s*-\s*notice.*$', '', t['name'], flags=re.I)); roles = r['roles']; t['found'] = r['found']; t['pages'] = r['pages']; t['pv'] = IPOI_PV
                    if os.environ.get('QX_DEBUG_IPOI') and len([x for x in docs if x.get('_text')]) < 3:
                        t['_text'] = r['_text'][:30000]; t['_defs'] = r['_defs'][:60000]
                else:
                    t['found'] = False
            except Exception as e:
                fails.append(f"{t['name']}: {e}"); t['found'] = None
        else:
            roles = {}
        t['docRoles'] = roles
        merged = {}
        for k, v in list(t['nse'].items()) + list(roles.items()):
            merged.setdefault(k, [])
            merged[k] += [x for x in v if x and x.lower() not in [y.lower() for y in merged[k]]]
        t['roles'] = clean_roles(merged) or merged
        docs.append(t)
    labels = {k: lbl for k, lbl, _ in IPOI_ROLES}
    count = {}
    for d in docs:
        for k, v in d['roles'].items():
            for n in v:
                key = (k, re.sub(r'\s+', ' ', n).strip())
                count[key] = count.get(key, 0) + 1
    league = sorted([{'role': k, 'name': n, 'issues': c} for (k, n), c in count.items()], key=lambda x: -x['issues'])[:200]
    write(out, 'ipo/intermediaries.json', {'labels': labels, 'docs': [{k: v for k, v in d.items() if k not in ('_text', '_defs') or os.environ.get('QX_DEBUG_IPOI')} for d in docs], 'league': league, 'errors': fails[:20]})
    return {'issues': len(docs), 'with_roles': sum(1 for d in docs if d['roles']), 'from_documents': sum(1 for d in docs if d.get('docRoles'))}


# Every announcement is sorted into one of these categories (first match wins) so the app can filter and analyse them.
ANN_CATS = [
    ('Results', r'financial results|\bresults\b.*quarter|outcome of board meeting.*result|audited|unaudited'),
    ('Earnings call', r'transcript|con\.? ?call|conference call|earnings call|audio recording|video recording|webcast'),
    ('Investor meet', r'analysts?.{0,30}meet|investor(s)? meet|institutional investor|investor conference|participating in|roadshow'),
    ('Investor presentation', r'investor presentation|earnings presentation|analyst presentation|corporate presentation'),
    ('Dividend', r'dividend'),
    ('Buyback', r'buy ?back'),
    ('Bonus / split', r'\bbonus\b|sub-?division|split of|stock split|consolidation of shares'),
    ('Fund raising', r'qualified institutions placement|\bqip\b|preferential (issue|allotment)|rights issue|non-convertible debenture|\bncds?\b|commercial paper|allotment of|warrants|fund ?rais|esop|employee stock option'),
    ('Credit rating', r'credit rating|\brating\b'),
    ('Order / contract', r'order (win|received|bagged|inflow)|bags? order|receipt of order|award(ed|ing) of (contract|order)|letter of (award|intent)|work order|\bcontract\b|bagging'),
    ('Business update', r'production (and|&) (off-?take|sales)|provisional production|business update|operational (update|performance|highlights)|monthly (sales|business|update)|sales (volume|numbers|update)|auto sales|deposits? (and|&) advances|quarterly update'),
    ('Acquisition / merger', r'acquisition|acquire|amalgamation|merger|demerger|scheme of arrangement|joint venture|divest|slump sale|disinvest|incorporation of (a )?(wholly owned )?subsidiary|stake sale|purchase of stake'),
    ('Management change', r'appointment|resignation|cessation|re-?appointment|change in (directors?|management|kmp|key managerial)|chief (executive|financial)|\bceo\b|\bcfo\b|company secretary|auditor'),
    ('Litigation / penalty', r'litigation|penalt|\bfine\b|show cause|\border\b.*(tribunal|court|sebi|nclt)|\bnclt\b|insolvency|tax demand|search|raid|fraud|default'),
    ('Insider / SAST', r'regulation 7|reg\.? ?7|regulation 29|regulation 31|insider trading|takeover|\bsast\b|acquisition of shares|disclosure under'),
    ('Pledge', r'pledge|encumbrance|encumbered'),
    ('Annual report / AGM', r'annual report|annual general meeting|\bagm\b|notice of'),
    ('Meeting / ballot', r'board meeting|postal ballot|extra-?ordinary general|\begm\b|e-?voting|scrutini[sz]er'),
    ('Clarification', r'clarification|response to|news ?item|media report|price movement|spurt in volume'),
    ('Press release', r'press release|media release|launch|update'),
    ('Shareholding', r'shareholding pattern|share ?holding'),
    ('Compliance', r'regulation 74|certificate|compliance|reconciliation|closure of trading window|trading window|loss of share|duplicate share'),
]


def ann_cat(text: str) -> str:
    return next((c for c, rx in ANN_CATS if re.search(rx, text, re.I)), 'Other')


def mdna_text(text: str, cap: int) -> str:
    """the Management Discussion and Analysis section of an annual report, or the start of the report"""
    hits = [m.start() for m in re.finditer(r'management.{0,3}s? discussion (and|&) analysis', text, re.I)]
    # the first hit is usually the table of contents: take the first one followed by real prose
    for st in hits:
        chunk = text[st:st + cap]
        if len(re.findall(r'[a-z]{4,}', chunk[:4000])) > 400:
            return chunk
    return text[:cap]


def nse_docs(h: Http, out: str, symbols: Optional[list] = None, budget_s: int = 900) -> dict:
    t0 = time.time(); syms = symbols or nifty100(h); index = {}; done = 0
    seen = (read(out, 'docs/nse/index.json') or {}).get('symbols') or {}
    syms = sorted(syms, key=lambda x: (seen.get(x) or {}).get('at', ''))      # least recently refreshed first
    frm = (NOW - dt.timedelta(days=400)).strftime('%d-%m-%Y'); to = NOW.strftime('%d-%m-%Y')
    for sym in syms:
        if time.time() - t0 > budget_s: break
        try:
            j = h.nse(f'corporate-announcements?index=equities&symbol={quote(sym)}&from_date={frm}&to_date={to}')
        except Exception:
            continue
        docs = []; ann = []
        for o in arr(j):
            desc = str(o.get('desc') or '').strip(); body = str(o.get('attchmntText') or '').strip()
            text = f"{desc} {body}"
            kind = next((k for k, rx in DOC_KINDS if re.search(rx, text, re.I)), None)
            url = o.get('attchmntFile'); date = pdate(o.get('an_dt') or o.get('sort_date'))
            ann.append({'cat': ann_cat(text), 'title': desc[:200], 'text': re.sub(r'\s+', ' ', body)[:700], 'date': date,
                        'time': str(o.get('an_dt') or o.get('sort_date') or '')[-8:], 'url': url or None})
            if kind and url:
                docs.append({'kind': kind, 'title': (body or desc).strip()[:240], 'date': date, 'url': url})
        docs.sort(key=lambda d: d['date'] or '', reverse=True)
        ann.sort(key=lambda d: (d['date'] or '', d.get('time') or ''), reverse=True)
        rel = f'docs/nse/{sym}.json'; prev = read(out, rel) or {}
        rec = {'symbol': sym, 'docs': docs[:40], 'ann': ann[:160]}
        # text of the latest earnings-call transcript, investor presentation, results and annual report (MD&A), so the
        # app can analyse them without downloading from NSE (NSE's file server does not answer web pages from other sites)
        texts = {t.get('url'): t for t in (prev.get('texts') or []) + ([prev['concall']] if prev.get('concall') else []) if t and t.get('text')}
        rec['texts'] = []
        for kind, cap, pages in (('concall', 200000, 80), ('presentation', 60000, 80), ('results', 50000, 40), ('annual', 90000, 220)):
            d = next((x for x in docs if x['kind'] == kind and str(x['url']).lower().endswith('.pdf')), None)
            if not d:
                continue
            if d['url'] in texts:
                rec['texts'].append(texts[d['url']]); continue      # unchanged since the last run
            if time.time() - t0 > budget_s:
                continue
            try:
                data = h.get(d['url'], headers={'Referer': 'https://www.nseindia.com/'}, as_='bytes', timeout=90)
                if data[:4] == b'%PDF' and len(data) < 60_000_000:
                    raw = pdf_text(data, max_pages=pages)
                    rec['texts'].append({'url': d['url'], 'kind': kind, 'title': d['title'], 'date': d['date'], 'text': (mdna_text(raw, cap) if kind == 'annual' else raw[:cap])})
            except Exception:
                pass
        cc = next((t for t in rec['texts'] if t.get('kind', 'concall') == 'concall'), None)
        if cc:
            rec['concall'] = cc
        write(out, rel, rec)
        cats = {}
        for x in ann:
            cats[x['cat']] = cats.get(x['cat'], 0) + 1
        index[sym] = {'n': len(rec['docs']), 'ann': len(ann), 'concall': bool(rec.get('concall')), 'texts': [t.get('kind', 'concall') for t in rec['texts']], 'latest': ann[0]['date'] if ann else None, 'at': ISO_NOW}
        done += 1
    old = (read(out, 'docs/nse/index.json') or {}).get('symbols') or {}
    old.update(index)
    write(out, 'docs/nse/index.json', {'symbols': old})
    return {'companies': done, 'covered': len(old)}


# ─────────────────────────────── NSE option chains ───────────────────────────────
def _oc_rows(rows: list, chain: list, expiry: Optional[str] = None):
    for r in rows:
        for side in ('CE', 'PE'):
            o = r.get(side)
            if not o:
                continue
            iv = o.get('impliedVolatility')
            chain.append({'type': 'call' if side == 'CE' else 'put', 'strike': o.get('strikePrice') or r.get('strikePrice'),
                          'expiry': expiry or pdate(o.get('expiryDate') or r.get('expiryDate') or r.get('expiryDates')),
                          'last': o.get('lastPrice'), 'bid': o.get('bidprice') or o.get('buyPrice1'), 'ask': o.get('askPrice') or o.get('sellPrice1'),
                          'iv': (iv / 100) if iv else None, 'oi': o.get('openInterest'), 'oiChg': o.get('changeinOpenInterest'), 'volume': o.get('totalTradedVolume')})


def nse_options(h: Http, out: str, symbols=('NIFTY', 'BANKNIFTY', 'FINNIFTY', 'MIDCPNIFTY'), expiries: int = 4) -> dict:
    """NSE option chains. NSE retired option-chain-indices (404) in favour of option-chain-v3, which answers one
    expiry at a time: the expiry list comes from option-chain-contract-info."""
    ok = 0
    for sym in symbols:
        chain, und, asof, exps = [], None, None, []
        try:
            exps = (h.nse(f'option-chain-contract-info?symbol={sym}') or {}).get('expiryDates') or []
        except Exception:
            exps = []
        for e in exps[:expiries]:
            try:
                j = h.nse(f'option-chain-v3?type=Indices&symbol={sym}&expiry={quote(e)}')
            except Exception:
                continue
            rec = (j or {}).get('records') or {}
            und = und or rec.get('underlyingValue'); asof = asof or rec.get('timestamp')
            _oc_rows(rec.get('data') or ((j or {}).get('filtered') or {}).get('data') or [], chain, pdate(e))
        if not chain:                       # older endpoint, in case NSE brings it back
            try:
                j = h.nse(f'option-chain-indices?symbol={sym}'); rec = (j or {}).get('records') or {}
                und = rec.get('underlyingValue'); asof = rec.get('timestamp'); _oc_rows(rec.get('data') or [], chain)
            except Exception:
                pass
        if not chain:
            continue
        write(out, f'options/nse/{sym}.json', {'symbol': sym, 'underlying': und, 'asOf': asof, 'expiries': sorted({c['expiry'] for c in chain if c['expiry']}),
                                               'allExpiries': [pdate(x) for x in exps], 'chain': chain})
        ok += 1
    if not ok:
        raise RuntimeError('NSE option chains unavailable')
    return {'chains': ok}


# ─────────────────────────────── Insider radar (v5.7) ───────────────────────────────
def num(x):
    try:
        return float(str(x).replace(',', '').strip())
    except Exception:
        return None


def dmy(d: dt.datetime) -> str:
    return d.strftime('%d-%m-%Y')


RAW = {}   # last raw answer per source, written to debug/ when parsing finds nothing (to adapt to format changes)


def _sample(x, n=3):
    if isinstance(x, list):
        return [_sample(v, n) for v in x[:n]]
    if isinstance(x, dict):
        return {k: _sample(v, n) for k, v in list(x.items())[:60]}
    return x if not isinstance(x, str) else x[:300]


def nse_insider(h: Http, days: int = 30) -> list:
    j = None
    for path in (f'corporates-pit?index=equities&from_date={dmy(NOW - dt.timedelta(days=days))}&to_date={dmy(NOW)}',
                 f'corporates-pit?index=equities&from_date={dmy(NOW - dt.timedelta(days=7))}&to_date={dmy(NOW)}', 'corporates-pit?index=equities'):
        try:
            j = h.nse(path)
        except Exception as e:
            RAW['pit_err_' + path[-30:]] = str(e)[:300]; continue
        RAW['pit'] = _sample(j)
        if arr(j):
            break
    out = []
    for o in arr(j):
        sym = pick(o, r'^symbol$')
        typ = pick(o, r'tdpTransactionType|transactionType|acqMode') or ''
        if not sym or not typ:
            continue
        qty = num(pick(o, r'^secAcq$|securitiesAcquired|noOfSec'))
        val = num(pick(o, r'^secVal$|securitiesValue|value'))
        out.append({'sym': sym, 'name': pick(o, r'^company$|companyName'), 'person': pick(o, r'acqName|personName|^name$'),
                    'category': pick(o, r'personCategory|category'), 'type': str(typ).strip(), 'qty': qty, 'value': val,
                    'price': round(val / qty, 4) if val and qty else None, 'mode': pick(o, r'acqMode'),
                    'date': pdate(pick(o, r'acqfromDt|acqFromDate|intimDt|^date$'))})
    if not out:
        raise RuntimeError('NSE returned no insider trades')
    return out


def nse_deals(h: Http) -> dict:
    j = h.nse('snapshot-capital-market-largedeal')
    def rows(key):
        res = []
        for o in (j or {}).get(key) or []:
            sym = pick(o, r'^symbol$')
            if not sym:
                continue
            res.append({'sym': sym, 'name': pick(o, r'^name$|companyName'), 'client': pick(o, r'clientName|client'),
                        'side': 'Buy' if re.match(r'b', str(pick(o, r'buySell|buy_sell|side') or ''), re.I) else 'Sell',
                        'qty': num(pick(o, r'^qty$|quantity')), 'price': num(pick(o, r'watp|price|tradePrice')), 'date': pdate(pick(o, r'^date$|tradeDate'))})
        return res
    bulk, block = rows('BULK_DEALS_DATA'), rows('BLOCK_DEALS_DATA')
    if not bulk and not block:
        raise RuntimeError('NSE returned no bulk or block deals')
    return {'bulk': bulk, 'block': block}


def _nkey(n: str) -> str:
    return re.sub(r'\b(limited|ltd|the|and|&)\b|[^a-z0-9]', '', str(n).lower())


def nse_pledge(h: Http, prev: Optional[dict], names: Optional[dict] = None) -> list:
    j = None
    for path in ('corporate-pledgedata?index=equities', f'corporate-pledgedata?index=equities&from_date={dmy(NOW - dt.timedelta(days=90))}&to_date={dmy(NOW)}'):
        try:
            j = h.nse(path)
        except Exception as e:
            RAW['pledge_err'] = str(e)[:300]; continue
        RAW['pledge'] = _sample(j)
        if arr(j):
            break
    old = {r.get('sym'): r for r in (prev or {}).get('rows') or []}
    out = []
    for o in arr(j):
        sym = pick(o, r'^symbol$')
        if not sym and names:
            sym = names.get(_nkey(pick(o, r'comName|companyName|^name$') or ''))
        pct = num(pick(o, r'^percSharesPledged$|per.*pledg|pledg.*per|pledgedPercent'))
        if not sym or pct is None:
            continue
        o2 = old.get(sym) or {}
        date = pdate(pick(o, r'broadcastDt|disclosureDate|^date$|asOnDate'))
        prev_pct = o2.get('pledgedPct') if o2.get('date') != date else o2.get('prevPledgedPct')
        out.append({'sym': sym, 'name': pick(o, r'comName|companyName|^name$'), 'promoterPct': num(pick(o, r'^percPromoterHolding$|per.*promoter.*hold')),
                    'pledgedPct': pct, 'prevPledgedPct': prev_pct, 'date': date})
    if not out:
        raise RuntimeError('NSE returned no pledge data')
    return out


def _xml_text(node, path: str):
    el = node.find(path)
    return el.text.strip() if el is not None and el.text else None


def form4_parse(xml: str) -> list:
    """SEC Form 4 XML → open-market purchases (P) and sales (S)."""
    import xml.etree.ElementTree as ET
    root = ET.fromstring(re.sub(r'\sxmlns="[^"]+"', '', xml, count=1))
    sym = (_xml_text(root, 'issuer/issuerTradingSymbol') or '').upper()
    name = _xml_text(root, 'issuer/issuerName')
    owner = _xml_text(root, 'reportingOwner/reportingOwnerId/rptOwnerName')
    rel = root.find('reportingOwner/reportingOwnerRelationship')
    roles = []
    if rel is not None:
        if (_xml_text(rel, 'isDirector') or '').lower() in ('1', 'true'): roles.append('Director')
        if (_xml_text(rel, 'isOfficer') or '').lower() in ('1', 'true'): roles.append(_xml_text(rel, 'officerTitle') or 'Officer')
        if (_xml_text(rel, 'isTenPercentOwner') or '').lower() in ('1', 'true'): roles.append('10% owner')
    out = []
    for t in root.findall('nonDerivativeTable/nonDerivativeTransaction'):
        code = _xml_text(t, 'transactionCoding/transactionCode')
        if code not in ('P', 'S'):
            continue
        qty = num(_xml_text(t, 'transactionAmounts/transactionShares/value'))
        px = num(_xml_text(t, 'transactionAmounts/transactionPricePerShare/value'))
        out.append({'sym': sym, 'name': name, 'person': owner, 'title': ', '.join(roles) or 'Insider', 'type': 'Buy' if code == 'P' else 'Sell',
                    'qty': qty, 'price': px, 'value': round(qty * px, 2) if qty and px else None, 'date': pdate(_xml_text(t, 'transactionDate/value'))})
    return out


def sec_form4(h: Http, limit: int = 150) -> list:
    contact = sec_contact()
    hdr = {'User-Agent': f'Quantis Terminal {contact}'}
    links, accs = [], set()
    for start in (0, 100, 200):
        feed = h.get(f'https://www.sec.gov/cgi-bin/browse-edgar?action=getcurrent&type=4&company=&dateb=&owner=include&start={start}&count=100&output=atom', headers=hdr, as_='text')
        for m in re.finditer(r'<link[^>]+href="(https://www\.sec\.gov/Archives/edgar/data/(\d+)/(\d{18})/[^"]+-index\.htm)"', feed):
            # each filing appears twice in the feed (reporting person and issuer): keep one per accession number
            if m.group(3) not in accs:
                accs.add(m.group(3)); links.append((m.group(2), m.group(3), m.group(1)))
        if len(links) >= limit or h.fake:
            break
    out = []
    for cik, acc, _ in links[:limit]:
        try:
            idx = h.get(f'https://www.sec.gov/Archives/edgar/data/{cik}/{acc}/index.json', headers=hdr)
            files = [i.get('name', '') for i in (idx.get('directory') or {}).get('item') or []]
            xmlf = next((f for f in files if f.lower().endswith('.xml') and not f.lower().startswith('xsl')), None)
            if not xmlf:
                continue
            out.extend(form4_parse(h.get(f'https://www.sec.gov/Archives/edgar/data/{cik}/{acc}/{xmlf}', headers=hdr, as_='text')))
        except Exception:
            continue
        if not h.fake:
            time.sleep(0.15)   # SEC fair-access: well under 10 requests a second
    seen, uniq = set(), []
    for t in out:
        k = (t['sym'], t['person'], t['date'], t['qty'], t['type'])
        if k not in seen:
            seen.add(k); uniq.append(t)
    if not uniq and links:
        raise RuntimeError('no Form 4 purchases or sales parsed')
    return uniq


# ─────────────────────────────── Corporate actions (v5.7) ───────────────────────────────
def nse_corp(h: Http, days: int = 120) -> dict:
    a = h.nse(f'corporates-corporateActions?index=equities&from_date={dmy(NOW - dt.timedelta(days=400))}&to_date={dmy(NOW + dt.timedelta(days=days))}')
    actions = [{'sym': pick(o, r'^symbol$'), 'name': pick(o, r'^comp$|company'), 'purpose': pick(o, r'^subject$|purpose'),
                'exDate': pdate(pick(o, r'exDate|ex_date')), 'recDate': pdate(pick(o, r'recDate|record'))} for o in arr(a)]
    actions = [x for x in actions if x['sym'] and x['purpose']]
    meetings = []
    try:
        b = h.nse(f'corporate-board-meetings?index=equities&from_date={dmy(NOW - dt.timedelta(days=30))}&to_date={dmy(NOW + dt.timedelta(days=60))}')
        meetings = [{'sym': pick(o, r'bm_symbol|^symbol$'), 'name': pick(o, r'sm_name|company'), 'purpose': pick(o, r'bm_purpose|purpose'),
                     'date': pdate(pick(o, r'bm_date|meetingDate|^date$'))} for o in arr(b)]
        meetings = [x for x in meetings if x['sym'] and x['date']]
    except Exception:
        pass
    if not actions and not meetings:
        raise RuntimeError('NSE returned no corporate actions')
    return {'actions': actions, 'meetings': meetings}


def us_corp(h: Http, back: int = 7, ahead: int = 35) -> dict:
    """US dividends (ex-dates from a week ago to five weeks ahead) and stock splits, from Nasdaq's public calendars."""
    hdr = {'Accept': 'application/json, text/plain, */*', 'Origin': 'https://www.nasdaq.com', 'Referer': 'https://www.nasdaq.com/'}
    divs, errs = [], 0
    for i in range(-back, ahead + 1):
        d = (NOW + dt.timedelta(days=i))
        if d.weekday() >= 5:
            continue
        try:
            j = h.get('https://api.nasdaq.com/api/calendar/dividends?date=' + d.strftime('%Y-%m-%d'), headers=hdr, tries=2, timeout=20)
            rows = (((j or {}).get('data') or {}).get('calendar') or {}).get('rows') or []
            for o in rows:
                if not o.get('symbol'):
                    continue
                divs.append({'sym': o.get('symbol'), 'name': o.get('companyName'), 'exDate': pdate(o.get('dividend_Ex_Date')) or d.strftime('%Y-%m-%d'),
                             'payDate': pdate(o.get('payment_Date')), 'recDate': pdate(o.get('record_Date')), 'amount': num(o.get('dividend_Rate')),
                             'annual': num(o.get('indicated_Annual_Dividend')), 'announced': pdate(o.get('announcement_Date'))})
            time.sleep(0.25)
        except Exception as e:
            errs += 1
            if errs > 6 and not divs:
                raise RuntimeError('Nasdaq dividend calendar unavailable: ' + str(e)[:120])
    splits = []
    try:
        j = h.get('https://api.nasdaq.com/api/calendar/splits', headers=hdr, tries=2, timeout=20)
        rows = ((j or {}).get('data') or {}).get('rows') or []
        for o in rows:
            if o.get('symbol'):
                splits.append({'sym': o.get('symbol'), 'name': o.get('name'), 'ratio': o.get('ratio'), 'exDate': pdate(o.get('executionDate')),
                               'payDate': pdate(o.get('payableDate')), 'announced': pdate(o.get('announcedDate'))})
    except Exception as e:
        print(f'[corp_us] splits: {e}', file=sys.stderr)
    if not divs and not splits:
        raise RuntimeError('Nasdaq returned no corporate actions')
    divs.sort(key=lambda x: x['exDate'] or '')
    return {'dividends': divs, 'splits': splits, 'source': 'Nasdaq'}


def ymd8(v) -> Optional[str]:
    """'20231025' → '2023-10-25'"""
    m = re.match(r'^(\d{4})(\d{2})(\d{2})$', str(v or '').strip())
    return f'{m.group(1)}-{m.group(2)}-{m.group(3)}' if m else None


def bse_corp(h: Http, days: int = 120) -> dict:
    """BSE corporate actions and results calendar — the second source when NSE refuses the request."""
    f, t = (NOW - dt.timedelta(days=400)).strftime('%Y%m%d'), (NOW + dt.timedelta(days=days)).strftime('%Y%m%d')
    a = h.bse('DefaultData/w', {'Fdate': f, 'TDate': t, 'ddlcategorys': 'E', 'ddlindustrys': '', 'segment': '0', 'strSearch': 'D', 'Purposecode': '', 'scripcode': ''})
    actions = [{'sym': pick(o, r'^short_name$'), 'name': pick(o, r'long_name'), 'purpose': pick(o, r'^Purpose$'),
                'exDate': ymd8(pick(o, r'^exdate$')) or pdate(pick(o, r'^Ex_date$')),
                'recDate': pdate(pick(o, r'^RD_Date$')), 'bseCode': pick(o, r'scrip_code')} for o in arr(a)]
    actions = [x for x in actions if x['sym'] and x['purpose']]
    meetings = []
    try:
        b = h.bse('Corpforthresults/w', {'fromdate': NOW.strftime('%Y%m%d'), 'todate': (NOW + dt.timedelta(days=60)).strftime('%Y%m%d'), 'scripcode': ''})
        meetings = [{'sym': pick(o, r'^short_name$'), 'name': pick(o, r'Long_Name'), 'purpose': 'Financial Results', 'date': pdate(pick(o, r'meeting_date'))} for o in arr(b)]
        meetings = [x for x in meetings if x['sym'] and x['date']]
    except Exception:
        pass
    if not actions and not meetings:
        raise RuntimeError('BSE returned no corporate actions')
    return {'actions': actions, 'meetings': meetings, 'source': 'BSE'}


# Sector / country history for the Sector time machine. Names match js/features/v57-insights.js QXSECT.SETS.
SECTOR_SETS = {
    'india': {'IT': '^CNXIT', 'Banks': '^NSEBANK', 'Pharma': '^CNXPHARMA', 'Auto': '^CNXAUTO', 'FMCG': '^CNXFMCG', 'Metal': '^CNXMETAL',
              'Realty': '^CNXREALTY', 'Energy': '^CNXENERGY', 'PSU banks': '^CNXPSUBANK', 'Media': '^CNXMEDIA',
              'Financial services': 'NIFTY_FIN_SERVICE.NS', 'Infrastructure': '^CNXINFRA'},
    'us': {'Technology': 'XLK', 'Financials': 'XLF', 'Energy': 'XLE', 'Health care': 'XLV', 'Industrials': 'XLI', 'Consumer discretionary': 'XLY',
           'Consumer staples': 'XLP', 'Utilities': 'XLU', 'Materials': 'XLB', 'Real estate': 'XLRE', 'Communication': 'XLC'},
    'world': {'United States': 'SPY', 'India': 'INDA', 'Japan': 'EWJ', 'Germany': 'EWG', 'United Kingdom': 'EWU', 'China': 'FXI', 'Brazil': 'EWZ',
              'South Korea': 'EWY', 'Taiwan': 'EWT', 'Australia': 'EWA', 'Canada': 'EWC', 'France': 'EWQ', 'Switzerland': 'EWL', 'Hong Kong': 'EWH',
              'Singapore': 'EWS', 'Mexico': 'EWW'},
}


def yahoo_monthly(h: Http, sym: str) -> dict:
    """Yahoo Finance chart API, monthly adjusted closes since 2006 → {'YYYY-MM': close}"""
    last = None
    for host in ('query1', 'query2'):
        try:
            j = h.get(f'https://{host}.finance.yahoo.com/v8/finance/chart/{quote(sym, safe="")}?range=max&interval=1mo&events=div%2Csplit',
                      headers={'Accept': 'application/json'}, tries=2)
            r = ((j or {}).get('chart') or {}).get('result') or []
            if not r:
                raise RuntimeError('no chart data')
            r = r[0]; ts = r.get('timestamp') or []
            ind = r.get('indicators') or {}
            adj = ((ind.get('adjclose') or [{}])[0] or {}).get('adjclose') or ((ind.get('quote') or [{}])[0] or {}).get('close') or []
            out = {}
            for t, c in zip(ts, adj):
                k = dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime('%Y-%m')
                if c is not None and c > 0 and k >= '2006-01':
                    out[k] = round(float(c), 4)
            if len(out) < 12:
                raise RuntimeError('too little history')
            return out
        except Exception as e:
            last = e
    raise RuntimeError(f'{sym}: {last}')


def sectors(h: Http) -> dict:
    sets, miss = {}, []
    for k, m in SECTOR_SETS.items():
        sets[k] = {}
        for name, sym in m.items():
            try:
                sets[k][name] = yahoo_monthly(h, sym)
            except Exception as e:
                miss.append(f'{k}/{name}: {e}')
    if not any(sets.values()):
        raise RuntimeError('no sector history: ' + '; '.join(miss[:3]))
    return {'sets': sets, 'missing': miss, 'source': 'Yahoo Finance (monthly adjusted close)'}


# ─────────────────────────────── main ───────────────────────────────
# ---------------------------------------------------------------- v5.8: money flows, shareholding, economic calendar
def fno_oi(h: Http, out: str) -> dict:
    """F&O open-interest analytics from NSE's daily derivatives bhavcopy (UDiFF, a static archive file — no API session):
    for every F&O underlying: futures price and OI change → long build-up / short build-up / short covering / long unwinding,
    put-call ratio by open interest and max pain for the nearest option expiry."""
    import csv, io, zipfile
    raw, day = None, None
    for back in range(0, 8):
        d = (NOW - dt.timedelta(days=back)).date()
        if d.weekday() >= 5:
            continue
        try:
            raw = h.get(f'https://nsearchives.nseindia.com/content/fo/BhavCopy_NSE_FO_0_0_0_{d.strftime("%Y%m%d")}_F_0000.csv.zip', as_='bytes', tries=2)
            if raw and raw[:2] == b'PK':
                day = d; break
        except Exception:
            raw = None
    if not day:
        raise RuntimeError('NSE derivatives bhavcopy not available for the last week')
    prev = read(out, 'fno/oi.json') or {}
    if prev.get('date') == day.isoformat() and prev.get('v') == 2 and '--force' not in sys.argv:
        return {'skipped': 'already have ' + day.isoformat(), 'rows': len(prev.get('rows', []))}
    z = zipfile.ZipFile(io.BytesIO(raw)); name = [n for n in z.namelist() if n.lower().endswith('.csv')][0]
    rd = csv.DictReader(io.StringIO(z.read(name).decode('utf8', 'ignore')))
    fut, opt = {}, {}
    f = lambda r, k: num(r.get(k))
    for r in rd:
        t = (r.get('FinInstrmTp') or '').strip(); sym = (r.get('TckrSymb') or '').strip()
        if not sym:
            continue
        exp = (r.get('XpryDt') or '').strip()
        if t in ('STF', 'IDF'):
            o = fut.setdefault(sym, {'kind': 'index' if t == 'IDF' else 'stock', 'oi': 0, 'doi': 0, 'vol': 0, 'near': None})
            o['oi'] += f(r, 'OpnIntrst') or 0; o['doi'] += f(r, 'ChngInOpnIntrst') or 0; o['vol'] += f(r, 'TtlTradgVol') or 0
            if o['near'] is None or exp < o['near'][0]:
                o['near'] = (exp, f(r, 'ClsPric') or f(r, 'SttlmPric'), f(r, 'PrvsClsgPric'), f(r, 'UndrlygPric'))
        elif t in ('STO', 'IDO'):
            o = opt.setdefault(sym, {})
            k = f(r, 'StrkPric'); side = (r.get('OptnTp') or '').strip().upper(); oi = f(r, 'OpnIntrst') or 0
            if k is None or side not in ('CE', 'PE'):
                continue
            e = o.setdefault(exp, {'CE': {}, 'PE': {}, 'ce': 0, 'pe': 0})
            e[side][k] = e[side].get(k, 0) + oi; e[side.lower()] += oi
    rows = []
    for sym, o in fut.items():
        exp, cl, pc, und = o['near']
        pchg = (cl / pc - 1) * 100 if cl and pc else None
        oi0 = o['oi'] - o['doi']; oichg = o['doi'] / oi0 * 100 if oi0 > 0 else None
        if pchg is None or oichg is None:
            sig = None
        elif abs(pchg) >= 20 and o['kind'] == 'stock':
            sig = 'Adjusted'   # a one-day move this large in a stock future is a bonus / split adjustment, not a trade signal
        elif oichg >= 0:
            sig = 'Long build-up' if pchg >= 0 else 'Short build-up'
        else:
            sig = 'Short covering' if pchg >= 0 else 'Long unwinding'
        row = {'sym': sym, 'kind': o['kind'], 'expiry': exp, 'fut': cl, 'spot': und, 'chg': round(pchg, 2) if pchg is not None else None,
               'oi': int(o['oi']), 'oiChg': int(o['doi']), 'oiChgPct': round(oichg, 2) if oichg is not None else None, 'vol': int(o['vol']), 'signal': sig}
        ex = opt.get(sym)
        if ex:
            ce = sum(e['ce'] for e in ex.values()); pe = sum(e['pe'] for e in ex.values())
            row['pcr'] = round(pe / ce, 2) if ce else None
            near = ex[sorted(ex)[0]]; ks = sorted(set(near['CE']) | set(near['PE']))
            if ks:
                pain = lambda K: sum(oi * max(0, K - k) for k, oi in near['CE'].items()) + sum(oi * max(0, k - K) for k, oi in near['PE'].items())
                row['maxPain'] = min(ks, key=pain); row['optExpiry'] = sorted(ex)[0]
                row['topCallOI'] = max(near['CE'].items(), key=lambda x: x[1])[0] if near['CE'] else None
                row['topPutOI'] = max(near['PE'].items(), key=lambda x: x[1])[0] if near['PE'] else None
        rows.append(row)
    if not rows:
        raise RuntimeError('derivatives bhavcopy had no futures rows')
    rows.sort(key=lambda r: -(r['oi'] or 0))
    write(out, 'fno/oi.json', {'v': 2, 'date': day.isoformat(), 'source': 'NSE derivatives bhavcopy (UDiFF)', 'rows': rows})
    cnt = {}
    for r in rows:
        cnt[r['signal']] = cnt.get(r['signal'], 0) + 1
    return {'date': day.isoformat(), 'rows': len(rows), 'signals': cnt}


def fii_dii(h: Http, out: str) -> dict:
    """NSE's daily FII/FPI and DII cash-market activity, accumulated into a history (NSE shows one day at a time)."""
    rows = h.nse('fiidiiTradeReact')
    prev = read(out, 'flows/fii_dii.json') or {}
    hist = {d['date']: d for d in prev.get('days', [])}
    for r in (rows if isinstance(rows, list) else []):
        cat = str(r.get('category', '')).upper(); d = pdate(r.get('date'))
        if not d:
            continue
        who = 'fii' if 'FII' in cat or 'FPI' in cat else 'dii' if 'DII' in cat else None
        if not who:
            continue
        e = hist.setdefault(d, {'date': d})
        e[who] = {'buy': num(r.get('buyValue')), 'sell': num(r.get('sellValue')), 'net': num(r.get('netValue'))}
    days = sorted(hist.values(), key=lambda x: x['date'])[-1500:]
    write(out, 'flows/fii_dii.json', {'days': days, 'unit': 'INR crore', 'source': 'NSE (fiidiiTradeReact)'})
    return {'days': len(days), 'latest': days[-1]['date'] if days else None}


def shareholding(h: Http, out: str, budget_s: int = 240, per_run: int = 120) -> dict:
    """Promoter / public shareholding by quarter for the largest Indian companies (NSE shareholding master)."""
    t0 = time.time()
    prev = read(out, 'holdings/index.json') or {}
    seen = prev.get('symbols', {})
    uni = []
    try:
        uni = [s.split(':')[-1] for s in tv_top_india(h, 500)]
    except Exception as e:
        print(f'[holdings] universe failed: {e}', file=sys.stderr)
    if not uni:
        uni = list(seen.keys())
    order = sorted(uni, key=lambda s: seen.get(s, ''))   # oldest first
    done = 0; failed = 0
    for sym in order[:per_run]:
        if time.time() - t0 > budget_s:
            break
        try:
            j = h.nse('corporate-share-holdings-master?index=equities&symbol=' + quote(sym))
            rows = []
            for r in (j if isinstance(j, list) else []):
                d = pdate(r.get('date'))
                if not d:
                    continue
                rows.append({'date': d, 'promoter': num(r.get('pr_and_prgrp')), 'public': num(r.get('public_val')), 'employeeTrusts': num(r.get('employeeTrusts')),
                             'xbrl': r.get('xbrl') or None, 'submitted': r.get('submissionDate') or r.get('broadcastDate')})
            rows.sort(key=lambda x: x['date'])
            if rows:
                write(out, f'holdings/{sym}.json', {'symbol': sym, 'quarters': rows[-24:], 'source': 'NSE shareholding pattern'})
                seen[sym] = ISO_NOW; done += 1
            time.sleep(0.4)
        except Exception as e:
            failed += 1; print(f'[holdings] {sym}: {e}', file=sys.stderr)
            if failed > 8 and not done:
                raise RuntimeError('NSE refused the shareholding requests: ' + str(e)[:120])
    write(out, 'holdings/index.json', {'symbols': seen})
    return {'updated': done, 'failed': failed, 'covered': len(seen)}


# ---------------- financial results from exchange XBRL (Screener-grade history) ----------------
RES_ITEMS = [   # (key, regexes on the XBRL element's local name, first match wins)
    ('revenue', [r'^RevenueFromOperations$', r'^RevenueFromOperationsNet$', r'^TotalRevenueFromOperations$', r'^InterestEarned$']),
    ('otherIncome', [r'^OtherIncome$']),
    ('totalIncome', [r'^Income$', r'^TotalIncome$']),
    ('expenses', [r'^Expenses$', r'^TotalExpenses$']),
    ('materials', [r'^CostOfMaterialsConsumed$']),
    ('employee', [r'^EmployeeBenefitExpense$']),
    ('finance', [r'^FinanceCosts$', r'^InterestExpended$']),
    ('depreciation', [r'^DepreciationDepletionAndAmortisationExpense$', r'^DepreciationAndAmortisationExpense$']),
    ('pbt', [r'^ProfitBeforeTax$', r'^ProfitLossBeforeTax$']),
    ('tax', [r'^TaxExpense$', r'^TotalTaxExpense$']),
    ('netProfit', [r'^ProfitLossForPeriod$', r'^ProfitLossForThePeriod$', r'^ProfitLossForPeriodFromContinuingOperations$']),
    ('netProfitOwners', [r'^ProfitOrLossAttributableToOwnersOfParent$', r'^ProfitLossAttributableToOwnersOfParent$']),
    ('eps', [r'^BasicEarningsLossPerShareFromContinuingOperations$', r'^BasicEarningsLossPerShareFromContinuingAndDiscontinuedOperations$', r'^BasicEarningsPerShare$']),
    ('epsDiluted', [r'^DilutedEarningsLossPerShareFromContinuingOperations$', r'^DilutedEarningsLossPerShareFromContinuingAndDiscontinuedOperations$']),
    ('equity', [r'^PaidUpValueOfEquityShareCapital$']),
]

def results_xbrl(xml: str) -> dict:
    """Headline P&L of one results filing. Picks the plain (no dimension) duration context that ends last and is
    shortest — the reporting quarter (or year for annual filings) — whatever the context ids are called."""
    ctx = {}
    for m in re.finditer(r'<(?:xbrli:)?context[^>]*\bid="([^"]+)"[^>]*>(.*?)</(?:xbrli:)?context>', xml, re.S):
        body = m.group(2)
        if re.search(r'Member|typedMember|explicitMember', body):
            continue
        a = re.search(r'startDate>([0-9-]{10})<', body); b = re.search(r'endDate>([0-9-]{10})<', body)
        if a and b:
            ctx[m.group(1)] = (a.group(1), b.group(1))
    if not ctx:
        return {}
    end = max(v[1] for v in ctx.values())
    cands = [(k, v) for k, v in ctx.items() if v[1] == end]
    cid, (start, _) = max(cands, key=lambda kv: kv[1][0])            # latest start = shortest period ending on `end`
    vals = {}
    for m in re.finditer(r'<([A-Za-z0-9_-]+):([A-Za-z0-9_]+)\b[^>]*contextRef="' + re.escape(cid) + r'"[^>]*>([^<]*)<', xml):
        local, v = m.group(2), m.group(3).strip()
        try:
            vals.setdefault(local, float(v))
        except ValueError:
            vals.setdefault(local, v)
    out = {'start': start, 'end': end}
    for key, pats in RES_ITEMS:
        for pat in pats:
            hit = next((vals[k] for k in vals if re.match(pat, k) and isinstance(vals[k], float)), None)
            if hit is not None:
                out[key] = hit; break
    for k in vals:
        if re.search(r'NatureOfReport|ConsolidatedOrStandalone|WhetherResultsAreAuditedOrUnaudited', k) and isinstance(vals[k], str):
            out[re.sub(r'^Whether', '', k)[:40]] = vals[k][:30]
    days = (dt.date.fromisoformat(end) - dt.date.fromisoformat(start)).days
    out['months'] = round(days / 30.4)
    return out


def results_job(h: Http, out: str, budget_s: int = 240, per_run: int = 60, per_company: int = 6) -> dict:
    """Quarterly results line items from the XBRL filed with NSE (consolidated preferred), building a long history:
    each run adds the newest filings and walks further back for the largest companies."""
    t0 = time.time()
    idx = read(out, 'results/index.json') or {}
    seen = idx.get('symbols', {})
    try:
        uni = [s.split(':')[-1] for s in tv_top_india(h, 500)]
    except Exception as e:
        print(f'[results] universe failed: {e}', file=sys.stderr); uni = list(seen.keys())
    def latest(sym):
        q = (read(out, f'results/{sym}.json') or {}).get('quarters') or {}
        return max((v.get('end') or '' for v in q.values()), default='')
    cutoff = (NOW - dt.timedelta(days=200)).date().isoformat()
    order = sorted(uni, key=lambda s: (latest(s) >= cutoff, seen.get(s, '')))   # companies missing recent quarters first
    done = failed = files = 0; sample = None
    for sym in order[:per_run]:
        if time.time() - t0 > budget_s:
            break
        try:
            lst = h.nse('corporates-financial-results?index=equities&symbol=' + quote(sym) + '&period=Quarterly')
            lst = lst if isinstance(lst, list) else (lst or {}).get('data', []) if isinstance(lst, dict) else []
            # filings since Feb 2025 sit under NSE's "integrated filing (financials)"
            try:
                ig = h.nse('integrated-filing-results?index=equities&symbol=' + quote(sym) + '&period_ended=all&type=Integrated%20Filing-%20Financials')
                ig = ig if isinstance(ig, list) else (ig or {}).get('data', []) if isinstance(ig, dict) else []
                lst = [{'xbrl': r.get('xbrl'), 'consolidated': r.get('consolidated'), 'toDate': r.get('qe_Date'), 'filingDate': r.get('broadcast_Date')}
                       for r in ig if isinstance(r, dict)] + list(lst)
            except Exception as e:
                print(f'[results] {sym} integrated: {e}', file=sys.stderr)
            if sample is None and lst:
                sample = lst[0]
            cur = read(out, f'results/{sym}.json') or {'symbol': sym, 'quarters': {}}
            have = {q.get('xbrl') for q in cur['quarters'].values()}
            todo = []
            for r in lst:
                x = r.get('xbrl') or ''
                if not x.lower().endswith('.xml') or x in have:
                    continue
                cv = str(r.get('consolidated') or r.get('cons') or r.get('relatingTo') or '').lower()
                cons = 'consol' in cv and 'non' not in cv and 'standalone' not in cv
                todo.append((cons, r))
            todo.sort(key=lambda t: (not t[0], '' if not pdate(t[1].get('toDate')) else ''.join(chr(255 - ord(c)) for c in pdate(t[1].get('toDate')))))   # consolidated first, newest first
            n = 0
            for cons, r in todo:
                if n >= per_company or time.time() - t0 > budget_s:
                    break
                try:
                    q = results_xbrl(h.get(r['xbrl'], as_='text', tries=2, timeout=45)); files += 1; n += 1
                except Exception as e:
                    print(f'[results] {sym} xbrl: {e}', file=sys.stderr); continue
                if not q.get('end'):
                    continue
                nat = next((str(v).lower() for k, v in q.items() if k.startswith('NatureOfReport')), '')
                if nat:
                    cons = 'consol' in nat and 'non' not in nat and 'standalone' not in nat
                q['consolidated'] = cons; q['xbrl'] = r['xbrl']; q['filed'] = r.get('filingDate') or r.get('broadcastDate')
                key = q['end'] + ('C' if cons else 'S')
                cur['quarters'][key] = q
            cur['updated'] = ISO_NOW
            write(out, f'results/{sym}.json', cur)
            seen[sym] = ISO_NOW; done += 1
            time.sleep(0.3)
        except Exception as e:
            failed += 1; print(f'[results] {sym}: {e}', file=sys.stderr)
            if failed > 8 and not done:
                raise RuntimeError('NSE refused the results requests: ' + str(e)[:120])
    write(out, 'results/index.json', {'symbols': seen})
    if sample is not None:
        write(out, 'debug/results_sample.json', {k: (str(v)[:200]) for k, v in sample.items()})
    return {'companies': done, 'files': files, 'failed': failed, 'covered': len(seen)}


SHP_PUBLIC_IND = re.compile(r'NominalShareCapital|InExcessOf|NonResidentIndians', re.I)
def shp_holders(xml: str) -> list:
    """Named shareholders and their % holding from a SEBI shareholding-pattern XBRL file (NSE/BSE taxonomy in-bse-shp).
    Names sit in duration contexts D_<group>_ContextN; their % holding is in the instant context <group>_ContextN."""
    pct = {}
    for m in re.finditer(r'<in-bse-shp:ShareholdingAsAPercentageOfTotalNumberOfShares[^>]*contextRef="([^"]+)"[^>]*>([^<]+)<', xml):
        try:
            pct[m.group(1)] = float(m.group(2))
        except ValueError:
            pass
    cat = {}
    for m in re.finditer(r'<in-bse-shp:(CategoryOf[A-Za-z]*|Category)[^>]*contextRef="([^"]+)"[^>]*>([^<]*)<', xml):
        cat[m.group(2)] = html.unescape(m.group(3)).strip()
    out = []
    for m in re.finditer(r'<in-bse-shp:NameOfTheShareholder[^>]*contextRef="([^"]+)"[^>]*>([^<]+)<', xml):
        c = m.group(1); k = c[2:] if c.startswith('D_') else c
        v = pct.get(k)
        if v is None:
            continue
        group = re.sub(r'_Context\w+$', '', k)
        name = re.sub(r'\s+', ' ', html.unescape(m.group(2))).strip()
        if not name or name.lower() in ('na', 'nil', '-'):
            continue
        out.append({'name': name, 'pct': round(v * 100 if v <= 1 else v, 2), 'group': group, 'category': cat.get(c) or cat.get(k) or ''})
    return out


def shp_summary(xml: str) -> dict:
    """Category totals of a shareholding-pattern XBRL: % of shares, number of shareholders and % pledged / encumbered,
    for every context that is not a single named shareholder (Table I summary and the category sub-totals)."""
    def grab(el_rx):
        res = {}
        for m in re.finditer(r'<in-bse-shp:(' + el_rx + r')[^>]*contextRef="([^"]+)"[^>]*>([^<]+)<', xml):
            ctx = m.group(2)
            if re.search(r'_Context\w*\d+$', ctx) or ctx.startswith('D_'):
                continue
            try:
                v = float(m.group(3))
            except ValueError:
                continue
            res.setdefault(ctx, {})[m.group(1)] = v
        return res
    pct = {k: v.get('ShareholdingAsAPercentageOfTotalNumberOfShares') for k, v in grab(r'ShareholdingAsAPercentageOfTotalNumberOfShares').items()}
    pct = {k: round(v * 100 if v is not None and v <= 1 else v, 2) for k, v in pct.items() if v is not None}
    cnt = {k: next(iter(v.values())) for k, v in grab(r'NumberOfShareholders').items()}
    pl = {}
    for k, v in grab(r'[A-Za-z]*(?:Pledged|Encumbered)[A-Za-z]*').items():
        for el, x in v.items():
            if re.search(r'Percentage|AsAPercentage', el):
                pl[k] = round(x * 100 if x <= 1 else x, 2)
    return {'pct': pct, 'count': cnt, 'pledgePct': pl}


def shp_kind(h: dict) -> str:
    """Investor type from the SEBI shareholding-pattern table the name was filed under."""
    g = h['group']; c = (h.get('category') or '').lower()
    # SEBI Table II (promoter and promoter group): "Indian / Foreign — individuals" and "any other" axes, promoter-linked trusts
    if re.fullmatch(r'OthersIndianShareholders|OtherForeignShareholders', g) or 'promoter' in c or re.search(r'PromoterAndPromoterGroup', g): return 'Promoter group'
    if re.fullmatch(r'IndividualsOrHUF|IndividualsOrHinduUndividedFamily|NonResidentIndividualsOrForeignIndividuals', g): return 'Promoter individual'
    if re.search(r'CentralGovernment|StateGovernment|PresidentOfIndia', g): return 'Government'
    if re.search(r'MutualFund', g): return 'Mutual fund'
    if re.search(r'Insurance', g): return 'Insurance'
    if re.search(r'ProvidentFund|PensionFund', g): return 'Pension fund'
    if re.search(r'ForeignPortfolio|ForeignInstitution|ForeignDirectInvestment|ForeignCompanies|ForeignVentureCapital|SovereignWealth', g): return 'Foreign investor'
    if re.search(r'Bank|FinancialInstitution|NBFC', g): return 'Bank / FI'
    if re.search(r'AlternativeInvestment', g): return 'AIF'
    if re.search(r'Directors|KeyManagerial', g): return 'Director / KMP'
    if SHP_PUBLIC_IND.search(g): return 'Individual investor'
    if re.search(r'BodiesCorporate', g): return 'Corporate'
    return 'Other'



def holders(h: Http, out: str, budget_s: int = 210, per_run: int = 250) -> dict:
    """Major shareholders (1% or more) of the companies covered by the shareholding job, from the latest SHP XBRL,
    plus an investor index (who holds what) for the "Big investors" view."""
    t0 = time.time()
    idx = read(out, 'holders/index.json') or {}
    done_x = idx.get('xbrl', {})
    syms = sorted((read(out, 'holdings/index.json') or {}).get('symbols', {}).keys())
    todo = []
    for sym in syms:
        hj = read(out, f'holdings/{sym}.json') or {}
        q = [r for r in hj.get('quarters', []) if r.get('xbrl')]
        if q and (done_x.get(sym) != q[-1]['xbrl'] or 'summary' not in (read(out, f'holders/{sym}.json') or {})):
            todo.append((sym, q[-1]))
    done = failed = 0
    for sym, q in todo[:per_run]:
        if time.time() - t0 > budget_s:
            break
        try:
            xml = h.get(q['xbrl'], as_='text', tries=2, timeout=60)
            hs = [x for x in shp_holders(xml) if x['pct'] >= 1]
            for x in hs:
                x['kind'] = shp_kind(x)
            hs.sort(key=lambda x: -x['pct'])
            try:
                summ = shp_summary(xml)
            except Exception as e:
                summ = {'error': str(e)[:120]}
            write(out, f'holders/{sym}.json', {'symbol': sym, 'date': q['date'], 'holders': hs[:60], 'summary': summ, 'source': 'SEBI shareholding pattern (XBRL), holders of 1% or more'})
            done_x[sym] = q['xbrl']; done += 1
        except Exception as e:
            failed += 1; print(f'[holders] {sym}: {e}', file=sys.stderr)
            if failed > 8 and not done:
                raise RuntimeError('shareholding XBRL files could not be read: ' + str(e)[:120])
    # investor index: everyone except promoters, across all companies parsed so far
    inv = {}
    for sym in list(done_x.keys()):
        hj = read(out, f'holders/{sym}.json') or {}
        changed = False
        for x in hj.get('holders', []):
            k = shp_kind(x)
            if x.get('kind') != k:
                x['kind'] = k; changed = True
        if changed:
            write(out, f'holders/{sym}.json', hj)
        for x in hj.get('holders', []):
            if x['kind'] in ('Promoter group', 'Promoter individual', 'Government', 'Director / KMP', 'Other'):
                continue
            key = re.sub(r'[^a-z0-9]', '', x['name'].lower())
            e = inv.setdefault(key, {'name': x['name'], 'kind': x.get('kind'), 'holdings': []})
            e['holdings'].append({'sym': sym, 'pct': x['pct'], 'date': hj.get('date')})
    lst = sorted(inv.values(), key=lambda e: -len(e['holdings']))
    for e in lst:
        e['holdings'].sort(key=lambda r: -r['pct'])
    write(out, 'holders/index.json', {'xbrl': done_x, 'investors': lst[:3000], 'companies': len(done_x)})
    return {'parsed': done, 'failed': failed, 'pending': max(0, len(todo) - done), 'companies': len(done_x), 'investors': len(lst)}


ECO_COUNTRIES = 'IN,US,EU,GB,CN,JP,DE,AU,CA'
def eco_calendar(h: Http, out: str) -> dict:
    """Economic calendar (central-bank decisions, inflation, GDP, jobs …) — previous week and the next three."""
    start = (NOW - dt.timedelta(days=7)).strftime('%Y-%m-%dT00:00:00.000Z'); end = (NOW + dt.timedelta(days=21)).strftime('%Y-%m-%dT00:00:00.000Z')
    url = f'https://economic-calendar.tradingview.com/events?from={start}&to={end}&countries={ECO_COUNTRIES}'
    j = h.get(url, headers={'Origin': 'https://in.tradingview.com', 'Referer': 'https://in.tradingview.com/', 'Accept': 'application/json'})
    ev = []
    for e in (j.get('result') if isinstance(j, dict) else []) or []:
        ev.append({'date': e.get('date'), 'country': e.get('country'), 'title': e.get('title'), 'indicator': e.get('indicator'), 'importance': e.get('importance'),
                   'actual': e.get('actual'), 'forecast': e.get('forecast'), 'previous': e.get('previous'), 'unit': e.get('unit') or '', 'scale': e.get('scale') or '', 'period': e.get('period') or '', 'currency': e.get('currency')})
    ev.sort(key=lambda x: x['date'] or '')
    write(out, 'eco/calendar.json', {'events': ev, 'countries': ECO_COUNTRIES, 'source': 'TradingView economic calendar'})
    return {'events': len(ev)}


def run(out: str, jobs: list, h: Http) -> dict:
    os.makedirs(out, exist_ok=True)
    meta = read(out, 'meta.json') or {}
    status = meta.get('jobs', {})

    def step(name, fn):
        t = time.time()
        try:
            info = fn(); status[name] = {'ok': True, 'at': ISO_NOW, 'seconds': round(time.time() - t, 1), **(info or {})}
        except Exception as e:
            prev = status.get(name, {})
            status[name] = {'ok': False, 'at': ISO_NOW, 'error': str(e)[:300], 'lastOk': prev.get('at') if prev.get('ok') else prev.get('lastOk')}
            print(f'[{name}] failed: {e}', file=sys.stderr)

    if 'ipo' in jobs:
        def india():
            prev = read(out, 'ipo/india.json') or {}
            res = {'live': prev.get('live', []), 'past': prev.get('past', []), 'filings': prev.get('filings', [])}; errs = []
            try: res.update(nse_ipos(h))
            except Exception as e: errs.append(str(e))
            try: res['filings'] = sebi_docs(h)
            except Exception as e: errs.append('SEBI: ' + str(e))
            if len(errs) == 2: raise RuntimeError('; '.join(errs))
            write(out, 'ipo/india.json', dict(res, errors=errs))
            try: inter = ipo_intermediaries(h, out, res['live'], res['filings'])
            except Exception as e: inter = {'error': str(e)[:200]}
            return {'live': len(res['live']), 'filings': len(res['filings']), 'intermediaries': inter}
        def us():
            prev = read(out, 'ipo/us.json') or {}
            res = {'live': prev.get('live', []), 'past': prev.get('past', []), 'filings': prev.get('filings', [])}; errs = []
            try:
                rows = nasdaq_ipos(h)
                res['live'] = [r for r in rows if r['status'] != 'Priced' or (r['list'] and r['list'] >= (NOW - dt.timedelta(days=40)).strftime('%Y-%m-%d'))]
                res['past'] = [r for r in rows if r['status'] == 'Priced']
            except Exception as e: errs.append('Nasdaq: ' + str(e))
            try: res['filings'] = edgar_filings(h)
            except Exception as e: errs.append('SEC: ' + str(e))
            if len(errs) == 2: raise RuntimeError('; '.join(errs))
            write(out, 'ipo/us.json', dict(res, errors=errs)); return {'live': len(res['live']), 'filings': len(res['filings'])}
        def world():
            rows = finnhub_ipos(h)
            if rows or not read(out, 'ipo/global.json'): write(out, 'ipo/global.json', {'live': rows, 'past': [], 'filings': []})
            return {'live': len(rows)}
        step('ipo_india', india); step('ipo_us', us); step('ipo_global', world)
    if 'options' in jobs:
        step('options_nse', lambda: nse_options(h, out))
    if 'docs' in jobs:
        step('docs_nse', lambda: nse_docs(h, out))
    if 'radar' in jobs:
        def insider_in():
            rows = nse_insider(h); write(out, 'insider/nse.json', {'trades': rows}); return {'trades': len(rows)}
        def deals_in():
            d = nse_deals(h); write(out, 'deals/nse.json', d); return {'bulk': len(d['bulk']), 'block': len(d['block'])}
        def pledge_in():
            names = {_nkey(r.get('name') or ''): r.get('sym') for r in (read(out, 'listings/nse.json') or {}).get('rows') or [] if r.get('sym')}
            rows = nse_pledge(h, read(out, 'pledge/nse.json'), names); write(out, 'pledge/nse.json', {'rows': rows}); return {'rows': len(rows)}
        def form4():
            rows = sec_form4(h)
            # keep a rolling 45-day history: the SEC feed only shows the latest few hundred filings
            old = (read(out, 'insider/us.json') or {}).get('trades') or []
            cut = (NOW - dt.timedelta(days=45)).date().isoformat(); seen = set(); merged = []
            for t in rows + old:
                k = (t.get('sym'), t.get('person'), t.get('date'), t.get('qty'), t.get('type'))
                if k in seen or (t.get('date') or '9') < cut:
                    continue
                seen.add(k); merged.append(t)
            merged.sort(key=lambda t: t.get('date') or '', reverse=True)
            write(out, 'insider/us.json', {'trades': merged[:1500]}); return {'trades': len(merged), 'new': len(rows)}
        step('insider_nse', insider_in); step('deals_nse', deals_in); step('pledge_nse', pledge_in); step('insider_us', form4)
        if RAW:
            write(out, 'debug/radar_probe.json', RAW)
    if 'corp' in jobs:
        def corp():
            try:
                d = nse_corp(h); d['source'] = 'NSE'
            except Exception as e:
                print(f'[corp] NSE failed ({e}); trying BSE', file=sys.stderr)
                d = bse_corp(h)
            write(out, 'corp/nse.json', d); return {'actions': len(d['actions']), 'meetings': len(d['meetings']), 'source': d['source']}
        step('corp_nse', corp)
        def corp_us():
            d = us_corp(h); write(out, 'corp/us.json', d); return {'dividends': len(d['dividends']), 'splits': len(d['splits'])}
        step('corp_us', corp_us)
    if 'listings' in jobs:
        def lst():
            prev = read(out, 'listings/nse.json') or {}
            at = prev.get('_generated')
            if at and (NOW - dt.datetime.fromisoformat(str(at).replace('Z', '+00:00'))).total_seconds() < 20 * 3600 and '--force' not in sys.argv:
                return {'skipped': 'fresh (refreshed once a day)'}
            return listings_job(h, out)
        step('listings', lst)
    if 'financials' in jobs:
        step('financials', lambda: financials_job(h, out))
    if 'sectors' in jobs:
        def sect():
            prev = read(out, 'sectors/history.json') or {}
            at = prev.get('_generated')
            if at and not prev.get('missing') and (NOW - dt.datetime.fromisoformat(str(at).replace('Z', '+00:00'))).total_seconds() < 20 * 3600 and '--force' not in sys.argv:
                return {'skipped': 'fresh (monthly data, refreshed once a day)'}
            d = sectors(h); write(out, 'sectors/history.json', d); return {k: len(v) for k, v in d['sets'].items()}
        step('sectors', sect)
    if 'flows' in jobs:
        step('fii_dii', lambda: fii_dii(h, out))
    if 'holdings' in jobs:
        step('shareholding', lambda: shareholding(h, out))
        step('holders', lambda: holders(h, out))
    if 'results' in jobs:
        step('results', lambda: results_job(h, out))
    if 'eco' in jobs:
        step('eco_calendar', lambda: eco_calendar(h, out))
    if 'fno' in jobs:
        step('fno_oi', lambda: fno_oi(h, out))
    write(out, 'meta.json', {'jobs': status, 'version': 1})
    return status


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[1])
    ap.add_argument('--out', default='out'); ap.add_argument('--jobs', default='ipo,options,docs,radar,corp,sectors,financials,listings,flows,holdings,eco,fno,results')
    a = ap.parse_args(argv)
    st = run(a.out, [j.strip() for j in a.jobs.split(',') if j.strip()], Http())
    print(json.dumps(st, indent=1))
    return 0   # a failed source never fails the workflow: the previous files stay published


if __name__ == '__main__':
    sys.exit(main())
