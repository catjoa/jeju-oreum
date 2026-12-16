"""report.html / report.xlsx 의 숫자가 응답 원본(docs/설문결과.xlsx)과 맞는지 다시 세어 대조한다.

사용법: python tools/verify_report.py
 1) 문항별 그래프 데이터(Q1~Q9)   2) 주관식 주제 묶음(Q10)   3) 여행자 유형별 비교 표
 4) 분석 문구·인사이트·요약 카드에 적힌 퍼센트·명수   5) report.xlsx 의 응답 수 칸
"""
import ast, json, os, re, subprocess, sys
from collections import Counter

import openpyxl

RAW, HTML, XLSX = 'docs/설문결과.xlsx', 'report.html', 'report.xlsx'
ws = openpyxl.load_workbook(RAW).worksheets[0]
R = [r for r in ws.iter_rows(min_row=2, values_only=True) if r[0] is not None]
N = len(R)
html = open(HTML, encoding='utf-8').read()

bad, total = [], 0
def check(name, actual, claimed):
    global total
    total += 1
    if actual != claimed:
        bad.append((name, actual, claimed))
pct = lambda n, d=N: round(n / d * 100)

# 선택지 안에 쉼표가 있어 쉼표로 자르지 않고, 선택지가 응답 칸에 들어 있는지로 센다.
def cnt_single(q, opt): return sum(r[q] == opt for r in R)
def cnt_multi(q, opt): return sum(opt in (r[q] or '') for r in R)
def cnt(q, opt): return cnt_multi(q, opt) if q in (5, 9) else cnt_single(q, opt)

# ---------- 1) Q1~Q9 그래프 데이터
for m in re.finditer(r"\{id:(\d+),.*?data:(\[\[.*?\]\]),\n  text:", html, re.S):
    q = int(m.group(1))
    data = ast.literal_eval(m.group(2))
    for label, v, *_ in data:
        # 리포트 라벨은 줄여 쓴 것이 있어 원본 선택지와 앞부분/핵심어로 짝짓는다.
        opts = {o for o in {r[q] for r in R if r[q]} | ({x for r in R for x in [r[q]]} if False else set())}
        full = None
        if q in (5, 9):
            pool = {'5': ['블로그·후기','인스타그램·유튜브 등 SNS','지도 앱 (네이버·카카오·구글 등)','여행 플랫폼·예약 앱','지인 추천','관광 안내소·공식 관광 사이트'],
                    '9': ['실시간 날씨에 맞춘 일정·코스 추천','동선에 맞춘 이동 시간·교통 안내','주차장 위치와 혼잡도 정보','맛집·명소의 실시간 대기·혼잡 현황','오름·해변 등 탐방 안내와 안전 정보','외국어 번역·소통 지원','화장실·편의시설 지도','여행 경비 기록과 정산']}[str(q)]
            full = label if label in pool else None
        else:
            cands = [o for o in {r[q] for r in R if r[q]} if o == label]
            full = cands[0] if cands else None
        if full is None:   # 줄임 라벨(Q6): 키워드로 원본 선택지 찾기
            kw = {'이동이 불편함 (대중교통 배차, 노선 이해 등)':'이동이 불편함','가격이 비싸거나 바가지 걱정':'가격이 비싸거나','대기 시간이 길고 혼잡을 미리 알기 어려움':'대기 시간이 길고',
                  '믿을 만한 맛집·카페 정보 고르기 어려움':'믿을 만한 맛집','날씨에 따라 일정 바꾸기 어려움':'날씨(비·바람·안개)','화장실·쉼터·충전소 위치를 모름':'화장실·쉼터·충전소',
                  '주차 공간 부족, 주차 정보 찾기 어려움':'주차 공간 부족','불편한 점이 없었음':'불편한 점이 없었음','언어 소통이 어려움':'언어 소통',
                  '제주가 넓어 동선을 짜기 어려움':'동서남북이 넓어','지도 앱·여행 앱 확인':'지도 앱·여행 앱 확인'}.get(label)
            cands = [o for o in {r[q] for r in R if r[q]} if kw and kw in o]
            full = cands[0] if cands else None
        if full is None:
            actual = 0 if v == 0 else None   # 응답이 한 건도 없는 선택지(예: 10대)
        else:
            actual = cnt(q, full)
        check(f'Q{q} {label}', actual, v)

