"""
Quantis pipeline diagnostics — records what each upstream source really returns from GitHub's servers
(status, size, top-level keys, a short sample) into out/debug/diag.json. Run only while pipeline/DIAG exists.
"""
import json, os, sys, time, datetime as dt
sys.path.insert(0, os.path.dirname(__file__))
import quantis_data as Q

h = Q.Http()
NOW = dt.datetime.now(dt.timezone.utc)
res = {}

def shape(v, depth=0):
    if isinstance(v, dict):
        return {k: shape(x, depth + 1) for k, x in list(v.items())[:30]} if depth < 2 else '{%d keys}' % len(v)
    if isinstance(v, list):
        return ['list[%d]' % len(v)] + ([shape(v[0], depth + 1)] if v else [])
    s = str(v); return s[:80]

def probe(name, fn):
    t = time.time()
    try:
        v = fn()
        res[name] = {'ok': True, 's': round(time.time() - t, 1), 'shape': shape(v) if not isinstance(v, str) else None,
                     'sample': (v[:3000] if isinstance(v, str) else json.dumps(v)[:3000])}
    except Exception as e:
        res[name] = {'ok': False, 's': round(time.time() - t, 1), 'error': str(e)[:400]}

d30 = Q.dmy(NOW - dt.timedelta(days=30)); d0 = Q.dmy(NOW)
nse = lambda p: (lambda: h.nse(p))
for name, path in [
    ('nse_ipo_detail', 'ipo-detail?symbol=FOODLINK&series=EQ'),
    ('nse_ipo_active_cat', 'ipo-active-category?symbol=FOODLINK'),
    ('nse_ipo_bid', 'ipo-bid-details?symbol=FOODLINK'),
    ('nse_pit_1', f'corporates-pit?index=equities&from_date={d30}&to_date={d0}'),
    ('nse_pit_2', 'corporates-pit?index=equities'),
    ('nse_pit_3', f'corporates-pit?index=equities&from_date={d30}&to_date={d0}&csv=false'),
    ('nse_pledge_1', 'corporate-pledgedata?index=equities'),
    ('nse_pledge_2', f'corporate-pledgedata?index=equities&from_date={d30}&to_date={d0}'),
    ('nse_oc_indices', 'option-chain-indices?symbol=NIFTY'),
    ('nse_oc_info', 'option-chain-contract-info?symbol=NIFTY'),
    ('nse_oc_eq', 'option-chain-equities?symbol=RELIANCE'),
    ('nse_sast', f'corporate-sast-reg29?index=equities&from_date={d30}&to_date={d0}'),
    ('nse_ann', f'corporate-announcements?index=equities&from_date={d30}&to_date={d0}'),
]:
    probe(name, nse(path))

# option-chain-v3 needs an expiry: take the first from contract-info
def oc_v3():
    info = h.nse('option-chain-contract-info?symbol=NIFTY')
    exp = (info.get('expiryDates') or [None])[0]
    return h.nse(f'option-chain-v3?type=Indices&symbol=NIFTY&expiry={exp}')
probe('nse_oc_v3', oc_v3)

probe('sebi_page', lambda: h.get('https://www.sebi.gov.in/sebiweb/home/HomeAction.do?doListing=yes&sid=3&ssid=15&smid=10', as_='text'))
probe('sebi_ajax', lambda: h.get('https://www.sebi.gov.in/sebiweb/ajax/home/getnewslistinfo.jsp?nextValue=1&next=n&search=&fromDate=&toDate=&fromYear=&toYear=&deptId=-1&sid=3&ssid=15&smid=10&ssidhidden=15&intmid=-1&sText=Filings&ssText=Public%20Issues&smText=Draft%20Offer%20Documents%20filed%20with%20SEBI&doDirect=-1', as_='text'))
contact = os.environ.get('SEC_CONTACT') or 'quantis-data-pipeline@users.noreply.github.com'
for ua in (f'QuantisDataPipeline/1.0 ({contact})', f'Quantis Terminal {contact}', 'Quantis Research admin@quantis-terminal.org'):
    probe('sec_current_' + ua.split()[0][:12], lambda ua=ua: h.get('https://www.sec.gov/cgi-bin/browse-edgar?action=getcurrent&type=4&company=&dateb=&owner=include&start=0&count=40&output=atom', headers={'User-Agent': ua}, as_='text', tries=1))
probe('sec_efts', lambda: h.get(f'https://efts.sec.gov/LATEST/search-index?forms=S-1,F-1&dateRange=custom&startdt={(NOW - dt.timedelta(days=75)).strftime("%Y-%m-%d")}&enddt={NOW.strftime("%Y-%m-%d")}', headers={'User-Agent': f'Quantis Terminal {contact}', 'Accept': 'application/json'}, tries=1))
probe('sec_efts_q', lambda: h.get('https://efts.sec.gov/LATEST/search-index?q=%22initial%20public%20offering%22&forms=S-1', headers={'User-Agent': f'Quantis Terminal {contact}'}, tries=1))
probe('sec_daily_index', lambda: h.get('https://www.sec.gov/Archives/edgar/daily-index/form.idx' , headers={'User-Agent': f'Quantis Terminal {contact}'}, as_='text', tries=1)[:3000])
probe('yahoo_media', lambda: h.get('https://query1.finance.yahoo.com/v8/finance/chart/%5ECNXMEDIA?range=max&interval=1mo', headers={'Accept': 'application/json'}, tries=1))
probe('bse_ipo', lambda: h.bse('IPOIssues/w', {'type': 'C'}))

os.makedirs(os.path.join(sys.argv[1], 'debug'), exist_ok=True)
json.dump({'at': NOW.isoformat(), 'res': res}, open(os.path.join(sys.argv[1], 'debug', 'diag.json'), 'w'), indent=1)
print(json.dumps({k: (v['ok'], v.get('error', '')[:120]) for k, v in res.items()}, indent=1))
