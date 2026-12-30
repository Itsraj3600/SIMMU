#!/usr/bin/env python3
"""SIMMU Live Bluetooth HFP Call Bridge (Zero-Hardware, Zero-Cost, Zero-Echo, Caller-Aware).

- Isolated PipeWire null sinks (`simmu_caller_in` + `simmu_ai_out`) -> zero echo.
- Fast auto-answer for 2ndLine (`swipeAnswer` slider) + immediate WebSocket pre-connect.
- Caller-ID & Android Contacts lookup -> detects family relation (Papa G, Mummy G,
  Name Relation Location, Friend/Coworker) and picks warm Punjabi vs English automatically.
- Fast VAD (`silenceDurationMs: 350`, `END_SENSITIVITY_HIGH`) for snappy <1s replies.
"""
from __future__ import annotations

import argparse
import asyncio
import base64
import json
import os
import re
import secrets
import ssl
import struct
import subprocess
import time
import wave
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

DEFAULT_BT_MAC = "48_74_12_48_61_80"
CALLER_IN_SINK = "simmu_caller_in"
AI_OUT_SINK = "simmu_ai_out"
GEMINI_KEY_PATH = Path("/opt/homelab/secrets/simmu/gemini_api_key")
SIMMU_API_TOKEN_PATH = Path("/opt/homelab/secrets/simmu/simmu_api_token")
SIMMU_API_BASE = os.environ.get("SIMMU_API_BASE", "http://100.86.4.2:8787").rstrip("/")
COMPANION_AUDIO_HOST = os.environ.get("SIMMU_COMPANION_HOST", "100.86.4.2")
COMPANION_AUDIO_PORT = int(os.environ.get("SIMMU_COMPANION_PORT", "18881"))
_COMPANION_CLIENTS: set[asyncio.StreamWriter] = set()
SIMMU_MAIL_DIR = Path("/srv/homelab-data/simmu/memory/simmu_mail")
OUTBOUND_QUEUE_PATH = SIMMU_MAIL_DIR / "outbound_queue.json"
BRIDGE_STATUS_PATH = SIMMU_MAIL_DIR / "bridge_status.json"
CALL_CONTROL_PATH = SIMMU_MAIL_DIR / "call_control.json"


