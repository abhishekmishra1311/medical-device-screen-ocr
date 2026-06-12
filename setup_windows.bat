@echo off
cd /d "%~dp0"
python -m venv venv
call venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
echo.
echo Setup complete. Run run_windows.bat to start the app.
echo.
if exist "%ProgramFiles%\Tesseract-OCR\tesseract.exe" (
  echo Tesseract found at "%ProgramFiles%\Tesseract-OCR\tesseract.exe"
) else if exist "%~dp0tools\Tesseract-OCR\tesseract.exe" (
  echo Tesseract found at "%~dp0tools\Tesseract-OCR\tesseract.exe"
) else (
  echo Tesseract OCR is still required for OCR extraction.
  echo Open PowerShell as Administrator and run:
  echo   choco install tesseract -y
  echo Then restart the terminal and run run_windows.bat again.
)
pause
