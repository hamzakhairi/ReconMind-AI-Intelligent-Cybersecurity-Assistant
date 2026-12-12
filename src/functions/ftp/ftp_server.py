"""
MCP server exposing FTP operations: connect, list, cwd, download, upload.
Keeps one live ftplib connection per session (simple global — fine for a
single-agent lab assistant; don't reuse across concurrent users).
"""
import ftplib
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

WORKSPACE_ROOT = Path.cwd()
WORKSPACE = WORKSPACE_ROOT / "workspace" / "ftp"

_conn: ftplib.FTP | None = None


def _require_conn() -> ftplib.FTP:
    if _conn is None:
        raise RuntimeError("Not connected. Call ftp_connect first.")
    return _conn


def _local_file(name):
    workspace = WORKSPACE.resolve()
    requested = workspace / name
    path = requested.resolve()
    if (not workspace.is_relative_to(WORKSPACE_ROOT)
            or path == workspace or not path.is_relative_to(workspace)
            or requested.is_symlink()):
        raise ValueError("Local file must be inside workspace/ftp.")
    return path


def ftp_connect(host: str, port: int = 21, user: str = "anonymous", password: str = "anonymous@") -> str:
    """Open an FTP connection. Use user=anonymous for anonymous login."""
    global _conn
    conn = ftplib.FTP()
    try:
        conn.connect(host, port, timeout=10)
        conn.login(user, password)
        if _conn is not None:
            _conn.close()
        _conn = conn
        return f"Connected to FTP at {host}:{port}."
    except ftplib.error_perm:
        conn.close()
        raise ValueError("FTP login was rejected. Check the username and password.") from None
    except ftplib.all_errors:
        conn.close()
        raise ValueError(f"Could not connect to FTP at {host}:{port}.") from None


def ftp_list(path: str = ".") -> str:
    """List files/directories at path on the current FTP connection."""
    try:
        conn = _require_conn()
        if not path.isprintable():
            return "Invalid FTP path."
        lines: list[str] = []
        conn.retrlines("LIST" if path == "." else f"LIST {path}", lines.append)
        return "\n".join(lines) or "(empty)"
    except Exception as e:
        return f"Error: {e}"


def ftp_cwd(path: str) -> str:
    """Change directory on the current FTP connection."""
    try:
        conn = _require_conn()
        conn.cwd(path)
        return f"Now in: {conn.pwd()}"
    except Exception as e:
        return f"Error: {e}"


def ftp_download(remote_path: str, local_name: str | None = None) -> str:
    """Download a file from the FTP server into the local workspace."""
    try:
        conn = _require_conn()
        local_name = local_name or Path(remote_path).name
        dest = _local_file(local_name)
        if dest.exists():
            return "Error: download destination already exists."
        WORKSPACE.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=dest.parent) as temporary:
            conn.retrbinary(f"RETR {remote_path}", temporary.write)
            temporary.flush()
            os.link(temporary.name, dest)
        return f"Downloaded to {dest} ({dest.stat().st_size} bytes)"
    except Exception as e:
        return f"Error: {e}"


def ftp_upload(local_name: str, remote_path: str | None = None) -> str:
    """Upload a file from the local workspace to the FTP server."""
    try:
        conn = _require_conn()
        src = _local_file(local_name)
        if not src.is_file():
            return "Error: local file not found in workspace."

        remote_path = remote_path or src.name
        with open(src, "rb") as f:
            conn.storbinary(f"STOR {remote_path}", f)
        return f"Uploaded {src.name} -> {remote_path}"
    except Exception as e:
        return f"Error: {e}"


def ftp_read_text(remote_path: str, max_bytes: int = 20000) -> str:
    """Read a small text file directly from FTP without saving it to disk."""
    try:
        conn = _require_conn()
        if not 1 <= max_bytes <= 20000:
            return "Error: max_bytes must be between 1 and 20000."
        captured = bytearray()

        def collect(block):
            captured.extend(block[:max(0, max_bytes + 1 - len(captured))])

        conn.retrbinary(f"RETR {remote_path}", collect, blocksize=4096)
        text = captured[:max_bytes].decode(errors="replace")
        return text + "\n[Output truncated.]" if len(captured) > max_bytes else text or "(empty file)"
    except Exception as e:
        return f"Error: {e}"


def ftp_quit() -> str:
    """Close the current FTP connection."""
    global _conn
    if _conn is not None:
        try:
            _conn.quit()
        except ftplib.all_errors:
            _conn.close()
        _conn = None
    return "Connection closed."


if __name__ == "__main__":
    from mcp.server.fastmcp import FastMCP

    mcp = FastMCP("ftp")
    for function in (ftp_connect, ftp_list, ftp_cwd, ftp_download, ftp_upload, ftp_read_text, ftp_quit):
        mcp.tool()(function)
    mcp.run()
