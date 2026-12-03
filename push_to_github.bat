@echo off
cd /d "%~dp0"
echo === push started %date% %time% > push_log.txt
git remote set-url origin https://github.com/Kaiserxr/idea-miner.git >> push_log.txt 2>&1
git remote -v >> push_log.txt 2>&1
git add . >> push_log.txt 2>&1
git commit -m "Reliable checking: DuckDuckGo search, per-result Ollama judge with proof check, situation-based ideas" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>" -m "Claude-Session: https://claude.ai/code/session_01AUoqKv9NxDJB2z11H2jYoC" >> push_log.txt 2>&1
git push -u origin main >> push_log.txt 2>&1
echo --- log --- >> push_log.txt
git log --oneline -3 >> push_log.txt 2>&1
git status --short >> push_log.txt 2>&1
if exist idea_miner_data if not exist idea_miner_data_old ren idea_miner_data idea_miner_data_old
echo === push finished %date% %time% >> push_log.txt