# ---------- 2) Q10 주제 묶음
def txt(r): return (r[10] or '').replace('[테스트]', '').strip()
comments = Counter(txt(r) for r in R if txt(r))
written = sum(comments.values()); blank = sum(1 for r in R if not txt(r))
check('Q10 서술 응답자 수', written, 37); check('Q10 빈 응답 수', blank, 13)
blk = html[html.index('const COMMENT_GROUPS'):html.index('const WRITTEN')]
gsum = 0
for g in re.finditer(r"\{name:'(.*?)', count:(\d+), quotes:\[(.*?)\]\}", blk, re.S):
    name, c, body = g.group(1), int(g.group(2)), g.group(3)
    got = 0
    for qt in re.findall(r"'((?:[^'\\]|\\.)*)'", body):
        mm = re.search(r'\s\((\d+)명\)$', qt)
        n_claim = int(mm.group(1)) if mm else 1
        text = qt[:mm.start()] if mm else qt
        check(f'Q10 인용 "{text[:18]}…" 인원', comments.get(text, 0), n_claim)
        got += comments.get(text, 0)
    check(f'Q10 주제 "{name}" 합계', got, c)
    gsum += c
check('Q10 주제 합계 = 서술 응답자', gsum, written)

# ---------- 3) 유형별 비교 표
bt = json.loads(re.search(r'const BYTYPE = (\{.*?\});\n', html, re.S).group(1))
TYPE_F = [lambda r: r[3] == '혼자', lambda r: r[3] == '연인·부부', lambda r: r[3] == '친구',
          lambda r: r[3] == '아이 동반 가족', lambda r: r[3] == '부모님 동반 가족', lambda r: r[2] == '해외']
groups = [[r for r in R if f(r)] for f in TYPE_F]
for t, g in zip(bt['types'], groups): check(f"유형 {t['name']} 인원", len(g), t['n'])
for q, d in bt['q'].items():
    q = int(q)
    for it in d['items']:
        for j, g in enumerate(groups):
            c = sum((it['full'] in (r[q] or '')) if q == 9 else (r[q] == it['full']) for r in g)
            check(f"유형별 Q{q} {it['label']} / {bt['types'][j]['name']}", c, it['counts'][j])

# ---------- 4) 문구에 적힌 숫자
def share(pred, base=None):
    rows = R if base is None else base
    return sum(1 for r in rows if pred(r))
