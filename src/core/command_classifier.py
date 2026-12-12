"""A small model's conservative classification of validated read-only commands."""

from http.client import HTTPException
import json
from pathlib import Path

from .chat import _stream_reply


def confirms_read_only(model, args, cancelled):
    if model is None or cancelled.is_set():
        return False

    # Paths have already been validated locally. They do not affect the
    # classifier's decision and can contain user data.
    if "--" in args:
        boundary = args.index("--")
        command = [Path(args[0]).name, *args[1:boundary], "--", "<workspace-path>"]
    else:
        command = [Path(args[0]).name, *args[1:]]
    messages = [
        {"role": "system", "content": (
            "Classify this single validated local command. If it only reads local state, "
            "reply exactly READ_ONLY. If it can write, change state, reach a remote target, "
            "or you are uncertain, reply exactly NEEDS_APPROVAL. Do not execute anything."
        )},
        {"role": "user", "content": json.dumps(command)},
    ]
    chunks = []
    try:
        for chunk in _stream_reply(model, messages, cancelled, timeout=5, max_tokens=256):
            chunks.append(chunk)
            if sum(map(len, chunks)) > 64:
                return False
    except (OSError, HTTPException, ValueError):
        return False
    return not cancelled.is_set() and "".join(chunks).strip() == "READ_ONLY"
