/**
 * 구글폼 편집 화면에서 문항을 자동으로 입력하는 스크립트.
 * 팝업(popup.js)이 chrome.scripting 으로 이 파일을 넣고, 파싱된 설문 데이터를 메시지로 보냅니다.
 */
(function () {
  'use strict';
  if (window.__mdFormFillerLoaded) return;
  window.__mdFormFillerLoaded = true;

  var sleep = function (ms) { return new Promise(function (r) { setTimeout(r, ms); }); };

  function visible(el) { return el && el.offsetParent !== null; }

  // 구글 메뉴는 click 만으로는 반응하지 않는 경우가 있어 마우스 이벤트를 순서대로 보냅니다.
  function mouseClick(el) {
    ['mousedown', 'mouseup', 'click'].forEach(function (type) {
      el.dispatchEvent(new MouseEvent(type, { bubbles: true, cancelable: true, view: window }));
    });
  }

  function titleBoxes() {
    return Array.prototype.slice.call(document.querySelectorAll('[contenteditable=true]')).filter(visible);
  }

  function squash(s) { return String(s).replace(/\s+/g, ''); }

  // 빈 질문 칸에 보이는 안내 문구("제목 없는 질문")인지 확인
  function isBlankTitle(el) {
    var t = el.textContent.trim();
    return t === '' || t === '제목 없는 질문' || t === '질문';
  }

  // 사람이 누르는 것처럼 클릭 → 포커스 → 입력하고, 실제로 들어갔는지 확인해서 안 들어갔으면 다시 시도합니다.
  async function setEditable(el, text) {
    for (var attempt = 0; attempt < 4; attempt++) {
      mouseClick(el);
      el.focus();
      await sleep(200);
      if (!isBlankTitle(el)) document.execCommand('selectAll', false, null);   // 이 입력칸 안의 내용만 선택됨
      document.execCommand('insertText', false, text);
      await sleep(300);
      if (squash(el.textContent) === squash(text)) return;
    }
    throw new Error('입력하지 못했습니다: ' + text.slice(0, 20));
  }

  // 열려 있는 유형 메뉴를 닫습니다.
  async function closeMenus() {
    var open = Array.prototype.slice.call(document.querySelectorAll('[role=option]')).some(visible);
    if (!open) return;
    ['keydown', 'keyup'].forEach(function (type) {
      document.dispatchEvent(new KeyboardEvent(type, { key: 'Escape', code: 'Escape', keyCode: 27, which: 27, bubbles: true }));
    });
    await sleep(300);
  }

  function cardOf(el) {
    var node = el;
    for (var i = 0; i < 14 && node; i++) {
      if (node.querySelector && node.querySelector('[role=checkbox][aria-label="필수"]')) return node;
      node = node.parentElement;
    }
    return null;
  }

  async function addQuestion() {
    var buttons = Array.prototype.slice.call(document.querySelectorAll('[aria-label="질문 추가"]'));
    if (!buttons.length) throw new Error('"질문 추가" 버튼을 찾지 못했습니다. 구글폼 편집 화면인지 확인해 주세요.');
    buttons[buttons.length - 1].click();
    await sleep(900);
  }

  async function setType(card, label) {
    var box = card.querySelector('[role=listbox][aria-label="질문 유형"]');
    if (!box) throw new Error('질문 유형 선택 칸을 찾지 못했습니다.');
    mouseClick(box);
    await sleep(450);
    var option = Array.prototype.slice.call(document.querySelectorAll('[role=option]')).filter(function (o) {
      return visible(o) && o.textContent.trim() === label;
    })[0];
    if (!option) throw new Error('"' + label + '" 유형을 찾지 못했습니다.');
    mouseClick(option);
    await sleep(700);
    await closeMenus();
  }

  async function pasteOptions(card, options) {
    var inputs = Array.prototype.slice.call(card.querySelectorAll('input[aria-label="옵션 값"]')).filter(visible);
    var target = inputs[inputs.length - 1];
    if (!target) throw new Error('선택지 입력칸을 찾지 못했습니다.');
    target.focus();
    target.select();
    var dt = new DataTransfer();
    dt.setData('text/plain', options.join('\n'));   // 여러 줄을 붙여 넣으면 구글폼이 선택지로 나눠 줍니다.
    target.dispatchEvent(new ClipboardEvent('paste', { clipboardData: dt, bubbles: true, cancelable: true }));
    await sleep(600);
  }

  async function addOther(card) {
    var btn = Array.prototype.slice.call(card.querySelectorAll('[role=button], button')).filter(function (b) {
      return visible(b) && /기타/.test((b.getAttribute('aria-label') || '') + b.textContent);
    })[0];
    if (btn) { btn.click(); await sleep(400); }
  }

  function setRequired(card, wanted) {
    var cb = card.querySelector('[role=checkbox][aria-label="필수"]');
    if (!cb) return;
    var now = cb.getAttribute('aria-checked') === 'true';
    if (now !== wanted) cb.click();
  }

  // 새 빈 폼에는 비어 있는 첫 질문이 있습니다. 이 칸은 확장 프로그램이 직접 입력해도 구글폼이 저장하지 않아서
  // (사람이 클릭할 때만 활성화됨) 삭제하고, 새로 추가한 질문 칸에 입력합니다.
  async function removeBlankFirstQuestion() {
    var existing = titleBoxes().slice(2);
    if (existing.length !== 1 || !isBlankTitle(existing[0])) return false;
    var card = cardOf(existing[0]);
    var del = card && card.querySelector('[aria-label="질문 삭제"]');
    if (!del) return false;
    del.click();
    await sleep(800);
    return true;
  }

  async function fillQuestion(q) {
    await addQuestion();
    var boxes = titleBoxes();
    var titleBox = boxes[boxes.length - 1];
    await setEditable(titleBox, q.fullTitle);

    var card = cardOf(titleBox);
    if (!card) throw new Error('문항 카드를 찾지 못했습니다: ' + q.fullTitle);

    if (q.type === 'checkbox') await setType(card, '체크박스');
    else if (q.type === 'paragraph') await setType(card, '장문형');

    card = cardOf(titleBoxes().slice(-1)[0]) || card;

    if (q.type !== 'paragraph') {
      await pasteOptions(card, q.options);
      if (q.other) await addOther(card);
    }
    setRequired(card, q.required);
    await sleep(250);
  }

  async function run(data, opts, report) {
    if (!/\/forms\/d\/.+\/edit/.test(location.pathname)) {
      throw new Error('구글폼 "편집" 화면에서 실행해 주세요.');
    }

    if (opts.header) {
      var heads = titleBoxes();
      if (data.title && heads[0]) await setEditable(heads[0], data.title);
      if (data.description && heads[1]) await setEditable(heads[1], data.description);
      await sleep(300);
    }

    var removedBlank = await removeBlankFirstQuestion();

    for (var i = 0; i < data.questions.length; i++) {
      var q = data.questions[i];
      report('(' + (i + 1) + '/' + data.questions.length + ') ' + q.title);
      await fillQuestion(q);
    }
    // 마무리 점검: 입력 직후에는 들어간 것처럼 보여도 구글폼이 화면을 다시 그리면서
    // 제목이 비는 경우가 있어서, 모든 질문 제목을 확인하고 비어 있으면 다시 입력합니다.
    report('제목을 점검하는 중…');
    await sleep(500);
    var offset = removedBlank ? 2 : 3;   // 폼 제목·설명 다음부터가 질문 제목 (남은 빈 질문이 있으면 그 다음)
    for (var j = 0; j < data.questions.length; j++) {
      var boxesNow = titleBoxes();
      var el = boxesNow[offset + j];
      if (el && squash(el.textContent) !== squash(data.questions[j].fullTitle)) {
        await setEditable(el, data.questions[j].fullTitle);
      }
    }

    var leftBlank = !removedBlank && titleBoxes().slice(2).some(isBlankTitle);
    return { count: data.questions.length, leftBlank: leftBlank };
  }

  chrome.runtime.onMessage.addListener(function (msg, sender, sendResponse) {
    if (!msg || msg.type !== 'fill-form') return;
    var report = function (text) { try { chrome.runtime.sendMessage({ type: 'progress', text: text }); } catch (e) {} };
    run(msg.data, msg.options || {}, report)
      .then(function (r) { sendResponse({ ok: true, count: r.count, leftBlank: r.leftBlank }); })
      .catch(function (e) { sendResponse({ ok: false, error: String(e && e.message || e) }); });
    return true;   // 비동기 응답
  });
})();
