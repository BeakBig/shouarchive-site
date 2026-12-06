/*
 * 홈(제품 소개) 페이지의 영상 — 1.3.0 tasteskill 판 (2026-12-05). 언어 중립(문구 없음 — 단추 이름은 HTML 의 aria-label).
 * 영상은 포스터 그림으로 먼저 보이고, 단추를 눌러야 받고 돌린다(preload="none" — 영상 두 개가 6.7MB 라 페이지 무게 한도를 넘는다).
 * 돌던 영상은 화면에서 벗어나면 멈춘다. 이 파일이 없으면 포스터 그림만 보인다.
 * 나머지 움직임(히어로 등장 · 탭 · 꼭지)은 assets/taste/ 의 kit 이 한다.
 */
(function () {
  var pause = '<svg viewBox="0 0 16 16" aria-hidden="true"><rect x="3" y="2" width="3.6" height="12" rx="1"/><rect x="9.4" y="2" width="3.6" height="12" rx="1"/></svg>';
  var play = '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M4 2.3v11.4a.6.6 0 0 0 .9.5l9-5.7a.6.6 0 0 0 0-1L4.9 1.8a.6.6 0 0 0-.9.5z"/></svg>';
  document.querySelectorAll('video[data-home-video]').forEach(function (video) {
    var box = video.closest('[data-video-box]') || video.parentNode;
    var button = (video.dataset.toggle && document.getElementById(video.dataset.toggle)) || box.querySelector('.video-toggle');
    if (!button) return;
    var overlay = button.classList.contains('video-play');
    var lp = button.getAttribute('data-label-play'), lq = button.getAttribute('data-label-pause');
    function sync() {
      if (overlay) {
        var playing = !video.paused;
        button.innerHTML = playing ? pause : play;
        button.setAttribute('aria-label', (playing ? lq : lp) || '');
        button.classList.toggle('is-playing', playing);
        return;
      }
      button.innerHTML = (video.paused ? play : pause) + (lp ? '<span class="video-toggle__label">' + (video.paused ? lp : lq) + '</span>' : '');
      button.setAttribute('aria-pressed', video.paused ? 'false' : 'true');
    }
    video.muted = true;
    video.addEventListener('play', sync);
    video.addEventListener('pause', sync);
    button.hidden = false;
    button.addEventListener('click', function () {
      if (video.paused) { var p = video.play(); if (p && p.catch) p.catch(function () {}); } else { video.pause(); }
    });
    if (overlay) {
      var surface = video.parentNode;
      surface.classList.add('video-surface');
      surface.addEventListener('click', function (e) { if (e.target === button || button.contains(e.target)) return; button.click(); });
    }
    sync();
    if ('IntersectionObserver' in window) {
      new IntersectionObserver(function (entries) {
        entries.forEach(function (e) { if (!e.isIntersecting && !video.paused) video.pause(); });
      }, { threshold: 0.2 }).observe(video);
    }
  });
})();
