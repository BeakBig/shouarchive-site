#!/usr/bin/env python3
"""챗봇 전용 문서(chat-knowledge/)의 자동 생성 부분을 앱의 릴리스 태그 코드에서 만든다 (2026-12-09).

chat-knowledge/mcp-tools.generated.md — MCP 도구 이름 · 한 줄 설명 · 읽기/실행 구분을 앱 소스(ShouArchive/Features/Agent/*.swift)의
`MCPTool(name:…, description:…)` 정의에서 뽑는다. 앱 저장소는 체크아웃하지 않고 `git show <태그>:<경로>` 로만 읽는다
(작업 중인 앱 저장소를 건드리지 않는다).

  python3 tools/sync-chat-knowledge.py --app ~/Developer/ShouArchive --ref 1.3.1           # 만든다
  python3 tools/sync-chat-knowledge.py --app ~/Developer/ShouArchive --ref 1.3.1 --check   # 파일이 지금 출력과 같은지만 본다 (다르면 코드 1)

(ui-names.generated.md 는 `--links-ref` 가 있으면 그 ref 의 카탈로그에서 만든다 — 1.3.2 의 새 화면 이름 포함.)
chat-knowledge/ui-names.generated.md — 챗봇이 앱 화면 · 버튼 이름을 방문자의 언어로 말하게 하는 표(2026-12-09 Jin 「각 나라별 언어로 맞춰도 좋을듯」).
mcp.md · workflows.md 가 따옴표로 부르는 이름을 앱의 `Localizable.xcstrings`(그 태그 판)에서 찾아 영어 | 한국어 | 日本語 | 简体中文 | 繁體中文 | Español 로 낸다.
이름 목록은 아래 UI_NAMES(한국어 원문 열쇠 + 문서에서 부르는 영어)다 — 문서에 새 이름을 쓰면 여기에도 더한다. 열쇠가 카탈로그에 없으면 실패하고,
문서에서 부르는 영어가 앱의 영어와 다르면 경고한다(문서를 앱 영어에 맞춘다).

chat-knowledge/app-links.generated.md — 앱 안에서 연 ShouBill(`/ask?app=1.3.2 이상`)이 기능 설명 끝에 붙이는 「그 화면 열기」 링크 표(2026-12-09 Jin).
앱 저장소의 `docs/shoubill-screens.json`(`[{ "path": "tools/mcp/settings", "titleKeys": ["도구","MCP","연결 설정"] }]`)의 titleKeys 를 `Localizable.xcstrings` 로 6개 언어로 옮겨
`shouarchive://open/<path>` 링크와 함께 낸다. 읽는 곳은 `--links-ref`(없으면 `--ref`) — 1.3.2 가 태그되기 전에는 `feature/shoubill-links_1.3.2`, 그다음 `epic/1.3.2`, 태그 뒤에는 `1.3.2`.
첫 줄 `<!-- based-on: x.y.z -->` 는 ref 이름에서 버전을 읽는다(브랜치 이름에도 `_1.3.2` · `epic/1.3.2` 처럼 버전이 있어야 한다).

손으로 쓴 chat-knowledge/mcp.md · workflows.md 의 `<!-- based-on: x.y.z -->` 는 이 스크립트가 올리지 않는다 —
새 버전을 낼 때 그 두 문서를 앱 코드와 다시 맞춰 본 뒤 직접 올린다 (tools/check-site.py 가 옛 버전이면 막는다).
"""
import argparse
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'chat-knowledge', 'mcp-tools.generated.md')
UI_OUT = os.path.join(ROOT, 'chat-knowledge', 'ui-names.generated.md')
LINKS_OUT = os.path.join(ROOT, 'chat-knowledge', 'app-links.generated.md')
LINKS_JSON_OUT = os.path.join(ROOT, 'assets', 'app-links.json')  # 공개 파일 — 경로 → 언어별 링크 글자뿐. chat.js 가 앱 모드 /ask 에서만 불러와 링크 글자를 정한다(모델이 쓴 글자는 버림)
SCREENS_FILE = 'docs/shoubill-screens.json'
# 링크 글자(언어별 — 모델이 흉내 내다 어순이 틀리지 않게 표에 완성형으로 낸다)
OPEN_TEXT = {'en': 'Open %s →', 'ko': '%s 열기 →', 'ja': '%sを開く →', 'zh-Hans': '打开%s →', 'zh-Hant': '開啟%s →', 'es': 'Abrir %s →'}
LINK_PATH_RE = re.compile(r'^[a-z]+(/[a-z0-9-]+){0,2}$')  # assets/chat.js 의 링크 허용 모양과 같다
CATALOG = 'ShouArchive/Localizable.xcstrings'
UI_LANGS = [('en', 'English'), ('ko', '한국어'), ('ja', '日本語'), ('zh-Hans', '简体中文'), ('zh-Hant', '繁體中文'), ('es', 'Español')]
AGENT_DIR = 'ShouArchive/Features/Agent/'

