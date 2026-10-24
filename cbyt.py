"""
CardBot — урезанная версия oka.py на aiogram 3.
Функционал: карточки, инвентарь с продажей, VIP, промокоды,
бонус за подписку, профиль, админ-панель.
Хранение JSON — в GitHub-репозитории (для Render Free).

Запуск: python cardbot.py
Зависимости: pip install aiogram qrcode pillow aiohttp requests
"""

import asyncio
import base64
import io
import json
import logging
import os
import random
import sys
from datetime import datetime, timedelta, timezone

import requests
from aiohttp import web
from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    InputMediaPhoto,
    LabeledPrice,
    Message,
    PreCheckoutQuery,
)

try:
    import qrcode
    from PIL import Image, ImageDraw
    QR_AVAILABLE = True
except ImportError:
    QR_AVAILABLE = False
    print("[WARN] qrcode/pillow не установлены — QR не будет работать")

# ============ КОНФИГ ============

TOKEN = "8820754095:AAGv2Cob8C6Rjej5-UCNbKgxQqEMJTMwtlc"

MSK = timezone(timedelta(hours=3))

CREATOR_ID = 5956091492

bot_username = ""

# GitHub-хранилище (значения берутся из переменных окружения Render)
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN")
GITHUB_REPO = os.getenv("GITHUB_REPO")
GITHUB_BRANCH = "main"

if not GITHUB_TOKEN or not GITHUB_REPO:
    print("[WARN] GITHUB_TOKEN / GITHUB_REPO не заданы — буду читать/писать локально")

# Файлы
CARDS_DB_FILE        = "cards.json"
USER_CARDS_FILE      = "user_cards.json"
USER_COINS_FILE      = "user_coins.json"
USER_EXP_FILE        = "user_exp.json"
USER_COOLDOWNS_FILE  = "user_cooldowns.json"
ADMINS_FILE          = "admins.json"
SETTINGS_FILE        = "bot_settings.json"
VIP_FILE             = "vip.json"
VIP_PROMOS_FILE      = "vip_promos.json"
BONUS_FILE           = "bonus.json"
PROMO_FILE           = "promo_codes.json"
YOUTUBER_USERS_FILE  = "youtuber_users.json"

LOGO_FILE = "logo.png"
QR_LOGO_PERCENT = 20
QR_SIZE = 500

THICK_LINE = "▬▬▬▬▬▬▬▬▬▬▬▬▬▬"

CARD_TRIGGERS = {"карта", "карточка", "кантрибол", "контрибол", "кантри"}
INVENTORY_TRIGGERS = {"инвентарь", "инв", "коллекция", "мои карты"}
PROFILE_TRIGGERS = {"профиль", "проф"}
BONUS_TRIGGERS = {"бонус", "боны"}

INVENTORY_PER_PAGE = 10
LIST_CARDS_PER_PAGE = 10
PLAYER_CARDS_PER_PAGE = 10
PROMO_CARDS_PER_PAGE = 10
VIP_CARDS_PER_PAGE = 10

BONUS_COOLDOWN = 10800  # 3 часа

BONUS_CHANNELS = [
    {"id": "@CBYTchannel", "url": "https://t.me/CBYTchannel", "name": "📢 Канал"},
    {"id": "@CBYTchat",    "url": "https://t.me/CBYTchat",    "name": "💬 Чат"},
]

# ============ ДЕФОЛТНЫЕ РЕДКОСТИ ============

DEFAULT_RARITIES = {
    "Обычная":     {"emoji": "⚪", "chance": 34.95, "exp": [25, 50],       "coins": [50, 150]},
    "Редкая":      {"emoji": "🔵", "chance": 30.0,  "exp": [75, 100],      "coins": [80, 270]},
    "Эпическая":   {"emoji": "🟣", "chance": 20.0,  "exp": [125, 170],     "coins": [140, 420]},
    "Легендарная": {"emoji": "🟡", "chance": 12.0,  "exp": [200, 280],     "coins": [300, 800]},
    "Мифическая":  {"emoji": "🔴", "chance": 3.0,   "exp": [325, 500],     "coins": [650, 1250]},
    "Секретная":   {"emoji": "🔮", "chance": 0.1,   "exp": [1000, 2000],   "coins": [5000, 15000]},
    "Королевская": {"emoji": "👑", "chance": 0.05,  "exp": [5000, 10000],  "coins": [50000, 100000]},
}


def _default_settings() -> dict:
    return {
        "cooldown": 5400,
        "vip_cooldown": 2700,
        "vip_price": 15,
        "vip_duration_days": 30,
        "vip_exp_mult": 2.0,
        "vip_coins_mult": 2.0,
        "rarities": json.loads(json.dumps(DEFAULT_RARITIES)),
        "sell_prices": {
            "Обычная": 5, "Редкая": 15, "Эпическая": 40,
            "Легендарная": 100, "Мифическая": 300,
            "Секретная": 1000, "Королевская": 5000,
        },
        "vip_rewards": [
            {"type": "coins", "amount": 5000, "enabled": True},
            {"type": "exp",   "amount": 1000, "enabled": True},
        ],
        "texts": {
            "start": (
                "👋 <b>Привет геймер!</b>\n"
                "Тут ты можешь получать коллекционные карточки, "
                "собирать коллекцию и становиться лучшим!\n\n"
                "<b>Как начать?</b>\n"
                "<i>Отправь команду «карта»</i>\n\n"
                "<blockquote>Узнать все функции можно по команде /help</blockquote>"
            ),
            "start_group": (
                "🎮 <b>ВНИМАНИЕ, ГЕЙМЕРЫ!</b>\n\n"
                "<i>Меня добавили в этот чат, чтобы вы могли получать карточки!</i>\n\n"
                "<blockquote>🎯 <b>КАК ИГРАТЬ:</b>\n"
                "1️⃣ Напишите «карта» или /countryball\n"
                "2️⃣ Собирайте коллекцию\n"
                "3️⃣ Поднимайтесь в топе</blockquote>\n\n"
                + THICK_LINE + "\n\n"
                "💡 <b>Вы также можете добавить бота в свой чат "
                "или играть в личном чате с ботом</b>\n"
                "Узнать все функции можно по команде /help"
            ),
            "help": (
                "🎃 <b>ПОМОЩЬ И ПОДДЕРЖКА</b>\n\n"
                "🎮 <b>Команды:</b>\n"
                "<blockquote>"
                "• /start — Приветствие\n"
                "• /countryball — Получить карточку\n"
                "• /inventory — Ваш инвентарь\n"
                "• /profile — Ваш профиль\n"
                "• /bonus — Бонус за подписку\n"
                "• /vip — Купить VIP\n"
                "• промо #КОД — Активировать промокод\n"
                "• /help — Эта справка\n"
                "</blockquote>\n\n"
                + THICK_LINE
            ),
            "card_caption": "👤 {name}, Вам выпала карточка «{card}»",
            "card_quote": (
                "{emoji} Редкость: {rarity}\n"
                "📚 Ваша коллекция: [{collection}/{total}]\n"
                "💎 Получено опыта: +{exp}\n"
                "💸 Получено монеток: +{coins}"
            ),
            "card_dup": "Эта карточка уже есть в коллекции",
            "card_cooldown": "🚫 {name}, вы уже получали карточку!\n\n<blockquote>Возвращайтесь через: {time}</blockquote>",
            "next_card": "До следующей карточки: {time}",
            "wrong_user": "Бро, не туда лезешь.",
            "profile_header": "🖥️ ПРОФИЛЬ ИГРОКА",
            "profile_body": (
                "🆔 Айди: {uid}\n"
                "📝 Имя: {name}{vip}\n"
                "🃏 В коллекции: [{cards}/{total}]\n"
                "💎 Опыта: {exp}\n"
                "💸 Монеток: {coins}"
            ),
            "profile_vip": "\n⭐ VIP: {vip_text}",
        },
    }


DEFAULT_SETTINGS = _default_settings()

# ============ ХРАНИЛИЩЕ ============

cards_db: dict = {}
user_cards: dict = {}
user_coins: dict = {}
user_exp: dict = {}
user_cooldowns: dict = {}
admins: set = set()
settings: dict = {}
user_vip: dict = {}
user_vip_promos: dict = {}
user_bonus: dict = {}
promo_codes: dict = {}
youtuber_activated_by: set = set()
pending_promo_edit: dict = {}

# ============ УТИЛИТЫ ============

def now_msk() -> datetime:
    return datetime.now(MSK)


def parse_dt(s: str) -> datetime:
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=MSK)
    return dt


def format_time(seconds: int) -> str:
    seconds = max(0, int(seconds))
    h = seconds // 3600
    m = (seconds % 3600) // 60
    s = seconds % 60
    return f"{h}ч {m}м {s}с"


def escape_html(text: str) -> str:
    return str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def is_admin(user_id: int) -> bool:
    return user_id == CREATOR_ID or user_id in admins


def is_creator(user_id: int) -> bool:
    return user_id == CREATOR_ID


def get_cooldown() -> int:
    return int(settings.get("cooldown", 5400))


def get_vip_cooldown() -> int:
    return int(settings.get("vip_cooldown", 2700))


def get_vip_price() -> int:
    return int(settings.get("vip_price", 15))


def get_vip_duration_days() -> int:
    return int(settings.get("vip_duration_days", 30))


def get_vip_exp_mult() -> float:
    return float(settings.get("vip_exp_mult", 2.0))


def get_vip_coins_mult() -> float:
    return float(settings.get("vip_coins_mult", 2.0))


def get_rarities() -> dict:
    return settings.get("rarities", DEFAULT_SETTINGS["rarities"])


def get_rarity(name: str):
    return get_rarities().get(name)


def get_sell_price(rarity: str) -> int:
    prices = settings.get("sell_prices", DEFAULT_SETTINGS["sell_prices"])
    return int(prices.get(rarity, 0))


def get_text(key: str) -> str:
    texts = settings.get("texts", DEFAULT_SETTINGS["texts"])
    return texts.get(key, DEFAULT_SETTINGS["texts"].get(key, ""))


def get_vip_rewards() -> list:
    return list(settings.get("vip_rewards", []))


def get_cooldown_for_user(user_id: int) -> int:
    if has_active_vip(user_id):
        return get_vip_cooldown()
    return get_cooldown()


def get_card_rarity(card_name: str) -> str:
    r = cards_db.get(card_name, {}).get("rarity")
    if r and r in get_rarities():
        return r
    rs = list(get_rarities().keys())
    return rs[0] if rs else "Обычная"


def get_card_photo(card_name: str) -> str:
    return cards_db.get(card_name, {}).get("photo", "")


def has_active_vip(user_id: int) -> bool:
    if user_id in user_vip:
        return True
    if user_id in user_vip_promos:
        exp = user_vip_promos[user_id].get("expires_at")
        if exp and now_msk() < exp:
            return True
        del user_vip_promos[user_id]
        save_vip_promos()
    return False


def get_vip_expiry_text(user_id: int) -> str:
    if user_id in user_vip:
        return "⭐ Навсегда"
    if user_id in user_vip_promos:
        exp = user_vip_promos[user_id].get("expires_at")
        if exp and now_msk() < exp:
            delta = exp - now_msk()
            days = delta.days
            hours = delta.seconds // 3600
            if days > 0:
                return f"⭐ Осталось: {days}д {hours}ч"
            return f"⭐ Осталось: {hours}ч"
    return ""


def roll_rarity() -> str:
    rarities = get_rarities()
    if not rarities:
        return ""
    names = list(rarities.keys())
    weights = [max(0.0, float(rarities[n].get("chance", 0))) for n in names]
    if sum(weights) <= 0:
        return names[0]
    return random.choices(names, weights=weights, k=1)[0]


def get_random_card_by_rarity(rarity: str):
    pool = [n for n, d in cards_db.items() if d.get("rarity") == rarity]
    if not pool:
        return None
    return random.choice(pool)


def roll_reward(rarity: str) -> tuple[int, int]:
    r = get_rarity(rarity) or {}
    exp = r.get("exp", [0, 0])
    coins = r.get("coins", [0, 0])
    return random.randint(int(exp[0]), int(exp[1])), random.randint(int(coins[0]), int(coins[1]))
    
    
# ============ GITHUB-ХРАНИЛИЩЕ ============

def github_get_file(filename: str):
    """Скачивает JSON-файл из GitHub. Возвращает (dict, sha) или None."""
    if not GITHUB_TOKEN or not GITHUB_REPO:
        return None
    url = f"https://api.github.com/repos/{GITHUB_REPO}/contents/{filename}"
    headers = {
        "Authorization": f"Bearer {GITHUB_TOKEN}",
        "Accept": "application/vnd.github+json",
    }
    try:
        r = requests.get(url, headers=headers, params={"ref": GITHUB_BRANCH}, timeout=10)
        if r.status_code != 200:
            return None
        data = r.json()
        content = base64.b64decode(data["content"]).decode("utf-8")
        return json.loads(content), data["sha"]
    except Exception as e:
        print(f"[GITHUB GET] {filename}: {e}")
        return None


def github_save_file(filename: str, obj: dict) -> bool:
    """Сохраняет JSON-файл в GitHub (создаёт или обновляет)."""
    if not GITHUB_TOKEN or not GITHUB_REPO:
        return False
    url = f"https://api.github.com/repos/{GITHUB_REPO}/contents/{filename}"
    headers = {
        "Authorization": f"Bearer {GITHUB_TOKEN}",
        "Accept": "application/vnd.github+json",
    }
    try:
        # Получаем sha (если файл уже есть)
        r = requests.get(url, headers=headers, params={"ref": GITHUB_BRANCH}, timeout=10)
        sha = r.json()["sha"] if r.status_code == 200 else None

        content = json.dumps(obj, ensure_ascii=False, indent=2)
        encoded = base64.b64encode(content.encode("utf-8")).decode("utf-8")

        payload = {
            "message": f"update {filename}",
            "content": encoded,
            "branch": GITHUB_BRANCH,
        }
        if sha:
            payload["sha"] = sha

        r = requests.put(url, headers=headers, json=payload, timeout=10)
        return r.status_code in (200, 201)
    except Exception as e:
        print(f"[GITHUB SAVE] {filename}: {e}")
        return False


# ============ ЛОКАЛЬНЫЕ ФАЙЛЫ (fallback) ============

def _read_json(path: str, default):
    if not os.path.exists(path):
        return default
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        print(f"[LOAD] {path}: {e}")
        return default


def _write_json(path: str, data) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


# ============ ЗАГРУЗКА (GitHub → локально fallback) ============

def _deep_merge(base: dict, override: dict) -> dict:
    result = dict(base)
    for k, v in override.items():
        if k in result and isinstance(result[k], dict) and isinstance(v, dict):
            result[k] = _deep_merge(result[k], v)
        else:
            result[k] = v
    return result


def _load_file(filename: str, default):
    """Пробует GitHub, потом локально."""
    result = github_get_file(filename)
    if result:
        return result[0]
    return _read_json(filename, default)


def load_data() -> None:
    global cards_db, user_cards, user_coins, user_exp, user_cooldowns
    global admins, settings, user_vip, user_vip_promos, user_bonus
    global promo_codes, youtuber_activated_by

    cards_db = _load_file(CARDS_DB_FILE, {})

    raw = _load_file(USER_CARDS_FILE, {})
    user_cards = {int(k): list(v) for k, v in raw.items()}

    raw = _load_file(USER_COINS_FILE, {})
    user_coins = {int(k): int(v) for k, v in raw.items()}

    raw = _load_file(USER_EXP_FILE, {})
    user_exp = {int(k): int(v) for k, v in raw.items()}

    raw = _load_file(USER_COOLDOWNS_FILE, {})
    user_cooldowns = {}
    for k, v in raw.items():
        try:
            user_cooldowns[int(k)] = parse_dt(v)
        except Exception:
            pass

    raw_admins = _load_file(ADMINS_FILE, [])
    admins = set(int(x) for x in raw_admins if int(x) != CREATOR_ID)

    raw_settings = _load_file(SETTINGS_FILE, {})
    settings = _deep_merge(DEFAULT_SETTINGS, raw_settings)

    rarities = settings.get("rarities", {})
    for name, data in rarities.items():
        data.setdefault("emoji", "❔")
        data.setdefault("chance", 0.0)
        data.setdefault("exp", [0, 0])
        data.setdefault("coins", [0, 0])
    settings["rarities"] = rarities

    raw = _load_file(VIP_FILE, {})
    user_vip = {}
    for k, v in raw.items():
        try:
            user_vip[int(k)] = v
        except Exception:
            pass

    raw = _load_file(VIP_PROMOS_FILE, {})
    user_vip_promos = {}
    for k, v in raw.items():
        try:
            if v.get("expires_at"):
                user_vip_promos[int(k)] = {"expires_at": parse_dt(v["expires_at"])}
        except Exception:
            pass

    raw = _load_file(BONUS_FILE, {})
    user_bonus = {int(k): v for k, v in raw.items()}

    promo_codes = _load_file(PROMO_FILE, {})

    raw = _load_file(YOUTUBER_USERS_FILE, [])
    youtuber_activated_by = set(int(x) for x in raw if str(x).lstrip("-").isdigit())

    print(f"[LOAD] Карт: {len(cards_db)} | Админов: {len(admins)} | "
          f"Редкостей: {len(rarities)} | VIP: {len(user_vip) + len(user_vip_promos)}")


# ============ СОХРАНЕНИЕ (GitHub + локально) ============

def _save(filename: str, data) -> None:
    # 1. Локально (для отладки / fallback)
    try:
        _write_json(filename, data)
    except Exception as e:
        print(f"[SAVE LOCAL] {filename}: {e}")

    # 2. GitHub
    github_save_file(filename, data)


def save_cards_db() -> None:
    _save(CARDS_DB_FILE, cards_db)


def save_user_cards() -> None:
    _save(USER_CARDS_FILE, {str(k): v for k, v in user_cards.items()})


def save_coins() -> None:
    _save(USER_COINS_FILE, {str(k): v for k, v in user_coins.items()})


def save_exp() -> None:
    _save(USER_EXP_FILE, {str(k): v for k, v in user_exp.items()})


def save_user_cooldowns() -> None:
    _save(USER_COOLDOWNS_FILE, {str(k): v.isoformat() for k, v in user_cooldowns.items()})


def save_admins() -> None:
    _save(ADMINS_FILE, sorted(admins))


def save_settings() -> None:
    _save(SETTINGS_FILE, settings)


def save_vip() -> None:
    _save(VIP_FILE, {str(k): v for k, v in user_vip.items()})


def save_vip_promos() -> None:
    _save(VIP_PROMOS_FILE, {
        str(k): {"expires_at": v["expires_at"].isoformat()}
        for k, v in user_vip_promos.items()
    })


def save_bonus() -> None:
    _save(BONUS_FILE, {str(k): v for k, v in user_bonus.items()})


def save_promos() -> None:
    clean = {}
    for code, data in promo_codes.items():
        clean[code] = {k: v for k, v in data.items() if not k.startswith("_picker_")}
    _save(PROMO_FILE, clean)


def save_youtuber_users() -> None:
    _save(YOUTUBER_USERS_FILE, sorted(youtuber_activated_by))


# ============ QR ============

def make_custom_qr(text: str, logo_path: str | None = None,
                   logo_percent: int | None = None,
                   size: int | None = None):
    if not QR_AVAILABLE:
        return None
    if logo_path is None:
        logo_path = LOGO_FILE
    if logo_percent is None:
        logo_percent = QR_LOGO_PERCENT
    if size is None:
        size = QR_SIZE

    try:
        qr = qrcode.QRCode(
            version=None,
            error_correction=qrcode.constants.ERROR_CORRECT_H,
            box_size=10,
            border=2,
        )
        qr.add_data(text)
        qr.make(fit=True)
        img_qr = qr.make_image(fill_color="white", back_color="black").convert("RGB")
        img_qr = img_qr.resize((size, size), Image.LANCZOS)

        if os.path.exists(logo_path):
            try:
                logo = Image.open(logo_path).convert("RGBA")
                logo_size = int(size * (logo_percent / 100))
                logo = logo.resize((logo_size, logo_size), Image.LANCZOS)
                pos_x = (size - logo_size) // 2
                pos_y = (size - logo_size) // 2
                pad = 5
                draw = ImageDraw.Draw(img_qr)
                draw.rectangle(
                    [pos_x - pad, pos_y - pad, pos_x + logo_size + pad, pos_y + logo_size + pad],
                    fill="black"
                )
                img_qr.paste(logo, (pos_x, pos_y), logo)
            except Exception as e:
                print(f"[QR] Ошибка логотипа: {e}")

        buf = io.BytesIO()
        img_qr.save(buf, format="PNG")
        buf.seek(0)
        buf.name = "promo_qr.png"
        return buf
    except Exception as e:
        print(f"[QR] Общая ошибка: {e}")
        return None


# ============ FSM ============

class AddCard(StatesGroup):
    waiting_name = State()
    waiting_rarity = State()
    waiting_photo = State()


class EditCard(StatesGroup):
    waiting_field_value = State()


class AdminManage(StatesGroup):
    waiting_admin_id = State()


class SettingsEdit(StatesGroup):
    waiting_value = State()


class AddRarity(StatesGroup):
    waiting_name = State()
    waiting_emoji = State()
    waiting_chance = State()
    waiting_exp = State()
    waiting_coins = State()


class VipAdmin(StatesGroup):
    waiting_user_id = State()
    waiting_days = State()


class VipRewardEdit(StatesGroup):
    waiting_value = State()


class PlayerManage(StatesGroup):
    waiting_find = State()
    waiting_value = State()


