"""
Quantis pipeline diagnostics (round 2) — records what upstream sources really return from GitHub's servers
into out/debug/diag.json, so the parsers can be matched to the real responses. Runs only while pipeline/DIAG exists.
"""
import json, os, sys, time, re, datetime as dt
sys.path.insert(0, os.path.dirname(__file__))
import quantis_data as Q

h = Q.Http()
NOW = dt.datetime.now(dt.timezone.utc)
res = {}

def probe(name, fn, n=6000):
    t = time.time()
    try:
        v = fn()
        res[name] = {'ok': True, 's': round(time.time() - t, 1), 'sample': (v if isinstance(v, str) else json.dumps(v))[:n]}
    except Exception as e:
        res[name] = {'ok': False, 's': round(time.time() - t, 1), 'error': str(e)[:400]}

d30 = Q.dmy(NOW - dt.timedelta(days=30)); d90 = Q.dmy(NOW - dt.timedelta(days=90)); d0 = Q.dmy(NOW)
probe('ipo_detail_full', lambda: h.nse('ipo-detail?symbol=FOODLINK&series=EQ'), 30000)
probe('ipo_detail_sme', lambda: h.nse('ipo-detail?symbol=AIRPRO&series=SME'), 12000)
probe('ipo_detail_up', lambda: h.nse('ipo-detail?symbol=MATANGI&series=EQ'), 8000)
probe('oc_v3_row', lambda: h.nse('option-chain-v3?type=Indices&symbol=NIFTY&expiry=' + (h.nse('option-chain-contract-info?symbol=NIFTY').get('expiryDates') or [''])[0])['records']['data'][:2], 4000)

def warm(page):
    h.s.get('https://www.nseindia.com/' + page, headers={'Referer': 'https://www.nseindia.com/'}, timeout=20); time.sleep(1)
for name, page, path in [
    ('pit_warm_30', 'companies-listing/corporate-filings-insider-trading', f'corporates-pit?index=equities&from_date={d30}&to_date={d0}'),
    ('pit_warm_90', 'companies-listing/corporate-filings-insider-trading', f'corporates-pit?index=equities&from_date={d90}&to_date={d0}'),
    ('pit_period', 'companies-listing/corporate-filings-insider-trading', 'corporates-pit?index=equities&period=1M'),
    ('pledge_warm', 'companies-listing/corporate-filings-pledged-data', 'corporate-pledgedata?index=equities'),
    ('pledge_dates', 'companies-listing/corporate-filings-pledged-data', f'corporate-pledgedata?index=equities&from_date={d90}&to_date={d0}'),
]:
    probe(name, lambda page=page, path=path: (warm(page), h.nse(path))[1], 3000)

def sebi_tables():
    t = h.get('https://www.sebi.gov.in/sebiweb/home/HomeAction.do?doListing=yes&sid=3&ssid=15&smid=10', as_='text')
    i = t.find('<table')
    return {'len': len(t), 'table_at': i, 'table': t[i:i + 5000] if i >= 0 else '', 'links': re.findall(r'<a[^>]+href="([^"]*filings[^"]*)"[^>]*>([^<]{5,120})', t)[:15]}
probe('sebi_tables', sebi_tables, 12000)
def sebi_post():
    r = h.s.post('https://www.sebi.gov.in/sebiweb/ajax/home/getnewslistinfo.jsp', data={'nextValue': '1', 'next': 'n', 'search': '', 'fromDate': '', 'toDate': '', 'fromYear': '', 'toYear': '', 'deptId': '-1', 'sid': '3', 'ssid': '15', 'smid': '10', 'ssidhidden': '15', 'intmid': '-1', 'sText': 'Filings', 'ssText': 'Public Issues', 'smText': 'Draft Offer Documents filed with SEBI', 'doDirect': '-1'},
                   headers={'Referer': 'https://www.sebi.gov.in/sebiweb/home/HomeAction.do?doListing=yes&sid=3&ssid=15&smid=10', 'X-Requested-With': 'XMLHttpRequest'}, timeout=30)
    return f'HTTP {r.status_code}\n' + r.text
probe('sebi_post', sebi_post, 6000)
probe('nasdaq_cal', lambda: h.get('https://api.nasdaq.com/api/ipo/calendar?date=2026-11', headers={'Accept': 'application/json', 'Origin': 'https://www.nasdaq.com', 'Referer': 'https://www.nasdaq.com/'}), 1500)

os.makedirs(os.path.join(sys.argv[1], 'debug'), exist_ok=True)
json.dump({'at': NOW.isoformat(), 'res': res}, open(os.path.join(sys.argv[1], 'debug', 'diag.json'), 'w'), indent=1)
print(json.dumps({k: (v['ok'], v.get('error', '')[:120]) for k, v in res.items()}, indent=1))
