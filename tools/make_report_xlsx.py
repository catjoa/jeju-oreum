"""설문 응답(docs/설문결과.xlsx)을 문항별로 집계해 report.xlsx 로 만든다.

사용법:  python tools/make_report_xlsx.py [응답.xlsx] [출력.xlsx]
 - 문항마다 시트 1개: 왼쪽 집계 표(응답 수는 숫자 칸, 비율은 수식), 오른쪽에 그 표를 가리키는 차트.
 - 응답 수 칸의 숫자를 고치면 비율과 차트가 함께 바뀐다.
"""
import sys
from collections import Counter

import openpyxl
from openpyxl.chart import BarChart, PieChart, Reference
from openpyxl.chart.label import DataLabelList
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

SRC = sys.argv[1] if len(sys.argv) > 1 else 'docs/설문결과.xlsx'
OUT = sys.argv[2] if len(sys.argv) > 2 else 'report.xlsx'

# 복수 선택 문항은 선택지 안에 쉼표가 있어(예: "주차 공간 부족, 주차 정보 …") 알려진 선택지로 잘라 센다.
MULTI = {
    5: ['블로그·후기', '인스타그램·유튜브 등 SNS', '지도 앱 (네이버·카카오·구글 등)', '여행 플랫폼·예약 앱', '지인 추천', '관광 안내소·공식 관광 사이트'],
    9: ['실시간 날씨에 맞춘 일정·코스 추천', '동선에 맞춘 이동 시간·교통 안내', '주차장 위치와 혼잡도 정보', '맛집·명소의 실시간 대기·혼잡 현황',
        '오름·해변 등 탐방 안내와 안전 정보', '외국어 번역·소통 지원', '화장실·편의시설 지도', '여행 경비 기록과 정산'],
}
# 선택지 전체 목록(응답이 0명인 선택지도 표에 나오게 한다)
ALL = {
    1: ['10대', '20대', '30대', '40대', '50대', '60대 이상'],
    2: ['수도권', '그 외 국내 지역', '해외'],
    3: ['혼자', '연인·부부', '친구', '아이 동반 가족', '부모님 동반 가족'],
    4: ['렌터카', '택시', '버스 등 대중교통', '자전거·전동 킥보드', '투어 버스·단체 차량', '주로 걸어서 이동'],
    6: ['이동이 불편함 (대중교통 배차 간격, 노선 이해 어려움 등)', '주차 공간 부족, 주차 정보 찾기 어려움', '믿을 만한 맛집·카페 정보를 고르기 어려움',
        '대기 시간이 길고 혼잡 상황을 미리 알기 어려움', '날씨(비·바람·안개)에 따라 일정을 바꾸기 어려움', '가격이 비싸거나 바가지를 걱정함',
        '언어 소통이 어려움', '화장실·쉼터·충전소 등 편의시설 위치를 모름', '불편한 점이 없었음'],
    7: ['장소 간 이동 시간을 가늠하기 어려움', '제주의 동서남북이 넓어 동선을 짜기 어려움', '정보가 너무 많아 고르기 어려움',
        '비 오는 날 갈 만한 곳(대체 코스)을 모름', '예약이 필요한 곳과 시간을 챙기기 어려움', '일정을 짜는 데 어려움이 없음'],
    8: ['검색 (포털·SNS)', '지도 앱·여행 앱 확인', '지인에게 문의', '현지 주민·가게·숙소 직원에게 문의', '관광 안내소·고객센터 문의', '그냥 넘어감'],
}
ALL.update(MULTI)

SHEETS = {  # 문항 번호 -> (시트 이름, 차트 종류, 정렬)
    1: ('Q1 연령대', 'col', 'keep'),
    2: ('Q2 거주지', 'pie', 'desc'),
    3: ('Q3 동행', 'pie', 'desc'),
    4: ('Q4 이동 수단', 'bar', 'desc'),
    5: ('Q5 정보 출처', 'bar', 'desc'),
    6: ('Q6 불편한 점', 'bar', 'desc'),
    7: ('Q7 일정 어려움', 'bar', 'desc'),
    8: ('Q8 해결 방법', 'bar', 'desc'),
    9: ('Q9 원하는 기능', 'bar', 'desc'),
}

# 주관식(Q10) 주제 묶음 — report.html 과 같은 분류
Q10_GROUPS = [
    ('화장실·쉼터 등 편의시설 정보', 9), ('대중교통·이동 시간 안내', 7), ('비용 정산·가격 정보', 5), ('날씨·시간대에 맞춘 코스 추천', 4),
    ('외국어 안내·번역', 4), ('주차 정보', 3), ('대기·예약 정보', 3), ('기타 (정보 과다, 오름 안전)', 2),
]

