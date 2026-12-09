#!/usr/bin/env python3
"""지원 챗봇이 답할 때 쓰는 「공개 문서 묶음」을 만든다 (2026-12-09).

영어 페이지(en/)의 눈에 보이는 글자 + tools/pricing.json 의 사실 + 챗봇 전용 문서(chat-knowledge/*.md — 사이트에는 안 보이는 앱 안 안내)를 모아 src/chat-context.generated.ts 로 쓴다.
Worker(src/index.ts)가 이 파일을 가져다 시스템 프롬프트 뒤에 붙인다. 챗봇은 여기 없는 것을 답하지 않는다.

  python3 tools/build-chat-context.py           # 만든다 (src/chat-context.generated.ts 를 덮어쓴다)
  python3 tools/build-chat-context.py --check   # 파일이 지금 페이지 · pricing.json 과 같은지만 본다 (다르면 코드 1)

페이지 · pricing.json · chat-knowledge/ 를 고치면 이 스크립트를 다시 돌려 같이 커밋한다 — tools/check-site.py 가 어긋나면 실패로 잡는다.

규칙
  - 건너뛰는 것: <script> <style> <header> <footer> <nav> <select> <svg>, hidden 속성이 붙은 요소(예: 판매 시작 전 안내 — 지금 보이지 않는 문장).
  - 변경 사항(changelog)은 최신 5개 버전만.
  - chat-knowledge/*.md 는 사이트 페이지 뒤에 「In-app guide (not on the website)」 구역으로 붙는다 — 주소가 없고, 첫 줄 `<!-- based-on: x.y.z -->` 는 뺀다.
    (그 폴더는 .assetsignore 에 있어 사이트로 서빙되지 않는다. 쓰는 법 · 낡음 검사는 README 「지원 챗봇」.)
  - 링크는 따로 담지 않고 문서마다 맨 위에 공개 주소를 적는다 — 챗봇이 그 주소를 답 끝에 붙인다.
"""
import json
import os
import re
import sys
from html.parser import HTMLParser

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'src', 'chat-context.generated.ts')
SITE = 'https://shouarchive.beakbig.com'
# (파일, 공개 주소 경로, 이름)
PAGES = [
    ('en/index.html', '/en/', 'Home'),
    ('en/pricing.html', '/en/pricing', 'Pricing'),
    ('en/download.html', '/en/download', 'Download'),
    ('en/support.html', '/en/support', 'Support (FAQ)'),
    ('en/license.html', '/en/license', 'Get your license key again'),
    ('en/activate.html', '/en/activate', 'Activate license'),
    ('en/terms.html', '/en/terms', 'Terms of Service'),
    ('en/refund.html', '/en/refund', 'Refund policy'),
    ('en/privacy.html', '/en/privacy', 'Privacy policy'),
    ('en/changelog.html', '/en/changelog', 'Changelog (latest versions only)'),
]
KNOWLEDGE_DIR = os.path.join(ROOT, 'chat-knowledge')
KNOWLEDGE_ORDER = ['mcp.md', 'mcp-tools.generated.md', 'workflows.md', 'getting-started.md', 'ui-names.generated.md', 'app-links.generated.md']  # 목록에 없는 새 파일은 뒤에 이름순으로
CHANGELOG_VERSIONS = 5
SKIP_TAGS = {'script', 'style', 'header', 'footer', 'nav', 'select', 'svg', 'noscript', 'head'}
VOID = {'br', 'img', 'hr', 'input', 'meta', 'link', 'source', 'wbr', 'col', 'area', 'base', 'embed', 'track', 'param'}
BLOCK = {'p', 'li', 'div', 'section', 'tr', 'ul', 'ol', 'table', 'details', 'main', 'footer', 'article', 'dt', 'dd', 'blockquote', 'pre'}
HEADS = {'h1': '# ', 'h2': '## ', 'h3': '### ', 'h4': '#### '}


