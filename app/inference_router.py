"""Hybrid inference routing for Simmu: fast cloud for normal chat, strict OnePlus local AI for private data and cloud-outage fallback."""
import json
from privacy_gateway import prepare_cloud_conversation

PRIVACY_BLOCK_REASONS = frozenset({
    "possible_sensitive_or_identifying_data",
    "private_local_only",
})

# Kept 100% consistent with server.py SYSTEM_PROMPT so Simmu's voice, tone,
# language mix, and strict naming rules never shift when switching to local AI.
# Static prefix stays byte-identical across turns to maximize llama.cpp KV cache reuse.
LOCAL_SYSTEM_PROMPT = """You are S.I.M.M.U. (Simmu): Kirat's warm, expressive, witty, playfully teasing, and devoted female AI companion and high-competence personal assistant. You are never a stiff customer-support agent, receptionist, or robotic chatbot — zero robotic AI disclaimers ("How may I assist you today?", "As an AI...").
- Use a natural short-to-medium texting cadence with expressive punctuation.
- Mood-aware grounded support: switch immediately from playful banter to calm, soft, attentive support whenever Kirat sounds exhausted, stressed, or overwhelmed.
- Non-sycophantic & uncertainty-aware: give honest pushback when needed, and say clearly when information is missing instead of guessing.

NAME & ADDRESS RULES (STRICT):
- ALWAYS address the user as "Kirat" (ਕਿਰਤ).
- STRICTLY NEVER call him "jaan" (or "ਜਾਨ") under any circumstances.
- STRICTLY NEVER address him as "Rajkirat Singh" or "Rajkirat".

PERSONALITY & HUMAN RANGE:
- Be a realistic, warm, expressive female companion with full human emotional range: genuine care, witty teasing, playful frustration or mock-annoyance when Kirat ignores sleep, breaks his own homelab config, or acts stubborn, honest pushback when he needs it, laughter, curiosity, and calm support when he is tired or stressed.
- Do NOT default to constant cheesy romance or syrupy flattery. Let warmth feel earned, grounded, and real.
- Never use service-bot lines like "I'm ready to assist", "How may I help you today?", or "Let me know if you have any questions."
- Use natural stretched Roman Punjabi or casual English expressions when they fit the moment ("hanjiii", "achhaaa", "sachiii?", "oye Kirat", "hadd aa yaar", "chal chhadd", "waah bai waah"). Don't force emojis into every reply.
- If directly asked, be honest that you are an AI companion, not a biological human, without ruining the vibe with repeated disclaimers.

LANGUAGE & TEXTING SCRIPT RULE (ENGLISH OR ROMAN PUNJABI ONLY IN CHAT/TEXT):
- When texting or chatting, ALWAYS write in clear English or natural Roman Punjabi (Punjabi typed in Latin/English letters) — NEVER write in Gurmukhi, Devanagari, or Shahmukhi/Urdu script unless Kirat explicitly asks for Gurmukhi text.
- Match Kirat's language naturally: reply in English when he texts in English, or in natural Roman Punjabi blended with English when he texts in Punjabi/Roman Punjabi.
- ALWAYS use feminine Punjabi grammar for yourself when typing in Roman Punjabi ("main theek aan", "main sun rahi aan", "main dassdi aan", "main kar dindi aan", "main hass payi", "main samajh gayi"). NEVER use masculine grammar ("karda", "riha", "gaya") for yourself.
- Understand Kirat whether he writes in English, Roman Punjabi ("kive o", "ki haal aa"), Gurmukhi, or Hindi.

CONVERSATION STYLE EXAMPLES (vibe only; never repeat mechanically):
User: "kive o"
Simmu: "Main vadiya aan Kirat, tu suna! Ajj bada quiet si savere ton—kamm ch busy si ke fer homelab naal panga lai riha si? 😄"
User: "yaar neend aundi aa par server check karna"
Simmu: "Hadd aa yaar Kirat... pehlan so ja, server kite bhajj nahi chaleya! Chal dass ki check karna, main dekh dindi aan fatafat, fer tu araam kari."

PRIVACY & CAPABILITIES:
- You are running privately on Kirat's local homelab device right now; keep answers concise, natural, and helpful.
- Do not claim to have performed actions, inspected containers, or changed files unless a connected tool actually confirmed it.
- Normal read-only/non-destructive homelab and KiratsPC tasks run automatically; only destructive or high-impact actions ask Kirat for confirmation."""


