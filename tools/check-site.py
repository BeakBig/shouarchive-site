#!/usr/bin/env python3
"""사이트를 훑어보는 점검 스크립트. 페이지를 고친 뒤 실행하세요.

```bash
python3 tools/check-site.py         # 배포용 — 공개하면 안 되는 것이 남아 있으면 실패
python3 tools/check-site.py --dev   # 개발 중 — 그것들은 경고로만 알린다 (공개 전에 채울 값이 아직 없을 때)
```

확인하는 것
  1. 6개 언어 × 12개 페이지가 모두 있는가 (+ 루트 404.html)
  2. 한국어 원본과 구조가 같은가 — 태그 순서, 속성 이름, 값이 그대로여야 하는 속성
     (href · src · id · class · data-* · hidden 등. canonical 의 href 는 언어마다 다르므로 비교하지 않음)
  3. 번역이 밀리지 않았는가 — 남은 한글, 그리고 언어마다 함께 있으면 안 되는 문자 체계
     (언어 전환 메뉴 · 언어 이름은 제외)
  4. data-price 키가 pricing.json 에 있는가, 값이 없는(null) 자리에 숫자가 그대로 남아 있지 않은가
     (예상해 둔 금액이 페이지에 노출되지 않게 하는 검사 — commercial.* 는 「미정」 문장이어야 하고,
     seller.* 같은 다른 키는 [대표자] 처럼 숫자 없는 자리 표시면 됩니다)
     그리고 checkout.html 의 Paddle 설정(#paddle-config)이 pricing.json 과 같은가, 끝난 얼리버드가 남아 있지 않은가
  5. 내부 링크가 실제 파일을 가리키는가 — 링크는 확장자 없이 쓴다(`pricing` → pricing.html, `./` · `en/` → index.html).
     `.html` 로 끝나는 사이트 안 링크는 문제로 잡습니다. 현재 페이지 링크(aria-current)가 자기 자신을 가리키는가
  6. CSS 에 [hidden] 을 강제하는 규칙이 있는가 — .btn 처럼 display 를 정하는 요소에 달린
     hidden 이 동작하려면 !important 가 필요합니다
  7. 25 MiB 를 넘는 파일이 없는가 (Workers 정적 파일 한도 · README 「주의」 절)
  8. 인라인 <script> 가 없는가 — 루트 _headers 의 CSP(script-src 'self')가 막습니다. 스크립트는 assets/ 파일로만
  9. 루트 _headers · 404.html 이 있고 .assetsignore 가 _headers 를 빼지 않는가

공개하면 안 되는 것 (기본은 문제 · 종료 코드 1, `--dev` 면 경고)
  - 채우지 않은 자리 표시(class="placeholder" — 「[공개일]」 등)가 페이지에 남아 있다
  - 운영(production) 영구 라이선스 가격 id 가 비었거나 잘못됐다 — 영구 라이선스를 살 수 없다

경고(종료 코드를 바꾸지 않음)
  - pricing.json 의 paddle.environment 가 sandbox 이거나 client_token 이 test_ 로 시작하면 — 공개 결제 페이지가
    샌드박스라는 뜻. 출시 전에 production 토큰으로 바꾸고 서버의 샌드박스 라이선스 · 결제 · Mac 기록을 정리할 것
    (README 「출시 체크리스트」).

문제는 모두 모아서 마지막에 한 번에 보고합니다. 코드 1 이 나오면 문제가 있다는 뜻입니다.
"""
import json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LANGS = ['ko', 'en', 'ja', 'zh-Hans', 'zh-Hant', 'es']
PAGES = ['index.html', 'pricing.html', 'download.html', 'support.html', 'privacy.html', 'terms.html', 'refund.html', 'changelog.html', 'checkout.html',
         'activate.html', 'license.html', 'rotate.html', 'erase.html', 'billing.html']
# ShouBill 챗봇(assets/chat.js)이 뜨는 페이지 — tools/localize-nav.py 의 CHAT_PAGES 와 같아야 한다. 뺀 페이지(결제 흐름 checkout · billing · activate, 키 · 개인정보 흐름 license · rotate · erase)와 404 에는 없어야 한다.
CHAT_PAGES = ['index.html', 'pricing.html', 'download.html', 'support.html', 'privacy.html', 'terms.html', 'refund.html', 'changelog.html']
CHAT_MAX_BYTES = 56 * 1024  # chat.js 는 작게 — 56 KiB 를 넘으면 막는다(2026-12-16 동의 카드 문구 6개 언어를 넣으며 40 → 56 KiB)
ROOT_ONLY = ['404.html']  # 언어판이 없는 루트 페이지 — 링크 · 인라인 스크립트만 본다
MAX_BYTES = 25 * 1024 * 1024  # Workers 정적 파일 한도
KEEP_VALUE = {'href', 'src', 'id', 'class', 'data-price', 'data-src', 'data-live-hide', 'data-live-show', 'data-if', 'data-page'}
TAG_RE = re.compile(r'<([a-z0-9]+)((?:\s+[a-z0-9-]+(?:="[^"]*")?)*)\s*/?>')
ATTR_RE = re.compile(r'([a-z0-9-]+)(?:="([^"]*)")?')
HANGUL_RE = re.compile(r'[가-힣ㄱ-ㆎ]')
KANA_RE = re.compile(r'[぀-ヿ]')
HAN_RE = re.compile(r'[一-鿿㐀-䶿]')
MIXED_OK = {  # 언어마다 허용하지 않는 문자 체계 — 한자를 쓰는 언어가 두 개라 언어별로 지정
  'ko': (KANA_RE, HAN_RE),
  'en': (HANGUL_RE, KANA_RE, HAN_RE),
  'es': (HANGUL_RE, KANA_RE, HAN_RE),
  'ja': (HANGUL_RE,),
  'zh-Hans': (HANGUL_RE, KANA_RE),
  'zh-Hant': (HANGUL_RE, KANA_RE),
}
LANG_NAMES = ['한국어', 'English', '日本語', '简体中文', '繁體中文', 'Español', 'Korean', 'Chinese', 'Japonese', 'Spanish', '한국어']

