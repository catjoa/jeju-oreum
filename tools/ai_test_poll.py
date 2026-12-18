"""
하위 에이전트용 도우미 (테스트 서버와 짝)

  python tools/ai_test_poll.py wait [초]     새 요청이 올 때까지 기다렸다가 내용을 출력 (없으면 NONE)
  python tools/ai_test_poll.py answer <id>   표준입력의 JSON 답을 outbox 에 안전하게 쓰기
"""
import json, os, shutil, sys, time

BASE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ai_test')
INBOX, OUTBOX = os.path.join(BASE, 'inbox'), os.path.join(BASE, 'outbox')
PROC, DONE = os.path.join(BASE, 'processing'), os.path.join(BASE, 'done')
if 'chat' in sys.argv[2:]:      # 오름 도우미(챗봇) 큐를 쓰려면 마지막 인자로 chat
    INBOX, OUTBOX = os.path.join(BASE, 'chat_inbox'), os.path.join(BASE, 'chat_outbox')
    PROC, DONE = os.path.join(BASE, 'chat_processing'), os.path.join(BASE, 'chat_done')

for _s in (sys.stdin, sys.stdout):      # Windows 기본 인코딩에서 한글이 깨지지 않게
    try:
        _s.reconfigure(encoding='utf-8')
    except Exception:
        pass

cmd = sys.argv[1] if len(sys.argv) > 1 else ''
if cmd == 'wait':
    secs = int(sys.argv[2]) if len(sys.argv) > 2 and sys.argv[2].isdigit() else 100
    end = time.time() + secs
    while time.time() < end:
        files = sorted(f for f in os.listdir(INBOX) if f.endswith('.json'))
        if files:
            f = files[0]
            try:
                shutil.move(os.path.join(INBOX, f), os.path.join(PROC, f))
            except OSError:
                continue
            with open(os.path.join(PROC, f), encoding='utf-8') as fh:
                data = json.load(fh)
            req = data['request']
            print('REQUEST_ID=' + data['id'])
            if 'system' in req: print('SYSTEM_CHARS=%d' % len(req['system']))
            print(json.dumps(req['input'], ensure_ascii=False, indent=1))
            sys.exit(0)
        time.sleep(1)
    print('NONE')
elif cmd == 'answer':
    rid = sys.argv[2]
    raw = sys.stdin.read()
    ans = json.loads(raw)                      # JSON 이 아니면 여기서 오류
    tmp = os.path.join(OUTBOX, rid + '.tmp')
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(ans, f, ensure_ascii=False)
    os.replace(tmp, os.path.join(OUTBOX, rid + '.json'))
    try:
        shutil.move(os.path.join(PROC, rid + '.json'), os.path.join(DONE, rid + '.json'))
    except OSError:
        pass
    print('OK')
else:
    print(__doc__)
