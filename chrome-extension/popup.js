(function () {
  'use strict';

  var fileInput = document.getElementById('file');
  var fileLabel = document.getElementById('fileLabel');
  var summary = document.getElementById('summary');
  var goBtn = document.getElementById('go');
  var statusEl = document.getElementById('status');
  var headerChk = document.getElementById('header');
  var parsed = null;

  var TYPE_NAME = { radio: '객관식', checkbox: '체크박스', paragraph: '주관식' };

  document.getElementById('ver').textContent = 'v' + chrome.runtime.getManifest().version;

  function setStatus(text, cls) {
    statusEl.textContent = text || '';
    statusEl.className = cls || '';
  }

  function readAs(file, kind) {
    return new Promise(function (resolve, reject) {
      var reader = new FileReader();
      reader.onload = function () { resolve(reader.result); };
      reader.onerror = function () { reject(new Error('파일을 읽지 못했습니다.')); };
      if (kind === 'buffer') reader.readAsArrayBuffer(file);
      else reader.readAsText(file, 'UTF-8');
    });
  }

  fileInput.addEventListener('change', async function () {
    var f = fileInput.files[0];
    parsed = null;
    goBtn.disabled = true;
    summary.hidden = true;
    setStatus('');
    if (!f) return;
    fileLabel.textContent = f.name;

    try {
      var data;
      if (/\.xlsx$/i.test(f.name)) {
        data = await window.parseSurveyXlsx(await readAs(f, 'buffer'));
      } else if (/\.xls$/i.test(f.name)) {
        throw new Error('예전 형식(.xls)은 읽을 수 없습니다. 엑셀에서 "다른 이름으로 저장"으로 .xlsx 로 저장해 주세요.');
      } else {
        data = window.parseSurveyMd(String(await readAs(f, 'text')));
        if (!data.questions.length) throw new Error('문항을 찾지 못했습니다. "**Q1. 질문**" 형식인지 확인해 주세요.');
      }
      parsed = data;
      renderSummary(data);
      goBtn.disabled = false;
    } catch (e) {
      setStatus('오류: ' + (e && e.message ? e.message : e), 'err');
    }
  });

  function renderSummary(d) {
    summary.innerHTML = '';
    var head = document.createElement('div');
    head.textContent = (d.title || '(제목 없음)') + ' — ' + d.questions.length + '문항';
    head.style.fontWeight = '700';
    summary.appendChild(head);
    var ol = document.createElement('ol');
    d.questions.forEach(function (q) {
      var li = document.createElement('li');
      li.textContent = q.title.replace(/^Q\d+\.\s*/, '');
      var tag = document.createElement('span');
      tag.className = 'tag';
      tag.textContent = TYPE_NAME[q.type] + (q.type === 'paragraph' ? '' : ' ' + q.options.length + (q.other ? '+기타' : ''));
      li.appendChild(tag);
      ol.appendChild(li);
    });
    summary.appendChild(ol);
    summary.hidden = false;
  }

  chrome.runtime.onMessage.addListener(function (msg) {
    if (msg && msg.type === 'progress') setStatus('입력 중… ' + msg.text);
  });

  goBtn.addEventListener('click', async function () {
    if (!parsed) return;
    goBtn.disabled = true;
    setStatus('시작합니다…');
    try {
      var tabs = await chrome.tabs.query({ active: true, currentWindow: true });
      var tab = tabs[0];
      if (!tab || !/^https:\/\/docs\.google\.com\/forms\/d\/[^/]+\/edit/.test(tab.url || '')) {
        throw new Error('구글폼 "편집" 화면 탭에서 실행해 주세요. (주소가 docs.google.com/forms/d/…/edit 인 화면)');
      }
      await chrome.scripting.executeScript({ target: { tabId: tab.id }, files: ['content.js'] });
      var res = await chrome.tabs.sendMessage(tab.id, {
        type: 'fill-form',
        data: parsed,
        options: { header: headerChk.checked }
      });
      if (!res || !res.ok) throw new Error((res && res.error) || '알 수 없는 오류');
      setStatus('완료! ' + res.count + '문항을 입력했습니다. 폼 화면에서 내용을 확인해 주세요.' +
        (res.leftBlank ? ' (맨 위에 비어 있는 질문이 하나 남아 있으면 직접 지워 주세요.)' : ''), 'ok');
    } catch (e) {
      setStatus('오류: ' + (e && e.message ? e.message : e), 'err');
    } finally {
      goBtn.disabled = false;
    }
  });
})();
