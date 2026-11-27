import os
from pathlib import Path

_data_dir = None

def set_data_dir(path):
    global _data_dir
    _data_dir = Path(path).expanduser().resolve()

def data_dir():
    if _data_dir is not None:
        return _data_dir
    env = os.environ.get("TEAMS_SCRAPER_HOME")
    if env:
        return Path(env).expanduser().resolve()
    return (Path.cwd() / "datos").resolve()

def workspace_root():
    return data_dir().parent
