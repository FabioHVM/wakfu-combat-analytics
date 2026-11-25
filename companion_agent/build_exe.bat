@echo off
pip install -r requirements_exe.txt
pyinstaller --noconsole --onefile --name "WakfuCombatSync" agent_main.py
echo.
echo Executavel gerado em: dist\WakfuCombatSync.exe
pause