import json

from setting.excute import functions


# def validate_tool_call(tool: dict) -> dict:

#     try:
#         name = tool["function"]["name"]

#         if name not in functions:
#             raise ValueError("Function not available")

#         arguments = json.loads(
#             tool["function"]["arguments"]
#         )

#         if not isinstance(arguments, dict):
#             raise ValueError("Invalid arguments")

#         result = functions[name](**arguments)

#         if result.get("status") == "cancelled":
#                 message = "Operation cancelled by user."
#                 print(f"AI: {message}")
#         return {
#             "status": "pending_approval",
#             "name": name,
#             "arguments": arguments
#         }

#     except Exception as error:
#         return {
#             "status": "error",
#             "message": str(error)
#         }


def validate_tool_call(tool: dict) -> dict:
    try:
        name = tool["function"]["name"]

        if name not in functions:
            raise ValueError("Function not available")

        arguments = json.loads(tool["function"]["arguments"])

        if not isinstance(arguments, dict):
            raise ValueError("Invalid arguments")

        result = functions[name](**arguments)

        # keep the original arguments so the UI can display them
        result["name"] = name
        result["arguments"] = arguments
        return result

    except Exception as error:
        return {"status": "error", "message": str(error)}