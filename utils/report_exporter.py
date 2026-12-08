import json
import pandas as pd
from typing import Dict, Any


def export_audit_json(audit_result: Dict[str, Any]) -> str:
    """Serializes the complete audit report dictionary to formatted JSON."""
    return json.dumps(audit_result, indent=2, ensure_ascii=False)


def export_turns_csv(audit_result: Dict[str, Any]) -> str:
    """Converts per-turn audit analysis into a CSV string."""
    turns = audit_result.get("turn_analysis", [])
    if not turns:
        return ""
    df = pd.DataFrame(turns)
    return df.to_csv(index=False)