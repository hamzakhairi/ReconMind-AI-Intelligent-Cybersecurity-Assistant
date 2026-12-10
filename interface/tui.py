import getpass
import os
import shutil
import signal
import threading
from pathlib import Path

from prompt_toolkit import Application
from prompt_toolkit.completion import Completer, Completion
from prompt_toolkit.document import Document
from prompt_toolkit.filters import Condition, to_filter
from prompt_toolkit.history import InMemoryHistory
from prompt_toolkit.key_binding import KeyBindings
from prompt_toolkit.layout import (
    FloatContainer, Float, FormattedTextControl, HSplit, Layout, Window
)
from prompt_toolkit.layout.dimension import Dimension
from prompt_toolkit.layout.menus import CompletionsMenu
from prompt_toolkit.lexers import Lexer
from prompt_toolkit.mouse_events import MouseEventType
from prompt_toolkit.styles import Style
from prompt_toolkit.widgets import TextArea

from core.processor import process_message
from core.response import get_ai_response, save_tool_result
from core.builtin import handle_builtin_command, COMMANDS
from core import state
from workspace import WORKSPACE

from io import StringIO

from rich.console import Console
from rich.markdown import Markdown
import re
from prompt_toolkit.formatted_text import ANSI, to_formatted_text
import io

import urllib.request
from prompt_toolkit.output import ColorDepth
from PIL import Image


APP_NAME = "ReconMind AI"
APP_VERSION = "v1.0"
ACCENT_CHARS = set("╭╮╰╯│─▄▀█")
MAX_BLOCK_LINES = 500          # lines kept per command block
AUTO_COLLAPSE = True           # collapse finished commands you never toggled
FENCE = re.compile(r"^\s*(`{3,}|~{3,})\s*([^`]*)$")
busy = False
mouse_on = True                # F2 switches this (off = select / copy text)
pending_approval = None        # {"name", "arguments", "tool_call_id"}

bindings = KeyBindings()

# Output is stored as blocks so command output can be collapsed.
#   {"type": "text", "text": str}
#   {"type": "tool", "label", "lines", "expanded", "running", "touched"}
# Blocks are only changed on the UI thread (through call_ui).
blocks = []
header_lines = {}              # line number in the box -> block index
PROTECTED_RE = re.compile(r"(`{3,}|~{3,}).*?(?:\1|\Z)|`[^`\n]+`", re.S)


# ───────────────────────── banner ─────────────────────────

def fit(text, width):
    return text if len(text) <= width else text[: width - 1] + "…"


def build_banner(total_width):
    width = max(64, total_width - 3)
    inner = width - 2
    left_w = inner // 2
    right_w = inner - left_w - 1

    title = f" {APP_NAME} {APP_VERSION} "
    top = "╭─" + title + "─" * (inner - 1 - len(title)) + "╮"
    bottom = "╰" + "─" * inner + "╯"

    workspace = str(WORKSPACE).replace(str(Path.home()), "~")

    left = [
        "",
        f"Welcome back, {getpass.getuser()}!",
        "",
        "▄█████▄",
        "█ ◉ ◉ █",
        "▀█████▀",
        "",
        "Pentest Assistant",
        workspace,
    ]
    right = [
        "Tips for getting started",
        "Type / to see all commands",
        "Click a ▸ / ▾ line (or Ctrl+O) to show / hide command output",
        "F2 = select & copy text mode (mouse off)",
        "Ctrl+X stops a running command",
        "Risky commands ask for approval (Y/N)",
        "Test only systems you are authorized to",
        "",
        "Recent activity",
        "No recent activity",
    ]

    rows = max(len(left), len(right))
    left += [""] * (rows - len(left))
    right += [""] * (rows - len(right))

    lines = [top]
    for l, r in zip(left, right):
        lines.append(
            "│"
            + fit(l, left_w).center(left_w)
            + "│"
            + " "
            + fit(r, right_w - 1).ljust(right_w - 1)
            + "│"
        )
    lines.append(bottom)
    return "\n".join(lines)


# ───────────────────────── colors ─────────────────────────


def unwrap_markdown(text):
    """Remove ```markdown wrappers so their content is rendered."""
    out = []
    outer = None      # fence of the markdown wrapper we are inside
    inner = None      # fence of a normal code block

    for line in text.split("\n"):
        match = FENCE.match(line)
        if match:
            fence = match.group(1)
            lang = match.group(2).strip().lower()
            closes = lambda opened: (
                not lang and fence[0] == opened[0] and len(fence) >= len(opened)
            )

            if inner:
                if closes(inner):
                    inner = None
            elif outer and closes(outer):
                outer = None
                out.append("")
                continue
            elif not outer and lang in ("markdown", "md"):
                outer = fence
                out.append("")
                continue
            else:
                inner = fence

        out.append(line)

    return "\n".join(out)


