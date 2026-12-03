@echo off
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
if exist test_data rmdir /s /q test_data
echo === Test started %date% %time% > test_log.txt
python idea_miner.py --data test_data --max 8 --delay 10 >> test_log.txt 2>&1
echo === Test finished %date% %time% >> test_log.txt