age = lambda r, a: r[1] == a
claims = [
 # 요약 카드
 ('KPI 20~40대 94%', pct(share(lambda r: r[1] in ('20대','30대','40대'))), 94),
 ('KPI 렌터카 50%', pct(cnt(4,'렌터카')), 50), ('KPI 날씨 맞춤 58%', pct(cnt(9,'실시간 날씨에 맞춘 일정·코스 추천')), 58),
 # Q1~Q3
 ('Q1 30대 38%', pct(cnt(1,'30대')), 38), ('Q1 20대 30%', pct(cnt(1,'20대')), 30), ('Q1 40대 26%', pct(cnt(1,'40대')), 26),
 ('Q1 50대 이상 3명', cnt(1,'50대')+cnt(1,'60대 이상'), 3), ('Q1 50대 이상 6%', pct(3), 6),
 ('Q2 수도권 52%', pct(cnt(2,'수도권')), 52), ('Q2 국내 36%', pct(cnt(2,'그 외 국내 지역')), 36), ('Q2 해외 6명', cnt(2,'해외'), 6), ('Q2 해외 12%', pct(6), 12),
 ('Q3 연인·부부 30%', pct(cnt(3,'연인·부부')), 30), ('Q3 혼자 22%', pct(cnt(3,'혼자')), 22), ('Q3 아이 20%', pct(cnt(3,'아이 동반 가족')), 20),
 # Q4~Q9
 ('Q4 택시 포함 74%', pct(cnt(4,'렌터카')+cnt(4,'택시')), 74), ('Q4 대중교통 10%', pct(cnt(4,'버스 등 대중교통')), 10),
 ('Q5 블로그 48%', pct(cnt(5,'블로그·후기')), 48), ('Q5 지도 46%', pct(cnt(5,'지도 앱 (네이버·카카오·구글 등)')), 46), ('Q5 SNS 46%', pct(cnt(5,'인스타그램·유튜브 등 SNS')), 46),
 ('Q5 공식 20%', pct(cnt(5,'관광 안내소·공식 관광 사이트')), 20), ('Q5 예약앱 16%', pct(cnt(5,'여행 플랫폼·예약 앱')), 16),
 ('Q6 이동 22%', pct(cnt(6,'이동이 불편함 (대중교통 배차 간격, 노선 이해 어려움 등)')), 22), ('Q6 가격 16%', pct(cnt(6,'가격이 비싸거나 바가지를 걱정함')), 16),
 ('Q6 대기 16%', pct(cnt(6,'대기 시간이 길고 혼잡 상황을 미리 알기 어려움')), 16), ('Q6 불편 없음 4%', pct(cnt(6,'불편한 점이 없었음')), 4),
 ('Q6 맛집 14%', pct(cnt(6,'믿을 만한 맛집·카페 정보를 고르기 어려움')), 14), ('Q6 날씨 14%', pct(cnt(6,'날씨(비·바람·안개)에 따라 일정을 바꾸기 어려움')), 14),
 ('Q7 동선 34%', pct(cnt(7,'제주의 동서남북이 넓어 동선을 짜기 어려움')), 34), ('Q7 이동시간 18%', pct(cnt(7,'장소 간 이동 시간을 가늠하기 어려움')), 18),
 ('Q7 동선+이동시간 52%', pct(cnt(7,'제주의 동서남북이 넓어 동선을 짜기 어려움')+cnt(7,'장소 간 이동 시간을 가늠하기 어려움')), 52),
 ('Q7 정보과다 22%', pct(cnt(7,'정보가 너무 많아 고르기 어려움')), 22), ('Q7 예약 14%', pct(cnt(7,'예약이 필요한 곳과 시간을 챙기기 어려움')), 14), ('Q7 비 오는 날 12%', pct(cnt(7,'비 오는 날 갈 만한 곳(대체 코스)을 모름')), 12),
 ('Q8 지도앱 36%', pct(cnt(8,'지도 앱·여행 앱 확인')), 36), ('Q8 검색 32%', pct(cnt(8,'검색 (포털·SNS)')), 32),
 ('Q8 합 68%', pct(cnt(8,'지도 앱·여행 앱 확인')+cnt(8,'검색 (포털·SNS)')), 68), ('Q8 현지인 20%', pct(cnt(8,'현지 주민·가게·숙소 직원에게 문의')), 20), ('Q8 안내소 2%', pct(cnt(8,'관광 안내소·고객센터 문의')), 2),
 ('Q9 날씨 29명', cnt(9,'실시간 날씨에 맞춘 일정·코스 추천'), 29), ('Q9 이동 50%', pct(cnt(9,'동선에 맞춘 이동 시간·교통 안내')), 50),
 ('Q9 주차 38%', pct(cnt(9,'주차장 위치와 혼잡도 정보')), 38), ('Q9 대기 34%', pct(cnt(9,'맛집·명소의 실시간 대기·혼잡 현황')), 34), ('Q9 번역 12%', pct(cnt(9,'외국어 번역·소통 지원')), 12),
 # 인사이트 3·5
 ('인사이트3 렌터카 주차 13/25', share(lambda r: '주차장 위치와 혼잡도 정보' in r[9], [r for r in R if r[4]=='렌터카']), 13),
 ('인사이트3 렌터카 주차 52%', pct(13, 25), 52),
 ('인사이트3 비렌터카 주차 6/25', share(lambda r: '주차장 위치와 혼잡도 정보' in r[9], [r for r in R if r[4]!='렌터카']), 6),
 ('인사이트3 비렌터카 24%', pct(6, 25), 24),
 ('인사이트3 대중교통·도보·자전거 인원 11', share(lambda r: r[4] in ('버스 등 대중교통','주로 걸어서 이동','자전거·전동 킥보드')), 11),
 ('인사이트3 그중 이동 불편 4명', share(lambda r: r[6].startswith('이동이 불편함'), [r for r in R if r[4] in ('버스 등 대중교통','주로 걸어서 이동','자전거·전동 킥보드')]), 4),
 ('인사이트3 36%', pct(4, 11), 36),
 ('인사이트5 가족 15명', share(lambda r: r[3] in ('아이 동반 가족','부모님 동반 가족')), 15),
 ('인사이트5 가족 편의시설 13명', share(lambda r: '화장실·편의시설 지도' in r[9], [r for r in R if r[3] in ('아이 동반 가족','부모님 동반 가족')]), 13),
 ('인사이트5 87%', pct(13, 15), 87),
 ('인사이트5 그 외 4/35', share(lambda r: '화장실·편의시설 지도' in r[9], [r for r in R if r[3] not in ('아이 동반 가족','부모님 동반 가족')]), 4),
 ('인사이트5 11%', pct(4, 35), 11),
 ('인사이트5 해외 번역 6/6', share(lambda r: '외국어 번역·소통 지원' in r[9], [r for r in R if r[2]=='해외']), 6),
 ('인사이트5 국내 번역 0명', share(lambda r: '외국어 번역·소통 지원' in r[9], [r for r in R if r[2]!='해외']), 0),
 ('Q10 편의시설 24%', pct(9, 37), 24), ('Q10 상위 두 주제 43%', pct(16, 37), 43),
]
for name, a, c in claims: check(name, a, c)

