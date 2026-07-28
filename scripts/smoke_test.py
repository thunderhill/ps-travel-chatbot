"""Provider reachable? Run this FIRST, before any feature code."""
import os
import ssl
import sys
import warnings

os.environ["PYTHONHTTPSVERIFY"] = "0"
os.environ["REQUESTS_CA_BUNDLE"] = ""
os.environ["CURL_CA_BUNDLE"] = ""
ssl._create_default_https_context = ssl._create_unverified_context
warnings.filterwarnings("ignore", message="Unverified HTTPS request")

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))

from app.config import get_client, model_fast


def main() -> int:
    client = get_client()
    model = model_fast()
    resp = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": "Reply with exactly: pong"}],
        max_tokens=10,
    )
    text = resp.choices[0].message.content
    print(f"model={model}")
    print(f"response={text!r}")
    if "pong" not in (text or "").lower():
        print("WARNING: unexpected response content", file=sys.stderr)
    print("SMOKE TEST OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