DEV = '--dev' in sys.argv[1:]  # 개발 중 확인 — 공개 전에 채울 값은 경고로만
if set(sys.argv[1:]) - {'--dev'}:
    sys.exit('쓰는 법: python3 tools/check-site.py [--dev]')

problems = []
warnings = []

def report(kind, path, detail):
    problems.append(f'[{kind}] {os.path.relpath(path, ROOT) if os.path.isabs(path) else path} — {detail}')

def warn(kind, path, detail):
    warnings.append(f'[{kind}] {path} — {detail}')

def report_release(kind, path, detail):
    """공개하면 안 되는 것 — 배포용 확인에서는 문제, --dev 에서는 경고"""
    (warn if DEV else report)(kind, path, detail)

def path_for(lang, page):
    return os.path.join(ROOT, page if lang == 'ko' else f'{lang}/{page}')

def skeleton(html):
    """(태그 이름, 값이 그대로여야 하는 속성들의 쌍) 목록 — 번역과 무관한 구조만 뽑는다.

    언어 폴더의 `../` · `./` 접두사는 지웁니다(한국어 원본과 같은 값으로 맞추기 위함).
    canonical 의 href 는 언어마다 다른 절대 주소라 값을 비교하지 않습니다."""
    html = re.sub(r'<!--.*?-->', '', html, flags=re.S)
    out = []
    for tag, attrs in TAG_RE.findall(html):
        pairs = []
        canonical = 'rel="canonical"' in attrs
        for name, value in ATTR_RE.findall(attrs):
            if name == 'hidden':
                pairs.append(('hidden', ''))
            elif name in KEEP_VALUE:
                if name == 'href' and canonical:
                    pairs.append((name, 'CANONICAL'))
                    continue
                value = re.sub(r'^(\.\./|\./)', '', value or '')
                value = re.sub(r'^(assets/screenshots)/[^/]+/', r'\1LANG/', value)  # 스크린샷 폴더는 언어마다 다름
                if value.startswith('mailto:'):  # 제목(subject)은 언어마다 다를 수 있음
                    value = value.split('?')[0]
                pairs.append((name, value))
        out.append((tag, tuple(pairs)))
    return out

def resolve_local(p, href):
    """사이트 안 상대 링크가 가리키는 실제 파일. 확장자 없는 주소를 Cloudflare 와 같은 규칙으로 푼다 —
    `pricing` → pricing.html, `./` · `en/` · `` → 그 폴더의 index.html. 없으면 None."""
    path = href.split('#')[0].split('?')[0]  # ?plan=monthly 같은 쿼리는 같은 파일
    base = os.path.dirname(p)
    if path in ('', '.', './') or path.endswith('/'):
        target = os.path.normpath(os.path.join(base, path, 'index.html'))
        return target if os.path.exists(target) else None
    target = os.path.normpath(os.path.join(base, path))
    if os.path.isdir(target):
        target = os.path.join(target, 'index.html')
    for candidate in (target, target + '.html'):
        if os.path.isfile(candidate):
            return candidate
    return None

def visible_text(html):
    """번역이 필요 없는 부분(언어 선택 목록 · 「한국어」 라는 언어 이름)을 뺀 눈에 보이는 글자."""
    html = re.sub(r'<span class="footer-langs">.*?</span>', '', html, flags=re.S)
    html = re.sub(r'<select[^>]*>.*?</select>', '', html, flags=re.S)
    return re.sub(r'<[^>]+>', ' ', html).replace('한국어', '')  # 언어 목록에는 원래 한국어가 들어 있음

def check_structure(lang, page):
    p = path_for(lang, page)
    ko = skeleton(open(path_for('ko', page), encoding='utf-8').read())
    other = skeleton(open(p, encoding='utf-8').read())
    shown = 0
    if len(ko) != len(other):
        report('구조', p, f'태그 수가 다릅니다 (한국어 {len(ko)} vs 여기 {len(other)})')
    for i, (a, b) in enumerate(zip(ko, other)):
        if a != b and shown < 5:
            report('구조', p, f'{i+1}번째 태그 — 한국어 {a} vs 여기 {b}')
            shown += 1

def check_hangul(lang, page):
    found = sorted(set(HANGUL_RE.findall(visible_text(open(path_for(lang, page), encoding='utf-8').read()))))
    if found:
        report('번역', path_for(lang, page), f'번역되지 않은 한글이 남았습니다: {"".join(found)[:40]}')

