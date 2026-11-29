/* Quantis for Excel — custom functions (=QUANTIS.PRICE, =QUANTIS.CHANGE, =QUANTIS.FIELD).
   Source: TradingView screener (free, may be delayed). For information only — not investment advice. */
var QX_FIELDS = {price:'close', change:'change', name:'description', currency:'currency', mcap:'market_cap_basic', pe:'price_earnings_ttm', pb:'price_book_fq', eps:'earnings_per_share_diluted_ttm',
  roe:'return_on_equity', de:'debt_to_equity', yield:'dividends_yield_current', high52:'price_52_week_high', low52:'price_52_week_low', rsi:'RSI', perf1y:'Perf.Y', sector:'sector', volume:'volume', beta:'beta_1_year', nextresults:'earnings_release_next_date'};
var qxCache = {};
function qxSym(s){ s = String(s || '').trim().toUpperCase(); return s.indexOf(':') > 0 ? s : (s ? 'NASDAQ:' + s : ''); }
async function qxGet(symbol, column){
  var s = qxSym(symbol); if(!s) throw new Error('Enter EXCHANGE:SYMBOL');
  var key = s + '|' + column, hit = qxCache[key]; if(hit && Date.now() - hit.t < 60000) return hit.v;
  var r = await fetch('https://scanner.tradingview.com/global/scan', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({symbols:{tickers:[s]}, columns:[column]})});
  if(!r.ok) throw new Error('Data source returned ' + r.status);
  var j = await r.json(), row = (j.data || [])[0]; var v = row ? row.d[0] : null;
  if(v === null || v === undefined) throw new Error('No data for ' + s);
  qxCache[key] = {t: Date.now(), v: v}; return v;
}
async function PRICE(symbol){ return qxGet(symbol, 'close'); }
async function CHANGE(symbol){ return qxGet(symbol, 'change'); }
async function FIELD(symbol, field){ var c = QX_FIELDS[String(field || 'price').toLowerCase()]; if(!c) throw new Error('Unknown field: ' + field); return qxGet(symbol, c); }
if(typeof CustomFunctions !== 'undefined'){ CustomFunctions.associate('PRICE', PRICE); CustomFunctions.associate('CHANGE', CHANGE); CustomFunctions.associate('FIELD', FIELD); }
if(typeof module !== 'undefined') module.exports = {PRICE: PRICE, CHANGE: CHANGE, FIELD: FIELD, QX_FIELDS: QX_FIELDS};
