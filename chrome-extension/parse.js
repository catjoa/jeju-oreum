/**
 * 설문지 마크다운 파서
 *
 * 인식하는 형식 (docs/설문지.md 와 같음)
 *   # 제목                              → 폼 제목
 *   (제목 아래 첫 문단)                  → 폼 설명
 *   **Q1. 질문**                        → 문항 시작
 *   *(최대 3개)*  /  (모두 선택)         → 체크박스 (최대 개수는 제목 뒤에 안내문으로 붙임)
 *   - [ ] 선택지                        → 선택지 (없으면 장문형 주관식)
 *   - [ ] 기타                          → '기타' 직접 입력 칸으로 변환
 *   > ____                              → 주관식(장문형, 선택 사항)
 */
(function (root) {
  'use strict';

  function stripMd(s) {
    return s.replace(/\*\*/g, '').replace(/^\*+|\*+$/g, '').replace(/_{3,}/g, '').trim();
  }

  function parse(md) {
    var lines = md.replace(/\r\n?/g, '\n').split('\n');
    var result = { title: '', description: '', questions: [] };
    var cur = null;
    var sawFirstQuestion = false;
    var descLines = [];
    var descDone = false;

    function finish() {
      if (!cur) return;
      var opts = cur.options;
      if (opts.length === 0) {
        cur.type = 'paragraph';
        cur.required = false;
      } else if (cur.max || cur.multi) {
        cur.type = 'checkbox';
        cur.required = true;
      } else {
        cur.type = 'radio';
        cur.required = true;
      }
      cur.other = opts.indexOf('기타') >= 0;
      cur.options = opts.filter(function (o) { return o !== '기타'; });
      if (cur.type === 'checkbox' && cur.max) cur.fullTitle = cur.title + ' (최대 ' + cur.max + '개)';
      else cur.fullTitle = cur.title;
      result.questions.push(cur);
      cur = null;
    }

    function readHint(text) {
      var m = text.match(/최대\s*(\d+)\s*개/);
      if (m) cur.max = parseInt(m[1], 10);
      if (/모두\s*선택|복수\s*선택/.test(text)) cur.multi = true;
    }

    lines.forEach(function (raw) {
      var line = raw.trim();

      var h1 = line.match(/^#\s+(.+)$/);
      if (h1 && !result.title) { result.title = stripMd(h1[1]); return; }

      var q = line.match(/^\*\*\s*(Q\s*\d+\s*[.)].+?)\s*\*\*\s*(.*)$/);
      if (q) {
        finish();
        sawFirstQuestion = true;
        descDone = true;
        cur = { title: stripMd(q[1]).replace(/^Q\s*(\d+)\s*\)/, 'Q$1.'), options: [], max: 0, multi: false };
        readHint(q[2] || '');
        return;
      }

      if (!sawFirstQuestion) {
        if (/^(---+|##\s)/.test(line)) descDone = true;
        else if (!descDone && line && !/^[-*>#]/.test(line)) descLines.push(line);
        return;
      }

      if (!cur) return;

      var opt = line.match(/^[-*]\s*\[\s*[xX ]?\s*\]\s*(.+)$/);
      if (opt) { cur.options.push(stripMd(opt[1])); return; }

      if (/^\*\(.+\)\*$|^\(.+\)$/.test(line)) { readHint(line); return; }
      // '## 2부' 같은 구역 제목이나 '---' 는 문항 내용이 아니므로 무시
    });
    finish();

    result.description = descLines.join('\n');
    return result;
  }

  if (typeof module !== 'undefined' && module.exports) module.exports = { parse: parse };
  else root.parseSurveyMd = parse;
})(typeof window !== 'undefined' ? window : this);