# 파일 → 영역 이름 (영어 · 챗봇이 영역별로 묶어 답하게)
AREAS = [
    ('AgentTools', 'Read: profiles, artifact inspection, App Store Connect status, TestFlight builds, reviews, API key list'),
    ('AgentProfileTools', 'Provisioning profiles, devices and certificates'),
    ('AgentActions', 'Profile downloads and renewal, attaching builds, What\'s New, review submission, review replies'),
    ('AgentStoreSetup', 'App Store setup: checklist, new versions, store listing text, screenshots'),
    ('AgentStoreAppInfo', 'App Store app info: categories, age rating, privacy policy URL, review details, release'),
    ('AgentTestFlight', 'TestFlight builds, test notes, beta review, testers'),
    ('AgentTestFlightGroups', 'TestFlight groups and build expiry'),
    ('AgentOfferCodes', 'App Store subscription offer codes (free coupons)'),
    ('AgentAnalytics', 'App Store analytics: downloads, sales and subscriptions collected on this Mac'),
    ('AgentLibraries', 'Library lookup: licenses, vulnerabilities, latest versions'),
    ('AgentPlayStore', 'Google Play: checklist, listing, images, contact, data safety, track release'),
    ('AgentPlayStoreMore', 'Google Play: status, reviews, tracks, deleting images'),
    ('AgentHistory', 'Build history, dev notes, to-dos'),
    ('AgentInfo', 'Inspection history and store news'),
    ('AgentProjects', 'Projects'),
    ('AgentWorkflows', 'Workflows: list, run, stop, answer a confirmation'),
    ('AgentWorkflowCreate', 'Workflows: create'),
    ('AgentWorkflowEdit', 'Workflows: edit, duplicate, delete'),
    ('AgentUpload', 'Upload destinations and uploading a file'),
    ('AgentOTA', 'OTA install pages and project caches'),
    ('AgentMessengers', 'Messenger (Slack, Discord, Telegram) setup help, test message and result notices'),
]

TOOL_RE = re.compile(r'MCPTool\(\s*name:\s*"(?P<name>[a-z_]+)",\s*title:\s*"(?P<title>(?:[^"\\]|\\.)*)",\s*description:\s*"(?P<desc>(?:[^"\\]|\\.)*)"')
FLAGS_RE = re.compile(r'usesNetwork:\s*(?:true|false)(?P<flags>(?:,\s*(?:isAction|destructive):\s*true)*)')
SET_RE = r'static let %s: Set<String> = \[(.*?)\]'


def git_show(app, ref, path):
    return subprocess.run(['git', '-C', app, 'show', '%s:%s' % (ref, path)], capture_output=True, text=True, check=True).stdout


def unescape(text):
    return text.replace('\\"', '"').replace('\\\\', '\\')


def one_line(desc, limit=230):
    """첫 문장(마침표 뒤 공백 + 대문자)까지, 길면 낱말 경계에서 자른다."""
    parts = re.split(r'(?<=[a-z0-9)])\. (?=[A-Z])', desc, maxsplit=1)
    text = parts[0].strip()
    if len(text) > limit:
        text = text[:limit].rsplit(' ', 1)[0].rstrip(',;:') + ' …'
    return text.rstrip('.') + '.'


