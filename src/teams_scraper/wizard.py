import os
import re
import shutil
import sys

from .console import (
    BLANCO,
    BRILLO_AMARILLO,
    BRILLO_CIAN,
    BRILLO_MAGENTA,
    BRILLO_VERDE,
    CIAN,
    DIM,
    NEGRITA,
    RESET,
    activar_colores_windows,
)
from .i18n import text

_ANSI = re.compile(r"\033\[[0-9;?]*[A-Za-z]")


def visible_len(value):
    return len(_ANSI.sub("", value or ""))


def clip(value, width):
    plain = _ANSI.sub("", value or "")
    if len(plain) <= width:
        return value
    if _ANSI.search(value or ""):
        return value
    if width <= 1:
        return ""
    return value[: width - 1] + "…"


def read_key():
    if os.name == "nt":
        return _read_key_windows()
    return _read_key_unix()


def _plain_key(ch):
    if ch in ("\r", "\n"):
        return "enter"
    if ch in ("\b", "\x7f", "\x08"):
        return "backspace"
    if ch == "\x03":
        raise KeyboardInterrupt
    return ch


def _ansi_key(seq):
    if seq in ("[A", "OA"):
        return "up"
    if seq in ("[B", "OB"):
        return "down"
    if seq in ("[C", "OC"):
        return "right"
    if seq in ("[D", "OD"):
        return "left"
    return ""


def _read_key_windows():
    import msvcrt

    ch = msvcrt.getwch()
    if ch in ("\x00", "\xe0"):
        code = msvcrt.getwch()
        return {"H": "up", "P": "down", "K": "left", "M": "right"}.get(code, "")
    if ch == "\x1b":
        seq = ""
        while msvcrt.kbhit():
            seq += msvcrt.getwch()
        return _ansi_key(seq)
    return _plain_key(ch)


def _read_key_unix():
    import select
    import termios
    import tty

    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)
    try:
        tty.setraw(fd)
        ch = sys.stdin.read(1)
        if ch == "\x1b":
            seq = ""
            while select.select([sys.stdin], [], [], 0.03)[0]:
                seq += sys.stdin.read(1)
            return _ansi_key(seq)
        return _plain_key(ch)
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)


def _as_option(option):
    if isinstance(option, dict):
        return option.get("icon") or "", option.get("label") or "", option.get("detail") or ""
    if isinstance(option, tuple):
        if len(option) >= 3:
            return option[0], option[1], option[2]
        if len(option) == 2:
            return "", option[0], option[1]
    return "", str(option), ""


def render(title, rows, hint):
    columns = shutil.get_terminal_size((100, 30)).columns
    width = min(92, max(56, columns - 4))
    inner = width - 2
    shown_title = clip(title, inner - 4)
    fill = "─" * max(0, inner - 3 - visible_len(shown_title))
    top = f"{BRILLO_CIAN}╭─ {RESET}{NEGRITA}{BLANCO}{shown_title}{RESET}{BRILLO_CIAN} {fill}╮{RESET}"
    body = [f"{BRILLO_CIAN}│{RESET}{' ' * inner}{BRILLO_CIAN}│{RESET}"]
    for row in rows:
        shown = row if _ANSI.search(row or "") else clip(row, inner - 2)
        gap = max(0, inner - 2 - visible_len(shown))
        body.append(f"{BRILLO_CIAN}│{RESET} {shown}{' ' * gap} {BRILLO_CIAN}│{RESET}")
    body.append(f"{BRILLO_CIAN}│{RESET}{' ' * inner}{BRILLO_CIAN}│{RESET}")
    bottom = f"{BRILLO_CIAN}╰{'─' * inner}╯{RESET}"
    legend = hint if _ANSI.search(hint or "") else f"{BRILLO_AMARILLO}{hint}{RESET}"
    return "\n".join([top, *body, bottom, "", legend])


def _window_start(count, cursor, limit):
    if count <= limit:
        return 0
    start = cursor - limit // 2
    return max(0, min(start, count - limit))


def _paint_option(option, hot, chosen, many):
    icon, label, detail = _as_option(option)
    label = clip(label, 58)
    if many:
        box = f"{BRILLO_VERDE}{NEGRITA}[x]{RESET}" if chosen else f"{DIM}[ ]{RESET}"
    else:
        box = f"{BRILLO_MAGENTA}{NEGRITA}(•){RESET}" if hot else f"{DIM}( ){RESET}"
    arrow = f"{BRILLO_AMARILLO}{NEGRITA}❯{RESET}" if hot else " "
    if chosen and many:
        shown = f"{BRILLO_VERDE}{NEGRITA}{label}{RESET}"
    elif hot:
        shown = f"{BLANCO}{NEGRITA}{label}{RESET}"
    else:
        shown = label
    icon_bit = f"{BRILLO_CIAN}{icon}{RESET} " if icon else ""
    rows = [f" {arrow} {box}  {icon_bit}{shown}"]
    if detail:
        detail_text = detail if _ANSI.search(detail) else f"{DIM}{detail}{RESET}"
        rows.append(f"        {detail_text}")
    return rows


