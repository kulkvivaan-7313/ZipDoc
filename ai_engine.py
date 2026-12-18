from huggingface_hub import InferenceClient
from dotenv import load_dotenv
import os

load_dotenv()
token = os.getenv("HF_TOKEN")
client = InferenceClient(token=token)

if not token:
    raise ValueError("HF_TOKEN was not found in .env")

