from typing import Dict

import requests


def is_internet_available() -> bool:
    try:
        requests.get("https://www.google.com", timeout=3)
        return True
    except Exception:
        return False


def sync_record_to_server(record: Dict) -> bool:
    """
    Mock sync for assignment demo.

    In production this function would POST to a backend API, EMR, or FHIR endpoint.
    Keep this mocked so the assignment can run offline without external credentials.
    """
    payload = {
        "patient_id": record.get("patient_id"),
        "device_type": record.get("device_type"),
        "ocr_text": record.get("ocr_text"),
        "confidence": record.get("confidence"),
        "quality_status": record.get("quality_status"),
        "structured_data": record.get("structured_data"),
        "observations": record.get("observations"),
        "report_json": record.get("report_json"),
    }

    # Simulate success. Replace with requests.post(...) for a real backend.
    return bool(payload.get("patient_id"))
