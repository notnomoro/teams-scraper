import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
ENV = {**os.environ, "PYTHONPATH": str(SRC)}


def run_cli(args, home, stdin=""):
    env = {**ENV, "TEAMS_SCRAPER_HOME": str(home)}
    return subprocess.run(
        [sys.executable, "-m", "teams_scraper", *args],
        cwd=home,
        env=env,
        input=stdin,
        text=True,
        capture_output=True,
        check=False,
    )


def test_help_has_no_personal_data(tmp_path):
    result = run_cli(["--help"], tmp_path)
    assert result.returncode == 0
    output = result.stdout + result.stderr
    lowered = output.casefold()
    for forbidden in ("sofia", "margarita", "gabriela", "etica", "manriquez", "gallardo"):
        assert forbidden not in lowered
    assert "teams-scraper" in lowered
    assert "upcoming" in lowered
    assert "selenium" in lowered
    assert "student" in lowered
    assert "academic" in lowered


def test_missing_config_keeps_the_code_in_spanish(tmp_path):
    result = run_cli(["upcoming", "--lang", "es"], tmp_path)
    assert result.returncode == 1
    output = result.stdout + result.stderr
    assert "config.missing" in output
    assert "teams-scraper init" in output
    assert "Todavía no hay configuración" in output


def test_memory_store_receives_a_task_without_sqlite(tmp_path):
    sys.path.insert(0, str(SRC))
    from teams_scraper import Almacen, MemoryAlmacen
    from teams_scraper.storage.sqlite_ops import CAMPOS_AUDITABLES_TAREA

    class Toy(Almacen):
        def __init__(self):
            self.tasks = []

        def save_task(self, task, tab, run_id=None, clear_reread=False):
            self.tasks.append((tab, task["titulo"]))

    toy = Toy()
    toy.save_task({"id_en_html": "abc", "titulo": "Essay"}, tab="Upcoming")
    assert toy.tasks == [("Upcoming", "Essay")]

    memory = MemoryAlmacen()
    memory.save_task(
        {"id_en_html": "abc", "titulo": "Essay", "materia": "History"},
        tab="Upcoming",
    )
    assert memory.list_tasks()[0]["titulo"] == "Essay"
    assert not list(tmp_path.glob("*.db"))
    assert "pestana_vista" in CAMPOS_AUDITABLES_TAREA
    assert all(not field.startswith(" ") for field in CAMPOS_AUDITABLES_TAREA)


def test_init_then_change_only_the_language(tmp_path):
    browser = tmp_path / "chrome.exe"
    browser.write_bytes(b"")
    first = "\n".join(
        [
            "",
            str(browser),
            "hist",
            "History 101",
            "A. Example",
            "",
            "Study group",
            "",
            "",
            "y",
        ]
    )
    created = run_cli(["init"], tmp_path, stdin=first + "\n")
    assert created.returncode == 0, created.stdout + created.stderr
    assert "sign in" in created.stdout.casefold()
    assert "extension" in created.stdout.casefold()
    config_path = tmp_path / "config.json"
    config = json.loads(config_path.read_text(encoding="utf-8"))
    assert config["language"] == "en"
    assert config["subjects"][0]["shortcut"] == "hist"
    assert config["chats"] == ["Study group"]
    assert config["browser"]["executable"] == str(browser)
    assert config["browser"]["profile"] == "perfil"
    assert Path(config["browser"]["executable"]).is_file()

    second = run_cli(["init"], tmp_path, stdin="language\nes\n")
    assert second.returncode == 0, second.stdout + second.stderr
    again = json.loads(config_path.read_text(encoding="utf-8"))
    assert again["language"] == "es"
    assert again["subjects"] == config["subjects"]
    assert again["chats"] == config["chats"]
    assert again["browser"]["executable"] == config["browser"]["executable"]