def render_markdown(text, width):
    """Markdown -> text with ANSI colors (real tables, bold, code, lists...)."""
    buf = StringIO()
    console = Console(
        file=buf,
        force_terminal=True,
        color_system="truecolor",
        width=width,
        legacy_windows=False,
    )
    console.print(Markdown(
        unwrap_markdown(text),
        code_theme="monokai",
        hyperlinks=False,      # prompt_toolkit can't display Rich's clickable links
    ))
    return buf.getvalue().rstrip()

IMAGE_RE = re.compile(
    r"!\[[^\]]*\]\((?P<md>[^)\s]+)[^)]*\)"                                   # ![alt](url)
    r"|(?P<bare>https?://[^\s)\]>]+\.(?:jpe?g|png|gif|webp|bmp)(?:\?[^\s)\]>]*)?)",  # bare url
    re.I,
)


def image_to_ansi(url, max_cols=60, max_rows=24):
    """Download an image and draw it with half-block characters (2 pixels per cell)."""
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=15) as r:
        data = r.read(15_000_000)

    img = Image.open(io.BytesIO(data)).convert("RGB")
    w, h = img.size
    scale = min(max_cols / w, (max_rows * 2) / h)
    new_w = max(1, int(w * scale))
    new_h = max(2, int(h * scale))
    new_h -= new_h % 2                                   # need an even number of pixel rows
    img = img.resize((new_w, new_h), Image.LANCZOS)
    px = img.load()

    lines = []
    for y in range(0, new_h, 2):
        row = []
        for x in range(new_w):
            r1, g1, b1 = px[x, y]                        # top pixel    -> foreground
            r2, g2, b2 = px[x, y + 1]                    # bottom pixel -> background
            row.append(f"\x1b[38;2;{r1};{g1};{b1}m\x1b[48;2;{r2};{g2};{b2}m▀")
        lines.append("".join(row) + "\x1b[0m")
    return "\n".join(lines)


def render_reply(text, width):
    """Render markdown, drawing images, but never inside code fences or inline code."""
    protected = [m.span() for m in PROTECTED_RE.finditer(text)]

    def in_code(pos):
        return any(a <= pos < b for a, b in protected)

    parts, pos = [], 0

    for m in IMAGE_RE.finditer(text):
        if in_code(m.start()):
            continue                                   # keep it as text

        before = text[pos:m.start()].strip()
        if before:
            parts.append(render_markdown(before, width))

        url = m.group("md") or m.group("bare")
        try:
            parts.append(image_to_ansi(url, max_cols=min(width, 60)))
        except Exception as error:
            parts.append(f"[could not load image: {url} ({error})]")
        pos = m.end()

    rest = text[pos:].strip()
    if rest:
        parts.append(render_markdown(rest, width))

    return "\n\n".join(parts)

# def render_markdown(text, width):
#     """Markdown -> text with ANSI colors (real tables, bold, code, lists...)."""
#     buf = StringIO()
#     console = Console(
#         file=buf,
#         force_terminal=True,
#         color_system="truecolor",
#         width=width,
#         legacy_windows=False,
#     )
#     console.print(Markdown(text, code_theme="monokai"))
#     return buf.getvalue().rstrip()

class OutputLexer(Lexer):
    def lex_document(self, document):
        lines = document.lines
        kinds = []
        mode = ""

        for line in lines:
            if line.startswith(("╭", "│", "╰")):
                kind = "box"
            elif line.startswith("─"):
                kind, mode = "class:separator", ""
            elif line.startswith("❯ "):
                kind, mode = "class:user", ""
            elif line.startswith("● "):
                kind = mode = "class:ai"
            elif line.startswith(("▸ ", "▾ ")):
                kind = mode = "class:tool"
            elif line.startswith("  ⎿"):
                kind = mode = "class:result"
            elif line.startswith("▲ "):
                kind = mode = "class:approval"
            elif line.startswith("  Allow?"):
                kind, mode = "class:approval", ""
            elif line.startswith("✔ "):
                kind, mode = "class:ok", ""
            elif line.startswith("✘ "):
                kind, mode = "class:error", ""
            else:
                kind = mode
            kinds.append(kind)

        def get_line(i):
            line, kind = lines[i], kinds[i]

            if kind == "box":
                fragments = []
                for ch in line:
                    st = "class:box" if ch in ACCENT_CHARS else ""
                    if fragments and fragments[-1][0] == st:
                        fragments[-1] = (st, fragments[-1][1] + ch)
                    else:
                        fragments.append((st, ch))
                return fragments

            if "\x1b" in line:                      # line has markdown colors
                frags = []
                for item in to_formatted_text(ANSI(line)):
                    style, text = item[0], item[1]
                    frags.append((f"{kind} {style}".strip(), text))
                return frags

            return [(kind, line)]

        return get_line


