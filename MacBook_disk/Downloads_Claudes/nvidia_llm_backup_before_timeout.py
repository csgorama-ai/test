"""Random NVIDIA NIM key loader — single shared module for all Claudes projects."""
from __future__ import annotations

import json
import os
import random
import sys
from pathlib import Path
from typing import Callable, Optional, Tuple

from openai import OpenAI

CLAUDES_ROOT = Path(__file__).resolve().parent
_DEFAULT_NVIDIA_KEYS_DIR = CLAUDES_ROOT / "nvidia_keys"
NVIDIA_KEYS_DIR = Path(os.environ.get("NVIDIA_KEYS_DIR", str(_DEFAULT_NVIDIA_KEYS_DIR)))
NVIDIA_BASE_URL = "https://integrate.api.nvidia.com/v1"
NVIDIA_MODEL = "meta/llama-3.3-70b-instruct"


def bootstrap(start: Path | str | None = None) -> Path:
    """Put the shared Claudes root on sys.path (for `from nvidia_llm import ...`)."""
    root = str(CLAUDES_ROOT)
    if root not in sys.path:
        sys.path.insert(0, root)
    if not NVIDIA_KEYS_DIR.is_dir():
        raise FileNotFoundError(f"Shared NVIDIA keys not found: {NVIDIA_KEYS_DIR}")
    return CLAUDES_ROOT


def register_shared_nvidia_path(start: Path | str | None = None) -> Path:
    """Call before importing nvidia_llm from scripts in subfolders under Claudes/."""
    start_path = Path(start or __file__).resolve()
    for candidate in start_path.parents:
        if candidate == CLAUDES_ROOT:
            return bootstrap()
    return bootstrap()

def discover_nvidia_key_files() -> list[Path]:
    if not NVIDIA_KEYS_DIR.is_dir():
        raise FileNotFoundError(f"NVIDIA keys directory not found: {NVIDIA_KEYS_DIR}")
    key_files: list[Path] = []
    for path in sorted(NVIDIA_KEYS_DIR.glob("*.json")):
        name = path.name
        if name.startswith(("_", ".")) or ".example" in name.lower():
            continue
        if name == "expired_keys.json":
            continue
        key_files.append(path)
    if not key_files:
        raise FileNotFoundError(f"No NVIDIA key JSON files found in {NVIDIA_KEYS_DIR}")
    return key_files


def load_nvidia_key(key_path: Path) -> dict:
    with open(key_path, encoding="utf-8-sig") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError(f"Invalid key file (not a JSON object): {key_path}")
    api_key = (data.get("api_key") or "").strip()
    if not api_key.startswith("nvapi-"):
        raise ValueError(f"Missing or invalid api_key in {key_path}")
    return {
        "key_id": key_path.name,
        "api_key": api_key,
        "model": (data.get("model") or NVIDIA_MODEL).strip(),
        "base_url": (data.get("base_url") or NVIDIA_BASE_URL).strip(),
    }


def pick_random_nvidia_key() -> dict:
    key_path = random.choice(discover_nvidia_key_files())
    return load_nvidia_key(key_path)


def create_nvidia_client(
    log_fn: Optional[Callable[[str], None]] = print,
) -> tuple[OpenAI, dict]:
    key = pick_random_nvidia_key()
    if log_fn:
        log_fn(f"NVIDIA key selected: {key['key_id']} model={key['model']}")
    client = OpenAI(api_key=key["api_key"], base_url=key["base_url"])
    return client, key


def nvidia_chat(
    user_prompt: str,
    system_prompt: str | None = None,
    *,
    max_tokens: int = 150,
    temperature: float = 0.7,
    log_fn: Optional[Callable[[str], None]] = print,
) -> Tuple[str, str]:
    """Call NVIDIA NIM with a random key. Returns (text, key_id)."""
    key = pick_random_nvidia_key()
    if log_fn:
        log_fn(f"NVIDIA key selected: {key['key_id']} model={key['model']}")
    client = OpenAI(api_key=key["api_key"], base_url=key["base_url"])
    messages = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": user_prompt})
    response = client.chat.completions.create(
        model=key["model"],
        messages=messages,
        max_tokens=max_tokens,
        temperature=temperature,
    )
    text = (response.choices[0].message.content or "").strip()
    return text, key["key_id"]
