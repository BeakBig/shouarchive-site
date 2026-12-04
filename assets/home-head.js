/*
 * 홈 <head> 한 줄 (tasteskill 의 head line) — 히어로 등장(m-enter)과 움직이는 꼭지(mo-js)의 준비 표시.
 * 첫 그림 전에 돌아야 하므로 <head> 에서 defer 없이 부른다. 인라인 스크립트는 _headers 의 CSP(script-src 'self')가 막아 파일로 둔다.
 * 700ms · 2500ms 뒤에는 스크립트가 늦어도 글자가 보이게 한다.
 */
document.documentElement.classList.add('m-enter', 'mo-js');
setTimeout(function () { document.documentElement.classList.add('m-enter-done'); }, 700);
setTimeout(function () { document.documentElement.classList.add('mo-safe'); }, 2500);
