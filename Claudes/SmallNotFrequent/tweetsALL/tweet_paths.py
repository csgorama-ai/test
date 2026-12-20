"""Canonical paths for the tweet project (safe when the folder is renamed).
Loads overrides from a .env file in the same directory as this file.
Relative paths in .env are resolved relative to this file's directory.
"""
from __future__ import annotations

import os


ROOT_DIR = os.path.dirname(os.path.abspath(__file__))


def _load_env(env_path: str) -> dict:
    """Parse a simple KEY=VALUE .env file. Ignores comments and blank lines."""
    result = {}
    if not os.path.isfile(env_path):
        return result
    with open(env_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if "=" not in line:
                continue
            key, _, val = line.partition("=")
            key = key.strip()
            val = val.strip().strip('"').strip("'")
            if key:
                result[key] = val
    return result


def _resolve(val: str, base: str) -> str:
    """If val is a relative path, resolve it against base directory."""
    if not os.path.isabs(val):
        return os.path.normpath(os.path.join(base, val))
    return val


# Load .env (values there take priority over defaults, env vars take priority over .env)
_env = _load_env(os.path.join(ROOT_DIR, ".env"))


def _get(key: str, default: str) -> str:
    """env var > .env file > default"""
    if key in os.environ:
        return os.environ[key]
    if key in _env:
        return _resolve(_env[key], ROOT_DIR)
    return default


DB_PATH         = _get("DB_PATH",         os.path.join(ROOT_DIR, "tweets.db"))
LOGS_DIR        = _get("LOGS_DIR",        os.path.join(ROOT_DIR, "logs"))
SCREENSHOTS_DIR = _get("SCREENSHOTS_DIR", os.path.join(LOGS_DIR, "screenshots"))

# Shared NVIDIA keys folder — default: two levels up (.../Claudes/nvidia_keys)
_DEFAULT_NVIDIA_KEYS_DIR = os.path.join(os.path.dirname(os.path.dirname(ROOT_DIR)), "nvidia_keys")
NVIDIA_KEYS_DIR = _get("NVIDIA_KEYS_DIR", _DEFAULT_NVIDIA_KEYS_DIR)

NVIDIA_BASE_URL = _get("NVIDIA_BASE_URL", "https://integrate.api.nvidia.com/v1")
NVIDIA_MODEL    = _get("NVIDIA_MODEL",    "meta/llama-3.3-70b-instruct")

# Legacy key path (kept for any scripts that still import it)
_DEFAULT_API_KEYS = os.path.join(os.path.dirname(os.path.dirname(ROOT_DIR)), "keysai", "api_keys.json")
API_KEYS_PATH = _get("TWEETS_API_KEYS_PATH", _DEFAULT_API_KEYS)

# DeepSeek key path
_DEFAULT_DEEPSEEK_KEY = os.path.join(os.path.dirname(os.path.dirname(ROOT_DIR)), "keysai", "deepseek_key.json")
DEEPSEEK_KEY_PATH = _get("DEEPSEEK_KEY_PATH", _DEFAULT_DEEPSEEK_KEY)

