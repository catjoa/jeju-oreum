"""report.html 의 내용(분석 결과, 인사이트, 대표 그룹, 페르소나)을 Word 문서 report.docx 로 만든다.
그래프 대신 결과 숫자를 표로 넣는다.

사용법: python tools/make_report_docx.py [report.html] [report.docx]
 - 데이터는 report.html 에서 읽으므로 두 문서의 숫자가 항상 같다.
"""
import json, re, subprocess, sys
from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm, Pt, RGBColor

SRC = sys.argv[1] if len(sys.argv) > 1 else 'report.html'
OUT = sys.argv[2] if len(sys.argv) > 2 else 'report.docx'
N = 50
SEA_D, CITRUS, SUB = '0D5A67', 'C75A0B', '5B6A6F'
FONT = '맑은 고딕'

html = open(SRC, encoding='utf-8').read()
raw = subprocess.run(['node', 'tools/dump_report_data.js', SRC], capture_output=True, check=True).stdout
D = json.loads(raw.decode('utf-8'))

def strip(t): return re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', '', t)).strip()
pct = lambda c, n=N: f'{round(c / n * 100)}%'

# ---------------------------------------------------------------- 문서 도구
doc = Document()
sec = doc.sections[0]
sec.page_width, sec.page_height = Mm(210), Mm(297)
sec.left_margin = sec.right_margin = Mm(18)
sec.top_margin, sec.bottom_margin = Mm(18), Mm(18)
CONTENT_W = 210 - 36   # mm

def set_font(style, size, bold=None, color=None):
    style.font.name = FONT
    style.font.size = Pt(size)
    if bold is not None: style.font.bold = bold
    if color: style.font.color.rgb = RGBColor.from_string(color)
    rpr = style.element.get_or_add_rPr()
    rf = rpr.find(qn('w:rFonts'))
    if rf is None:
        rf = OxmlElement('w:rFonts'); rpr.append(rf)
    for a in ('w:ascii', 'w:hAnsi', 'w:eastAsia', 'w:cs'): rf.set(qn(a), FONT)

set_font(doc.styles['Normal'], 10)
doc.styles['Normal'].paragraph_format.space_after = Pt(4)
doc.styles['Normal'].paragraph_format.line_spacing = 1.25
for name, size, color in (('Title', 24, SEA_D), ('Heading 1', 16, SEA_D), ('Heading 2', 12.5, SEA_D), ('Heading 3', 11, '1F2A2E')):
    st = doc.styles[name]
    set_font(st, size, True, color)
    st.paragraph_format.keep_with_next = True
    if name == 'Heading 1': st.paragraph_format.space_before, st.paragraph_format.space_after = Pt(18), Pt(6)
    if name == 'Heading 2': st.paragraph_format.space_before, st.paragraph_format.space_after = Pt(12), Pt(4)
    if name == 'Heading 3': st.paragraph_format.space_before, st.paragraph_format.space_after = Pt(8), Pt(3)
# 제목 스타일의 밑줄/테두리 제거
for el in doc.styles['Title'].element.iter(qn('w:pBdr')): el.getparent().remove(el)

def shade(cell, hex_):
    tcPr = cell._tc.get_or_add_tcPr()
    for old in tcPr.findall(qn('w:shd')): tcPr.remove(old)
    shd = OxmlElement('w:shd')
    shd.set(qn('w:val'), 'clear'); shd.set(qn('w:color'), 'auto'); shd.set(qn('w:fill'), hex_)
    tcPr.append(shd)

def cell_text(cell, text, size=9.5, bold=False, color=None, align=None):
    cell.text = ''
    lines = str(text).split('\n')
    for i, line in enumerate(lines):
        p = cell.paragraphs[0] if i == 0 else cell.add_paragraph()
        p.paragraph_format.space_after = Pt(1)
        p.paragraph_format.line_spacing = 1.15
        if align: p.alignment = align
        r = p.add_run(line)
        r.font.size = Pt(size); r.bold = bold
        r.font.name = FONT
        r._element.get_or_add_rPr().get_or_add_rFonts().set(qn('w:eastAsia'), FONT)
        if color: r.font.color.rgb = RGBColor.from_string(color)

def no_split(row):
    trPr = row._tr.get_or_add_trPr()
    trPr.append(OxmlElement('w:cantSplit'))