def test_init_keeps_a_bundled_librewolf_profile(tmp_path):
    exe = tmp_path / "librewolf" / "LibreWolf" / "librewolf.exe"
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"")
    (tmp_path / "librewolf" / "Profiles" / "Default").mkdir(parents=True)
    answers = "\n".join(
        [
            "english",
            str(exe),
            "hist",
            "History 101",
            "A. Example",
            "",
            "Study group",
            "",
            "",
            "n",
        ]
    )
    created = run_cli(["init"], tmp_path, stdin=answers + "\n")
    assert created.returncode == 0, created.stdout + created.stderr
    config = json.loads((tmp_path / "config.json").read_text(encoding="utf-8"))
    assert config["language"] == "en"
    assert config["download_files"] is False
    assert config["browser"]["engine"] == "firefox"
    assert config["browser"]["profile"] == "librewolf/Profiles/Default"


def test_sqlite_round_trip_uses_the_audit_field(tmp_path):
    sys.path.insert(0, str(SRC))
    from teams_scraper.paths import set_data_dir
    from teams_scraper.storage.sqlite_store import SqliteAlmacen

    set_data_dir(tmp_path)
    store = SqliteAlmacen(tmp_path / "teams.db")
    store.save_task(
        {"id_en_html": "task-1", "titulo": "Essay", "materia": "History"},
        tab="Upcoming",
    )
    store.save_task(
        {"id_en_html": "task-1", "titulo": "Essay", "materia": "History"},
        tab="Completed",
    )
    rows = store.list_tasks()
    assert rows[0]["pestana_vista"] == "Completed"
    changes = store._cx.execute(
        "SELECT campo FROM historial_cambios WHERE entidad_id = ?",
        ("task-1",),
    ).fetchall()
    assert any(row["campo"] == "pestana_vista" for row in changes)

    store.save_task(
        {
            "id_en_html": "task-1",
            "titulo": "Essay",
            "materia": "History",
            "docente": "A. Example",
            "detalle": {"varios_envios": "si", "instrucciones": "Read chapter 1"},
        },
        tab="Upcoming",
    )
    store.save_task(
        {"id_en_html": "task-1", "titulo": "Essay", "materia": "History", "docente": "desconocido"},
        tab="Completed",
    )
    kept = store.list_tasks()[0]
    assert kept["docente"] == "A. Example"
    assert kept["permite_varios_envios"] == "si"
    assert kept["instrucciones"] == "Read chapter 1"
    assert kept["pestana_vista"] == "Completed"
    store.close()


def test_browser_store_and_language_are_replaceable(tmp_path):
    sys.path.insert(0, str(SRC))
    from teams_scraper.browser import PRESETS, _engine_for, _fallo_de_arranque, obtener_config_navegador
    from teams_scraper.errors import TeamsScraperError
    from teams_scraper.i18n import available_languages, get_language, set_language, text
    from teams_scraper.paths import set_data_dir
    from teams_scraper.storage import Almacen

    chrome = next(item for item in PRESETS if item[0] == "chrome")
    assert chrome[2] == "chromium"
    assert "en" in available_languages()
    assert "es" in available_languages()
    assert _engine_for("chrome.exe") == "chromium"
    assert _engine_for("librewolf.exe") == "firefox"

    class Other(Almacen):
        def save_task(self, task, tab, run_id=None, clear_reread=False):
            return "saved"

    assert Other().save_task({"id_en_html": "1"}, tab="Upcoming") == "saved"

    set_data_dir(tmp_path)
    missing = tmp_path / "missing-chrome.exe"
    (tmp_path / "config.json").write_text(
        json.dumps({"browser": {"id": "custom", "executable": str(missing), "engine": "chromium"}}),
        encoding="utf-8",
    )
    try:
        obtener_config_navegador()
        raise AssertionError("a missing executable should fail")
    except TeamsScraperError as error:
        assert error.code == "browser.not_found"

    locked = _fallo_de_arranque(RuntimeError("user data directory is already in use"), "Chrome")
    firefox = _fallo_de_arranque(RuntimeError("Firefox is already running, but is not responding"), "Firefox")
    other = _fallo_de_arranque(RuntimeError("chrome crashed"), "Chrome")
    assert locked.code == "browser.profile_locked"
    assert firefox.code == "browser.profile_locked"
    assert other.code == "browser.start_failed"

    present = tmp_path / "zen.exe"
    present.write_bytes(b"")
    (tmp_path / "config.json").write_text(
        json.dumps({"browser": {"executable": str(present)}}),
        encoding="utf-8",
    )
    cfg = obtener_config_navegador()
    assert cfg["motor"] == "firefox"
    assert cfg["perfil"].name == "perfil"

    set_language("es")
    spanish = text("help.description")
    set_language("zz")
    assert get_language() == "en"
    english = text("help.description")
    assert "Selenium" in spanish
    assert "Selenium" in english
    assert spanish != english
    set_language("es")
    (tmp_path / "config.json").write_text(
        json.dumps({"browser": {"executable": str(tmp_path / "missing-chrome.exe")}}),
        encoding="utf-8",
    )
    try:
        obtener_config_navegador()
        raise AssertionError("a missing executable should fail")
    except TeamsScraperError as error:
        assert error.code == "browser.not_found"
        assert "Browser not found" not in str(error)
    set_language("en")


