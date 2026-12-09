#!/usr/bin/env python3
"""sandbox 결제 사이트(https://shouarchive-sandbox.beakbig.com)를 만들어 올린다 (2026-10-30).

운영 사이트와 같은 파일(지금 브랜치의 마지막 커밋)을 임시 폴더에 풀고, 아래 sandbox 값으로 바꿔 다시 만든 뒤
`npx wrangler deploy --env sandbox`(wrangler.jsonc 의 env.sandbox — Worker shouarchive-sandbox)로 올린다.
저장소의 파일은 건드리지 않는다 — 운영 HTML · pricing.json 은 그대로다.

  python3 tools/deploy-sandbox.py             # 만들고 올린다
  python3 tools/deploy-sandbox.py --dry-run   # 만들기만 하고 폴더를 알려 준다 (올리지 않음)
  python3 tools/deploy-sandbox.py --monthly-from 2026-11-02   # 월 구독 판매일을 sandbox 판에서만 앞당긴다 (시험용 —
                                              # sandbox 라이선스 서버의 MONTHLY_SALE_FIRST_DAY 도 같이 앞당겨야 결제가 만들어진다)

sandbox 값
  pricing.json  paddle.environment = sandbox · checkout_open = true · license_api = sandbox 라이선스 서버
                commercial.checkout = 이 사이트의 /checkout (구매 버튼이 보인다 — 출시 화면 미리보기)
                월 구독 가격 id 는 paddle.sandbox.price_monthly (비어 있으면 월 구독을 열지 않는다) · --monthly-from 이면 monthly.first_day
  _headers      connect-src 에 sandbox 라이선스 서버 · X-Robots-Tag noindex (검색에 안 나오게)
  license.js    「앱에서 바로 등록」 링크를 shouarchive-sandbox:// 로 — 앱 Debug 빌드만 받아 「sandbox 서버」 로 바꿔 등록한다
                (출시판 앱은 이 스킴이 없어 열리지 않는다)
  *.html        ShouBill 챗봇 — 챗봇이 뜨는 페이지(CHAT_PAGES)의 data-chat-sitekey 를 Turnstile 사이트 키로 맞춰 버튼이 보이게 한다. 운영 HTML 에도 같은 키가 들어 있어(2026-12-09) 이미 채워져 있으면 그대로 둔다. 서버 쪽(Worker · KV · 시험 비밀 키)은 wrangler.jsonc 의 env.sandbox.
  style.css     화면 위에 「SANDBOX — 테스트 카드로만 결제됩니다」 띠

sandbox 라이선스 서버(shouarchive-license-staging)의 SITE_ORIGINS · SITE_CHECKOUT_URL 이 이 사이트 주소여야 하고,
Paddle sandbox 의 기본 결제 링크도 이 사이트의 /checkout 이어야 한다.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = 'https://shouarchive-sandbox.beakbig.com'
LICENSE_API = 'https://license-staging.beakbig.com'
CHAT_PAGES = ['index.html', 'pricing.html', 'download.html', 'support.html', 'privacy.html', 'terms.html', 'refund.html', 'changelog.html']  # localize-nav.py 와 같게
TURNSTILE_TEST_SITEKEY = '0x4AAAAAAGm54o9eQr2lFeZL'  # 실제 Turnstile 위젯 shouarchive-chat 의 Site key(공개값 · 2026-12-09 Jin) — 운영 support.html 6개에도 같은 값이 들어 있다(2026-12-09)
BANNER = '''
/* sandbox 사이트 표시 (tools/deploy-sandbox.py 가 sandbox 판에만 붙인다) */
body::before { content: "SANDBOX — 테스트 카드로만 결제됩니다 · Test cards only"; display: block; position: sticky; top: 0; z-index: 1000;
  padding: 6px 12px; background: #b45309; color: #fff; font: 600 12.5px/1.4 -apple-system, system-ui, sans-serif; text-align: center; }
'''


def run(cmd, cwd, env=None):
    print('$ ' + ' '.join(cmd))
    subprocess.run(cmd, cwd=cwd, check=True, env=env)


def main():
    args = sys.argv[1:]
    dry = '--dry-run' in args
    monthly_from = args[args.index('--monthly-from') + 1] if '--monthly-from' in args[:-1] else None
    presale_from = args[args.index('--presale-from') + 1] if '--presale-from' in args[:-1] else None
    commit = subprocess.run(['git', 'rev-parse', '--short', 'HEAD'], cwd=ROOT, check=True,
                            capture_output=True, text=True).stdout.strip()
    if subprocess.run(['git', 'status', '--porcelain'], cwd=ROOT, capture_output=True, text=True).stdout.strip():
        print('알림: 커밋하지 않은 변경은 들어가지 않습니다 — 마지막 커밋(%s)으로 만듭니다.' % commit)

    # 챗봇 문서 묶음이 낡았으면 여기서 멈춘다 (임시 폴더의 check-site 는 sandbox 값으로 바뀐 페이지라 이 검사를 건너뛴다)
    run([sys.executable, '-B', os.path.join(ROOT, 'tools', 'build-chat-context.py'), '--check'], ROOT)

    out = tempfile.mkdtemp(prefix='shouarchive-sandbox-')
    archive = subprocess.run(['git', 'archive', 'HEAD'], cwd=ROOT, check=True, capture_output=True).stdout
    subprocess.run(['tar', '-x', '-C', out], input=archive, check=True)

    path = os.path.join(out, 'tools', 'pricing.json')
    cfg = json.load(open(path, encoding='utf-8'))
    cfg['paddle']['environment'] = 'sandbox'
    cfg['paddle']['checkout_open'] = True
    cfg['paddle']['license_api'] = LICENSE_API
    cfg['commercial']['checkout'] = SITE + '/checkout'
    if monthly_from:
        cfg['monthly']['first_day'] = monthly_from
    if presale_from:   # 미리 구독 시작일을 sandbox 판에서만 앞당긴다 (staging 서버의 MONTHLY_PRESALE_FIRST_DAY 와 맞춘다)
        cfg['monthly']['presale']['first_day'] = presale_from
    json.dump(cfg, open(path, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)

    run([sys.executable, os.path.join(out, 'tools', 'fill-pricing.py')], out)

    headers = os.path.join(out, '_headers')
    text = open(headers, encoding='utf-8').read()
    old = 'https://license.beakbig.com'
    assert text.count(old) >= 1, '_headers 에 라이선스 서버 주소가 없습니다'
    text = text.replace(old, LICENSE_API)
    assert text.count('/*\n') == 1, '_headers 의 /* 규칙을 찾지 못했습니다'
    text = text.replace('/*\n', '/*\n  X-Robots-Tag: noindex, nofollow\n')
    open(headers, 'w', encoding='utf-8').write(text)

    script = os.path.join(out, 'assets', 'license.js')
    text = open(script, encoding='utf-8').read()
    old = "'shouarchive://activate?key='"
    assert text.count(old) == 1, 'license.js 의 앱 링크를 찾지 못했습니다'
    open(script, 'w', encoding='utf-8').write(text.replace(old, "'shouarchive-sandbox://activate?key='"))

    with open(os.path.join(out, 'assets', 'style.css'), 'a', encoding='utf-8') as css:
        css.write(BANNER)

    # 지원 챗봇 — 챗봇이 뜨는 모든 페이지(6개 언어 × 8쪽 · tools/localize-nav.py 의 CHAT_PAGES)의 sitekey 를 sandbox 값으로 맞춘다
    # (운영 HTML 에도 같은 키가 들어 있어 그대로 두면 되고, 비어 있으면 채운다)
    new_attr = 'data-chat-sitekey="%s"' % TURNSTILE_TEST_SITEKEY
    for lang in ['', 'en/', 'ja/', 'zh-Hans/', 'zh-Hant/', 'es/']:
        for name in CHAT_PAGES:
            page = os.path.join(out, lang + name)
            text = open(page, encoding='utf-8').read()
            if new_attr in text:
                continue
            assert text.count('data-chat-sitekey=""') == 1, page + ' 에서 data-chat-sitekey 를 찾지 못했습니다'
            open(page, 'w', encoding='utf-8').write(text.replace('data-chat-sitekey=""', new_attr))

    # Worker 번들에 필요한 패키지(@anthropic-ai/sdk) — 임시 폴더에는 node_modules 가 없으니 원본 저장소의 것을 연결한다
    # (.assetsignore 가 node_modules 를 정적 파일에서 뺀다). 없으면 npm install 을 먼저.
    if not os.path.isdir(os.path.join(ROOT, 'node_modules', '@anthropic-ai')):
        sys.exit('node_modules 가 없습니다 — 저장소 루트에서 npm install 을 먼저 실행하세요')
    os.symlink(os.path.join(ROOT, 'node_modules'), os.path.join(out, 'node_modules'))

    run([sys.executable, '-B', os.path.join(out, 'tools', 'check-site.py')], out,
        env=dict(os.environ, SKIP_CHAT_CONTEXT_CHECK='1'))

    if dry:
        print('\n만들기만 했습니다 (커밋 %s): %s' % (commit, out))
        return
    run(['npx', 'wrangler', 'deploy', '--config', os.path.join(out, 'wrangler.jsonc'), '--env', 'sandbox'], ROOT)
    shutil.rmtree(out, ignore_errors=True)
    print('\n올렸습니다 (커밋 %s): %s' % (commit, SITE))


if __name__ == '__main__':
    main()