SEA, SEA_D, CITRUS = '137A8A', '0D5A67', 'C75A0B'
thin = Side(style='thin', color='DFE6E4')
BORDER = Border(left=thin, right=thin, top=thin, bottom=thin)


def load():
    ws = openpyxl.load_workbook(SRC).worksheets[0]
    head = [c for c in next(ws.iter_rows(max_row=1, values_only=True))]
    rows = [r for r in ws.iter_rows(min_row=2, values_only=True) if r[0] is not None]
    return head, rows


def split_multi(text, opts):
    found, rest = [], text or ''
    for o in sorted(opts, key=len, reverse=True):
        if o in rest:
            found.append(o)
            rest = rest.replace(o, '')
    return found


def count(rows, q):
    cnt = Counter()
    for r in rows:
        v = r[q]
        if not v:
            continue
        if q in MULTI:
            cnt.update(split_multi(v, MULTI[q]))
        else:
            cnt[v] += 1
    for o in ALL[q]:
        cnt.setdefault(o, 0)
    return cnt


def style_header(ws, row, cols):
    for c in range(1, cols + 1):
        cell = ws.cell(row=row, column=c)
        cell.font = Font(bold=True, color='FFFFFF')
        cell.fill = PatternFill('solid', fgColor=SEA_D)
        cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
        cell.border = BORDER


def make_chart(kind, ws, n, title, label_col=1, val_col=2, header_row=3):
    first, last = header_row + 1, header_row + n
    data = Reference(ws, min_col=val_col, min_row=header_row, max_row=last)  # 헤더 포함 → 시리즈 이름
    cats = Reference(ws, min_col=label_col, min_row=first, max_row=last)
    if kind == 'pie':
        ch = PieChart()
        ch.add_data(data, titles_from_data=True)
        ch.set_categories(cats)
        ch.dataLabels = DataLabelList()
        ch.dataLabels.showPercent = True
        ch.dataLabels.showVal = False
        ch.dataLabels.showCatName = False
        ch.dataLabels.showSerName = False
        ch.dataLabels.showLeaderLines = False
        ch.legend.position = 'r'
    else:
        ch = BarChart()
        ch.type = 'col' if kind == 'col' else 'bar'
        ch.add_data(data, titles_from_data=True)
        ch.set_categories(cats)
        ch.legend = None
        ch.series[0].graphicalProperties.solidFill = SEA
        ch.gapWidth = 60
        ch.dataLabels = DataLabelList()
        ch.dataLabels.showVal = True
        ch.dataLabels.showSerName = False
        ch.dataLabels.showCatName = False
        ch.dataLabels.showLegendKey = False
        ch.x_axis.delete = False
        ch.y_axis.delete = False
        ch.y_axis.majorGridlines = None
        ch.y_axis.title = None
        ch.x_axis.title = None
        if kind == 'bar':                       # 가로 막대는 표의 첫 행이 맨 위에 오게
            ch.x_axis.scaling.orientation = 'maxMin'
            ch.y_axis.crosses = 'max'
    ch.title = title
    ch.title.overlay = False          # 제목이 첫 막대와 겹치지 않게
    ch.width = 22
    ch.height = 11 if kind == 'pie' else max(9, min(16, 4.5 + n * 1.0))
    return ch


