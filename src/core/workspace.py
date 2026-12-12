"""Local workspace operations with explicit approval for destructive changes."""

import os
from tempfile import NamedTemporaryFile


def tool(name, description, *fields, optional=()):
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": {field: {"type": "string"} for field in (*fields, *optional)},
                "required": list(fields),
                "additionalProperties": False,
            },
        },
    }


WORKSPACE_TOOLS = [
    tool("working_directory", "Return the actual absolute path of the current workspace."),
    tool(
        "create_file", "Create a new workspace file with optional UTF-8 content. Existing files are preserved.",
        "path", optional=("content",),
    ),
    tool("create_directory", "Create a directory in the workspace.", "path"),
    tool("move_path", "Move or rename a file or directory. Requires user approval.", "path", "destination"),
    tool("remove_path", "Remove a file or an empty directory. Requires user approval.", "path"),
]
WORKSPACE_NAMES = {tool["function"]["name"] for tool in WORKSPACE_TOOLS}


def workspace_path(directory, value):
    if not isinstance(value, str) or not value or not value.isprintable():
        raise ValueError("Provide a valid workspace path.")
    requested = directory / value
    path = requested.resolve()
    if not path.is_relative_to(directory):
        raise ValueError("Path is outside the workspace.")
    if requested.is_symlink():
        raise ValueError("Choose a regular workspace path instead of a symbolic link.")
    return path


def run_workspace_tool(name, args, directory, cancelled, approve):
    if name == "working_directory":
        return str(directory)

    try:
        path = workspace_path(directory, args.get("path"))
        if path == directory:
            raise ValueError("Choose an item inside the workspace.")
        destination = None
        if name == "move_path":
            destination = workspace_path(directory, args.get("destination"))
            if destination == directory or os.path.lexists(destination):
                raise ValueError("Choose a destination that does not already exist.")
            if not path.exists():
                raise ValueError("The source does not exist.")
        if name == "remove_path" and not path.exists():
            raise ValueError("The item does not exist.")

        if name in {"move_path", "remove_path"}:
            original = path.stat()
            action = f"Move {str(path)!r} to {str(destination)!r}" if destination else f"Remove {str(path)!r}"
            if not approve(action):
                return "The user declined or cancelled the operation."
            if workspace_path(directory, args["path"]) != path or not os.path.samestat(original, path.stat()):
                raise ValueError("The approved source path changed.")
            if destination is not None and workspace_path(directory, args["destination"]) != destination:
                raise ValueError("The approved destination path changed.")

        if cancelled.is_set():
            return "Operation cancelled."
        if name == "create_file":
            content = args.get("content", "")
            if not isinstance(content, str):
                raise ValueError("File content must be text.")
            if not content:
                with path.open("xb"):
                    pass
            else:
                data = content.encode("utf-8")
                with NamedTemporaryFile(dir=path.parent) as temporary:
                    temporary.write(data)
                    temporary.flush()
                    os.link(temporary.name, path)
            return f"Created file {path}."
        if name == "create_directory":
            path.mkdir()
            return f"Created directory {path}."
        if name == "move_path" and destination is not None:
            if os.path.lexists(destination):
                raise ValueError("The destination already exists.")
            path.rename(destination)
            return f"Moved {path} to {destination}."
        if name == "remove_path":
            if path.is_dir():
                path.rmdir()
            else:
                path.unlink()
            return f"Removed {path}."
    except (OSError, RuntimeError, ValueError) as error:
        return f"Workspace operation failed. {error}"
    return "Workspace tool unavailable."
