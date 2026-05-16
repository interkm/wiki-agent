#!/usr/bin/env python3
"""
wiki_extractor.py
Telegram Hermes → Obsidian Wiki Auto-Generator (Karpathy Style)
"""

# ── Auto-install ───────────────────────────────────────────────────────────────
import sys, subprocess, importlib.util, os

_DEPS = {
    "requests":  "requests",
    "schedule":  "schedule",
    "telegram":  "python-telegram-bot>=20.0",
    "dotenv":    "python-dotenv",
}
_missing = [spec for mod, spec in _DEPS.items() if importlib.util.find_spec(mod) is None]
if _missing:
    print(f"[setup] 패키지 설치 중: {', '.join(_missing)}")
    try:
        subprocess.check_call([sys.executable, "-m", "pip", "install", "--quiet"] + _missing)
    except subprocess.CalledProcessError:
        # PEP 668 (Ubuntu 22.04+): 외부 관리 환경이면 --break-system-packages 사용
        subprocess.check_call(
            [sys.executable, "-m", "pip", "install", "--quiet",
             "--break-system-packages"] + _missing
        )
    print("[setup] 설치 완료 — 재시작합니다...")
    os.execv(sys.executable, [sys.executable] + sys.argv)
# ──────────────────────────────────────────────────────────────────────────────

import asyncio
import json
import logging
import re
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

import requests
import schedule
from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

# ─── Configuration ────────────────────────────────────────────────────────────
from dotenv import load_dotenv
load_dotenv()

TELEGRAM_TOKEN = os.environ["TELEGRAM_TOKEN"]
OLLAMA_URL     = os.getenv("OLLAMA_URL", "http://localhost:11434")
OLLAMA_MODEL   = os.getenv("OLLAMA_MODEL", "qwen3:14b")
WIKI_ROOT      = Path(os.getenv("WIKI_ROOT", "/mnt/c/Users/interkm/에디슬라-위키"))

FOLDERS = {
    "프로젝트":    WIKI_ROOT / "프로젝트",
    "수익모델":    WIKI_ROOT / "수익모델",
    "기술스택":    WIKI_ROOT / "기술스택",
    "인사이트":    WIKI_ROOT / "인사이트",
    "액션아이템":  WIKI_ROOT / "액션아이템",
    "제니-대화록": WIKI_ROOT / "제니-대화록",
}

VALID_CATEGORIES = set(FOLDERS.keys()) - {"제니-대화록"}

# ─── Logging ──────────────────────────────────────────────────────────────────
logging.basicConfig(
    format="%(asctime)s [%(levelname)s] %(message)s",
    level=logging.INFO,
    handlers=[
        logging.FileHandler("wiki_extractor.log", encoding="utf-8"),
        logging.StreamHandler(),
    ],
)
log = logging.getLogger(__name__)

# ─── Global State ─────────────────────────────────────────────────────────────
daily_messages: list[str] = []
_bot_app: Optional[Application] = None
_owner_chat_id: Optional[int] = None   # 자정 알림 대상


# ─── Vault Setup ──────────────────────────────────────────────────────────────
def create_vault_structure() -> None:
    for name, path in FOLDERS.items():
        path.mkdir(parents=True, exist_ok=True)
        log.info(f"Folder ready: {path}")

    # .obsidian 폴더가 없으면 생성 (vault 인식용)
    obsidian_dir = WIKI_ROOT / ".obsidian"
    if not obsidian_dir.exists():
        obsidian_dir.mkdir(parents=True, exist_ok=True)
        (obsidian_dir / "app.json").write_text("{}", encoding="utf-8")
        log.info(f".obsidian created at {obsidian_dir}")


# ─── Ollama ───────────────────────────────────────────────────────────────────
def ollama_generate(prompt: str, timeout: int = 120) -> str:
    try:
        resp = requests.post(
            f"{OLLAMA_URL}/api/generate",
            json={"model": OLLAMA_MODEL, "prompt": prompt, "stream": False},
            timeout=timeout,
        )
        resp.raise_for_status()
        return resp.json().get("response", "").strip()
    except requests.exceptions.ConnectionError:
        log.error(f"Ollama connection failed: {OLLAMA_URL}")
        return ""
    except Exception as e:
        log.error(f"Ollama error: {e}")
        return ""


def parse_json_response(raw: str) -> Optional[dict]:
    """Ollama 응답에서 JSON 블록 추출"""
    # 코드 블록 안의 JSON 우선 처리
    code_match = re.search(r"```(?:json)?\s*(\{[\s\S]*?\})\s*```", raw)
    if code_match:
        try:
            return json.loads(code_match.group(1))
        except json.JSONDecodeError:
            pass

    # 첫 번째 완전한 JSON 객체 추출
    brace_match = re.search(r"\{[\s\S]*\}", raw)
    if brace_match:
        try:
            return json.loads(brace_match.group())
        except json.JSONDecodeError:
            pass

    return None


