@echo off
cd /d "%~dp0"
if exist "%~dp0tools\Tesseract-OCR\tesseract.exe" set "TESSERACT_CMD=%~dp0tools\Tesseract-OCR\tesseract.exe"
if not defined TESSERACT_CMD if exist "%ProgramFiles%\Tesseract-OCR\tesseract.exe" set "TESSERACT_CMD=%ProgramFiles%\Tesseract-OCR\tesseract.exe"
if not defined TESSERACT_CMD if exist "%ProgramFiles(x86)%\Tesseract-OCR\tesseract.exe" set "TESSERACT_CMD=%ProgramFiles(x86)%\Tesseract-OCR\tesseract.exe"
if not defined TESSERACT_CMD (
  echo.
  echo Tesseract OCR was not found.
  echo Install it from an Administrator PowerShell:
  echo   choco install tesseract -y
  echo Or install manually, then rerun this file.
  echo.
)
call venv\Scripts\activate
python -c "import cv2, pytesseract, streamlit, pandas, PIL, fpdf" >nul 2>nul
if errorlevel 1 (
  echo.
  echo Installing missing Python packages into the project virtual environment...
  python -m pip install -r requirements.txt
)
python -m streamlit run app.py
pause
