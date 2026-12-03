@echo off
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
python judge_selftest.py > judge_log.txt 2>&1
echo === done >> judge_log.txt
