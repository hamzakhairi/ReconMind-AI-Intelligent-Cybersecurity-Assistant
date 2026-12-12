"""Discover and call MCP tools within a turn-scoped stdio session."""

import asyncio
from contextlib import asynccontextmanager
import json
import os
import shlex
import signal
import subprocess

from dotenv import dotenv_values


ALLOWED_TOOLS = {"list_directory", "directory_tree", "list_allowed_directories"}


def convert_tools(mcp_tools):
    return [
        {
            "type": "function",
            "function": {
                "name": tool["name"],
                "description": tool.get("description") or "",
                "parameters": tool["inputSchema"],
            },
        }
        for tool in mcp_tools
        if tool["name"] in ALLOWED_TOOLS
    ]


class McpSession:
    def __init__(self, process, cancelled):
        self.process = process
        self.cancelled = cancelled
        self.request_id = 0
        self.tools = []

    async def send(self, message):
        self.process.stdin.write(json.dumps({"jsonrpc": "2.0", **message}).encode() + b"\n")
        await self.process.stdin.drain()

    async def request(self, method, params=None):
        self.request_id += 1
        identifier = self.request_id
        async with asyncio.timeout(15):
            await self.send({"id": identifier, "method": method, "params": params or {}})
            line_task = asyncio.create_task(self.process.stdout.readline())
            try:
                while not self.cancelled.is_set():
                    ready, _ = await asyncio.wait({line_task}, timeout=0.1)
                    if not ready:
                        continue
                    line = line_task.result()
                    if not line:
                        raise ValueError("MCP connection closed.")
                    response = json.loads(line)
                    if response.get("id") == identifier:
                        if "error" in response:
                            raise ValueError("MCP request failed.")
                        return response["result"]
                    line_task = asyncio.create_task(self.process.stdout.readline())
                raise ValueError("MCP request cancelled.")
            finally:
                line_task.cancel()
                await asyncio.gather(line_task, return_exceptions=True)

    async def initialize(self):
        await self.request("initialize", {
            "protocolVersion": "2024-11-05",
            "capabilities": {},
            "clientInfo": {"name": "ai-agent", "version": "0.1.0"},
        })
        await self.send({"method": "notifications/initialized"})
        cursor = None
        while True:
            result = await self.request("tools/list", {"cursor": cursor} if cursor else None)
            self.tools.extend(convert_tools(result["tools"]))
            cursor = result.get("nextCursor")
            if not cursor:
                return

    async def call(self, name, arguments):
        if not any(tool["function"]["name"] == name for tool in self.tools):
            return "Tool unavailable in this session."
        try:
            result = await self.request("tools/call", {"name": name, "arguments": arguments})
            if result.get("isError"):
                return "Filesystem MCP reported that the operation failed."
            text = "\n".join(item["text"] for item in result["content"] if item.get("type") == "text")
        except (OSError, ValueError, KeyError, TypeError, AttributeError, TimeoutError):
            return "Filesystem MCP did not return a result."
        if len(text) > 24000:
            return text[:24000] + "\n[Listing truncated. Ask for a smaller directory.]"
        return text or "(empty directory)"


@asynccontextmanager
async def process_tools(directory, cancelled):
    config = dotenv_values(directory / ".env", interpolate=False)
    override = os.getenv("FILESYSTEM_MCP_COMMAND") or config.get("FILESYSTEM_MCP_COMMAND")
    child_env = {
        key: value for key, value in os.environ.items()
        if key in {"PATH", "HOME", "USERPROFILE", "SystemRoot", "TEMP", "TMPDIR", "LANG"}
    }
    process = None
    session = None
    try:
        try:
            command = shlex.split(override) if override else ["npx", "-y", "@modelcontextprotocol/server-filesystem"]
            if not command:
                raise ValueError("Missing MCP server command.")
            process = await asyncio.create_subprocess_exec(
                *command, str(directory), cwd=directory, env=child_env,
                stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                stderr=subprocess.DEVNULL, limit=2**22, start_new_session=True,
            )
            candidate = McpSession(process, cancelled)
            await candidate.initialize()
            session = candidate
        except (OSError, ValueError, KeyError, TypeError, AttributeError, TimeoutError):
            pass
        yield session
    finally:
        if process is not None:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            await process.communicate()
