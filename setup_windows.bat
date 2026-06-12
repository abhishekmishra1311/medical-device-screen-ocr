@echo off
cd /d "%~dp0"
python -m venv venv
call venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
echo.
echo Setup complete. Run run_windows.bat to start the app.
echo Make sure Tesseract OCR is installed on Windows.
echo Common path: C:\Program Files\Tesseract-OCR\tesseract.exe
pause
