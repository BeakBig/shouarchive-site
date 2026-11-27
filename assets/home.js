/*
 * 홈(제품 소개) 페이지의 움직임 — 1.3.0 (2026-11-27). 언어 중립(문구 없음 — 단추 이름은 HTML 의 aria-label).
 * 이 파일이 없어도 내용은 다 보인다: 영상은 포스터 그림으로, 카드는 손으로 넘기고, 테마 화면은 차례로 놓인다.
 * 인라인 스크립트는 CSP(script-src 'self')가 막으므로 여기 둔다.
 */
(function () {
  var root = document.documentElement;
  if (!document.querySelector('.p-hero')) return;
  root.classList.add('js');
  var still = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var canWatch = 'IntersectionObserver' in window;

  /* 떠오르기 */
  var reveals = document.querySelectorAll('.reveal');
  if (!canWatch || still) {
    reveals.forEach(function (el) { el.classList.add('in'); });
  } else {
    var seen = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) { if (e.isIntersecting) { e.target.classList.add('in'); seen.unobserve(e.target); } });
    }, { rootMargin: '0px 0px -8% 0px', threshold: 0.08 });
    reveals.forEach(function (el) { seen.observe(el); });
  }

  /* 영상 — 보일 때만 돌리고, 벗어나면 멈춘다. 「움직임 줄이기」 면 스스로 돌리지 않는다(단추로는 볼 수 있다) */
  document.querySelectorAll('.p-frame video').forEach(function (video) {
    var button = video.parentNode.querySelector('.p-toggle');
    var paused = still;  // 사람이 멈췄는가
    function sync() { if (button) button.setAttribute('aria-pressed', video.paused ? 'true' : 'false'); }
    function play() { var p = video.play(); if (p && p.catch) p.catch(function () {}); }
    video.muted = true;
    video.addEventListener('play', sync);
    video.addEventListener('pause', sync);
    if (button) {
      button.hidden = false;
      button.addEventListener('click', function () {
        if (video.paused) { paused = false; play(); } else { paused = true; video.pause(); }
      });
    }
    sync();
    if (!canWatch) return;
    new IntersectionObserver(function (entries) {
      entries.forEach(function (e) {
        if (e.isIntersecting && !paused) play();
        else if (!e.isIntersecting) video.pause();
      });
    }, { threshold: 0.35 }).observe(video);
  });

  /* 한눈에 — 화살표 · 점 */
  document.querySelectorAll('.p-highlights').forEach(function (box) {
    var rail = box.querySelector('.p-rail');
    var cards = rail ? rail.querySelectorAll('.p-card') : [];
    var dots = box.querySelector('.p-dots');
    var prev = box.querySelector('[data-rail="prev"]');
    var next = box.querySelector('[data-rail="next"]');
    if (!rail || !cards.length) return;
    function current() {
      var mid = rail.scrollLeft + rail.clientWidth / 2, best = 0, gap = Infinity;
      cards.forEach(function (card, i) {
        var d = Math.abs(card.offsetLeft + card.offsetWidth / 2 - mid);
        if (d < gap) { gap = d; best = i; }
      });
      return best;
    }
    function go(i) {
      i = Math.max(0, Math.min(cards.length - 1, i));
      var card = cards[i];
      rail.scrollTo({ left: card.offsetLeft - (rail.clientWidth - card.offsetWidth) / 2, behavior: still ? 'auto' : 'smooth' });
    }
    var buttons = [];
    if (dots) {
      cards.forEach(function (card, i) {
        var b = document.createElement('button');
        b.type = 'button';
        b.setAttribute('aria-label', (card.querySelector('h3') || card).textContent.trim());
        b.addEventListener('click', function () { go(i); });
        dots.appendChild(b);
        buttons.push(b);
      });
    }
    function mark() {
      var i = current();
      buttons.forEach(function (b, n) { b.setAttribute('aria-current', n === i ? 'true' : 'false'); });
      if (prev) prev.disabled = rail.scrollLeft <= 2;
      if (next) next.disabled = rail.scrollLeft + rail.clientWidth >= rail.scrollWidth - 2;
    }
    if (prev) prev.addEventListener('click', function () { go(current() - 1); });
    if (next) next.addEventListener('click', function () { go(current() + 1); });
    var tick = 0;
    rail.addEventListener('scroll', function () { if (!tick) tick = requestAnimationFrame(function () { tick = 0; mark(); }); }, { passive: true });
    mark();
  });

  /* 테마 — 단추로 화면 바꾸기 */
  document.querySelectorAll('.p-themes').forEach(function (box) {
    var tabs = box.querySelectorAll('.p-tabs button');
    var panels = box.querySelectorAll('.p-panels > figure');
    var holder = box.querySelector('.p-panels');
    var bar = box.querySelector('.p-tabs');
    if (!tabs.length || tabs.length !== panels.length) return;
    holder.classList.add('is-tabbed');
    bar.hidden = false;
    function show(i) {
      tabs.forEach(function (t, n) { t.setAttribute('aria-selected', n === i ? 'true' : 'false'); });
      panels.forEach(function (p, n) { p.hidden = n !== i; });
    }
    tabs.forEach(function (t, i) { t.addEventListener('click', function () { show(i); }); });
    show(0);
  });

  /* 꼭지 줄 — 지금 보는 꼭지 표시 */
  var links = document.querySelectorAll('.p-localnav li a');
  if (canWatch && links.length) {
    var byId = {};
    links.forEach(function (a) { byId[a.getAttribute('href').slice(1)] = a; });
    var spy = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) {
        if (!e.isIntersecting) return;
        links.forEach(function (a) { a.classList.remove('is-current'); });
        var a = byId[e.target.id];
        if (a) a.classList.add('is-current');
      });
    }, { rootMargin: '-45% 0px -50% 0px' });
    Object.keys(byId).forEach(function (id) { var s = document.getElementById(id); if (s) spy.observe(s); });
  }
})();