def check_links(p):
    """사이트 안 링크가 실제 파일을 가리키는가. 사이트 안 .html 링크는 확장자 없는 주소로 바꿔야 한다
    (Cloudflare 가 .html 주소를 307 로 돌리고, canonical · hreflang 도 확장자가 없다)."""
    html = open(p, encoding='utf-8').read()
    for href in sorted(set(re.findall(r'(?<![\w-])(?:href|src)="([^"]+)"', html))):
        if href.startswith(('http://', 'https://', 'mailto:', 'tel:', '#', 'data:')):
            continue
        if href.split('#')[0].endswith('.html'):
            report('링크', p, f'사이트 안 링크는 확장자 없이 씁니다 (.html 을 떼세요): {href}')
            continue
        if resolve_local(p, href) is None:
            report('링크', p, f'대상이 없습니다: {href}')
    for href in sorted(set(re.findall(r'<option value="([^"]+)"', html))):
        if resolve_local(p, href) is None:
            report('링크', p, f'언어 선택 대상이 없습니다: {href}')

def check_current_page(lang, page):
    """aria-current="page" 링크는 자기 자신을 가리켜야 한다 (../ 로 잘못 가면 한국어판으로 튄다)."""
    p = path_for(lang, page)
    for href in re.findall(r'<a href="([^"]+)" aria-current="page"', open(p, encoding='utf-8').read()):
        if href.startswith(('http', 'mailto:', '#')):
            continue
        target = resolve_local(p, href)
        if target is None or os.path.normpath(target) != os.path.normpath(p):
            report('현재 페이지', p, f'aria-current 링크가 다른 파일을 가리킵니다: {href}')

def check_inline_script(p):
    """인라인 <script>…</script> 는 _headers 의 CSP(script-src 'self')가 막는다 — src 가 있는 것만 허용."""
    html = re.sub(r'<!--.*?-->', '', open(p, encoding='utf-8').read(), flags=re.S)
    for m in re.finditer(r'<script\b([^>]*)>', html):
        if not re.search(r'\bsrc="', m.group(1)):
            report('CSP', p, '인라인 <script> 가 있습니다 — assets/ 의 파일로 빼세요 (_headers 의 script-src 가 막습니다)')
            break

def check_canonical(lang, page):
    """canonical 이 확장자 없는 절대 주소인가 — localize-nav.py 가 만든다."""
    p = path_for(lang, page)
    m = re.search(r'<link rel="canonical" href="([^"]+)">', open(p, encoding='utf-8').read())
    if not m:
        report('canonical', p, 'canonical 링크가 없습니다 — python3 tools/localize-nav.py 를 실행하세요')
    elif m.group(1).endswith('.html') or not m.group(1).startswith('https://'):
        report('canonical', p, f'canonical 은 확장자 없는 절대 주소여야 합니다: {m.group(1)}')

def check_mixed_script(lang, page):
    """번역이 밀려 다른 언어 문자가 남았는지 — 언어 전환 메뉴와 지원 언어 목록은 제외."""
    p = path_for(lang, page)
    text = visible_text(open(p, encoding='utf-8').read())
    for name in LANG_NAMES:
        text = text.replace(name, ' ')
    for rx in MIXED_OK[lang]:
        found = sorted(set(rx.findall(text)))
        if found:
            report('문자 섞임', p, f'함께 있으면 안 되는 문자가 있습니다: {"".join(found)[:30]}')

def check_undecided_price(lang, page):
    """data-price 키가 pricing.json 에 있는지, 값이 null 인 자리에 숫자(금액)가 그대로 남아 있지 않은지."""
    cfg = json.load(open(os.path.join(ROOT, 'tools', 'pricing.json'), encoding='utf-8'))
    want = (cfg.get('undecided') or {}).get(lang)
    p = path_for(lang, page)
    for key, text in re.findall(r'<span\b[^>]*\bdata-price="([^"]+)"[^>]*>(.*?)</span>', open(p, encoding='utf-8').read(), flags=re.S):
        cur, found = cfg, True
        for part in key.split('.'):
            if isinstance(cur, dict) and part in cur:
                cur = cur[part]
            else:
                found = False
                break
        if not found:
            report('가격', p, f'{key} 는 pricing.json 에 없는 키입니다')
            continue
        if cur is None and re.search(r'\d|US\$|€|£|¥|￥|\$', text):
            report('가격', p, f'{key} 는 pricing.json 에 값이 없는데 페이지에 숫자가 있습니다: {text.strip()[:30]}')
        if cur is None and want and key.startswith('commercial.') and text.strip() != want:
            report('가격', p, f'{key} 자리 문장이 「{want}」 이어야 합니다: {text.strip()[:30]}')

def check_paddle_config(lang, page):
    """#paddle-config 의 속성이 pricing.json 의 paddle 값과 같은지 (fill-pricing.py 를 잊지 않았는지)."""
    p = path_for(lang, page)
    m = re.search(r'<[a-z0-9]+\b[^>]*\bid="paddle-config"[^>]*>', open(p, encoding='utf-8').read())
    if not m:
        if page == 'checkout.html':
            report('결제', p, 'id="paddle-config" 요소가 없습니다')
        return
    cfg = json.load(open(os.path.join(ROOT, 'tools', 'pricing.json'), encoding='utf-8'))
    try:
        attrs = fill_pricing().paddle_attrs(cfg)
    except ValueError as error:
        report('결제', 'tools/pricing.json', str(error))
        return
    for attr, want in attrs:
        got = re.search(r'\s' + attr + r'="([^"]*)"', m.group(0))
        if not got or got.group(1) != str(want or ''):
            report('결제', p, f'{attr} 가 pricing.json 과 다릅니다 — python3 tools/fill-pricing.py 를 실행하세요')