def repeat_header(row):
    trPr = row._tr.get_or_add_trPr()
    h = OxmlElement('w:tblHeader'); h.set(qn('w:val'), 'true'); trPr.append(h)

def keep_with_next_cells(table, upto):
    """표의 앞쪽 upto 개 행을 다음 행과 붙여, 쪽 경계에서 표가 쪼개지지 않게 한다."""
    for r in table.rows[:upto]:
        for c in r.cells:
            for p in c.paragraphs: p.paragraph_format.keep_with_next = True

def make_table(headers, rows, widths_mm, aligns=None, size=9.5, shades=None, bold_first_col=False):
    t = doc.add_table(rows=1, cols=len(headers))
    t.style = 'Table Grid'
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    for i, h in enumerate(headers):
        c = t.rows[0].cells[i]
        shade(c, SEA_D)
        cell_text(c, h, size, True, 'FFFFFF', WD_ALIGN_PARAGRAPH.CENTER)
    repeat_header(t.rows[0]); no_split(t.rows[0])
    for ri, row in enumerate(rows):
        cells = t.add_row().cells
        no_split(t.rows[-1])
        for i, v in enumerate(row):
            al = (aligns[i] if aligns else None)
            cell_text(cells[i], v, size, bold=(bold_first_col and i == 0), align=al)
            if shades and shades.get((ri, i)): shade(cells[i], shades[(ri, i)])
    for r in t.rows:
        for i, w in enumerate(widths_mm): r.cells[i].width = Mm(w)
    # 14행 이하의 짧은 표는 통째로 한 쪽에, 긴 표는 머리글만 첫 행과 붙인다
    keep_with_next_cells(t, len(t.rows) - 1 if len(rows) <= 14 else 2)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)
    return t

def kv_table(title, rows, w1=30):
    """2열(항목/내용) 표. 첫 행은 제목 줄."""
    t = doc.add_table(rows=1, cols=2)
    t.style = 'Table Grid'; t.alignment = WD_TABLE_ALIGNMENT.CENTER; t.autofit = False
    top = t.rows[0].cells[0].merge(t.rows[0].cells[1])
    shade(top, SEA_D); cell_text(top, title, 10.5, True, 'FFFFFF')
    no_split(t.rows[0])
    for k, v in rows:
        cells = t.add_row().cells; no_split(t.rows[-1])
        shade(cells[0], 'EEF6F6'); cell_text(cells[0], k, 9.5, True, SEA_D)
        cell_text(cells[1], v, 9.5)
    for r in t.rows[1:]:
        r.cells[0].width = Mm(w1); r.cells[1].width = Mm(CONTENT_W - w1)
    keep_with_next_cells(t, len(t.rows) - 1)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)

def para(text, size=10, bold=False, italic=False, color=None, after=4, keep=True):
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(after)
    p.paragraph_format.keep_with_next = keep     # 설명 문단은 뒤따르는 표와 같은 쪽에
    r = p.add_run(text); r.font.size = Pt(size); r.bold = bold; r.italic = italic
    if color: r.font.color.rgb = RGBColor.from_string(color)
    return p

def analysis(text):
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Mm(3)
    p.paragraph_format.space_after = Pt(8)
    pPr = p._p.get_or_add_pPr()
    bdr = OxmlElement('w:pBdr'); left = OxmlElement('w:left')
    for k, v in (('w:val', 'single'), ('w:sz', '24'), ('w:space', '6'), ('w:color', '137A8A')): left.set(qn(k), v)
    bdr.append(left); pPr.append(bdr)
    r = p.add_run('분석  '); r.bold = True; r.font.color.rgb = RGBColor.from_string(SEA_D); r.font.size = Pt(10)
    r = p.add_run(strip(text)); r.font.size = Pt(10)

C, R_ = WD_ALIGN_PARAGRAPH.CENTER, WD_ALIGN_PARAGRAPH.RIGHT

# 바닥글: 문서 이름 + 쪽 번호
fp = sec.footer.paragraphs[0]
fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
r = fp.add_run('제주 여행자 불편 사항 설문 리포트 · 시험용 데이터 기준 · '); r.font.size = Pt(8); r.font.color.rgb = RGBColor.from_string(SUB)
for kind, txt in (('begin', None), (None, 'PAGE'), ('end', None)):
    run = fp.add_run(); run.font.size = Pt(8); run.font.color.rgb = RGBColor.from_string(SUB)
    if kind:
        f = OxmlElement('w:fldChar'); f.set(qn('w:fldCharType'), kind); run._r.append(f)
    else:
        it = OxmlElement('w:instrText'); it.set(qn('xml:space'), 'preserve'); it.text = txt; run._r.append(it)

