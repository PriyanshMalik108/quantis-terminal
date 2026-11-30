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


def _gi_text(pages: list) -> str:
    """the GENERAL INFORMATION chapter (start page + following pages)"""
    start = None
    for k, t in enumerate(pages):
        if re.search(r'^\s*GENERAL\s+INFORMATION\s*$', t or '', re.M) and re.search(r'registrar\s*to\s*the\s*(offer|issue)|book\s*running|lead\s*manager', t or '', re.I):
            start = k; break
    if start is None:
        for k, t in enumerate(pages):
            if re.search(r'registrar\s*to\s*the\s*(offer|issue)', t or '', re.I) and re.search(r'statutory\s*auditor|legal\s*counsel|bankers?\s*to', t or '', re.I):
                start = k; break
    if start is None:
        return ''
    return '\n'.join(pages[start:start + 9])


def parse_intermediaries(text: str) -> dict:
    """role → list of firm names read from the chapter (first firm-like lines after each heading)"""
    lines = [re.sub(r'\s+', ' ', l).strip() for l in (text or '').splitlines()]
    lines = [l for l in lines if l]
    out = {}
    for i, l in enumerate(lines):
        if len(l) > 140:
            continue
        for key, label, rx in IPOI_ROLES:
            m = re.match(r'^(the\s+)?(' + rx + r')\b[\s:*()a-z]*$', l, re.I)
            if not m:
                continue
            names = []
            for nxt in lines[i + 1:i + 14]:
                if any(re.match(r'^(the\s+)?(' + r2 + r')\b[\s:*()a-z]*$', nxt, re.I) for _, _, r2 in IPOI_ROLES):
                    break
                if _STOP.match(nxt) or len(nxt) > 110 or len(nxt) < 4:
                    continue
                if re.match(r'^(chartered accountants?|advocates?( (and|&) solicitors)?|solicitors|statutory auditors?|peer review(ed)? auditors?|legal counsel.*|firm registration.*|icai firm.*)$', nxt, re.I):
                    continue
                if _FIRM.search(nxt) and not re.search(r'\b(road|floor|tower|building|nagar|marg|street|plot|sector|mumbai\s*\d|delhi\s*\d|india\s*\d|maharashtra|karnataka|gujarat)\b', nxt, re.I):
                    nm = re.sub(r'\*+$', '', nxt).strip(' ,;:')
                    if nm not in names:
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


def intermediaries_from_pdf(data: bytes) -> dict:
    from pypdf import PdfReader
    r = PdfReader(io.BytesIO(data)); pages = []
    for k, pg in enumerate(r.pages):
        if k >= 160: break
        try: pages.append(pg.extract_text() or '')
        except Exception: pages.append('')
        if k > 20 and k % 10 == 0 and _gi_text(pages) and len(pages) > 30:   # stop once the chapter is in hand
            g = _gi_text(pages)
            if g.count('\n') > 150: break
    g = _gi_text(pages)
    return {'roles': parse_intermediaries(g), 'pages': len(r.pages), 'found': bool(g), '_text': g}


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
        if o and o.get('found') is not None:
            roles = dict(o.get('docRoles') or {})
        elif t['url'] and time.time() - t0 < budget_s:
            roles = {}
            try:
                b = offer_doc_pdf(h, t['url'])
                if b:
                    r = intermediaries_from_pdf(b); roles = r['roles']; t['found'] = r['found']; t['pages'] = r['pages']
                    if os.environ.get('QX_DEBUG_IPOI') and len([x for x in docs if x.get('_text')]) < 2:
                        t['_text'] = r['_text'][:20000]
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
        t['roles'] = merged
        docs.append(t)
    labels = {k: lbl for k, lbl, _ in IPOI_ROLES}
    count = {}
    for d in docs:
        for k, v in d['roles'].items():
            for n in v:
                key = (k, re.sub(r'\s+', ' ', n).strip())
                count[key] = count.get(key, 0) + 1
    league = sorted([{'role': k, 'name': n, 'issues': c} for (k, n), c in count.items()], key=lambda x: -x['issues'])[:200]
    write(out, 'ipo/intermediaries.json', {'labels': labels, 'docs': [{k: v for k, v in d.items() if k != '_text' or os.environ.get('QX_DEBUG_IPOI')} for d in docs], 'league': league, 'errors': fails[:20]})
    return {'issues': len(docs), 'with_roles': sum(1 for d in docs if d['roles']), 'from_documents': sum(1 for d in docs if d.get('docRoles'))}