# 유형별 문구(BT_TEXT)에 적힌 숫자를 표 값으로 확인
def bt_pct(q, label, tname):
    d = bt['q'][str(q)]; j = [t['name'] for t in bt['types']].index(tname)
    it = [i for i in d['items'] if i['label'] == label][0]
    return round(it['counts'][j] / bt['types'][j]['n'] * 100)
bt_claims = [
 (9,'편의시설 지도','아이 동반 가족',90),(9,'편의시설 지도','부모님 동반 가족',80),(9,'경비 정산','혼자',64),(9,'대기·혼잡 현황','친구',67),(9,'번역','해외 여행자',100),
 (6,'대기·혼잡','연인·부부',33),(6,'대기·혼잡','아이 동반 가족',30),(6,'이동 불편','혼자',36),(6,'이동 불편','부모님 동반 가족',40),(6,'이동 불편','해외 여행자',50),(6,'이동 불편','아이 동반 가족',0),
 (4,'렌터카','연인·부부',80),(4,'렌터카','아이 동반 가족',90),(4,'렌터카','혼자',0),(4,'자전거·킥보드','혼자',27),(4,'도보','혼자',27),(4,'대중교통','혼자',18),(4,'택시','친구',56),(4,'택시','부모님 동반 가족',60),
 (7,'이동 시간 가늠','아이 동반 가족',30),(7,'예약 챙기기','부모님 동반 가족',40),(7,'동선 짜기','혼자',36),(7,'동선 짜기','부모님 동반 가족',40),(7,'동선 짜기','해외 여행자',50),
]
for q, lab, tn, v in bt_claims: check(f'유형문구 Q{q} {lab}/{tn}', bt_pct(q, lab, tn), v)
w = [bt_pct(9, '날씨 맞춤 코스', t['name']) for t in bt['types']]
check('유형문구 날씨 최소 44', min(w), 44); check('유형문구 날씨 최대 70', max(w), 70)

# ---------- 4-2) 대표 그룹 4개: 소속 규칙대로 다시 나눠 세고, 리포트에 박힌 숫자와 비교
SEG = json.loads(re.search(r'const SEGMENTS = (\[.*?\]);\n', html, re.S).group(1))
def seg_of(r):
    if r[2] == '해외': return 'foreign'
    if r[3] in ('아이 동반 가족', '부모님 동반 가족'): return 'family'
    if r[3] == '혼자': return 'solo'
    return 'pair'
P6 = {'이동이 불편함 (배차·노선 이해)': '이동이 불편함', '가격·바가지 걱정': '가격이 비싸거나', '대기가 길고 혼잡을 미리 알기 어려움': '대기 시간이 길고',
      '날씨에 따라 일정 바꾸기 어려움': '날씨(비·바람·안개)', '화장실·쉼터 등 편의시설 위치를 모름': '화장실·쉼터·충전소', '믿을 만한 맛집·카페 고르기 어려움': '믿을 만한 맛집',
      '언어 소통이 어려움': '언어 소통', '주차 공간 부족·정보 찾기 어려움': '주차 공간 부족', '불편한 점이 없었음': '불편한 점이 없었음'}
