#!/usr/bin/env python3
"""Cloud API Connectors for Simmu (zero local downloads):
- NVIDIA NIM Cloud (1 key unlocks Nemotron 3.5 Lightning/Bolt/Super-VL/Ultra,
  GLM-5.3-Flash, Step 5 Preview, Mistral Large 4, Embed 1B/8B, Rerank 8B,
  Safety Guard 8B v3, NemoGuard Jailbreak Detect)
- Google Gemini Cloud (Gemini 2.5/3.8 Flash, Gemini 4 Hydrogen, Gemini Embeddings)
- Groq Cloud Whisper STT (whisper-large-v3-turbo, whisper-large-v3)
- ElevenLabs Cloud TTS
- Nominatim Cloud Geocoding (no key required)
"""
from __future__ import annotations

import base64
import json
import os
import sqlite3
import time
import uuid
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

SECRET_DIR = Path(os.environ.get("SIMMU_SECRET_DIR", "/run/secrets"))

NVIDIA_BASE_URL = "https://integrate.api.nvidia.com/v1"
NVIDIA_AI_BASE_URL = "https://ai.api.nvidia.com/v1"
GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
GROQ_BASE_URL = "https://api.groq.com/openai/v1"
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
ELEVENLABS_BASE_URL = "https://api.elevenlabs.io/v1"
NOMINATIM_BASE_URL = "https://nominatim.openstreetmap.org"

NVIDIA_CHAT_MODELS = {
    "nemotron-3.5-lightning": "nvidia/nemotron-3.5-lightning-30b-a3b",
    "nemotron-3.5-bolt": "nvidia/nemotron-3.5-bolt-e4b",
    "nemotron-3.5-super-vl": "nvidia/nemotron-3.5-super-vl-120b-a12b",
    "nemotron-3-ultra": "nvidia/nemotron-3-ultra-550b-a55b",
    "glm-5.3-flash": "z-ai/glm-5.3-flash",
    "step-5-preview": "stepfun-ai/Step-5-Preview",
    "mistral-large-4": "mistralai/mistral-large-4-1t-a52b",
}

