import json
import os
import re
import uuid
from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st
from PIL import Image, UnidentifiedImageError

from src.exporter import report_to_json_bytes
from src.ocr_engine import extract_text_with_confidence
from src.parser import parse_device_reading
from src.report import generate_pdf_report, generate_report
from src.rule_engine import plausibility_check, validate_reading
from src.storage import get_all_records, init_db, mark_synced, save_record
from src.sync import is_internet_available, sync_record_to_server


IMAGE_DIR = Path("data/images")
REPORT_DIR = Path("data/reports")
IMAGE_DIR.mkdir(parents=True, exist_ok=True)
REPORT_DIR.mkdir(parents=True, exist_ok=True)
init_db()


st.set_page_config(
    page_title="Medical Device OCR",
    page_icon=":material/monitor_heart:",
    layout="wide",
)


DEVICE_TYPES = [
    "Blood Pressure Monitor",
    "Pulse Oximeter",
    "Thermometer",
    "Glucometer",
    "Weight Scale",
]


st.markdown(
    """
    <style>
      :root {
        --surface: #ffffff;
        --surface-soft: #f7fafc;
        --ink: #111827;
        --muted: #64748b;
        --line: #d9e2ec;
        --green: #047857;
        --amber: #b45309;
        --red: #b91c1c;
      }

      .block-container {
        padding-top: 2rem;
        padding-bottom: 3rem;
      }

      .hero {
        border: 1px solid var(--line);
        border-radius: 8px;
        background: linear-gradient(135deg, #f8fbff 0%, #eef7f3 100%);
        padding: 1.35rem 1.5rem;
        margin-bottom: 1rem;
      }

      .hero h1 {
        color: var(--ink);
        font-size: 2rem;
        line-height: 1.15;
        margin: 0 0 .4rem 0;
        letter-spacing: 0;
      }

      .hero p {
        color: var(--muted);
        font-size: 1rem;
        margin: 0;
        max-width: 920px;
      }

      .workflow {
        display: grid;
        grid-template-columns: repeat(4, minmax(0, 1fr));
        gap: .6rem;
        margin: 0 0 1.25rem 0;
      }

      .workflow-step {
        border: 1px solid var(--line);
        border-radius: 8px;
        background: var(--surface);
        padding: .75rem .85rem;
        min-height: 76px;
      }

      .workflow-step strong {
        display: block;
        color: var(--ink);
        font-size: .9rem;
        margin-bottom: .18rem;
      }

      .workflow-step span {
        color: var(--muted);
        font-size: .82rem;
      }

      .status-chip {
        display: inline-flex;
        align-items: center;
        border-radius: 999px;
        padding: .18rem .55rem;
        font-size: .78rem;
        font-weight: 700;
        border: 1px solid currentColor;
      }

      .status-green { color: var(--green); background: #ecfdf5; }
      .status-amber { color: var(--amber); background: #fffbeb; }
      .status-red { color: var(--red); background: #fef2f2; }

      .hint-box {
        border: 1px solid var(--line);
        border-radius: 8px;
        background: var(--surface-soft);
        padding: .9rem 1rem;
      }

      .hint-box p {
        margin: .2rem 0;
        color: var(--muted);
        font-size: .9rem;
      }

      div[data-testid="stMetric"] {
        border: 1px solid var(--line);
        border-radius: 8px;
        padding: .65rem .8rem;
        background: var(--surface);
      }

      @media (max-width: 900px) {
        .workflow {
          grid-template-columns: repeat(2, minmax(0, 1fr));
        }
      }

      @media (max-width: 560px) {
        .workflow {
          grid-template-columns: 1fr;
        }

        .hero h1 {
          font-size: 1.55rem;
        }
      }
    </style>
    """,
    unsafe_allow_html=True,
)


def normalise_filename_part(value: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_-]+", "_", value.strip())
    return cleaned.strip("_").lower() or "unknown"


def load_local_env_value(name: str) -> str:
    value = os.getenv(name, "")
    if value:
        return value

    for env_path in (Path(".env"), Path(".env.example")):
        if not env_path.exists():
            continue

        for line in env_path.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#") or "=" not in stripped:
                continue
            key, raw_value = stripped.split("=", 1)
            if key.strip() == name:
                return raw_value.strip().strip('"').strip("'")

    return ""


def save_uploaded_image(uploaded_file: Any, patient_id: str, device_type: str) -> str:
    try:
        image = Image.open(uploaded_file).convert("RGB")
    except UnidentifiedImageError as exc:
        raise ValueError("Uploaded file is not a readable image.") from exc

    safe_patient = normalise_filename_part(patient_id)
    safe_device = normalise_filename_part(device_type)
    filename = f"{safe_patient}_{safe_device}_{uuid.uuid4().hex[:8]}.png"
    image_path = IMAGE_DIR / filename
    image.save(image_path)
    return str(image_path)


