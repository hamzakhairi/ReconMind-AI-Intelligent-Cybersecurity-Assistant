from conversation.read_jsonfile import clear_messages
# from wherever your resume function lives:
# from conversation.summary import resume_messages


COMMANDS = {
    "/clear":  "Clear the conversation",
    "/resume": "Summarize the conversation to save tokens",
    "/btw":    "Add a side note",
    "/help":   "Show all commands",
    "/exit":   "Quit",
}


def handle_builtin_command(command: str):
    command = command.strip().lower()

    if not command:
        return True, ""

    if command in ("exit", "/exit"):
        return True, "Goodbye!"

    if command in ("clear", "/clear"):
        clear_messages()
        return True, "Conversation history cleared."

    # if command in ("resume", "/resume"):
    #     summary = resume_messages()   # your existing function
    #     return True, "Conversation compacted."

    if command == "/help":
        return True, "Commands:\n" + "\n".join(
        f"  {name:<9}{desc}" for name, desc in COMMANDS.items()
        )

    if command.startswith("/"):
        return True, f"Unknown command: {command} (try /help)"

    return False, None