def build():
    head, rows = load()
    N = len(rows)
    wb = openpyxl.Workbook()
    wb.remove(wb.active)

    for q, (name, kind, order) in SHEETS.items():
        cnt = count(rows, q)
        items = list(ALL[q]) if order == 'keep' else [k for k, _ in sorted(cnt.items(), key=lambda kv: (-kv[1], ALL[q].index(kv[0])))]
        ws = wb.create_sheet(name)
        ws['A1'] = head[q]
        ws['A1'].font = Font(bold=True, size=13, color=SEA_D)
        ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=3)
        ws['A1'].alignment = Alignment(wrap_text=True, vertical='center')
        ws.row_dimensions[1].height = 34
        base = '응답자 수' if q in MULTI else '응답자 수'
        ws['A2'] = f'※ 응답 수 칸(파란 글씨)의 숫자를 고치면 비율과 오른쪽 차트가 같이 바뀝니다.' + (' 복수 선택이라 합계가 응답자 수를 넘습니다.' if q in MULTI else '')
        ws['A2'].font = Font(italic=True, size=9, color='5B6A6F')
        ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=3)

        for c, h in enumerate(['선택지', '응답 수(명)', '비율'], 1):
            ws.cell(row=3, column=c, value=h)
        style_header(ws, 3, 3)
        n = len(items)
        first, last = 4, 3 + n
        tot_row = last + 1
        base_cell = f'$B${tot_row + 1}'
        for i, it in enumerate(items):
            r = 4 + i
            ws.cell(row=r, column=1, value=it).alignment = Alignment(wrap_text=True, vertical='center')
            vc = ws.cell(row=r, column=2, value=cnt[it])
            vc.font = Font(color='0000FF', bold=True)         # 입력 칸은 파란 글씨
            vc.alignment = Alignment(horizontal='center')
            pc = ws.cell(row=r, column=3, value=f'=IF({base_cell}=0,0,B{r}/{base_cell})')
            pc.number_format = '0%'
            pc.alignment = Alignment(horizontal='center')
            for c in range(1, 4):
                ws.cell(row=r, column=c).border = BORDER
        # 합계·기준 행
        ws.cell(row=tot_row, column=1, value='응답 합계(선택 수)')
        ws.cell(row=tot_row, column=2, value=f'=SUM(B{first}:B{last})')
        ws.cell(row=tot_row + 1, column=1, value='응답자 수(비율 계산 기준)')
        ws.cell(row=tot_row + 1, column=2, value=N)
        ws.cell(row=tot_row + 1, column=2).font = Font(color='0000FF', bold=True)
        for r in (tot_row, tot_row + 1):
            ws.cell(row=r, column=1).font = Font(bold=True)
            ws.cell(row=r, column=2).alignment = Alignment(horizontal='center')
            for c in range(1, 4):
                ws.cell(row=r, column=c).border = BORDER
                ws.cell(row=r, column=c).fill = PatternFill('solid', fgColor='EEF6F6')
        ws.column_dimensions['A'].width = 46
        ws.column_dimensions['B'].width = 13
        ws.column_dimensions['C'].width = 9
        ws.column_dimensions['D'].width = 3
        ws.add_chart(make_chart(kind, ws, n, name.split(' ', 1)[1]), 'E3')
        ws.freeze_panes = 'A4'

    # Q10 주관식: 주제별 묶음
    ws = wb.create_sheet('Q10 자유 의견')
    ws['A1'] = head[10]
    ws['A1'].font = Font(bold=True, size=13, color=SEA_D)
    ws.merge_cells('A1:C1')
    ws['A1'].alignment = Alignment(wrap_text=True, vertical='center')
    ws.row_dimensions[1].height = 34
    written = sum(1 for r in rows if r[10] and r[10].replace('[테스트]', '').strip())
    ws['A2'] = '※ 비슷한 내용끼리 묶은 주제별 응답 수입니다. 숫자를 고치면 비율과 차트가 같이 바뀝니다.'
    ws['A2'].font = Font(italic=True, size=9, color='5B6A6F')
    ws.merge_cells('A2:C2')
    for c, h in enumerate(['주제', '응답 수(명)', '비율'], 1):
        ws.cell(row=3, column=c, value=h)
    style_header(ws, 3, 3)
    n = len(Q10_GROUPS)
    tot_row = 4 + n
    for i, (g, v) in enumerate(Q10_GROUPS):
        r = 4 + i
        ws.cell(row=r, column=1, value=g)
        vc = ws.cell(row=r, column=2, value=v)
        vc.font = Font(color='0000FF', bold=True)
        vc.alignment = Alignment(horizontal='center')
        pc = ws.cell(row=r, column=3, value=f'=IF($B${tot_row + 1}=0,0,B{r}/$B${tot_row + 1})')
        pc.number_format = '0%'
        pc.alignment = Alignment(horizontal='center')
        for c in range(1, 4):
            ws.cell(row=r, column=c).border = BORDER
    ws.cell(row=tot_row, column=1, value='응답 합계')
    ws.cell(row=tot_row, column=2, value=f'=SUM(B4:B{3 + n})')
    ws.cell(row=tot_row + 1, column=1, value='서술 응답자 수(비율 계산 기준)')
    ws.cell(row=tot_row + 1, column=2, value=written)
    ws.cell(row=tot_row + 1, column=2).font = Font(color='0000FF', bold=True)
    for r in (tot_row, tot_row + 1):
        ws.cell(row=r, column=1).font = Font(bold=True)
        ws.cell(row=r, column=2).alignment = Alignment(horizontal='center')
        for c in range(1, 4):
            ws.cell(row=r, column=c).border = BORDER
            ws.cell(row=r, column=c).fill = PatternFill('solid', fgColor='EEF6F6')
    ws.column_dimensions['A'].width = 46
    ws.column_dimensions['B'].width = 13
    ws.column_dimensions['C'].width = 9
    ws.column_dimensions['D'].width = 3
    ws.add_chart(make_chart('bar', ws, n, '자유 의견 주제'), 'E3')
    ws.freeze_panes = 'A4'

    wb.save(OUT)
    print(f'저장: {OUT}  (응답 {N}명, 서술 응답 {written}명, 시트 {len(wb.sheetnames)}개)')
    return wb


if __name__ == '__main__':
    build()