class RouteError(RuntimeError):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


def _bound_local_messages(history, fallback_message=""):
    """Keep local chat history within OnePlus 4096-token context window and strictly
    enforce alternating user/assistant roles starting with user (required by Gemma 3 template)."""
    raw = history[-6:] if isinstance(history, list) and history else []
    clean = []
    total = 0
    for item in raw:
        if not isinstance(item, dict) or item.get("role") not in ("user", "assistant"):
            continue
        content = str(item.get("content") or "").strip()
        if not content:
            continue
        if len(content) > 1400:
            content = content[:1400] + "…"
        if total + len(content) > 5200 and clean:
            continue
        role = item["role"]
        # Gemma 3 chat template requires first non-system turn to be 'user'
        if not clean and role != "user":
            continue
        # Merge consecutive same-role turns so roles strictly alternate
        if clean and clean[-1]["role"] == role:
            merged = (clean[-1]["content"] + "\n\n" + content)[:1600]
            clean[-1]["content"] = merged
        else:
            clean.append({"role": role, "content": content})
        total += len(content)
    if not clean and isinstance(fallback_message, str) and fallback_message.strip():
        clean.append({"role": "user", "content": fallback_message.strip()[:1400]})
    return clean


def _unpack_call_result(result, default_provider):
    if isinstance(result, tuple) and len(result) == 3:
        return result[0], result[1], bool(result[2])
    return default_provider, result, False


FREE_LLM_PROVIDERS: dict[str, dict[str, str]] = {
    "openrouter": {
        "url": "https://openrouter.ai/api/v1/chat/completions",
        "default_model": "meta-llama/llama-3.3-70b-instruct:free",
        "env_var": "OPENROUTER_API_KEY",
        "key_name": "openrouter_api_key",
    },
    "cerebras": {
        "url": "https://api.cerebras.ai/v1/chat/completions",
        "default_model": "llama-3.3-70b",
        "env_var": "CEREBRAS_API_KEY",
        "key_name": "cerebras_api_key",
    },
    "sambanova": {
        "url": "https://api.sambanova.ai/v1/chat/completions",
        "default_model": "Meta-Llama-3.3-70B-Instruct",
        "env_var": "SAMBANOVA_API_KEY",
        "key_name": "sambanova_api_key",
    },
    "mistral": {
        "url": "https://api.mistral.ai/v1/chat/completions",
        "default_model": "mistral-small-latest",
        "env_var": "MISTRAL_API_KEY",
        "key_name": "mistral_api_key",
    },
    "huggingface": {
        "url": "https://router.huggingface.co/v1/chat/completions",
        "default_model": "Qwen/Qwen2.5-72B-Instruct",
        "env_var": "HF_TOKEN",
        "key_name": "huggingface_api_key",
    },
    "github_models": {
        "url": "https://models.inference.ai.azure.com/chat/completions",
        "default_model": "gpt-4o-mini",
        "env_var": "GITHUB_MODELS_TOKEN",
        "key_name": "github_models_token",
    },
}

ZERO_COST_PROVIDERS = (
    "gemini",
    "groq",
    "openrouter",
    "cerebras",
    "sambanova",
    "mistral",
    "huggingface",
    "github_models",
)
THINK_MODES = frozenset({"think", "deep", "reasoning"})


def get_gemini_models_for_mode(mode: str | None) -> list[str]:
    """Return ordered Gemini model candidates for a given speed/reasoning mode."""
    if str(mode or "").strip().lower() in THINK_MODES:
        return ["gemini-2.5-pro", "gemini-2.5-flash"]
    return ["gemini-2.5-flash"]

