"""
내 컴퓨터 전용 AI 추천 테스트 서버 (127.0.0.1 에서만 열림)

- 프로젝트 폴더의 파일(index.html 등)을 그대로 보여 준다.
- POST /recommend 요청을 받으면 tools/ai_test/inbox/<id>.json 에 저장하고,
  하위 에이전트가 tools/ai_test/outbox/<id>.json 에 답을 쓸 때까지 기다렸다가 돌려준다.
- AI 비밀 키는 쓰지 않는다. (답은 하위 에이전트가 직접 쓴다.)

실행:  python tools/ai_test_server.py
"""
import hashlib, hmac, json, os, re, secrets, sys, threading, time, uuid
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
BASE = os.path.join(ROOT, 'tools', 'ai_test')
INBOX, OUTBOX = os.path.join(BASE, 'inbox'), os.path.join(BASE, 'outbox')
PORT = 8787
WAIT_SECONDS = 110          # 하위 에이전트 답을 기다리는 최대 시간
DENY = ('/.git', '/.claude', '/tools/ai_test', '/data', '/docs/폼생성', '/docs/테스트응답')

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
        if p == '/auth/me':
            return self.auth_get()
        if p == '/auth/logs' or p.startswith('/auth/logs/'):
            return self.logs_get(p)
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
        if path.startswith('/auth/'):
            return self.auth_post(path)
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


# ===================== 가입·로그인 (내 컴퓨터 테스트용) =====================
# - 가입자 정보와 기록은 data/users.json 한 파일에만 저장한다. (data/ 는 .gitignore 에 들어 있어 GitHub에 올라가지 않는다)
# - 비밀번호는 그대로 저장하지 않는다. 사용자마다 다른 소금(salt)을 섞어 PBKDF2-SHA256 으로 해시한 값만 저장한다. (되돌릴 수 없음)
# - 받는 정보는 아이디와 비밀번호뿐이다. 이름, 전화번호, 이메일은 받지 않는다.
# - 로그인하면 서버가 무작위 로그인표(세션)를 만들어 HttpOnly 쿠키로 준다. 로그인표는 서버 메모리에만 있어서, 서버를 껐다 켜면 로그아웃된다.
DATA_DIR = os.path.join(ROOT, 'data')
USERS_FILE = os.path.join(DATA_DIR, 'users.json')
PBKDF2_ITER = 600_000
SESSION_TTL = 8 * 3600
MAX_USERS = 200
ID_RE = re.compile(r'^[a-z0-9_]{4,20}$')
_lock = threading.Lock()
_sessions = {}                 # 로그인표 -> (아이디, 만료 시각)
_fails = {}                    # (아이디) -> [실패 시각, ...]
os.makedirs(DATA_DIR, exist_ok=True)


def _load_users():
    try:
        with open(USERS_FILE, encoding='utf-8') as f:
            d = json.load(f)
        return d if isinstance(d, dict) and isinstance(d.get('users'), dict) else {'users': {}}
    except FileNotFoundError:
        return {'users': {}}


def _save_users(d):
    tmp = USERS_FILE + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(tmp, USERS_FILE)


def _hash_pw(password, salt_hex, iterations=PBKDF2_ITER):
    return hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), bytes.fromhex(salt_hex), iterations).hex()


_DUMMY_SALT = secrets.token_hex(16)    # 없는 아이디로 시도해도 같은 시간이 걸리게 하려고 쓰는 가짜 소금


def _clean_records(rec):
    """브라우저가 보낸 기록을 검사해서 정해진 모양만 남긴다."""
    out = {'lang': None, 'plan': []}
    if not isinstance(rec, dict):
        return out
    if rec.get('lang') in ('ko', 'en'):
        out['lang'] = rec['lang']
    for p in (rec.get('plan') or [])[:30]:
        if isinstance(p, dict) and isinstance(p.get('id'), int) and re.fullmatch(r'\d{2}:\d{2}', str(p.get('time', ''))):
            out['plan'].append({'id': p['id'], 'time': p['time']})
    return out


def _session_user(handler):
    ck = handler.headers.get('Cookie', '')
    m = re.search(r'(?:^|;\s*)sid=([0-9a-f]{64})', ck)
    if not m:
        return None
    ent = _sessions.get(m.group(1))
    if not ent or ent[1] < time.time():
        _sessions.pop(m.group(1), None)
        return None
    return ent[0]


def _same_origin(handler):
    """다른 사이트가 몰래 보낸 요청은 막는다: 표준 머리말과 출처를 함께 본다."""
    if handler.headers.get('X-Requested-With') != 'jeju':
        return False
    org = handler.headers.get('Origin')
    return (not org) or org.split('://', 1)[-1] == handler.headers.get('Host')


