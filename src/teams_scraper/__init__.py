"""Selenium reader for students on academic Microsoft Teams.

The browser is Selenium. The reading code does not own the database.
Pass any object with the same methods as SqliteAlmacen to run(store=...).
"""

from .config import load_config
from .errors import TeamsScraperError
from .paths import set_data_dir
from .runner import run
from .storage import Almacen, MemoryAlmacen, SqliteAlmacen

__version__ = "1.0.0"
__all__ = [
    "Almacen",
    "MemoryAlmacen",
    "SqliteAlmacen",
    "TeamsScraperError",
    "connect",
    "list_files",
    "list_tasks",
    "run",
]

def connect(data_dir=None, store=None):
    """Open the SQLite file in the data folder, or return the store you passed."""
    if store is not None:
        return store
    if data_dir is not None:
        set_data_dir(data_dir)
    load_config(required=True)
    return SqliteAlmacen()

def list_tasks(store=None, tab=None):
    """Return stored assignments. tab is Upcoming, Past due, Completed, or Grades."""
    own = store is None
    store = connect(store=store)
    try:
        return store.list_tasks(tab=tab)
    finally:
        if own:
            store.close()

def list_files(store=None):
    """Return stored files."""
    own = store is None
    store = connect(store=store)
    try:
        return store.list_files()
    finally:
        if own:
            store.close()
