"""Interactive terminal chat."""

import asyncio
from concurrent.futures import CancelledError, Future
from http.client import HTTPException
from pathlib import Path
import re
import shlex
import sys
from threading import Event, Thread

from prompt_toolkit import Application
from prompt_toolkit.completion import Completion
from prompt_toolkit.filters import Condition
from prompt_toolkit.history import InMemoryHistory
from prompt_toolkit.key_binding import KeyBindings
from prompt_toolkit.layout import HSplit, Layout, Window
from prompt_toolkit.layout.controls import FormattedTextControl
from prompt_toolkit.layout.dimension import Dimension
from prompt_toolkit.layout.processors import BeforeInput
from prompt_toolkit.styles import Style
from prompt_toolkit.utils import get_cwidth
from prompt_toolkit.widgets import TextArea

from ..conversation.read_jsonfile import conversation_path, read_messages, replace_messages
from ..core.service_tools import LOCAL_HOSTS, load_services, normalize_host
from ..core.processor import process_message
from ..retriever.retriever import find_skills, load_skills
from .models import load_approval_model, load_models
from .transcript import Entry, Transcript, clean, screen_rows


STARTUP_LOGO = """
     ╱╲                                    ╱╲
    ╱  ╲___                            ___╱  ╲
   ╱       ╲___      ▄▄▄███▄▄▄      ___╱      ╲
  ╱            ╲__ ▄██▀◉▀█▀◉▀██▄ __╱           ╲
 ╱          ____╱▀▀██▄▄▀▄█▄▀▄▄██▀▀╲____         ╲
╱        __╱        ▀██▌ ▀ ▐██▀        ╲__       ╲
        ╱        ___▄▄▄▄███▄▄▄▄_____      ╲__
       ╱     __╱  ▄██▀▀▀▀█▀▀▀▀██▄   ╲____    ╲__
      ╱   __╱    ██▀  ▄▄▄███▄▄▄  ▀██     ╲__    ╲
     ╱ __╱      ██  ▄███▀▀▀▀▀███▄  ██       ╲__  ╲
    ╱ ╱        ▐█▌ ▐██▀   ▄   ▀██▌ ▐█▌         ╲  ╲
   ╱ ╱          ██  ▀██▄  █  ▄██▀  ██           ╲  ╲
  ╱ ╱             ▀██▄ ▀▀███▀▀ ▄██▀              ╲
 ╱ ╱               ▀▀██▄▄▄▄▄██▀▀                  ╲
╱                      ▀▀▀                         ╲

              R E C O N M I N D
       ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
       [ AUTONOMOUS SECURITY AGENT ]
"""


COMMANDS = {
    "/help": "Show commands and keyboard shortcuts",
    "/model": "List models or select one by ID",
    "/reload": "Reload model settings and keys",
    "/skills": "List available local skills",
    "/skill": "Search local skills by keyword or name",
    "/new": "Start a fresh conversation",
    "/clear": "Clear the transcript display",
    "/files": "List files in the workspace root",
    "/service": "Connect to a configured MCP service",
    "/service-close": "Disconnect a configured local MCP service",
    "/ftp": "Connect to an FTP server by hostname or IP",
    "/ftp-list": "List files on the connected FTP server",
    "/ftp-cd": "Change directory on the connected FTP server",
    "/ftp-read": "Read a remote text file",
    "/ftp-download": "Download a remote file with approval",
    "/ftp-upload": "Upload a local FTP workspace file with approval",
    "/ftp-close": "Disconnect from FTP",
    "/pwd": "Show the absolute workspace path",
    "/shell": "Run a supported workspace command",
    "/retry": "Send the last prompt again",
    "/exit": "Quit the agent",
}

SERVICE_REQUEST = re.compile(
    r"(?:(?:can|could|would|will)\s+you\s+)?(?:please\s+)?connect\s+to\s+",
    re.IGNORECASE,
)