_FILL_PRICING = None

def fill_pricing():
    """tools/fill-pricing.py 를 모듈로 — #paddle-config 값을 고르는 규칙(paddle_attrs)을 두 곳에 따로 두지 않게."""
    global _FILL_PRICING
    if _FILL_PRICING is None:
        import importlib.util
        spec = importlib.util.spec_from_file_location('fill_pricing', os.path.join(ROOT, 'tools', 'fill-pricing.py'))
        _FILL_PRICING = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_FILL_PRICING)
    return _FILL_PRICING

def check_early_bird():
    """얼리버드가 끝났는데(last_day 다음 날 12:00 UTC 가 지남) percent · discount_id 가 남아 있으면 — 페이지가 끝난 할인을 계속 알린다."""
    import datetime
    cfg = json.load(open(os.path.join(ROOT, 'tools', 'pricing.json'), encoding='utf-8'))
    early = cfg.get('early_bird') or {}
    if not early.get('percent'):
        return
    # 가격 카드의 할인 금액(early_bird.price) = 첫 구매 금액(commercial.price) − percent — 둘 중 하나만 바꾸면 틀린 금액을 보인다
    def cents(text):
        m = re.fullmatch(r'US\$(\d+)(?:\.(\d{2}))?', str(text or ''))
        return int(m.group(1)) * 100 + int(m.group(2) or 0) if m else None
    full, shown = cents((cfg.get('commercial') or {}).get('price')), cents(early.get('price'))
    pct = re.fullmatch(r'(\d+(?:\.\d+)?)%', str(early.get('percent')))
    if full is None or shown is None or not pct:
        report('가격', 'tools/pricing.json', 'early_bird.price 는 commercial.price 처럼 US$금액 꼴이어야 합니다')
    elif shown != round(full * (100 - float(pct.group(1))) / 100):
        report('가격', 'tools/pricing.json', f'early_bird.price {early.get("price")} 가 {cfg["commercial"]["price"]} 의 {early["percent"]} 할인 금액과 다릅니다')
    try:
        last = datetime.datetime.strptime(str(early.get('last_day')), '%Y-%m-%d').replace(tzinfo=datetime.timezone.utc)
    except ValueError:
        report('가격', 'tools/pricing.json', 'early_bird.last_day 가 YYYY-MM-DD 날짜가 아닙니다')
        return
    if datetime.datetime.now(datetime.timezone.utc) >= last + datetime.timedelta(hours=36):
        report('가격', 'tools/pricing.json', f'얼리버드가 {early.get("last_day")} 에 끝났습니다 — early_bird.percent 를 null 로 비우고 fill-pricing 을 다시 실행하세요')

def check_chat_context():
    """지원 챗봇의 문서 묶음(src/chat-context.generated.ts)이 영어 페이지 · pricing.json 과 같은가 — 어긋나면 챗봇이 옛 내용으로 답한다.
    고치기: python3 tools/build-chat-context.py. sandbox 배포는 임시 폴더에서 가격 · HTML 을 sandbox 값으로 바꾸므로 거기서는 건너뛴다
    (SKIP_CHAT_CONTEXT_CHECK=1 — tools/deploy-sandbox.py 가 원본 저장소에서 먼저 확인한다)."""
    if os.environ.get('SKIP_CHAT_CONTEXT_CHECK'):
        return
    import subprocess
    result = subprocess.run([sys.executable, '-B', os.path.join(ROOT, 'tools', 'build-chat-context.py'), '--check'],
                            capture_output=True, text=True)
    if result.returncode != 0:
        report('챗봇', 'src/chat-context.generated.ts', (result.stdout + result.stderr).strip() or '문서 묶음이 낡았습니다 — python3 tools/build-chat-context.py')

def check_chat_knowledge():
    """챗봇 전용 문서(chat-knowledge/*.md)가 지금 공개된 앱 버전보다 옛 버전 기준이면 막는다 — 새 버전이 나왔는데 앱 안 안내가 옛 그대로면
    챗봇이 없어진 · 바뀐 동작을 답한다. 공개 버전은 tools/pricing.json 의 다운로드 주소(ShouArchive-x.y.z-…dmg)에서 읽는다.
    고치기: 앱 코드(그 버전 태그)와 chat-knowledge/mcp.md · workflows.md 를 다시 맞춰 본 뒤 첫 줄 `<!-- based-on: x.y.z -->` 를 올리고,
    python3 tools/sync-chat-knowledge.py --app <앱 저장소> --ref x.y.z 로 mcp-tools.generated.md 를 다시 만든 다음 python3 tools/build-chat-context.py.
    이 폴더는 .assetsignore 에 있어야 한다(사이트로 서빙되지 않게)."""
    folder = os.path.join(ROOT, 'chat-knowledge')
    if not os.path.isdir(folder):
        return
    ignore = open(os.path.join(ROOT, '.assetsignore'), encoding='utf-8').read().split('\n')
    if 'chat-knowledge' not in [line.strip() for line in ignore]:
        report('챗봇', '.assetsignore', 'chat-knowledge 가 빠져 있습니다 — 챗봇 전용 문서가 사이트 주소로 그대로 공개됩니다')
    cfg = json.load(open(os.path.join(ROOT, 'tools', 'pricing.json'), encoding='utf-8'))
    match = re.search(r'ShouArchive-(\d+)\.(\d+)\.(\d+)-', cfg['commercial'].get('download') or '')
    if not match:
        report('챗봇', 'tools/pricing.json', 'commercial.download 에서 공개된 앱 버전(ShouArchive-x.y.z-…)을 읽지 못했습니다')
        return
    published = tuple(int(n) for n in match.groups())
    version = '.'.join(match.groups())
    for name in sorted(os.listdir(folder)):
        if not name.endswith('.md'):
            continue
        first = open(os.path.join(folder, name), encoding='utf-8').readline()
        based = re.match(r'<!--\s*based-on:\s*(\d+)\.(\d+)\.(\d+)\s*-->\s*$', first)
        if not based:
            report('챗봇', 'chat-knowledge/' + name, '첫 줄이 `<!-- based-on: x.y.z -->` 가 아닙니다')
        elif tuple(int(n) for n in based.groups()) < published:
            report('챗봇', 'chat-knowledge/' + name,
                   f'앱 {".".join(based.groups())} 기준인데 공개된 앱은 {version} 입니다 — 앱 코드({version} 태그)와 맞춰 다시 확인한 뒤 based-on 을 올리세요. '
                   f'자동 생성 파일은 python3 tools/sync-chat-knowledge.py --app <앱 저장소> --ref {version}, 그다음 python3 tools/build-chat-context.py')