# ───────────────────────── slash completer ─────────────────────────

class SlashCompleter(Completer):
    def get_completions(self, document, complete_event):
        text = document.text_before_cursor

        if not text.startswith("/") or " " in text:
            return

        for name, desc in COMMANDS.items():
            if name.startswith(text.lower()):
                yield Completion(
                    name,
                    start_position=-len(text),
                    display_meta=desc
                )


# ───────────────────────── block rendering ─────────────────────────

def tool_text(b):
    arrow = "▾" if b["expanded"] else "▸"
    status = "running…" if b["running"] else f"{len(b['lines'])} lines"
    action = "click to hide" if b["expanded"] else "click to show"

    header = f"{arrow} {b['label']}  ({status} · {action})"
    if not b["expanded"]:
        return header + "\n"

    out = [header]
    for i, line in enumerate(b["lines"]):
        out.append(("  ⎿  " if i == 0 else "     ") + line)
    return "\n".join(out) + "\n"


def render():
    """Build the box text from the blocks and remember where each header is."""
    global header_lines
    header_lines = {}
    parts = []
    line_no = 0

    for i, b in enumerate(blocks):
        if parts and not parts[-1].endswith("\n"):
            parts.append("\n")
            line_no += 1

        if b["type"] == "text":
            text = b["text"]
        else:
            text = tool_text(b)
            header_lines[line_no] = i

        parts.append(text)
        line_no += text.count("\n")

    return "".join(parts)


blocks.append({
    "type": "text",
    "text": build_banner(shutil.get_terminal_size((100, 30)).columns) + "\n\n"
})


# ───────────────────────── widgets ─────────────────────────

output = TextArea(
    text=render(),
    read_only=True,
    scrollbar=True,
    wrap_lines=True,
    focusable=True,
    lexer=OutputLexer()
)

# clicking the output must never steal focus from the input box
output.control.focus_on_click = to_filter(False)

user_input = TextArea(
    height=Dimension(min=1, max=5),
    prompt="❯ ",
    multiline=False,
    history=InMemoryHistory(),
    wrap_lines=True,
    completer=SlashCompleter(),
    complete_while_typing=True
)


def get_hint():
    if busy:
        return [("class:hint-warn", "  Working... · click ▾ to hide output · ctrl+x to stop")]
    if pending_approval:
        return [("class:hint-warn", "  Waiting for your approval · type Y or N")]
    if not mouse_on:
        return [("class:hint-warn", "  Select / copy mode (mouse off) · F2 to turn clicks back on")]
    return [("class:hint", "  / commands · click ▸ to expand · F2 select/copy · ctrl+c exit")]


hint_bar = Window(FormattedTextControl(get_hint), height=1)


# ───────────────────────── thread-safe output ─────────────────────────

def call_ui(fn):
    """Run fn on the UI event loop. Safe from any thread, order preserved."""
    loop = getattr(app, "loop", None)
    if loop:
        loop.call_soon_threadsafe(fn)
    else:
        fn()


def refresh(cursor_line=None):
    text = render()
    if cursor_line is None:
        pos = len(text)                                       # follow the newest output
    else:
        pos = Document(text).translate_row_col_to_index(cursor_line, 0)

    output.buffer.set_document(
        Document(text, cursor_position=pos),
        bypass_readonly=True
    )
    app.invalidate()


def add_output(text, newline=True):
    if newline:
        text += "\n"

    def apply():
        if blocks and blocks[-1]["type"] == "text":
            blocks[-1]["text"] += text
        else:
            blocks.append({"type": "text", "text": text})
        refresh()

    call_ui(apply)


def add_separator(char="─"):
    width = app.output.get_size().columns - 3
    add_output(char * width + "\n")


def stream_output(chunk):
    add_output(chunk, newline=False)


def reset_screen():
    def apply():
        try:
            columns = app.output.get_size().columns
        except Exception:
            columns = shutil.get_terminal_size((100, 30)).columns
        blocks.clear()
        blocks.append({"type": "text", "text": build_banner(columns) + "\n\n"})
        refresh()

    call_ui(apply)