class NewPromo(StatesGroup):
    waiting_code = State()
    waiting_coins = State()
    waiting_exp = State()
    waiting_vip_days = State()
    waiting_activations = State()
    waiting_cards = State()
    waiting_date = State()
    waiting_time = State()


class PromoEdit(StatesGroup):
    waiting_value = State()


# ============ РОУТЕР ============

router = Router()


# ============ START ============

@router.message(CommandStart())
async def start_handler(message: Message) -> None:
    if message.chat.type == "private":
        text = get_text("start")
    else:
        text = get_text("start_group")

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text="➕ Добавить в группу",
            url=f"https://t.me/{bot_username}?startgroup=start",
        )],
    ])
    await message.answer(text, reply_markup=kb, parse_mode=ParseMode.HTML)


@router.message(F.new_chat_members)
async def bot_added_to_chat(message: Message) -> None:
    if message.chat.type == "private":
        return
    me = await bot.get_me()
    for member in message.new_chat_members:
        if member.id == me.id:
            text = get_text("start_group")
            kb = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(
                    text="➕ Добавить в группу",
                    url=f"https://t.me/{bot_username}?startgroup=start",
                )],
            ])
            await message.answer(text, reply_markup=kb, parse_mode=ParseMode.HTML)
            return


# ============ HELP ============

@router.message(Command("help"))
async def help_command(message: Message) -> None:
    text = get_text("help")
    await message.answer(text, parse_mode=ParseMode.HTML)
    
    
# ============ ВЫДАЧА КАРТОЧКИ ============

@router.message(Command("countryball"))
async def countryball_command(message: Message) -> None:
    await give_card(message)


@router.message(F.text.lower().in_(CARD_TRIGGERS))
async def card_trigger(message: Message) -> None:
    await give_card(message)


async def give_card(message: Message) -> None:
    user_id = message.from_user.id
    user_name = message.from_user.first_name or "игрок"

    now = now_msk()
    last = user_cooldowns.get(user_id)
    cooldown = 0 if is_admin(user_id) else get_cooldown_for_user(user_id)

    if last and cooldown > 0:
        next_time = last + timedelta(seconds=cooldown)
        if now < next_time:
            remaining = int((next_time - now).total_seconds())
            text = get_text("card_cooldown").format(
                name=escape_html(user_name),
                time=format_time(remaining),
            )
            await message.reply(text, parse_mode=ParseMode.HTML)
            return

    if not cards_db:
        await message.reply("⚠️ В базе пока нет карточек!")
        return

    rarity = roll_rarity()
    if not rarity:
        await message.reply("⚠️ В настройках нет ни одной редкости!")
        return

    card_name = get_random_card_by_rarity(rarity)

    if not card_name:
        card_name = random.choice(list(cards_db.keys()))
        rarity = get_card_rarity(card_name)

    r_info = get_rarity(rarity) or {}
    rarity_emoji = r_info.get("emoji", "⚪")
    exp_reward, coins_reward = roll_reward(rarity)

    if has_active_vip(user_id):
        exp_reward = int(exp_reward * get_vip_exp_mult())
        coins_reward = int(coins_reward * get_vip_coins_mult())

    card_photo = get_card_photo(card_name)
    is_duplicate = card_name in user_cards.get(user_id, [])

    user_cards.setdefault(user_id, []).append(card_name)
    save_user_cards()

    user_coins[user_id] = user_coins.get(user_id, 0) + coins_reward
    save_coins()

    user_exp[user_id] = user_exp.get(user_id, 0) + exp_reward
    save_exp()

    if cooldown > 0:
        user_cooldowns[user_id] = now
        save_user_cooldowns()

    collection = len(set(user_cards[user_id]))
    total = len(cards_db)

    dup_block = ""
    if is_duplicate:
        dup_block = f"<blockquote>{get_text('card_dup')}</blockquote>\n\n"

    try:
        quote = get_text("card_quote").format(
            emoji=rarity_emoji,
            rarity=rarity,
            collection=collection,
            total=total,
            exp=exp_reward,
            coins=coins_reward,
        )
        title = get_text("card_caption").format(
            name=escape_html(user_name),
            card=escape_html(card_name),
        )
        next_text = get_text("next_card").format(
            time=format_time(get_cooldown_for_user(user_id)) if cooldown > 0 else "∞"
        )
    except (KeyError, IndexError, ValueError):
        quote = f"{rarity_emoji} {rarity} | +{exp_reward}💎 +{coins_reward}💸"
        title = f"👤 {escape_html(user_name)}, карточка «{escape_html(card_name)}»"
        next_text = ""

    caption = (
        f"{title}\n\n"
        f"{dup_block}"
        f"<blockquote>{quote}</blockquote>"
    )
    if next_text:
        caption += f"\n\n<blockquote>{next_text}</blockquote>"

    # Кнопка бонуса — только если доступен
    kb = None
    if await is_bonus_available(user_id):
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(
                text="🎁 Бонус",
                callback_data=f"bonus_from_card:{user_id}",
            )],
        ])

    if card_photo:
        try:
            await message.reply_photo(
                photo=card_photo, caption=caption,
                reply_markup=kb, parse_mode=ParseMode.HTML,
            )
            return
        except Exception as e:
            logging.warning(f"Не удалось отправить фото: {e}")

    await message.reply(caption, reply_markup=kb, parse_mode=ParseMode.HTML)


# ============ ИНВЕНТАРЬ ============

@router.message(Command("inventory", "inv"))
async def inventory_command(message: Message) -> None:
    await show_inventory(message.chat.id, message.from_user.id, page=0,
                         reply_to=message.message_id)


@router.message(F.text.lower().in_(INVENTORY_TRIGGERS))
async def inventory_trigger(message: Message) -> None:
    await show_inventory(message.chat.id, message.from_user.id, page=0,
                         reply_to=message.message_id)


def _sorted_inventory_cards(user_id: int) -> list:
    cards = user_cards.get(user_id, [])
    counts: dict = {}
    for c in cards:
        counts[c] = counts.get(c, 0) + 1
    rarities_order = list(get_rarities().keys())
    rarity_index = {name: i for i, name in enumerate(rarities_order)}

    def sort_key(card_name: str):
        r = get_card_rarity(card_name)
        return (-rarity_index.get(r, 999), card_name)

    return sorted(counts.keys(), key=sort_key)


def _inventory_counts(user_id: int) -> dict:
    counts: dict = {}
    for c in user_cards.get(user_id, []):
        counts[c] = counts.get(c, 0) + 1
    return counts


async def show_inventory(chat_id: int, user_id: int, page: int = 0,
                         message_id: int | None = None,
                         reply_to: int | None = None) -> None:
    cards = user_cards.get(user_id, [])

    if not cards:
        text = (
            f"🎒 <b>ВАШ ИНВЕНТАРЬ</b>\n"
            f"{THICK_LINE}\n"
            f"📭 У вас пока нет карточек.\n\n"
            f"<i>Напишите «карта» или /countryball, чтобы получить первую!</i>"
        )
        if message_id:
            try:
                await bot.edit_message_text(text, chat_id=chat_id,
                                            message_id=message_id,
                                            parse_mode=ParseMode.HTML)
                return
            except Exception:
                pass
        await bot.send_message(chat_id, text, parse_mode=ParseMode.HTML,
                               reply_to_message_id=reply_to)
        return

    counts = _inventory_counts(user_id)
    sorted_cards = _sorted_inventory_cards(user_id)

    total_items = len(sorted_cards)
    total_pages = max(1, (total_items + INVENTORY_PER_PAGE - 1) // INVENTORY_PER_PAGE)
    page = max(0, min(page, total_pages - 1))
    start = page * INVENTORY_PER_PAGE
    page_items = sorted_cards[start:start + INVENTORY_PER_PAGE]

    buttons = []
    for idx_in_page, card_name in enumerate(page_items):
        count = counts[card_name]
        rarity = get_card_rarity(card_name)
        global_idx = start + idx_in_page
        buttons.append([InlineKeyboardButton(
            text=f"{card_name} [{rarity}] — {count} шт.",
            callback_data=f"inv_open:{user_id}:{page}:{global_idx}",
        )])

    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton(text="◀️", callback_data=f"inv_nav:{user_id}:{page - 1}"))
    nav.append(InlineKeyboardButton(text=f"{page + 1}/{total_pages}", callback_data="inv_noop"))
    if page < total_pages - 1:
        nav.append(InlineKeyboardButton(text="▶️", callback_data=f"inv_nav:{user_id}:{page + 1}"))
    buttons.append(nav)

    buttons.append([InlineKeyboardButton(text="❌ Закрыть", callback_data=f"inv_close:{user_id}")])

    text = (
        f"🎒 <b>ВАШ ИНВЕНТАРЬ</b>\n"
        f"{THICK_LINE}\n"
        f"Нажмите на карточку, чтобы открыть её."
    )
    markup = InlineKeyboardMarkup(inline_keyboard=buttons)

    if message_id:
        try:
            await bot.edit_message_text(text, chat_id=chat_id, message_id=message_id,
                                        reply_markup=markup, parse_mode=ParseMode.HTML)
            return
        except Exception:
            pass

    await bot.send_message(chat_id, text, reply_markup=markup,
                           parse_mode=ParseMode.HTML, reply_to_message_id=reply_to)


async def show_inventory_card(chat_id: int, user_id: int, page: int,
                               global_idx: int, message_id: int) -> None:
    cards = user_cards.get(user_id, [])
    if not cards:
        return

    counts = _inventory_counts(user_id)
    sorted_cards = _sorted_inventory_cards(user_id)

    if global_idx < 0 or global_idx >= len(sorted_cards):
        return

    card_name = sorted_cards[global_idx]
    count = counts.get(card_name, 0)
    if count <= 0:
        return

    rarity = get_card_rarity(card_name)
    price = get_sell_price(rarity)
    photo = get_card_photo(card_name)

    caption = (
        f"🃏 <b>{escape_html(card_name)}</b>\n\n"
        f"🎨 Редкость: <b>{rarity}</b>\n"
        f"📦 У вас: <b>{count} шт.</b>\n"
        f"💰 Цена за 1: <b>{price}</b> монет"
    )

    markup = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text=f"💸 Продать 1 шт. (+{price})",
            callback_data=f"inv_sell_1:{user_id}:{page}:{global_idx}",
        )],
        [InlineKeyboardButton(
            text=f"💰 Продать всё (+{price * count})",
            callback_data=f"inv_sell_all:{user_id}:{page}:{global_idx}",
        )],
        [InlineKeyboardButton(
            text="🔙 Назад",
            callback_data=f"inv_back:{user_id}:{page}",
        )],
    ])

    if photo:
        try:
            await bot.edit_message_media(
                chat_id=chat_id,
                message_id=message_id,
                media=InputMediaPhoto(media=photo, caption=caption, parse_mode=ParseMode.HTML),
                reply_markup=markup,
            )
            return
        except Exception:
            try:
                await bot.delete_message(chat_id, message_id)
            except Exception:
                pass
            try:
                await bot.send_photo(chat_id, photo, caption=caption,
                                     reply_markup=markup, parse_mode=ParseMode.HTML)
                return
            except Exception:
                pass

    try:
        await bot.edit_message_text(caption, chat_id=chat_id, message_id=message_id,
                                    reply_markup=markup, parse_mode=ParseMode.HTML)
        return
    except Exception:
        pass

    try:
        await bot.delete_message(chat_id, message_id)
    except Exception:
        pass
    await bot.send_message(chat_id, caption, reply_markup=markup, parse_mode=ParseMode.HTML)


def _get_inventory_card_by_idx(user_id: int, global_idx: int):
    sorted_cards = _sorted_inventory_cards(user_id)
    counts = _inventory_counts(user_id)
    if global_idx < 0 or global_idx >= len(sorted_cards):
        return None, 0
    name = sorted_cards[global_idx]
    return name, counts.get(name, 0)


@router.callback_query(F.data == "inv_noop")
async def inv_noop(callback: CallbackQuery) -> None:
    await callback.answer()


@router.callback_query(F.data.startswith("inv_nav:"))
async def inv_nav(callback: CallbackQuery) -> None:
    try:
        _, owner_str, page_str = callback.data.split(":")
        owner_id = int(owner_str)
        page = int(page_str)
    except Exception:
        await callback.answer("❌ Ошибка", show_alert=True)
        return

    if callback.from_user.id != owner_id:
        await callback.answer(get_text("wrong_user"), show_alert=True)
        return

    await callback.answer()
    await show_inventory(callback.message.chat.id, owner_id, page=page,
                         message_id=callback.message.message_id)


@router.callback_query(F.data.startswith("inv_close:"))
async def inv_close(callback: CallbackQuery) -> None:
    try:
        owner_id = int(callback.data.split(":", 1)[1])
    except Exception:
        await callback.answer("❌ Ошибка", show_alert=True)
        return

    if callback.from_user.id != owner_id:
        await callback.answer(get_text("wrong_user"), show_alert=True)
        return

    await callback.answer("Закрыто")
    try:
        await callback.message.delete()
    except Exception:
        pass


@router.callback_query(F.data.startswith("inv_open:"))
async def inv_open_card(callback: CallbackQuery) -> None:
    try:
        raw = callback.data[len("inv_open:"):]
        owner_str, page_str, idx_str = raw.split(":")
        owner_id = int(owner_str)
        page = int(page_str)
        global_idx = int(idx_str)
    except Exception:
        await callback.answer("❌ Ошибка", show_alert=True)
        return

    if callback.from_user.id != owner_id:
        await callback.answer(get_text("wrong_user"), show_alert=True)
        return

    await callback.answer()
    await show_inventory_card(callback.message.chat.id, owner_id, page, global_idx,
                               message_id=callback.message.message_id)


@router.callback_query(F.data.startswith("inv_back:"))
async def inv_back(callback: CallbackQuery) -> None:
    try:
        raw = callback.data[len("inv_back:"):]
        parts = raw.split(":")
        owner_id = int(parts[0])
        page = int(parts[1]) if len(parts) > 1 else 0
    except Exception:
        await callback.answer("❌ Ошибка", show_alert=True)
        return

    if callback.from_user.id != owner_id:
        await callback.answer(get_text("wrong_user"), show_alert=True)
        return

    await callback.answer()
    try:
        await callback.message.delete()
    except Exception:
        pass
    await show_inventory(callback.message.chat.id, owner_id, page=page)


@router.callback_query(F.data.startswith("inv_sell_1:"))
async def inv_sell_one(callback: CallbackQuery) -> None:
    try:
        raw = callback.data[len("inv_sell_1:"):]
        owner_str, page_str, idx_str = raw.split(":")
        owner_id = int(owner_str)
        page = int(page_str)
        global_idx = int(idx_str)
    except Exception:
        await callback.answer("❌ Ошибка", show_alert=True)
        return

    if callback.from_user.id != owner_id:
        await callback.answer(get_text("wrong_user"), show_alert=True)
        return

    card_name, count = _get_inventory_card_by_idx(owner_id, global_idx)
    if not card_name or count <= 0:
        await callback.answer("❌ Карта не найдена", show_alert=True)
        return

    rarity = get_card_rarity(card_name)
    price = get_sell_price(rarity)
    if price <= 0:
        await callback.answer("❌ Продажа отключена", show_alert=True)
        return

    user_cards[owner_id].remove(card_name)
    save_user_cards()

    user_coins[owner_id] = user_coins.get(owner_id, 0) + price
    save_coins()

    await callback.answer(f"✅ Продано 1 шт. +{price} монет", show_alert=True)

    try:
        await callback.message.delete()
    except Exception:
        pass
    await show_inventory(callback.message.chat.id, owner_id, page=page)


@router.callback_query(F.data.startswith("inv_sell_all:"))
async def inv_sell_all(callback: CallbackQuery) -> None:
    try:
        raw = callback.data[len("inv_sell_all:"):]
        owner_str, page_str, idx_str = raw.split(":")
        owner_id = int(owner_str)
        page = int(page_str)
        global_idx = int(idx_str)
    except Exception:
        await callback.answer("❌ Ошибка", show_alert=True)
        return

    if callback.from_user.id != owner_id:
        await callback.answer(get_text("wrong_user"), show_alert=True)
        return

    card_name, count = _get_inventory_card_by_idx(owner_id, global_idx)
    if not card_name or count <= 0:
        await callback.answer("❌ Карта не найдена", show_alert=True)
        return

    rarity = get_card_rarity(card_name)
    price = get_sell_price(rarity)
    if price <= 0:
        await callback.answer("❌ Продажа отключена", show_alert=True)
        return

    total = price * count
    user_cards[owner_id] = [c for c in user_cards.get(owner_id, []) if c != card_name]
    save_user_cards()

    user_coins[owner_id] = user_coins.get(owner_id, 0) + total
    save_coins()

    await callback.answer(f"✅ Продано {count} шт. +{total} монет", show_alert=True)

    try:
        await callback.message.delete()
    except Exception:
        pass
    await show_inventory(callback.message.chat.id, owner_id, page=page)
    
    
# ============ ПРОФИЛЬ ============

@router.message(Command("profile", "профиль"))
@router.message(F.text.lower().in_(PROFILE_TRIGGERS))
async def profile_command(message: Message) -> None:
    user_id = message.from_user.id
    username = message.from_user.first_name or "игрок"

    if user_id not in user_coins:
        user_coins[user_id] = 0
        save_coins()
    if user_id not in user_cards:
        user_cards[user_id] = []
        save_user_cards()
    if user_id not in user_exp:
        user_exp[user_id] = 0
        save_exp()

    coins = user_coins[user_id]
    cards_count = len(set(user_cards[user_id]))
    exp = user_exp[user_id]
    total = len(cards_db)

    vip_mark = " ⭐VIP" if has_active_vip(user_id) else ""
    vip_text = get_vip_expiry_text(user_id)

    try:
        body = get_text("profile_body").format(
            uid=user_id,
            name=escape_html(username),
            vip=vip_mark,
            cards=cards_count,
            total=total,
            exp=exp,
            coins=coins,
        )
    except (KeyError, IndexError, ValueError):
        body = (
            f"🆔 Айди: {user_id}\n"
            f"📝 Имя: {escape_html(username)}{vip_mark}\n"
            f"🃏 В коллекции: [{cards_count}/{total}]\n"
            f"💎 Опыта: {exp}\n"
            f"💸 Монеток: {coins}"
        )

    if vip_text:
        try:
            body += get_text("profile_vip").format(vip_text=vip_text)
        except Exception:
            body += f"\n⭐ VIP: {vip_text}"

    header = get_text("profile_header")

    text = (
        f"<blockquote>{header}</blockquote>\n\n"
        f"<blockquote>{body}</blockquote>\n\n"
        f"{THICK_LINE}"
    )
    await message.answer(text, parse_mode=ParseMode.HTML,
                          reply_to_message_id=message.message_id)


# ============ VIP (покупка) ============

@router.message(Command("vip"))
async def vip_command(message: Message) -> None:
    user_id = message.from_user.id

    if has_active_vip(user_id):
        text = (
            f"⭐ <b>У вас уже есть VIP!</b>\n"
            f"{THICK_LINE}\n"
            f"{get_vip_expiry_text(user_id)}\n"
            f"{THICK_LINE}"
        )
        await message.answer(text, parse_mode=ParseMode.HTML)
        return

    if message.chat.type != "private":
        await message.reply(
            f"⭐ <b>VIP можно купить только в личке с ботом.</b>\n"
            f"Напишите боту: @{bot_username}",
            parse_mode=ParseMode.HTML,
        )
        return

    price = get_vip_price()
    days = get_vip_duration_days()
    prices = [LabeledPrice(label=f"VIP на {days} дней", amount=price)]

    await message.answer_invoice(
        title=f"⭐ VIP на {days} дней",
        description="×2 опыт, ×2 монеты, сниженный кулдаун карточек",
        payload="vip_purchase",
        provider_token="",
        currency="XTR",
        prices=prices,
        start_parameter="vip",
    )


@router.pre_checkout_query()
async def pre_checkout(query: PreCheckoutQuery) -> None:
    await query.answer(ok=True)


@router.message(F.successful_payment)
async def got_payment(message: Message) -> None:
    payment = message.successful_payment
    user_id = message.from_user.id

    if payment.invoice_payload != "vip_purchase":
        return

    days = get_vip_duration_days()
    expires = now_msk() + timedelta(days=days)
    user_vip_promos[user_id] = {"expires_at": expires}
    save_vip_promos()

    given_lines = []
    for reward in get_vip_rewards():
        if not reward.get("enabled", True):
            continue
        rtype = reward.get("type")
        amount = int(reward.get("amount", 0))

        if rtype == "coins" and amount > 0:
            user_coins[user_id] = user_coins.get(user_id, 0) + amount
            given_lines.append(f"💸 +{amount:,} монет")
        elif rtype == "exp" and amount > 0:
            user_exp[user_id] = user_exp.get(user_id, 0) + amount
            given_lines.append(f"💎 +{amount:,} опыта")
        elif rtype == "card":
            card_name = reward.get("card_name", "")
            if card_name and card_name in cards_db:
                user_cards.setdefault(user_id, []).append(card_name)
                given_lines.append(f"🃏 Карта «{escape_html(card_name)}»")

    save_coins()
    save_exp()
    save_user_cards()

    rewards_block = ""
    if given_lines:
        rewards_block = (
            f"{THICK_LINE}\n"
            f"🎁 <b>Награды:</b>\n"
            + "\n".join(given_lines) + "\n"
        )

    await message.answer(
        f"⭐ <b>VIP активирован на {days} дней!</b>\n"
        f"{THICK_LINE}\n"
        f"📅 До: <b>{expires.strftime('%d.%m.%Y %H:%M')} МСК</b>\n"
        f"{rewards_block}"
        f"{THICK_LINE}\n"
        f"🎁 <b>Бонусы VIP:</b>\n"
        f"• 💎 ×{get_vip_exp_mult()} опыт\n"
        f"• 💸 ×{get_vip_coins_mult()} монеты\n"
        f"• ⏱ Кулдаун карт: <b>{format_time(get_vip_cooldown())}</b>\n"
        f"{THICK_LINE}",
        parse_mode=ParseMode.HTML,
    )


