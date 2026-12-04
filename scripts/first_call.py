"""First test call to the Azure OpenAI `chat` deployment.

Run: uv run python scripts/first_call.py
"""

import os

from dotenv import load_dotenv
from openai import AzureOpenAI

load_dotenv()  # reads .env from the project root into environment variables

client = AzureOpenAI(
    azure_endpoint=os.environ["AZURE_OPENAI_ENDPOINT"],
    api_key=os.environ["AZURE_OPENAI_API_KEY"],
    api_version=os.environ["AZURE_OPENAI_API_VERSION"],
)

# On Azure, `model` is the DEPLOYMENT name (here: "chat"), not "gpt-4.1-mini".
response = client.chat.completions.create(
    model=os.environ["AZURE_OPENAI_CHAT_DEPLOYMENT"],
    messages=[
        {"role": "system", "content": "You are a helpful assistant. Answer briefly."},
        {"role": "user", "content": "In one sentence, what is RAG in AI?"},
    ],
    max_tokens=100,
)

print("Model  :", response.model)
print("Reply  :", response.choices[0].message.content)
u = response.usage
print(f"Tokens : prompt={u.prompt_tokens}, completion={u.completion_tokens}, total={u.total_tokens}")