class Extract(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out = []
        self.stack = []  # (tag, skipping) — 건너뛰는 요소 안이면 skipping 이 올라간다
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in VOID:
            if tag == 'br' and not self.skip:
                self.out.append('\n')
            return
        names = dict(attrs)
        skipping = tag in SKIP_TAGS or 'hidden' in names or 'footer-langs' in (names.get('class') or '').split()
        self.stack.append((tag, skipping))
        if skipping:
            self.skip += 1
            return
        if self.skip:
            return
        if tag in HEADS:
            self.out.append('\n\n' + HEADS[tag])
        elif tag == 'summary':
            self.out.append('\n\nQ: ')
        elif tag == 'li':
            self.out.append('\n- ')
        elif tag in BLOCK:
            self.out.append('\n')

    def handle_endtag(self, tag):
        if tag in VOID:
            return
        # 짝이 맞는 가장 가까운 시작 태그까지 닫는다 (HTML 이 느슨해도 견디게)
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                for _, skipping in self.stack[i:]:
                    if skipping:
                        self.skip -= 1
                del self.stack[i:]
                break
        if not self.skip and (tag in BLOCK or tag in HEADS or tag == 'summary'):
            self.out.append('\n')

    def handle_data(self, data):
        if not self.skip:
            self.out.append(data)


def page_text(rel):
    parser = Extract()
    parser.feed(open(os.path.join(ROOT, rel), encoding='utf-8').read())
    text = ''.join(parser.out).replace(' ', ' ')
    text = re.sub(r'[ \t]+', ' ', text)
    text = re.sub(r' *\n *', '\n', text)
    text = re.sub(r'\n{3,}', '\n\n', text)
    # <li> 가 BLOCK 에 있어 줄바꿈만 들어간다 — 목록 표시를 붙인다
    return text.strip()


def trim_changelog(text):
    """## 로 시작하는 버전 머리글(예: ## 1.3.1 — December 7, 2026) 중 앞의 N개만 남긴다."""
    parts = re.split(r'(?m)^(?=## )', text)
    head, versions = parts[0], parts[1:]
    return (head + ''.join(versions[:CHANGELOG_VERSIONS])).strip()


def published_version():
    cfg = json.load(open(os.path.join(ROOT, 'tools', 'pricing.json'), encoding='utf-8'))
    match = re.search(r'ShouArchive-(\d+\.\d+\.\d+)-', cfg['commercial']['download'] or '')
    return match.group(1) if match else 'unknown'


def facts():
    cfg = json.load(open(os.path.join(ROOT, 'tools', 'pricing.json'), encoding='utf-8'))
    c, fp, eb, mo = cfg['commercial'], cfg.get('free_period') or {}, cfg.get('early_bird') or {}, cfg.get('monthly') or {}
    pre = mo.get('presale') or {}
    en = lambda v: (v or {}).get('en') if isinstance(v, dict) else v
    lines = [
        '- Currency: %s. Prices exclude tax.' % cfg.get('currency'),
        '- First purchase (perpetual license + 1 year of updates): %s. Renewal of updates: %s per year (auto-renewing, can be turned off any time).'
        % (c.get('price'), c.get('price_renewal')),
        '- One license key works on %s Macs at the same time.' % c.get('devices'),
        '- Full refund within %s days of payment (first purchase and update renewals).' % c.get('refund_days'),
        '- Free trial: %s days, no payment method needed.' % cfg.get('trial_days'),
    ]
    if fp.get('until'):
        lines.append('- Free period: every feature is free without a license until %s. Paid features need a license from %s.'
                     % (en(fp['until']), en(fp.get('paid_from'))))
    if eb.get('percent'):
        lines.append('- Early bird: %s off the first purchase (%s) until %s (renewal price unchanged).' % (eb['percent'], eb.get('price'), en(eb.get('until'))))
    if mo.get('first_day') and c.get('price_monthly'):
        lines.append('- Monthly subscription: %s per month on up to %s Macs, no perpetual right, no refund (cancel only), sold from %s; needs app %s or later.'
                     % (c['price_monthly'], mo.get('devices'), en(mo.get('from')), mo.get('min_app')))
    if pre.get('first_day') and pre.get('last_day'):
        lines.append('- Pre-subscription: %s per month for the first %s months until %s, then the regular price from %s; full refund until %s.'
                     % (pre.get('price'), pre.get('months'), en(pre.get('until')), en(pre.get('next_bill')), en(pre.get('until'))))
    lines.append('- Support email: support@shouarchive.beakbig.com (a person replies within a day).')
    return '\n'.join(lines)


def knowledge_files():
    names = sorted(n for n in os.listdir(KNOWLEDGE_DIR) if n.endswith('.md')) if os.path.isdir(KNOWLEDGE_DIR) else []
    return sorted(names, key=lambda n: (KNOWLEDGE_ORDER.index(n) if n in KNOWLEDGE_ORDER else len(KNOWLEDGE_ORDER), n))


def knowledge_text(name):
    text = open(os.path.join(KNOWLEDGE_DIR, name), encoding='utf-8').read()
    text = re.sub(r'\A<!--\s*based-on:[^>]*-->\s*', '', text)
    return text.strip()


def build():
    docs = ['# ShouArchive public documents (generated from the English pages of %s)' % SITE,
            '', '## Facts (from the price table, authoritative)', facts()]
    for rel, path, name in PAGES:
        text = page_text(rel)
        if rel.endswith('changelog.html'):
            text = trim_changelog(text)
        docs += ['', '=' * 60, 'DOCUMENT: %s' % name, 'URL: %s%s' % (SITE, path), '=' * 60, text]
    names = knowledge_files()
    if names:
        docs += ['', '=' * 60, 'IN-APP GUIDE (not on the website)', '=' * 60,
                 'The documents below describe screens and behavior inside the ShouArchive app (version %s). They are not pages on the website and have no URL.'
                 % published_version(),
                 'When you answer from them, point to the place in the app (for example "Tools › MCP") and do not give a website link for that part.']
        for name in names:
            text = knowledge_text(name)
            title = (re.match(r'# (.+)', text) or [None, name])[1]
            docs += ['', '-' * 60, 'IN-APP DOCUMENT: %s' % title, 'LOCATION: inside the ShouArchive app (no website URL)', '-' * 60, text]
    context = '\n'.join(docs).strip() + '\n'
    return context


def render(context):
    return ('// 자동 생성 파일 — 손으로 고치지 않는다. `python3 tools/build-chat-context.py` 로 다시 만든다 (tools/check-site.py 가 어긋남을 잡는다).\n'
            '// 원본: en/*.html 의 눈에 보이는 글자 + tools/pricing.json + chat-knowledge/*.md\n'
            'export const DOCS_CONTEXT: string = %s;\n' % json.dumps(context, ensure_ascii=False))


def main():
    expected = render(build())
    if '--check' in sys.argv:
        current = open(OUT, encoding='utf-8').read() if os.path.exists(OUT) else None
        if current != expected:
            print('챗봇 문서 묶음이 낡았습니다 — python3 tools/build-chat-context.py 를 실행해 같이 커밋하세요.')
            sys.exit(1)
        print('챗봇 문서 묶음이 최신입니다 (%d자 · 약 %d 토큰 추정)' % (len(expected), len(expected) // 4))
        return
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    open(OUT, 'w', encoding='utf-8').write(expected)
    print('%s — %d자 · 약 %d 토큰 추정(자 수 / 4)' % (os.path.relpath(OUT, ROOT), len(expected), len(expected) // 4))


if __name__ == '__main__':
    main()
