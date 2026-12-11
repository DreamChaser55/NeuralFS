import sys
from pathlib import Path

import requests


ROOT_DIR = Path(__file__).resolve().parents[2]
API_KEY_PATH = ROOT_DIR / "API_keys" / "Inworld_API_key.txt"
OUTPUT_PATH = ROOT_DIR / "Documentation" / "Inworld TTS" / "voices.txt"

if not __package__:
    sys.path.insert(0, str(ROOT_DIR))

from common.utils import atomic_write


def fetch_voices():
    try:
        api_key = API_KEY_PATH.read_text(encoding="utf-8").strip()
    except (OSError, UnicodeError) as exc:
        print(f"Could not read the Inworld key file at {API_KEY_PATH}. {type(exc).__name__}.")
        return False
    if not api_key:
        print("The Inworld API key file is empty.")
        return False

    url = "https://api.inworld.ai/voices/v1/voices?languages=EN_US"
    print("Fetching voices from Inworld API...")
    try:
        response = requests.get(url, headers={"Authorization": f"Basic {api_key}"}, timeout=30)
        response.raise_for_status()
        data = response.json()
    except (requests.exceptions.RequestException, ValueError) as exc:
        print(f"Could not fetch the Inworld voice list. {exc}")
        return False

    voices = data.get("voices") if isinstance(data, dict) else None
    lines = []
    for voice in voices if isinstance(voices, list) else ():
        if not isinstance(voice, dict):
            continue
        voice_id = voice.get("voiceId")
        if not isinstance(voice_id, str) or not voice_id.strip() or len(voice_id.splitlines()) != 1:
            continue

        description = voice.get("description")
        if not isinstance(description, str) or not description.strip():
            display_name = voice.get("displayName")
            description = display_name if isinstance(display_name, str) else ""
            tags = voice.get("tags")
            valid_tags = [tag for tag in tags if isinstance(tag, str) and tag.strip()] if isinstance(tags, list) else []
            if valid_tags:
                description = f"{description} ({', '.join(valid_tags)})"
        lines.append(f"{voice_id.strip()} -- {' '.join(description.split())}")

    if not lines:
        print("The Inworld response contained no usable voices.")
        return False

    try:
        atomic_write(OUTPUT_PATH, "\n".join(lines) + "\n")
    except OSError as exc:
        print(f"Could not save the Inworld voice list. {exc}")
        return False
    print(f"Saved {len(lines)} voices to {OUTPUT_PATH}.")
    return True


if __name__ == "__main__":
    raise SystemExit(0 if fetch_voices() else 1)
