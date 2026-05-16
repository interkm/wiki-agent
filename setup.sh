#!/bin/bash
# WSL2 Ubuntu 환경에서 실행하는 설치 및 실행 스크립트

set -e

echo "=== Hermes Wiki Bot Setup ==="

# Python 확인
if ! command -v python3 &>/dev/null; then
    echo "Python3 설치 중..."
    sudo apt-get update -qq && sudo apt-get install -y python3 python3-pip python3-venv
fi

# 가상환경 생성
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV_DIR="$SCRIPT_DIR/venv"

if [ ! -d "$VENV_DIR" ]; then
    echo "가상환경 생성: $VENV_DIR"
    python3 -m venv "$VENV_DIR"
fi

source "$VENV_DIR/bin/activate"

# 패키지 설치
echo "패키지 설치 중..."
pip install --quiet --upgrade pip
pip install --quiet -r "$SCRIPT_DIR/requirements.txt"

echo ""
echo "=== 설치 완료 ==="
echo "Vault 경로: /mnt/c/Users/interkm/에디슬라-위키/"
echo ""
echo "실행:"
echo "  source venv/bin/activate"
echo "  python wiki_extractor.py"
echo ""

# 바로 실행할지 묻기
read -rp "지금 바로 실행할까요? [y/N] " answer
if [[ "$answer" =~ ^[Yy]$ ]]; then
    python "$SCRIPT_DIR/wiki_extractor.py"
fi
