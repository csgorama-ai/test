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
# Vendored layout: .../shared/LinkedIn_JobsAutomation/suite_scripts/src/nvidia_llm.py
# parents[3] == shared/
_SHARED_ROOT = Path(__file__).resolve().parents[3]
_DEFAULT_NVIDIA_KEYS_DIR = (
    _SHARED_ROOT / "nvidia_keys"
    if (_SHARED_ROOT / "nvidia_keys").is_dir()
    else Path(r"E:\Claudes\nvidia keys2")
)
NVIDIA_KEYS_DIR = Path(os.environ.get("NVIDIA_KEYS_DIR", str(_DEFAULT_NVIDIA_KEYS_DIR)))
NVIDIA_BASE_URL = "https://integrate.api.nvidia.com/v1"
NVIDIA_MODEL = "meta/llama-3.2-11b-vision-instruct"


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
    keys_dir_1 = Path(r"E:\Claudes\nvidia keys")
    keys_dir_2 = Path(r"E:\Claudes\nvidia keys2")
    folders = [NVIDIA_KEYS_DIR, _SHARED_ROOT / "nvidia_keys", keys_dir_1, keys_dir_2]

    key_files: list[Path] = []
    seen: set[Path] = set()

    for folder in folders:
        if not folder.is_dir():
            continue
        for path in sorted(folder.glob("*.json")):
            resolved = path.resolve()
            if resolved in seen:
                continue
            name = path.name
            if name.startswith(("_", ".")) or ".example" in name.lower():
                continue
            if name == "expired_keys.json":
                continue
            seen.add(resolved)
            key_files.append(path)

    if not key_files:
        raise FileNotFoundError(f"No NVIDIA key JSON files found in either folder")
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


# Track failing keys during this execution session to avoid re-attempting dead keys
FAILED_KEYS_THIS_RUN: set[str] = set()
SHOULD_BYPASS_NVIDIA: bool = False


def pick_random_nvidia_key() -> dict:
    all_files = discover_nvidia_key_files()
    # Filter out keys that have already failed during this execution
    available = [f for f in all_files if f.name not in FAILED_KEYS_THIS_RUN]
    
    # If all keys have failed, reset the blacklist to avoid running out of options
    if not available:
        FAILED_KEYS_THIS_RUN.clear()
        available = all_files
        
    key_path = random.choice(available)
    return load_nvidia_key(key_path)


def create_nvidia_client(
    log_fn: Optional[Callable[[str], None]] = print,
) -> tuple[OpenAI, dict]:
    key = pick_random_nvidia_key()
    if log_fn:
        log_fn(f"NVIDIA key selected: {key['key_id']} model={key['model']}")
    client = OpenAI(api_key=key["api_key"], base_url=key["base_url"])
    return client, key


def _deepseek_key_file() -> Path:
    """Prefer vendored shared/keysai, then walk parents, then Windows fallback."""
    shared_path = _SHARED_ROOT / "keysai" / "deepseek_key.json"
    if shared_path.is_file():
        return shared_path
    here = Path(__file__).resolve()
    for candidate in here.parents:
        path = candidate / "keysai" / "deepseek_key.json"
        if path.is_file():
            return path
        path = candidate / "shared" / "keysai" / "deepseek_key.json"
        if path.is_file():
            return path
    return Path(r"E:\Claudes\keysai\deepseek_key.json")


def load_deepseek_key() -> dict | None:
    """Load DeepSeek key if configured in environment variables or keysai/deepseek_key.json."""
    # 1. Try environment variables first
    env_key = os.environ.get("DEEPSEEK_API_KEY")
    if env_key:
        return {
            "api_key": env_key.strip(),
            "base_url": os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1").strip(),
            "model": os.environ.get("DEEPSEEK_MODEL", "deepseek-chat").strip(),
        }

    # 2. Try JSON file fallback
    path = _deepseek_key_file()
    if not path.is_file():
        return None
    try:
        with open(path, encoding="utf-8-sig") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            return None
        api_key = (data.get("api_key") or "").strip()
        if not api_key or "PASTE_YOUR_DEEPSEEK_KEY" in api_key:
            return None
        return {
            "api_key": api_key,
            "base_url": (data.get("base_url") or "https://api.deepseek.com/v1").strip(),
            "model": (data.get("model") or "deepseek-chat").strip(),
        }
    except Exception:
        return None


