"""Fail-closed privacy boundary for Simmu cloud egress and external research.

Any message containing secrets, credentials, financial/government identifiers,
or explicit local-only privacy cues is blocked from leaving the local boundary
so Simmu routes it strictly to the local OnePlus LLM instead of cloud providers.
"""
from dataclasses import dataclass
import json
import re

MAX_QUERY_CHARS = 1200

SENSITIVE_PATTERNS = (
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"\b(?:AIza[0-9A-Za-z_-]{30,}|gsk_[0-9A-Za-z]{20,}|tvly-[0-9A-Za-z_-]{16,}|sk-[0-9A-Za-z]{24,}|ghp_[0-9A-Za-z]{24,})\b"),
    re.compile(r"(?i)\b(?:api[_\s-]?key|access[_\s-]?token|secret[_\s-]?key|bearer\s+token|private[_\s-]?key)\s*(?:is|=|:)\s*\S{4,}"),
    re.compile(r"(?i)\b(?:sin|ssn|social insurance number|social security number)\s*(?:is|=|:|#)?\s*\d{3}[-\s]?\d{2,3}[-\s]?\d{3,4}\b"),
    re.compile(r"(?i)\b(?:my\s+)?(?:password|passcode|pin|otp|recovery\s+code|seed\s+phrase|master\s+key|vault\s+password)\s*(?:is|=|:)\s*\S{3,}"),
    re.compile(r"(?i)\b(?:credit\s+card|debit\s+card|card\s+number|cvv|cvc|bank\s+account|routing\s+number|transit\s+number|iban)\s*(?:is|=|:|#)?\s*[0-9A-Za-z][0-9A-Za-z\s-]{3,}"),
    re.compile(r"(?i)\b(?:passport\s+(?:number|no\.?)|driver'?s?\s+licen[cs]e|health\s+card)\s*(?:is|=|:|#)?\s*[0-9A-Za-z-]{5,}"),
    re.compile(r"\b(?:\d{4}[-\s]){3}\d{4}\b"),
)

EXPLICIT_LOCAL_ONLY_PATTERNS = (
    re.compile(r"(?i)\b(?:keep\s+this\s+private|don'?t\s+send\s+(?:this\s+)?to\s+(?:the\s+)?cloud|do\s+not\s+send\s+(?:this\s+)?to\s+(?:the\s+)?cloud)\b"),
    re.compile(r"(?i)\b(?:local\s+only|offline\s+only|between\s+us\s+only|use\s+local\s+(?:ai|llm)|local\s+ai\s+only|strictly\s+private|private\s+note)\b"),
)

PUBLIC_RESEARCH_EXTRA_PATTERNS = (
    re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
    re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b"),
    re.compile(r"(?:^|\s)(?:/(?:home|Users|opt|srv|etc|var)/\S+|[A-Za-z]:\\\S+)"),
)


@dataclass(frozen=True)
class OutboundDecision:
    allowed: bool
    reason: str
    payload: str | None = None


def is_sensitive_text(text: str) -> bool:
    if not isinstance(text, str) or not text:
        return False
    return any(pattern.search(text) for pattern in SENSITIVE_PATTERNS)


def is_explicit_local_only(text: str) -> bool:
    if not isinstance(text, str) or not text:
        return False
    return any(pattern.search(text) for pattern in EXPLICIT_LOCAL_ONLY_PATTERNS)


def prepare_public_research_query(query, *, explicit_user_approval=False):
    """Allow only a short, explicitly approved public question; never accepts context."""
    if explicit_user_approval is not True:
        return OutboundDecision(False, "explicit_external_sharing_approval_required")
    if not isinstance(query, str) or not query.strip() or len(query) > MAX_QUERY_CHARS:
        return OutboundDecision(False, "invalid_or_oversized_public_query")
    text = query.strip()
    if is_sensitive_text(text) or any(pattern.search(text) for pattern in PUBLIC_RESEARCH_EXTRA_PATTERNS):
        return OutboundDecision(False, "possible_sensitive_or_identifying_data")
    if "\n" in text or "\r" in text:
        return OutboundDecision(False, "multiline_payload_not_allowed")
    return OutboundDecision(True, "approved_public_query_only", text)


def deny_private_context(*, includes_chat_history=False, includes_memory=False,
                         includes_credentials=False, includes_host_data=False,
                         includes_tool_output=False):
    flags = (includes_chat_history, includes_memory, includes_credentials,
             includes_host_data, includes_tool_output)
    if any(flag is True for flag in flags):
        return OutboundDecision(False, "private_context_must_never_leave_local_boundary")
    return OutboundDecision(False, "no_external_payload_without_public_query_approval")


def prepare_cloud_conversation(messages):
    """Allow ordinary chat to free cloud models while blocking private/sensitive data."""
    if not isinstance(messages, list) or not messages or len(messages) > 8:
        return OutboundDecision(False, "invalid_cloud_conversation")
    clean = []
    total = 0
    for item in messages:
        if not isinstance(item, dict) or item.get("role") not in ("user", "assistant"):
            return OutboundDecision(False, "invalid_cloud_message")
        content = item.get("content")
        if not isinstance(content, str) or not content.strip() or len(content) > 4000:
            return OutboundDecision(False, "invalid_or_oversized_cloud_message")
        if is_sensitive_text(content):
            return OutboundDecision(False, "possible_sensitive_or_identifying_data")
        if item.get("role") == "user" and is_explicit_local_only(content):
            return OutboundDecision(False, "private_local_only")
        total += len(content)
        clean.append({"role": item["role"], "content": content.strip()})
    if total > 12000:
        return OutboundDecision(False, "cloud_context_too_large")
    return OutboundDecision(True, "approved_cloud_chat", json_payload(clean))


def json_payload(messages):
    return json.dumps(messages, ensure_ascii=False)