# ============ VIP-АДМИН (меню) ============

@router.callback_query(F.data == "adm_vip_menu")
async def adm_vip_menu(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()

    total_vip = len(user_vip) + len(user_vip_promos)
    text = (
        f"⭐ <b>VIP</b>\n"
        f"{THICK_LINE}\n"
        f"👥 Всего с VIP: <b>{total_vip}</b>\n"
        f"💎 Вечных: <b>{len(user_vip)}</b>\n"
        f"⏱ Временных: <b>{len(user_vip_promos)}</b>\n"
        f"{THICK_LINE}"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Выдать VIP", callback_data="adm_vip_give")],
        [InlineKeyboardButton(text="❌ Забрать VIP", callback_data="adm_vip_take")],
        [InlineKeyboardButton(text="⭐ Настройки VIP", callback_data="adm_set_vip")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="adm_back")],
    ])
    await callback.message.answer(text, reply_markup=kb, parse_mode=ParseMode.HTML)


@router.callback_query(F.data == "adm_vip_give")
async def adm_vip_give(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()
    await state.set_state(VipAdmin.waiting_user_id)
    await state.update_data(vip_action="give")
    await callback.message.answer(
        f"⭐ <b>Выдать VIP</b>\n{THICK_LINE}\n"
        f"Отправьте <b>ID игрока</b>.\n\n<i>Отмена: /cancel</i>",
        parse_mode=ParseMode.HTML,
    )


@router.callback_query(F.data == "adm_vip_take")
async def adm_vip_take(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()
    await state.set_state(VipAdmin.waiting_user_id)
    await state.update_data(vip_action="take")
    await callback.message.answer(
        f"⭐ <b>Забрать VIP</b>\n{THICK_LINE}\n"
        f"Отправьте <b>ID игрока</b>.\n\n<i>Отмена: /cancel</i>",
        parse_mode=ParseMode.HTML,
    )


@router.message(VipAdmin.waiting_user_id)
async def adm_vip_user_id(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        await state.clear()
        return
    if message.text and message.text.strip().lower() == "/cancel":
        await state.clear()
        await message.reply("❌ Отменено.")
        return
    if not message.text:
        await message.reply("❌ Отправьте ID числом.")
        return
    try:
        target_id = int(message.text.strip())
    except ValueError:
        await message.reply("❌ ID должен быть числом.")
        return

    data = await state.get_data()
    action = data.get("vip_action")

    if action == "take":
        await state.clear()
        had = target_id in user_vip or target_id in user_vip_promos
        user_vip.pop(target_id, None)
        user_vip_promos.pop(target_id, None)
        save_vip()
        save_vip_promos()

        if had:
            await message.reply(
                f"✅ <b>VIP забран</b>\n{THICK_LINE}\n"
                f"🆔 <code>{target_id}</code>",
                parse_mode=ParseMode.HTML,
            )
        else:
            await message.reply(
                f"⚠️ У <code>{target_id}</code> не было VIP.",
                parse_mode=ParseMode.HTML,
            )
        return

    await state.update_data(target_id=target_id)
    await state.set_state(VipAdmin.waiting_days)
    await message.reply(
        f"⭐ <b>Сколько дней VIP?</b>\n{THICK_LINE}\n"
        f"🆔 Игрок: <code>{target_id}</code>\n\n"
        f"Введите количество дней (например: <code>30</code>)\n"
        f"Или «0» — VIP навсегда.\n\n<i>Отмена: /cancel</i>",
        parse_mode=ParseMode.HTML,
    )


@router.message(VipAdmin.waiting_days)
async def adm_vip_days(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        await state.clear()
        return
    if message.text and message.text.strip().lower() == "/cancel":
        await state.clear()
        await message.reply("❌ Отменено.")
        return
    if not message.text:
        await message.reply("❌ Введите число.")
        return
    try:
        days = int(message.text.strip())
        if days < 0:
            raise ValueError
    except ValueError:
        await message.reply("❌ Введите целое число ≥0.")
        return

    data = await state.get_data()
    target_id = data.get("target_id")
    await state.clear()

    if not target_id:
        await message.reply("❌ Сессия истекла.")
        return

    if days == 0:
        user_vip[target_id] = True
        user_vip_promos.pop(target_id, None)
        save_vip()
        save_vip_promos()
        await message.reply(
            f"✅ <b>VIP выдан навсегда</b>\n{THICK_LINE}\n"
            f"🆔 <code>{target_id}</code>",
            parse_mode=ParseMode.HTML,
        )
        try:
            await bot.send_message(
                target_id,
                "⭐ <b>Вам выдан VIP навсегда!</b>\nПроверьте: /vip",
                parse_mode=ParseMode.HTML,
            )
        except Exception:
            pass
        return

    existing = user_vip_promos.get(target_id, {}).get("expires_at")
    base = now_msk()
    if existing and existing > base:
        base = existing
    expires = base + timedelta(days=days)
    user_vip_promos[target_id] = {"expires_at": expires}
    save_vip_promos()

    await message.reply(
        f"✅ <b>VIP выдан на {days} дней</b>\n{THICK_LINE}\n"
        f"🆔 <code>{target_id}</code>\n"
        f"📅 До: <b>{expires.strftime('%d.%m.%Y %H:%M')} МСК</b>",
        parse_mode=ParseMode.HTML,
    )
    try:
        await bot.send_message(
            target_id,
            f"⭐ <b>Вам выдан VIP на {days} дней!</b>\n"
            f"До: <b>{expires.strftime('%d.%m.%Y %H:%M')} МСК</b>\n\n"
            f"Проверьте: /vip",
            parse_mode=ParseMode.HTML,
        )
    except Exception:
        pass


# ============ НАСТРОЙКИ VIP ============

@router.callback_query(F.data == "adm_set_vip")
async def adm_set_vip(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()

    price = get_vip_price()
    days = get_vip_duration_days()
    cd = get_vip_cooldown()
    exp_mult = get_vip_exp_mult()
    coins_mult = get_vip_coins_mult()

    text = (
        f"⭐ <b>VIP</b>\n"
        f"{THICK_LINE}\n"
        f"💰 Цена: <b>{price}</b> ⭐\n"
        f"📅 Длительность: <b>{days}</b> дней\n"
        f"⏱ Кулдаун карт для VIP: <b>{cd}</b> сек ({format_time(cd)})\n"
        f"💎 Множитель опыта: <b>×{exp_mult}</b>\n"
        f"💸 Множитель монет: <b>×{coins_mult}</b>\n"
        f"{THICK_LINE}\n"
        f"Что изменить?"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"💰 Цена ({price} ⭐)", callback_data="adm_vip_field:price")],
        [InlineKeyboardButton(text=f"📅 Длительность ({days} дн.)", callback_data="adm_vip_field:days")],
        [InlineKeyboardButton(text=f"⏱ Кулдаун ({cd} сек)", callback_data="adm_vip_field:cooldown")],
        [InlineKeyboardButton(text=f"💎 Множитель опыта (×{exp_mult})", callback_data="adm_vip_field:exp_mult")],
        [InlineKeyboardButton(text=f"💸 Множитель монет (×{coins_mult})", callback_data="adm_vip_field:coins_mult")],
        [InlineKeyboardButton(text="🎁 Награды VIP", callback_data="adm_vip_rewards")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="adm_settings_menu")],
    ])
    await callback.message.answer(text, reply_markup=kb, parse_mode=ParseMode.HTML)


@router.callback_query(F.data.startswith("adm_vip_field:"))
async def adm_vip_field(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()

    field = callback.data.split(":", 1)[1]
    if field not in ("price", "days", "cooldown", "exp_mult", "coins_mult"):
        await callback.message.answer("❌ Неизвестное поле.")
        return

    await state.set_state(SettingsEdit.waiting_value)
    await state.update_data(setting_key=f"vip:{field}")

    if field == "price":
        prompt = f"Текущая цена: <b>{get_vip_price()} ⭐</b>\n\nВведите новую цену (≥1):"
    elif field == "days":
        prompt = f"Текущая длительность: <b>{get_vip_duration_days()} дн.</b>\n\nВведите количество дней (≥1):"
    elif field == "cooldown":
        prompt = f"Текущий кулдаун: <b>{get_vip_cooldown()}</b> сек\n\nВведите новое (секунды):"
    elif field == "exp_mult":
        prompt = f"Текущий множитель: <b>×{get_vip_exp_mult()}</b>\n\nВведите новый (например: 2, 3, 5):"
    else:
        prompt = f"Текущий множитель: <b>×{get_vip_coins_mult()}</b>\n\nВведите новый:"

    await callback.message.answer(
        f"⭐ <b>VIP — редактирование</b>\n{THICK_LINE}\n"
        f"{prompt}\n\n<i>Отмена: /cancel</i>",
        parse_mode=ParseMode.HTML,
    )
    
    
# ============ VIP-НАГРАДЫ ============

@router.callback_query(F.data == "adm_vip_rewards")
async def adm_vip_rewards(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()
    await show_vip_rewards_list(callback.message.chat.id,
                                 message_id=callback.message.message_id)


async def show_vip_rewards_list(chat_id: int, message_id: int | None = None) -> None:
    rewards = get_vip_rewards()
    type_icons = {"coins": "💸", "exp": "💎", "card": "🃏"}

    lines = []
    for i, r in enumerate(rewards, 1):
        rtype = r.get("type", "?")
        enabled = "✅" if r.get("enabled", True) else "❌"
        icon = type_icons.get(rtype, "❔")
        if rtype == "card":
            label = f"{icon} Карта «{r.get('card_name', '—')}»"
        else:
            label = f"{icon} +{r.get('amount', 0):,}"
        lines.append(f"{enabled} {i}. {label}")

    text = (
        f"⭐ <b>VIP-НАГРАДЫ</b>\n"
        f"{THICK_LINE}\n"
        f"Всего: <b>{len(rewards)}</b>\n"
        f"{THICK_LINE}\n"
        + ("\n".join(lines) if lines else "<i>Пусто</i>") +
        f"\n{THICK_LINE}"
    )

    buttons = []
    for i, r in enumerate(rewards):
        enabled = "✅" if r.get("enabled", True) else "❌"
        buttons.append([InlineKeyboardButton(
            text=f"{enabled} {i + 1}",
            callback_data=f"adm_vr_reward:{i}",
        )])
    buttons.append([InlineKeyboardButton(text="➕ Добавить награду", callback_data="adm_vr_add")])
    buttons.append([InlineKeyboardButton(text="🔙 Назад", callback_data="adm_set_vip")])

    markup = InlineKeyboardMarkup(inline_keyboard=buttons)

    if message_id:
        try:
            await bot.edit_message_text(text, chat_id=chat_id, message_id=message_id,
                                        reply_markup=markup, parse_mode=ParseMode.HTML)
            return
        except Exception:
            pass
    await bot.send_message(chat_id, text, reply_markup=markup, parse_mode=ParseMode.HTML)


@router.callback_query(F.data.startswith("adm_vr_reward:"))
async def adm_vr_reward(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()

    try:
        idx = int(callback.data.split(":", 1)[1])
    except Exception:
        await callback.message.answer("❌ Ошибка.")
        return

    rewards = get_vip_rewards()
    if idx < 0 or idx >= len(rewards):
        await callback.message.answer("❌ Награда не найдена.")
        return

    r = rewards[idx]
    rtype = r.get("type", "?")
    enabled = r.get("enabled", True)
    type_names = {"coins": "💸 Монеты", "exp": "💎 Опыт", "card": "🃏 Карта"}
    label = type_names.get(rtype, rtype)
    if rtype == "card":
        value = f"«{r.get('card_name', '—')}»"
    else:
        value = f"+{r.get('amount', 0):,}"

    text = (
        f"⭐ <b>Награда #{idx + 1}</b>\n"
        f"{THICK_LINE}\n"
        f"{label} — {value}\n"
        f"✅ Включена: <b>{'Да' if enabled else 'Нет'}</b>\n"
        f"{THICK_LINE}\n"
        f"Что изменить?"
    )

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text=f"{'❌ Отключить' if enabled else '✅ Включить'}",
            callback_data=f"adm_vr_toggle:{idx}",
        )],
        [InlineKeyboardButton(
            text="✏️ Изменить количество" if rtype != "card" else "✏️ Изменить карту",
            callback_data=f"adm_vr_amount:{idx}",
        )],
        [InlineKeyboardButton(
            text="🗑 Удалить награду",
            callback_data=f"adm_vr_delete:{idx}",
        )],
        [InlineKeyboardButton(
            text="🔙 К списку", callback_data="adm_vip_rewards",
        )],
    ])
    await callback.message.answer(text, reply_markup=kb, parse_mode=ParseMode.HTML)