def should_block_auto_save(ocr_result: dict, parsed_data: dict) -> tuple[bool, list[str]]:
    reasons: list[str] = []

    if not ocr_result.get("is_safe_for_auto_save", False):
        reasons.extend(ocr_result.get("warnings") or ocr_result.get("quality_reasons", []))

    if not parsed_data:
        reasons.append("NO_VALID_STRUCTURED_READING")

    is_plausible, errors = plausibility_check(parsed_data)
    if not is_plausible:
        reasons.extend(errors)

    return bool(reasons), list(dict.fromkeys(reasons))


def build_pdf_path(patient_id: str, device_type: str) -> str:
    safe_patient = normalise_filename_part(patient_id)
    safe_device = normalise_filename_part(device_type)
    return str(REPORT_DIR / f"{safe_patient}_{safe_device}_{uuid.uuid4().hex[:8]}.pdf")


def render_pdf_download(
    report: dict,
    patient_id: str,
    device_type: str,
    image_path: str | None,
    ocr_result: dict,
    key_prefix: str,
) -> None:
    pdf_state_key = f"{key_prefix}_pdf_path"

    if st.button("Generate PDF Report", key=f"{key_prefix}_generate_pdf"):
        try:
            pdf_path = generate_pdf_report(
                report_data=report,
                output_path=build_pdf_path(patient_id, device_type),
                image_path=image_path,
                ocr_result=ocr_result,
            )
        except RuntimeError as exc:
            st.warning(str(exc))
        else:
            st.session_state[pdf_state_key] = pdf_path

    pdf_path = st.session_state.get(pdf_state_key)
    if pdf_path and Path(pdf_path).exists():
        with open(pdf_path, "rb") as pdf_file:
            st.download_button(
                "Download PDF Report",
                data=pdf_file.read(),
                file_name=Path(pdf_path).name,
                mime="application/pdf",
                key=f"{key_prefix}_download_pdf",
            )


def render_status_badge(status: str) -> str:
    status = str(status).upper()
    css_class = {
        "GREEN": "status-green",
        "AMBER": "status-amber",
        "RED": "status-red",
    }.get(status, "")
    return f'<span class="status-chip {css_class}">{status}</span>'


def safe_json_loads(value: str | None) -> dict | list:
    if not value:
        return {}
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return {"raw": value}


def persist_record(
    patient_id: str,
    device_type: str,
    image_path: str,
    ocr_text: str,
    confidence: float,
    quality_status: str,
    structured_data: dict,
    observations: list[dict],
    report: dict,
) -> None:
    save_record(
        patient_id=patient_id,
        device_type=device_type,
        image_path=image_path,
        ocr_text=ocr_text,
        confidence=confidence,
        quality_status=quality_status,
        structured_data=structured_data,
        observations=observations,
        report_json=report,
    )


st.markdown(
    """
    <div class="hero">
      <h1>Medical Device Screen OCR Capture System</h1>
      <p>
        Capture readings from device screens, convert them into structured health data,
        classify clinical status, and keep an offline-first audit trail for review.
      </p>
    </div>
    <div class="workflow">
      <div class="workflow-step"><strong>1. Capture</strong><span>Upload an image or use the camera input.</span></div>
      <div class="workflow-step"><strong>2. Extract</strong><span>OpenCV preprocessing with Tesseract OCR.</span></div>
      <div class="workflow-step"><strong>3. Validate</strong><span>Confidence, blur, glare, and plausibility checks.</span></div>
      <div class="workflow-step"><strong>4. Report</strong><span>Structured observations and local sync queue.</span></div>
    </div>
    """,
    unsafe_allow_html=True,
)

with st.sidebar:
    st.header("Safety Controls")
    st.markdown(
        """
        - Blocks low-confidence OCR
        - Detects blur and glare
        - Rejects impossible values
        - Requires manual entry for unsafe captures
        - Saves records locally before sync
        """
    )
    st.divider()
    st.info("Unsafe OCR never flows directly into a patient record.")
    st.divider()
    openai_api_key = st.text_input(
        "OpenAI API Key",
        value=load_local_env_value("OPENAI_API_KEY"),
        type="password",
        help="Optional. Used only when local Tesseract OCR is missing or incomplete.",
    )
    if openai_api_key:
        os.environ["OPENAI_API_KEY"] = openai_api_key


main_col, help_col = st.columns([2, 1])