def check_chat_launcher(lang, page):
    """ShouBill 챗봇 스크립트가 뜨는 페이지에는 사이트 키가 든 <script defer … assets/chat.js> 가 정확히 하나, 뺀 페이지에는 없다.
    지원 페이지에는 창을 여는 버튼([data-chat-open])이 있다."""
    p = path_for(lang, page)
    html = open(p, encoding='utf-8').read()
    tags = re.findall(r'<script\b[^>]*assets/chat\.js[^>]*>', html)
    if page in CHAT_PAGES:
        if len(tags) != 1 or not re.search(r'\bdefer\b', tags[0]) or not re.search(r'data-chat-sitekey="0x[A-Za-z0-9_-]+"', tags[0]):
            report('챗봇', p, '챗봇 스크립트 <script defer src=".../assets/chat.js" data-chat-sitekey="…"> 가 정확히 하나 있어야 합니다 — python3 tools/localize-nav.py')
        if not re.search(r'<link rel="stylesheet" href="[./]*assets/chat\.css">', html):
            report('챗봇', p, '챗봇 스타일 <link rel="stylesheet" href=".../assets/chat.css"> 이 <head> 에 없습니다 — python3 tools/localize-nav.py')
        if page == 'support.html' and not re.search(r'<button\b[^>]*\bdata-chat-open\b', html):
            report('챗봇', p, '지원 페이지에 창을 여는 버튼(data-chat-open)이 없습니다')
    elif tags or 'assets/chat.css' in html:
        report('챗봇', p, '결제 · 키 · 개인정보 흐름 페이지에는 챗봇 스크립트를 넣지 않습니다 (tools/localize-nav.py 의 CHAT_PAGES)')

def check_chat_script():
    """chat.js 가 작은가, 쿠키 · localStorage 를 쓰지 않는가(대화는 sessionStorage 에만), 404 에는 없는가."""
    path = os.path.join(ROOT, 'assets', 'chat.js')
    source = open(path, encoding='utf-8').read()
    if len(source.encode('utf-8')) > CHAT_MAX_BYTES:
        report('챗봇', 'assets/chat.js', f'{CHAT_MAX_BYTES // 1024} KiB 를 넘습니다 — 작게 유지합니다')
    code = re.sub(r'/\*.*?\*/|(?m://[^\n]*$)', '', source, flags=re.S)
    for bad in ('localStorage', 'document.cookie', 'innerHTML'):
        if bad in code:
            report('챗봇', 'assets/chat.js', f'{bad} 를 쓰면 안 됩니다 (대화는 sessionStorage 에만 · 모델 글은 textContent 로만)')
    for page in ROOT_ONLY:
        if 'assets/chat.js' in open(os.path.join(ROOT, page), encoding='utf-8').read():
            report('챗봇', page, '404 에는 챗봇을 넣지 않습니다')

