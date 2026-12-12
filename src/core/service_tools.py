"""Configured local services backed by persistent MCP stdio sessions."""

import asyncio
from datetime import timedelta
from ipaddress import ip_address
import json
import os
from pathlib import Path, PurePosixPath
import re
import sys
from tempfile import TemporaryFile

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


DECLINED = "The user declined or cancelled the operation."
FTP_TRANSFERS = {"ftp_download", "ftp_upload"}
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


def normalize_host(host):
    if not isinstance(host, str) or not host:
        raise ValueError("Enter a hostname or IP address.")
    if host.startswith("[") and host.endswith("]"):
        host = host[1:-1]
    if "%" not in host:
        try:
            return str(ip_address(host))
        except ValueError:
            pass
    try:
        host = host.encode("idna").decode("ascii").lower()
    except UnicodeError:
        raise ValueError("Enter a valid hostname or IP address.") from None
    labels = host.removesuffix(".").split(".")
    if len(host) > 254 or not all(
        re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label) for label in labels
    ):
        raise ValueError("Enter a valid hostname or IP address.")
    return host


def ftp_transfer(directory, name, arguments):
    remote = arguments.get("remote_path")
    local = arguments.get("local_name")
    if name == "ftp_download" and local is None and isinstance(remote, str):
        local = PurePosixPath(remote).name
    if not isinstance(local, str) or not local.strip() or not local.isprintable():
        raise ValueError("Specify a local file inside workspace/ftp.")
    workspace = (directory / "workspace" / "ftp").resolve()
    if not workspace.is_relative_to(directory.resolve()):
        raise ValueError("The FTP download folder points outside the workspace.")
    requested = workspace / local
    path = requested.resolve()
    if path == workspace or not path.is_relative_to(workspace) or requested.is_symlink():
        raise ValueError("The local file must be inside workspace/ftp.")
    if name == "ftp_upload" and remote is None:
        remote = path.name
    if not isinstance(remote, str) or not remote.strip() or not remote.isprintable():
        raise ValueError("Specify a valid remote file path.")
    if name == "ftp_download":
        if path.exists():
            raise ValueError("The download destination already exists.")
        action = f"Download FTP file {remote!r} to {str(path)!r}"
    else:
        if not path.is_file():
            raise ValueError("The upload source must be an existing file inside workspace/ftp.")
        action = f"Upload {str(path)!r} to FTP path {remote!r}. An existing remote file may be overwritten."
    return {"local_name": str(path), "remote_path": remote}, action


def load_services(directory):
    path = directory / "config" / "services.json"
    if not path.exists():
        return {}
    try:
        entries = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(entries, dict):
            raise ValueError
        services = {}
        for name, entry in entries.items():
            if not isinstance(entry, dict) or not re.fullmatch(r"[a-z][a-z0-9_]*", name):
                raise ValueError
            module, port = entry["module"], entry["port"]
            tools = entry.get("tools", [])
            if (not isinstance(module, str) or not re.fullmatch(r"[a-zA-Z_][\w]*(?:\.[a-zA-Z_][\w]*)+", module)
                    or type(port) is not int or not 1 <= port <= 65535
                    or not isinstance(tools, list) or any(
                        not isinstance(tool, str) or not tool.startswith(name + "_") for tool in tools
                    )):
                raise ValueError
            services[name] = McpService(directory, name, module, port, set(tools))
        return services
    except (KeyError, ValueError):
        raise ValueError("Check the service entries in config/services.json.") from None


class McpService:
    def __init__(self, directory, name, module, port, model_tools):
        self.directory = directory
        self.name = name
        self.module = module
        self.port = port
        self.connect_tool = f"{name}_connect"
        self.quit_tool = f"{name}_quit"
        self.model_tools = model_tools - {self.connect_tool, self.quit_tool}
        self.pending = asyncio.Queue()
        self.task = None
        self.connected = False
        self.tools = []

    async def call(self, name, arguments, start_task=None, approve=None):
        if name == self.connect_tool:
            try:
                host = normalize_host(arguments.get("host"))
                port = arguments.get("port", self.port)
                if type(port) is not int or not 1 <= port <= 65535:
                    raise ValueError("Port must be between 1 and 65535.")
            except ValueError as error:
                return str(error)
            if host not in LOCAL_HOSTS:
                if self.name != "ftp":
                    return f"{self.name} connections from the terminal must use localhost."
                if approve is None or not await approve(f"Connect using plain FTP to {host!r} on port {port}"):
                    return DECLINED
            arguments = {**arguments, "host": host, "port": port}
            if (self.task is None or self.task.done()) and start_task is not None:
                self.task = start_task(self.serve())
        elif not self.connected or self.task is None or self.task.done():
            return f"No {self.name} connection. Use /service {self.name} <host> to connect."
        if name not in {self.connect_tool, self.quit_tool} | self.model_tools or self.task is None:
            return "MCP tool unavailable."
        if name in FTP_TRANSFERS:
            try:
                arguments, action = ftp_transfer(self.directory, name, arguments)
            except (OSError, RuntimeError, ValueError) as error:
                return str(error)
            if approve is None or not await approve(action):
                return DECLINED

        result = asyncio.get_running_loop().create_future()
        self.pending.put_nowait((name, arguments, result))
        try:
            return await asyncio.wait_for(result, timeout=25)
        except TimeoutError:
            return f"{self.name} MCP did not respond in time."

    async def serve(self):
        params = StdioServerParameters(
            command=sys.executable,
            args=["-m", self.module],
            cwd=self.directory,
            env={"PATH": os.environ.get("PATH", os.defpath)},
        )
        try:
            # Keep server diagnostics outside the full-screen terminal.
            with TemporaryFile(mode="w+", encoding="utf-8") as stderr:
                async with stdio_client(params, errlog=stderr) as (read, write):
                    async with ClientSession(read, write, read_timeout_seconds=timedelta(seconds=15)) as session:
                        await session.initialize()
                        advertised = {tool.name: tool for tool in (await session.list_tools()).tools}
                        self.tools = [
                            {"type": "function", "function": {
                                "name": tool.name,
                                "description": tool.description or "",
                                "parameters": tool.inputSchema,
                            }}
                            for tool in advertised.values() if tool.name in self.model_tools
                        ]
                        while True:
                            name, args, result = await self.pending.get()
                            if result.cancelled():
                                continue
                            try:
                                if name not in advertised:
                                    text = f"MCP tool {name} is unavailable."
                                else:
                                    reply = await session.call_tool(name, arguments=args)
                                    text = "\n".join(
                                        part.text for part in reply.content if part.type == "text"
                                    )
                                    if name == self.connect_tool:
                                        password = args.get("password")
                                        if isinstance(password, str) and password:
                                            text = text.replace(password, "[redacted]")
                                        if not reply.isError:
                                            self.connected = True
                                    elif name == self.quit_tool and not reply.isError:
                                        self.connected = False
                            except Exception:
                                text = f"{self.name} MCP could not complete the request."
                            if not result.done():
                                result.set_result(text or "(empty response)")
        except Exception:
            pass
        finally:
            self.connected = False
            self.tools = []
            while not self.pending.empty():
                _, _, result = self.pending.get_nowait()
                if not result.done():
                    result.set_result(f"Could not start or reach the {self.name} MCP server.")