def nse_docs(h: Http, out: str, symbols: Optional[list] = None, budget_s: int = 900) -> dict:
    t0 = time.time(); syms = symbols or nifty100(h); index = {}; done = 0
    frm = (NOW - dt.timedelta(days=400)).strftime('%d-%m-%Y'); to = NOW.strftime('%d-%m-%Y')
    for sym in syms:
        if time.time() - t0 > budget_s: break
        try:
            j = h.nse(f'corporate-announcements?index=equities&symbol={quote(sym)}&from_date={frm}&to_date={to}')
        except Exception:
            continue
        docs = []
        for o in arr(j):
            text = f"{o.get('desc', '')} {o.get('attchmntText', '')}"
            kind = next((k for k, rx in DOC_KINDS if re.search(rx, text, re.I)), None)
            url = o.get('attchmntFile')
            if kind and url:
                docs.append({'kind': kind, 'title': (o.get('attchmntText') or o.get('desc') or '').strip()[:240], 'date': pdate(o.get('an_dt') or o.get('sort_date')), 'url': url})
        docs.sort(key=lambda d: d['date'] or '', reverse=True)
        rel = f'docs/nse/{sym}.json'; prev = read(out, rel) or {}
        rec = {'symbol': sym, 'docs': docs[:40]}
        # text of the latest earnings-call transcript and investor presentation, so the app can analyse them
        # without downloading from NSE (NSE's file server does not answer web pages from other sites)
        texts = {t.get('url'): t for t in (prev.get('texts') or []) + ([prev['concall']] if prev.get('concall') else []) if t and t.get('text')}
        rec['texts'] = []
        for kind, cap in (('concall', 200000), ('presentation', 60000)):
            d = next((x for x in docs if x['kind'] == kind and str(x['url']).lower().endswith('.pdf')), None)
            if not d:
                continue
            if d['url'] in texts:
                rec['texts'].append(texts[d['url']]); continue      # unchanged since the last run
            try:
                data = h.get(d['url'], headers={'Referer': 'https://www.nseindia.com/'}, as_='bytes', timeout=60)
                if data[:4] == b'%PDF':
                    rec['texts'].append({'url': d['url'], 'kind': kind, 'title': d['title'], 'date': d['date'], 'text': pdf_text(data)[:cap]})
            except Exception:
                pass
        cc = next((t for t in rec['texts'] if t.get('kind', 'concall') == 'concall'), None)
        if cc:
            rec['concall'] = cc
        write(out, rel, rec); index[sym] = {'n': len(rec['docs']), 'concall': bool(rec.get('concall')), 'latest': docs[0]['date'] if docs else None}
        done += 1
    write(out, 'docs/nse/index.json', {'symbols': index})
    return {'companies': done}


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


def nse_insider(h: Http, days: int = 30) -> list:
    j = h.nse(f'corporates-pit?index=equities&from_date={dmy(NOW - dt.timedelta(days=days))}&to_date={dmy(NOW)}')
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


