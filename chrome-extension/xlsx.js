/**
 * 엑셀(.xlsx) 설문 양식 읽기 - 외부 라이브러리 없이 동작
 *
 * .xlsx 는 zip 파일이므로 zip 을 풀고(브라우저 내장 DecompressionStream 사용),
 * 시트 XML 을 읽어서 parse.js 와 같은 모양의 결과 { title, description, questions[] } 로 바꿉니다.
 *
 * 양식 규칙 (templates/설문지_양식.xlsx)
 *   [폼 정보] 시트 : A1 "제목" / B1 값,  A2 "설명" / B2 값
 *   [문항] 시트    : 1행은 머리글, 2행부터  질문 | 유형 | 필수 | 최대 선택 | 선택지 1, 2, 3 …
 */
(function (root) {
  'use strict';

  // ---------------------------------------------------------------- zip
  async function inflateRaw(bytes) {
    var ds = new DecompressionStream('deflate-raw');
    var stream = new Blob([bytes]).stream().pipeThrough(ds);
    return new Uint8Array(await new Response(stream).arrayBuffer());
  }

  async function readZip(buffer) {
    var view = new DataView(buffer);
    var u8 = new Uint8Array(buffer);

    // 파일 끝의 'End of central directory' 레코드 위치 찾기
    var eocd = -1;
    for (var i = u8.length - 22; i >= Math.max(0, u8.length - 65557); i--) {
      if (view.getUint32(i, true) === 0x06054b50) { eocd = i; break; }
    }
    if (eocd < 0) throw new Error('엑셀(.xlsx) 파일이 아닙니다. (zip 구조를 찾지 못함)');

    var count = view.getUint16(eocd + 10, true);
    var pos = view.getUint32(eocd + 16, true);
    var decoder = new TextDecoder('utf-8');
    var files = {};

    for (var n = 0; n < count; n++) {
      if (view.getUint32(pos, true) !== 0x02014b50) throw new Error('손상된 엑셀 파일입니다.');
      var method = view.getUint16(pos + 10, true);
      var compSize = view.getUint32(pos + 20, true);
      var nameLen = view.getUint16(pos + 28, true);
      var extraLen = view.getUint16(pos + 30, true);
      var commentLen = view.getUint16(pos + 32, true);
      var localOffset = view.getUint32(pos + 42, true);
      var name = decoder.decode(u8.subarray(pos + 46, pos + 46 + nameLen));
      pos += 46 + nameLen + extraLen + commentLen;

      files[name] = { method: method, compSize: compSize, localOffset: localOffset };
    }

    async function read(name) {
      var f = files[name];
      if (!f) return null;
      var lo = f.localOffset;
      var lNameLen = view.getUint16(lo + 26, true);
      var lExtraLen = view.getUint16(lo + 28, true);
      var start = lo + 30 + lNameLen + lExtraLen;
      var data = u8.subarray(start, start + f.compSize);
      var out = f.method === 0 ? data : await inflateRaw(data);
      return decoder.decode(out);
    }

    return { names: Object.keys(files), read: read };
  }

  // ---------------------------------------------------------------- xml (정규식 기반의 간단한 해석)
  function decodeXml(s) {
    return s
      .replace(/&#x([0-9a-fA-F]+);/g, function (_, h) { return String.fromCodePoint(parseInt(h, 16)); })
      .replace(/&#(\d+);/g, function (_, d) { return String.fromCodePoint(parseInt(d, 10)); })
      .replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&quot;/g, '"').replace(/&apos;/g, "'")
      .replace(/&amp;/g, '&');
  }

  function textOf(xml) {
    // <t>…</t> 조각을 모두 이어 붙임 (서식이 섞인 글자 <r><t>…</t></r> 포함, 발음 표기 <rPh> 는 제외)
    var cleaned = xml.replace(/<rPh[\s\S]*?<\/rPh>/g, '');
    var out = '';
    var re = /<t(?:\s[^>]*)?>([\s\S]*?)<\/t>/g, m;
    while ((m = re.exec(cleaned))) out += m[1];
    return decodeXml(out);
  }

  function parseSharedStrings(xml) {
    var list = [];
    if (!xml) return list;
    var re = /<si>([\s\S]*?)<\/si>|<si\/>/g, m;
    while ((m = re.exec(xml))) list.push(m[1] ? textOf(m[1]) : '');
    return list;
  }

  function colIndex(ref) {
    var letters = ref.replace(/[^A-Z]/gi, '').toUpperCase();
    var n = 0;
    for (var i = 0; i < letters.length; i++) n = n * 26 + (letters.charCodeAt(i) - 64);
    return n - 1;
  }

  // 시트 XML → 2차원 배열 (행/열 순서, 빈 칸은 '')
  function parseSheet(xml, shared) {
    var rows = [];
    var rowRe = /<row\b[^>]*?(?:\sr="(\d+)")?[^>]*?(?:\/>|>([\s\S]*?)<\/row>)/g, rm;
    while ((rm = rowRe.exec(xml))) {
      var body = rm[2] || '';
      var cells = [];
      var cellRe = /<c\b([^>]*?)(?:\/>|>([\s\S]*?)<\/c>)/g, cm;
      var seq = 0;
      while ((cm = cellRe.exec(body))) {
        var attrs = cm[1], inner = cm[2] || '';
        var ref = (attrs.match(/\br="([A-Z]+\d+)"/) || [])[1];
        var idx = ref ? colIndex(ref) : seq;
        seq = idx + 1;
        var type = (attrs.match(/\bt="(\w+)"/) || [])[1];
        var value = '';
        if (type === 's') {
          var v = (inner.match(/<v>([\s\S]*?)<\/v>/) || [])[1];
          value = v != null ? (shared[parseInt(v, 10)] || '') : '';
        } else if (type === 'inlineStr') {
          value = textOf(inner);
        } else {
          var v2 = (inner.match(/<v>([\s\S]*?)<\/v>/) || [])[1];
          value = v2 != null ? decodeXml(v2) : '';
          if (type === 'b') value = v2 === '1' ? 'TRUE' : 'FALSE';
        }
        cells[idx] = value;
      }
      var rowNo = rm[1] ? parseInt(rm[1], 10) - 1 : rows.length;
      rows[rowNo] = cells;
    }
    // 빈 줄(undefined)을 빈 배열로
    for (var i = 0; i < rows.length; i++) if (!rows[i]) rows[i] = [];
    return rows;
  }

  async function readWorkbook(buffer) {
    var zip = await readZip(buffer);
    var wbXml = await zip.read('xl/workbook.xml');
    if (!wbXml) throw new Error('엑셀 통합문서 정보를 찾지 못했습니다.');
    var relsXml = (await zip.read('xl/_rels/workbook.xml.rels')) || '';
    var shared = parseSharedStrings(await zip.read('xl/sharedStrings.xml'));

    var rels = {};
    var relRe = /<Relationship\b[^>]*>/g, rr;
    while ((rr = relRe.exec(relsXml))) {
      var id = (rr[0].match(/\bId="([^"]+)"/) || [])[1];
      var target = (rr[0].match(/\bTarget="([^"]+)"/) || [])[1];
      if (id && target) rels[id] = target.replace(/^\//, '').replace(/^(?!xl\/)/, 'xl/');
    }

    var sheets = {};
    var shRe = /<sheet\b[^>]*>/g, sm;
    while ((sm = shRe.exec(wbXml))) {
      var name = decodeXml((sm[0].match(/\bname="([^"]*)"/) || [])[1] || '');
      var rid = (sm[0].match(/\br:id="([^"]+)"/) || sm[0].match(/\bid="([^"]+)"/) || [])[1];
      var path = rels[rid];
      if (name && path) sheets[name] = path;
    }

    return {
      sheetNames: Object.keys(sheets),
      getRows: async function (sheetName) {
        var path = sheets[sheetName];
        if (!path) return null;
        var xml = await zip.read(path);
        return xml ? parseSheet(xml, shared) : null;
      }
    };
  }

  // ---------------------------------------------------------------- 설문 양식 해석
  var TYPE_ALIASES = {
    '객관식': 'radio', '단일': 'radio', '단일선택': 'radio', '라디오': 'radio', 'radio': 'radio',
    '체크박스': 'checkbox', '복수': 'checkbox', '복수선택': 'checkbox', '다중선택': 'checkbox', 'checkbox': 'checkbox',
    '주관식': 'paragraph', '서술형': 'paragraph', '장문형': 'paragraph', '장문': 'paragraph', 'paragraph': 'paragraph'
  };

  function norm(s) { return String(s == null ? '' : s).replace(/\s+/g, ' ').trim(); }

  async function parseXlsx(buffer) {
    var wb = await readWorkbook(buffer);
    var result = { title: '', description: '', questions: [] };

    var info = await wb.getRows('폼 정보');
    if (info) {
      info.forEach(function (r) {
        var label = norm(r[0]), value = String(r[1] == null ? '' : r[1]).trim();
        if (label === '제목') result.title = value;
        if (label === '설명') result.description = value;
      });
    }

    var rows = await wb.getRows('문항');
    if (!rows) throw new Error('[문항] 시트를 찾지 못했습니다. 양식의 시트 이름을 바꾸지 않았는지 확인해 주세요.');

    var header = (rows[0] || []).map(norm);
    var iQ = header.indexOf('질문'), iType = header.indexOf('유형'), iReq = header.indexOf('필수'), iMax = header.indexOf('최대 선택');
    var optCols = [];
    header.forEach(function (h, i) { if (/^선택지\s*\d+$/.test(h)) optCols.push(i); });
    if (iQ < 0 || iType < 0) throw new Error('[문항] 시트 맨 윗줄에 "질문", "유형" 칸이 있어야 합니다.');

    var no = 0;
    for (var r = 1; r < rows.length; r++) {
      var row = rows[r] || [];
      var qText = String(row[iQ] == null ? '' : row[iQ]).trim();
      if (!qText) continue;   // 빈 줄은 건너뜀
      no++;

      var typeRaw = norm(row[iType]).replace(/\s/g, '');
      var options = [];
      optCols.forEach(function (c) { var v = norm(row[c]); if (v) options.push(v); });

      var type = TYPE_ALIASES[typeRaw];
      if (!type) {
        if (typeRaw) throw new Error((r + 1) + '행: 유형 "' + typeRaw + '" 을(를) 알 수 없습니다. 객관식·체크박스·주관식 중에서 골라 주세요.');
        type = options.length ? 'radio' : 'paragraph';
      }
      if (type !== 'paragraph' && options.length < 1) {
        throw new Error((r + 1) + '행: "' + qText.slice(0, 20) + '" 질문에 선택지가 없습니다.');
      }

      var reqRaw = iReq >= 0 ? norm(row[iReq]).toUpperCase() : '';
      var required = reqRaw === '' ? type !== 'paragraph' : /^(O|Y|YES|예|네|TRUE|1|필수)$/.test(reqRaw);

      var max = 0;
      if (type === 'checkbox' && iMax >= 0) {
        var mv = parseInt(norm(row[iMax]), 10);
        if (mv > 0) max = mv;
      }

      var other = options.indexOf('기타') >= 0;
      if (type === 'paragraph') { options = []; other = false; }
      else options = options.filter(function (o) { return o !== '기타'; });

      var title = 'Q' + no + '. ' + qText.replace(/^Q\s*\d+\s*[.)]\s*/i, '');   // 번호를 직접 적었어도 중복되지 않게
      result.questions.push({
        title: title,
        fullTitle: type === 'checkbox' && max ? title + ' (최대 ' + max + '개)' : title,
        type: type, required: required, max: max, multi: type === 'checkbox',
        options: options, other: other
      });
    }

    if (!result.questions.length) throw new Error('[문항] 시트에서 질문을 찾지 못했습니다.');
    return result;
  }

  var api = { parseXlsx: parseXlsx, readWorkbook: readWorkbook };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.parseSurveyXlsx = parseXlsx;
})(typeof window !== 'undefined' ? window : this);
