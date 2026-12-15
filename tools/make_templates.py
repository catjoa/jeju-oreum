# -*- coding: utf-8 -*-
"""
확장 프로그램용 엑셀 양식을 만드는 스크립트.

  python tools/make_templates.py <survey.json 경로>

  - chrome-extension/templates/설문지_양식.xlsx  : 비어 있는 양식 (예시 3문항 포함)
  - chrome-extension/templates/제주설문지.xlsx   : docs/설문지.md 의 10문항을 채운 완성본 (시험용)

survey.json 은 chrome-extension/parse.js 로 설문지.md 를 읽어 낸 결과입니다.
"""
import json
import os
import sys

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.worksheet.datavalidation import DataValidation

MAX_OPTIONS = 15
TEAL = "137A8A"
SOFT = "E3F3F5"
CITRUS = "FDE9D6"

thin = Side(style="thin", color="C9D6D9")
BORDER = Border(left=thin, right=thin, top=thin, bottom=thin)
HEAD_FONT = Font(bold=True, color="FFFFFF", name="맑은 고딕")
HEAD_FILL = PatternFill("solid", fgColor=TEAL)
BASE_FONT = Font(name="맑은 고딕")

TYPE_LABEL = {"radio": "객관식", "checkbox": "체크박스", "paragraph": "주관식"}