def extract_wiki_content(text: str) -> dict:
    """텍스트에서 위키 구조 추출"""
    categories = "|".join(VALID_CATEGORIES)
    prompt = f"""다음 텍스트를 분석해서 반드시 아래 JSON 형식으로만 응답하세요. 다른 텍스트는 출력하지 마세요.

텍스트:
{text}

{{
  "title": "핵심 제목 (20자 이내, 한국어)",
  "category": "{categories} 중 정확히 하나",
  "tags": ["태그1", "태그2", "태그3"],
  "summary": ["핵심포인트1", "핵심포인트2", "핵심포인트3"],
  "content": "상세 내용 (마크다운 형식)",
  "actions": ["액션아이템1", "액션아이템2"],
  "related": ["관련주제1", "관련주제2"]
}}"""

    raw = ollama_generate(prompt)
    data = parse_json_response(raw)

    if data and data.get("category") in VALID_CATEGORIES:
        return data

    # Fallback: Ollama 실패 시 기본값
    log.warning("Ollama parse failed, using fallback structure")
    return {
        "title": text[:20].strip().replace("\n", " "),
        "category": "인사이트",
        "tags": ["자동분류"],
        "summary": [text[:100]],
        "content": text,
        "actions": [],
        "related": [],
    }


def learn_content(topic: str) -> dict:
    """/learn 명령어용: 주제에 대한 학습 위키 생성"""
    prompt = f""""{topic}"에 대해 Andrej Karpathy 스타일의 학습 위키를 작성하세요.
반드시 아래 JSON 형식으로만 응답하세요.

{{
  "title": "{topic}",
  "category": "기술스택",
  "tags": ["{topic}", "학습", "기술"],
  "summary": ["핵심개념1", "핵심개념2", "핵심개념3"],
  "content": "## 개요\\n\\n...\\n\\n## 핵심 개념\\n\\n...\\n\\n## 실전 활용\\n\\n...\\n\\n## 참고 자료\\n\\n...",
  "actions": ["실습: ...", "읽기: ..."],
  "related": ["관련주제1", "관련주제2"]
}}"""

    raw = ollama_generate(prompt, timeout=180)
    data = parse_json_response(raw)

    if data:
        data.setdefault("category", "기술스택")
        if data["category"] not in VALID_CATEGORIES:
            data["category"] = "기술스택"
        return data

    log.warning("Ollama learn parse failed, using raw response")
    return {
        "title": topic,
        "category": "기술스택",
        "tags": [topic, "학습"],
        "summary": [f"{topic} 개요", "핵심 개념 정리", "실전 활용법"],
        "content": raw if raw else f"# {topic}\n\n내용을 생성하지 못했습니다.",
        "actions": [f"{topic} 실습 프로젝트 만들기"],
        "related": [],
    }


# ─── Markdown Generator ───────────────────────────────────────────────────────
def generate_markdown(data: dict, source_text: str = "") -> str:
    now = datetime.now()
    date_str = now.strftime("%Y-%m-%d")
    time_str = now.strftime("%H:%M")

    tags_inline = " ".join(f"#{t.replace(' ', '_')}" for t in data.get("tags", []))
    tags_yaml = ", ".join(f'"{t}"' for t in data.get("tags", []))

    summary_lines = "\n".join(f"- {s}" for s in data.get("summary", ["내용 없음"]))

    actions = data.get("actions", [])
    action_lines = (
        "\n".join(f"- [ ] {a}" for a in actions) if actions else "- [ ] 없음"
    )

    related = data.get("related", [])
    related_links = (
        "  ".join(f"[[{r}]]" for r in related) if related else "_없음_"
    )

    content = data.get("content", source_text or "_내용 없음_")

    return f"""---
date: {date_str}
time: {time_str}
category: {data.get('category', '인사이트')}
tags: [{tags_yaml}]
source: telegram-hermes
---

# {data.get('title', '제목 없음')}

{tags_inline}

## 요약
{summary_lines}

## 상세 내용

{content}

## 액션아이템
{action_lines}

## 관련 문서
{related_links}

---
*자동 생성: {date_str} {time_str}*
"""


def save_to_obsidian(data: dict, source_text: str = "") -> Path:
    """위키 파일 저장 후 경로 반환"""
    category = data.get("category", "인사이트")
    if category not in FOLDERS:
        category = "인사이트"
    folder = FOLDERS[category]

    now = datetime.now()
    title = data.get("title", "제목없음")
    safe_title = re.sub(r'[\\/:*?"<>|]', "_", title)
    filename = f"{now.strftime('%Y%m%d_%H%M')}_{safe_title}.md"

    filepath = folder / filename
    filepath.write_text(generate_markdown(data, source_text), encoding="utf-8")
    log.info(f"Saved: {filepath}")
    return filepath