def names_in_set(source, name):
    match = re.search(SET_RE % name, source, re.S)
    return set(re.findall(r'"([a-z_]+)"', match.group(1))) if match else set()


def build(app, ref):
    files = subprocess.run(['git', '-C', app, 'ls-tree', '-r', '--name-only', ref, AGENT_DIR], capture_output=True, text=True, check=True).stdout.split()
    settings = git_show(app, ref, AGENT_DIR + 'AgentSettings.swift')
    light = names_in_set(settings, 'lightTools')
    always_ask = names_in_set(settings, 'alwaysAskTools')
    by_file = {}
    for path in files:
        if not path.endswith('.swift'):
            continue
        source = git_show(app, ref, path)
        stem = os.path.basename(path)[:-len('.swift')]
        for match in TOOL_RE.finditer(source):
            flags = FLAGS_RE.search(source, match.end())
            flag_text = flags.group('flags') if flags else ''
            by_file.setdefault(stem, []).append({
                'name': match.group('name'),
                'desc': one_line(unescape(match.group('desc'))),
                'action': 'isAction' in flag_text,
                'destructive': 'destructive' in flag_text,
            })
    known = {stem for stem, _ in AREAS}
    unknown = sorted(set(by_file) - known)
    if unknown:
        sys.exit('영역 이름이 없는 파일이 있습니다 — tools/sync-chat-knowledge.py 의 AREAS 에 추가하세요: ' + ', '.join(unknown))
    total = sum(len(v) for v in by_file.values())
    reads = sum(1 for v in by_file.values() for t in v if not t['action'])
    version = re.search(r'\d+\.\d+\.\d+', ref).group(0)  # release/1.3.2 처럼 태그 전 브랜치여도 버전만 (태그 뒤 같은 커밋이면 출력이 같다)
    lines = [
        '<!-- based-on: %s -->' % version,
        '# ShouArchive MCP tools (generated from the app code, version %s)' % version,
        '',
        'Generated by tools/sync-chat-knowledge.py from the tool definitions in the app. Do not edit by hand.',
        '%d tools in total: %d read tools (never change anything, no approval) and %d action tools (change something; each opens an approval window unless its mode is "Run without approval").' % (total, reads, total - reads),
        'Marks: [read] reads only. [action] asks for approval by default. [action, light] changes only app data on this Mac and runs without approval by default. [action, irreversible] deletes or cannot be undone. [always asks] cannot be set to run without approval.',
        'The tool names are exact; if a visitor asks about a tool that is not listed here, say you cannot confirm it exists.',
    ]
    for stem, area in AREAS:
        tools = by_file.get(stem)
        if not tools:
            continue
        lines += ['', '## ' + area]
        for tool in tools:
            if not tool['action']:
                mark = 'read'
            else:
                marks = ['action']
                if tool['name'] in light:
                    marks.append('light')
                if tool['destructive']:
                    marks.append('irreversible')
                if tool['name'] in always_ask:
                    marks.append('always asks')
                mark = ', '.join(marks)
            lines.append('- %s [%s]: %s' % (tool['name'], mark, tool['desc']))
    return '\n'.join(lines) + '\n'

