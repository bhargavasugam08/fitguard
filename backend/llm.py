import json
import os
from typing import Type, TypeVar

from dotenv import load_dotenv
from litellm import Router
from pydantic import BaseModel

load_dotenv()

T = TypeVar("T", bound=BaseModel)

_GROQ_KEYS = [os.getenv(f"GROQ_API_KEY_{i}") for i in range(1, 5)]
_GROQ_KEYS = [k for k in _GROQ_KEYS if k]
_GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

if not _GROQ_KEYS:
    raise RuntimeError("No GROQ_API_KEY_* found in .env")

_MODEL_LIST = []
for key in _GROQ_KEYS:
    for alias, model in (
        ("fit-primary", "groq/openai/gpt-oss-120b"),
        ("fit-fast", "groq/openai/gpt-oss-20b"),
    ):
        _MODEL_LIST.append(
            {
                "model_name": alias,
                "litellm_params": {
                    "model": model,
                    "api_key": key,
                    "rpm": 10,
                    "tpm": 8000,
                },
            }
        )

_ROUTER_FALLBACKS = []
if _GEMINI_API_KEY:
    for alias, model in (
        ("fit-primary", "gemini/gemini-2.5-flash"),
        ("fit-fast", "gemini/gemini-3.5-flash-lite"),
    ):
        _MODEL_LIST.append(
            {
                "model_name": f"{alias}-gemini",
                "litellm_params": {"model": model, "api_key": _GEMINI_API_KEY},
            }
        )
        _ROUTER_FALLBACKS.append({alias: [f"{alias}-gemini"]})

router = Router(
    model_list=_MODEL_LIST,
    fallbacks=_ROUTER_FALLBACKS,
    routing_strategy="usage-based-routing-v2",
    num_retries=2,
)


def chat_text(
    model_alias: str,
    system_prompt: str,
    user_prompt: str,
    temperature: float = 0.2,
) -> str:
    resp = router.completion(
        model=model_alias,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        temperature=temperature,
    )
    return resp.choices[0].message.content or ""


def chat_structured(
    model_alias: str,
    system_prompt: str,
    user_prompt: str,
    schema: Type[T],
    temperature: float = 0.0,
) -> T:
    schema_json = json.dumps(schema.model_json_schema())
    sys_msg = (
        f"{system_prompt}\n\n"
        f"Respond ONLY with valid JSON matching this schema:\n{schema_json}"
    )
    resp = router.completion(
        model=model_alias,
        messages=[
            {"role": "system", "content": sys_msg},
            {"role": "user", "content": user_prompt},
        ],
        temperature=temperature,
        response_format={"type": "json_object"},
    )
    raw = resp.choices[0].message.content or "{}"
    return schema.model_validate_json(raw)