def _auth_get(self):
    user = _session_user(self)
    if not user:
        return self.send_json(200, {'user': None})
    with _lock:
        rec = _load_users()['users'].get(user, {}).get('records')
    return self.send_json(200, {'user': user, 'records': rec or _clean_records({})})


def _auth_post(self, path):
    if not _same_origin(self):
        return self.send_json(403, {'error': 'forbidden'})
    try:
        n = int(self.headers.get('Content-Length', '0'))
        if n > 20000:
            return self.send_json(413, {'error': 'too_big'})
        req = json.loads(self.rfile.read(n).decode('utf-8'))
        assert isinstance(req, dict)
    except Exception:
        return self.send_json(400, {'error': 'bad_request'})

    if path == '/auth/logout':
        m = re.search(r'(?:^|;\s*)sid=([0-9a-f]{64})', self.headers.get('Cookie', ''))
        if m:
            _sessions.pop(m.group(1), None)
        self.send_response(200)
        self.send_header('Set-Cookie', 'sid=; Max-Age=0; Path=/; HttpOnly; SameSite=Strict')
        body = b'{"ok": true}'
        self.send_header('Content-Type', 'application/json; charset=utf-8'); self.send_header('Content-Length', str(len(body)))
        self.end_headers(); self.wfile.write(body); return

    if path == '/auth/logs':
        return self.logs_post(req)

    if path == '/auth/records':
        user = _session_user(self)
        if not user:
            return self.send_json(401, {'error': 'login_required'})
        with _lock:
            d = _load_users()
            if user not in d['users']:
                return self.send_json(401, {'error': 'login_required'})
            d['users'][user]['records'] = _clean_records(req)
            _save_users(d)
        return self.send_json(200, {'ok': True})

    uid = str(req.get('id', '')).strip().lower()
    pw = req.get('password')
    if not ID_RE.match(uid):
        return self.send_json(400, {'error': 'bad_id'})
    if not isinstance(pw, str) or not (8 <= len(pw) <= 64):
        return self.send_json(400, {'error': 'bad_pw'})

    if path == '/auth/signup':
        with _lock:
            d = _load_users()
            if uid in d['users']:
                return self.send_json(409, {'error': 'exists'})
            if len(d['users']) >= MAX_USERS:
                return self.send_json(429, {'error': 'too_many_users'})
            salt = secrets.token_hex(16)
            d['users'][uid] = {'algo': 'pbkdf2_sha256', 'iter': PBKDF2_ITER, 'salt': salt, 'hash': _hash_pw(pw, salt),
                               'created': time.strftime('%Y-%m-%d %H:%M'), 'records': _clean_records({})}
            _save_users(d)
        self.log_message('가입: %s', uid)
        return self._start_session(uid)

    if path == '/auth/login':
        now = time.time()
        fl = [t for t in _fails.get(uid, []) if now - t < 300]
        if len(fl) >= 5:                                   # 5분 안에 5번 틀리면 잠깐 막는다
            _fails[uid] = fl
            return self.send_json(429, {'error': 'locked'})
        with _lock:
            u = _load_users()['users'].get(uid)
        salt = u['salt'] if u else _DUMMY_SALT
        got = _hash_pw(pw, salt, u['iter'] if u else PBKDF2_ITER)
        if u and hmac.compare_digest(got, u['hash']):
            _fails.pop(uid, None)
            self.log_message('로그인: %s', uid)
            return self._start_session(uid)
        fl.append(now); _fails[uid] = fl
        return self.send_json(401, {'error': 'bad_login'})
    return self.send_json(404, {'error': 'not found'})


def _start_session(self, uid):
    tok = secrets.token_hex(32)
    _sessions[tok] = (uid, time.time() + SESSION_TTL)
    with _lock:
        rec = _load_users()['users'][uid].get('records') or _clean_records({})
    body = json.dumps({'user': uid, 'records': rec}, ensure_ascii=False).encode('utf-8')
    self.send_response(200)
    self.send_header('Set-Cookie', 'sid=%s; Max-Age=%d; Path=/; HttpOnly; SameSite=Strict' % (tok, SESSION_TTL))
    self.send_header('Content-Type', 'application/json; charset=utf-8'); self.send_header('Content-Length', str(len(body)))
    self.send_header('Cache-Control', 'no-store')
    self.end_headers(); self.wfile.write(body)


H.auth_get, H.auth_post, H._start_session = _auth_get, _auth_post, _start_session


# ---------- 추천 기록 (사람마다 자기 칸 users[아이디]['logs'] 에만 저장하고 읽는다) ----------
MAX_LOGS = 100
COMPANIONS = ('혼자', '커플', '가족', '친구')