# ─── Daily Summary ────────────────────────────────────────────────────────────
def save_daily_summary() -> None:
    global daily_messages
    if not daily_messages:
        log.info("No messages today, skipping daily summary")
        return

    today = datetime.now().strftime("%Y-%m-%d")
    combined = "\n\n".join(daily_messages)

    prompt = f"""오늘({today})의 대화 내용을 분석해서 일일 요약을 만들어주세요.
반드시 아래 JSON 형식으로만 응답하세요.

대화 내용:
{combined[:3000]}

{{
  "key_topics": ["주요주제1", "주요주제2", "주요주제3"],
  "insights": ["인사이트1", "인사이트2"],
  "decisions": ["결정사항1"],
  "progress": "오늘의 진행 요약 (2-3문장)",
  "tomorrow_actions": ["내일 할 일1", "내일 할 일2"]
}}"""

    raw = ollama_generate(prompt)
    summary = parse_json_response(raw) or {}

    key_topics = "\n".join(f"- {t}" for t in summary.get("key_topics", []))
    insights = "\n".join(f"- {i}" for i in summary.get("insights", []))
    decisions = "\n".join(f"- {d}" for d in summary.get("decisions", []))
    progress = summary.get("progress", "_요약 없음_")
    actions = "\n".join(f"- [ ] {a}" for a in summary.get("tomorrow_actions", []))

    md = f"""---
date: {today}
type: 일일요약
tags: ["일일요약", "제니대화록"]
---

# 제니-대화록 {today}

## 오늘의 진행
{progress}

## 주요 주제
{key_topics}

## 인사이트
{insights}

## 결정사항
{decisions}

## 내일 액션아이템
{actions}

## 원본 대화 ({len(daily_messages)}건)

<details>
<summary>전체 대화 펼치기</summary>

{combined}

</details>

---
*자동 생성: {today} 00:00*
"""

    filepath = FOLDERS["제니-대화록"] / f"{today}.md"
    filepath.write_text(md, encoding="utf-8")
    log.info(f"Daily summary saved: {filepath}")

    saved_count = len(daily_messages)
    daily_messages = []
    log.info(f"Cleared {saved_count} daily messages")

    # 저장 완료 후 텔레그램 알림
    if _bot_app and _owner_chat_id:
        today = datetime.now().strftime("%Y-%m-%d")
        async def _notify():
            try:
                await _bot_app.bot.send_message(
                    chat_id=_owner_chat_id,
                    text=(
                        f"🌙 *자정 대화 요약 저장 완료*\n"
                        f"📁 `제니-대화록/{today}.md`\n"
                        f"💬 메시지 {saved_count}건 처리"
                    ),
                    parse_mode="Markdown",
                )
            except Exception as e:
                log.warning(f"Midnight notify failed: {e}")
        loop = asyncio.get_event_loop()
        if loop.is_running():
            asyncio.run_coroutine_threadsafe(_notify(), loop)


def run_scheduler() -> None:
    schedule.every().day.at("00:00").do(save_daily_summary)
    log.info("Scheduler started: daily summary at 00:00")
    while True:
        schedule.run_pending()
        time.sleep(30)


# ─── Telegram Command Handlers ────────────────────────────────────────────────
def _register_chat(update: Update) -> None:
    global _owner_chat_id
    if _owner_chat_id is None and update.effective_chat:
        _owner_chat_id = update.effective_chat.id
        log.info(f"Owner chat_id registered: {_owner_chat_id}")


async def cmd_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    _register_chat(update)
    await update.message.reply_text(
        "🧠 *Hermes Wiki Bot* 활성화!\n\n"
        "📌 *명령어*\n"
        "`/wiki [내용]` — 즉시 위키 저장\n"
        "`/learn [주제]` — 학습 위키 생성\n"
        "`/summary` — 오늘 대화 즉시 요약\n"
        "`/status` — 위키 저장 현황\n\n"
        "💬 일반 메시지는 자동으로 일일 대화록에 수집됩니다.\n"
        "🌙 매일 자정 대화 요약이 자동 저장됩니다.",
        parse_mode="Markdown",
    )