with main_col:
    st.subheader("Capture")

    patient_id = st.text_input("Patient ID", value="123").strip()
    device_type = st.selectbox("Device Type", DEVICE_TYPES)

    input_mode = st.radio(
        "Input Method",
        ["Upload Image", "Capture from Camera"],
        horizontal=True,
    )

    uploaded_file = None
    if input_mode == "Upload Image":
        uploaded_file = st.file_uploader(
            "Upload device screen image",
            type=["jpg", "jpeg", "png"],
        )
    else:
        uploaded_file = st.camera_input("Capture device screen image")

with help_col:
    st.subheader("Reference Formats")
    st.markdown(
        """
        <div class="hint-box">
          <p><strong>BP Monitor</strong>: <code>120 / 80 Pulse 72</code></p>
          <p><strong>Pulse Oximeter</strong>: <code>SpO2 98 PR 76</code></p>
          <p><strong>Thermometer</strong>: <code>37.2 C</code></p>
          <p><strong>Glucometer</strong>: <code>126 mg/dL</code></p>
          <p><strong>Weight Scale</strong>: <code>68.5 kg</code></p>
        </div>
        """
        ,
        unsafe_allow_html=True,
    )


if uploaded_file is not None:
    if not patient_id:
        st.error("Patient ID is required before extraction.")
    else:
        try:
            image_path = save_uploaded_image(uploaded_file, patient_id, device_type)
            st.image(image_path, caption="Captured / uploaded image", width=380)
        except ValueError as exc:
            st.error(str(exc))
            image_path = None

        if image_path and st.button("Extract Reading", type="primary"):
            with st.spinner("Running OCR and clinical safety checks..."):
                ocr_result = extract_text_with_confidence(image_path)
                parsed_data = parse_device_reading(device_type, ocr_result.get("text", ""))
                observations = validate_reading(device_type, parsed_data)
                report = generate_report(patient_id, device_type, observations)
                block_save, block_reasons = should_block_auto_save(ocr_result, parsed_data)

            st.session_state["latest_result"] = {
                "image_path": image_path,
                "ocr_result": ocr_result,
                "parsed_data": parsed_data,
                "observations": observations,
                "report": report,
                "block_save": block_save,
                "block_reasons": block_reasons,
                "patient_id": patient_id,
                "device_type": device_type,
            }


latest = st.session_state.get("latest_result")

