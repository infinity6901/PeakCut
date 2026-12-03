"""Approve clips from your phone. When this is on (Settings: Telegram bot + "Ask me on Telegram"), every finished clip is
sent to your Telegram chat with Approve and Skip buttons. Reply to the message with some words to change the clip's
title. Approve marks the clip approved and keeps its heading in the hook bank; Skip marks it skipped. Nothing is posted
by this: it is a quick yes/no you can give from anywhere.

Only messages from the saved chat are obeyed. The bot token never leaves the server and is never put in an error."""
from __future__ import annotations

import json
import secrets
import threading
import time
from pathlib import Path

import httpx

from . import accounts, auth, config, ctx, hookbank, logs

log = logs.get("phone")
MAX_VIDEO = 49_000_000          # Telegram bots can send files up to 50 MB
PENDING_KEEP = 200
_lock = threading.RLock()
_offsets: dict = {}


def enabled() -> bool:
    s = accounts.settings()
    return bool(s.get("telegram_approve") and s["telegram_token"] and s["telegram_chat"])


def _call(method: str, data: dict | None = None, files: dict | None = None) -> dict:
    """One Telegram call. Raises RuntimeError without the token in the message."""
    token = accounts.settings()["telegram_token"]
    try:
        r = httpx.post(f"https://api.telegram.org/bot{token}/{method}", data=data if files else None,
                       json=None if files else data, files=files, timeout=60 if files else 20)
        body = r.json()
    except Exception:  # noqa: BLE001
        raise RuntimeError("Telegram: could not connect") from None
    if not body.get("ok"):
        raise RuntimeError(f"Telegram said: {str(body.get('description') or r.status_code)[:100]}")
    return body.get("result")


def _file() -> Path:
    return config.user_dir(ctx.uid()) / "phone_pending.json"


def _read() -> dict:
    try:
        d = json.loads(_file().read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _write(d: dict) -> None:
    keep = dict(sorted(d.items(), key=lambda kv: kv[1].get("at", 0))[-PENDING_KEEP:])
    f = _file()
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(keep), encoding="utf-8")
    tmp.replace(f)


def _caption(clip: dict) -> str:
    bits = [clip.get("title") or clip.get("hook") or "New clip",
            f"Score {clip.get('score', 0)} · {int(clip.get('end', 0) - clip.get('start', 0))}s"]
    if clip.get("pinned_comment"):
        bits.append("Pinned: " + clip["pinned_comment"])
    bits.append("Reply with words to change the title.")
    return "\n".join(bits)[:1000]


def offer(job: dict, clip: dict) -> bool:
    """Send a finished clip to the phone in the background, so a slow upload never holds up rendering.
    False when this is off (never raises)."""
    try:
        if not enabled() or clip.get("approval"):
            return False
        threading.Thread(target=ctx.bind(_send), args=(job, clip), daemon=True).start()
        return True
    except Exception:  # noqa: BLE001
        return False


def _send(job: dict, clip: dict) -> bool:
    from . import jobs
    try:
        token = secrets.token_hex(4)
        chat = accounts.settings()["telegram_chat"]
        keyboard = json.dumps({"inline_keyboard": [[{"text": "✅ Approve", "callback_data": "ok:" + token},
                                                    {"text": "⏭ Skip", "callback_data": "no:" + token}]]})
        f = Path(job["dir"]) / "clips" / Path(str(clip.get("file") or "")).name
        sent = None
        if f.is_file() and f.stat().st_size < MAX_VIDEO:
            with open(f, "rb") as fh:
                sent = _call("sendVideo", {"chat_id": chat, "caption": _caption(clip), "reply_markup": keyboard},
                             {"video": (f.name, fh, "video/mp4")})
        else:
            sent = _call("sendMessage", {"chat_id": chat, "text": _caption(clip) + "\n(Too big to send here: open PeakCut.)",
                                         "reply_markup": json.loads(keyboard)})
        with _lock:
            d = _read()
            d[token] = {"job": job["id"], "clip": clip["id"], "msg": (sent or {}).get("message_id"), "at": time.time()}
            _write(d)
        clip["approval"] = "asked"
        jobs.save(job)
        return True
    except Exception as e:  # noqa: BLE001
        log.warning("phone approval not sent: %s", e)
        return False