def _oreum_names():
    try:
        with open(os.path.join(ROOT, 'oreums.json'), encoding='utf-8') as f:
            return {o['id']: o['name'] for o in json.load(f)['oreums']}
    except Exception:
        return {}


def _short(x, n):
    return str(x).strip()[:n]


def _clean_log(req):
    """브라우저가 보낸 기록을 검사해서 정해진 모양만 남긴다. 번호와 시각은 서버가 붙이고, 오름 이름은 oreums.json 에서 가져온다."""
    if req.get('source') not in ('quiz', 'ai', 'helper') or req.get('by') not in ('rule', 'ai'):
        return None
    c = req.get('conditions') if isinstance(req.get('conditions'), dict) else {}
    mins = c.get('availableMinutes')
    cond = {'transport': _short(c['transport'], 20) if isinstance(c.get('transport'), str) and c['transport'].strip() else None,
            'availableMinutes': mins if isinstance(mins, int) and not isinstance(mins, bool) and 0 < mins <= 1440 else None,
            'companion': c['companion'] if c.get('companion') in COMPANIONS else None, 'quiz': None}
    q = c.get('quiz')
    if isinstance(q, dict):
        cond['quiz'] = {k: _short(q.get(k, 'any'), 10) for k in ('season', 'who', 'time', 'total', 'scene')}
        cond['quiz']['rainOnly'] = bool(q.get('rainOnly'))
    names = _oreum_names()
    picks = []
    for i, p in enumerate((req.get('picks') or [])[:5]):
        if isinstance(p, dict) and isinstance(p.get('id'), int) and p['id'] in names:
            picks.append({'order': i + 1, 'id': p['id'], 'name': names[p['id']], 'reason': _short(p.get('reason', ''), 200)})
    if not picks:
        return None
    return {'id': secrets.token_hex(4), 'at': time.strftime('%Y-%m-%d %H:%M:%S'), 'source': req['source'], 'by': req['by'],
            'conditions': cond, 'summary': _short(req.get('summary', ''), 140), 'picks': picks}


def _logs_get(self, path):
    user = _session_user(self)
    if not user or not _same_origin(self):
        return self.send_json(401, {'error': 'login_required'})
    with _lock:
        logs = _load_users()['users'].get(user, {}).get('logs') or []
    if path == '/auth/logs':
        return self.send_json(200, {'logs': [{'id': l['id'], 'at': l['at'], 'source': l['source'], 'by': l['by'], 'conditions': l['conditions'],
                                              'summary': l['summary'], 'picks': [p['name'] for p in l['picks']]} for l in logs]})
    lid = path[len('/auth/logs/'):]
    for l in logs:
        if l['id'] == lid:
            return self.send_json(200, {'log': l})
    return self.send_json(404, {'error': 'not_found'})        # 남의 번호를 넣어도 내 칸에는 없으니 똑같이 '없음'


def _logs_delete(self):
    path = self.path.split('?')[0]
    user = _session_user(self)
    if not user or not _same_origin(self):
        return self.send_json(401, {'error': 'login_required'})
    if not path.startswith('/auth/logs/'):
        return self.send_json(404, {'error': 'not found'})
    lid = path[len('/auth/logs/'):]
    with _lock:
        d = _load_users()
        logs = d['users'].get(user, {}).get('logs') or []
        keep = [l for l in logs if l['id'] != lid]
        if len(keep) == len(logs):
            return self.send_json(404, {'error': 'not_found'})
        d['users'][user]['logs'] = keep
        _save_users(d)
    return self.send_json(200, {'ok': True})


def _logs_post(self, req):
    user = _session_user(self)
    if not user:
        return self.send_json(401, {'error': 'login_required'})
    log = _clean_log(req)
    if not log:
        return self.send_json(400, {'error': 'bad_log'})
    with _lock:
        d = _load_users()
        if user not in d['users']:
            return self.send_json(401, {'error': 'login_required'})
        logs = d['users'][user].get('logs') or []
        d['users'][user]['logs'] = ([log] + logs)[:MAX_LOGS]      # 최신이 앞, 100건이 넘으면 오래된 것부터 지움
        _save_users(d)
    return self.send_json(200, {'id': log['id']})


H.logs_get, H.do_DELETE, H.logs_post = _logs_get, _logs_delete, _logs_post


if __name__ == '__main__':
    srv = ThreadingHTTPServer(('127.0.0.1', PORT), H)
    print('테스트 서버: http://127.0.0.1:%d/index.html  (Ctrl+C 로 끄기)' % PORT); sys.stdout.flush()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
