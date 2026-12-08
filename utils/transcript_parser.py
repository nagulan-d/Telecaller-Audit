import re
from dataclasses import dataclass
from typing import List


@dataclass
class DialogueTurn:
    turn_id: int
    speaker: str  # "Agent" | "Customer" | "Unknown"
    text: str


AGENT_PREFIXES = ("agent", "telecaller", "rep", "representative", "advisor", "exec", "executive")
CUSTOMER_PREFIXES = ("customer", "client", "caller", "user", "prospect", "lead")


def _normalize_speaker(raw_label: str) -> str:
    cleaned = raw_label.strip().lower()
    if any(cleaned.startswith(p) for p in AGENT_PREFIXES):
        return "Agent"
    if any(cleaned.startswith(p) for p in CUSTOMER_PREFIXES):
        return "Customer"
    return "Unknown"


def parse_transcript(raw_text: str) -> List[DialogueTurn]:
    """
    Parses a call transcript into structured DialogueTurn objects.
    Supports formats like:
      Agent: Hello...
      [00:12] Customer: Hi...
      Telecaller - Good morning...
    If no speaker labels are found, alternates or treats lines as Unknown.
    """
    turns: List[DialogueTurn] = []
    if not raw_text or not raw_text.strip():
        return turns

    pattern = re.compile(
        r"^(?:\[\d{1,2}:\d{2}(?::\d{2})?\]\s*)?([A-Za-z0-9_ ]{2,25})\s*[:\-]\s*(.+)$"
    )

    turn_counter = 1
    for line in raw_text.splitlines():
        line = line.strip()
        if not line:
            continue

        match = pattern.match(line)
        if match:
            speaker = _normalize_speaker(match.group(1))
            text = match.group(2).strip()
            turns.append(DialogueTurn(turn_id=turn_counter, speaker=speaker, text=text))
            turn_counter += 1
        else:
            # Append continuation line to previous turn if available
            if turns:
                turns[-1].text = f"{turns[-1].text} {line}".strip()
            else:
                turns.append(DialogueTurn(turn_id=turn_counter, speaker="Unknown", text=line))
                turn_counter += 1

    return turns