def test_locale_files_have_the_same_keys():
    folder = SRC / "teams_scraper" / "locales"
    catalogs = {
        path.stem: json.loads(path.read_text(encoding="utf-8"))
        for path in folder.glob("*.json")
    }
    assert "es" in catalogs
    assert set(catalogs["es"]) == set(catalogs["en"])


def test_custom_store_is_used_without_sqlite_or_a_browser(tmp_path):
    sys.path.insert(0, str(SRC))
    from teams_scraper import Almacen, run
    from teams_scraper.channels import registrar_canales_equipo
    from teams_scraper.console import alertar_y_esperar_usuario, set_interactive
    from teams_scraper.errors import TeamsScraperError
    from teams_scraper.i18n import set_language, text
    from teams_scraper.paths import set_data_dir

    class Toy(Almacen):
        def __init__(self):
            self.channels = []
            self.synced = False

        def save_team_channel(self, record, run_id=None):
            self.channels.append((run_id, record["nombre"]))
            return True

        def sync_catalog(self):
            self.synced = True
            return 0, 0

    toy = Toy()
    registrar_canales_equipo(
        None,
        "History",
        toy,
        ejecucion_id=4,
        canales=[{"nombre": "General", "oculto": False}],
    )
    assert toy.channels == [(4, "General")]

    browser = tmp_path / "chrome.exe"
    browser.write_bytes(b"")
    set_data_dir(tmp_path)
    (tmp_path / "config.json").write_text(
        json.dumps({
            "language": "en",
            "browser": {
                "id": "chrome",
                "label": "Chrome",
                "engine": "chromium",
                "executable": str(browser),
                "profile": "perfil",
            },
            "subjects": [],
            "chats": [],
        }),
        encoding="utf-8",
    )
    run("sync", store=toy, interactive=False)
    assert toy.synced
    assert not list(tmp_path.glob("*.db"))

    set_interactive(False)
    set_language("es")
    try:
        alertar_y_esperar_usuario(text("auth.login_page"))
        raise AssertionError("code should raise instead of waiting")
    except TeamsScraperError as error:
        assert error.code == "auth.login_required"
    set_language("en")
    try:
        alertar_y_esperar_usuario(text("channels.sharepoint_shared"), code="teams.sharepoint_unavailable")
        raise AssertionError("code should raise instead of waiting")
    except TeamsScraperError as error:
        assert error.code == "teams.sharepoint_unavailable"
        english = str(error)
    set_language("es")
    try:
        alertar_y_esperar_usuario(text("channels.sharepoint_shared"), code="teams.sharepoint_unavailable")
        raise AssertionError("code should raise instead of waiting")
    except TeamsScraperError as error:
        assert error.code == "teams.sharepoint_unavailable"
        assert str(error) != english
    set_language("en")
    set_interactive(None)


def test_partial_read_keeps_a_longer_stored_value():
    sys.path.insert(0, str(SRC))
    from teams_scraper.storage.sqlite_ops import _conservar_si_vacio

    assert _conservar_si_vacio("100 points", "100 points possible") == "100 points possible"
    assert _conservar_si_vacio("100 points possible", "100 points") == "100 points possible"
    assert _conservar_si_vacio("", "100 points possible") == "100 points possible"
    assert _conservar_si_vacio("50 points", "100 points possible") == "50 points"
    assert _conservar_si_vacio("desconocido", "Karla", "desconocido") == "Karla"


