"""CBYT Telegram-confirmed web login service.

Run as a separate Render Web Service. Secrets are environment variables only;
never place the Telegram bot token in the static website or repository.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import html
import json
import logging
import os
import secrets
import threading
import time
from collections import Counter
from typing import Any

import requests
import telebot
from flask import Flask, jsonify, request

AUTH_BOT_TOKEN = os.getenv("AUTH_BOT_TOKEN", "").strip()
AUTH_BOT_USERNAME = os.getenv("AUTH_BOT_USERNAME", "CBYTLoginBot").strip().lstrip("@")
GITHUB_REPO = os.getenv("GITHUB_REPO", "myxortova463-debug/cbyt").strip()
GITHUB_BRANCH = os.getenv("GITHUB_BRANCH", "main").strip()
ALLOWED_ORIGIN = os.getenv("SITE_ORIGIN", "https://myxortova463-debug.github.io").rstrip("/")
SITE_BASE_PATH = os.getenv("SITE_BASE_PATH", "/cbyt/")
RAW_BASE = f"https://raw.githubusercontent.com/{GITHUB_REPO}/{GITHUB_BRANCH}/"
CHALLENGE_TTL = 10 * 60
SESSION_TTL = 30 * 24 * 60 * 60
ADMIN_TELEGRAM_ID = int(os.getenv("ADMIN_TELEGRAM_ID", "5956091492"))
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN", "").strip()
DATA_CACHE_TTL = 20

app = Flask(__name__)
lock = threading.RLock()
challenges: dict[str, dict[str, Any]] = {}
data_cache: dict[str, tuple[float, Any]] = {}
login_attempts: dict[str, list[float]] = {}
auth_bot: telebot.TeleBot | None = None


def _cors(response):
    origin = request.headers.get("Origin", "").rstrip("/")
    if origin == ALLOWED_ORIGIN:
        response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Vary"] = "Origin"
        response.headers["Access-Control-Allow-Headers"] = "Authorization, Content-Type, X-Login-Verifier"
        response.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, OPTIONS"
        response.headers["Access-Control-Max-Age"] = "600"
    response.headers["Cache-Control"] = "no-store"
    return response


app.after_request(_cors)


def _json_options():
    return ("", 204)


def _get_data(filename: str) -> Any:
    now = time.time()
    cached = data_cache.get(filename)
    if cached and now - cached[0] < DATA_CACHE_TTL:
        return cached[1]
    url = RAW_BASE + filename + "?v=" + str(int(now))
    response = requests.get(url, timeout=12, headers={"Cache-Control": "no-cache"})
    response.raise_for_status()
    value = response.json()
    data_cache[filename] = (now, value)
    return value


def _place(table: dict, uid: int) -> int | None:
    key = str(uid)
    values = []
    for player_id, value in (table or {}).items():
        try:
            values.append((str(player_id), int(value)))
        except (TypeError, ValueError):
            continue
    ordered = sorted(values, key=lambda row: row[1], reverse=True)
    for index, (player_id, _) in enumerate(ordered, 1):
        if player_id == key:
            return index
    return None


def _winter_place(players: dict, uid: int, metric: str) -> int | None:
    key = str(uid)
    values = []
    for player_id, stats in (players or {}).items():
        try:
            values.append((str(player_id), int((stats or {}).get(metric, 0))))
        except (TypeError, ValueError):
            continue
    ordered = sorted(values, key=lambda row: row[1], reverse=True)
    for index, (player_id, _) in enumerate(ordered, 1):
        if player_id == key:
            return index
    return None


def _b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _mint_session(profile: dict) -> str:
    # The bot token is a high-entropy server secret; no browser receives it.
    signing_key = AUTH_BOT_TOKEN.encode("utf-8")
    payload = _b64url(json.dumps({"profile": profile, "exp": int(time.time()) + SESSION_TTL}, separators=(",", ":")).encode("utf-8"))
    signature = _b64url(hmac.new(signing_key, payload.encode("ascii"), hashlib.sha256).digest())
    return payload + "." + signature


def _current_user() -> tuple[str | None, dict | None]:
    header = request.headers.get("Authorization", "")
    if not header.startswith("Bearer ") or not AUTH_BOT_TOKEN:
        return None, None
    token = header[7:].strip()
    try:
        payload, signature = token.split(".", 1)
        expected = _b64url(hmac.new(AUTH_BOT_TOKEN.encode("utf-8"), payload.encode("ascii"), hashlib.sha256).digest())
        if not hmac.compare_digest(signature, expected):
            return None, None
        decoded = base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4))
        data = json.loads(decoded)
        if int(data.get("exp", 0)) <= time.time() or not isinstance(data.get("profile"), dict):
            return None, None
        return token, data["profile"]
    except Exception:
        return None, None


avatar_cache: dict[int, tuple[float, str | None]] = {}
AVATAR_CACHE_TTL = 6 * 60 * 60


def _telegram_avatar_data(uid: int) -> str | None:
    if auth_bot is None:
        return None
    now = time.time()
    cached = avatar_cache.get(uid)
    if cached and now - cached[0] < AVATAR_CACHE_TTL:
        return cached[1]
    try:
        from io import BytesIO
        from PIL import Image

        photos = auth_bot.get_user_profile_photos(uid, offset=0, limit=1)
        if not photos.photos:
            avatar_cache[uid] = (now, None)
            return None
        file_info = auth_bot.get_file(photos.photos[0][-1].file_id)
        file_url = f"https://api.telegram.org/file/bot{AUTH_BOT_TOKEN}/{file_info.file_path}"
        response = requests.get(file_url, timeout=12)
        response.raise_for_status()
        image = Image.open(BytesIO(response.content)).convert("RGB")
        image.thumbnail((128, 128))
        output = BytesIO()
        image.save(output, format="JPEG", quality=78, optimize=True)
        avatar = "data:image/jpeg;base64," + base64.b64encode(output.getvalue()).decode("ascii")
        avatar_cache[uid] = (now, avatar)
        return avatar
    except Exception:
        logging.exception("Could not load Telegram avatar for %s", uid)
        avatar_cache[uid] = (now, None)
        return None


def _profile_payload(tg_profile: dict) -> dict:
    uid = int(tg_profile["id"])
    uid_key = str(uid)
    coins = _get_data("user_coins.json")
    exp = _get_data("user_exp.json")
    winter = _get_data("winter_event.json")
    user_cards = _get_data("user_cards.json")
    cards = _get_data("cards.json")
    settings = _get_data("bot_settings.json")

    coin_value = int(coins.get(uid_key, 0))
    exp_value = int(exp.get(uid_key, 0))
    winter_players = winter.get("players", {}) if isinstance(winter, dict) else {}
    winter_user = winter_players.get(uid_key, {}) if isinstance(winter_players, dict) else {}
    owned = user_cards.get(uid_key, []) if isinstance(user_cards, dict) else []
    counts = Counter(str(card) for card in owned)
    rarity_order = list((settings.get("rarities", {}) or {}).keys())
    rarity_index = {name: index for index, name in enumerate(rarity_order)}
    inventory = []
    for card_name, count in counts.items():
        card_info = cards.get(card_name, {}) if isinstance(cards, dict) else {}
        rarity = card_info.get("rarity", "Обычная") if isinstance(card_info, dict) else "Обычная"
        inventory.append({"name": card_name, "count": int(count), "rarity": rarity})
    inventory.sort(key=lambda item: (rarity_index.get(item["rarity"], 999), item["name"].casefold()))

    return {
        "session_token": _mint_session(tg_profile),
        "is_admin": uid == ADMIN_TELEGRAM_ID,
        "profile": {
            "id": uid,
            "username": tg_profile.get("username"),
            "first_name": tg_profile.get("first_name", ""),
            "last_name": tg_profile.get("last_name", ""),
            "display_name": " ".join(x for x in [tg_profile.get("first_name", ""), tg_profile.get("last_name", "")] if x).strip(),
            "avatar": _telegram_avatar_data(uid),
        },
        "stats": {
            "coins": coin_value,
            "exp": exp_value,
            "snowballs": int(winter_user.get("snowballs", 0)),
            "mandarins": int(winter_user.get("mandarins", 0)),
            "unique_cards": len(counts),
            "total_cards": len(owned),
        },
        "rank": {
            "coins": _place(coins, uid),
            "exp": _place(exp, uid),
            "snowballs": _winter_place(winter_players, uid, "snowballs"),
            "mandarins": _winter_place(winter_players, uid, "mandarins"),
        },
        "inventory": inventory,
    }



def _require_admin():
    _, profile = _current_user()
    if not profile:
        return None, (jsonify({"error": "not_authenticated"}), 401)
    if int(profile.get("id", 0)) != ADMIN_TELEGRAM_ID:
        return None, (jsonify({"error": "admin_only"}), 403)
    return profile, None


def _github_file(path: str) -> tuple[dict, str | None]:
    url = f"https://api.github.com/repos/{GITHUB_REPO}/contents/{path}"
    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
    if GITHUB_TOKEN:
        headers["Authorization"] = f"Bearer {GITHUB_TOKEN}"
    response = requests.get(url, headers=headers, params={"ref": GITHUB_BRANCH}, timeout=15)
    if response.status_code == 404:
        return {}, None
    response.raise_for_status()
    item = response.json()
    content = base64.b64decode(item["content"]).decode("utf-8")
    return json.loads(content), item.get("sha")


def _github_write_json(path: str, value: dict, message: str) -> None:
    if not GITHUB_TOKEN:
        raise RuntimeError("GITHUB_TOKEN is required for admin writes")
    _, sha = _github_file(path)
    url = f"https://api.github.com/repos/{GITHUB_REPO}/contents/{path}"
    headers = {"Accept": "application/vnd.github+json", "Authorization": f"Bearer {GITHUB_TOKEN}", "X-GitHub-Api-Version": "2022-11-28"}
    body = {"message": message, "content": base64.b64encode(json.dumps(value, ensure_ascii=False, indent=2).encode()).decode(), "branch": GITHUB_BRANCH}
    if sha:
        body["sha"] = sha
    response = requests.put(url, headers=headers, json=body, timeout=20)
    response.raise_for_status()


@app.get("/api/site/texts")
def public_site_texts():
    try:
        texts, _ = _github_file("site_texts.json")
        return jsonify(texts)
    except Exception:
        logging.exception("Could not load site texts")
        return jsonify({}), 200


@app.route("/api/admin/texts", methods=["GET", "PUT", "OPTIONS"])
def admin_texts():
    if request.method == "OPTIONS":
        return _json_options()
    _, error = _require_admin()
    if error:
        return error
    try:
        if request.method == "GET":
            texts, _ = _github_file("site_texts.json")
            return jsonify(texts)
        if not GITHUB_TOKEN:
            return jsonify({"error": "github_token_missing"}), 503
        body = request.get_json(silent=True) or {}
        texts = body.get("texts")
        if not isinstance(texts, dict) or len(texts) > 100:
            return jsonify({"error": "invalid_texts"}), 400
        clean = {}
        for key, value in texts.items():
            if not isinstance(key, str) or not key.replace("_", "").isalnum() or not isinstance(value, str) or len(value) > 1200:
                return jsonify({"error": "invalid_text_entry"}), 400
            clean[key] = value
        _github_write_json("site_texts.json", clean, "Update website text from CBYT admin")
        return jsonify({"ok": True})
    except requests.HTTPError as exc:
        status = exc.response.status_code if exc.response is not None else 503
        logging.exception("Admin text update failed")
        return jsonify({"error": "github_access_denied" if status in (401, 403) else "admin_write_failed", "github_status": status}), 503
    except Exception:
        logging.exception("Admin text update failed")
        return jsonify({"error": "admin_write_failed"}), 503


@app.route("/api/admin/promos", methods=["GET", "POST", "OPTIONS"])
def admin_promos():
    if request.method == "OPTIONS":
        return _json_options()
    _, error = _require_admin()
    if error:
        return error
    try:
        if request.method == "POST" and not GITHUB_TOKEN:
            return jsonify({"error": "github_token_missing"}), 503
        promos, _ = _github_file("promo_codes.json")
        if request.method == "GET":
            safe = {k: {x: v for x, v in val.items() if x != "used_by"} for k, val in promos.items() if isinstance(val, dict)}
            return jsonify(safe)
        body = request.get_json(silent=True) or {}
        code = str(body.get("code", "")).strip().upper()
        if not code or len(code) > 32 or not all(ch.isalnum() or ch in "_-" for ch in code):
            return jsonify({"error": "invalid_code"}), 400
        if code in promos or f"#{code}" in promos:
            return jsonify({"error": "code_exists"}), 409
        coins, exp, vip_days, activations, per_user_limit = (int(body.get(k, 0)) for k in ("coins", "exp", "vip_days", "activations", "per_user_limit"))
        if min(coins, exp, vip_days) < 0 or max(coins, exp, vip_days) > 1000000 or not 1 <= activations <= 1000000 or not 1 <= per_user_limit <= 100:
            return jsonify({"error": "invalid_reward_or_limit"}), 400
        if not any((coins, exp, vip_days)):
            return jsonify({"error": "empty_reward"}), 400
        promos[code] = {"coins": coins, "exp": exp, "cards": [], "vip_days": vip_days, "activations": activations, "used": 0, "used_by": [], "per_user_limit": per_user_limit, "youtuber": False, "expires_at": None, "time_from": None, "time_to": None}
        _github_write_json("promo_codes.json", promos, f"Create CBYT promo code {code} from website admin")
        return jsonify({"ok": True, "code": code})
    except requests.HTTPError as exc:
        status = exc.response.status_code if exc.response is not None else 503
        logging.exception("Admin promo update failed")
        return jsonify({"error": "github_access_denied" if status in (401, 403) else "admin_write_failed", "github_status": status}), 503
    except Exception:
        logging.exception("Admin promo update failed")
        return jsonify({"error": "admin_write_failed"}), 503


def _expire_state():
    now = time.time()
    with lock:
        for key in [k for k, v in challenges.items() if v["expires_at"] <= now]:
            challenges.pop(key, None)
        for key, entries in list(login_attempts.items()):
            recent = [t for t in entries if now - t < 600]
            if recent:
                login_attempts[key] = recent
            else:
                login_attempts.pop(key, None)


@app.get("/health")
def health():
    return jsonify({"status": "ok", "auth_bot_configured": bool(AUTH_BOT_TOKEN), "bot_username": AUTH_BOT_USERNAME})


@app.route("/api/auth/start", methods=["POST", "OPTIONS"])
def auth_start():
    if request.method == "OPTIONS":
        return _json_options()
    if not AUTH_BOT_TOKEN or auth_bot is None:
        return jsonify({"error": "auth_bot_not_configured"}), 503
    if request.headers.get("Origin", "").rstrip("/") != ALLOWED_ORIGIN:
        return jsonify({"error": "origin_not_allowed"}), 403
    body = request.get_json(silent=True) or {}
    verifier = str(body.get("verifier", ""))
    if len(verifier) < 32 or len(verifier) > 160:
        return jsonify({"error": "invalid_login_verifier"}), 400
    _expire_state()
    ip = request.headers.get("X-Forwarded-For", request.remote_addr or "unknown").split(",")[0].strip()
    now = time.time()
    with lock:
        recent = [t for t in login_attempts.get(ip, []) if now - t < 600]
        if len(recent) >= 8:
            return jsonify({"error": "too_many_attempts"}), 429
        recent.append(now)
        login_attempts[ip] = recent
        request_id = secrets.token_urlsafe(24)
        import hashlib
        challenges[request_id] = {
            "verifier_hash": hashlib.sha256(verifier.encode("utf-8")).hexdigest(),
            "status": "pending",
            "created_at": now,
            "expires_at": now + CHALLENGE_TTL,
            "profile": None,
            "session_token": None,
        }
    return jsonify({
        "request_id": request_id,
        "expires_in": CHALLENGE_TTL,
        "login_url": f"https://t.me/{AUTH_BOT_USERNAME}?start=login_{request_id}",
    })


@app.route("/api/auth/status/<request_id>", methods=["GET", "OPTIONS"])
def auth_status(request_id: str):
    if request.method == "OPTIONS":
        return _json_options()
    if request.headers.get("Origin", "").rstrip("/") != ALLOWED_ORIGIN:
        return jsonify({"error": "origin_not_allowed"}), 403
    verifier = request.headers.get("X-Login-Verifier", "")
    import hashlib
    verifier_hash = hashlib.sha256(verifier.encode("utf-8")).hexdigest()
    with lock:
        challenge = challenges.get(request_id)
        if not challenge or challenge["expires_at"] <= time.time():
            challenges.pop(request_id, None)
            return jsonify({"status": "expired"}), 404
        if not secrets.compare_digest(verifier_hash, challenge["verifier_hash"]):
            return jsonify({"error": "invalid_verifier"}), 403
        if challenge["status"] == "pending":
            return jsonify({"status": "pending"})
        if challenge["status"] == "denied":
            return jsonify({"status": "denied"})
        if challenge["status"] != "approved":
            return jsonify({"status": "expired"}), 404
        if not challenge["session_token"]:
            challenge["session_token"] = _mint_session(challenge["profile"])
        return jsonify({"status": "approved", "session_token": challenge["session_token"], "expires_in": SESSION_TTL})


@app.route("/api/auth/me", methods=["GET", "OPTIONS"])
def auth_me():
    if request.method == "OPTIONS":
        return _json_options()
    _, tg_profile = _current_user()
    if not tg_profile:
        return jsonify({"error": "not_authenticated"}), 401
    try:
        return jsonify(_profile_payload(tg_profile))
    except Exception:
        logging.exception("Could not build CBYT account profile")
        return jsonify({"error": "profile_data_unavailable"}), 503


@app.route("/api/auth/logout", methods=["POST", "OPTIONS"])
def auth_logout():
    if request.method == "OPTIONS":
        return _json_options()
    token, _ = _current_user()
    # Stateless bearer tokens expire naturally; the browser drops its local copy.
    return jsonify({"ok": True})


def _telegram_start(message):
    if not message.from_user:
        return
    parts = (message.text or "").split(maxsplit=1)
    payload = parts[1].strip() if len(parts) > 1 else ""
    if not payload.startswith("login_"):
        auth_bot.reply_to(message, "Я подтверждаю безопасный вход на сайт CBYT. Начните вход с сайта, затем нажмите кнопку подтверждения здесь.")
        return
    request_id = payload[6:]
    _expire_state()
    with lock:
        challenge = challenges.get(request_id)
        valid = bool(challenge and challenge["status"] == "pending" and challenge["expires_at"] > time.time())
    if not valid:
        auth_bot.reply_to(message, "Ссылка входа устарела или уже использована. Вернитесь на сайт и запросите новую.")
        return
    user = message.from_user
    name = " ".join(x for x in [user.first_name or "", user.last_name or ""] if x).strip() or "ваш Telegram-аккаунт"
    text = (
        "<b>Подтвердить вход на CBYT?</b>\n\n"
        f"Аккаунт: <b>{html.escape(name)}</b>\n"
        f"Username: <b>{html.escape('@' + user.username if user.username else 'не указан')}</b>\n\n"
        "Сайт получит ваш Telegram ID, имя, username, игровой рейтинг и коллекцию карт. "
        "Пароль и номер телефона не передаются. Подтверждайте только запрос, который вы сами начали на сайте."
    )
    markup = telebot.types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        telebot.types.InlineKeyboardButton("Подтвердить вход", callback_data=f"login_yes:{request_id}"),
        telebot.types.InlineKeyboardButton("Отмена", callback_data=f"login_no:{request_id}"),
    )
    auth_bot.send_message(message.chat.id, text, reply_markup=markup)


def _telegram_callback(call):
    data = call.data or ""
    if not data.startswith(("login_yes:", "login_no:")):
        auth_bot.answer_callback_query(call.id)
        return
    decision, request_id = data.split(":", 1)
    user = call.from_user
    with lock:
        challenge = challenges.get(request_id)
        if not challenge or challenge["expires_at"] <= time.time() or challenge["status"] != "pending":
            auth_bot.answer_callback_query(call.id, "Ссылка входа истекла. Начните заново на сайте.", show_alert=True)
            return
        if decision == "login_no":
            challenge["status"] = "denied"
        else:
            challenge["profile"] = {
                "id": int(user.id),
                "username": user.username,
                "first_name": user.first_name or "",
                "last_name": user.last_name or "",
            }
            challenge["status"] = "approved"
    if decision == "login_yes":
        auth_bot.answer_callback_query(call.id, "Вход подтверждён")
        final_text = "Вход подтверждён. Вернитесь на сайт CBYT."
    else:
        auth_bot.answer_callback_query(call.id, "Вход отменён")
        final_text = "Вход отменён. Если это были не вы, ничего делать не нужно."
    try:
        auth_bot.edit_message_text(final_text, call.message.chat.id, call.message.message_id)
    except Exception:
        pass


def _auth_polling_loop():
    delay = 3
    while True:
        try:
            auth_bot.infinity_polling(timeout=30, long_polling_timeout=25, skip_pending=True)
            delay = 3
        except Exception:
            logging.exception("CBYT auth bot polling failed; retrying")
            time.sleep(delay)
            delay = min(delay * 2, 60)


def main():
    global auth_bot
    if not AUTH_BOT_TOKEN:
        logging.error("AUTH_BOT_TOKEN is missing; login endpoints will return 503")
    else:
        auth_bot = telebot.TeleBot(AUTH_BOT_TOKEN, parse_mode="HTML")
        auth_bot.message_handler(commands=["start"])(_telegram_start)
        auth_bot.callback_query_handler(func=lambda call: (call.data or "").startswith(("login_yes:", "login_no:")))(_telegram_callback)
        threading.Thread(target=_auth_polling_loop, name="cbyt-auth-bot", daemon=True).start()
        logging.info("Telegram confirmation bot started: @%s", AUTH_BOT_USERNAME)
    port = int(os.environ.get("PORT", "10000"))
    app.run(host="0.0.0.0", port=port, debug=False)


if __name__ == "__main__":
    logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
    main()
