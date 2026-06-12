import json
import re
import uuid
from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st
from PIL import Image, UnidentifiedImageError

from src.exporter import report_to_json_bytes, report_to_pdf_bytes
from src.ocr_engine import extract_text_with_confidence
from src.parser import parse_device_reading
from src.report import generate_report
from src.rule_engine import plausibility_check, validate_reading
from src.storage import get_all_records, init_db, mark_synced, save_record
from src.sync import is_internet_available, sync_record_to_server


IMAGE_DIR = Path("data/images")
IMAGE_DIR.mkdir(parents=True, exist_ok=True)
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


def normalise_filename_part(value: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_-]+", "_", value.strip())
    return cleaned.strip("_").lower() or "unknown"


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

    if ocr_result.get("quality_status") != "OK":
        reasons.extend(ocr_result.get("quality_reasons", []))

    if not parsed_data:
        reasons.append("NO_VALID_STRUCTURED_READING")

    is_plausible, errors = plausibility_check(parsed_data)
    if not is_plausible:
        reasons.extend(errors)

    return bool(reasons), list(dict.fromkeys(reasons))


def render_status_badge(status: str) -> str:
    status = str(status).upper()
    if status in {"GREEN", "AMBER", "RED"}:
        return f"[{status}]"
    return status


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


st.title("Medical Device Screen OCR Capture System")
st.caption(
    "Capture device screens, extract readings with OCR, validate safety, and queue records locally for offline-first sync."
)

with st.sidebar:
    st.header("Demo Checklist")
    st.markdown(
        """
        - Upload image or camera capture
        - OCR text extraction
        - Confidence, blur, and glare checks
        - Structured health data
        - GREEN / AMBER / RED classification
        - Retake or manual entry fallback
        - Local SQLite offline queue
        - Mock sync when internet is available
        """
    )
    st.divider()
    st.warning(
        "Safety rule: low confidence, blur, glare, invalid values, or empty readings are blocked from automatic save."
    )


main_col, help_col = st.columns([2, 1])

with main_col:
    st.subheader("1. Capture or Upload Device Screen")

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
    st.subheader("Supported Examples")
    st.markdown(
        """
        **BP Monitor**  
        `120 / 80 Pulse 72`

        **Pulse Oximeter**  
        `SpO2 98 PR 76`

        **Thermometer**  
        `37.2 C`

        **Glucometer**  
        `126 mg/dL`

        **Weight Scale**  
        `68.5 kg`
        """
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
    st.subheader("2. OCR + Validation Result")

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

    if ocr_result.get("message"):
        st.warning(ocr_result["message"])

    st.markdown("**Extracted OCR Text**")
    st.code(ocr_result.get("text", ""), language="text")

    left, right = st.columns(2)
    with left:
        st.markdown("**Structured Data**")
        st.json(parsed_data)

    with right:
        st.markdown("**Consolidated Report**")
        st.json(report)

    if observations:
        st.markdown("**Observations**")
        for obs in observations:
            st.write(
                f"{render_status_badge(obs['status'])} - **{obs['parameter']}**: {obs['value']}"
            )

    if block_save:
        st.error(
            "Automatic save is blocked. Retake the image or enter the reading manually."
        )
        st.write("**Block Reasons:**")
        for reason in block_reasons:
            st.write(f"- {reason}")

        with st.form("manual_entry_form"):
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
    else:
        st.success("Reading passed OCR quality and plausibility checks. Safe to save locally.")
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
        st.download_button(
            "Download Latest Report PDF",
            data=report_to_pdf_bytes(report),
            file_name="medical_ocr_report.pdf",
            mime="application/pdf",
        )


st.divider()
st.subheader("3. Local Records / Offline Sync Queue")

records = get_all_records()

if not records:
    st.info("No local records saved yet.")
else:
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
    st.dataframe(df, use_container_width=True)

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
