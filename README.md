# accessibility

대화 답변을 **눈에 편한 방식으로 꺼내 보기** 위한 출력 도구 모음. 세 가지 출력 방향을 둔다 —
종이 / 전자종이 / 소리. 모두 "한 번 보고 버리는" 일회용이라 파일을 쌓지 않고 **단일 파일을 덮어쓴다**.

각 출력은 사용자 레벨 스킬(`~/.claude/skills/print-*`)이 호출한다.

## 구조

```
accessibility/
├─ textbox/    종이      ─ /print-paper  → current.txt → Canon 프린터 (print.ps1)
├─ soundbox/   소리      ─ /print-sound  → current.txt → edge-tts 음성 (player.py)
│                                          한·영·중·일 자동 감지, 문장 단위 반복/다음
├─ screenbox/  전자종이  ─ /print-epaper → current.html → 허브 /screen 로 e-ink 기기에 표시
└─ hub/        웹 허브   ─ Flask 서버 (start.ps1 → server.py)
                          /screen  전자종이 문서 보기
                          /listen  소리 리모컨 (폰/기기 버튼 → PC 스피커 재생)
```

## 원칙

- **단일 파일 덮어쓰기**: 각 박스의 `current.*` 하나만 쓴다. 아카이브 누적 없음.
- **문서 첫 줄/제목은 프로젝트 이름**: 어느 프로젝트에서 나온 출력인지 알 수 있게.
- **소리는 항상 PC 스피커**에서 난다. 웹 리모컨은 조작만 보낸다 (기기 스피커·JS 한계 회피).
- **엔진 교체 용이**: TTS 음성은 `soundbox/player.py` 상단 `VOICES` 에 모음.
  향후 고음질 Typecast API 엔진을 옵션으로 추가 예정.

## 의존성

- Python: `edge-tts`, `pygame`, `flask`
- 종이 출력: Windows `Out-Printer` (프린터 `Canon G1010 series`)