def format_result(result):
    if not isinstance(result, dict):
        return str(result)
    text = result.get("stdout") or result.get("stderr") or result.get("message")
    if text:
        return text
    if result.get("status") == "success":
        return "Done (no output)."
    return str(result)


# ───────────────────────── live command output ─────────────────────────

def on_tool_event(kind, text):
    """Called from the worker thread by run_streaming()."""
    if kind == "start":
        def apply():
            blocks.append({
                "type": "tool",
                "label": f"execute_command({text})",
                "lines": [],
                "expanded": True,      # open while it runs
                "running": True,
                "touched": False,      # becomes True when you click it
            })
            refresh()
    else:
        def apply():
            for b in reversed(blocks):
                if b["type"] == "tool" and b["running"]:
                    if len(b["lines"]) < MAX_BLOCK_LINES:
                        b["lines"].append(text)
                    elif len(b["lines"]) == MAX_BLOCK_LINES:
                        b["lines"].append("… output truncated")
                    break
            refresh()

    call_ui(apply)


state.on_event = on_tool_event


def finish_running_tool():
    """Command ended. Collapse it only if you never toggled it yourself."""
    def apply():
        for b in reversed(blocks):
            if b["type"] == "tool" and b["running"]:
                b["running"] = False
                if AUTO_COLLAPSE and not b["touched"]:
                    b["expanded"] = False
                break
        refresh()

    call_ui(apply)


def show_tool_result(name, arguments, result, max_lines=MAX_BLOCK_LINES):
    # streamed commands already have a block
    if isinstance(result, dict) and result.get("streamed"):
        finish_running_tool()
        add_output("")
        return

    label = arguments.get("command") or ", ".join(
        f"{k}={v}" for k, v in arguments.items()
    )
    lines = format_result(result).rstrip().splitlines() or [""]
    if len(lines) > max_lines:
        extra = len(lines) - max_lines
        lines = lines[:max_lines] + [f"… +{extra} more lines"]

    def apply():
        blocks.append({
            "type": "tool",
            "label": f"{name}({label})",
            "lines": lines,
            "expanded": False,
            "running": False,
            "touched": False,
        })
        refresh()

    call_ui(apply)
    add_output("")


# ───────────────────────── click / keyboard toggle ─────────────────────────

def toggle_block(idx, row=None):
    b = blocks[idx]
    b["expanded"] = not b["expanded"]
    b["touched"] = True
    refresh(cursor_line=row)


_original_mouse_handler = output.control.mouse_handler


def mouse_handler(mouse_event):
    if mouse_event.event_type == MouseEventType.MOUSE_DOWN:
        info = output.window.render_info
        if info is not None:
            # screen row -> (document row, column); works with wrapped lines
            hit = info.visible_line_to_row_col.get(mouse_event.position.y)
            if hit is not None and hit[0] in header_lines:
                toggle_block(header_lines[hit[0]], row=hit[0])
                return None
    return _original_mouse_handler(mouse_event)      # scroll wheel etc.


output.control.mouse_handler = mouse_handler


# ───────────────────────── threads ─────────────────────────

def run_in_thread(fn, *args):
    global busy
    busy = True
    app.invalidate()

    def worker():
        global busy
        try:
            fn(*args)
        except Exception as error:
            add_output(f"✘ Error: {error}\n")
        finally:
            busy = False
            app.invalidate()

    threading.Thread(target=worker, daemon=True).start()


# ───────────────────────── slash commands ─────────────────────────

def handle_slash_command(message):
    if not message.startswith("/"):
        return False

    word = message.split()[0].lower()
    if word not in COMMANDS:
        matches = [c for c in COMMANDS if c.startswith(word)]
        if len(matches) == 1:
            message = matches[0]

    if pending_approval:
        add_output("▲ Answer the approval first (Y/N).\n")
        return True

    handled, reply = handle_builtin_command(message)
    if not handled:
        return False

    command = message.strip().lower()

    if command == "/exit":
        app.exit()
        return True

    if command == "/clear":
        reset_screen()

    if reply.startswith("Unknown"):
        add_output(f"✘ {reply}\n")
    else:
        add_output(f"✔ {reply}\n")
    return True


# ───────────────────────── approval flow ─────────────────────────

def request_approval(name, arguments, tool_call_id):
    global pending_approval
    pending_approval = {
        "name": name,
        "arguments": arguments,
        "tool_call_id": tool_call_id,
    }

    add_output("▲ Approval required")
    add_output(f"  Tool: {name}")
    for key, value in arguments.items():
        add_output(f"  {key}: {value}")
    add_output("  Allow? [Y/N]")