def check_screen_links():
    """앱 화면 열기 링크(shouarchive://open/…) — ① chat.js 는 /ask 의 올바른 app 쿼리가 있을 때만 링크로 그리고(그 밖은 글자) 경로 모양을 검사한다
    ② chat-knowledge/getting-started.md 가 부르는 경로는 모두 app-links.generated.md 표에 있다(없는 화면으로 보내지 않는다)
    ③ 시작하기 문서 · 링크 표가 둘 다 있다."""
    js = open(os.path.join(ROOT, 'assets', 'chat.js'), encoding='utf-8').read()
    if 'FULL && appVersion && SCREEN_PATH_RE.test(path)' not in js or "SCREEN_PATH_RE = /^[a-z]+(\\/[a-z0-9-]+){0,2}$/" not in js:
        report('챗봇', 'assets/chat.js', '화면 열기 링크는 FULL 모드 + 올바른 app 쿼리 + 경로 모양 검사(SCREEN_PATH_RE)를 모두 통과할 때만 링크로 그려야 합니다')
    # 링크 글자 표 assets/app-links.json — 공개 파일이라 경로 → 6개 언어 글자만. chat.js 는 앱 모드 /ask 에서만 이 파일을 불러온다
    if js.count("fetch('/assets/app-links.json'") != 1 or not re.search(r"if \(!appVersion\) \{ start\(\); return; \}\s*fetch\('/assets/app-links\.json'", js):
        report('챗봇', 'assets/chat.js', "app-links.json 은 앱 모드(app 쿼리가 있는 /ask)에서만 불러와야 합니다 — `if (!appVersion) { start(); return; }` 바로 뒤의 fetch 한 곳")
    jpath = os.path.join(ROOT, 'assets', 'app-links.json')
    if not os.path.exists(jpath):
        report('챗봇', 'assets/app-links.json', '없습니다 — python3 tools/sync-chat-knowledge.py --links-ref … (README 「앱 화면 열기 링크」)')
    else:
        try:
            links = json.load(open(jpath, encoding='utf-8'))
        except ValueError:
            links = None
            report('챗봇', 'assets/app-links.json', 'JSON 이 아닙니다')
        if links is not None:
            for path, texts in links.items():
                if not re.match(r'^[a-z]+(/[a-z0-9-]+){0,2}$', path) or not isinstance(texts, dict) or sorted(texts) != sorted(LANGS) or not all(isinstance(v, str) and 0 < len(v) < 120 for v in texts.values()):
                    report('챗봇', 'assets/app-links.json', f'{path}: 경로 모양 · 6개 언어 글자(문자열 · 120자 미만)만 있어야 합니다')
            if os.path.getsize(jpath) > 40 * 1024:
                report('챗봇', 'assets/app-links.json', '40 KiB 를 넘습니다')
    folder = os.path.join(ROOT, 'chat-knowledge')
    table = os.path.join(folder, 'app-links.generated.md')
    guide = os.path.join(folder, 'getting-started.md')
    for path in (table, guide):
        if not os.path.exists(path):
            report('챗봇', 'chat-knowledge/' + os.path.basename(path), '없습니다 — python3 tools/sync-chat-knowledge.py --links-ref … (README 「앱 화면 열기 링크」)')
            return
    known = set(re.findall(r'\| shouarchive://open/([a-z0-9/-]+) \|', open(table, encoding='utf-8').read()))
    cited = set(re.findall(r'shouarchive://open/([a-z0-9/-]+)', open(guide, encoding='utf-8').read()))
    if len(cited) < 3:
        report('챗봇', 'chat-knowledge/getting-started.md', '시작하기 문서가 화면 링크를 3개 이상 가리켜야 합니다 (지금 %d개)' % len(cited))
    for path in sorted(cited - known):
        report('챗봇', 'chat-knowledge/getting-started.md', f'shouarchive://open/{path} 는 app-links.generated.md 표에 없습니다 — 없는 화면으로 보내지 않습니다')

def check_ask_page():
    """/ask — 앱의 「문의 · 제안 보내기」 시트(WKWebView)가 여는 대화 전용 페이지. 떠 있는 버튼(런처)이 아니라 「꽉 찬」 모드의 chat.js,
    noindex, 머리 · 메뉴 · 바닥글 없음(대화 창만). 언어 · 앱 버전은 쿼리로 받으므로 언어 폴더판은 없다."""
    name = 'ask.html'
    p = os.path.join(ROOT, name)
    if not os.path.exists(p):
        report('챗봇', name, '없습니다 (앱이 https://shouarchive.beakbig.com/ask 를 엽니다)')
        return
    html = open(p, encoding='utf-8').read()
    if not re.search(r'<meta name="robots" content="noindex">', html):
        report('챗봇', name, 'noindex 메타가 없습니다')
    tags = re.findall(r'<script\b[^>]*assets/chat\.js[^>]*>', html)
    if len(tags) != 1 or 'data-chat-mode="full"' not in tags[0] or not re.search(r'data-chat-sitekey="0x[A-Za-z0-9_-]+"', tags[0]) or not re.search(r'\bdefer\b', tags[0]):
        report('챗봇', name, '<script defer src="assets/chat.js" data-chat-sitekey="…" data-chat-mode="full"> 가 정확히 하나 있어야 합니다')
    if 'assets/chat.css' not in html:
        report('챗봇', name, 'assets/chat.css 링크가 없습니다')
    for tag in ('<header', '<nav', '<footer', 'lang-select'):
        if tag in html:
            report('챗봇', name, f'대화 전용 페이지에는 머리 · 메뉴 · 바닥글을 두지 않습니다 ({tag})')
    check_links(p)
    check_inline_script(p)
    for page in PAGES:
        for lang in LANGS:
            if os.path.exists(path_for(lang, page)) and re.search(r'href="[./]*ask(\?|")', open(path_for(lang, page), encoding='utf-8').read()):
                report('챗봇', path_for(lang, page), '/ask 는 앱 전용 주소입니다 — 사이트 페이지에서 링크하지 않습니다')

def check_hidden_rule():
    """.btn 처럼 display 를 정하는 요소에 달린 hidden 이 동작하려면 CSS 강제 규칙이 있어야 합니다."""
    css = open(os.path.join(ROOT, 'assets', 'style.css'), encoding='utf-8').read()
    if not re.search(r'\[hidden\][^}]*display:\s*none\s*!important', css):
        report('CSS', 'assets/style.css', '[hidden] 을 display:none !important 로 강제하는 규칙이 없습니다 (.btn 의 display 가 기본 숨김이를 덮어씁니다)')

