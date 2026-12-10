from prompt_toolkit import Application
from prompt_toolkit.layout import Layout, HSplit
from prompt_toolkit.widgets import TextArea, Frame
from prompt_toolkit.key_binding import KeyBindings
from prompt_toolkit.history import InMemoryHistory
from prompt_toolkit.styles import Style
from prompt_toolkit.document import Document
from core.processor import process_message
from core import state



output = TextArea(
    text="Welcome to ReconMind AI\n\n",
    read_only=True,
    scrollbar=True,
    wrap_lines=True,
    focusable=True
)

user_input = TextArea(
    height=3,
    prompt="❯ ",
    multiline=False,
    history=InMemoryHistory(),
    wrap_lines=True
)


pending_approval = None   # now a dict: {"command":..., "reason":...}




def request_approval(command, reason):
    global pending_approval
    pending_approval = {"command": command, "reason": reason}
    add_output("\n[APPROVAL REQUIRED]")
    add_output(f"Command: {command}\nReason: {reason}")
    add_output("Confirm? [Y/N]: ")

def handle_approval(message):
    global pending_approval

    if pending_approval is None:
        return False

    answer = message.strip().lower()

    if answer not in {"y", "n"}:
        add_output("Please enter Y or N.")
        return True

    pending = pending_approval
    pending_approval = None

    if answer == "n":
        state.user_approved = False
        add_output("Operation cancelled by user.")
        return True

    state.user_approved = True

    add_output("Operation approved by user.")
    add_output(f"Command: {pending['command']}")
    add_output(f"Reason: {pending['reason']}")

    return True

# def handle_approval(message):
#     global pending_approval, user_approved
#     if pending_approval is None:
#         return False

#     answer = message.strip().lower()
#     if answer not in {"y", "n"}:
#         add_output("Please enter Y or N.")
#         return True

#     # pending, pending_approval = pending_approval, None

#     # if answer == "n":
#     #     add_output("Operation cancelled by user.")

#     # # else:
#     # #     from tools.excute_commands.excute_command import execute_command
#     # #     result = execute_command(pending["command"], pending["reason"], approved=True)
#     # #     add_output(f"Result:\n{result.get('stdout') or result.get('message', '')}")
#     # return True
#     user_approved = answer == "y"
#     pending_approval = None

#     if user_approved:
#         add_output("Operation approved by user.")
#         state.user_approved = True
#     else:
#         add_output("Operation cancelled by user.")

#     return True

def stream_output(chunk):
    add_output(chunk, newline=False)

def add_output(text, newline=True):
    new_text = output.buffer.text + text

    if newline:
        new_text += "\n"

    output.buffer.set_document(
        Document(
            text=new_text,
            cursor_position=len(new_text)
        ),
        bypass_readonly=True
    )

    app.invalidate()


def handle_input(buffer):

    message = buffer.text.strip()

    if not message:
        return False

    if message.lower() == "exit":
        app.exit()
        return False

    add_output(f"You: {message}")

    if handle_approval(message):
        return False

    response = process_message(message)

    if isinstance(response, list):

        for result in response:

            status = result.get("status")

            if status == "pending_approval":

                request_approval(
                    result.get("command", ""),
                    result.get("reason", "")
                )

                return False

            add_output(f"AI: {result.get("stdout", "")}\n")

        return False

    add_output(f"AI: {response}\n")

    return False


# def handle_input(buffer):

#     message = buffer.text.strip()

#     if not message:
#         return False

#     if message.lower() == "exit":
#         app.exit()
#         return False

#     add_output(f"You: {message}")

#     if handle_approval(message):
#         return False

#     response = process_message(message)

#     if isinstance(response, list):
#         for result in response:
#             status = result.get("status")

#             if status == "pending_approval":
#                 request_approval(
#                     f"Command: {result.get('command', '')}\n"
#                     f"Reason: {result.get('reason', '')}"
#                 )
#                 return False

#             add_output(f"AI: {result}\n")
#         return False

#     add_output(f"AI: {response}\n")
#     return False


# user_input.accept_handler = handle_input
user_input.buffer.accept_handler = handle_input


root = HSplit([
    output,
    Frame(user_input, title="Message")
])


bindings = KeyBindings()


@bindings.add("c-c")
def exit_app(event):
    event.app.exit()


style = Style.from_dict({
    "frame.border": "#666666",
    "frame.label": "#00ff88"
})


app = Application(
    layout=Layout(
        root,
        focused_element=user_input
    ),
    key_bindings=bindings,
    style=style,
    full_screen=True,
    mouse_support=True
)


def run():
    app.run()