import json
import os
from dotenv import load_dotenv

load_dotenv()

CONVERSATION = os.getenv("CONVERSATION")

def read_messages() -> list :
    with open(CONVERSATION, "r", encoding="utf-8") as f:
        return json.load(f)


def clear_messages():
    messages = read_messages()
    messages = [
        message for message in messages
        if message["role"] == "system"
    ]
    with open(CONVERSATION, "w", encoding="utf-8") as f:
        json.dump(messages, f, indent=4, ensure_ascii=False)


def append_message(message : dict):
    messages = read_messages()
    messages.append(message)
    with open(CONVERSATION, "w", encoding="utf-8") as f:
        json.dump(messages, f, indent=4, ensure_ascii=False)