def choose_one(title, intro, options, index=0, hint="", read=None, write=None):
    read = read or read_key
    write = write or _paint
    cursor = max(0, min(index, len(options) - 1)) if options else 0
    detailed = any(_as_option(option)[2] for option in options)
    while True:
        rows = list(intro)
        if rows:
            rows.append("")
        room = shutil.get_terminal_size((100, 30)).lines - len(intro) - 10
        limit = max(3, room // (2 if detailed else 1))
        start = _window_start(len(options), cursor, limit)
        if start > 0:
            rows.append(f"{DIM}  ···{RESET}")
        for offset, option in enumerate(options[start : start + limit]):
            position = start + offset
            rows.extend(_paint_option(option, position == cursor, position == cursor, False))
        if start + limit < len(options):
            rows.append(f"{DIM}  ···{RESET}")
        write(render(title, rows, hint))
        key = read()
        if not options:
            return 0
        if key in ("up", "k"):
            cursor = (cursor - 1) % len(options)
        elif key in ("down", "j"):
            cursor = (cursor + 1) % len(options)
        elif key in ("enter", " "):
            return cursor


def choose_many(title, intro, options, selected, hint="", read=None, write=None):
    read = read or read_key
    write = write or _paint
    flags = [bool(item) for item in selected]
    if len(flags) < len(options):
        flags.extend([False] * (len(options) - len(flags)))
    cursor = 0
    detailed = any(_as_option(option)[2] for option in options)
    while True:
        rows = list(intro)
        if rows:
            rows.append("")
        marked = sum(1 for flag in flags if flag)
        rows.append(
            f"{BRILLO_AMARILLO}{NEGRITA}{text('ui.selected', count=marked, total=len(options))}{RESET}"
        )
        rows.append("")
        room = shutil.get_terminal_size((100, 30)).lines - len(intro) - 12
        limit = max(3, room // (2 if detailed else 1))
        start = _window_start(len(options), cursor, limit)
        if start > 0:
            rows.append(f"{DIM}  ···{RESET}")
        for offset, option in enumerate(options[start : start + limit]):
            position = start + offset
            rows.extend(_paint_option(option, position == cursor, flags[position], True))
        if start + limit < len(options):
            rows.append(f"{DIM}  ···{RESET}")
        write(render(title, rows, hint))
        key = read()
        if not options:
            return []
        if key in ("up", "k"):
            cursor = (cursor - 1) % len(options)
        elif key in ("down", "j"):
            cursor = (cursor + 1) % len(options)
        elif key == " ":
            flags[cursor] = not flags[cursor]
        elif key in ("a", "A"):
            turn_on = not all(flags)
            flags = [turn_on] * len(options)
        elif key == "enter":
            return flags[: len(options)]


def ask_text(title, intro, default="", hint="", read=None, write=None):
    read = read or read_key
    write = write or _paint
    buffer = default or ""
    while True:
        caret = f"{buffer}{CIAN}▌{RESET}"
        rows = [*intro, "", f"  {CIAN}>{RESET} {NEGRITA}{caret}{RESET}", ""]
        write(render(title, rows, hint))
        key = read()
        if key == "enter":
            return buffer.strip()
        if key == "backspace":
            buffer = buffer[:-1]
        elif isinstance(key, str) and len(key) == 1 and key.isprintable():
            buffer += key


def _paint(frame):
    sys.stdout.write("\033[H\033[2J" + frame + "\n")
    sys.stdout.flush()


class Screen:
    """Full-screen prompts. The normal terminal comes back when this closes."""

    def __enter__(self):
        activar_colores_windows()
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stdout.write("\033[?1049h\033[?25l\033[?7l")
        sys.stdout.flush()
        self._paused = False
        return self

    def __exit__(self, exc_type, exc, tb):
        if not self._paused:
            self._leave()
        return False

    def pause(self):
        self._leave()
        self._paused = True

    def resume(self):
        sys.stdout.write("\033[?1049h\033[?25l\033[?7l")
        sys.stdout.flush()
        self._paused = False

    def _leave(self):
        sys.stdout.write("\033[?7h\033[?25h\033[?1049l")
        sys.stdout.flush()

    def choose_one(self, title, intro, options, index=0, hint=""):
        return choose_one(title, intro, options, index=index, hint=hint)

    def choose_many(self, title, intro, options, selected, hint=""):
        return choose_many(title, intro, options, selected, hint=hint)

    def ask(self, title, intro, default="", hint=""):
        return ask_text(title, intro, default=default, hint=hint)