# (한국어 원문 열쇠, 문서(mcp.md · workflows.md)가 부르는 영어 — 앱의 영어와 같아야 함). 영어를 None 으로 두면 비교하지 않는다.
# 'MCP' 처럼 번역이 없는 이름은 LITERAL_NAMES 에 둔다.
LITERAL_NAMES = ['MCP', 'CI/CD', 'OTA', 'Sparkle appcast', 'Mac Direct Distribution', 'Godot']
UI_NAMES = [
    # 메뉴 · 화면 · 작은 막대
    ('도구', 'Tools'), ('프로젝트', 'Project'), ('워크플로', 'Workflows'), ('설정', 'Settings'), ('라이선스', 'License'), ('계획', 'Plans'),
    ('실행 도구 · 승인', 'Run tools · approvals'), ('연결 설정', 'Connection settings'),
    # 스위치 · 승인
    ('AI 도구 연결 허용', 'Allow AI tools to connect'), ('실행 요청 허용', 'Allow action requests'),
    ('메신저로도 승인 받기', 'Also approve from a messenger'), ('최근 실행 요청', 'Recent action requests'),
    ('승인 후 실행', 'Run after approval'), ('승인 없이 실행', 'Run without approval'), ('쓰지 않음', "Don't use"), ('승인 생략', 'Approval skipped'),
    ('승인하기', 'Approve'), ('거절하기', 'Reject'),
    # AI 도구에 설치
    ('AI 도구에 설치', 'Install in AI tool'), ('설치', 'Install'), ('다시 설치', 'Reinstall'), ('제거', 'Remove'),
    ('설치됨', 'Installed'), ('설치 안 됨', 'Not installed'), ('이 Mac 에서 찾지 못함', 'Not found on this Mac'),
    # 워크플로
    ('새 워크플로…', 'New Workflow…'), ('처음부터 실행', 'Run from Start'), ('값 넣고 실행…', 'Run with Values…'),
    ('기본 템플릿', 'Built-in Templates'), ('내 템플릿', 'My Templates'), ('템플릿으로 저장', 'Save as Template'),
    ('실행 전에 확인 받기', None), ('확인 후 계속', 'Confirm and Continue'), ('검증만', 'Verify only'), ('스토어 최신 + 1', 'Store latest + 1'),
    ('CI/CD 켜기', 'Turn On CI/CD'), ('발급 방법', 'How to Get These'), ('Godot 내보내기', 'Godot export'),
    ('이 버전의 새로운 기능', None), ('테스트할 내용', None),
    # 시작하기 (1.3.2 — 대시보드 「시작하기」 칸 · getting-started.md)
    ('프로젝트 폴더로 등록…', 'Register a project folder…'), ('프로젝트 목록', 'Project list'), ('Android 만 써요 · 건너뛰기', 'Android only · skip'),
    ('시작하기', 'Get Started'), ('샘플 파일 검사', 'Inspect a sample file'), ('시작하기 가이드 보기', 'Show Getting Started Guide'),
    ('API 키', 'API Key'), ('키', 'Keys'), ('프로파일', 'Profile'), ('산출물 검사', 'Artifact Inspection'),
    # 노드
    ('트리거', 'Trigger'), ('테스트', 'Test'), ('컴파일', 'Compile'), ('서명 · 프로파일', 'Signing · Profile'), ('배포 파일 만들기', 'Make Distribution File'),
    ('산출물 검사', 'Artifact Inspection'), ('OTA 배포', 'OTA Distribution'), ('App Store 업로드', 'App Store Upload'),
    ('App Store 정보 입력', 'App Store Info'), ('TestFlight 배포', 'TestFlight Distribution'), ('심사 제출', 'Submit for Review'),
    ('APK · AAB 만들기', 'Build APK · AAB'), ('Play 업로드', 'Play Upload'), ('다른 곳에 올리기', 'Upload Elsewhere'), ('명령 실행', 'Run Command'),
    # 기본 템플릿 이름
    ('Ad Hoc 테스트 배포', 'Ad Hoc Test Distribution'), ('Enterprise 배포', 'Enterprise Distribution'),
    ('TestFlight 베타 배포', 'TestFlight Beta Distribution'), ('Google Play 업로드', 'Google Play Upload'),
    ('개발 빌드 (CI/CD)', None), ('베타 (CI/CD)', None), ('출시 (CI/CD)', None),
]


def catalog_value(strings, key, lang):
    entry = strings.get(key)
    if entry is None:
        return None
    if lang == 'ko':  # 한국어가 원문이라 열쇠가 곧 글자 — plans.schedule.title 처럼 식별자 열쇠는 카탈로그의 ko 값
        return entry.get('localizations', {}).get('ko', {}).get('stringUnit', {}).get('value') or key
    return entry.get('localizations', {}).get(lang, {}).get('stringUnit', {}).get('value')


