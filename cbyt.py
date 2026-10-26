"""
CardBot — финальная версия на aiogram 3.
Функционал: карточки (фото/GIF/видео), инвентарь, VIP, промокоды, бонус,
профиль, апгрейд, трейд, движуха, статистика, track_chat, админ-панель,
белый список, тех.режим, механики, ивенты, модерация, штрафы.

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
import re
import sys
import time
from collections import Counter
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
    BufferedInputFile,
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

# GitHub-хранилище (из переменных окружения Render)
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN")
GITHUB_REPO = os.getenv("GITHUB_REPO")
GITHUB_BRANCH = "main"

if not GITHUB_TOKEN or not GITHUB_REPO:
    print("[WARN] GITHUB_TOKEN / GITHUB_REPO не заданы — работаю локально")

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
UPGRADES_FILE        = "user_upgrades.json"
UPGRADE_COSTS_FILE   = "upgrade_costs.json"
CHAT_ACTIVITY_FILE   = "chat_activity.json"
HISTORY_FILE         = "user_history.json"
WHITELIST_FILE       = "whitelist.json"
TECH_MODE_FILE       = "tech_mode.json"
FEATURES_FILE        = "features.json"
BLOCKED_FILE         = "blocked_users.json"
REPORTS_FILE         = "reports.json"
BLOCK_HISTORY_FILE   = "block_history.json"
CUSTOM_EVENTS_FILE   = "custom_events.json"

LOGO_FILE = "logo.png"
QR_LOGO_PERCENT = 20
QR_SIZE = 500

THICK_LINE = "▬▬▬▬▬▬▬▬▬▬▬▬▬▬"

CARD_TRIGGERS = {"карта", "карточка", "кантрибол", "контрибол", "кантри"}
INVENTORY_TRIGGERS = {"инвентарь", "инв", "коллекция", "мои карты"}
PROFILE_TRIGGERS = {"профиль", "проф"}
BONUS_TRIGGERS = {"бонус", "боны"}

# Пагинация
INVENTORY_PER_PAGE = 10
LIST_CARDS_PER_PAGE = 10
PLAYER_CARDS_PER_PAGE = 10
PROMO_CARDS_PER_PAGE = 10
VIP_CARDS_PER_PAGE = 10
ANALYTICS_CHATS_PER_PAGE = 10
HISTORY_PER_PAGE = 10
PLAYERS_LIST_PER_PAGE = 10
CHATS_LIST_PER_PAGE = 10
ADMIN_INVENTORY_PER_PAGE = 10

# Бонус
BONUS_COOLDOWN = 10800  # 3 часа
BONUS_CHANNEL = "@CBYTchannel"
BONUS_CHAT = "@CBYTchat"
BONUS_CHANNEL_URL = "https://t.me/CBYTchannel"
BONUS_CHAT_URL = "https://t.me/CBYTchat"

# Трейд — с IGNORECASE (фикс "Дать 100 М")
TRADE_TRIGGER_RE = re.compile(
    r"^\s*дать\s+(?:@([A-Za-z0-9_]{4,32})\s+)?(\d+)\s*([ОоOoМмMm])\s*$",
    re.IGNORECASE
)

# Для декоратора trade_currency_command — с IGNORECASE
TRADE_CURRENCY_PATTERN = re.compile(
    r"^\s*дать\s+(?:@\w+\s+)?\d+\s*[ОоOoМмMm]\s*$",
    re.IGNORECASE
)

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

# ============ МЕХАНИКИ (FEATURES) ============

DEFAULT_FEATURES = {
    # Основные
    "cards": True,
    "inventory": True,
    "profile": True,
    "top": True,
    "bonus": True,
    "vip": True,
    "upgrade": True,
    "trade": True,
    "promo": True,

    # Админ-механики
    "movement": True,
    "whitelist": True,
    "tech_mode": True,
    "events": True,
    "reports": True,

    # Игровые
    "sell_cards": True,
    "fines": True,
}

# ============ ДЕФОЛТНЫЕ ЦЕНЫ АПГРЕЙДА ============

DEFAULT_UPGRADE_COSTS = {
    "cooldown": [500, 2000, 5000, 12500, 22000, 35000, 50000, 75000],
    "coins":    [500, 2000, 5000, 12500, 25000, 40000, 60000, 90000],
    "exp":      [500, 2000, 5000, 12500, 25000, 40000, 60000, 90000],
}


# ============ ДЕФОЛТНЫЕ ТЕКСТЫ ============

def _default_texts() -> dict:
    return {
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
            "• /top — Рейтинг игроков\n"
            "• /bonus — Бонус за подписку\n"
            "• /vip — Купить VIP\n"
            "• /upgrade — Прокачка\n"
            "• /trade — Трейд\n"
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
        "next_bonus": "До следующего бонуса: {time}",
        "wrong_user": "Бро, не туда лезешь.",
        "profile_header": "🖥️ ПРОФИЛЬ ИГРОКА",
        "profile_body": (
            "🆔 Айди: <code>{uid}</code>\n"
            "📝 Имя: {name}{vip}\n"
            "🃏 В коллекции: [{cards}/{total}]\n"
            "💎 Опыта: {exp}\n"
            "💸 Монеток: {coins}\n"
            "⚡ Прокачка: кд {cd_lvl} | монеты {co_lvl} | опыт {ex_lvl}"
        ),
        "profile_vip": "\n⭐ VIP: {vip_text}",
        "top_header": "🏆 <b>РЕЙТИНГ ИГРОКОВ</b>",
        "event_banner": "🎉 <b>Активен ивент:</b> {name}\n<i>{desc}</i>\n",
    }

# ============ ДЕФОЛТНЫЕ ТЕКСТЫ КНОПОК ============

def _default_buttons() -> dict:
    return {
        "bonus_button": "🎁 Бонус",
        "vip_buy": "💳 Купить за {price} ⭐",
        "sell_one": "💸 Продать 1 шт. (+{price})",
        "sell_all": "💰 Продать всё (+{total})",
        "inv_back": "🔙 Назад",
        "inv_close": "❌ Закрыть",
        "upgrade_cooldown": "⏱ Кулдаун (ур. {lvl}/{max})",
        "upgrade_coins": "💸 Монетки (ур. {lvl}/{max})",
        "upgrade_exp": "💎 Опыт (ур. {lvl}/{max})",
        "upgrade_close": "❌ Закрыть",
        "admin_close": "❌ Закрыть",
    }

# ============ ДЕФОЛТНЫЕ НАСТРОЙКИ ============

def _default_settings() -> dict:
    return {
        "cooldown": 5400,
        "movement_cooldown": 5,
        "vip_cooldown": 2700,
        "vip_price": 15,
        "vip_duration_days": 30,
        "vip_exp_mult": 2.0,
        "vip_coins_mult": 2.0,
        "trade_daily_limit": 0,   # 0 = без лимита (задел на будущее)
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
        "texts": _default_texts(),
        "buttons": _default_buttons(),
        "custom_events": [],       # активные кастомные ивенты
        "scheduled_events": [],    # расписание (задел)
        "promo_limits": {
            "max_per_user_per_day": 0,   # 0 = без лимита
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
features: dict = {}

user_vip: dict = {}
user_vip_promos: dict = {}
user_bonus: dict = {}
promo_codes: dict = {}
youtuber_activated_by: set = set()
pending_promo_edit: dict = {}

user_upgrades: dict = {}
upgrade_costs: dict = {}
chat_activity: dict = {}
user_history: dict = {}
last_activity: dict = {}

# Движуха
MOVEMENT_UNTIL = None

# Флаг для батч-сохранения chat_activity
_pending_chat_save = False

# Белый список
whitelist_enabled: bool = False
whitelist_ids: set = set()

# Тех. режим
tech_mode: dict = {"enabled": False, "message": "🔧 Бот на технических работах. Заходите позже."}

# Модерация (миграция из set в dict)
blocked_users: dict = {}     # {uid: {"reason": str|None, "until": iso|None, "by": int, "time": iso}}
block_history: list = []     # [{uid, by, reason, action, time}]
reports: list = []           # [{id, from, target, reason, time, status}]
_report_counter: int = 0     # для уникальных ID жалоб

# Кастомные ивенты (в settings["custom_events"] храним, но кэшируем в памяти)
# Для быстрого доступа можно использовать напрямую settings

# Время старта бота (для /ping)
bot_start_time = None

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


def is_feature_enabled(key: str, user_id: int = 0) -> bool:
    """Проверяет, включена ли механика. Админы всегда проходят."""
    if user_id and is_admin(user_id):
        return True
    return bool(features.get(key, True))
    
    
# ============ ГЕТТЕРЫ НАСТРОЕК ============

def get_cooldown() -> int:
    return int(settings.get("cooldown", 5400))


def get_movement_cooldown() -> int:
    return int(settings.get("movement_cooldown", 5))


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


def get_vip_rewards() -> list:
    return list(settings.get("vip_rewards", []))


def get_text(key: str) -> str:
    texts = settings.get("texts", DEFAULT_SETTINGS["texts"])
    return texts.get(key, DEFAULT_SETTINGS["texts"].get(key, ""))


def get_button(key: str, **kwargs) -> str:
    """Возвращает текст кнопки. С поддержкой плейсхолдеров."""
    buttons = settings.get("buttons", DEFAULT_SETTINGS["buttons"])
    template = buttons.get(key, DEFAULT_SETTINGS["buttons"].get(key, key))
    if kwargs:
        try:
            return template.format(**kwargs)
        except (KeyError, IndexError, ValueError):
            return template
    return template

# ============ АПГРЕЙД-ХЕЛПЕРЫ ============

def get_upgrade_bonus(user_id: int, branch: str) -> float:
    if user_id not in user_upgrades:
        return 0.0
    lvl = user_upgrades[user_id].get(branch, 0)
    if lvl <= 0:
        return 0.0
    bonus = 0.05 * lvl
    return min(bonus, 0.50)


def get_upgrade_max_level(branch: str) -> int:
    return len(upgrade_costs.get(branch, []))


def get_upgrade_cost(branch: str, lvl: int) -> int:
    costs = upgrade_costs.get(branch, [])
    if lvl >= len(costs):
        return 999999999
    return costs[lvl]


def get_upgrade_level(user_id: int, branch: str) -> int:
    if user_id not in user_upgrades:
        return 0
    return user_upgrades[user_id].get(branch, 0)

# ============ КАРТЫ ============

def get_card_rarity(card_name: str) -> str:
    r = cards_db.get(card_name, {}).get("rarity")
    if r and r in get_rarities():
        return r
    rs = list(get_rarities().keys())
    return rs[0] if rs else "Обычная"


def get_card_photo(card_name: str) -> str:
    return cards_db.get(card_name, {}).get("photo", "")


def get_card_media(card_name: str) -> tuple[str, str]:
    """Возвращает (тип_медиа, file_id). Тип: photo / animation / video."""
    data = cards_db.get(card_name, {})
    media_type = data.get("media_type", "photo")
    if media_type in ("animation", "video"):
        return media_type, data.get("media", "")
    return "photo", data.get("photo", "")


def get_card_media_icon(card_name: str) -> str:
    media_type, _ = get_card_media(card_name)
    return {"photo": "🖼", "animation": "🎞", "video": "🎬"}.get(media_type, "🖼")

# ============ ДВИЖУХА ============

def is_movement_active() -> bool:
    global MOVEMENT_UNTIL
    if MOVEMENT_UNTIL is None:
        return False
    if now_msk() < MOVEMENT_UNTIL:
        return True
    MOVEMENT_UNTIL = None
    return False


def get_movement_remaining() -> int:
    if not is_movement_active():
        return 0
    return int((MOVEMENT_UNTIL - now_msk()).total_seconds())


def set_movement(seconds: int) -> None:
    global MOVEMENT_UNTIL
    MOVEMENT_UNTIL = now_msk() + timedelta(seconds=seconds)


def stop_movement() -> None:
    global MOVEMENT_UNTIL
    MOVEMENT_UNTIL = None

# ============ КУЛДАУН ДЛЯ ИГРОКА ============

def get_cooldown_for_user(user_id: int) -> int:
    # Админ — без кулдауна
    if is_admin(user_id):
        return 0
    if is_movement_active():
        base = get_movement_cooldown()
    elif has_active_vip(user_id):
        base = get_vip_cooldown()
    else:
        base = get_cooldown()
    bonus = get_upgrade_bonus(user_id, "cooldown")
    return int(base * (1 - bonus))

# ============ VIP ============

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

# ============ РОЛЛЫ ============

def roll_rarity() -> str:
    """Ролл редкости с учётом ивентов (множитель редких)."""
    rarities = get_rarities()
    if not rarities:
        return ""
    names = list(rarities.keys())
    weights = [max(0.0, float(rarities[n].get("chance", 0))) for n in names]

    # Ивент: ×N к шансу редких
    rare_mult = 1.0
    for evt in get_active_events():
        rare_mult *= float(evt.get("buffs", {}).get("rare_chance_mult", 1.0))

    if rare_mult > 1.0:
        # Умножаем шансы на "редкие" (всё, кроме первых двух)
        for i, name in enumerate(names):
            if i >= 2:  # пропускаем Обычная, Редкая
                weights[i] *= rare_mult

    if sum(weights) <= 0:
        return names[0]
    return random.choices(names, weights=weights, k=1)[0]


def get_random_card_by_rarity(rarity: str):
    """Случайная карта из редкости. Учитывает таймер доступности."""
    pool = []
    now = now_msk()
    for n, d in cards_db.items():
        if d.get("rarity") != rarity:
            continue
        # Таймер карты (концепт 21)
        until = d.get("available_until")
        if until:
            try:
                if now > parse_dt(until):
                    continue
            except Exception:
                pass
        # Карта "скрыта" от игроков
        if d.get("hidden", False):
            continue
        pool.append(n)
    if not pool:
        return None
    return random.choice(pool)


def roll_reward(rarity: str) -> tuple[int, int]:
    r = get_rarity(rarity) or {}
    exp = r.get("exp", [0, 0])
    coins = r.get("coins", [0, 0])
    return random.randint(int(exp[0]), int(exp[1])), random.randint(int(coins[0]), int(coins[1]))

# ============ ИВЕНТЫ (25-29) ============

def get_active_events() -> list:
    """Возвращает список активных кастомных ивентов."""
    now = now_msk()
    events = settings.get("custom_events", [])
    active = []
    for evt in events:
        until = evt.get("until")
        if not until:
            continue
        try:
            if now < parse_dt(until) and evt.get("enabled", True):
                active.append(evt)
        except Exception:
            continue
    return active


def apply_event_buffs(exp: int, coins: int) -> tuple[int, int]:
    """Применяет множители активных ивентов к наградам."""
    for evt in get_active_events():
        buffs = evt.get("buffs", {})
        exp = int(exp * float(buffs.get("exp_mult", 1.0)))
        coins = int(coins * float(buffs.get("coins_mult", 1.0)))
    return exp, coins


def get_event_banner() -> str:
    """Возвращает баннер с активными ивентами или пустую строку."""
    active = get_active_events()
    if not active:
        return ""
    lines = []
    for evt in active[:3]:  # максимум 3 баннера
        name = evt.get("name", "Ивент")
        desc = evt.get("description", "")
        lines.append(get_text("event_banner").format(name=name, desc=desc))
    return "".join(lines)

# ============ ДОСТУП ============

def is_whitelisted(user_id: int) -> bool:
    if is_admin(user_id):
        return True
    if tech_mode.get("enabled"):
        return False
    if whitelist_enabled and user_id not in whitelist_ids:
        return False
    return True


def is_blocked(user_id: int) -> bool:
    """Проверка блокировки с учётом временного бана."""
    if user_id not in blocked_users:
        return False
    data = blocked_users.get(user_id, {})
    until = data.get("until")
    if until:
        try:
            if now_msk() > parse_dt(until):
                # Временный бан истёк
                del blocked_users[user_id]
                save_blocked_users()
                return False
        except Exception:
            pass
    return True


def get_block_reason(user_id: int) -> str:
    data = blocked_users.get(user_id, {})
    return data.get("reason", "без причины")

# ============ ЛОГИ ============

def log_action(user_id: int, action: str, details: str = "") -> None:
    if user_id not in user_history:
        user_history[user_id] = []
    user_history[user_id].append({
        "time": now_msk().isoformat(),
        "action": action,
        "details": details,
    })
    if len(user_history[user_id]) > 200:
        user_history[user_id] = user_history[user_id][-200:]


def log_activity(user_id: int) -> None:
    last_activity[user_id] = now_msk().isoformat()


def log_block_action(uid: int, by: int, action: str, reason: str = "") -> None:
    """Записывает блокировку/разблокировку в историю блокировок."""
    block_history.append({
        "uid": uid,
        "by": by,
        "action": action,  # block / unblock
        "reason": reason,
        "time": now_msk().isoformat(),
    })
    if len(block_history) > 500:
        del block_history[:-500]


def get_online_players(minutes: int = 15) -> list[int]:
    now = now_msk()
    online = []
    for uid, iso in last_activity.items():
        if not isinstance(uid, int):
            continue
        try:
            if (now - parse_dt(iso)).total_seconds() < minutes * 60:
                online.append(uid)
        except Exception:
            continue
    return online
    
    
# ============ GITHUB-ХРАНИЛИЩЕ ============

def github_get_file(filename: str):
    """Скачивает JSON-файл из GitHub. Возвращает (obj, sha) или None."""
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


def github_save_file(filename: str, obj) -> bool:
    if not GITHUB_TOKEN or not GITHUB_REPO:
        return False
    url = f"https://api.github.com/repos/{GITHUB_REPO}/contents/{filename}"
    headers = {
        "Authorization": f"Bearer {GITHUB_TOKEN}",
        "Accept": "application/vnd.github+json",
    }
    try:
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

# ============ ГЛУБОКИЙ МЕРЖ ============

def _deep_merge(base: dict, override: dict) -> dict:
    result = dict(base)
    for k, v in override.items():
        if k in result and isinstance(result[k], dict) and isinstance(v, dict):
            result[k] = _deep_merge(result[k], v)
        else:
            result[k] = v
    return result


def _load_file(filename: str, default):
    result = github_get_file(filename)
    if result:
        return result[0]
    return _read_json(filename, default)

# ============ МИГРАЦИЯ blocked_users ============
# Раньше был set([123, 456]), теперь dict({123: {...}})

def _migrate_blocked(raw) -> dict:
    """Приводит blocked_users к формату dict."""
    if isinstance(raw, dict):
        return {int(k): v if isinstance(v, dict) else {"reason": str(v)} for k, v in raw.items()}
    if isinstance(raw, list):
        return {int(x): {"reason": None, "until": None, "by": None, "time": None} for x in raw}
    return {}

# ============ ЗАГРУЗКА ============

def load_data() -> None:
    global cards_db, user_cards, user_coins, user_exp, user_cooldowns
    global admins, settings, user_vip, user_vip_promos, user_bonus
    global promo_codes, youtuber_activated_by
    global user_upgrades, upgrade_costs, chat_activity, user_history
    global whitelist_enabled, whitelist_ids, tech_mode
    global features, blocked_users, block_history, reports, _report_counter

    # Features
    raw = _load_file(FEATURES_FILE, {})
    if isinstance(raw, dict):
        features = {**DEFAULT_FEATURES, **raw}
    else:
        features = dict(DEFAULT_FEATURES)

    # Белый список
    raw = _load_file(WHITELIST_FILE, {})
    if isinstance(raw, dict):
        whitelist_enabled = raw.get("enabled", False)
        whitelist_ids = set(int(x) for x in raw.get("ids", []))
    else:
        whitelist_enabled = False
        whitelist_ids = set()

    # Тех. режим
    raw = _load_file(TECH_MODE_FILE, {})
    if isinstance(raw, dict) and "enabled" in raw:
        tech_mode = raw
    else:
        tech_mode = {"enabled": False, "message": "🔧 Бот на технических работах. Заходите позже."}

    # Модерация
    raw = _load_file(BLOCKED_FILE, {})
    blocked_users = _migrate_blocked(raw)

    raw = _load_file(BLOCK_HISTORY_FILE, [])
    block_history = list(raw) if isinstance(raw, list) else []

    raw = _load_file(REPORTS_FILE, {})
    if isinstance(raw, dict):
        reports = raw.get("reports", [])
        _report_counter = int(raw.get("counter", 0))
    else:
        reports = []
        _report_counter = 0

    # Карты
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

    # Нормализация редкостей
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

    # Апгрейд
    raw = _load_file(UPGRADES_FILE, {})
    user_upgrades = {int(k): v for k, v in raw.items()}

    raw = _load_file(UPGRADE_COSTS_FILE, {})
    if raw and isinstance(raw, dict):
        upgrade_costs = {**DEFAULT_UPGRADE_COSTS, **raw}
    else:
        upgrade_costs = json.loads(json.dumps(DEFAULT_UPGRADE_COSTS))

    chat_activity = _load_file(CHAT_ACTIVITY_FILE, {})

    raw = _load_file(HISTORY_FILE, {})
    user_history = {int(k): v for k, v in raw.items()}

    print(f"[LOAD] Карт: {len(cards_db)} | Админов: {len(admins)} | "
          f"Редкостей: {len(rarities)} | VIP: {len(user_vip) + len(user_vip_promos)} | "
          f"Чатов: {len(chat_activity)} | Бан: {len(blocked_users)} | "
          f"Жалоб: {len([r for r in reports if r.get('status') == 'open'])}")

# ============ СОХРАНЕНИЕ ============

def _save(filename: str, data) -> None:
    try:
        _write_json(filename, data)
    except Exception as e:
        print(f"[SAVE LOCAL] {filename}: {e}")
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


def save_upgrades() -> None:
    _save(UPGRADES_FILE, {str(k): v for k, v in user_upgrades.items()})


def save_upgrade_costs() -> None:
    _save(UPGRADE_COSTS_FILE, upgrade_costs)


def save_chat_activity() -> None:
    _save(CHAT_ACTIVITY_FILE, chat_activity)


def save_history() -> None:
    _save(HISTORY_FILE, {str(k): v for k, v in user_history.items()})


def save_features() -> None:
    _save(FEATURES_FILE, features)


def save_whitelist() -> None:
    _save(WHITELIST_FILE, {
        "enabled": whitelist_enabled,
        "ids": sorted(whitelist_ids),
    })


def save_tech_mode() -> None:
    _save(TECH_MODE_FILE, tech_mode)


def save_blocked_users() -> None:
    _save(BLOCKED_FILE, {str(k): v for k, v in blocked_users.items()})


def save_block_history() -> None:
    _save(BLOCK_HISTORY_FILE, block_history[-500:])


def save_reports() -> None:
    _save(REPORTS_FILE, {
        "reports": reports[-500:],
        "counter": _report_counter,
    })
    
    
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
    waiting_fine_amount = State()
    waiting_fine_reason = State()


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


class ReportFlow(StatesGroup):
    waiting_target = State()
    waiting_reason = State()


class NewEvent(StatesGroup):
    waiting_name = State()
    waiting_desc = State()
    waiting_hours = State()
    waiting_buffs = State()

# ============ РОУТЕР ============

router = Router()

# ============ /CANCEL (должен быть ДО всех FSM) ============

@router.message(Command("cancel"))
async def cancel_command(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.reply("❌ Действие отменено.")

# ============ СТАРТ ============

@router.message(CommandStart())
async def start_handler(message: Message) -> None:
    if message.from_user:
        log_activity(message.from_user.id)

    if message.chat.type == "private":
        text = get_text("start")
    else:
        text = get_text("start_group")

    # Баннер активных ивентов (концепт 27)
    banner = get_event_banner()
    if banner:
        text = banner + "\n" + text

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text="➕ Добавить в группу",
            url=f"https://t.me/{bot_username}?startgroup=start",
        )],
    ])
    await message.answer(text, reply_markup=kb, parse_mode=ParseMode.HTML)

# ============ ДОБАВЛЕНИЕ В ГРУППУ ============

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
    if message.from_user:
        log_activity(message.from_user.id)
    text = get_text("help")
    await message.answer(text, parse_mode=ParseMode.HTML)
    
    
# ============ ПРОФИЛЬ ============

@router.message(Command("profile", "профиль"))
@router.message(F.text.lower().in_(PROFILE_TRIGGERS))
async def profile_command(message: Message) -> None:
    if not is_feature_enabled("profile", message.from_user.id):
        return
    user_id = message.from_user.id
    username = message.from_user.first_name or "игрок"
    log_activity(user_id)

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

    cd_lvl = get_upgrade_level(user_id, "cooldown")
    co_lvl = get_upgrade_level(user_id, "coins")
    ex_lvl = get_upgrade_level(user_id, "exp")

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
            cd_lvl=cd_lvl,
            co_lvl=co_lvl,
            ex_lvl=ex_lvl,
        )
    except (KeyError, IndexError, ValueError):
        body = (
            f"🆔 Айди: <code>{user_id}</code>\n"
            f"📝 Имя: {escape_html(username)}{vip_mark}\n"
            f"🃏 В коллекции: [{cards_count}/{total}]\n"
            f"💎 Опыта: {exp}\n"
            f"💸 Монеток: {coins}\n"
            f"⚡ Прокачка: кд {cd_lvl} | монеты {co_lvl} | опыт {ex_lvl}"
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

# ============ TRACK_CHAT ============

def _track_chat_inner(message: Message) -> None:
    """Считает сообщение в чате. Не сохраняет сразу — только флаг."""
    global _pending_chat_save

    chat_id = message.chat.id
    if message.chat.type == "private":
        return

    cid = str(chat_id)

    if cid not in chat_activity:
        chat_activity[cid] = {
            "title": message.chat.title or f"Чат {chat_id}",
            "type": message.chat.type,
            "messages": 0,
            "users": [],
            "hourly": {},
        }

    data = chat_activity[cid]
    data["messages"] = data.get("messages", 0) + 1

    if message.chat.title:
        data["title"] = message.chat.title

    if message.from_user and message.from_user.id:
        uid_str = str(message.from_user.id)
        users = data.get("users", [])
        if uid_str not in users:
            users.append(uid_str)
            data["users"] = users

    hour = str(now_msk().hour)
    hourly = data.get("hourly", {})
    hourly[hour] = hourly.get(hour, 0) + 1
    data["hourly"] = hourly

    _pending_chat_save = True

# ============ ВЫДАЧА КАРТОЧКИ ============

@router.message(Command("countryball"))
async def countryball_command(message: Message) -> None:
    if not is_feature_enabled("cards", message.from_user.id):
        return
    await give_card(message)


@router.message(F.text.lower().in_(CARD_TRIGGERS))
async def card_trigger(message: Message) -> None:
    if not is_feature_enabled("cards", message.from_user.id):
        return
    await give_card(message)


async def give_card(message: Message, show_bonus_button: bool = True,
                    skip_cooldown: bool = False,
                    next_text_override: str | None = None,
                    target_user_id: int | None = None,
                    reply_to_id: int | None = None) -> None:
    """
    Выдаёт карточку (фото / GIF / видео).
    target_user_id — если задан, карта выдаётся этому игроку (для бонуса).
    reply_to_id — на какое сообщение ответить.
    """
    chat_id = message.chat.id

    # Определяем игрока
    if target_user_id is not None:
        user_id = target_user_id
        try:
            ch = await bot.get_chat(target_user_id)
            user_name = ch.first_name or f"ID {target_user_id}"
        except Exception:
            user_name = f"ID {target_user_id}"
    else:
        user_id = message.from_user.id
        user_name = message.from_user.first_name or "игрок"

    # Кулдаун
    if not skip_cooldown:
        now = now_msk()
        last = user_cooldowns.get(user_id)
        cooldown = get_cooldown_for_user(user_id)

        if last and cooldown > 0:
            next_time = last + timedelta(seconds=cooldown)
            if now < next_time:
                remaining = int((next_time - now).total_seconds())
                text = get_text("card_cooldown").format(
                    name=escape_html(user_name),
                    time=format_time(remaining),
                )
                await bot.send_message(chat_id, text, parse_mode=ParseMode.HTML,
                                       reply_to_message_id=reply_to_id)
                return

    if not cards_db:
        await bot.send_message(chat_id, "⚠️ В базе пока нет карточек!",
                               reply_to_message_id=reply_to_id)
        return

    rarity = roll_rarity()
    if not rarity:
        await bot.send_message(chat_id, "⚠️ В настройках нет ни одной редкости!",
                               reply_to_message_id=reply_to_id)
        return

    card_name = get_random_card_by_rarity(rarity)

    # Если под редкость нет доступных карт — fallback на любую доступную
    if not card_name:
        available = []
        now_check = now_msk()
        for n, d in cards_db.items():
            if d.get("hidden", False):
                continue
            until = d.get("available_until")
            if until:
                try:
                    if now_check > parse_dt(until):
                        continue
                except Exception:
                    pass
            available.append(n)
        if not available:
            await bot.send_message(chat_id, "⚠️ Нет доступных карт!",
                                   reply_to_message_id=reply_to_id)
            return
        card_name = random.choice(available)
        rarity = get_card_rarity(card_name)

    r_info = get_rarity(rarity) or {}
    rarity_emoji = r_info.get("emoji", "⚪")
    exp_reward, coins_reward = roll_reward(rarity)

    # VIP-множители
    if has_active_vip(user_id):
        exp_reward = int(exp_reward * get_vip_exp_mult())
        coins_reward = int(coins_reward * get_vip_coins_mult())

    # Апгрейд-бонусы
    coins_bonus = get_upgrade_bonus(user_id, "coins")
    exp_bonus = get_upgrade_bonus(user_id, "exp")
    coins_reward = int(coins_reward * (1 + coins_bonus))
    exp_reward = int(exp_reward * (1 + exp_bonus))

    # Ивенты
    exp_reward, coins_reward = apply_event_buffs(exp_reward, coins_reward)

    is_duplicate = card_name in user_cards.get(user_id, [])

    user_cards.setdefault(user_id, []).append(card_name)
    save_user_cards()

    user_coins[user_id] = user_coins.get(user_id, 0) + coins_reward
    save_coins()

    user_exp[user_id] = user_exp.get(user_id, 0) + exp_reward
    save_exp()

    if not skip_cooldown:
        cooldown = get_cooldown_for_user(user_id)
        if cooldown > 0:
            user_cooldowns[user_id] = now_msk()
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
        if next_text_override is not None:
            next_text = next_text_override
        else:
            cd_val = get_cooldown_for_user(user_id)
            next_text = get_text("next_card").format(
                time=format_time(cd_val) if cd_val > 0 else "∞"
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

    # Кнопка «🎁 Бонус» — только если запрошена и доступна
    kb = None
    if show_bonus_button:
        if await is_bonus_available(user_id):
            kb = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(
                    text=get_button("bonus_button"),
                    callback_data=f"bonus_from_card:{user_id}",
                )],
            ])

    # Отправка медиа
    media_type, media = get_card_media(card_name)

    if media:
        try:
            if media_type == "animation":
                await bot.send_animation(
                    chat_id, media, caption=caption,
                    reply_markup=kb, parse_mode=ParseMode.HTML,
                    reply_to_message_id=reply_to_id,
                )
            elif media_type == "video":
                await bot.send_video(
                    chat_id, media, caption=caption,
                    reply_markup=kb, parse_mode=ParseMode.HTML,
                    reply_to_message_id=reply_to_id,
                )
            else:
                await bot.send_photo(
                    chat_id, media, caption=caption,
                    reply_markup=kb, parse_mode=ParseMode.HTML,
                    reply_to_message_id=reply_to_id,
                )
            log_action(user_id, "Получил карту", f"{card_name} [{rarity}]")
            return
        except Exception as e:
            logging.warning(f"Не удалось отправить медиа {media_type}: {e}")

    # Fallback — текст
    await bot.send_message(chat_id, caption, reply_markup=kb,
                           parse_mode=ParseMode.HTML,
                           reply_to_message_id=reply_to_id)
    log_action(user_id, "Получил карту", f"{card_name} [{rarity}]")
    
    
# ============ ИНВЕНТАРЬ ============

@router.message(Command("inventory", "inv"))
async def inventory_command(message: Message) -> None:
    if not is_feature_enabled("inventory", message.from_user.id):
        return
    await show_inventory(message.chat.id, message.from_user.id, page=0,
                         reply_to=message.message_id)


@router.message(F.text.lower().in_(INVENTORY_TRIGGERS))
async def inventory_trigger(message: Message) -> None:
    if not is_feature_enabled("inventory", message.from_user.id):
        return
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
        icon = get_card_media_icon(card_name)
        global_idx = start + idx_in_page
        buttons.append([InlineKeyboardButton(
            text=f"{icon} {card_name} [{rarity}] — {count} шт.",
            callback_data=f"inv_open:{user_id}:{page}:{global_idx}",
        )])

    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton(text="◀️", callback_data=f"inv_nav:{user_id}:{page - 1}"))
    nav.append(InlineKeyboardButton(text=f"{page + 1}/{total_pages}", callback_data="inv_noop"))
    if page < total_pages - 1:
        nav.append(InlineKeyboardButton(text="▶️", callback_data=f"inv_nav:{user_id}:{page + 1}"))
    buttons.append(nav)

    buttons.append([InlineKeyboardButton(
        text=get_button("inv_close"),
        callback_data=f"inv_close:{user_id}",
    )])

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
    media_type, media = get_card_media(card_name)

    caption = (
        f"🃏 <b>{escape_html(card_name)}</b>\n\n"
        f"🎨 Редкость: <b>{rarity}</b>\n"
        f"📦 У вас: <b>{count} шт.</b>\n"
        f"💰 Цена за 1: <b>{price}</b> монет"
    )

    buttons = []
    if is_feature_enabled("sell_cards", user_id) and price > 0:
        buttons.append([InlineKeyboardButton(
            text=get_button("sell_one", price=price),
            callback_data=f"inv_sell_1:{user_id}:{page}:{global_idx}",
        )])
        buttons.append([InlineKeyboardButton(
            text=get_button("sell_all", total=price * count),
            callback_data=f"inv_sell_all:{user_id}:{page}:{global_idx}",
        )])
    else:
        buttons.append([InlineKeyboardButton(
            text="❌ Продажа недоступна",
            callback_data="inv_noop",
        )])

    buttons.append([InlineKeyboardButton(
        text=get_button("inv_back"),
        callback_data=f"inv_back:{user_id}:{page}",
    )])

    markup = InlineKeyboardMarkup(inline_keyboard=buttons)

    # Редактируем сообщение с учётом типа медиа
    if media:
        try:
            if media_type == "photo":
                await bot.edit_message_media(
                    chat_id=chat_id,
                    message_id=message_id,
                    media=InputMediaPhoto(media=media, caption=caption, parse_mode=ParseMode.HTML),
                    reply_markup=markup,
                )
                return
            else:
                # GIF/видео — удаляем и отправляем заново
                await bot.delete_message(chat_id, message_id)
                if media_type == "animation":
                    await bot.send_animation(chat_id, media, caption=caption,
                                             reply_markup=markup, parse_mode=ParseMode.HTML)
                else:
                    await bot.send_video(chat_id, media, caption=caption,
                                         reply_markup=markup, parse_mode=ParseMode.HTML)
                return
        except Exception:
            try:
                await bot.delete_message(chat_id, message_id)
            except Exception:
                pass
            try:
                if media_type == "animation":
                    await bot.send_animation(chat_id, media, caption=caption,
                                             reply_markup=markup, parse_mode=ParseMode.HTML)
                elif media_type == "video":
                    await bot.send_video(chat_id, media, caption=caption,
                                         reply_markup=markup, parse_mode=ParseMode.HTML)
                else:
                    await bot.send_photo(chat_id, media, caption=caption,
                                         reply_markup=markup, parse_mode=ParseMode.HTML)
                return
            except Exception:
                pass

    # Fallback — текст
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

# ============ CALLBACK'И ИНВЕНТАРЯ ============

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

    if not is_feature_enabled("sell_cards", owner_id):
        await callback.answer("❌ Продажа карт выключена", show_alert=True)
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

    log_action(owner_id, "Продал карту", f"{card_name} x1 (+{price})")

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

    if not is_feature_enabled("sell_cards", owner_id):
        await callback.answer("❌ Продажа карт выключена", show_alert=True)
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

    log_action(owner_id, "Продал карту", f"{card_name} x{count} (+{total})")

    await callback.answer(f"✅ Продано {count} шт. +{total} монет", show_alert=True)

    try:
        await callback.message.delete()
    except Exception:
        pass
    await show_inventory(callback.message.chat.id, owner_id, page=page)
    
    
# ============ VIP — ОПИСАНИЕ И ПОКУПКА ============

@router.message(Command("vip"))
async def vip_command(message: Message) -> None:
    if not is_feature_enabled("vip", message.from_user.id):
        return
    user_id = message.from_user.id
    log_activity(user_id)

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

    await show_vip_description(message.chat.id, user_id)


async def show_vip_description(chat_id: int, user_id: int,
                                message_id: int | None = None) -> None:
    """Экран с описанием VIP перед покупкой."""
    price = get_vip_price()
    days = get_vip_duration_days()
    exp_mult = get_vip_exp_mult()
    coins_mult = get_vip_coins_mult()
    cd = get_vip_cooldown()

    reward_lines = []
    for reward in get_vip_rewards():
        if not reward.get("enabled", True):
            continue
        rtype = reward.get("type")
        amount = int(reward.get("amount", 0))

        if rtype == "coins" and amount > 0:
            reward_lines.append(f"  💸 <b>{amount:,}</b> монет")
        elif rtype == "exp" and amount > 0:
            reward_lines.append(f"  💎 <b>{amount:,}</b> опыта")
        elif rtype == "card":
            card_name = reward.get("card_name", "")
            if card_name and card_name in cards_db:
                rarity = get_card_rarity(card_name)
                rarity_emoji = (get_rarity(rarity) or {}).get("emoji", "❔")
                reward_lines.append(
                    f"  🃏 {rarity_emoji} <b>{escape_html(card_name)}</b> <i>[{rarity}]</i>"
                )

    rewards_block = ""
    if reward_lines:
        rewards_block = (
            f"{THICK_LINE}\n"
            f"🎁 <b>Бонус за покупку:</b>\n"
            f"<blockquote>" + "\n".join(reward_lines) + "</blockquote>\n"
        )

    text = (
        f"⭐ <b>VIP СТАТУС</b>\n"
        f"{THICK_LINE}\n"
        f"📅 <b>Длительность:</b> {days} дней\n"
        f"💰 <b>Цена:</b> {price} ⭐\n"
        f"{THICK_LINE}\n"
        f"🎁 <b>Что даёт VIP:</b>\n"
        f"<blockquote>"
        f"💎 Опыт: <b>×{exp_mult}</b>\n"
        f"💸 Монеты: <b>×{coins_mult}</b>\n"
        f"⏱ Кулдаун карт: <b>{format_time(cd)}</b> (вместо {format_time(get_cooldown())})"
        f"</blockquote>\n"
        f"{rewards_block}"
        f"{THICK_LINE}"
    )

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text=get_button("vip_buy", price=price),
            callback_data=f"vip_buy:{user_id}",
        )],
    ])

    if message_id:
        try:
            await bot.edit_message_text(text, chat_id=chat_id, message_id=message_id,
                                        reply_markup=kb, parse_mode=ParseMode.HTML)
            return
        except Exception:
            pass
    await bot.send_message(chat_id, text, reply_markup=kb, parse_mode=ParseMode.HTML)


@router.callback_query(F.data.startswith("vip_buy:"))
async def vip_buy_callback(callback: CallbackQuery) -> None:
    try:
        owner_id = int(callback.data.split(":", 1)[1])
    except Exception:
        await callback.answer("❌ Ошибка", show_alert=True)
        return

    if callback.from_user.id != owner_id:
        await callback.answer(get_text("wrong_user"), show_alert=True)
        return

    user_id = callback.from_user.id

    if has_active_vip(user_id):
        await callback.answer("⭐ У вас уже есть VIP!", show_alert=True)
        return

    await callback.answer()

    price = get_vip_price()
    days = get_vip_duration_days()
    prices = [LabeledPrice(label=f"VIP на {days} дней", amount=price)]

    await callback.message.answer_invoice(
        title=f"⭐ VIP на {days} дней",
        description=f"×{get_vip_exp_mult()} опыт, ×{get_vip_coins_mult()} монеты, "
                    f"кулдаун карт {format_time(get_vip_cooldown())}",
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

    # Продлеваем от текущей даты окончания, если есть
    existing = user_vip_promos.get(user_id, {}).get("expires_at")
    base = now_msk()
    if existing and existing > base:
        base = existing
    expires = base + timedelta(days=days)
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
            given_lines.append(f"  💸 <b>+{amount:,}</b> монет")
        elif rtype == "exp" and amount > 0:
            user_exp[user_id] = user_exp.get(user_id, 0) + amount
            given_lines.append(f"  💎 <b>+{amount:,}</b> опыта")
        elif rtype == "card":
            card_name = reward.get("card_name", "")
            if card_name and card_name in cards_db:
                user_cards.setdefault(user_id, []).append(card_name)
                rarity = get_card_rarity(card_name)
                rarity_emoji = (get_rarity(rarity) or {}).get("emoji", "❔")
                given_lines.append(
                    f"  🃏 {rarity_emoji} <b>{escape_html(card_name)}</b> <i>[{rarity}]</i>"
                )

    save_coins()
    save_exp()
    save_user_cards()

    log_action(user_id, "Купил VIP", f"{days} дней")

    rewards_block = ""
    if given_lines:
        rewards_block = (
            f"{THICK_LINE}\n"
            f"🎁 <b>Награды:</b>\n"
            f"<blockquote>" + "\n".join(given_lines) + "</blockquote>\n"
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


async def vip_expiry_loop(bot_instance: Bot) -> None:
    """Каждые 5 минут проверяет, у кого VIP истёк."""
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
        f"Отправьте <b>ID</b> или <b>@username</b> игрока.\n\n<i>Отмена: /cancel</i>",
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
        f"Отправьте <b>ID</b> или <b>@username</b> игрока.\n\n<i>Отмена: /cancel</i>",
        parse_mode=ParseMode.HTML,
    )


async def _resolve_target_id(raw: str) -> int | None:
    """Понимает ID и @username. Концепт 8/10."""
    raw = raw.strip()
    try:
        return int(raw)
    except ValueError:
        pass
    if raw.startswith("@"):
        try:
            ch = await bot.get_chat(raw)
            return ch.id
        except Exception as e:
            print(f"[RESOLVE] @{raw}: {e}")
    return None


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
        await message.reply("❌ Введите ID или @username.")
        return

    target_id = await _resolve_target_id(message.text)

    if not target_id:
        await message.reply("❌ Не удалось определить игрока. Попробуйте снова (или /cancel):")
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
            log_action(message.from_user.id, "Забрал VIP (админ)", str(target_id))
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
        log_action(message.from_user.id, "Выдал VIP навсегда (админ)", str(target_id))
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
    log_action(message.from_user.id, "Выдал VIP (админ)", f"{target_id} на {days} дн.")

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

# ============ VIP-НАГРАДЫ: СПИСОК ============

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

    lines = []
    for i, r in enumerate(rewards, 1):
        rtype = r.get("type", "?")
        enabled = "✅" if r.get("enabled", True) else "❌"

        if rtype == "card":
            card_name = r.get("card_name", "—")
            rarity = get_card_rarity(card_name)
            rarity_emoji = (get_rarity(rarity) or {}).get("emoji", "❔")
            label = f"🃏 {rarity_emoji} <b>{escape_html(card_name)}</b> <i>[{rarity}]</i>"
        elif rtype == "coins":
            label = f"💸 <b>{r.get('amount', 0):,}</b> монет"
        elif rtype == "exp":
            label = f"💎 <b>{r.get('amount', 0):,}</b> опыта"
        else:
            label = f"❔ {rtype}"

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

    if rtype == "card":
        card_name = r.get("card_name", "—")
        rarity = get_card_rarity(card_name)
        rarity_emoji = (get_rarity(rarity) or {}).get("emoji", "❔")
        label = "🃏 Карта"
        value = f"{rarity_emoji} <b>{escape_html(card_name)}</b> <i>[{rarity}]</i>"
    elif rtype == "coins":
        label = "💸 Монеты"
        value = f"<b>+{r.get('amount', 0):,}</b>"
    elif rtype == "exp":
        label = "💎 Опыт"
        value = f"<b>+{r.get('amount', 0):,}</b>"
    else:
        label = rtype
        value = f"<b>+{r.get('amount', 0):,}</b>"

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
        icon = get_card_media_icon(card_name)
        global_idx = start + idx_in_page
        buttons.append([InlineKeyboardButton(
            text=f"{icon} {emoji} {card_name} [{rarity}]",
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
    
    
# ============ БОНУС ============

async def check_subscription(user_id: int) -> tuple[bool, bool]:
    """Возвращает (подписан_на_канал, подписан_на_чат)."""
    ch_ok = False
    chat_ok = False
    allowed = ("member", "administrator", "creator")

    try:
        ch = await bot.get_chat_member(BONUS_CHANNEL, user_id)
        ch_ok = ch.status in allowed
    except Exception as e:
        print(f"[BONUS] Канал: {e}")

    try:
        ch2 = await bot.get_chat_member(BONUS_CHAT, user_id)
        chat_ok = ch2.status in allowed
    except Exception as e:
        print(f"[BONUS] Чат: {e}")

    return ch_ok, chat_ok


async def _send_bonus_subscription_msg(
    chat_id: int,
    ch_ok: bool,
    chat_ok: bool,
    cooldown: int,
    reply_to: int | None = None,
) -> None:
    """Сообщение с кнопками подписки."""
    markup = InlineKeyboardMarkup(inline_keyboard=[])

    if not ch_ok:
        markup.inline_keyboard.append([
            InlineKeyboardButton(text="📢 Подписаться на канал", url=BONUS_CHANNEL_URL)
        ])
    if not chat_ok:
        markup.inline_keyboard.append([
            InlineKeyboardButton(text="💬 Подписаться на чат", url=BONUS_CHAT_URL)
        ])
    markup.inline_keyboard.append([
        InlineKeyboardButton(text="✅ Проверить подписку", callback_data="bonus_check")
    ])

    cd_text = "3 часа" if cooldown >= 10800 else "1 час 30 минут"

    text = (
        f"🎁 <b>БОНУС</b>\n"
        f"{THICK_LINE}\n"
        f"Чтобы получить бонусную карточку, подпишись:\n\n"
        f"{'✅' if ch_ok else '❌'} Канал: {BONUS_CHANNEL}\n"
        f"{'✅' if chat_ok else '❌'} Чат: {BONUS_CHAT}\n\n"
        f"🎁 Бонус: <b>+1 карточка</b> вне кулдауна\n"
        f"⏱️ Перезарядка: <b>{cd_text}</b>"
    )
    await bot.send_message(chat_id, text, reply_markup=markup,
                            parse_mode=ParseMode.HTML,
                            reply_to_message_id=reply_to)


async def is_bonus_available(user_id: int) -> bool:
    """Проверка для кнопки «🎁 Бонус» под картой. Админам кулдаун не мешает."""
    if not is_admin(user_id):
        last = user_bonus.get(user_id, {}).get("last_used")
        if last:
            try:
                elapsed = (now_msk() - parse_dt(last)).total_seconds()
                if elapsed < BONUS_COOLDOWN:
                    return False
            except Exception:
                pass

    ch_ok, chat_ok = await check_subscription(user_id)
    return ch_ok and chat_ok


@router.message(Command("bonus"))
@router.message(F.text.lower().in_(BONUS_TRIGGERS))
async def bonus_command(message: Message) -> None:
    if not is_feature_enabled("bonus", message.from_user.id):
        return
    user_id = message.from_user.id
    user_name = message.from_user.first_name or "игрок"
    log_activity(user_id)

    cooldown = BONUS_COOLDOWN

    # Кулдаун (админам не мешает)
    if user_id in user_bonus and not is_admin(user_id):
        last = user_bonus[user_id].get("last_used")
        if last:
            try:
                last_dt = parse_dt(last)
                elapsed = (now_msk() - last_dt).total_seconds()
                if elapsed < cooldown:
                    remaining = cooldown - int(elapsed)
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
    ch_ok, chat_ok = await check_subscription(user_id)
    if not ch_ok or not chat_ok:
        await _send_bonus_subscription_msg(
            message.chat.id, ch_ok, chat_ok, cooldown,
            reply_to=message.message_id,
        )
        return

    # Записываем кулдаун бонуса
    user_bonus[user_id] = {"last_used": now_msk().isoformat()}
    save_bonus()

    # Выдаём карту игроку (без кнопки «🎁 Бонус», без кулдауна карт)
    next_text = get_text("next_bonus").format(time=format_time(cooldown))
    await give_card(message, show_bonus_button=False, skip_cooldown=True,
                    next_text_override=next_text,
                    target_user_id=user_id,
                    reply_to_id=message.message_id)


@router.callback_query(F.data == "bonus_check")
async def bonus_check_callback(callback: CallbackQuery) -> None:
    """Проверка подписки."""
    user_id = callback.from_user.id
    cooldown = BONUS_COOLDOWN

    # Кулдаун (админам не мешает)
    if user_id in user_bonus and not is_admin(user_id):
        last = user_bonus[user_id].get("last_used")
        if last:
            try:
                last_dt = parse_dt(last)
                if (now_msk() - last_dt).total_seconds() < cooldown:
                    await callback.answer("⏳ Бонус уже использован", show_alert=True)
                    return
            except Exception:
                pass

    ch_ok, chat_ok = await check_subscription(user_id)
    if not (ch_ok and chat_ok):
        await callback.answer("❌ Вы ещё не подписались!", show_alert=True)
        return

    await callback.answer("✅ Подписка подтверждена!")

    user_bonus[user_id] = {"last_used": now_msk().isoformat()}
    save_bonus()

    next_text = get_text("next_bonus").format(time=format_time(cooldown))
    await give_card(callback.message, show_bonus_button=False, skip_cooldown=True,
                    next_text_override=next_text,
                    target_user_id=user_id,
                    reply_to_id=None)

    # Убираем кнопки из старого сообщения
    try:
        await callback.message.edit_reply_markup(reply_markup=None)
    except Exception:
        pass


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
    cooldown = BONUS_COOLDOWN

    # Кулдаун (админам не мешает)
    if user_id in user_bonus and not is_admin(user_id):
        last = user_bonus[user_id].get("last_used")
        if last:
            try:
                last_dt = parse_dt(last)
                elapsed = (now_msk() - last_dt).total_seconds()
                if elapsed < cooldown:
                    remaining = cooldown - int(elapsed)
                    await callback.answer(
                        f"⏳ Бонус ещё не готов. Через {format_time(remaining)}",
                        show_alert=True,
                    )
                    return
            except Exception:
                pass

    # Подписка
    ch_ok, chat_ok = await check_subscription(user_id)
    if not (ch_ok and chat_ok):
        await callback.answer("❌ Вы ещё не подписались!", show_alert=True)
        await _send_bonus_subscription_msg(
            callback.message.chat.id, ch_ok, chat_ok, cooldown,
        )
        return

    await callback.answer("✅ Бонус получен!")

    user_bonus[user_id] = {"last_used": now_msk().isoformat()}
    save_bonus()

    next_text = get_text("next_bonus").format(time=format_time(cooldown))
    await give_card(callback.message, show_bonus_button=False, skip_cooldown=True,
                    next_text_override=next_text,
                    target_user_id=user_id,
                    reply_to_id=None)

    try:
        await callback.message.edit_reply_markup(reply_markup=None)
    except Exception:
        pass
        
        
# ============ ПРОМОКОДЫ — АКТИВАЦИЯ ИГРОКОМ ============

@router.message(Command("promo"))
@router.message(F.text.lower().regexp(r"^(промо|промокод|промик)\b"))
async def promo_user_command(message: Message) -> None:
    if not is_feature_enabled("promo", message.from_user.id):
        return
    try:
        user_id = message.from_user.id
        log_activity(user_id)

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

        # Срок действия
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

        # Лимит активаций (концепт 45 — расширенный лимит)
        max_activations = promo.get("activations", 1)
        used_count = promo.get("used", 0)
        if used_count >= max_activations:
            await message.reply("❌ Лимит активаций промокода исчерпан!")
            return

        # Лимит на пользователя (концепт 45)
        user_limit = promo.get("per_user_limit", 1)
        user_activations = promo.get("used_by", []).count(user_id) if promo.get("used_by") else 0
        # used_by хранится как список — считаем сколько раз этот user_id там
        if isinstance(promo.get("used_by"), list):
            user_activations = promo["used_by"].count(user_id)
        else:
            user_activations = 1 if user_id in (promo.get("used_by") or []) else 0

        if user_activations >= user_limit:
            await message.reply("❌ Вы уже использовали этот промокод!")
            return

        # Ютуберский — 1 раз в жизни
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

        # Отмечаем использование
        promo["used"] = promo.get("used", 0) + 1
        if "used_by" not in promo or not isinstance(promo["used_by"], list):
            promo["used_by"] = []
        promo["used_by"].append(user_id)
        save_promos()

        if promo.get("youtuber"):
            youtuber_activated_by.add(user_id)
            save_youtuber_users()

        log_action(user_id, "Активировал промо", actual_code)

        # Сообщение
        lines = []
        if coins > 0:
            lines.append(f"  💸 <b>+{coins:,}</b> монеток")
        if exp > 0:
            lines.append(f"  💎 <b>+{exp:,}</b> опыта")
        for c in given_cards:
            rarity = get_card_rarity(c)
            emoji = (get_rarity(rarity) or {}).get("emoji", "⚪")
            icon = get_card_media_icon(c)
            lines.append(f"  {icon} {emoji} Карта «<b>{escape_html(c)}</b>» [{rarity}]")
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

    await state.update_data(
        promo_code=code, coins=0, exp=0, vip_days=0,
        activations=1, per_user_limit=1, youtuber=False,
        expires_at=None, time_from=None, time_to=None, cards=[]
    )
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
        f"🔁 <b>Сколько активаций разрешено?</b>\n"
        f"(общий лимит, ≥1)\n\nВведите число:\n\n<i>/cancel</i>",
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
        await bot.send_message(chat_id, "📭 База карт пуста. Пропускаю шаг.")
        await state.set_state(NewPromo.waiting_date)
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="⏭ Пропустить", callback_data="np_skip_date")],
        ])
        await bot.send_message(
            chat_id,
            f"📅 <b>Дата окончания</b>\n"
            f"Введите <code>ДД.ММ.ГГГГ</code> или «Пропустить»:\n\n<i>/cancel</i>",
            reply_markup=kb, parse_mode=ParseMode.HTML,
        )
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
        icon = get_card_media_icon(card_name)
        mark = "✅" if card_name in selected else "➕"
        global_idx = start + idx_in_page
        buttons.append([InlineKeyboardButton(
            text=f"{mark} {icon} {emoji} {card_name} [{rarity}]",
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
        "per_user_limit": data.get("per_user_limit", 1),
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
            icon = get_card_media_icon(c)
            cards_lines.append(f"    {icon} {emoji} <b>{escape_html(c)}</b> [{rarity}]")
        parts.append(f"  🃏 Карт: <b>{len(cards_selected)}</b>\n" + "\n".join(cards_lines))

    contents = "\n".join(parts) if parts else "  <i>пусто</i>"

    qr_text = f"промо {code}"

    caption = (
        f"✅ <b>ПРОМОКОД СОЗДАН!</b>\n"
        f"{THICK_LINE}\n"
        f"🎁 Код: <code>{code}</code>\n"
        f"🔁 Активаций: <b>{promo_codes[code]['activations']}</b>\n"
        f"👤 На игрока: <b>{promo_codes[code]['per_user_limit']}</b>\n"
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
            photo = BufferedInputFile(qr_file.getvalue(), filename="promo_qr.png")
            await bot.send_photo(chat_id, photo, caption=caption,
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
    per_user = data.get("per_user_limit", 1)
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
        f"👤 На игрока: <b>{per_user}</b>\n"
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
        [InlineKeyboardButton(text="👤 На игрока", callback_data="pm_edit_per_user")],
        [InlineKeyboardButton(text="🎬 Ютубер", callback_data="pm_edit_yt")],
        [InlineKeyboardButton(text="📅 Дата", callback_data="pm_edit_date")],
        [InlineKeyboardButton(text="⏰ Время", callback_data="pm_edit_time")],
        [InlineKeyboardButton(text="🃏 Карты", callback_data="pm_edit_cards")],
        [InlineKeyboardButton(text="♻️ Сбросить used_by", callback_data="pm_edit_reset_used")],
        [InlineKeyboardButton(text="🔙 К списку", callback_data="adm_promo_editor")],
    ])
    try:
        await bot.edit_message_text(text, chat_id=chat_id, message_id=message_id,
                                    reply_markup=kb, parse_mode=ParseMode.HTML)
    except Exception:
        await bot.send_message(chat_id, text, reply_markup=kb, parse_mode=ParseMode.HTML)

# ============ РЕДАКТИРОВАНИЕ ПОЛЕЙ ПРОМО ============

@router.callback_query(F.data.startswith("pm_edit_"))
async def pm_edit_field(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return

    field = callback.data.replace("pm_edit_", "")
    code = pending_promo_edit.get(callback.from_user.id)

    if not code or code not in promo_codes:
        await callback.answer("❌ Сессия истекла", show_alert=True)
        return

    # Ютубер — сразу переключаем
    if field == "yt":
        promo_codes[code]["youtuber"] = not promo_codes[code].get("youtuber", False)
        save_promos()
        await callback.answer("✅ Переключено")
        await show_promo_edit(callback.message.chat.id, callback.from_user.id,
                              callback.message.message_id)
        return

    # Сброс used_by (концепт 46 — дать игрокам второй шанс)
    if field == "reset_used":
        promo_codes[code]["used_by"] = []
        promo_codes[code]["used"] = 0
        save_promos()
        await callback.answer("✅ used_by и счётчик сброшены", show_alert=True)
        await show_promo_edit(callback.message.chat.id, callback.from_user.id,
                              callback.message.message_id)
        return

    # Карты — открываем пейкер
    if field == "cards":
        await callback.answer()
        await state.update_data(pm_cards_mode=True)
        await show_promo_edit_cards_picker(callback.message.chat.id, code, 0,
                                            message_id=callback.message.message_id)
        return

    await callback.answer()
    await state.set_state(PromoEdit.waiting_value)
    await state.update_data(pm_field=field)

    prompts = {
        "coins": "💸 Сколько монет? (число)",
        "exp":   "💎 Сколько опыта? (число)",
        "vip":   "⭐ Сколько дней VIP? (число)",
        "acts":  "🔁 Сколько активаций? (≥1)",
        "per_user": "👤 Сколько раз на 1 игрока? (≥1)",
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
        elif field == "per_user":
            promo_codes[code]["per_user_limit"] = max(1, int(text))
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

# ============ РЕДАКТОР КАРТ В ПРОМО ============

async def show_promo_edit_cards_picker(chat_id: int, code: str, page: int = 0,
                                        message_id: int | None = None) -> None:
    if code not in promo_codes:
        return
    if not cards_db:
        await bot.send_message(chat_id, "📭 База карт пуста.")
        return

    data = promo_codes[code]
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
        icon = get_card_media_icon(card_name)
        mark = "✅" if card_name in selected else "➕"
        global_idx = start + idx_in_page
        buttons.append([InlineKeyboardButton(
            text=f"{mark} {icon} {emoji} {card_name} [{rarity}]",
            callback_data=f"pm_cards_pick:{global_idx}",
        )])

    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton(text="◀️", callback_data=f"pm_cards_page:{page - 1}"))
    nav.append(InlineKeyboardButton(text=f"{page + 1}/{total_pages}", callback_data="pm_cards_noop"))
    if page < total_pages - 1:
        nav.append(InlineKeyboardButton(text="▶️", callback_data=f"pm_cards_page:{page + 1}"))
    buttons.append(nav)

    buttons.append([InlineKeyboardButton(text="🔙 К промокоду", callback_data="pm_cards_back")])

    text = (
        f"🃏 <b>Карты промокода <code>{code}</code></b>\n"
        f"{THICK_LINE}\n"
        f"✅ — включена, ➕ — можно добавить\n"
        f"Выбрано: <b>{len(selected)}</b>\n"
        f"{THICK_LINE}\n"
        f"Нажмите, чтобы добавить/убрать:"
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


@router.callback_query(F.data == "pm_cards_noop")
async def pm_cards_noop(callback: CallbackQuery) -> None:
    await callback.answer()


@router.callback_query(F.data.startswith("pm_cards_page:"))
async def pm_cards_page(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    code = pending_promo_edit.get(callback.from_user.id)
    if not code:
        await callback.answer("❌ Сессия истекла")
        return
    try:
        page = int(callback.data.split(":", 1)[1])
    except Exception:
        await callback.answer("❌ Ошибка")
        return
    await callback.answer()
    await show_promo_edit_cards_picker(callback.message.chat.id, code, page,
                                        message_id=callback.message.message_id)


@router.callback_query(F.data.startswith("pm_cards_pick:"))
async def pm_cards_pick(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    code = pending_promo_edit.get(callback.from_user.id)
    if not code or code not in promo_codes:
        await callback.answer("❌ Сессия истекла")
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
    selected = list(promo_codes[code].get("cards", []))

    if card_name in selected:
        selected.remove(card_name)
        await callback.answer(f"➖ Убрана: {card_name}")
    else:
        selected.append(card_name)
        await callback.answer(f"➕ Добавлена: {card_name}")

    promo_codes[code]["cards"] = selected
    promo_codes[code].pop("card", None)
    save_promos()

    await show_promo_edit_cards_picker(callback.message.chat.id, code, 0,
                                        message_id=callback.message.message_id)


@router.callback_query(F.data == "pm_cards_back")
async def pm_cards_back(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    code = pending_promo_edit.get(callback.from_user.id)
    await callback.answer()
    if code and code in promo_codes:
        await show_promo_edit(callback.message.chat.id, callback.from_user.id,
                              callback.message.message_id)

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
    if not isinstance(used_by, list):
        used_by = []

    del promo_codes[code]
    save_promos()

    removed = 0
    if is_yt and used_by:
        for uid in set(used_by):
            if uid in youtuber_activated_by:
                youtuber_activated_by.discard(uid)
                removed += 1
        save_youtuber_users()

        # Уведомляем ютуберов
        for uid in set(used_by):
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
    
    
# ============ АПГРЕЙД ============

def _show_upgrade_menu_text(user_id: int) -> str:
    """Формирует текст меню апгрейда."""
    coins = user_coins.get(user_id, 0)

    cd_lvl = get_upgrade_level(user_id, "cooldown")
    co_lvl = get_upgrade_level(user_id, "coins")
    ex_lvl = get_upgrade_level(user_id, "exp")

    cd_max = get_upgrade_max_level("cooldown")
    co_max = get_upgrade_max_level("coins")
    ex_max = get_upgrade_max_level("exp")

    cd_cost = get_upgrade_cost("cooldown", cd_lvl) if cd_lvl < cd_max else "ПРОЙДЕНО"
    co_cost = get_upgrade_cost("coins", co_lvl) if co_lvl < co_max else "ПРОЙДЕНО"
    ex_cost = get_upgrade_cost("exp", ex_lvl) if ex_lvl < ex_max else "ПРОЙДЕНО"

    cd_bonus = int(get_upgrade_bonus(user_id, "cooldown") * 100)
    co_bonus = int(get_upgrade_bonus(user_id, "coins") * 100)
    ex_bonus = int(get_upgrade_bonus(user_id, "exp") * 100)

    def fmt(cost):
        return cost if isinstance(cost, str) else f"{cost:,}"

    return (
        f"⚡ <b>ПРОКАЧКА</b>\n"
        f"{THICK_LINE}\n"
        f"💸 Ваши монеты: <b>{coins:,}</b>\n\n"
        f"🔹 <b>Кулдаун карт</b> — ур. {cd_lvl}/{cd_max}\n"
        f"   Бонус: <b>−{cd_bonus}%</b>\n"
        f"   Следующий: <b>{fmt(cd_cost)}</b>\n\n"
        f"🔹 <b>Монетки</b> — ур. {co_lvl}/{co_max}\n"
        f"   Бонус: <b>+{co_bonus}%</b>\n"
        f"   Следующий: <b>{fmt(co_cost)}</b>\n\n"
        f"🔹 <b>Опыт</b> — ур. {ex_lvl}/{ex_max}\n"
        f"   Бонус: <b>+{ex_bonus}%</b>\n"
        f"   Следующий: <b>{fmt(ex_cost)}</b>\n"
        f"{THICK_LINE}\n"
        f"Выберите, что прокачать:"
    )


def _upgrade_menu_kb(user_id: int) -> InlineKeyboardMarkup:
    cd_lvl = get_upgrade_level(user_id, "cooldown")
    co_lvl = get_upgrade_level(user_id, "coins")
    ex_lvl = get_upgrade_level(user_id, "exp")

    cd_max = get_upgrade_max_level("cooldown")
    co_max = get_upgrade_max_level("coins")
    ex_max = get_upgrade_max_level("exp")

    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text=get_button("upgrade_cooldown", lvl=cd_lvl, max=cd_max),
            callback_data=f"upg_cooldown:{user_id}",
        )],
        [InlineKeyboardButton(
            text=get_button("upgrade_coins", lvl=co_lvl, max=co_max),
            callback_data=f"upg_coins:{user_id}",
        )],
        [InlineKeyboardButton(
            text=get_button("upgrade_exp", lvl=ex_lvl, max=ex_max),
            callback_data=f"upg_exp:{user_id}",
        )],
        [InlineKeyboardButton(
            text=get_button("upgrade_close"),
            callback_data=f"upg_close:{user_id}",
        )],
    ])


@router.message(Command("upgrade", "upgrades"))
@router.message(F.text.lower().in_({"прокачка", "апгрейд"}))
async def upgrade_command(message: Message) -> None:
    if not is_feature_enabled("upgrade", message.from_user.id):
        return
    user_id = message.from_user.id
    log_activity(user_id)

    # Инициализация
    if user_id not in user_upgrades:
        user_upgrades[user_id] = {"cooldown": 0, "coins": 0, "exp": 0}
        save_upgrades()
    if user_id not in user_coins:
        user_coins[user_id] = 0
        save_coins()

    text = _show_upgrade_menu_text(user_id)
    kb = _upgrade_menu_kb(user_id)
    await message.answer(text, reply_markup=kb, parse_mode=ParseMode.HTML)


@router.callback_query(F.data.startswith("upg_") & ~F.data.startswith("upg_close"))
async def upgrade_callback(callback: CallbackQuery) -> None:
    try:
        parts = callback.data.split(":")
        if len(parts) < 2:
            await callback.answer("❌ Ошибка")
            return
        action = parts[0].replace("upg_", "")
        owner_id = int(parts[1])
    except Exception:
        await callback.answer("❌ Ошибка", show_alert=True)
        return

    if callback.from_user.id != owner_id:
        await callback.answer(get_text("wrong_user"), show_alert=True)
        return

    user_id = callback.from_user.id

    if action not in ("cooldown", "coins", "exp"):
        await callback.answer("❌ Неизвестная ветка", show_alert=True)
        return

    # Инициализация
    if user_id not in user_upgrades:
        user_upgrades[user_id] = {"cooldown": 0, "coins": 0, "exp": 0}
    if user_id not in user_coins:
        user_coins[user_id] = 0

    lvl = user_upgrades[user_id].get(action, 0)
    max_lvl = get_upgrade_max_level(action)

    if lvl >= max_lvl:
        await callback.answer("🏅 Максимальный уровень!", show_alert=True)
        return

    cost = get_upgrade_cost(action, lvl)

    if user_coins[user_id] < cost:
        await callback.answer(
            f"❌ Нужно {cost:,} монет.\nУ вас: {user_coins[user_id]:,}",
            show_alert=True,
        )
        return

    # Списываем и повышаем уровень
    user_coins[user_id] -= cost
    user_upgrades[user_id][action] = lvl + 1
    save_coins()
    save_upgrades()

    names = {"cooldown": "⏱ Кулдаун", "coins": "💸 Монетки", "exp": "💎 Опыт"}
    bonus = get_upgrade_bonus(user_id, action)
    sign = "−" if action == "cooldown" else "+"

    log_action(user_id, "Прокачал", f"{action} → ур.{lvl + 1} (−{cost})")

    await callback.answer(
        f"✅ {names[action]} → ур. {lvl + 1} ({sign}{int(bonus * 100)}%)",
        show_alert=True,
    )

    # Обновляем сообщение
    text = _show_upgrade_menu_text(user_id)
    kb = _upgrade_menu_kb(user_id)
    try:
        await callback.message.edit_text(text, reply_markup=kb, parse_mode=ParseMode.HTML)
    except Exception:
        pass


@router.callback_query(F.data.startswith("upg_close:"))
async def upgrade_close(callback: CallbackQuery) -> None:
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
        
        
# ============ ТРЕЙД ============

def _parse_trade_command(text: str):
    """Парсит «дать @user 100 М» / «дать 100 О» / «Дать 100 м»."""
    if not text:
        return None
    m = TRADE_TRIGGER_RE.match(text.strip())
    if not m:
        return None
    target_username = m.group(1)
    try:
        amount = int(m.group(2))
    except ValueError:
        return None
    letter = m.group(3).upper()
    if letter in ("М", "M"):
        currency = "coins"
    elif letter in ("О", "O"):
        currency = "exp"
    else:
        return None
    return target_username, amount, currency


async def _find_user_by_username(username: str) -> int | None:
    """Ищет игрока по @username. Сначала прямой запрос к Telegram, потом перебор."""
    if not username:
        return None

    # Прямой запрос (работает для публичных @username)
    uname_clean = username.lstrip("@")
    if uname_clean:
        try:
            ch = await bot.get_chat(f"@{uname_clean}")
            return ch.id
        except Exception:
            pass

    # Fallback — перебор по сохранённым
    uname = uname_clean.lower()
    all_uids = set(user_coins.keys()) | set(user_exp.keys()) | set(user_cards.keys())
    for uid in all_uids:
        try:
            ch = await bot.get_chat(uid)
            if ch.username and ch.username.lower() == uname:
                return uid
        except Exception:
            continue
    return None


def _do_trade_currency(from_id: int, to_id: int, amount: int, currency: str) -> tuple[bool, str]:
    """Перевод валюты. Возвращает (успех, сообщение/метка)."""
    if from_id == to_id:
        return False, "❌ Нельзя передать самому себе."
    if amount <= 0:
        return False, "❌ Сумма должна быть больше 0."

    if currency == "coins":
        balance = user_coins.get(from_id, 0)
        if balance < amount:
            return False, f"❌ Недостаточно монет.\nУ вас: <b>{balance:,}</b>\nНужно: <b>{amount:,}</b>"
        user_coins[from_id] = balance - amount
        user_coins[to_id] = user_coins.get(to_id, 0) + amount
        save_coins()
        cur_label = "💸 монеты"
    elif currency == "exp":
        balance = user_exp.get(from_id, 0)
        if balance < amount:
            return False, f"❌ Недостаточно опыта.\nУ вас: <b>{balance:,}</b>\nНужно: <b>{amount:,}</b>"
        user_exp[from_id] = balance - amount
        user_exp[to_id] = user_exp.get(to_id, 0) + amount
        save_exp()
        cur_label = "💎 опыт"
    else:
        return False, "❌ Неизвестная валюта."

    log_action(from_id, "Трейд (отдал)", f"{amount} {currency} → {to_id}")
    log_action(to_id, "Трейд (получил)", f"{amount} {currency} ← {from_id}")

    return True, cur_label


@router.message(Command("trade", "трейд"))
async def trade_help_command(message: Message) -> None:
    if not is_feature_enabled("trade", message.from_user.id):
        return
    text = (
        f"💱 <b>ТРЕЙД</b>\n"
        f"{THICK_LINE}\n"
        f"<b>💸 Монеты / 💎 Опыт</b>\n\n"
        f"<i>Ответь</i> на сообщение игрока и напиши:\n"
        f"<code>Дать 100 М</code> — 100 монет\n"
        f"<code>Дать 100 О</code> — 100 опыта\n\n"
        f"Или укажи ник:\n"
        f"<code>Дать @username 100 М</code>\n"
        f"<code>Дать @username 100 О</code>\n"
        f"{THICK_LINE}\n"
        f"<b>🃏 Карточки</b>\n"
        f"<i>Ответь</i> на сообщение игрока и напиши:\n"
        f"<code>дать карточку</code>\n"
        f"или\n"
        f"<code>дать карточку @username</code>\n"
        f"{THICK_LINE}\n"
        f"<b>Обозначения:</b>\n"
        f"• <b>М</b> — монетки (💸)\n"
        f"• <b>О</b> — опыт (💎)"
    )
    await message.reply(text, parse_mode=ParseMode.HTML)


# ⚠️ ФИКС: используем TRADE_CURRENCY_PATTERN (с IGNORECASE)
@router.message(F.text.regexp(TRADE_CURRENCY_PATTERN))
async def trade_currency_command(message: Message) -> None:
    """Обработчик «дать 100 М» / «Дать @user 100 О» (регистр не важен)."""
    if not is_feature_enabled("trade", message.from_user.id):
        return
    parsed = _parse_trade_command(message.text)
    if not parsed:
        return

    user_id = message.from_user.id
    target_username, amount, currency = parsed
    target_id = None
    target_name = None

    # Приоритет — reply
    if message.reply_to_message and message.reply_to_message.from_user:
        target_id = message.reply_to_message.from_user.id
        target_name = message.reply_to_message.from_user.first_name or f"ID {target_id}"
    elif target_username:
        target_id = await _find_user_by_username(target_username)
        if target_id is None:
            await message.reply(
                f"❌ Пользователь <b>@{escape_html(target_username)}</b> не найден.\n\n"
                f"<i>Попроси его написать боту или ответь на его сообщение.</i>",
                parse_mode=ParseMode.HTML,
            )
            return
        try:
            ch = await bot.get_chat(target_id)
            target_name = ch.first_name or f"ID {target_id}"
        except Exception:
            target_name = f"ID {target_id}"
    else:
        await message.reply(
            f"⚠️ <b>Ответь на сообщение игрока</b> или укажи его <code>@username</code>.\n\n"
            f"<b>Примеры:</b>\n"
            f"<code>Дать 100 М</code> (reply)\n"
            f"<code>Дать @user 100 М</code>",
            parse_mode=ParseMode.HTML,
        )
        return

    # Проверки
    if target_id == user_id:
        await message.reply("❌ Нельзя передать самому себе.")
        return
    try:
        me = await bot.get_me()
        if me.id == target_id:
            await message.reply("❌ Нельзя передать боту.")
            return
    except Exception:
        pass

    ok, result = _do_trade_currency(user_id, target_id, amount, currency)

    if not ok:
        await message.reply(result, parse_mode=ParseMode.HTML)
        return

    cur_label = result

    target_link = (
        f'<a href="tg://user?id={target_id}">{escape_html(target_name or "игрок")}</a>'
    )

    await message.reply(
        f"✅ <b>Перевод выполнен!</b>\n"
        f"{THICK_LINE}\n"
        f"👤 Получатель: {target_link}\n"
        f"💠 Валюта: {cur_label}\n"
        f"🔢 Сумма: <b>{amount:,}</b>",
        parse_mode=ParseMode.HTML,
    )

# ============ ТРЕЙД КАРТ ============

CARDS_TRADE_TRIGGERS = (
    "дать карточку", "дать карту",
    "передать карточку", "передать карту",
)

# Кэш текущих сессий трейда карт: {user_id: {"target_id", "target_name", "page"}}
pending_card_trades: dict = {}

TRADES_PER_PAGE = 7


@router.message(F.text.lower().in_(CARDS_TRADE_TRIGGERS) | F.text.lower().startswith("дать карточку @") | F.text.lower().startswith("дать карту @"))
async def trade_card_trigger(message: Message) -> None:
    if not is_feature_enabled("trade", message.from_user.id):
        return
    user_id = message.from_user.id
    target_id = None
    target_name = None

    if message.reply_to_message and message.reply_to_message.from_user:
        target_id = message.reply_to_message.from_user.id
        target_name = message.reply_to_message.from_user.first_name or f"ID {target_id}"
    else:
        parts = (message.text or "").split()
        for p in parts[1:]:
            if p.startswith("@"):
                target_id = await _find_user_by_username(p)
                if target_id:
                    try:
                        ch = await bot.get_chat(target_id)
                        target_name = ch.first_name or p
                    except Exception:
                        target_name = p
                break

    if not target_id:
        await message.reply(
            f"⚠️ <b>Ответь на сообщение игрока</b> или укажи <code>@username</code>.\n\n"
            f"<b>Пример:</b>\n"
            f"<code>дать карточку @user</code>\n"
            f"или reply + <code>дать карточку</code>",
            parse_mode=ParseMode.HTML,
        )
        return

    if target_id == user_id:
        await message.reply("❌ Нельзя передать самому себе.")
        return

    try:
        me = await bot.get_me()
        if me.id == target_id:
            await message.reply("❌ Нельзя передать боту.")
            return
    except Exception:
        pass

    inv = _inventory_counts(user_id)
    if not inv:
        await message.reply("📭 У вас нет карточек для передачи.")
        return

    pending_card_trades[user_id] = {
        "target_id": target_id,
        "target_name": target_name,
        "page": 0,
    }

    await _show_trade_cards_page(message.chat.id, user_id, page=0)


async def _show_trade_cards_page(chat_id: int, user_id: int,
                                  page: int = 0,
                                  message_id: int | None = None) -> None:
    if user_id not in pending_card_trades:
        return

    session = pending_card_trades[user_id]
    target_name = session["target_name"]

    inv = _inventory_counts(user_id)
    if not inv:
        await bot.send_message(chat_id, "📭 У вас нет карточек для передачи.")
        pending_card_trades.pop(user_id, None)
        return

    items = sorted(inv.items(), key=lambda x: x[0])
    total_items = len(items)
    total_pages = max(1, (total_items + TRADES_PER_PAGE - 1) // TRADES_PER_PAGE)
    page = max(0, min(page, total_pages - 1))
    session["page"] = page
    start = page * TRADES_PER_PAGE
    page_items = items[start:start + TRADES_PER_PAGE]

    markup = InlineKeyboardMarkup(inline_keyboard=[])
    for idx_in_page, (card_name, count) in enumerate(page_items):
        global_idx = start + idx_in_page
        rarity = get_card_rarity(card_name)
        emoji = (get_rarity(rarity) or {}).get("emoji", "⚪")
        icon = get_card_media_icon(card_name)
        markup.inline_keyboard.append([InlineKeyboardButton(
            text=f"{icon} {emoji} {card_name} [{rarity}] — {count} шт.",
            callback_data=f"tc_pick:{user_id}:{global_idx}",
        )])

    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton(text="◀️", callback_data=f"tc_nav:{user_id}:{page - 1}"))
    nav.append(InlineKeyboardButton(text=f"{page + 1}/{total_pages}", callback_data="tc_noop"))
    if page < total_pages - 1:
        nav.append(InlineKeyboardButton(text="▶️", callback_data=f"tc_nav:{user_id}:{page + 1}"))
    if nav:
        markup.inline_keyboard.append(nav)

    markup.inline_keyboard.append([InlineKeyboardButton(
        text="❌ Отмена", callback_data=f"tc_cancel:{user_id}"
    )])

    text = (
        f"🎁 <b>Выбери карту для передачи</b>\n"
        f"👤 Получатель: <b>{escape_html(target_name or 'игрок')}</b>\n"
        f"{THICK_LINE}\n"
        f"📄 Страница {page + 1}/{total_pages}\n"
        f"🃏 Всего карточек: {total_items}\n"
        f"{THICK_LINE}\n"
        f"Нажми на карточку, чтобы передать её."
    )

    if message_id:
        try:
            await bot.edit_message_text(text, chat_id=chat_id, message_id=message_id,
                                        reply_markup=markup, parse_mode=ParseMode.HTML)
            return
        except Exception:
            pass
    await bot.send_message(chat_id, text, reply_markup=markup, parse_mode=ParseMode.HTML)


@router.callback_query(F.data == "tc_noop")
async def tc_noop(callback: CallbackQuery) -> None:
    await callback.answer()


@router.callback_query(F.data.startswith("tc_nav:"))
async def tc_nav(callback: CallbackQuery) -> None:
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

    if owner_id not in pending_card_trades:
        await callback.answer("❌ Сессия истекла", show_alert=True)
        return

    pending_card_trades[owner_id]["page"] = page
    await callback.answer()
    await _show_trade_cards_page(callback.message.chat.id, owner_id, page=page,
                                  message_id=callback.message.message_id)


@router.callback_query(F.data.startswith("tc_cancel:"))
async def tc_cancel(callback: CallbackQuery) -> None:
    try:
        owner_id = int(callback.data.split(":", 1)[1])
    except Exception:
        await callback.answer("❌ Ошибка", show_alert=True)
        return

    if callback.from_user.id != owner_id:
        await callback.answer(get_text("wrong_user"), show_alert=True)
        return

    pending_card_trades.pop(owner_id, None)
    await callback.answer("❌ Отменено")
    try:
        await callback.message.delete()
    except Exception:
        pass


@router.callback_query(F.data.startswith("tc_pick:"))
async def tc_pick(callback: CallbackQuery) -> None:
    try:
        _, owner_str, idx_str = callback.data.split(":")
        owner_id = int(owner_str)
        global_idx = int(idx_str)
    except Exception:
        await callback.answer("❌ Ошибка", show_alert=True)
        return

    if callback.from_user.id != owner_id:
        await callback.answer(get_text("wrong_user"), show_alert=True)
        return

    if owner_id not in pending_card_trades:
        await callback.answer("❌ Сессия истекла", show_alert=True)
        return

    session = pending_card_trades[owner_id]
    target_id = session["target_id"]
    target_name = session["target_name"]

    inv = _inventory_counts(owner_id)
    items = sorted(inv.items(), key=lambda x: x[0])

    if global_idx < 0 or global_idx >= len(items):
        await callback.answer("❌ Карточка не найдена!", show_alert=True)
        return

    card_name, count = items[global_idx]
    if count <= 0 or card_name not in user_cards.get(owner_id, []):
        await callback.answer("❌ Карточки нет!", show_alert=True)
        return

    # Передаём
    user_cards[owner_id].remove(card_name)
    user_cards.setdefault(target_id, []).append(card_name)
    save_user_cards()

    log_action(owner_id, "Трейд карты (отдал)", f"{card_name} → {target_id}")
    log_action(target_id, "Трейд карты (получил)", f"{card_name} ← {owner_id}")

    rarity = get_card_rarity(card_name)
    emoji = (get_rarity(rarity) or {}).get("emoji", "⚪")
    icon = get_card_media_icon(card_name)
    remaining = user_cards.get(owner_id, []).count(card_name)

    await callback.answer("✅ Карточка передана!", show_alert=True)

    target_link = f'{escape_html(target_name or "игрок")} (<a href="tg://user?id={target_id}">ID {target_id}</a>)'

    text = (
        f"✅ <b>Перевод карточки выполнен!</b>\n"
        f"{THICK_LINE}\n"
        f"👤 Получатель: {target_link}\n"
        f"🃏 Карточка: {icon} {emoji} <b>{escape_html(card_name)}</b>\n"
        f"🎨 Редкость: <b>{rarity}</b>\n"
        f"{THICK_LINE}\n"
        f"📦 У вас осталось: <b>{remaining} шт.</b>"
    )
    try:
        await bot.edit_message_text(text, chat_id=callback.message.chat.id,
                                     message_id=callback.message.message_id,
                                     parse_mode=ParseMode.HTML)
    except Exception:
        await bot.send_message(callback.message.chat.id, text, parse_mode=ParseMode.HTML)

    pending_card_trades.pop(owner_id, None)
    
    
# ============ СТАТИСТИКА: ХЕЛПЕРЫ ============

medals_list = ["🥇", "🥈", "🥉"]


def _all_players_ids() -> set:
    """Все известные ID игроков."""
    ids = set()
    ids.update(user_coins.keys())
    ids.update(user_cards.keys())
    ids.update(user_exp.keys())
    ids.update(user_upgrades.keys())
    ids.update(user_vip.keys())
    ids.update(user_vip_promos.keys())
    ids.update(user_bonus.keys())
    return ids


def _get_economy_stats() -> dict:
    total_coins = sum(user_coins.values())
    total_exp = sum(user_exp.values())
    total_users = len(_all_players_ids())
    avg_coins = total_coins // total_users if total_users else 0
    return {
        "total_coins": total_coins,
        "total_exp": total_exp,
        "total_users": total_users,
        "avg_coins": avg_coins,
    }


def _get_rarity_stats() -> dict:
    """Сколько карт каждой редкости в обороте."""
    stats = {r: 0 for r in get_rarities().keys()}
    for cards in user_cards.values():
        for c in cards:
            r = get_card_rarity(c)
            if r in stats:
                stats[r] += 1
    return stats


def _get_top_players(field: str, limit: int = 5) -> list:
    """Топ игроков по полю."""
    if field == "coins":
        data = user_coins
    elif field == "exp":
        data = user_exp
    else:
        return []

    sorted_list = sorted(data.items(), key=lambda x: x[1], reverse=True)[:limit]
    return list(sorted_list)


def _get_top_by_cards(limit: int = 5) -> list:
    """Топ по количеству уникальных карт."""
    counts = []
    for uid, cards in user_cards.items():
        unique = len(set(cards))
        if unique > 0:
            counts.append((uid, unique))
    counts.sort(key=lambda x: x[1], reverse=True)
    return counts[:limit]


def _get_top_by_upgrade(limit: int = 5) -> list:
    """Топ по сумме уровней прокачки."""
    scores = []
    for uid, upg in user_upgrades.items():
        total_lvl = sum(upg.values())
        if total_lvl > 0:
            scores.append((uid, total_lvl))
    scores.sort(key=lambda x: x[1], reverse=True)
    return scores[:limit]


async def _get_user_display(uid: int) -> str:
    """Имя игрока для отображения (с @username)."""
    try:
        ch = await bot.get_chat(uid)
        name = ch.first_name or f"ID {uid}"
        if ch.username:
            name += f" (@{ch.username})"
        return name
    except Exception:
        return f"ID {uid}"


async def _get_user_display_short(uid: int) -> str:
    """Только имя, без @username (для топов, концепт 1)."""
    try:
        ch = await bot.get_chat(uid)
        return ch.first_name or f"ID {uid}"
    except Exception:
        return f"ID {uid}"

# ============ СТАТИСТИКА: МЕНЮ ============

@router.callback_query(F.data == "adm_stats_menu")
async def adm_stats_menu(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()

    econ = _get_economy_stats()
    online = len(get_online_players(15))
    open_reports = len([r for r in reports if r.get("status") == "open"])

    text = (
        f"📊 <b>СТАТИСТИКА</b>\n"
        f"{THICK_LINE}\n"
        f"👥 Игроков: <b>{econ['total_users']:,}</b>\n"
        f"🟢 Онлайн: <b>{online}</b>\n"
        f"🃏 Карт в базе: <b>{len(cards_db)}</b>\n"
        f"💬 Чатов: <b>{len(chat_activity)}</b>\n"
        f"⚠️ Жалоб открытых: <b>{open_reports}</b>\n"
        f"{THICK_LINE}\n"
        f"Выберите раздел:"
    )

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📈 Общая статистика", callback_data="adm_stats_general")],
        [InlineKeyboardButton(text="🎲 Редкости", callback_data="adm_stats_rarity")],
        [InlineKeyboardButton(text="🏆 Топы игроков", callback_data="adm_stats_top")],
        [InlineKeyboardButton(text="💰 Игроки в минусе", callback_data="adm_stats_negative")],
        [InlineKeyboardButton(text="💬 Активность чатов", callback_data="adm_stats_chats")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="adm_back")],
    ])
    try:
        await callback.message.edit_text(text, reply_markup=kb, parse_mode=ParseMode.HTML)
    except Exception:
        await callback.message.answer(text, reply_markup=kb, parse_mode=ParseMode.HTML)

# ============ СТАТИСТИКА: ОБЩАЯ ============

@router.callback_query(F.data == "adm_stats_general")
async def adm_stats_general(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()

    econ = _get_economy_stats()
    total_users = econ["total_users"]
    total_coins = econ["total_coins"]
    total_exp = econ["total_exp"]
    avg_coins = econ["avg_coins"]

    total_vip = len(user_vip) + len(user_vip_promos)
    online_count = len(get_online_players(minutes=15))
    total_chats = len(chat_activity)

    # Топ-1 по монетам
    top_coins = _get_top_players("coins", 1)
    top_coins_name = "—"
    if top_coins:
        top_coins_name = await _get_user_display(top_coins[0][0])
        top_coins_name = f"{escape_html(top_coins_name)} ({top_coins[0][1]:,})"

    # Самый активный чат
    top_chat_name = "—"
    top_chat_msgs = 0
    if chat_activity:
        for cid, data in chat_activity.items():
            msgs = data.get("messages", 0)
            if msgs > top_chat_msgs:
                top_chat_msgs = msgs
                top_chat_name = data.get("title", f"Чат {cid}")

    # Ивенты
    active_events = get_active_events()
    events_text = ", ".join(e.get("name", "?") for e in active_events) if active_events else "нет"

    # Жалобы
    open_reports = len([r for r in reports if r.get("status") == "open"])

    text = (
        f"📊 <b>ОБЩАЯ СТАТИСТИКА</b>\n"
        f"{THICK_LINE}\n"
        f"👥 <b>Игроки:</b>\n"
        f"<blockquote>"
        f"Всего: <b>{total_users:,}</b>\n"
        f"Онлайн (15 мин): <b>{online_count}</b>\n"
        f"С VIP: <b>{total_vip}</b>\n"
        f"</blockquote>\n"
        f"💰 <b>Экономика:</b>\n"
        f"<blockquote>"
        f"💸 Монет в обороте: <b>{total_coins:,}</b>\n"
        f"💎 Опыта в обороте: <b>{total_exp:,}</b>\n"
        f"📊 Средний баланс: <b>{avg_coins:,}</b>\n"
        f"🏆 Богатейший: <b>{top_coins_name}</b>\n"
        f"</blockquote>\n"
        f"🃏 <b>Карточки:</b>\n"
        f"<blockquote>"
        f"В базе: <b>{len(cards_db)}</b>\n"
        f"Редкостей: <b>{len(get_rarities())}</b>\n"
        f"</blockquote>\n"
        f"💬 <b>Чаты:</b>\n"
        f"<blockquote>"
        f"Всего: <b>{total_chats}</b>\n"
        f"Топ: <b>{escape_html(top_chat_name)}</b> ({top_chat_msgs:,} сообщ.)\n"
        f"</blockquote>\n"
        f"🎁 <b>Разное:</b>\n"
        f"<blockquote>"
        f"Промокодов: <b>{len(promo_codes)}</b>\n"
        f"Жалоб открытых: <b>{open_reports}</b>\n"
        f"Заблокировано: <b>{len(blocked_users)}</b>\n"
        f"Активные ивенты: <b>{escape_html(events_text)}</b>\n"
        f"Движуха: <b>{'✅ АКТИВНА' if is_movement_active() else '❌ выкл'}</b>\n"
        f"</blockquote>\n"
        f"{THICK_LINE}"
    )

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 К статистике", callback_data="adm_stats_menu")],
    ])
    try:
        await callback.message.edit_text(text, reply_markup=kb, parse_mode=ParseMode.HTML)
    except Exception:
        await callback.message.answer(text, reply_markup=kb, parse_mode=ParseMode.HTML)

# ============ СТАТИСТИКА: РЕДКОСТИ ============

@router.callback_query(F.data == "adm_stats_rarity")
async def adm_stats_rarity(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()

    stats = _get_rarity_stats()
    total = sum(stats.values()) or 1

    lines = []
    for rarity, info in get_rarities().items():
        emoji = info.get("emoji", "❔")
        count = stats.get(rarity, 0)
        pct = count * 100 / total
        chance = info.get("chance", 0)
        avg_exp = (info.get("exp", [0, 0])[0] + info.get("exp", [0, 0])[1]) // 2
        avg_coins = (info.get("coins", [0, 0])[0] + info.get("coins", [0, 0])[1]) // 2
        lines.append(
            f"{emoji} <b>{rarity}</b>\n"
            f"   🃏 В обороте: <b>{count:,}</b> ({pct:.1f}%)\n"
            f"   🎲 Шанс: <b>{chance}%</b>\n"
            f"   💎 ~{avg_exp} | 💸 ~{avg_coins}"
        )

    text = (
        f"🎲 <b>СТАТИСТИКА РЕДКОСТЕЙ</b>\n"
        f"{THICK_LINE}\n"
        f"Всего карт в обороте: <b>{total:,}</b>\n"
        f"{THICK_LINE}\n"
        + "\n".join(lines) +
        f"\n{THICK_LINE}"
    )

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 К статистике", callback_data="adm_stats_menu")],
    ])
    try:
        await callback.message.edit_text(text, reply_markup=kb, parse_mode=ParseMode.HTML)
    except Exception:
        await callback.message.answer(text, reply_markup=kb, parse_mode=ParseMode.HTML)

# ============ СТАТИСТИКА: ТОПЫ ============

@router.callback_query(F.data == "adm_stats_top")
async def adm_stats_top(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()

    async def build_top(data: list, suffix: str = "") -> str:
        if not data:
            return "   <i>пусто</i>"
        lines = []
        for i, (uid, value) in enumerate(data, 1):
            medal = medals_list[i - 1] if i <= 3 else f"{i}."
            name = await _get_user_display_short(uid)
            lines.append(f"   {medal} {escape_html(name)} — <b>{value:,}</b>{suffix}")
        return "\n".join(lines)

    top_coins = _get_top_players("coins", 5)
    top_exp = _get_top_players("exp", 5)
    top_cards = _get_top_by_cards(5)
    top_upgrade = _get_top_by_upgrade(5)

    text = (
        f"🏆 <b>ТОПЫ ИГРОКОВ</b>\n"
        f"{THICK_LINE}\n"
        f"💸 <b>По монетам:</b>\n"
        f"{await build_top(top_coins)}"
        f"\n{THICK_LINE}\n"
        f"💎 <b>По опыту:</b>\n"
        f"{await build_top(top_exp)}"
        f"\n{THICK_LINE}\n"
        f"🃏 <b>По картам (уникальных):</b>\n"
        f"{await build_top(top_cards, ' шт.')}"
        f"\n{THICK_LINE}\n"
        f"⚡ <b>По прокачке (сумма уровней):</b>\n"
        f"{await build_top(top_upgrade, ' ур.')}"
        f"\n{THICK_LINE}"
    )

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 К статистике", callback_data="adm_stats_menu")],
    ])
    try:
        await callback.message.edit_text(text, reply_markup=kb, parse_mode=ParseMode.HTML)
    except Exception:
        await callback.message.answer(text, reply_markup=kb, parse_mode=ParseMode.HTML)

# ============ СТАТИСТИКА: ИГРОКИ В МИНУСЕ (концепт 7) ============

@router.callback_query(F.data == "adm_stats_negative")
async def adm_stats_negative(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()

    neg_coins = [(uid, v) for uid, v in user_coins.items() if v < 0]
    neg_exp = [(uid, v) for uid, v in user_exp.items() if v < 0]

    if not neg_coins and not neg_exp:
        text = (
            f"💰 <b>ИГРОКИ В МИНУСЕ</b>\n"
            f"{THICK_LINE}\n"
            f"✅ Проблем не найдено.\n\n"
            f"<i>Все балансы корректны.</i>"
        )
    else:
        lines = []
        if neg_coins:
            lines.append(f"💸 <b>Отрицательные монеты ({len(neg_coins)}):</b>")
            for uid, v in neg_coins[:15]:
                name = await _get_user_display_short(uid)
                lines.append(f"   • {escape_html(name)} — <b>{v:,}</b>")
            if len(neg_coins) > 15:
                lines.append(f"   <i>...и ещё {len(neg_coins) - 15}</i>")

        if neg_exp:
            lines.append(f"\n💎 <b>Отрицательный опыт ({len(neg_exp)}):</b>")
            for uid, v in neg_exp[:15]:
                name = await _get_user_display_short(uid)
                lines.append(f"   • {escape_html(name)} — <b>{v:,}</b>")
            if len(neg_exp) > 15:
                lines.append(f"   <i>...и ещё {len(neg_exp) - 15}</i>")

        text = (
            f"💰 <b>ИГРОКИ В МИНУСЕ</b>\n"
            f"{THICK_LINE}\n"
            + "\n".join(lines) +
            f"\n{THICK_LINE}\n"
            f"<i>Это баг — в норме баланс не уходит в минус.</i>"
        )

    if len(text) > 4000:
        text = text[:4000] + "\n\n<i>...обрезано</i>"

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 К статистике", callback_data="adm_stats_menu")],
    ])
    try:
        await callback.message.edit_text(text, reply_markup=kb, parse_mode=ParseMode.HTML)
    except Exception:
        await callback.message.answer(text, reply_markup=kb, parse_mode=ParseMode.HTML)

# ============ СТАТИСТИКА: ЧАТЫ ============

@router.callback_query(F.data == "adm_stats_chats")
async def adm_stats_chats(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()

    if not chat_activity:
        text = (
            f"💬 <b>СТАТИСТИКА ЧАТОВ</b>\n{THICK_LINE}\n"
            f"📭 Данных пока нет.\n\n"
            f"<i>Активность начнёт появляться, когда бот будет в группах.</i>"
        )
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔙 К статистике", callback_data="adm_stats_menu")],
        ])
        try:
            await callback.message.edit_text(text, reply_markup=kb, parse_mode=ParseMode.HTML)
        except Exception:
            await callback.message.answer(text, reply_markup=kb, parse_mode=ParseMode.HTML)
        return

    chats = sorted(
        chat_activity.items(),
        key=lambda x: x[1].get("messages", 0),
        reverse=True
    )

    total_chats = len(chats)
    total_msgs = sum(d.get("messages", 0) for _, d in chats)
    total_users_in_chats = set()
    for _, d in chats:
        for uid in d.get("users", []):
            total_users_in_chats.add(uid)

    top_chats = chats[:10]
    lines = []
    for i, (cid, data) in enumerate(top_chats, 1):
        title = data.get("title", f"Чат {cid}")
        msgs = data.get("messages", 0)
        users_count = len(data.get("users", []))
        medal = medals_list[i - 1] if i <= 3 else f"{i}."
        lines.append(
            f"{medal} <b>{escape_html(title[:30])}</b>\n"
            f"   📨 {msgs:,} сообщ. | 👥 {users_count} юзеров"
        )

    text = (
        f"💬 <b>СТАТИСТИКА ЧАТОВ</b>\n"
        f"{THICK_LINE}\n"
        f"📊 Всего чатов: <b>{total_chats}</b>\n"
        f"📨 Всего сообщений: <b>{total_msgs:,}</b>\n"
        f"👥 Уникальных юзеров: <b>{len(total_users_in_chats)}</b>\n"
        f"{THICK_LINE}\n"
        f"<b>Топ-10 чатов:</b>\n"
        + "\n".join(lines) +
        f"\n{THICK_LINE}"
    )

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 К статистике", callback_data="adm_stats_menu")],
    ])
    try:
        await callback.message.edit_text(text, reply_markup=kb, parse_mode=ParseMode.HTML)
    except Exception:
        await callback.message.answer(text, reply_markup=kb, parse_mode=ParseMode.HTML)
        
        
# ============ ТОП ИГРОКОВ (/top) ============

@router.message(Command("top"))
@router.message(F.text.lower().in_({"топ", "рейтинг"}))
async def top_command(message: Message) -> None:
    if not is_feature_enabled("top", message.from_user.id):
        return
    user_id = message.from_user.id
    log_activity(user_id)

    medals = ["🥇", "🥈", "🥉"]

    async def build_top(data: list, suffix: str = "") -> str:
        if not data:
            return "   <i>Пока пусто</i>"
        lines = []
        for i, (uid, value) in enumerate(data, start=1):
            medal = medals[i - 1] if i <= 3 else f"{i}."
            # Концепт 1: без @, только имя
            name = await _get_user_display_short(uid)
            lines.append(f"{medal} {escape_html(name)} — <b>{value:,}</b>{suffix}")
        return "\n".join(lines)

    top_coins = _get_top_players("coins", 10)
    top_exp = _get_top_players("exp", 10)

    coins_text = await build_top(top_coins)
    exp_text = await build_top(top_exp)

    header = get_text("top_header")

    # Концепт 2: без топа по картам
    text = (
        f"{header}\n"
        f"{THICK_LINE}\n"
        f"💸 <b>ТОП ПО МОНЕТКАМ:</b>\n"
        f"<blockquote>{coins_text}</blockquote>\n"
        f"{THICK_LINE}\n"
        f"💎 <b>ТОП ПО ОПЫТУ:</b>\n"
        f"<blockquote>{exp_text}</blockquote>\n"
        f"{THICK_LINE}"
    )

    await message.answer(text, parse_mode=ParseMode.HTML,
                         reply_to_message_id=message.message_id)

# ============ СПИСОК ИГРОКОВ (АДМИН) ============

@router.callback_query(F.data == "adm_players_list")
async def adm_players_list(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()
    await show_players_list(callback.message.chat.id, 0,
                             message_id=callback.message.message_id)


async def show_players_list(chat_id: int, page: int = 0,
                             message_id: int | None = None) -> None:
    all_ids = sorted(_all_players_ids())
    if not all_ids:
        text = f"👥 <b>СПИСОК ИГРОКОВ</b>\n{THICK_LINE}\n📭 Пока пусто."
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔙 Назад", callback_data="adm_back")],
        ])
        if message_id:
            try:
                await bot.edit_message_text(text, chat_id=chat_id, message_id=message_id,
                                            reply_markup=kb, parse_mode=ParseMode.HTML)
                return
            except Exception:
                pass
        await bot.send_message(chat_id, text, reply_markup=kb, parse_mode=ParseMode.HTML)
        return

    total = len(all_ids)
    total_pages = max(1, (total + PLAYERS_LIST_PER_PAGE - 1) // PLAYERS_LIST_PER_PAGE)
    page = max(0, min(page, total_pages - 1))
    start = page * PLAYERS_LIST_PER_PAGE
    page_ids = all_ids[start:start + PLAYERS_LIST_PER_PAGE]

    buttons = []
    for uid in page_ids:
        try:
            ch = await bot.get_chat(uid)
            name = ch.first_name or f"ID {uid}"
            if ch.username:
                name += f" (@{ch.username})"
        except Exception:
            name = f"ID {uid}"

        coins = user_coins.get(uid, 0)
        exp = user_exp.get(uid, 0)
        vip_mark = " ⭐" if has_active_vip(uid) else ""
        ban_mark = " 🚫" if is_blocked(uid) else ""

        buttons.append([InlineKeyboardButton(
            text=f"{name}{vip_mark}{ban_mark} — 💸{coins:,} 💎{exp:,}",
            callback_data=f"plr_view:{uid}",
        )])

    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton(text="◀️", callback_data=f"pl_list:{page - 1}"))
    nav.append(InlineKeyboardButton(text=f"{page + 1}/{total_pages}", callback_data="pl_noop"))
    if page < total_pages - 1:
        nav.append(InlineKeyboardButton(text="▶️", callback_data=f"pl_list:{page + 1}"))
    if nav:
        buttons.append(nav)
    buttons.append([InlineKeyboardButton(text="🔙 Назад", callback_data="adm_back")])

    text = (
        f"👥 <b>СПИСОК ИГРОКОВ</b>\n"
        f"{THICK_LINE}\n"
        f"Всего: <b>{total}</b>\n"
        f"Страница: <b>{page + 1}/{total_pages}</b>\n"
        f"{THICK_LINE}\n"
        f"Нажмите на игрока, чтобы управлять:"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=buttons)

    if message_id:
        try:
            await bot.edit_message_text(text, chat_id=chat_id, message_id=message_id,
                                        reply_markup=kb, parse_mode=ParseMode.HTML)
            return
        except Exception:
            pass
    await bot.send_message(chat_id, text, reply_markup=kb, parse_mode=ParseMode.HTML)


@router.callback_query(F.data == "pl_noop")
async def pl_noop(callback: CallbackQuery) -> None:
    await callback.answer()


@router.callback_query(F.data.startswith("pl_list:"))
async def pl_list_nav(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    try:
        page = int(callback.data.split(":", 1)[1])
    except Exception:
        await callback.answer("❌ Ошибка")
        return
    await callback.answer()
    await show_players_list(callback.message.chat.id, page,
                             message_id=callback.message.message_id)


@router.callback_query(F.data.startswith("plr_view:"))
async def plr_view_from_list(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    try:
        target_id = int(callback.data.split(":", 1)[1])
    except Exception:
        await callback.answer("❌ Ошибка")
        return
    await callback.answer()
    try:
        await callback.message.delete()
    except Exception:
        pass
    await show_player_menu(callback.message.chat.id, target_id)

# ============ СПИСОК ЧАТОВ (АДМИН) ============

@router.callback_query(F.data == "adm_chats_list")
async def adm_chats_list(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()
    await show_chats_list(callback.message.chat.id, 0,
                           message_id=callback.message.message_id)


async def show_chats_list(chat_id: int, page: int = 0,
                          message_id: int | None = None) -> None:
    if not chat_activity:
        text = (
            f"💬 <b>СПИСОК ЧАТОВ</b>\n"
            f"{THICK_LINE}\n"
            f"📭 Пока пусто.\n\n"
            f"<i>Чаты появятся, когда бот будет добавлен в группы.</i>"
        )
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔙 Назад", callback_data="adm_back")],
        ])
        if message_id:
            try:
                await bot.edit_message_text(text, chat_id=chat_id, message_id=message_id,
                                            reply_markup=kb, parse_mode=ParseMode.HTML)
                return
            except Exception:
                pass
        await bot.send_message(chat_id, text, reply_markup=kb, parse_mode=ParseMode.HTML)
        return

    chats = sorted(
        chat_activity.items(),
        key=lambda x: x[1].get("messages", 0),
        reverse=True
    )

    total = len(chats)
    total_pages = max(1, (total + CHATS_LIST_PER_PAGE - 1) // CHATS_LIST_PER_PAGE)
    page = max(0, min(page, total_pages - 1))
    start = page * CHATS_LIST_PER_PAGE
    page_items = chats[start:start + CHATS_LIST_PER_PAGE]

    buttons = []
    for cid, data in page_items:
        title = data.get("title", f"Чат {cid}")
        msgs = data.get("messages", 0)
        users_count = len(data.get("users", []))
        buttons.append([InlineKeyboardButton(
            text=f"{title[:30]} — 📨{msgs:,} 👥{users_count}",
            callback_data=f"ch_view:{cid}",
        )])

    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton(text="◀️", callback_data=f"ch_list:{page - 1}"))
    nav.append(InlineKeyboardButton(text=f"{page + 1}/{total_pages}", callback_data="ch_noop"))
    if page < total_pages - 1:
        nav.append(InlineKeyboardButton(text="▶️", callback_data=f"ch_list:{page + 1}"))
    if nav:
        buttons.append(nav)
    buttons.append([InlineKeyboardButton(text="🔙 Назад", callback_data="adm_back")])

    text = (
        f"💬 <b>СПИСОК ЧАТОВ</b>\n"
        f"{THICK_LINE}\n"
        f"Всего: <b>{total}</b>\n"
        f"Страница: <b>{page + 1}/{total_pages}</b>\n"
        f"{THICK_LINE}\n"
        f"Нажмите на чат для подробностей:"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=buttons)

    if message_id:
        try:
            await bot.edit_message_text(text, chat_id=chat_id, message_id=message_id,
                                        reply_markup=kb, parse_mode=ParseMode.HTML)
            return
        except Exception:
            pass
    await bot.send_message(chat_id, text, reply_markup=kb, parse_mode=ParseMode.HTML)


@router.callback_query(F.data == "ch_noop")
async def ch_noop(callback: CallbackQuery) -> None:
    await callback.answer()


@router.callback_query(F.data.startswith("ch_list:"))
async def ch_list_nav(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    try:
        page = int(callback.data.split(":", 1)[1])
    except Exception:
        await callback.answer("❌ Ошибка")
        return
    await callback.answer()
    await show_chats_list(callback.message.chat.id, page,
                           message_id=callback.message.message_id)


@router.callback_query(F.data.startswith("ch_view:"))
async def ch_view_detail(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    try:
        cid = callback.data.split(":", 1)[1]
    except Exception:
        await callback.answer("❌ Ошибка")
        return

    if cid not in chat_activity:
        await callback.answer("❌ Чат не найден", show_alert=True)
        return

    data = chat_activity[cid]
    title = data.get("title", f"Чат {cid}")
    ctype = data.get("type", "?")
    msgs = data.get("messages", 0)
    users = data.get("users", [])
    hourly = data.get("hourly", {})

    hourly_sorted = sorted(
        [(int(h), c) for h, c in hourly.items()],
        key=lambda x: x[1], reverse=True
    )[:5]
    hourly_lines = [f"  • {h:02d}:00 — {c:,} сообщ." for h, c in hourly_sorted]
    hourly_text = "\n".join(hourly_lines) if hourly_lines else "  —"

    active_users_lines = []
    for uid_str in users[-10:]:
        try:
            uid = int(uid_str)
            ch = await bot.get_chat(uid)
            name = ch.first_name or f"ID {uid}"
            if ch.username:
                name += f" (@{ch.username})"
        except Exception:
            name = f"ID {uid_str}"
        active_users_lines.append(f"  • {escape_html(name)}")
    active_users_text = "\n".join(active_users_lines) if active_users_lines else "  —"

    try:
        members_count = await bot.get_chat_member_count(int(cid))
    except Exception:
        members_count = "—"

    type_emoji = {"group": "👥", "supergroup": "👥", "channel": "📢"}.get(ctype, "💬")

    text = (
        f"{type_emoji} <b>{escape_html(title[:60])}</b>\n"
        f"{THICK_LINE}\n"
        f"🆔 ID: <code>{cid}</code>\n"
        f"🏷 Тип: <b>{ctype}</b>\n"
        f"👥 Участников: <b>{members_count}</b>\n"
        f"📨 Сообщений учтено: <b>{msgs:,}</b>\n"
        f"👤 Уникальных активных: <b>{len(users)}</b>\n"
        f"{THICK_LINE}\n"
        f"⏰ <b>Топ часов активности:</b>\n"
        f"{hourly_text}\n"
        f"{THICK_LINE}\n"
        f"🔥 <b>Последние активные:</b>\n"
        f"{active_users_text}\n"
        f"{THICK_LINE}"
    )

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 К списку чатов", callback_data="adm_chats_list")],
    ])
    await callback.answer()
    try:
        await bot.edit_message_text(text, chat_id=callback.message.chat.id,
                                    message_id=callback.message.message_id,
                                    reply_markup=kb, parse_mode=ParseMode.HTML)
    except Exception:
        await bot.send_message(callback.message.chat.id, text,
                               reply_markup=kb, parse_mode=ParseMode.HTML)
                               
                               
# ============ АДМИН-ПАНЕЛЬ: ГЛАВНОЕ МЕНЮ ============

@router.message(Command("admin"))
async def admin_command(message: Message) -> None:
    if not is_admin(message.from_user.id):
        return
    await show_admin_menu(message)


async def show_admin_menu(message: Message) -> None:
    open_reports = len([r for r in reports if r.get("status") == "open"])
    reports_badge = f" ({open_reports})" if open_reports > 0 else ""

    text = "🛠️ <b>АДМИН-ПАНЕЛЬ</b>"
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🃏 Карты", callback_data="adm_cards_menu")],
        [InlineKeyboardButton(text="👤 Поиск игрока", callback_data="adm_players_menu")],
        [InlineKeyboardButton(text="📋 Список игроков", callback_data="adm_players_list")],
        [InlineKeyboardButton(text="📊 Статистика", callback_data="adm_stats_menu")],
        [InlineKeyboardButton(text="💬 Список чатов", callback_data="adm_chats_list")],
        [InlineKeyboardButton(text="⭐ VIP", callback_data="adm_vip_menu")],
        [InlineKeyboardButton(text="🎁 Промокоды", callback_data="adm_promo_menu")],
        [InlineKeyboardButton(text="🎉 Движуха", callback_data="adm_movement")],
        [InlineKeyboardButton(text="🎊 Ивенты", callback_data="adm_events_menu")],
        [InlineKeyboardButton(text=f"🚫 Модерация{reports_badge}", callback_data="adm_moder_menu")],
        [InlineKeyboardButton(text="⚙️ Механики", callback_data="adm_features")],
        [InlineKeyboardButton(text="📋 Белый список", callback_data="adm_wl_menu")],
        [InlineKeyboardButton(text="🔧 Тех. режим", callback_data="adm_tech_menu")],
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

# ============ ДВИЖУХА ============

@router.callback_query(F.data == "adm_movement")
async def adm_movement(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()

    if not is_feature_enabled("movement"):
        await callback.message.answer("❌ Механика «Движуха» выключена.")
        return

    await state.set_state(SettingsEdit.waiting_value)
    await state.update_data(setting_key="movement")

    if is_movement_active():
        remaining = get_movement_remaining()
        text = (
            f"🎉 <b>ДВИЖУХА АКТИВНА</b>\n"
            f"{THICK_LINE}\n"
            f"⏳ Осталось: <b>{format_time(remaining)}</b>\n"
            f"⏱ Кулдаун карт: <b>{get_movement_cooldown()}</b> сек\n"
            f"{THICK_LINE}\n"
            f"Введите <b>новое время</b> в секундах, чтобы перезапустить,\n"
            f"или <code>0</code> — чтобы остановить:\n\n"
            f"<i>Отмена: /cancel</i>"
        )
    else:
        text = (
            f"🎉 <b>ДВИЖУХА</b>\n"
            f"{THICK_LINE}\n"
            f"Во время движухи кулдаун карточек снижается\n"
            f"до <b>{get_movement_cooldown()}</b> секунд для всех игроков.\n"
            f"{THICK_LINE}\n"
            f"Введите длительность в <b>секундах</b>:\n"
            f"<i>Например: 60 = 1 минута, 300 = 5 минут</i>\n\n"
            f"<i>Отмена: /cancel</i>"
        )

    await callback.message.answer(text, parse_mode=ParseMode.HTML)

# ============ МОДЕРАЦИЯ: ГЛАВНОЕ МЕНЮ ============

@router.callback_query(F.data == "adm_moder_menu")
async def adm_moder_menu(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()

    open_reports = len([r for r in reports if r.get("status") == "open"])

    text = (
        f"🚫 <b>МОДЕРАЦИЯ</b>\n"
        f"{THICK_LINE}\n"
        f"🚫 Заблокировано: <b>{len(blocked_users)}</b>\n"
        f"⚠️ Жалоб открытых: <b>{open_reports}</b>\n"
        f"📜 Записей в истории блокировок: <b>{len(block_history)}</b>\n"
        f"{THICK_LINE}\n"
        f"Выберите действие:"
    )

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🚫 Заблокировать", callback_data="mod_block")],
        [InlineKeyboardButton(text="✅ Разблокировать", callback_data="mod_unblock")],
        [InlineKeyboardButton(text="📋 Список заблокированных", callback_data="mod_blocked_list")],
        [InlineKeyboardButton(text=f"⚠️ Жалобы ({open_reports})", callback_data="mod_reports")],
        [InlineKeyboardButton(text="📜 История блокировок", callback_data="mod_history")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="adm_back")],
    ])
    try:
        await callback.message.edit_text(text, reply_markup=kb, parse_mode=ParseMode.HTML)
    except Exception:
        await callback.message.answer(text, reply_markup=kb, parse_mode=ParseMode.HTML)

# ============ БЛОКИРОВКА ============

@router.callback_query(F.data == "mod_block")
async def mod_block_start(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()

    await state.set_state(PlayerManage.waiting_find)
    await state.update_data(mod_action="block")
    await callback.message.answer(
        f"🚫 <b>Блокировка игрока</b>\n{THICK_LINE}\n"
        f"Введите <b>ID</b> или <b>@username</b>:\n\n<i>Отмена: /cancel</i>",
        parse_mode=ParseMode.HTML,
    )


@router.callback_query(F.data == "mod_unblock")
async def mod_unblock_start(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()

    if not blocked_users:
        await callback.answer("📭 Список пуст", show_alert=True)
        return

    buttons = []
    for uid in list(blocked_users.keys())[:20]:
        try:
            ch = await bot.get_chat(uid)
            name = ch.first_name or f"ID {uid}"
        except Exception:
            name = f"ID {uid}"
        reason = get_block_reason(uid)
        buttons.append([InlineKeyboardButton(
            text=f"✅ {name} — {reason[:20]}",
            callback_data=f"mod_unblock_do:{uid}",
        )])
    buttons.append([InlineKeyboardButton(text="🔙 Назад", callback_data="adm_moder_menu")])

    await callback.message.answer(
        f"✅ <b>Разблокировать</b>\n{THICK_LINE}\nНажмите на игрока:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
        parse_mode=ParseMode.HTML,
    )


@router.callback_query(F.data.startswith("mod_unblock_do:"))
async def mod_unblock_do(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    try:
        uid = int(callback.data.split(":", 1)[1])
    except Exception:
        await callback.answer("❌ Ошибка")
        return

    if uid not in blocked_users:
        await callback.answer("❌ Не заблокирован", show_alert=True)
        return

    del blocked_users[uid]
    save_blocked_users()
    log_block_action(uid, callback.from_user.id, "unblock")
    log_action(callback.from_user.id, "Разблокировал (админ)", str(uid))

    await callback.answer(f"✅ ID {uid} разблокирован", show_alert=True)
    await adm_moder_menu(callback)


# ============ ЗАБЛОКИРОВАННЫЕ ============

@router.callback_query(F.data == "mod_blocked_list")
async def mod_blocked_list(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()

    if not blocked_users:
        await callback.answer("📭 Список пуст", show_alert=True)
        return

    lines = []
    for uid, data in list(blocked_users.items())[:30]:
        try:
            ch = await bot.get_chat(uid)
            name = ch.first_name or f"ID {uid}"
        except Exception:
            name = f"ID {uid}"
        reason = data.get("reason") or "без причины"
        until = data.get("until")
        until_text = ""
        if until:
            try:
                until_text = f" | до {parse_dt(until).strftime('%d.%m %H:%M')}"
            except Exception:
                pass
        lines.append(f"• <b>{escape_html(name)}</b> — {escape_html(reason)}{until_text}")

    text = (
        f"📋 <b>ЗАБЛОКИРОВАННЫЕ</b>\n"
        f"{THICK_LINE}\n"
        + "\n".join(lines) +
        f"\n{THICK_LINE}\nВсего: <b>{len(blocked_users)}</b>"
    )
    if len(text) > 4000:
        text = text[:4000] + "\n\n<i>...обрезано</i>"

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 Назад", callback_data="adm_moder_menu")],
    ])
    await callback.message.answer(text, reply_markup=kb, parse_mode=ParseMode.HTML)

# ============ ЖАЛОБЫ ============

@router.callback_query(F.data == "mod_reports")
async def mod_reports(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()

    open_list = [r for r in reports if r.get("status") == "open"]
    if not open_list:
        await callback.answer("📭 Открытых жалоб нет", show_alert=True)
        return

    buttons = []
    for r in open_list[:10]:
        rid = r.get("id")
        from_uid = r.get("from")
        target = r.get("target")
        try:
            ch = await bot.get_chat(target)
            target_name = ch.first_name or f"ID {target}"
        except Exception:
            target_name = f"ID {target}"
        buttons.append([InlineKeyboardButton(
            text=f"#{rid} → {target_name}: {r.get('reason', '')[:20]}",
            callback_data=f"report_view:{rid}",
        )])
    buttons.append([InlineKeyboardButton(text="🔙 Назад", callback_data="adm_moder_menu")])

    await callback.message.answer(
        f"⚠️ <b>ЖАЛОБЫ</b>\n{THICK_LINE}\n"
        f"Открытых: <b>{len(open_list)}</b>\nВыберите:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
        parse_mode=ParseMode.HTML,
    )


@router.callback_query(F.data.startswith("report_view:"))
async def report_view(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    try:
        rid = int(callback.data.split(":", 1)[1])
    except Exception:
        await callback.answer("❌ Ошибка")
        return

    report = next((r for r in reports if r.get("id") == rid), None)
    if not report:
        await callback.answer("❌ Жалоба не найдена", show_alert=True)
        return

    target = report.get("target")
    try:
        ch = await bot.get_chat(target)
        target_name = ch.first_name or f"ID {target}"
        if ch.username:
            target_name += f" (@{ch.username})"
    except Exception:
        target_name = f"ID {target}"

    from_uid = report.get("from")
    try:
        ch2 = await bot.get_chat(from_uid)
        from_name = ch2.first_name or f"ID {from_uid}"
    except Exception:
        from_name = f"ID {from_uid}"

    text = (
        f"⚠️ <b>Жалоба #{rid}</b>\n"
        f"{THICK_LINE}\n"
        f"👤 От: {escape_html(from_name)} (<code>{from_uid}</code>)\n"
        f"🎯 На: {escape_html(target_name)} (<code>{target}</code>)\n"
        f"{THICK_LINE}\n"
        f"📝 <b>Причина:</b>\n"
        f"<blockquote>{escape_html(report.get('reason', '—'))}</blockquote>\n"
        f"{THICK_LINE}"
    )

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🚫 Забанить нарушителя", callback_data=f"report_ban:{rid}")],
        [InlineKeyboardButton(text="❌ Отклонить жалобу", callback_data=f"report_reject:{rid}")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="mod_reports")],
    ])
    await callback.answer()
    try:
        await callback.message.edit_text(text, reply_markup=kb, parse_mode=ParseMode.HTML)
    except Exception:
        await callback.message.answer(text, reply_markup=kb, parse_mode=ParseMode.HTML)


@router.callback_query(F.data.startswith("report_ban:"))
async def report_ban(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    try:
        rid = int(callback.data.split(":", 1)[1])
    except Exception:
        await callback.answer("❌ Ошибка")
        return

    report = next((r for r in reports if r.get("id") == rid), None)
    if not report:
        await callback.answer("❌ Жалоба не найдена", show_alert=True)
        return

    target = report.get("target")
    reason = f"Жалоба #{rid}: {report.get('reason', '')[:50]}"

    blocked_users[target] = {
        "reason": reason,
        "until": None,
        "by": callback.from_user.id,
        "time": now_msk().isoformat(),
    }
    save_blocked_users()
    log_block_action(target, callback.from_user.id, "block", reason)
    log_action(callback.from_user.id, "Забанил по жалобе", f"{target}: {reason}")

    report["status"] = "closed"
    report["action"] = "banned"
    save_reports()

    await callback.answer(f"✅ Игрок {target} забанен", show_alert=True)

    try:
        await bot.send_message(
            target,
            f"🚫 <b>Вы заблокированы</b>\n\n"
            f"<blockquote>Причина: {escape_html(reason)}</blockquote>",
            parse_mode=ParseMode.HTML,
        )
    except Exception:
        pass

    await adm_moder_menu(callback)


@router.callback_query(F.data.startswith("report_reject:"))
async def report_reject(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    try:
        rid = int(callback.data.split(":", 1)[1])
    except Exception:
        await callback.answer("❌ Ошибка")
        return

    report = next((r for r in reports if r.get("id") == rid), None)
    if not report:
        await callback.answer("❌ Жалоба не найдена", show_alert=True)
        return

    report["status"] = "closed"
    report["action"] = "rejected"
    save_reports()

    await callback.answer("❌ Жалоба отклонена", show_alert=True)
    await adm_moder_menu(callback)

# ============ ИСТОРИЯ БЛОКИРОВОК ============

@router.callback_query(F.data == "mod_history")
async def mod_history(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()

    if not block_history:
        await callback.answer("📭 История пуста", show_alert=True)
        return

    lines = []
    for entry in block_history[-30:]:
        t = entry.get("time", "")[:16].replace("T", " ")
        uid = entry.get("uid")
        action = entry.get("action", "?")
        reason = entry.get("reason", "")
        emoji = "🚫" if action == "block" else "✅"
        try:
            ch = await bot.get_chat(uid)
            name = ch.first_name or f"ID {uid}"
        except Exception:
            name = f"ID {uid}"
        reason_text = f" — {escape_html(reason[:30])}" if reason else ""
        lines.append(f"{emoji} <b>{t}</b> | {escape_html(name)} ({uid}){reason_text}")

    text = (
        f"📜 <b>ИСТОРИЯ БЛОКИРОВОК</b>\n"
        f"{THICK_LINE}\n"
        + "\n".join(lines) +
        f"\n{THICK_LINE}\nВсего: <b>{len(block_history)}</b>"
    )
    if len(text) > 4000:
        text = text[:4000] + "\n\n<i>...обрезано</i>"

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 Назад", callback_data="adm_moder_menu")],
    ])
    await callback.message.answer(text, reply_markup=kb, parse_mode=ParseMode.HTML)

# ============ ЖАЛОБА ОТ ИГРОКА (/report) ============

@router.message(Command("report"))
async def report_command(message: Message, state: FSMContext) -> None:
    if not is_feature_enabled("reports", message.from_user.id):
        return
    if not is_whitelisted(message.from_user.id):
        return

    await state.set_state(ReportFlow.waiting_target)
    await message.answer(
        f"⚠️ <b>ПОЖАЛОВАТЬСЯ</b>\n"
        f"{THICK_LINE}\n"
        f"Ответьте на сообщение нарушителя или отправьте его <b>@username</b>:\n\n"
        f"<i>Отмена: /cancel</i>",
        parse_mode=ParseMode.HTML,
    )


@router.message(ReportFlow.waiting_target)
async def report_target_input(message: Message, state: FSMContext) -> None:
    if not is_whitelisted(message.from_user.id):
        await state.clear()
        return
    if message.text and message.text.strip().lower() == "/cancel":
        await state.clear()
        await message.reply("❌ Отменено.")
        return

    target_id = None
    if message.reply_to_message and message.reply_to_message.from_user:
        target_id = message.reply_to_message.from_user.id
    elif message.text and message.text.strip().startswith("@"):
        target_id = await _find_user_by_username(message.text.strip())

    if not target_id:
        await message.reply("❌ Не удалось определить игрока. Попробуйте снова (или /cancel):")
        return

    if target_id == message.from_user.id:
        await message.reply("❌ Нельзя пожаловаться на себя.")
        await state.clear()
        return

    try:
        me = await bot.get_me()
        if me.id == target_id:
            await message.reply("❌ На бота жаловаться нельзя.")
            await state.clear()
            return
    except Exception:
        pass

    await state.update_data(report_target=target_id)
    await state.set_state(ReportFlow.waiting_reason)
    await message.reply(
        f"⚠️ <b>Причина жалобы</b>\n{THICK_LINE}\n"
        f"Опишите нарушение (до 200 символов):\n\n<i>/cancel</i>",
        parse_mode=ParseMode.HTML,
    )


@router.message(ReportFlow.waiting_reason)
async def report_reason_input(message: Message, state: FSMContext) -> None:
    global _report_counter

    if not is_whitelisted(message.from_user.id):
        await state.clear()
        return
    if message.text and message.text.strip().lower() == "/cancel":
        await state.clear()
        await message.reply("❌ Отменено.")
        return

    if not message.text or len(message.text.strip()) < 5:
        await message.reply("❌ Опишите причину подробнее (минимум 5 символов).")
        return

    data = await state.get_data()
    target_id = data.get("report_target")
    await state.clear()

    if not target_id:
        await message.reply("❌ Сессия истекла.")
        return

    reason = message.text.strip()[:200]
    _report_counter += 1

    reports.append({
        "id": _report_counter,
        "from": message.from_user.id,
        "target": target_id,
        "reason": reason,
        "time": now_msk().isoformat(),
        "status": "open",
        "action": None,
    })
    save_reports()
    log_action(message.from_user.id, "Отправил жалобу", f"#{_report_counter} → {target_id}")

    await message.reply(
        f"✅ <b>Жалоба #{_report_counter} отправлена</b>\n"
        f"{THICK_LINE}\n"
        f"Админы её рассмотрят.",
        parse_mode=ParseMode.HTML,
    )

    # Уведомляем всех админов
    for admin_id in [CREATOR_ID] + list(admins):
        try:
            await bot.send_message(
                admin_id,
                f"⚠️ <b>Новая жалоба #{_report_counter}</b>\n"
                f"От: <code>{message.from_user.id}</code>\n"
                f"На: <code>{target_id}</code>\n"
                f"Причина: {escape_html(reason)}",
                parse_mode=ParseMode.HTML,
            )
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
        f"Шаг 3/3: отправьте <b>фото</b>, <b>GIF</b> или <b>видео</b>.\n"
        f"<i>Или «-» — без медиа.</i>\n\n"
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

    media_type = "photo"
    media = ""

    if message.photo:
        media_type = "photo"
        media = message.photo[-1].file_id
    elif message.animation:
        media_type = "animation"
        media = message.animation.file_id
    elif message.video:
        media_type = "video"
        media = message.video.file_id
    elif message.text and message.text.strip() == "-":
        media_type = "photo"
        media = ""
    else:
        await message.reply(
            "❌ Отправьте <b>фото</b>, <b>GIF</b> или <b>видео</b>, или «-» (без медиа).\n"
            "Или /cancel.",
            parse_mode=ParseMode.HTML,
        )
        return

    data = await state.get_data()
    name = data.get("card_name")
    rarity = data.get("card_rarity", "Обычная")

    cards_db[name] = {
        "rarity": rarity,
        "photo": media if media_type == "photo" else "",
        "media_type": media_type,
        "media": media if media_type != "photo" else "",
        "hidden": False,
        "available_until": None,
    }
    save_cards_db()
    await state.clear()

    emoji = (get_rarity(rarity) or {}).get("emoji", "❔")
    media_label = {"photo": "🖼 Фото", "animation": "🎞 GIF", "video": "🎬 Видео"}.get(media_type, "—")
    await message.reply(
        f"✅ <b>Карта добавлена!</b>\n{THICK_LINE}\n"
        f"🃏 <b>{escape_html(name)}</b>\n"
        f"🎨 <b>{emoji} {rarity}</b>\n"
        f"{media_label}: <b>{'✅ Есть' if media else '❌ Нет'}</b>",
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

# ============ СПИСОК КАРТ ============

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
        icon = get_card_media_icon(card_name)
        data = cards_db.get(card_name, {})
        # Метки: скрыта / с таймером
        hidden_mark = "👁‍🗨" if data.get("hidden") else ""
        timer_mark = "⏳" if data.get("available_until") else ""
        global_idx = start + idx_in_page
        buttons.append([InlineKeyboardButton(
            text=f"{icon} {emoji} {card_name} [{rarity}] {hidden_mark}{timer_mark}",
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
        f"<i>🖼 — фото, 🎞 — GIF, 🎬 — видео\n"
        f"👁‍🗨 — скрыта, ⏳ — с таймером</i>\n"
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
    price = get_sell_price(rarity)
    media_type, media = get_card_media(card_name)
    data = cards_db.get(card_name, {})

    total_owned = 0
    owners_count = 0
    for uid, cards in user_cards.items():
        cnt = cards.count(card_name)
        if cnt > 0:
            total_owned += cnt
            owners_count += 1

    hidden_text = "👁‍🗨 Скрыта" if data.get("hidden") else "👁 Видима"
    timer_text = "—"
    if data.get("available_until"):
        try:
            timer_text = parse_dt(data["available_until"]).strftime("%d.%m.%Y %H:%M")
        except Exception:
            timer_text = data["available_until"]

    media_label = {"photo": "🖼 Фото", "animation": "🎞 GIF", "video": "🎬 Видео"}.get(media_type, "—")

    caption = (
        f"🃏 <b>{escape_html(card_name)}</b>\n"
        f"{THICK_LINE}\n"
        f"🎨 Редкость: <b>{emoji} {rarity}</b>\n"
        f"🖼 Медиа: <b>{media_label}</b> {'✅' if media else '❌'}\n"
        f"💰 Цена продажи: <b>{price}</b> монет\n"
        f"👁 Статус: <b>{hidden_text}</b>\n"
        f"⏳ Доступна до: <b>{timer_text}</b>\n"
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

    # Редактируем сообщение (или отправляем новое)
    if media:
        try:
            if media_type == "photo":
                await bot.edit_message_media(
                    chat_id=callback.message.chat.id,
                    message_id=callback.message.message_id,
                    media=InputMediaPhoto(media=media, caption=caption, parse_mode=ParseMode.HTML),
                    reply_markup=markup,
                )
                return
            else:
                # GIF/видео — delete + send
                try:
                    await bot.delete_message(callback.message.chat.id, callback.message.message_id)
                except Exception:
                    pass
                if media_type == "animation":
                    await bot.send_animation(callback.message.chat.id, media, caption=caption,
                                             reply_markup=markup, parse_mode=ParseMode.HTML)
                else:
                    await bot.send_video(callback.message.chat.id, media, caption=caption,
                                         reply_markup=markup, parse_mode=ParseMode.HTML)
                return
        except Exception:
            try:
                await bot.delete_message(callback.message.chat.id, callback.message.message_id)
            except Exception:
                pass
            try:
                if media_type == "animation":
                    await bot.send_animation(callback.message.chat.id, media, caption=caption,
                                             reply_markup=markup, parse_mode=ParseMode.HTML)
                elif media_type == "video":
                    await bot.send_video(callback.message.chat.id, media, caption=caption,
                                         reply_markup=markup, parse_mode=ParseMode.HTML)
                else:
                    await bot.send_photo(callback.message.chat.id, media, caption=caption,
                                         reply_markup=markup, parse_mode=ParseMode.HTML)
                return
            except Exception:
                pass

    # Без медиа — текст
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

# ============ РЕДАКТОР КАРТ ============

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
        icon = get_card_media_icon(name)
        row.append(InlineKeyboardButton(
            text=f"{icon} {emoji} {name}",
            callback_data=f"adm_ecard:0:{name}"
        ))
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
    media_type, media = get_card_media(name)
    data = cards_db.get(name, {})

    hidden_text = "👁‍🗨 Скрыта" if data.get("hidden") else "👁 Видима"
    timer_text = "—"
    if data.get("available_until"):
        try:
            timer_text = parse_dt(data["available_until"]).strftime("%d.%m.%Y %H:%M")
        except Exception:
            timer_text = data["available_until"]

    media_label = {"photo": "🖼 Фото", "animation": "🎞 GIF", "video": "🎬 Видео"}.get(media_type, "—")

    text = (
        f"✏️ <b>РЕДАКТОР КАРТЫ</b>\n{THICK_LINE}\n"
        f"🃏 Название: <b>{escape_html(name)}</b>\n"
        f"🎨 Редкость: <b>{emoji} {rarity}</b>\n"
        f"🖼 Медиа: <b>{media_label}</b> {'✅' if media else '❌'}\n"
        f"👁 Статус: <b>{hidden_text}</b>\n"
        f"⏳ Доступна до: <b>{timer_text}</b>\n"
        f"{THICK_LINE}\nЧто изменить?"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📝 Название", callback_data=f"adm_ecard_f:{name}:name")],
        [InlineKeyboardButton(text="🎨 Редкость", callback_data=f"adm_ecard_f:{name}:rarity")],
        [InlineKeyboardButton(text="🖼 Медиа (фото/GIF/видео)", callback_data=f"adm_ecard_f:{name}:media")],
        [InlineKeyboardButton(
            text=f"{'👁 Показать' if data.get('hidden') else '👁‍🗨 Скрыть'}",
            callback_data=f"adm_ecard_hidden:{name}"
        )],
        [InlineKeyboardButton(text="⏳ Таймер доступности", callback_data=f"adm_ecard_f:{name}:timer")],
        [InlineKeyboardButton(text="🗑 Удалить карту", callback_data=f"adm_ecard_del:{page}:{name}")],
        [InlineKeyboardButton(text="🔙 К списку карт", callback_data=f"adm_cards_back:{page}")],
    ])
    await callback.message.answer(text, reply_markup=kb, parse_mode=ParseMode.HTML)

# ============ СКРЫТЬ / ПОКАЗАТЬ ============

@router.callback_query(F.data.startswith("adm_ecard_hidden:"))
async def adm_ecard_hidden_toggle(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return

    name = callback.data.split(":", 1)[1]
    if name not in cards_db:
        await callback.answer("❌ Не найдена", show_alert=True)
        return

    cards_db[name]["hidden"] = not cards_db[name].get("hidden", False)
    save_cards_db()
    status = "скрыта" if cards_db[name]["hidden"] else "показана"
    await callback.answer(f"✅ Карта {status}", show_alert=True)

    # Перерисовываем
    await adm_ecard_view(callback)

# ============ УДАЛЕНИЕ КАРТЫ У ВСЕХ ============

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

    if name not in cards_db:
        await callback.answer("❌ Не найдена")
        return

    # 1. Удаляем из базы
    del cards_db[name]
    save_cards_db()

    # 2. Удаляем у ВСЕХ игроков из инвентарей
    removed_total = 0
    affected_users = 0
    for uid, cards_list in list(user_cards.items()):
        if name in cards_list:
            cnt_before = cards_list.count(name)
            new_list = [c for c in cards_list if c != name]
            removed_total += cnt_before
            affected_users += 1
            user_cards[uid] = new_list

    if removed_total > 0:
        save_user_cards()

    # 3. Отключаем в VIP-наградах
    for reward in settings.get("vip_rewards", []):
        if reward.get("type") == "card" and reward.get("card_name") == name:
            reward["enabled"] = False
    save_settings()

    # 4. Убираем из промокодов
    for code, promo in promo_codes.items():
        cards_list = promo.get("cards", [])
        if name in cards_list:
            promo["cards"] = [c for c in cards_list if c != name]
    save_promos()

    log_action(callback.from_user.id, "Удалил карту (админ)",
               f"{name} у {affected_users} игроков ({removed_total} шт.)")

    await callback.answer(
        f"✅ «{name}» удалена\n"
        f"Убрано у {affected_users} игроков ({removed_total} шт.)",
        show_alert=True,
    )

    try:
        await callback.message.delete()
    except Exception:
        pass
    await show_admin_cards_list(callback.message.chat.id, page)

# ============ РЕДАКТОР ПОЛЕЙ ============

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
    elif field == "media":
        hint = "Отправьте <b>фото</b>, <b>GIF</b> или <b>видео</b>, или «-» чтобы удалить."
    elif field == "timer":
        hint = (
            "Введите дату окончания доступности в формате\n"
            "<code>ДД.ММ.ГГГГ ЧЧ:ММ</code>\n"
            "Или «нет» — без таймера."
        )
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

    # Переименование
    if field == "name":
        if not message.text:
            await message.reply("❌ Введите название текстом.")
            return
        new_name = message.text.strip()
        if new_name in cards_db and new_name != name:
            await message.reply("❌ Карта с таким названием уже есть.")
            return
        cards_db[new_name] = cards_db.pop(name)
        for uid, cards_list in user_cards.items():
            user_cards[uid] = [new_name if c == name else c for c in cards_list]
        save_user_cards()
        save_cards_db()
        await state.clear()
        await message.reply(
            f"✅ Переименовано: <b>{escape_html(name)}</b> → <b>{escape_html(new_name)}</b>",
            parse_mode=ParseMode.HTML,
        )
        return

    # Редкость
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

    # Медиа
    if field == "media":
        media_type = "photo"
        media = ""
        if message.photo:
            media_type = "photo"
            media = message.photo[-1].file_id
        elif message.animation:
            media_type = "animation"
            media = message.animation.file_id
        elif message.video:
            media_type = "video"
            media = message.video.file_id
        elif message.text and message.text.strip() == "-":
            media_type = "photo"
            media = ""
        else:
            await message.reply("❌ Отправьте фото, GIF, видео или «-».")
            return
        cards_db[name]["media_type"] = media_type
        cards_db[name]["media"] = media if media_type != "photo" else ""
        if media_type == "photo":
            cards_db[name]["photo"] = media
        save_cards_db()
        await state.clear()
        await message.reply(
            f"✅ Медиа «{escape_html(name)}» → <b>{media_type}</b>",
            parse_mode=ParseMode.HTML,
        )
        return

    # Таймер доступности
    if field == "timer":
        if not message.text:
            await message.reply("❌ Введите дату или «нет».")
            return
        txt = message.text.strip().lower()
        if txt in ("нет", "0", "-"):
            cards_db[name]["available_until"] = None
            save_cards_db()
            await state.clear()
            await message.reply(f"✅ Таймер снят с «{escape_html(name)}»",
                                 parse_mode=ParseMode.HTML)
            return
        try:
            dt = datetime.strptime(message.text.strip(), "%d.%m.%Y %H:%M").replace(tzinfo=MSK)
            cards_db[name]["available_until"] = dt.isoformat()
            save_cards_db()
            await state.clear()
            await message.reply(
                f"✅ Карта «{escape_html(name)}» доступна до <b>{dt.strftime('%d.%m.%Y %H:%M')}</b>",
                parse_mode=ParseMode.HTML,
            )
        except Exception:
            await message.reply("❌ Неверный формат. Используйте <code>ДД.ММ.ГГГГ ЧЧ:ММ</code>",
                                 parse_mode=ParseMode.HTML)
        return

    await state.clear()
    await message.reply("❌ Неизвестное поле.")
    
    
# ============ НАСТРОЙКИ: МЕНЮ ============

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
        [InlineKeyboardButton(text="⚡ Цены апгрейда", callback_data="adm_set_upgrade_costs")],
        [InlineKeyboardButton(text="📝 Тексты", callback_data="adm_set_texts")],
        [InlineKeyboardButton(text="🔘 Тексты кнопок", callback_data="adm_set_buttons")],
        [InlineKeyboardButton(text="📥 Экспорт/Импорт текстов", callback_data="adm_texts_export")],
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

# ============ РЕДКОСТИ: СПИСОК ============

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
        avg_exp = (exp[0] + exp[1]) // 2
        avg_coins = (coins[0] + coins[1]) // 2
        lines.append(
            f"{emoji} <b>{name}</b> — {chance}%\n"
            f"   💎 {exp[0]}–{exp[1]} <i>(~{avg_exp})</i> | "
            f"💸 {coins[0]}–{coins[1]} <i>(~{avg_coins})</i>"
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


@router.callback_query(F.data.startswith("adm_rr:") & ~F.data.startswith("adm_rr_add") & ~F.data.startswith("adm_rr_rename") & ~F.data.startswith("adm_rr_f") & ~F.data.startswith("adm_rr_del"))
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
        [InlineKeyboardButton(text="📝 Переименовать", callback_data=f"adm_rr_rename:{name}")],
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

# ============ ПЕРЕИМЕНОВАНИЕ РЕДКОСТИ ============

@router.callback_query(F.data.startswith("adm_rr_rename:"))
async def adm_rr_rename_start(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()

    old_name = callback.data.split(":", 1)[1]
    if old_name not in get_rarities():
        await callback.answer("❌ Редкость не найдена", show_alert=True)
        return

    await state.set_state(SettingsEdit.waiting_value)
    await state.update_data(setting_key=f"rr_rename:{old_name}")

    cards_count = sum(1 for d in cards_db.values() if d.get("rarity") == old_name)
    await callback.message.answer(
        f"📝 <b>Переименование редкости</b>\n"
        f"{THICK_LINE}\n"
        f"Старое имя: <b>{escape_html(old_name)}</b>\n"
        f"🃏 Карт с этой редкостью: <b>{cards_count}</b>\n\n"
        f"Введите <b>новое название</b>:\n\n<i>Отмена: /cancel</i>",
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

# ============ ЦЕНЫ АПГРЕЙДА ============

@router.callback_query(F.data == "adm_set_upgrade_costs")
async def adm_set_upgrade_costs(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()

    names = {"cooldown": "⏱ Кулдаун", "coins": "💸 Монетки", "exp": "💎 Опыт"}
    lines = []
    for branch, label in names.items():
        costs = upgrade_costs.get(branch, [])
        lines.append(f"{label} — <b>{len(costs)}</b> ур.\n   <code>{costs}</code>")

    text = (
        f"⚡ <b>ЦЕНЫ АПГРЕЙДА</b>\n"
        f"{THICK_LINE}\n"
        + "\n".join(lines) +
        f"\n{THICK_LINE}\n"
        f"Выберите ветку для редактирования:"
    )

    buttons = []
    for branch, label in names.items():
        buttons.append([InlineKeyboardButton(
            text=label, callback_data=f"adm_upg_branch:{branch}"
        )])
    buttons.append([InlineKeyboardButton(text="🔙 Назад", callback_data="adm_settings_menu")])

    await callback.message.answer(
        text,
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
        parse_mode=ParseMode.HTML,
    )


@router.callback_query(F.data.startswith("adm_upg_branch:"))
async def adm_upg_branch(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()

    branch = callback.data.split(":", 1)[1]
    if branch not in upgrade_costs:
        await callback.message.answer("❌ Неизвестная ветка.")
        return

    names = {"cooldown": "⏱ Кулдаун", "coins": "💸 Монетки", "exp": "💎 Опыт"}
    costs = upgrade_costs[branch]

    lines = []
    for i, cost in enumerate(costs, 1):
        lines.append(f"Ур. {i}: <b>{cost:,}</b>")

    text = (
        f"⚡ <b>ЦЕНЫ АПГРЕЙДА</b>\n"
        f"{THICK_LINE}\n"
        + "\n".join(lines) +
        f"\n{THICK_LINE}\n"
        f"Выберите ветку для редактирования:"
    )

    buttons = []
    for branch, label in names.items():
        buttons.append([InlineKeyboardButton(
            text=label, callback_data=f"adm_upg_branch:{branch}"
        )])
    buttons.append([InlineKeyboardButton(text="🔙 Назад", callback_data="adm_settings_menu")])

    await callback.message.answer(
        text,
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
        parse_mode=ParseMode.HTML,
    )


@router.callback_query(F.data.startswith("adm_upg_branch:"))
async def adm_upg_branch(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()

    branch = callback.data.split(":", 1)[1]
    if branch not in upgrade_costs:
        await callback.message.answer("❌ Неизвестная ветка.")
        return

    names = {"cooldown": "⏱ Кулдаун", "coins": "💸 Монетки", "exp": "💎 Опыт"}
    costs = upgrade_costs[branch]

    lines = []
    for i, cost in enumerate(costs, 1):
        lines.append(f"Ур. {i}: <b>{cost:,}</b>")

    text = (
        f"⚡ <b>{names[branch]}</b>\n"
        f"{THICK_LINE}\n"
        + "\n".join(lines) +
        f"\n{THICK_LINE}\n"
        f"Нажмите на уровень, чтобы изменить цену:"
    )

    buttons = []
    for i, cost in enumerate(costs):
        buttons.append([InlineKeyboardButton(
            text=f"Ур. {i+1} — {cost:,}",
            callback_data=f"adm_upg_set:{branch}:{i}",
        )])
    buttons.append([InlineKeyboardButton(text="🔙 Назад", callback_data="adm_set_upgrade_costs")])

    await callback.message.answer(
        text,
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
        parse_mode=ParseMode.HTML,
    )


@router.callback_query(F.data.startswith("adm_upg_set:"))
async def adm_upg_set(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()

    try:
        _, branch, idx_str = callback.data.split(":")
        idx = int(idx_str)
    except Exception:
        await callback.message.answer("❌ Ошибка.")
        return

    if branch not in upgrade_costs:
        await callback.message.answer("❌ Неизвестная ветка.")
        return

    costs = upgrade_costs[branch]
    if idx < 0 or idx >= len(costs):
        await callback.message.answer("❌ Уровень не найден.")
        return

    await state.set_state(SettingsEdit.waiting_value)
    await state.update_data(setting_key=f"upg:{branch}:{idx}")

    names = {"cooldown": "⏱ Кулдаун", "coins": "💸 Монетки", "exp": "💎 Опыт"}
    await callback.message.answer(
        f"⚡ <b>{names[branch]}</b>, уровень <b>{idx + 1}</b>\n"
        f"{THICK_LINE}\n"
        f"Текущая цена: <b>{costs[idx]:,}</b>\n\n"
        f"Введите новую цену (монет):\n\n<i>Отмена: /cancel</i>",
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
        f"Кулдаун, редкости, награды, тексты, кнопки вернутся к дефолтным.\n"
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
    
    
# ============ ТЕКСТЫ: КЛЮЧИ ============

TEXT_KEYS = {
    "start": "Приветствие /start",
    "start_group": "Приветствие в группе",
    "help": "Справка /help",
    "card_caption": "Подпись карты",
    "card_quote": "Блок наград",
    "card_dup": "Текст при дубликате",
    "card_cooldown": "Текст кулдауна",
    "next_card": "Строка «до следующей»",
    "next_bonus": "Строка «до следующего бонуса»",
    "wrong_user": "Защита от чужих нажатий",
    "profile_header": "Заголовок профиля",
    "profile_body": "Тело профиля",
    "profile_vip": "Строка VIP в профиле",
    "top_header": "Заголовок топа",
    "event_banner": "Баннер ивента",
}

BUTTON_KEYS = {
    "bonus_button": "🎁 Бонус",
    "vip_buy": "💳 Купить за {price} ⭐",
    "sell_one": "💸 Продать 1 шт. (+{price})",
    "sell_all": "💰 Продать всё (+{total})",
    "inv_back": "🔙 Назад",
    "inv_close": "❌ Закрыть",
    "upgrade_cooldown": "⏱ Кулдаун (ур. {lvl}/{max})",
    "upgrade_coins": "💸 Монетки (ур. {lvl}/{max})",
    "upgrade_exp": "💎 Опыт (ур. {lvl}/{max})",
    "upgrade_close": "❌ Закрыть",
    "admin_close": "❌ Закрыть",
}

# ============ ТЕКСТЫ: СПИСОК ============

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
        preview = preview.replace("\n", " ")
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
        f"• next_card / next_bonus: <code>{{time}}</code>\n"
        f"• profile_body: <code>{{uid}}</code>, <code>{{name}}</code>, <code>{{vip}}</code>, "
        f"<code>{{cards}}</code>, <code>{{total}}</code>, <code>{{exp}}</code>, <code>{{coins}}</code>, "
        f"<code>{{cd_lvl}}</code>, <code>{{co_lvl}}</code>, <code>{{ex_lvl}}</code>\n"
        f"• event_banner: <code>{{name}}</code>, <code>{{desc}}</code>\n"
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
    # Превью с учётом лимита Telegram
    preview = current
    truncated = ""
    if len(current) > 3000:
        preview = current[:3000]
        truncated = f"\n\n⚠️ <i>Показаны первые 3000 символов (всего {len(current)})</i>"

    await callback.message.answer(
        f"📝 <b>Редактирование: {escape_html(TEXT_KEYS[key])}</b>\n{THICK_LINE}\n"
        f"<b>Текущий:</b>\n<pre>{escape_html(preview)}</pre>{truncated}\n"
        f"{THICK_LINE}\n"
        f"Введите новый текст:\n"
        f"<i>(отправьте «-», чтобы сбросить к дефолту)</i>\n\n<i>/cancel</i>",
        parse_mode=ParseMode.HTML,
    )

# ============ КНОПКИ: СПИСОК ============

@router.callback_query(F.data == "adm_set_buttons")
async def adm_set_buttons(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()

    buttons = []
    for key, default in BUTTON_KEYS.items():
        current = get_button(key) if "{" not in default else default
        # Показываем текущий текст (без плейсхолдеров)
        try:
            buttons_data = settings.get("buttons", {})
            current = buttons_data.get(key, default)
        except Exception:
            current = default
        preview = current[:25] + ("…" if len(current) > 25 else "")
        buttons.append([InlineKeyboardButton(
            text=f"✏️ {key}: «{preview}»",
            callback_data=f"adm_button:{key}",
        )])
    buttons.append([InlineKeyboardButton(text="🔙 Назад", callback_data="adm_settings_menu")])

    text = (
        f"🔘 <b>ТЕКСТЫ КНОПОК</b>\n{THICK_LINE}\n"
        f"<b>Плейсхолдеры (где применимо):</b>\n"
        f"• vip_buy: <code>{{price}}</code>\n"
        f"• sell_one: <code>{{price}}</code>\n"
        f"• sell_all: <code>{{total}}</code>\n"
        f"• upgrade_cooldown/coins/exp: <code>{{lvl}}</code>, <code>{{max}}</code>\n"
        f"{THICK_LINE}\n"
        f"<i>Ограничение: 30 символов на кнопку.</i>"
    )
    await callback.message.answer(
        text,
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
        parse_mode=ParseMode.HTML,
    )


@router.callback_query(F.data.startswith("adm_button:"))
async def adm_button_value(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()

    key = callback.data.split(":", 1)[1]
    if key not in BUTTON_KEYS:
        await callback.message.answer("❌ Неверный ключ.")
        return

    await state.set_state(SettingsEdit.waiting_value)
    await state.update_data(setting_key=f"button:{key}")

    buttons_data = settings.get("buttons", {})
    current = buttons_data.get(key, BUTTON_KEYS[key])

    await callback.message.answer(
        f"🔘 <b>Редактирование кнопки</b>\n{THICK_LINE}\n"
        f"<b>Ключ:</b> <code>{key}</code>\n"
        f"<b>Текущий:</b> <code>{escape_html(current)}</code>\n"
        f"{THICK_LINE}\n"
        f"Введите новый текст кнопки (до 30 символов):\n"
        f"<i>(отправьте «-», чтобы сбросить к дефолту)</i>\n\n<i>/cancel</i>",
        parse_mode=ParseMode.HTML,
    )

# ============ ЭКСПОРТ / ИМПОРТ ТЕКСТОВ ============

@router.callback_query(F.data == "adm_texts_export")
async def adm_texts_export(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()

    text = (
        f"📥 <b>ЭКСПОРТ / ИМПОРТ ТЕКСТОВ</b>\n"
        f"{THICK_LINE}\n"
        f"<b>Экспорт</b> — скачать JSON с текущими текстами и кнопками.\n"
        f"<b>Импорт</b> — загрузить JSON и заменить все тексты разом.\n"
        f"{THICK_LINE}\n"
        f"<i>Импорт заменит ТОЛЬКО texts и buttons.\n"
        f"Редкости, цены, кулдауны — не тронуты.</i>"
    )

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📤 Скачать JSON", callback_data="texts_do_export")],
        [InlineKeyboardButton(text="📥 Загрузить JSON", callback_data="texts_do_import")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="adm_settings_menu")],
    ])
    await callback.message.answer(text, reply_markup=kb, parse_mode=ParseMode.HTML)


@router.callback_query(F.data == "texts_do_export")
async def texts_do_export(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()

    export_data = {
        "version": 1,
        "exported_at": now_msk().isoformat(),
        "texts": settings.get("texts", {}),
        "buttons": settings.get("buttons", {}),
    }

    content = json.dumps(export_data, ensure_ascii=False, indent=2)
    buf = io.BytesIO(content.encode("utf-8"))
    buf.name = f"texts_{now_msk().strftime('%Y%m%d_%H%M')}.json"
    buf.seek(0)

    try:
        file = BufferedInputFile(buf.getvalue(), filename=buf.name)
        await bot.send_document(
            callback.message.chat.id, file,
            caption=(
                f"📤 <b>Экспорт текстов</b>\n"
                f"{THICK_LINE}\n"
                f"📝 Текстов: <b>{len(export_data['texts'])}</b>\n"
                f"🔘 Кнопок: <b>{len(export_data['buttons'])}</b>\n"
                f"📅 {now_msk().strftime('%d.%m.%Y %H:%M')} МСК"
            ),
            parse_mode=ParseMode.HTML,
        )
    except Exception as e:
        await callback.message.answer(f"❌ Ошибка экспорта: {e}")


@router.callback_query(F.data == "texts_do_import")
async def texts_do_import(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()

    await state.set_state(SettingsEdit.waiting_value)
    await state.update_data(setting_key="texts_import")

    await callback.message.answer(
        f"📥 <b>Импорт текстов</b>\n{THICK_LINE}\n"
        f"Отправьте <b>.json</b> файл с экспортом текстов.\n\n"
        f"<b>Ожидаемый формат:</b>\n"
        f"<code>{{\"version\": 1, \"texts\": {{...}}, \"buttons\": {{...}}}}</code>\n\n"
        f"⚠️ <i>Текущие тексты будут заменены.</i>\n\n"
        f"<i>Отмена: /cancel</i>",
        parse_mode=ParseMode.HTML,
    )

# ============ ОБРАБОТКА ИМПОРТА (в settings_value_input → Часть 23) ============
# Логика импорта будет в Части 23 в settings_value_input,
# потому что это обработчик SettingsEdit.waiting_value.
# Здесь только константа для удобства:

TEXTS_IMPORT_KEY = "texts_import"


# ============ БЕЛЫЙ СПИСОК ============

@router.callback_query(F.data == "adm_wl_menu")
async def adm_wl_menu(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()

    if not is_feature_enabled("whitelist"):
        await callback.message.answer("❌ Механика «Белый список» выключена.")
        return

    status = "🟢 ВКЛ" if whitelist_enabled else "🔴 ВЫКЛ"
    text = (
        f"📋 <b>БЕЛЫЙ СПИСОК</b>\n"
        f"{THICK_LINE}\n"
        f"🔘 Статус: <b>{status}</b>\n"
        f"👥 ID в списке: <b>{len(whitelist_ids)}</b>\n"
        f"{THICK_LINE}\n"
        f"<i>Когда белый список включён — только ID из списка "
        f"и админы могут пользоваться ботом.</i>"
    )

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"🔘 Переключить ({status})", callback_data="wl_toggle")],
        [InlineKeyboardButton(text="➕ Добавить ID", callback_data="wl_add")],
        [InlineKeyboardButton(text="📋 Показать список", callback_data="wl_remove")],
        [InlineKeyboardButton(text="🗑️ Очистить список", callback_data="wl_clear")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="adm_back")],
    ])
    try:
        await callback.message.edit_text(text, reply_markup=kb, parse_mode=ParseMode.HTML)
    except Exception:
        await callback.message.answer(text, reply_markup=kb, parse_mode=ParseMode.HTML)


@router.callback_query(F.data == "wl_toggle")
async def wl_toggle(callback: CallbackQuery) -> None:
    global whitelist_enabled
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return

    if not is_feature_enabled("whitelist"):
        await callback.answer("❌ Механика выключена", show_alert=True)
        return

    whitelist_enabled = not whitelist_enabled
    save_whitelist()
    status = "🟢 ВКЛ" if whitelist_enabled else "🔴 ВЫКЛ"
    await callback.answer(f"Белый список: {status}", show_alert=True)
    await adm_wl_menu(callback)


@router.callback_query(F.data == "wl_add")
async def wl_add_start(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()

    if not is_feature_enabled("whitelist"):
        await callback.answer("❌ Механика выключена", show_alert=True)
        return

    await state.set_state(SettingsEdit.waiting_value)
    await state.update_data(setting_key="wl_add")
    await callback.message.answer(
        f"📋 <b>Добавить ID в белый список</b>\n{THICK_LINE}\n"
        f"Введите ID пользователя:\n\n<i>Отмена: /cancel</i>",
        parse_mode=ParseMode.HTML,
    )


@router.callback_query(F.data == "wl_remove")
async def wl_remove(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()

    if not is_feature_enabled("whitelist"):
        await callback.answer("❌ Механика выключена", show_alert=True)
        return

    if not whitelist_ids:
        await callback.answer("📭 Список пуст", show_alert=True)
        return

    buttons = []
    for uid in sorted(whitelist_ids):
        try:
            ch = await bot.get_chat(uid)
            name = ch.first_name or f"ID {uid}"
        except Exception:
            name = f"ID {uid}"
        buttons.append([InlineKeyboardButton(
            text=f"🗑 {name} ({uid})",
            callback_data=f"wl_rm:{uid}",
        )])
    buttons.append([InlineKeyboardButton(text="🔙 Назад", callback_data="adm_wl_menu")])

    text = (
        f"📋 <b>ID В БЕЛОМ СПИСКЕ</b>\n{THICK_LINE}\n"
        f"Нажмите, чтобы удалить:"
    )
    try:
        await callback.message.edit_text(
            text,
            reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
            parse_mode=ParseMode.HTML,
        )
    except Exception:
        await callback.message.answer(
            text,
            reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
            parse_mode=ParseMode.HTML,
        )


@router.callback_query(F.data.startswith("wl_rm:"))
async def wl_rm(callback: CallbackQuery) -> None:
    global whitelist_ids
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return

    try:
        uid = int(callback.data.split(":", 1)[1])
    except Exception:
        await callback.answer("❌ Ошибка", show_alert=True)
        return

    whitelist_ids.discard(uid)
    save_whitelist()
    await callback.answer(f"✅ ID {uid} удалён", show_alert=True)
    await wl_remove(callback)


@router.callback_query(F.data == "wl_clear")
async def wl_clear(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()

    if not is_feature_enabled("whitelist"):
        await callback.answer("❌ Механика выключена", show_alert=True)
        return

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Да, очистить", callback_data="wl_clear_confirm")],
        [InlineKeyboardButton(text="❌ Отмена", callback_data="adm_wl_menu")],
    ])
    await callback.message.answer(
        f"⚠️ <b>Очистить весь белый список?</b>\n\n"
        f"Будет удалено: <b>{len(whitelist_ids)}</b> ID",
        reply_markup=kb, parse_mode=ParseMode.HTML,
    )


@router.callback_query(F.data == "wl_clear_confirm")
async def wl_clear_confirm(callback: CallbackQuery) -> None:
    global whitelist_ids
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return

    count = len(whitelist_ids)
    whitelist_ids = set()
    save_whitelist()
    await callback.answer(f"✅ Очищено {count} ID", show_alert=True)
    await adm_wl_menu(callback)

# ============ ТЕХ. РЕЖИМ ============

@router.callback_query(F.data == "adm_tech_menu")
async def adm_tech_menu(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()

    if not is_feature_enabled("tech_mode"):
        await callback.message.answer("❌ Механика «Тех. режим» выключена.")
        return

    status = "ВКЛЮЧЁН" if tech_mode.get("enabled") else "выключен"
    current_msg = tech_mode.get("message", "—")

    text = (
        f"🔧 <b>ТЕХ. РЕЖИМ</b>\n"
        f"{THICK_LINE}\n"
        f"🔘 Статус: <b>{status}</b>\n"
        f"💬 Сообщение:\n"
        f"<blockquote>{escape_html(current_msg)}</blockquote>\n"
        f"{THICK_LINE}\n"
        f"<i>Когда включён — обычные игроки не могут пользоваться ботом.</i>"
    )

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text=f"🔘 Переключить (сейчас: {status})",
            callback_data="tech_toggle",
        )],
        [InlineKeyboardButton(text="✏️ Изменить текст", callback_data="tech_text")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="adm_back")],
    ])
    try:
        await callback.message.edit_text(text, reply_markup=kb, parse_mode=ParseMode.HTML)
    except Exception:
        await callback.message.answer(text, reply_markup=kb, parse_mode=ParseMode.HTML)


@router.callback_query(F.data == "tech_toggle")
async def tech_toggle(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return

    if not is_feature_enabled("tech_mode"):
        await callback.answer("❌ Механика выключена", show_alert=True)
        return

    tech_mode["enabled"] = not tech_mode.get("enabled", False)
    save_tech_mode()
    status = "ВКЛЮЧЁН" if tech_mode["enabled"] else "выключен"
    await callback.answer(f"🔧 Тех. режим {status}", show_alert=True)
    await adm_tech_menu(callback)


@router.callback_query(F.data == "tech_text")
async def tech_text(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()

    if not is_feature_enabled("tech_mode"):
        await callback.answer("❌ Механика выключена", show_alert=True)
        return

    await state.set_state(SettingsEdit.waiting_value)
    await state.update_data(setting_key="tech_text")
    await callback.message.answer(
        f"✏️ <b>Текст тех. режима</b>\n{THICK_LINE}\n"
        f"Текущий:\n<blockquote>{escape_html(tech_mode.get('message', ''))}</blockquote>\n\n"
        f"Введите новый текст:\n\n<i>Отмена: /cancel</i>",
        parse_mode=ParseMode.HTML,
    )

# ============ МЕХАНИКИ (FEATURES) ============

FEATURE_LABELS = {
    "cards": "🃏 Карточки (/countryball)",
    "inventory": "🎒 Инвентарь",
    "profile": "🖥️ Профиль",
    "top": "🏆 Топ игроков",
    "bonus": "🎁 Бонус",
    "vip": "⭐ VIP",
    "upgrade": "⚡ Прокачка",
    "trade": "💱 Трейд",
    "promo": "🎟 Промокоды",
    "movement": "🎉 Движуха",
    "whitelist": "📋 Белый список",
    "tech_mode": "🔧 Тех. режим",
    "events": "🎊 Ивенты",
    "reports": "⚠️ Жалобы",
    "sell_cards": "💰 Продажа карт",
    "fines": "💸 Штрафы",
}


@router.callback_query(F.data == "adm_features")
async def adm_features(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()

    text = (
        f"⚙️ <b>МЕХАНИКИ</b>\n"
        f"{THICK_LINE}\n"
        f"✅ — включено, ❌ — выключено\n"
        f"Нажмите на механику, чтобы переключить.\n"
        f"{THICK_LINE}\n"
        f"<i>Админы всегда имеют доступ ко всем механикам.</i>"
    )

    buttons = []
    for key, label in FEATURE_LABELS.items():
        enabled = features.get(key, True)
        mark = "✅" if enabled else "❌"
        buttons.append([InlineKeyboardButton(
            text=f"{mark} {label}",
            callback_data=f"feat:{key}",
        )])
    buttons.append([InlineKeyboardButton(text="🔙 Назад", callback_data="adm_back")])

    kb = InlineKeyboardMarkup(inline_keyboard=buttons)
    try:
        await callback.message.edit_text(text, reply_markup=kb, parse_mode=ParseMode.HTML)
    except Exception:
        await callback.message.answer(text, reply_markup=kb, parse_mode=ParseMode.HTML)


@router.callback_query(F.data.startswith("feat:"))
async def feat_toggle(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return

    key = callback.data.split(":", 1)[1]
    if key not in FEATURE_LABELS:
        await callback.answer("❌ Неизвестная механика", show_alert=True)
        return

    features[key] = not features.get(key, True)
    save_features()
    status = "✅ ВКЛ" if features[key] else "❌ ВЫКЛ"
    await callback.answer(f"{FEATURE_LABELS[key]}: {status}", show_alert=False)

    await adm_features(callback)
    
    
# ============ ПРИЁМ ЗНАЧЕНИЙ ИЗ НАСТРОЕК ============

@router.message(SettingsEdit.waiting_value)
async def settings_value_input(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        await state.clear()
        return

    data = await state.get_data()
    key = data.get("setting_key", "")

    # === Отмена (текстом) ===
    if message.text and message.text.strip().lower() == "/cancel":
        await state.clear()
        await message.reply("❌ Отменено.")
        return

    # === ИМПОРТ ТЕКСТОВ (документ JSON) ===
    if key == "texts_import":
        if not message.document:
            await message.reply(
                "❌ Отправьте <b>.json</b> файл.\nИли /cancel.",
                parse_mode=ParseMode.HTML,
            )
            return

        try:
            file_info = await bot.get_file(message.document.file_id)
            downloaded = await bot.download_file(file_info.file_path)
            content = downloaded.read().decode("utf-8")
            imported = json.loads(content)
        except Exception as e:
            await state.clear()
            await message.reply(f"❌ Ошибка чтения файла: {e}")
            return

        if not isinstance(imported, dict):
            await message.reply("❌ JSON должен быть объектом.")
            return

        texts_imported = imported.get("texts", {})
        buttons_imported = imported.get("buttons", {})

        if not isinstance(texts_imported, dict) or not isinstance(buttons_imported, dict):
            await message.reply("❌ Поля <code>texts</code> и <code>buttons</code> должны быть объектами.",
                                 parse_mode=ParseMode.HTML)
            return

        # Заменяем только разрешённые ключи
        settings["texts"] = dict(texts_imported)
        settings["buttons"] = dict(buttons_imported)
        save_settings()
        await state.clear()

        await message.reply(
            f"✅ <b>Тексты импортированы!</b>\n"
            f"{THICK_LINE}\n"
            f"📝 Текстов: <b>{len(texts_imported)}</b>\n"
            f"🔘 Кнопок: <b>{len(buttons_imported)}</b>\n"
            f"{THICK_LINE}\n"
            f"<i>Перезапуск не нужен — изменения уже применились.</i>",
            parse_mode=ParseMode.HTML,
        )
        return

    # === Всё остальное — текстом ===
    if not message.text:
        await message.reply("❌ Введите текстом (или /cancel).")
        return

    text = message.text.strip()

    # ============ ДВИЖУХА ============
    if key == "movement":
        try:
            val = int(text)
            if val < 0:
                raise ValueError
        except ValueError:
            await message.reply("❌ Введите целое число секунд (≥0).")
            return

        if val == 0:
            stop_movement()
            await state.clear()
            await message.reply("✅ Движуха остановлена.", parse_mode=ParseMode.HTML)
            return

        set_movement(val)
        await state.clear()
        await message.reply(
            f"✅ <b>Движуха включена!</b>\n"
            f"{THICK_LINE}\n"
            f"⏳ Длительность: <b>{format_time(val)}</b>\n"
            f"⏱ Кулдаун карт: <b>{get_movement_cooldown()}</b> сек\n"
            f"{THICK_LINE}",
            parse_mode=ParseMode.HTML,
        )
        return

    # ============ КУЛДАУН ============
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

    # ============ VIP-НАСТРОЙКИ ============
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

    # ============ БЕЛЫЙ СПИСОК ============
    if key == "wl_add":
        try:
            uid = int(text)
            if uid < 1:
                raise ValueError
        except ValueError:
            await message.reply("❌ Введите корректный ID (число).")
            return
        whitelist_ids.add(uid)
        save_whitelist()
        await state.clear()
        await message.reply(f"✅ ID <code>{uid}</code> добавлен в белый список.",
                             parse_mode=ParseMode.HTML)
        return

    # ============ ТЕХ. РЕЖИМ ============
    if key == "tech_text":
        tech_mode["message"] = text
        save_tech_mode()
        await state.clear()
        await message.reply(f"✅ Текст тех. режима обновлён.", parse_mode=ParseMode.HTML)
        return

    # ============ ПЕРЕИМЕНОВАНИЕ РЕДКОСТИ (ДО rr:!) ============
    if key.startswith("rr_rename:"):
        old_name = key.split(":", 1)[1]
        new_name = text.strip()

        if not new_name:
            await message.reply("❌ Пустое имя.")
            return
        if new_name in get_rarities():
            await message.reply(f"❌ Редкость «{escape_html(new_name)}» уже есть.")
            return

        rarities = get_rarities()
        data_rr = rarities.pop(old_name, None)
        if data_rr is None:
            await state.clear()
            await message.reply("❌ Редкость исчезла.")
            return
        rarities[new_name] = data_rr
        settings["rarities"] = rarities

        # Меняем у всех карт
        changed = 0
        for card in cards_db.values():
            if card.get("rarity") == old_name:
                card["rarity"] = new_name
                changed += 1
        save_cards_db()

        # Меняем в sell_prices
        prices = settings.get("sell_prices", {})
        if old_name in prices:
            prices[new_name] = prices.pop(old_name)

        save_settings()
        await state.clear()
        await message.reply(
            f"✅ Переименовано: <b>{escape_html(old_name)}</b> → <b>{escape_html(new_name)}</b>\n"
            f"🃏 Карт обновлено: <b>{changed}</b>",
            parse_mode=ParseMode.HTML,
        )
        return

    # ============ РЕДКОСТИ ============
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

    # ============ ЦЕНА ПРОДАЖИ ============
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

    # ============ ЦЕНА АПГРЕЙДА ============
    if key.startswith("upg:"):
        parts = key.split(":")
        if len(parts) < 3:
            await state.clear()
            await message.reply("❌ Ошибка сессии.")
            return
        _, branch, idx_str = parts
        try:
            idx = int(idx_str)
            val = int(text)
            if val < 0:
                raise ValueError
        except ValueError:
            await message.reply("❌ Введите целое число ≥0.")
            return

        if branch not in upgrade_costs:
            await state.clear()
            await message.reply("❌ Ветка не найдена.")
            return

        if idx < 0 or idx >= len(upgrade_costs[branch]):
            await state.clear()
            await message.reply("❌ Уровень не найден.")
            return

        upgrade_costs[branch][idx] = val
        save_upgrade_costs()
        await state.clear()
        await message.reply(f"✅ Цена уровня {idx + 1} → <b>{val:,}</b>",
                             parse_mode=ParseMode.HTML)
        return

    # ============ ТЕКСТЫ ============
    if key.startswith("text:"):
        tkey = key.split(":", 1)[1]
        if tkey not in TEXT_KEYS:
            await state.clear()
            await message.reply("❌ Неизвестный ключ.")
            return

        # «-» → сброс к дефолту
        if text == "-":
            if tkey in settings.get("texts", {}):
                del settings["texts"][tkey]
                save_settings()
                await state.clear()
                await message.reply(f"✅ «{tkey}» сброшен к дефолту.")
            else:
                await state.clear()
                await message.reply("⚠️ Уже дефолтный.")
            return

        settings.setdefault("texts", {})[tkey] = text
        save_settings()
        await state.clear()
        await message.reply(f"✅ Текст «{escape_html(TEXT_KEYS[tkey])}» обновлён.",
                             parse_mode=ParseMode.HTML)
        return

    # ============ КНОПКИ ============
    if key.startswith("button:"):
        bkey = key.split(":", 1)[1]
        if bkey not in BUTTON_KEYS:
            await state.clear()
            await message.reply("❌ Неизвестный ключ.")
            return

        # «-» → сброс к дефолту
        if text == "-":
            if bkey in settings.get("buttons", {}):
                del settings["buttons"][bkey]
                save_settings()
                await state.clear()
                await message.reply(f"✅ Кнопка «{bkey}» сброшена к дефолту.")
            else:
                await state.clear()
                await message.reply("⚠️ Уже дефолтная.")
            return

        # Валидация длины
        if len(text) > 30:
            await message.reply(
                f"❌ Слишком длинно (<b>{len(text)}</b>). Максимум <b>30</b> символов.\n"
                f"Попробуйте короче:",
                parse_mode=ParseMode.HTML,
            )
            return

        # Валидация плейсхолдеров
        default = BUTTON_KEYS[bkey]
        import re as _re
        required = set(_re.findall(r"\{(\w+)\}", default))
        provided = set(_re.findall(r"\{(\w+)\}", text))

        missing = required - provided
        if missing:
            await message.reply(
                f"❌ В тексте не хватает обязательных плейсхолдеров: "
                f"<code>{', '.join('{'+m+'}' for m in missing)}</code>\n\n"
                f"<i>Они нужны, чтобы бот подставил значения.</i>",
                parse_mode=ParseMode.HTML,
            )
            return

        settings.setdefault("buttons", {})[bkey] = text
        save_settings()
        await state.clear()
        await message.reply(
            f"✅ Кнопка «{escape_html(bkey)}» → <b>{escape_html(text)}</b>",
            parse_mode=ParseMode.HTML,
        )
        return

    # ============ FALLBACK ============
    await state.clear()
    await message.reply("❌ Неизвестная настройка.")
    
    
# ============ УПРАВЛЕНИЕ ИГРОКОМ: ПОИСК ============

@router.callback_query(F.data == "adm_players_menu")
async def adm_players_menu(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()

    await state.set_state(PlayerManage.waiting_find)
    await callback.message.answer(
        f"👤 <b>ПОИСК ИГРОКА</b>\n"
        f"{THICK_LINE}\n"
        f"Введите <b>ID</b>, <b>@username</b> или <b>имя</b>:\n\n"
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
    if not raw:
        await message.reply("❌ Введите ID, @username или имя.")
        return

    target_id = None

    # 1. ID
    try:
        target_id = int(raw)
    except ValueError:
        target_id = None

    # 2. @username — прямой запрос к Telegram
    if target_id is None and raw.startswith("@"):
        try:
            ch = await bot.get_chat(raw)
            target_id = ch.id
        except Exception as e:
            print(f"[FIND] @{raw}: {e}")

    # 3. Имя — перебор известных
    if target_id is None and not raw.isdigit() and not raw.startswith("@"):
        q = raw.lower()
        for uid in _all_players_ids():
            try:
                ch = await bot.get_chat(uid)
                if ch.first_name and ch.first_name.lower() == q:
                    target_id = uid
                    break
                if ch.username and ch.username.lower() == q:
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

    # Если шли из модерации — редирект на бан
    data = await state.get_data()
    mod_action = data.get("mod_action")
    await state.clear()

    if mod_action == "block":
        await start_block_flow(message.chat.id, message.from_user.id, target_id)
        return

    await show_player_menu(message.chat.id, target_id)

# ============ УПРАВЛЕНИЕ ИГРОКОМ: МЕНЮ ============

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

    # Кулдаун карт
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

    # Кулдаун бонуса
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

    cd_lvl = get_upgrade_level(target_id, "cooldown")
    co_lvl = get_upgrade_level(target_id, "coins")
    ex_lvl = get_upgrade_level(target_id, "exp")

    # Статусы
    statuses = []
    if is_blocked(target_id):
        reason = get_block_reason(target_id)
        statuses.append(f"🚫 Забанен ({escape_html(reason[:40])})")
    if not statuses:
        statuses.append("✅ Активен")
    status_text = "\n".join(statuses)

    # Кастомный ник (ищем в истории)
    display_nick = None
    for entry in reversed(user_history.get(target_id, [])):
        if entry.get("action") == "Кастомный ник":
            display_nick = entry.get("details")
            break
    nick_text = f"\n🏷 Ник: <b>{escape_html(display_nick)}</b>" if display_nick else ""

    text = (
        f"👤 <b>{escape_html(name)}</b>{vip_mark}\n"
        f"{THICK_LINE}\n"
        f"🆔 ID: <code>{target_id}</code>{nick_text}\n"
        f"{status_text}\n"
        f"{THICK_LINE}\n"
        f"💸 Монеты: <b>{coins:,}</b>\n"
        f"💎 Опыт: <b>{exp:,}</b>\n"
        f"🃏 Карт: <b>{cards_count}</b>\n"
        f"⚡ Прокачка: кд <b>{cd_lvl}</b> | монеты <b>{co_lvl}</b> | опыт <b>{ex_lvl}</b>\n"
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
        [InlineKeyboardButton(text="📦 Инвентарь", callback_data=f"plr_inventory:{target_id}"),
         InlineKeyboardButton(text="📥 Экспорт JSON", callback_data=f"plr_export:{target_id}")],
        [InlineKeyboardButton(text="⚡ Прокачка", callback_data=f"plr_upg_menu:{target_id}"),
         InlineKeyboardButton(text="⭐ VIP", callback_data=f"plr_vip_menu:{target_id}")],
        [InlineKeyboardButton(text="⏱ Сброс КД карт", callback_data=f"plr_reset_cd:{target_id}"),
         InlineKeyboardButton(text="🎁 Сброс КД бонуса", callback_data=f"plr_reset_bonus:{target_id}")],
        [InlineKeyboardButton(text="⏱ Установить КД", callback_data=f"plr_set_cd:{target_id}"),
         InlineKeyboardButton(text="🏷 Изменить ник", callback_data=f"plr_set_nick:{target_id}")],
        [InlineKeyboardButton(text="💸 Штраф", callback_data=f"plr_fine:{target_id}"),
         InlineKeyboardButton(text="📦 Очистить инвентарь", callback_data=f"plr_clear_inv:{target_id}")],
        [InlineKeyboardButton(text="📜 История", callback_data=f"plr_hist:{target_id}")],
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

# ============ ЕДИНЫЙ ОБРАБОТЧИК ВВОДА (все поля) ============

@router.message(PlayerManage.waiting_value)
async def plr_value_input(message: Message, state: FSMContext) -> None:
    """
    Единый обработчик PlayerManage.waiting_value:
    монеты, опыт, VIP-дата, установка КД, ник.
    """
    if not is_admin(message.from_user.id):
        await state.clear()
        return
    if message.text and message.text.strip().lower() == "/cancel":
        await state.clear()
        await message.reply("❌ Отменено.")
        return

    data = await state.get_data()
    target_id = data.get("plr_target")
    field = data.get("plr_field")

    if not target_id or not field:
        await state.clear()
        await message.reply("❌ Сессия истекла.")
        return

    # === VIP ДО ДАТЫ (концепт 39) ===
    if field == "vip_date":
        if not message.text:
            await message.reply("❌ Введите дату.")
            return
        try:
            dt = datetime.strptime(message.text.strip(), "%d.%m.%Y %H:%M").replace(tzinfo=MSK)
            if dt <= now_msk():
                await message.reply("❌ Дата должна быть в будущем.")
                return
        except Exception:
            await message.reply("❌ Формат: <code>ДД.ММ.ГГГГ ЧЧ:ММ</code>",
                                 parse_mode=ParseMode.HTML)
            return

        user_vip_promos[target_id] = {"expires_at": dt}
        save_vip_promos()
        log_action(message.from_user.id, "Выдал VIP до даты (админ)",
                   f"{target_id} до {dt.isoformat()}")
        await state.clear()

        await message.reply(
            f"✅ VIP для <code>{target_id}</code> до <b>{dt.strftime('%d.%m.%Y %H:%M')} МСК</b>",
            parse_mode=ParseMode.HTML,
        )
        await show_player_menu(message.chat.id, target_id)
        return

    # === УСТАНОВИТЬ КД (концепт 40) ===
    if field == "set_cd":
        if not message.text:
            await message.reply("❌ Введите число секунд.")
            return
        try:
            seconds = int(message.text.strip())
            if seconds < 0:
                raise ValueError
        except ValueError:
            await message.reply("❌ Введите целое число секунд (≥0).")
            return

        if seconds == 0:
            user_cooldowns.pop(target_id, None)
        else:
            # «Осталось N секунд» → last = now - (cooldown - N)
            cd = get_cooldown_for_user(target_id)
            if cd <= 0:
                # У админа/VIP кулдаун может быть 0 — тогда просто ставим last = now
                user_cooldowns[target_id] = now_msk()
            else:
                user_cooldowns[target_id] = now_msk() - timedelta(seconds=cd - seconds)
        save_user_cooldowns()
        log_action(message.from_user.id, "Установил КД (админ)", f"{target_id} = {seconds}с")
        await state.clear()

        await message.reply(
            f"✅ Кулдаун карт для <code>{target_id}</code>: <b>{seconds} сек</b>",
            parse_mode=ParseMode.HTML,
        )
        await show_player_menu(message.chat.id, target_id)
        return

    # === КАСТОМНЫЙ НИК (концепт 42) ===
    if field == "nick":
        if not message.text:
            await message.reply("❌ Введите ник текстом (или «-» для сброса).")
            return

        nick = message.text.strip()

        if nick == "-":
            # Удаляем все записи «Кастомный ник»
            hist = user_history.get(target_id, [])
            user_history[target_id] = [e for e in hist if e.get("action") != "Кастомный ник"]
            save_history()
            await state.clear()
            await message.reply("✅ Ник сброшен.")
            await show_player_menu(message.chat.id, target_id)
            return

        if len(nick) > 32:
            await message.reply("❌ Максимум 32 символа.")
            return

        log_action(target_id, "Кастомный ник", nick)
        save_history()
        await state.clear()

        await message.reply(
            f"✅ Кастомный ник для <code>{target_id}</code>: <b>{escape_html(nick)}</b>",
            parse_mode=ParseMode.HTML,
        )
        await show_player_menu(message.chat.id, target_id)
        return

    # === МОНЕТЫ / ОПЫТ (установить точное значение) ===
    try:
        val = int((message.text or "").strip())
        if val < 0:
            raise ValueError
    except Exception:
        await message.reply("❌ Введите целое число ≥0.")
        return

    if field == "coins":
        user_coins[target_id] = val
        save_coins()
        label = "💸 Монеты"
    elif field == "exp":
        user_exp[target_id] = val
        save_exp()
        label = "💎 Опыт"
    else:
        await state.clear()
        await message.reply("❌ Неизвестное поле.")
        return

    log_action(message.from_user.id, "Изменил поле игрока",
               f"{target_id} {field}={val}")

    await state.clear()

    await message.reply(
        f"✅ {label} игрока <code>{target_id}</code> → <b>{val:,}</b>",
        parse_mode=ParseMode.HTML,
    )
    await show_player_menu(message.chat.id, target_id)

# ============ ИНВЕНТАРЬ ИГРОКА (просмотр) ============

@router.callback_query(F.data.startswith("plr_inventory:"))
async def plr_inventory(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    try:
        target_id = int(callback.data.split(":", 1)[1])
    except Exception:
        await callback.answer("❌ Ошибка")
        return
    await callback.answer()
    await show_admin_player_inventory(callback.message.chat.id, target_id, 0,
                                       message_id=callback.message.message_id)


async def show_admin_player_inventory(chat_id: int, target_id: int, page: int = 0,
                                       message_id: int | None = None) -> None:
    inv = _inventory_counts(target_id)
    if not inv:
        text = (
            f"📦 <b>ИНВЕНТАРЬ ИГРОКА</b>\n"
            f"🆔 <code>{target_id}</code>\n"
            f"{THICK_LINE}\n"
            f"📭 Пусто."
        )
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔙 К игроку", callback_data=f"plr_back:{target_id}")],
        ])
        if message_id:
            try:
                await bot.edit_message_text(text, chat_id=chat_id, message_id=message_id,
                                            reply_markup=kb, parse_mode=ParseMode.HTML)
                return
            except Exception:
                pass
        await bot.send_message(chat_id, text, reply_markup=kb, parse_mode=ParseMode.HTML)
        return

    sorted_cards = sorted(inv.items(), key=lambda x: x[0])
    total_items = len(sorted_cards)
    total_pages = max(1, (total_items + ADMIN_INVENTORY_PER_PAGE - 1) // ADMIN_INVENTORY_PER_PAGE)
    page = max(0, min(page, total_pages - 1))
    start = page * ADMIN_INVENTORY_PER_PAGE
    page_items = sorted_cards[start:start + ADMIN_INVENTORY_PER_PAGE]

    lines = []
    for card_name, count in page_items:
        rarity = get_card_rarity(card_name)
        emoji = (get_rarity(rarity) or {}).get("emoji", "❔")
        icon = get_card_media_icon(card_name)
        lines.append(f"{icon} {emoji} <b>{escape_html(card_name)}</b> — {count} шт.")

    buttons = []
    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton(text="◀️",
                                          callback_data=f"plr_inv_page:{target_id}:{page - 1}"))
    nav.append(InlineKeyboardButton(text=f"{page + 1}/{total_pages}", callback_data="plr_noop"))
    if page < total_pages - 1:
        nav.append(InlineKeyboardButton(text="▶️",
                                          callback_data=f"plr_inv_page:{target_id}:{page + 1}"))
    if nav:
        buttons.append(nav)
    buttons.append([InlineKeyboardButton(text="🔙 К игроку", callback_data=f"plr_back:{target_id}")])

    text = (
        f"📦 <b>ИНВЕНТАРЬ ИГРОКА</b>\n"
        f"🆔 <code>{target_id}</code>\n"
        f"{THICK_LINE}\n"
        f"Всего уникальных: <b>{total_items}</b>\n"
        f"Страница: <b>{page + 1}/{total_pages}</b>\n"
        f"{THICK_LINE}\n"
        + "\n".join(lines) +
        f"\n{THICK_LINE}"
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


@router.callback_query(F.data.startswith("plr_inv_page:"))
async def plr_inv_page(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    try:
        raw = callback.data[len("plr_inv_page:"):]
        target_str, page_str = raw.split(":")
        target_id = int(target_str)
        page = int(page_str)
    except Exception:
        await callback.answer("❌ Ошибка")
        return
    await callback.answer()
    await show_admin_player_inventory(callback.message.chat.id, target_id, page,
                                       message_id=callback.message.message_id)

# ============ ЭКСПОРТ ИГРОКА (концепт 15) ============

@router.callback_query(F.data.startswith("plr_export:"))
async def plr_export(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    try:
        target_id = int(callback.data.split(":", 1)[1])
    except Exception:
        await callback.answer("❌ Ошибка")
        return
    await callback.answer()

    try:
        ch = await bot.get_chat(target_id)
        name = ch.first_name or f"ID {target_id}"
        if ch.username:
            name += f" (@{ch.username})"
    except Exception:
        name = f"ID {target_id}"

    export_data = {
        "version": 1,
        "exported_at": now_msk().isoformat(),
        "user_id": target_id,
        "name": name,
        "coins": user_coins.get(target_id, 0),
        "exp": user_exp.get(target_id, 0),
        "cards": list(user_cards.get(target_id, [])),
        "upgrades": user_upgrades.get(target_id, {}),
        "vip_forever": target_id in user_vip,
        "vip_promo": (
            user_vip_promos[target_id]["expires_at"].isoformat()
            if target_id in user_vip_promos else None
        ),
        "bonus_last_used": user_bonus.get(target_id, {}).get("last_used"),
        "cooldown_last": (
            user_cooldowns[target_id].isoformat()
            if target_id in user_cooldowns else None
        ),
        "history": user_history.get(target_id, []),
        "blocked": is_blocked(target_id),
        "blocked_reason": get_block_reason(target_id) if is_blocked(target_id) else None,
    }

    content = json.dumps(export_data, ensure_ascii=False, indent=2, default=str)
    filename = f"player_{target_id}_{now_msk().strftime('%Y%m%d_%H%M')}.json"

    try:
        file = BufferedInputFile(content.encode("utf-8"), filename=filename)
        await bot.send_document(
            callback.message.chat.id, file,
            caption=(
                f"📥 <b>Экспорт игрока</b>\n"
                f"{THICK_LINE}\n"
                f"🆔 <code>{target_id}</code>\n"
                f"📝 {escape_html(name)}\n"
                f"🃏 Карт: <b>{len(export_data['cards'])}</b>\n"
                f"📜 Записей истории: <b>{len(export_data['history'])}</b>"
            ),
            parse_mode=ParseMode.HTML,
        )
    except Exception as e:
        await callback.message.answer(f"❌ Ошибка экспорта: {e}")

# ============ ПРОКАЧКА ИГРОКА ============

@router.callback_query(F.data.startswith("plr_upg_menu:"))
async def plr_upg_menu(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    try:
        target_id = int(callback.data.split(":", 1)[1])
    except Exception:
        await callback.answer("❌ Ошибка")
        return
    await callback.answer()

    cd_lvl = get_upgrade_level(target_id, "cooldown")
    co_lvl = get_upgrade_level(target_id, "coins")
    ex_lvl = get_upgrade_level(target_id, "exp")

    cd_max = get_upgrade_max_level("cooldown")
    co_max = get_upgrade_max_level("coins")
    ex_max = get_upgrade_max_level("exp")

    text = (
        f"⚡ <b>ПРОКАЧКА ИГРОКА</b>\n"
        f"🆔 <code>{target_id}</code>\n"
        f"{THICK_LINE}\n"
        f"⏱ Кулдаун: <b>{cd_lvl}/{cd_max}</b>\n"
        f"💸 Монетки: <b>{co_lvl}/{co_max}</b>\n"
        f"💎 Опыт: <b>{ex_lvl}/{ex_max}</b>\n"
        f"{THICK_LINE}"
    )

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text=f"⏱ Кулдаун ({cd_lvl}/{cd_max})",
            callback_data=f"plr_upg_set:{target_id}:cooldown"
        )],
        [InlineKeyboardButton(
            text=f"💸 Монетки ({co_lvl}/{co_max})",
            callback_data=f"plr_upg_set:{target_id}:coins"
        )],
        [InlineKeyboardButton(
            text=f"💎 Опыт ({ex_lvl}/{ex_max})",
            callback_data=f"plr_upg_set:{target_id}:exp"
        )],
        [InlineKeyboardButton(text="🔄 Сбросить всё", callback_data=f"plr_reset_upg:{target_id}")],
        [InlineKeyboardButton(text="🔙 К игроку", callback_data=f"plr_back:{target_id}")],
    ])
    try:
        await bot.edit_message_text(text, chat_id=callback.message.chat.id,
                                    message_id=callback.message.message_id,
                                    reply_markup=kb, parse_mode=ParseMode.HTML)
    except Exception:
        await bot.send_message(callback.message.chat.id, text,
                               reply_markup=kb, parse_mode=ParseMode.HTML)


@router.callback_query(F.data.startswith("plr_upg_set:"))
async def plr_upg_set_start(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    try:
        _, target_str, branch = callback.data.split(":")
        target_id = int(target_str)
    except Exception:
        await callback.answer("❌ Ошибка")
        return
    await callback.answer()

    if branch not in ("cooldown", "coins", "exp"):
        await callback.answer("❌ Неверная ветка", show_alert=True)
        return

    cur_lvl = get_upgrade_level(target_id, branch)
    max_lvl = get_upgrade_max_level(branch)
    names = {"cooldown": "⏱ Кулдаун", "coins": "💸 Монетки", "exp": "💎 Опыт"}

    await state.set_state(PlayerManage.waiting_value)
    await state.update_data(plr_target=target_id, plr_field=f"upg:{branch}")

    await callback.message.answer(
        f"⚡ <b>{names[branch]}</b>\n"
        f"🆔 <code>{target_id}</code>\n"
        f"{THICK_LINE}\n"
        f"Сейчас: <b>{cur_lvl}/{max_lvl}</b>\n\n"
        f"Введите новый уровень (0–{max_lvl}):\n\n<i>/cancel</i>",
        parse_mode=ParseMode.HTML,
    )


@router.callback_query(F.data.startswith("plr_reset_upg:"))
async def plr_reset_upg(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    target_id = int(callback.data.split(":", 1)[1])
    user_upgrades[target_id] = {"cooldown": 0, "coins": 0, "exp": 0}
    save_upgrades()
    log_action(callback.from_user.id, "Сбросил прокачку (админ)", str(target_id))
    await callback.answer("✅ Прокачка сброшена", show_alert=True)
    await show_player_menu(callback.message.chat.id, target_id,
                            message_id=callback.message.message_id)

# ============ VIP ИГРОКА ============

@router.callback_query(F.data.startswith("plr_vip_menu:"))
async def plr_vip_menu(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    try:
        target_id = int(callback.data.split(":", 1)[1])
    except Exception:
        await callback.answer("❌ Ошибка")
        return
    await callback.answer()

    vip_text = get_vip_expiry_text(target_id) or "❌ Нет"

    text = (
        f"⭐ <b>VIP ИГРОКА</b>\n"
        f"🆔 <code>{target_id}</code>\n"
        f"{THICK_LINE}\n"
        f"Статус: <b>{vip_text}</b>\n"
        f"{THICK_LINE}"
    )

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Выдать на 30 дней",
                                callback_data=f"plr_vip_give:{target_id}")],
        [InlineKeyboardButton(text="⏱ Выдать навсегда",
                                callback_data=f"plr_vip_forever:{target_id}")],
        [InlineKeyboardButton(text="📅 Выдать до даты",
                                callback_data=f"plr_vip_date:{target_id}")],
        [InlineKeyboardButton(text="❌ Забрать VIP",
                                callback_data=f"plr_vip_take:{target_id}")],
        [InlineKeyboardButton(text="🔙 К игроку", callback_data=f"plr_back:{target_id}")],
    ])
    try:
        await bot.edit_message_text(text, chat_id=callback.message.chat.id,
                                    message_id=callback.message.message_id,
                                    reply_markup=kb, parse_mode=ParseMode.HTML)
    except Exception:
        await bot.send_message(callback.message.chat.id, text,
                               reply_markup=kb, parse_mode=ParseMode.HTML)


@router.callback_query(F.data.startswith("plr_vip_give:"))
async def plr_vip_give(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    target_id = int(callback.data.split(":", 1)[1])

    existing = user_vip_promos.get(target_id, {}).get("expires_at")
    base = now_msk()
    if existing and existing > base:
        base = existing
    expires = base + timedelta(days=30)
    user_vip_promos[target_id] = {"expires_at": expires}
    save_vip_promos()
    log_action(callback.from_user.id, "Выдал VIP (админ)", f"{target_id} на 30 дней")

    await callback.answer("⭐ VIP выдан на 30 дней", show_alert=True)
    await show_player_menu(callback.message.chat.id, target_id,
                            message_id=callback.message.message_id)


@router.callback_query(F.data.startswith("plr_vip_forever:"))
async def plr_vip_forever(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    target_id = int(callback.data.split(":", 1)[1])

    user_vip[target_id] = True
    user_vip_promos.pop(target_id, None)
    save_vip()
    save_vip_promos()
    log_action(callback.from_user.id, "Выдал VIP навсегда (админ)", str(target_id))

    await callback.answer("⭐ VIP навсегда", show_alert=True)
    await show_player_menu(callback.message.chat.id, target_id,
                            message_id=callback.message.message_id)


@router.callback_query(F.data.startswith("plr_vip_take:"))
async def plr_vip_take(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    target_id = int(callback.data.split(":", 1)[1])

    had = target_id in user_vip or target_id in user_vip_promos
    user_vip.pop(target_id, None)
    user_vip_promos.pop(target_id, None)
    save_vip()
    save_vip_promos()
    log_action(callback.from_user.id, "Забрал VIP (админ)", str(target_id))

    if had:
        await callback.answer("✅ VIP забран", show_alert=True)
    else:
        await callback.answer("⚠️ У игрока не было VIP", show_alert=True)

    await show_player_menu(callback.message.chat.id, target_id,
                            message_id=callback.message.message_id)


@router.callback_query(F.data.startswith("plr_vip_date:"))
async def plr_vip_date(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()
    target_id = int(callback.data.split(":", 1)[1])

    await state.set_state(PlayerManage.waiting_value)
    await state.update_data(plr_target=target_id, plr_field="vip_date")

    await callback.message.answer(
        f"📅 <b>VIP до даты</b>\n{THICK_LINE}\n"
        f"🆔 <code>{target_id}</code>\n\n"
        f"Введите дату в формате <code>ДД.ММ.ГГГГ ЧЧ:ММ</code>\n"
        f"Например: <code>31.12.2026 23:59</code>\n\n"
        f"<i>Отмена: /cancel</i>",
        parse_mode=ParseMode.HTML,
    )

# ============ СБРОС КУЛДАУНОВ ============

@router.callback_query(F.data.startswith("plr_reset_cd:"))
async def plr_reset_cd(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    target_id = int(callback.data.split(":", 1)[1])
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
    target_id = int(callback.data.split(":", 1)[1])
    if target_id in user_bonus:
        user_bonus.pop(target_id, None)
        save_bonus()
    await callback.answer("✅ Кулдаун бонуса сброшен", show_alert=True)
    await show_player_menu(callback.message.chat.id, target_id,
                            message_id=callback.message.message_id)

# ============ УСТАНОВИТЬ КД ============

@router.callback_query(F.data.startswith("plr_set_cd:"))
async def plr_set_cd(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()
    target_id = int(callback.data.split(":", 1)[1])

    await state.set_state(PlayerManage.waiting_value)
    await state.update_data(plr_target=target_id, plr_field="set_cd")

    await callback.message.answer(
        f"⏱ <b>Установить кулдаун карт</b>\n{THICK_LINE}\n"
        f"🆔 <code>{target_id}</code>\n\n"
        f"Введите <b>секунды</b> (сколько ещё ждать):\n"
        f"<i>0 = готов сейчас</i>\n\n"
        f"<i>Отмена: /cancel</i>",
        parse_mode=ParseMode.HTML,
    )

# ============ НИК ============

@router.callback_query(F.data.startswith("plr_set_nick:"))
async def plr_set_nick(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()
    target_id = int(callback.data.split(":", 1)[1])

    await state.set_state(PlayerManage.waiting_value)
    await state.update_data(plr_target=target_id, plr_field="nick")

    await callback.message.answer(
        f"🏷 <b>Кастомный ник</b>\n{THICK_LINE}\n"
        f"🆔 <code>{target_id}</code>\n\n"
        f"Введите новый отображаемый ник (до 32 символов):\n"
        f"<i>Отправить «-» — сбросить</i>\n\n"
        f"<i>Отмена: /cancel</i>",
        parse_mode=ParseMode.HTML,
    )

# ============ ШТРАФ ============

@router.callback_query(F.data.startswith("plr_fine:"))
async def plr_fine_start(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()
    target_id = int(callback.data.split(":", 1)[1])

    if not is_feature_enabled("fines"):
        await callback.answer("❌ Штрафы выключены", show_alert=True)
        return

    balance = user_coins.get(target_id, 0)
    await state.set_state(PlayerManage.waiting_fine_amount)
    await state.update_data(fine_target=target_id)

    await callback.message.answer(
        f"💸 <b>Штраф игрока</b>\n{THICK_LINE}\n"
        f"🆔 <code>{target_id}</code>\n"
        f"💰 Баланс: <b>{balance:,}</b>\n\n"
        f"Введите <b>сумму штрафа</b> (монет, ≥1):\n\n"
        f"<i>Отмена: /cancel</i>",
        parse_mode=ParseMode.HTML,
    )


@router.message(PlayerManage.waiting_fine_amount)
async def plr_fine_amount(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        await state.clear()
        return
    if message.text and message.text.strip().lower() == "/cancel":
        await state.clear()
        await message.reply("❌ Отменено.")
        return

    try:
        amount = int((message.text or "").strip())
        if amount < 1:
            raise ValueError
    except Exception:
        await message.reply("❌ Введите целое число ≥1.")
        return

    data = await state.get_data()
    target_id = data.get("fine_target")
    if not target_id:
        await state.clear()
        await message.reply("❌ Сессия истекла.")
        return

    balance = user_coins.get(target_id, 0)
    if balance <= 0:
        await state.clear()
        await message.reply("❌ У игрока нет монет для списания.")
        return

    actual = min(amount, balance)
    await state.update_data(fine_amount=actual)
    await state.set_state(PlayerManage.waiting_fine_reason)

    await message.reply(
        f"💸 Сумма штрафа: <b>{actual:,}</b> монет\n"
        f"{THICK_LINE}\n"
        f"Введите <b>причину</b> штрафа (до 100 символов):\n\n"
        f"<i>Отмена: /cancel</i>",
        parse_mode=ParseMode.HTML,
    )


@router.message(PlayerManage.waiting_fine_reason)
async def plr_fine_reason(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        await state.clear()
        return
    if message.text and message.text.strip().lower() == "/cancel":
        await state.clear()
        await message.reply("❌ Отменено.")
        return

    if not message.text or len(message.text.strip()) < 3:
        await message.reply("❌ Причина минимум 3 символа.")
        return

    data = await state.get_data()
    target_id = data.get("fine_target")
    amount = data.get("fine_amount", 0)
    await state.clear()

    if not target_id or not amount:
        await message.reply("❌ Сессия истекла.")
        return

    reason = message.text.strip()[:100]

    user_coins[target_id] = max(0, user_coins.get(target_id, 0) - amount)
    save_coins()
    log_action(target_id, "Штраф", f"-{amount} монет ({reason})")
    log_action(message.from_user.id, "Выписал штраф", f"{target_id}: -{amount} ({reason})")

    await message.reply(
        f"✅ <b>Штраф выписан</b>\n{THICK_LINE}\n"
        f"🆔 <code>{target_id}</code>\n"
        f"💸 Списано: <b>{amount:,}</b> монет\n"
        f"📝 Причина: {escape_html(reason)}",
        parse_mode=ParseMode.HTML,
    )

    try:
        await bot.send_message(
            target_id,
            f"💸 <b>Вам выписан штраф</b>\n"
            f"{THICK_LINE}\n"
            f"Сумма: <b>{amount:,}</b> монет\n"
            f"Причина: {escape_html(reason)}",
            parse_mode=ParseMode.HTML,
        )
    except Exception:
        pass

# ============ ВЫДАЧА / ЗАБОР КАРТ ============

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
        icon = get_card_media_icon(card_name)
        global_idx = start + idx_in_page
        buttons.append([InlineKeyboardButton(
            text=f"{icon} {emoji} {card_name} [{rarity}]",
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
        log_action(callback.from_user.id, "Выдал карту (админ)",
                   f"{card_name} → {target_id}")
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
            log_action(callback.from_user.id, "Забрал карту (админ)",
                       f"{card_name} ← {target_id}")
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

# ============ ОЧИСТКА ИНВЕНТАРЯ ============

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
    log_action(callback.from_user.id, "Очистил инвентарь (админ)",
               f"{target_id}, {count} карт")
    await callback.answer(f"✅ Очищено {count} карт", show_alert=True)
    try:
        await callback.message.delete()
    except Exception:
        pass
    await show_player_menu(callback.message.chat.id, target_id)

# ============ ИСТОРИЯ ============

@router.callback_query(F.data.startswith("plr_hist:"))
async def plr_hist(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    target_id = int(callback.data.split(":")[1])
    history = user_history.get(target_id, [])

    if not history:
        await callback.answer("📭 История пуста", show_alert=True)
        return

    lines = []
    for entry in history[-20:]:
        t = entry.get("time", "")[:16].replace("T", " ")
        a = entry.get("action", "?")
        d = entry.get("details", "")
        lines.append(f"• <b>{t}</b> — {escape_html(a)} {escape_html(d)}")

    text = (
        f"📜 <b>История игрока</b> <code>{target_id}</code>\n"
        f"{THICK_LINE}\n"
        f"Всего записей: <b>{len(history)}</b>\n"
        f"{THICK_LINE}\n"
        + "\n".join(lines) +
        f"\n{THICK_LINE}"
    )
    if len(text) > 4000:
        text = text[:4000] + "\n\n<i>...обрезано</i>"

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 К игроку", callback_data=f"plr_back:{target_id}")],
    ])
    await callback.answer()
    await callback.message.answer(text, reply_markup=kb, parse_mode=ParseMode.HTML)

# ============ ОЧИСТКА ИГРОКА ============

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
        f"Будут сброшены: монеты, опыт, карты, VIP, кулдауны, прокачка, бонус.\n"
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
    user_upgrades.pop(target_id, None)
    save_coins()
    save_exp()
    save_user_cards()
    save_vip()
    save_vip_promos()
    save_user_cooldowns()
    save_bonus()
    save_upgrades()
    log_action(callback.from_user.id, "Очистил игрока (админ)", str(target_id))
    await callback.answer("✅ Игрок очищен", show_alert=True)
    try:
        await callback.message.delete()
    except Exception:
        pass
    await show_player_menu(callback.message.chat.id, target_id)

# ============ ПОЛНОЕ УДАЛЕНИЕ ============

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
        f"Удалятся ВСЕ данные игрока, включая историю.\n"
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
              user_cooldowns, user_bonus, user_upgrades, user_history):
        d.pop(target_id, None)
    blocked_users.pop(target_id, None)
    save_coins()
    save_exp()
    save_user_cards()
    save_vip()
    save_vip_promos()
    save_user_cooldowns()
    save_bonus()
    save_upgrades()
    save_history()
    save_blocked_users()
    log_action(callback.from_user.id, "ПОЛНОЕ УДАЛЕНИЕ игрока (админ)", str(target_id))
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
        
        
# ============ /ADMINS (только создатель) ============

@router.message(Command("admins"))
async def admins_command(message: Message, state: FSMContext) -> None:
    if not is_creator(message.from_user.id):
        return

    lines = [f"🛡️ <code>{CREATOR_ID}</code> — создатель"]
    if admins:
        for uid in sorted(admins):
            try:
                ch = await bot.get_chat(uid)
                name = ch.first_name or f"ID {uid}"
                if ch.username:
                    name += f" (@{ch.username})"
            except Exception:
                name = f"ID {uid}"
            lines.append(f"👤 <b>{escape_html(name)}</b> — <code>{uid}</code>")
    else:
        lines.append("<i>Назначенных админов нет</i>")

    text = (
        f"👑 <b>УПРАВЛЕНИЕ АДМИНАМИ</b>\n"
        f"{THICK_LINE}\n"
        + "\n".join(lines) +
        f"\n{THICK_LINE}"
    )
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
        f"Отправьте <b>ID</b> или <b>@username</b>.\n\n"
        f"<i>Отмена: /cancel</i>",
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
        f"Отправьте <b>ID</b> или <b>@username</b>.\n\n"
        f"<i>Отмена: /cancel</i>",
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
        await message.reply("❌ Введите ID или @username.")
        return

    target_id = await _resolve_target_id(message.text)

    if not target_id:
        await message.reply("❌ Не удалось определить игрока. Попробуйте снова (или /cancel):")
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
        log_action(message.from_user.id, "Назначил админа", str(target_id))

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
        log_action(message.from_user.id, "Снял админа", str(target_id))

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

# ============ /PING + UPTIME (концепт 100) ============

@router.message(Command("ping"))
async def ping_command(message: Message) -> None:
    if not is_admin(message.from_user.id):
        return

    t0 = time.time()
    try:
        await bot.get_me()
        latency = int((time.time() - t0) * 1000)
    except Exception:
        latency = -1

    # Uptime
    if bot_start_time:
        delta = now_msk() - bot_start_time
        total_sec = int(delta.total_seconds())
        days = total_sec // 86400
        hours = (total_sec % 86400) // 3600
        minutes = (total_sec % 3600) // 60
        seconds = total_sec % 60
        uptime_text = f"{days}д {hours}ч {minutes}м {seconds}с"
    else:
        uptime_text = "—"

    online = len(get_online_players(15))

    text = (
        f"🏓 <b>PONG</b>\n"
        f"{THICK_LINE}\n"
        f"⚡ Задержка: <b>{latency} мс</b>\n"
        f"⏱ Uptime: <b>{uptime_text}</b>\n"
        f"🕐 Время: <b>{now_msk().strftime('%d.%m.%Y %H:%M:%S')} МСК</b>\n"
        f"👥 Онлайн (15 мин): <b>{online}</b>\n"
        f"🃏 Карт: <b>{len(cards_db)}</b>\n"
        f"👤 Игроков: <b>{len(_all_players_ids())}</b>\n"
        f"{THICK_LINE}"
    )
    await message.reply(text, parse_mode=ParseMode.HTML)

# ============ ИВЕНТЫ (концепты 25-29) ============

@router.callback_query(F.data == "adm_events_menu")
async def adm_events_menu(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()

    if not is_feature_enabled("events"):
        await callback.message.answer("❌ Механика «Ивенты» выключена.")
        return

    active = get_active_events()

    lines = []
    for evt in active:
        until = evt.get("until", "")
        try:
            until_text = parse_dt(until).strftime("%d.%m %H:%M")
        except Exception:
            until_text = "—"
        buffs = evt.get("buffs", {})
        buffs_text = []
        if buffs.get("exp_mult", 1.0) != 1.0:
            buffs_text.append(f"💎×{buffs['exp_mult']}")
        if buffs.get("coins_mult", 1.0) != 1.0:
            buffs_text.append(f"💸×{buffs['coins_mult']}")
        if buffs.get("rare_chance_mult", 1.0) != 1.0:
            buffs_text.append(f"🎲×{buffs['rare_chance_mult']}")
        lines.append(
            f"🎉 <b>{escape_html(evt.get('name', '—'))}</b>\n"
            f"   {' | '.join(buffs_text) if buffs_text else 'без бонусов'}\n"
            f"   ⏳ до {until_text}"
        )

    text = (
        f"🎊 <b>ИВЕНТЫ</b>\n"
        f"{THICK_LINE}\n"
        f"Активных: <b>{len(active)}</b>\n"
        f"{THICK_LINE}\n"
        + ("\n".join(lines) if lines else "<i>Нет активных ивентов</i>") +
        f"\n{THICK_LINE}"
    )

    buttons = []
    for i, evt in enumerate(active):
        eid = evt.get("id")
        buttons.append([InlineKeyboardButton(
            text=f"⚙️ {evt.get('name', '—')}",
            callback_data=f"evt_manage:{eid}",
        )])
    buttons.append([InlineKeyboardButton(text="➕ Создать ивент", callback_data="evt_create")])
    buttons.append([InlineKeyboardButton(text="🔙 Назад", callback_data="adm_back")])

    markup = InlineKeyboardMarkup(inline_keyboard=buttons)
    try:
        await callback.message.edit_text(text, reply_markup=markup, parse_mode=ParseMode.HTML)
    except Exception:
        await callback.message.answer(text, reply_markup=markup, parse_mode=ParseMode.HTML)


@router.callback_query(F.data == "evt_create")
async def evt_create_start(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()

    await state.set_state(NewEvent.waiting_name)
    await callback.message.answer(
        f"➕ <b>Новый ивент — Шаг 1/4</b>\n"
        f"{THICK_LINE}\n"
        f"Введите <b>название</b> ивента:\n"
        f"<i>Например: «Лавина монет»</i>\n\n"
        f"<i>Отмена: /cancel</i>",
        parse_mode=ParseMode.HTML,
    )


@router.message(NewEvent.waiting_name)
async def evt_create_name(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        await state.clear()
        return
    if message.text and message.text.strip().lower() == "/cancel":
        await state.clear()
        await message.reply("❌ Отменено.")
        return
    if not message.text or len(message.text.strip()) < 2:
        await message.reply("❌ Минимум 2 символа.")
        return

    await state.update_data(evt_name=message.text.strip()[:40])
    await state.set_state(NewEvent.waiting_desc)
    await message.reply(
        f"📝 <b>Шаг 2/4</b> — описание ивента (до 100 символов):\n"
        f"<i>Или «-» — без описания</i>\n\n<i>/cancel</i>",
        parse_mode=ParseMode.HTML,
    )


@router.message(NewEvent.waiting_desc)
async def evt_create_desc(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        await state.clear()
        return
    if message.text and message.text.strip().lower() == "/cancel":
        await state.clear()
        await message.reply("❌ Отменено.")
        return

    desc = (message.text or "").strip()
    if desc == "-":
        desc = ""
    desc = desc[:100]
    await state.update_data(evt_desc=desc)

    await state.set_state(NewEvent.waiting_hours)
    await message.reply(
        f"⏳ <b>Шаг 3/4</b> — длительность в <b>часах</b>:\n"
        f"<i>Например: 2 (два часа)</i>\n\n<i>/cancel</i>",
        parse_mode=ParseMode.HTML,
    )


@router.message(NewEvent.waiting_hours)
async def evt_create_hours(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        await state.clear()
        return
    if message.text and message.text.strip().lower() == "/cancel":
        await state.clear()
        await message.reply("❌ Отменено.")
        return

    try:
        hours = float((message.text or "").strip().replace(",", "."))
        if hours <= 0 or hours > 720:  # максимум 30 дней
            raise ValueError
    except Exception:
        await message.reply("❌ Введите число часов от 0.1 до 720.")
        return

    await state.update_data(evt_hours=hours)
    await state.set_state(NewEvent.waiting_buffs)
    await message.reply(
        f"🎁 <b>Шаг 4/4</b> — бонусы ивента\n"
        f"{THICK_LINE}\n"
        f"Введите <b>3 числа</b> через пробел:\n"
        f"<code>XP_mult COINS_mult RARE_mult</code>\n\n"
        f"<i>Например: <code>2 2 3</code> = ×2 опыт, ×2 монеты, ×3 шанс редких</i>\n"
        f"<i>Если бонус не нужен — ставьте 1</i>\n\n<i>/cancel</i>",
        parse_mode=ParseMode.HTML,
    )


@router.message(NewEvent.waiting_buffs)
async def evt_create_buffs(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        await state.clear()
        return
    if message.text and message.text.strip().lower() == "/cancel":
        await state.clear()
        await message.reply("❌ Отменено.")
        return

    parts = (message.text or "").strip().split()
    if len(parts) != 3:
        await message.reply("❌ Нужно ровно 3 числа: XP COINS RARE")
        return

    try:
        xp_mult = float(parts[0].replace(",", "."))
        coins_mult = float(parts[1].replace(",", "."))
        rare_mult = float(parts[2].replace(",", "."))
        if any(v <= 0 for v in (xp_mult, coins_mult, rare_mult)):
            raise ValueError
    except Exception:
        await message.reply("❌ Все числа должны быть > 0.")
        return

    data = await state.get_data()
    await state.clear()

    name = data.get("evt_name", "Ивент")
    desc = data.get("evt_desc", "")
    hours = data.get("evt_hours", 1)

    until_dt = now_msk() + timedelta(hours=hours)
    evt_id = f"evt_{int(now_msk().timestamp())}_{random.randint(100, 999)}"

    new_event = {
        "id": evt_id,
        "name": name,
        "description": desc,
        "until": until_dt.isoformat(),
        "buffs": {
            "exp_mult": xp_mult,
            "coins_mult": coins_mult,
            "rare_chance_mult": rare_mult,
        },
        "enabled": True,
        "paused_until": None,
    }

    events_list = settings.setdefault("custom_events", [])
    events_list.append(new_event)
    save_settings()

    log_action(message.from_user.id, "Создал ивент", f"{name} ({evt_id})")

    await message.reply(
        f"✅ <b>Ивент создан!</b>\n"
        f"{THICK_LINE}\n"
        f"🎉 Название: <b>{escape_html(name)}</b>\n"
        f"📝 Описание: {escape_html(desc) if desc else '—'}\n"
        f"🎁 Бонусы: 💎×{xp_mult} | 💸×{coins_mult} | 🎲×{rare_mult}\n"
        f"⏳ До: <b>{until_dt.strftime('%d.%m.%Y %H:%M')} МСК</b>\n"
        f"{THICK_LINE}",
        parse_mode=ParseMode.HTML,
    )


@router.callback_query(F.data.startswith("evt_manage:"))
async def evt_manage(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    await callback.answer()

    evt_id = callback.data.split(":", 1)[1]
    events_list = settings.get("custom_events", [])
    evt = next((e for e in events_list if e.get("id") == evt_id), None)

    if not evt:
        await callback.answer("❌ Ивент не найден", show_alert=True)
        return

    until = evt.get("until", "")
    try:
        until_text = parse_dt(until).strftime("%d.%m.%Y %H:%M")
    except Exception:
        until_text = "—"

    buffs = evt.get("buffs", {})
    paused_until = evt.get("paused_until")
    pause_text = ""
    if paused_until:
        try:
            pause_text = f"\n⏸ Пауза до: <b>{parse_dt(paused_until).strftime('%d.%m %H:%M')}</b>"
        except Exception:
            pass

    text = (
        f"⚙️ <b>{escape_html(evt.get('name', '—'))}</b>\n"
        f"{THICK_LINE}\n"
        f"📝 {escape_html(evt.get('description', '') or '—')}\n"
        f"{THICK_LINE}\n"
        f"🎁 Бонусы:\n"
        f"  💎 Опыт: <b>×{buffs.get('exp_mult', 1.0)}</b>\n"
        f"  💸 Монеты: <b>×{buffs.get('coins_mult', 1.0)}</b>\n"
        f"  🎲 Шанс редких: <b>×{buffs.get('rare_chance_mult', 1.0)}</b>\n"
        f"{THICK_LINE}\n"
        f"⏳ До: <b>{until_text}</b>{pause_text}\n"
        f"{THICK_LINE}"
    )

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⏸ Пауза (на 1ч)", callback_data=f"evt_pause:{evt_id}")],
        [InlineKeyboardButton(text="⏩ Продлить на 1ч", callback_data=f"evt_extend:{evt_id}")],
        [InlineKeyboardButton(text="🗑 Удалить ивент", callback_data=f"evt_delete:{evt_id}")],
        [InlineKeyboardButton(text="🔙 К ивентам", callback_data="adm_events_menu")],
    ])
    try:
        await callback.message.edit_text(text, reply_markup=kb, parse_mode=ParseMode.HTML)
    except Exception:
        await callback.message.answer(text, reply_markup=kb, parse_mode=ParseMode.HTML)


@router.callback_query(F.data.startswith("evt_pause:"))
async def evt_pause(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return

    evt_id = callback.data.split(":", 1)[1]
    events_list = settings.get("custom_events", [])
    evt = next((e for e in events_list if e.get("id") == evt_id), None)

    if not evt:
        await callback.answer("❌ Не найден")
        return

    # Пауза = сдвигаем until вперёд на 1 час
    try:
        until = parse_dt(evt["until"])
        evt["until"] = (until + timedelta(hours=1)).isoformat()
        evt["paused_until"] = (now_msk() + timedelta(hours=1)).isoformat()
        save_settings()
        await callback.answer("⏸ Ивент на паузе 1 час", show_alert=True)
    except Exception as e:
        await callback.answer(f"❌ {e}", show_alert=True)

    await evt_manage(callback)


@router.callback_query(F.data.startswith("evt_extend:"))
async def evt_extend(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return

    evt_id = callback.data.split(":", 1)[1]
    events_list = settings.get("custom_events", [])
    evt = next((e for e in events_list if e.get("id") == evt_id), None)

    if not evt:
        await callback.answer("❌ Не найден")
        return

    try:
        until = parse_dt(evt["until"])
        evt["until"] = (until + timedelta(hours=1)).isoformat()
        save_settings()
        await callback.answer("⏩ Продлён на 1 час", show_alert=True)
    except Exception as e:
        await callback.answer(f"❌ {e}", show_alert=True)

    await evt_manage(callback)


@router.callback_query(F.data.startswith("evt_delete:"))
async def evt_delete(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return

    evt_id = callback.data.split(":", 1)[1]
    events_list = settings.get("custom_events", [])
    new_list = [e for e in events_list if e.get("id") != evt_id]

    if len(new_list) == len(events_list):
        await callback.answer("❌ Не найден")
        return

    settings["custom_events"] = new_list
    save_settings()
    await callback.answer("🗑 Ивент удалён", show_alert=True)
    await adm_events_menu(callback)

# ============ ИВЕНТЫ: АВТООЧИСТКА ============

async def events_cleanup_loop() -> None:
    """Раз в 5 минут убирает истёкшие ивенты."""
    while True:
        try:
            await asyncio.sleep(300)
            events_list = settings.get("custom_events", [])
            if not events_list:
                continue
            now = now_msk()
            new_list = []
            removed = 0
            for evt in events_list:
                until = evt.get("until")
                if not until:
                    continue
                try:
                    if now > parse_dt(until):
                        removed += 1
                        continue
                except Exception:
                    pass
                new_list.append(evt)

            if removed:
                settings["custom_events"] = new_list
                save_settings()
                print(f"[EVENTS] Удалено истёкших: {removed}")
        except Exception as e:
            print(f"[EVENTS LOOP] Ошибка: {e}")
            await asyncio.sleep(60)

# ============ ФОНОВЫЕ ЗАДАЧИ ============

async def vip_expiry_loop(bot_instance: Bot) -> None:
    """Каждые 5 минут проверяет истёкшие VIP."""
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
                        uid,
                        "⭐ <b>Ваш VIP закончился!</b>\n\nПродлить: /vip",
                        parse_mode=ParseMode.HTML,
                    )
                except Exception:
                    pass

            if expired:
                save_vip_promos()
                print(f"[VIP] Истёк у {len(expired)} игроков")
        except Exception as e:
            print(f"[VIP LOOP] Ошибка: {e}")
            await asyncio.sleep(60)


async def chat_activity_save_loop() -> None:
    """Каждые 5 минут сохраняет chat_activity (только если были изменения)."""
    global _pending_chat_save
    while True:
        try:
            await asyncio.sleep(300)
            if _pending_chat_save:
                save_chat_activity()
                _pending_chat_save = False
                print(f"[CHAT SAVE] Сохранено {len(chat_activity)} чатов")
        except Exception as e:
            print(f"[CHAT SAVE LOOP] Ошибка: {e}")
            await asyncio.sleep(60)


async def history_save_loop() -> None:
    """Раз в 5 минут сохраняет историю."""
    while True:
        try:
            await asyncio.sleep(300)
            if user_history:
                save_history()
        except Exception as e:
            print(f"[HISTORY SAVE] Ошибка: {e}")
            await asyncio.sleep(60)


async def blocked_expiry_loop() -> None:
    """Раз в 5 минут снимает истёкшие временные баны."""
    while True:
        try:
            await asyncio.sleep(300)
            now = now_msk()
            expired = []
            for uid, data in list(blocked_users.items()):
                until = data.get("until")
                if until:
                    try:
                        if now > parse_dt(until):
                            expired.append(uid)
                    except Exception:
                        expired.append(uid)

            for uid in expired:
                del blocked_users[uid]
                log_block_action(uid, 0, "unblock", "auto: истёк срок")

            if expired:
                save_blocked_users()
                save_block_history()
                print(f"[BLOCK] Авторазбан: {len(expired)}")
        except Exception as e:
            print(f"[BLOCK LOOP] Ошибка: {e}")
            await asyncio.sleep(60)

# ============ HEALTH CHECK ============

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
    global bot, bot_username, bot_start_time

    bot_start_time = now_msk()

    load_data()

    await start_health_server()

    bot = Bot(token=TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    me = await bot.get_me()
    bot_username = me.username

    dp = Dispatcher()
    dp.include_router(router)

    asyncio.create_task(vip_expiry_loop(bot))
    asyncio.create_task(chat_activity_save_loop())
    asyncio.create_task(history_save_loop())
    asyncio.create_task(blocked_expiry_loop())
    asyncio.create_task(events_cleanup_loop())

    print(f"[START] @{bot_username}")
    print(f"  Карт: {len(cards_db)}")
    print(f"  Админов: {len(admins)}")
    print(f"  Редкостей: {len(get_rarities())}")
    print(f"  VIP: {len(user_vip) + len(user_vip_promos)}")
    print(f"  Чатов: {len(chat_activity)}")
    print(f"  Забанено: {len(blocked_users)}")
    print(f"  Ивентов активных: {len(get_active_events())}")
    print(f"  Кулдаун: {get_cooldown()} сек")
    print(f"  GitHub: {GITHUB_REPO or 'локально'}")
    print(f"  QR: {'✅' if QR_AVAILABLE else '❌'}")

    await dp.start_polling(bot)

# ============ FALLBACK CALLBACK ============

@router.callback_query()
async def fallback_callback(callback: CallbackQuery) -> None:
    try:
        await callback.answer("⚠️ Действие устарело, открой меню заново", show_alert=False)
    except Exception:
        pass

# ============ TRACK_CHAT (в самом конце) ============

@router.message(F.text | F.photo | F.video | F.sticker | F.voice | F.document | F.audio)
async def track_chat(message: Message) -> None:
    """Ловит все сообщения, которые не поймали другие хендлеры."""
    user_id = message.from_user.id if message.from_user else 0
    if user_id:
        log_activity(user_id)

    # Считаем статистику чатов ВСЕГДА (до whitelist)
    try:
        _track_chat_inner(message)
    except Exception as e:
        print(f"[TRACK] Ошибка: {e}")

    # Бан/тех.режим/whitelist — только для личных предупреждений
    if not is_whitelisted(user_id):
        if is_blocked(user_id):
            # Раз в 5 минут напоминаем о бане
            try:
                key = f"block_{user_id}"
                last_warn = last_activity.get(key, 0)
                if isinstance(last_warn, str):
                    last_warn = parse_dt(last_warn).timestamp()
                if not last_warn or (now_msk().timestamp() - last_warn) > 300:
                    reason = get_block_reason(user_id)
                    await message.reply(
                        f"🚫 <b>Вы заблокированы</b>\n\n"
                        f"<blockquote>Причина: {escape_html(reason)}</blockquote>",
                        parse_mode=ParseMode.HTML,
                    )
                    last_activity[key] = now_msk().timestamp()
            except Exception:
                pass
        elif tech_mode.get("enabled") and message.chat.type == "private":
            try:
                key = f"tech_{user_id}"
                last_warn = last_activity.get(key, 0)
                if isinstance(last_warn, str):
                    last_warn = parse_dt(last_warn).timestamp()
                if not last_warn or (now_msk().timestamp() - last_warn) > 300:
                    await message.reply(tech_mode.get("message", "🔧 Тех. работы"))
                    last_activity[key] = now_msk().timestamp()
            except Exception:
                pass
        return

# ============ ТОЧКА ВХОДА ============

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
        try:
            save_chat_activity()
            save_history()
            save_vip_promos()
            save_blocked_users()
            save_reports()
        except Exception:
            pass