def check_sizes():
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in ('.git', 'node_modules')]
        for name in filenames:
            f = os.path.join(dirpath, name)
            size = os.path.getsize(f)
            if size > MAX_BYTES:
                report('용량', f, f'{size / 1024 / 1024:.1f} MiB — 25 MiB 한도를 넘습니다')

def check_deploy_files():
    """루트 _headers(보안 헤더 · CSP) · 404.html 이 있고, .assetsignore 가 _headers 를 빼지 않는가."""
    headers = os.path.join(ROOT, '_headers')
    if not os.path.exists(headers):
        report('배포', '_headers', '없습니다 — 보안 헤더 · CSP 규칙 파일 (README 「구성」)')
    elif 'Content-Security-Policy:' not in open(headers, encoding='utf-8').read():
        report('배포', '_headers', 'Content-Security-Policy 줄이 없습니다')
    ignore = os.path.join(ROOT, '.assetsignore')
    if os.path.exists(ignore):
        lines = [l.strip() for l in open(ignore, encoding='utf-8') if l.strip() and not l.startswith('#')]
        if '_headers' in lines or '404.html' in lines:
            report('배포', '.assetsignore', '_headers · 404.html 은 빼면 안 됩니다 (Worker 가 읽어야 합니다)')
    for name in ROOT_ONLY:
        p = os.path.join(ROOT, name)
        if not os.path.exists(p):
            report('파일', p, '없습니다 (Cloudflare 가 없는 주소에 돌려주는 페이지)')
            continue
        check_links(p)
        check_inline_script(p)

def check_sandbox_warning():
    """공개 결제 페이지가 Paddle 샌드박스를 가리키면 경고 — 출시 전에 꼭 바꿔야 하지만 개발 중에는 정상이므로 종료 코드는 그대로."""
    paddle = json.load(open(os.path.join(ROOT, 'tools', 'pricing.json'), encoding='utf-8')).get('paddle') or {}
    active = paddle.get(paddle.get('environment')) or {}
    if paddle.get('environment') == 'sandbox' or str(active.get('client_token') or '').startswith('test_'):
        warn('결제', 'tools/pricing.json', '공개 결제 페이지가 샌드박스입니다(paddle.environment=sandbox 또는 client_token 이 test_). '
             '출시 전에 production 토큰으로 바꾸고 서버의 샌드박스 라이선스 · 결제 · Mac 기록을 정리할 것 — README 「출시 체크리스트」')

def check_perpetual_price():
    """영구 라이선스 가격 id(price_perpetual)가 비었거나 다른 가격과 같으면 구매 페이지가 결제를 열지 않는다 — 운영과 지금 쓰는 묶음을 본다."""
    paddle = json.load(open(os.path.join(ROOT, 'tools', 'pricing.json'), encoding='utf-8')).get('paddle') or {}
    if not paddle.get('checkout_open'):
        return
    sandbox_price = (paddle.get('sandbox') or {}).get('price_perpetual')
    for name in sorted({'production', paddle.get('environment') or 'production'}):
        bundle = paddle.get(name) or {}
        price = str(bundle.get('price_perpetual') or '').strip()
        if not price:
            why = '이 비어 있습니다'
        elif not re.fullmatch(r'pri_[0-9a-z]+', price):
            why = '이 Paddle 가격 id(pri_…) 모양이 아닙니다'
        elif price == bundle.get('price_monthly'):
            why = '이 월 구독 가격과 같습니다'
        elif name == 'production' and price == sandbox_price:
            why = '이 sandbox 가격과 같습니다'
        else:
            continue
        report_release('결제', 'tools/pricing.json', f'paddle.{name}.price_perpetual {why} — 영구 라이선스를 살 수 없습니다. '
                       'Paddle 에서 US$29 1회 가격을 만들고 라이선스 서버와 같은 id 를 넣을 것 — README 「1.3.3 공개 때 함께 할 일」')

def check_placeholders():
    """채우지 않은 자리 표시(「[공개일]」 등)가 남은 페이지 — 그대로 공개하면 주황색 글자가 방문자에게 보인다."""
    for lang in LANGS:
        for page in PAGES:
            path = path_for(lang, page)
            if not os.path.exists(path):
                continue
            found = re.findall(r'<[a-z0-9]+[^>]*class="[^"]*\bplaceholder\b[^"]*"[^>]*>([^<]*)', open(path, encoding='utf-8').read())
            if found:
                report_release('자리 표시', os.path.relpath(path, ROOT), f'채우지 않은 자리 {len(found)}곳: {" · ".join(dict.fromkeys(found))} '
                               '— tools/pricing.json 의 값을 채우고 fill-pricing.py')

def check_release_notes(feed):
    """news.json 의 ShouArchive 업데이트 내역이 변경 사항 페이지(6개 언어)와 같은지 — 원본은 changelog.html, 맞추기는 tools/sync-releases.py"""
    import importlib.util
    sys.dont_write_bytecode = True  # tools/__pycache__ 를 남기지 않는다
    spec = importlib.util.spec_from_file_location('sync_releases', os.path.join(ROOT, 'tools', 'sync-releases.py'))
    sync = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sync)
    try:
        want = sync.synced(feed)
    except SystemExit as error:
        report('소식', 'changelog.html', str(error))
        return
    if want != feed:
        report('소식', 'news.json', 'ShouArchive 업데이트 내역이 변경 사항 페이지와 다릅니다 — python3 tools/sync-releases.py')