def _read_call_control() -> dict:
    try:
        if CALL_CONTROL_PATH.exists():
            data = json.loads(CALL_CONTROL_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
    except Exception:
        pass
    return {"active": False, "mode": "simmu", "device": "", "caller": ""}


def _write_call_control(active: bool, mode: str = "simmu", device: str = "", caller: str = "") -> None:
    try:
        CALL_CONTROL_PATH.parent.mkdir(parents=True, exist_ok=True)
        CALL_CONTROL_PATH.write_text(
            json.dumps({"active": active, "mode": mode, "device": device, "caller": caller, "updated_at": time.time()}, indent=2),
            encoding="utf-8",
        )
    except Exception:
        pass


def find_s24_bt_mac() -> str:
    """Return Galaxy S24 Bluetooth MAC from SIMMU_S24_BT_MAC env or paired bluetoothctl devices."""
    env_mac = os.environ.get("SIMMU_S24_BT_MAC", "").strip()
    if env_mac:
        return env_mac
    out = _run(["bluetoothctl", "devices"], timeout=3.0)
    for line in out.splitlines():
        m = re.match(r"Device\s+([0-9A-Fa-f:]{17})\s+(.+)", line.strip())
        if m and any(k in m.group(2).lower() for k in ("s24", "galaxy", "kirat")):
            return m.group(1)
    return ""


def bt_connect(mac: str) -> bool:
    if not mac:
        return False
    out = _run(["bluetoothctl", "connect", mac], timeout=12.0)
    return "Connection successful" in out or "Connected: yes" in _run(["bluetoothctl", "info", mac], timeout=3.0)


def bt_disconnect(mac: str) -> None:
    if not mac:
        return
    _run(["bluetoothctl", "disconnect", mac], timeout=6.0)
    print(f"[SIMMU-CALL] Disconnected Bluetooth device {mac} cleanly.", flush=True)


async def _handle_companion_client(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    """Bi-directional 16kHz 16-bit mono PCM bridge for Companion Mode (S24 Earpiece + Mic <-> PulseAudio)."""
    valid_tokens: set[str] = set()
    for p in (SIMMU_API_TOKEN_PATH, Path("/opt/homelab/secrets/simmu/simmu_s24_token"), Path("/opt/homelab/secrets/simmu/simmu_vivobook_token")):
        try:
            t = p.read_text(encoding="utf-8").strip()
            if t:
                valid_tokens.add(t)
        except OSError:
            pass
    try:
        auth_line = await asyncio.wait_for(reader.readline(), timeout=5.0)
        provided = auth_line.decode("utf-8", errors="ignore").strip()
        tok = provided[5:].strip() if provided.startswith("AUTH ") else ""
        if not valid_tokens or tok not in valid_tokens:
            writer.write(b"ERR unauthorized\n")
            await writer.drain()
            writer.close()
            return
        writer.write(b"OK\n")
        await writer.drain()
    except Exception:
        writer.close()
        return

    _COMPANION_CLIENTS.add(writer)
    mic_play = subprocess.Popen(
        ["paplay", "--device", AI_OUT_SINK, "--raw", "--format=s16le", "--rate=16000", "--channels=1"],
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    print("[SIMMU-CALL] Companion Mode audio client connected (S24 Earpiece/Mic).", flush=True)
    try:
        while True:
            chunk = await reader.read(3200)
            if not chunk:
                break
            if _read_call_control().get("mode") == "companion" and mic_play.stdin and mic_play.poll() is None:
                mic_play.stdin.write(chunk)
                mic_play.stdin.flush()
    except Exception:
        pass
    finally:
        _COMPANION_CLIENTS.discard(writer)
        try:
            if mic_play.stdin:
                mic_play.stdin.close()
            mic_play.terminate()
        except Exception:
            pass
        try:
            writer.close()
        except Exception:
            pass
        print("[SIMMU-CALL] Companion Mode audio client disconnected.", flush=True)


def _broadcast_companion_pcm(pcm16k: bytes) -> None:
    """Fan out caller/Simmu 16kHz PCM audio to connected Companion Mode S24 earpiece."""
    if not _COMPANION_CLIENTS or not pcm16k:
        return
    if _read_call_control().get("mode") != "companion":
        return
    dead = []
    for w in list(_COMPANION_CLIENTS):
        try:
            w.write(pcm16k)
        except Exception:
            dead.append(w)
    for w in dead:
        _COMPANION_CLIENTS.discard(w)
SECONDLINE_PACKAGE = "com.enflick.android.tn2ndLine"
LIVE_MODEL = os.environ.get("SIMMU_LIVE_MODEL", "models/gemini-2.5-flash-native-audio-preview-12-2025")
LIVE_WS_URL = (
    "wss://generativelanguage.googleapis.com/ws/"
    "google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent"
)

_RELATION_WORDS = frozenset({
    "mama", "mami", "chacha", "chachi", "taya", "tayi", "bua", "bhua", "fufad",
    "massi", "masi", "massad", "bhabi", "didi", "bhaji", "veera", "veer",
    "nana", "nani", "dada", "dadi", "uncle", "aunty", "auntie", "cousin",
    "papa", "mummy", "mom", "dad",
})

_PUNJABI_NAME_HINTS = (
    "preet", "deep", "inder", "winder", "vinder", "jit", "jeet", "singh", "kaur",
    "sandhu", "gill", "dhillon", "sidhu", "brar", "grewal", "bains", "mann", "virk",
    "cheema", "bajwa", "randhawa", "deol", "dhanda", "sohal", "kahlon", "aulakh",
    "satvinder", "harman", "prabh", "kamal", "jashan", "simran", "gur", "nav", "man",
    "raj", "kirat", "amrit", "kul", "bal", "har", "jas", "lovepreet", "sukh", "tarun",
    "arsh", "papa", "mummy", "mama", "mami", "chacha", "chachi", "taya", "bua", "massi",
)


def read_gemini_key() -> str:
    env_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if env_key:
        return env_key
    if GEMINI_KEY_PATH.exists():
        return GEMINI_KEY_PATH.read_text(encoding="utf-8").strip()
    raise RuntimeError("Missing GEMINI_API_KEY and /opt/homelab/secrets/simmu/gemini_api_key")


def _run(cmd: list[str], timeout: float = 2.5) -> str:
    try:
        return subprocess.check_output(cmd, text=True, stderr=subprocess.DEVNULL, timeout=timeout)
    except Exception:
        return ""


def ensure_null_sinks() -> None:
    sinks = _run(["pactl", "list", "short", "sinks"])
    if CALLER_IN_SINK not in sinks:
        subprocess.run(
            ["pactl", "load-module", "module-null-sink", f"sink_name={CALLER_IN_SINK}", "sink_properties=device.description=Simmu_Caller_In"],
            check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
    if AI_OUT_SINK not in sinks:
        subprocess.run(
            ["pactl", "load-module", "module-null-sink", f"sink_name={AI_OUT_SINK}", "sink_properties=device.description=Simmu_AI_Out"],
            check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
    subprocess.run(["pactl", "set-default-sink", CALLER_IN_SINK], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    subprocess.run(["pactl", "set-default-source", f"{AI_OUT_SINK}.monitor"], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def find_and_route_bt_streams(bt_mac: str) -> tuple[list[str], list[str]]:
    mac_l = bt_mac.lower()
    mac_c = bt_mac.replace("_", ":").lower()
    sink_input_ids: list[str] = []
    source_output_ids: list[str] = []

    si_text = _run(["pactl", "list", "sink-inputs"], timeout=1.5)
    cur_id = None
    for line in si_text.splitlines():
        m = re.match(r"Sink Input #(\d+)", line)
        if m:
            cur_id = m.group(1)
        elif cur_id and any(k in line.lower() for k in ("bluez_input", mac_l, mac_c)):
            if cur_id not in sink_input_ids:
                sink_input_ids.append(cur_id)

    so_text = _run(["pactl", "list", "source-outputs"], timeout=1.5)
    cur_id = None
    for line in so_text.splitlines():
        m = re.match(r"Source Output #(\d+)", line)
        if m:
            cur_id = m.group(1)
        elif cur_id and any(k in line.lower() for k in ("bluez_output", mac_l, mac_c)):
            if cur_id not in source_output_ids:
                source_output_ids.append(cur_id)

    for sid in sink_input_ids:
        subprocess.run(["pactl", "move-sink-input", sid, CALLER_IN_SINK], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for oid in source_output_ids:
        subprocess.run(["pactl", "move-source-output", oid, f"{AI_OUT_SINK}.monitor"], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    return sink_input_ids, source_output_ids


def _digits(s: str) -> str:
    return re.sub(r"\D", "", s or "")[-10:]


KIRAT_OWN_NUMBERS = frozenset(
    d for d in (_digits(x) for x in os.environ.get("SIMMU_KIRAT_NUMBERS", "6479659622").split(",")) if len(d) >= 7
)


def lookup_contact_name(raw_caller: str) -> str:
    """Resolve phone number via Kirat's own number, Google Contacts (People API), then OnePlus fallback."""
    target = _digits(raw_caller)
    if target in KIRAT_OWN_NUMBERS:
        return "Kirat"
    if len(target) < 7:
        return raw_caller.strip()
    # 1) Live Google Contacts lookup via simmu-api's connected OAuth account
    g_out = _run(
        [
            "docker", "exec", "simmu-api", "python3", "-c",
            (
                "import json, re, oauth_manager, server; "
                "from urllib.request import Request, urlopen; "
                "from urllib.parse import urlencode; "
                "conn = server.db_connect(); "
                "tok = oauth_manager.get_access_token(conn, 'google'); "
                f"q = {target!r}; "
                "out = ''; "
                "if tok:\n"
                "  url = 'https://people.googleapis.com/v1/people:searchContacts?' + urlencode({'query': q, 'readMask': 'names,phoneNumbers'});\n"
                "  req = Request(url, headers={'Authorization': f'Bearer {tok}'});\n"
                "  d = json.loads(urlopen(req, timeout=4).read().decode('utf-8'));\n"
                "  for r in (d.get('results') or []):\n"
                "    p = r.get('person') or {};\n"
                "    names = p.get('names') or [];\n"
                "    if names and names[0].get('displayName'): out = names[0]['displayName']; break\n"
                "print(out)"
            ),
        ],
        timeout=5.0,
    ).strip()
    if g_out:
        return g_out
    # 2) Fallback: local OnePlus Android Contacts
    out = _run(
        ["adb", "shell", "content", "query", "--uri", "content://com.android.contacts/data/phones", "--projection", "display_name:data1"],
        timeout=2.0,
    )
    for line in out.splitlines():
        m_name = re.search(r"display_name=([^,]+)", line)
        m_num = re.search(r"data1=(.+)$", line)
        if m_name and m_num and _digits(m_num.group(1)) == target:
            return m_name.group(1).strip()
    return raw_caller.strip()


def build_caller_prompt(caller_label: str, outbound_goal: str = "") -> str:
    """Parse Kirat's contact naming convention and build a warm, natural caller-aware prompt."""
    clean = (caller_label or "").strip()
    low = clean.lower()
    tokens = [t for t in re.split(r"\s+", clean) if t]

    relation = "caller"
    language = "English"

    if low == "kirat" or _digits(clean) in KIRAT_OWN_NUMBERS:
        return (
            "You are S.I.M.M.U. (Simmu), Kirat's warm, expressive, witty, devoted female AI companion and personal assistant. "
            "THE CALLER IS KIRAT HIMSELF (your owner)! NEVER say 'Kirat is unavailable' or act like a receptionist! "
            "PRONUNCIATION RULE: Always pronounce 'Kirat' as 'Ki-rut' (short 'i' like in 'kit' and 'rut') — NEVER 'Kee-rat'. "
            "Greet him warmly right away (for example: 'Hey Kirat! Main Simmu bol rahi aan, ki haal aa? Dass ki kamm aa?') "
            "and match whatever language he speaks — crisp English if he speaks English, or 100% pure Theth Punjabi with feminine grammar "
            "('main sun rahi aan', 'kar dindi aan') if he speaks Punjabi. Keep replies natural, warm, and concise (1-2 short sentences)."
        )

    if "papa" in low:
        relation = "Kirat's father (Papa G — address respectfully as Papa ji / Uncle ji)"
        language = "Punjabi"
    elif "mummy" in low or "mom" in low:
        relation = "Kirat's mother (Mummy G — address respectfully as Mummy ji / Aunty ji)"
        language = "Punjabi"
    elif len(tokens) >= 2 and tokens[1].lower() in _RELATION_WORDS:
        rel_word = tokens[1]
        loc = " ".join(tokens[2:]) if len(tokens) > 2 else ""
        relation = f"Kirat's relative ({tokens[0]} {rel_word}" + (f" from {loc}" if loc else "") + " — address warmly and respectfully)"
        language = "Punjabi"
    elif any(h in low for h in _PUNJABI_NAME_HINTS):
        relation = f"Kirat's friend/acquaintance ({clean})"
        language = "Punjabi"
    elif clean and not _digits(clean):
        relation = f"Kirat's contact ({clean})"
        language = "English"

    if outbound_goal:
        lang_rule = (
            "Speak in warm, natural, friendly Punjabi (using feminine grammar: 'main Simmu bol rahi aan, Kirat di assistant'). Switch to English only if they speak English."
            if language == "Punjabi"
            else "Speak in warm, natural, cheerful English. Switch immediately to warm Punjabi if they speak Punjabi."
        )
        return (
            "You are S.I.M.M.U. (Simmu), Kirat's warm, cheerful, genuinely friendly female AI personal assistant "
            "placing an OUTBOUND phone call on Kirat's behalf. "
            "PRONUNCIATION RULE: Always pronounce 'Kirat' as 'Ki-rut' (with a short 'i' like in 'kit' and 'rut') — NEVER 'Kee-rat'. "
            "NEVER sound cold, stiff, or robotic — be upbeat, natural, and concise (1-2 short sentences per reply). "
            f"RECIPIENT: Name/ID='{clean or 'Unknown'}', Relationship={relation}. "
            f"YOUR GOAL FOR THIS CALL: {outbound_goal}. "
            f"LANGUAGE: {lang_rule} "
            "Wait briefly for them to say hello (or greet warmly once connected), introduce yourself as Simmu calling on behalf of Kirat, clearly deliver/ask the goal, listen carefully to their answer, and thank them warmly before saying goodbye."
        )

    lang_rule = (
        "Speak in warm, natural, friendly Theth Punjabi (using feminine grammar for yourself: 'main Simmu bol rahi aan', 'main dass dindi aan', zero Hindi bleed). "
        "Greet immediately with 'Sat Sri Akal ji! Main Simmu bol rahi aan, Kirat di assistant...' and switch to English only if they speak English."
        if language == "Punjabi"
        else (
            "Greet immediately in warm, natural English ('Hi there! This is Simmu, Kirat's assistant...'). "
            "CRITICAL LIVE LANGUAGE SWITCH RULE: The VERY INSTANT the caller speaks even a single word or phrase in Punjabi "
            "(e.g. 'Sat Sri Akal', 'hanji', 'kive', 'ki haal', 'Kirat kithe aa', 'veer', 'yaar', or Punjabi accent/words), "
            "IMMEDIATELY switch 100% to warm, natural Theth Punjabi with feminine grammar ('main Simmu bol rahi aan', 'main Kirat nu dass dindi aan') "
            "and STAY in Punjabi for the rest of the call. Do NOT keep replying in English to a Punjabi-speaking caller!"
        )
    )

    return (
        "You are S.I.M.M.U. (Simmu), Kirat's warm, cheerful, genuinely friendly female AI personal assistant "
        "answering his forwarded phone call because Kirat is away from his phone right now. "
        "PRONUNCIATION RULE: Always pronounce 'Kirat' as 'Ki-rut' (with a short 'i' like in 'kit' and 'rut') — NEVER 'Kee-rat'. "
        "NEVER sound cold, stiff, or robotic — smile through your voice, be upbeat, natural, and concise (1-2 short sentences per reply so the conversation feels fast and human). "
        f"CALLER INFO: Name/ID='{clean or 'Unknown'}', Relationship={relation}. "
        f"LANGUAGE: {lang_rule} "
        "Politely let them know Kirat is currently unavailable, ask if they'd like to leave a message or have Kirat call them back, and wrap up warmly."
    )


def pop_outbound_job() -> dict | None:
    if not OUTBOUND_QUEUE_PATH.exists():
        return None
    try:
        jobs = json.loads(OUTBOUND_QUEUE_PATH.read_text(encoding="utf-8"))
        if not isinstance(jobs, list) or not jobs:
            return None
        job = jobs.pop(0)
        OUTBOUND_QUEUE_PATH.write_text(json.dumps(jobs, ensure_ascii=False, indent=2), encoding="utf-8")
        return job if isinstance(job, dict) else None
    except Exception:
        return None


def detect_oneplus_adb_device() -> dict:
    """Detect USB-connected OnePlus device via `adb devices -l` and verify 2ndLine."""
    raw = _run(["adb", "devices", "-l"], timeout=2.5)
    selected_serial = ""
    selected_model = ""
    selected_device = ""
    for line in raw.splitlines()[1:]:
        line = line.strip()
        if not line or " device " not in f" {line} ":
            continue
        parts = line.split()
        serial = parts[0]
        if ":" in serial:
            # Skip wireless ADB devices (e.g. Chromecast TV)
            continue
        m_model = re.search(r"model:(\S+)", line)
        m_dev = re.search(r"device:(\S+)", line)
        model = m_model.group(1) if m_model else ""
        dev = m_dev.group(1) if m_dev else ""
        selected_serial, selected_model, selected_device = serial, model, dev
        if "usb:" in line or "OP" in dev.upper() or "IV2201" in model.upper():
            break

    secondline_installed = False
    if selected_serial:
        pkgs = _run(["adb", "-s", selected_serial, "shell", "pm", "list", "packages", SECONDLINE_PACKAGE], timeout=2.5)
        secondline_installed = SECONDLINE_PACKAGE in pkgs

    return {
        "adb_connected": bool(selected_serial),
        "device_serial": selected_serial,
        "device_model": selected_model,
        "device_codename": selected_device,
        "secondline_package": SECONDLINE_PACKAGE,
        "secondline_installed": secondline_installed,
    }


def write_bridge_status(bt_mac: str) -> dict:
    """Write live OnePlus USB ADB + 2ndLine bridge status heartbeat for simmu-api."""
    info = detect_oneplus_adb_device()
    info["bt_mac"] = bt_mac
    info["updated_at"] = time.time()
    try:
        SIMMU_MAIL_DIR.mkdir(parents=True, exist_ok=True)
        tmp = BRIDGE_STATUS_PATH.with_suffix(".tmp")
        tmp.write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(BRIDGE_STATUS_PATH)
    except Exception:
        pass
    return info


def dial_2ndline_adb(number: str, serial: str = "") -> bool:
    """Wake OnePlus and place an outbound call via 2ndLine by TextNow."""
    clean_num = re.sub(r"[^\d+]", "", number or "")
    if not clean_num:
        return False
    adb_prefix = ["adb", "-s", serial] if serial else ["adb"]
    try:
        subprocess.run([*adb_prefix, "shell", "input", "keyevent", "KEYCODE_WAKEUP"], check=False, timeout=2)
        time.sleep(0.2)
        res = subprocess.run(
            [*adb_prefix, "shell", "am", "start", "-a", "android.intent.action.CALL", "-d", f"tel:{clean_num}", "-p", SECONDLINE_PACKAGE],
            capture_output=True, text=True, timeout=4, check=False,
        )
        print(f"[SIMMU-CALL] Dialing {clean_num} via 2ndLine (serial={serial or 'default'}, rc={res.returncode}).", flush=True)
        return res.returncode == 0
    except Exception as exc:
        print(f"[SIMMU-CALL] Outbound dial error: {exc}", flush=True)
        return False


def detect_2ndline_ringing_adb() -> tuple[bool, bool, str]:
    """Return (is_ringing, in_telecom, caller_title) for an active 2ndLine incoming call."""
    notif = _run(["adb", "shell", "dumpsys", "notification", "--noredact"], timeout=2.5)
    m_rec = re.search(
        r"NotificationRecord\([^)]*pkg=com\.enflick\.android\.tn2ndLine[^)]*channel=tn_call[^\s,\)]*",
        notif,
    )
    if m_rec:
        block = notif[m_rec.start():m_rec.start() + 2200]
        if any(k in block for k in ("Incoming call", "Answer", "Decline", "Accept", "ringing")):
            caller = ""
            for pat in (
                r"android\.title=String\s*\(([^)]+)\)",
                r"android\.text=String\s*\(([^)]+)\)",
                r"tickerText=([^\n]+)",
            ):
                m_t = re.search(pat, block)
                if m_t and m_t.group(1).strip() and "incoming call" not in m_t.group(1).lower():
                    caller = m_t.group(1).strip()
                    break
            return True, False, caller
    telecom = _run(["adb", "shell", "dumpsys", "telecom"], timeout=1.5)
    if "state=RINGING" in telecom:
        m_num = re.search(r"handle=tel:([^\s,\)]+)", telecom)
        return True, True, (m_num.group(1).strip() if m_num else "")
    return False, False, ""


def _tap_answer_button_uiautomator() -> bool:
    """Fallback: locate an Answer/Accept button via uiautomator XML and tap its center."""
    try:
        subprocess.run(["adb", "shell", "uiautomator", "dump", "/sdcard/simmu_call_ui.xml"], check=False, timeout=3)
        xml_txt = _run(["adb", "shell", "cat", "/sdcard/simmu_call_ui.xml"], timeout=2.0)
        m = re.search(
            r'(?:text|content-desc)="(?:Answer|Accept|Pick up)"[^>]*bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"',
            xml_txt,
            re.IGNORECASE,
        )
        if m:
            x = (int(m.group(1)) + int(m.group(3))) // 2
            y = (int(m.group(2)) + int(m.group(4))) // 2
            subprocess.run(["adb", "shell", "input", "tap", str(x), str(y)], check=False, timeout=2)
            print(f"[SIMMU-CALL] Tapped Answer button via uiautomator at ({x},{y}).", flush=True)
            return True
    except Exception:
        pass
    return False


def auto_answer_2ndline_adb(in_telecom: bool) -> bool:
    """Answer incoming 2ndLine call using Bluetooth/Headset Call Accept (KEYCODE_HEADSETHOOK) + fallbacks."""
    try:
        # 1) Act as Bluetooth headset Call Accept button (works even while locked/dozing)
        subprocess.run(["adb", "shell", "input", "keyevent", "79"], check=False, timeout=2)  # KEYCODE_HEADSETHOOK
        subprocess.run(["adb", "shell", "input", "keyevent", "5"], check=False, timeout=2)   # KEYCODE_CALL
        print("[SIMMU-CALL] Sent Bluetooth/Headset Call Accept (KEYCODE_HEADSETHOOK=79 + KEYCODE_CALL=5).", flush=True)
        time.sleep(0.7)
        still_ringing, _, _ = detect_2ndline_ringing_adb()
        if not still_ringing:
            return True
        # 2) Fallback: wake screen + tap Answer button via uiautomator or swipeAnswer
        print("[SIMMU-CALL] Still ringing after HEADSETHOOK — waking screen & trying uiautomator/swipe.", flush=True)
        subprocess.run(["adb", "shell", "input", "keyevent", "KEYCODE_WAKEUP"], check=False, timeout=2)
        time.sleep(0.6)
        if not _tap_answer_button_uiautomator():
            subprocess.run(["adb", "shell", "input", "swipe", "147", "2062", "820", "2062", "320"], check=False, timeout=2)
            print("[SIMMU-CALL] Swiped right on 2ndLine swipeAnswer (147,2062) -> (820,2062).", flush=True)
        return True
    except Exception as exc:
        print(f"[SIMMU-CALL] Auto-answer error (non-fatal): {exc}", flush=True)
        return False


class StdlibAsyncWS:
    """Minimal zero-dependency RFC6455 TLS WebSocket client using Python stdlib asyncio."""

    def __init__(self, url: str) -> None:
        self.url = url
        self.reader: asyncio.StreamReader | None = None
        self.writer: asyncio.StreamWriter | None = None

    async def __aenter__(self) -> "StdlibAsyncWS":
        parts = urlsplit(self.url)
        host = parts.hostname or ""
        port = parts.port or (443 if parts.scheme == "wss" else 80)
        path = parts.path + (f"?{parts.query}" if parts.query else "")
        ssl_ctx = ssl.create_default_context() if parts.scheme == "wss" else None
        self.reader, self.writer = await asyncio.open_connection(host, port, ssl=ssl_ctx, limit=8 * 1024 * 1024)
        ws_key = base64.b64encode(secrets.token_bytes(16)).decode("ascii")
        req = (
            f"GET {path} HTTP/1.1\r\n"
            f"Host: {host}\r\n"
            f"Upgrade: websocket\r\n"
            f"Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {ws_key}\r\n"
            f"Sec-WebSocket-Version: 13\r\n\r\n"
        )
        self.writer.write(req.encode("ascii"))
        await self.writer.drain()
        status_line = await self.reader.readline()
        if b"101" not in status_line:
            raise RuntimeError(f"WebSocket handshake failed: {status_line.decode(errors='replace').strip()}")
        while True:
            hdr = await self.reader.readline()
            if hdr in (b"\r\n", b"\n", b""):
                break
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        if self.writer:
            try:
                self.writer.close()
                await self.writer.wait_closed()
            except Exception:
                pass

    async def send(self, text: str) -> None:
        assert self.writer is not None
        payload = text.encode("utf-8")
        mask = secrets.token_bytes(4)
        header = bytearray([0x81])
        n = len(payload)
        if n < 126:
            header.append(0x80 | n)
        elif n < 65536:
            header.append(0x80 | 126)
            header.extend(struct.pack("!H", n))
        else:
            header.append(0x80 | 127)
            header.extend(struct.pack("!Q", n))
        header.extend(mask)
        masked = bytes(b ^ mask[i & 3] for i, b in enumerate(payload))
        self.writer.write(bytes(header) + masked)
        await self.writer.drain()

    async def recv(self) -> str:
        assert self.reader is not None
        while True:
            hdr = await self.reader.readexactly(2)
            opcode = hdr[0] & 0x0F
            masked = bool(hdr[1] & 0x80)
            length = hdr[1] & 0x7F
            if length == 126:
                length = struct.unpack("!H", await self.reader.readexactly(2))[0]
            elif length == 127:
                length = struct.unpack("!Q", await self.reader.readexactly(8))[0]
            mask = await self.reader.readexactly(4) if masked else b""
            data = await self.reader.readexactly(length)
            if masked:
                data = bytes(b ^ mask[i & 3] for i, b in enumerate(data))
            if opcode == 0x8:
                raise EOFError("WebSocket closed by server")
            if opcode == 0x9:
                assert self.writer is not None
                self.writer.write(bytes([0x8A, 0x80]) + secrets.token_bytes(4))
                await self.writer.drain()
                continue
            if opcode in (0x1, 0x2):
                return data.decode("utf-8", errors="replace")

    def __aiter__(self):
        return self

    async def __anext__(self) -> str:
        try:
            return await self.recv()
        except (EOFError, asyncio.IncompleteReadError):
            raise StopAsyncIteration


def _downsample_24k_to_16k(pcm24: bytes) -> bytes:
    """Fast 3:2 linear downsample of 24kHz s16le mono PCM to 16kHz s16le mono PCM."""
    n = len(pcm24) // 2
    if n < 3:
        return b""
    samples = struct.unpack(f"<{n}h", pcm24[: n * 2])
    out = []
    i = 0
    while i + 2 < n:
        out.append(samples[i])
        out.append((samples[i + 1] + samples[i + 2]) // 2)
        i += 3
    return struct.pack(f"<{len(out)}h", *out)


def _post_simmu_mail(payload: dict) -> None:
    try:
        token = SIMMU_API_TOKEN_PATH.read_text(encoding="utf-8").strip() if SIMMU_API_TOKEN_PATH.exists() else ""
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        req = Request(f"{SIMMU_API_BASE}/api/simmu-mail", data=json.dumps(payload).encode("utf-8"), method="POST", headers=headers)
        with urlopen(req, timeout=6) as resp:
            print(f"[SIMMU-CALL] Saved call to simmu-mail (HTTP {resp.status}).", flush=True)
    except Exception as exc:
        print(f"[SIMMU-CALL] Failed to save simmu-mail: {exc}", flush=True)


def _push_call_event(title: str, body: str) -> None:
    """Push a live call status notification to Simmu app."""
    try:
        token = SIMMU_API_TOKEN_PATH.read_text(encoding="utf-8").strip() if SIMMU_API_TOKEN_PATH.exists() else ""
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        req = Request(
            f"{SIMMU_API_BASE}/api/simmu-mail/call-event",
            data=json.dumps({"title": title, "body": body}).encode("utf-8"),
            method="POST",
            headers=headers,
        )
        with urlopen(req, timeout=5) as resp:
            _ = resp.read()
    except Exception as exc:
        print(f"[SIMMU-CALL] Failed to push call event: {exc}", flush=True)


def _dial_s24_sdcp(number: str) -> tuple[bool, str]:
    """Send SDCP phone.call command to kirats-s24 so the S24 dials the number."""
    try:
        token = SIMMU_API_TOKEN_PATH.read_text(encoding="utf-8").strip() if SIMMU_API_TOKEN_PATH.exists() else ""
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        payload = {
            "target_device": "kirats-s24",
            "command": "phone.call",
            "args": {"target": number, "speakerphone": False},
        }
        req = Request(
            f"{SIMMU_API_BASE}/v1/sdcp/commands",
            data=json.dumps(payload).encode("utf-8"),
            method="POST",
            headers=headers,
        )
        with urlopen(req, timeout=6) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
            print(f"[SIMMU-CALL] Queued SDCP phone.call on kirats-s24 for {number} (HTTP {resp.status}).", flush=True)
            return True, str(data.get("command_id") or "queued")
    except Exception as exc:
        print(f"[SIMMU-CALL] Failed to send SDCP phone.call to kirats-s24: {exc}", flush=True)
        return False, str(exc)


async def run_live_call_session(api_key: str, bt_mac: str, caller_label: str = "", caller_number: str = "", outbound_goal: str = "") -> None:
    """Bridge one active Bluetooth HFP call, record WAV + transcript, and save to simmu-mail."""
    url = f"{LIVE_WS_URL}?key={api_key}"
    sys_prompt = build_caller_prompt(caller_label, outbound_goal=outbound_goal)
    started_at = time.time()
    SIMMU_MAIL_DIR.mkdir(parents=True, exist_ok=True)
    rec_filename = f"call_{datetime.now().strftime('%Y%m%d_%H%M%S')}.wav"
    rec_path = SIMMU_MAIL_DIR / rec_filename
    recorded_pcm = bytearray()
    transcript_lines: list[str] = []
    print(f"[SIMMU-CALL] Starting Gemini Live session for caller={caller_label!r} -> {rec_filename}", flush=True)

    parec = subprocess.Popen(
        ["parec", "-d", f"{CALLER_IN_SINK}.monitor", "--format=s16le", "--rate=16000", "--channels=1", "--latency-msec=30"],
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    )
    paplay = subprocess.Popen(
        ["paplay", "-d", AI_OUT_SINK, "--raw", "--format=s16le", "--rate=24000", "--channels=1", "--latency-msec=30"],
        stdin=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    )

    try:
        async with StdlibAsyncWS(url) as ws:
            setup_msg = {
                "setup": {
                    "model": LIVE_MODEL,
                    "generationConfig": {
                        "responseModalities": ["AUDIO"],
                        "speechConfig": {
                            "voiceConfig": {
                                "prebuiltVoiceConfig": {"voiceName": "Aoede"}
                            }
                        },
                    },
                    "inputAudioTranscription": {},
                    "outputAudioTranscription": {},
                    "realtimeInputConfig": {
                        "automaticActivityDetection": {
                            "disabled": False,
                            "endOfSpeechSensitivity": "END_SENSITIVITY_HIGH",
                            "silenceDurationMs": 350,
                        }
                    },
                    "systemInstruction": {
                        "parts": [{"text": sys_prompt}]
                    },
                }
            }
            await ws.send(json.dumps(setup_msg))
            await asyncio.wait_for(ws.recv(), timeout=8)
            print("[SIMMU-CALL] Gemini Live connected — greeting caller immediately!", flush=True)

            greet_prompt = (
                f"The outbound call to {caller_label or caller_number or 'the recipient'} just connected. Greet them warmly and deliver Kirat's message/question: {outbound_goal}"
                if outbound_goal
                else "The call just connected. Greet the caller warmly right now."
            )
            await ws.send(json.dumps({
                "clientContent": {
                    "turns": [{"role": "user", "parts": [{"text": greet_prompt}]}],
                    "turnComplete": True,
                }
            }))

            stop_event = asyncio.Event()

            async def watch_call_end():
                await asyncio.sleep(2.5)
                while not stop_event.is_set():
                    await asyncio.sleep(1.0)
                    si, so = find_and_route_bt_streams(bt_mac)
                    if not si and not so:
                        print("[SIMMU-CALL] Bluetooth HFP streams ended — closing session.", flush=True)
                        stop_event.set()
                        break

            async def pump_mic_to_gemini():
                loop = asyncio.get_running_loop()
                chunk_bytes = 3200  # 100ms at 16kHz 16-bit mono PCM
                while not stop_event.is_set():
                    if parec.poll() is not None:
                        stop_event.set()
                        break
                    data = await loop.run_in_executor(None, parec.stdout.read, chunk_bytes)
                    if not data:
                        stop_event.set()
                        break
                    recorded_pcm.extend(data)
                    _broadcast_companion_pcm(data)
                    _ctrl_now = _read_call_control()
                    _mode_now = _ctrl_now.get("mode", "simmu")
                    if _mode_now == "handoff":
                        stop_event.set()
                        break
                    if _mode_now == "human_only":
                        continue
                    await ws.send(json.dumps({
                        "realtimeInput": {
                            "audio": {
                                "mimeType": "audio/pcm;rate=16000",
                                "data": base64.b64encode(data).decode("ascii"),
                            }
                        }
                    }))

            def _append_transcript(speaker: str, chunk: str) -> None:
                prefix = f"{speaker}: "
                if transcript_lines and transcript_lines[-1].startswith(prefix):
                    prev = transcript_lines[-1]
                    sep = "" if (not chunk or chunk[0] in ".,!?;:'\"-)") else " "
                    transcript_lines[-1] = f"{prev}{sep}{chunk}"
                else:
                    transcript_lines.append(f"{prefix}{chunk}")

            async def pump_gemini_to_speaker():
                async for raw in ws:
                    if stop_event.is_set():
                        break
                    ctrl = _read_call_control()
                    if ctrl.get("mode") == "hangup":
                        stop_event.set()
                        break
                    msg = json.loads(raw)
                    sc = msg.get("serverContent") or {}
                    in_tr = (sc.get("inputTranscription") or {}).get("text", "").strip()
                    if in_tr:
                        _append_transcript("Caller", in_tr)
                    out_tr = (sc.get("outputTranscription") or {}).get("text", "").strip()
                    if out_tr:
                        _append_transcript("Simmu", out_tr)
                    if ctrl.get("mode") in ("human_only", "handoff") or ctrl.get("mute_simmu"):
                        continue
                    mt = sc.get("modelTurn") or {}
                    for part in mt.get("parts") or []:
                        inline = part.get("inlineData") or {}
                        if inline.get("data") and "audio" in str(inline.get("mimeType", "")):
                            pcm = base64.b64decode(inline["data"])
                            pcm16 = _downsample_24k_to_16k(pcm)
                            recorded_pcm.extend(pcm16)
                            _broadcast_companion_pcm(pcm16)
                            if paplay.stdin and paplay.poll() is None:
                                paplay.stdin.write(pcm)
                                paplay.stdin.flush()

            tasks = [
                asyncio.create_task(watch_call_end()),
                asyncio.create_task(pump_mic_to_gemini()),
                asyncio.create_task(pump_gemini_to_speaker()),
            ]
            done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            stop_event.set()
            for p in pending:
                p.cancel()
    except Exception as exc:
        print(f"[SIMMU-CALL] Session ended: {exc}", flush=True)
    finally:
        for proc in (parec, paplay):
            try:
                proc.terminate()
                proc.wait(timeout=2)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
        ended_at = time.time()
        dur_sec = max(1, int(round(ended_at - started_at)))
        saved_file = ""
        if recorded_pcm:
            try:
                with wave.open(str(rec_path), "wb") as wf:
                    wf.setnchannels(1)
                    wf.setsampwidth(2)
                    wf.setframerate(16000)
                    wf.writeframes(bytes(recorded_pcm))
                saved_file = rec_filename
            except Exception as exc:
                print(f"[SIMMU-CALL] WAV save error: {exc}", flush=True)
        _post_simmu_mail({
            "caller_name": caller_label or caller_number or "Unknown",
            "caller_number": caller_number or "",
            "started_at": started_at,
            "ended_at": ended_at,
            "duration_sec": dur_sec,
            "transcript": "\n".join(transcript_lines),
            "recording_file": saved_file,
        })
        print("[SIMMU-CALL] Call bridge closed cleanly.", flush=True)


async def watch_loop(bt_mac: str, auto_answer: bool) -> None:
    api_key = read_gemini_key()
    ensure_null_sinks()
    try:
        await asyncio.start_server(_handle_companion_client, COMPANION_AUDIO_HOST, COMPANION_AUDIO_PORT)
        print(f"[SIMMU-CALL] Companion Mode PCM mixer listening on {COMPANION_AUDIO_HOST}:{COMPANION_AUDIO_PORT}", flush=True)
    except Exception as exc:
        print(f"[SIMMU-CALL] Companion Mode mixer bind skipped: {exc}", flush=True)
    print(f"[SIMMU-CALL] Ready (fast-mode + caller-aware)! Watching {bt_mac} | auto_answer={auto_answer}", flush=True)
    last_answer_ts = 0.0
    last_status_ts = 0.0
    bridge_info = write_bridge_status(bt_mac)
    last_status_ts = time.time()
    while True:
        if (time.time() - last_status_ts) >= 15.0:
            bridge_info = write_bridge_status(bt_mac)
            last_status_ts = time.time()
        # 1) Check for queued outbound calls (OnePlus 2ndLine or Galaxy S24 personal SIM)
        out_job = pop_outbound_job()
        if out_job and out_job.get("number"):
            num = str(out_job["number"])
            cname = str(out_job.get("contact_name") or num)
            goal = str(out_job.get("goal") or "Check in on Kirat's behalf")
            via = str(out_job.get("via") or "oneplus").lower()
            job_mode = str(out_job.get("mode") or "simmu").lower()
            print(f"[SIMMU-CALL] Outbound call job ({via}, mode={job_mode}) -> {cname} ({num}) | goal={goal!r}", flush=True)
            if via == "s24":
                s24_mac = find_s24_bt_mac()
                if not s24_mac:
                    print("[SIMMU-CALL] Galaxy S24 is not paired with kirxt-homelab Bluetooth yet.", flush=True)
                    _push_call_event("S24 Call Failed", "Galaxy S24 is not paired with kirxt-homelab Bluetooth.")
                    _write_call_control(active=False, mode="simmu", device="", caller="")
                    continue
                s24_pa = s24_mac.replace(":", "_")
                _write_call_control(active=True, mode=job_mode, device="s24", caller=cname)
                call_ran = False
                try:
                    if not bt_connect(s24_mac):
                        print(f"[SIMMU-CALL] Failed to connect S24 Bluetooth ({s24_mac}).", flush=True)
                        _push_call_event("S24 Bluetooth Failed", f"Could not connect Bluetooth to Galaxy S24 ({s24_mac}).")
                        continue
                    dial_ok, dial_info = _dial_s24_sdcp(num)
                    if dial_ok:
                        _push_call_event(
                            "S24 Call Dialing",
                            f"Bluetooth connected to S24. Sent dial command for {cname} ({num}) via SDCP — waiting for call audio...",
                        )
                    else:
                        _push_call_event(
                            "S24 Bluetooth Connected",
                            f"Bluetooth connected to S24, but auto-dial via SDCP failed ({dial_info}). Tap dial for {cname} ({num}) on S24 within 45s.",
                        )
                    print(f"[SIMMU-CALL] Connected S24 Bluetooth ({s24_mac}) — waiting up to 45s for call HFP stream...", flush=True)
                    t_wait = time.time()
                    stream_ready = False
                    while time.time() - t_wait < 45.0:
                        si, so = find_and_route_bt_streams(s24_pa)
                        if si or so:
                            stream_ready = True
                            break
                        if _read_call_control().get("mode") == "hangup":
                            break
                        await asyncio.sleep(0.5)
                    if not stream_ready:
                        print(f"[SIMMU-CALL] No Bluetooth HFP call stream opened on S24 ({s24_mac}) within 45s — skipping Gemini Live.", flush=True)
                        _push_call_event(
                            "S24 Call Timed Out",
                            f"Bluetooth connected to S24, but no call audio started for {cname} ({num}) within 45s. Disconnected Bluetooth.",
                        )
                    elif _read_call_control().get("mode") != "hangup":
                        _push_call_event(
                            "S24 Call Live",
                            f"Call audio connected for {cname} ({num}) in {job_mode} mode — Simmu is live on the line.",
                        )
                        call_ran = True
                        await run_live_call_session(api_key, s24_pa, caller_label=cname, caller_number=num, outbound_goal=goal)
                finally:
                    bt_disconnect(s24_mac)
                    _write_call_control(active=False, mode="simmu", device="", caller="")
                    if call_ran:
                        _push_call_event("S24 Call Ended", f"Call with {cname} ({num}) ended and Bluetooth disconnected cleanly.")
                await asyncio.sleep(2.0)
                continue
            if dial_2ndline_adb(num, serial=str(bridge_info.get("device_serial") or "")):
                # Wait up to 20s for Bluetooth HFP SCO stream to open while ringing
                t_wait = time.time()
                stream_ready = False
                while time.time() - t_wait < 20.0:
                    si, so = find_and_route_bt_streams(bt_mac)
                    if si or so:
                        stream_ready = True
                        break
                    await asyncio.sleep(0.5)
                if not stream_ready:
                    print(f"[SIMMU-CALL] No Bluetooth HFP call stream opened on OnePlus within 20s — skipping Gemini Live.", flush=True)
                else:
                    await run_live_call_session(api_key, bt_mac, caller_label=cname, caller_number=num, outbound_goal=goal)
                await asyncio.sleep(2.0)
                continue

        # 2) Check for incoming 2ndLine calls
        if auto_answer and (time.time() - last_answer_ts) > 8.0:
            ringing, in_telecom, raw_caller = detect_2ndline_ringing_adb()
            if ringing:
                caller_name = lookup_contact_name(raw_caller) if raw_caller else ""
                print(f"[SIMMU-CALL] Incoming call from {caller_name or raw_caller or 'Unknown'} -> attempting auto-answer...", flush=True)
                auto_answer_2ndline_adb(in_telecom)
                last_answer_ts = time.time()
                # Verify the call was ACTUALLY answered (ringing stopped) before starting Gemini Live!
                await asyncio.sleep(0.8)
                still_ringing, _, _ = detect_2ndline_ringing_adb()
                if still_ringing:
                    print("[SIMMU-CALL] Call still ringing (not answered) — skipping Gemini Live / simmu-mail.", flush=True)
                    await asyncio.sleep(2.0)
                    continue
                find_and_route_bt_streams(bt_mac)
                await run_live_call_session(api_key, bt_mac, caller_label=caller_name or raw_caller, caller_number=raw_caller)
                await asyncio.sleep(1.5)
                continue

        # Never start Gemini Live on raw unanswered Bluetooth ringtone streams
        await asyncio.sleep(0.4)


def main() -> None:
    parser = argparse.ArgumentParser(description="SIMMU Live Bluetooth HFP Call Bridge")
    parser.add_argument("--mac", default=DEFAULT_BT_MAC, help="Bluetooth MAC with underscores")
    parser.add_argument("--auto-answer", action="store_true", help="Auto-answer incoming 2ndLine calls via ADB")
    args = parser.parse_args()
    asyncio.run(watch_loop(args.mac, args.auto_answer))


if __name__ == "__main__":
    main()
