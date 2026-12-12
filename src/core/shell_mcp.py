"""Approval and stdio dispatch for the workspace shell MCP tool."""

import asyncio
from datetime import timedelta
import json
import os
import shlex
import sys
from tempfile import TemporaryFile

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from ..functions.shell.shell_excute import COMMANDS, WORKSPACE_OPERATIONS, prepare_command
from .command_classifier import confirms_read_only
from .workspace import tool


SHELL_TOOL = tool(
    "shell_excute", f"Run one validated workspace command. Changes require user approval. Supported: {COMMANDS}.",
    "command",
)


async def call_shell(command, directory, cancelled, approve, approval_model=None):
    directory = directory.resolve()
    try:
        args = prepare_command(command, directory)
    except (OSError, RuntimeError, ValueError) as error:
        return f"Command unavailable. {error}"

    if cancelled.is_set():
        return "The user declined or cancelled the operation."
    changes_workspace = args[0] in WORKSPACE_OPERATIONS
    auto_approved = not changes_workspace and confirms_read_only(approval_model, args, cancelled)
    if cancelled.is_set():
        return "The user declined or cancelled the operation."
    if not auto_approved:
        preview = f"Run {shlex.join(args)}\nWorking directory {str(directory)!r}"
        if not changes_workspace:
            preview += "\nThe classifier did not confirm this command as read-only."
        if not approve(preview):
            return "The user declined or cancelled the operation."
    if cancelled.is_set():
        return "The user declined or cancelled the operation."

    env = {"PATH": os.defpath, "RECONMIND_APPROVED_ARGV": json.dumps(args)}
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "src.functions.shell.shell_excute"],
        cwd=directory,
        env=env,
    )
    try:
        with TemporaryFile(mode="w+", encoding="utf-8") as stderr:
            async with stdio_client(params, errlog=stderr) as (read, write):
                async with ClientSession(read, write, read_timeout_seconds=timedelta(seconds=12)) as session:
                    await session.initialize()
                    advertised = await session.list_tools()
                    if not any(item.name == "shell_excute" for item in advertised.tools):
                        return "The shell MCP server did not advertise shell_excute."
                    if cancelled.is_set():
                        return "The user declined or cancelled the operation."
                    call = asyncio.create_task(session.call_tool(
                        "shell_excute", arguments={"command": command, "expected_argv": args},
                    ))
                    try:
                        while not cancelled.is_set():
                            completed, _ = await asyncio.wait({call}, timeout=0.1)
                            if completed:
                                reply = call.result()
                                output = "\n".join(part.text for part in reply.content if part.type == "text")
                                return output or "(empty shell MCP response)"
                        return "The user declined or cancelled the operation."
                    finally:
                        if not call.done():
                            call.cancel()
                            await asyncio.gather(call, return_exceptions=True)
    except Exception:
        return "Could not complete the command through shell MCP."
