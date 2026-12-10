from core.builtin import handle_builtin_command
from core.response import get_ai_response
from conversation.read_jsonfile import append_message
from retriever import search_skill


def process_message(user_prompt: str, on_chunk=None) -> str:

    try:
        user_prompt = user_prompt.strip()

        handled, response = handle_builtin_command(
            user_prompt
        )

        if handled:
            return response

        skill = search_skill(user_prompt)

        with open("debug.log", "a", encoding="utf-8") as file:
            file.write(f"Skill found: {bool(skill)}\n")
        append_message({
            "role": "user",
            "content": f"""
            Retrieved skill:
            {skill or "No relevant skill found."}
            User request:
            {user_prompt}
            """})
        return get_ai_response(
            on_chunk=on_chunk
        )

    except EOFError:
        return "Goodbye!"

    except Exception as error:
        return f"Error: {error}"