CONNECTOR_SPECS: list[dict[str, Any]] = [
    {
        "id": "nvidia_nim",
        "name": "NVIDIA NIM Cloud",
        "category": "llm",
        "db_key": "nvidia_api_key",
        "secret_file": "nvidia_api_key",
        "needs_key": True,
        "key_prefix": "nvapi-",
        "key_hint": "Paste NVIDIA NIM API key (nvapi-...)",
        "setup_steps": (
            "1. Sign in at build.nvidia.com (free cloud credits)\n"
            "2. Click 'Get API Key' -> Generate Key (starts with nvapi-)\n"
            "3. Paste it below — ONE key unlocks all NVIDIA NIM models (Nemotron 3.5, Mistral Large 4, GLM-5.3-Flash, Step 5 Preview, Embed, Rerank & NemoGuard)."
        ),
        "description": "One key unlocks Nemotron 3.5 (Lightning, Bolt E4B, Super-VL, Ultra 550B), Mistral Large 4, GLM-5.3-Flash, Step 5 Preview, Embed 1B/8B, Rerank 8B & NemoGuard.",
        "models": [
            "nvidia/nemotron-3.5-lightning-30b-a3b",
            "nvidia/nemotron-3.5-bolt-e4b",
            "nvidia/nemotron-3.5-super-vl-120b-a12b",
            "nvidia/nemotron-3-ultra-550b-a55b",
            "mistralai/mistral-large-4-1t-a52b",
            "z-ai/glm-5.3-flash",
            "stepfun-ai/Step-5-Preview",
            "nvidia/nemotron-3.5-embed-1b",
            "nvidia/nemotron-3.5-embed-8b",
            "nvidia/nemotron-3.5-rerank-8b",
            "nvidia/llama-3.1-nemotron-safety-guard-8b-v3",
            "nvidia/nemoguard-jailbreak-detect",
        ],
    },
    {
        "id": "openrouter",
        "name": "OpenRouter (Free Tier)",
        "category": "llm",
        "db_key": "openrouter_api_key",
        "secret_file": "openrouter_api_key",
        "needs_key": True,
        "key_prefix": "sk-or-",
        "key_hint": "Paste OpenRouter API key (sk-or-...)",
        "setup_steps": (
            "1. Sign in at openrouter.ai\n"
            "2. Create an API key (starts with sk-or-)\n"
            "3. Paste it below — unlocks zero-cost :free tier models for SIMMU's multi-model router."
        ),
        "description": "Zero-cost OpenRouter :free tier fallback models for SIMMU's Multi-Model Router.",
        "models": [
            "meta-llama/llama-3.3-70b-instruct:free",
            "qwen/qwen-2.5-72b-instruct:free",
            "google/gemini-2.0-flash-exp:free",
        ],
    },
    {
        "id": "elevenlabs",
        "name": "ElevenLabs Cloud TTS",
        "category": "voice",
        "db_key": "elevenlabs_api_key",
        "secret_file": "elevenlabs_api_key",
        "needs_key": True,
        "key_prefix": "sk_",
        "key_hint": "Paste ElevenLabs API key",
        "setup_steps": (
            "1. Sign in at elevenlabs.io\n"
            "2. Go to Profile -> API Keys and copy your key\n"
            "3. Paste it below — Simmu will verify your account before saving."
        ),
        "description": "Natural studio-grade cloud voice synthesis (/v1/audio/tts).",
        "models": ["eleven_multilingual_v2", "eleven_flash_v2_5"],
    },
    {
        "id": "gemini_cloud",
        "name": "Google Gemini Cloud",
        "category": "llm",
        "db_key": "gemini_api_key",
        "secret_file": "gemini_api_key",
        "needs_key": True,
        "key_prefix": "AIza",
        "key_hint": "Paste Google AI Studio Gemini API key",
        "setup_steps": (
            "1. Open aistudio.google.com/apikey\n"
            "2. Create or copy your Gemini API key\n"
            "3. Paste it below — Simmu will verify it live before saving."
        ),
        "description": "Gemini 2.5/3.8 Flash, Gemini 4 Hydrogen & Gemini Embeddings (gemini-embedding-001).",
        "models": ["gemini-2.5-flash", "gemini-3.8-flash", "gemini-4-hydrogen", "gemini-embedding-001"],
    },
    {
        "id": "groq_whisper",
        "name": "Groq Cloud (Fast LLM + Whisper STT)",
        "category": "voice",
        "db_key": "groq_api_key",
        "secret_file": "groq_api_key",
        "needs_key": True,
        "key_prefix": "gsk_",
        "key_hint": "Paste Groq API key (gsk_...)",
        "setup_steps": (
            "1. Open console.groq.com/keys\n"
            "2. Create an API key (starts with gsk_)\n"
            "3. Paste it below — Simmu will verify it live before saving."
        ),
        "description": "Ultra-fast sub-second chat replies + cloud speech-to-text (whisper-large-v3-turbo & whisper-large-v3).",
        "models": ["openai/gpt-oss-20b", "whisper-large-v3-turbo", "whisper-large-v3"],
    },
    {
        "id": "nominatim",
        "name": "Nominatim Geocoding",
        "category": "geo",
        "db_key": "",
        "secret_file": "",
        "needs_key": False,
        "key_prefix": "",
        "key_hint": "",
        "setup_steps": "No API key needed — free OpenStreetMap Nominatim cloud geocoding is built in.",
        "description": "Free cloud address geocoding & reverse-geocoding fallback alongside Open-Meteo.",
        "models": ["openstreetmap-nominatim"],
    },
]

SPEC_BY_ID: dict[str, dict[str, Any]] = {s["id"]: s for s in CONNECTOR_SPECS}