P9 = {'날씨 맞춤 일정·코스 추천': '실시간 날씨에 맞춘 일정·코스 추천', '동선 맞춤 이동 시간·교통 안내': '동선에 맞춘 이동 시간·교통 안내', '주차장 위치·혼잡도': '주차장 위치와 혼잡도 정보',
      '맛집·명소 실시간 대기·혼잡 현황': '맛집·명소의 실시간 대기·혼잡 현황', '오름·해변 탐방 안내·안전 정보': '오름·해변 등 탐방 안내와 안전 정보', '외국어 번역·소통 지원': '외국어 번역·소통 지원',
      '화장실·편의시설 지도': '화장실·편의시설 지도', '여행 경비 기록·정산': '여행 경비 기록과 정산'}
segs = {k: [r for r in R if seg_of(r) == k] for k in ('pair', 'family', 'solo', 'foreign')}
check('그룹 인원 합 = 응답자 수', sum(s['n'] for s in SEG), N)
for s in SEG:
    g = segs[s['key']]
    check(f"그룹 {s['name']} 인원", len(g), s['n'])
    for field, col in (('with', 3), ('age', 1), ('move', 4)):
        real = Counter(r[col] for r in g)
        check(f"그룹 {s['name']} {field} 항목 수", len(s[field]), len(real))
        for lab, c in s[field]: check(f"그룹 {s['name']} {field} {lab}", real.get(lab, 0), c)
    pain_real = Counter(next(o for o in P6.values() if o in r[6]) for r in g)
    mx = max(pain_real.values())
    check(f"그룹 {s['name']} 가장 큰 불편 최댓값", s['pain'][0][1], mx)
    check(f"그룹 {s['name']} 가장 큰 불편 동률 개수", len(s['pain']), sum(1 for c in pain_real.values() if c == mx))
    for lab, c in s['pain']: check(f"그룹 {s['name']} 불편 {lab}", pain_real.get(P6[lab], -1), c)
    want_real = {o: sum(o in r[9] for r in g) for o in P9.values()}
    order = sorted(set(want_real.values()), reverse=True)
    check(f"그룹 {s['name']} 1위 기능 값", s['want1'][0][1], order[0])
    check(f"그룹 {s['name']} 1위 기능 동률 개수", len(s['want1']), sum(1 for c in want_real.values() if c == order[0]))
    for lab, c in s['want1'] + s['want2']: check(f"그룹 {s['name']} 기능 {lab}", want_real[P9[lab]], c)
    if s['want2']:
        check(f"그룹 {s['name']} 2위 기능 값", s['want2'][0][1], order[1])
        check(f"그룹 {s['name']} 2위 기능 동률 개수", len(s['want2']), sum(1 for c in want_real.values() if c == order[1]))

# ---------- 5) report.xlsx
try:
    wb = openpyxl.load_workbook(XLSX)
    qmap = {'Q1 연령대':1,'Q2 거주지':2,'Q3 동행':3,'Q4 이동 수단':4,'Q5 정보 출처':5,'Q6 불편한 점':6,'Q7 일정 어려움':7,'Q8 해결 방법':8,'Q9 원하는 기능':9}
    for sh, q in qmap.items():
        s = wb[sh]
        for row in s.iter_rows(min_row=4, values_only=True):
            label, v = row[0], row[1]
            if label is None or not isinstance(v, (int, float)) or str(label).startswith(('응답','응답자')): continue
            check(f'xlsx {sh} {label[:14]}', cnt(q, label), v)
except FileNotFoundError:
    print('report.xlsx 없음 — 5) 건너뜀')