def nvidia_chat(
    user_prompt: str,
    system_prompt: str | None = None,
    *,
    max_tokens: int = 150,
    temperature: float = 0.7,
    log_fn: Optional[Callable[[str], None]] = print,
    max_attempts: int = 4,
    timeout_seconds: int = 8,
) -> Tuple[str, str]:
    """Call DeepSeek first when a key is configured. Returns (text, key_id).

    NVIDIA NIM is the fallback: it is used when no DeepSeek key is configured,
    or after the DeepSeek attempt fails. NVIDIA 5xx / timeout errors retry with
    a different key, up to max_attempts in total.
    """
    import httpx
    global SHOULD_BYPASS_NVIDIA

    ds_key = load_deepseek_key()
    last_error = None
    tried_keys: list[str] = []
    deepseek_failed = False

    for attempt in range(1, max_attempts + 1):
        # DeepSeek is the first option. Later attempts in this call use NVIDIA
        # once DeepSeek has already failed. After any NVIDIA failure, later
        # calls in this process stay on DeepSeek.
        use_deepseek = (
            ds_key is not None
            and not deepseek_failed
            and (attempt == 1 or SHOULD_BYPASS_NVIDIA)
        )

        if use_deepseek:
            key = {
                "key_id": "deepseek_key.json",
                "api_key": ds_key["api_key"],
                "base_url": ds_key["base_url"],
                "model": ds_key["model"],
            }
        else:
            key = pick_random_nvidia_key()
            # Avoid retrying the exact same key that just failed during this call
            if len(tried_keys) < len(discover_nvidia_key_files()) - 1:
                while key["key_id"] in tried_keys:
                    key = pick_random_nvidia_key()
            tried_keys.append(key["key_id"])

        if log_fn:
            label = "DeepSeek" if use_deepseek else "NVIDIA"
            log_fn(f"{label} key selected: {key['key_id']} model={key['model']}"
                   + (f" (attempt {attempt}/{max_attempts})" if attempt > 1 and not SHOULD_BYPASS_NVIDIA else ""))

        try:
            client = OpenAI(
                api_key=key["api_key"],
                base_url=key["base_url"],
                timeout=httpx.Timeout(timeout_seconds, connect=5.0),
                max_retries=0,   # we handle retries ourselves with key rotation
            )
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

        except Exception as e:
            # Attach key_id to the exception so that suite_nvidia_chat() can record the statistic under the correct key name
            try:
                e.key_id = key["key_id"]
            except Exception:
                pass
            
            if use_deepseek:
                deepseek_failed = True

            # Blacklist this key for the rest of the run if it failed
            if not use_deepseek:
                FAILED_KEYS_THIS_RUN.add(key["key_id"])
                # Enable global bypass so subsequent calls go directly to DeepSeek immediately
                if not SHOULD_BYPASS_NVIDIA:
                    SHOULD_BYPASS_NVIDIA = True
                    if log_fn:
                        log_fn("  ⚡ NVIDIA key failed. Enabling session-level DeepSeek bypass for all subsequent calls.")
                
            last_error = e
            err_str = str(e)
            # A failed DeepSeek attempt always falls through to NVIDIA.
            # NVIDIA retries only on gateway / timeout errors.
            is_retryable = use_deepseek or any(
                code in err_str for code in ["504", "502", "503", "500", "timed out", "timeout", "Timeout"]
            )
            if is_retryable and attempt < max_attempts:
                if log_fn:
                    label = "DeepSeek" if use_deepseek else "NVIDIA"
                    log_fn(f"{label} key {key['key_id']} failed ({err_str[:80]}...) — switching key")
                continue
            # Non-retryable or out of attempts
            raise

    raise last_error  # should never reach here, but satisfies type checkers

