"""MCP server for validated workspace commands."""

import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
from threading import Event

from ...core.workspace import run_workspace_tool, workspace_path


SAFE_COMMANDS = (
    "pwd, ls [-a] [-l] [directory], wc -l <file>, git branch --show-current, "
    "git log --oneline [-n count], ss -lnt, ss -lnu"
)
APPROVAL_COMMANDS = "mkdir <directory>, touch <new-file>, mv <source> <destination>, rm <file>, rmdir <empty-directory>"
WORKSPACE_OPERATIONS = {
    "mkdir": "create_directory",
    "touch": "create_file",
    "mv": "move_path",
    "rm": "remove_path",
    "rmdir": "remove_path",
}
COMMANDS = f"{SAFE_COMMANDS}; {APPROVAL_COMMANDS}"


def _workspace_path(directory, value):
    path = (directory / value).resolve(strict=True)
    if not path.is_relative_to(directory):
        raise ValueError("The command path must stay inside the workspace.")
    return path


def _parse_command(command, directory):
    if not isinstance(command, str) or not command.isprintable() or len(command) > 1000:
        raise ValueError("Enter one command on a single line.")
    args = shlex.split(command)
    if args in (["pwd"], ["ss", "-lnt"], ["ss", "-lnu"]):
        return args
    if args and args[0] == "ls":
        options = []
        path = None
        for arg in args[1:]:
            if path is None and arg in {"-a", "-l", "-al", "-la"}:
                options.append(arg)
            elif path is None and not arg.startswith("-"):
                path = _workspace_path(directory, arg)
            else:
                raise ValueError(f"Supported commands: {COMMANDS}.")
        path = path or directory
        if not path.is_dir():
            raise ValueError("ls requires a workspace directory.")
        return ["ls", *options, "--", str(path)]
    if len(args) == 3 and args[:2] == ["wc", "-l"]:
        path = _workspace_path(directory, args[2])
        if not path.is_file():
            raise ValueError("wc requires a regular workspace file.")
        return ["wc", "-l", "--", str(path)]
    if args == ["git", "branch", "--show-current"]:
        return args
    if args[:3] == ["git", "log", "--oneline"]:
        if len(args) == 3:
            return [*args, "-n", "10"]
        if len(args) == 5 and args[3] == "-n" and args[4] in {str(n) for n in range(1, 21)}:
            return args
    raise ValueError(f"Supported commands: {COMMANDS}.")


def prepare_command(command, directory):
    if isinstance(command, str) and command.isprintable() and len(command) <= 1000:
        parts = shlex.split(command)
        if parts and parts[0] in WORKSPACE_OPERATIONS:
            name, *operands = parts
            if len(operands) != (2 if name == "mv" else 1) or any(
                operand.startswith("-") for operand in operands
            ):
                raise ValueError(f"Use a workspace path with no flags. Supported changes: {APPROVAL_COMMANDS}.")
            paths = [workspace_path(directory, operand) for operand in operands]
            if directory in paths:
                raise ValueError("Choose an item inside the workspace.")
            if name == "rm" and not paths[0].is_file():
                raise ValueError("rm requires an existing regular file.")
            if name == "rmdir" and not paths[0].is_dir():
                raise ValueError("rmdir requires an existing directory.")
            return [name, *map(str, paths)]

    args = _parse_command(command, directory)
    executable = shutil.which(args[0], path=os.defpath)
    if not executable:
        raise ValueError(f"{args[0]} is unavailable.")
    if args[0] == "git":
        args.insert(1, "--no-pager")
    return [executable, *args[1:]]


def shell_excute(command: str, expected_argv: list[str] | None = None) -> str:
    """Run one supported workspace command."""
    directory = Path.cwd().resolve()
    try:
        args = prepare_command(command, directory)
        if expected_argv is not None and args != expected_argv:
            raise ValueError("The validated command path changed.")
        if os.environ.pop("RECONMIND_APPROVED_ARGV", "") != json.dumps(args):
            return "This command requires approval in the agent."
        if args[0] in WORKSPACE_OPERATIONS:
            name, path, *destinations = args
            arguments = {"path": path}
            if destinations:
                arguments["destination"] = destinations[0]
            return run_workspace_tool(WORKSPACE_OPERATIONS[name], arguments, directory, Event(), lambda _: True)
        env = {
            "PATH": os.defpath,
            "LANG": "C.UTF-8",
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_OPTIONAL_LOCKS": "0",
            "GIT_CEILING_DIRECTORIES": str(directory.parent),
        }
        result = subprocess.run(
            args, cwd=directory, env=env,
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, errors="replace", timeout=8, check=False,
        )
    except subprocess.TimeoutExpired:
        return "Command timed out."
    except (OSError, RuntimeError, ValueError) as error:
        return f"Command unavailable. {error}"
    output = result.stdout.rstrip()
    if len(output) > 24000:
        output = output[:24000] + "\n[Output truncated.]"
    return f"Exit code {result.returncode}." + (f"\n{output}" if output else "")



if __name__ == "__main__":
    from mcp.server.fastmcp import FastMCP

    mcp = FastMCP("workspace-shell")
    mcp.tool()(shell_excute)
    mcp.run()