def build_ui_names(app, ref):
    strings = json.loads(git_show(app, ref, CATALOG))['strings']
    rows, problems, warnings = [], [], []
    for key, doc_en in UI_NAMES:
        values = [catalog_value(strings, key, lang) for lang, _ in UI_LANGS]
        if values[1] is None:
            problems.append('카탈로그에 열쇠가 없음: ' + key)
            continue
        missing = [UI_LANGS[i][0] for i, v in enumerate(values) if not v]
        if missing:
            problems.append('번역이 비어 있음: %s (%s)' % (key, ', '.join(missing)))
            continue
        if doc_en is not None and values[0] != doc_en:
            warnings.append('문서는 「%s」, 앱 영어는 「%s」 (열쇠 「%s」)' % (doc_en, values[0], key))
        rows.append(values)
    for name in LITERAL_NAMES:
        rows.append([name] * len(UI_LANGS))
    seen, unique = set(), []
    for row in rows:  # 같은 영어 · 같은 줄은 한 번만
        if tuple(row) not in seen:
            seen.add(tuple(row))
            unique.append(row)
    lines = [
        '<!-- based-on: %s -->' % re.search(r'\d+\.\d+\.\d+', ref).group(0),  # 브랜치 이름이면 그 안의 버전(예: feature/…_1.3.2 → 1.3.2)
        '# App screen and button names in each language (generated from the app, version %s)' % ref,
        '',
        'Generated by tools/sync-chat-knowledge.py from the app\'s Localizable.xcstrings. Do not edit by hand.',
        'The app shows these names in the language of the Mac. When you name a screen, menu, button, switch or workflow node of the app, use the name in the visitor\'s reply language from this table, written the way the app shows it (quoted with 「」 in Korean and Japanese, “ ” in other languages; menu paths joined with ›, for example Tools › MCP). If a name is not in the table, use the English name.',
        '',
        '| ' + ' | '.join(name for _, name in UI_LANGS) + ' |',
        '|' + '---|' * len(UI_LANGS),
    ]
    for row in unique:
        lines.append('| ' + ' | '.join(v.replace('|', '/') for v in row) + ' |')
    return '\n'.join(lines) + '\n', problems, warnings


