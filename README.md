# JenyWikiBot — Telegram → Obsidian 자동 위키

Telegram 메시지를 받아 로컬 Ollama AI로 분석하고, Obsidian vault에 구조화된 마크다운 노트로 자동 저장하는 봇입니다.

## 기능

- `/wiki [내용]` — 텍스트를 AI로 분석해 카테고리 자동 분류 후 Obsidian 저장
- `/learn [주제]` — 주제에 대한 심층 학습 문서 자동 생성
- `/summary` — 오늘 대화 수동 요약 저장
- `/status` — vault 현황 및 파일 수 조회
- **자정 자동 요약** — 매일 00:00 일일 대화 자동 정리

## 기술스택

| 항목 | 내용 |
|-----|------|
| Python | 3.11+ |
| python-telegram-bot | >=21.0 |
| Ollama | 로컬 LLM (qwen3:14b) |
| schedule | 일일 자동 요약 |
| Obsidian | Markdown vault |
| systemd | 서비스 자동 재시작 (WSL) |

## 설치

### 의존성 자동 설치

스크립트 실행 시 누락된 패키지를 자동으로 설치합니다.

```bash
# 또는 수동 설치
pip install -r requirements.txt
```

### WSL 전용 venv 생성

```bash
python3 -m venv venv_linux
./venv_linux/bin/pip install -r requirements.txt
```

## 설정

`.env.example`을 복사해 `.env`로 만들고 값을 입력합니다:

```bash
cp .env.example .env
```

```env
TELEGRAM_TOKEN=your_bot_token_here       # @BotFather에서 발급
OLLAMA_URL=http://localhost:11434        # Ollama 서버 주소
OLLAMA_MODEL=qwen3:14b
WIKI_ROOT=/mnt/c/Users/yourname/obsidian-vault
```

## 실행

```bash
# 직접 실행
python wiki_extractor.py

# WSL 백그라운드 실행
nohup ./venv_linux/bin/python wiki_extractor.py >> wiki_extractor.log 2>&1 &
```

### systemd 서비스 등록 (권장)

```bash
# 서비스 파일 생성
mkdir -p ~/.config/systemd/user
cat > ~/.config/systemd/user/jeny-wiki-bot.service << 'EOF'
[Unit]
Description=JenyWikiBot - Telegram Obsidian Wiki Bot
After=network.target

[Service]
Type=simple
WorkingDirectory=/path/to/wiki-agent
ExecStart=/path/to/wiki-agent/venv_linux/bin/python /path/to/wiki-agent/wiki_extractor.py
Restart=on-failure
RestartSec=10
StandardOutput=append:/path/to/wiki-agent/wiki_extractor.log
StandardError=append:/path/to/wiki-agent/wiki_extractor.log

[Install]
WantedBy=default.target
EOF

systemctl --user daemon-reload
systemctl --user enable --now jeny-wiki-bot
```

## Vault 폴더 구조

```
obsidian-vault/
├── 프로젝트/        # 개발 프로젝트, 기획
├── 수익모델/        # 비즈니스, 수익화
├── 기술스택/        # 기술, 도구, API
├── 인사이트/        # 아이디어, 발견
├── 액션아이템/      # 할일, 실행 계획
└── 제니-대화록/     # 일일 대화 요약
```

## 저장되는 노트 형식

```markdown
---
date: YYYY-MM-DD
time: HH:MM
category: 기술스택
tags: ["태그1", "태그2"]
source: hermes-wiki
---

# 제목

## 요약
- 핵심 포인트

## 상세 내용
본문...

## 액션아이템
- [ ] 할일
```

## Ollama 요구사항

```bash
# Ollama 설치 후 모델 다운로드
ollama pull qwen3:14b
```
