"""
내 컴퓨터 전용 AI 추천 테스트 서버 (127.0.0.1 에서만 열림)

- 프로젝트 폴더의 파일(index.html 등)을 그대로 보여 준다.
- POST /recommend 요청을 받으면 tools/ai_test/inbox/<id>.json 에 저장하고,
  하위 에이전트가 tools/ai_test/outbox/<id>.json 에 답을 쓸 때까지 기다렸다가 돌려준다.
- AI 비밀 키는 쓰지 않는다. (답은 하위 에이전트가 직접 쓴다.)

실행:  python tools/ai_test_server.py
"""
import json, os, sys, time, uuid
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
BASE = os.path.join(ROOT, 'tools', 'ai_test')
INBOX, OUTBOX = os.path.join(BASE, 'inbox'), os.path.join(BASE, 'outbox')
PORT = 8787
WAIT_SECONDS = 110          # 하위 에이전트 답을 기다리는 최대 시간
DENY = ('/.git', '/.claude', '/tools/ai_test', '/docs/폼생성', '/docs/테스트응답')

CINBOX, COUTBOX = os.path.join(BASE, 'chat_inbox'), os.path.join(BASE, 'chat_outbox')   # 오름 도우미(챗봇) 전용 큐
for d in (INBOX, OUTBOX, CINBOX, COUTBOX, os.path.join(BASE, 'processing'), os.path.join(BASE, 'done'),
          os.path.join(BASE, 'chat_processing'), os.path.join(BASE, 'chat_done')):
    os.makedirs(d, exist_ok=True)
for d in (INBOX, OUTBOX, CINBOX, COUTBOX):          # 지난 시험의 찌꺼기 지우기
    for f in os.listdir(d):
        os.remove(os.path.join(d, f))


class H(SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        super().__init__(*a, directory=ROOT, **k)

    def end_headers(self):             # 시험 중에는 늘 새 파일을 받도록 (옛 화면이 남지 않게)
        self.send_header('Cache-Control', 'no-store')
        super().end_headers()

    def log_message(self, fmt, *args):
        sys.stdout.write('[%s] %s\n' % (time.strftime('%H:%M:%S'), fmt % args)); sys.stdout.flush()

    def send_json(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False).encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers(); self.wfile.write(body)

    def do_GET(self):
        p = self.path.split('?')[0]
        if any(p.startswith(x) for x in DENY):
            return self.send_json(404, {'error': 'not found'})
        if p == '/ai-test-status':
            return self.send_json(200, {'inbox': len(os.listdir(INBOX)), 'outbox': len(os.listdir(OUTBOX))})
        return super().do_GET()

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.send_header('Access-Control-Allow-Methods', 'POST, OPTIONS')
        self.end_headers()

    def do_POST(self):
        path = self.path.split('?')[0]
        if path == '/chat':
            return self.handle_chat()
        if path != '/recommend':
            return self.send_json(404, {'error': 'not found'})
        try:
            n = int(self.headers.get('Content-Length', '0'))
            req = json.loads(self.rfile.read(n).decode('utf-8'))
            assert isinstance(req, dict) and 'system' in req and 'input' in req
        except Exception:
            return self.send_json(400, {'error': 'bad request'})
        rid = uuid.uuid4().hex[:10]
        tmp = os.path.join(INBOX, rid + '.tmp')
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump({'id': rid, 'request': req}, f, ensure_ascii=False)
        os.replace(tmp, os.path.join(INBOX, rid + '.json'))
        self.log_message('요청 %s 받음 (하위 에이전트 답을 기다리는 중)', rid)
        out = os.path.join(OUTBOX, rid + '.json')
        end = time.time() + WAIT_SECONDS
        while time.time() < end:
            if os.path.exists(out):
                try:
                    with open(out, encoding='utf-8') as f:
                        ans = json.load(f)
                except Exception:
                    time.sleep(0.2); continue
                os.remove(out)
                self.log_message('요청 %s 답 전달', rid)
                return self.send_json(200, ans)
            time.sleep(0.4)
        self.log_message('요청 %s 시간 초과', rid)
        for d in (INBOX,):
            p = os.path.join(d, rid + '.json')
            if os.path.exists(p): os.remove(p)
        return self.send_json(504, {'error': 'timeout'})



def _chat(self):
    try:
        n = int(self.headers.get('Content-Length', '0'))
        req = json.loads(self.rfile.read(n).decode('utf-8'))
        q = str(req.get('question', '')).strip()[:500]
        assert q
    except Exception:
        return self.send_json(400, {'error': 'bad request'})
    hist = [dict(role=str(h.get('role', ''))[:10], text=str(h.get('text', ''))[:600]) for h in (req.get('history') or [])[-6:] if isinstance(h, dict)]
    kn = req.get('known') if isinstance(req.get('known'), dict) else {}
    known = {'transport': (str(kn.get('transport'))[:20] if kn.get('transport') else None),
             'availableMinutes': (int(kn['availableMinutes']) if isinstance(kn.get('availableMinutes'), (int, float)) else None),
             'companion': (str(kn.get('companion'))[:10] if kn.get('companion') else None)}
    rid = uuid.uuid4().hex[:10]
    payload = {'id': rid, 'request': {'system_file': 'prompts/chat-system-prompt.md', 'course_rules_file': 'prompts/system-prompt.md', 'data_file': 'oreums.json',
               'input': {'mode': 'chat', 'language': 'en' if req.get('language') == 'en' else 'ko', 'question': q, 'history': hist, 'known': known}}}
    tmp = os.path.join(CINBOX, rid + '.tmp')
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(payload, f, ensure_ascii=False)
    os.replace(tmp, os.path.join(CINBOX, rid + '.json'))
    self.log_message('도우미 질문 %s 받음: %s', rid, q[:40])
    out = os.path.join(COUTBOX, rid + '.json')
    end = time.time() + WAIT_SECONDS
    while time.time() < end:
        if os.path.exists(out):
            try:
                with open(out, encoding='utf-8') as f:
                    ans = json.load(f)
            except Exception:
                time.sleep(0.2); continue
            os.remove(out)
            outp = {'answer': str(ans.get('answer', '')).strip()}
            if ans.get('type') in ('ask', 'plan', 'none'):       # 코스 답은 카드용 항목도 그대로 전달
                outp['type'] = ans['type']
                for k in ('conditions', 'plan', 'alternatives'):
                    if k in ans: outp[k] = ans[k]
            return self.send_json(200, outp)
        time.sleep(0.4)
    p = os.path.join(CINBOX, rid + '.json')
    if os.path.exists(p): os.remove(p)
    return self.send_json(504, {'error': 'timeout'})

H.handle_chat = _chat


if __name__ == '__main__':
    srv = ThreadingHTTPServer(('127.0.0.1', PORT), H)
    print('테스트 서버: http://127.0.0.1:%d/index.html  (Ctrl+C 로 끄기)' % PORT); sys.stdout.flush()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
