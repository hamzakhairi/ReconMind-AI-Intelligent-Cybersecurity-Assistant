TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "execute_command",
            "description": (
                "Execute a Linux command inside the workspace. "
                "Explain why the command is necessary. "
                "Sensitive commands require user approval."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "command": {
                        "type": "string",
                        "description": "Complete Linux command"
                    },
                    "reason": {
                        "type": "string",
                        "description": (
                            "Explain why this command is needed "
                            "and what it will change"
                        )
                    }
                },
                "required": ["command", "reason"]
            }
        }
    }
]
