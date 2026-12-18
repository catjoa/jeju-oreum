# 제주 길잡이 (오름 메이트)

제주 오름 25곳을 취향과 계절에 맞게 추천하는 모바일 웹앱과, 그 기획·설문 자료를 담은 저장소입니다.

## 바로 보기

- [제주 길잡이 앱](https://catjoa.github.io/jeju-oreum/) (GitHub Pages에서는 "로그인 없이 쓰기"만 됩니다)
- [제주 여행자 설문](https://catjoa.github.io/jeju-oreum/survey.html)

## 구성

| 파일 | 설명 |
|---|---|
| [index.html](index.html) | 앱 본체: 규칙 추천, AI 추천 카드, 오름 도우미(챗봇), 가입·로그인, 내 추천 기록 |
| [oreums.json](oreums.json) | 오름 25곳 데이터 (확인이 필요한 값은 `needsCheck`로 표시) |
| [prompts/](prompts) | AI에게 주는 지시문 |
| [tools/ai_test_server.py](tools/ai_test_server.py) | 로컬 테스트 서버 (가입·로그인, 추천 기록, AI 테스트 연결) |
| [docs/](docs) | 기획서, 설문, 페르소나, 추천 규칙, AI 연결 구조 등 |
| [landing.html](landing.html), [survey.html](survey.html) | 소개 페이지, 설문 사이트 |

**개발 내용과 이어서 작업하는 방법은 [docs/개발기록.md](docs/개발기록.md)에 있습니다.**

## 로컬에서 실행

```
python tools/ai_test_server.py
```

http://127.0.0.1:8787/index.html 을 엽니다. 가입자와 기록은 `data/users.json`에 저장되고 GitHub에는 올라가지 않습니다.

## 참고

- 오름의 높이와 걷는 시간은 자료마다 조금씩 다를 수 있습니다. 확인이 필요한 값은 앱에서도 말하지 않습니다.
- 설문 응답 데이터는 AI가 만든 가짜 데이터입니다.
