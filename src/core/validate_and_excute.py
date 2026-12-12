"""Validate model arguments before dispatching a workspace tool."""

import json

from .shell_mcp import call_shell
from .workspace import WORKSPACE_NAMES, run_workspace_tool, workspace_path


async def validate_tool_call(tool, directory, session, cancelled, approve, approval_model=None):
    function = tool["function"]
    name = function["name"]
    try:
        args = json.loads(function["arguments"])
        if not isinstance(args, dict):
            raise ValueError
    except (TypeError, ValueError):
        return "Tool arguments must be a JSON object."

    if name in WORKSPACE_NAMES:
        return run_workspace_tool(name, args, directory, cancelled, approve)
    if name == "shell_excute":
        return await call_shell(args.get("command"), directory, cancelled, approve, approval_model)
    if session is None:
        return "Filesystem MCP is unavailable."
    if name == "list_allowed_directories":
        return await session.call(name, {})
    if name not in {"list_directory", "directory_tree"}:
        return "Tool unavailable in this session."
    try:
        path = workspace_path(directory, args.get("path", "."))
        if not path.is_dir():
            return "Directory does not exist."
    except (OSError, RuntimeError, ValueError) as error:
        return str(error)
    return await session.call(name, {**args, "path": str(path)})
