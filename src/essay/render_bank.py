"""수리논술 문제은행(대학별 문제지·해설 PDF) → 논술관 이미지 문항

python src/essay/render_bank.py <keep.json> <PDF 폴더> <이미지 출력 폴더> [src/essay/items_zz_bank.json]

- keep.json: [{u 대학, y 학년도, k 모의논술|수시논술, l 계열, q 문제 파일 id, qe 확장자, a 해설 파일 id(또는 영상 URL), ae}]
  (중복·인문계열은 미리 걸러 둔 목록. 2026-11 반영분에서는 국어·수학을 함께 보는 약술형 논술 문제지 73개를
   나중에 items_zz_bank.json 에서 뺐다 — 다시 돌릴 때는 keep.json 에서도 빼야 한다)
- PDF 폴더: <파일id>.pdf (hwp 는 한/글로 미리 pdf 로 바꿔 둔다)
- 문제지·해설 한 쌍 = 논술관 문항 하나. 페이지마다 여백을 잘라 회색조 WebP(가로 800px)로 저장한다.
- 이미지는 용량 때문에 이 저장소의 essay-img 브랜치(따로 클론한 폴더)에 올리고, 문항에는 'essx/<파일>' 로 적는다 (build.py 가 주소를 붙임).
"""
import json, os, re, sys
import fitz
from PIL import Image, ImageOps

KEEP, PDFDIR, OUT = sys.argv[1:4]
JS = sys.argv[4] if len(sys.argv) > 4 else os.path.join(os.path.dirname(__file__), 'items_zz_bank.json')
W, Q = 800, 45
FULL = {'가천대': '가천대학교', '가톨릭대': '가톨릭대학교', '강남대': '강남대학교', '건국대': '건국대학교', '경기대': '경기대학교',
        '경북대': '경북대학교', '경희대': '경희대학교', '고려대': '고려대학교', '고려대 세종': '고려대학교 세종', '광운대': '광운대학교',
        '국민대': '국민대학교', '단국대': '단국대학교', '단국대 천안': '단국대학교 천안', '덕성여대': '덕성여자대학교', '동국대': '동국대학교',
        '동덕여대': '동덕여자대학교', '부산대': '부산대학교', '삼육대': '삼육대학교', '상명대': '상명대학교', '서강대': '서강대학교',
        '서경대': '서경대학교', '서울과기대': '서울과학기술대학교', '서울시립대': '서울시립대학교', '서울여대': '서울여자대학교',
        '성균관대': '성균관대학교', '성신여대': '성신여자대학교', '세종대': '세종대학교', '수원대': '수원대학교', '숙명여대': '숙명여자대학교',
        '숭실대': '숭실대학교', '신한대': '신한대학교', '아주대': '아주대학교', '연세대': '연세대학교', '연세대 미래': '연세대학교 미래',
        '울산대': '울산대학교', '을지대': '을지대학교', '이화여대': '이화여자대학교', '인하대': '인하대학교', '중앙대': '중앙대학교',
        '한국공학대': '한국공학대학교', '한국기술교육대': '한국기술교육대학교', '한국외대': '한국외국어대학교',
        '한국외대 글로벌': '한국외국어대학교 글로벌', '한국항공대': '한국항공대학교', '한신대': '한신대학교', '한양대': '한양대학교',
        '한양대 에리카': '한양대학교 ERICA', '홍익대': '홍익대학교', '홍익대 세종': '홍익대학교 세종'}
TIME = re.compile(r'(?:시험|고사|답안\s*작성|전체|소요|논술)\s*시간[^\d\n]{0,20}(\d{2,3})\s*분|전체\s*(\d{2,3})\s*분')


def trim(im):
    bb = ImageOps.invert(im).point(lambda v: 255 if v > 20 else 0).getbbox()
    if not bb or bb[3] - bb[1] < 30:
        return None
    return im.crop((max(0, bb[0] - 14), max(0, bb[1] - 14), min(im.width, bb[2] + 14), min(im.height, bb[3] + 14)))


def render(fid, base):
    """PDF 모든 쪽 → WebP 목록, 본문 텍스트"""
    p = os.path.join(PDFDIR, fid + '.pdf')
    if not os.path.exists(p):
        return None, ''
    doc = fitz.open(p); files, text = [], ''
    if doc.needs_pass and not doc.authenticate(''):   # 열기 암호가 걸린 파일은 건너뛴다(인쇄 제한만 있는 파일은 빈 암호로 열림)
        print('ENCRYPTED', fid, flush=True)
        return None, ''
    for i, pg in enumerate(doc):
        text += pg.get_text()
        z = W / (pg.rect.width * 0.86)
        pix = pg.get_pixmap(matrix=fitz.Matrix(z, z), colorspace=fitz.csGRAY)
        im = trim(Image.frombytes('L', (pix.width, pix.height), pix.samples))
        if im is None:
            continue
        if im.width > W:
            im = im.resize((W, int(im.height * W / im.width)), Image.LANCZOS)
        f = f'{base}-{len(files)}.webp'
        out = os.path.join(OUT, f)
        if not os.path.exists(out):
            im.save(out, 'WEBP', quality=Q, method=6)
        files.append('essx/' + f)
    return files, text


def main():
    os.makedirs(OUT, exist_ok=True)
    keep = json.load(open(KEEP, encoding='utf-8'))
    keep.sort(key=lambda x: (-int(x['y']), x['k'], FULL[x['u']], x['l']))
    items, seen, skipped = [], set(), []
    for x in keep:
        u = FULL[x['u']]; lab = x['l'].strip(); kind = x['k'][:2]
        univ = f"{u}({lab or '공통'}) {kind}"
        key = re.sub(r'[\s·․,()_]', '', f"{x['y']}{u}{lab}{kind}")
        id_ = f'JB-{key}'
        if id_ in seen:
            id_ += f"-{x['q'][:4]}"
        seen.add(id_)
        base = f"jb-{x['y']}-{x['q'][:10]}"
        qi, qt = render(x['q'], base + 'q')
        if not qi:
            skipped.append((univ, x['y'], 'no question file')); continue
        alink = ''
        if str(x.get('a', '')).startswith('http'):
            ai, at = [], ''; alink = x['a']
        elif x.get('a'):
            ai, at = render(x['a'], base + 'a'); ai = ai or []
        else:
            ai, at = [], ''
        m = TIME.search(qt + '\n' + at)
        mins = int(m.group(1) or m.group(2)) if m else 100
        if not 30 <= mins <= 180:
            mins = 100
        items.append({'id': id_, 'univ': univ, 'n': 1, 'year': int(x['y']), 'title': '문제지 전체',
                      'head': f"{x['y']}학년도 {u} {lab + ' ' if lab else ''}{x['k']}", 'points': None, 'minutes': mins,
                      'info': {'time': f'{mins}분' if m else ''}, 'src': 'bank', 'pre': [], 'passage': [],
                      'subs': [{'k': '1', 'label': '[답안]', 'text': [], 'points': None, 'answer': [], 'rubric': []}],
                      'answer': [], 'rubric': [], 'qimg': qi, 'aimg': ai, **({'alink': alink} if alink else {})})
        print(len(items), univ, x['y'], len(qi), '+', len(ai), flush=True)
    json.dump(items, open(JS, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(len(items), '문항,', sum(len(i['qimg']) + len(i['aimg']) for i in items), '장, 건너뜀', len(skipped))
    for s in skipped:
        print('SKIP', *s)


if __name__ == '__main__':
    main()
