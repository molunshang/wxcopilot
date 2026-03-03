@echo off
setlocal

if not exist .venv (
  python -m venv .venv
)
call .venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
pyinstaller --clean --noconfirm packaging\wx_assistant.spec

echo.
echo Build done. EXE path: dist\WxCopilot.exe