def test_spanish_ui_labels_match_the_teams_buttons():
    sys.path.insert(0, str(SRC))
    from teams_scraper.ui_labels import css_aria, label_match

    selector = css_aria("assignments", "button")
    assert "Assignments" in selector
    assert "Tareas" in selector
    assert label_match("Actividad", "activity")
    assert label_match("Próximas", "upcoming")
    assert label_match("Vencidas", "past_due")
    assert label_match("Completadas", "completed")
    assert label_match("Entregado", "turned_in")
    assert label_match("Equipos", "teams")
    assert not label_match("General", "assignments")


def test_unknown_command_suggests_the_close_one(tmp_path):
    result = run_cli(["upcomng"], tmp_path)
    output = result.stdout + result.stderr
    assert result.returncode == 2
    assert "upcoming" in output.casefold()


def test_help_uses_the_configured_language(tmp_path):
    (tmp_path / "config.json").write_text(
        json.dumps({"language": "es", "browser": {"executable": "browser.exe"}}),
        encoding="utf-8",
    )
    result = run_cli(["--help"], tmp_path)
    output = result.stdout + result.stderr
    assert result.returncode == 0
    assert "Uso" in output
    assert "Comandos" in output
    assert "Opciones" in output
    assert "Ejemplos" in output
    assert "--subject" in output
    assert "upcoming" in output


def test_config_can_clear_a_teacher_and_revert(tmp_path):
    browser = tmp_path / "chrome.exe"
    browser.write_bytes(b"")
    first = "\n".join(["", str(browser), "hist", "History 101", "A. Example", "", "", "", "y"])
    created = run_cli(["init"], tmp_path, stdin=first + "\n")
    assert created.returncode == 0, created.stdout + created.stderr
    edited = run_cli(["config"], tmp_path, stdin="subject\n1\nclear-teacher\ndone\n")
    assert edited.returncode == 0, edited.stdout + edited.stderr
    config = json.loads((tmp_path / "config.json").read_text(encoding="utf-8"))
    assert config["subjects"][0]["teacher"] == ""
    assert config["subjects"][0]["shortcut"] == "hist"
    restored = run_cli(["revert"], tmp_path)
    assert restored.returncode == 0, restored.stdout + restored.stderr
    again = json.loads((tmp_path / "config.json").read_text(encoding="utf-8"))
    assert again["subjects"][0]["teacher"] == "A. Example"


def test_class_checklist_uses_boxes_and_enter():
    sys.path.insert(0, str(SRC))
    from teams_scraper.init_cmd import suggest_shortcut
    from teams_scraper.wizard import ask_text, choose_many, choose_one

    frames = []
    keys = iter([" ", "down", " ", "enter"])
    picked = choose_many(
        "Classes",
        ["Which classes should be read?"],
        ["History 101", "Algebra"],
        [False, False],
        hint="space",
        read=lambda: next(keys),
        write=frames.append,
    )
    assert picked == [True, True]
    drawn = "\n".join(frames)
    assert "[x]" in drawn
    assert "[ ]" in drawn
    assert "History 101" in drawn

    language_keys = iter(["down", "enter"])
    one = choose_one(
        "Language",
        [],
        ["English", "Español"],
        index=0,
        read=lambda: next(language_keys),
        write=lambda frame: None,
    )
    assert one == 1
    assert suggest_shortcut("History 101") == "h1"
    assert suggest_shortcut("Algebra") == "algebra"

    frames = []
    chat_keys = iter([" ", "enter"])
    marked = choose_many(
        "Chats",
        ["Mark the conversations this tool may open."],
        [("💬", "Study group", "conversation you can read later")],
        [False],
        hint="space",
        read=lambda: next(chat_keys),
        write=frames.append,
    )
    assert marked == [True]
    chat_drawn = "\n".join(frames)
    assert "Study group" in chat_drawn
    assert "conversation you can read later" in chat_drawn
    assert "[x]" in chat_drawn
    assert "\033[" in chat_drawn

    typed = ask_text(
        "Folder",
        ["Data folder"],
        default="datos",
        read=lambda: "enter",
        write=lambda frame: frames.append(frame),
    )
    assert typed == "datos"
    assert "▌" in frames[-1]
