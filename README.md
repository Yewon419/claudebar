# claudebar

Claude Code 사용량을 Windows 시스템 트레이에 실시간으로 표시하는 앱.

macOS용 [CodexBar](https://github.com/steipete/CodexBar)에서 아이디어를 얻어 Windows용으로 만들었다.

## 기능

- 세션(5시간)·주간 사용량 윈도우를 트레이 아이콘과 메뉴로 표시
- Claude CLI의 로컬 인증 파일을 읽어 동작. 토큰 리프레시는 CLI에 위임하므로 CLI 인증을 깨뜨리지 않는다
- Windows 로그인 시 자동 시작 (HKCU Run 등록)

## 기술 스택

- Python 3.10+ / pystray / Pillow / httpx
- 품질 게이트: ruff + mypy strict

## 실행

```powershell
# 트레이 앱
.venv\Scripts\pythonw.exe -m claudebar

# CLI 스냅샷 (1회 출력)
.venv\Scripts\python -m claudebar --once
```

## 주의

- 에러 메시지·로그에 토큰을 포함하지 않는다. credentials 파싱 에러는 경로·구조 정보만 남긴다.
