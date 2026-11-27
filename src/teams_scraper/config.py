import json

from .errors import TeamsScraperError
from .i18n import text
from .paths import data_dir

def config_path():
    return data_dir() / "config.json"

def load_config(required=True):
    path = config_path()
    if not path.is_file():
        if required:
            raise TeamsScraperError("config.missing", text("config.missing"))
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise TeamsScraperError("config.invalid", text("config.invalid"), error) from error
    if not isinstance(data, dict) or "browser" not in data:
        raise TeamsScraperError("config.invalid", text("config.invalid"))
    return data

def previous_config_path():
    return data_dir() / "config.prev.json"


def save_config(data):
    path = config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    if path.is_file():
        current = path.read_text(encoding="utf-8")
        if current != payload:
            previous_config_path().write_text(current, encoding="utf-8")
    path.write_text(payload, encoding="utf-8")
    return path


def restore_config():
    """Swap the current config with the previous one. A second call puts the edit back."""
    previous = previous_config_path()
    path = config_path()
    if not previous.is_file():
        return None
    current = path.read_text(encoding="utf-8") if path.is_file() else ""
    restored = previous.read_text(encoding="utf-8")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(restored, encoding="utf-8")
    if current:
        previous.write_text(current, encoding="utf-8")
    else:
        previous.unlink()
    data = json.loads(restored)
    if not isinstance(data, dict):
        raise TeamsScraperError("config.invalid", text("config.invalid"))
    return data
