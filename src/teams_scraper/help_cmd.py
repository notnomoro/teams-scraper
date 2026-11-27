from . import __version__
from .console import (
    BLANCO,
    BRILLO_AMARILLO,
    BRILLO_CIAN,
    BRILLO_MAGENTA,
    BRILLO_VERDE,
    DIM,
    NEGRITA,
    RESET,
    activar_colores_windows,
)
from .i18n import text

COMMANDS = (
    ("upcoming", "help.cmd.upcoming"),
    ("past-due", "help.cmd.past_due"),
    ("completed", "help.cmd.completed"),
    ("activity", "help.cmd.activity"),
    ("channels", "help.cmd.channels"),
    ("chats", "help.cmd.chats"),
    ("downloads", "help.cmd.downloads"),
    ("sync", "help.cmd.sync"),
    ("open", "help.cmd.open"),
    ("all", "help.cmd.all"),
    ("init", "help.cmd.init"),
    ("config", "help.cmd.config"),
    ("revert", "help.cmd.revert"),
)

OPTIONS = (
    ("-s, --subject NAME", "help.subject"),
    ("-p, --part LIST", "help.part"),
    ("--chat NAME", "help.chat"),
    ("--limit N", "help.limit"),
    ("--no-detail", "help.no_detail"),
    ("--no-download", "help.no_download"),
    ("--keep-open", "help.keep_open"),
    ("--browser ID|PATH", "help.browser"),
    ("--lang en|es", "help.lang"),
    ("--data DIR", "help.data"),
    ("-h, --help", "help.help_flag"),
    ("--version", "help.version_flag"),
)


def _section(key):
    print(f"{BRILLO_MAGENTA}{NEGRITA}{text(key)}{RESET}")


def _rows(pairs, left_color):
    width = max(len(left) for left, _ in pairs) + 2
    for left, key in pairs:
        print(f"  {left_color}{left.ljust(width)}{RESET}{DIM}{text(key)}{RESET}")


def show_help():
    activar_colores_windows()
    print()
    print(f"{BRILLO_CIAN}{NEGRITA}  {text('banner.name')}{RESET}  {DIM}{__version__}{RESET}")
    print(f"  {BLANCO}{text('help.description')}{RESET}")
    print()
    _section("help.usage_title")
    for line in text("help.usage").splitlines():
        if line.strip():
            print(f"  {BRILLO_VERDE}{line}{RESET}")
    print()
    _section("help.commands_title")
    _rows(COMMANDS, BRILLO_VERDE)
    print()
    _section("help.options_title")
    _rows(OPTIONS, BRILLO_AMARILLO)
    print()
    _section("help.examples_title")
    for line in text("help.examples").splitlines():
        if line.strip():
            print(f"  {BRILLO_CIAN}{line}{RESET}")
    print()
    print(f"{DIM}{text('help.aliases')}{RESET}")
    print()