def nse_pledge(h: Http, prev: Optional[dict]) -> list:
    j = h.nse('corporate-pledgedata?index=equities')
    old = {r.get('sym'): r for r in (prev or {}).get('rows') or []}
    out = []
    for o in arr(j):
        sym = pick(o, r'^symbol$')
        pct = num(pick(o, r'percSharesPledged|per.*pledg|pledg.*per|pledgedPercent'))
        if not sym or pct is None:
            continue
        o2 = old.get(sym) or {}
        date = pdate(pick(o, r'broadcastDt|disclosureDate|^date$|asOnDate'))
        prev_pct = o2.get('pledgedPct') if o2.get('date') != date else o2.get('prevPledgedPct')
        out.append({'sym': sym, 'name': pick(o, r'comName|companyName|^name$'), 'promoterPct': num(pick(o, r'totPromoterHolding|per.*promoter.*hold|promoterHolding|percPromoterHolding')),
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


def sec_form4(h: Http, limit: int = 60) -> list:
    contact = sec_contact()
    hdr = {'User-Agent': f'Quantis Terminal {contact}'}
    feed = h.get('https://www.sec.gov/cgi-bin/browse-edgar?action=getcurrent&type=4&company=&dateb=&owner=include&start=0&count=100&output=atom', headers=hdr, as_='text')
    links = []
    for m in re.finditer(r'<link[^>]+href="(https://www\.sec\.gov/Archives/edgar/data/(\d+)/(\d{18})/[^"]+-index\.htm)"', feed):
        key = (m.group(2), m.group(3))
        if key not in [l[:2] for l in links]:
            links.append((m.group(2), m.group(3), m.group(1)))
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
    a = h.nse(f'corporates-corporateActions?index=equities&from_date={dmy(NOW - dt.timedelta(days=7))}&to_date={dmy(NOW + dt.timedelta(days=days))}')
    actions = [{'sym': pick(o, r'^symbol$'), 'name': pick(o, r'^comp$|company'), 'purpose': pick(o, r'^subject$|purpose'),
                'exDate': pdate(pick(o, r'exDate|ex_date')), 'recDate': pdate(pick(o, r'recDate|record'))} for o in arr(a)]
    actions = [x for x in actions if x['sym'] and x['purpose']]
    meetings = []
    try:
        b = h.nse(f'corporate-board-meetings?index=equities&from_date={dmy(NOW)}&to_date={dmy(NOW + dt.timedelta(days=60))}')
        meetings = [{'sym': pick(o, r'bm_symbol|^symbol$'), 'name': pick(o, r'sm_name|company'), 'purpose': pick(o, r'bm_purpose|purpose'),
                     'date': pdate(pick(o, r'bm_date|meetingDate|^date$'))} for o in arr(b)]
        meetings = [x for x in meetings if x['sym'] and x['date']]
    except Exception:
        pass
    if not actions and not meetings:
        raise RuntimeError('NSE returned no corporate actions')
    return {'actions': actions, 'meetings': meetings}


def ymd8(v) -> Optional[str]:
    """'20231025' → '2023-10-25'"""
    m = re.match(r'^(\d{4})(\d{2})(\d{2})$', str(v or '').strip())
    return f'{m.group(1)}-{m.group(2)}-{m.group(3)}' if m else None


def bse_corp(h: Http, days: int = 120) -> dict:
    """BSE corporate actions and results calendar — the second source when NSE refuses the request."""
    f, t = (NOW - dt.timedelta(days=7)).strftime('%Y%m%d'), (NOW + dt.timedelta(days=days)).strftime('%Y%m%d')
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
            rows = nse_pledge(h, read(out, 'pledge/nse.json')); write(out, 'pledge/nse.json', {'rows': rows}); return {'rows': len(rows)}
        def form4():
            rows = sec_form4(h); write(out, 'insider/us.json', {'trades': rows}); return {'trades': len(rows)}
        step('insider_nse', insider_in); step('deals_nse', deals_in); step('pledge_nse', pledge_in); step('insider_us', form4)
    if 'corp' in jobs:
        def corp():
            try:
                d = nse_corp(h); d['source'] = 'NSE'
            except Exception as e:
                print(f'[corp] NSE failed ({e}); trying BSE', file=sys.stderr)
                d = bse_corp(h)
            write(out, 'corp/nse.json', d); return {'actions': len(d['actions']), 'meetings': len(d['meetings']), 'source': d['source']}
        step('corp_nse', corp)
    if 'sectors' in jobs:
        def sect():
            prev = read(out, 'sectors/history.json') or {}
            at = prev.get('_generated')
            if at and not prev.get('missing') and (NOW - dt.datetime.fromisoformat(str(at).replace('Z', '+00:00'))).total_seconds() < 20 * 3600 and '--force' not in sys.argv:
                return {'skipped': 'fresh (monthly data, refreshed once a day)'}
            d = sectors(h); write(out, 'sectors/history.json', d); return {k: len(v) for k, v in d['sets'].items()}
        step('sectors', sect)
    write(out, 'meta.json', {'jobs': status, 'version': 1})
    return status


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[1])
    ap.add_argument('--out', default='out'); ap.add_argument('--jobs', default='ipo,options,docs,radar,corp,sectors')
    a = ap.parse_args(argv)
    st = run(a.out, [j.strip() for j in a.jobs.split(',') if j.strip()], Http())
    print(json.dumps(st, indent=1))
    return 0   # a failed source never fails the workflow: the previous files stay published


if __name__ == '__main__':
    sys.exit(main())