# ---------------------------------------------------------------- 표지·요약
doc.add_paragraph('제주 여행자 불편 사항 설문 리포트', style='Title')
para('제주 여행 앱 기획을 위한 설문 · 응답 50건 · 2026-12-15 수집', 10.5, color=SUB, after=8)
box = doc.add_table(rows=1, cols=1); box.style = 'Table Grid'; box.alignment = WD_TABLE_ALIGNMENT.CENTER
c = box.rows[0].cells[0]; shade(c, 'FFF7E0')
cell_text(c, '시험용 데이터 안내 — 이 응답 50건은 화면과 집계를 시험하려고 스크립트로 만든 가상 응답입니다(주관식 앞에 [테스트] 표시). 실제 여행자의 의견이 아니므로 기획의 근거로 쓰지 마세요.', 9.5, color='6B5300')
doc.add_paragraph()

kpi_block = html[html.index('document.getElementById(\'kpis\')'):]
kpi_block = kpi_block[:kpi_block.index('.map(')]
kpis = re.findall(r"\['([^']+)','([^']+)'\]", kpi_block)
doc.add_heading('1. 한눈에 보기', 1)
make_table(['지표', '수치'], [[label, value] for value, label in kpis], [CONTENT_W - 40, 40], aligns=[None, C], size=10)

# ---------------------------------------------------------------- 인사이트
doc.add_heading('2. 핵심 인사이트 5가지', 1)
ins = re.findall(r'<div class="ins">.*?<h3>(.*?)</h3>\s*<p class="ev"><b>근거</b>(.*?)</p>\s*<p class="act"><b>앱 반영</b>(.*?)</p>', html, re.S)
assert len(ins) == 5, len(ins)
make_table(['#', '인사이트', '근거(숫자)', '앱 반영'],
           [[str(i + 1), strip(t), strip(e), strip(a)] for i, (t, e, a) in enumerate(ins)],
           [8, 36, 78, CONTENT_W - 122], aligns=[C, None, None, None], size=9)

# ---------------------------------------------------------------- 문항별 결과
doc.add_heading('3. 문항별 분석 결과', 1)
para('비율은 응답자 50명 기준입니다. 여러 개를 고르는 문항(Q5·Q9)은 비율의 합이 100%를 넘습니다. '
     'Q6은 제목에 "최대 3개"라고 되어 있지만 폼에서는 하나만 고르는 객관식으로 설정되어 있어 응답자당 1개씩 집계했습니다.', 9, italic=True, color=SUB)
for q in D['Q']:
    doc.add_heading(q['title'], 2)
    para(q['meta'], 9, color=SUB, after=3)
    rows = [[l, f'{v}명', pct(v)] for l, v, *_ in q['data']]
    shades = {}
    mx = max(v for _, v, *_ in q['data'])
    for i, (_, v, *_) in enumerate(q['data']):
        if v == mx and mx > 0: shades[(i, 0)] = shades[(i, 1)] = shades[(i, 2)] = 'FBE9DC'
    make_table(['선택지', '응답 수', '비율'], rows, [CONTENT_W - 46, 24, 22], aligns=[None, C, C], shades=shades)
    analysis(q['text'])

doc.add_heading('Q10. 자유 의견 (주관식)', 2)
para(f"50명 중 {D['WRITTEN']}명이 작성 · {N - D['WRITTEN']}명은 빈 응답 · 비슷한 내용끼리 묶어 많은 순으로 정리 (비율은 작성자 {D['WRITTEN']}명 기준)", 9, color=SUB, after=3)
rows = []
for g in D['COMMENT_GROUPS']:
    quotes = '\n'.join('· ' + q for q in g['quotes'])
    rows.append([g['name'], f"{g['count']}명", pct(g['count'], D['WRITTEN']), quotes])
make_table(['주제', '응답 수', '비율', '대표 의견'], rows, [38, 16, 14, CONTENT_W - 68], aligns=[None, C, C, None], size=8.5, bold_first_col=True)
q10 = [a for a in re.findall(r'<p class="analysis">(.*?)</p>', html, re.S) if '편의시설 정보(9명)' in a]
analysis(q10[0])

