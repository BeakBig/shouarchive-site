/*
 * 지원 페이지 「물어보기」 챗봇 (2026-12-09) — 6개 언어 support 페이지가 같은 파일을 쓴다.
 *
 *  - 대화는 이 페이지의 메모리(history 배열)에만 둔다. localStorage · 쿠키 · sessionStorage 를 쓰지 않는다 — 새로고침하면 사라진다.
 *  - 모델이 보낸 글은 textContent 로만 넣는다(innerHTML 없음). 링크는 사이트 주소 · 지원 메일만 <a> 로 만든다.
 *  - Turnstile(보이지 않는 확인) 스크립트는 방문자가 입력 칸을 눌러 보거나 보낼 때 처음 불러온다. 요청마다 새 토큰을 받는다(한 번만 쓰는 토큰).
 *  - 섹션은 HTML 에서 hidden 이고, data-chat-sitekey 가 채워진 사이트(= 챗봇을 켠 배포)에서만 이 파일이 보여 준다.
 *    운영 HTML 은 sitekey 가 비어 있어 계속 숨겨져 있다 (tools/deploy-sandbox.py 가 sandbox 판에만 채운다).
 *  - 서버: POST /api/chat → SSE(data: {"t":"글자"} … {"done":true} 또는 {"error":"코드"}). src/index.ts
 */
