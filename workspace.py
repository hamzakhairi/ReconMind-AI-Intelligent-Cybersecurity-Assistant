import os

from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

WORKSPACE = Path(
    os.environ["WORKSPACE_DIR"]
).expanduser().resolve()

WORKSPACE.mkdir(parents=True, exist_ok=True)


def validate_path(filename: str) -> Path:

    path = (WORKSPACE / filename).resolve()

    if not path.is_relative_to(WORKSPACE):
        raise PermissionError(
            "Access outside workspace is forbidden"
        )

    if path == WORKSPACE:
        raise PermissionError(
            "Operation on workspace root is forbidden"
        )

    return path