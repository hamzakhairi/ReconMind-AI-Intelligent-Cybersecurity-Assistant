import subprocess
import shlex
import re
# from prompt_toolkit.shortcuts import yes_no_dialog
from workspace import WORKSPACE
from core import state
import os
import signal
import threading


DANGEROUS_COMMANDS = {
    # File modification and deletion
    "rm", "rmdir", "mv", "cp", "touch",
    "mkdir", "tee", "truncate", "shred",
    "sed", "dd", "unlink",

    # Permissions and privileges
    "sudo", "su", "chmod", "chown",
    "chgrp", "setfacl",

    # System operations
    "shutdown", "reboot", "poweroff",
    "systemctl", "service", "kill", "pkill",

    # Disk operations
    "mkfs", "fdisk", "parted",
    "mount", "umount",

    # Package management
    "apt", "apt-get", "dpkg", "pip",
    "pip3", "npm", "dnf", "pacman",

    # Shells and code execution
    "bash", "sh", "zsh", "fish",
    "python", "python3", "perl", "ruby",
    "node", "eval", "exec",

    # Network and external operations
    "curl", "wget", "ssh", "scp",
    "rsync", "nc", "ncat",

    # Other potentially sensitive commands
    "git", "docker", "crontab",
    "find", "xargs", "awk"
}


def run_streaming(command: str, timeout: int = 120):
    emit = state.on_event or (lambda kind, text: None)
    emit("start", command)

    proc = subprocess.Popen(
        command,
        cwd=WORKSPACE,
        shell=True,
        executable="/bin/bash",
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,          # errors appear in the same live stream
        text=True,
        bufsize=1,
        start_new_session=True,            # lets us kill the whole process group
        env={"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"},
    )
    state.current_proc = proc

    timed_out = []

    def kill():
        timed_out.append(True)
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass

    timer = threading.Timer(timeout, kill)
    timer.start()

    lines = []
    try:
        for line in proc.stdout:           # arrives line by line, live
            line = line.rstrip("\n")
            lines.append(line)
            emit("line", line)
        proc.wait()
    finally:
        timer.cancel()
        state.current_proc = None

    if timed_out:
        return {"status": "error", "message": f"Command timed out after {timeout}s",
                "stdout": "\n".join(lines), "streamed": True}

    return {
        "status": "success" if proc.returncode == 0 else "error",
        "stdout": "\n".join(lines),
        "stderr": "",
        "returncode": proc.returncode,
        "streamed": True,                  # tells the UI it was already printed
    }

# async def confirm_action(title: str, message: str) -> bool:

#     result = await yes_no_dialog(
#         title=title,
#         text=message,
#         yes_text="Yes",
#         no_text="No"
#     ).run_async()

#     return result is True

# def request_approval(command: str, reason: str) -> bool:

#     print("\n[APPROVAL REQUIRED]")
#     print(f"Command: {command!r}")
#     print(f"Reason: {reason!r}")
#     print(f"Workspace: {WORKSPACE}")

#     answer = input("Execute? [Y/N]: ").strip().lower()

#     return answer == "y"




def execute_command(command: str, reason: str):

    try:
        with open("debug.log", "a", encoding="utf-8") as file:
            file.write("i am in execute_command function\n")
        if not command.strip():
            raise ValueError("Empty command")

        # Automatically approve only simple, known read-only commands.
        safe = command.strip() in {
            "ls", "ls -l", "ls -la", "pwd",
            "whoami", "date"
        }

        tokens = re.findall(r"[\w.-]+", command)

        dangerous = any(
            token in DANGEROUS_COMMANDS
            for token in tokens
        )
# "APPROVAL REQUIRED" , 
        # if dangerous or not safe:
        #     approved = request_approval(f"Command: {command} Reason: {reason}")
        #     if not approved:
        #         return {
        #             "status": "cancelled",
        #             "message": "Rejected by user" 
        #         }
        with open("debug.log", "a", encoding="utf-8") as file:
            file.write("enter \n")
        
        if (dangerous or not safe) :
            if not state.user_approved:
                return {
                    "status": "pending_approval",
                    "command": command,
                    "reason": reason,
                    "message": "Confirm? [Y/N]"
                }
        with open("debug.log", "a", encoding="utf-8") as file:
            file.write("end \n")
        # result = subprocess.run(
        #     command,
        #     cwd=WORKSPACE,
        #     capture_output=True,
        #     text=True,
        #     shell=True,
        #     executable="/bin/bash",
        #     timeout=30,
        #     env={
        #         "PATH": "/usr/bin:/bin",
        #         "LANG": "C.UTF-8"
        #     }
        # )

        # print("\n[DEBUG STDOUT]")
        # print(result.stdout)

        # print("\n[DEBUG STDERR]")
        # print(result.stderr)

        # print("\n[DEBUG EXIT CODE]")
        # print(result.returncode)

        # print("\n[DEBUG OUTPUT LENGTH]")
        # print(len(result.stdout))

        return run_streaming(command)

    except subprocess.TimeoutExpired:
        return {
            "status": "error",
            "message": "Command timed out"
        }

    except Exception as error:
        return {
            "status": "error",
            "message": str(error)
        }
    finally:
        state.user_approved = False