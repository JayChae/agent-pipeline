#!/bin/bash
# ──────────────────────────────────────────────────────────────
# 백엔드 서버를 한 번에 실행하는 스크립트
#
# 사용법: 터미널에서
#   cd /Users/ivar/vws/agent-system/backend
#   ./run.sh
# 이렇게 두 줄이면 끝! (서버를 끄려면 Ctrl + C)
# ──────────────────────────────────────────────────────────────

set -e  # 중간에 오류가 나면 멈춤 (잘못된 상태로 계속 진행하지 않게)

# 1) 이 스크립트가 있는 폴더(backend)로 이동
#    → 어디서 실행하든 항상 backend 폴더 기준으로 동작합니다.
cd "$(dirname "$0")"

# 2) 가상환경(.venv)이 없으면 만들고 패키지를 설치 (맨 처음 한 번만 실행됨)
if [ ! -d .venv ]; then
  echo "📦 가상환경이 없어요. 처음이니 만들고 패키지를 설치할게요..."
  python3 -m venv .venv
  ./.venv/bin/pip install -e ".[dev]"
fi

# 3) .env 파일이 없으면 예시 파일을 복사 (그 뒤 API 키는 직접 채워야 함)
if [ ! -f .env ]; then
  echo "⚙️  .env 파일이 없어 예시(.env.example)를 복사했어요. 안의 API 키를 채워주세요."
  cp .env.example .env
fi

# 4) 가상환경 켜기 (이 줄 덕분에 source 명령을 직접 안 쳐도 됩니다)
source .venv/bin/activate

# 5) 서버 실행 — 코드를 고치면 자동으로 다시 시작됩니다(--reload)
echo "🚀 서버를 시작합니다 → http://localhost:8000/docs  (끄려면 Ctrl + C)"
uvicorn app.main:app --reload