def init_db(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS simmu_integrations (
            key_name TEXT PRIMARY KEY,
            secret_value TEXT DEFAULT '',
            updated_at REAL DEFAULT 0
        )
        """
    )
    conn.commit()


def _read_secret_file(name: str) -> str:
    if not name:
        return ""
    try:
        return (SECRET_DIR / name).read_text(encoding="utf-8").strip()
    except (OSError, UnicodeError):
        return ""


def get_connector_key(conn: sqlite3.Connection | None, connector_id: str) -> str:
    spec = SPEC_BY_ID.get(connector_id)
    if not spec or not spec.get("needs_key"):
        return ""
    db_key = spec.get("db_key", "")
    if conn is not None and db_key:
        try:
            row = conn.execute(
                "SELECT secret_value FROM simmu_integrations WHERE key_name = ?",
                (db_key,),
            ).fetchone()
            if row and (row[0] or "").strip():
                return (row[0] or "").strip()
        except sqlite3.Error:
            pass
    return _read_secret_file(spec.get("secret_file", ""))


def _get_key_source(conn: sqlite3.Connection | None, connector_id: str) -> str:
    spec = SPEC_BY_ID.get(connector_id)
    if not spec:
        return "none"
    if not spec.get("needs_key"):
        return "built_in"
    db_key = spec.get("db_key", "")
    if conn is not None and db_key:
        try:
            row = conn.execute(
                "SELECT secret_value FROM simmu_integrations WHERE key_name = ?",
                (db_key,),
            ).fetchone()
            if row and (row[0] or "").strip():
                return "connector_db"
        except sqlite3.Error:
            pass
    if _read_secret_file(spec.get("secret_file", "")):
        return "homelab_secret"
    return "none"


def is_connector_configured(conn: sqlite3.Connection | None, connector_id: str) -> bool:
    spec = SPEC_BY_ID.get(connector_id)
    if not spec:
        return False
    if not spec.get("needs_key"):
        return True
    return bool(get_connector_key(conn, connector_id))


def get_all_status(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    init_db(conn)
    out = []
    for spec in CONNECTOR_SPECS:
        cid = spec["id"]
        src = _get_key_source(conn, cid)
        out.append({
            "id": cid,
            "name": spec["name"],
            "category": spec["category"],
            "configured": src != "none",
            "source": src,
            "needs_key": spec["needs_key"],
            "key_hint": spec["key_hint"],
            "setup_steps": spec["setup_steps"],
            "description": spec["description"],
            "models": spec["models"],
        })
    return out


def _http_request(
    url: str,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    payload: dict[str, Any] | None = None,
    timeout: int = 20,
) -> tuple[int, bytes]:
    hdrs = {"User-Agent": "Simmu-Personal-AI/1.0", "Accept": "application/json"}
    if headers:
        hdrs.update(headers)
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        hdrs.setdefault("Content-Type", "application/json")
    req = Request(url, data=data, headers=hdrs, method=method)
    with urlopen(req, timeout=timeout) as resp:
        return resp.status, resp.read(4 * 1024 * 1024)


def verify_connector_key(connector_id: str, api_key: str) -> dict[str, Any]:
    spec = SPEC_BY_ID.get(connector_id)
    if not spec:
        raise ValueError(f"Unknown connector: {connector_id}")
    if not spec.get("needs_key"):
        return {"verified": True, "detail": "No key required"}

    cleaned = (api_key or "").strip()
    if len(cleaned) < 8:
        raise ValueError(f"Please enter a valid {spec['name']} API key.")

    try:
        if connector_id == "nvidia_nim":
            status, _ = _http_request(
                f"{NVIDIA_BASE_URL}/models",
                headers={"Authorization": f"Bearer {cleaned}"},
                timeout=15,
            )
            if status != 200:
                raise ValueError(f"NVIDIA NIM rejected key (HTTP {status}).")
            try:
                _http_request(
                    f"{NVIDIA_BASE_URL}/chat/completions",
                    method="POST",
                    headers={"Authorization": f"Bearer {cleaned}"},
                    payload={
                        "model": "nvidia/nemotron-3.5-lightning-30b-a3b",
                        "messages": [{"role": "user", "content": "hi"}],
                        "max_tokens": 1,
                    },
                    timeout=18,
                )
            except HTTPError as inner_err:
                if inner_err.code in (401, 403):
                    raise ValueError("Invalid NVIDIA NIM API key. Please check your nvapi-... key.")
            return {"verified": True, "detail": "NVIDIA NIM cloud key verified (all NIM models unlocked)"}

        if connector_id == "elevenlabs":
            status, _ = _http_request(
                f"{ELEVENLABS_BASE_URL}/user",
                headers={"xi-api-key": cleaned},
                timeout=15,
            )
            if status != 200:
                raise ValueError(f"ElevenLabs rejected key (HTTP {status}).")
            return {"verified": True, "detail": "ElevenLabs API key verified"}

        if connector_id == "gemini_cloud":
            status, _ = _http_request(
                f"{GEMINI_BASE_URL}/models?pageSize=1",
                headers={"x-goog-api-key": cleaned},
                timeout=15,
            )
            if status != 200:
                raise ValueError(f"Gemini API rejected key (HTTP {status}).")
            return {"verified": True, "detail": "Google Gemini API key verified"}

        if connector_id == "groq_whisper":
            status, _ = _http_request(
                f"{GROQ_BASE_URL}/models",
                headers={"Authorization": f"Bearer {cleaned}"},
                timeout=15,
            )
            if status != 200:
                raise ValueError(f"Groq API rejected key (HTTP {status}).")
            return {"verified": True, "detail": "Groq API key verified"}

    except HTTPError as err:
        if err.code in (401, 403):
            raise ValueError(f"Invalid {spec['name']} API key (HTTP {err.code}). Please check and try again.")
        if err.code == 429:
            return {"verified": True, "detail": f"{spec['name']} key accepted (rate-limited)"}
        raise ValueError(f"{spec['name']} verification failed (HTTP {err.code}).")
    except (URLError, TimeoutError, OSError) as exc:
        raise ValueError(f"Could not reach {spec['name']} to verify key: {exc}")

    raise ValueError(f"Unsupported connector: {connector_id}")


def verify_and_save_connector_key(conn: sqlite3.Connection, connector_id: str, api_key: str) -> dict[str, Any]:
    init_db(conn)
    spec = SPEC_BY_ID.get(connector_id)
    if not spec:
        raise ValueError(f"Unknown connector: {connector_id}")
    result = verify_connector_key(connector_id, api_key)
    if spec.get("needs_key") and spec.get("db_key"):
        conn.execute(
            """
            INSERT INTO simmu_integrations (key_name, secret_value, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(key_name) DO UPDATE SET secret_value = excluded.secret_value, updated_at = excluded.updated_at
            """,
            (spec["db_key"], api_key.strip(), time.time()),
        )
        conn.commit()
    return {
        "connector": connector_id,
        "name": spec["name"],
        "configured": True,
        "verified": True,
        "detail": result.get("detail", "Verified & saved"),
    }


def _call_openai_chat(
    url: str,
    api_key: str,
    model: str,
    messages: list[dict[str, str]],
    system_prompt: str,
    timeout: int = 30,
) -> str:
    if not api_key:
        raise RuntimeError("credential_missing")
    chat_messages = [{"role": "system", "content": system_prompt}] + messages
    try:
        _, raw = _http_request(
            url,
            method="POST",
            headers={"Authorization": f"Bearer {api_key}"},
            payload={
                "model": model,
                "messages": chat_messages,
                "temperature": 0.7,
                "max_tokens": 2048,
            },
            timeout=timeout,
        )
    except HTTPError as exc:
        raise RuntimeError(f"provider_http_{exc.code}") from None
    except (URLError, TimeoutError, OSError):
        raise RuntimeError("provider_network_error") from None
    data = json.loads(raw.decode("utf-8", errors="replace"))
    try:
        text = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        text = ""
    if isinstance(text, str) and text.strip():
        return text.strip()
    raise RuntimeError("provider_empty_response")


def call_nvidia_chat(
    conn: sqlite3.Connection | None,
    messages: list[dict[str, str]],
    system_prompt: str,
    model: str = "nvidia/nemotron-3.5-lightning-30b-a3b",
) -> str:
    resolved = NVIDIA_CHAT_MODELS.get(model, model)
    key = get_connector_key(conn, "nvidia_nim")
    return _call_openai_chat(f"{NVIDIA_BASE_URL}/chat/completions", key, resolved, messages, system_prompt, timeout=25)


def call_mistral_chat(
    conn: sqlite3.Connection | None,
    messages: list[dict[str, str]],
    system_prompt: str,
    model: str = "mistralai/mistral-large-4-1t-a52b",
) -> str:
    nim_key = get_connector_key(conn, "nvidia_nim")
    if not nim_key:
        raise RuntimeError("credential_missing")
    resolved = "mistralai/mistral-large-4-1t-a52b" if model in ("mistral-large-4", "") else model
    return _call_openai_chat(f"{NVIDIA_BASE_URL}/chat/completions", nim_key, resolved, messages, system_prompt, timeout=30)


def call_zai_chat(
    conn: sqlite3.Connection | None,
    messages: list[dict[str, str]],
    system_prompt: str,
    model: str = "z-ai/glm-5.3-flash",
) -> str:
    nim_key = get_connector_key(conn, "nvidia_nim")
    if not nim_key:
        raise RuntimeError("credential_missing")
    resolved = "z-ai/glm-5.3-flash" if model in ("glm-5.3-flash", "") else model
    return _call_openai_chat(f"{NVIDIA_BASE_URL}/chat/completions", nim_key, resolved, messages, system_prompt, timeout=30)


def call_stepfun_chat(
    conn: sqlite3.Connection | None,
    messages: list[dict[str, str]],
    system_prompt: str,
    model: str = "stepfun-ai/Step-5-Preview",
) -> str:
    nim_key = get_connector_key(conn, "nvidia_nim")
    if not nim_key:
        raise RuntimeError("credential_missing")
    resolved = "stepfun-ai/Step-5-Preview" if model in ("step-5-preview", "") else model
    return _call_openai_chat(f"{NVIDIA_BASE_URL}/chat/completions", nim_key, resolved, messages, system_prompt, timeout=30)


def embed_texts(
    conn: sqlite3.Connection | None,
    texts: list[str],
    provider: str = "auto",
    model: str | None = None,
) -> dict[str, Any]:
    clean_texts = [str(t).strip() for t in (texts or []) if str(t).strip()][:32]
    if not clean_texts:
        raise ValueError("Provide at least one non-empty text to embed.")

    chosen = (provider or "auto").lower()
    if chosen == "auto":
        chosen = "gemini" if is_connector_configured(conn, "gemini_cloud") else "nvidia"

    if chosen == "gemini":
        key = get_connector_key(conn, "gemini_cloud")
        if not key:
            raise ValueError("Google Gemini API key is not configured.")
        mdl = model or "gemini-embedding-001"
        vectors = []
        for txt in clean_texts:
            _, raw = _http_request(
                f"{GEMINI_BASE_URL}/models/{mdl}:embedContent",
                method="POST",
                headers={"x-goog-api-key": key},
                payload={"model": f"models/{mdl}", "content": {"parts": [{"text": txt}]}},
                timeout=20,
            )
            data = json.loads(raw.decode("utf-8", errors="replace"))
            vectors.append((data.get("embedding") or {}).get("values") or [])
        return {"provider": "gemini", "model": mdl, "embeddings": vectors, "dimensions": len(vectors[0]) if vectors else 0}

    if chosen == "nvidia":
        key = get_connector_key(conn, "nvidia_nim")
        if not key:
            raise ValueError("NVIDIA NIM API key is not configured.")
        mdl = model or "nvidia/nemotron-3.5-embed-1b"
        if mdl in ("nemotron-3.5-embed-1b", "embed-1b"):
            mdl = "nvidia/nemotron-3.5-embed-1b"
        elif mdl in ("nemotron-3.5-embed-8b", "embed-8b"):
            mdl = "nvidia/nemotron-3.5-embed-8b"
        _, raw = _http_request(
            f"{NVIDIA_BASE_URL}/embeddings",
            method="POST",
            headers={"Authorization": f"Bearer {key}"},
            payload={"model": mdl, "input": clean_texts, "encoding_format": "float", "input_type": "query"},
            timeout=25,
        )
        data = json.loads(raw.decode("utf-8", errors="replace"))
        vectors = [item.get("embedding") or [] for item in (data.get("data") or [])]
        return {"provider": "nvidia", "model": mdl, "embeddings": vectors, "dimensions": len(vectors[0]) if vectors else 0}

    raise ValueError(f"Unsupported embedding provider: {provider}")


def rerank_passages(
    conn: sqlite3.Connection | None,
    query: str,
    passages: list[str],
    model: str = "nvidia/nemotron-3.5-rerank-8b",
) -> dict[str, Any]:
    key = get_connector_key(conn, "nvidia_nim")
    if not key:
        raise ValueError("NVIDIA NIM API key is not configured.")
    clean_passages = [str(p).strip() for p in (passages or []) if str(p).strip()][:50]
    if not query.strip() or not clean_passages:
        raise ValueError("Both query and passages are required for reranking.")
    payload = {
        "model": model,
        "query": {"text": query.strip()},
        "passages": [{"text": p} for p in clean_passages],
    }
    _, raw = _http_request(
        f"{NVIDIA_AI_BASE_URL}/retrieval/nvidia/nemotron-3.5-rerank-8b/reranking",
        method="POST",
        headers={"Authorization": f"Bearer {key}"},
        payload=payload,
        timeout=25,
    )
    data = json.loads(raw.decode("utf-8", errors="replace"))
    return {"model": model, "rankings": data.get("rankings") or data}


def check_safety_guard(
    conn: sqlite3.Connection | None,
    text: str,
    mode: str = "both",
) -> dict[str, Any]:
    key = get_connector_key(conn, "nvidia_nim")
    if not key:
        raise ValueError("NVIDIA NIM API key is not configured.")
    cleaned = (text or "").strip()
    if not cleaned:
        raise ValueError("Text is required for safety check.")

    out: dict[str, Any] = {"ok": True}
    if mode in ("both", "safety"):
        _, raw = _http_request(
            f"{NVIDIA_BASE_URL}/chat/completions",
            method="POST",
            headers={"Authorization": f"Bearer {key}"},
            payload={
                "model": "nvidia/llama-3.1-nemotron-safety-guard-8b-v3",
                "messages": [{"role": "user", "content": cleaned}],
                "max_tokens": 128,
            },
            timeout=20,
        )
        data = json.loads(raw.decode("utf-8", errors="replace"))
        verdict = ((data.get("choices") or [{}])[0].get("message") or {}).get("content", "")
        out["safety_guard"] = {"model": "nvidia/llama-3.1-nemotron-safety-guard-8b-v3", "verdict": verdict}

    if mode in ("both", "jailbreak"):
        _, raw = _http_request(
            f"{NVIDIA_AI_BASE_URL}/security/nvidia/nemoguard-jailbreak-detect",
            method="POST",
            headers={"Authorization": f"Bearer {key}"},
            payload={"input": cleaned},
            timeout=20,
        )
        data = json.loads(raw.decode("utf-8", errors="replace"))
        out["jailbreak_detect"] = {"model": "nvidia/nemoguard-jailbreak-detect", "result": data}

    return out


def transcribe_audio_groq(
    conn: sqlite3.Connection | None,
    audio_b64: str,
    filename: str = "audio.m4a",
    model: str = "whisper-large-v3-turbo",
    language: str | None = None,
) -> dict[str, Any]:
    key = get_connector_key(conn, "groq_whisper")
    if not key:
        raise ValueError("Groq API key is not configured.")
    if model not in ("whisper-large-v3-turbo", "whisper-large-v3"):
        model = "whisper-large-v3-turbo"
    try:
        audio_bytes = base64.b64decode(audio_b64, validate=True)
    except Exception:
        raise ValueError("Invalid base64 audio payload.")
    if not audio_bytes or len(audio_bytes) > 24 * 1024 * 1024:
        raise ValueError("Audio payload must be between 1 byte and 24 MB.")

    boundary = f"----SimmuBoundary{uuid.uuid4().hex}"
    parts: list[bytes] = []
    parts.append(
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'
        f"Content-Type: application/octet-stream\r\n\r\n".encode("utf-8")
        + audio_bytes
        + b"\r\n"
    )
    parts.append(
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="model"\r\n\r\n'
        f"{model}\r\n".encode("utf-8")
    )
    if language:
        parts.append(
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="language"\r\n\r\n'
            f"{language.strip()[:8]}\r\n".encode("utf-8")
        )
    parts.append(f"--{boundary}--\r\n".encode("utf-8"))
    body = b"".join(parts)

    req = Request(
        f"{GROQ_BASE_URL}/audio/transcriptions",
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "User-Agent": "Simmu-Personal-AI/1.0",
        },
    )
    with urlopen(req, timeout=45) as resp:
        data = json.loads(resp.read().decode("utf-8", errors="replace"))
    return {"model": model, "text": str(data.get("text") or "").strip()}


def synthesize_elevenlabs_tts(
    conn: sqlite3.Connection | None,
    text: str,
    voice_id: str = "21m00Tcm4TlvDq8ikWAM",
    model_id: str = "eleven_multilingual_v2",
) -> dict[str, Any]:
    key = get_connector_key(conn, "elevenlabs")
    if not key:
        raise ValueError("ElevenLabs API key is not configured.")
    cleaned = (text or "").strip()
    if not cleaned:
        raise ValueError("Text is required for speech synthesis.")
    vid = (voice_id or "21m00Tcm4TlvDq8ikWAM").strip()
    _, raw = _http_request(
        f"{ELEVENLABS_BASE_URL}/text-to-speech/{vid}",
        method="POST",
        headers={"xi-api-key": key, "Accept": "audio/mpeg"},
        payload={
            "text": cleaned[:2500],
            "model_id": model_id,
            "voice_settings": {"stability": 0.45, "similarity_boost": 0.78},
        },
        timeout=30,
    )
    return {
        "provider": "elevenlabs",
        "voice_id": vid,
        "model_id": model_id,
        "mime_type": "audio/mpeg",
        "audio_b64": base64.b64encode(raw).decode("ascii"),
    }


def geocode_nominatim(place: str) -> dict[str, Any] | None:
    q = urlencode({"q": (place or "").strip(), "format": "jsonv2", "limit": 1, "addressdetails": 1})
    try:
        _, raw = _http_request(
            f"{NOMINATIM_BASE_URL}/search?{q}",
            headers={"User-Agent": "Simmu-Personal-AI/1.0 (homelab)"},
            timeout=12,
        )
        items = json.loads(raw.decode("utf-8", errors="replace"))
        if not isinstance(items, list) or not items:
            return None
        top = items[0]
        addr = top.get("address") or {}
        return {
            "name": top.get("name") or top.get("display_name", place),
            "admin1": addr.get("state") or addr.get("province") or addr.get("county"),
            "country": addr.get("country"),
            "latitude": float(top["lat"]),
            "longitude": float(top["lon"]),
            "source": "nominatim",
        }
    except Exception:
        return None
