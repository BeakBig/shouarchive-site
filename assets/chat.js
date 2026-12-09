/*
 * ShouBill — 사이트 어디서나 뜨는 챗봇 (2026-12-09) — 결제 · 키 · 개인정보 흐름 페이지를 뺀 6개 언어 페이지가 같은 파일을 쓴다.
 *
 *  - 페이지를 열면 오른쪽 아래 「ShouBill」 버튼만 만든다. 버튼을 누르면 그때 대화 창(role="dialog")을 만든다. 지원 페이지의 「물어보기」 칸 버튼([data-chat-open])도 같은 창을 연다 — 한 페이지에 창은 하나.
 *  - 대화는 sessionStorage(이 탭 안 · 탭을 닫으면 사라짐)에만 둔다. 쿠키 · localStorage 를 쓰지 않는다. 「새 대화」 가 지운다. 답을 다 받은 뒤에만 저장한다.
 *  - 모델이 보낸 글은 textContent 로만 넣는다(innerHTML 없음). 링크는 사이트 주소 · 지원 메일만 <a> 로 만든다.
 *  - Turnstile(보이지 않는 확인) 스크립트는 방문자가 질문 칸을 누르거나 보낼 때 처음 불러온다(창을 열기만 해서는 불러오지 않는다 — 열 때는 창에 포커스). 요청마다 새 토큰을 받는다.
 *  - 사이트 키는 이 스크립트 태그의 data-chat-sitekey. 비어 있으면(챗봇을 켜지 않은 배포) 아무것도 만들지 않는다. 운영 · sandbox HTML 모두 같은 사이트 키가 들어 있다.
 *  - #chat 주소로 들어오면 창이 열린 채로 시작한다.
 *  - 「꽉 찬」 모드(스크립트 태그 data-chat-mode="full" — /ask 페이지): 앱의 「문의 · 제안 보내기」 시트가 WKWebView 로 연다. 버튼 없이 대화 창이 페이지 전체를 채운다.
 *    ?lang=<언어>(6개 중 하나 — 없거나 틀리면 navigator.language, 그것도 안 맞으면 en)로 문구 언어를, ?app=X.Y.Z(이 모양만)로 앱 버전을 받아 요청 본문에 app_version 으로 보낸다. 대화는 그 웹뷰의 sessionStorage(앱이 시트를 닫으면 사라짐).
 *  - 서버: POST /api/chat → SSE(data: {"t":"글자"} … {"done":true} 또는 {"error":"코드"}). src/index.ts
 */
