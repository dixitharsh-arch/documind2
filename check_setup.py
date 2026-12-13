import os
from dotenv import load_dotenv

load_dotenv()  # reads .env into environment variables

if os.getenv("OPENAI_API_KEY"):
    print("API key found")
else:
    print("Setup works. No API key yet.")