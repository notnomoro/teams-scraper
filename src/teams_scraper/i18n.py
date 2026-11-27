import json
from functools import lru_cache
from pathlib import Path

_language = "en"

def available_languages():
    folder = Path(__file__).resolve().parent / "locales"
    names = [path.stem for path in folder.glob("*.json")]
    return tuple(sorted(names, key=lambda name: (name != "en", name)))

def set_language(language):
    global _language
    name = (language or "en").strip().lower().replace("_", "-")
    short = name.split("-")[0] or "en"
    _language = short if short in available_languages() else "en"

def get_language():
    return _language

@lru_cache(maxsize=4)
def _catalog(language):
    path = Path(__file__).resolve().parent / "locales" / f"{language}.json"
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))

def text(key, **kwargs):
    template = _catalog(_language).get(key)
    if template is None:
        template = _catalog("en").get(key, key)
    if not kwargs:
        return template
    return template.format(**kwargs)