def _find(job_id: str, clip_id: str):
    from . import jobs
    job = jobs.get(job_id)
    clip = next((c for c in (job or {}).get("clips", []) if c.get("id") == clip_id), None)
    return job, clip


def _file_accounts() -> Path:
    return config.user_dir(ctx.uid()) / "approve_accounts.json"


def post_accounts() -> list:
    """The accounts a clip is queued for when it is approved (empty: approving only marks it)."""
    try:
        ids = json.loads(_file_accounts().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    mine = {a["id"] for a in accounts.list_accounts()}
    return [i for i in ids if isinstance(i, str) and i in mine] if isinstance(ids, list) else []


def set_post_accounts(ids) -> list:
    mine = {a["id"] for a in accounts.list_accounts()}
    keep = [i for i in dict.fromkeys(ids or []) if isinstance(i, str) and i in mine][:6]
    f = _file_accounts()
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(keep), encoding="utf-8")
    return keep


def apply(job: dict, clip: dict, verdict: str) -> str:
    """Approve ("approved") or skip ("skipped") a clip, from the phone or the page. Approving keeps its heading in the
    hook bank and, when accounts are chosen for it, puts the clip in the post queue (never twice for the same account).
    Returns a short sentence for the person."""
    from . import jobs, posting
    if clip.get("status") != "done":
        return "That clip is not finished yet."
    clip["approval"] = verdict
    note = ""
    if verdict == "approved":
        hookbank.add(clip.get("hook") or clip.get("title"), clip.get("score", 0), clip.get("category", ""), "approved")
        ids = post_accounts()
        if ids:
            try:
                made = posting.enqueue(job, clip, ids)
                note = f" Queued for {len(made)} account(s)." if made else " Already queued."
            except Exception as e:  # noqa: BLE001
                note = " It could not be queued: " + str(e)[:80]
    jobs.save(job)
    return ("Approved." if verdict == "approved" else "Skipped.") + note


def decide(token: str, verdict: str) -> str:
    """Apply a button press. Returns the short answer shown to the phone."""
    from . import jobs
    with _lock:
        p = _read().get(token)
    if not p:
        return "That clip is no longer waiting."
    job, clip = _find(p["job"], p["clip"])
    if not clip:
        return "That clip is gone."
    return apply(job, clip, "approved" if verdict == "ok" else "skipped")


def retitle(msg_id, text: str) -> str:
    from . import jobs
    with _lock:
        p = next((v for v in _read().values() if v.get("msg") == msg_id), None)
    if not p:
        return ""
    job, clip = _find(p["job"], p["clip"])
    if not clip:
        return ""
    jobs.save_post_text(job, clip, {"title": " ".join(text.split())[:100]})
    return "Title changed."


def poll_once() -> int:
    """Read what was tapped or written since last time. Returns how many updates were used."""
    if not enabled():
        return 0
    uid = ctx.uid()
    chat = str(accounts.settings()["telegram_chat"])
    ups = _call("getUpdates", {"offset": _offsets.get(uid, 0), "timeout": 0, "allowed_updates": ["message", "callback_query"]}) or []
    used = 0
    for u in ups:
        _offsets[uid] = max(_offsets.get(uid, 0), int(u.get("update_id", 0)) + 1)
        cb = u.get("callback_query")
        msg = u.get("message")
        try:
            if cb and str((cb.get("message") or {}).get("chat", {}).get("id")) == chat:
                verb, _, token = str(cb.get("data") or "").partition(":")
                if verb in ("ok", "no"):
                    answer = decide(token, verb)
                    _call("answerCallbackQuery", {"callback_query_id": cb["id"], "text": answer})
                    used += 1
            elif msg and str(msg.get("chat", {}).get("id")) == chat and msg.get("text") and msg.get("reply_to_message"):
                ans = retitle(msg["reply_to_message"].get("message_id"), msg["text"])
                if ans:
                    _call("sendMessage", {"chat_id": chat, "text": ans, "reply_to_message_id": msg.get("message_id")})
                    used += 1
        except Exception as e:  # noqa: BLE001
            log.warning("phone update skipped: %s", e)
    return used


def loop():
    while True:
        time.sleep(8)
        for uid in auth.user_ids():
            try:
                with ctx.as_user(uid):
                    poll_once()
            except Exception as e:  # noqa: BLE001
                log.debug("phone poll: %s", e)
