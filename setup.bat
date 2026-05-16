@echo off
REM Windows에서 WSL로 실행하는 래퍼 스크립트
echo === Hermes Wiki Bot (WSL Launch) ===

REM WSL에서 setup.sh 실행
wsl bash -c "cd /mnt/c/projects/wiki-agent && chmod +x setup.sh && ./setup.sh"

pause