def build_app_links(app, ref):
    """화면 링크 표 — 앱의 docs/shoubill-screens.json + 그 ref 의 Localizable.xcstrings. 열쇠 없음 · 번역 비음 · 모양 틀림 · 중복은 실패."""
    version = re.search(r'(\d+\.\d+\.\d+)', ref)
    if not version:
        return None, ['ref 「%s」 에서 버전(x.y.z)을 읽지 못함 — 브랜치 이름에도 _1.3.2 · epic/1.3.2 처럼 버전이 있어야 합니다' % ref], None
    try:
        screens = json.loads(git_show(app, ref, SCREENS_FILE))
    except subprocess.CalledProcessError:
        return None, ['앱 %s 에 %s 가 없습니다' % (ref, SCREENS_FILE)], None
    strings = json.loads(git_show(app, ref, CATALOG))['strings']
    rows, problems, seen = [], [], set()
    for item in screens:
        path, keys = item.get('path', ''), item.get('titleKeys') or []
        if not LINK_PATH_RE.match(path):
            problems.append('경로 모양이 틀림: ' + repr(path))
            continue
        if path in seen:
            problems.append('경로가 두 번: ' + path)
        seen.add(path)
        if not keys:
            problems.append('titleKeys 가 비어 있음: ' + path)
            continue
        crumbs = []
        for lang, _ in UI_LANGS:
            parts = [k if k in LITERAL_NAMES else catalog_value(strings, k, lang) for k in keys]  # MCP 처럼 번역 없는 이름은 그대로
            if not all(parts):
                problems.append('카탈로그에 없거나 번역이 빔: %s (%s)' % (' › '.join(keys), lang))
                break
            crumbs.append(' › '.join(parts))
        else:
            rows.append((path, [OPEN_TEXT[lang] % c for (lang, _), c in zip(UI_LANGS, crumbs)]))
    lines = [
        '<!-- based-on: %s -->' % version.group(1),
        '# Screen links: open a screen in the app (generated from the app, source %s)' % ref,
        '',
        'Generated by tools/sync-chat-knowledge.py from docs/shoubill-screens.json and Localizable.xcstrings of the app. Do not edit by hand.',
        'Each row is one screen the app can open from this chat. The link target is shouarchive://open/<path>. The language columns hold the complete LINK TEXT (the screen name as the app shows it, menu path joined with ›, plus the opening word of that language): write the link as [<text from the column of the reply language>](<link>), copying the text exactly, for example [Open Tools › CI/CD →](shouarchive://open/tools/cicd).',
        'Use only the paths in this table, exactly as written. A path that is not in this table does not exist: never invent or modify one. Pick the name from the column of the reply language.',
        'Only when the LANGUAGE note says the visitor asks from inside the app with version 1.3.2 or newer. The links only open a screen (project/* screens act on the project the visitor has selected); they never do anything else.',
        '',
        '| link | ' + ' | '.join(name for _, name in UI_LANGS) + ' |',
        '|---|' + '---|' * len(UI_LANGS),
    ]
    for path, crumbs in rows:
        lines.append('| shouarchive://open/%s | ' % path + ' | '.join(c.replace('|', '/') for c in crumbs) + ' |')
    table = {path: dict(zip([code for code, _ in UI_LANGS], texts)) for path, texts in rows}
    return '\n'.join(lines) + '\n', problems, json.dumps(table, ensure_ascii=False, indent=1, sort_keys=True) + '\n'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--app', required=True, help='앱 저장소 경로 (체크아웃하지 않고 git show 로만 읽는다)')
    ap.add_argument('--ref', required=True, help='릴리스 태그 (예: 1.3.1) — 태그 전에는 release/x.y.z (이름에 버전이 있어야 한다)')
    ap.add_argument('--links-ref', help='화면 링크 표를 읽을 앱 ref (없으면 --ref). 1.3.2 태그 전에는 feature/shoubill-links_1.3.2 → epic/1.3.2 → 1.3.2')
    ap.add_argument('--links-app', help='화면 링크 표를 읽을 앱 저장소 (없으면 --app — 시험용)')
    ap.add_argument('--check', action='store_true')
    args = ap.parse_args()
    app = os.path.expanduser(args.app)
    expected = build(app, args.ref)
    links_ref = args.links_ref or args.ref  # UI 이름 표 · 화면 링크 표는 같은 ref(1.3.2 의 새 화면 이름이 있는 쪽)에서 읽는다
    ui_expected, problems, warnings = build_ui_names(os.path.expanduser(args.links_app or args.app), links_ref)
    for w in warnings:
        print('경고(문서 ↔ 앱 영어):', w, file=sys.stderr)
    if problems:
        sys.exit('UI 이름 표를 만들 수 없습니다:\n  ' + '\n  '.join(problems))
    links_expected, links_problems, links_json = build_app_links(os.path.expanduser(args.links_app or args.app), links_ref)
    if links_problems:
        sys.exit('화면 링크 표를 만들 수 없습니다:\n  ' + '\n  '.join(links_problems))
    targets = [(OUT, expected, 'MCP 도구 목록'), (UI_OUT, ui_expected, 'UI 이름 표'), (LINKS_OUT, links_expected, '화면 링크 표'), (LINKS_JSON_OUT, links_json, '링크 글자 JSON')]
    if args.check:
        bad = [path for path, text, _ in targets if (open(path, encoding='utf-8').read() if os.path.exists(path) else None) != text]
        if bad:
            print('%s 가 앱 %s 의 코드와 다릅니다 — python3 tools/sync-chat-knowledge.py --app <앱 저장소> --ref %s --links-ref %s 를 실행하세요.' % (', '.join('chat-knowledge/' + os.path.basename(p) for p in bad), args.ref, args.ref, links_ref))
            sys.exit(1)
        print('MCP 도구 목록 · UI 이름 표가 앱 %s, 화면 링크 표가 앱 %s 와 같습니다 (%d자 · %d자 · %d자)' % (args.ref, links_ref, len(expected), len(ui_expected), len(links_expected)))
        return
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    for path, text, _ in targets:
        open(path, 'w', encoding='utf-8').write(text)
        print('%s — %d자 (앱 %s)' % (os.path.relpath(path, ROOT), len(text), args.ref))

if __name__ == '__main__':
    main()
