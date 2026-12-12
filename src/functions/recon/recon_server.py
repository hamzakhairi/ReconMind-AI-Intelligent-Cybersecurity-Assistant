"""
MCP server exposing a single nmap tool.
Run standalone for testing: python recon_server.py
"""
import asyncio
import ipaddress
import shlex

from mcp.server.fastmcp import FastMCP

mcp = FastMCP("recon")

# Only allow private / lab ranges by default — HTB/THM VPN targets live here.
# ALLOWED_NETS = [
#     ipaddress.ip_network("10.0.0.0/8"),
#     ipaddress.ip_network("172.16.0.0/12"),
#     ipaddress.ip_network("192.168.0.0/16"),
# ]


# def target_allowed(host: str) -> bool:
#     try:
#         ip = ipaddress.ip_address(host)
#     except ValueError:
#         return True  # hostnames (e.g. HTB's *.htb) pass through; DNS resolves at scan time
#     return any(ip in net for net in ALLOWED_NETS)


@mcp.tool()
async def nmap_scan(target: str, ports: str = "1-1000", fast: bool = True) -> str:
    """
    Run an nmap scan against a single host.
    target: IP or hostname (lab VPN range only).
    ports: e.g. "1-1000" or "22,80,445".
    fast: True = -T4 -sV top ports, False = fuller -A scan.
    """
    # if not target_allowed(target):
    #     return "Error: target outside allowed lab ranges."

    args = ["nmap", "-Pn", "-p", ports]
    args += ["-T4", "-sV"] if fast else ["-T4", "-A"]
    args.append(target)

    proc = await asyncio.create_subprocess_exec(
        *args,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=180)
    except asyncio.TimeoutError:
        proc.kill()
        return "Error: scan timed out."

    if proc.returncode != 0:
        return f"nmap failed:\n{stderr.decode(errors='replace')}"

    return stdout.decode(errors="replace")


if __name__ == "__main__":
    mcp.run()