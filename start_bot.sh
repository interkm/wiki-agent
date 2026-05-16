#!/bin/bash
# Hermes Wiki Bot 실행 스크립트
# 사용법: ./start_bot.sh [start|stop|status|log]

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV="$SCRIPT_DIR/venv"
PID_FILE="/tmp/wiki_bot.pid"
LOG_FILE="/tmp/wiki_bot.log"

start() {
    if [ -f "$PID_FILE" ] && kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
        echo "이미 실행 중입니다 (PID: $(cat "$PID_FILE"))"
        return 1
    fi

    source "$VENV/bin/activate"
    nohup python "$SCRIPT_DIR/wiki_extractor.py" > "$LOG_FILE" 2>&1 &
    echo $! > "$PID_FILE"
    echo "봇 시작됨 (PID: $!)"
    sleep 3
    tail -5 "$LOG_FILE"
}

stop() {
    if [ -f "$PID_FILE" ]; then
        PID=$(cat "$PID_FILE")
        kill "$PID" 2>/dev/null && echo "봇 종료됨 (PID: $PID)" || echo "이미 종료된 프로세스"
        rm -f "$PID_FILE"
    else
        pkill -f wiki_extractor.py 2>/dev/null && echo "봇 종료됨" || echo "실행 중인 봇 없음"
    fi
}

status() {
    if [ -f "$PID_FILE" ] && kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
        echo "실행 중 (PID: $(cat "$PID_FILE"))"
        tail -3 "$LOG_FILE"
    else
        echo "중지됨"
    fi
}

case "${1:-start}" in
    start)  start ;;
    stop)   stop ;;
    status) status ;;
    log)    tail -f "$LOG_FILE" ;;
    restart) stop; sleep 1; start ;;
    *)      echo "사용법: $0 {start|stop|status|log|restart}" ;;
esac