(function () {
  'use strict';

  var root = document.getElementById('ask');
  if (!root) return;
  var sitekey = root.getAttribute('data-chat-sitekey') || '';
  if (!sitekey) return; // 챗봇이 켜지지 않은 배포 — 계속 숨김
  root.hidden = false;

  var SUPPORT_MAIL = 'support@shouarchive.beakbig.com';
  var LINK_HOSTS = ['shouarchive.beakbig.com', 'shouarchive-sandbox.beakbig.com'];
  var MAX_USER_TURNS = 10;
  var MAX_CHARS = 1000;
  var TURNSTILE_SRC = 'https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit';

  var lang = (document.documentElement.lang || 'en');
  var T = {
    ko: { thinking: '답을 찾는 중…', fresh: '새 대화', you: '나', bot: 'AI',
      chat_unavailable: '지금은 물어보기를 쓸 수 없어요. 아래 이메일로 문의해 주세요.',
      chat_limit_reached: '오늘은 질문이 많아 더 받지 못해요. 아래 이메일로 문의해 주세요.',
      turnstile_failed: '확인에 실패했어요. 페이지를 새로고침한 뒤 다시 시도해 주세요.',
      slow_down: '질문을 너무 빨리 보내고 있어요. 잠시 후 다시 보내 주세요.',
      too_long: '대화가 길어졌어요. 「새 대화」를 눌러 다시 시작해 주세요.',
      refused: '이 질문에는 답할 수 없어요. 다른 질문을 해 주세요.',
      busy: '지금 요청이 몰려 있어요. 잠시 뒤에 다시 시도해 주세요.',
      error: '답을 가져오지 못했어요. 잠시 뒤에 다시 시도하거나 이메일로 문의해 주세요.' },
    en: { thinking: 'Looking for an answer…', fresh: 'New chat', you: 'You', bot: 'AI',
      chat_unavailable: 'Ask is unavailable right now. Please email us below.',
      chat_limit_reached: 'We have reached today’s question limit. Please email us below.',
      turnstile_failed: 'The check failed. Reload the page and try again.',
      slow_down: 'You’re sending questions too fast. Please wait a moment and try again.',
      too_long: 'This conversation got long. Press “New chat” to start over.',
      refused: 'I can’t answer that one. Please ask something else.',
      busy: 'Lots of requests right now. Please try again in a moment.',
      error: 'Couldn’t get an answer. Try again shortly or email us.' },
    ja: { thinking: '回答を探しています…', fresh: '新しい会話', you: 'あなた', bot: 'AI',
      chat_unavailable: '現在この機能は使えません。下のメールでお問い合わせください。',
      chat_limit_reached: '本日の質問の受付上限に達しました。下のメールでお問い合わせください。',
      turnstile_failed: '確認に失敗しました。ページを再読み込みしてもう一度お試しください。',
      slow_down: '質問の送信が速すぎます。しばらくしてからもう一度お送りください。',
      too_long: '会話が長くなりました。「新しい会話」を押して最初からやり直してください。',
      refused: 'この質問にはお答えできません。別の質問をお試しください。',
      busy: 'ただいま混み合っています。しばらくしてからお試しください。',
      error: '回答を取得できませんでした。しばらくしてからお試しいただくか、メールでお問い合わせください。' },
    'zh-Hans': { thinking: '正在查找答案…', fresh: '新对话', you: '你', bot: 'AI',
      chat_unavailable: '提问功能暂时不可用，请通过下方邮箱联系我们。',
      chat_limit_reached: '今天的提问次数已达上限，请通过下方邮箱联系我们。',
      turnstile_failed: '验证失败，请刷新页面后重试。',
      slow_down: '提问太频繁了，请稍等片刻再发送。',
      too_long: '对话太长了，请点击“新对话”重新开始。',
      refused: '这个问题我无法回答，请换一个问题。',
      busy: '当前请求较多，请稍后再试。',
      error: '没能获取答案，请稍后重试或发邮件联系我们。' },
    'zh-Hant': { thinking: '正在尋找答案…', fresh: '新對話', you: '你', bot: 'AI',
      chat_unavailable: '提問功能暫時無法使用，請透過下方信箱聯絡我們。',
      chat_limit_reached: '今天的提問次數已達上限，請透過下方信箱聯絡我們。',
      turnstile_failed: '驗證失敗，請重新整理頁面後再試。',
      slow_down: '提問太頻繁了，請稍候片刻再送出。',
      too_long: '對話太長了，請按「新對話」重新開始。',
      refused: '這個問題我無法回答，請換一個問題。',
      busy: '目前請求較多，請稍後再試。',
      error: '沒能取得答案，請稍後再試或寄信聯絡我們。' },
    es: { thinking: 'Buscando la respuesta…', fresh: 'Nueva conversación', you: 'Tú', bot: 'IA',
      chat_unavailable: 'Preguntar no está disponible ahora. Escríbenos al correo de abajo.',
      chat_limit_reached: 'Hoy se alcanzó el límite de preguntas. Escríbenos al correo de abajo.',
      turnstile_failed: 'La verificación falló. Recarga la página e inténtalo de nuevo.',
      slow_down: 'Estás enviando preguntas demasiado rápido. Espera un momento y vuelve a intentarlo.',
      too_long: 'La conversación se alargó. Pulsa «Nueva conversación» para empezar de nuevo.',
      refused: 'No puedo responder a eso. Haz otra pregunta.',
      busy: 'Hay muchas solicitudes ahora. Inténtalo de nuevo en un momento.',
      error: 'No se pudo obtener una respuesta. Inténtalo de nuevo o escríbenos.' }
  };
  var S = T[lang] || T.en;

  var log = root.querySelector('.chat-log');
  var form = root.querySelector('.chat-form');
  var input = root.querySelector('textarea');
  var sendButton = root.querySelector('button[type="submit"]');
  var status = root.querySelector('.chat-status');
  var tsBox = root.querySelector('.chat-turnstile');

  var history = []; // [{role, content}] — 이 페이지의 메모리에만
  var busy = false;

  // ---- 글자 → 안전한 DOM (링크는 사이트 주소 · 지원 메일만) ----
  var URL_RE = /https?:\/\/[^\s<>"'　]+|support@shouarchive\.beakbig\.com/g;
  var TRAIL_RE = /[.,;:!?)\]}。、，！？）」』]+$/;

  function addText(parent, text) {
    if (text) parent.appendChild(document.createTextNode(text));
  }

  function render(el, text) {
    el.textContent = '';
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

  function bubble(role, text) {
    var wrap = document.createElement('div');
    wrap.className = 'chat-msg chat-' + role;
    var who = document.createElement('span');
    who.className = 'chat-who';
    who.textContent = role === 'user' ? S.you : S.bot;
    var body = document.createElement('div');
    body.className = 'chat-text';
    render(body, text);
    wrap.appendChild(who);
    wrap.appendChild(body);
    log.appendChild(wrap);
    log.scrollTop = log.scrollHeight;
    return body;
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

  input.addEventListener('focus', function () { loadTurnstile().catch(function () {}); }, { once: true });

  // ---- 보내기 ----
  function failure(code) {
    var key = S[code] ? code : 'error';
    if (code === 'too_many_turns') key = 'too_long';
    return S[key];
  }

  function userTurns() {
    return history.filter(function (m) { return m.role === 'user'; }).length;
  }

  function resetChat() {
    history = [];
    log.textContent = '';
    setStatus('');
    input.value = '';
    input.disabled = false;
    sendButton.disabled = false;
    freshButton.hidden = true;
    input.focus();
  }

  var freshButton = document.createElement('button');
  freshButton.type = 'button';
  freshButton.className = 'btn outline chat-fresh';
  freshButton.textContent = S.fresh;
  freshButton.hidden = true;
  freshButton.addEventListener('click', resetChat);
  form.appendChild(freshButton);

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
      if (typeof data.t === 'string') { text += data.t; render(target, text); log.scrollTop = log.scrollHeight; }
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
    history.push({ role: 'user', content: question });
    bubble('user', question);
    var target = bubble('assistant', '');
    setStatus(S.thinking);

    function fail(code) {
      history.pop(); // 못 받은 질문은 대화에서 뺀다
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
        body: JSON.stringify({ messages: history, turnstileToken: token, lang: lang })
      });
    }).then(function (response) {
      var type = response.headers.get('content-type') || '';
      if (!response.ok || type.indexOf('text/event-stream') === -1) {
        return response.json().then(function (j) { throw new Error(j && j.error ? j.error : 'error'); }, function () { throw new Error('error'); });
      }
      return readStream(response, target).then(function (result) {
        if (result.error) {
          if (result.text) { history.push({ role: 'assistant', content: result.text }); }
          throw new Error(result.error);
        }
        history.push({ role: 'assistant', content: result.text });
        busy = false;
        setStatus('');
        if (userTurns() >= MAX_USER_TURNS) {
          freshButton.hidden = false;
          input.disabled = true;
          sendButton.disabled = true;
          bubble('assistant', S.too_long).parentNode.classList.add('chat-error');
        } else {
          sendButton.disabled = false;
          input.focus();
        }
      });
    }).catch(function (e) {
      var code = e && e.message ? e.message : 'error';
      // 도중에 끊긴 답은 그대로 보여 주되 질문은 대화에 남기지 않는다
      if (history.length && history[history.length - 1].role === 'assistant') history.pop();
      fail(code === 'Failed to fetch' ? 'error' : code);
    });
  }

  form.addEventListener('submit', function (e) { e.preventDefault(); submit(); });
  input.addEventListener('keydown', function (e) {
    if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); submit(); }
  });
})();
