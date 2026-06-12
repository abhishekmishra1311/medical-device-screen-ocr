# Medical Device Screen OCR Capture System

An AI-powered diagnostic reading capture system for low-cost medical devices that do not provide APIs or digital integrations.

The app captures or uploads a device screen image, extracts readings using OCR, converts them into structured health data, flags abnormal values, saves records locally, and supports offline sync behavior.

---

## Features

- Upload image from device screen
- Capture image using webcam/mobile camera
- OCR extraction using Tesseract + OpenCV preprocessing
- Device-specific parsing for:
  - Blood Pressure Monitor
  - Pulse Oximeter
  - Thermometer
  - Glucometer
  - Weight Scale
- GREEN / AMBER / RED classification rule engine
- Blur detection
- Glare detection
- OCR confidence scoring
- Manual entry fallback for unsafe/low-confidence readings
- Local image storage
- Local SQLite database
- Offline pending sync queue
- Consolidated JSON report
- Download report as JSON
- Download records as CSV

---

## Safety First Design

The worst failure mode in this challenge is saving a wrong diagnostic value confidently.

This project avoids silent wrong values by blocking automatic save when:

- OCR confidence is low
- Image is blurry
- Glare is detected
- No valid reading is detected
- Values are medically unrealistic

In these cases, the app forces a **retake / manual entry** path.

---

## Tech Stack

- Python
- Streamlit
- OpenCV
- Tesseract OCR
- pytesseract
- SQLite
- Pandas

---

## One-or-Two Command Local Setup

### Windows

Open CMD or PowerShell inside this folder:

```bash
setup_windows.bat
run_windows.bat
```

Or manually:

```bash
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

### Mac/Linux

```bash
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

---

## Tesseract Installation

### Windows

Install Tesseract OCR first.

Common install path:

```text
C:\Program Files\Tesseract-OCR\tesseract.exe
```

The app tries to auto-detect this path on Windows.

### Ubuntu/Linux

```bash
sudo apt update
sudo apt install tesseract-ocr libtesseract-dev
```

---

## How To Run

```bash
streamlit run app.py
```

Then open:

```text
http://localhost:8501
```

---

## OCR Pipeline

```text
Image Upload / Camera Capture
        |
        v
Save Image Locally
        |
        v
OpenCV Preprocessing
        |
        v
Blur + Glare Detection
        |
        v
Tesseract OCR
        |
        v
OCR Confidence Scoring
        |
        v
Device Parser
        |
        v
Medical Range Validation
        |
        v
GREEN / AMBER / RED Rule Engine
        |
        v
Consolidated Report
        |
        v
SQLite Local Storage + Pending Sync Queue
```

### Optional OpenAI Vision Fallback

If local Tesseract OCR is missing or returns incomplete text, the app can use
OpenAI Vision as a fallback. Set an API key before running the app:

```bash
set OPENAI_API_KEY=your_key_here
streamlit run app.py
```

Or paste the key into the app sidebar during a demo. The app still blocks
auto-save when OCR quality is unsafe.

---

## Example Output

```json
{
  "patientId": "123",
  "deviceType": "Blood Pressure Monitor",
  "observations": [
    {
      "parameter": "Blood Pressure",
      "value": "120/80",
      "status": "GREEN"
    },
    {
      "parameter": "Pulse",
      "value": 72,
      "status": "GREEN"
    }
  ],
  "summary": {
    "green": 2,
    "amber": 0,
    "red": 0
  }
}
```

---

## Offline Capability

The system works with a local-first design:

1. Image is saved in `data/images/`
2. OCR result and report are saved in SQLite
3. Record is marked as `PENDING`
4. When internet is available, record can be synced and marked as `SYNCED`

For this assignment, remote sync is mocked. In production, `src/sync.py` can be connected to a real backend API, hospital system, EMR, or FHIR endpoint.

---

## What I Would Harden Before A Real Pilot

- Use screen-area detection before OCR
- Add device-specific image calibration
- Add Gemini / Google Vision fallback for hard images
- Add duplicate detection
- Add audit logs for manual corrections
- Add user authentication and role-based access
- Encrypt local SQLite records
- Encrypt local image storage
- Add FHIR Observation API integration
- Add unit tests and OCR benchmark dataset
- Add human-in-the-loop approval for abnormal values

---

## AI Coding Tools Note

AI coding tools were used for project scaffolding, rule-engine drafting, and README structuring. Core medical safety logic, confidence gating, range validation, and manual fallback decisions should be reviewed and defended live.

---

## Demo Video Suggested Flow

1. Start app locally
2. Enter patient ID
3. Select Blood Pressure Monitor
4. Upload/capture a sample image
5. Extract OCR
6. Show structured JSON
7. Show GREEN/AMBER/RED classification
8. Save record locally
9. Show pending sync queue
10. Upload blurry/glare sample
11. Show retake/manual entry path
12. Enter manual value
13. Save manual record
14. Briefly show README and architecture