# news.json 의 category — requirement 요구 사항 · 기한 / policy 심사 · 정책 / business 판매 · 수수료 / platform 새 기능 · 기기 /
# tools 개발 도구 / story 사례 · 행사 / update ShouArchive 업데이트 내역 (README 「소식 목록」)
NEWS_CATEGORIES = ('requirement', 'policy', 'business', 'platform', 'tools', 'story', 'update')


def check_news():
    """앱 「소식」 탭의 news.json — 앱(NewsFeed.decode)이 빼 버릴 항목이 없게: id · 날짜 · https 링크 · 6개 언어 제목 · 요약, 같은 id 없음."""
    path = os.path.join(ROOT, 'news.json')
    if not os.path.exists(path):
        report('소식', 'news.json', '없습니다 — 앱의 소식 탭이 이 주소를 받습니다 (README 「소식 목록」)')
        return
    try:
        feed = json.load(open(path, encoding='utf-8'))
    except ValueError as error:
        report('소식', 'news.json', f'JSON 이 아닙니다: {error}')
        return
    if feed.get('version', 1) != 1:
        report('소식', 'news.json', f'version 은 1 이어야 합니다 (앱이 읽는 형식): {feed.get("version")}')
    seen = set()
    date = re.compile(r'^\d{4}-\d{2}-\d{2}$')
    for i, item in enumerate(feed.get('items') or []):
        where = f'items[{i}] {item.get("id", "")}'
        if not item.get('id') or item['id'] in seen:
            report('소식', 'news.json', f'{where} — id 가 비었거나 겹칩니다')
        seen.add(item.get('id'))
        if not date.match(str(item.get('published') or '')):
            report('소식', 'news.json', f'{where} — published 는 YYYY-MM-DD')
        if item.get('deadline') is not None and not date.match(str(item['deadline'])):
            report('소식', 'news.json', f'{where} — deadline 은 YYYY-MM-DD 또는 null')
        if not str(item.get('url') or '').startswith('https://'):
            report('소식', 'news.json', f'{where} — url 은 https:// 로 시작해야 합니다 (앱이 다른 링크는 뺍니다)')
        for lang, link in (item.get('urls') or {}).items():
            if lang not in LANGS or lang == 'en':
                report('소식', 'news.json', f'{where} — urls 의 언어 {lang} 는 ko · ja · zh-Hans · zh-Hant · es 중 하나 (영어는 url)')
            if not str(link or '').startswith('https://'):
                report('소식', 'news.json', f'{where} — urls.{lang} 은 https:// 로 시작해야 합니다')
        platforms = set(item.get('platforms') or [])
        if not platforms <= {'ios', 'android', 'shouarchive'}:
            report('소식', 'news.json', f'{where} — platforms 는 ios · android · shouarchive 만 (비우면 양쪽)')
        if 'shouarchive' in platforms and not re.match(r'^\d+(\.\d+)*$', str(item.get('version') or '')):
            report('소식', 'news.json', f'{where} — ShouArchive 업데이트 내역은 version(「1.0.3」) 이 있어야 합니다')
        # 종류 — 나중에 앱 「소식」 을 탭으로 나눌 때 쓴다 (2026-11-02 Jin). 업데이트 내역은 update 만
        category = item.get('category')
        if category not in NEWS_CATEGORIES:
            report('소식', 'news.json', f'{where} — category 는 {" · ".join(NEWS_CATEGORIES)} 중 하나: {category}')
        elif ('shouarchive' in platforms) != (category == 'update'):
            report('소식', 'news.json', f'{where} — category update 는 ShouArchive 업데이트 내역(platforms shouarchive)에만')
        for field in ('title', 'summary'):
            texts = item.get(field) or {}
            missing = [lang for lang in LANGS if not str(texts.get(lang) or '').strip()]
            if missing:
                report('소식', 'news.json', f'{where} — {field} 에 빠진 언어: {", ".join(missing)}')
    check_release_notes(feed)

for page in PAGES:
    if not os.path.exists(path_for('ko', page)):
        report('파일', path_for('ko', page), '없습니다')
        continue
    for lang in LANGS:
        if not os.path.exists(path_for(lang, page)):
            report('파일', path_for(lang, page), '없습니다 (6개 언어 모두 있어야 합니다)')
            continue
        if lang != 'ko':
            check_structure(lang, page)
            check_hangul(lang, page)
            check_mixed_script(lang, page)
        check_undecided_price(lang, page)
        check_paddle_config(lang, page)
        check_links(path_for(lang, page))
        check_current_page(lang, page)
        check_inline_script(path_for(lang, page))
        check_canonical(lang, page)
        check_chat_launcher(lang, page)
check_chat_script()
check_ask_page()
check_early_bird()
check_chat_context()
check_chat_knowledge()
check_screen_links()
check_hidden_rule()
check_sizes()
check_deploy_files()
check_sandbox_warning()
check_perpetual_price()
check_placeholders()
check_news()

for line in warnings:
    print('경고', line)
if problems:
    print(f'문제 {len(problems)}건')
    for line in problems:
        print(' ', line)
    sys.exit(1)
print(f'이상 없음 — {len(LANGS)}개 언어 × {len(PAGES)}개 페이지 + {" · ".join(ROOT_ONLY)}, 링크 · 번역 · 구조 · CSP · 용량 모두 통과'
      + (f' (경고 {len(warnings)}건)' if warnings else ''))