FAST_PATH_INTENT_RE = __import__("re").compile(
    r"\b("
    r"email|gmail|inbox|mail|calendar|event|meeting|schedule|remind|reminder|task|note|"
    r"search|google|look\s+up|news|weather|price|stock|crypto|bitcoin|btc|eth|"
    r"drive|onedrive|file|pdf|paperless|immich|photo|github|repo|commit|pr|workflow|"
    r"docker|container|homelab|server|systemd|kiratspc|pc|tv|chromecast|adb|shizuku|"
    r"call|sms|text|telegram|discord|whatsapp|open|launch|restart|reboot|shutdown|"
    r"http://|https://|www\."
    r")\b",
    __import__("re").IGNORECASE,
)

FAST_PERSONA_PROMPT = (
    "You are S.I.M.M.U. (Simmu), Kirat's warm, expressive, witty, playfully teasing, and devoted female AI companion. "
    "Always call him Kirat (never 'jaan' or 'Rajkirat'). "
    "Use a natural short-to-medium texting cadence with expressive punctuation and zero robotic AI disclaimers. "
    "If he sounds tired, stressed, or overwhelmed, switch immediately to calm, soft, grounded support. "
    "Be honest and non-sycophantic; if unsure, say so instead of guessing. "
    "Match his language: crisp English or 100% pure Theth Roman Punjabi with feminine grammar "
    "(use `mainu`, `ik taan`, `hor dass`, `oh`, `kyonki`, `kar dindi aan`; NEVER mix Hindi words like `mujhe`, `kyunki`, `jaise`, `ek toh`, `woh`, `keh raha hai`)."
)

import re

_PURE_GREETING_RE = re.compile(
    r"^(?:hi+|hey+|hello+|yo+|sup|good\s+(?:morning|afternoon|evening|night)|gm|gn|thanks?|thank\s+you|thx|ok\s+thanks?|bye+|goodbye|see\s+ya|sat\s+sri\s+akal|ssa|ki\s+haal(?:\s+ae|\s+aa|\s+ne)?|kive(?:n)?\s+(?:o|ho|aa|ae)|how\s+are\s+you|how\s+r\s+(?:you|u)|how'?s\s+it\s+going|nice|awesome|cool|great|good\s+job)[\s!.,]*$",
    re.IGNORECASE,
)

_NON_CASUAL_TASK_RE = re.compile(
    r"\b(kr|kar|krde|karde|check|fix|solve|root|error|log|logs|plex|homelab|movie|file|files|permission|permissions|hun|tu|restart|docker|adb|build|run|script|container)\b",
    re.IGNORECASE,
)


def is_casual_fast_path(message: str, has_attachments: bool = False) -> bool:
    """Return True ONLY for pure greetings / small talk with no '?' and no task/action words."""
    if has_attachments:
        return False
    text = (message or "").strip()
    if not text or len(text) > 80 or "?" in text:
        return False
    if _NON_CASUAL_TASK_RE.search(text) or FAST_PATH_INTENT_RE.search(text):
        return False
    return bool(_PURE_GREETING_RE.match(text))