@router.callback_query(F.data.startswith("adm_vr_toggle:"))
async def adm_vr_toggle(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    try:
        idx = int(callback.data.split(":", 1)[1])
    except Exception:
        await callback.answer("❌ Ошибка")
        return

    rewards = settings.get("vip_rewards", [])
    if 0 <= idx < len(rewards):
        rewards[idx]["enabled"] = not rewards[idx].get("enabled", True)
        save_settings()
        status = "включена" if rewards[idx]["enabled"] else "отключена"
        await callback.answer(f"✅ Награда {status}")
    else:
        await callback.answer("❌ Не найдена")
    await show_vip_rewards_list(callback.message.chat.id,
                                 message_id=callback.message.message_id)


@router.callback_query(F.data.startswith("adm_vr_delete:"))
async def adm_vr_delete(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    try:
        idx = int(callback.data.split(":", 1)[1])
    except Exception:
        await callback.answer("❌ Ошибка")
        return

    rewards = settings.get("vip_rewards", [])
    if 0 <= idx < len(rewards):
        del rewards[idx]
        settings["vip_rewards"] = rewards
        save_settings()
        await callback.answer("🗑 Удалено")
    else:
        await callback.answer("❌ Не найдена")
    await show_vip_rewards_list(callback.message.chat.id,
                                 message_id=callback.message.message_id)


@router.callback_query(F.data.startswith("adm_vr_amount:"))
async def adm_vr_amount(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()

    try:
        idx = int(callback.data.split(":", 1)[1])
    except Exception:
        await callback.message.answer("❌ Ошибка.")
        return

    rewards = get_vip_rewards()
    if idx < 0 or idx >= len(rewards):
        await callback.message.answer("❌ Награда не найдена.")
        return

    r = rewards[idx]
    rtype = r.get("type")

    if rtype == "card":
        await state.update_data(reward_idx=idx, new_type="card")
        await show_vip_card_picker(callback.message.chat.id, 0)
        return

    await state.set_state(VipRewardEdit.waiting_value)
    await state.update_data(reward_idx=idx)
    await callback.message.answer(
        f"✏️ <b>Введите новое количество:</b>\n"
        f"Сейчас: {r.get('amount', 0)}\n\n"
        f"<i>Отмена: /cancel</i>",
        parse_mode=ParseMode.HTML,
    )


@router.message(VipRewardEdit.waiting_value)
async def adm_vr_value_input(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        await state.clear()
        return
    if message.text and message.text.strip().lower() == "/cancel":
        await state.clear()
        await message.reply("❌ Отменено.")
        return
    if not message.text:
        await message.reply("❌ Введите число.")
        return
    try:
        val = int(message.text.strip())
        if val < 0:
            raise ValueError
    except ValueError:
        await message.reply("❌ Введите целое число ≥0.")
        return

    data = await state.get_data()
    idx = data.get("reward_idx")
    new_type = data.get("new_type")
    await state.clear()

    rewards = settings.setdefault("vip_rewards", [])

    if idx is None and new_type:
        rewards.append({"type": new_type, "amount": val, "enabled": True})
        save_settings()
        await message.reply(
            f"✅ Добавлена награда: <b>{new_type} +{val:,}</b>",
            parse_mode=ParseMode.HTML,
        )
        return

    if idx is None or idx < 0 or idx >= len(rewards):
        await message.reply("❌ Награда не найдена.")
        return

    rewards[idx]["amount"] = val
    save_settings()
    await message.reply(
        f"✅ Награда #{idx + 1} → <b>{val:,}</b>",
        parse_mode=ParseMode.HTML,
    )


# ============ ВЫБОР КАРТЫ ДЛЯ VIP-НАГРАДЫ ============

async def show_vip_card_picker(chat_id: int, page: int = 0,
                                message_id: int | None = None) -> None:
    if not cards_db:
        await bot.send_message(chat_id, "📭 База карт пуста.")
        return

    rarities_order = list(get_rarities().keys())
    rarity_index = {name: i for i, name in enumerate(rarities_order)}

    def sort_key(card_name: str):
        r = get_card_rarity(card_name)
        return (-rarity_index.get(r, 999), card_name)

    all_cards = sorted(cards_db.keys(), key=sort_key)

    total = len(all_cards)
    total_pages = max(1, (total + VIP_CARDS_PER_PAGE - 1) // VIP_CARDS_PER_PAGE)
    page = max(0, min(page, total_pages - 1))
    start = page * VIP_CARDS_PER_PAGE
    page_items = all_cards[start:start + VIP_CARDS_PER_PAGE]

    buttons = []
    for idx_in_page, card_name in enumerate(page_items):
        rarity = get_card_rarity(card_name)
        info = get_rarity(rarity) or {}
        emoji = info.get("emoji", "❔")
        global_idx = start + idx_in_page
        buttons.append([InlineKeyboardButton(
            text=f"{emoji} {card_name} [{rarity}]",
            callback_data=f"adm_vr_pick_card:{global_idx}",
        )])

    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton(text="◀️", callback_data=f"adm_vr_card_page:{page - 1}"))
    nav.append(InlineKeyboardButton(text=f"{page + 1}/{total_pages}", callback_data="adm_vr_noop"))
    if page < total_pages - 1:
        nav.append(InlineKeyboardButton(text="▶️", callback_data=f"adm_vr_card_page:{page + 1}"))
    buttons.append(nav)

    buttons.append([InlineKeyboardButton(text="🔙 Назад", callback_data="adm_vip_rewards")])

    text = (
        f"🃏 <b>Выбор карты для VIP-награды</b>\n"
        f"{THICK_LINE}\n"
        f"Всего карт: <b>{total}</b>\n"
        f"Нажмите на карту:"
    )
    markup = InlineKeyboardMarkup(inline_keyboard=buttons)

    if message_id:
        try:
            await bot.edit_message_text(text, chat_id=chat_id, message_id=message_id,
                                        reply_markup=markup, parse_mode=ParseMode.HTML)
            return
        except Exception:
            pass
    await bot.send_message(chat_id, text, reply_markup=markup, parse_mode=ParseMode.HTML)


@router.callback_query(F.data == "adm_vr_noop")
async def adm_vr_noop(callback: CallbackQuery) -> None:
    await callback.answer()


@router.callback_query(F.data.startswith("adm_vr_card_page:"))
async def adm_vr_card_page(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    try:
        page = int(callback.data.split(":", 1)[1])
    except Exception:
        await callback.answer("❌ Ошибка")
        return
    await callback.answer()
    await show_vip_card_picker(callback.message.chat.id, page,
                                message_id=callback.message.message_id)


@router.callback_query(F.data.startswith("adm_vr_pick_card:"))
async def adm_vr_pick_card(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return

    try:
        global_idx = int(callback.data.split(":", 1)[1])
    except Exception:
        await callback.answer("❌ Ошибка")
        return

    rarities_order = list(get_rarities().keys())
    rarity_index = {name: i for i, name in enumerate(rarities_order)}

    def sort_key(card_name: str):
        r = get_card_rarity(card_name)
        return (-rarity_index.get(r, 999), card_name)

    all_cards = sorted(cards_db.keys(), key=sort_key)
    if global_idx < 0 or global_idx >= len(all_cards):
        await callback.answer("❌ Карта не найдена", show_alert=True)
        return

    card_name = all_cards[global_idx]

    data = await state.get_data()
    idx = data.get("reward_idx")
    new_type = data.get("new_type")

    rewards = settings.setdefault("vip_rewards", [])

    if idx is None and new_type == "card":
        rewards.append({"type": "card", "card_name": card_name, "enabled": True})
        save_settings()
        await state.clear()
        await callback.answer(f"✅ Добавлена карта «{card_name}»", show_alert=True)
        try:
            await callback.message.delete()
        except Exception:
            pass
        await show_vip_rewards_list(callback.message.chat.id)
        return

    if idx is not None and 0 <= idx < len(rewards):
        rewards[idx]["card_name"] = card_name
        save_settings()
        await state.clear()
        await callback.answer(f"✅ Заменено на «{card_name}»", show_alert=True)
        try:
            await callback.message.delete()
        except Exception:
            pass
        await show_vip_rewards_list(callback.message.chat.id)
        return

    await callback.answer("❌ Ошибка сессии", show_alert=True)


@router.callback_query(F.data == "adm_vr_add")
async def adm_vr_add(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="💸 Монеты", callback_data="adm_vr_type:coins")],
        [InlineKeyboardButton(text="💎 Опыт", callback_data="adm_vr_type:exp")],
        [InlineKeyboardButton(text="🃏 Карта", callback_data="adm_vr_type:card")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="adm_vip_rewards")],
    ])
    await callback.message.answer(
        f"➕ <b>Добавление награды</b>\n{THICK_LINE}\nВыберите тип:",
        reply_markup=kb, parse_mode=ParseMode.HTML,
    )


@router.callback_query(F.data.startswith("adm_vr_type:"))
async def adm_vr_type(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()

    rtype = callback.data.split(":", 1)[1]
    if rtype not in ("coins", "exp", "card"):
        await callback.message.answer("❌ Неизвестный тип.")
        return

    if rtype == "card":
        await state.update_data(new_type="card", reward_idx=None)
        await show_vip_card_picker(callback.message.chat.id, 0)
        return

    await state.set_state(VipRewardEdit.waiting_value)
    await state.update_data(reward_idx=None, new_type=rtype)
    labels = {"coins": "💸 монет", "exp": "💎 опыта"}
    await callback.message.answer(
        f"✏️ <b>Сколько {labels[rtype]} выдавать?</b>\n\n"
        f"Введите число:\n\n<i>Отмена: /cancel</i>",
        parse_mode=ParseMode.HTML,
    )
    
    
# ============ БОНУС ============

async def check_all_subscriptions(user_id: int) -> tuple[bool, list[str]]:
    allowed = ("member", "administrator", "creator")
    not_subscribed = []
    for ch in BONUS_CHANNELS:
        try:
            member = await bot.get_chat_member(ch["id"], user_id)
            if member.status not in allowed:
                not_subscribed.append(ch["name"])
        except Exception as e:
            print(f"[BONUS] Ошибка проверки {ch['id']}: {e}")
            not_subscribed.append(ch["name"])
    return (len(not_subscribed) == 0, not_subscribed)


async def is_bonus_available(user_id: int) -> bool:
    """Может ли игрок взять бонус (кулдаун прошёл и подписан)."""
    last = user_bonus.get(user_id, {}).get("last_used")
    if last:
        try:
            elapsed = (now_msk() - parse_dt(last)).total_seconds()
            if elapsed < BONUS_COOLDOWN:
                return False
        except Exception:
            pass

    all_ok, _ = await check_all_subscriptions(user_id)
    return all_ok


async def _do_bonus_give(chat_id: int, user_id: int, reply_to: int | None = None) -> None:
    """Выдаёт бонус: 1 случайная карта."""
    if not cards_db:
        await bot.send_message(chat_id, "⚠️ База карт пуста.",
                                reply_to_message_id=reply_to)
        return

    card_name = random.choice(list(cards_db.keys()))
    rarity = get_card_rarity(card_name)
    emoji = (get_rarity(rarity) or {}).get("emoji", "⚪")

    user_cards.setdefault(user_id, []).append(card_name)
    save_user_cards()

    user_bonus[user_id] = {"last_used": now_msk().isoformat()}
    save_bonus()

    await bot.send_message(
        chat_id,
        f"🎁 <b>БОНУС ПОЛУЧЕН!</b>\n"
        f"{THICK_LINE}\n"
        f"🃏 Карта: {emoji} <b>{escape_html(card_name)}</b> [{rarity}]\n"
        f"{THICK_LINE}\n"
        f"⏱ Следующий бонус через: <b>3 часа</b>",
        parse_mode=ParseMode.HTML, reply_to_message_id=reply_to,
    )


@router.message(Command("bonus"))
@router.message(F.text.lower().in_(BONUS_TRIGGERS))
async def bonus_command(message: Message) -> None:
    user_id = message.from_user.id
    now = now_msk()

    # Кулдаун
    last = user_bonus.get(user_id, {}).get("last_used")
    if last:
        try:
            elapsed = (now - parse_dt(last)).total_seconds()
            if elapsed < BONUS_COOLDOWN:
                remaining = BONUS_COOLDOWN - int(elapsed)
                await message.reply(
                    f"🚫 <b>Бонус ещё не готов!</b>\n"
                    f"{THICK_LINE}\n"
                    f"<blockquote>Возвращайтесь через: {format_time(remaining)}</blockquote>",
                    parse_mode=ParseMode.HTML,
                )
                return
        except Exception:
            pass

    # Подписка
    all_ok, missing = await check_all_subscriptions(user_id)
    if not all_ok:
        kb_buttons = []
        for ch in BONUS_CHANNELS:
            kb_buttons.append([InlineKeyboardButton(
                text=ch["name"], url=ch["url"],
            )])
        kb_buttons.append([InlineKeyboardButton(
            text="✅ Проверить подписку", callback_data=f"bonus_check:{user_id}",
        )])
        kb = InlineKeyboardMarkup(inline_keyboard=kb_buttons)

        lines = []
        for ch in BONUS_CHANNELS:
            mark = "❌" if ch["name"] in missing else "✅"
            lines.append(f"{mark} {ch['name']}")

        await message.reply(
            f"🎁 <b>БОНУС</b>\n"
            f"{THICK_LINE}\n"
            f"Чтобы получить бонус, подпишись:\n\n"
            + "\n".join(lines) +
            f"\n{THICK_LINE}\n"
            f"⏱ Перезарядка: <b>3 часа</b>",
            reply_markup=kb, parse_mode=ParseMode.HTML,
        )
        return

    # Выдаём
    await _do_bonus_give(message.chat.id, user_id,
                          reply_to=message.message_id)


@router.callback_query(F.data.startswith("bonus_check:"))
async def bonus_check_callback(callback: CallbackQuery) -> None:
    try:
        owner_id = int(callback.data.split(":", 1)[1])
    except Exception:
        await callback.answer("❌ Ошибка", show_alert=True)
        return

    if callback.from_user.id != owner_id:
        await callback.answer(get_text("wrong_user"), show_alert=True)
        return

    user_id = callback.from_user.id
    now = now_msk()

    last = user_bonus.get(user_id, {}).get("last_used")
    if last:
        try:
            if (now - parse_dt(last)).total_seconds() < BONUS_COOLDOWN:
                await callback.answer("⏳ Бонус уже использован", show_alert=True)
                return
        except Exception:
            pass

    all_ok, missing = await check_all_subscriptions(user_id)
    if not all_ok:
        await callback.answer(
            f"❌ Не подписаны: {', '.join(missing)}",
            show_alert=True,
        )
        return

    await callback.answer("✅ Подписка подтверждена!")
    await _do_bonus_give(callback.message.chat.id, user_id)


@router.callback_query(F.data.startswith("bonus_from_card:"))
async def bonus_from_card_callback(callback: CallbackQuery) -> None:
    """Кнопка «🎁 Бонус» под выданной картой."""
    try:
        owner_id = int(callback.data.split(":", 1)[1])
    except Exception:
        await callback.answer("❌ Ошибка", show_alert=True)
        return

    if callback.from_user.id != owner_id:
        await callback.answer(get_text("wrong_user"), show_alert=True)
        return

    user_id = callback.from_user.id
    now = now_msk()

    # Кулдаун
    last = user_bonus.get(user_id, {}).get("last_used")
    if last:
        try:
            elapsed = (now - parse_dt(last)).total_seconds()
            if elapsed < BONUS_COOLDOWN:
                remaining = BONUS_COOLDOWN - int(elapsed)
                await callback.answer(
                    f"⏳ Бонус ещё не готов. Через {format_time(remaining)}",
                    show_alert=True,
                )
                return
        except Exception:
            pass

    # Подписка
    all_ok, missing = await check_all_subscriptions(user_id)
    if not all_ok:
        await callback.answer(
            f"❌ Не подписаны: {', '.join(missing)}",
            show_alert=True,
        )
        return

    await callback.answer("✅ Бонус получен!")

    # Выдаём
    if not cards_db:
        await callback.message.answer("⚠️ База карт пуста.")
        return

    card_name = random.choice(list(cards_db.keys()))
    rarity = get_card_rarity(card_name)
    emoji = (get_rarity(rarity) or {}).get("emoji", "⚪")

    user_cards.setdefault(user_id, []).append(card_name)
    save_user_cards()

    user_bonus[user_id] = {"last_used": now_msk().isoformat()}
    save_bonus()

    await callback.message.answer(
        f"🎁 <b>БОНУС ПОЛУЧЕН!</b>\n"
        f"{THICK_LINE}\n"
        f"🃏 Карта: {emoji} <b>{escape_html(card_name)}</b> [{rarity}]\n"
        f"{THICK_LINE}\n"
        f"⏱ Следующий бонус через: <b>3 часа</b>",
        parse_mode=ParseMode.HTML,
    )

    # Убираем кнопку из старого сообщения
    try:
        await callback.message.edit_reply_markup(reply_markup=None)
    except Exception:
        pass
        
        
# ============ ПРОМОКОДЫ — АКТИВАЦИЯ ИГРОКОМ ============

@router.message(Command("promo"))
@router.message(F.text.lower().regexp(r"^(промо|промокод|промик)\b"))
async def promo_user_command(message: Message) -> None:
    try:
        user_id = message.from_user.id

        raw = (message.text or "").replace("#", " ")
        args = [a for a in raw.split() if a]

        if len(args) < 2:
            await message.reply(
                f"🎁 <b>Активация промокода:</b>\n"
                f"<blockquote>промо #название</blockquote>\n\n"
                f"<i>Пример: промокод <b>#СТАРТ</b></i>",
                parse_mode=ParseMode.HTML,
            )
            return

        code = args[1].upper().strip()

        promo = None
        actual_code = None
        for variant in (code, f"#{code}"):
            if variant in promo_codes:
                promo = promo_codes[variant]
                actual_code = variant
                break

        if promo is None:
            await message.reply(f"❌ Промокод «{code}» не найден!")
            return

        # Срок
        expires_at = promo.get("expires_at")
        if expires_at:
            try:
                if now_msk() > parse_dt(expires_at):
                    await message.reply("❌ Срок действия промокода истёк!")
                    return
            except Exception:
                pass

        # Время работы
        time_from = promo.get("time_from")
        time_to = promo.get("time_to")
        if time_from and time_to:
            now_time = now_msk().strftime("%H:%M")
            if not (time_from <= now_time <= time_to):
                await message.reply(
                    f"❌ Промокод работает только с <b>{time_from}</b> до <b>{time_to}</b>.",
                    parse_mode=ParseMode.HTML,
                )
                return

        # Лимит
        if promo.get("used", 0) >= promo.get("activations", 1):
            await message.reply("❌ Лимит активаций промокода исчерпан!")
            return

        # Повторно
        if user_id in promo.get("used_by", []) and not is_admin(user_id):
            await message.reply("❌ Вы уже использовали этот промокод!")
            return

        # Ютуберский
        if promo.get("youtuber") and user_id in youtuber_activated_by:
            await message.reply(
                "❌ <b>Вы уже получили ранее ютуберский промокод!</b>\n\n"
                "Вы можете активировать промокод другого ютубера после удаления предыдущего.",
                parse_mode=ParseMode.HTML,
            )
            return

        # === ВЫДАЧА ===
        coins = promo.get("coins", 0)
        exp = promo.get("exp", 0)
        vip_days = promo.get("vip_days", 0)
        cards_to_give = promo.get("cards", [])
        if not cards_to_give and promo.get("card"):
            cards_to_give = [promo["card"]]

        if coins > 0:
            user_coins[user_id] = user_coins.get(user_id, 0) + coins
            save_coins()

        if exp > 0:
            user_exp[user_id] = user_exp.get(user_id, 0) + exp
            save_exp()

        given_cards = []
        for c in cards_to_give:
            if c and c in cards_db:
                user_cards.setdefault(user_id, []).append(c)
                given_cards.append(c)
        if given_cards:
            save_user_cards()

        if vip_days > 0:
            current = user_vip_promos.get(user_id, {}).get("expires_at")
            base = now_msk()
            if current and current > base:
                base = current
            user_vip_promos[user_id] = {"expires_at": base + timedelta(days=vip_days)}
            save_vip_promos()

        # Отмечаем
        promo["used"] = promo.get("used", 0) + 1
        if user_id not in promo.get("used_by", []):
            promo["used_by"] = promo.get("used_by", []) + [user_id]
        save_promos()

        if promo.get("youtuber"):
            youtuber_activated_by.add(user_id)
            save_youtuber_users()

        # Сообщение
        lines = []
        if coins > 0:
            lines.append(f"  💸 <b>+{coins:,}</b> монеток")
        if exp > 0:
            lines.append(f"  💎 <b>+{exp:,}</b> опыта")
        for c in given_cards:
            rarity = get_card_rarity(c)
            emoji = (get_rarity(rarity) or {}).get("emoji", "⚪")
            lines.append(f"  {emoji} Карта «<b>{escape_html(c)}</b>» [{rarity}]")
        if vip_days > 0:
            lines.append(f"  ⭐ VIP на <b>{vip_days}</b> дней")

        rewards_text = "\n".join(lines) if lines else "  <i>—</i>"

        used_now = promo.get("used", 0)
        activations = promo.get("activations", 1)

        yt_block = ""
        if promo.get("youtuber"):
            yt_block = (
                f"\n{THICK_LINE}\n"
                f"🎬 <b>Ютуберский промокод</b>\n"
                f"<i>Активируется 1 раз в жизни</i>"
            )

        await message.reply(
            f"🎉 <b>ПРОМОКОД АКТИВИРОВАН!</b>\n"
            f"{THICK_LINE}\n"
            f"🎁 Код: <code>{actual_code}</code>\n"
            f"{THICK_LINE}\n"
            f"📦 <b>Вам выдано:</b>\n"
            f"<blockquote>{rewards_text}</blockquote>\n"
            f"{THICK_LINE}\n"
            f"🔁 Использован: <b>{used_now}/{activations}</b>"
            f"{yt_block}",
            parse_mode=ParseMode.HTML,
        )

    except Exception as e:
        print(f"[PROMO] Ошибка: {e}")
        try:
            await message.reply(f"❌ Ошибка: {e}")
        except Exception:
            pass


# ============ ПРОМО-АДМИН: МЕНЮ ============

@router.callback_query(F.data == "adm_promo_menu")
async def adm_promo_menu(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="➕ Создать промо", callback_data="adm_promo_create")],
        [InlineKeyboardButton(text="📊 Статистика", callback_data="adm_promo_stats")],
        [InlineKeyboardButton(text="📝 Редактор", callback_data="adm_promo_editor")],
        [InlineKeyboardButton(text="🗑 Удалить", callback_data="adm_promo_delete")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="adm_back")],
    ])
    await callback.message.answer(
        f"🎁 <b>ПРОМОКОДЫ</b>\n{THICK_LINE}\nВсего: <b>{len(promo_codes)}</b>",
        reply_markup=kb, parse_mode=ParseMode.HTML,
    )


# ============ СОЗДАНИЕ ПРОМОКОДА ============