FTP_LIST_REQUEST = re.compile(
    r"(?:inside (?:this |the )?ftp (?:server )?list (?:all )?files"
    r"|list (?:all )?(?:the )?files (?:on|in|inside) (?:this |the )?(?:connected )?ftp(?: server)?"
    r"|(?:does|is) (?:this|the current) (?:ftp )?(?:folder|directory) have (?:any )?files)[.!?]?",
    re.IGNORECASE,
)

FTP_OPEN_REQUEST = re.compile(
    r"(?:open|enter) (?:the )?(?:ftp )?(?:dir|directory|folder)(?: named)? (.+)", re.IGNORECASE,
)


def fit(text, width):
    if get_cwidth(text) <= width:
        return text
    if width <= 0:
        return ""
    result = ""
    for char in text:
        if get_cwidth(result + char) >= width:
            break
        result += char
    return result + "…"


class TerminalChat:
    def __init__(self, directory):
        self.directory = directory
        self.models = load_models(directory)
        self.model = next(iter(self.models.values()))
        self.history_path = conversation_path(directory)
        self.messages = read_messages(self.history_path)
        self.last_prompt = ""
        self.last_prompt_context = []
        self.active = None
        self.approval = None
        self.approval_action = ""
        self.approval_allow = False
        self.approval_offset = 0
        self.writing = False
        self.services = load_services(directory)
        self.service_login = None
        self.service_busy = False
        self.completion_index = 0
        self.hide_completions = False
        self.transcript = Transcript()
        self.transcript.startup_logo = STARTUP_LOGO
        self.composer = TextArea(
            multiline=True,
            password=Condition(lambda: self.service_login is not None and self.service_login[3] is not None),
            history=InMemoryHistory(),
            input_processors=[BeforeInput([("class:accent", "› ")])],
        )
        self.composer.buffer.on_text_changed += self.composer_changed
        self.composer.window.height = self.composer_height
        layout = HSplit([
            Window(FormattedTextControl(self.header), height=1, style="class:header"),
            Window(self.transcript, wrap_lines=False),
            Window(
                FormattedTextControl(self.approval_panel),
                height=self.approval_height,
                wrap_lines=False,
            ),
            Window(
                FormattedTextControl(self.completion_panel),
                height=self.completion_height,
                wrap_lines=False,
            ),
            Window(height=1, char="─", style="class:rule"),
            self.composer,
            Window(height=1, char="─", style="class:rule"),
            Window(FormattedTextControl(self.status), height=1, wrap_lines=False),
        ])
        self.app = Application(
            layout=Layout(layout, focused_element=self.composer),
            full_screen=True,
            mouse_support=True,
            key_bindings=self.bindings(),
            min_redraw_interval=0.03,
            style=Style.from_dict({
                "header": "bg:#162433 #d6e9ff bold",
                "accent": "#68d8c5 bold",
                "rule": "#46596a",
                "status": "#91a8ba",
                "footer-model": "#e9c98b",
                "footer-directory": "#88b7a3",
                "suggestion": "bg:#19242f #dce6ec",
                "suggestion-description": "bg:#19242f #9cb0bf",
                "suggestion-selected": "bg:#376575 #f4ffff",
                "approval-title": "#efcb82 bold",
                "approval-detail": "#e1eaf1",
                "user-message": "bg:#24364b #f4f7fa",
                "tool": "#76bf91",
                "muted": "#91a8ba",
                "heading": "#a9d8ff bold",
                "table-header": "#a9d8ff bold",
                "table-rule": "#7393a7",
                "inline-code": "#f3c98b",
                "code": "bg:#18232e #c7dfef",
                "link": "#8bc7ff underline",
            }),
        )
        for index, message in enumerate(self.messages):
            content = message.get("content")
            if message["role"] == "user" and isinstance(content, str):
                self.last_prompt = content
                self.last_prompt_context = self.messages[:index]
                self.show_prompt(content)
            elif message["role"] == "assistant" and isinstance(content, str) and content:
                self.append("Assistant", style="class:muted")
                self.append(content, markdown=True)
        self.append("\nType a message below or use /help for commands.\n")

    def composer_changed(self, buffer):
        self.completion_index = 0
        self.hide_completions = False
        if buffer.text and self.transcript.startup_logo:
            self.transcript.startup_logo = ""
            self.app.invalidate()

    def header(self):
        return clean(f"  AI Agent  /  {self.model.provider}  /  {self.model.model}  /  {self.directory}")

    def completions(self):
        document = self.composer.buffer.document
        prefix = document.text_before_cursor
        if (self.service_login is not None or self.hide_completions or not document.is_cursor_at_the_end
                or "\n" in prefix or not prefix.startswith("/")):
            return []
        if self.approval is not None:
            choices = {"/approve": "Approve this operation", "/deny": "Decline this operation"}
        elif prefix.startswith("/model "):
            partial = prefix[len("/model "):]
            return [
                Completion(name, -len(partial), display_meta=model.provider)
                for name, model in self.models.items() if name.startswith(partial)
            ]
        else:
            choices = COMMANDS
        return [
            Completion(command, -len(prefix), display_meta=description)
            for command, description in choices.items() if command.startswith(prefix)
        ]

    def completion_height(self):
        maximum = max(0, min(6, self.app.output.get_size().rows - 7))
        return Dimension.exact(min(maximum, len(self.completions())))

    def completion_panel(self):
        options = self.completions()
        height = self.completion_height().preferred
        if not height:
            return []
        width = self.app.output.get_size().columns
        index = min(self.completion_index, len(options) - 1)
        top = min(max(0, index - height + 1), len(options) - height)
        label_width = min(max(get_cwidth(option.text) for option in options), max(1, width // 2 - 3))
        rows = []
        for number, option in enumerate(options[top:top + height], start=top):
            selected = number == index
            label_style = "class:suggestion-selected bold" if selected else "class:suggestion"
            detail_style = "class:suggestion-selected" if selected else "class:suggestion-description"
            label = fit(clean(option.text), label_width)
            lead = "  › " if selected else "    "
            title = lead + label + " " * (label_width - get_cwidth(label)) + "  "
            title = fit(title, width)
            capacity = max(0, width - get_cwidth(title))
            detail = fit(clean(option.display_meta_text), capacity)
            rows.extend([(label_style, title), (detail_style, detail + " " * (capacity - get_cwidth(detail)))])
            if number < top + height - 1:
                rows.append(("", "\n"))
        return rows

    def accept_completion(self, *, only_if_changed=False):
        choices = self.completions()
        if not choices:
            return False
        option = choices[min(self.completion_index, len(choices) - 1)]
        buffer = self.composer.buffer
        prefix = buffer.text[len(buffer.text) + option.start_position:]
        if only_if_changed and prefix == option.text:
            return False
        buffer.apply_completion(option)
        if option.text == "/model":
            buffer.insert_text(" ")
        return True

    def status(self):
        parts = [("class:status", "  ")]
        if self.approval is not None:
            parts.append(("class:approval-title", "Approval pending  │  "))
        elif self.service_login is not None:
            field = "username" if self.service_login[3] is None else "password"
            parts.append(("class:accent", f"{self.service_login[0].name.upper()} {field} · Enter submits · Esc cancels  │  "))
        elif self.service_busy:
            parts.append(("class:accent", "MCP service operation in progress…  │  "))
        elif self.active:
            progress = "Writing…" if self.writing else "Thinking…"
            parts.append(("class:accent", f"{progress}  │  "))
        elif not self.transcript.follow and self.transcript.last_top > 0:
            parts.append(("class:status", "Earlier messages · Ctrl+End  │  "))
        workspace = str(self.directory)
        if self.directory.is_relative_to(Path.home()):
            workspace = str(Path("~") / self.directory.relative_to(Path.home()))
        parts.extend([
            ("class:footer-model", clean(self.model.model)),
            ("class:status", "  ·  "),
            ("class:footer-directory", clean(workspace)),
        ])
        if self.completions():
            parts.append(("class:status", "  ·  ↑/↓ choose · Tab complete"))
        return parts

    def approval_details(self):
        size = self.app.output.get_size()
        rows = screen_rows(Entry(self.approval_action, "class:approval-detail"), max(1, size.columns - 2))
        limit = min(9, max(0, size.rows - 10))
        return rows, min(limit, len(rows))

    def approval_height(self):
        return Dimension.exact(4 + self.approval_details()[1] if self.approval is not None else 0)

    def approval_panel(self):
        if self.approval is None:
            return []
        width = self.app.output.get_size().columns
        rows, count = self.approval_details()
        top = min(self.approval_offset, max(0, len(rows) - count))
        fragments = [("class:approval-title", fit("  Approve this operation?", width) + "\n")]
        for row in rows[top:top + count]:
            fragments.extend([("", "  "), *row, ("", "\n")])
        for allow, label in ((True, "Allow once  [y]"), (False, "Decline  [n]")):
            selected = allow == self.approval_allow
            style = "class:suggestion-selected" if selected else "class:suggestion"
            text = fit(("  › " if selected else "    ") + label, width)
            fragments.extend([(style, text + " " * (width - get_cwidth(text))), ("", "\n")])
        hint = "  ↑/↓ choose · Enter confirms · Esc declines"
        if count < len(rows):
            hint += " · PgUp/PgDn scroll details"
        fragments.append(("class:muted", fit(hint, width)))
        return fragments

    def resolve_approval(self, allow):
        approval, self.approval = self.approval, None
        if approval is None or approval.done():
            return
        self.append(f"\n{'Approved once' if allow else 'Denied'}.\n")
        approval.set_result(allow)
        self.app.invalidate()

    def composer_height(self):
        size = self.app.output.get_size()
        width = max(1, size.columns - 2)
        lines = sum(1 + get_cwidth(line.expandtabs(4)) // width
                    for line in self.composer.buffer.document.lines)
        return Dimension.exact(min(6, max(1, size.rows - 5), lines))

    def append(self, text, **options):
        self.transcript.append(text, **options)

    def show_prompt(self, content, *, follow=False):
        body = "\n".join(f"  {line}" for line in content.split("\n"))
        self.append(f"  You\n{body}", style="class:user-message", follow=follow)

    def bindings(self):
        keys = KeyBindings()

        @keys.add("enter")
        def submit(event):
            buffer = self.composer.buffer
            decision = buffer.text.strip().lower()
            if self.service_login is not None:
                value = buffer.text
                buffer.reset()
                self.submit_service_login(value)
                return
            if self.approval is not None:
                if decision in {"/approve", "/deny"}:
                    buffer.reset()
                    self.resolve_approval(decision == "/approve")
                elif not decision:
                    self.resolve_approval(self.approval_allow)
                else:
                    self.accept_completion(only_if_changed=True)
                return
            if self.accept_completion(only_if_changed=True):
                return
            if self.active or self.service_busy or not buffer.text.strip():
                return
            text = buffer.text.strip()
            if not (text.lower().startswith(("/ftp ", "/service ")) or SERVICE_REQUEST.match(text)):
                buffer.append_to_history()
            buffer.reset()
            self.submit(text)

        @keys.add("escape", "enter")
        @keys.add("c-j")
        def newline(event):
            self.composer.buffer.insert_text("\n")

        @keys.add("escape")
        @keys.add("c-c")
        def cancel(event):
            if self.approval is not None:
                if self.composer.text.strip().lower() in {"/approve", "/deny"}:
                    self.composer.buffer.reset()
                self.resolve_approval(False)
            elif self.service_login is not None:
                self.service_login = None
                self.composer.buffer.reset()
                self.append("Service login cancelled.")
            elif self.completions() and event.key_sequence[0].key == "escape":
                self.hide_completions = True
            elif self.active:
                self.stop()
            else:
                self.composer.buffer.reset()

        @keys.add("c-d")
        def quit_app(event):
            if self.service_busy:
                return
            if not self.composer.text:
                self.stop()
                event.app.exit()
            else:
                self.composer.buffer.delete()

        @keys.add("pageup")
        @keys.add("pagedown")
        def page(event):
            if self.approval is not None:
                rows, count = self.approval_details()
                if 0 < count < len(rows):
                    direction = -1 if event.key_sequence[0].key == "pageup" else 1
                    self.approval_offset = max(0, min(self.approval_offset + direction * count, len(rows) - count))
                    return
            step = max(1, self.transcript.height - 1)
            self.transcript.scroll(-step if event.key_sequence[0].key == "pageup" else step)

        approval_pending = Condition(lambda: self.approval is not None)
        empty_composer = Condition(lambda: not self.composer.text)
        has_suggestions = Condition(lambda: bool(self.completions()))

        @keys.add("up", filter=has_suggestions & ~approval_pending)
        @keys.add("down", filter=has_suggestions & ~approval_pending)
        def choose_completion(event):
            direction = -1 if event.key_sequence[0].key == "up" else 1
            self.completion_index = (self.completion_index + direction) % len(self.completions())

        @keys.add("tab", filter=has_suggestions)
        def complete(event):
            self.accept_completion()

        @keys.add("up", filter=approval_pending)
        @keys.add("down", filter=approval_pending)
        def choose_approval(event):
            self.approval_allow = not self.approval_allow

        @keys.add("y", filter=approval_pending & empty_composer)
        @keys.add("n", filter=approval_pending & empty_composer)
        def approval_shortcut(event):
            self.resolve_approval(event.key_sequence[0].key == "y")

        @keys.add("up", filter=empty_composer & ~approval_pending)
        @keys.add("down", filter=empty_composer & ~approval_pending)
        def scroll(event):
            self.transcript.scroll(-1 if event.key_sequence[0].key == "up" else 1)

        @keys.add("c-end")
        def latest(event):
            self.transcript.follow = True
            self.transcript.top = self.transcript.last_top

        @keys.add("c-p")
        def previous_prompt(event):
            self.composer.buffer.history_backward()

        @keys.add("c-n")
        def next_prompt(event):
            self.composer.buffer.history_forward()

        return keys

    def submit(self, text):
        command, _, argument = text.partition(" ")
        connection = SERVICE_REQUEST.match(text)
        if connection:
            self.handle_service_request(text[connection.end():])
        elif command == "/service":
            service, _, address = argument.strip().partition(" ")
            self.start_service_login(service, address)
        elif command == "/service-close":
            service = self.services.get(argument.strip())
            if service:
                self.run_service(service.name, service.quit_tool, {})
            else:
                self.append("Use /service-close <name> to disconnect a configured service.", follow=True)
        elif command == "/ftp":
            self.start_service_login("ftp", argument)
        elif command == "/ftp-list":
            self.run_service("ftp", "ftp_list", {"path": argument.strip() or "."})
        elif command == "/ftp-cd":
            if argument.strip():
                self.run_service("ftp", "ftp_cwd", {"path": argument.strip()})
            else:
                self.append("Use /ftp-cd <remote-directory>.", follow=True)
        elif command in {"/ftp-read", "/ftp-download", "/ftp-upload"}:
            self.ftp_file_command(command, argument)
        elif command == "/ftp-close":
            self.run_service("ftp", "ftp_quit", {})
        elif not text.startswith("/"):
            if not self.handle_ftp_request(text):
                self.start(text)
        elif command == "/exit":
            self.app.exit()
        elif command == "/help":
            commands = "\n".join(f"{name:9} {description}" for name, description in COMMANDS.items())
            self.append(f"\n{commands}\n\n↑/↓ scroll with empty composer · Ctrl+P/Ctrl+N prompt history · Tab completion · Ctrl+D quits with empty input\n", follow=True)
        elif command == "/skills" or (command == "/skill" and not argument.strip()):
            skills = load_skills(self.directory)
            available = "\n".join(f"- `{skill.name}` — {skill.title}" for skill in skills)
            self.append(available or "No local skills found.", markdown=True, follow=True)
        elif command == "/skill":
            matches = find_skills(argument, self.directory, limit=1)
            self.append(
                matches[0].content if matches else "No matching skill found. Try /skills.",
                markdown=True, follow=True,
            )
        elif command == "/model":
            name = argument.strip()
            if name in self.models:
                self.model = self.models[name]
                self.append(f"\nSelected {name} on {self.model.provider}. Active conversation kept.\n", follow=True)
            elif name:
                self.append("\nUnknown model. Add it to your JSON settings and run /reload.\n", follow=True)
            else:
                models = "\n".join(
                    f"{'•' if item == self.model else ' '} {item.model}  ({item.provider})"
                    for item in self.models.values()
                )
                self.append(f"\n{models}\n\nUse /model <id> to switch.\n", follow=True)
        elif command == "/reload":
            try:
                self.models = load_models(self.directory)
                self.model = self.models.get(self.model.model) or next(iter(self.models.values()))
                self.append("\nModel settings reloaded. Restart the CLI to load code changes.\n", follow=True)
            except (OSError, ValueError) as error:
                self.append(f"\nCould not reload model settings. {error}\n", follow=True)
        elif command == "/new":
            system_messages = [message for message in self.messages if message["role"] == "system"]
            try:
                replace_messages(self.history_path, self.messages, system_messages)
            except (OSError, ValueError) as error:
                self.append(f"\nCould not reset history. {error}\n", follow=True)
                return
            self.messages = system_messages
            self.last_prompt = ""
            self.last_prompt_context = []
            self.transcript.clear()
            self.append("New conversation.")
        elif command == "/clear":
            self.transcript.clear()
        elif command == "/files":
            self.start("List the files in the workspace")
        elif command == "/pwd":
            self.start("pwd")
        elif command == "/shell":
            if argument.strip():
                self.start(f"/shell {argument.strip()}")
            else:
                self.append("Use /shell <command> or /skill shell execution for supported commands.", follow=True)
        elif command == "/retry":
            if self.last_prompt:
                self.start(self.last_prompt, retry=True)
            else:
                self.append("\nSend a message before using /retry.\n", follow=True)
        else:
            self.append("\nUnknown command. Use /help for commands.\n", follow=True)

    def handle_ftp_request(self, text):
        ftp = self.services.get("ftp")
        if not ftp or not ftp.connected:
            return False
        normalized = " ".join(text.split())
        if FTP_LIST_REQUEST.fullmatch(normalized.rstrip(".!?").rstrip()):
            self.run_service("ftp", "ftp_list", {"path": "."})
            return True
        directory = FTP_OPEN_REQUEST.fullmatch(normalized)
        if directory:
            self.run_service("ftp", "ftp_cwd", {"path": directory.group(1).strip("\"'")})
            return True
        return False

    def ftp_file_command(self, command, argument):
        tools = {
            "/ftp-read": ("ftp_read_text", "remote_path", None, "<remote-file>"),
            "/ftp-download": ("ftp_download", "remote_path", "local_name", "<remote-file> [local-name]"),
            "/ftp-upload": ("ftp_upload", "local_name", "remote_path", "<local-name> [remote-file]"),
        }
        name, first, second, syntax = tools[command]
        try:
            parts = shlex.split(argument)
        except ValueError:
            parts = []
        if not 1 <= len(parts) <= (2 if second else 1):
            self.append(f"Use {command} {syntax}. Quote paths containing spaces.", follow=True)
            return
        arguments = {first: parts[0]}
        if len(parts) == 2:
            arguments[second] = parts[1]
        self.run_service("ftp", name, arguments)

    def handle_service_request(self, target):
        target = re.sub(r"^(?:the|this)\s+", "", target, flags=re.IGNORECASE)
        local_service = re.fullmatch(r"(\w+)(?:\s+server)?[.!?]?", target, re.IGNORECASE)
        if local_service:
            name = local_service.group(1).lower()
            if name in self.services:
                self.start_service_login(name, "localhost")
                return
        prefix = re.match(r"(\w+)(?: server)?\s+(?:on\s+)?", target, re.IGNORECASE)
        if prefix and prefix.group(1).lower() in self.services:
            name = prefix.group(1).lower()
            target = target[prefix.end():]
        elif len(self.services) == 1:
            name = next(iter(self.services))
        else:
            self.append("Include the service name, such as “connect to FTP localhost.”", follow=True)
            return
        host, _, tail = target.partition(" ")
        host = host.lower()
        if host in {"loclhost", "lolcahost"}:
            host = "localhost"
        credentials = re.fullmatch(
            r"\s+with(?:e)?\s+(?:user\s*name|usernmae|user)\s+(\S+)\s+and\s+"
            r"(?:(?:the\s+)?(?:password|pass)\s+(.+)|(.+?)\s+in\s+password)\s*",
            f" {tail}", re.IGNORECASE,
        )
        if credentials:
            user, password, trailing = credentials.groups()
            service = self.services.get(name)
            if service:
                self.connect_service(service, host, service.port, user, (password or trailing).strip())
                return
        self.start_service_login(name, host)

    def start_service_login(self, name, address):
        service = self.services.get(name)
        if service is None:
            available = ", ".join(self.services) or "none"
            self.append(f"Configured services: {available}. Use /service <name> <host> [port].", follow=True)
            return
        host, separator, port_text = (address.strip() or "localhost").partition(" ")
        port_text = port_text.strip()
        if separator and (not port_text.isascii() or not port_text.isdecimal() or len(port_text) > 5):
            self.append("Use /service <name> <host> [port].", follow=True)
            return
        port = int(port_text) if separator else service.port
        if not 1 <= port <= 65535:
            self.append("Port must be between 1 and 65535.", follow=True)
            return
        try:
            host = normalize_host(host)
        except ValueError as error:
            self.append(str(error), follow=True)
            return
        if name != "ftp" and host not in LOCAL_HOSTS:
            self.append(f"{name} connections from the terminal must use localhost.", follow=True)
            return
        self.service_login = (service, host, port, None)
        self.append(f"{name.upper()} login for {host}:{port}. Enter the username below.", follow=True)

    def connect_service(self, service, host, port, user, password):
        if not user.isprintable() or (password and not password.isprintable()):
            self.append("Enter credentials on a single line.", follow=True)
            return
        self.run_service(service.name, service.connect_tool, {
            "host": "127.0.0.1" if host == "localhost" else host,
            "port": port,
            "user": user,
            "password": password,
        })

    def submit_service_login(self, value):
        service, host, port, user = self.service_login
        if not value.isprintable() and value != "":
            self.append("Enter credentials on a single line.", follow=True)
            return
        if user is None:
            if value.strip():
                self.service_login = (service, host, port, value)
                self.append(f"Enter the {service.name.upper()} password below.", follow=True)
        else:
            self.service_login = None
            self.connect_service(service, host, port, user, value)

    def run_service(self, service_name, name, arguments):
        service = self.services.get(service_name)
        if service is None:
            self.append(f"Service {service_name} is missing from config/services.json.", follow=True)
            return
        self.service_busy = True
        self.append(f"  · MCP · {name}", style="class:tool", follow=True)

        async def run_operation():
            try:
                result = await service.call(
                    name, arguments, self.app.create_background_task, approve=self.ask_service_approval,
                )
                self.append(result, follow=True)
            finally:
                self.service_busy = False
                self.app.invalidate()

        self.app.create_background_task(run_operation())

    async def ask_service_approval(self, action, request=None):
        if request is not self.active:
            return False
        decision = asyncio.get_running_loop().create_future()
        self.show_approval(request, action, decision)
        try:
            return await decision
        finally:
            if self.approval is decision:
                self.approval = None
                self.app.invalidate()

    def start(self, prompt, *, retry=False):
        previous = self.last_prompt_context if retry else self.messages
        self.last_prompt = prompt
        self.last_prompt_context = previous
        self.show_prompt(prompt, follow=True)
        self.append(self.model.model, style="class:muted")
        request = Event()
        self.active = request
        self.writing = False
        loop = asyncio.get_running_loop()
        model = self.model
        approval_model = load_approval_model(self.directory, self.models)

        def deliver(callback, *args):
            if not request.is_set() and not loop.is_closed():
                try:
                    loop.call_soon_threadsafe(callback, request, *args)
                except RuntimeError:
                    request.set()

        def approve(action):
            decision = Future()
            deliver(self.show_approval, action, decision)
            while not request.is_set():
                try:
                    return decision.result(timeout=0.1)
                except TimeoutError:
                    continue
            return False

        service_tools = []
        tool_owners = {}
        for service in self.services.values():
            if service.connected:
                for tool in service.tools:
                    service_tools.append(tool)
                    tool_owners[tool["function"]["name"]] = service

        def call_service(name, arguments):
            future = asyncio.run_coroutine_threadsafe(
                tool_owners[name].call(
                    name, arguments, approve=lambda action: self.ask_service_approval(action, request),
                ), loop,
            )
            while not request.is_set():
                try:
                    return future.result(timeout=0.1)
                except TimeoutError:
                    continue
                except CancelledError:
                    return "Service request cancelled."
            future.cancel()
            return "Service request cancelled."

        def worker():
            try:
                completed = process_message(
                    prompt, history=previous, model=model, directory=self.directory,
                    cancelled=request, on_chunk=lambda chunk: deliver(self.receive, chunk),
                    on_tool=lambda name: deliver(self.show_tool, name),
                    approve=approve, service_tools=service_tools, call_service=call_service,
                    approval_model=approval_model,
                )
            except ValueError as error:
                deliver(self.finish, None, str(error))
            except (OSError, HTTPException):
                deliver(self.finish, None, "Network connection failed. Use /retry to try again.")
            else:
                deliver(self.finish, completed, None)

        Thread(target=worker, daemon=True).start()

    def show_tool(self, request, name):
        if request is self.active:
            self.writing = False
            self.append(f"  · {name}", style="class:tool")
            self.app.invalidate()

    def show_approval(self, request, action, decision):
        if request is self.active:
            self.approval = decision
            self.approval_action = clean(action)
            self.approval_allow = False
            self.approval_offset = 0
            self.append(f"\nApproval requested\n{action}\n", follow=True)
            self.app.invalidate()

    def receive(self, request, chunk):
        if request is self.active:
            self.writing = True
            self.append(chunk, markdown=True, extend=True)
            self.app.invalidate()

    def finish(self, request, completed, error):
        if request is not self.active:
            return
        if error:
            self.append(f"\n{error}\n")
        elif completed is not None:
            try:
                replace_messages(self.history_path, self.messages, completed)
            except (OSError, ValueError) as save_error:
                self.append(f"\nCould not save this turn. {save_error}\n")
            else:
                self.messages = completed
            self.append("\n")
        self.active = None
        self.app.invalidate()

    def stop(self):
        if self.active:
            self.active.set()
            self.active = None
            self.approval = None
            self.append("\nResponse cancelled. Use /retry to try again.\n")


def run():
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        raise SystemExit("Run ai-agent in an interactive terminal.")
    try:
        chat = TerminalChat(Path.cwd())
    except (OSError, ValueError) as error:
        raise SystemExit(clean(str(error))) from None
    try:
        chat.app.run()
    finally:
        chat.stop()


if __name__ == "__main__":
    run()
