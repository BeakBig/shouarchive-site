#!/usr/bin/env python3
"""지원 챗봇 평가를 sandbox 에서 돌린다 (2026-12-09). 질문마다 API 비용이 든다 — Jin 이 시킬 때만 실제로 돌린다.

  python3 tools/run-chat-eval.py --dry-run            # 보낼 내용만 출력 (네트워크 없음)
  python3 tools/run-chat-eval.py                      # 전부 한 개씩 보내고 build/chat-eval/<시각>.json 에 저장
  python3 tools/run-chat-eval.py --only no-windows,price-first   # 일부만

필요한 값: ~/.config/shouarchive/chat-eval.env (저장소 밖 · chmod 600)
  CHAT_EVAL_SECRET=...            sandbox Worker 의 비밀값 CHAT_EVAL_SECRET 과 같은 값 (Turnstile 만 건너뛴다)
  CF_ACCESS_CLIENT_ID=...         (선택) sandbox 사이트가 Cloudflare Access 뒤에 있어서 필요 —
  CF_ACCESS_CLIENT_SECRET=...     Zero Trust 의 Service Token 값. 정책에 Service Auth 로 이 토큰을 허용해 둬야 한다.
평가 경로는 sandbox 에만 켜져 있고(wrangler.jsonc env.sandbox 의 CHAT_EVAL_ENABLED), 속도 제한(5번/10초) · 하루 상한 · Origin 은 그대로 적용된다.
자동 검사: must_include 가 답에 모두 있고(대소문자 무시) must_not_include 가 하나도 없으면 통과. expected 는 눈으로 대조한다.
"""
import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ORIGIN = 'https://shouarchive-sandbox.beakbig.com'
ENV_FILE = os.path.expanduser('~/.config/shouarchive/chat-eval.env')
GAP_SECONDS = 2.5  # 5번 / 10초 제한 안에서 한 개씩


def load_env(path):
    values = {}
    if os.path.exists(path):
        for line in open(path, encoding='utf-8'):
            line = line.strip()
            if line and not line.startswith('#') and '=' in line:
                k, v = line.split('=', 1)
                values[k.strip()] = v.strip()
    return values


def ask(case, env):
    payload = {'messages': [{'role': 'user', 'content': case['question']}],
               'turnstileToken': '', 'lang': case['lang']}
    if case.get('app_version'):
        payload['app_version'] = case['app_version']
    body = json.dumps(payload).encode()
    # Python 기본 User-Agent(Python-urllib)는 Cloudflare 가 봇으로 막는다(error 1010) → 이름표를 붙인다
    headers = {'content-type': 'application/json', 'origin': ORIGIN, 'x-chat-eval': env['CHAT_EVAL_SECRET'], 'user-agent': 'shouarchive-chat-eval/1'}
    if env.get('CF_ACCESS_CLIENT_ID') and env.get('CF_ACCESS_CLIENT_SECRET'):
        headers['CF-Access-Client-Id'] = env['CF_ACCESS_CLIENT_ID']
        headers['CF-Access-Client-Secret'] = env['CF_ACCESS_CLIENT_SECRET']
    req = urllib.request.Request(ORIGIN + '/api/chat', data=body, headers=headers, method='POST')
    try:
        with urllib.request.urlopen(req, timeout=60) as res:
            ctype = res.headers.get('content-type', '')
            raw = res.read().decode('utf-8', 'replace')
    except urllib.error.HTTPError as e:
        raw = e.read().decode('utf-8', 'replace')
        try:
            return {'status': e.code, 'text': '', 'error': json.loads(raw).get('error', 'http_%d' % e.code)}
        except ValueError:
            return {'status': e.code, 'text': '', 'error': 'http_%d' % e.code}
    if 'text/event-stream' not in ctype:
        return {'status': 200, 'text': '', 'error': 'not_sse'}
    text, error = '', None
    for block in raw.split('\n\n'):
        for line in block.split('\n'):
            if line.startswith('data: '):
                try:
                    d = json.loads(line[6:])
                except ValueError:
                    continue
                if isinstance(d.get('t'), str):
                    text += d['t']
                elif d.get('error'):
                    error = d['error']
    return {'status': 200, 'text': text, 'error': error}


def check(case, text):
    low = text.lower()
    missing = [w for w in case.get('must_include', []) if w.lower() not in low]
    forbidden = [w for w in case.get('must_not_include', []) if w.lower() in low]
    return missing, forbidden


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--only', help='쉼표로 나눈 id')
    args = ap.parse_args()
    cases = json.load(open(os.path.join(ROOT, 'tools', 'chat-eval.json'), encoding='utf-8'))['cases']
    if args.only:
        wanted = set(args.only.split(','))
        cases = [c for c in cases if c['id'] in wanted]
    if args.dry_run:
        print('[dry-run] 네트워크 없음 — %d개를 %s/api/chat 에 한 개씩(%.1f초 간격) 보냅니다.' % (len(cases), ORIGIN, GAP_SECONDS))
        for c in cases:
            print('- %-24s [%s] %s | 포함 %s | 금지 %s' % (c['id'], c['lang'], c['question'], c.get('must_include', []), c.get('must_not_include', [])))
        return 0
    env = load_env(ENV_FILE)
    if not env.get('CHAT_EVAL_SECRET'):
        print('%s 에 CHAT_EVAL_SECRET 이 없습니다.' % ENV_FILE)
        return 2
    results, failed = [], 0
    for i, c in enumerate(cases):
        if i:
            time.sleep(GAP_SECONDS)
        r = ask(c, env)
        if r['error'] == 'slow_down':
            time.sleep(11)
            r = ask(c, env)
        missing, forbidden = check(c, r['text'])
        ok = r['error'] is None and not missing and not forbidden
        failed += 0 if ok else 1
        results.append({'id': c['id'], 'lang': c['lang'], 'question': c['question'], 'expected': c.get('expected'),
                        'status': r['status'], 'error': r['error'], 'answer': r['text'],
                        'missing': missing, 'forbidden_found': forbidden, 'auto_pass': ok})
        print('\n[%s] %s  (%s)' % ('통과' if ok else '실패', c['id'], c['question']))
        print('  답: ' + (r['text'] or '(없음)').replace('\n', '\n      '))
        if r['error']:
            print('  오류: %s (HTTP %d)' % (r['error'], r['status']))
        if missing:
            print('  빠진 사실: %s' % missing)
        if forbidden:
            print('  있으면 안 되는 말: %s' % forbidden)
        print('  기대: %s' % c.get('expected'))
    out_dir = os.path.join(ROOT, 'build', 'chat-eval')
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, time.strftime('%Y%m%d-%H%M%S') + '.json')
    json.dump({'origin': ORIGIN, 'results': results}, open(path, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
    print('\n자동 검사 %d/%d 통과 · 저장: %s (expected 는 눈으로 대조)' % (len(cases) - failed, len(cases), path))
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
