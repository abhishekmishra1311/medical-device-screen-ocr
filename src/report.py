from datetime import datetime, timezone
from typing import Dict, List


def generate_report(patient_id: str, device_type: str, observations: List[Dict]) -> Dict:
    summary = {
        "green": 0,
        "amber": 0,
        "red": 0,
    }

    for obs in observations:
        status = str(obs.get("status", "")).lower()
        if status in summary:
            summary[status] += 1

    return {
        "patientId": patient_id,
        "deviceType": device_type,
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "observations": observations,
        "summary": summary,
    }
