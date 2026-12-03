@echo off
cd /d "%~dp0"
echo === Ollama setup started %date% %time% > setup_log.txt
set "PATH=%PATH%;%LOCALAPPDATA%\Programs\Ollama"
where ollama >> setup_log.txt 2>&1
if errorlevel 1 (
  echo Installing Ollama with winget... >> setup_log.txt
  winget install -e --id Ollama.Ollama --accept-source-agreements --accept-package-agreements --silent >> setup_log.txt 2>&1
)
ollama --version >> setup_log.txt 2>&1
curl -s http://127.0.0.1:11434/ >nul 2>&1 || start "" /min "%LOCALAPPDATA%\Programs\Ollama\ollama.exe" serve
timeout /t 8 /nobreak >nul
echo Downloading llama3.2 model (about 2 GB)... >> setup_log.txt
ollama pull llama3.2 >> setup_log.txt 2>&1
ollama list >> setup_log.txt 2>&1
echo === Ollama setup finished %date% %time% >> setup_log.txt