if latest:
    st.divider()
    st.subheader("Review")

    ocr_result = latest["ocr_result"]
    parsed_data = latest["parsed_data"]
    observations = latest["observations"]
    report = latest["report"]
    block_save = latest["block_save"]
    block_reasons = latest["block_reasons"]
    image_path = latest["image_path"]
    result_patient_id = latest["patient_id"]
    result_device_type = latest["device_type"]

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("OCR Confidence", f"{ocr_result.get('confidence', 0)}%")
    col2.metric("Blur Score", ocr_result.get("blur_score", 0))
    col3.metric("Glare Ratio", ocr_result.get("glare_ratio", 0))
    col4.metric("Quality", ocr_result.get("quality_status", "UNKNOWN"))
    st.caption(f"OCR Source: {ocr_result.get('source', 'not available')}")

    if ocr_result.get("message"):
        st.warning(ocr_result["message"])

    result_tab, data_tab, report_tab = st.tabs(
        ["Clinical Review", "Structured Data", "Report"]
    )

    with result_tab:
        st.markdown("**Extracted OCR Text**")
        st.code(ocr_result.get("text", ""), language="text")

        if observations:
            st.markdown("**Observations**")
            for obs in observations:
                st.markdown(
                    f"{render_status_badge(obs['status'])} &nbsp; "
                    f"**{obs['parameter']}**: `{obs['value']}`",
                    unsafe_allow_html=True,
                )
        else:
            st.info("No structured observations were extracted from this capture.")

    with data_tab:
        st.json(parsed_data)

    with report_tab:
        st.json(report)

    if block_save:
        st.error(
            "Automatic save is blocked. Retake the image or enter the reading manually."
        )
        st.markdown("**Block Reasons**")
        st.caption(", ".join(block_reasons))

        with st.form("manual_entry_form"):
            st.markdown("**Manual Verification**")
            manual_text = st.text_input(
                "Manual Entry",
                placeholder="Example: 120/80 Pulse 72 or SpO2 98 PR 76",
            )
            manual_submitted = st.form_submit_button("Save Manual Record")

        if manual_submitted:
            manual_parsed = parse_device_reading(result_device_type, manual_text)
            is_plausible, errors = plausibility_check(manual_parsed)

            if not manual_text.strip():
                st.warning("Please enter a manual reading.")
            elif not manual_parsed:
                st.error("Manual entry could not be parsed. Please enter a clearer value.")
            elif not is_plausible:
                st.error("Manual value failed plausibility check.")
                for error in errors:
                    st.write(f"- {error}")
            else:
                manual_observations = validate_reading(result_device_type, manual_parsed)
                manual_report = generate_report(
                    result_patient_id,
                    result_device_type,
                    manual_observations,
                )
                manual_ocr_result = {
                    "text": manual_text,
                    "confidence": 100.0,
                    "blur_score": ocr_result.get("blur_score", 0),
                    "glare_ratio": ocr_result.get("glare_ratio", 0),
                    "quality_status": "MANUAL_ENTRY",
                    "is_safe_for_auto_save": False,
                    "warnings": ["MANUAL_VERIFICATION_REQUIRED"],
                }
                persist_record(
                    patient_id=result_patient_id,
                    device_type=result_device_type,
                    image_path=image_path,
                    ocr_text=manual_text,
                    confidence=100.0,
                    quality_status="MANUAL_ENTRY",
                    structured_data=manual_parsed,
                    observations=manual_observations,
                    report=manual_report,
                )
                st.success("Manual record saved locally with PENDING sync status.")
                st.json(manual_report)
                st.session_state["manual_pdf_context"] = {
                    "report": manual_report,
                    "patient_id": result_patient_id,
                    "device_type": result_device_type,
                    "image_path": image_path,
                    "ocr_result": manual_ocr_result,
                }

        manual_pdf_context = st.session_state.get("manual_pdf_context")
        if manual_pdf_context:
            render_pdf_download(**manual_pdf_context, key_prefix="manual")
    else:
        st.success("Reading passed OCR quality and plausibility checks.")
        if st.button("Save Record Locally"):
            persist_record(
                patient_id=result_patient_id,
                device_type=result_device_type,
                image_path=image_path,
                ocr_text=ocr_result.get("text", ""),
                confidence=ocr_result.get("confidence", 0),
                quality_status=ocr_result.get("quality_status", "UNKNOWN"),
                structured_data=parsed_data,
                observations=observations,
                report=report,
            )
            st.success("Record saved locally with PENDING sync status.")

    download_col1, download_col2 = st.columns(2)
    with download_col1:
        st.download_button(
            "Download Latest Report JSON",
            data=report_to_json_bytes(report),
            file_name="medical_ocr_report.json",
            mime="application/json",
        )
    with download_col2:
        render_pdf_download(
            report=report,
            patient_id=result_patient_id,
            device_type=result_device_type,
            image_path=image_path,
            ocr_result=ocr_result,
            key_prefix="ocr",
        )


st.divider()
st.subheader("Offline Sync Queue")

records = get_all_records()

if not records:
    st.info("No local records saved yet.")
else:
    pending_count = sum(1 for record in records if record["sync_status"] == "PENDING")
    synced_count = sum(1 for record in records if record["sync_status"] == "SYNCED")
    queue_col1, queue_col2, queue_col3 = st.columns(3)
    queue_col1.metric("Total Records", len(records))
    queue_col2.metric("Pending Sync", pending_count)
    queue_col3.metric("Synced", synced_count)

    table_rows = [
        {
            "ID": record["id"],
            "Patient ID": record["patient_id"],
            "Device": record["device_type"],
            "Confidence": record["confidence"],
            "Quality": record["quality_status"],
            "Sync": record["sync_status"],
            "Created At": record["created_at"],
        }
        for record in records
    ]

    df = pd.DataFrame(table_rows)
    st.dataframe(df, use_container_width=True, hide_index=True)

    csv_data = df.to_csv(index=False).encode("utf-8")
    st.download_button(
        "Download Records CSV",
        data=csv_data,
        file_name="medical_ocr_records.csv",
        mime="text/csv",
    )

    for record in records:
        with st.expander(
            f"Record #{record['id']} | Patient {record['patient_id']} | {record['device_type']} | {record['sync_status']}"
        ):
            st.write("**OCR Text:**", record.get("ocr_text"))
            st.write("**Confidence:**", record.get("confidence"))
            st.write("**Quality:**", record.get("quality_status"))
            st.write("**Image Path:**", record.get("image_path"))

            st.markdown("**Structured Data**")
            st.json(safe_json_loads(record.get("structured_data")))

            st.markdown("**Report**")
            st.json(safe_json_loads(record.get("report_json")))

            if record.get("sync_status") == "PENDING":
                if st.button(f"Sync Record #{record['id']}", key=f"sync_{record['id']}"):
                    if is_internet_available():
                        if sync_record_to_server(record):
                            mark_synced(record["id"])
                            st.success("Record synced successfully.")
                            st.rerun()
                        else:
                            st.error("Sync failed. Record remains pending.")
                    else:
                        st.warning("Internet not available. Record remains pending.")