@router.callback_query(F.data == "adm_promo_create")
async def adm_promo_create(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()
    await state.set_state(NewPromo.waiting_code)
    await callback.message.answer(
        f"🎁 <b>Создание промокода</b>\n{THICK_LINE}\n"
        f"Введите <b>код</b> (без #, например: SUMMER2026):\n\n"
        f"<i>Отмена: /cancel</i>",
        parse_mode=ParseMode.HTML,
    )


@router.message(NewPromo.waiting_code)
async def np_code(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        await state.clear()
        return
    if message.text and message.text.strip().lower() == "/cancel":
        await state.clear()
        await message.reply("❌ Отменено.")
        return
    if not message.text:
        await message.reply("❌ Введите код.")
        return

    code = message.text.strip().upper().lstrip("#")
    if code in promo_codes:
        await message.reply(f"❌ Промокод «{code}» уже есть. Введите другой:")
        return

    await state.update_data(promo_code=code, coins=0, exp=0, vip_days=0,
                             activations=1, youtuber=False,
                             expires_at=None, time_from=None, time_to=None, cards=[])
    await state.set_state(NewPromo.waiting_coins)
    await message.reply(
        f"✅ Код: <code>{code}</code>\n{THICK_LINE}\n"
        f"💸 <b>Сколько монет?</b>\nВведите число (или 0):\n\n<i>/cancel</i>",
        parse_mode=ParseMode.HTML,
    )


@router.message(NewPromo.waiting_coins)
async def np_coins(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        await state.clear()
        return
    if message.text and message.text.strip().lower() == "/cancel":
        await state.clear()
        await message.reply("❌ Отменено.")
        return
    try:
        val = int((message.text or "").strip())
        if val < 0:
            raise ValueError
    except Exception:
        await message.reply("❌ Введите число ≥0.")
        return

    await state.update_data(coins=val)
    await state.set_state(NewPromo.waiting_exp)
    await message.reply(
        f"💎 <b>Сколько опыта?</b>\nВведите число (или 0):\n\n<i>/cancel</i>",
        parse_mode=ParseMode.HTML,
    )


@router.message(NewPromo.waiting_exp)
async def np_exp(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        await state.clear()
        return
    if message.text and message.text.strip().lower() == "/cancel":
        await state.clear()
        await message.reply("❌ Отменено.")
        return
    try:
        val = int((message.text or "").strip())
        if val < 0:
            raise ValueError
    except Exception:
        await message.reply("❌ Введите число ≥0.")
        return

    await state.update_data(exp=val)
    await state.set_state(NewPromo.waiting_vip_days)
    await message.reply(
        f"⭐ <b>Сколько дней VIP?</b>\nВведите число (0 = без VIP):\n\n<i>/cancel</i>",
        parse_mode=ParseMode.HTML,
    )


@router.message(NewPromo.waiting_vip_days)
async def np_vip_days(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        await state.clear()
        return
    if message.text and message.text.strip().lower() == "/cancel":
        await state.clear()
        await message.reply("❌ Отменено.")
        return
    try:
        val = int((message.text or "").strip())
        if val < 0:
            raise ValueError
    except Exception:
        await message.reply("❌ Введите число ≥0.")
        return

    await state.update_data(vip_days=val)
    await state.set_state(NewPromo.waiting_activations)
    await message.reply(
        f"🔁 <b>Сколько активаций разрешено?</b>\nВведите число (≥1):\n\n<i>/cancel</i>",
        parse_mode=ParseMode.HTML,
    )


@router.message(NewPromo.waiting_activations)
async def np_activations(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        await state.clear()
        return
    if message.text and message.text.strip().lower() == "/cancel":
        await state.clear()
        await message.reply("❌ Отменено.")
        return
    try:
        val = int((message.text or "").strip())
        if val < 1:
            raise ValueError
    except Exception:
        await message.reply("❌ Введите число ≥1.")
        return

    await state.update_data(activations=val)
    await state.set_state(NewPromo.waiting_cards)
    await show_promo_card_picker(message.chat.id, state, 0)


# ============ ВЫБОР КАРТ ДЛЯ ПРОМОКОДА ============

async def show_promo_card_picker(chat_id: int, state: FSMContext,
                                  page: int = 0,
                                  message_id: int | None = None) -> None:
    if not cards_db:
        await bot.send_message(chat_id, "📭 База карт пуста.")
        return

    data = await state.get_data()
    selected = list(data.get("cards", []))

    rarities_order = list(get_rarities().keys())
    rarity_index = {name: i for i, name in enumerate(rarities_order)}

    def sort_key(card_name: str):
        r = get_card_rarity(card_name)
        return (-rarity_index.get(r, 999), card_name)

    all_cards = sorted(cards_db.keys(), key=sort_key)

    total = len(all_cards)
    total_pages = max(1, (total + PROMO_CARDS_PER_PAGE - 1) // PROMO_CARDS_PER_PAGE)
    page = max(0, min(page, total_pages - 1))
    start = page * PROMO_CARDS_PER_PAGE
    page_items = all_cards[start:start + PROMO_CARDS_PER_PAGE]

    buttons = []
    for idx_in_page, card_name in enumerate(page_items):
        rarity = get_card_rarity(card_name)
        info = get_rarity(rarity) or {}
        emoji = info.get("emoji", "❔")
        mark = "✅" if card_name in selected else "➕"
        global_idx = start + idx_in_page
        buttons.append([InlineKeyboardButton(
            text=f"{mark} {emoji} {card_name} [{rarity}]",
            callback_data=f"promo_cards_pick:{global_idx}",
        )])

    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton(text="◀️",
                                         callback_data=f"promo_cards_page:{page - 1}"))
    nav.append(InlineKeyboardButton(text=f"{page + 1}/{total_pages}",
                                     callback_data="promo_cards_noop"))
    if page < total_pages - 1:
        nav.append(InlineKeyboardButton(text="▶️",
                                         callback_data=f"promo_cards_page:{page + 1}"))
    buttons.append(nav)

    buttons.append([InlineKeyboardButton(
        text=f"✅ Готово ({len(selected)} карт)",
        callback_data="promo_cards_done",
    )])
    buttons.append([InlineKeyboardButton(text="🔙 Отмена", callback_data="promo_cards_cancel")])

    text = (
        f"🃏 <b>Выбор карт для промокода</b>\n"
        f"{THICK_LINE}\n"
        f"✅ — выбрана, ➕ — можно добавить\n"
        f"Выбрано: <b>{len(selected)}</b>\n"
        f"{THICK_LINE}\n"
        f"Нажмите на карту, чтобы добавить/убрать:"
    )
    markup = InlineKeyboardMarkup(inline_keyboard=buttons)

    if message_id:
        try:
            await bot.edit_message_text(text, chat_id=chat_id, message_id=message_id,
                                        reply_markup=markup, parse_mode=ParseMode.HTML)
            return
        except Exception:
            pass
    await bot.send_message(chat_id, text, reply_markup=markup, parse_mode=ParseMode.HTML)


@router.callback_query(F.data == "promo_cards_noop")
async def promo_cards_noop(callback: CallbackQuery) -> None:
    await callback.answer()


@router.callback_query(F.data.startswith("promo_cards_page:"))
async def promo_cards_page(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    try:
        page = int(callback.data.split(":", 1)[1])
    except Exception:
        await callback.answer("❌ Ошибка")
        return
    await callback.answer()
    await show_promo_card_picker(callback.message.chat.id, state, page,
                                  message_id=callback.message.message_id)


@router.callback_query(F.data.startswith("promo_cards_pick:"))
async def promo_cards_pick(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return

    try:
        global_idx = int(callback.data.split(":", 1)[1])
    except Exception:
        await callback.answer("❌ Ошибка")
        return

    rarities_order = list(get_rarities().keys())
    rarity_index = {name: i for i, name in enumerate(rarities_order)}

    def sort_key(card_name: str):
        r = get_card_rarity(card_name)
        return (-rarity_index.get(r, 999), card_name)

    all_cards = sorted(cards_db.keys(), key=sort_key)
    if global_idx < 0 or global_idx >= len(all_cards):
        await callback.answer("❌ Карта не найдена", show_alert=True)
        return

    card_name = all_cards[global_idx]
    data = await state.get_data()
    selected = list(data.get("cards", []))

    if card_name in selected:
        selected.remove(card_name)
        await callback.answer(f"➖ Убрана: {card_name}")
    else:
        selected.append(card_name)
        await callback.answer(f"➕ Добавлена: {card_name}")

    await state.update_data(cards=selected)
    await show_promo_card_picker(callback.message.chat.id, state, 0,
                                  message_id=callback.message.message_id)


@router.callback_query(F.data == "promo_cards_done")
async def promo_cards_done(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()

    data = await state.get_data()
    selected = data.get("cards", [])

    try:
        await callback.message.delete()
    except Exception:
        pass

    await state.set_state(NewPromo.waiting_date)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⏭ Пропустить", callback_data="np_skip_date")],
    ])
    await callback.message.answer(
        f"✅ Карт выбрано: <b>{len(selected)}</b>\n{THICK_LINE}\n"
        f"📅 <b>Дата окончания</b>\n"
        f"Введите <code>ДД.ММ.ГГГГ</code> или нажмите «Пропустить»:\n\n<i>/cancel</i>",
        reply_markup=kb, parse_mode=ParseMode.HTML,
    )


@router.callback_query(F.data == "promo_cards_cancel")
async def promo_cards_cancel(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()
    await state.clear()
    try:
        await callback.message.delete()
    except Exception:
        pass
    await callback.message.answer("❌ Создание промокода отменено.")


# ============ ДАТА И ВРЕМЯ ============

@router.callback_query(F.data == "np_skip_date", NewPromo.waiting_date)
async def np_skip_date(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()
    await state.update_data(expires_at=None)
    await state.set_state(NewPromo.waiting_time)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⏭ Пропустить", callback_data="np_skip_time")],
    ])
    await callback.message.answer(
        f"⏰ <b>Время работы</b>\n"
        f"Введите <code>ЧЧ:ММ ЧЧ:ММ</code> (например: <code>10:00 22:00</code>),\n"
        f"или «Пропустить»:\n\n<i>/cancel</i>",
        reply_markup=kb, parse_mode=ParseMode.HTML,
    )


@router.message(NewPromo.waiting_date)
async def np_date(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        await state.clear()
        return
    if message.text and message.text.strip().lower() == "/cancel":
        await state.clear()
        await message.reply("❌ Отменено.")
        return
    try:
        dt = datetime.strptime((message.text or "").strip(), "%d.%m.%Y").replace(tzinfo=MSK)
    except Exception:
        await message.reply("❌ Неверный формат. Введите ДД.ММ.ГГГГ или нажмите «Пропустить».")
        return

    await state.update_data(expires_at=dt.isoformat())
    await state.set_state(NewPromo.waiting_time)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⏭ Пропустить", callback_data="np_skip_time")],
    ])
    await message.reply(
        f"⏰ <b>Время работы</b>\n"
        f"Введите <code>ЧЧ:ММ ЧЧ:ММ</code> или «Пропустить»:\n\n<i>/cancel</i>",
        reply_markup=kb, parse_mode=ParseMode.HTML,
    )


@router.callback_query(F.data == "np_skip_time", NewPromo.waiting_time)
async def np_skip_time(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()
    await state.update_data(time_from=None, time_to=None)
    await finalize_new_promo(callback.message.chat.id, state)


@router.message(NewPromo.waiting_time)
async def np_time(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        await state.clear()
        return
    if message.text and message.text.strip().lower() == "/cancel":
        await state.clear()
        await message.reply("❌ Отменено.")
        return

    parts = (message.text or "").strip().split()
    if len(parts) != 2:
        await message.reply("❌ Формат: ЧЧ:ММ ЧЧ:ММ или «Пропустить».")
        return
    try:
        datetime.strptime(parts[0], "%H:%M")
        datetime.strptime(parts[1], "%H:%M")
    except Exception:
        await message.reply("❌ Неверный формат времени.")
        return

    await state.update_data(time_from=parts[0], time_to=parts[1])
    await finalize_new_promo(message.chat.id, state)


# ============ ФИНАЛИЗАЦИЯ ПРОМОКОДА + QR ============

async def finalize_new_promo(chat_id: int, state: FSMContext) -> None:
    data = await state.get_data()
    await state.clear()

    code = data.get("promo_code")
    if not code:
        await bot.send_message(chat_id, "❌ Сессия истекла.")
        return

    cards_selected = data.get("cards", [])

    promo_codes[code] = {
        "coins": data.get("coins", 0),
        "exp": data.get("exp", 0),
        "cards": cards_selected,
        "vip_days": data.get("vip_days", 0),
        "activations": data.get("activations", 1),
        "used": 0,
        "used_by": [],
        "youtuber": data.get("youtuber", False),
        "expires_at": data.get("expires_at"),
        "time_from": data.get("time_from"),
        "time_to": data.get("time_to"),
    }
    save_promos()

    parts = []
    if data.get("coins", 0) > 0:
        parts.append(f"  💸 <b>{data['coins']:,}</b> монет")
    if data.get("exp", 0) > 0:
        parts.append(f"  💎 <b>{data['exp']:,}</b> опыта")
    if data.get("vip_days", 0) > 0:
        parts.append(f"  ⭐ VIP на <b>{data['vip_days']}</b> дней")
    if cards_selected:
        cards_lines = []
        for c in cards_selected:
            rarity = get_card_rarity(c)
            emoji = (get_rarity(rarity) or {}).get("emoji", "⚪")
            cards_lines.append(f"    {emoji} <b>{escape_html(c)}</b> [{rarity}]")
        parts.append(f"  🃏 Карт: <b>{len(cards_selected)}</b>\n" + "\n".join(cards_lines))

    contents = "\n".join(parts) if parts else "  <i>пусто</i>"

    qr_text = f"промо {code}"

    caption = (
        f"✅ <b>ПРОМОКОД СОЗДАН!</b>\n"
        f"{THICK_LINE}\n"
        f"🎁 Код: <code>{code}</code>\n"
        f"🔁 Активаций: <b>{promo_codes[code]['activations']}</b>\n"
        f"🎬 Ютуберский: {'✅ Да' if promo_codes[code]['youtuber'] else '❌ Нет'}\n"
        f"{THICK_LINE}\n"
        f"📦 <b>Состав:</b>\n"
        f"{contents}\n"
        f"{THICK_LINE}\n"
        f"📱 Отсканируй QR или активируй вручную:\n"
        f"<code>промо {code}</code>"
    )

    qr_file = make_custom_qr(qr_text)
    if qr_file:
        try:
            await bot.send_photo(chat_id, qr_file, caption=caption,
                                  parse_mode=ParseMode.HTML)
            return
        except Exception as e:
            print(f"[QR] Ошибка отправки: {e}")

    await bot.send_message(chat_id, caption, parse_mode=ParseMode.HTML)
    
    
# ============ ПРОМО-СТАТИСТИКА ============

@router.callback_query(F.data == "adm_promo_stats")
async def adm_promo_stats(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()

    if not promo_codes:
        await callback.message.answer("📭 Промокодов нет.")
        return

    lines = []
    for code, data in sorted(promo_codes.items()):
        used = data.get("used", 0)
        acts = data.get("activations", 1)
        yt = "🎬" if data.get("youtuber") else ""
        lines.append(f"{yt} <code>{code}</code> — {used}/{acts}")

    text = (
        f"📊 <b>СТАТИСТИКА ПРОМОКОДОВ</b>\n"
        f"{THICK_LINE}\n"
        f"Всего: <b>{len(promo_codes)}</b>\n"
        f"{THICK_LINE}\n"
        + "\n".join(lines) +
        f"\n{THICK_LINE}"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 Назад", callback_data="adm_promo_menu")],
    ])
    await callback.message.answer(text, reply_markup=kb, parse_mode=ParseMode.HTML)


# ============ ПРОМО-РЕДАКТОР: СПИСОК ============

@router.callback_query(F.data == "adm_promo_editor")
async def adm_promo_editor(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()

    if not promo_codes:
        await callback.message.answer("📭 Промокодов нет.")
        return

    buttons = []
    for code in sorted(promo_codes.keys()):
        buttons.append([InlineKeyboardButton(
            text=f"✏️ {code}",
            callback_data=f"adm_promo_edit:{code}",
        )])
    buttons.append([InlineKeyboardButton(text="🔙 Назад", callback_data="adm_promo_menu")])

    await callback.message.answer(
        f"📝 <b>РЕДАКТОР ПРОМОКОДОВ</b>\n{THICK_LINE}\n"
        f"Выберите для редактирования:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
        parse_mode=ParseMode.HTML,
    )


@router.callback_query(F.data.startswith("adm_promo_edit:"))
async def adm_promo_edit(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()

    code = callback.data.split(":", 1)[1]
    if code not in promo_codes:
        await callback.message.answer("❌ Не найден.")
        return

    pending_promo_edit[callback.from_user.id] = code
    await show_promo_edit(callback.message.chat.id, callback.from_user.id,
                          callback.message.message_id)


async def show_promo_edit(chat_id: int, user_id: int, message_id: int) -> None:
    code = pending_promo_edit.get(user_id)
    if not code or code not in promo_codes:
        await bot.send_message(chat_id, "❌ Сессия истекла.")
        return

    data = promo_codes[code]
    coins = data.get("coins", 0)
    exp = data.get("exp", 0)
    vip_days = data.get("vip_days", 0)
    used = data.get("used", 0)
    acts = data.get("activations", 1)
    yt = data.get("youtuber", False)
    cards = data.get("cards", [])
    expires_at = data.get("expires_at")
    time_from = data.get("time_from")
    time_to = data.get("time_to")

    date_text = "нет"
    if expires_at:
        try:
            date_text = parse_dt(expires_at).strftime("%d.%m.%Y")
        except Exception:
            pass
    time_text = f"{time_from}–{time_to}" if time_from and time_to else "весь день"

    text = (
        f"✏️ <b>{code}</b>\n{THICK_LINE}\n"
        f"💸 Монеты: <b>{coins:,}</b>\n"
        f"💎 Опыт: <b>{exp:,}</b>\n"
        f"🃏 Карт: <b>{len(cards)}</b>\n"
        f"⭐ VIP: <b>{vip_days} дн.</b>\n"
        f"🔁 Активаций: <b>{used}/{acts}</b>\n"
        f"🎬 Ютубер: <b>{'✅' if yt else '❌'}</b>\n"
        f"📅 До: <b>{date_text}</b>\n"
        f"⏰ Время: <b>{time_text}</b>\n"
        f"{THICK_LINE}"
    )

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="💸 Монеты", callback_data="pm_edit_coins")],
        [InlineKeyboardButton(text="💎 Опыт", callback_data="pm_edit_exp")],
        [InlineKeyboardButton(text="⭐ VIP дни", callback_data="pm_edit_vip")],
        [InlineKeyboardButton(text="🔁 Активации", callback_data="pm_edit_acts")],
        [InlineKeyboardButton(text="🎬 Ютубер", callback_data="pm_edit_yt")],
        [InlineKeyboardButton(text="📅 Дата", callback_data="pm_edit_date")],
        [InlineKeyboardButton(text="⏰ Время", callback_data="pm_edit_time")],
        [InlineKeyboardButton(text="🔙 К списку", callback_data="adm_promo_editor")],
    ])
    try:
        await bot.edit_message_text(text, chat_id=chat_id, message_id=message_id,
                                    reply_markup=kb, parse_mode=ParseMode.HTML)
    except Exception:
        await bot.send_message(chat_id, text, reply_markup=kb, parse_mode=ParseMode.HTML)


# ============ РЕДАКТИРОВАНИЕ ПОЛЕЙ ============

@router.callback_query(F.data.startswith("pm_edit_"))
async def pm_edit_field(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return

    field = callback.data.replace("pm_edit_", "")

    if field == "yt":
        code = pending_promo_edit.get(callback.from_user.id)
        if not code or code not in promo_codes:
            await callback.answer("❌ Сессия истекла")
            return
        promo_codes[code]["youtuber"] = not promo_codes[code].get("youtuber", False)
        save_promos()
        await callback.answer("✅ Переключено")
        await show_promo_edit(callback.message.chat.id, callback.from_user.id,
                              callback.message.message_id)
        return

    await callback.answer()
    await state.set_state(PromoEdit.waiting_value)
    await state.update_data(pm_field=field)

    prompts = {
        "coins": "💸 Сколько монет? (число)",
        "exp":   "💎 Сколько опыта? (число)",
        "vip":   "⭐ Сколько дней VIP? (число)",
        "acts":  "🔁 Сколько активаций? (≥1)",
        "date":  "📅 Дата окончания: <code>ДД.ММ.ГГГГ</code> или «нет»",
        "time":  "⏰ Время: <code>ЧЧ:ММ ЧЧ:ММ</code> или «весь день»",
    }
    await callback.message.answer(
        f"✏️ {prompts.get(field, 'Введите значение:')}\n\n<i>/cancel</i>",
        parse_mode=ParseMode.HTML,
    )


@router.message(PromoEdit.waiting_value)
async def pm_edit_value(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        await state.clear()
        return
    if message.text and message.text.strip().lower() == "/cancel":
        await state.clear()
        await message.reply("❌ Отменено.")
        return

    data = await state.get_data()
    field = data.get("pm_field")
    code = pending_promo_edit.get(message.from_user.id)
    await state.clear()

    if not code or code not in promo_codes:
        await message.reply("❌ Сессия истекла.")
        return

    text = (message.text or "").strip()

    try:
        if field == "coins":
            promo_codes[code]["coins"] = max(0, int(text))
        elif field == "exp":
            promo_codes[code]["exp"] = max(0, int(text))
        elif field == "vip":
            promo_codes[code]["vip_days"] = max(0, int(text))
        elif field == "acts":
            promo_codes[code]["activations"] = max(1, int(text))
        elif field == "date":
            if text.lower() in ("нет", "0", "-"):
                promo_codes[code]["expires_at"] = None
            else:
                dt = datetime.strptime(text, "%d.%m.%Y").replace(tzinfo=MSK)
                promo_codes[code]["expires_at"] = dt.isoformat()
        elif field == "time":
            if text.lower() in ("весь день", "нет", "0", "-"):
                promo_codes[code]["time_from"] = None
                promo_codes[code]["time_to"] = None
            else:
                parts = text.split()
                if len(parts) != 2:
                    raise ValueError
                datetime.strptime(parts[0], "%H:%M")
                datetime.strptime(parts[1], "%H:%M")
                promo_codes[code]["time_from"] = parts[0]
                promo_codes[code]["time_to"] = parts[1]
        else:
            await message.reply("❌ Неизвестное поле.")
            return
    except Exception:
        await message.reply("❌ Неверное значение.")
        return

    save_promos()
    await message.reply(f"✅ Обновлено: {field}")


# ============ УДАЛЕНИЕ ПРОМО ============

@router.callback_query(F.data == "adm_promo_delete")
async def adm_promo_delete(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()

    if not promo_codes:
        await callback.message.answer("📭 Промокодов нет.")
        return

    buttons = []
    for code in sorted(promo_codes.keys()):
        buttons.append([InlineKeyboardButton(
            text=f"🗑 {code}",
            callback_data=f"adm_promo_del:{code}",
        )])
    buttons.append([InlineKeyboardButton(text="🔙 Назад", callback_data="adm_promo_menu")])
    await callback.message.answer(
        f"🗑 <b>УДАЛЕНИЕ ПРОМОКОДОВ</b>\n{THICK_LINE}\n"
        f"Выберите для удаления:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
        parse_mode=ParseMode.HTML,
    )


@router.callback_query(F.data.startswith("adm_promo_del:"))
async def adm_promo_del(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return

    code = callback.data.split(":", 1)[1]
    if code not in promo_codes:
        await callback.answer("❌ Не найден")
        return

    promo = promo_codes[code]
    is_yt = promo.get("youtuber", False)
    used_by = promo.get("used_by", [])

    del promo_codes[code]
    save_promos()

    removed = 0
    if is_yt and used_by:
        for uid in used_by:
            if uid in youtuber_activated_by:
                youtuber_activated_by.discard(uid)
                removed += 1
        save_youtuber_users()

        for uid in used_by:
            try:
                await bot.send_message(
                    uid,
                    f"🎬 <b>Ютуберский промокод удалён</b>\n"
                    f"<code>{code}</code>\n\n"
                    f"Теперь вы можете активировать новый.",
                    parse_mode=ParseMode.HTML,
                )
            except Exception:
                pass

    await callback.answer(f"✅ Удалён (сброшено: {removed})", show_alert=True)
    await adm_promo_delete(callback)
    
    
# ============ АДМИН-ПАНЕЛЬ: ГЛАВНОЕ МЕНЮ ============

@router.message(Command("admin"))
async def admin_command(message: Message) -> None:
    if not is_admin(message.from_user.id):
        return
    await show_admin_menu(message)


async def show_admin_menu(message: Message) -> None:
    text = "🛠️ <b>АДМИН-ПАНЕЛЬ</b>"
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🃏 Карты", callback_data="adm_cards_menu")],
        [InlineKeyboardButton(text="👤 Игроки", callback_data="adm_players_menu")],
        [InlineKeyboardButton(text="⭐ VIP", callback_data="adm_vip_menu")],
        [InlineKeyboardButton(text="🎁 Промокоды", callback_data="adm_promo_menu")],
        [InlineKeyboardButton(text="⚙️ Настройки", callback_data="adm_settings_menu")],
        [InlineKeyboardButton(text="❌ Закрыть", callback_data="adm_close")],
    ])
    await message.answer(text, reply_markup=kb, parse_mode=ParseMode.HTML)


@router.callback_query(F.data == "adm_back")
async def adm_back(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()
    try:
        await callback.message.delete()
    except Exception:
        pass
    await show_admin_menu(callback.message)


@router.callback_query(F.data == "adm_close")
async def adm_close(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer("Закрыто")
    try:
        await callback.message.delete()
    except Exception:
        pass


# ============ КАРТЫ: МЕНЮ ============

@router.callback_query(F.data == "adm_cards_menu")
async def adm_cards_menu(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()

    text = (
        f"🃏 <b>КАРТЫ</b>\n{THICK_LINE}\n"
        f"Всего в базе: <b>{len(cards_db)}</b>"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="➕ Добавить карту", callback_data="adm_add_card")],
        [InlineKeyboardButton(text="📋 Список карт", callback_data="adm_list_cards")],
        [InlineKeyboardButton(text="✏️ Редактор карт", callback_data="adm_edit_cards")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="adm_back")],
    ])
    await callback.message.answer(text, reply_markup=kb, parse_mode=ParseMode.HTML)


# ============ ДОБАВЛЕНИЕ КАРТЫ ============

@router.callback_query(F.data == "adm_add_card")
async def adm_add_card_start(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()
    await state.set_state(AddCard.waiting_name)
    await callback.message.answer(
        f"🃏 <b>Добавление карты</b>\n{THICK_LINE}\n"
        f"Шаг 1/3: введите <b>название</b>.\n\n<i>Отмена: /cancel</i>",
        parse_mode=ParseMode.HTML,
    )


@router.message(AddCard.waiting_name)
async def adm_add_card_name(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        await state.clear()
        return
    if message.text and message.text.strip().lower() == "/cancel":
        await state.clear()
        await message.reply("❌ Отменено.")
        return
    if not message.text:
        await message.reply("❌ Введите название текстом.")
        return

    name = message.text.strip()
    if name in cards_db:
        await message.reply(
            f"❌ Карта «{escape_html(name)}» уже есть.\nВведите другое название (или /cancel):",
            parse_mode=ParseMode.HTML,
        )
        return

    await state.update_data(card_name=name)
    await state.set_state(AddCard.waiting_rarity)

    rarities = get_rarities()
    buttons = []
    row = []
    for rarity, info in rarities.items():
        row.append(InlineKeyboardButton(
            text=f"{info.get('emoji', '❔')} {rarity}",
            callback_data=f"adm_rarity:{rarity}"
        ))
        if len(row) == 2:
            buttons.append(row)
            row = []
    if row:
        buttons.append(row)
    buttons.append([InlineKeyboardButton(text="❌ Отмена", callback_data="adm_add_card_cancel")])

    await message.reply(
        f"🃏 <b>{escape_html(name)}</b>\n{THICK_LINE}\nШаг 2/3: выберите <b>редкость</b>:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
        parse_mode=ParseMode.HTML,
    )


@router.callback_query(F.data.startswith("adm_rarity:"), AddCard.waiting_rarity)
async def adm_add_card_rarity(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return

    rarity = callback.data.split(":", 1)[1]
    if rarity not in get_rarities():
        await callback.answer("❌ Неверная редкость", show_alert=True)
        return

    await state.update_data(card_rarity=rarity)
    await state.set_state(AddCard.waiting_photo)
    await callback.answer(f"✅ {rarity}")
    try:
        await callback.message.delete()
    except Exception:
        pass

    data = await state.get_data()
    emoji = get_rarity(rarity).get("emoji", "❔")
    await callback.message.answer(
        f"🃏 <b>{escape_html(data.get('card_name', '—'))}</b>\n"
        f"🎨 Редкость: <b>{emoji} {rarity}</b>\n"
        f"{THICK_LINE}\n"
        f"Шаг 3/3: отправьте <b>фото</b> или «-» (без фото).\n\n"
        f"<i>Отмена: /cancel</i>",
        parse_mode=ParseMode.HTML,
    )


@router.message(AddCard.waiting_photo)
async def adm_add_card_photo(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        await state.clear()
        return
    if message.text and message.text.strip().lower() == "/cancel":
        await state.clear()
        await message.reply("❌ Отменено.")
        return

    photo = ""
    if message.photo:
        photo = message.photo[-1].file_id
    elif message.text and message.text.strip() == "-":
        photo = ""
    else:
        await message.reply("❌ Отправьте <b>фото</b> или «-».\nИли /cancel.",
                             parse_mode=ParseMode.HTML)
        return

    data = await state.get_data()
    name = data.get("card_name")
    rarity = data.get("card_rarity", "Обычная")

    cards_db[name] = {"rarity": rarity, "photo": photo}
    save_cards_db()
    await state.clear()

    emoji = (get_rarity(rarity) or {}).get("emoji", "❔")
    await message.reply(
        f"✅ <b>Карта добавлена!</b>\n{THICK_LINE}\n"
        f"🃏 <b>{escape_html(name)}</b>\n"
        f"🎨 <b>{emoji} {rarity}</b>\n"
        f"🖼 Фото: <b>{'✅ Есть' if photo else '❌ Нет'}</b>",
        parse_mode=ParseMode.HTML,
    )


@router.callback_query(F.data == "adm_add_card_cancel")
async def adm_add_card_cancel(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.answer("❌ Отменено")
    try:
        await callback.message.delete()
    except Exception:
        pass


# ============ СПИСОК КАРТ (ПАГИНИРОВАННЫЙ) ============

@router.callback_query(F.data == "adm_list_cards")
async def adm_list_cards(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()
    await show_admin_cards_list(callback.message.chat.id, 0)


async def show_admin_cards_list(chat_id: int, page: int = 0,
                                 message_id: int | None = None) -> None:
    if not cards_db:
        text = f"📋 <b>СПИСОК КАРТ</b>\n{THICK_LINE}\n📭 База карт пуста."
        if message_id:
            try:
                await bot.edit_message_text(text, chat_id=chat_id, message_id=message_id,
                                            parse_mode=ParseMode.HTML)
                return
            except Exception:
                pass
        await bot.send_message(chat_id, text, parse_mode=ParseMode.HTML)
        return

    rarities_order = list(get_rarities().keys())
    rarity_index = {name: i for i, name in enumerate(rarities_order)}

    def sort_key(card_name: str):
        r = get_card_rarity(card_name)
        return (-rarity_index.get(r, 999), card_name)

    all_cards = sorted(cards_db.keys(), key=sort_key)

    total_items = len(all_cards)
    total_pages = max(1, (total_items + LIST_CARDS_PER_PAGE - 1) // LIST_CARDS_PER_PAGE)
    page = max(0, min(page, total_pages - 1))
    start = page * LIST_CARDS_PER_PAGE
    page_items = all_cards[start:start + LIST_CARDS_PER_PAGE]

    buttons = []
    for idx_in_page, card_name in enumerate(page_items):
        rarity = get_card_rarity(card_name)
        info = get_rarity(rarity) or {}
        emoji = info.get("emoji", "❔")
        photo_mark = "🖼" if get_card_photo(card_name) else "·"
        global_idx = start + idx_in_page
        buttons.append([InlineKeyboardButton(
            text=f"{photo_mark} {emoji} {card_name} [{rarity}]",
            callback_data=f"adm_card_view:{page}:{global_idx}",
        )])

    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton(text="◀️", callback_data=f"adm_cards_page:{page - 1}"))
    nav.append(InlineKeyboardButton(text=f"{page + 1}/{total_pages}", callback_data="adm_noop"))
    if page < total_pages - 1:
        nav.append(InlineKeyboardButton(text="▶️", callback_data=f"adm_cards_page:{page + 1}"))
    buttons.append(nav)
    buttons.append([InlineKeyboardButton(text="🔙 Назад", callback_data="adm_cards_menu")])

    text = (
        f"📋 <b>СПИСОК КАРТ ({total_items})</b>\n"
        f"{THICK_LINE}\n"
        f"<i>🖼 — с фото, · — без фото</i>\n"
        f"Нажмите на карту для просмотра:"
    )
    markup = InlineKeyboardMarkup(inline_keyboard=buttons)

    if message_id:
        try:
            await bot.edit_message_text(text, chat_id=chat_id, message_id=message_id,
                                        reply_markup=markup, parse_mode=ParseMode.HTML)
            return
        except Exception:
            pass
    await bot.send_message(chat_id, text, reply_markup=markup, parse_mode=ParseMode.HTML)


@router.callback_query(F.data == "adm_noop")
async def adm_noop(callback: CallbackQuery) -> None:
    await callback.answer()


@router.callback_query(F.data.startswith("adm_cards_page:"))
async def adm_cards_page(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    try:
        page = int(callback.data.split(":", 1)[1])
    except Exception:
        await callback.answer("❌ Ошибка", show_alert=True)
        return
    await callback.answer()
    await show_admin_cards_list(callback.message.chat.id, page,
                                 message_id=callback.message.message_id)


@router.callback_query(F.data.startswith("adm_card_view:"))
async def adm_card_view(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return

    try:
        raw = callback.data[len("adm_card_view:"):]
        page_str, idx_str = raw.split(":")
        page = int(page_str)
        global_idx = int(idx_str)
    except Exception:
        await callback.answer("❌ Ошибка", show_alert=True)
        return

    await callback.answer()

    rarities_order = list(get_rarities().keys())
    rarity_index = {name: i for i, name in enumerate(rarities_order)}

    def sort_key(card_name: str):
        r = get_card_rarity(card_name)
        return (-rarity_index.get(r, 999), card_name)

    all_cards = sorted(cards_db.keys(), key=sort_key)

    if global_idx < 0 or global_idx >= len(all_cards):
        await callback.answer("❌ Карта не найдена", show_alert=True)
        return

    card_name = all_cards[global_idx]
    if card_name not in cards_db:
        await callback.answer("❌ Карта не найдена", show_alert=True)
        return

    rarity = get_card_rarity(card_name)
    info = get_rarity(rarity) or {}
    emoji = info.get("emoji", "❔")
    photo = get_card_photo(card_name)
    price = get_sell_price(rarity)

    total_owned = 0
    owners_count = 0
    for uid, cards in user_cards.items():
        cnt = cards.count(card_name)
        if cnt > 0:
            total_owned += cnt
            owners_count += 1

    caption = (
        f"🃏 <b>{escape_html(card_name)}</b>\n"
        f"{THICK_LINE}\n"
        f"🎨 Редкость: <b>{emoji} {rarity}</b>\n"
        f"🖼 Фото: <b>{'✅ Есть' if photo else '❌ Нет'}</b>\n"
        f"💸 Цена продажи: <b>{price}</b> монет\n"
        f"{THICK_LINE}\n"
        f"👥 У игроков: <b>{total_owned}</b> шт. у <b>{owners_count}</b> игроков"
    )

    markup = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text="✏️ Редактировать карту",
            callback_data=f"adm_ecard:{page}:{card_name}",
        )],
        [InlineKeyboardButton(
            text="🔙 К списку",
            callback_data=f"adm_cards_back:{page}",
        )],
    ])

    if photo:
        try:
            await bot.edit_message_media(
                chat_id=callback.message.chat.id,
                message_id=callback.message.message_id,
                media=InputMediaPhoto(media=photo, caption=caption, parse_mode=ParseMode.HTML),
                reply_markup=markup,
            )
            return
        except Exception:
            try:
                await bot.delete_message(callback.message.chat.id, callback.message.message_id)
            except Exception:
                pass
            try:
                await bot.send_photo(callback.message.chat.id, photo, caption=caption,
                                     reply_markup=markup, parse_mode=ParseMode.HTML)
                return
            except Exception:
                pass

    try:
        await bot.edit_message_text(caption, chat_id=callback.message.chat.id,
                                    message_id=callback.message.message_id,
                                    reply_markup=markup, parse_mode=ParseMode.HTML)
        return
    except Exception:
        pass

    try:
        await bot.delete_message(callback.message.chat.id, callback.message.message_id)
    except Exception:
        pass
    await bot.send_message(callback.message.chat.id, caption,
                           reply_markup=markup, parse_mode=ParseMode.HTML)


@router.callback_query(F.data.startswith("adm_cards_back:"))
async def adm_cards_back(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    try:
        page = int(callback.data.split(":", 1)[1])
    except Exception:
        page = 0
    await callback.answer()
    try:
        await callback.message.delete()
    except Exception:
        pass
    await show_admin_cards_list(callback.message.chat.id, page)


# ============ РЕДАКТОР КАРТ: СЕТКА ============

@router.callback_query(F.data == "adm_edit_cards")
async def adm_edit_cards_start(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()

    if not cards_db:
        await callback.message.answer("📭 База карт пуста.")
        return

    names = sorted(cards_db.keys())
    buttons = []
    row = []
    for name in names:
        rarity = get_card_rarity(name)
        emoji = (get_rarity(rarity) or {}).get("emoji", "❔")
        row.append(InlineKeyboardButton(text=f"{emoji} {name}", callback_data=f"adm_ecard:0:{name}"))
        if len(row) == 2:
            buttons.append(row)
            row = []
    if row:
        buttons.append(row)
    buttons.append([InlineKeyboardButton(text="🔙 Назад", callback_data="adm_cards_menu")])

    text = (
        f"✏️ <b>РЕДАКТОР КАРТ</b>\n{THICK_LINE}\n"
        f"Всего: <b>{len(cards_db)}</b>\n\nВыберите карту:"
    )
    await callback.message.answer(
        text, reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons), parse_mode=ParseMode.HTML,
    )


@router.callback_query(F.data.startswith("adm_ecard:"))
async def adm_ecard_view(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()

    raw = callback.data[len("adm_ecard:"):]
    parts = raw.split(":", 1)
    if len(parts) == 2 and parts[0].isdigit():
        page = int(parts[0])
        name = parts[1]
    else:
        page = 0
        name = raw

    if name not in cards_db:
        await callback.message.answer("❌ Карта не найдена.")
        return

    rarity = get_card_rarity(name)
    info = get_rarity(rarity) or {}
    emoji = info.get("emoji", "❔")
    photo = get_card_photo(name)

    text = (
        f"✏️ <b>РЕДАКТОР КАРТЫ</b>\n{THICK_LINE}\n"
        f"🃏 Название: <b>{escape_html(name)}</b>\n"
        f"🎨 Редкость: <b>{emoji} {rarity}</b>\n"
        f"🖼 Фото: <b>{'✅ Есть' if photo else '❌ Нет'}</b>\n"
        f"{THICK_LINE}\nЧто изменить?"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📝 Название", callback_data=f"adm_ecard_f:{name}:name")],
        [InlineKeyboardButton(text="🎨 Редкость", callback_data=f"adm_ecard_f:{name}:rarity")],
        [InlineKeyboardButton(text="🖼 Фото", callback_data=f"adm_ecard_f:{name}:photo")],
        [InlineKeyboardButton(text="🗑 Удалить карту", callback_data=f"adm_ecard_del:{page}:{name}")],
        [InlineKeyboardButton(text="🔙 К списку карт", callback_data=f"adm_cards_back:{page}")],
    ])
    await callback.message.answer(text, reply_markup=kb, parse_mode=ParseMode.HTML)


@router.callback_query(F.data.startswith("adm_ecard_del:"))
async def adm_ecard_delete(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return

    raw = callback.data[len("adm_ecard_del:"):]
    parts = raw.split(":", 1)
    if len(parts) == 2 and parts[0].isdigit():
        page = int(parts[0])
        name = parts[1]
    else:
        page = 0
        name = raw

    if name in cards_db:
        del cards_db[name]
        save_cards_db()
        await callback.answer(f"✅ «{name}» удалена")
    else:
        await callback.answer("❌ Не найдена")

    try:
        await callback.message.delete()
    except Exception:
        pass
    await show_admin_cards_list(callback.message.chat.id, page)


@router.callback_query(F.data.startswith("adm_ecard_f:"))
async def adm_ecard_field(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()

    raw = callback.data.split(":", 2)
    name = raw[1]
    field = raw[2]

    if name not in cards_db:
        await callback.message.answer("❌ Карта не найдена.")
        return

    await state.update_data(edit_card_name=name, edit_card_field=field)
    await state.set_state(EditCard.waiting_field_value)

    if field == "name":
        hint = "Введите <b>новое название</b>:"
    elif field == "rarity":
        options = ", ".join(get_rarities().keys())
        hint = f"Введите <b>новую редкость</b>.\nДоступно: {options}"
    elif field == "photo":
        hint = "Отправьте <b>фото</b> или File ID, или «-» чтобы удалить."
    else:
        hint = "Введите новое значение:"

    await callback.message.answer(
        f"✏️ <b>Редактирование карты</b>\n{THICK_LINE}\n{hint}\n\n<i>Отмена: /cancel</i>",
        parse_mode=ParseMode.HTML,
    )


@router.message(EditCard.waiting_field_value)
async def adm_ecard_save(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        await state.clear()
        return
    if message.text and message.text.strip().lower() == "/cancel":
        await state.clear()
        await message.reply("❌ Отменено.")
        return

    data = await state.get_data()
    name = data.get("edit_card_name")
    field = data.get("edit_card_field")

    if name not in cards_db:
        await state.clear()
        await message.reply("❌ Карта исчезла.")
        return

    if field == "name":
        if not message.text:
            await message.reply("❌ Введите название текстом.")
            return
        new_name = message.text.strip()
        if new_name in cards_db and new_name != name:
            await message.reply("❌ Карта с таким названием уже есть.")
            return
        cards_db[new_name] = cards_db.pop(name)
        save_cards_db()
        await state.clear()
        await message.reply(
            f"✅ Переименовано: <b>{escape_html(name)}</b> → <b>{escape_html(new_name)}</b>",
            parse_mode=ParseMode.HTML,
        )
        return

    if field == "rarity":
        if not message.text:
            await message.reply("❌ Введите редкость.")
            return
        new_rarity = message.text.strip()
        if new_rarity not in get_rarities():
            await message.reply(f"❌ Неверно. Доступно: {', '.join(get_rarities().keys())}")
            return
        cards_db[name]["rarity"] = new_rarity
        save_cards_db()
        await state.clear()
        await message.reply(
            f"✅ Редкость «{escape_html(name)}» → <b>{new_rarity}</b>",
            parse_mode=ParseMode.HTML,
        )
        return

    if field == "photo":
        photo = ""
        if message.photo:
            photo = message.photo[-1].file_id
        elif message.text:
            txt = message.text.strip()
            photo = "" if txt == "-" else txt
        else:
            await message.reply("❌ Отправьте фото, File ID или «-».")
            return
        cards_db[name]["photo"] = photo
        save_cards_db()
        await state.clear()
        status = "обновлено" if photo else "удалено"
        await message.reply(f"✅ Фото «{escape_html(name)}» {status}.",
                             parse_mode=ParseMode.HTML)
        return


# ============ НАСТРОЙКИ ============

@router.callback_query(F.data == "adm_settings_menu")
async def adm_settings_menu(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()

    cd = get_cooldown()
    rarities = get_rarities()
    chances_sum = sum(float(r.get("chance", 0)) for r in rarities.values())

    text = (
        f"⚙️ <b>НАСТРОЙКИ</b>\n{THICK_LINE}\n"
        f"⏱ Кулдаун: <b>{format_time(cd)}</b> ({cd} сек)\n"
        f"🎨 Редкостей: <b>{len(rarities)}</b>\n"
        f"🎲 Сумма шансов: <b>{chances_sum:.2f}%</b>\n"
        f"{THICK_LINE}\nВыберите раздел:"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⏱ Кулдаун", callback_data="adm_set_cooldown")],
        [InlineKeyboardButton(text="🎨 Редкости", callback_data="adm_set_rarities")],
        [InlineKeyboardButton(text="💰 Цены продажи", callback_data="adm_set_sell_prices")],
        [InlineKeyboardButton(text="📝 Тексты", callback_data="adm_set_texts")],
        [InlineKeyboardButton(text="♻️ Сбросить всё к дефолту", callback_data="adm_set_reset")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="adm_back")],
    ])
    await callback.message.answer(text, reply_markup=kb, parse_mode=ParseMode.HTML)


# ============ КУЛДАУН ============

@router.callback_query(F.data == "adm_set_cooldown")
async def adm_set_cooldown(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()

    await state.set_state(SettingsEdit.waiting_value)
    await state.update_data(setting_key="cooldown")

    cd = get_cooldown()
    await callback.message.answer(
        f"⏱ <b>Кулдаун получения карточки</b>\n{THICK_LINE}\n"
        f"Сейчас: <b>{cd}</b> сек ({format_time(cd)})\n\n"
        f"Введите новое значение в <b>секундах</b>:\n\n<i>Отмена: /cancel</i>",
        parse_mode=ParseMode.HTML,
    )


# ============ РЕДКОСТИ ============

@router.callback_query(F.data == "adm_set_rarities")
async def adm_set_rarities(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()
    await show_rarities_menu(callback.message.chat.id,
                              message_id=callback.message.message_id)


async def show_rarities_menu(chat_id: int, message_id: int | None = None) -> None:
    rarities = get_rarities()
    total = sum(float(r.get("chance", 0)) for r in rarities.values())

    lines = []
    for name, info in rarities.items():
        emoji = info.get("emoji", "❔")
        chance = info.get("chance", 0)
        exp = info.get("exp", [0, 0])
        coins = info.get("coins", [0, 0])
        lines.append(
            f"{emoji} <b>{name}</b> — {chance}%\n"
            f"   💎 {exp[0]}–{exp[1]} | 💸 {coins[0]}–{coins[1]}"
        )

    text = (
        f"🎨 <b>РЕДКОСТИ</b>\n{THICK_LINE}\n"
        + "\n".join(lines) +
        f"\n{THICK_LINE}\n"
        f"📊 Сумма шансов: <b>{total:.2f}%</b>\n"
        f"Выберите действие:"
    )

    buttons = []
    for name in rarities.keys():
        buttons.append([InlineKeyboardButton(text=f"✏️ {name}", callback_data=f"adm_rr:{name}")])
    buttons.append([InlineKeyboardButton(text="➕ Добавить редкость", callback_data="adm_rr_add")])
    buttons.append([InlineKeyboardButton(text="🔙 Назад", callback_data="adm_settings_menu")])

    markup = InlineKeyboardMarkup(inline_keyboard=buttons)

    if message_id:
        try:
            await bot.edit_message_text(text, chat_id=chat_id, message_id=message_id,
                                        reply_markup=markup, parse_mode=ParseMode.HTML)
            return
        except Exception:
            pass
    await bot.send_message(chat_id, text, reply_markup=markup, parse_mode=ParseMode.HTML)


@router.callback_query(F.data.startswith("adm_rr:") & ~F.data.startswith("adm_rr_add"))
async def adm_rr_view(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()

    name = callback.data.split(":", 1)[1]
    rarities = get_rarities()
    if name not in rarities:
        await callback.message.answer("❌ Редкость не найдена.")
        return

    info = rarities[name]
    emoji = info.get("emoji", "❔")
    chance = info.get("chance", 0)
    exp = info.get("exp", [0, 0])
    coins = info.get("coins", [0, 0])
    cards_count = sum(1 for d in cards_db.values() if d.get("rarity") == name)

    text = (
        f"🎨 <b>{emoji} {name}</b>\n{THICK_LINE}\n"
        f"🎲 Шанс: <b>{chance}%</b>\n"
        f"💎 Опыт: <b>{exp[0]}–{exp[1]}</b>\n"
        f"💸 Монеты: <b>{coins[0]}–{coins[1]}</b>\n"
        f"🃏 Карт с этой редкостью: <b>{cards_count}</b>\n"
        f"{THICK_LINE}\nЧто изменить?"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🎭 Эмодзи", callback_data=f"adm_rr_f:{name}:emoji")],
        [InlineKeyboardButton(text="🎲 Шанс", callback_data=f"adm_rr_f:{name}:chance")],
        [InlineKeyboardButton(text="💎 Опыт (мин-макс)", callback_data=f"adm_rr_f:{name}:exp")],
        [InlineKeyboardButton(text="💸 Монеты (мин-макс)", callback_data=f"adm_rr_f:{name}:coins")],
        [InlineKeyboardButton(text="🗑 Удалить редкость", callback_data=f"adm_rr_del:{name}")],
        [InlineKeyboardButton(text="🔙 К списку", callback_data="adm_set_rarities")],
    ])
    await callback.message.answer(text, reply_markup=kb, parse_mode=ParseMode.HTML)


@router.callback_query(F.data.startswith("adm_rr_f:"))
async def adm_rr_field(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()

    raw = callback.data.split(":", 2)
    name = raw[1]
    field = raw[2]

    if name not in get_rarities():
        await callback.message.answer("❌ Редкость не найдена.")
        return

    await state.set_state(SettingsEdit.waiting_value)
    await state.update_data(setting_key=f"rr:{name}:{field}")

    info = get_rarities()[name]
    if field == "emoji":
        prompt = f"Текущий: <b>{info.get('emoji', '❔')}</b>\n\nВведите новый эмодзи:"
    elif field == "chance":
        prompt = f"Текущий: <b>{info.get('chance', 0)}%</b>\n\nВведите новый шанс (0–100):"
    elif field == "exp":
        cur = info.get("exp", [0, 0])
        prompt = f"Текущий: <b>{cur[0]}–{cur[1]}</b>\n\nВведите <b>два числа</b>: <code>мин макс</code>"
    elif field == "coins":
        cur = info.get("coins", [0, 0])
        prompt = f"Текущий: <b>{cur[0]}–{cur[1]}</b>\n\nВведите <b>два числа</b>: <code>мин макс</code>"
    else:
        await callback.message.answer("❌ Неизвестное поле.")
        return

    await callback.message.answer(
        f"🎨 <b>{escape_html(name)}</b>\n{THICK_LINE}\n"
        f"{prompt}\n\n<i>Отмена: /cancel</i>",
        parse_mode=ParseMode.HTML,
    )


@router.callback_query(F.data.startswith("adm_rr_del:"))
async def adm_rr_delete(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return

    name = callback.data.split(":", 1)[1]
    rarities = get_rarities()
    if name not in rarities:
        await callback.answer("❌ Не найдена")
        return

    if len(rarities) <= 1:
        await callback.answer("❌ Нельзя удалить последнюю редкость!", show_alert=True)
        return

    cards_with = [n for n, d in cards_db.items() if d.get("rarity") == name]
    if cards_with:
        await callback.answer(
            f"❌ Сначала переназначь {len(cards_with)} карт(ы) на другую редкость",
            show_alert=True,
        )
        return

    del rarities[name]
    settings["rarities"] = rarities
    save_settings()
    await callback.answer(f"✅ «{name}» удалена")
    await show_rarities_menu(callback.message.chat.id,
                              message_id=callback.message.message_id)


# ============ ДОБАВЛЕНИЕ РЕДКОСТИ ============

@router.callback_query(F.data == "adm_rr_add")
async def adm_rr_add_start(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()

    await state.set_state(AddRarity.waiting_name)
    await callback.message.answer(
        f"➕ <b>Добавление редкости</b>\n{THICK_LINE}\n"
        f"Шаг 1/5: введите <b>название</b> редкости.\n"
        f"<i>Например: «Божественная», «Проклятая»</i>\n\n"
        f"<i>Отмена: /cancel</i>",
        parse_mode=ParseMode.HTML,
    )


@router.message(AddRarity.waiting_name)
async def adm_rr_add_name(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        await state.clear()
        return
    if message.text and message.text.strip().lower() == "/cancel":
        await state.clear()
        await message.reply("❌ Отменено.")
        return
    if not message.text:
        await message.reply("❌ Введите название текстом.")
        return

    name = message.text.strip()
    if name in get_rarities():
        await message.reply(f"❌ Редкость «{escape_html(name)}» уже есть. Введите другое название:")
        return

    await state.update_data(rr_name=name)
    await state.set_state(AddRarity.waiting_emoji)
    await message.reply(
        f"🎨 <b>{escape_html(name)}</b>\n{THICK_LINE}\n"
        f"Шаг 2/5: отправьте <b>эмодзи</b>.\n"
        f"<i>Например: ✨, 💠, 🌟</i>\n\n<i>/cancel</i>",
        parse_mode=ParseMode.HTML,
    )


@router.message(AddRarity.waiting_emoji)
async def adm_rr_add_emoji(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        await state.clear()
        return
    if message.text and message.text.strip().lower() == "/cancel":
        await state.clear()
        await message.reply("❌ Отменено.")
        return
    if not message.text:
        await message.reply("❌ Отправьте эмодзи текстом.")
        return

    emoji = message.text.strip()
    await state.update_data(rr_emoji=emoji)
    await state.set_state(AddRarity.waiting_chance)
    data = await state.get_data()
    await message.reply(
        f"🎨 <b>{escape_html(data.get('rr_name', '—'))}</b> {emoji}\n"
        f"{THICK_LINE}\n"
        f"Шаг 3/5: введите <b>шанс</b> (в процентах, 0–100).\n"
        f"<i>Например: 0.5 или 5</i>\n\n<i>/cancel</i>",
        parse_mode=ParseMode.HTML,
    )


@router.message(AddRarity.waiting_chance)
async def adm_rr_add_chance(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        await state.clear()
        return
    if message.text and message.text.strip().lower() == "/cancel":
        await state.clear()
        await message.reply("❌ Отменено.")
        return
    try:
        chance = float((message.text or "").strip().replace(",", "."))
        if chance < 0 or chance > 100:
            raise ValueError
    except ValueError:
        await message.reply("❌ Введите число от 0 до 100.")
        return

    await state.update_data(rr_chance=chance)
    await state.set_state(AddRarity.waiting_exp)
    await message.reply(
        f"💎 Шаг 4/5: введите <b>награду опыта</b>: <code>мин макс</code>\n"
        f"<i>Например: 100 500</i>\n\n<i>/cancel</i>",
        parse_mode=ParseMode.HTML,
    )


@router.message(AddRarity.waiting_exp)
async def adm_rr_add_exp(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        await state.clear()
        return
    if message.text and message.text.strip().lower() == "/cancel":
        await state.clear()
        await message.reply("❌ Отменено.")
        return

    parts = (message.text or "").strip().split()
    if len(parts) != 2:
        await message.reply("❌ Введите два числа через пробел: мин макс")
        return
    try:
        vmin, vmax = int(parts[0]), int(parts[1])
        if vmin < 0 or vmax < vmin:
            raise ValueError
    except ValueError:
        await message.reply("❌ Некорректные числа (мин ≤ макс, оба ≥ 0).")
        return

    await state.update_data(rr_exp=[vmin, vmax])
    await state.set_state(AddRarity.waiting_coins)
    await message.reply(
        f"💸 Шаг 5/5: введите <b>награду монет</b>: <code>мин макс</code>\n"
        f"<i>Например: 200 1000</i>\n\n<i>/cancel</i>",
        parse_mode=ParseMode.HTML,
    )


@router.message(AddRarity.waiting_coins)
async def adm_rr_add_coins(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        await state.clear()
        return
    if message.text and message.text.strip().lower() == "/cancel":
        await state.clear()
        await message.reply("❌ Отменено.")
        return

    parts = (message.text or "").strip().split()
    if len(parts) != 2:
        await message.reply("❌ Введите два числа через пробел: мин макс")
        return
    try:
        vmin, vmax = int(parts[0]), int(parts[1])
        if vmin < 0 or vmax < vmin:
            raise ValueError
    except ValueError:
        await message.reply("❌ Некорректные числа (мин ≤ макс, оба ≥ 0).")
        return

    data = await state.get_data()
    await state.clear()

    name = data.get("rr_name")
    emoji = data.get("rr_emoji", "❔")
    chance = data.get("rr_chance", 0)
    exp = data.get("rr_exp", [0, 0])

    rarities = get_rarities()
    rarities[name] = {
        "emoji": emoji,
        "chance": chance,
        "exp": exp,
        "coins": [vmin, vmax],
    }
    settings["rarities"] = rarities
    settings.setdefault("sell_prices", {})[name] = 10
    save_settings()

    await message.reply(
        f"✅ <b>Редкость добавлена!</b>\n{THICK_LINE}\n"
        f"🎨 {emoji} <b>{escape_html(name)}</b>\n"
        f"🎲 Шанс: <b>{chance}%</b>\n"
        f"💎 Опыт: <b>{exp[0]}–{exp[1]}</b>\n"
        f"💸 Монеты: <b>{vmin}–{vmax}</b>\n"
        f"{THICK_LINE}\n"
        f"Теперь можно добавлять карты с этой редкостью.",
        parse_mode=ParseMode.HTML,
    )
    
    
# ============ ЦЕНЫ ПРОДАЖИ ============

@router.callback_query(F.data == "adm_set_sell_prices")
async def adm_set_sell_prices(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()

    rarities = get_rarities()
    prices = settings.get("sell_prices", {})

    lines = []
    for name, info in rarities.items():
        emoji = info.get("emoji", "❔")
        price = int(prices.get(name, 0))
        lines.append(f"{emoji} <b>{name}</b> — <b>{price}💸</b>")

    text = (
        f"💰 <b>ЦЕНЫ ПРОДАЖИ</b>\n{THICK_LINE}\n"
        + "\n".join(lines) +
        f"\n{THICK_LINE}\n"
        f"<i>Цена за 1 карту данной редкости.</i>"
    )

    buttons = []
    for name in rarities.keys():
        emoji = rarities[name].get("emoji", "❔")
        price = int(prices.get(name, 0))
        buttons.append([InlineKeyboardButton(
            text=f"{emoji} {name} — {price}💸",
            callback_data=f"adm_sell:{name}",
        )])
    buttons.append([InlineKeyboardButton(text="🔙 Назад", callback_data="adm_settings_menu")])

    await callback.message.answer(
        text,
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
        parse_mode=ParseMode.HTML,
    )


@router.callback_query(F.data.startswith("adm_sell:"))
async def adm_sell_edit(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()

    rarity = callback.data.split(":", 1)[1]
    if rarity not in get_rarities():
        await callback.message.answer("❌ Редкость не найдена.")
        return

    await state.set_state(SettingsEdit.waiting_value)
    await state.update_data(setting_key=f"sell:{rarity}")

    current = int(settings.get("sell_prices", {}).get(rarity, 0))
    await callback.message.answer(
        f"💰 <b>{rarity}</b>\n{THICK_LINE}\n"
        f"Сейчас: <b>{current}💸</b>\n\n"
        f"Введите новую цену (≥0):\n\n"
        f"<i>0 — продажа отключена</i>\n<i>Отмена: /cancel</i>",
        parse_mode=ParseMode.HTML,
    )


# ============ ТЕКСТЫ ============

TEXT_KEYS = {
    "start": "Приветствие /start",
    "start_group": "Приветствие в группе",
    "help": "Справка /help",
    "card_caption": "Подпись карты",
    "card_quote": "Блок наград",
    "card_dup": "Текст при дубликате",
    "card_cooldown": "Текст кулдауна",
    "next_card": "Строка «до следующей»",
    "wrong_user": "Защита от чужих нажатий",
    "profile_header": "Заголовок профиля",
    "profile_body": "Тело профиля",
    "profile_vip": "Строка VIP в профиле",
}


@router.callback_query(F.data == "adm_set_texts")
async def adm_set_texts(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()

    buttons = []
    for key, label in TEXT_KEYS.items():
        current = get_text(key)
        preview = current[:25] + ("…" if len(current) > 25 else "")
        buttons.append([InlineKeyboardButton(
            text=f"✏️ {label}: «{preview}»",
            callback_data=f"adm_text:{key}",
        )])
    buttons.append([InlineKeyboardButton(text="🔙 Назад", callback_data="adm_settings_menu")])

    text = (
        f"📝 <b>ТЕКСТЫ</b>\n{THICK_LINE}\n"
        f"<b>Плейсхолдеры:</b>\n"
        f"• card_caption: <code>{{name}}</code>, <code>{{card}}</code>\n"
        f"• card_quote: <code>{{emoji}}</code>, <code>{{rarity}}</code>, "
        f"<code>{{collection}}</code>, <code>{{total}}</code>, <code>{{exp}}</code>, <code>{{coins}}</code>\n"
        f"• card_cooldown: <code>{{name}}</code>, <code>{{time}}</code>\n"
        f"• next_card: <code>{{time}}</code>\n"
        f"• profile_body: <code>{{uid}}</code>, <code>{{name}}</code>, <code>{{vip}}</code>, "
        f"<code>{{cards}}</code>, <code>{{total}}</code>, <code>{{exp}}</code>, <code>{{coins}}</code>\n"
        f"{THICK_LINE}\n"
        f"<i>HTML разрешён. <code>{{...}}</code> — обязательны.</i>"
    )
    await callback.message.answer(
        text,
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
        parse_mode=ParseMode.HTML,
    )


@router.callback_query(F.data.startswith("adm_text:"))
async def adm_text_value(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()

    key = callback.data.split(":", 1)[1]
    if key not in TEXT_KEYS:
        await callback.message.answer("❌ Неверный ключ.")
        return

    await state.set_state(SettingsEdit.waiting_value)
    await state.update_data(setting_key=f"text:{key}")

    current = get_text(key)
    await callback.message.answer(
        f"📝 <b>Редактирование: {escape_html(TEXT_KEYS[key])}</b>\n{THICK_LINE}\n"
        f"<b>Текущий:</b>\n<pre>{escape_html(current)}</pre>\n{THICK_LINE}\n"
        f"Введите новый текст:\n\n<i>/cancel</i>",
        parse_mode=ParseMode.HTML,
    )


# ============ СБРОС НАСТРОЕК ============

@router.callback_query(F.data == "adm_set_reset")
async def adm_set_reset(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Да, сбросить", callback_data="adm_set_reset_confirm")],
        [InlineKeyboardButton(text="❌ Отмена", callback_data="adm_settings_menu")],
    ])
    await callback.message.answer(
        f"⚠️ <b>Сброс всех настроек</b>\n\n"
        f"Кулдаун, редкости, награды, тексты вернутся к дефолтным.\n"
        f"<b>Карты не тронуты.</b>",
        reply_markup=kb, parse_mode=ParseMode.HTML,
    )


@router.callback_query(F.data == "adm_set_reset_confirm")
async def adm_set_reset_confirm(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return

    global settings
    settings = _default_settings()
    save_settings()
    await callback.answer("✅ Сброшено")
    await adm_settings_menu(callback)


# ============ ПРИЁМ ЗНАЧЕНИЙ ============

@router.message(SettingsEdit.waiting_value)
async def settings_value_input(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        await state.clear()
        return
    if message.text and message.text.strip().lower() == "/cancel":
        await state.clear()
        await message.reply("❌ Отменено.")
        return
    if not message.text:
        await message.reply("❌ Введите текстом.")
        return

    data = await state.get_data()
    key = data.get("setting_key", "")
    text = message.text.strip()

    # Кулдаун
    if key == "cooldown":
        try:
            val = int(text)
            if val < 0:
                raise ValueError
            settings["cooldown"] = val
            save_settings()
            await state.clear()
            await message.reply(f"✅ Кулдаун → <b>{val}</b> сек ({format_time(val)})",
                                 parse_mode=ParseMode.HTML)
        except ValueError:
            await message.reply("❌ Введите число секунд (≥0).")
        return

    # VIP-настройки
    if key.startswith("vip:"):
        field = key.split(":", 1)[1]

        if field in ("price", "days", "cooldown"):
            try:
                val = int(text)
                if val < 1:
                    raise ValueError
            except ValueError:
                await message.reply("❌ Введите целое число ≥1.")
                return

            if field == "price":
                settings["vip_price"] = val
                label = f"💰 Цена VIP → <b>{val} ⭐</b>"
            elif field == "days":
                settings["vip_duration_days"] = val
                label = f"📅 Длительность VIP → <b>{val} дн.</b>"
            else:
                settings["vip_cooldown"] = val
                label = f"⏱ Кулдаун VIP → <b>{val}</b> сек ({format_time(val)})"
            save_settings()
            await state.clear()
            await message.reply(f"✅ {label}", parse_mode=ParseMode.HTML)
            return

        if field in ("exp_mult", "coins_mult"):
            try:
                val = float(text.replace(",", "."))
                if val <= 0:
                    raise ValueError
            except ValueError:
                await message.reply("❌ Введите число > 0.")
                return

            if field == "exp_mult":
                settings["vip_exp_mult"] = val
                label = f"💎 Множитель опыта → <b>×{val}</b>"
            else:
                settings["vip_coins_mult"] = val
                label = f"💸 Множитель монет → <b>×{val}</b>"
            save_settings()
            await state.clear()
            await message.reply(f"✅ {label}", parse_mode=ParseMode.HTML)
            return

        await state.clear()
        await message.reply("❌ Неизвестное поле.")
        return

    # Редкости
    if key.startswith("rr:"):
        parts = key.split(":", 2)
        if len(parts) < 3:
            await state.clear()
            await message.reply("❌ Ошибка сессии.")
            return
        _, name, field = parts
        rarities = get_rarities()
        if name not in rarities:
            await state.clear()
            await message.reply("❌ Редкость исчезла.")
            return

        if field == "emoji":
            rarities[name]["emoji"] = text
            save_settings()
            await state.clear()
            await message.reply(f"✅ Эмодзи «{escape_html(name)}» → <b>{text}</b>",
                                 parse_mode=ParseMode.HTML)
            return

        if field == "chance":
            try:
                val = float(text.replace(",", "."))
                if val < 0 or val > 100:
                    raise ValueError
                rarities[name]["chance"] = val
                save_settings()
                await state.clear()
                await message.reply(f"✅ Шанс «{escape_html(name)}» → <b>{val}%</b>",
                                     parse_mode=ParseMode.HTML)
            except ValueError:
                await message.reply("❌ Введите число 0–100.")
            return

        if field in ("exp", "coins"):
            parts2 = text.split()
            if len(parts2) != 2:
                await message.reply("❌ Введите два числа: мин макс")
                return
            try:
                vmin, vmax = int(parts2[0]), int(parts2[1])
                if vmin < 0 or vmax < vmin:
                    raise ValueError
            except ValueError:
                await message.reply("❌ Некорректные числа (мин ≤ макс, оба ≥ 0).")
                return
            rarities[name][field] = [vmin, vmax]
            save_settings()
            await state.clear()
            label = "💎 Опыт" if field == "exp" else "💸 Монеты"
            await message.reply(f"✅ {escape_html(name)} {label} → <b>{vmin}–{vmax}</b>",
                                 parse_mode=ParseMode.HTML)
            return

        await state.clear()
        await message.reply("❌ Неизвестное поле.")
        return

    # Цена продажи
    if key.startswith("sell:"):
        rarity = key.split(":", 1)[1]
        try:
            val = int(text)
            if val < 0:
                raise ValueError
            settings.setdefault("sell_prices", {})[rarity] = val
            save_settings()
            await state.clear()
            await message.reply(f"✅ Цена «{rarity}» → <b>{val}💸</b>",
                                 parse_mode=ParseMode.HTML)
        except ValueError:
            await message.reply("❌ Введите целое число ≥0.")
        return

    # Тексты
    if key.startswith("text:"):
        tkey = key.split(":", 1)[1]
        if tkey not in TEXT_KEYS:
            await state.clear()
            await message.reply("❌ Неизвестный ключ.")
            return
        settings.setdefault("texts", {})[tkey] = text
        save_settings()
        await state.clear()
        await message.reply(f"✅ Текст «{escape_html(TEXT_KEYS[tkey])}» обновлён.",
                             parse_mode=ParseMode.HTML)
        return

    await state.clear()
    await message.reply("❌ Неизвестная настройка.")
    
    
# ============ УПРАВЛЕНИЕ ИГРОКОМ ============

@router.callback_query(F.data == "adm_players_menu")
async def adm_players_menu(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()

    await state.set_state(PlayerManage.waiting_find)
    await callback.message.answer(
        f"👤 <b>УПРАВЛЕНИЕ ИГРОКОМ</b>\n"
        f"{THICK_LINE}\n"
        f"Введите <b>ID</b> или <b>@username</b> игрока:\n\n"
        f"<i>Отмена: /cancel</i>",
        parse_mode=ParseMode.HTML,
    )


@router.message(PlayerManage.waiting_find)
async def adm_find_player(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        await state.clear()
        return
    if message.text and message.text.strip().lower() == "/cancel":
        await state.clear()
        await message.reply("❌ Отменено.")
        return

    raw = (message.text or "").strip()
    target_id = None

    try:
        target_id = int(raw)
    except ValueError:
        target_id = None

    if target_id is None and raw.startswith("@"):
        uname = raw.lstrip("@").lower()
        all_uids = set(user_coins.keys()) | set(user_exp.keys()) | set(user_cards.keys())
        for uid in all_uids:
            try:
                ch = await bot.get_chat(uid)
                if ch.username and ch.username.lower() == uname:
                    target_id = uid
                    break
            except Exception:
                continue

    if target_id is None:
        await message.reply(
            f"❌ Игрок <b>{escape_html(raw)}</b> не найден.\n"
            f"Попробуйте снова (или /cancel):",
            parse_mode=ParseMode.HTML,
        )
        return

    await state.clear()
    await show_player_menu(message.chat.id, target_id)


async def show_player_menu(chat_id: int, target_id: int,
                            message_id: int | None = None) -> None:
    try:
        ch = await bot.get_chat(target_id)
        name = ch.first_name or f"ID {target_id}"
        if ch.username:
            name += f" (@{ch.username})"
    except Exception:
        name = f"ID {target_id}"

    coins = user_coins.get(target_id, 0)
    exp = user_exp.get(target_id, 0)
    cards_count = len(user_cards.get(target_id, []))
    vip_mark = " ⭐" if has_active_vip(target_id) else ""

    cd_last = user_cooldowns.get(target_id)
    if cd_last:
        elapsed = (now_msk() - cd_last).total_seconds()
        cd_need = get_cooldown_for_user(target_id)
        if elapsed < cd_need:
            cd_text = f"⏳ {format_time(cd_need - int(elapsed))}"
        else:
            cd_text = "✅ Готов"
    else:
        cd_text = "✅ Готов"

    bonus_last = user_bonus.get(target_id, {}).get("last_used")
    if bonus_last:
        elapsed = (now_msk() - parse_dt(bonus_last)).total_seconds()
        if elapsed < BONUS_COOLDOWN:
            bonus_text = f"⏳ {format_time(BONUS_COOLDOWN - int(elapsed))}"
        else:
            bonus_text = "✅ Готов"
    else:
        bonus_text = "✅ Готов"

    vip_text = get_vip_expiry_text(target_id) or "❌ Нет"

    text = (
        f"👤 <b>{escape_html(name)}</b>{vip_mark}\n"
        f"{THICK_LINE}\n"
        f"🆔 ID: <code>{target_id}</code>\n"
        f"💸 Монеты: <b>{coins:,}</b>\n"
        f"💎 Опыт: <b>{exp:,}</b>\n"
        f"🃏 Карт: <b>{cards_count}</b>\n"
        f"⭐ VIP: <b>{vip_text}</b>\n"
        f"⏱ Кулдаун карт: <b>{cd_text}</b>\n"
        f"🎁 Кулдаун бонуса: <b>{bonus_text}</b>\n"
        f"{THICK_LINE}\n"
        f"Что сделать?"
    )

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="💸 Монеты", callback_data=f"plr_field:{target_id}:coins"),
         InlineKeyboardButton(text="💎 Опыт", callback_data=f"plr_field:{target_id}:exp")],
        [InlineKeyboardButton(text="🃏 Выдать карту", callback_data=f"plr_give_card:{target_id}"),
         InlineKeyboardButton(text="🗑 Забрать карту", callback_data=f"plr_take_card:{target_id}")],
        [InlineKeyboardButton(text="⭐ VIP", callback_data=f"plr_vip:{target_id}"),
         InlineKeyboardButton(text="📦 Очистить инвентарь", callback_data=f"plr_clear_inv:{target_id}")],
        [InlineKeyboardButton(text="🔄 Сброс КД карт", callback_data=f"plr_reset_cd:{target_id}"),
         InlineKeyboardButton(text="🎁 Сброс КД бонуса", callback_data=f"plr_reset_bonus:{target_id}")],
        [InlineKeyboardButton(text="🧹 Очистить игрока", callback_data=f"plr_wipe:{target_id}")],
        [InlineKeyboardButton(text="🗑 УДАЛИТЬ ВЕЗДЕ", callback_data=f"plr_delete:{target_id}")],
        [InlineKeyboardButton(text="🔙 Закрыть", callback_data="plr_close")],
    ])

    if message_id:
        try:
            await bot.edit_message_text(text, chat_id=chat_id, message_id=message_id,
                                        reply_markup=kb, parse_mode=ParseMode.HTML)
            return
        except Exception:
            pass
    await bot.send_message(chat_id, text, reply_markup=kb, parse_mode=ParseMode.HTML)


@router.callback_query(F.data.startswith("plr_field:"))
async def plr_field(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()

    _, target_str, field = callback.data.split(":")
    target_id = int(target_str)

    await state.set_state(PlayerManage.waiting_value)
    await state.update_data(plr_target=target_id, plr_field=field)

    if field == "coins":
        cur = user_coins.get(target_id, 0)
        label = "💸 Монеты"
    else:
        cur = user_exp.get(target_id, 0)
        label = "💎 Опыт"

    await callback.message.answer(
        f"{label} у игрока <code>{target_id}</code>\n"
        f"{THICK_LINE}\n"
        f"Сейчас: <b>{cur:,}</b>\n\n"
        f"Введите новое значение (≥0):\n\n<i>/cancel</i>",
        parse_mode=ParseMode.HTML,
    )


@router.message(PlayerManage.waiting_value)
async def plr_value_input(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        await state.clear()
        return
    if message.text and message.text.strip().lower() == "/cancel":
        await state.clear()
        await message.reply("❌ Отменено.")
        return

    try:
        val = int((message.text or "").strip())
        if val < 0:
            raise ValueError
    except Exception:
        await message.reply("❌ Введите целое число ≥0.")
        return

    data = await state.get_data()
    target_id = data.get("plr_target")
    field = data.get("plr_field")
    await state.clear()

    if not target_id or not field:
        await message.reply("❌ Сессия истекла.")
        return

    if field == "coins":
        user_coins[target_id] = val
        save_coins()
        label = "💸 Монеты"
    else:
        user_exp[target_id] = val
        save_exp()
        label = "💎 Опыт"

    await message.reply(
        f"✅ {label} игрока <code>{target_id}</code> → <b>{val:,}</b>",
        parse_mode=ParseMode.HTML,
    )


# ============ ВЫДАЧА / ЗАБОР КАРТ ЧЕРЕЗ ИГРОКА ============

@router.callback_query(F.data.startswith("plr_give_card:"))
async def plr_give_card(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()

    target_id = int(callback.data.split(":")[1])
    await state.update_data(plr_target=target_id, plr_card_mode="give")
    await show_player_card_picker(callback.message.chat.id, state, 0,
                                   message_id=callback.message.message_id)


@router.callback_query(F.data.startswith("plr_take_card:"))
async def plr_take_card(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()

    target_id = int(callback.data.split(":")[1])
    if not user_cards.get(target_id):
        await callback.answer("❌ У игрока нет карт", show_alert=True)
        return
    await state.update_data(plr_target=target_id, plr_card_mode="take")
    await show_player_card_picker(callback.message.chat.id, state, 0,
                                   message_id=callback.message.message_id)


async def show_player_card_picker(chat_id: int, state: FSMContext,
                                   page: int = 0,
                                   message_id: int | None = None) -> None:
    data = await state.get_data()
    target_id = data.get("plr_target")
    mode = data.get("plr_card_mode", "give")

    if mode == "give":
        pool = sorted(cards_db.keys())
    else:
        pool = sorted(set(user_cards.get(target_id, [])))

    if not pool:
        await bot.send_message(chat_id, "📭 Нет карт.")
        return

    total = len(pool)
    total_pages = max(1, (total + PLAYER_CARDS_PER_PAGE - 1) // PLAYER_CARDS_PER_PAGE)
    page = max(0, min(page, total_pages - 1))
    start = page * PLAYER_CARDS_PER_PAGE
    page_items = pool[start:start + PLAYER_CARDS_PER_PAGE]

    buttons = []
    for idx_in_page, card_name in enumerate(page_items):
        rarity = get_card_rarity(card_name)
        emoji = (get_rarity(rarity) or {}).get("emoji", "❔")
        global_idx = start + idx_in_page
        buttons.append([InlineKeyboardButton(
            text=f"{emoji} {card_name} [{rarity}]",
            callback_data=f"plr_pick_card:{global_idx}",
        )])

    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton(text="◀️", callback_data=f"plr_card_page:{page - 1}"))
    nav.append(InlineKeyboardButton(text=f"{page + 1}/{total_pages}", callback_data="plr_noop"))
    if page < total_pages - 1:
        nav.append(InlineKeyboardButton(text="▶️", callback_data=f"plr_card_page:{page + 1}"))
    buttons.append(nav)

    buttons.append([InlineKeyboardButton(text="🔙 К игроку", callback_data=f"plr_back:{target_id}")])

    title = "🃏 Выдать карту" if mode == "give" else "🗑 Забрать карту"
    text = (
        f"{title}\n{THICK_LINE}\n"
        f"Игрок: <code>{target_id}</code>\n"
        f"Карт: <b>{total}</b>"
    )
    markup = InlineKeyboardMarkup(inline_keyboard=buttons)

    if message_id:
        try:
            await bot.edit_message_text(text, chat_id=chat_id, message_id=message_id,
                                        reply_markup=markup, parse_mode=ParseMode.HTML)
            return
        except Exception:
            pass
    await bot.send_message(chat_id, text, reply_markup=markup, parse_mode=ParseMode.HTML)


@router.callback_query(F.data == "plr_noop")
async def plr_noop(callback: CallbackQuery) -> None:
    await callback.answer()


@router.callback_query(F.data.startswith("plr_card_page:"))
async def plr_card_page(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    page = int(callback.data.split(":")[1])
    await callback.answer()
    await show_player_card_picker(callback.message.chat.id, state, page,
                                   message_id=callback.message.message_id)


@router.callback_query(F.data.startswith("plr_pick_card:"))
async def plr_pick_card(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return

    global_idx = int(callback.data.split(":")[1])
    data = await state.get_data()
    target_id = data.get("plr_target")
    mode = data.get("plr_card_mode", "give")

    if mode == "give":
        pool = sorted(cards_db.keys())
        if global_idx < 0 or global_idx >= len(pool):
            await callback.answer("❌ Не найдено", show_alert=True)
            return
        card_name = pool[global_idx]
        user_cards.setdefault(target_id, []).append(card_name)
        save_user_cards()
        await callback.answer(f"✅ Выдана: {card_name}", show_alert=True)
    else:
        pool = sorted(set(user_cards.get(target_id, [])))
        if global_idx < 0 or global_idx >= len(pool):
            await callback.answer("❌ Не найдено", show_alert=True)
            return
        card_name = pool[global_idx]
        if card_name in user_cards.get(target_id, []):
            user_cards[target_id].remove(card_name)
            save_user_cards()
            await callback.answer(f"🗑 Забрана: {card_name}", show_alert=True)
        else:
            await callback.answer("❌ Уже нет", show_alert=True)
            return

    await show_player_card_picker(callback.message.chat.id, state, 0,
                                   message_id=callback.message.message_id)


@router.callback_query(F.data.startswith("plr_back:"))
async def plr_back(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    target_id = int(callback.data.split(":")[1])
    await callback.answer()
    try:
        await callback.message.delete()
    except Exception:
        pass
    await show_player_menu(callback.message.chat.id, target_id)


# ============ VIP / ОЧИСТКА / СБРОС / УДАЛЕНИЕ ============

@router.callback_query(F.data.startswith("plr_vip:"))
async def plr_vip(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()
    target_id = int(callback.data.split(":")[1])
    has = has_active_vip(target_id)
    if has:
        user_vip.pop(target_id, None)
        user_vip_promos.pop(target_id, None)
        save_vip()
        save_vip_promos()
        await callback.answer("❌ VIP забран", show_alert=True)
    else:
        user_vip_promos[target_id] = {"expires_at": now_msk() + timedelta(days=30)}
        save_vip_promos()
        await callback.answer("⭐ VIP выдан на 30 дней", show_alert=True)
    await show_player_menu(callback.message.chat.id, target_id,
                            message_id=callback.message.message_id)


@router.callback_query(F.data.startswith("plr_clear_inv:"))
async def plr_clear_inv(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()
    target_id = int(callback.data.split(":")[1])
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Да, очистить",
                                callback_data=f"plr_clear_inv_confirm:{target_id}")],
        [InlineKeyboardButton(text="❌ Отмена", callback_data=f"plr_back:{target_id}")],
    ])
    await callback.message.answer(
        f"⚠️ Очистить инвентарь игрока <code>{target_id}</code>?\n"
        f"Карт: {len(user_cards.get(target_id, []))}",
        reply_markup=kb, parse_mode=ParseMode.HTML,
    )


@router.callback_query(F.data.startswith("plr_clear_inv_confirm:"))
async def plr_clear_inv_confirm(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    target_id = int(callback.data.split(":")[1])
    count = len(user_cards.get(target_id, []))
    user_cards[target_id] = []
    save_user_cards()
    await callback.answer(f"✅ Очищено {count} карт", show_alert=True)
    try:
        await callback.message.delete()
    except Exception:
        pass
    await show_player_menu(callback.message.chat.id, target_id)


@router.callback_query(F.data.startswith("plr_reset_cd:"))
async def plr_reset_cd(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    target_id = int(callback.data.split(":")[1])
    user_cooldowns.pop(target_id, None)
    save_user_cooldowns()
    await callback.answer("✅ Кулдаун карт сброшен", show_alert=True)
    await show_player_menu(callback.message.chat.id, target_id,
                            message_id=callback.message.message_id)


@router.callback_query(F.data.startswith("plr_reset_bonus:"))
async def plr_reset_bonus(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    target_id = int(callback.data.split(":")[1])
    if target_id in user_bonus:
        user_bonus.pop(target_id, None)
        save_bonus()
    await callback.answer("✅ Кулдаун бонуса сброшен", show_alert=True)
    await show_player_menu(callback.message.chat.id, target_id,
                            message_id=callback.message.message_id)


@router.callback_query(F.data.startswith("plr_wipe:"))
async def plr_wipe(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    target_id = int(callback.data.split(":")[1])
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Да, очистить",
                                callback_data=f"plr_wipe_confirm:{target_id}")],
        [InlineKeyboardButton(text="❌ Отмена", callback_data=f"plr_back:{target_id}")],
    ])
    await callback.message.answer(
        f"⚠️ <b>Очистить игрока <code>{target_id}</code>?</b>\n"
        f"{THICK_LINE}\n"
        f"Будут сброшены: монеты, опыт, карты, VIP, кулдауны.\n"
        f"<b>Необратимо!</b>",
        reply_markup=kb, parse_mode=ParseMode.HTML,
    )


@router.callback_query(F.data.startswith("plr_wipe_confirm:"))
async def plr_wipe_confirm(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    target_id = int(callback.data.split(":")[1])
    user_coins.pop(target_id, None)
    user_exp.pop(target_id, None)
    user_cards.pop(target_id, None)
    user_vip.pop(target_id, None)
    user_vip_promos.pop(target_id, None)
    user_cooldowns.pop(target_id, None)
    user_bonus.pop(target_id, None)
    save_coins()
    save_exp()
    save_user_cards()
    save_vip()
    save_vip_promos()
    save_user_cooldowns()
    save_bonus()
    await callback.answer("✅ Игрок очищен", show_alert=True)
    try:
        await callback.message.delete()
    except Exception:
        pass
    await show_player_menu(callback.message.chat.id, target_id)


@router.callback_query(F.data.startswith("plr_delete:"))
async def plr_delete(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    target_id = int(callback.data.split(":")[1])
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ ДА, УДАЛИТЬ ВЕЗДЕ",
                                callback_data=f"plr_delete_confirm:{target_id}")],
        [InlineKeyboardButton(text="❌ Отмена", callback_data=f"plr_back:{target_id}")],
    ])
    await callback.message.answer(
        f"⚠️ <b>ПОЛНОЕ УДАЛЕНИЕ <code>{target_id}</code></b>\n"
        f"{THICK_LINE}\n"
        f"Удалятся ВСЕ данные игрока.\n"
        f"<b>Необратимо!</b>",
        reply_markup=kb, parse_mode=ParseMode.HTML,
    )


@router.callback_query(F.data.startswith("plr_delete_confirm:"))
async def plr_delete_confirm(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    target_id = int(callback.data.split(":")[1])
    for d in (user_coins, user_exp, user_cards, user_vip, user_vip_promos,
              user_cooldowns, user_bonus):
        d.pop(target_id, None)
    save_coins()
    save_exp()
    save_user_cards()
    save_vip()
    save_vip_promos()
    save_user_cooldowns()
    save_bonus()
    await callback.answer("✅ Удалено", show_alert=True)
    try:
        await callback.message.delete()
    except Exception:
        pass


@router.callback_query(F.data == "plr_close")
async def plr_close(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer("Закрыто")
    try:
        await callback.message.delete()
    except Exception:
        pass


# ============ /ADMINS (только создатель) ===========


@router.message(Command("admins"))
async def admins_command(message: Message, state: FSMContext) -> None:
    if not is_creator(message.from_user.id):
        return

    lines = [f"🛡️ <code>{CREATOR_ID}</code> — создатель"]
    if admins:
        for uid in sorted(admins):
            lines.append(f"👤 <code>{uid}</code>")
    else:
        lines.append("<i>Назначенных админов нет</i>")

    text = f"👑 <b>УПРАВЛЕНИЕ АДМИНАМИ</b>\n{THICK_LINE}\n" + "\n".join(lines) + f"\n{THICK_LINE}"
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="➕ Назначить админа", callback_data="adm_admin_add")],
        [InlineKeyboardButton(text="➖ Снять админа", callback_data="adm_admin_remove")],
        [InlineKeyboardButton(text="❌ Закрыть", callback_data="adm_admins_close")],
    ])
    await message.answer(text, reply_markup=kb, parse_mode=ParseMode.HTML)


@router.callback_query(F.data == "adm_admin_add")
async def adm_admin_add(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_creator(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()
    await state.set_state(AdminManage.waiting_admin_id)
    await state.update_data(action="add")
    await callback.message.answer(
        f"👑 <b>Назначить админа</b>\n{THICK_LINE}\n"
        f"Отправьте <b>ID пользователя</b>.\n\n"
        f"<i>Как узнать ID: @userinfobot</i>\n\n<i>Отмена: /cancel</i>",
        parse_mode=ParseMode.HTML,
    )


@router.callback_query(F.data == "adm_admin_remove")
async def adm_admin_remove(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_creator(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()
    await state.set_state(AdminManage.waiting_admin_id)
    await state.update_data(action="remove")
    await callback.message.answer(
        f"👑 <b>Снять админа</b>\n{THICK_LINE}\n"
        f"Отправьте <b>ID пользователя</b>.\n\n<i>Отмена: /cancel</i>",
        parse_mode=ParseMode.HTML,
    )


@router.message(AdminManage.waiting_admin_id)
async def adm_admin_id_input(message: Message, state: FSMContext) -> None:
    if not is_creator(message.from_user.id):
        await state.clear()
        return
    if message.text and message.text.strip().lower() == "/cancel":
        await state.clear()
        await message.reply("❌ Отменено.")
        return
    if not message.text:
        await message.reply("❌ Отправьте ID числом.")
        return
    try:
        target_id = int(message.text.strip())
    except ValueError:
        await message.reply("❌ ID должен быть числом.")
        return

    data = await state.get_data()
    action = data.get("action")
    await state.clear()

    if action == "add":
        if target_id == CREATOR_ID:
            await message.reply("⚠️ Это вы — вы и так админ.")
            return
        if target_id in admins:
            await message.reply(f"⚠️ <code>{target_id}</code> уже админ.",
                                 parse_mode=ParseMode.HTML)
            return
        admins.add(target_id)
        save_admins()
        await message.reply(
            f"✅ <b>Назначен админ</b>\n{THICK_LINE}\n"
            f"🆔 <code>{target_id}</code>\n"
            f"👤 Всего назначенных: <b>{len(admins)}</b>",
            parse_mode=ParseMode.HTML,
        )
        try:
            await bot.send_message(
                target_id,
                "👑 Вам выданы права администратора.\nПроверьте: /admin",
            )
        except Exception:
            pass
    elif action == "remove":
        if target_id == CREATOR_ID:
            await message.reply("❌ Нельзя снять создателя.")
            return
        if target_id not in admins:
            await message.reply(f"⚠️ <code>{target_id}</code> не админ.",
                                 parse_mode=ParseMode.HTML)
            return
        admins.discard(target_id)
        save_admins()
        await message.reply(
            f"✅ <b>Админ снят</b>\n{THICK_LINE}\n"
            f"🆔 <code>{target_id}</code>\n"
            f"👤 Всего назначенных: <b>{len(admins)}</b>",
            parse_mode=ParseMode.HTML,
        )


@router.callback_query(F.data == "adm_admins_close")
async def adm_admins_close(callback: CallbackQuery) -> None:
    if not is_creator(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer("Закрыто")
    try:
        await callback.message.delete()
    except Exception:
        pass


# ============ /CANCEL ============

@router.message(Command("cancel"))
async def cancel_command(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.reply("❌ Действие отменено.")


# ============ FALLBACK ============

@router.callback_query()
async def fallback_callback(callback: CallbackQuery) -> None:
    try:
        await callback.answer("⚠️ Действие устарело", show_alert=False)
    except Exception:
        pass


# ============ ФОНОВЫЕ ЗАДАЧИ ============

async def vip_expiry_loop(bot_instance: Bot) -> None:
    while True:
        try:
            await asyncio.sleep(300)
            now = now_msk()
            expired = []
            for uid, data in list(user_vip_promos.items()):
                exp = data.get("expires_at")
                if exp and now >= exp:
                    expired.append(uid)
            for uid in expired:
                del user_vip_promos[uid]
                try:
                    await bot_instance.send_message(
                        uid, "⭐ Ваш VIP закончился!\nПродлить: /vip",
                    )
                except Exception:
                    pass
            if expired:
                save_vip_promos()
                print(f"[VIP] Истёк у {len(expired)} игроков")
        except Exception as e:
            print(f"[VIP LOOP] Ошибка: {e}")
            await asyncio.sleep(60)


# ============ HEALTH CHECK ДЛЯ RENDER ============

async def health_handler(request: web.Request) -> web.Response:
    return web.Response(text="ok")


async def start_health_server() -> None:
    app = web.Application()
    app.router.add_get("/", health_handler)
    app.router.add_get("/health", health_handler)

    runner = web.AppRunner(app)
    await runner.setup()

    port = int(os.environ.get("PORT", 8080))
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    print(f"[HEALTH] Сервер слушает порт {port}")


# ============ ЗАПУСК ============

bot: Bot = None  # type: ignore


async def main() -> None:
    global bot, bot_username

    load_data()

    # 1. Сначала поднимаем health-check сервер (для Render)
    await start_health_server()

    # 2. Бот и polling
    bot = Bot(token=TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    me = await bot.get_me()
    bot_username = me.username

    dp = Dispatcher()
    dp.include_router(router)

    asyncio.create_task(vip_expiry_loop(bot))

    print(f"[START] @{bot_username}")
    print(f"  Карт: {len(cards_db)}")
    print(f"  Админов: {len(admins)}")
    print(f"  Редкостей: {len(get_rarities())}")
    print(f"  VIP: {len(user_vip) + len(user_vip_promos)}")
    print(f"  Кулдаун: {get_cooldown()} сек")
    print(f"  GitHub: {GITHUB_REPO or 'локально'}")

    await dp.start_polling(bot)


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        stream=sys.stdout,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        print("\n[STOP] Бот остановлен.")