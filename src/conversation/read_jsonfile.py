"""JSON conversation history shared by the terminal and existing callers."""

from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from dotenv import dotenv_values


def conversation_path(directory=None):
    directory = Path.cwd() if directory is None else Path(directory)
    configured = os.getenv("CONVERSATION") or dotenv_values(directory / ".env").get("CONVERSATION")
    return directory / (configured or "src/conversation/messages.json")


def read_messages(path=None):
    path = conversation_path() if path is None else Path(path)
    try:
        messages = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    except (UnicodeError, json.JSONDecodeError):
        raise ValueError("Conversation history contains invalid JSON.") from None
    if not isinstance(messages, list) or any(
        not isinstance(message, dict) or not isinstance(message.get("role"), str)
        for message in messages
    ):
        raise ValueError("Conversation history must contain a list of messages.")
    return messages


@contextmanager
def history_lock(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.with_name(path.name + ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def write_messages(path, messages):
    temporary = None
    try:
        with NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent, delete=False,
        ) as file:
            temporary = Path(file.name)
            json.dump(messages, file, indent=4, ensure_ascii=False)
            file.write("\n")
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def replace_messages(path, expected, messages):
    with history_lock(path):
        if read_messages(path) != expected:
            raise ValueError("Conversation changed in another session. Restart to reload it.")
        write_messages(path, messages)


def clear_messages(path=None):
    path = conversation_path() if path is None else Path(path)
    with history_lock(path):
        messages = [message for message in read_messages(path) if message["role"] == "system"]
        write_messages(path, messages)
    return messages


def append_message(message, path=None):
    path = conversation_path() if path is None else Path(path)
    with history_lock(path):
        write_messages(path, [*read_messages(path), message])
