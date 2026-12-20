# claudebar

Claude Code 사용량을 Windows 시스템 트레이에 표시하는 앱. Python 3.10 + pystray + Pillow + httpx.
참고 원본: steipete/CodexBar (macOS, Swift) — 로컬 클론 `Desktop\MVP\CodexBar`.

## 실행

- 트레이: `.venv\Scripts\pythonw.exe -m claudebar` / CLI 스냅샷: `.venv\Scripts\python -m claudebar --once`
- 자동 시작: `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`의 `claudebar` 값으로 등록됨 (venv pythonw 절대경로. venv를 옮기면 이 값도 갱신 필요)
- 게이트: ruff + mypy strict (pyproject 설정). pystray는 py.typed 없음 → mypy override 적용됨.
  실행: `.venv\Scripts\ruff check .` / `.venv\Scripts\mypy .` (테스트 스위트 없음)

## 함정 (이 프로젝트에서 검증된 사실)

- `/api/oauth/usage` 응답의 `limits[]`가 **완전한 소스**다 — flat 필드(`five_hour` 등)에 없는
  모델 스코프 주간 윈도우까지 포함. `is_active`는 필터가 아니라 상태 플래그 — false여도 실사용 데이터.
  파싱은 limits 우선, flat 폴백 (usage_api.py).
- **토큰 리프레시 직접 구현 금지.** Claude CLI가 refresh token을 회전시키므로 우리가 리프레시하면
  CLI 쪽 인증이 깨질 수 있다. 만료 시 파일 재읽기 + "run claude" 안내만 (CodexBar도 동일 정책).
- pystray `_win32.py`는 `Shell_NotifyIcon`의 BOOL 반환값을 **검사하지 않는다** — 트레이 등록 실패가
  로그 없이 삼켜진다. "로그 깨끗함 = 등록 성공"이 아니다.
- 새 트레이 아이콘은 Windows 11에서 기본적으로 `^` 오버플로에 들어간다. 가시 영역 승격은
  `HKCU\Control Panel\NotifyIconSettings\<id>\IsPromoted=1` (DWORD). 이 항목의 ExecutablePath는
  venv wrapper가 아니라 **base 인터프리터의 pythonw.exe**로 잡힌다.
- PowerShell로 화면 캡처 시 `SetProcessDPIAware()` 선행 필수 — 안 하면 논리 좌표(스케일링)로 어긋난 영역이 찍힌다.
- 에러 메시지에 토큰을 절대 포함하지 않는다. credentials 파싱 에러는 경로·구조 정보만.