# ---------- 6) report.docx — 표의 숫자를 원본에서 다시 센 값과 비교
DOCX = 'report.docx'
try:
    import docx
    from docx.table import Table
    from docx.text.paragraph import Paragraph
    dd = docx.Document(DOCX)
    body = list(dd.element.body.iterchildren())
    cur_q, qcount = None, 0
    for el in body:
        tag = el.tag.split('}')[1]
        if tag == 'p':
            t = Paragraph(el, dd).text.strip()
            m = re.match(r'^Q(\d+)\.', t)
            cur_q = int(m.group(1)) if m else (None if re.match(r'^\d\.', t) else cur_q)
        elif tag == 'tbl' and cur_q and 1 <= cur_q <= 9:
            tb = Table(el, dd)
            hdr = [c.text for c in tb.rows[0].cells]
            if hdr[:3] != ['선택지', '응답 수', '비율']: continue      # 유형별 표 등은 건너뜀
            qcount += 1
            for row in tb.rows[1:]:
                label, v, pc = (c.text for c in row.cells[:3])
                v = int(v.replace('명', '').strip())
                # 리포트에 줄여 적은 라벨은 report.html 의 같은 문항 데이터와 짝지어, 거기 적힌 숫자와 일치하는지 본다
                html_q = [d for d in re.finditer(r"\{id:(%d),.*?data:(\[\[.*?\]\]),\n  text:" % cur_q, html, re.S)][0]
                mp = {l: c for l, c, *_ in ast.literal_eval(html_q.group(2))}
                check(f'docx Q{cur_q} {label[:12]} = html', mp.get(label), v)
                check(f'docx Q{cur_q} {label[:12]} 비율', f'{round(v / N * 100)}%', pc.strip())
    check('docx 문항 표 개수(Q1~Q9)', qcount, 9)
    # 대표 그룹 표: 소속 규칙대로 센 인원·비율
    text_all = '\n'.join(p.text for p in dd.paragraphs) + '\n'.join(c.text for t in dd.tables for r in t.rows for c in r.cells)
    for key, name in (('pair', '커플·친구 드라이브 여행자'), ('family', '가족 동반 여행자'), ('solo', '혼자 뚜벅이 여행자'), ('foreign', '해외에서 온 여행자')):
        n = len(segs[key])
        check(f'docx 그룹 {name} 인원·비율 표기', f'{name}  ·  {round(n / N * 100)}% ({n}명)' in text_all, True)
    dumped = json.loads(subprocess.run(['node', 'tools/dump_report_data.js', 'report.html'], capture_output=True, check=True).stdout.decode('utf-8'))
    for pp in dumped['PERSONAS']:
        check(f"docx 페르소나 {pp['name']}", pp['name'] in text_all, True)
    # 유형별 표의 퍼센트 칸이 리포트의 값과 같은지(전체 칸 수 비교)
    cells_ok = sum(1 for t in dd.tables for r in t.rows for c in r.cells if re.fullmatch(r'\d+% \(\d+\)', c.text.strip()))
    expect = sum(len(d['items']) * len(bt['types']) for d in bt['q'].values())
    check('docx 유형별 표 칸 수', cells_ok, expect)
    for t in dd.tables:
        hdr = [c.text.split('\n')[0] for c in t.rows[0].cells]
        if hdr[:2] == ['항목', '혼자']:
            for row in t.rows[1:]:
                lab = row.cells[0].text.strip()
                for j, c in enumerate(row.cells[1:]):
                    m = re.fullmatch(r'(\d+)% \((\d+)\)', c.text.strip())
                    q_hit = [(q, it) for q, d in bt['q'].items() for it in d['items'] if it['label'] == lab and it['counts'][j] == int(m.group(2))]
                    check(f'docx 유형별 {lab}/{hdr[j+1]}', bool(q_hit) and round(int(m.group(2)) / bt['types'][j]['n'] * 100) == int(m.group(1)), True)
except FileNotFoundError:
    print('report.docx 없음 — 6) 건너뜀')

# ---------- 7) 상단 내려받기 버튼
for ident, href in (('getDocx', 'report.docx'), ('getXlsx', 'report.xlsx')):
    check(f'버튼 {ident}', bool(re.search(r'id="%s" href="%s" download' % (ident, re.escape(href)), html)), True)
check('report.docx 파일 존재', os.path.exists('report.docx'), True); check('report.xlsx 파일 존재', os.path.exists('report.xlsx'), True)

print(f'확인한 숫자 {total}개 중 불일치 {len(bad)}개')
for b in bad: print('  불일치:', b)
sys.exit(1 if bad else 0)
