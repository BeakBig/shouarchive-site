/*
 * 언어 전환 메뉴 — 헤더의 <select class="lang-select"> 에서 언어를 고르면 그 언어의 같은 페이지로 간다.
 * 모든 페이지가 이 파일 하나를 쓴다 (tools/localize-nav.py 가 </body> 앞에 넣는다).
 * 인라인 <script> 를 두지 않는 이유: 루트 `_headers` 의 Content-Security-Policy 가 script-src 'self' 라서
 * 인라인 스크립트는 막힌다. 언어 중립 — 문구는 없다.
 */
/*
 * 들어온 곳 표시 (2026-11-30) — 주소에 ?ref=hn 처럼 붙어 들어오면 그 값을 이 사이트 안의 링크 · 언어 전환과
 * 내려받기 단추(license.beakbig.com/download/latest)에 이어 붙여, 다른 페이지를 거쳐 내려받아도 표시가 남게 한다.
 * 쿠키 · 브라우저 저장소에 두지 않고 주소로만 넘긴다. 라이선스 서버는 정해 둔 값(hn · ph · producthunt · reddit · x,
 * 그 밖은 other)만 날짜별로 센다 (shouarchive-license src/lib/usage.ts downloadRefFrom).
 */
var siteRef = (function () {
  var m = /[?&]ref=([A-Za-z0-9_-]{1,40})(?:&|$)/.exec(location.search);
  return m ? m[1] : '';
})();
function withRef(href) {
  if (!siteRef) return href;
  try {
    var url = new URL(href, location.href);
    var download = url.origin === 'https://license.beakbig.com' && /^\/download\/latest\/?$/.test(url.pathname);
    if ((url.origin !== location.origin && !download) || url.searchParams.has('ref')) return href;
    url.searchParams.set('ref', siteRef);
    return url.href;
  } catch (e) {
    return href;
  }
}
if (siteRef) {
  document.querySelectorAll('a[href]').forEach(function (a) {
    var raw = a.getAttribute('href');
    if (!raw || raw.charAt(0) === '#' || /^(mailto|tel|javascript):/i.test(raw)) return;
    var next = withRef(raw);
    if (next !== raw) a.setAttribute('href', next);
  });
}

document.querySelectorAll('.lang-select').forEach(function (select) {
  select.addEventListener('change', function () { location.href = withRef(select.value); });
});

/*
 * 월 구독 판매일 (2026-11-02) — #sale-config(결제 페이지는 #paddle-config)의 data-monthly-from(YYYY-MM-DD · tools/pricing.json 의
 * monthly.first_day, fill-pricing.py 가 넣는다)이 방문자의 날짜로 오면 [data-monthly-open](「구독하기」 등)을 보이고
 * [data-monthly-soon](「판매 시작」 안내)을 숨긴다. 스크립트가 없거나 날짜를 못 읽으면 HTML 그대로 — 판매 시작 안내만 보인다.
 * 미리 구독 (2026-11-11) — data-presale-from ~ data-presale-until(monthly.presale.first_day · last_day, 둘 다 포함) 동안에는
 * 판매일 전이라도 똑같이 열고, [data-monthly-presale](미리 구독 안내)도 보인다.
 */
(function () {
  var config = document.getElementById('sale-config') || document.getElementById('paddle-config');
  if (!config) return;
  var day = /^\d{4}-\d{2}-\d{2}$/;
  var from = config.getAttribute('data-monthly-from') || '';
  var presaleFrom = config.getAttribute('data-presale-from') || '';
  var presaleUntil = config.getAttribute('data-presale-until') || '';
  var now = new Date();
  var today = now.getFullYear() + '-' + ('0' + (now.getMonth() + 1)).slice(-2) + '-' + ('0' + now.getDate()).slice(-2);
  var presale = day.test(presaleFrom) && day.test(presaleUntil) && today >= presaleFrom && today <= presaleUntil;
  if (presale) document.querySelectorAll('[data-monthly-presale]').forEach(function (el) { el.hidden = false; });
  if (!presale && !(day.test(from) && today >= from)) return;
  document.querySelectorAll('[data-monthly-open]').forEach(function (el) { el.hidden = false; });
  document.querySelectorAll('[data-monthly-soon]').forEach(function (el) { el.hidden = true; });
})();
