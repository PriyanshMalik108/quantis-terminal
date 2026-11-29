/* Quantis Terminal · assets/vendor-fallback.js
   If a bundled library file is missing from the host (an incomplete upload, a blocked path), load the
   byte-identical copy from jsDelivr instead. Each CDN copy is pinned to the exact version shipped in
   assets/vendor and locked with Subresource Integrity, so the browser refuses it if a single byte differs.
   Runs before the app: the chart libraries are needed at start-up, the export libraries only on demand. */
(function(){
  var CDN = 'https://cdn.jsdelivr.net/npm/';
  var LIBS = [
    {ok: function(){ return !!window.LightweightCharts; }, src: CDN + 'lightweight-charts@5.2.1/dist/lightweight-charts.standalone.production.js', sri: 'sha384-KkYqTZlM13Zya6fVUF3IGCBOQ1ehFeJVVgxaVvD/0MebineF9EI8Jkd3NnWNChqN', boot: true},
    {ok: function(){ return !!window.Chart; }, src: CDN + 'chart.js@4.4.1/dist/chart.umd.js', sri: 'sha384-dug+JxfBvklEQdJ4AYuBBAIScUz0bVN73xpy273gcAwHjb3qI0fXmuYNaNfdyYJG', boot: true},
    {ok: function(){ return !!window.XLSX; }, src: CDN + 'xlsx@0.18.5/dist/xlsx.full.min.js', sri: 'sha384-vtjasyidUo0kW94K5MXDXntzOJpQgBKXmE7e2Ga4LG0skTTLeBi97eFAXsqewJjw'},
    {ok: function(){ return !!(window.jspdf && window.jspdf.jsPDF); }, src: CDN + 'jspdf@2.5.1/dist/jspdf.umd.min.js', sri: 'sha384-JcnsjUPPylna1s1fvi1u12X5qjY5OL56iySh75FdtrwhO/SWXgMjoVqcKyIIWOLk'}
  ];
  window.QX_VENDOR_FALLBACK = [];
  // the two chart libraries load before this file (blocking): if absent, write the CDN copy in their place so it
  // still runs before the app, in order
  LIBS.forEach(function(l){
    if(!l.boot || l.ok()) return;
    window.QX_VENDOR_FALLBACK.push(l.src);
    document.write('<script src="' + l.src + '" integrity="' + l.sri + '" crossorigin="anonymous"><\/script>');
  });
  // the export libraries are deferred: check once they had their chance, before the page is ready
  document.addEventListener('DOMContentLoaded', function(){
    LIBS.forEach(function(l){
      if(l.boot || l.ok()) return;
      window.QX_VENDOR_FALLBACK.push(l.src);
      var s = document.createElement('script'); s.src = l.src; s.integrity = l.sri; s.crossOrigin = 'anonymous'; document.head.appendChild(s);
    });
    if(window.QX_VENDOR_FALLBACK.length && window.console) console.warn('[Quantis] ' + window.QX_VENDOR_FALLBACK.length + ' bundled library file(s) missing on this host — loaded from jsDelivr instead. Re-upload the complete assets/vendor folder.');
  });
})();
