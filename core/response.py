import json
from setting.chat import chat
from conversation.read_jsonfile import read_messages, append_message
from tool_schema.tool_schema import TOOLS
from core.excute_the_commands import validate_tool_call

def save_tool_result(tool_call_id, result):
    append_message({
        "role": "tool",
        "tool_call_id": tool_call_id,
        "content": json.dumps(result)
    })


def get_ai_response(on_chunk=None):
    messages = read_messages()

    content, tool_calls = chat(
            messages,
            tools=TOOLS,
            on_chunk=on_chunk
        )


    if tool_calls:
        # save what the assistant asked for
        append_message({
            "role": "assistant",
            "content": content or "",
            "tool_calls": tool_calls
        })

        results = []
        for tool in tool_calls:
            validation = validate_tool_call(tool)
            validation["tool_call_id"] = tool["id"]

            # auto-run or error: save now. Pending ones are saved after the user answers.
            if validation.get("status") != "pending_approval":
                save_tool_result(tool["id"], validation)

            results.append(validation)

        return results

    response = content or ""
    append_message({"role": "assistant", "content": response})
    return response