# ---------------------------------------------------------------- 유형별 비교
doc.add_heading('4. 여행자 유형별 비교', 1)
para('동행 유형(Q3) 5개와 해외 여행자(Q2)별로, 각 유형 응답자 중 그 항목을 고른 비율입니다. 괄호 안은 명수, 주황 음영은 그 유형의 1위입니다. '
     '유형별 응답자가 5~15명뿐이라 비율이 크게 흔들리며, 해외 여행자 6명은 동행 유형에도 속해 다른 열과 겹칩니다.', 9, italic=True, color=SUB)
T = D['BYTYPE']['types']
for q in D['BT_ORDER']:
    d = D['BYTYPE']['q'][str(q)]
    doc.add_heading(d['title'], 2)
    colmax = [max(it['counts'][j] for it in d['items']) for j in range(len(T))]
    rows, shades = [], {}
    for ri, it in enumerate(d['items']):
        rows.append([it['label']] + [f"{round(c / T[j]['n'] * 100)}% ({c})" for j, c in enumerate(it['counts'])])
        for j, c in enumerate(it['counts']):
            if c > 0 and c == colmax[j]: shades[(ri, j + 1)] = 'FBE9DC'
    heads = ['항목'] + [f"{t['name']}\n{t['n']}명" for t in T]
    w0 = 30; wc = (CONTENT_W - w0) / len(T)
    make_table(heads, rows, [w0] + [wc] * len(T), aligns=[None] + [C] * len(T), size=8.5, shades=shades)
    analysis(D['BT_TEXT'][str(q)])

# ---------------------------------------------------------------- 대표 그룹
SEG = D['SEGMENTS']
doc.add_heading('5. 대표 응답자 그룹 4개', 1)
para('동행·거주지가 비슷한 사람끼리 묶었습니다. 그룹은 서로 겹치지 않고 합이 50명입니다. 통계적 군집 분석이 아니라 설명하기 쉽게 정한 구분입니다.', 9, italic=True, color=SUB)
make_table(['그룹', '인원', '비율', '나눈 기준'],
           [[s['name'], f"{s['n']}명", pct(s['n']), s['rule']] for s in SEG],
           [46, 16, 14, CONTENT_W - 76], aligns=[None, C, C, None], bold_first_col=True)

def lst(arr, n): return ' · '.join(f'{l} {c}명({pct(c, n)})' for l, c in arr)
def pain_txt(s):
    t = ' / '.join(l for l, _ in s['pain']) + f" — {s['pain'][0][1]}명({pct(s['pain'][0][1], s['n'])})"
    return t + (' 동률' if len(s['pain']) > 1 else '')
def want_txt(s):
    t = ' / '.join(l for l, _ in s['want1']) + f" — {s['want1'][0][1]}명({pct(s['want1'][0][1], s['n'])})"
    if s['want2']: t += f"\n그다음: {', '.join(l for l, _ in s['want2'])} ({pct(s['want2'][0][1], s['n'])})"
    return t
for s in SEG:
    kv_table(f"{s['name']}  ·  {pct(s['n'])} ({s['n']}명)", [
        ('동행', lst(s['with'], s['n'])), ('연령', lst(s['age'], s['n'])), ('이동 수단', lst(s['move'], s['n'])),
        ('가장 큰 불편', pain_txt(s)), ('가장 원하는 기능', want_txt(s))])

# ---------------------------------------------------------------- 페르소나
doc.add_heading('6. 페르소나 4명', 1)
para('대표 그룹마다 가장 흔한 특징을 모아 만든 가상 인물입니다. 이름과 이야기는 이해를 돕기 위한 가상 설정이고, 불편과 기대 기능은 그룹 집계 값입니다.', 9, italic=True, color=SUB)
for pp in D['PERSONAS']:
    s = next(x for x in SEG if x['key'] == pp['key'])
    kv_table(f"{pp['name']}  ·  {pp['tag']}", [
        ('소속 그룹', f"{s['name']} ({pct(s['n'])})"), ('이야기', pp['story']), ('목표', pp['goal']),
        ('가장 큰 불편', pain_txt(s)), ('가장 원하는 기능', want_txt(s).replace('\n', ' ')), ('앱이 해 줄 일', pp['help'])])

doc.core_properties.title = '제주 여행자 불편 사항 설문 리포트'
doc.core_properties.author = ''
doc.save(OUT)
print('저장:', OUT)
