# Architecture Document

## Project

Medical Device Screen OCR Capture System

## Problem Statement

Many low-cost diagnostic devices do not expose APIs or digital integrations. Readings must be captured from device screens using webcam/mobile camera and converted into structured data safely.

## Goals

- Capture device screen image
- Extract numerical readings
- Convert readings into structured health data
- Flag abnormal values
- Generate consolidated report
- Save records locally
- Support offline pending sync
- Avoid silently wrong medical values

## High-Level Architecture

```text
User
 |
 | Upload Image / Capture Camera
 v
Streamlit Web Application
 |
 | Save image locally
 v
OpenCV Preprocessing Layer
 |
 | Blur Detection
 | Glare Detection
 | Thresholding / Resizing / Denoising
 v
Tesseract OCR Engine
 |
 | Extracted Text + Confidence
 v
Device Parser Layer
 |
 | Regex + Device-specific Parsing
 v
Validation Layer
 |
 | Medical Range Check
 | Plausibility Check
 v
Rule Engine
 |
 | GREEN / AMBER / RED Classification
 v
Report Generator
 |
 | Consolidated JSON Report
 v
SQLite Local Store
 |
 | PENDING / SYNCED Status
 v
Sync Service
 |
 | Internet Available?
 v
Remote Health Backend / EMR / FHIR API
```

## Component Details

### 1. Streamlit Web App

Responsible for:

- Patient ID input
- Device type selection
- Image upload
- Camera capture
- Displaying OCR result
- Displaying confidence and quality status
- Manual entry fallback
- Local record listing
- Sync action

### 2. OCR Engine

File: `src/ocr_engine.py`

Responsible for:

- Loading image
- Calculating blur score using Laplacian variance
- Detecting glare using bright pixel ratio
- Preprocessing image using OpenCV
- Running Tesseract OCR
- Returning text, confidence, blur score, glare ratio, and quality status

### 3. Parser Layer

File: `src/parser.py`

Responsible for converting raw OCR text into structured readings.

Supported devices:

- Blood Pressure Monitor
- Pulse Oximeter
- Thermometer
- Glucometer
- Weight Scale

### 4. Rule Engine

File: `src/rule_engine.py`

Responsible for:

- Classifying health readings into GREEN / AMBER / RED
- Blocking medically unrealistic values
- Producing observation objects

### 5. Report Generator

File: `src/report.py`

Responsible for:

- Creating consolidated report
- Counting green, amber, and red observations
- Returning structured JSON

### 6. Local Storage

File: `src/storage.py`

Responsible for:

- Creating SQLite database
- Saving patient reading records
- Saving OCR result and structured report
- Maintaining `PENDING` / `SYNCED` status

### 7. Sync Service

File: `src/sync.py`

Responsible for:

- Checking internet availability
- Mocking remote sync
- Can be replaced with real backend API sync

## Safety Approach

The system never automatically saves a reading when quality is unsafe.

Unsafe conditions:

- Low OCR confidence
- Blur detected
- Glare detected
- Empty OCR result
- No valid structured reading
- Medical range failure

Action:

- Show warning
- Ask user to retake image
- Or enter value manually

## Data Model

SQLite table: `records`

Fields:

- id
- patient_id
- device_type
- image_path
- ocr_text
- confidence
- quality_status
- structured_data
- observations
- report_json
- sync_status
- created_at

## Deployment

Recommended deployment:

- Streamlit Cloud
- Render
- Hugging Face Spaces

For Streamlit Cloud, include:

- `requirements.txt`
- `packages.txt` with `tesseract-ocr`

## Future Production Improvements

- FHIR Observation integration
- Auth and role-based access
- Encryption at rest
- Audit logs
- Model fallback to Gemini/Google Vision
- Device calibration profiles
- Screen bounding-box detection
- Test dataset for OCR accuracy
- API backend with FastAPI
- Background sync worker