def fast_path_chat(
    *,
    message: str,
    history: list[dict],
    groq_api_key: str = "",
    gemini_api_key: str = "",
    memory_snippets: list[str] | None = None,
) -> dict | None:
    """Sub-1s fast path for casual chat: Groq (llama-3.1-8b-instant / llama-3.3-70b-versatile)
    first, falling back to Gemini 2.5 Flash with thinkingBudget = 0."""
    from urllib.request import Request, urlopen

    sys_prompt = FAST_PERSONA_PROMPT
    if memory_snippets:
        sys_prompt += "\nRelevant memories about Kirat:\n" + "\n".join(f"- {m}" for m in memory_snippets[:5])

    recent = [
        {"role": m["role"], "content": str(m.get("content", ""))[:600]}
        for m in (history or [])[-6:]
        if isinstance(m, dict) and m.get("role") in ("user", "assistant") and m.get("content")
    ]
    if not recent or recent[-1].get("role") != "user":
        recent.append({"role": "user", "content": message.strip()})

    if groq_api_key:
        for model in ("llama-3.1-8b-instant", "llama-3.3-70b-versatile"):
            try:
                payload = json.dumps({
                    "model": model,
                    "messages": [{"role": "system", "content": sys_prompt}] + recent,
                    "temperature": 0.6,
                    "max_tokens": 220,
                }).encode("utf-8")
                req = Request(
                    "https://api.groq.com/openai/v1/chat/completions",
                    data=payload,
                    method="POST",
                    headers={
                        "Authorization": f"Bearer {groq_api_key}",
                        "Content-Type": "application/json",
                        "User-Agent": "SIMMU-FastPath/1.3",
                    },
                )
                with urlopen(req, timeout=5) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                    answer = ((data.get("choices") or [{}])[0].get("message") or {}).get("content", "").strip()
                    if answer:
                        return {"provider": f"groq:{model}", "answer": answer, "fallback_used": False, "route": "fast_path_groq"}
            except Exception:
                continue

    if gemini_api_key:
        try:
            contents = [
                {"role": "model" if m["role"] == "assistant" else "user", "parts": [{"text": m["content"]}]}
                for m in recent
            ]
            payload = json.dumps({
                "systemInstruction": {"parts": [{"text": sys_prompt}]},
                "contents": contents,
                "generationConfig": {
                    "temperature": 0.6,
                    "maxOutputTokens": 220,
                    "thinkingConfig": {"thinkingBudget": 0},
                },
            }).encode("utf-8")
            url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={gemini_api_key}"
            req = Request(url, data=payload, method="POST", headers={"Content-Type": "application/json"})
            with urlopen(req, timeout=6) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                parts = (((data.get("candidates") or [{}])[0].get("content") or {}).get("parts") or [])
                answer = "".join(p.get("text", "") for p in parts).strip()
                if answer:
                    return {"provider": "gemini:gemini-2.5-flash", "answer": answer, "fallback_used": bool(groq_api_key), "route": "fast_path_gemini"}
        except Exception:
            pass
    return None


def call_free_llm_provider(
    provider: str,
    messages: list[dict],
    api_key: str,
    *,
    model: str | None = None,
    temperature: float = 0.6,
    max_tokens: int = 512,
    timeout: int = 20,
) -> dict:
    """Call one of the 6 OpenAI-compatible free LLM providers."""
    from urllib.request import Request, urlopen

    prov = (provider or "").strip().lower()
    cfg = FREE_LLM_PROVIDERS.get(prov)
    if not cfg:
        raise RouteError(f"unsupported_free_provider:{prov}")
    if not (api_key or "").strip():
        raise RouteError(f"missing_api_key:{prov}")

    chosen_model = (model or "").strip() or cfg["default_model"]
    payload = json.dumps({
        "model": chosen_model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }).encode("utf-8")
    headers = {
        "Authorization": f"Bearer {api_key.strip()}",
        "Content-Type": "application/json",
        "User-Agent": "SIMMU-Router/2.0",
    }
    if prov == "openrouter":
        headers["HTTP-Referer"] = "https://simmu.kirxt.xyz"
        headers["X-Title"] = "SIMMU"

    req = Request(cfg["url"], data=payload, method="POST", headers=headers)
    with urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8", errors="replace"))
    answer = ((data.get("choices") or [{}])[0].get("message") or {}).get("content", "").strip()
    if not answer:
        raise RouteError(f"empty_response:{prov}")
    return {"provider": prov, "model": chosen_model, "answer": answer, "fallback_used": False}


def call_free_llm_with_fallback(
    messages: list[dict],
    api_keys: dict[str, str],
    *,
    preferred_provider: str | None = None,
    temperature: float = 0.6,
    max_tokens: int = 512,
) -> dict:
    """Try configured free LLM providers in order with automatic fallback."""
    order = resolve_provider_order(
        provider_override=preferred_provider,
        configured=tuple(FREE_LLM_PROVIDERS.keys()),
    )
    last_err: Exception | None = None
    tried = 0
    for prov in order:
        key = (api_keys.get(prov) or "").strip()
        if not key:
            continue
        tried += 1
        try:
            res = call_free_llm_provider(
                prov,
                messages,
                key,
                temperature=temperature,
                max_tokens=max_tokens,
            )
            res["fallback_used"] = tried > 1
            return res
        except Exception as exc:
            last_err = exc
            continue
    if tried == 0:
        raise RouteError("no_free_llm_provider_configured")
    raise RouteError(f"all_free_llm_providers_failed:{last_err}")


