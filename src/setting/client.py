from openai import OpenAI
from dotenv import load_dotenv
import os


load_dotenv()

client = OpenAI(
    base_url="https://api.groq.com/openai/v1",
    api_key=os.getenv("GROQ_API_KEY")
)


MODEL = "openai/gpt-oss-120b"
MAX_STEPS = 15
OPTIONS = {
    "temperature": 0,
    "max_completion_tokens": 2048
}