def build(path, title, description, questions, blank_rows=30):
    wb = Workbook()

    # ---------- 1. 작성 방법 ----------
    guide = wb.active
    guide.title = "작성 방법"
    lines = [
        ("구글폼 자동 입력용 설문지 양식", True),
        ("", False),
        ("1. [폼 정보] 시트에 설문 제목과 설명을 적습니다.", False),
        ("2. [문항] 시트에 한 줄에 질문 하나씩 적습니다. 질문 번호(Q1, Q2…)는 자동으로 붙으니 적지 않습니다.", False),
        ("3. 유형은 칸을 눌러 목록에서 고릅니다.", False),
        ("     · 객관식  : 선택지 중 하나만 고르는 질문", False),
        ("     · 체크박스: 여러 개를 고를 수 있는 질문 ([최대 선택] 칸에 숫자를 적으면 제목 뒤에 '(최대 N개)'가 붙습니다)", False),
        ("     · 주관식  : 글로 자유롭게 적는 질문 (선택지는 비워 둡니다)", False),
        ("4. 필수는 O(꼭 답해야 함) 또는 X(건너뛰어도 됨)로 고릅니다. 비워 두면 객관식·체크박스는 O, 주관식은 X로 처리됩니다.", False),
        ("5. 선택지는 [선택지 1], [선택지 2]… 칸에 하나씩 적습니다. 위에서부터 빈칸 없이 채워 주세요. (최대 %d개)" % MAX_OPTIONS, False),
        ("6. 선택지 이름을 '기타'로 적으면 응답자가 직접 입력하는 '기타' 칸으로 만들어집니다.", False),
        ("7. 저장한 뒤, 크롬 확장 프로그램에서 이 파일을 올리고 구글폼 편집 화면에서 [폼에 입력하기]를 누릅니다.", False),
        ("", False),
        ("※ 시트 이름([폼 정보], [문항])과 맨 윗줄의 제목 칸은 바꾸지 마세요.", False),
        ("※ 빈 줄은 건너뜁니다. 예시 줄은 지우고 쓰셔도 됩니다.", False),
    ]
    for i, (text, bold) in enumerate(lines, start=1):
        c = guide.cell(row=i, column=1, value=text)
        c.font = Font(name="맑은 고딕", bold=bold, size=14 if bold else 11, color=TEAL if bold else "1D2B33")
        c.alignment = Alignment(wrap_text=True, vertical="top")
    guide.column_dimensions["A"].width = 120

    # ---------- 2. 폼 정보 ----------
    info = wb.create_sheet("폼 정보")
    for r, (label, value) in enumerate([("제목", title), ("설명", description)], start=1):
        a = info.cell(row=r, column=1, value=label)
        a.font, a.fill, a.border = HEAD_FONT, HEAD_FILL, BORDER
        a.alignment = Alignment(horizontal="center", vertical="center")
        b = info.cell(row=r, column=2, value=value)
        b.font, b.border = BASE_FONT, BORDER
        b.alignment = Alignment(wrap_text=True, vertical="top")
    info.column_dimensions["A"].width = 10
    info.column_dimensions["B"].width = 90
    info.row_dimensions[2].height = 60

    # ---------- 3. 문항 ----------
    sheet = wb.create_sheet("문항")
    headers = ["질문", "유형", "필수", "최대 선택"] + ["선택지 %d" % i for i in range(1, MAX_OPTIONS + 1)]
    for col, name in enumerate(headers, start=1):
        c = sheet.cell(row=1, column=col, value=name)
        c.font, c.fill, c.border = HEAD_FONT, HEAD_FILL, BORDER
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    sheet.row_dimensions[1].height = 24

    for r, q in enumerate(questions, start=2):
        title_text = q["title"]
        # "Q1. " 같은 번호는 확장 프로그램이 자동으로 붙이므로 양식에는 적지 않는다.
        if title_text[:1] == "Q" and ". " in title_text[:6]:
            title_text = title_text.split(". ", 1)[1]
        options = list(q["options"]) + (["기타"] if q.get("other") else [])
        row = [title_text, TYPE_LABEL[q["type"]], "O" if q["required"] else "X", q.get("max") or None] + options
        for col, value in enumerate(row, start=1):
            c = sheet.cell(row=r, column=col, value=value)
            c.font, c.border = BASE_FONT, BORDER
            c.alignment = Alignment(wrap_text=True, vertical="top")

    last_filled = len(questions) + 1
    for r in range(last_filled + 1, last_filled + 1 + blank_rows):
        for col in range(1, len(headers) + 1):
            c = sheet.cell(row=r, column=col)
            c.font, c.border = BASE_FONT, BORDER
            c.alignment = Alignment(wrap_text=True, vertical="top")

    sheet.column_dimensions["A"].width = 52
    sheet.column_dimensions["B"].width = 10
    sheet.column_dimensions["C"].width = 7
    sheet.column_dimensions["D"].width = 10
    for col in range(5, 5 + MAX_OPTIONS):
        sheet.column_dimensions[sheet.cell(row=1, column=col).column_letter].width = 24
    sheet.freeze_panes = "B2"

    end_row = last_filled + blank_rows
    dv_type = DataValidation(type="list", formula1='"객관식,체크박스,주관식"', allow_blank=True,
                             showErrorMessage=True, errorTitle="유형", error="목록에서 골라 주세요.")
    dv_req = DataValidation(type="list", formula1='"O,X"', allow_blank=True,
                            showErrorMessage=True, errorTitle="필수", error="O 또는 X를 골라 주세요.")
    dv_max = DataValidation(type="whole", operator="between", formula1="1", formula2=str(MAX_OPTIONS),
                            allow_blank=True, showErrorMessage=True, errorTitle="최대 선택",
                            error="1 이상의 숫자를 적어 주세요.")
    for dv, col in ((dv_type, "B"), (dv_req, "C"), (dv_max, "D")):
        sheet.add_data_validation(dv)
        dv.add("%s2:%s%d" % (col, col, end_row))

    # 선택지 칸을 눈에 띄게 연한 색으로
    soft = PatternFill("solid", fgColor=SOFT)
    for r in range(2, end_row + 1):
        for col in range(1, 5):
            sheet.cell(row=r, column=col).fill = PatternFill("solid", fgColor="FFFFFF")
        for col in range(5, 5 + MAX_OPTIONS):
            sheet.cell(row=r, column=col).fill = soft

    wb.active = 1
    os.makedirs(os.path.dirname(path), exist_ok=True)
    wb.save(path)


def main():
    survey_json = sys.argv[1]
    with open(survey_json, encoding="utf-8") as f:
        survey = json.load(f)

    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    out_dir = os.path.join(root, "chrome-extension", "templates")

    examples = [
        {"title": "Q1. 연령대를 알려 주세요.", "type": "radio", "required": True,
         "options": ["10대", "20대", "30대", "40대 이상"], "other": False},
        {"title": "Q2. 마음에 드는 것을 모두 골라 주세요.", "type": "checkbox", "required": True, "max": 2,
         "options": ["바다", "오름", "맛집"], "other": True},
        {"title": "Q3. 하고 싶은 말을 자유롭게 적어 주세요.", "type": "paragraph", "required": False,
         "options": [], "other": False},
    ]
    build(os.path.join(out_dir, "설문지_양식.xlsx"), "여기에 설문 제목을 적어 주세요",
          "여기에 설문 설명을 적어 주세요. (비워 두어도 됩니다)", examples)
    build(os.path.join(out_dir, "제주설문지.xlsx"), survey["title"], survey["description"], survey["questions"])
    print("ok:", out_dir)


if __name__ == "__main__":
    main()
