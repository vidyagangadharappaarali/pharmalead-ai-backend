import csv
import io
from typing import Any, Dict, List, Tuple

REQUIRED_CSV_COLUMNS = {"contact_name", "organization_name"}


def parse_leads_csv(raw_bytes: bytes) -> Tuple[List[Dict[str, Any]], List[str]]:
    errors: List[str] = []
    rows: List[Dict[str, Any]] = []
    try:
        text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        return [], ["CSV file must be valid UTF-8 encoded text."]

    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        return [], ["CSV file has no header row."]

    normalized_headers = {h.strip().lower() for h in reader.fieldnames if h}
    missing = REQUIRED_CSV_COLUMNS - normalized_headers
    if missing:
        return [], [f"Missing required CSV columns: {', '.join(sorted(missing))}"]

    for idx, raw_row in enumerate(reader, start=2):
        row = {k.strip().lower(): (v.strip() if isinstance(v, str) else v) for k, v in raw_row.items() if k}
        if not row.get("contact_name") or not row.get("organization_name"):
            errors.append(f"Row {idx}: contact_name and organization_name are required.")
            continue
        rows.append(row)
    return rows, errors
