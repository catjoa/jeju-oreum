// report.html 안의 데이터(문항 결과, 인사이트용 표, 대표 그룹, 페르소나 등)를 JSON 으로 꺼낸다.
// 사용법: node tools/dump_report_data.js report.html > data.json
// 화면 그리기 코드는 가짜 document 로 흘려보내고, 데이터 상수만 읽는다.
const fs = require('fs');
const vm = require('vm');

const html = fs.readFileSync(process.argv[2] || 'report.html', 'utf8');
const m = html.match(/<script>([\s\S]*)<\/script>/);
if (!m) { console.error('script 를 찾지 못했습니다'); process.exit(1); }

const dummy = () => new Proxy(function () {}, {
  get: (t, k) => (k === Symbol.toPrimitive ? () => '' : k === 'length' ? 0 : k === 'forEach' ? () => {} : dummy()),
  set: () => true,
  apply: () => dummy(),
});
const ctx = {
  document: dummy(), window: {}, console, Math, JSON, Number, String, Array, Object,
  innerWidth: 900, requestAnimationFrame: () => {}, setTimeout: () => {},
};
vm.createContext(ctx);
vm.runInContext(m[1], ctx);
const out = vm.runInContext(
  '({Q, COMMENT_GROUPS, WRITTEN, BYTYPE, BT_TEXT, BT_ORDER, BT_NAME, SEGMENTS, PERSONAS})', ctx);
process.stdout.write(JSON.stringify(out));
