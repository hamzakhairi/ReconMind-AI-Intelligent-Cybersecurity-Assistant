from setting.client import client, MODEL, OPTIONS

def chat(messages, tools=None, on_chunk=None):

    params = {
        "model": MODEL,
        "messages": messages,
        "stream": True,
        **OPTIONS
    }

    if tools:
        params["tools"] = tools
        params["tool_choice"] = "auto"
    else:
        params["tool_choice"] = "none"

    with open("debug.log", "a") as file:
        file.write(
            str([
                tool["function"]["name"]
                for tool in params.get("tools", [])
            ]) + "\n"
        )
        file.write(
            f"Tool choice: {params.get('tool_choice')}\n\n"
        )
    stream = client.chat.completions.create(**params)

    content = ""
    tool_calls = {}

    for chunk in stream:

        if not chunk.choices:
            continue

        delta = chunk.choices[0].delta

        # Handle streaming text
        if delta.content:

            content += delta.content

            if on_chunk is not None:
                on_chunk(delta.content)

        # Collect tool call data
        if delta.tool_calls:

            for call in delta.tool_calls:

                index = call.index

                if index not in tool_calls:
                    tool_calls[index] = {
                        "id": "",
                        "type": "function",
                        "function": {
                            "name": "",
                            "arguments": ""
                        }
                    }

                current = tool_calls[index]

                if call.id:
                    current["id"] += call.id

                if call.function:

                    if call.function.name:
                        current["function"]["name"] += (
                            call.function.name
                        )

                    if call.function.arguments:
                        current["function"]["arguments"] += (
                            call.function.arguments
                        )

    return content, [
        tool_calls[index]
        for index in sorted(tool_calls)
    ]