"""Prepare a user turn for the core chat pipeline."""

import asyncio
import re

from ..retriever.retriever import find_skills
from .get_ai_response import get_ai_response
from .process_tools import process_tools
from .shell_mcp import call_shell


WORKSPACE_LIST_REQUEST = re.compile(
    r"(?:(?:ok(?:ay|y)?|please)[,\s]+)*list\s+(?:all\s+)?(?:the\s+)?files"
    r"(?:\s+(?:in|inside)\s+(?:(?:my|the|this|current)\s+)?workspace)?[.!?]?",
    re.IGNORECASE,
)


async def list_workspace(directory, turn, cancelled, on_chunk, on_tool):
    directory = directory.resolve()
    async with process_tools(directory, cancelled) as session:
        if cancelled.is_set():
            return None
        if session is None or not any(
            tool["function"]["name"] == "list_directory" for tool in session.tools
        ):
            raise ValueError(
                "Filesystem MCP could not start or discover list_directory. "
                "Check Node.js and FILESYSTEM_MCP_COMMAND, then use /retry."
            )
        on_tool("MCP · list_directory")
        result = await session.call("list_directory", {"path": str(directory)})
        if cancelled.is_set():
            return None
        on_chunk(result)
        return [*turn, {"role": "assistant", "content": result}]


def process_message(
    user_prompt, *, history, model, directory, cancelled, on_chunk, on_tool, approve=None,
    service_tools=(), call_service=None, approval_model=None,
):
    turn = [*history, {"role": "user", "content": user_prompt}]
    if user_prompt.startswith("/shell "):
        on_tool("MCP · shell_excute")
        result = asyncio.run(call_shell(
            user_prompt.removeprefix("/shell "), directory, cancelled,
            approve if approve is not None else lambda _: False, approval_model,
        ))
        if cancelled.is_set():
            return None
        on_chunk(result)
        return [*turn, {"role": "assistant", "content": result}]
    normalized = " ".join(user_prompt.lower().split()).rstrip(".?!")
    normalized = normalized.replace("abslote", "absolute").replace("apth", "path")
    if normalized in {"pwd", "what is my current directory"} or re.fullmatch(
        r"(?:give me |show me |what is )?(?:the )?absolute path (?:of|to) "
        r"(?:the |my )?(?:current (?:dir|directory)|workspace)", normalized
    ):
        if cancelled.is_set():
            return None
        answer = str(directory.resolve())
        on_chunk(answer)
        return [*turn, {"role": "assistant", "content": answer}]
    if WORKSPACE_LIST_REQUEST.fullmatch(" ".join(user_prompt.split())):
        return asyncio.run(list_workspace(directory, turn, cancelled, on_chunk, on_tool))
    if cancelled.is_set():
        return None
    # Literal content is data to write or inspect, not a topic signal.
    intent = re.sub(r'''"[^"\n]*"|(?<!\w)'[^'\n]*'|`[^`\n]*`''', " ", user_prompt)
    matches = find_skills(intent, directory, limit=1)
    skill = matches[0] if matches else None
    if skill:
        on_tool(f"Skill · {skill.name}")
    return asyncio.run(get_ai_response(
        model, turn, directory, cancelled, on_chunk=on_chunk, on_tool=on_tool,
        approve=approve if approve is not None else lambda _: False,
        service_tools=service_tools, call_service=call_service,
        skill=skill, approval_model=approval_model,
    ))