def handle_response(response):
    while isinstance(response, list):
        for result in response:
            if result.get("status") == "pending_approval":
                request_approval(
                    result.get("name", ""),
                    result.get("arguments", {}),
                    result.get("tool_call_id"),
                )
                return

            show_tool_result(
                result.get("name", "tool"),
                result.get("arguments", {}),
                result
            )

        response = get_ai_response()

    # text = (response or "").strip().replace("\n", "\n  ")
    # add_output(f"● {text}")
    # add_separator()
    try:
        width = max(40, app.output.get_size().columns - 6)
    except Exception:
        width = 94

    # rendered = render_markdown((response or "").strip(), width)
    rendered = render_reply((response or "").strip(), width)
    lines = rendered.split("\n")
    text = "● " + lines[0] + "".join("\n  " + l for l in lines[1:])

    add_output(text)
    add_separator()


def run_approved(pending):
    from setting.excute import functions

    state.user_approved = True
    try:
        result = functions[pending["name"]](**pending["arguments"])
    except Exception as error:
        result = {"status": "error", "message": str(error)}
    finally:
        state.user_approved = False

    show_tool_result(pending["name"], pending["arguments"], result)
    save_tool_result(pending["tool_call_id"], result)
    handle_response(get_ai_response())


def handle_approval(message):
    global pending_approval

    if pending_approval is None:
        return False

    answer = message.strip().lower()

    if answer not in {"y", "n"}:
        add_output("Please enter Y or N.")
        return True

    pending, pending_approval = pending_approval, None

    if answer == "n":
        add_output("✘ Cancelled by user.\n")
        save_tool_result(pending["tool_call_id"], {
            "status": "cancelled",
            "message": "User rejected this command."
        })
        run_in_thread(lambda: handle_response(get_ai_response()))
        return True

    add_output("✔ Approved by user.\n")
    run_in_thread(run_approved, pending)
    return True


def handle_input(buffer):
    message = buffer.text.strip()

    if not message:
        return False

    if message.lower() == "exit":
        app.exit()
        return False

    if busy:
        add_output("⏳ Still running... wait, or press Ctrl+X to stop it.\n")
        return False

    add_output(f"❯ {message}")

    if handle_slash_command(message):
        return False

    if handle_approval(message):
        return False

    run_in_thread(lambda: handle_response(process_message(message)))
    return False


user_input.buffer.accept_handler = handle_input


# ───────────────────────── key bindings ─────────────────────────

def kill_running():
    proc = state.current_proc
    if proc:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        return True
    return False


@bindings.add("c-c")
def exit_app(event):
    kill_running()
    event.app.exit()


@bindings.add("c-x")
def stop_command(event):
    if kill_running():
        add_output("✘ Stopped by user.\n")


@bindings.add("c-o")
def toggle_last_tool(event):
    """Ctrl+O: show / hide the most recent command output."""
    for i in range(len(blocks) - 1, -1, -1):
        if blocks[i]["type"] == "tool":
            toggle_block(i)
            break


@bindings.add("f2")
def toggle_mouse(event):
    """F2: mouse off = the terminal can select and copy text."""
    global mouse_on
    mouse_on = not mouse_on
    event.app.invalidate()


# ───────────────────────── layout ─────────────────────────

root = FloatContainer(
    content=HSplit([
        output,
        Window(height=1, char="─", style="class:line"),
        user_input,
        Window(height=1, char="─", style="class:line"),
        hint_bar,
    ]),
    floats=[
        Float(
            xcursor=True,
            ycursor=True,
            content=CompletionsMenu(max_height=8, scroll_offset=1)
        )
    ]
)

style = Style.from_dict({
    "box": "#d97757",
    "separator": "#444444",
    "line": "#555555",
    "user": "#7ab7ff bold",
    "ai": "#ffffff",
    "tool": "#00ff88 bold",
    "result": "#8b949e",
    "approval": "#ffaa00 bold",
    "ok": "#00ff88",
    "error": "#ff5555",
    "hint": "#6e7681",
    "hint-warn": "#ffaa00",
    "text-area.prompt": "#d97757 bold",
    "completion-menu.completion":              "bg:#1c2128 #ffffff",
    "completion-menu.completion.current":      "bg:#d97757 #000000",
    "completion-menu.meta.completion":         "bg:#1c2128 #8b949e",
    "completion-menu.meta.completion.current": "bg:#d97757 #000000",
})

app = Application(
    layout=Layout(root, focused_element=user_input),
    key_bindings=bindings,
    style=style,
    full_screen=True,
    mouse_support=Condition(lambda: mouse_on),
    color_depth=ColorDepth.TRUE_COLOR,
)


def run():
    app.run()