async def cmd_wiki(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    _register_chat(update)
    text = " ".join(ctx.args).strip()
    if not text:
        await update.message.reply_text("사용법: `/wiki [저장할 내용]`", parse_mode="Markdown")
        return

    msg = await update.message.reply_text("⚡ Ollama 분석 중… (잠시 기다려 주세요)")

    data = await asyncio.to_thread(extract_wiki_content, text)
    filepath = save_to_obsidian(data, text)

    category = data.get("category", "인사이트")
    title = data.get("title", "제목없음")
    tags = " ".join(f"#{t}" for t in data.get("tags", []))
    summary = "\n".join(f"• {s}" for s in data.get("summary", []))

    await msg.edit_text(
        f"✅ *위키 저장 완료!*\n\n"
        f"📁 `{category}/{filepath.name}`\n"
        f"📌 {title}\n"
        f"🏷️ {tags}\n\n"
        f"{summary}",
        parse_mode="Markdown",
    )


async def cmd_learn(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    _register_chat(update)
    topic = " ".join(ctx.args).strip()
    if not topic:
        await update.message.reply_text("사용법: `/learn [학습할 주제]`", parse_mode="Markdown")
        return

    msg = await update.message.reply_text(
        f"📚 *'{topic}'* 학습 위키 생성 중… (1~2분 소요)", parse_mode="Markdown"
    )

    data = await asyncio.to_thread(learn_content, topic)
    filepath = save_to_obsidian(data)

    summary = "\n".join(f"• {s}" for s in data.get("summary", []))
    actions = "\n".join(f"☐ {a}" for a in data.get("actions", []))

    await msg.edit_text(
        f"✅ *학습 위키 저장!*\n\n"
        f"📖 *{topic}*\n\n"
        f"*핵심 개념*\n{summary}\n\n"
        f"*액션아이템*\n{actions}\n\n"
        f"📁 `기술스택/{filepath.name}`",
        parse_mode="Markdown",
    )


async def cmd_summary(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    _register_chat(update)
    if not daily_messages:
        await update.message.reply_text("📭 오늘 수집된 대화가 없습니다.")
        return

    msg = await update.message.reply_text(
        f"📊 오늘 대화 {len(daily_messages)}건 요약 생성 중… (잠시 기다려 주세요)"
    )
    await asyncio.to_thread(save_daily_summary)
    today = datetime.now().strftime("%Y-%m-%d")
    await msg.edit_text(
        f"✅ *일일 요약 저장 완료!*\n\n"
        f"📁 `제니-대화록/{today}.md`",
        parse_mode="Markdown",
    )


async def cmd_status(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    _register_chat(update)
    lines = []
    total = 0
    for name, path in FOLDERS.items():
        count = len(list(path.glob("*.md"))) if path.exists() else 0
        total += count
        lines.append(f"📁 *{name}*: {count}개")

    await update.message.reply_text(
        f"📊 *Obsidian 위키 현황*\n\n"
        + "\n".join(lines)
        + f"\n\n📝 *총계*: {total}개\n"
        + f"💬 *오늘 수집 대화*: {len(daily_messages)}건\n\n"
        + f"🗂️ Vault: `{WIKI_ROOT}`",
        parse_mode="Markdown",
    )


async def handle_message(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    """일반 메시지는 일일 대화록에 수집"""
    _register_chat(update)
    if not (update.message and update.message.text):
        return
    user = update.message.from_user.username or update.message.from_user.first_name or "unknown"
    time_str = datetime.now().strftime("%H:%M")
    daily_messages.append(f"[{time_str}] **{user}**: {update.message.text}")


# ─── Main ─────────────────────────────────────────────────────────────────────
def check_ollama() -> bool:
    try:
        resp = requests.get(f"{OLLAMA_URL}/api/tags", timeout=5)
        models = [m["name"] for m in resp.json().get("models", [])]
        if any(OLLAMA_MODEL in m for m in models):
            log.info(f"Ollama OK: {OLLAMA_MODEL} available")
            return True
        log.warning(f"Ollama connected but '{OLLAMA_MODEL}' not found. Available: {models}")
        return True  # 연결은 됐으니 계속 진행
    except Exception as e:
        log.warning(f"Ollama not reachable at {OLLAMA_URL}: {e}")
        return False


def main() -> None:
    log.info("=" * 60)
    log.info("Hermes Wiki Bot starting...")
    log.info(f"Vault: {WIKI_ROOT}")
    log.info(f"Ollama: {OLLAMA_URL} / {OLLAMA_MODEL}")

    # 1. Obsidian vault 폴더 구조 생성
    create_vault_structure()

    # 2. Ollama 연결 확인
    if not check_ollama():
        log.warning("Ollama unreachable — bot will run but AI extraction will fail")

    # 3. 스케줄러 백그라운드 실행
    scheduler_thread = threading.Thread(target=run_scheduler, daemon=True)
    scheduler_thread.start()

    # 4. Telegram 봇 실행
    application = Application.builder().token(TELEGRAM_TOKEN).build()
    global _bot_app
    _bot_app = application

    application.add_handler(CommandHandler("start",   cmd_start))
    application.add_handler(CommandHandler("wiki",    cmd_wiki))
    application.add_handler(CommandHandler("learn",   cmd_learn))
    application.add_handler(CommandHandler("summary", cmd_summary))
    application.add_handler(CommandHandler("status",  cmd_status))
    application.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message)
    )

    log.info("Bot is running. Send /start to your bot.")
    application.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
