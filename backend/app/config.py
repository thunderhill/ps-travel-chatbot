"""Client + model resolution, read from env. No I/O at import time."""
import os
from functools import lru_cache

import httpx
from openai import OpenAI  # NOT AzureOpenAI — see docs/../TCS-GATEWAY.md


@lru_cache(maxsize=1)
def get_client() -> OpenAI:
    key = os.environ.get("OPENAI_API_KEY") or os.environ.get("AZURE_GENAI_API_KEY", "")
    if not key:
        raise EnvironmentError("OPENAI_API_KEY not set — did load_dotenv() run?")
    base_url = os.environ.get("OPENAI_BASE_URL", "https://genailab.tcs.in")
    return OpenAI(
        api_key=key,
        base_url=base_url.rstrip("/") + "/v1",
        http_client=httpx.Client(verify=False, timeout=120.0),
    )


def model_main() -> str:
    return os.environ.get("LLM_MODEL_MAIN", "genailab-maas-gpt-4o")


def model_fast() -> str:
    return os.environ.get("LLM_MODEL_FAST", "azure/genailab-maas-gpt-4o-mini")


def model_guardrail() -> str:
    return os.environ.get("LLM_MODEL_GUARDRAIL", "azure/genailab-maas-gpt-4.1-nano")


def model_eval() -> str:
    return os.environ.get("LLM_MODEL_EVAL", "genailab-maas-gpt-5.4-mini")


def neo4j_config() -> tuple[str, str, str]:
    return (
        os.environ.get("NEO4J_URI", "bolt://localhost:7687"),
        os.environ.get("NEO4J_USER", "neo4j"),
        os.environ.get("NEO4J_PASSWORD", "travelchatbot123"),
    )
