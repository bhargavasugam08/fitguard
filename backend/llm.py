import json
import os
from typing import Type, TypeVar

from dotenv import load_dotenv
from litellm import Router
from pydantic import BaseModel

load_dotenv()

T = TypeVar("T", bound=BaseModel)

_GROQ_KEYS = [
    os.getenv("GROQ_API_KEY_1"),
    os.getenv("GROQ_API_KEY_2"),
    os.getenv("GROQ_API_KEY_3"),
    os.getenv("GROQ_API_KEY_4"),
]
_GROQ_KEYS = [k for k in _GROQ_KEYS if k]
_GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

if not _GROQ_KEYS:
    raise RuntimeError("No GROQ_API_KEY_* found in .env")

_MODEL_LIST = []
for idx, key in enumerate(_GROQ_KEYS, start=1):
    _MODEL_LIST.append(
        {
            "model_name": "fit-primary",
            "litellm_params": {
                "model": "groq/openai/gpt-oss-120b",
                "api_key": key,
            },
        }
    )
    _MODEL_LIST.append(
        {
            "model_name": "fit-fast",
            "litellm_params": {
                "model": "groq/openai/gpt-oss-20b",
                "api_key": key,
            },
        }
    )

_ROUTER_FALLBACKS = []
if _GEMINI_API_KEY:
    _MODEL_LIST.append(
        {
            "model_name": "fit-primary-gemini",
            "litellm_params": {
                "model": "gemini/gemini-2.5-flash",
                "api_key": _GEMINI_API_KEY,
            },
        }
    )
    _ROUTER_FALLBACKS.append({"fit-primary": ["fit-primary-gemini"]})

router = Router(
    model_list=_MODEL_LIST,
    fallbacks=_ROUTER_FALLBACKS,
    routing_strategy="simple-shuffle",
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