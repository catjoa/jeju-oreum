/* ============================================================
   제주 길잡이 · AI 연결 설정 견본 (config.example.js)
   → 이 파일을 복사해서 config.js 로 만든 뒤 쓰세요. config.js 는 .gitignore 로 올라가지 않아요.
   ------------------------------------------------------------
   mode
     'off'   : AI에 연결하지 않아요. (지금 상태) 규칙 추천만 보여 줘요.
     'proxy' : endpoint 로 요청을 보내 AI 추천을 받아요.

   ⚠️ 보안: 이 파일은 웹사이트와 함께 공개돼요.
      AI API 키(비밀 키)를 절대 여기에 적지 마세요.
      키는 endpoint 가 가리키는 "중계 서버"(예: Cloudflare Workers,
      Vercel 함수 등)에만 두고, 그 서버가 AI를 대신 호출해야 해요.
   ============================================================ */
window.JEJU_AI_CONFIG = {
  mode: 'off',                     // 'off' | 'proxy'
  endpoint: '',                    // 중계 서버 주소. 예: 'https://example.workers.dev/recommend'
  model: '',                       // 중계 서버에 알려 줄 모델 이름(서버가 무시해도 돼요). 비워 두면 서버 기본값
  timeoutMs: 15000,                // 이 시간 안에 답이 없으면 규칙 추천으로 돌아가요
  systemPromptPath: 'prompts/system-prompt.md', // 매번 똑같이 보낼 고정 지시 파일
  chatEndpoint: '',                // 오름 도우미(챗봇)를 연결할 중계 서버 주소. 비워 두면 '연결 안 함'
  chatTimeoutMs: 20000,            // 오름 도우미 AI가 이 시간(밀리초) 안에 답이 없으면 규칙 기반 대화로 바꿔요
  picks: 3                         // 추천 개수
};