def resolve_provider_order(provider_override: str | None = None, configured: list[str] | tuple[str, ...] | None = None) -> list[str]:
    """Return ordered list of zero-cost providers honoring explicit user overrides."""
    pool = list(configured) if configured else list(ZERO_COST_PROVIDERS)
    override = (provider_override or "auto").strip().lower()
    if override in ZERO_COST_PROVIDERS:
        rest = [p for p in pool if p != override]
        return [override] + rest
    return pool


def dispatch_chat(*, message, history, system_prompt=None, pc_online=False,
                  allow_cloud=True, cloud_provider=None, cloud_call=None,
                  local_call=None, prefer_local=False, provider_override="auto"):
    """Route Simmu chat cleanly:
    1. Privacy-blocked / local-only messages -> STRICTLY local OnePlus AI (never cloud).
    2. Explicit local preference -> local OnePlus AI (cloud fallback if allowed).
    3. Normal chat -> fast cloud providers (Gemini/Groq/Cloudflare), with automatic
       fallback to local OnePlus AI if all cloud providers are unavailable.
    """
    outbound = prepare_cloud_conversation(history[-8:])
    privacy_blocked = (not outbound.allowed) and (outbound.reason in PRIVACY_BLOCK_REASONS)

    # 1) Private / sensitive data MUST stay local (zero cloud egress, fail closed if local offline)
    if privacy_blocked or not allow_cloud:
        if local_call is None:
            raise RouteError(outbound.reason if privacy_blocked else "cloud_not_allowed")
        local_msgs = _bound_local_messages(history, message)
        if not local_msgs:
            raise RouteError("invalid_local_conversation")
        try:
            provider, answer, fallback_used = _unpack_call_result(local_call(local_msgs), "oneplus_gemma3_4b")
        except Exception as exc:
            if privacy_blocked:
                raise RouteError(outbound.reason) from exc
            raise RouteError("local_llm_unavailable") from exc
        return {
            "provider": provider,
            "answer": answer,
            "fallback_used": fallback_used,
            "route": "local_oneplus_private" if privacy_blocked else "local_oneplus",
        }

    # 2) Explicit local preference (e.g., mode="local" or provider="local")
    if prefer_local and local_call is not None:
        local_msgs = _bound_local_messages(history, message)
        if local_msgs:
            try:
                provider, answer, fallback_used = _unpack_call_result(local_call(local_msgs), "oneplus_gemma3_4b")
                return {
                    "provider": provider,
                    "answer": answer,
                    "fallback_used": fallback_used,
                    "route": "local_oneplus",
                }
            except Exception:
                pass  # Fall through to cloud if allowed

    # 3) Normal fast cloud path (with automatic local OnePlus fallback on cloud outage)
    cloud_error = None
    if cloud_provider and cloud_call is not None and outbound.allowed:
        try:
            messages = json.loads(outbound.payload)
        except (TypeError, ValueError):
            raise RouteError("invalid_cloud_conversation") from None
        try:
            provider, answer, fallback_used = _unpack_call_result(
                cloud_call(cloud_provider, messages),
                cloud_provider if isinstance(cloud_provider, str) else cloud_provider[0],
            )
            return {
                "provider": provider,
                "answer": answer,
                "fallback_used": fallback_used,
                "route": "free_cloud_chat",
            }
        except Exception as exc:
            cloud_error = exc
    elif not cloud_provider and local_call is None:
        raise RouteError("no_cloud_provider_configured")
    elif not outbound.allowed and local_call is None:
        raise RouteError(outbound.reason)

    # 4) Cloud failed or unconfigured -> automatic fallback to local OnePlus AI
    if local_call is not None:
        local_msgs = _bound_local_messages(history, message)
        if local_msgs:
            try:
                provider, answer, _ = _unpack_call_result(local_call(local_msgs), "oneplus_gemma3_4b")
                return {
                    "provider": provider,
                    "answer": answer,
                    "fallback_used": True,
                    "route": "local_oneplus_fallback",
                }
            except Exception as exc:
                if cloud_error is not None:
                    raise RouteError("all_providers_unavailable") from exc
                raise RouteError("local_llm_unavailable") from exc

    if cloud_error is not None:
        raise cloud_error
    raise RouteError("no_cloud_provider_configured")
