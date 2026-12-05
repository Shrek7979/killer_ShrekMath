"""킬러 분석학 · 수학 — 사이트 빌드 스크립트

입력
  src/bank/q*_final.json   수능형 창작문항 은행 (한글 수식 문법)
  anatomy/<문항id>.json    교사가 쓰는 완전 분석 파일 (LaTeX 문법, 선택)
  template.html            앱 템플릿

출력
  site/index.html, site/list.json, site/data/NNN.json   → 정적 호스팅(Cloudflare Pages/Workers 등)용
  killer-math.html                                        → 데이터를 한 파일에 넣은 단일 파일(공유·아티팩트용)

실행:  python3 build.py
"""
import json, re, glob, os, html, shutil, base64
import hwptex
from hwptex import convert_text, hwp2tex

ROOT = os.path.dirname(os.path.abspath(__file__))
BANK_ORDER = os.path.join(ROOT, 'src/bank_order.json')   # 문항 번호(#q번호, 학습 기록 키)를 고정하는 파일 순서


def bank_files():
    """은행 파일 순서: order.json 에 적힌 순서를 지키고, 처음 보는 파일은 맨 뒤에 붙인 뒤 order.json 을 갱신한다.
    (파일 이름 순으로만 정렬하면 이름이 앞서는 새 파일이 들어올 때 기존 문항 번호가 밀린다.)"""
    q = sorted(glob.glob(os.path.join(ROOT, 'src/bank/q*_final.json')))
    xs = {os.path.basename(f): f for f in glob.glob(os.path.join(ROOT, 'src/bank/x_*.json'))}
    order = json.load(open(BANK_ORDER, encoding='utf-8')) if os.path.exists(BANK_ORDER) else sorted(xs)
    order = [n for n in order if n in xs] + sorted(n for n in xs if n not in order)
    json.dump(order, open(BANK_ORDER, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    return q + [xs[n] for n in order]


BANK = bank_files()
ANAT = os.path.join(ROOT, 'anatomy')
SITE = os.path.join(ROOT, 'site')

ESSX_BASE = 'https://raw.githubusercontent.com/Shrek7979/killer_ShrekMath/essay-img/img/'   # 논술 문제은행 이미지(essx/…) — 용량 때문에 이 저장소의 essay-img 브랜치에 따로 둔다 (src/essay/render_bank.py)
MIN_STARS = 3   # 이 난도 이상만 사이트에 올린다 (완전 분석 파일이 있는 문항은 항상 포함)
TYPE_OF = {'20': '20번형', '21': '21번형', '29': '29번형', '30': '30번형'}
TYPE_DESC = {
    '20': '공통 4점 · 대수 고난도', '21': '공통 4점 · 미적분Ⅰ 최고난도',
    '29': '선택 단답형 · 미적분Ⅱ', '30': '선택 단답형 · 미적분Ⅱ 최고난도',
}

# 문장 분리: "…다. ", "…자. ", "…시오. " 뒤에서 자른다. 수식 안의 소수점은 공백이 따라오지 않아 안전하다.
SENT = re.compile(r'(?<=[다자오])\.\s+(?=\S)')


def split_sentences(p):
    parts = SENT.split(p)
    # 잘린 자리에 마침표 복원
    parts = [s if (i == len(parts) - 1 or s.endswith(('.', '?', ']', ')'))) else s + '.' for i, s in enumerate(parts)]
    # "[4점]" 같은 배점 표시는 앞 문장에 붙인다
    out = []
    for s in parts:
        if re.fullmatch(r'\[\d점\]', s) and out:
            out[-1] += ' ' + s
        else:
            out.append(s)
    return out


def conv_block(b):
    """은행 블록 → 사이트 블록 (수식 LaTeX로 변환)"""
    kind = b[0]
    if kind == 'p':
        return {'t': 'p', 'sents': split_sentences(convert_text(b[1]))}
    if kind == 'eq':
        return {'t': 'eq', 'tex': hwp2tex(b[1])}
    if kind == 'box':
        return {'t': 'box', 'items': [convert_text(x) for x in b[1]]}
    if kind == 'table':
        return {'t': 'table', 'rows': [[convert_text(c) for c in r] for r in b[1]]}
    return {'t': 'p', 'sents': [convert_text(str(b[1]))]}


def build_conds(blocks):
    """본문의 문장 하나하나를 조건 C1, C2…로 번호 붙인다 (풀이 단계·함정 카드와 연결용)"""
    conds = []
    for bi, b in enumerate(blocks):
        if b['t'] == 'p':
            for si, s in enumerate(b['sents']):
                conds.append({'id': f'C{len(conds)+1}', 'at': [bi, si], 'text': s})
        elif b['t'] == 'box':
            for si, s in enumerate(b['items']):
                conds.append({'id': f'C{len(conds)+1}', 'at': [bi, si], 'text': s})
        elif b['t'] == 'eq':
            conds.append({'id': f'C{len(conds)+1}', 'at': [bi, 0], 'text': '$' + b['tex'] + '$'})
    return conds


def load_overlay(qid):
    p = os.path.join(ANAT, qid + '.json')
    if os.path.exists(p):
        with open(p, encoding='utf-8') as f:
            return json.load(f)
    return {}


def make_item(num, q, type_code):
    ov = load_overlay(q['id'])
    qtype = q.get('type') or TYPE_OF.get(type_code, (type_code or '') + '번형')
    tdesc = TYPE_DESC[type_code] if type_code in TYPE_DESC else f"{q['subject']} · 수능 {qtype} 자리의 고난도"
    blocks = [conv_block(b) for b in q['body']]
    conds = build_conds(blocks)
    for c in conds:                       # 교사 분석 파일의 조건 설명 합치기
        o = ov.get('conds', {}).get(c['id'], {})
        c['label'] = o.get('label', '')
        c['why'] = o.get('why', '')
        c['uses'] = o.get('uses', [])

    if ov.get('steps'):
        steps = [{'n': i + 1, 'text': s['text'], 'uses': s.get('uses', []), 'title': s.get('title', '')}
                 for i, s in enumerate(ov['steps'])]
    else:
        steps = []
        for i, b in enumerate(q['solution']):
            cb = conv_block(b)
            text = ' '.join(cb['sents']) if cb['t'] == 'p' else ('$$' + cb['tex'] + '$$' if cb['t'] == 'eq' else ' / '.join(cb['items']))
            steps.append({'n': i + 1, 'text': text, 'uses': [], 'title': ''})

    full = bool(ov.get('traps')) and bool(ov.get('conds'))
    return {
        'num': num, 'id': q['id'], 'subject': q['subject'],
        'type': qtype, 'typeDesc': tdesc, 'stars': q.get('stars', 3),
        'standards': q.get('standards', []),
        'source': ov.get('source', q.get('source', f'ShrekMath 창작 · 수능 {qtype}')),
        'rate': ov.get('rate', ''), 'wrong': ov.get('wrong', ''),
        'answer': q['answer'], 'full': full,
        'body': blocks, 'conds': conds,
        'intro': ov.get('intro', [convert_text(x) for x in q.get('intro', [])]),
        'topic': convert_text(q['topic']) if '$' in q['topic'] else q['topic'],
        'concepts': ov.get('concepts', []),
        'steps': steps,
        'traps': ov.get('traps', []),
        'variants': ov.get('variants', []),
        'line': ov.get('line', ''),
        'note': ov.get('note', ''),
    }


def joinlines(ls):
    """채점 기준: 줄이 중간에 끊긴 문장은 이어 붙인다"""
    out = []
    for t in ls:
        if out and not re.match(r'^[-·•(\d○※]', t) and not re.search(r'[.다함음임됨\)]\s*$', out[-1]):
            out[-1] += ' ' + t
        else:
            out.append(t)
    return out


# 논술 난도 배지 (최고난도 3 · 고난도 2 · 표준 1) — 대학·계열 기준
#  최고난도: 의·치·약학 계열, 서울대·KAIST·연세대(신촌)·고려대(서울)
#  고난도  : 서강·성균관·한양(서울)·중앙·경희·서울시립·이화·건국·동국·인하·아주·부산·경북·가톨릭·숙명·홍익(서울)·한국외대(서울)·울산, 자체 모의(ShrekMath)
#  표준    : 그 밖의 대학(캠퍼스)
ESSAY_TOP = ('서울대학교', 'KAIST', '연세대학교', '고려대학교')
ESSAY_HIGH = ('서강대학교', '성균관대학교', '한양대학교', '중앙대학교', '경희대학교', '서울시립대학교', '이화여자대학교', '건국대학교',
              '동국대학교', '인하대학교', '아주대학교', '부산대학교', '경북대학교', '가톨릭대학교', '숙명여자대학교', '홍익대학교',
              '한국외국어대학교', '울산대학교', 'ShrekMath')
ESSAY_BRANCH = ('미래', '세종', 'ERICA', '글로벌', '천안')


_EREVIEW = None
def essay_lvl(e):
    """난도 배지: 검토한 세트(src/essay/review.json의 ★)는 ★4 이상 최고난도 · ★3~3.5 고난도 · 그 아래 표준, 검토 전 세트는 대학·계열 기준"""
    global _EREVIEW
    if _EREVIEW is None:
        p = os.path.join(ROOT, 'src/essay/review.json')
        _EREVIEW = json.load(open(p, encoding='utf-8')) if os.path.exists(p) else {}
    r = _EREVIEW.get(str(e['num']))
    if r:
        return 3 if r['stars'] >= 4 else 2 if r['stars'] >= 3 else 1
    return essay_level(e['univ'])


def essay_level(univ):
    if re.search(r'의예|의학|의대|의약|의[·․・]약|의치|치의|약학|의과', univ):
        return 3
    base = re.sub(r'\(.*', '', univ).strip()
    branch = any(b in univ for b in ESSAY_BRANCH)
    if not branch and any(base.startswith(u) for u in ESSAY_TOP):
        return 3
    if not branch and any(base.startswith(u) for u in ESSAY_HIGH):
        return 2
    return 1


_ELAB = re.compile(r'\$[^$]{1,8}\$|[A-Za-z]|-?\d+(\.\d+)?')
def essay_clean(lines):
    """논술 원문 정리: 그림 라벨·표 칸 조각(짧은 수식 한 줄이 3줄 이상 이어짐)은 한 줄로 모으고 '※ 제시문을 읽고…' 안내문은 뺀다"""
    for k, t in enumerate(lines):   # 원문 판권(집필·편집·표지 담당자 명단)은 싣지 않는다
        if t.strip() in ('집필', '집필진', '편집', '감수', '표지', '발행'):
            lines = lines[:k]; break
    out, run = [], []
    for t in lines + [None]:
        if t is not None and _ELAB.fullmatch(t.strip()):
            run.append(t); continue
        if len(run) < 3:
            out += run
        else:   # 그림 라벨·표 칸이 한 줄씩 흩어진 것: 한 줄로 모은다 (표 값은 남기고 세로로 늘어지지 않게)
            core = {re.sub(r'[\s`$]|rm|\\mathrm|[{}]', '', x) for x in run}
            out.append('[그림]' if {'x', 'y'} <= core and core & {'O', 'o'} else ' '.join(x.strip() for x in run))   # 좌표축 라벨(O, x, y)이 있으면 그래프 그림
        run = []
        if t is None:
            break
        if re.fullmatch(r'\s*※\s*제시문을 읽고 (문제|물음)에 답하시오\.?\s*', t) or re.fullmatch(r'\s*(\d+\)?\s*)?\S*(대학교|KAIST)(\s*입학처)?\s*홈페이지\s*', t) or re.fullmatch(r'\s*(발행일\s*\d{4}년.*|인쇄처.*|발행처.*|\d{4}학년도 수리논술 나침반.*)', t):
            continue
        out.append(t)
    return out


def essay_rubric(ans):
    """예시답안 끝에 붙은 채점표 행(‘…할 수 있다.’ 다음 줄에 배점 숫자)을 채점 기준으로 옮긴다"""
    pairs = [k for k in range(1, len(ans)) if re.fullmatch(r'\s*\d{1,2}\s*', ans[k]) and re.search(r'(있다|한다|된다|이다)\.\s*$', ans[k - 1])]
    if len(pairs) < 2:
        return ans, []
    drop = set(pairs) | {k - 1 for k in pairs}
    k = min(pairs) - 2
    while k >= 0 and re.fullmatch(r'\s*(하위|문항|하위 문항|채점 (기준|요소)|배점|평가 (요소|내용))\s*', ans[k]):
        drop.add(k); k -= 1
    return [t for k, t in enumerate(ans) if k not in drop], [f"{ans[k - 1].strip()} ({ans[k].strip()}점)" for k in pairs]


def essay_items():
    """src/essay/items_*.json (parse_essay.py 결과) → 사이트용 논술 문항"""
    out = []
    # 학생 기록이 번호(num)로 저장되므로 실은 순서를 고정한다: 시즌 18(#1~99) → 16(#100~199) → 15 → 17 → 그 밖의 새 시즌
    ORDER = ['items_18.json', 'items_16.json', 'items_15.json', 'items_17.json']
    files = glob.glob(os.path.join(ROOT, 'src/essay/items_*.json'))
    for f in sorted(files, key=lambda f: (ORDER.index(os.path.basename(f)) if os.path.basename(f) in ORDER else len(ORDER), f)):
        with open(f, encoding='utf-8') as fp:
            for it in json.load(fp):
                ct = convert_text
                hwptex.SPACED = True
                subs = []
                for sub in it['subs']:
                    ans, rub = essay_rubric(essay_clean(sub['answer']))
                    subs.append({'k': sub['k'], 'label': sub['label'], 'points': sub['points'],
                                 'text': [ct(t) for t in essay_clean(sub['text'])],
                                 'answer': [ct(t) for t in ans], 'rubric': [ct(t) for t in essay_clean(joinlines(sub['rubric'])) + rub if not re.fullmatch(r'\s*(하위|문항|하위 문항|배점|채점 기준)\s*', t)]})
                head = re.sub(r'^\[[^\]]*\]\s*', '', it['head'] or '')
                passage = [t for t in it['passage'] if t.strip() != head.strip()]
                topic = (it['info'] or {}).get('concepts', '')
                ms = re.search(r'items_(\d+)', f)
                season = it.get('season') or (int(ms.group(1)) if ms else None)
                out.append({
                    'num': len(out) + 1, 'id': it['id'], 'univ': it['univ'], 'n': it['n'], 'year': it.get('year') or 2008 + season,
                    'title': it.get('title') or (f"문제 {it['n']}" + (f" · {it['points']}점" if it['points'] else '')),
                    'head': ct(head), 'points': it['points'], 'minutes': it['minutes'], 'info': it['info'],
                    'pre': [ct(t) for t in essay_clean(it['pre'])], 'passage': [ct(t) for t in essay_clean(passage)],
                    'subs': subs, 'answer': [ct(t) for t in essay_clean(it['answer'])], 'rubric': [ct(t) for t in essay_clean(joinlines(it['rubric']))],
                    'field': (topic.split(',')[0].strip() if topic else ''),
                })
                if it.get('qimg'):   # PDF에서 이미지로 실은 문항(시즌 17·문제은행): 문제지·예시답안 원본 이미지
                    out[-1]['qimg'] = it['qimg']; out[-1]['aimg'] = it.get('aimg', [])
                for k in ('src', 'alink'):   # 문제은행(items_zz_bank): 이미지는 별도 저장소(essx/), 영상 해설 링크
                    if it.get(k): out[-1][k] = it[k]
    hwptex.SPACED = False
    return out


def japan_items(start=1, extra=False):
    """src/japan/index.json + img/ → 일본 대학 문제 목록 (이미지 기반)
    extra=False: ★4 이상(처음 실은 문항) / extra=True·'pick3.json': 1차 ★3 추가분 / 'pick_b2.json': 2차 추가분(★3·★2) / 'pick_c3.json': 3차 추가분(★2).
    학생 기록이 번호(num)로 저장되므로 추가분은 기존 번호 뒤에 이어 매긴다."""
    p = os.path.join(ROOT, 'src/japan/index.json')
    if not os.path.exists(p):
        return []
    def ids_of(name):
        pk = os.path.join(ROOT, 'src/japan', name)
        return set(json.load(open(pk, encoding='utf-8'))['ids']) if os.path.exists(pk) else set()
    if extra is True:
        extra = 'pick3.json'
    allpick = ids_of('pick3.json') | ids_of('pick_b2.json') | ids_of('pick_c3.json')
    jp = os.path.join(ROOT, 'src/japan/ja.json')
    JA = json.load(open(jp, encoding='utf-8')) if os.path.exists(jp) else {}   # 일본어 번역 + 유사문항(시범)
    pick = ids_of(extra) if extra else set()
    out = []
    for x in json.load(open(p, encoding='utf-8')):
        if extra:
            if x['id'] not in pick:
                continue
        elif x['id'] in allpick or x['stars'] < 4:
            continue
        q = [f"jp/{x['id']}-q{k}.webp" for k in range(len(x['pages']))]
        s = [f"jp/{x['id']}-s{k}.webp" for k in range(len(x['spages']))]
        if not all(os.path.exists(os.path.join(ROOT, 'src/japan/img', os.path.basename(f))) for f in q + s):
            continue
        univ, _, track = x['univ'].partition('·')
        text = re.sub(r'[\u200b\ue000-\uf8ff]', '', x['text']).strip()
        out.append({'num': start + len(out), 'id': x['id'], 'year': x['year'], 'num0': x['num'], 'stars': x['stars'],
                    'univ': univ.strip(), 'track': track.strip() or '이과', 'subj': x['subj'] or '', 'text': text[:90],
                    'qimg': q, 'simg': s})
        if x['id'] in JA:
            out[-1]['ja'] = JA[x['id']]['ja']
            out[-1]['sim'] = JA[x['id']]['sim']
    return out


def past_items(start, extra=False):
    """src/past/index.json + answers.json + img/ → 평가원 기출 킬러(2022~2026학년도) 목록. 일본관과 같은 이미지 기반 구조(kind='past')"""
    p = os.path.join(ROOT, 'src/past/index.json')
    if not os.path.exists(p):
        return []
    ans = json.load(open(os.path.join(ROOT, 'src/past/answers.json'), encoding='utf-8'))
    ep = os.path.join(ROOT, 'src/past/en.json')
    EN = json.load(open(ep, encoding='utf-8')) if os.path.exists(ep) else {}   # 영어 번역(시범)
    MON = {'6월': '6월 모의평가', '9월': '9월 모의평가', '11월': '수능'}
    out = []
    for x in json.load(open(p, encoding='utf-8')):
        if bool(x.get('add')) != extra:   # add=1: 2026-11 추가분(공통 11~13, 확통·기하 28·29) — 번호는 뒤에 이어서
            continue
        f = f"past/{x['id']}.webp"
        if not os.path.exists(os.path.join(ROOT, 'src/past/img', os.path.basename(f))):
            continue
        key = x['id'].split('-')[2]
        a = ans.get(f"{x['year']}-{x['month'][:-1].zfill(2)}", {}).get(key)
        subj = {'공통': '공통', '확률과 통계': '확률과 통계', '미적분': '미적분Ⅱ', '기하': '기하'}[x['part']]
        out.append({'num': start + len(out), 'kind': 'past', 'id': x['id'], 'year': x['year'], 'month': x['month'], 'num0': x['num'], 'stars': x['stars'],
                    'univ': f"{x['year']}학년도 {MON[x['month']]}", 'track': f"{x['part']} {x['num']}번", 'part': x['part'], 'subj': subj,
                    'text': f"{x['year']}학년도 {MON[x['month']]} {x['part']} {x['num']}번", 'qimg': [f], 'simg': [],
                    'answer': a, 'choice': x['choice']})
        if x['id'] in EN:
            out[-1]['en'] = EN[x['id']]
        if x['id'] in PAST_SIM:
            out[-1]['sim'] = sim_of(PAST_SIM[x['id']])
    return out


# ── 기출관 유사문항(쌍둥이 문제): src/past/sim/batch*.py 의 S = {id: dict(q, ch, a, sol)} ──
CIRC = '①②③④⑤'


def _load_sims():
    import glob, importlib.util
    S = {}
    for f in sorted(glob.glob(os.path.join(ROOT, 'src/past/sim/batch*.py'))):
        spec = importlib.util.spec_from_file_location('b', f); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
        S.update(m.S)
    return S


PAST_SIM = _load_sims()


def sim_blocks(html):
    """유사문항 문자열(KaTeX $…$, <br>, 조건 상자 [[…]]) → 화면 블록 [{p:…},{box:[…]}]"""
    out = []
    for part in re.split(r'(\[\[.*?\]\])', html, flags=re.S):
        if part.startswith('[['):
            out.append({'box': [l.strip() for l in re.split(r'<br\s*/?>', part[2:-2]) if l.strip()]})
        else:
            for line in re.split(r'<br\s*/?>', part):
                line = line.strip()
                if line: out.append({'p': line})
    return out


def sim_of(m):
    q = sim_blocks(m['q'])
    if m.get('ch'): q.append({'ch': [(c.strip()[1:-1] if c.strip().startswith('$') and c.strip().endswith('$') else c).replace('\\frac', '\\dfrac') for c in m['ch']]})
    ans = f"{CIRC[m['a'] - 1]} {m['ch'][m['a'] - 1]}" if m.get('ch') else f"${m['a']}$"
    return {'ko': q, 'ans': {'ko': ans}, 'sol': {'ko': sim_blocks(m['sol'])}}


ART_EXT = ('.webp', '.png', '.jpg', '.jpeg')


def art_path(key):
    """src/art/<key>.<ext> 가 있으면 사이트 경로(art/<key>.<ext>) 반환"""
    for ext in ART_EXT:
        p = os.path.join(ROOT, 'src/art', key + ext)
        if os.path.exists(p):
            return 'art/' + key + ext
    return ''


def copy_art():
    """src/art/ (문항별) 와 src/art/cat/ (주제별) 를 site/art/ 로"""
    import shutil
    dst = os.path.join(SITE, 'art'); shutil.rmtree(dst, ignore_errors=True)
    cats = {}
    for sub in ('', 'cat'):
        src = os.path.join(ROOT, 'src/art', sub)
        if not os.path.isdir(src):
            continue
        os.makedirs(os.path.join(dst, sub), exist_ok=True)
        for f in os.listdir(src):
            if f.lower().endswith(ART_EXT):
                shutil.copy(os.path.join(src, f), os.path.join(dst, sub, f))
                if sub == 'cat':
                    cats[os.path.splitext(f)[0]] = 'art/cat/' + f
    return cats


def snip_blocks(body):
    """카드 썸네일용 문항 발췌: 첫 수식·박스 조건과 그 앞뒤 문장 (없으면 앞 두 문장)"""
    flat = []
    for b in body:
        if b['t'] == 'p':
            flat += [{'t': 'p', 's': s} for s in b['sents']]
        elif b['t'] == 'eq':
            flat.append({'t': 'eq', 'tex': b['tex']})
        elif b['t'] == 'box':
            flat.append({'t': 'box', 'items': b['items'][:3]})
    k = next((i for i, x in enumerate(flat) if x['t'] != 'p'), None)
    return flat[max(0, k - 1):k + 2] if k is not None else flat[:2]


def essay_snip(e):
    lines = [s for s in (e['pre'] + e['passage']) if s.strip() and '[그림]' not in s] or ([e['head']] if e.get('head') else [])
    return [{'t': 'p', 's': s} for s in lines[:4]]


def encrypt_payload(obj, password):
    """AES-GCM + PBKDF2. 페이지의 unlockData()와 짝."""
    import base64, secrets, hashlib
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    salt = secrets.token_bytes(16); iv = secrets.token_bytes(12); iters = 200000
    key = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt, iters, 32)
    data = AESGCM(key).encrypt(iv, json.dumps(obj, ensure_ascii=False).encode('utf-8'), None)
    b64 = lambda b: base64.b64encode(b).decode()
    return {'salt': b64(salt), 'iv': b64(iv), 'iter': iters, 'data': b64(data)}


APP_PACKAGE = 'com.shrekmath.killermath'   # 플레이스토어 패키지 이름 (한 번 올리면 바꿀 수 없음)


def write_app_files():
    """안드로이드 앱(TWA)·PWA 용 파일: 서비스 워커, 개인정보처리방침, Digital Asset Links"""
    import time
    sw = open(os.path.join(ROOT, 'src', 'app', 'sw.js'), encoding='utf-8').read()
    with open(os.path.join(SITE, 'sw.js'), 'w', encoding='utf-8') as f:
        f.write(sw.replace('__VERSION__', time.strftime('%Y%m%d%H%M%S')))
    shutil.copy2(os.path.join(ROOT, 'src', 'app', 'privacy.html'), os.path.join(SITE, 'privacy.html'))
    fp = os.path.join(ROOT, 'src', 'app', 'sha256.txt')
    if os.path.exists(fp):
        fps = [l.strip() for l in open(fp, encoding='utf-8') if l.strip() and not l.startswith('#')]
        os.makedirs(os.path.join(SITE, '.well-known'), exist_ok=True)
        with open(os.path.join(SITE, '.well-known', 'assetlinks.json'), 'w', encoding='utf-8') as f:
            json.dump([{'relation': ['delegate_permission/common.handle_all_urls'],
                        'target': {'namespace': 'android_app', 'package_name': APP_PACKAGE, 'sha256_cert_fingerprints': fps}}], f, indent=1)


PAID = os.path.join(ROOT, 'paid')   # 회원만 받는 파일 (Vercel 함수 api/c.js 가 로그인 쿠키 확인 후 보내 줌). site/ 에는 없다.
JMETA = ('num', 'kind', 'id', 'year', 'month', 'num0', 'stars', 'univ', 'track', 'part', 'subj', 'art')


def load_paywall():
    fp = os.path.join(ROOT, 'src', 'app', 'free.json')
    if not os.path.exists(fp): return None
    pw = json.load(open(fp, encoding='utf-8'))
    return pw if pw.get('paywall') else None


def apply_paywall(pw, lst, items, elst, essays, japan):
    """무료 샘플(관마다 2개)만 공개 데이터로 남기고 나머지는 paid/ 로 보낸다.
    반환: 공개용 (lst, items, elst, essays, japan), 잠긴 이미지 경로 집합"""
    fk, fe = set(pw['killer']), set(pw['essay'])
    fj = set(pw['japan']) | set(pw['past'])
    for want, have, name in ((fk, {x['id'] for x in items}, '킬러'), (fe, {e['id'] for e in essays}, '논술'), (fj, {j['id'] for j in japan}, '일본/기출')):
        miss = want - have
        if miss: raise SystemExit(f'free.json: {name} 에 없는 id {sorted(miss)}')
    shutil.rmtree(PAID, ignore_errors=True)
    for d in ('data', 'edata', 'jx'): os.makedirs(os.path.join(PAID, d))
    dump = lambda obj, p: json.dump(obj, open(p, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    pre = lambda v: [('p/' + f) for f in v]
    locked_img = set()
    lst2 = []
    for x, row in zip(items, lst):
        row = dict(row)
        if x['id'] in fk: row['free'] = True
        else:
            row['lock'] = True; row['snip'] = row['snip'][:1]
            dump(x, os.path.join(PAID, 'data', f"{x['num']:03d}.json"))
        lst2.append(row)
    elst2 = []
    for e, row in zip(essays, elst):
        row = dict(row)
        if e['id'] in fe: row['free'] = True
        else:
            row['lock'] = True; row['snip'] = row['snip'][:2]
            e2 = dict(e)
            for k in ('qimg', 'aimg'):
                if e.get(k): locked_img.update(e[k]); e2[k] = pre(e[k])
            dump(e2, os.path.join(PAID, 'edata', f"{e['num']:03d}.json"))
        elst2.append(row)
    japan2 = []
    for j in japan:
        if j['id'] in fj:
            japan2.append(dict(j, free=True)); continue
        locked_img.update(j['qimg'] + j['simg'])
        full = dict(j, qimg=pre(j['qimg']), simg=pre(j['simg']))
        dump(full, os.path.join(PAID, 'jx', f"{j['num']:03d}.json"))
        pub = {k: j[k] for k in JMETA if k in j}
        t = j.get('text', '')
        pub.update(lock=True, qimg=[], simg=[], text=(t if j.get('kind') == 'past' else t[:40] + '…'))
        if 'choice' in j: pub['choice'] = j['choice']
        if j.get('en'): pub['en'] = True                      # 목록의 EN 배지용 표시만
        if j.get('ja'): pub['ja'] = [{'p': (next((b['p'] for b in j['ja'] if b.get('p')), ''))[:40] + '…'}]
        japan2.append(pub)
    keep = lambda arr, free: [a for a in arr if a['id'] in free]
    return lst2, keep(items, fk), elst2, keep(essays, fe), japan2, locked_img


def move_locked_images(locked):
    """site/ 로 복사된 이미지 중 잠긴 문항 것은 paid/ 로 옮긴다"""
    for f in locked:
        src = os.path.join(SITE, f)
        if os.path.exists(src):
            dst = os.path.join(PAID, f); os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.move(src, dst)


def main():
    import argparse, shutil
    ap = argparse.ArgumentParser()
    ap.add_argument('--key', help='접근 코드. 주면 문항 데이터를 암호화해서 넣는다 (학생은 코드를 입력해야 열림)')
    ap.add_argument('--imgbase', default='', help='단일 파일(killer-math.html)에 이미지를 인라인하지 않고 이 URL 아래에서 불러온다 (예: https://killershrekmath.vercel.app/). 파일 크기를 줄일 때.')
    args = ap.parse_args()

    items = []
    for f in BANK:
        mcode = re.search(r'q(\d\d)[AB]_', os.path.basename(f))
        code = mcode.group(1) if mcode else None
        with open(f, encoding='utf-8') as fp:
            for q in json.load(fp):
                if q.get('stars', 3) < MIN_STARS and not os.path.exists(os.path.join(ANAT, q['id'] + '.json')):
                    continue
                items.append(make_item(len(items) + 1, q, code))
    cats = copy_art()
    lst = [{'num': x['num'], 'id': x['id'], 'subject': x['subject'], 'type': x['type'], 'topic': x['topic'],
            'stars': x['stars'], 'rate': x['rate'], 'full': x['full'], 'nconds': len(x['conds']), 'nsteps': len(x['steps']), 'art': art_path(x['id']),
            'snip': snip_blocks(x['body'])}
           for x in items]
    essays = essay_items()
    essay_lvl(essays[0])   # review.json 읽기
    essays = [e for e in essays if not _EREVIEW.get(str(e['num']), {}).get('hide')]   # 수학 문항이 없는 세트는 싣지 않음(번호는 유지)
    japan = japan_items()
    past = past_items(len(japan) + 1)
    japan += past
    jx = japan_items(len(japan) + 1, extra=True)      # 일본관 ★3 추가분
    japan += jx
    px = past_items(len(japan) + 1, extra=True)       # 기출관 추가분
    japan += px
    past += px
    jx2 = japan_items(len(japan) + 1, extra='pick_b2.json')   # 일본관 2차 추가분(2026-11-07)
    japan += jx2
    jx3 = japan_items(len(japan) + 1, extra='pick_c3.json')   # 일본관 3차 추가분(2026-11-19, ★2 100문항)
    japan += jx3
    elst = [{'num': e['num'], 'id': e['id'], 'univ': e['univ'], 'n': e['n'], 'title': e['title'], 'points': e['points'],
             'minutes': e['minutes'], 'nsubs': len(e['subs']), 'field': e['field'], 'year': e['year'], 'lvl': essay_lvl(e), 'img': bool(e.get('qimg')), 'art': art_path('essay-' + str(e['num'])), 'snip': essay_snip(e)} for e in essays]
    for j in japan:
        j['art'] = art_path(j['id'])

    with open(os.path.join(ROOT, 'template.html'), encoding='utf-8') as f:
        tpl = f.read()
    with open(os.path.join(ROOT, 'src/katex.inline.css'), encoding='utf-8') as f:
        tpl = tpl.replace('/*__KATEX_CSS__*/', f.read())

    for d in ('data', 'edata', 'jp', 'past', 'ess'):
        shutil.rmtree(os.path.join(SITE, d), ignore_errors=True)
    for fn in ('list.json', 'elist.json', 'jlist.json', 'enc.json'):
        p = os.path.join(SITE, fn)
        if os.path.exists(p): os.remove(p)
    os.makedirs(SITE, exist_ok=True)
    dump = lambda obj, p: json.dump(obj, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    # 일본 문제 이미지는 암호화 여부와 상관없이 site/jp/ 에 복사 (단일 파일에는 data URI로 인라인)
    import base64
    os.makedirs(os.path.join(SITE, 'jp'), exist_ok=True); os.makedirs(os.path.join(SITE, 'past'), exist_ok=True)
    jimg_js = {}
    os.makedirs(os.path.join(SITE, 'ess'), exist_ok=True)
    for e in essays:   # 이미지 논술 문항(src/essay/img → site/ess)
        for f in e.get('qimg', []) + e.get('aimg', []):
            if f.startswith('essx/'): continue   # 별도 저장소 이미지는 복사·인라인하지 않는다
            src = os.path.join(ROOT, 'src/essay/img', os.path.basename(f))
            shutil.copy(src, os.path.join(SITE, 'ess', os.path.basename(f)))
            jimg_js[f] = 'data:image/webp;base64,' + base64.b64encode(open(src, 'rb').read()).decode()
    for j in japan:
        for f in j['qimg'] + j['simg']:
            sub = 'src/past/img' if f.startswith('past/') else 'src/japan/img'
            src = os.path.join(ROOT, sub, os.path.basename(f))
            shutil.copy(src, os.path.join(SITE, f.split('/')[0], os.path.basename(f)))
            jimg_js[f] = 'data:image/webp;base64,' + base64.b64encode(open(src, 'rb').read()).decode()
    # 카드 그림(art/)도 단일 파일에는 인라인
    art_dir = os.path.join(SITE, 'art')
    if os.path.isdir(art_dir):
        for dp, _, fs in os.walk(art_dir):
            for fn in fs:
                if fn.lower().endswith(ART_EXT):
                    full = os.path.join(dp, fn); rel = os.path.relpath(full, SITE).replace(os.sep, '/')
                    mime = 'image/webp' if fn.lower().endswith('.webp') else 'image/png' if fn.lower().endswith('.png') else 'image/jpeg'
                    jimg_js[rel] = f'data:{mime};base64,' + base64.b64encode(open(full, 'rb').read()).decode()
    jimg_script = ('window.__IMGBASE__=' + json.dumps(args.imgbase) + ';') if args.imgbase else ('window.__JIMG__=' + json.dumps(jimg_js) + ';')
    jimg_script += 'window.__ESSX__=' + json.dumps(ESSX_BASE) + ';'

    if args.key:
        payload = {'list': lst, 'data': {x['num']: x for x in items}, 'elist': elst, 'edata': {e['num']: e for e in essays}, 'jlist': japan, 'cats': cats}
        enc = encrypt_payload(payload, args.key)
        dump(enc, os.path.join(SITE, 'enc.json'))
        data_js = 'window.__ENC__=' + json.dumps(enc) + ';' + jimg_script
        mode = f'암호화(접근 코드 사용)'
    else:
        pw = load_paywall()
        pay_js = ''
        if pw:
            lst, items, elst, essays, japan, locked = apply_paywall(pw, lst, items, elst, essays, japan)
            move_locked_images(locked)
            for f in locked: jimg_js.pop(f, None)
            if not args.imgbase: jimg_script = 'window.__JIMG__=' + json.dumps(jimg_js) + ';window.__ESSX__=' + json.dumps(ESSX_BASE) + ';'
            pay_js = 'window.__PAY__=' + json.dumps({'members': pw.get('mode') == 'members', 'sku': pw['sku'], 'play': pw['play_url']}) + ';'
            jimg_script += pay_js
            print(f'회원 전용 잠금: 샘플 킬러 {len(items)} · 논술 {len(essays)} · 일본/기출 {sum(1 for j in japan if j.get("free"))} · 잠긴 이미지 {len(locked)} → paid/')
        else:
            shutil.rmtree(PAID, ignore_errors=True)
        os.makedirs(os.path.join(SITE, 'data')); os.makedirs(os.path.join(SITE, 'edata'))
        dump(lst, os.path.join(SITE, 'list.json')); dump(elst, os.path.join(SITE, 'elist.json')); dump(japan, os.path.join(SITE, 'jlist.json')); dump(cats, os.path.join(SITE, 'cats.json'))
        for x in items: dump(x, os.path.join(SITE, 'data', f"{x['num']:03d}.json"))
        for e in essays: dump(e, os.path.join(SITE, 'edata', f"{e['num']:03d}.json"))
        data_js = ('window.__LIST__=' + json.dumps(lst, ensure_ascii=False) + ';\n' +
                   'window.__DATA__=' + json.dumps({x['num']: x for x in items}, ensure_ascii=False) + ';\n' +
                   'window.__ELIST__=' + json.dumps(elst, ensure_ascii=False) + ';\n' +
                   'window.__EDATA__=' + json.dumps({e['num']: e for e in essays}, ensure_ascii=False) + ';\n' +
                   'window.__JLIST__=' + json.dumps(japan, ensure_ascii=False) + ';\n' +
                   'window.__CATS__=' + json.dumps(cats) + ';' + jimg_script)
        mode = '공개'
    data_js = data_js.replace('</', '<\\/')
    # 정적 호스팅(Vercel 등)용: 완전한 HTML 뼈대로 감싼다 (아티팩트용 파일은 뼈대 없이)
    skeleton = ('<!doctype html>\n<html lang="ko">\n<head>\n<meta charset="utf-8">\n'
                '<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">\n'
                '<meta name="description" content="킬러들의 수학몰 · 수능 킬러 문항 분석, 대학별 수리논술, 일본 대학 입시 수학">\n'
                '<meta name="theme-color" content="#141414">\n'
                '<meta name="apple-mobile-web-app-capable" content="yes"><meta name="apple-mobile-web-app-status-bar-style" content="black-translucent"><meta name="apple-mobile-web-app-title" content="수학몰">\n'
                '<link rel="manifest" href="manifest.json">\n'
                '<link rel="icon" href="favicon.ico" sizes="any"><link rel="icon" type="image/png" sizes="32x32" href="favicon-32.png">\n'
                '<link rel="apple-touch-icon" sizes="180x180" href="apple-touch-icon.png">\n'
                '<meta property="og:title" content="킬러들의 수학몰"><meta property="og:image" content="https://killershrekmath.vercel.app/icon-512.png">\n'
                '<style>:root{padding-top:env(safe-area-inset-top,0px);padding-bottom:env(safe-area-inset-bottom,0px)}img{max-width:100%}</style>\n'
                '<script>if("serviceWorker" in navigator)addEventListener("load",()=>navigator.serviceWorker.register("/sw.js").catch(()=>{}))</script>\n'
                '</head>\n<body>\n__BODY__\n</body>\n</html>\n')
    with open(os.path.join(SITE, 'index.html'), 'w', encoding='utf-8') as f:
        # 사이트에서는 수식 라이브러리를 직접 둔다 (학교망 등에서 CDN이 막혀도 수식이 깨지지 않게). 단일 파일은 CDN 그대로.
        site_tpl = tpl.replace('https://cdnjs.cloudflare.com/ajax/libs/KaTeX/0.16.11/katex.min.js', '/lib/katex.min.js').replace('https://cdnjs.cloudflare.com/ajax/libs/KaTeX/0.16.11/contrib/auto-render.min.js', '/lib/auto-render.min.js')
        f.write(skeleton.replace('__BODY__', site_tpl.replace('/*__INLINE_DATA__*/', locals().get('pay_js', '') + 'window.__ESSX__=' + json.dumps(ESSX_BASE) + ';')))
    shutil.copytree(os.path.join(ROOT, 'src', 'lib'), os.path.join(SITE, 'lib'), dirs_exist_ok=True)
    # 아이콘: src/icon/ (원본 source.png 에서 만든 PNG/ICO) 를 site/ 루트로 복사
    ICON = os.path.join(ROOT, 'src', 'icon')
    for fn in ('favicon.ico', 'favicon-32.png', 'favicon-64.png', 'apple-touch-icon.png', 'icon-192.png', 'icon-512.png', 'icon-maskable-512.png'):
        shutil.copy2(os.path.join(ICON, fn), os.path.join(SITE, fn))
    with open(os.path.join(SITE, 'manifest.json'), 'w', encoding='utf-8') as f:
        json.dump({'id': '/', 'name': '킬러들의 수학몰', 'short_name': '수학몰', 'lang': 'ko', 'scope': '/', 'start_url': '/', 'display': 'standalone',
                   'description': '수능 킬러 문항 분석, 대학별 수리논술, 일본 대학 입시 수학, 수능 기출을 스스로 풀고 해설을 보는 학습 앱',
                   'categories': ['education'], 'orientation': 'any', 'background_color': '#141414', 'theme_color': '#141414',
                   'icons': [{'src': 'icon-192.png', 'sizes': '192x192', 'type': 'image/png'},
                             {'src': 'icon-512.png', 'sizes': '512x512', 'type': 'image/png'},
                             {'src': 'icon-maskable-512.png', 'sizes': '512x512', 'type': 'image/png', 'purpose': 'maskable'}]}, f, ensure_ascii=False, indent=1)
    write_app_files()
    with open(os.path.join(SITE, 'vercel.json'), 'w', encoding='utf-8') as f:
        json.dump({'cleanUrls': True, 'headers': [{'source': '/(.*)\\.json', 'headers': [{'key': 'Cache-Control', 'value': 'public, max-age=300'}]}]}, f, indent=1)
    # 단일 파일(아티팩트용)에는 64px 파비콘을 data URI 로 인라인
    with open(os.path.join(ICON, 'favicon-64.png'), 'rb') as f:
        fav64 = base64.b64encode(f.read()).decode('ascii')
    with open(os.path.join(ROOT, 'killer-math.html'), 'w', encoding='utf-8') as f:
        f.write('<link rel="icon" type="image/png" href="data:image/png;base64,' + fav64 + '">\n' + tpl.replace('/*__INLINE_DATA__*/', data_js))

    nfull = sum(1 for x in lst if x['full'])
    print(f'킬러 {len(lst)}개 (완전 분석 {nfull}개) · 논술 {len(elst)}개 · 일본 {len(japan) - len(past)}개 · 기출 {len(past)}개 (정답 {sum(1 for x in past if x["answer"] is not None)}개) · {mode} → site/, killer-math.html')


if __name__ == '__main__':
    main()