(function () {
  'use strict';

  var self = document.currentScript;
  var sitekey = (self && self.getAttribute('data-chat-sitekey')) || '';
  if (!sitekey) return; // 챗봇이 켜지지 않은 배포 — 아무것도 만들지 않는다

  var SUPPORT_MAIL = 'support@shouarchive.beakbig.com';
  var LINK_HOSTS = ['shouarchive.beakbig.com', 'shouarchive-sandbox.beakbig.com'];
  var MAX_USER_TURNS = 10;
  var MAX_CHARS = 1000;
  var STORE_KEY = 'shouarchive-chat-v1';
  var TURNSTILE_SRC = 'https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit';

  var FULL = self.getAttribute('data-chat-mode') === 'full';
  var lang = (document.documentElement.lang || 'en');
  var appVersion = '';
  var T = {
    ko: { start: '처음 시작하기', startQ: '처음 시작하려면 무엇부터 하나요?', thinking: '답을 찾는 중…', fresh: '새 대화', you: '나', bot: 'ShouBill',
      ask: 'ShouBill 에게 물어보기', close: '닫기', question: '질문', send: '보내기',
      intro: 'ShouArchive 에 대해 궁금한 점을 적어 보세요. 이 사이트에 공개된 내용으로만 답합니다.',
      note: 'ShouBill 은 AI 라 틀릴 수 있어요 · 라이선스 키나 개인정보는 넣지 마세요',
      placeholder: '예: 환불은 어떻게 받나요?',
      fallback: '원하는 답이 없으면 ' + 'support@shouarchive.beakbig.com' + ' 로 보내 주세요.',
      chat_unavailable: '지금은 물어보기를 쓸 수 없어요. 아래 이메일로 문의해 주세요.',
      chat_limit_reached: '오늘은 질문이 많아 더 받지 못해요. 아래 이메일로 문의해 주세요.',
      turnstile_failed: '확인에 실패했어요. 페이지를 새로고침한 뒤 다시 시도해 주세요.',
      slow_down: '질문을 너무 빨리 보내고 있어요. 잠시 후 다시 보내 주세요.',
      too_long: '대화가 길어졌어요. 「새 대화」를 눌러 다시 시작해 주세요.',
      refused: '이 질문에는 답할 수 없어요. 다른 질문을 해 주세요.',
      busy: '지금 요청이 몰려 있어요. 잠시 뒤에 다시 시도해 주세요.',
      error: '답을 가져오지 못했어요. 잠시 뒤에 다시 시도하거나 이메일로 문의해 주세요.' },
    en: { start: 'Getting started', startQ: 'I\'m new to ShouArchive. What should I do first?', thinking: 'Looking for an answer…', fresh: 'New chat', you: 'You', bot: 'ShouBill',
      ask: 'Ask ShouBill', close: 'Close', question: 'Question', send: 'Send',
      intro: 'Ask about ShouArchive. Answers come only from the public pages of this site.',
      note: 'ShouBill is an AI and can be wrong · Please don’t enter license keys or personal information',
      placeholder: 'e.g. How do I get a refund?',
      fallback: 'Can’t find your answer? Email support@shouarchive.beakbig.com.',
      chat_unavailable: 'Ask is unavailable right now. Please email us below.',
      chat_limit_reached: 'We have reached today’s question limit. Please email us below.',
      turnstile_failed: 'The check failed. Reload the page and try again.',
      slow_down: 'You’re sending questions too fast. Please wait a moment and try again.',
      too_long: 'This conversation got long. Press “New chat” to start over.',
      refused: 'I can’t answer that one. Please ask something else.',
      busy: 'Lots of requests right now. Please try again in a moment.',
      error: 'Couldn’t get an answer. Try again shortly or email us.' },
    ja: { start: 'はじめに', startQ: 'ShouArchive を初めて使います。何から始めればいいですか?', thinking: '回答を探しています…', fresh: '新しい会話', you: 'あなた', bot: 'ShouBill',
      ask: 'ShouBill に質問する', close: '閉じる', question: '質問', send: '送信',
      intro: 'ShouArchive について聞いてみてください。このサイトで公開している内容だけをもとに答えます。',
      note: 'ShouBill は AI のため間違うことがあります · ライセンスキーや個人情報は入力しないでください',
      placeholder: '例: 返金はどうすればいいですか?',
      fallback: '答えが見つからない場合は support@shouarchive.beakbig.com までメールしてください。',
      chat_unavailable: '現在この機能は使えません。下のメールでお問い合わせください。',
      chat_limit_reached: '本日の質問の受付上限に達しました。下のメールでお問い合わせください。',
      turnstile_failed: '確認に失敗しました。ページを再読み込みしてもう一度お試しください。',
      slow_down: '質問の送信が速すぎます。しばらくしてからもう一度お送りください。',
      too_long: '会話が長くなりました。「新しい会話」を押して最初からやり直してください。',
      refused: 'この質問にはお答えできません。別の質問をお試しください。',
      busy: 'ただいま混み合っています。しばらくしてからお試しください。',
      error: '回答を取得できませんでした。しばらくしてからお試しいただくか、メールでお問い合わせください。' },
    'zh-Hans': { start: '新手入门', startQ: '第一次使用 ShouArchive，应该先做什么?', thinking: '正在查找答案…', fresh: '新对话', you: '你', bot: 'ShouBill',
      ask: '向 ShouBill 提问', close: '关闭', question: '问题', send: '发送',
      intro: '请输入关于 ShouArchive 的问题。回答仅依据本网站公开的内容。',
      note: 'ShouBill 是 AI，可能会出错 · 请勿输入许可证密钥或个人信息',
      placeholder: '例如：如何申请退款？',
      fallback: '没有找到答案？请发邮件至 support@shouarchive.beakbig.com。',
      chat_unavailable: '提问功能暂时不可用，请通过下方邮箱联系我们。',
      chat_limit_reached: '今天的提问次数已达上限，请通过下方邮箱联系我们。',
      turnstile_failed: '验证失败，请刷新页面后重试。',
      slow_down: '提问太频繁了，请稍等片刻再发送。',
      too_long: '对话太长了，请点击“新对话”重新开始。',
      refused: '这个问题我无法回答，请换一个问题。',
      busy: '当前请求较多，请稍后再试。',
      error: '没能获取答案，请稍后重试或发邮件联系我们。' },
    'zh-Hant': { start: '新手入門', startQ: '第一次使用 ShouArchive，應該先做什麼?', thinking: '正在尋找答案…', fresh: '新對話', you: '你', bot: 'ShouBill',
      ask: '向 ShouBill 提問', close: '關閉', question: '問題', send: '傳送',
      intro: '請輸入關於 ShouArchive 的問題。回答僅依據本網站公開的內容。',
      note: 'ShouBill 是 AI，可能會出錯 · 請勿輸入授權金鑰或個人資訊',
      placeholder: '例如：如何申請退款？',
      fallback: '找不到答案嗎？請寄信至 support@shouarchive.beakbig.com。',
      chat_unavailable: '提問功能暫時無法使用，請透過下方信箱聯絡我們。',
      chat_limit_reached: '今天的提問次數已達上限，請透過下方信箱聯絡我們。',
      turnstile_failed: '驗證失敗，請重新整理頁面後再試。',
      slow_down: '提問太頻繁了，請稍候片刻再送出。',
      too_long: '對話太長了，請按「新對話」重新開始。',
      refused: '這個問題我無法回答，請換一個問題。',
      busy: '目前請求較多，請稍後再試。',
      error: '沒能取得答案，請稍後再試或寄信聯絡我們。' },
    es: { start: 'Primeros pasos', startQ: 'Es mi primera vez con ShouArchive. ¿Por dónde empiezo?', thinking: 'Buscando la respuesta…', fresh: 'Nueva conversación', you: 'Tú', bot: 'ShouBill',
      ask: 'Preguntar a ShouBill', close: 'Cerrar', question: 'Pregunta', send: 'Enviar',
      intro: 'Pregunta sobre ShouArchive. Las respuestas salen solo de las páginas públicas de este sitio.',
      note: 'ShouBill es una IA y puede equivocarse · No escribas claves de licencia ni datos personales',
      placeholder: 'Ej.: ¿Cómo pido un reembolso?',
      fallback: '¿No encuentras la respuesta? Escribe a support@shouarchive.beakbig.com.',
      chat_unavailable: 'Preguntar no está disponible ahora. Escríbenos al correo de abajo.',
      chat_limit_reached: 'Hoy se alcanzó el límite de preguntas. Escríbenos al correo de abajo.',
      turnstile_failed: 'La verificación falló. Recarga la página e inténtalo de nuevo.',
      slow_down: 'Estás enviando preguntas demasiado rápido. Espera un momento y vuelve a intentarlo.',
      too_long: 'La conversación se alargó. Pulsa «Nueva conversación» para empezar de nuevo.',
      refused: 'No puedo responder a eso. Haz otra pregunta.',
      busy: 'Hay muchas solicitudes ahora. Inténtalo de nuevo en un momento.',
      error: 'No se pudo obtener una respuesta. Inténtalo de nuevo o escríbenos.' }
  };
  if (FULL) { // /ask?lang=ko&app=1.3.2 — 쿼리가 틀리면 무시한다
    var query = new URLSearchParams(location.search);
    var asked = query.get('lang');
    var picked = '';
    if (asked && Object.prototype.hasOwnProperty.call(T, asked)) {
      picked = asked;
    } else { // ?lang= 이 없거나 틀리면 브라우저 언어, 그것도 안 맞으면 en
      var nav = String(navigator.language || '').toLowerCase();
      if (nav.indexOf('zh') === 0) picked = /hant|-tw|-hk|-mo/.test(nav) ? 'zh-Hant' : 'zh-Hans';
      else if (/^(ko|ja|es|en)\b/.test(nav)) picked = nav.slice(0, 2);
      else picked = 'en';
    }
    lang = picked;
    document.documentElement.lang = picked;
    var ver = query.get('app');
    if (ver && /^\d+\.\d+\.\d+$/.test(ver)) appVersion = ver;
  }
  var S = T[lang] || T.en;

  var turns = loadTurns(); // [{role, content}] — 이 탭의 sessionStorage 에서 이어받는다
  var busy = false;
  var panel = null;
  var log, form, input, sendButton, status, tsBox, freshButton, startButton;
  var opener = null;

  // ---- sessionStorage (이 탭 안에서만 · 탭을 닫으면 사라짐. 막혀 있으면 이 페이지 메모리에만) ----
  function loadTurns() {
    try {
      var v = JSON.parse(sessionStorage.getItem(STORE_KEY) || 'null');
      if (!v || !Array.isArray(v.h)) return [];
      var ok = v.h.filter(function (m) {
        return m && (m.role === 'user' || m.role === 'assistant') && typeof m.content === 'string' && m.content.length <= 12000;
      }).slice(0, 40);
      // 질문 · 답이 번갈아 가며 질문으로 시작하고 답으로 끝나야 이어 받는다 — 어긋나면 버린다
      for (var k = 0; k < ok.length; k++) { if (ok[k].role !== (k % 2 === 0 ? 'user' : 'assistant')) return []; }
      return ok.length % 2 === 0 ? ok : [];
    } catch (e) { return []; }
  }

  function saveTurns() {
    try {
      if (turns.length) sessionStorage.setItem(STORE_KEY, JSON.stringify({ h: turns }));
      else sessionStorage.removeItem(STORE_KEY);
    } catch (e) { /* 저장소가 막힌 브라우저 — 이 페이지에서만 이어진다 */ }
  }

  // ---- 글자 → 안전한 DOM (링크는 사이트 주소 · 지원 메일만) ----
  var URL_RE = /https?:\/\/[^\s<>"'　]+|support@shouarchive\.beakbig\.com/g;
  var TRAIL_RE = /[.,;:!?)\]}。、，！？）」』]+$/;

  function addText(parent, text) {
    if (text) parent.appendChild(document.createTextNode(text));
  }

  function renderPlain(el, text) {
    var last = 0;
    var m;
    URL_RE.lastIndex = 0;
    while ((m = URL_RE.exec(text)) !== null) {
      var raw = m[0];
      var trail = '';
      var t = TRAIL_RE.exec(raw);
      if (t) { trail = t[0]; raw = raw.slice(0, raw.length - trail.length); }
      var href = null;
      if (raw === SUPPORT_MAIL) {
        href = 'mailto:' + SUPPORT_MAIL;
      } else {
        try {
          var u = new URL(raw);
          if (u.protocol === 'https:' && LINK_HOSTS.indexOf(u.hostname) !== -1) href = u.href;
        } catch (e) { /* 주소가 아님 — 글자로 둔다 */ }
      }
      addText(el, text.slice(last, m.index));
      if (href) {
        var a = document.createElement('a');
        a.href = href;
        a.rel = 'noopener';
        a.textContent = raw;
        el.appendChild(a);
      } else {
        addText(el, raw);
      }
      addText(el, trail);
      last = m.index + m[0].length;
    }
    addText(el, text.slice(last));
  }

  // 앱 화면 열기 링크 — 「[이름](shouarchive://open/경로)」. 앱 안(/ask 에 올바른 app 쿼리)에서만 누를 수 있고, 그 밖에서는 이름만 글자로 보인다.
  var SCREEN_RE = /\[([^\]\n]{1,160})\]\((shouarchive:\/\/open\/[^)\s]{1,80})\)/g;
  var linkTable = null; // 경로 → {언어: 링크 글자} — 앱 모드 /ask 에서만 불러온다
  var SCREEN_PATH_RE = /^[a-z]+(\/[a-z0-9-]+){0,2}$/;

  function render(el, text) {
    el.textContent = '';
    var last = 0;
    var m;
    SCREEN_RE.lastIndex = 0;
    while ((m = SCREEN_RE.exec(text)) !== null) {
      renderPlain(el, text.slice(last, m.index));
      var path = m[2].slice('shouarchive://open/'.length);
      var label = linkTable && Object.prototype.hasOwnProperty.call(linkTable, path) ? linkTable[path][lang] || linkTable[path].en : '';
      if (FULL && appVersion && SCREEN_PATH_RE.test(path) && label) { // 글자는 표(assets/app-links.json)에서 — 모델이 쓴 글자는 버린다
        var a = document.createElement('a');
        a.href = 'shouarchive://open/' + path;
        a.className = 'chat-screen-link';
        a.textContent = label;
        el.appendChild(a);
      } else {
        addText(el, m[1]);
      }
      last = m.index + m[0].length;
    }
    renderPlain(el, text.slice(last));
  }

  function make(tag, className, text) {
    var e = document.createElement(tag);
    if (className) e.className = className;
    if (text) e.textContent = text;
    return e;
  }

  function bubble(role, text) {
    var wrap = make('div', 'chat-msg chat-' + role);
    wrap.appendChild(make('span', 'chat-who', role === 'user' ? S.you : S.bot));
    var body = make('div', 'chat-text');
    render(body, text);
    wrap.appendChild(body);
    log.appendChild(wrap);
    scrollDown();
    return body;
  }

  function scrollDown() {
    var box = log.parentNode; // .chat-body
    box.scrollTop = box.scrollHeight;
  }

  function setStatus(text) {
    status.textContent = text || '';
    status.hidden = !text;
  }

  // ---- Turnstile (보이지 않는 확인 · 요청마다 새 토큰) ----
  var tsLoading = null;
  var tsWidget = null;
  var tsPending = null;

  function loadTurnstile() {
    if (window.turnstile) return Promise.resolve();
    if (tsLoading) return tsLoading;
    tsLoading = new Promise(function (resolve, reject) {
      var s = document.createElement('script');
      s.src = TURNSTILE_SRC;
      s.async = true;
      s.onload = function () { resolve(); };
      s.onerror = function () { tsLoading = null; reject(new Error('turnstile_load')); };
      document.head.appendChild(s);
    });
    return tsLoading;
  }

  function settle(ok, value) {
    var p = tsPending;
    tsPending = null;
    if (p) { clearTimeout(p.timer); if (ok) p.resolve(value); else p.reject(new Error(value)); }
  }

  function getToken() {
    return loadTurnstile().then(function () {
      return new Promise(function (resolve, reject) {
        tsPending = { resolve: resolve, reject: reject, timer: setTimeout(function () { settle(false, 'turnstile_timeout'); }, 30000) };
        if (tsWidget === null) {
          tsWidget = window.turnstile.render(tsBox, {
            sitekey: sitekey,
            execution: 'execute',
            appearance: 'interaction-only',
            callback: function (token) { settle(true, token); },
            'error-callback': function () { settle(false, 'turnstile_error'); },
            'expired-callback': function () { /* 쓰기 전에 만료 — 다음 요청에서 새로 받는다 */ }
          });
        } else {
          window.turnstile.reset(tsWidget);
        }
        window.turnstile.execute(tsWidget);
      });
    });
  }

  // ---- 보내기 ----
  function failure(code) {
    var key = S[code] ? code : 'error';
    if (code === 'too_many_turns') key = 'too_long';
    return S[key];
  }

  function userTurns() {
    return turns.filter(function (m) { return m.role === 'user'; }).length;
  }

  function limitReached() {
    freshButton.hidden = false;
    input.disabled = true;
    sendButton.disabled = true;
  }

  function resetChat() {
    turns = [];
    saveTurns();
    log.textContent = '';
    setStatus('');
    input.value = '';
    input.disabled = false;
    sendButton.disabled = false;
    freshButton.hidden = true;
    if (window.turnstile || tsLoading) input.focus(); else panel.focus();
  }

  function readStream(response, target) {
    var reader = response.body.getReader();
    var decoder = new TextDecoder();
    var buffer = '';
    var text = '';
    var result = { text: '', error: null };

    function handle(block) {
      var line = block.split('\n').filter(function (l) { return l.indexOf('data: ') === 0; })[0];
      if (!line) return;
      var data;
      try { data = JSON.parse(line.slice(6)); } catch (e) { return; }
      if (typeof data.t === 'string') { text += data.t; render(target, text); scrollDown(); }
      else if (data.error) result.error = data.error;
    }

    function pump() {
      return reader.read().then(function (r) {
        if (r.done) {
          if (buffer) handle(buffer);
          result.text = text;
          return result;
        }
        buffer += decoder.decode(r.value, { stream: true });
        var parts = buffer.split('\n\n');
        buffer = parts.pop();
        parts.forEach(handle);
        return pump();
      });
    }
    return pump();
  }

  function submit() {
    var question = input.value.trim();
    if (busy || !question) return;
    if (question.length > MAX_CHARS) question = question.slice(0, MAX_CHARS);
    busy = true;
    sendButton.disabled = true;
    input.value = '';
    turns.push({ role: 'user', content: question });
    bubble('user', question);
    var target = bubble('assistant', '');
    setStatus(S.thinking);

    function fail(code) {
      turns.pop(); // 못 받은 질문은 대화에서 뺀다
      var msg = failure(code);
      if (!target.textContent) target.parentNode.parentNode.removeChild(target.parentNode);
      var note = bubble('assistant', msg);
      note.parentNode.classList.add('chat-error');
      if (code === 'too_long' || code === 'too_many_turns') {
        freshButton.hidden = false;
        input.disabled = true;
      } else {
        input.value = question;
      }
      busy = false;
      sendButton.disabled = input.disabled;
      setStatus('');
    }

    getToken().then(function (token) {
      return fetch('/api/chat', {
        method: 'POST',
        credentials: 'omit',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify(appVersion ? { messages: turns, turnstileToken: token, lang: lang, app_version: appVersion } : { messages: turns, turnstileToken: token, lang: lang })
      });
    }).then(function (response) {
      var type = response.headers.get('content-type') || '';
      if (!response.ok || type.indexOf('text/event-stream') === -1) {
        return response.json().then(function (j) { throw new Error(j && j.error ? j.error : 'error'); }, function () { throw new Error('error'); });
      }
      return readStream(response, target).then(function (result) {
        if (result.error) {
          if (result.text) { turns.push({ role: 'assistant', content: result.text }); }
          throw new Error(result.error);
        }
        turns.push({ role: 'assistant', content: result.text });
        saveTurns(); // 답을 다 받은 뒤에만 — 질문만 남은 채 저장되지 않게
        freshButton.hidden = false;
        busy = false;
        setStatus('');
        if (userTurns() >= MAX_USER_TURNS) {
          limitReached();
          bubble('assistant', S.too_long).parentNode.classList.add('chat-error');
        } else {
          sendButton.disabled = false;
          input.focus();
        }
      });
    }).catch(function (e) {
      var code = e && e.message ? e.message : 'error';
      // 도중에 끊긴 답은 그대로 보여 주되 질문은 대화에 남기지 않는다
      if (turns.length && turns[turns.length - 1].role === 'assistant') turns.pop();
      fail(code === 'Failed to fetch' ? 'error' : code);
    });
  }

  // ---- 대화 창 (처음 열 때 만든다) ----
  function ensurePanel() {
    if (panel) return;
    panel = make('div', 'chat-panel');
    panel.id = 'chat-panel';
    panel.setAttribute('role', FULL ? 'region' : 'dialog');
    panel.setAttribute('aria-labelledby', 'chat-title');
    panel.tabIndex = -1;
    panel.hidden = true;

    var head = make('div', 'chat-head');
    var title = make('h2', 'chat-title', S.bot);
    title.id = 'chat-title';
    freshButton = make('button', 'chat-head-btn', S.fresh);
    freshButton.type = 'button';
    freshButton.hidden = true;
    freshButton.addEventListener('click', resetChat);
    var closeButton = make('button', 'chat-head-btn chat-close');
    closeButton.type = 'button';
    closeButton.setAttribute('aria-label', S.close);
    closeButton.appendChild(icon('M6 6l12 12M18 6L6 18'));
    closeButton.addEventListener('click', closePanel);
    head.appendChild(title);
    head.appendChild(freshButton);
    if (!FULL) head.appendChild(closeButton);

    var body = make('div', 'chat-body');
    body.appendChild(make('p', 'chat-intro', S.intro));
    log = make('div', 'chat-log');
    log.setAttribute('role', 'log');
    log.setAttribute('aria-live', 'polite');
    body.appendChild(log);

    var foot = make('div', 'chat-foot');
    foot.appendChild(make('p', 'chat-note', S.note));
    if (FULL && appVersion) { // 앱 안(올바른 app 쿼리)에서만 — 처음 쓰는 사람을 위한 고정 질문
      startButton = make('button', 'chat-start', S.start);
      startButton.type = 'button';
      startButton.addEventListener('click', function () {
        if (busy || input.disabled) return;
        input.value = S.startQ;
        submit();
      });
      foot.appendChild(startButton);
    }
    form = make('form', 'chat-form');
    form.noValidate = true;
    var label = make('label', 'visually-hidden', S.question);
    label.setAttribute('for', 'chat-input');
    input = make('textarea');
    input.id = 'chat-input';
    input.rows = 2;
    input.maxLength = MAX_CHARS;
    input.placeholder = S.placeholder;
    input.autocomplete = 'off';
    sendButton = make('button', 'chat-send', S.send);
    sendButton.type = 'submit';
    tsBox = make('div', 'chat-turnstile');
    form.appendChild(label);
    form.appendChild(input);
    form.appendChild(sendButton);
    form.appendChild(tsBox);
    status = make('p', 'chat-status');
    status.setAttribute('role', 'status');
    status.hidden = true;
    var fallback = make('p', 'chat-fallback');
    render(fallback, S.fallback);
    foot.appendChild(form);
    foot.appendChild(status);
    foot.appendChild(fallback);

    panel.appendChild(head);
    panel.appendChild(body);
    panel.appendChild(foot);
    document.body.appendChild(panel);
    if (launcher) launcher.setAttribute('aria-controls', 'chat-panel');

    input.addEventListener('focus', function () { loadTurnstile().catch(function () {}); }, { once: true });
    form.addEventListener('submit', function (e) { e.preventDefault(); submit(); });
    input.addEventListener('keydown', function (e) {
      if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); submit(); }
    });

    // 이어받은 대화 그리기
    turns.forEach(function (m) { bubble(m.role, m.content); });
    if (turns.length) freshButton.hidden = false;
    if (userTurns() >= MAX_USER_TURNS) limitReached();
  }

  function setExpanded(open) {
    launcher.setAttribute('aria-expanded', open ? 'true' : 'false');
    var buttons = document.querySelectorAll('[data-chat-open]');
    for (var k = 0; k < buttons.length; k++) buttons[k].setAttribute('aria-expanded', open ? 'true' : 'false');
  }

  function onKey(e) {
    if (e.key === 'Escape' && panel && !panel.hidden) { e.preventDefault(); closePanel(); }
  }

  function openPanel(from) {
    ensurePanel();
    opener = from || launcher;
    panel.hidden = false;
    setExpanded(true);
    document.addEventListener('keydown', onKey);
    scrollDown();
    panel.focus({ preventScroll: true }); // 질문 칸이 아니라 창에 — Turnstile 은 질문 칸을 누를 때 불러온다
  }

  function closePanel() {
    if (!panel || panel.hidden) return;
    panel.hidden = true;
    setExpanded(false);
    document.removeEventListener('keydown', onKey);
    var back = opener && opener.offsetParent !== null ? opener : launcher;
    back.focus();
  }

  function toggle(from) {
    if (panel && !panel.hidden) closePanel(); else openPanel(from);
  }

  function icon(path) {
    var ns = 'http://www.w3.org/2000/svg';
    var svg = document.createElementNS(ns, 'svg');
    svg.setAttribute('viewBox', '0 0 24 24');
    svg.setAttribute('fill', 'none');
    svg.setAttribute('stroke', 'currentColor');
    svg.setAttribute('stroke-width', '2');
    svg.setAttribute('stroke-linecap', 'round');
    svg.setAttribute('stroke-linejoin', 'round');
    svg.setAttribute('aria-hidden', 'true');
    var p = document.createElementNS(ns, 'path');
    p.setAttribute('d', path);
    svg.appendChild(p);
    return svg;
  }

  if (FULL) {
    var start = function () {
      ensurePanel();
      panel.classList.add('chat-full');
      panel.hidden = false;
      document.title = S.bot;
      scrollDown();
    };
    if (!appVersion) { start(); return; }
    fetch('/assets/app-links.json', { credentials: 'omit' }).then(function (r) { return r.ok ? r.json() : null; }).then(function (t) {
      if (!t || typeof t !== 'object') return;
      var clean = {};
      Object.keys(t).forEach(function (k) {
        if (SCREEN_PATH_RE.test(k) && t[k] && typeof t[k] === 'object') clean[k] = t[k];
      });
      linkTable = clean;
    }).catch(function () { /* 표를 못 받으면 링크 없이 글자만 */ }).then(start);
    return;
  }

  // ---- 오른쪽 아래 버튼 (배치가 fixed 라 페이지 레이아웃은 움직이지 않는다) ----
  var launcher = make('button', 'chat-launcher');
  launcher.type = 'button';
  launcher.setAttribute('aria-haspopup', 'dialog');
  launcher.setAttribute('aria-expanded', 'false');
  launcher.setAttribute('aria-label', S.ask);
  launcher.appendChild(icon('M4 5h16a1 1 0 0 1 1 1v9a1 1 0 0 1-1 1h-7l-4 4v-4H4a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1z'));
  launcher.appendChild(make('span', '', S.bot));
  launcher.addEventListener('click', function () { toggle(launcher); });
  document.body.appendChild(launcher);

  // 지원 페이지의 「물어보기」 칸 — 같은 창을 연다
  var cta = document.getElementById('ask');
  if (cta) cta.hidden = false;
  var ctaButtons = document.querySelectorAll('[data-chat-open]');
  for (var k = 0; k < ctaButtons.length; k++) {
    (function (button) { button.addEventListener('click', function () { toggle(button); }); })(ctaButtons[k]);
  }

  if (location.hash === '#chat') openPanel(launcher);
  window.addEventListener('hashchange', function () { if (location.hash === '#chat') openPanel(launcher); });
})();
