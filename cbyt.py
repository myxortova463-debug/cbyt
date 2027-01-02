"""
CardBot — переписан на pyTelegramBotAPI (telebot).
Функционал: карточки, инвентарь, VIP, промокоды, бонус, профиль,
апгрейд, трейд, движуха, статистика, track_chat, админ-панель,
белый список, тех.режим, механики, ивенты, модерация, штрафы.

Зависимости: pip install pyTelegramBotAPI qrcode pillow requests
"""

import telebot
from telebot.handler_backends import BaseMiddleware, CancelUpdate
from telebot.types import (
    InlineKeyboardMarkup, InlineKeyboardButton, 
    InputMediaPhoto, InputMediaVideo, InputMediaAnimation, LabeledPrice, BotCommand
)
import requests
import base64
import io
import json
import logging
import os
import random
import re
import signal
import sys
import time
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from collections import Counter
from datetime import datetime, timedelta, timezone

from flask import Flask, request as flask_request

try:
    import qrcode
    from PIL import Image, ImageDraw
    QR_AVAILABLE = True
except ImportError:
    QR_AVAILABLE = False
    print("[WARN] qrcode/pillow не установлены — QR не будет работать")

try:
    from PIL import Image as _PILImage
except ImportError:
    _PILImage = None

# ============ КОНФИГ ============

TOKEN = os.getenv("BOT_TOKEN") or os.getenv("TELEGRAM_BOT_TOKEN")
if not TOKEN:
    raise RuntimeError("BOT_TOKEN is not set. Add it in Render Environment Variables.")
MSK = timezone(timedelta(hours=3))
CREATOR_ID = 5956091492

bot = telebot.TeleBot(TOKEN, parse_mode="HTML", use_class_middlewares=True)
bot_username = ""

# GitHub-хранилище (из переменных окружения Render)
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN", "").strip()
GITHUB_REPO = os.getenv("GITHUB_REPO", "").strip() or "myxortova463-debug/cbyt"
GITHUB_BRANCH = "main"
_github_read_cache = {}
_github_read_lock = threading.Lock()

if not GITHUB_TOKEN or not GITHUB_REPO:
    print("[WARN] GITHUB_TOKEN / GITHUB_REPO не заданы — работаю локально")

# Файлы
CARDS_DB_FILE        = "cards.json"
USER_CARDS_FILE      = "user_cards.json"
USER_COINS_FILE      = "user_coins.json"
USER_EXP_FILE        = "user_exp.json"
PLAYER_NAMES_FILE    = "player_names.json"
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
DAILY_REWARDS_FILE   = "daily_rewards.json"
WINTER_FILE          = "winter_event.json"
GAME_SESSIONS_FILE   = "game_sessions.json"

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
TRADES_PER_PAGE = 7
inventory_filters: dict = {}

# Бонус
BONUS_COOLDOWN = 10800  # 3 часа
BONUS_CHANNEL = "@CBYTchannel"
BONUS_CHAT = "@CBYTchat"
BONUS_CHANNEL_URL = "https://t.me/CBYTchannel"
BONUS_CHAT_URL = "https://t.me/CBYTchat"

# Трейд
TRADE_TRIGGER_RE = re.compile(
    r"^\s*дать\s+(?:@([A-Za-z0-9_]{4,32})\s+)?(\d+)\s*([ОоOoМмMm]|СН|СНЕЖ[А-ЯЁ]+|МАНДАРИН[А-ЯЁ]*|МД)\s*$",
    re.IGNORECASE
)
TRADE_CURRENCY_PATTERN = re.compile(
    r"^\s*дать\s+(?:@\w+\s+)?\d+\s*(?:[ОоOoМмMm]|СН|СНЕЖ[А-ЯЁ]+|МАНДАРИН[А-ЯЁ]*|МД)\s*$",
    re.IGNORECASE
)
CARDS_TRADE_TRIGGERS = (
    "дать карточку", "дать карту",
    "передать карточку", "передать карту",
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
    "country": True, "craft": True, "war": True, "rulers": True, "spy": True, "city": True, "trade": True, "alliance": True,
    "cards": True, "inventory": True, "profile": True, "top": True,
    "bonus": True, "vip": True, "upgrade": True, "trade": True, "promo": True,
    "movement": True, "whitelist": True, "tech_mode": True, "events": True, "reports": True,
    "sell_cards": True, "fines": True,
    "auction": True, "daily_reward": True,
    "game_roulette": True, "game_wheel": True, "game_casino": True, "game_dice": True, "game_mines": True,
    "game_dealer": True, "game_coin": True, "game_roulette": True, "game_wheel": True,
}

# ============ ДЕФОЛТЫ ДЕП-ИГР ============
_BETS = {"min_bet": 10, "max_bet": 10000}
DEFAULT_GAMES = {
    "roulette": {**_BETS, "zero_chance": 2.7, "color_mult": 2, "zero_mult": 36},
    "wheel": {**_BETS, "x05_chance": 20, "x15_chance": 20, "x2_chance": 10, "x5_chance": 4, "x10_chance": 1},
    "casino": {**_BETS, "jackpot_chance": 3, "triple_chance": 10, "pair_chance": 22,
               "jackpot_mult": 10, "triple_mult": 3, "pair_mult": 1.5},
    "dice":   {**_BETS, "edge_chance": 16.7, "mid_chance": 15, "near_chance": 16.7,
               "jackpot_mult": 5, "near_mult": 0.5},
    "mines":  {**_BETS, "rtp": 95, "dud_chance": 0, "max_mult": 50},
    "dealer": {**_BETS, "min_score": 17, "dealer_stand": 17, "player_luck": 0, "dealer_luck": 0,
               "win_mult": 2, "blackjack_mult": 2.5},
    "coin":   {**_BETS, "win_chance": 48, "win_mult": 2},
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
        # ---- START / HELP ----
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
        "help": "❄️ <b>CBYT · ПОМОЩЬ И ПОДДЕРЖКА</b>",
        # ---- CARD ----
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
        "card_no_cards": "⚠️ В базе пока нет карточек!",
        "card_no_rarity": "⚠️ В настройках нет ни одной редкости!",
        "card_no_available": "⚠️ Нет доступных карт!",
        # ---- BONUS ----
        "next_bonus": "До следующего бонуса: {time}",
        "bonus_header": "🎁 <b>БОНУС</b>",
        "bonus_sub_msg": (
            "Чтобы получить бонусную карточку, подпишись:\n\n"
            "{ch_status} Канал: {channel}\n"
            "{chat_status} Чат: {chat}\n\n"
            "🎁 Бонус: <b>+1 карточка</b> вне кулдауна\n"
            "⏱️ Перезарядка: <b>{cd_text}</b>"
        ),
        "bonus_cooldown": (
            "🚫 <b>Бонус ещё не готов!</b>\n"
            + THICK_LINE + "\n"
            "<blockquote>Возвращайтесь через: {time}</blockquote>"
        ),
        # ---- PROFILE / TOP ----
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
        "top_empty": "   <i>Пока пусто</i>",
        "event_banner": "🎉 <b>Активен ивент:</b> {name}\n<i>{desc}</i>\n",
        # ---- INVENTORY ----
        "inv_empty": (
            "🎒 <b>ВАШ ИНВЕНТАРЬ</b>\n"
            + THICK_LINE + "\n"
            "📭 У вас пока нет карточек.\n\n"
            "<i>Напишите «карта» или /countryball, чтобы получить первую!</i>"
        ),
        "inv_list": (
            "🎒 <b>ВАШ ИНВЕНТАРЬ</b>\n"
            + THICK_LINE + "\n"
            "Нажмите на карточку, чтобы открыть её."
        ),
        "inv_card_caption": (
            "🃏 <b>{card}</b>\n\n"
            "🎨 Редкость: <b>{rarity}</b>\n"
            "📦 У вас: <b>{count} шт.</b>\n"
            "💰 Цена за 1: <b>{price}</b> монет"
        ),
        # ---- VIP ----
        "vip_header": "⭐ VIP СТАТУС",
        "vip_already": "⭐ <b>У вас уже есть VIP!</b>",
        "vip_private_only": "⭐ <b>VIP можно купить только в личке с ботом.</b>\nНапишите боту: @{username}",
        "vip_activated": "⭐ <b>VIP активирован на {days} дней!</b>",
        # ---- UPGRADE ----
        "upgrade_header": "⚡ ПРОКАЧКА",
        "upgrade_max": "🏅 Максимальный уровень!",
        # ---- TRADE ----
        "trade_help": (
            "💱 <b>ТРЕЙД</b>\n"
            + THICK_LINE + "\n"
            "<b>💸 Монеты / 💎 Опыт</b>\n\n"
            "<i>Ответь</i> на сообщение игрока и напиши:\n"
            "<code>Дать 100 М</code> — 100 монет\n"
            "<code>Дать 100 О</code> — 100 опыта\n\n"
            "Или укажи ник:\n"
            "<code>Дать @username 100 М</code>\n"
            "<code>Дать @username 100 О</code>\n"
            + THICK_LINE + "\n"
            "<b>🃏 Карточки</b>\n"
            "<i>Ответь</i> на сообщение игрока и напиши:\n"
            "<code>дать карточку</code>\n"
            "или\n"
            "<code>дать карточку @username</code>\n"
            + THICK_LINE
        ),
        # ---- AUCTION ----
        "auc_header": "🏛 <b>АУКЦИОН</b>",
        "auc_empty_buy": "📭 Активных лотов нет.",
        "auc_empty_my": "📭 Вы не выставили ни одной карты.",
        # ---- MODERATION ----
        "banned_msg": (
            "🚫 <b>Вы заблокированы!</b>\n"
            + THICK_LINE + "\n"
            "📋 Причина: {reason}{until}"
        ),
        "tech_msg_default": "🔧 Бот на технических работах. Заходите позже.",
        "whitelist_only": "🔒 <b>Бот работает только для участников белого списка.</b>",
        # ---- WINTER EVENT ----
        "winter_pumpkin_announce": "🎃 <b>ПОЯВИЛАСЬ СНЕЖНАЯ ТЫКВА!</b>\n\n❤️ Здоровье: <b>250 000</b>\n⏳ На битву 3 минуты. Жми «Бросить снежок»!",
        "winter_boss_announce": ("👑 <b>ПОЯВИЛСЯ ЛЕДЯНОЙ ХРАНИТЕЛЬ!</b>\n\n"
            "❤️ Здоровье: <b>500 000 / 500 000</b>\n"
            "⏳ Босс пробудет 3 минуты.\n"
            "❄️ Бросайте снежки: один бросок раз в 3 секунды.\n"
            "🎁 За каждый бросок начисляется 1 снежок валюты!"),
        "winter_boss_defeated": "🏆 <b>ЛЕДЯНОЙ ХРАНИТЕЛЬ ПОКИНУЛ АРЕНУ!</b>",
        "winter_boss_no_attackers": "В этот раз никто не успел атаковать босса.",
        "winter_boss_personal_reward": "🏆 Вы заняли <b>{place}-е место</b>!\n🎁 Награда: 🍊 <b>{amount}</b> мандаринок и ☃️ <b>{snowballs}</b> снежков за участие.",
        "winter_profile_header": "❄️ <b>ЗИМНЕЕ СОБЫТИЕ CBYT</b>",
        "winter_profile_body": ("☃️ Снежки: <b>{snowballs}</b>\n"
            "🍊 Мандаринки: <b>{mandarins}</b>\n"
            "💥 Урон: <b>{damage}</b> · уровень {damage_level}/10\n"
            "🍊 Множитель мандаринок: <b>x{mandarin_mult}</b> · уровень {mandarin_level}/3\n"
            "🎄 Ёлка: <b>{tree_level}/5</b> · бонус x{tree_mult}\n"
            "{boss_line}\n\nКоманды: /throw · /winterupgrade · /tree"),
        "winter_boss_result_line": "<blockquote>{place}. {name} — {damage} урона · 🍊 +{amount} · ☃️ {snowballs}</blockquote>",
        "winter_boss_inactive": "👑 Босс сейчас неактивен",
        "winter_event_disabled": "❄️ Зимние механики пока выключены администрацией.",
        "winter_boss_disabled": "Босс отключён",
        "winter_boss_already_defeated": "Босс уже побеждён",
        "winter_upgrade_bought_alert": "✅ Улучшение куплено!",
        "winter_tree_upgrade_unavailable": "Улучшение недоступно",
        "winter_tree_not_enough": "Недостаточно мандаринок",
        "winter_tree_photo_menu": "🎄 <b>ФОТОГРАФИИ ЁЛКИ</b>\nВыберите уровень, для которого хотите загрузить или заменить изображение.",
        "winter_photo_read_error": "❌ Не удалось прочитать фото. Попробуйте ещё раз.",
        "winter_photo_unknown_type": "❌ Неизвестный тип изображения.",
        "winter_photo_cancelled": "❌ Загрузка отменена.",
        "winter_photo_retry": "📷 Отправьте именно фотографию или /cancel.",
        "winter_photo_unknown_setting": "Неизвестная настройка",
        "winter_settings_updated": "Настройка обновлена",
        "winter_enabled_alert": "Зимние механики включены",
        "winter_upgrade_prompt": "⚒ <b>ЗИМНЯЯ ПРОКАЧКА</b>\n▬▬▬▬▬▬▬▬▬▬▬▬▬▬\nВыберите характеристику, которую хотите улучшить. Цена указана на кнопке.",
        "winter_top_header": "🏆 <b>ЗИМНИЕ РЕЙТИНГИ</b>",
        "winter_top_snowballs": "☃️ <b>Снежки</b>",
        "winter_top_mandarins": "🍊 <b>Мандаринки</b>",
        "winter_snow_currency_disabled": "Валюта снежков отключена",
        "winter_boss_gone": "Босс уже ушёл",
        "winter_boss_inactive_short": "Босс сейчас неактивен.",
        "winter_throw_wait": "⏱ Следующий бросок через {wait} сек.",
        "winter_throw_success": "❄️ Вы бросили снежок! Урон: <b>{damage}</b> · ☃️ +{amount} снежок валюты.",
        "winter_upgrades_disabled": "⚙️ Зимние улучшения отключены администрацией.",
        "winter_upgrade_max": "Максимальный уровень",
        "winter_currency_disabled": "Эта валюта отключена",
        "winter_not_enough_currency": "Недостаточно валюты",
        "winter_upgrade_purchased": "✅ Улучшение приобретено.",
        "winter_tree_disabled": "🎄 Ёлка отключена администрацией.",
        "winter_tree_caption": "🎄 <b>НОВОГОДНЯЯ ЁЛКА</b>\nУровень: <b>{level}/5</b>\nБонус ко всем наградам: <b>x{multiplier:.2f}</b>",
        "winter_tree_upgraded": "🎄 Ёлка улучшена до уровня <b>{level}/5</b>. Бонус: x{multiplier:.2f}",
        "winter_tree_upgrade_success": "🎄 Ёлка улучшена!",
        "winter_tree_upgrade_unavailable": "Улучшение недоступно",
        "winter_tree_not_enough": "Недостаточно мандаринок",
        "winter_top_empty": "Пока нет участников рейтинга.",
        "winter_mechanics_header": "❄️ <b>ЗИМНИЕ МЕХАНИКИ</b>\n\nПереключатели независимы. Рейтинги можно оставить включёнными даже при отключённой валюте.",
        "winter_boss_photo_prompt": "👑 Отправьте фотографию для объявления босса. Чтобы отменить: /cancel",
        "winter_tree_photo_prompt": "🎄 Отправьте фотографию для ёлки уровня {level}. Чтобы отменить: /cancel",
        "winter_photo_saved_boss": "Фото объявления босса сохранено.",
        "winter_photo_saved_tree": "Фото ёлки для уровня {level} сохранено.",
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
        "winter_throw": "❄️ Бросить снежок",
        "winter_damage_upgrade": "💥 Урон x2 · {price} 🍊",
        "winter_mandarin_upgrade": "🍊 Мандаринки x{multiplier} · {price} ☃️",
        "winter_refresh": "🔄 Обновить",
        "winter_tree_upgrade": "🎄 Улучшить до {level} уровня · {price} 🍊",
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
        "trade_daily_limit": 0,
        "games": json.loads(json.dumps(DEFAULT_GAMES)),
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
        "custom_events": [],
        "scheduled_events": [],
        "promo_limits": {
        "max_per_user_per_day": 0,
},
    "qr": {
        "fill_color": "white",
        "back_color": "black",
        "box_size": 10,
        "border": 2,
        "size": 500,
        "logo_percent": 20,
        "logo_enabled": True,
    },
}

DEFAULT_SETTINGS = _default_settings()

# ============ ХРАНИЛИЩЕ ============
cards_db: dict = {}
user_cards: dict = {}
user_coins: dict = {}
user_exp: dict = {}
player_names: dict = {}
_player_names_dirty = False
user_cooldowns: dict = {}
admins: set = set()
settings: dict = {}
features: dict = {}

user_vip: dict = {}
user_vip_promos: dict = {}
user_bonus: dict = {}
promo_codes: dict = {}
_last_web_promo_sync = 0.0
youtuber_activated_by: set = set()
pending_promo_edit: dict = {}

user_upgrades: dict = {}
upgrade_costs: dict = {}
chat_activity: dict = {}
user_history: dict = {}
daily_rewards: dict = {}
last_activity: dict = {}
winter_data: dict = {}

# Движуха
MOVEMENT_UNTIL = None

# Флаг для батч-сохранения chat_activity
_pending_chat_save = False

# Белый список
whitelist_enabled: bool = False
whitelist_ids: set = set()

# Тех. режим
tech_mode: dict = {"enabled": False, "message": "🔧 Бот на технических работах. Заходите позже."}

# Модерация
blocked_users: dict = {}
block_history: list = []
reports: list = []
_report_counter: int = 0

# FSM (замена aiogram FSMContext)
user_states: dict = {}       # {user_id: {"state": "...", ...data}}
user_temp_data: dict = {}    # {user_id: {...}} — временные данные без состояния

# Время старта бота
bot_start_time = None

# Кэш трейдов карт
pending_card_trades: dict = {}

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
    if user_id and is_admin(user_id):
        return True
    return bool(features.get(key, True))

# ============ FSM-ХЕЛПЕРЫ (замена aiogram) ============

def set_state(user_id: int, state: str, **data):
    """Установить состояние пользователя."""
    user_states[user_id] = {"state": state, **data}

def get_state(user_id: int) -> str:
    return user_states.get(user_id, {}).get("state", "")

def get_state_data(user_id: int) -> dict:
    # Не возвращаем служебное поле state: его повторная передача в
    # set_state(..., **get_state_data(...)) вызывала TypeError
    # "multiple values for argument 'state'" и обрывала создание промокода.
    return {k: v for k, v in user_states.get(user_id, {}).items() if k != "state"}

def update_state_data(user_id: int, **data):
    if user_id in user_states:
        user_states[user_id].update(data)

def clear_state(user_id: int):
    user_states.pop(user_id, None)

def check_state(state: str):
    """Возвращает функцию-фильтр для @bot.message_handler."""
    return lambda message: get_state(message.from_user.id) == state


# ============ MIDDLEWARE ДОСТУПА ============
# Блокировки, тех. режим, белый список — единая точка проверки.
# Только class-based middleware умеет по-настоящему отменить обработку (CancelUpdate).

def _access_denial(uid: int) -> tuple[str, str] | None:
    """None — пускаем. Иначе (текст для сообщения, текст для кнопки)."""
    if is_admin(uid):
        return None
    if is_blocked(uid):
        data = blocked_users.get(uid, {})
        reason = data.get("reason") or "без причины"
        until_text = ""
        if data.get("until"):
            try:
                until_text = f"\n⏰ До: <b>{parse_dt(data['until']).strftime('%d.%m.%Y %H:%M')} МСК</b>"
            except Exception:
                pass
        return (f"🚫 <b>Вы заблокированы!</b>\n{THICK_LINE}\n📋 Причина: {escape_html(reason)}{until_text}",
                "🚫 Вы заблокированы")
    if tech_mode.get("enabled") and uid not in whitelist_ids:
        return tech_mode.get("message", "🔧 Тех. работы."), "🔧 Тех. работы"
    if whitelist_enabled and uid not in whitelist_ids:
        return "🔒 <b>Бот работает только для участников белого списка.</b>", "🔒 Нет доступа"
    return None


class AccessMiddleware(BaseMiddleware):
    def __init__(self):
        super().__init__()
        self.update_types = ['message', 'callback_query']

    def pre_process(self, update, data):
        if not update.from_user:
            return
        is_callback = hasattr(update, "data")
        # оплату и служебные события не отменяем никогда
        if not is_callback and update.content_type in ("successful_payment", "new_chat_members"):
            return
        denial = _access_denial(update.from_user.id)
        if not denial:
            return
        try:
            if is_callback:
                bot.answer_callback_query(update.id, denial[1], show_alert=True)
            else:
                _track_chat_inner(update)  # статистика чатов считается всегда
                # в группах отвечаем только на команды, чтобы не спамить
                if (update.text or "").startswith("/") or update.chat.type == "private":
                    bot.reply_to(update, denial[0])
        except Exception:
            logging.exception("[ACCESS] Не удалось отправить отказ")
        return CancelUpdate()

    def post_process(self, update, data, exception):
        if exception:
            logging.error("[HANDLER] Ошибка в обработчике", exc_info=exception)


bot.setup_middleware(AccessMiddleware())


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
    buttons = settings.get("buttons", DEFAULT_SETTINGS["buttons"])
    template = buttons.get(key, DEFAULT_SETTINGS["buttons"].get(key, key))
    if kwargs:
        try:
            return template.format(**kwargs)
        except (KeyError, IndexError, ValueError):
            return template
    return template

def get_qr_settings() -> dict:
    defaults = DEFAULT_SETTINGS["qr"]
    qr = settings.get("qr", {})
    return {**defaults, **qr}
    
# ============ АПГРЕЙД-ХЕЛПЕРЫ ============

def get_upgrade_bonus(user_id: int, branch: str) -> float:
    if user_id not in user_upgrades:
        return 0.0
    lvl = user_upgrades[user_id].get(branch, 0)
    if lvl <= 0:
        return 0.0
    return min(0.05 * lvl, 0.50)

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
    
    
# ============ GITHUB-ХРАНИЛИЩЕ ============

_gh_pending: dict = {}
_gh_pushed: dict = {}
_gh_broken: set = set()
_gh_state = {"loading": True}
_gh_lock = threading.Lock()
_gh_flush_lock = threading.Lock()


def _gh_mark(filename: str, status: int) -> None:
    # если файл не прочитался при запуске, не затираем его старой копией
    _gh_state["status"] = status
    if _gh_state["loading"] and status != 404:
        _gh_broken.add(filename)
        print(f"[GITHUB GET] {filename}: HTTP {status}")


def github_get_file(filename: str):
    """Скачивает JSON-файл из GitHub. Возвращает (obj, sha) или None."""
    pending = _gh_pending.get(filename)
    if pending is not None:
        return json.loads(pending), ""
    with _github_read_lock:
        cached = _github_read_cache.get(filename)
        if cached and time.time() - cached[0] < 15:
            return cached[1]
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
            _gh_mark(filename, r.status_code)
            with _github_read_lock:
                _github_read_cache[filename] = (time.time(), None)
            return None
        data = r.json()
        if data.get("content"):
            content = base64.b64decode(data["content"]).decode("utf-8")
        else:  # файлы больше 1 МБ приходят без content
            raw = requests.get(url, headers={**headers, "Accept": "application/vnd.github.raw+json"}, params={"ref": GITHUB_BRANCH}, timeout=40)
            raw.raise_for_status()
            content = raw.content.decode("utf-8")
        result = (json.loads(content), data["sha"])
        with _github_read_lock:
            _github_read_cache[filename] = (time.time(), result)
        return result
    except Exception as e:
        print(f"[GITHUB GET] {filename}: {e}")
        if not isinstance(e, ValueError):  # битый или пустой JSON можно перезаписать
            _gh_mark(filename, 0)
        return None


def github_save_file(filename: str, obj) -> bool:
    """Ставит файл в очередь: github_flush_loop пишет всё одним коммитом."""
    if not GITHUB_TOKEN or not GITHUB_REPO or filename in _gh_broken:
        return False
    for _ in range(5):
        try:
            content = json.dumps(obj, ensure_ascii=False, indent=2)
            break
        except RuntimeError:  # словарь меняется другим потоком
            time.sleep(0.05)
        except Exception:
            logging.exception("[GITHUB] %s не сериализуется", filename)
            return False
    else:
        return False
    with _gh_lock:
        if filename in _gh_pending or _gh_pushed.get(filename) != content:
            _gh_pending[filename] = content
    return True


_gh_status = {"saved_at": 0.0, "error": None, "check": None, "checked_at": 0.0}


def _gh_headers() -> dict:
    return {"Authorization": f"Bearer {GITHUB_TOKEN}", "Accept": "application/vnd.github+json"}


def _mark_saved(name: str, content: str) -> None:
    with _gh_lock:
        _gh_pushed[name] = content
        if _gh_pending.get(name) is content:
            del _gh_pending[name]
    _github_read_cache.pop(name, None)
    _gh_status.update(saved_at=time.time(), error=None)


def _commit_batch(batch: dict) -> None:
    base = f"https://api.github.com/repos/{GITHUB_REPO}/git"

    def call(method, path, **kwargs):
        r = requests.request(method, base + path, headers=_gh_headers(), timeout=60, **kwargs)
        if r.status_code >= 300:
            raise RuntimeError(f"HTTP {r.status_code}: {r.text[:200]}")
        return r.json()

    head = call("GET", f"/ref/heads/{GITHUB_BRANCH}")["object"]["sha"]
    tree = call("GET", f"/commits/{head}")["tree"]["sha"]
    files = [{"path": n, "mode": "100644", "type": "blob", "content": c} for n, c in batch.items()]
    tree = call("POST", "/trees", json={"base_tree": tree, "tree": files})["sha"]
    commit = call("POST", "/commits", json={"message": f"update {len(batch)} data files [skip ci] [skip render]", "tree": tree, "parents": [head]})["sha"]
    call("PATCH", f"/refs/heads/{GITHUB_BRANCH}", json={"sha": commit})


def _put_file(name: str, content: str) -> None:
    """Запасной путь: записать один файл."""
    url = f"https://api.github.com/repos/{GITHUB_REPO}/contents/{name}"
    r = requests.get(url, headers=_gh_headers(), params={"ref": GITHUB_BRANCH}, timeout=30)
    body = {"message": f"update {name} [skip ci] [skip render]", "branch": GITHUB_BRANCH,
            "content": base64.b64encode(content.encode("utf-8")).decode("ascii")}
    if r.status_code == 200:
        body["sha"] = r.json()["sha"]
    r = requests.put(url, headers=_gh_headers(), json=body, timeout=60)
    if r.status_code not in (200, 201):
        raise RuntimeError(f"{name}: HTTP {r.status_code}: {r.text[:200]}")


def flush_github() -> None:
    with _gh_flush_lock:
        with _gh_lock:
            batch = dict(_gh_pending)
        if not batch:
            return
        try:
            _commit_batch(batch)
        except Exception as e:
            if any(code in str(e) for code in ("HTTP 401", "HTTP 403", "HTTP 429")):
                raise
            logging.warning("[GITHUB] общий коммит не прошёл (%s), пишу по одному", e)
            failed = []
            for name, content in batch.items():
                try:
                    _put_file(name, content)
                    _mark_saved(name, content)
                except Exception as error:
                    failed.append(str(error))
            if failed:
                raise RuntimeError("; ".join(failed)[:500])
            return
        for name, content in batch.items():
            _mark_saved(name, content)


def github_check() -> str:
    """Проверяет право записи, не создавая коммит. Результат виден на /health."""
    if time.time() - _gh_status["checked_at"] > 60:
        if not GITHUB_TOKEN:
            result = "нет переменной GITHUB_TOKEN в Render"
        else:
            try:
                r = requests.post(f"https://api.github.com/repos/{GITHUB_REPO}/git/blobs",
                                  headers=_gh_headers(), json={"content": "ok"}, timeout=15)
                _gh_status["expires"] = getattr(r, "headers", {}).get("github-authentication-token-expiration")
                result = {200: "ok", 201: "ok", 401: "401: токен неверный или истёк",
                          403: "403: нет права записи или лимит GitHub",
                          404: "404: токен не видит этот репозиторий или не может в него писать"}.get(r.status_code, f"HTTP {r.status_code}")
            except Exception as e:
                result = f"нет связи с GitHub: {type(e).__name__}"
        _gh_status.update(check=result, checked_at=time.time())
    return _gh_status["check"]


def github_retry_broken() -> None:
    """Дочитывает файлы до старта, чтобы не затереть GitHub старыми копиями."""
    for delay in (5, 10, 20, 40, 60, 90, 120, 180):
        if not _gh_broken or _gh_state.get("status") == 401:
            return
        time.sleep(delay)
        for name in list(_gh_broken):
            _github_read_cache.pop(name, None)
            if github_get_file(name):
                _gh_broken.discard(name)


def github_flush_loop() -> None:
    delay = 30
    while True:
        time.sleep(delay)
        try:
            flush_github()
            delay = 30
        except Exception as e:
            _gh_status["error"] = str(e)[:500]
            logging.error("[GITHUB] запись не прошла: %s", e)
            delay = 15 if "HTTP 422" in str(e) or "HTTP 409" in str(e) else min(delay * 2, 600)
        if _gh_broken:
            logging.error("[GITHUB] не прочитаны и не записываются: %s", ", ".join(sorted(_gh_broken)))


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
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"[WRITE] {path}: {e}")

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

def _prefetch_github_data() -> None:
    """Читает JSON GitHub параллельно, чтобы холодный запуск не ждал десятки таймаутов подряд."""
    if not GITHUB_TOKEN or not GITHUB_REPO:
        return
    filenames = [
        CARDS_DB_FILE, USER_CARDS_FILE, USER_COINS_FILE, USER_EXP_FILE,
        PLAYER_NAMES_FILE, USER_COOLDOWNS_FILE, ADMINS_FILE, SETTINGS_FILE,
        VIP_FILE, VIP_PROMOS_FILE, BONUS_FILE, PROMO_FILE, YOUTUBER_USERS_FILE,
        UPGRADES_FILE, UPGRADE_COSTS_FILE, CHAT_ACTIVITY_FILE, HISTORY_FILE,
        WHITELIST_FILE, TECH_MODE_FILE, FEATURES_FILE, BLOCKED_FILE,
        REPORTS_FILE, BLOCK_HISTORY_FILE, DAILY_REWARDS_FILE, WINTER_FILE, GAME_SESSIONS_FILE,
    ]
    started = time.time()
    print(f"[LOAD] Параллельно загружаю {len(filenames)} файлов из GitHub...")
    with ThreadPoolExecutor(max_workers=12, thread_name_prefix="github-load") as pool:
        futures = [pool.submit(github_get_file, filename) for filename in filenames]
        for future in as_completed(futures):
            try:
                future.result()
            except Exception:
                logging.exception("[LOAD] GitHub prefetch failed")
    print(f"[LOAD] GitHub prefetch завершён за {time.time() - started:.1f} сек.")


def load_data() -> None:
    global cards_db, user_cards, user_coins, user_exp, player_names, _player_names_dirty, user_cooldowns
    global admins, settings, user_vip, user_vip_promos, user_bonus
    global promo_codes, youtuber_activated_by
    global user_upgrades, upgrade_costs, chat_activity, user_history
    global whitelist_enabled, whitelist_ids, tech_mode
    global features, blocked_users, block_history, reports, _report_counter, daily_rewards, winter_data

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

    raw_names = _load_file(PLAYER_NAMES_FILE, {})
    player_names = {str(k): v for k, v in raw_names.items() if isinstance(v, dict)} if isinstance(raw_names, dict) else {}
    _player_names_dirty = False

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

    raw_daily = _load_file(DAILY_REWARDS_FILE, {})
    daily_rewards = {int(k): v for k, v in raw_daily.items() if isinstance(v, dict)} if isinstance(raw_daily, dict) else {}

    raw_winter = _load_file(WINTER_FILE, {})
    winter_data = _winter_defaults()
    if isinstance(raw_winter, dict):
        winter_data.update(raw_winter)
        winter_data.setdefault("players", {})
        winter_data.setdefault("settings", _winter_defaults()["settings"].copy())
        winter_data["settings"] = {**_winter_defaults()["settings"], **winter_data["settings"]}
        # Однократная миграция старых сохранений: до ручного запуска
        # администратором выключаем все зимние механики и их рейтинги.
        if "event_enabled" not in raw_winter.get("settings", {}):
            for winter_key in _winter_defaults()["settings"]:
                winter_data["settings"][winter_key] = False
        winter_data.setdefault("boss", None)
        winter_data.setdefault("next_boss_at", (now_msk() + timedelta(minutes=30)).timestamp())
        # Старые версии назначали следующего босса через 3 часа.
        # Переводим только слишком дальний таймер на новый интервал.
        _boss_now_ts = now_msk().timestamp()
        _next_boss_ts = float(winter_data.get("next_boss_at") or 0)
        if _next_boss_ts > _boss_now_ts + 30 * 60:
            winter_data["next_boss_at"] = _boss_now_ts + 30 * 60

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
    refresh_leaderboard_names()

def save_exp() -> None:
    _save(USER_EXP_FILE, {str(k): v for k, v in user_exp.items()})
    refresh_leaderboard_names()

def save_player_names() -> None:
    _save(PLAYER_NAMES_FILE, player_names)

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

def save_daily_rewards() -> None:
    _save(DAILY_REWARDS_FILE, {str(k): v for k, v in daily_rewards.items()})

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
    
    
# ============ FSM СОСТОЯНИЯ (вместо aiogram StatesGroup) ============
# В aiogram были классы с State(), здесь — просто строковые константы.

# ============ АПГРЕЙДЕРЫ: настраиваемые ветки и уровни ============
UPGRADE_BASE = {k: {"title": t, "effect": k, "step": 5, "cap": 50}
                for k, t in (("cooldown", "⏱ Кулдаун карт"), ("coins", "💸 Монетки"), ("exp", "💎 Опыт"))}
WINTER_GROUPS = {"damage": "Урон снежка", "mandarin": "Множитель мандаринок", "tree": "Ёлка"}


def upgrade_branches() -> dict:
    return {**UPGRADE_BASE, **settings.get("upgrade_branches", {})}


def branch_bonus(user_id: int, key: str) -> float:
    br = upgrade_branches().get(key)
    return min(br["step"] * get_upgrade_level(user_id, key), br["cap"]) if br else 0


def get_upgrade_bonus(user_id: int, effect: str) -> float:
    total = sum(branch_bonus(user_id, k) for k, br in upgrade_branches().items() if br["effect"] == effect)
    return min(total, 90 if effect == "cooldown" else 1000) / 100


def _wmax(group: str) -> int:
    prices = winter_data.get("prices", {}).get(group, _winter_defaults()["prices"].get(group, []))
    return len(prices) + (1 if group == "tree" else 0)


def _levels(key: str) -> list:
    if key.startswith("w_"):
        return winter_data.setdefault("prices", {}).setdefault(key[2:], list(_winter_defaults()["prices"].get(key[2:], [])))
    return upgrade_costs.setdefault(key, [])


def _mults(key: str):
    if key not in ("w_tree", "w_mandarin"):
        return None
    group = key[2:]
    values = winter_data.setdefault("multipliers", {}).setdefault(group, list(_winter_defaults()["multipliers"][group]))
    while len(values) < len(_levels(key)) + 1:
        values.append(values[-1] if values else 1)
    return values


def _upa_save(key: str) -> None:
    save_winter() if key.startswith("w_") else save_upgrade_costs()


def _upa_show(chat_id: int, message_id: int = None, key: str = None) -> None:
    kb = InlineKeyboardMarkup()
    btn = lambda text, data: kb.add(InlineKeyboardButton(text=text, callback_data=data))
    if key is None:
        text = "⚡ <b>АПГРЕЙДЕРЫ</b>\nОбычный и зимний. Выбери прокачку:"
        for k, br in upgrade_branches().items():
            btn(f"⚡ {br['title']} · {len(_levels(k))} ур.", f"upa:open:{k}")
        for g, title in WINTER_GROUPS.items():
            btn(f"❄️ {title} · {len(_levels('w_' + g))} ур.", f"upa:open:w_{g}")
        btn("➕ Новая прокачка", "upa:new:-")
    else:
        mults = _mults(key)
        lines = [f"{i + 1}. {int(p):,}" + (f" · x{mults[i + 1]}" if mults else "") for i, p in enumerate(_levels(key))]
        br = upgrade_branches().get(key)
        title = br["title"] if br else WINTER_GROUPS[key[2:]]
        info = f"\nБонус: {br['step']}% за уровень, максимум {br['cap']}%" if br else ""
        text = f"⚡ <b>{escape_html(title)}</b>{info}\n\n" + ("\n".join(lines[-60:]) or "Уровней нет")
        btn("➕ Добавить уровни", f"upa:add:{key}")
        btn("✏️ Изменить уровень", f"upa:edit:{key}")
        btn("➖ Удалить последний", f"upa:pop:{key}")
        if br:
            btn("📈 Бонус и максимум", f"upa:step:{key}")
        if br and key not in UPGRADE_BASE:
            btn("🗑 Удалить прокачку", f"upa:del:{key}")
        btn("🔙 Назад", "upa:menu:-")
    if message_id:
        safe_edit_text(chat_id, message_id, text, kb)
    else:
        bot.send_message(chat_id, text, reply_markup=kb)


@bot.callback_query_handler(func=lambda c: c.data.startswith("upa:"))
def upa_callback(call):
    uid = call.from_user.id
    bot.answer_callback_query(call.id)
    if not is_admin(uid):
        return
    _, action, key = call.data.split(":")
    chat_id, mid = call.message.chat.id, call.message.message_id
    prompts = {
        "add": "Цены новых уровней через пробел. Для ёлки и мандаринок: по строке «цена множитель».",
        "edit": "Пришли «номер цена» (для ёлки и мандаринок можно добавить множитель).",
        "step": "Пришли «процент_за_уровень максимум», например: 3 80",
        "new": "Пришли: название | эффект (coins, exp или cooldown) | % за уровень | максимум % | цены через пробел\nПример: Удача торговца | coins | 2 | 60 | 1000 3000 9000",
    }
    if action in prompts:
        set_state(uid, "upa_input", action=action, key=key)
        bot.send_message(chat_id, prompts[action] + "\nОтмена: /cancel", parse_mode=None)
        return
    if action == "pop" and _levels(key):
        _levels(key).pop()
        mults = winter_data.get("multipliers", {}).get(key[2:]) if key in ("w_tree", "w_mandarin") else None
        if mults:
            del mults[len(_levels(key)) + 1:]
        _upa_save(key)
    if action == "del":
        settings.get("upgrade_branches", {}).pop(key, None)
        upgrade_costs.pop(key, None)
        save_settings()
        save_upgrade_costs()
        action = "menu"
    _upa_show(chat_id, mid, None if action == "menu" else key)


@bot.message_handler(func=check_state("upa_input"))
def upa_input(message):
    uid, raw = message.from_user.id, (message.text or "").strip()
    data = get_state_data(uid)
    if not is_admin(uid) or raw.startswith("/"):
        clear_state(uid)
        bot.reply_to(message, "Отменено.")
        return
    action, key = data["action"], data["key"]
    try:
        if action == "new":
            title, effect, step, cap, prices = [p.strip() for p in raw.split("|")]
            prices = [int(p) for p in prices.split()]
            step, cap = float(step), float(cap)
            assert title and effect in ("coins", "exp", "cooldown") and prices and min(prices) >= 0 and step > 0 and cap > 0
            key = f"x{int(time.time())}"
            settings.setdefault("upgrade_branches", {})[key] = {"title": title[:40], "effect": effect, "step": step, "cap": cap}
            upgrade_costs[key] = prices
            save_settings()
        elif action == "step":
            step, cap = map(float, raw.split())
            assert step > 0 and cap > 0
            settings.setdefault("upgrade_branches", {})[key] = {**upgrade_branches()[key], "step": step, "cap": cap}
            save_settings()
        elif action == "edit":
            parts = raw.split()
            i, price = int(parts[0]) - 1, int(parts[1])
            assert 0 <= i < len(_levels(key)) and price >= 0
            mults = _mults(key)
            if mults and len(parts) > 2:
                assert float(parts[2]) > 0
                mults[i + 1] = float(parts[2])
            _levels(key)[i] = price
        elif _mults(key) is None:
            prices = [int(p) for p in raw.split()]
            assert min(prices) >= 0
            _levels(key).extend(prices)
        else:
            rows = [line.split() for line in raw.splitlines() if line.strip()]
            rows = [(int(r[0]), float(r[1])) for r in rows]
            assert all(p >= 0 and m > 0 for p, m in rows)
            for price, mult in rows:
                mults = _mults(key)
                del mults[len(_levels(key)) + 1:]
                _levels(key).append(price)
                mults.append(mult)
    except Exception:
        bot.reply_to(message, "❌ Не понял формат. Попробуй ещё раз или /cancel")
        return
    _upa_save(key)
    clear_state(uid)
    _upa_show(message.chat.id, key=key)


# ============ РЕДАКТОР: замена любого текста и кнопки ============
def _replaced(text):
    if not isinstance(text, str) or text.startswith("\u2063"):
        return text
    for old, new in (settings.get("replacements") or {}).items():
        text = text.replace(old, new)
    return text


_button_init = InlineKeyboardButton.__init__


def _patched_button_init(self, text, *args, **kwargs):
    _button_init(self, _replaced(text), *args, **kwargs)


InlineKeyboardButton.__init__ = _patched_button_init


_ERROR_TEXT = re.compile(r"^[^\w<]*(?:<b>)?\s*(?:Ошибка|Произошла ошибка|GitHub)", re.I)


def _patch_sender(name: str, index: int, keyword: str) -> None:
    original = getattr(bot, name)

    def wrapper(*args, **kwargs):
        args = list(args)
        text = args[index] if len(args) > index else kwargs.get(keyword)
        if isinstance(text, str) and _ERROR_TEXT.match(text):
            logging.warning("[СКРЫТАЯ ОШИБКА] %s", text)
            if name != "answer_callback_query":
                return None
            return original(args[0] if args else kwargs["callback_query_id"])
        if len(args) > index:
            args[index] = _replaced(args[index])
        elif keyword in kwargs:
            kwargs[keyword] = _replaced(kwargs[keyword])
        return original(*args, **kwargs)

    setattr(bot, name, wrapper)


for _spec in (("send_message", 1, "text"), ("edit_message_text", 0, "text"), ("send_photo", 2, "caption"),
              ("send_animation", 99, "caption"), ("answer_callback_query", 1, "text")):
    _patch_sender(*_spec)


def _rep_menu(chat_id: int, message_id: int = None) -> None:
    kb = InlineKeyboardMarkup()
    kb.add(InlineKeyboardButton(text="➕ Добавить замену", callback_data="rep:add:-"))
    for i, (old, new) in enumerate(list(settings.get("replacements", {}).items())[:40]):
        kb.add(InlineKeyboardButton(text=f"\u2063🗑 {old[:20]} → {new[:20]}", callback_data=f"rep:del:{i}"))
    text = "\u2063🔤 <b>ЗАМЕНА ТЕКСТОВ</b>\nМеняет любую фразу в сообщениях, уведомлениях и на кнопках."
    if message_id:
        safe_edit_text(chat_id, message_id, text, kb)
    else:
        bot.send_message(chat_id, text, reply_markup=kb)


@bot.callback_query_handler(func=lambda c: c.data.startswith("rep:"))
def rep_callback(call):
    uid = call.from_user.id
    bot.answer_callback_query(call.id)
    if not is_admin(uid):
        return
    _, action, arg = call.data.split(":")
    if action == "add":
        set_state(uid, "rep_old")
        bot.send_message(call.message.chat.id, "Пришли фразу, которую заменить, точно как она написана. Отмена: /cancel")
        return
    reps = settings.setdefault("replacements", {})
    if action == "del" and int(arg) < len(reps):
        del reps[list(reps)[int(arg)]]
        save_settings()
    _rep_menu(call.message.chat.id, call.message.message_id)


@bot.message_handler(func=check_state("rep_old"))
def rep_old(message):
    uid, raw = message.from_user.id, message.text or ""
    if not is_admin(uid) or raw.startswith("/") or len(raw) < 2:
        clear_state(uid)
        bot.reply_to(message, "Отменено. Фраза должна быть от 2 символов.")
        return
    set_state(uid, "rep_new", old=raw)
    bot.reply_to(message, "Теперь пришли новый текст.")


@bot.message_handler(func=check_state("rep_new"))
def rep_new(message):
    uid, raw = message.from_user.id, message.text or ""
    old = get_state_data(uid).get("old")
    clear_state(uid)
    if not is_admin(uid) or not old or not raw or raw == "/cancel":
        bot.reply_to(message, "Отменено.")
        return
    settings.setdefault("replacements", {})[old] = raw
    save_settings()
    _rep_menu(message.chat.id)


# ============ КРАФТ И ДОСТИЖЕНИЯ ============
CRAFT_COST = 10
_craft_lock = threading.Lock()


def _rarity_of(name: str):
    return get_card_rarity(name)


def _has_rarity(uid: int, rarity: str) -> bool:
    return any(_rarity_of(n) == rarity for n in user_cards.get(uid, []))


ACHIEVEMENTS = (
    ("start", "Новичок", "10 карт", lambda u: len(user_cards.get(u, [])) >= 10),
    ("hoard", "Коллекционер", "100 карт", lambda u: len(user_cards.get(u, [])) >= 100),
    ("unique", "Знаток", "50 разных карт", lambda u: len(set(user_cards.get(u, []))) >= 50),
    ("rich", "Богач", "100 000 монет", lambda u: user_coins.get(u, 0) >= 100000),
    ("exp", "Мастер", "50 000 опыта", lambda u: user_exp.get(u, 0) >= 50000),
    ("secret", "Везунчик", "получить Секретную", lambda u: _has_rarity(u, "Секретная")),
    ("royal", "Монарх", "получить Королевскую", lambda u: _has_rarity(u, "Королевская")),
)


def title_suffix(uid: int) -> str:
    key = settings.get("titles", {}).get(str(uid))
    return next((f" «{title}»" for k, title, _, _c in ACHIEVEMENTS if k == key), "")


def _rarity_names() -> list:
    return list(settings.get("rarities") or DEFAULT_RARITIES)


def _next_rarity(card: str):
    names, rarity = _rarity_names(), _rarity_of(card)
    return names[names.index(rarity) + 1] if rarity in names[:-1] else None


def _craftable(uid: int, card: str) -> bool:
    rarity = _next_rarity(card)
    return bool(rarity) and user_cards.get(uid, []).count(card) >= CRAFT_COST and any(_rarity_of(n) == rarity for n in cards_db)


CRAFT_OFF = "🚫 Объединение карт сейчас выключено."
merge_pending: dict = {}
craft_options: dict = {}


def _craft_apply(uid: int, card: str):
    with _craft_lock:
        if not _craftable(uid, card):
            return None
        prize = random.choice([n for n in cards_db if _rarity_of(n) == _next_rarity(card)])
        for _ in range(CRAFT_COST):
            user_cards[uid].remove(card)
        user_cards[uid].append(prize)
        save_user_cards()
    return prize


def _craft_menu(uid: int):
    kb = InlineKeyboardMarkup()
    craft_options[uid] = [n for n in dict.fromkeys(user_cards.get(uid, [])) if _craftable(uid, n)][:40]
    for i, card in enumerate(craft_options[uid]):
        kb.add(InlineKeyboardButton(text=f"{card} ×{user_cards[uid].count(card)} → {_next_rarity(card)}", callback_data=f"craft:{i}:{uid}"))
    return kb


@bot.message_handler(commands=["craft"])
@bot.message_handler(func=lambda m: m.text and m.text.lower() == "крафт")
def craft_command(message):
    uid = message.from_user.id
    if not is_feature_enabled("craft", uid):
        bot.reply_to(message, CRAFT_OFF)
        return
    kb = _craft_menu(uid)
    bot.reply_to(message, f"⚒ <b>КРАФТ</b>\n{CRAFT_COST} одинаковых карт → 1 случайная карта следующей редкости.\n\n"
                 + ("Выбери карту:" if craft_options[uid] else f"Пока нет ни одной карты, которой у тебя {CRAFT_COST} штук."), reply_markup=kb)


@bot.callback_query_handler(func=lambda c: c.data.startswith("craft:"))
def craft_callback(call):
    _, index, owner = call.data.split(":")
    uid = call.from_user.id
    if str(uid) != owner or not is_feature_enabled("craft", uid):
        bot.answer_callback_query(call.id, "Это чужой крафт" if str(uid) != owner else CRAFT_OFF, show_alert=True)
        return
    options, i = craft_options.get(uid, []), int(index)
    prize = _craft_apply(uid, options[i]) if i < len(options) else None
    if not prize:
        bot.answer_callback_query(call.id, "Этих карт уже не хватает. Открой /craft заново.", show_alert=True)
        return
    bot.answer_callback_query(call.id)
    safe_edit_text(call.message.chat.id, call.message.message_id, f"⚒ Готово! Новая карта: <b>{escape_html(prize)}</b>", _craft_menu(uid))


@bot.callback_query_handler(func=lambda c: c.data.split(":")[0] in ("merge", "mergeok", "mergeno"))
def merge_callback(call):
    action, owner = call.data.split(":")
    uid, chat_id = call.from_user.id, call.message.chat.id
    if str(uid) != owner or not is_feature_enabled("craft", uid):
        bot.answer_callback_query(call.id, get_text("wrong_user") if str(uid) != owner else CRAFT_OFF, show_alert=True)
        return
    card = merge_pending.get(uid)
    if action == "mergeno":
        bot.answer_callback_query(call.id)
        safe_edit_text(chat_id, call.message.message_id, "Объединение отменено.")
        return
    if not card or not _craftable(uid, card):
        bot.answer_callback_query(call.id, f"Нужно {CRAFT_COST} одинаковых карт", show_alert=True)
        return
    bot.answer_callback_query(call.id)
    if action == "mergeok":
        prize = _craft_apply(uid, card)
        merge_pending.pop(uid, None)
        safe_edit_text(chat_id, call.message.message_id,
                       f"⚒ Готово! Новая карта: <b>{escape_html(prize)}</b>" if prize else "Объединить не получилось.")
        return
    kb = InlineKeyboardMarkup()
    kb.row(InlineKeyboardButton(text="✅ Объединить", callback_data=f"mergeok:{uid}"),
           InlineKeyboardButton(text="❌ Отмена", callback_data=f"mergeno:{uid}"))
    bot.send_message(chat_id, f"⚒ <b>ОБЪЕДИНЕНИЕ</b>\n\nБудет потрачено: {escape_html(card)} ×{CRAFT_COST}\n"
                              f"Взамен: 1 случайная карта редкости <b>{_next_rarity(card)}</b>.", reply_markup=kb)


@bot.message_handler(commands=["achievements"])
@bot.message_handler(func=lambda m: m.text and m.text.lower() == "достижения")
def achievements_command(message):
    uid, kb, lines = message.from_user.id, InlineKeyboardMarkup(), []
    for key, title, need, check in ACHIEVEMENTS:
        done = check(uid)
        lines.append(f"{'✅' if done else '🔒'} <b>{title}</b>: {need}")
        if done:
            kb.add(InlineKeyboardButton(text=f"Носить «{title}»", callback_data=f"title:{key}:{uid}"))
    bot.reply_to(message, "🏆 <b>ДОСТИЖЕНИЯ</b>\n\n" + "\n".join(lines) + "\n\nОткрытый титул можно выбрать кнопкой.", reply_markup=kb)


@bot.callback_query_handler(func=lambda c: c.data.startswith("title:"))
def title_callback(call):
    _, key, owner = call.data.split(":")
    uid = call.from_user.id
    if str(uid) != owner or not any(k == key and check(uid) for k, _, _n, check in ACHIEVEMENTS):
        bot.answer_callback_query(call.id, "Этот титул недоступен")
        return
    settings.setdefault("titles", {})[owner] = key
    save_settings()
    bot.answer_callback_query(call.id, "Титул выбран")


# ============ БЭКАП И МУЛЬТИАККАУНТЫ ============
BACKUP_FILES = ("alliances countries admins auctions block_history blocked_users bonus bot_settings cards chat_activity daily_rewards features "
                "game_sessions player_names promo_codes reports tech_mode transfers upgrade_costs user_cards user_coins "
                "user_cooldowns user_exp user_history user_upgrades vip vip_promos whitelist winter_event youtuber_users").split()
_transfer_log = None


def _transfers() -> list:
    global _transfer_log
    if _transfer_log is None:
        _transfer_log = list(_load_file("transfers.json", []))
    return _transfer_log


def record_transfer(sender: int, receiver: int, amount: int, kind: str) -> None:
    log = _transfers()
    log.append([sender, receiver, amount, kind, int(time.time())])
    del log[:-3000]
    _save("transfers.json", log)


def send_backup(chat_id: int) -> None:
    import zipfile
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in BACKUP_FILES:
            found = github_get_file(name + ".json")
            data = found[0] if found else _read_json(name + ".json", None)
            if data is not None:
                archive.writestr(name + ".json", json.dumps(data, ensure_ascii=False, indent=1))
    buf.seek(0)
    buf.name = f"cbyt-backup-{now_msk():%Y%m%d-%H%M}.zip"
    bot.send_document(chat_id, buf)


def multi_report() -> str:
    since, incoming = time.time() - 14 * 86400, {}
    for sender, receiver, amount, kind, ts in _transfers():
        if ts >= since:
            totals = incoming.setdefault(receiver, {}).setdefault(sender, [0, 0])
            totals[1 if kind == "card" else 0] += amount
    rows = []
    for receiver, senders in incoming.items():
        weak = {a: t for a, t in senders.items() if a not in incoming and len(user_cards.get(a, [])) < 40}
        if len(weak) >= 3:
            rows.append(f"⚠️ <code>{receiver}</code>: получил от {len(weak)} слабых аккаунтов "
                        f"{sum(t[0] for t in weak.values()):,} монет и {sum(t[1] for t in weak.values())} карт\n"
                        f"   от: {', '.join(f'<code>{a}</code>' for a in list(weak)[:8])}")
    return "🕵️ <b>МУЛЬТИАККАУНТЫ</b> за 14 дней\n\n" + ("\n".join(rows[:20]) or "Подозрительных передач нет. Учёт идёт с этого обновления.")


@bot.message_handler(commands=["backup"])
def backup_command(message):
    if is_creator(message.from_user.id) and message.chat.type == "private":
        send_backup(message.chat.id)


@bot.message_handler(commands=["multi"])
def multi_command(message):
    if is_admin(message.from_user.id) and message.chat.type == "private":
        bot.send_message(message.chat.id, multi_report())


@bot.callback_query_handler(func=lambda c: c.data in ("bk:go", "mx:go"))
def tools_callback(call):
    uid = call.from_user.id
    allowed = is_creator(uid) if call.data == "bk:go" else is_admin(uid)
    bot.answer_callback_query(call.id, None if allowed else "Только для создателя")
    if allowed:
        send_backup(uid) if call.data == "bk:go" else bot.send_message(uid, multi_report())


# ============ СИМУЛЯТОР СТРАНЫ (/country) ============
COUNTRY_PRICE = 5_000
COUNTRY_OFF = "🚫 Симулятор страны сейчас выключен."
LINE = "▬" * 12
# значок, название, доход %, производство %, армия %, счастье %
IDEOLOGIES = {"com": ("🟥", "Коммунизм", -10, 20, 10, 0), "dem": ("🟦", "Демократия", 20, 0, -10, 15),
              "mon": ("🟨", "Монархия", 15, 0, 5, 10), "rep": ("🟩", "Республика", 10, 10, 0, 5),
              "fas": ("⬛", "Фашизм", 0, 10, 25, -20), "ana": ("🟪", "Анархия", 15, 0, 15, -10)}
# значок, название, цена, жители, монет/час, ресурсов/час
BUILDINGS = {"house": ("🏠", "Дом", 500, 5, 0, 0), "farm": ("🌾", "Ферма", 1000, 0, 50, 3),
             "saw": ("🪵", "Лесопилка", 1500, 0, 70, 4), "mine": ("⛏️", "Шахта", 2000, 0, 100, 5),
             "plant": ("🏭", "Завод", 5000, 0, 250, 7), "rig": ("🛢️", "Нефтевышка", 12000, 0, 600, 12)}
# значок, название, монеты, ресурсы, сила
UNITS = {"inf": ("🔫", "Армия", 100, 5, 1), "navy": ("🚢", "Корабль", 1000, 50, 10), "veh": ("🚂", "Техника", 300, 15, 3),
         "air": ("✈️", "Самолёт", 3000, 150, 30), "heli": ("🚁", "Вертолёт", 2000, 100, 20)}
# эпоха, цена перехода: монеты и ресурсы из казны
ERAS = (("🏯 Эпоха династий", 0, 0), ("👑 Эпоха монархий", 5000, 150), ("🏭 Промышленная эпоха", 15000, 400),
        ("✈️ Эпоха авиации", 40000, 1000), ("🌐 Современные дни", 100000, 2500))
BUILD_ERA = {"house": 0, "farm": 0, "saw": 1, "mine": 2, "plant": 3, "rig": 4}
UNIT_ERA = {"inf": 0, "navy": 1, "veh": 2, "air": 3, "heli": 4}
COAST = {"na": "A", "sa": "A", "eu": "A", "as": "A", "af": "B", "m5": "B"}  # связаны перешейками
TRANSPORT_WORD = {"air": "✈️ на самолёте", "heli": "🚁 на вертолёте", "navy": "🚢 на корабле"}


def _open_buildings(c: dict) -> list:
    return [(k, b) for k, b in BUILDINGS.items() if BUILD_ERA[k] <= c.get("era", 0)]


def _open_units(c: dict) -> list:
    return [(k, u) for k, u in UNITS.items() if UNIT_ERA[k] <= c.get("era", 0)]


def _mainland(rid: str) -> str:
    key = _land_of(rid) if "-" in rid else rid
    return COAST.get(key, key)


def _free_transport(c: dict):
    for kind in ("air", "heli", "navy"):
        busy = sum(1 for a in c.get("attacks", []) if len(a) > 4 and a[4] == kind)
        busy += len(c.get("convoys", [])) if kind == "navy" else 0
        if c["army"].get(kind, 0) > busy:
            return kind
    return None


BIG = {"na": ("🌲", "Норвинд"), "eu": ("🏔️", "Лиорея"), "as": ("🏜️", "Зарангар"), "af": ("🌋", "Кальдора"), "sa": ("🌴", "Эшмара")}
MEDIUM = {"m1": "Мирель", "m2": "Тирос", "m3": "Велон", "m4": "Арден", "m5": "Сайра", "m6": "Нокс"}
CAPTURE_SECONDS, EDIT_COOLDOWN, MICRO_COUNT = 180, 14 * 86400, 40
MONTHS = "января февраля марта апреля мая июня июля августа сентября октября ноября декабря".split()
COUNTRY_CREATE = ("🏭 <b>СОЗДАНИЕ СТРАНЫ</b>\n\nПридумай свою страну! Заполни три пункта:\n\n"
                  "1. <b>Название</b>\nНапиши название страны (7–20 символов).\nПример: «Империя Солнца», «Новая Земля», «Королевство Тыкв»\n"
                  "2. <b>Флаг</b>\nОтправь фото флага своей страны.\n3. <b>Идеология</b>\nВыбери идеологию:\n"
                  + "\n".join(f"— {i[0]} {i[1]}" for i in IDEOLOGIES.values())
                  + "\nУзнать что даёт каждая идеология: /ideology\n\n⚠️ Флаг можно пропустить. Название и флаг потом меняются раз в 14 дней, идеология выбирается один раз.\n\n👉 /cancel — отменить")
COUNTRY_GUIDE = ("📖 <b>ГАЙД ПО ИГРЕ</b>\n\n1. Основание стоит 5 000 монет. У страны своя казна: на старте 5 000 монет и 100 ресурсов.\n"
                 "2. 🏗️ Постройки приносят монеты и ресурсы каждый час. Доход забирается кнопкой «Собрать доход».\n"
                 "3. ⚔️ Войска стоят монет и ресурсов и дают силу армии.\n"
                 "4. 🗺️ Отправляй армию на регионы: захват идёт 3 минуты, микроостров берётся сразу. Пока армия занята, свободной силой можно атаковать другой регион. За море нужен свободный корабль, самолёт или вертолёт.\n"
                 "5. 🏛️ Идеология меняет доход, производство и армию: /ideology\n"
                 "6. 🌐 Карта мира: /map\n"
                 "7. 🧬 Эволюция открывает по одной новой постройке и технике.\n"
                 "8. 👑 События и наследники, ⚔️ войны и 🕵️ шпионаж: кнопки на панели страны.")
_country_cache = None
_country_lock = threading.Lock()


def _countries() -> dict:
    global _country_cache
    if _country_cache is None:
        _country_cache = dict(_load_file("countries.json", {}))
    return _country_cache


def _n(value) -> str:
    return f"{int(value):,}".replace(",", " ")


def _rates(c: dict):
    _, _, income, production, _, _ = IDEOLOGIES[c["ideology"]]
    trait = _trait(c)
    coins = 5 + max(0, c["pop"] - 5) // 2 + sum(BUILDINGS[k][4] * v for k, v in c["buildings"].items())
    resources = sum(BUILDINGS[k][5] * v for k, v in c["buildings"].items())
    if c.get("sanction", 0) > time.time():
        coins *= 0.7
    return coins * (100 + income + trait[1] + _city_bonus(c)) / 100 * _happiness(c) / 100, resources * (100 + production + trait[2]) / 100


def _accrue(c: dict) -> None:
    """Начисляет доход по старым ставкам до любых изменений."""
    now = time.time()
    hours = (now - c["updated"]) / 3600
    for i, rate in enumerate(_rates(c)):
        c["pending"][i] += rate * hours
    c["updated"] = now


def _power(c: dict) -> int:
    return round(sum(UNITS[k][4] * v for k, v in c["army"].items()) * (100 + IDEOLOGIES[c["ideology"]][4] + _trait(c)[3]) / 100)


def _land_of(rid: str) -> str:
    return rid.split("-")[0] if "-" in rid else "micro"


def _land_regions(key: str) -> list:
    if key == "micro":
        return [f"i{n}" for n in range(1, MICRO_COUNT + 1)]
    return [f"{key}-{n}" for n in range(1, (20 if key in BIG else 3) + 1)]


def _land_name(key: str) -> str:
    return BIG[key][1] if key in BIG else MEDIUM.get(key, "Микроострова")


def _region_name(rid: str) -> str:
    return f"микроостров {rid[1:]}" if "-" not in rid else f"{_land_name(_land_of(rid))}, регион {rid.split('-')[1]}"


def _holder(rid: str):
    return next((c for c in _countries().values() if rid in c["regions"]), None)


def _busy(rid: str) -> bool:
    return any(a[0] == rid for c in _countries().values() for a in c.get("attacks", []))


def _free_power(c: dict) -> int:
    return _power(c) - sum(a[1] for a in c.get("attacks", []))


def _need(rid: str, holder) -> int:
    base = 3 if "-" not in rid else 15 if _land_of(rid) in BIG else 10
    return max(base, _free_power(holder) + 1) if holder else base


def _take(c: dict, rid: str) -> None:
    holder = _holder(rid)
    if holder is not c:
        if holder:
            holder["regions"].remove(rid)
        c["regions"].append(rid)


def _spawn() -> str:
    for lands in (BIG, MEDIUM, ("micro",)):
        free = [r for key in lands for r in _land_regions(key) if not _holder(r) and not _busy(r)]
        if free:
            return random.choice(free)
    return "i1"


def _send_army(c: dict, rid: str, chat_id: int):
    """Возвращает (ответ игроку, название мгновенно захваченной земли)."""
    holder = _holder(rid)
    if holder is c:
        return "Это уже твоя земля", None
    if _busy(rid):
        return "Там уже захватывает армия. Отправь на другой регион.", None
    transport = None
    if c["regions"] and _mainland(rid) not in {_mainland(r) for r in c["regions"]}:
        transport = _free_transport(c)
        if not transport:
            return "Эта земля за морем: нужен свободный корабль, самолёт или вертолёт", None
    need = _need(rid, holder)
    if _free_power(c) < need:
        return f"Нужна свободная сила {need}, у тебя {_free_power(c)}", None
    if "-" not in rid:  # микроостров захватывается сразу
        _take(c, rid)
        return f"Захвачен {_region_name(rid)}!", _region_name(rid)
    c.setdefault("attacks", []).append([rid, need, time.time() + CAPTURE_SECONDS, chat_id, transport])
    way = f" {TRANSPORT_WORD[transport]}" if transport else ""
    return f"Армия (сила {need}) отправлена{way}: {_region_name(rid)}. Захват займёт 3 минуты.", None


def _attack_loop() -> None:
    while True:
        time.sleep(10)
        try:
            done = []
            with _country_lock:
                for uid, c in _countries().items():
                    for attack in [a for a in c.get("attacks", []) if a[2] <= time.time()]:
                        c["attacks"].remove(attack)
                        _take(c, attack[0])
                        done.append((uid, c, attack))
                if done:
                    _save("countries.json", _countries())
            _war_tick()
            _world_tick()
            for uid, c, attack in done:
                bot.send_message(attack[3], f"✅ <b>{escape_html(c['name'])}</b> захватывает: {_region_name(attack[0])}!",
                                 reply_markup=_ct_kb(int(uid), [[("🌐 Карта мира", "worldmap")]]))
        except Exception:
            logging.exception("[COUNTRY] захват")


def _migrate_countries() -> None:
    """Старые страны: захваченные материки делятся на регионы, остальные получают регион."""
    changed = False
    for c in _countries().values():
        if "era" not in c:
            c["era"] = max([BUILD_ERA[k] for k in c.get("buildings", {})] + [UNIT_ERA[k] for k in c.get("army", {})] + [0])
            changed = True
        old, new = c.get("regions", []), []
        for r in old:
            new += _land_regions("m1" if r == "oc" else r) if r in BIG or r == "oc" else [r]
        c["regions"] = new
        if not new:
            c["regions"] = [_spawn()]
        changed = changed or c["regions"] != old
    if changed:
        _save("countries.json", _countries())


def _send_panel(chat_id: int, c: dict, text: str, kb) -> None:
    if c.get("flag"):
        bot.send_photo(chat_id, c["flag"], caption=text, reply_markup=kb)
    else:
        bot.send_message(chat_id, text, reply_markup=kb)


def _edit_wait(c: dict) -> float:
    return c.get("edited_at", 0) + EDIT_COOLDOWN - time.time()


def _country_menus(call, c: dict, action: str) -> None:
    uid, chat_id = call.from_user.id, call.message.chat.id
    if action in ("edit", "rn", "rf"):
        if _edit_wait(c) > 0:
            bot.answer_callback_query(call.id, f"Изменить снова можно через {int(_edit_wait(c) // 86400) + 1} дн.", show_alert=True)
            return
        bot.answer_callback_query(call.id)
        if action == "edit":
            bot.send_message(chat_id, "✏️ Что изменить? Следующее изменение будет доступно через 14 дней.",
                             reply_markup=_ct_kb(uid, [[("Название", "rn"), ("Флаг", "rf")]]))
        else:
            set_state(uid, "ct_rename" if action == "rn" else "ct_reflag")
            bot.send_message(chat_id, ("Напиши новое название (7–20 символов)." if action == "rn" else "Отправь фото нового флага.") + " Отмена: /cancel")
        return
    bot.answer_callback_query(call.id)
    if action == "pick":
        items = [(f"{e} {n}", f"z_{k}") for k, (e, n) in BIG.items()] + [(f"🏝️ {n}", f"z_{k}") for k, n in MEDIUM.items()]
        bot.send_message(chat_id, f"⚔️ Куда отправить армию?\n🛡️ Свободная сила: {_n(_free_power(c))}",
                         reply_markup=_ct_kb(uid, _pairs(items) + [[("🔹 Микроострова", "z_micro")]]))
        return
    key, buttons = action[2:], []
    for rid in _land_regions(key):
        holder = _holder(rid)
        if holder is not c:
            mark = "⚔️" if _busy(rid) else "🚩" if holder else ""
            buttons.append((rid.split("-")[-1].lstrip("i") + mark, f"atk_{rid}"))
    rows = [buttons[i:i + 5] for i in range(0, len(buttons), 5)] + [[("🔙 Другой остров", "pick")]]
    bot.send_photo(chat_id, render_map(focus=key),
                   caption=f"<b>{_land_name(key)}</b>: выбери номер\n🛡️ Свободная сила: {_n(_free_power(c))}\n"
                           f"Нужно для свободной земли: {_need(_land_regions(key)[0], None)}\n🚩 чужая земля, ⚔️ уже захватывают",
                   reply_markup=_ct_kb(uid, rows))


def _apply_edit(message, field: str, value: str) -> None:
    uid = message.from_user.id
    clear_state(uid)
    c = _countries().get(str(uid))
    if not c or _edit_wait(c) > 0:
        bot.reply_to(message, "Сейчас изменить нельзя.")
        return
    with _country_lock:
        c[field], c["edited_at"] = value, time.time()
        _save("countries.json", _countries())
    bot.reply_to(message, "✅ Изменено. Следующее изменение через 14 дней. /country")


def _ct_kb(uid: int, rows: list):
    kb = InlineKeyboardMarkup()
    for row in rows:
        kb.row(*[InlineKeyboardButton(text=text, callback_data=f"ct:{action}:{uid}") for text, action in row])
    return kb


def _pairs(items: list) -> list:
    return [items[i:i + 2] for i in range(0, len(items), 2)]


def _country_screen(uid: int, view: str):
    c = _countries()[str(uid)]
    icon, ideology, *_, happiness = IDEOLOGIES[c["ideology"]]
    back = [("🔙 Назад", "main")]
    money = f"💰 Твои монеты: <b>{_n(c['coins'])}</b>\n📦 Ресурсы: <b>{_n(c['resources'])}</b>"
    if view == "build":
        lines = [f"{b[0]} <b>{b[1].upper()}</b> ({c['buildings'].get(k, 0)} шт.)\nСтоимость: {_n(b[2])} монет\nДаёт: "
                 + (f"+{b[3]} жителей" if b[3] else f"+{b[4]} монет/час +{b[5]} ресурсов/час") for k, b in _open_buildings(c)]
        return (f"🏗️ <b>ПОСТРОЙКА</b>\n\n{money}\n\n" + "\n\n".join(lines),
                _ct_kb(uid, _pairs([(f"{b[0]} {b[1]}", f"b_{k}") for k, b in _open_buildings(c)]) + [back]))
    if view == "army":
        lines = [f"{u[0]} <b>{u[1].upper()}</b> ({c['army'].get(k, 0)} шт.)\n💰 {_n(u[2])} монет\n📦 {u[3]} ресурсов\nСила: {u[4]}" for k, u in _open_units(c)]
        return (f"⚔️ <b>АРМИЯ</b>\n\n👑 Правитель: {escape_html(c['ruler'])}\n🏛️ Идеология: {icon} {ideology}\n"
                f"⚔️ Текущая армия: {_n(sum(c['army'].values()))}\n🛡️ Сила армии: {_n(_power(c))}\n\n{money}\n"
                f"{ERAS[c.get('era', 0)][0]}\n\n---\n\n" + "\n\n".join(lines),
                _ct_kb(uid, _pairs([(f"{u[0]} {u[1]}", f"u_{k}") for k, u in _open_units(c)]) + [back]))
    if view == "era":
        era = c.get("era", 0)
        if era + 1 >= len(ERAS):
            return f"🧬 {ERAS[era][0]}\n\nЭто высшая эпоха: всё открыто.", _ct_kb(uid, [back])
        name, coins, resources = ERAS[era + 1]
        unlocked = [f"{b[0]} {b[1]}" for k, b in BUILDINGS.items() if BUILD_ERA[k] == era + 1]
        unlocked += [f"{u[0]} {u[1]}" for k, u in UNITS.items() if UNIT_ERA[k] == era + 1]
        return (f"🧬 <b>ЭВОЛЮЦИЯ</b>\n\nСейчас: {ERAS[era][0]}\nДальше: <b>{name}</b>\n\n🔓 Откроется: {', '.join(unlocked)}\n\n"
                f"Цена из казны: {_n(coins)} монет и {_n(resources)} ресурсов\nУ тебя: {_n(c['coins'])} и {_n(c['resources'])}",
                _ct_kb(uid, [[("⬆️ Перейти в новую эпоху", "evolve")], back]))
    if view == "land":
        attacks = "".join(f"\n⚔️ {_region_name(a[0])}: ещё {max(0, int(a[2] - time.time()))} с" for a in c.get("attacks", []))
        return (f"🗺️ <b>ТЕРРИТОРИИ</b>\n\n🌍 Твоя страна: {escape_html(c['name'])}\n📦 Захвачено регионов: {len(c['regions'])}\n"
                f"🛡️ Свободная сила: {_n(_free_power(c))} из {_n(_power(c))}\n{attacks}",
                _ct_kb(uid, [[("⚔️ Отправить армию", "pick")], [("📊 Мои территории", "mine")], [("🌐 Карта мира", "worldmap")], back]))
    coins_h, resources_h = _rates(c)
    production = 1 + sum(v for k, v in c["buildings"].items() if k != "house")
    text = (f"🏭 Название: <b>{escape_html(c['name'])}</b>\n👑 Правитель: {escape_html(c['ruler'])}\n🏛️ Идеология: {icon} {ideology}\n"
            f"📅 Основана: {c['date']}\n{ERAS[c.get('era', 0)][0]}\n\n💰 Монеты: <b>{_n(c['coins'])}</b>\n🔨 Ресурсы: <b>{_n(c['resources'])}</b>\n💪 Армия: {_n(sum(c['army'].values()))}\n\n"
            f"👥 Жители: {_n(c['pop'])}\n😊 Счастье: {_happiness(c)}%\n🏠 Производства: {production}\n\n💰 Доход в час: {_n(coins_h)} монет, {_n(resources_h)} ресурсов")
    return text, _ct_kb(uid, [[("🏗️ Построить", "build")], [("💰 Собрать доход", "collect")], [("⚔️ Армия", "army")], [("🗺️ Территории", "land")], [("🧬 Эволюция", "era")], [("👑 Правитель", "crown"), ("⚔️ Война", "war")], [("🕵️ Шпионаж", "spy"), ("🤝 Альянс", "ally")], [("🏙 Столица", "city"), ("🚢 Торговля", "trade")], [("✏️ Изменить страну", "edit")], [("🌐 Карта мира", "worldmap")]])


@bot.message_handler(commands=["country"])
def country_command(message):
    if not is_feature_enabled("country", message.from_user.id):
        bot.reply_to(message, COUNTRY_OFF)
        return
    uid = message.from_user.id
    c = _countries().get(str(uid))
    if c:
        text, kb = _country_screen(uid, "main")
        _send_panel(message.chat.id, c, text, kb)
        return
    bot.reply_to(message, f"🏭 <b>СИМУЛЯТОР СТРАНЫ</b>\n\n🌍 У тебя пока нет своей страны.\nСамое время основать её и начать свой путь правителя!\n\n{LINE}\n\n"
                          f"💰 Стоимость основания: 5.000 монет\n💵 Твои монеты: <b>{_n(user_coins.get(uid, 0))}</b>\n\n{LINE}\n\n"
                          "🔥 ЧТО ТЕБЯ ЖДЁТ:\n🏗️ Строй здания\n👥 Развивай население\n💰 Собирай доход\n⚔️ Собирай армию\n🗺️ Захватывай территории\n🏆 Соревнуйся с другими",
                 reply_markup=_ct_kb(uid, [[("🏗️ Основать страну", "found")], [("📖 Гайд по игре", "guide")]]))


@bot.message_handler(commands=["ideology"])
def ideology_command(message):
    if not is_feature_enabled("country", message.from_user.id):
        bot.reply_to(message, COUNTRY_OFF)
        return
    blocks = []
    for icon, title, income, production, army, happiness in IDEOLOGIES.values():
        stats = (("💰", income, "к доходу"), ("🏭", production, "к производству"), ("⚔️", army, "к армии"), ("😊", happiness, "к счастью"))
        blocks.append(f"{icon} <b>{title.upper()}</b>\n\n" + "\n".join(f"{e} {'+' if v > 0 else '−'}{abs(v)}% {t}" for e, v, t in stats if v))
    bot.reply_to(message, f"🏛️ <b>ИДЕОЛОГИИ</b>\n\n{LINE}\n\n" + "\n\n".join(blocks) + f"\n\n{LINE}\n\n⚠️ Идеологию можно выбрать только один раз!")


def _ct_state(state: str):
    # другие команды во время создания работают как обычно, перехватывается только /cancel
    return lambda m: check_state(state)(m) and (not (m.text or "").startswith("/") or m.text.startswith("/cancel"))


@bot.message_handler(func=_ct_state("ct_name"))
def country_name(message):
    uid, name = message.from_user.id, " ".join((message.text or "").split())
    if name.startswith("/cancel"):
        clear_state(uid)
        bot.reply_to(message, "Создание страны отменено.")
    elif not 7 <= len(name) <= 20:
        bot.reply_to(message, "Нужно от 7 до 20 символов. Напиши другое название или /cancel")
    else:
        set_state(uid, "ct_flag", name=name)
        bot.reply_to(message, "🚩 Теперь отправь фото флага или пропусти этот шаг.", reply_markup=_ct_kb(uid, [[("⏭ Пропустить", "skipflag")]]))


@bot.message_handler(content_types=["photo"], func=check_state("ct_flag"))
def country_flag(message):
    uid = message.from_user.id
    set_state(uid, "ct_ideology", name=get_state_data(uid)["name"], flag=message.photo[-1].file_id)
    bot.reply_to(message, "🏛️ Выбери идеологию. Что даёт каждая: /ideology",
                 reply_markup=_ct_kb(uid, _pairs([(f"{v[0]} {v[1]}", f"i_{k}") for k, v in IDEOLOGIES.items()])))


@bot.message_handler(func=_ct_state("ct_flag"))
def country_flag_text(message):
    if (message.text or "").startswith("/cancel"):
        clear_state(message.from_user.id)
        bot.reply_to(message, "Создание страны отменено.")
    else:
        bot.reply_to(message, "Пришли именно фото флага или /cancel")


def _found_country(call, ideology: str) -> None:
    uid, data = call.from_user.id, get_state_data(call.from_user.id)
    with _country_lock:
        if str(uid) in _countries() or "flag" not in data:
            bot.answer_callback_query(call.id, "Начни заново: /country", show_alert=True)
            return
        if user_coins.get(uid, 0) < COUNTRY_PRICE:
            bot.answer_callback_query(call.id, "Не хватает монет", show_alert=True)
            return
        user_coins[uid] -= COUNTRY_PRICE
        today = now_msk()
        user = call.from_user
        _countries()[str(uid)] = {
            "name": data["name"], "flag": data["flag"], "ideology": ideology,
            "ruler": f"@{user.username}" if user.username else user.first_name,
            "date": f"{today.day} {MONTHS[today.month - 1]} {today.year}",
            "coins": 5000, "resources": 100, "pop": 5, "buildings": {}, "army": {}, "regions": [_spawn()],
            "pending": [0, 0], "updated": time.time(),
        }
        save_coins()
        _save("countries.json", _countries())
    clear_state(uid)
    bot.answer_callback_query(call.id)
    text, kb = _country_screen(uid, "main")
    _send_panel(call.message.chat.id, _countries()[str(uid)], "✅ <b>СТРАНА СОЗДАНА!</b>\n\n" + text, kb)
    send_map(call.message.chat.id, uid, caption="🌐 Твоя страна появилась на карте мира!")


@bot.message_handler(func=_ct_state("ct_rename"))
def country_rename(message):
    name = " ".join((message.text or "").split())
    if name.startswith("/cancel"):
        clear_state(message.from_user.id)
        bot.reply_to(message, "Отменено.")
    elif not 7 <= len(name) <= 20:
        bot.reply_to(message, "Нужно от 7 до 20 символов или /cancel")
    else:
        _apply_edit(message, "name", name)


@bot.message_handler(content_types=["photo"], func=check_state("ct_reflag"))
def country_reflag(message):
    _apply_edit(message, "flag", message.photo[-1].file_id)


@bot.message_handler(func=_ct_state("ct_reflag"))
def country_reflag_text(message):
    if (message.text or "").startswith("/cancel"):
        clear_state(message.from_user.id)
        bot.reply_to(message, "Отменено.")
    else:
        bot.reply_to(message, "Пришли фото флага или /cancel")


@bot.callback_query_handler(func=lambda c: c.data.startswith("ct:"))
def country_callback(call):
    _, action, owner = call.data.split(":")
    uid, chat_id = call.from_user.id, call.message.chat.id
    if str(uid) != owner:
        bot.answer_callback_query(call.id, "Это не твоя страна. Напиши /country", show_alert=True)
        return
    if not is_feature_enabled("country", uid):
        bot.answer_callback_query(call.id, COUNTRY_OFF, show_alert=True)
        return
    if action == "guide":
        bot.answer_callback_query(call.id)
        bot.send_message(chat_id, COUNTRY_GUIDE)
        return
    c = _countries().get(owner)
    if c is None:
        if action == "skipflag" and get_state(uid) == "ct_flag":
            set_state(uid, "ct_ideology", name=get_state_data(uid)["name"], flag="")
            bot.answer_callback_query(call.id)
            bot.send_message(chat_id, "🏛️ Выбери идеологию. Что даёт каждая: /ideology",
                             reply_markup=_ct_kb(uid, _pairs([(f"{v[0]} {v[1]}", f"i_{k}") for k, v in IDEOLOGIES.items()])))
        elif action.startswith("i_"):
            _found_country(call, action[2:])
        elif user_coins.get(uid, 0) < COUNTRY_PRICE:
            bot.answer_callback_query(call.id, "Нужно 5.000 монет", show_alert=True)
        else:
            set_state(uid, "ct_name")
            bot.answer_callback_query(call.id)
            bot.send_message(chat_id, COUNTRY_CREATE + "\n\n✍️ Напиши название:")
        return
    if action.split("_")[0] in ("city", "cp", "cc", "cx", "trade", "tp", "ts", "ally", "an", "aj", "aq", "ad", "aw", "as", "at", "ap"):
        _more_menus(call, c, action)
        return
    if action in ("crown", "war", "spy") or action[:3] in ("ch_", "wr_", "sp_", "rc_", "sb_"):
        _feature_menus(call, c, action)
        return
    if action in ("pick", "edit", "rn", "rf") or action.startswith("z_"):
        _country_menus(call, c, action)
        return
    if action in ("worldmap", "mine"):
        bot.answer_callback_query(call.id)
        send_map(chat_id, uid, own_only=action == "mine")
        return
    note, view, captured = None, action, None
    with _country_lock:
        _accrue(c)
        if action == "collect":
            coins, resources = int(c["pending"][0]), int(c["pending"][1])
            c["coins"] += coins
            c["resources"] += resources
            c["pending"] = [c["pending"][0] - coins, c["pending"][1] - resources]
            note = f"Собрано: {_n(coins)} монет, {_n(resources)} ресурсов" if coins or resources else "Пока нечего собирать"
            view = "main"
        elif action == "evolve":
            view, era = "era", c.get("era", 0) + 1
            if era >= len(ERAS):
                note = "Это уже высшая эпоха"
            elif c["coins"] < ERAS[era][1] or c["resources"] < ERAS[era][2]:
                note = "Не хватает монет или ресурсов"
            else:
                c["coins"] -= ERAS[era][1]
                c["resources"] -= ERAS[era][2]
                c["era"] = era
                note = f"Наступила {ERAS[era][0]}!" if era < 4 else "Наступили современные дни!"
        elif action.startswith("b_"):
            key, view = action[2:], "build"
            if BUILD_ERA[key] > c.get("era", 0):
                note = "Это ещё не открыто в твоей эпохе"
            elif c["coins"] < BUILDINGS[key][2]:
                note = "Не хватает монет"
            else:
                c["coins"] -= BUILDINGS[key][2]
                c["buildings"][key] = c["buildings"].get(key, 0) + 1
                c["pop"] += BUILDINGS[key][3]
                note = f"Построено: {BUILDINGS[key][1]}"
        elif action.startswith("u_"):
            key, view = action[2:], "army"
            _, title, price, resources, _ = UNITS[key]
            if UNIT_ERA[key] > c.get("era", 0):
                note = "Это ещё не открыто в твоей эпохе"
            elif c["coins"] < price or c["resources"] < resources:
                note = "Не хватает монет или ресурсов"
            else:
                c["coins"] -= price
                c["resources"] -= resources
                c["army"][key] = c["army"].get(key, 0) + 1
                note = f"Нанято: {title}"
        elif action.startswith("atk_"):
            note, captured = _send_army(c, action[4:], chat_id)
        _save("countries.json", _countries())
    bot.answer_callback_query(call.id, note, show_alert=bool(note))
    if action.startswith("atk_"):
        if captured:
            send_map(chat_id, uid, caption=f"🗺️ <b>Карта изменилась!</b> {escape_html(c['name'])} захватывает {captured}")
        return
    text, kb = _country_screen(uid, view)
    try:
        if call.message.content_type == "photo":
            bot.edit_message_caption(text, chat_id=chat_id, message_id=call.message.message_id, reply_markup=kb)
        else:
            safe_edit_text(chat_id, call.message.message_id, text, kb)
    except Exception as e:
        if "not modified" not in str(e):
            logging.warning("[COUNTRY] не удалось обновить экран: %s", e)
    if captured:
        send_map(chat_id, uid, caption=f"🗺️ <b>Карта изменилась!</b> {escape_html(c['name'])} захватывает: {captured}")


# ============ ТОП СТРАН ============
@bot.message_handler(commands=["countrytop"])
@bot.message_handler(func=lambda m: bool(m.text) and m.text.lower() in ("топ стран", "топстран"))
def countrytop_command(message):
    if not is_feature_enabled("country", message.from_user.id):
        bot.reply_to(message, COUNTRY_OFF)
        return
    medals = ["🥇", "🥈", "🥉"]

    def build(value, suffix: str = "") -> str:
        rows = sorted(_countries().values(), key=value, reverse=True)[:10]
        return "\n".join(f"{medals[i] if i < 3 else f'{i + 1}.'} {escape_html(c['name'])} ({escape_html(c['ruler'])}) — <b>{value(c):,}</b>{suffix}"
                         for i, c in enumerate(rows)) or "   <i>Пока пусто</i>"

    bot.reply_to(message, f"🏆 <b>ТОП СТРАН</b>\n{THICK_LINE}\n🗺️ <b>ПО ТЕРРИТОРИЯМ:</b>\n<blockquote>{build(lambda c: len(c['regions']))}</blockquote>\n"
                          f"{THICK_LINE}\n⚔️ <b>ПО СИЛЕ АРМИИ:</b>\n<blockquote>{build(_power)}</blockquote>\n"
                          f"{THICK_LINE}\n💰 <b>ПО КАЗНЕ:</b>\n<blockquote>{build(lambda c: int(c['coins']), ' монет')}</blockquote>\n{THICK_LINE}")


# ============ КОНСТРУКТОР ПРОМОКОДОВ ============
PROMO_FIELDS = (("coins", "💸 Монеты"), ("exp", "💎 Опыт"), ("snowballs", "❄️ Снежинки"), ("mandarins", "🍊 Мандаринки"),
                ("vip_days", "⭐ VIP, дней"), ("activations", "👥 Активаций"), ("days", "📅 Срок, дней"))
promo_drafts: dict = {}


def _promo_panel(chat_id: int, uid: int, message_id: int = None) -> None:
    draft = promo_drafts[uid]
    text = f"🎁 <b>НОВЫЙ ПРОМОКОД</b> <code>{draft['code']}</code>\n\n" + "\n".join(
        f"{label}: <b>{draft[key] or '—'}</b>" for key, label in PROMO_FIELDS) + "\n\nНажми поле, чтобы изменить."
    kb = InlineKeyboardMarkup()
    buttons = [InlineKeyboardButton(text=label, callback_data=f"pb:{key}") for key, label in (("code", "🔤 Название"),) + PROMO_FIELDS]
    for i in range(0, len(buttons), 2):
        kb.row(*buttons[i:i + 2])
    kb.row(InlineKeyboardButton(text="✅ Создать", callback_data="pb:ok"), InlineKeyboardButton(text="❌ Отмена", callback_data="pb:no"))
    if message_id:
        safe_edit_text(chat_id, message_id, text, kb)
    else:
        bot.send_message(chat_id, text, reply_markup=kb)


@bot.callback_query_handler(func=lambda c: c.data.startswith("pb:"))
def promo_builder(call):
    uid, chat_id, action = call.from_user.id, call.message.chat.id, call.data[3:]
    if not is_admin(uid):
        bot.answer_callback_query(call.id)
        return
    if action == "new":
        bot.answer_callback_query(call.id)
        promo_drafts[uid] = {"code": "NY" + "".join(random.choices("ABCDEFGHJKLMNPQRSTUVWXYZ23456789", k=6)),
                             **{key: 0 for key, _ in PROMO_FIELDS}, "activations": 100}
        _promo_panel(chat_id, uid, call.message.message_id)
        return
    draft = promo_drafts.get(uid)
    if not draft:
        bot.answer_callback_query(call.id, "Черновик устарел, начни заново", show_alert=True)
        return
    if action == "no":
        promo_drafts.pop(uid, None)
        bot.answer_callback_query(call.id)
        safe_edit_text(chat_id, call.message.message_id, "Создание промокода отменено.")
    elif action == "ok":
        rewards = ("coins", "exp", "snowballs", "mandarins", "vip_days")
        if not any(draft[k] for k in rewards) or draft["code"] in promo_codes:
            bot.answer_callback_query(call.id, "Добавь награду и выбери свободное название", show_alert=True)
            return
        promo_codes[draft["code"]] = {**{k: draft[k] for k in rewards}, "cards": [], "activations": max(1, draft["activations"]),
                                      "per_user_limit": 1, "used": 0, "used_by": [], "youtuber": False, "time_from": None, "time_to": None,
                                      "expires_at": (now_msk() + timedelta(days=draft["days"])).isoformat() if draft["days"] else None}
        save_promos()
        promo_drafts.pop(uid, None)
        bot.answer_callback_query(call.id, "Промокод создан")
        safe_edit_text(chat_id, call.message.message_id, f"✅ Промокод создан: <code>{draft['code']}</code>\nАктивация: <code>промо {draft['code']}</code>")
    else:
        bot.answer_callback_query(call.id)
        set_state(uid, "pb_value", field=action, panel=call.message.message_id)
        bot.send_message(chat_id, "Напиши название латиницей или буквами и цифрами:" if action == "code" else "Напиши число (0 убирает):")


@bot.message_handler(func=check_state("pb_value"))
def promo_value(message):
    uid, raw = message.from_user.id, (message.text or "").strip()
    data = get_state_data(uid)
    draft = promo_drafts.get(uid)
    if not is_admin(uid) or not draft or raw.startswith("/"):
        clear_state(uid)
        return
    if data["field"] == "code":
        code = raw.upper().lstrip("#")
        if not (0 < len(code) <= 32 and all(ch.isalnum() or ch in "_-" for ch in code)) or code in promo_codes:
            bot.reply_to(message, "Такое название не подходит или уже занято. Другое:")
            return
        draft["code"] = code
    elif raw.isdigit() and int(raw) <= 10_000_000:
        draft[data["field"]] = int(raw)
    else:
        bot.reply_to(message, "Нужно целое число. Ещё раз:")
        return
    clear_state(uid)
    _promo_panel(message.chat.id, uid)


# ============ ПРАВИТЕЛИ, ШПИОНАЖ, ВОЙНЫ ============
TRAITS = (("Мудрый", 10, 0, 0, 0), ("Воинственный", 0, 0, 15, 0), ("Щедрый", -5, 0, 0, 10),
          ("Скупой", 20, 0, 0, -10), ("Строитель", 0, 20, 0, 0))  # доход, производство, армия, счастье
# событие и два выбора: (подпись, монеты, ресурсы, счастье, жители)
EVENTS = (("🌾 Неурожай", ("Раздать зерно", -800, 0, 10, 0), ("Пусть справляются", 0, 0, -15, -2)),
          ("🔥 Бунт в столице", ("Снизить налоги", -1000, 0, 10, 0), ("Подавить силой", 0, 0, -10, -3)),
          ("🧳 Купцы просят льготы", ("Разрешить", -300, 120, 0, 0), ("Отказать", 400, 0, -5, 0)),
          ("💰 Найден клад", ("Забрать в казну", 1000, 0, 0, 0), ("Раздать народу", 0, 0, 12, 3)),
          ("🤒 Эпидемия", ("Лечить людей", -900, 0, 5, 0), ("Закрыть города", 0, 0, -6, -3)),
          ("🎉 Праздник урожая", ("Устроить пир", -500, 0, 15, 2), ("Не до гуляний", 0, 50, -3, 0)))
EVENT_PERIOD, SPY_COOLDOWN, WAR_ROUND, WAR_ROUNDS, TRUCE = 6 * 3600, 3600, 120, 5, 86400


def _dynasty(c: dict) -> dict:
    if not c.get("dynasty"):
        c["dynasty"] = {"n": 1, "trait": random.randrange(len(TRAITS)), "born": time.time(), "age": random.randint(18, 30),
                        "life": random.randint(60, 85), "event": random.randrange(len(EVENTS)), "next": 0}
    return c["dynasty"]


def _trait(c: dict):
    return TRAITS[_dynasty(c)["trait"]]


def _happiness(c: dict) -> int:
    return max(50, min(130, 100 + IDEOLOGIES[c["ideology"]][5] + _trait(c)[4] + c.get("happy", 0)))


def _show(call, text: str, kb) -> None:
    try:
        if call.message.content_type == "photo":
            bot.edit_message_caption(text, chat_id=call.message.chat.id, message_id=call.message.message_id, reply_markup=kb)
        else:
            safe_edit_text(call.message.chat.id, call.message.message_id, text, kb)
    except Exception as e:
        logging.warning("[COUNTRY] экран: %s", e)


def _crown_screen(uid: int, c: dict):
    d, news = _dynasty(c), ""
    age = d["age"] + int((time.time() - d["born"]) // 86400) * 5  # сутки = 5 лет
    if age >= d["life"]:
        number = d["n"] + 1
        c.pop("dynasty")
        d = _dynasty(c)
        d["n"], d["age"] = number, random.randint(18, 24)
        news, age = "🕯 Старый правитель умер, трон занял наследник.\n\n", d["age"]
    name, income, production, army, happy = _trait(c)
    bonus = ", ".join(f"{t} {v:+}%" for t, v in (("доход", income), ("производство", production), ("армия", army), ("счастье", happy)) if v)
    text = (f"{news}👑 <b>{escape_html(c['ruler'])}</b>, {d['n']}-й в династии\n🎂 Возраст: {age}\n"
            f"🎭 Характер: {name} ({bonus})\n😊 Счастье: {_happiness(c)}%  👥 Жители: {c['pop']}")
    rows = []
    if time.time() >= d["next"]:
        title, *choices = EVENTS[d["event"]]
        text += f"\n\n📜 <b>{title}</b>\nЧто решишь?"
        for i, (label, coins, resources, mood, people) in enumerate(choices):
            effects = " ".join(f"{e}{v:+}" for e, v in (("💰", coins), ("📦", resources), ("😊", mood), ("👥", people)) if v)
            text += f"\n• {label}: {effects}"
            rows.append([(label, f"ch_{i}")])
    else:
        text += f"\n\n📜 Следующее событие через {int((d['next'] - time.time()) // 3600) + 1} ч."
    return text, _ct_kb(uid, rows + [[("🔙 Назад", "main")]])


def _enemy_of(uid: str):
    for u, c in _countries().items():
        war = c.get("war")
        if war and uid in (u, war["foe"]):
            return war["foe"] if u == uid else u
    return None


def _feature_menus(call, c: dict, action: str) -> None:
    uid, chat_id = call.from_user.id, call.message.chat.id
    key = "war" if action[:2] in ("wa", "wr") else "spy" if action[:2] in ("sp", "rc", "sb") else "rulers"
    answer = lambda text=None: bot.answer_callback_query(call.id, text, show_alert=bool(text))
    if not is_feature_enabled(key, uid):
        answer("Эта механика сейчас выключена")
        return
    others = {u: o for u, o in _countries().items() if u != str(uid)}
    if action == "crown" or action.startswith("ch_"):
        note = None
        with _country_lock:
            _accrue(c)
            d = _dynasty(c)
            if action.startswith("ch_") and time.time() >= d["next"]:
                _, coins, resources, mood, people = EVENTS[d["event"]][1 + int(action[3:])]
                if c["coins"] + coins < 0:
                    note = "В казне не хватает монет"
                else:
                    c["coins"] += coins
                    c["resources"] += resources
                    c["happy"] = max(-40, min(30, c.get("happy", 0) + mood))
                    c["pop"] = max(1, c["pop"] + people)
                    d["next"], d["event"] = time.time() + EVENT_PERIOD, random.randrange(len(EVENTS))
                    note = "Решение принято"
            text, kb = _crown_screen(uid, c)
            _save("countries.json", _countries())
        answer(note)
        _show(call, text, kb)
    elif action == "spy":
        answer()
        rows = [[(f"🎯 {o['name']}", f"sp_{u}")] for u, o in list(others.items())[:20]]
        bot.send_message(chat_id, "🕵️ <b>ШПИОНАЖ</b>\nВыбери цель:" if rows else "Других стран пока нет.", reply_markup=_ct_kb(uid, rows))
    elif action.startswith("sp_"):
        answer()
        _show(call, "🕵️ Что должен сделать агент?\nПровал грозит поимкой.",
              _ct_kb(uid, [[("🔍 Разведка · 300 монет", f"rc_{action[3:]}")], [("💣 Саботаж · 1500 монет", f"sb_{action[3:]}")]]))
    elif action[:3] in ("rc_", "sb_"):
        recon, target = action.startswith("rc_"), others.get(action[3:])
        price, caught = 300 if recon else 1500, False
        with _country_lock:
            if not target:
                note = "Цель не найдена"
            elif c.get("spy_at", 0) + SPY_COOLDOWN > time.time():
                note = f"Агент отдыхает ещё {int((c['spy_at'] + SPY_COOLDOWN - time.time()) // 60) + 1} мин"
            elif c["coins"] < price:
                note = "Не хватает монет в казне"
            else:
                _accrue(c)
                _accrue(target)
                c["coins"] -= price
                c["spy_at"] = time.time()
                built = [k for k, v in target["buildings"].items() if v > 0]
                if random.random() < (0.8 if recon else 0.5) and (recon or built):
                    if recon:
                        note = f"{target['name']}: сила {_power(target)}, монет {_n(target['coins'])}, ресурсов {_n(target['resources'])}, построек {sum(target['buildings'].values())}"
                    else:
                        victim = random.choice(built)
                        target["buildings"][victim] -= 1
                        if _unplaced(target, victim) < 0:
                            target["city"].pop(next(k for k, v in target["city"].items() if v == victim))
                        note = f"Саботаж удался: у «{target['name']}» разрушена постройка {BUILDINGS[victim][1]}"
                else:
                    caught = True
                    c["happy"] = max(-40, c.get("happy", 0) - 5)
                    note = "Агента поймали!"
                _save("countries.json", _countries())
        answer(note[:200])
        if caught:
            bot.send_message(chat_id, f"🚨 Контрразведка «{escape_html(target['name'])}» поймала шпиона из «{escape_html(c['name'])}»!")
    elif action == "war":
        enemy = _enemy_of(str(uid))
        if enemy:
            answer(f"Уже идёт война с «{_countries()[enemy]['name']}»")
            return
        answer()
        rows = [[(f"⚔️ {o['name']}", f"wr_{u}")] for u, o in others.items() if c.get("truce", {}).get(u, 0) < time.time()][:20]
        bot.send_message(chat_id, f"⚔️ <b>ВОЙНА</b>\n{WAR_ROUNDS} раундов по 2 минуты, в каждом можно потерять регион и войска.\nКому объявить?" if rows
                         else "Сейчас объявить войну некому.", reply_markup=_ct_kb(uid, rows))
    else:
        foe_id, foe = action[3:], others.get(action[3:])
        with _country_lock:
            if not foe or _enemy_of(str(uid)) or _enemy_of(foe_id) or c.get("truce", {}).get(foe_id, 0) > time.time():
                problem = "Сейчас эту войну начать нельзя"
            elif _alliance_of(str(uid)) and _alliance_of(str(uid)) == _alliance_of(foe_id):
                problem = "Нельзя воевать с союзником"
            elif not _power(c):
                problem = "Сначала набери армию"
            elif not {_mainland(r) for r in c["regions"]} & {_mainland(r) for r in foe["regions"]} and not _free_transport(c):
                problem = "Враг за морем: нужен корабль, самолёт или вертолёт"
            else:
                problem = None
                c["war"] = {"foe": foe_id, "round": 0, "score": [0, 0], "next": time.time() + WAR_ROUND, "chat": chat_id}
                _save("countries.json", _countries())
        answer(problem)
        if not problem:
            send_map(chat_id, uid, caption=f"⚔️ <b>{escape_html(c['name'])}</b> объявляет войну стране <b>{escape_html(foe['name'])}</b>!\nПервый бой через 2 минуты.")


def _war_tick() -> None:
    battles = []
    with _country_lock:
        for uid, a in _countries().items():
            war = a.get("war")
            if not war or war["next"] > time.time():
                continue
            d = _countries().get(war["foe"])
            if not d:
                a.pop("war")
                continue
            _accrue(a)
            _accrue(d)
            a_wins = _power(a) * random.uniform(0.7, 1.3) > _power(d) * random.uniform(0.7, 1.3) * 1.1
            win, lose = (a, d) if a_wins else (d, a)
            war["round"] += 1
            war["score"][0 if a_wins else 1] += 1
            war["next"] = time.time() + WAR_ROUND
            text = f"⚔️ Раунд {war['round']}/{WAR_ROUNDS}: побеждает <b>{escape_html(win['name'])}</b>"
            if len(lose["regions"]) > 1:  # последний регион не отнимается
                shared = {_mainland(r) for r in win["regions"]}
                rid = random.choice([r for r in lose["regions"] if _mainland(r) in shared] or lose["regions"])
                _take(win, rid)
                text += f"\n🚩 Захвачено: {_region_name(rid)}"
            units = [k for k, v in lose["army"].items() if v > 0]
            if units:
                unit = random.choice(units)
                lose["army"][unit] -= 1
                text += f"\n💥 {escape_html(lose['name'])} теряет: {UNITS[unit][1]}"
            if war["round"] >= WAR_ROUNDS or not _power(lose):
                top, bottom = (a, d) if war["score"][0] > war["score"][1] else (d, a)
                tribute = bottom["coins"] // 5
                bottom["coins"] -= tribute
                top["coins"] += tribute
                a.setdefault("truce", {})[war["foe"]] = d.setdefault("truce", {})[uid] = time.time() + TRUCE
                a.pop("war")
                text += f"\n\n🕊 <b>МИР.</b> Победа за «{escape_html(top['name'])}», репарации: {_n(tribute)} монет. Перемирие на сутки."
            battles.append((war["chat"], a, d, a_wins, war["round"], text))
        if battles:
            _save("countries.json", _countries())
    for chat_id, a, d, a_wins, number, text in battles:
        try:
            bot.send_animation(chat_id, _battle_gif(a, d, a_wins, number), caption=text)
        except Exception:
            logging.exception("[WAR] не удалось отправить бой")


def _battle_gif(a: dict, d: dict, a_wins: bool, number: int):
    from PIL import ImageOps
    tiles = []
    for c in (a, d):
        flag = _flag(c["flag"]) if c.get("flag") else None
        tiles.append(ImageOps.fit(flag, (140, 96)) if flag else _GImage.new("RGB", (140, 96), (142, 148, 160)))
    frames = []
    for i in range(30):
        img = _GImage.new("RGB", (_GW, _GH), (48, 10, 18))
        draw = _GDraw.Draw(img)
        for angle in range(0, 360, 24):
            draw.pieslice((-150, -210, _GW + 150, _GH + 210), angle + i * 2, angle + i * 2 + 12, fill=(78, 18, 26))
        if i < 22:
            push = int(min(1, i / 12) ** 2 * 56)
            shake = (i % 2) * 8 - 4 if i >= 12 else 0
            for x, tile, c, label_x in ((18 + push, tiles[0], a, 100), (262 - push, tiles[1], d, 320)):
                draw.rounded_rectangle((x - 5, 92 + shake, x + 145, 198 + shake), 10, fill=(255, 214, 92))
                img.paste(tile, (x, 97 + shake))
                _map_label(draw, (label_x, 232), c["name"], 180, 20)
            if i >= 12:
                for size, color in (((i - 11) * 9 + 14, (255, 140, 36)), ((i - 11) * 5 + 8, (255, 236, 110))):
                    draw.polygon([(210 + (size if k % 2 else size * 0.45) * math.sin(k * math.pi / 10),
                                   145 - (size if k % 2 else size * 0.45) * math.cos(k * math.pi / 10)) for k in range(20)], fill=color)
        else:
            draw.rounded_rectangle((89, 69, 331, 231), 14, fill=(255, 214, 92))
            img.paste(ImageOps.fit(tiles[0 if a_wins else 1], (230, 150)), (95, 75))
            _map_label(draw, (_GW // 2, 265), (a if a_wins else d)["name"], 380, 30)
        _map_label(draw, (_GW // 2, 36), f"РАУНД {number}" if i < 22 else "ПОБЕДА!", 360, 36)
        frames.append(img)
    return _make_animation(frames)[0]


def _draw_fronts(img, world: dict, countries: dict) -> None:
    """Линия фронта между ближайшими регионами воюющих стран."""
    draw = _GDraw.Draw(img)
    for c in countries.values():
        foe = countries.get((c.get("war") or {}).get("foe"))
        if not foe:
            continue
        pairs = [(world["regions"][x][2], world["regions"][y][2]) for x in c["regions"] for y in foe["regions"]
                 if x in world["regions"] and y in world["regions"]]
        if not pairs:
            continue
        p, q = min(pairs, key=lambda v: (v[0][0] - v[1][0]) ** 2 + (v[0][1] - v[1][1]) ** 2)
        draw.line([p, q], fill=(236, 30, 44), width=7)
        x, y = (p[0] + q[0]) // 2, (p[1] + q[1]) // 2
        draw.ellipse((x - 26, y - 26, x + 26, y + 26), fill=(120, 8, 22), outline=(255, 214, 92), width=3)
        for side in (-1, 1):  # скрещённые мечи
            draw.line([(x - 14 * side, y - 15), (x + 13 * side, y + 12)], fill=(245, 245, 250), width=5)
            draw.line([(x + 5 * side, y + 16), (x + 16 * side, y + 5)], fill=(255, 214, 92), width=4)


# ============ СТОЛИЦА, ТОРГОВЛЯ, АЛЬЯНСЫ ============
ADJACENT = {("farm", "house"): 3, ("house", "house"): 1, ("farm", "farm"): 2, ("farm", "saw"): 1, ("plant", "saw"): 3,
            ("mine", "plant"): 4, ("plant", "rig"): 5, ("house", "rig"): -3, ("house", "plant"): -2}
CONVOY_TIME, CONVOY_RES, CONVOY_PAY, ESCORT_PRICE = 300, 100, 800, 300
ALLY_COLORS = ((235, 60, 70), (60, 140, 255), (80, 210, 90), (190, 90, 255), (255, 140, 40), (40, 214, 204))
_alliance_cache = None


def _city_bonus(c: dict) -> int:
    city, total = c.get("city", {}), 0
    for cell, kind in city.items():
        i = int(cell)
        for j in ([i + 1] if i % 6 < 5 else []) + [i + 6]:
            if str(j) in city:
                total += ADJACENT.get(tuple(sorted((kind, city[str(j)]))), 0)
    return max(-20, min(40, total))


def _unplaced(c: dict, key: str) -> int:
    return c["buildings"].get(key, 0) - sum(v == key for v in c.get("city", {}).values())


def _building_sprite(kind: str, era: int):
    cache = ("city", kind, era)
    if cache in _SYMBOL_CACHE:
        return _SYMBOL_CACHE[cache]
    line = (44, 30, 30)

    def paint(d):
        d.ellipse([10, 70, 82, 88], fill=(0, 0, 0, 70))
        if kind == "house":  # хижина → каменный дом → кирпич → многоэтажка → башня
            wall, roof, top = (((170, 120, 76), (196, 150, 70), 46), ((228, 216, 192), (184, 54, 44), 40), ((178, 86, 60), (86, 74, 74), 34),
                               ((198, 202, 212), (96, 112, 134), 20), ((112, 188, 236), (36, 58, 108), 8))[era]
            d.rectangle([22, top, 68, 80], fill=wall, outline=line)
            if era < 3:
                d.polygon([(12, top), (45, top - 28), (78, top)], fill=roof, outline=line)
            else:
                d.rectangle([18, top - 7, 72, top], fill=roof)
            for y in range(top + 8, 64, 13):
                for x in (29, 51):
                    d.rectangle([x, y, x + 10, y + 8], fill=(255, 228, 120), outline=line)
            d.rectangle([39, 66, 51, 80], fill=(92, 56, 34))
        elif kind == "farm":
            d.rectangle([8, 16, 82, 82], fill=(148, 104, 56), outline=line)
            for x in range(15, 80, 12):
                d.line([(x, 20), (x, 78)], fill=(236, 198, 68) if era < 3 else (112, 206, 80), width=6)
            if era >= 2:
                d.rectangle([48, 52, 74, 66], fill=(210, 52, 40), outline=line)
                for x, r in ((52, 8), (72, 6)):
                    d.ellipse([x - r, 70 - r, x + r, 70 + r], fill=(36, 34, 40))
        elif kind == "saw":
            d.rectangle([12, 44, 56, 80], fill=(146, 100, 62), outline=line)
            d.polygon([(8, 44), (34, 22), (60, 44)], fill=(98, 66, 44) if era < 3 else (200, 70, 50), outline=line)
            for x, y in ((66, 72), (80, 72), (73, 58)):
                d.ellipse([x - 8, y - 8, x + 8, y + 8], fill=(176, 122, 70), outline=line)
                d.ellipse([x - 3, y - 3, x + 3, y + 3], fill=(230, 190, 130))
        elif kind == "mine":
            d.polygon([(6, 80), (45, 16), (84, 80)], fill=(126, 116, 122), outline=line)
            d.polygon([(32, 38), (45, 16), (58, 38), (45, 34)], fill=(240, 244, 250))
            d.pieslice([28, 52, 62, 108], 180, 360, fill=(28, 22, 28), outline=(176, 122, 70), width=4)
        elif kind == "plant":
            d.polygon([(8, 80), (8, 46), (28, 58), (28, 46), (48, 58), (48, 46), (82, 46), (82, 80)], fill=(162, 86, 68), outline=line)
            d.rectangle([60, 14, 74, 46], fill=(112, 102, 104), outline=line)
            for x, y, r in ((62, 9, 7), (50, 7, 9), (37, 10, 7)):
                d.ellipse([x - r, y - r, x + r, y + r], fill=(206, 206, 218))
            for x in range(16, 74, 16):
                d.rectangle([x, 62, x + 9, 72], fill=(255, 228, 120))
        else:
            d.line([(20, 82), (45, 10), (70, 82)], fill=(232, 196, 70), width=5)
            for y in (32, 50, 68):
                d.line([(45 - (y - 10) // 3, y), (45 + (y - 10) // 3, y)], fill=(232, 196, 70), width=3)
            d.ellipse([54, 66, 84, 86], fill=(34, 30, 40))
    _SYMBOL_CACHE[cache] = _sprite(90, 90, paint)
    return _SYMBOL_CACHE[cache]


def _render_city(c: dict) -> io.BytesIO:
    era = c.get("era", 0)
    ground = ((128, 152, 76), (142, 160, 96), (152, 140, 120), (122, 132, 122), (70, 80, 102))[era]
    road = ((152, 116, 70), (164, 152, 130), (108, 98, 94), (76, 80, 86), (30, 34, 54))[era]
    img = _GImage.new("RGB", (640, 590), road)
    draw, city = _GDraw.Draw(img), c.get("city", {})
    for i in range(30):
        x, y = 20 + i % 6 * 100, 70 + i // 6 * 100
        draw.rounded_rectangle((x + 4, y + 4, x + 96, y + 96), 12, fill=ground, outline=(80, 224, 255) if era == 4 else None, width=2)
        if str(i) in city:
            sprite = _building_sprite(city[str(i)], era)
            img.paste(sprite, (x + 5, y + 5), sprite)
        else:
            _map_label(draw, (x + 50, y + 50), str(i + 1), 60, 22)
    if era == 1:  # крепостные стены
        for x in range(0, 640, 28):
            draw.rectangle((x, 58, x + 16, 70), fill=(196, 188, 170))
            draw.rectangle((x, 572, x + 16, 590), fill=(196, 188, 170))
    _map_label(draw, (320, 34), f"СТОЛИЦА · {ERAS[era][0].split(' ', 1)[1].upper()}", 600, 30)
    out = io.BytesIO()
    img.save(out, format="JPEG", quality=92)
    out.seek(0)
    out.name = "city.jpg"
    return out


def _city_caption(c: dict):
    return (f"🏙 <b>Столица «{escape_html(c['name'])}»</b>\nБонус за соседство: <b>{_city_bonus(c):+}%</b> к доходу\n\n"
            "Хорошо рядом: ферма и дом, шахта и завод, вышка и завод. Плохо: дом у завода или вышки.\nНовые здания строй в «Построить».")


def _city_kb(uid: int, c: dict):
    items = [(f"{b[0]} {b[1]} ×{_unplaced(c, k)}", f"cp_{k}") for k, b in BUILDINGS.items() if _unplaced(c, k) > 0]
    return _ct_kb(uid, _pairs(items) + ([[("🧹 Убрать всё", "cx")]] if c.get("city") else []))


def _free_ships(c: dict) -> int:
    return c["army"].get("navy", 0) - len(c.get("convoys", [])) - sum(1 for a in c.get("attacks", []) if len(a) > 4 and a[4] == "navy")


def _alliances() -> dict:
    global _alliance_cache
    if _alliance_cache is None:
        _alliance_cache = dict(_load_file("alliances.json", {}))
    return _alliance_cache


def _alliance_of(uid: str):
    return next((aid for aid, a in _alliances().items() if uid in a["members"]), None)


def _alliance_color(c: dict):
    aid = _alliance_of(next((u for u, o in _countries().items() if o is c), None))
    return tuple(_alliances()[aid]["color"]) if aid else (255, 214, 92)


def _tell(chat_ids, text: str, kb=None) -> None:
    for chat_id in dict.fromkeys(chat_ids):
        try:
            bot.send_message(chat_id, text, reply_markup=kb)
        except Exception as e:
            logging.warning("[COUNTRY] не доставлено %s: %s", chat_id, e)


def _resolve_vote(aid: str) -> None:
    """Вызывается под _country_lock."""
    ally = _alliances()[aid]
    vote = ally.pop("vote")
    target = _countries().get(vote["target"])
    passed = bool(target) and len(vote["yes"]) > len(vote["no"])
    if passed and vote["kind"] == "s":
        _accrue(target)
        target["sanction"] = time.time() + 86400
    elif passed:
        for uid in ally["members"]:
            member = _countries().get(uid)
            if not member:
                continue
            member.setdefault("truce", {})[vote["target"]] = target.setdefault("truce", {})[uid] = time.time() + 86400
            for side, foe in ((member, vote["target"]), (target, uid)):
                if side.get("war", {}).get("foe") == foe:
                    side.pop("war")
    title = "санкции (-30% дохода на сутки)" if vote["kind"] == "s" else "перемирие на сутки"
    _tell([vote["chat"]] + [int(u) for u in ally["members"]],
          f"⚖️ «{escape_html(ally['name'])}»: {title} против «{escape_html(target['name'] if target else '?')}» — "
          f"<b>{'приняты' if passed else 'отклонены'}</b> ({len(vote['yes'])}:{len(vote['no'])})")
    _save("alliances.json", _alliances())
    _save("countries.json", _countries())


def _world_tick() -> None:
    """Прибытие караванов и конец голосований."""
    arrived = []
    with _country_lock:
        for c in _countries().values():
            for convoy in [x for x in c.get("convoys", []) if x["end"] <= time.time()]:
                c["convoys"].remove(convoy)
                partner = _countries().get(convoy["to"])
                if partner:
                    partner["resources"] += convoy["res"]
                c["coins"] += CONVOY_PAY
                arrived.append((convoy["chat"], f"📦 Караван «{escape_html(c['name'])}» дошёл: +{CONVOY_PAY} монет отправителю"
                                + (f", +{convoy['res']} ресурсов стране «{escape_html(partner['name'])}»" if partner else "")))
        if arrived:
            _save("countries.json", _countries())
        for aid, ally in list(_alliances().items()):
            if ally.get("vote") and ally["vote"]["until"] <= time.time():
                _resolve_vote(aid)
    for chat_id, text in arrived:
        _tell([chat_id], text)


def _more_menus(call, c: dict, action: str) -> None:
    uid, chat_id, parts = call.from_user.id, call.message.chat.id, action.split("_")
    me, head = str(uid), parts[0]
    key = "city" if head in ("city", "cp", "cc", "cx") else "trade" if head in ("trade", "tp", "ts") else "alliance"
    answer = lambda text=None: bot.answer_callback_query(call.id, text, show_alert=bool(text))
    if not is_feature_enabled(key, uid):
        answer("Эта механика сейчас выключена")
        return
    others = {u: o for u, o in _countries().items() if u != me}
    where = {"chat_id": chat_id, "message_id": call.message.message_id}

    if key == "city":
        if head == "city":
            answer()
            bot.send_photo(chat_id, _render_city(c), caption=_city_caption(c), reply_markup=_city_kb(uid, c))
        elif head == "cp":
            answer("Теперь выбери клетку")
            city = c.get("city", {})
            cells = [(BUILDINGS[city[str(i)]][0] if str(i) in city else str(i + 1), f"cc_{parts[1]}_{i}") for i in range(30)]
            bot.edit_message_reply_markup(reply_markup=_ct_kb(uid, [cells[i:i + 6] for i in range(0, 30, 6)] + [[("🔙 Назад", "city")]]), **where)
        else:
            with _country_lock:
                _accrue(c)
                if head == "cx":
                    c["city"] = {}
                elif parts[2] in c.get("city", {}) or _unplaced(c, parts[1]) < 1:
                    answer("Клетка занята или таких зданий не осталось")
                    return
                else:
                    c.setdefault("city", {})[parts[2]] = parts[1]
                _save("countries.json", _countries())
            answer()
            bot.edit_message_media(telebot.types.InputMediaPhoto(_render_city(c), caption=_city_caption(c), parse_mode="HTML"),
                                   reply_markup=_city_kb(uid, c), **where)
        return

    if key == "trade":
        if head == "trade":
            answer()
            rows = [[(f"📦 {o['name']}", f"tp_{u}")] for u, o in list(others.items())[:20]]
            bot.send_message(chat_id, f"🚢 <b>ТОРГОВЛЯ</b>\nКараван: {CONVOY_RES} твоих ресурсов партнёру, тебе {CONVOY_PAY} монет. Путь {CONVOY_TIME // 60} минут, нужен корабль.\n"
                                      f"Свободных кораблей: {max(0, _free_ships(c))}", reply_markup=_ct_kb(uid, rows))
        elif head == "tp":
            answer()
            _show(call, "Нужна охрана? Без неё пираты побеждают в половине случаев.",
                  _ct_kb(uid, [[("Без охраны", f"ts_{parts[1]}_0")], [(f"🛡 С охраной · {ESCORT_PRICE} монет", f"ts_{parts[1]}_1")]]))
        else:
            escort = parts[2] == "1"
            with _country_lock:
                problem = ("Нет свободного корабля" if _free_ships(c) < 1 else "Не хватает ресурсов" if c["resources"] < CONVOY_RES
                           else "Не хватает монет на охрану" if escort and c["coins"] < ESCORT_PRICE else None if parts[1] in others else "Партнёр не найден")
                if not problem:
                    cid = str(int(time.time()))
                    c["resources"] -= CONVOY_RES
                    c["coins"] -= ESCORT_PRICE if escort else 0
                    c.setdefault("convoys", []).append({"id": cid, "to": parts[1], "res": CONVOY_RES, "escort": escort,
                                                        "start": time.time(), "end": time.time() + CONVOY_TIME, "chat": chat_id})
                    _save("countries.json", _countries())
            answer(problem)
            if not problem:
                kb = InlineKeyboardMarkup()
                kb.add(InlineKeyboardButton(text="🏴‍☠️ Перехватить", callback_data=f"pirate:{me}:{cid}"))
                bot.send_message(chat_id, f"🚢 Караван «{escape_html(c['name'])}» вышел к «{escape_html(others[parts[1]]['name'])}»"
                                          f"{' под охраной' if escort else ''}. Пираты, у вас 5 минут!", reply_markup=kb)
        return

    allies, aid = _alliances(), _alliance_of(me)
    ally = allies.get(aid)
    if head == "ally":
        answer()
        if ally:
            names = ", ".join(escape_html(_countries()[u]["name"]) for u in ally["members"] if u in _countries())
            rows = [[("💰 Внести 1000", "ad"), ("💸 Взять 1000", "aw")], [("⚖️ Санкции", "as"), ("🕊 Перемирие", "at")], [("🚪 Выйти", "aq")]]
            text = f"🤝 <b>{escape_html(ally['name'])}</b>\nУчастники: {names}\nОбщая казна: {_n(ally['treasury'])} монет"
        else:
            rows = [[("➕ Создать · 2000 монет", "an")]] + [[(f"Вступить: {a['name']}", f"aj_{i}")] for i, a in allies.items() if len(a["members"]) < 5][:15]
            text = "🤝 <b>АЛЬЯНСЫ</b>\nДо 5 стран: общий цвет на карте, казна и голосования Совета мира."
        bot.send_message(chat_id, text, reply_markup=_ct_kb(uid, rows))
        return
    if head in ("as", "at"):
        answer()
        rows = [[(o["name"], f"ap_{head[1]}_{u}")] for u, o in others.items() if not ally or u not in ally["members"]][:20]
        bot.send_message(chat_id, "⚖️ Против кого голосуем?" if rows else "Нет подходящих стран.", reply_markup=_ct_kb(uid, rows))
        return
    note, ask = "Готово", None
    with _country_lock:
        if head == "an" and not ally:
            if c["coins"] < 2000:
                note = "Нужно 2000 монет в казне"
            else:
                c["coins"] -= 2000
                allies[str(int(time.time()))] = {"name": f"Союз «{c['name']}»", "color": random.choice(ALLY_COLORS), "leader": me, "members": [me], "treasury": 0}
        elif head == "aj" and not ally and parts[1] in allies and len(allies[parts[1]]["members"]) < 5:
            allies[parts[1]]["members"].append(me)
        elif not ally:
            note = "Сейчас это недоступно"
        elif head == "aq":
            ally["members"].remove(me)
            if not ally["members"]:
                allies.pop(aid)
            elif ally["leader"] == me:
                ally["leader"] = ally["members"][0]
        elif head == "ad" and c["coins"] >= 1000:
            c["coins"] -= 1000
            ally["treasury"] += 1000
        elif head == "aw" and ally["leader"] == me and ally["treasury"] >= 1000:
            c["coins"] += 1000
            ally["treasury"] -= 1000
        elif head == "ap" and not ally.get("vote") and ally.get("voted_at", 0) + 7 * 86400 < time.time() and parts[2] in others:
            ally["voted_at"] = time.time()
            ally["vote"] = {"kind": parts[1], "target": parts[2], "yes": [me], "no": [], "until": time.time() + 3600, "chat": chat_id}
            ask = others[parts[2]]["name"]
        else:
            note = "Нельзя: не хватает монет, ты не лидер или Совет уже голосовал на этой неделе"
        _save("alliances.json", allies)
        _save("countries.json", _countries())
    answer(note)
    if ask:
        kb = InlineKeyboardMarkup()
        kb.row(InlineKeyboardButton(text="✅ За", callback_data=f"vote:{aid}:y"), InlineKeyboardButton(text="❌ Против", callback_data=f"vote:{aid}:n"))
        _tell([chat_id] + [int(u) for u in ally["members"] if u != me],
              f"⚖️ Совет «{escape_html(ally['name'])}»: {'санкции' if parts[1] == 's' else 'перемирие'} против «{escape_html(ask)}». Голосование 1 час.", kb)
        if len(ally["members"]) == 1:
            with _country_lock:
                _resolve_vote(aid)


@bot.callback_query_handler(func=lambda c: c.data.startswith("vote:"))
def vote_callback(call):
    _, aid, choice = call.data.split(":")
    uid = str(call.from_user.id)
    with _country_lock:
        ally = _alliances().get(aid)
        vote = ally.get("vote") if ally else None
        if not vote or uid not in ally["members"] or uid in vote["yes"] + vote["no"]:
            bot.answer_callback_query(call.id, "Голос не принят", show_alert=True)
            return
        vote["yes" if choice == "y" else "no"].append(uid)
        bot.answer_callback_query(call.id, "Голос принят")
        if len(vote["yes"]) + len(vote["no"]) >= len(ally["members"]):
            _resolve_vote(aid)
        else:
            _save("alliances.json", _alliances())


@bot.callback_query_handler(func=lambda c: c.data.startswith("pirate:"))
def pirate_callback(call):
    _, owner, cid = call.data.split(":")
    uid, text = str(call.from_user.id), None
    with _country_lock:
        victim, raider = _countries().get(owner), _countries().get(uid)
        convoy = next((x for x in (victim or {}).get("convoys", []) if x["id"] == cid), None)
        if not is_feature_enabled("trade", call.from_user.id):
            problem = "Торговля выключена"
        elif not convoy:
            problem = "Караван уже ушёл"
        elif uid in (owner, convoy["to"]) or uid in convoy.get("tried", []):
            problem = "Этот караван тебе грабить нельзя"
        elif not raider or _free_ships(raider) < 1:
            problem = "Нужна страна и свободный корабль"
        else:
            problem = None
            convoy.setdefault("tried", []).append(uid)
            if random.random() < (0.2 if convoy["escort"] else 0.5):
                victim["convoys"].remove(convoy)
                raider["resources"] += convoy["res"]
                text = f"🏴‍☠️ «{escape_html(raider['name'])}» грабит караван «{escape_html(victim['name'])}»: +{convoy['res']} ресурсов!"
            else:
                raider["army"]["navy"] -= 1
                text = f"⚓ Караван «{escape_html(victim['name'])}» отбился, «{escape_html(raider['name'])}» теряет корабль."
            _save("countries.json", _countries())
    bot.answer_callback_query(call.id, problem, show_alert=bool(problem))
    if text:
        bot.send_message(call.message.chat.id, text)


def _draw_routes(img, world: dict, countries: dict) -> None:
    draw = _GDraw.Draw(img)
    for c in countries.values():
        for convoy in c.get("convoys", []):
            partner = countries.get(convoy["to"])
            if not partner or not c["regions"] or not partner["regions"]:
                continue
            (x1, y1), (x2, y2) = world["regions"][c["regions"][0]][2], world["regions"][partner["regions"][0]][2]
            for i in range(0, 24, 2):  # пунктир маршрута
                draw.line([(x1 + (x2 - x1) * i / 24, y1 + (y2 - y1) * i / 24), (x1 + (x2 - x1) * (i + 1) / 24, y1 + (y2 - y1) * (i + 1) / 24)],
                          fill=(255, 255, 255), width=4)
            done = max(0.05, min(0.95, (time.time() - convoy["start"]) / CONVOY_TIME))
            icon = _transport_icon("navy")
            img.paste(icon, (int(x1 + (x2 - x1) * done) - 23, int(y1 + (y2 - y1) * done) - 23), icon)


# ============ КАРТА ВЫМЫШЛЕННОГО МИРА ============
MAP_W, MAP_H = 1600, 1000
SHAPES = {"na": (300, 285, 215, 165), "eu": (760, 258, 150, 122), "as": (1255, 325, 250, 200), "af": (800, 650, 182, 188),
          "sa": (395, 715, 135, 172), "m1": (1255, 790, 85, 68), "m2": (1440, 870, 70, 55), "m3": (1430, 640, 68, 52),
          "m4": (545, 465, 55, 45), "m5": (1065, 590, 62, 50), "m6": (610, 905, 62, 40)}
BRIDGES = (("na", "sa", (330, 420), (385, 570)), ("na", "eu", (495, 255), (630, 255)),
           ("eu", "as", (895, 265), (1030, 300)), ("af", "m5", (955, 610), (1045, 592)))
BIOMES = {"na": ((96, 142, 98), (46, 92, 68)), "eu": ((140, 164, 100), (128, 118, 98)), "as": ((232, 202, 128), (190, 140, 82)),
          "af": ((150, 110, 86), (86, 62, 62)), "sa": ((104, 176, 82), (34, 112, 70))}
ICONS = {"na": "pine", "eu": "peak", "as": "dune", "af": "volcano", "sa": "palm"}
_WORLD: dict = {}
_flag_cache: dict = {}
_LATIN = str.maketrans(dict(zip("абвгдежзийклмнопрстуфхцчшщъыьэюяё",
                                "a,b,v,g,d,e,zh,z,i,y,k,l,m,n,o,p,r,s,t,u,f,h,ts,ch,sh,sch,,y,,e,yu,ya,e".split(","))))


def _blob(cx, cy, rx, ry, seed, rough=0.22):
    """Неровный берег; один и тот же seed всегда даёт одну форму."""
    rnd = random.Random(str(seed))
    waves = [(k, rnd.uniform(0, 6.3), rnd.uniform(0.3, 1) * rough / k ** 0.6) for k in range(2, 15)]
    points = []
    for i in range(160):
        a = i / 160 * 2 * math.pi
        r = 1 + 0.55 * sum(amp * math.sin(k * a + phase) for k, phase, amp in waves)
        points.append((cx + rx * r * math.cos(a), cy + ry * r * math.sin(a)))
    return points


def _noise(size, cell: int, seed):
    w, h = size[0] // cell + 2, size[1] // cell + 2
    small = _GImage.frombytes("L", (w, h), random.Random(str(seed)).randbytes(w * h))
    return small.resize(size, _GImage.BICUBIC)


def _land_mask(polygons):
    mask = _GImage.new("L", (MAP_W, MAP_H), 0)
    for polygon in polygons:
        _GDraw.Draw(mask).polygon(polygon, fill=255)
    return mask


def _free(mask, x, y, radius) -> bool:
    ring = [(x, y)] + [(x + radius * math.cos(i * math.pi / 8), y + radius * math.sin(i * math.pi / 8)) for i in range(16)]
    return all(0 <= px < MAP_W and 0 <= py < MAP_H and not mask.getpixel((int(px), int(py))) for px, py in ring)


def _halo(img, mask, blur: int, color, strength: float) -> None:
    """Светлое мелководье вокруг суши."""
    from PIL import ImageFilter
    soft = mask.resize((MAP_W // 4, MAP_H // 4)).filter(ImageFilter.GaussianBlur(blur / 4)).resize((MAP_W, MAP_H), _GImage.BILINEAR)
    img.paste(color, (0, 0), soft.point(lambda v: min(255, int(v * strength))))


def _voronoi(seed, others) -> list:
    """Ячейка вокруг точки: прямоугольник карты, обрезанный серединными перпендикулярами."""
    cell = [(0, 0), (MAP_W, 0), (MAP_W, MAP_H), (0, MAP_H)]
    for other in others:
        mx, my = (seed[0] + other[0]) / 2, (seed[1] + other[1]) / 2
        nx, ny = other[0] - seed[0], other[1] - seed[1]
        out = []
        for i, p in enumerate(cell):
            q = cell[(i + 1) % len(cell)]
            a, b = (p[0] - mx) * nx + (p[1] - my) * ny, (q[0] - mx) * nx + (q[1] - my) * ny
            if a <= 0:
                out.append(p)
            if (a <= 0) != (b <= 0):
                t = a / (a - b)
                out.append((p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])))
        cell = out
    return cell


def _icon(kind: str):
    def paint(d):
        if kind == "pine":
            d.line([(15, 22), (15, 29)], fill=(90, 60, 40), width=3)
            for y, w in ((4, 6), (10, 9), (16, 12)):
                d.polygon([(15 - w, y + 8), (15, y - 3), (15 + w, y + 8)], fill=(20, 76, 52), outline=(10, 40, 30))
                d.polygon([(15, y - 3), (15 + w, y + 8), (15, y + 8)], fill=(48, 120, 76))
        elif kind in ("peak", "volcano"):
            face, side = ((150, 140, 146), (92, 84, 98)) if kind == "peak" else ((132, 80, 64), (76, 42, 40))
            d.polygon([(1, 27), (15, 4), (29, 27)], fill=face, outline=(38, 30, 38))
            d.polygon([(15, 4), (29, 27), (17, 27)], fill=side)
            d.polygon([(9, 14), (15, 4), (21, 14), (17, 12), (15, 16), (12, 11)], fill=(250, 252, 255) if kind == "peak" else (255, 122, 28))
            if kind == "volcano":
                d.ellipse([16, 0, 24, 6], fill=(196, 196, 208))  # дым
                d.ellipse([21, 0, 28, 5], fill=(170, 170, 186))
        elif kind == "palm":
            d.line([(17, 29), (14, 12)], fill=(130, 88, 46), width=4)
            for end in ((2, 15), (5, 4), (16, 1), (27, 5), (29, 17)):
                d.line([(14, 12), end], fill=(24, 122, 54), width=5)
                d.line([(14, 12), end], fill=(108, 200, 84), width=1)
            d.ellipse([11, 10, 17, 16], fill=(150, 94, 38))
        else:
            d.arc([1, 14, 29, 36], 200, 340, fill=(150, 100, 54), width=3)
            d.arc([1, 11, 29, 33], 200, 340, fill=(255, 236, 176), width=2)
    return _sprite(30, 30, paint)


def _transport_icon(kind: str):
    def paint(d):
        d.ellipse([1, 1, 45, 45], fill=(12, 24, 48), outline=(255, 214, 92), width=2)
        if kind == "navy":
            d.polygon([(8, 28), (38, 28), (32, 37), (14, 37)], fill=(255, 255, 255))
            d.line([(23, 9), (23, 28)], fill=(255, 255, 255), width=2)
            d.polygon([(25, 10), (36, 25), (25, 25)], fill=(255, 120, 90))
        elif kind == "air":
            d.polygon([(23, 6), (26, 18), (40, 27), (40, 31), (26, 26), (25, 35), (31, 40), (15, 40), (21, 35), (20, 26), (6, 31), (6, 27), (20, 18)], fill=(255, 255, 255))
        else:
            d.ellipse([11, 21, 31, 35], fill=(255, 255, 255))
            d.line([(29, 27), (41, 21)], fill=(255, 255, 255), width=3)
            d.line([(8, 14), (37, 14)], fill=(255, 120, 90), width=3)
            d.line([(21, 14), (21, 22)], fill=(255, 255, 255), width=2)
            d.line([(11, 39), (31, 39)], fill=(255, 255, 255), width=2)
    return _sprite(46, 46, paint)


def _world() -> dict:
    """Геометрия и природа мира строятся один раз за запуск."""
    if _WORLD:
        return _WORLD
    from PIL import ImageChops, ImageFilter
    size, rnd = (MAP_W, MAP_H), random.Random("world")
    masks = {key: _land_mask([_blob(*shape, seed=key)]) for key, shape in SHAPES.items()}
    for a, b, p, q in BRIDGES:  # перешейки между островами
        mid = ((p[0] + q[0]) // 2 + rnd.randint(-14, 14), (p[1] + q[1]) // 2 + rnd.randint(-14, 14))
        for key, end in ((a, p), (b, q)):
            d = _GDraw.Draw(masks[key])
            d.line([end, mid], fill=255, width=36)
            d.ellipse((mid[0] - 18, mid[1] - 18, mid[0] + 18, mid[1] + 18), fill=255)
    union = _GImage.new("L", size, 0)
    for mask in masks.values():
        union = ImageChops.lighter(union, mask)
    micro = []
    for _ in range(20000):
        x, y, r = rnd.randrange(30, MAP_W - 30), rnd.randrange(105, MAP_H - 30), rnd.randint(13, 18)
        if (len(micro) < MICRO_COUNT and not (x < 200 and y > 800) and _free(union, x, y, r + 20)
                and all((x - a) ** 2 + (y - b) ** 2 > (r + c + 22) ** 2 for a, b, c in micro)):
            micro.append((x, y, r))
    for n, (x, y, r) in enumerate(micro, 1):
        masks[f"i{n}"] = _land_mask([_blob(x, y, r, r * 0.82, seed=f"i{n}", rough=0.3)])

    regions = {}
    for key, mask in masks.items():
        left, top, right, bottom = mask.getbbox()
        if key[0] == "i":
            x, y, _ = micro[int(key[1:]) - 1]
            box = (left - 3, top - 3, right + 3, bottom + 3)
            regions[key] = (box, mask.crop(box), (x, y))
            continue
        spots = []
        while len(spots) < 500:
            x, y = rnd.randrange(left, right), rnd.randrange(top, bottom)
            if mask.getpixel((x, y)):
                spots.append((x, y))
        seeds = [spots[0]]
        while len(seeds) < len(_land_regions(key)):  # самые далёкие друг от друга точки
            seeds.append(max(spots, key=lambda p: min((p[0] - a) ** 2 + (p[1] - b) ** 2 for a, b in seeds)))
        for _ in range(8):  # выравниваем регионы: точка переезжает в центр своей ячейки
            groups = [[] for _ in seeds]
            for x, y in spots:
                groups[min(range(len(seeds)), key=lambda i: (x - seeds[i][0]) ** 2 + (y - seeds[i][1]) ** 2)].append((x, y))
            seeds = [(sum(x for x, _ in g) // len(g), sum(y for _, y in g) // len(g)) if g else seed for g, seed in zip(groups, seeds)]
        for n, seed in enumerate(seeds, 1):
            cell = _GImage.new("L", (right - left, bottom - top), 0)
            _GDraw.Draw(cell).polygon([(x - left, y - top) for x, y in _voronoi(seed, [s for s in seeds if s != seed])], fill=255)
            part = ImageChops.multiply(cell, mask.crop((left, top, right, bottom)))
            a, b, c, d = part.getbbox()
            box = (left + a - 3, top + b - 3, left + c + 3, top + d + 3)
            piece = _GImage.new("L", (box[2] - box[0], box[3] - box[1]), 0)
            piece.paste(part.crop((a, b, c, d)), (3, 3))
            regions[f"{key}-{n}"] = (box, piece, seed)

    ramp = _GImage.linear_gradient("L").resize(size)
    ocean = _GImage.composite(_GImage.new("RGB", size, (16, 70, 126)), _GImage.new("RGB", size, (7, 26, 66)), ramp)
    ocean.paste((30, 104, 156), (0, 0), _noise(size, 130, "deep").point(lambda v: max(0, v - 88) // 2))
    noise = _GImage.blend(_GImage.blend(_noise(size, 90, 1), _noise(size, 34, 2), 0.4), _noise(size, 12, 3), 0.22)
    relief = ImageChops.subtract(noise, ImageChops.offset(noise, 4, 4), scale=0.16, offset=128)
    shade = relief.point(lambda v: max(150, min(255, 232 + (v - 128) * 2 // 3))).convert("RGB")
    soft = _GImage.blend(_GImage.new("RGB", size, (255, 255, 255)), shade, 0.45)
    patch = _noise(size, 46, "biome").point(lambda v: max(0, min(255, (v - 128) * 3 + 128)))
    base = ocean.copy()
    all_land = ImageChops.lighter(union, _land_mask([[(x - r, y), (x, y - r), (x + r, y), (x, y + r)] for x, y, r in micro]))
    _halo(base, all_land, 60, (38, 140, 176), 1.15)
    _halo(base, all_land, 20, (112, 214, 208), 1.2)
    draw = _GDraw.Draw(base)
    for _ in range(420):
        x, y = rnd.randrange(MAP_W), rnd.randrange(MAP_H)
        if _free(all_land, x, y, 34):
            draw.arc((x, y, x + 12, y + 7), 200, 340, fill=(96, 162, 204), width=2)
            draw.arc((x + 12, y, x + 24, y + 7), 200, 340, fill=(96, 162, 204), width=2)
    for key, mask in masks.items():
        a, b, c, d = mask.getbbox()
        box = (a - 6, b - 6, c + 6, d + 6)
        part = mask.crop(box)
        light, dark = BIOMES.get(key, ((156, 200, 100), (62, 140, 90)))
        tile = _GImage.composite(_GImage.new("RGB", part.size, light), _GImage.new("RGB", part.size, dark), patch.crop(box))
        base.paste((16, 36, 52), box, ImageChops.subtract(part.filter(ImageFilter.MaxFilter(7)), part))
        base.paste(ImageChops.multiply(tile, shade.crop(box)), box[:2], part)
        base.paste((244, 226, 164), box, ImageChops.subtract(part, part.filter(ImageFilter.MinFilter(7))))
    icons = {kind: _icon(kind) for kind in set(ICONS.values())}
    for key, mask in masks.items():
        if key[0] == "i":
            continue
        kind, placed = ICONS.get(key, "palm"), []
        left, top, right, bottom = mask.getbbox()
        for _ in range(700):
            x, y = rnd.randrange(left, right), rnd.randrange(top, bottom)
            if all(mask.getpixel((min(MAP_W - 1, x + dx), min(MAP_H - 1, y + dy))) for dx, dy in ((-15, 0), (15, 0), (0, -15), (0, 15))) \
                    and all((x - a) ** 2 + (y - b) ** 2 > 1500 for a, b in placed):
                placed.append((x, y))
        for x, y in sorted(placed, key=lambda p: p[1]):
            base.paste(icons[kind], (x - 15, y - 15), icons[kind])
    for rid, (box, piece, _) in regions.items():
        if "-" in rid:
            base.paste((255, 246, 214), box, ImageChops.subtract(piece, piece.filter(ImageFilter.MinFilter(3))).point(lambda v: v * 2 // 3))
    _WORLD.update(base=base, ocean=ocean, soft=soft, regions=regions)
    return _WORLD


def _paint_country(img, world: dict, c: dict) -> None:
    """Флаг (или серая заливка) на все земли страны, отдельно на каждом острове."""
    from PIL import ImageChops, ImageFilter, ImageOps
    groups = {}
    for rid in c["regions"]:
        if rid in world["regions"]:
            groups.setdefault(_land_of(rid) if "-" in rid else rid, []).append(rid)
    flag = _flag(c["flag"]) if c.get("flag") else None
    for ids in groups.values():
        boxes = [world["regions"][r][0] for r in ids]
        box = (min(b[0] for b in boxes) - 8, min(b[1] for b in boxes) - 8, max(b[2] for b in boxes) + 8, max(b[3] for b in boxes) + 8)
        size = (box[2] - box[0], box[3] - box[1])
        mask = _GImage.new("L", size, 0)
        for r in ids:
            b, piece, _ = world["regions"][r]
            mask.paste(255, (b[0] - box[0], b[1] - box[1]), piece)
        inner = mask.getbbox()
        tile = _GImage.new("RGB", size, (142, 148, 160))
        if flag:
            tile.paste(ImageOps.fit(flag, (inner[2] - inner[0], inner[3] - inner[1]), _GImage.LANCZOS), inner[:2])
        for width, color in ((11, (14, 26, 46)), (7, _alliance_color(c))):
            img.paste(color, box, ImageChops.subtract(mask.filter(ImageFilter.MaxFilter(width)), mask))
        img.paste(ImageChops.multiply(tile, world["soft"].crop(box)), box[:2], mask)
        for r in ids:
            b, piece, _ = world["regions"][r]
            img.paste((255, 255, 255), b, ImageChops.subtract(piece, piece.filter(ImageFilter.MinFilter(3))).point(lambda v: v // 3))
        if not flag and ("-" in ids[0] or len(c["regions"]) == 1):
            _map_label(_GDraw.Draw(img), world["regions"][ids[0]][2], c["name"], max(120, size[0] * 1.1), 24)


def _flag(file_id: str):
    if file_id not in _flag_cache:
        try:
            raw = bot.download_file(bot.get_file(file_id).file_path)
            image = _GImage.open(io.BytesIO(raw)).convert("RGB")
            image.thumbnail((640, 640))
            _flag_cache[file_id] = image
        except Exception as e:
            logging.warning("[MAP] флаг не загрузился: %s", e)
            return None
    return _flag_cache[file_id]


def _map_label(draw, center, text: str, max_width: float, size: int) -> None:
    from PIL import ImageFont
    here = os.path.dirname(os.path.abspath(__file__))
    paths = (os.path.join(here, "DejaVuSans-Bold.ttf"), "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")
    path = next((p for p in paths if os.path.exists(p)), None)
    if not path:  # без шрифта с кириллицей пишем латиницей
        text = text.lower().translate(_LATIN).title()
    while True:
        font = ImageFont.truetype(path, size) if path else ImageFont.load_default(size=size)
        if size <= 11 or font.getlength(text) <= max_width:
            break
        size -= 1
    draw.text(center, text, font=font, anchor="mm", fill=(255, 255, 255), stroke_width=3, stroke_fill=(10, 20, 40))


def render_map(only_uid: str = None, focus: str = None) -> io.BytesIO:
    """Весь мир, свои земли (only_uid) или один остров с номерами (focus)."""
    world, countries = _world(), _countries()
    mine = countries.get(only_uid) if only_uid else None
    img = (world["ocean"] if mine else world["base"]).copy()
    for c in [mine] if mine else list(countries.values()):
        _paint_country(img, world, c)
    for c in [mine] if mine else list(countries.values()):  # техника у захватываемых земель
        for a in c.get("attacks", []):
            if len(a) > 4 and a[4] and a[0] in world["regions"]:
                x, y = world["regions"][a[0]][2]
                icon = _transport_icon(a[4])
                img.paste(icon, (x - 23, y - 23), icon)
    if not mine:
        _draw_fronts(img, world, countries)
        _draw_routes(img, world, countries)
    draw = _GDraw.Draw(img)
    if not mine and not focus:
        owned = {r for c in countries.values() for r in c["regions"]}
        for key, shape in SHAPES.items():
            if not owned.issuperset(_land_regions(key)):
                _map_label(draw, shape[:2], _land_name(key).upper() if key in BIG else _land_name(key), 260, 32 if key in BIG else 19)
        draw.rounded_rectangle((34, 26, 390, 92), 16, fill=(12, 24, 48), outline=(255, 214, 92), width=4)
        _map_label(draw, (212, 59), "КАРТА МИРА", 330, 36)
        cx, cy = 105, 895  # компас
        draw.ellipse((cx - 52, cy - 52, cx + 52, cy + 52), fill=(12, 24, 48), outline=(255, 214, 92), width=3)
        for dx, dy, color in ((0, -46, (232, 74, 74)), (0, 46, (236, 236, 240)), (46, 0, (236, 236, 240)), (-46, 0, (236, 236, 240))):
            draw.polygon([(cx + dx, cy + dy), (cx - dy // 6, cy + dx // 6), (cx + dy // 6, cy - dx // 6)], fill=color)
        _map_label(draw, (cx, cy - 66), "С", 30, 22)
        draw.rectangle((8, 8, MAP_W - 9, MAP_H - 9), outline=(255, 214, 92), width=4)
    ids = mine["regions"] if mine else _land_regions(focus) if focus else []
    left, top, scale = 0, 0, 1.0
    if ids and focus != "micro":
        boxes = [world["regions"][r][0] for r in ids if r in world["regions"]]
        left, top = max(0, min(b[0] for b in boxes) - 30), max(0, min(b[1] for b in boxes) - 30)
        img = img.crop((left, top, min(MAP_W, max(b[2] for b in boxes) + 30), min(MAP_H, max(b[3] for b in boxes) + 30)))
        scale = min(5.0, 1100 / max(img.size))
        img = img.resize((int(img.width * scale), int(img.height * scale)), _GImage.LANCZOS)
    if focus:
        draw = _GDraw.Draw(img)
        for rid in ids:
            if rid in world["regions"]:
                x, y = world["regions"][rid][2]
                x, y = (x - left) * scale, (y - top) * scale
                radius = 13 if focus == "micro" else 19
                draw.ellipse((x - radius, y - radius, x + radius, y + radius), fill=(12, 24, 48), outline=(255, 214, 92), width=2)
                _map_label(draw, (x, y), rid.split("-")[-1].lstrip("i"), radius * 2, radius)
    out = io.BytesIO()
    img.save(out, format="JPEG", quality=92)
    out.seek(0)
    out.name = "map.jpg"
    return out


def send_map(chat_id: int, uid: int, own_only: bool = False, caption: str = None) -> None:
    c = _countries().get(str(uid))
    try:
        picture = render_map(str(uid) if own_only and c else None)
        if caption is None:
            if own_only and c:
                counts = {}
                for r in c["regions"]:
                    counts[_land_of(r)] = counts.get(_land_of(r), 0) + 1
                caption = "📊 <b>МОИ ТЕРРИТОРИИ</b>\n" + "\n".join(f"{_land_name(k)}: {v}" for k, v in counts.items())
            else:
                caption = f"🌐 <b>КАРТА МИРА</b>\nСтран: {len(_countries())}"
        bot.send_photo(chat_id, picture, caption=caption)
    except Exception:
        logging.exception("[MAP] не удалось отправить карту")


@bot.message_handler(commands=["map"])
def map_command(message):
    if not is_feature_enabled("country", message.from_user.id):
        bot.reply_to(message, COUNTRY_OFF)
        return
    send_map(message.chat.id, message.from_user.id)


# ============ КОМАНДЫ ИЗ АДМИНКИ САЙТА ============
def _web_execute(cmd: dict) -> None:
    kind = cmd.get("type")
    if kind == "give":
        uid = int(cmd["uid"])
        user_coins[uid] = max(0, user_coins.get(uid, 0) + int(cmd.get("coins", 0)))
        user_exp[uid] = max(0, user_exp.get(uid, 0) + int(cmd.get("exp", 0)))
        _save("user_coins.json", {str(k): v for k, v in user_coins.items()})
        _save("user_exp.json", {str(k): v for k, v in user_exp.items()})
    elif kind == "ban":
        blocked_users[int(cmd["uid"])] = {"reason": str(cmd.get("reason", "")), "until": None, "by": None, "time": now_msk().isoformat()}
        save_blocked_users()
    elif kind == "unban":
        blocked_users.pop(int(cmd["uid"]), None)
        save_blocked_users()
    elif kind == "feature" and cmd.get("key") in FEATURE_LABELS:
        features[cmd["key"]] = bool(cmd.get("on"))
        save_features()
    elif kind == "report_close":
        for report in reports:
            if str(report.get("id")) == str(cmd.get("report")):
                report["status"] = "closed"
        save_reports()


def _web_loop() -> None:
    done = set(_load_file("web_done.json", []))
    while True:
        time.sleep(30)
        try:
            found = github_get_file("web_commands.json")
            items = found[0].get("items", []) if found else []
            # старше 15 минут не выполняем, чтобы после перезапуска ничего не повторилось
            fresh = [c for c in items if c.get("id") not in done and time.time() - c.get("ts", 0) < 900]
            for cmd in fresh:
                done.add(cmd["id"])
                try:
                    _web_execute(cmd)
                    logging.info("[WEB] выполнено: %s", cmd.get("type"))
                except Exception:
                    logging.exception("[WEB] команда не выполнена")
            if fresh:
                _save("web_done.json", list(done)[-200:])
        except Exception:
            logging.exception("[WEB] очередь не прочитана")


# ============ УПРАВЛЕНИЕ ИГРОКОМ: НЕДОСТАЮЩИЕ КНОПКИ ============
PLR_EXTRA = ("plr_upg_menu", "plr_upg", "plr_vip_menu", "plr_vipset", "plr_vipdate", "plr_reset_cd",
             "plr_reset_bonus", "plr_set_cd", "plr_set_nick", "plr_fine", "plr_export")


@bot.callback_query_handler(func=lambda c: c.data.split(":")[0] in PLR_EXTRA)
def plr_extra_callback(call):
    uid, chat_id, mid = call.from_user.id, call.message.chat.id, call.message.message_id
    answer = lambda text=None: bot.answer_callback_query(call.id, text, show_alert=bool(text))
    if not is_admin(uid):
        answer()
        return
    parts = call.data.split(":")
    action, target = parts[0], int(parts[1])
    kb = InlineKeyboardMarkup()
    btn = lambda text, data: InlineKeyboardButton(text=text, callback_data=data)
    if action in ("plr_upg_menu", "plr_upg"):
        if action == "plr_upg":
            key = parts[2]
            level = get_upgrade_level(target, key) + int(parts[3])
            user_upgrades.setdefault(target, {})[key] = max(0, min(get_upgrade_max_level(key), level))
            save_upgrades()
        answer()
        for key, branch in upgrade_branches().items():
            kb.row(btn("➖", f"plr_upg:{target}:{key}:-1"),
                   btn(f"{branch['title']}: {get_upgrade_level(target, key)}/{get_upgrade_max_level(key)}", "plr_noop"),
                   btn("➕", f"plr_upg:{target}:{key}:1"))
        kb.add(btn("🔙 Назад", f"plr_view:{target}"))
        safe_edit_text(chat_id, mid, f"⚡ <b>ПРОКАЧКА</b> игрока <code>{target}</code>", kb)
    elif action in ("plr_vip_menu", "plr_vipset"):
        if action == "plr_vipset":
            days = int(parts[2])
            current = user_vip_promos.get(target, {}).get("expires_at")
            user_vip.pop(target, None)
            user_vip_promos.pop(target, None)
            if days == 0:
                user_vip[target] = True
            elif days > 0:
                start = current if current and current > now_msk() else now_msk()
                user_vip_promos[target] = {"expires_at": start + timedelta(days=days)}
            save_vip()
            save_vip_promos()
        answer()
        kb.row(btn("+7 дней", f"plr_vipset:{target}:7"), btn("+30 дней", f"plr_vipset:{target}:30"))
        kb.row(btn("♾ Навсегда", f"plr_vipset:{target}:0"), btn("🚫 Убрать VIP", f"plr_vipset:{target}:-1"))
        kb.add(btn("📅 До даты", f"plr_vipdate:{target}"))
        kb.add(btn("🔙 Назад", f"plr_view:{target}"))
        safe_edit_text(chat_id, mid, f"⭐ <b>VIP</b> игрока <code>{target}</code>\nСейчас: {get_vip_expiry_text(target) if has_active_vip(target) else 'нет'}", kb)
    elif action == "plr_vipdate":
        answer()
        set_state(uid, S.PLAYER_WAITING_VALUE, plr_target=target, plr_field="vip_date")
        bot.send_message(chat_id, "📅 Пришли дату окончания VIP в формате ДД.ММ.ГГГГ. Отмена: /cancel")
    elif action == "plr_reset_cd":
        user_cooldowns.pop(target, None)
        save_user_cooldowns()
        answer("✅ КД сброшен, карту можно получить сразу")
    elif action == "plr_reset_bonus":
        user_bonus.pop(target, None)
        save_bonus()
        answer("✅ Бонус снова доступен")
    elif action == "plr_export":
        answer()
        data = {"id": target, "coins": user_coins.get(target, 0), "exp": user_exp.get(target, 0), "cards": user_cards.get(target, []),
                "upgrades": user_upgrades.get(target, {}), "vip": has_active_vip(target), "winter": winter_player(target)}
        buf = io.BytesIO(json.dumps(data, ensure_ascii=False, indent=2, default=str).encode("utf-8"))
        buf.name = f"player_{target}.json"
        bot.send_document(chat_id, buf)
    else:
        answer()
        set_state(uid, "plr_extra", target=target, field=action)
        prompt = {"plr_set_cd": "Через сколько минут игрок сможет получить карту?", "plr_set_nick": "Новый ник для рейтинга («-» убирает):",
                  "plr_fine": "Сколько монет списать?"}[action]
        bot.send_message(chat_id, prompt + "\nОтмена: /cancel")


@bot.message_handler(func=check_state("plr_extra"))
def plr_extra_value(message):
    uid, raw = message.from_user.id, (message.text or "").strip()
    data = get_state_data(uid)
    target, field = data.get("target"), data.get("field")
    if not is_admin(uid) or not target or not raw or raw.startswith("/"):
        clear_state(uid)
        bot.reply_to(message, "Отменено.")
        return
    if field == "plr_set_nick":
        record = dict(player_names.get(str(target)) or {})
        record["custom"] = "" if raw == "-" else raw[:32]
        player_names[str(target)] = record
        save_player_names()
        done = "✅ Ник обновлён"
    elif not raw.isdigit():
        bot.reply_to(message, "Нужно целое число. Ещё раз или /cancel")
        return
    elif field == "plr_fine":
        user_coins[target] = max(0, user_coins.get(target, 0) - int(raw))
        save_coins()
        done = f"💸 Списано {int(raw):,} монет"
    else:
        cooldown = get_cooldown_for_user(target)
        user_cooldowns[target] = now_msk() - timedelta(seconds=max(0, cooldown - int(raw) * 60))
        save_user_cooldowns()
        done = f"⏱ Следующая карта через {min(int(raw), cooldown // 60)} мин"
    clear_state(uid)
    bot.reply_to(message, done)
    show_player_menu(message.chat.id, target)


class S:
    ADD_CARD_NAME = "add_card_name"
    ADD_CARD_RARITY = "add_card_rarity"
    ADD_CARD_PHOTO = "add_card_photo"

    EDIT_CARD_VALUE = "edit_card_value"

    ADMIN_WAITING_ID = "admin_waiting_id"

    SETTINGS_WAITING_VALUE = "settings_waiting_value"

    ADD_RARITY_NAME = "add_rarity_name"
    ADD_RARITY_EMOJI = "add_rarity_emoji"
    ADD_RARITY_CHANCE = "add_rarity_chance"
    ADD_RARITY_EXP = "add_rarity_exp"
    ADD_RARITY_COINS = "add_rarity_coins"

    VIP_WAITING_USER = "vip_waiting_user"
    VIP_WAITING_DAYS = "vip_waiting_days"

    VIP_REWARD_WAITING_VALUE = "vip_reward_waiting_value"

    PLAYER_WAITING_FIND = "player_waiting_find"
    PLAYER_WAITING_VALUE = "player_waiting_value"
    PLAYER_WAITING_FINE_AMOUNT = "player_waiting_fine_amount"
    PLAYER_WAITING_FINE_REASON = "player_waiting_fine_reason"

    NEW_PROMO_CODE = "new_promo_code"
    NEW_PROMO_COINS = "new_promo_coins"
    NEW_PROMO_EXP = "new_promo_exp"
    NEW_PROMO_VIP_DAYS = "new_promo_vip_days"
    NEW_PROMO_ACTIVATIONS = "new_promo_activations"
    NEW_PROMO_CARDS = "new_promo_cards"
    NEW_PROMO_DATE = "new_promo_date"
    NEW_PROMO_TIME = "new_promo_time"

    PROMO_EDIT_VALUE = "promo_edit_value"

    REPORT_TARGET = "report_target"
    REPORT_REASON = "report_reason"

    NEW_EVENT_NAME = "new_event_name"
    NEW_EVENT_DESC = "new_event_desc"
    NEW_EVENT_HOURS = "new_event_hours"
    NEW_EVENT_BUFFS = "new_event_buffs"

# ============ QR ============

def make_custom_qr(text: str, logo_path: str | None = None,
                   logo_percent: int | None = None,
                   size: int | None = None):
    if not QR_AVAILABLE:
        return None

    qr_cfg = get_qr_settings()
    if logo_path is None:
        logo_path = LOGO_FILE
    if logo_percent is None:
        logo_percent = int(qr_cfg.get("logo_percent", 20))
    if size is None:
        size = int(qr_cfg.get("size", 500))

    try:
        qr = qrcode.QRCode(
            version=None,
            error_correction=qrcode.constants.ERROR_CORRECT_H,
            box_size=int(qr_cfg.get("box_size", 10)),
            border=int(qr_cfg.get("border", 2)),
        )
        qr.add_data(text)
        qr.make(fit=True)

        fill = qr_cfg.get("fill_color", "white")
        back = qr_cfg.get("back_color", "black")
        img_qr = qr.make_image(fill_color=fill, back_color=back).convert("RGB")
        img_qr = img_qr.resize((size, size), Image.LANCZOS)

        if qr_cfg.get("logo_enabled", True) and os.path.exists(logo_path):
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
                    fill=back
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


# ---------- QR-РЕДАКТОР (АДМИН) ----------

QR_COLOR_PRESETS = {
    "white": "⚪ Белый", "black": "⚫ Чёрный", "red": "🔴 Красный",
    "green": "🟢 Зелёный", "blue": "🔵 Синий", "yellow": "🟡 Жёлтый",
    "purple": "🟣 Фиолетовый", "orange": "🟠 Оранжевый",
    "pink": "🌸 Розовый", "cyan": "🩵 Голубой",
}


def _show_qr_menu(chat_id: int, message_id: int = None):
    cfg = get_qr_settings()
    text = (
        f"🎨 <b>QR-РЕДАКТОР</b>\n{THICK_LINE}\n"
        f"🎨 Цвет точек: <b>{cfg['fill_color']}</b>\n"
        f"⬛ Фон: <b>{cfg['back_color']}</b>\n"
        f"📏 Размер: <b>{cfg['size']}</b> px\n"
        f"🔲 Box: <b>{cfg['box_size']}</b>\n"
        f"🔳 Граница: <b>{cfg['border']}</b>\n"
        f"🖼 Логотип: <b>{'ВКЛ' if cfg['logo_enabled'] else 'ВЫКЛ'}</b> "
        f"({cfg['logo_percent']}%)\n"
        f"{THICK_LINE}\n"
        f"<i>Предпросмотр — кнопка ниже.</i>"
    )
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton(text="🎨 Цвет точек", callback_data="adm_qr_fill"))
    markup.add(InlineKeyboardButton(text="⬛ Цвет фона", callback_data="adm_qr_back"))
    markup.add(InlineKeyboardButton(text="📏 Размер", callback_data="adm_qr_size"))
    markup.add(InlineKeyboardButton(text="🔲 Box size", callback_data="adm_qr_box"))
    markup.add(InlineKeyboardButton(text="🔳 Граница", callback_data="adm_qr_border"))
    markup.add(InlineKeyboardButton(text="🖼 Логотип (вкл/выкл)", callback_data="adm_qr_logo_toggle"))
    markup.add(InlineKeyboardButton(text="📐 Размер логотипа", callback_data="adm_qr_logo_pct"))
    markup.add(InlineKeyboardButton(text="👁 Предпросмотр", callback_data="adm_qr_preview"))
    markup.add(InlineKeyboardButton(text="🔄 Сброс к дефолту", callback_data="adm_qr_reset"))
    markup.add(InlineKeyboardButton(text="🔙 Назад", callback_data="adm_settings_menu"))

    if message_id:
        if safe_edit_text(chat_id, message_id, text, markup):
            return
    bot.send_message(chat_id, text, reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data == "adm_qr_menu")
def adm_qr_menu(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id); return
    bot.answer_callback_query(call.id)
    _show_qr_menu(call.message.chat.id, call.message.message_id)


@bot.callback_query_handler(func=lambda call: call.data in ("adm_qr_fill", "adm_qr_back"))
def adm_qr_color(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id); return
    bot.answer_callback_query(call.id)
    mode = "fill" if call.data == "adm_qr_fill" else "back"
    title = "цвет точек" if mode == "fill" else "цвет фона"

    markup = InlineKeyboardMarkup()
    row = []
    for color, label in QR_COLOR_PRESETS.items():
        row.append(InlineKeyboardButton(
            text=label, callback_data=f"adm_qr_set_{mode}:{color}"))
        if len(row) == 2:
            markup.row(*row); row = []
    if row:
        markup.row(*row)
    markup.add(InlineKeyboardButton(text="✏️ Свой цвет (hex)", callback_data=f"adm_qr_custom:{mode}"))
    markup.add(InlineKeyboardButton(text="🔙 Назад", callback_data="adm_qr_menu"))

    safe_edit_text(call.message.chat.id, call.message.message_id,
        f"🎨 Выбери {title}:\n{THICK_LINE}", markup)


@bot.callback_query_handler(func=lambda call: call.data.startswith("adm_qr_set_"))
def adm_qr_set_color(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id); return
    try:
        head, color = call.data.split(":", 1)
        mode = head.rsplit("_", 1)[1]  # "fill" или "back"
    except Exception:
        bot.answer_callback_query(call.id, "❌ Ошибка", show_alert=True); return

    qr = settings.setdefault("qr", {})
    if mode == "fill":
        qr["fill_color"] = color
    else:
        qr["back_color"] = color
    save_settings()
    bot.answer_callback_query(call.id, f"✅ {color}")
    _show_qr_menu(call.message.chat.id, call.message.message_id)


@bot.callback_query_handler(func=lambda call: call.data.startswith("adm_qr_custom:"))
def adm_qr_custom(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id); return
    mode = call.data.split(":", 1)[1]
    bot.answer_callback_query(call.id)
    set_state(call.from_user.id, "adm_qr_custom", mode=mode)
    bot.send_message(call.message.chat.id,
        f"✏️ Введите цвет в формате hex (<code>#FF0000</code>) или название "
        f"(<code>red</code>, <code>gold</code>...) для {'точек' if mode=='fill' else 'фона'}.\n\n"
        f"<i>Отмена: /cancel</i>")


@bot.message_handler(func=check_state("adm_qr_custom"))
def adm_qr_custom_handler(message):
    if not is_admin(message.from_user.id):
        clear_state(message.from_user.id); return
    if (message.text or "").strip().lower() == "/cancel":
        clear_state(message.from_user.id); bot.reply_to(message, "❌ Отменено"); return
    val = (message.text or "").strip()
    if not val:
        bot.reply_to(message, "❌ Введите цвет."); return

    data = get_state_data(message.from_user.id)
    mode = data.get("mode", "fill")
    clear_state(message.from_user.id)

    qr = settings.setdefault("qr", {})
    if mode == "fill":
        qr["fill_color"] = val
    else:
        qr["back_color"] = val
    save_settings()
    bot.reply_to(message, f"✅ Цвет установлен: <b>{escape_html(val)}</b>")


@bot.callback_query_handler(func=lambda call: call.data in
    ("adm_qr_size", "adm_qr_box", "adm_qr_border", "adm_qr_logo_pct"))
def adm_qr_number(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id); return
    bot.answer_callback_query(call.id)
    prompts = {
        "adm_qr_size":     ("size", "📏 Введите размер QR в px (100–2000):", "100–2000"),
        "adm_qr_box":      ("box_size", "🔲 Введите box_size (1–50):", "1–50"),
        "adm_qr_border":   ("border", "🔳 Введите border (0–10):", "0–10"),
        "adm_qr_logo_pct": ("logo_percent", "📐 Введите размер логотипа в % от QR (10–40):", "10–40"),
    }
    key, prompt, hint = prompts[call.data]
    set_state(call.from_user.id, "adm_qr_number", key=key)
    bot.send_message(call.message.chat.id,
        f"{prompt}\n\n<i>Отмена: /cancel</i>")


@bot.message_handler(func=check_state("adm_qr_number"))
def adm_qr_number_handler(message):
    if not is_admin(message.from_user.id):
        clear_state(message.from_user.id); return
    if (message.text or "").strip().lower() == "/cancel":
        clear_state(message.from_user.id); bot.reply_to(message, "❌ Отменено"); return
    try:
        val = int((message.text or "").strip())
    except Exception:
        bot.reply_to(message, "❌ Введите целое число."); return

    data = get_state_data(message.from_user.id)
    key = data.get("key")
    clear_state(message.from_user.id)

    ranges = {"size": (100, 2000), "box_size": (1, 50), "border": (0, 10), "logo_percent": (10, 40)}
    lo, hi = ranges.get(key, (0, 9999))
    if not (lo <= val <= hi):
        bot.reply_to(message, f"❌ Диапазон: {lo}–{hi}"); return

    qr = settings.setdefault("qr", {})
    qr[key] = val
    save_settings()
    bot.reply_to(message, f"✅ <b>{key}</b> = {val}")


@bot.callback_query_handler(func=lambda call: call.data == "adm_qr_logo_toggle")
def adm_qr_logo_toggle(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id); return
    qr = settings.setdefault("qr", {})
    qr["logo_enabled"] = not qr.get("logo_enabled", True)
    save_settings()
    bot.answer_callback_query(call.id,
        "✅ Логотип ВКЛ" if qr["logo_enabled"] else "✅ Логотип ВЫКЛ")
    _show_qr_menu(call.message.chat.id, call.message.message_id)


@bot.callback_query_handler(func=lambda call: call.data == "adm_qr_preview")
def adm_qr_preview(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id); return
    bot.answer_callback_query(call.id, "Генерирую...")
    buf = make_custom_qr(f"https://t.me/{bot_username or 'preview'}")
    if not buf:
        bot.send_message(call.message.chat.id,
            "❌ Не удалось сгенерировать QR. Проверь qrcode/pillow.")
        return
    bot.send_photo(call.message.chat.id, buf,
        caption=f"👁 <b>Предпросмотр QR</b>\n{THICK_LINE}\n"
                f"🎨 {get_qr_settings()['fill_color']} на {get_qr_settings()['back_color']}")


@bot.callback_query_handler(func=lambda call: call.data == "adm_qr_reset")
def adm_qr_reset(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id); return
    settings["qr"] = json.loads(json.dumps(DEFAULT_SETTINGS["qr"]))
    save_settings()
    bot.answer_callback_query(call.id, "✅ Сброшено")
    _show_qr_menu(call.message.chat.id, call.message.message_id)
    
    
# ============ РАБОТА С КАРТАМИ ============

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

    rare_mult = 1.0
    for evt in get_active_events():
        rare_mult *= float(evt.get("buffs", {}).get("rare_chance_mult", 1.0))

    if rare_mult > 1.0:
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
        until = d.get("available_until")
        if until:
            try:
                if now > parse_dt(until):
                    continue
            except Exception:
                pass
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

# ============ ЗИМНЕЕ СОБЫТИЕ CBYT ============

def _winter_defaults() -> dict:
    return {
        "players": {},
        "boss": None,
        "next_boss_at": (now_msk() + timedelta(minutes=30)).timestamp(),
        "settings": {
            # Все зимние механики выключены до ручного запуска администратором.
            "event_enabled": False,
            "boss_enabled": False, "pumpkin_enabled": False, "snowballs_enabled": False,
            "mandarins_enabled": False, "tree_enabled": False,
            "upgrades_enabled": False,
            "snowball_rating": False, "mandarin_rating": False,
        },
        "prices": {
            # Урон x2 на каждом следующем уровне; цены в мандаринках.
            "damage": [10000, 25000, 60000, 120000, 250000, 500000, 1000000, 2000000, 4000000],
            # Уровни множителя мандаринок x2 и x4; цены в снежках.
            "mandarin": [25000, 100000],
            "tree": [5000, 15000, 40000, 100000],
        },
        "multipliers": {"tree": [1.00, 1.05, 1.10, 1.15, 1.20], "mandarin": [1, 2, 4]},
        "tree_images": {}, "boss_photo": None,
        "texts": {},
    }


def save_winter() -> None:
    _save(WINTER_FILE, winter_data)
    refresh_leaderboard_names()


def winter_enabled(key: str) -> bool:
    settings = winter_data.get("settings", {})
    # Для фоновых задач и выдачи наград действует реальное состояние тумблеров.
    if key != "event_enabled" and not bool(settings.get("event_enabled", False)):
        return False
    return bool(settings.get(key, False))


def winter_enabled_for(key: str, user_id: int) -> bool:
    """Администраторы могут вручную тестировать механику при выключенном тумблере."""
    return is_admin(int(user_id)) or winter_enabled(key)


def winter_player(user_id: int) -> dict:
    players = winter_data.setdefault("players", {})
    key = str(int(user_id))
    if key not in players:
        players[key] = {"snowballs": 0, "mandarins": 0, "damage_level": 0,
                        "mandarin_level": 0, "tree_level": 1, "last_throw": 0}
    data = players[key]
    data.setdefault("snowballs", 0); data.setdefault("mandarins", 0)
    data.setdefault("damage_level", 0); data.setdefault("mandarin_level", 0)
    data.setdefault("tree_level", 1); data.setdefault("last_throw", 0)
    return data


def winter_tree_mult(player: dict, force: bool = False) -> float:
    if not force and not winter_enabled("tree_enabled"):
        return 1.0
    values = winter_data.get("multipliers", {}).get("tree", [1.00, 1.05, 1.10, 1.15, 1.20])
    level = max(1, min(_wmax("tree"), int(player.get("tree_level", 1))))
    try: return max(0.01, float(values[min(level, len(values)) - 1]))
    except Exception: return 1.0 + 0.05 * (level - 1)


def winter_damage(player: dict) -> int:
    return 10 * (2 ** max(0, min(_wmax("damage"), 40, int(player.get("damage_level", 0)))))


def winter_mandarin_mult(player: dict) -> float:
    values = winter_data.get("multipliers", {}).get("mandarin", [1, 2, 4])
    level = max(0, min(_wmax("mandarin"), int(player.get("mandarin_level", 0))))
    try: return max(0.01, float(values[min(level, len(values) - 1)]))
    except Exception: return float(2 ** level)


def winter_broadcast(text: str, photo: str = None, reply_markup=None) -> None:
    for cid in list(chat_activity.keys()):
        try:
            chat_id = int(cid)
            if photo:
                bot.send_photo(chat_id, photo, caption=text, parse_mode="HTML", reply_markup=reply_markup)
            else:
                bot.send_message(chat_id, text, parse_mode="HTML", reply_markup=reply_markup)
        except Exception as exc:
            logging.debug("[WINTER] Не удалось отправить объявление в %s: %s", cid, exc)


def winter_boss_markup():
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton(text=get_button("winter_throw"), callback_data="winter_throw"))
    return markup


def winter_start_boss(manual: bool = False) -> bool:
    if not winter_enabled("pumpkin_enabled"):
        return False
    if winter_data.get("boss"):
        return False
    now = now_msk()
    winter_data["boss"] = {"hp": 250000, "max_hp": 250000,
                            "ends_at": (now + timedelta(minutes=3)).timestamp(),
                            "damage": {}, "throws": {}, "name": "🎃 Снежная тыква"}
    # Следующий автоматический запуск — через 30 минут от текущего старта.
    # Ручной запуск администратора также сбрасывает этот таймер.
    winter_data["next_boss_at"] = (now + timedelta(minutes=30)).timestamp()
    save_winter()
    text = get_text("winter_pumpkin_announce")
    winter_broadcast(text, winter_data.get("pumpkin_photo"), winter_boss_markup())
    return True


def winter_finish_boss() -> None:
    boss = winter_data.get("boss")
    if not boss:
        return
    # Дерево усиливает суммарную награду снежками за все броски в этом бою.
    snowball_rewards = {}
    for uid_key, count in boss.get("throws", {}).items():
        player = winter_player(int(uid_key))
        base_count = int(count)
        bonus = max(0, int(base_count * winter_tree_mult(player)) - base_count) if winter_enabled("snowballs_enabled") else 0
        snowball_rewards[str(uid_key)] = base_count + bonus
        if bonus:
            player["snowballs"] = int(player.get("snowballs", 0)) + bonus
    ranking = sorted(((int(uid), int(dmg)) for uid, dmg in boss.get("damage", {}).items()),
                     key=lambda x: x[1], reverse=True)
    rewards = [1000, 750, 500, 350, 200]
    lines = [get_text("winter_boss_defeated"), ""]
    if ranking:
        for place, (uid, dmg) in enumerate(ranking[:5], 1):
            player = winter_player(uid)
            base = rewards[place - 1]
            mult = winter_mandarin_mult(player) if winter_enabled("mandarins_enabled") else 1
            amount = int(base * mult * winter_tree_mult(player))
            if winter_enabled("mandarins_enabled"):
                player["mandarins"] = int(player.get("mandarins", 0)) + amount
            try:
                chat_member = bot.get_chat(uid)
                name = escape_html(getattr(chat_member, "first_name", None) or str(uid))
            except Exception:
                name = f"Игрок {uid}"
            snow_earned = int(snowball_rewards.get(str(uid), boss.get("throws", {}).get(str(uid), 0)))
            lines.append(get_text("winter_boss_result_line").format(
                place=place, name=name,
                damage=f"{dmg:,}".replace(",", " "),
                amount=f"{amount:,}".replace(",", " "),
                snowballs=f"{snow_earned:,}".replace(",", " "),
            ))
            try:
                bot.send_message(uid, get_text("winter_boss_personal_reward").format(
                    place=place, amount=f"{amount:,}".replace(",", " "),
                    snowballs=f"{snow_earned:,}".replace(",", " ")))
            except Exception:
                pass
    else:
        lines.append(get_text("winter_boss_no_attackers"))
    winter_data["boss"] = None
    save_winter()
    winter_broadcast("\n".join(lines))


def winter_loop() -> None:
    while True:
        try:
            time.sleep(2)
            if not winter_enabled("pumpkin_enabled"):
                if winter_data.get("boss"):
                    winter_data["boss"] = None
                    save_winter()
                continue
            boss = winter_data.get("boss")
            now_ts = now_msk().timestamp()
            if boss and now_ts >= float(boss.get("ends_at", 0)):
                winter_finish_boss()
            elif not boss and now_ts >= float(winter_data.get("next_boss_at", now_ts + 1800)):
                winter_start_boss()
        except Exception:
            logging.exception("[WINTER] Ошибка фонового цикла")
            time.sleep(5)


def winter_profile_text(user_id: int) -> str:
    player = winter_player(user_id)
    damage_lvl = int(player.get("damage_level", 0))
    mand_lvl = int(player.get("mandarin_level", 0))
    tree_lvl = int(player.get("tree_level", 1))
    boss = winter_data.get("boss")
    boss_line = (f"👑 Босс: <b>{int(boss.get('hp', 0)):,}</b> HP".replace(",", " ") if boss else get_text("winter_boss_inactive"))
    body = get_text("winter_profile_body").format(
        snowballs=f"{int(player.get('snowballs', 0)):,}".replace(",", " "),
        mandarins=f"{int(player.get('mandarins', 0)):,}".replace(",", " "),
        damage=f"{winter_damage(player):,}".replace(",", " "),
        damage_level=damage_lvl + 1,
        mandarin_mult=winter_mandarin_mult(player),
        mandarin_level=mand_lvl + 1,
        tree_level=tree_lvl,
        tree_mult=f"{winter_tree_mult(player):.2f}",
        boss_line=boss_line,
    )
    return get_text("winter_profile_header") + "\n" + THICK_LINE + "\n" + body


@bot.message_handler(commands=["winter", "зима"])
def winter_command(message):
    if not is_feature_enabled("winter", message.from_user.id):
        return
    if not winter_enabled_for("event_enabled", message.from_user.id):
        bot.reply_to(message, get_text("winter_event_disabled"))
        return
    bot.reply_to(message, winter_profile_text(message.from_user.id))


def winter_throw(user_id: int, chat_id: int, call_id: str = None):
    if not winter_enabled_for("pumpkin_enabled", user_id):
        if call_id: bot.answer_callback_query(call_id, get_text("winter_boss_disabled"), show_alert=True)
        return
    if not winter_enabled_for("snowballs_enabled", user_id):
        if call_id: bot.answer_callback_query(call_id, get_text("winter_snow_currency_disabled"), show_alert=True)
        return
    boss = winter_data.get("boss")
    now_ts = now_msk().timestamp()
    if not boss or now_ts >= float(boss.get("ends_at", 0)):
        if call_id: bot.answer_callback_query(call_id, get_text("winter_boss_gone"), show_alert=True)
        else: bot.send_message(chat_id, get_text("winter_boss_inactive_short"))
        return
    player = winter_player(user_id)
    last = float(player.get("last_throw", 0))
    if now_ts - last < 3:
        wait = max(1, int(3 - (now_ts - last)))
        if call_id: bot.answer_callback_query(call_id, get_text("winter_throw_wait").format(wait=wait), show_alert=True)
        else: bot.send_message(chat_id, get_text("winter_throw_wait").format(wait=wait))
        return
    dmg = min(winter_damage(player), int(boss.get("hp", 0)))
    if dmg <= 0:
        if call_id: bot.answer_callback_query(call_id, get_text("winter_boss_already_defeated"), show_alert=True)
        return
    player["last_throw"] = now_ts
    boss["hp"] = max(0, int(boss.get("hp", 0)) - dmg)
    uid_key = str(user_id)
    boss.setdefault("damage", {})[uid_key] = int(boss.setdefault("damage", {}).get(uid_key, 0)) + dmg
    # Каждый бросок даёт ровно 1 снежок валюты. Бонус ёлки начисляется
    # дополнительно по сумме бросков при завершении босса.
    snow_reward = 1
    player["snowballs"] = int(player.get("snowballs", 0)) + snow_reward
    boss.setdefault("throws", {})[uid_key] = int(boss.setdefault("throws", {}).get(uid_key, 0)) + 1
    save_winter()
    if call_id: bot.answer_callback_query(call_id, f"❄️ Урон: {dmg} · +{snow_reward} снежок")
    else: bot.send_message(chat_id, get_text("winter_throw_success").format(damage=dmg, amount=snow_reward))
    if int(boss.get("hp", 0)) <= 0:
        winter_finish_boss()


@bot.message_handler(commands=["throw", "snowball"])
def winter_throw_command(message):
    winter_throw(message.from_user.id, message.chat.id)


@bot.callback_query_handler(func=lambda call: call.data == "winter_throw")
def winter_throw_callback(call):
    winter_throw(call.from_user.id, call.message.chat.id, call.id)


@bot.message_handler(commands=["winterupgrade", "winterup"])
def winter_upgrade_command(message):
    uid = message.from_user.id
    player = winter_player(uid)
    if not winter_enabled_for("upgrades_enabled", uid):
        bot.reply_to(message, get_text("winter_upgrades_disabled")); return
    markup = InlineKeyboardMarkup()
    if winter_enabled_for("mandarins_enabled", uid) and int(player.get("damage_level", 0)) < _wmax("damage"):
        idx = int(player["damage_level"])
        cost = winter_data.get("prices", {}).get("damage", _winter_defaults()["prices"]["damage"])[idx]
        markup.add(InlineKeyboardButton(text=get_button("winter_damage_upgrade", price=f"{cost:,}".replace(",", " ")), callback_data=f"winter_up_damage:{uid}"))
    if winter_enabled_for("snowballs_enabled", uid) and int(player.get("mandarin_level", 0)) < _wmax("mandarin"):
        idx = int(player["mandarin_level"])
        cost = winter_data.get("prices", {}).get("mandarin", [25000,100000])[idx]
        markup.add(InlineKeyboardButton(text=get_button("winter_mandarin_upgrade", multiplier=winter_mandarin_mult({"mandarin_level": idx + 1}), price=f"{cost:,}".replace(",", " ")), callback_data=f"winter_up_mandarin:{uid}"))
    markup.add(InlineKeyboardButton(text=get_button("winter_refresh"), callback_data=f"winter_up_refresh:{uid}"))
    bot.reply_to(message, winter_profile_text(uid) + "\n\n" + get_text("winter_upgrade_prompt"), reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data.startswith(("winter_up_damage", "winter_up_mandarin", "winter_up_refresh")))
def winter_upgrade_callback(call):
    try:
        action, owner_raw = call.data.rsplit(":", 1)
        owner_id = int(owner_raw)
    except Exception:
        bot.answer_callback_query(call.id, "❌ Ошибка", show_alert=True); return
    if call.from_user.id != owner_id:
        bot.answer_callback_query(call.id, get_text("wrong_user"), show_alert=True); return
    uid = owner_id
    player = winter_player(uid)
    if action == "winter_up_refresh":
        bot.answer_callback_query(call.id)
        markup = InlineKeyboardMarkup()
        if winter_enabled_for("mandarins_enabled", uid) and int(player.get("damage_level", 0)) < _wmax("damage"):
            idx = int(player.get("damage_level", 0)); cost = winter_data.get("prices", {}).get("damage", _winter_defaults()["prices"]["damage"])[idx]
            markup.add(InlineKeyboardButton(text=get_button("winter_damage_upgrade", price=f"{cost:,}".replace(",", " ")), callback_data=f"winter_up_damage:{uid}"))
        if winter_enabled_for("snowballs_enabled", uid) and int(player.get("mandarin_level", 0)) < _wmax("mandarin"):
            idx = int(player.get("mandarin_level", 0)); cost = winter_data.get("prices", {}).get("mandarin", _winter_defaults()["prices"]["mandarin"])[idx]
            markup.add(InlineKeyboardButton(text=get_button("winter_mandarin_upgrade", multiplier=winter_mandarin_mult({"mandarin_level": idx + 1}), price=f"{cost:,}".replace(",", " ")), callback_data=f"winter_up_mandarin:{uid}"))
        markup.add(InlineKeyboardButton(text=get_button("winter_refresh"), callback_data=f"winter_up_refresh:{uid}"))
        try: bot.edit_message_text(winter_profile_text(uid) + "\n\n" + get_text("winter_upgrade_prompt"), call.message.chat.id, call.message.message_id, parse_mode="HTML", reply_markup=markup)
        except Exception: pass
        return
    if not winter_enabled_for("upgrades_enabled", uid):
        bot.answer_callback_query(call.id, get_text("winter_upgrades_disabled"), show_alert=True); return
    if action == "winter_up_damage":
        level = int(player.get("damage_level", 0)); costs = winter_data.get("prices", {}).get("damage", _winter_defaults()["prices"]["damage"])
        if level >= _wmax("damage"): bot.answer_callback_query(call.id, get_text("winter_upgrade_max"), show_alert=True); return
        cost = int(costs[level]); currency = "mandarins"
    else:
        level = int(player.get("mandarin_level", 0)); costs = winter_data.get("prices", {}).get("mandarin", [25000,100000])
        if level >= _wmax("mandarin"): bot.answer_callback_query(call.id, get_text("winter_upgrade_max"), show_alert=True); return
        cost = int(costs[level]); currency = "snowballs"
    required_currency = "mandarins_enabled" if currency == "mandarins" else "snowballs_enabled"
    if not winter_enabled_for(required_currency, uid):
        bot.answer_callback_query(call.id, get_text("winter_currency_disabled"), show_alert=True); return
    if int(player.get(currency, 0)) < cost:
        bot.answer_callback_query(call.id, get_text("winter_not_enough_currency"), show_alert=True); return
    player[currency] = int(player[currency]) - cost
    if currency == "mandarins": player["damage_level"] = level + 1
    else: player["mandarin_level"] = level + 1
    save_winter(); bot.answer_callback_query(call.id, get_text("winter_upgrade_bought_alert"))
    try: bot.edit_message_text(winter_profile_text(uid) + "\n\n" + get_text("winter_upgrade_purchased"), call.message.chat.id, call.message.message_id, parse_mode="HTML")
    except Exception: pass


@bot.message_handler(commands=["tree"])
def winter_tree_command(message):
    uid = message.from_user.id; player = winter_player(uid)
    if not winter_enabled_for("tree_enabled", uid):
        bot.reply_to(message, get_text("winter_tree_disabled")); return
    lvl = int(player.get("tree_level", 1)); markup = InlineKeyboardMarkup()
    if lvl < _wmax("tree"):
        costs = winter_data.get("prices", {}).get("tree", [5000,15000,40000,100000])
        markup.add(InlineKeyboardButton(text=get_button("winter_tree_upgrade", level=lvl+1, price=f"{costs[lvl-1]:,}".replace(",", " ")), callback_data=f"winter_tree_upgrade:{uid}"))
    caption = get_text("winter_tree_caption").format(level=lvl, multiplier=winter_tree_mult(player, force=is_admin(uid)))
    photo = winter_data.get("tree_images", {}).get(str(min(lvl, 5)))
    if photo:
        bot.send_photo(message.chat.id, photo, caption=caption, parse_mode="HTML", reply_markup=markup, reply_to_message_id=message.message_id)
    else:
        bot.reply_to(message, caption, reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data.startswith("winter_tree_upgrade"))
def winter_tree_upgrade(call):
    try: owner_id = int(call.data.split(":", 1)[1])
    except Exception:
        bot.answer_callback_query(call.id, "❌ Ошибка", show_alert=True); return
    if call.from_user.id != owner_id:
        bot.answer_callback_query(call.id, get_text("wrong_user"), show_alert=True); return
    player = winter_player(owner_id); lvl = int(player.get("tree_level", 1))
    if not winter_enabled_for("tree_enabled", owner_id) or lvl >= _wmax("tree"):
        bot.answer_callback_query(call.id, get_text("winter_tree_upgrade_unavailable"), show_alert=True); return
    costs = winter_data.get("prices", {}).get("tree", [5000,15000,40000,100000]); cost = int(costs[lvl-1])
    if not winter_enabled_for("mandarins_enabled", owner_id) or int(player.get("mandarins", 0)) < cost:
        bot.answer_callback_query(call.id, get_text("winter_tree_not_enough"), show_alert=True); return
    player["mandarins"] = int(player["mandarins"]) - cost; player["tree_level"] = lvl + 1
    save_winter(); bot.answer_callback_query(call.id, get_text("winter_tree_upgrade_success"))
    try: bot.edit_message_text(get_text("winter_tree_upgraded").format(level=lvl+1, multiplier=winter_tree_mult(player, force=is_admin(owner_id))), call.message.chat.id, call.message.message_id, parse_mode="HTML")
    except Exception: pass


@bot.callback_query_handler(func=lambda call: call.data == "adm_winter_menu")
def adm_winter_menu(call):
    if not is_admin(call.from_user.id): bot.answer_callback_query(call.id); return
    bot.answer_callback_query(call.id)
    st = winter_data.setdefault("settings", _winter_defaults()["settings"].copy())
    labels = [("event_enabled","❄️ Все зимние механики"),("snowballs_enabled","☃️ Валюта снежков"),("mandarins_enabled","🍊 Валюта мандаринок"),("pumpkin_enabled","🎃 Снежная тыква"),("upgrades_enabled","⚒ Зимний апгрейд"),("snowball_rating","🏆 Рейтинг снежков"),("mandarin_rating","🏆 Рейтинг мандаринок"),("tree_enabled","🎄 Ёлка")]
    markup = InlineKeyboardMarkup()
    for key,label in labels:
        markup.add(InlineKeyboardButton(text=("✅ " if st.get(key,True) else "❌ ")+label, callback_data="adm_winter_toggle:"+key))
    markup.add(InlineKeyboardButton(text="🚀 Запустить босса сейчас", callback_data="adm_winter_start_boss"))
    markup.add(InlineKeyboardButton(text="💰 Цены зимних улучшений", callback_data="adm_winter_prices"))
    markup.add(InlineKeyboardButton(text="✖️ Множители ёлки и мандаринок", callback_data="adm_winter_multipliers"))
    markup.add(InlineKeyboardButton(text="🖼 Фото тыквы", callback_data="adm_winter_photo:boss"))
    markup.add(InlineKeyboardButton(text="🎄 Фото уровней ёлки", callback_data="adm_winter_tree_photos"))
    markup.add(InlineKeyboardButton(text="🔙 Назад", callback_data="adm_features"))
    text = get_text("winter_mechanics_header")
    safe_edit_text(call.message.chat.id, call.message.message_id, text, markup)


@bot.callback_query_handler(func=lambda call: call.data == "adm_winter_start_boss")
def adm_winter_start_boss(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    if not winter_enabled("pumpkin_enabled"):
        bot.answer_callback_query(
            call.id,
            "Сначала включите зимнее событие и механику босса.",
            show_alert=True,
        )
        return
    if winter_data.get("boss"):
        bot.answer_callback_query(call.id, "Босс уже находится на арене.", show_alert=True)
        return
    if winter_start_boss(manual=True):
        bot.answer_callback_query(call.id, "Босс запущен! Следующий запуск — через 30 минут.")
    else:
        bot.answer_callback_query(call.id, "Не удалось запустить босса.", show_alert=True)


@bot.callback_query_handler(func=lambda call: call.data == "adm_winter_prices")
def adm_winter_prices(call):
    if not is_admin(call.from_user.id): bot.answer_callback_query(call.id); return
    bot.answer_callback_query(call.id)
    markup = InlineKeyboardMarkup()
    for group, label in (("damage", "Урон снежка"), ("mandarin", "Множитель мандаринок"), ("tree", "Ёлка")):
        values = winter_data.get("prices", {}).get(group, _winter_defaults()["prices"][group])
        for idx, value in enumerate(values):
            markup.add(InlineKeyboardButton(text=f"{label} · уровень {idx+2}: {int(value):,}".replace(",", " "), callback_data=f"adm_wprice:{group}:{idx}"))
    markup.add(InlineKeyboardButton(text="🔙 Назад", callback_data="adm_winter_menu"))
    safe_edit_text(call.message.chat.id, call.message.message_id, "💰 <b>ЦЕНЫ ЗИМНИХ УЛУЧШЕНИЙ</b>\nВыберите цену для изменения:", markup)


@bot.callback_query_handler(func=lambda call: call.data.startswith("adm_wprice:"))
def adm_wprice_start(call):
    if not is_admin(call.from_user.id): bot.answer_callback_query(call.id); return
    try: _, group, idx = call.data.split(":"); idx = int(idx)
    except Exception: bot.answer_callback_query(call.id, "Ошибка", show_alert=True); return
    values = winter_data.get("prices", {}).get(group, [])
    if group not in ("damage", "mandarin", "tree") or idx < 0 or idx >= len(values):
        bot.answer_callback_query(call.id, "Цена не найдена", show_alert=True); return
    bot.answer_callback_query(call.id)
    set_state(call.from_user.id, "adm_wprice", group=group, index=idx)
    bot.send_message(call.message.chat.id, f"Введите новую цену (целое число от 0 до 1 000 000 000). Сейчас: <b>{values[idx]}</b>\nОтмена: /cancel")


@bot.message_handler(func=check_state("adm_wprice"))
def adm_wprice_receive(message):
    uid = message.from_user.id
    if not is_admin(uid): clear_state(uid); return
    raw = (message.text or "").strip()
    if raw.lower() == "/cancel": clear_state(uid); bot.reply_to(message, "Отменено."); return
    try: value = int(raw); assert 0 <= value <= 1_000_000_000
    except Exception: bot.reply_to(message, "Введите целое число от 0 до 1 000 000 000."); return
    st = get_state_data(uid); group = st.get("group"); idx = int(st.get("index", -1))
    values = winter_data.setdefault("prices", {}).setdefault(group, list(_winter_defaults()["prices"].get(group, [])))
    if idx < 0 or idx >= len(values): clear_state(uid); bot.reply_to(message, "Уровень не найден."); return
    values[idx] = value; save_winter(); clear_state(uid)
    bot.reply_to(message, "✅ Цена сохранена.")


@bot.callback_query_handler(func=lambda call: call.data == "adm_winter_multipliers")
def adm_winter_multipliers(call):
    if not is_admin(call.from_user.id): bot.answer_callback_query(call.id); return
    bot.answer_callback_query(call.id)
    markup = InlineKeyboardMarkup()
    for group, label in (("tree", "Ёлка"), ("mandarin", "Мандаринки")):
        values = winter_data.get("multipliers", {}).get(group, _winter_defaults()["multipliers"][group])
        for idx, value in enumerate(values):
            markup.add(InlineKeyboardButton(text=f"{label} · уровень {idx+1}: x{value}", callback_data=f"adm_wmult:{group}:{idx}"))
    markup.add(InlineKeyboardButton(text="🔙 Назад", callback_data="adm_winter_menu"))
    safe_edit_text(call.message.chat.id, call.message.message_id, "✖️ <b>МНОЖИТЕЛИ ЗИМНЕГО СОБЫТИЯ</b>\nВыберите множитель для изменения:", markup)


@bot.callback_query_handler(func=lambda call: call.data.startswith("adm_wmult:"))
def adm_wmult_start(call):
    if not is_admin(call.from_user.id): bot.answer_callback_query(call.id); return
    try: _, group, idx = call.data.split(":"); idx = int(idx)
    except Exception: bot.answer_callback_query(call.id, "Ошибка", show_alert=True); return
    vals = winter_data.get("multipliers", {}).get(group, [])
    if group not in ("tree", "mandarin") or idx < 0 or idx >= len(vals): bot.answer_callback_query(call.id, "Множитель не найден", show_alert=True); return
    bot.answer_callback_query(call.id)
    set_state(call.from_user.id, "adm_wmult", group=group, index=idx)
    bot.send_message(call.message.chat.id, f"Введите новый множитель (число больше 0). Сейчас: <b>{vals[idx]}</b>\nОтмена: /cancel")


@bot.message_handler(func=check_state("adm_wmult"))
def adm_wmult_receive(message):
    uid = message.from_user.id
    if not is_admin(uid): clear_state(uid); return
    raw = (message.text or "").strip()
    if raw.lower() == "/cancel": clear_state(uid); bot.reply_to(message, "Отменено."); return
    try: value = float(raw.replace(",", ".")); assert 0 < value <= 1000
    except Exception: bot.reply_to(message, "Введите число больше 0 и не больше 1000."); return
    st = get_state_data(uid); group = st.get("group"); idx = int(st.get("index", -1))
    vals = winter_data.setdefault("multipliers", {}).setdefault(group, list(_winter_defaults()["multipliers"].get(group, [])))
    if idx < 0 or idx >= len(vals): clear_state(uid); bot.reply_to(message, "Уровень не найден."); return
    vals[idx] = value; save_winter(); clear_state(uid)
    bot.reply_to(message, "✅ Множитель сохранён.")


@bot.callback_query_handler(func=lambda call: call.data == "adm_winter_tree_photos")
def adm_winter_tree_photos(call):
    if not is_admin(call.from_user.id): bot.answer_callback_query(call.id); return
    bot.answer_callback_query(call.id)
    markup = InlineKeyboardMarkup()
    for level in range(1, 6):
        exists = bool(winter_data.get("tree_images", {}).get(str(level)))
        markup.add(InlineKeyboardButton(text=f"{'✅' if exists else '➕'} Уровень {level}", callback_data=f"adm_winter_photo:tree:{level}"))
    markup.add(InlineKeyboardButton(text="🔙 Назад", callback_data="adm_winter_menu"))
    safe_edit_text(call.message.chat.id, call.message.message_id, get_text("winter_tree_photo_menu"), markup)


@bot.callback_query_handler(func=lambda call: call.data.startswith("adm_winter_photo:"))
def adm_winter_photo_start(call):
    if not is_admin(call.from_user.id): bot.answer_callback_query(call.id); return
    parts = call.data.split(":")
    if len(parts) == 2 and parts[1] == "boss":
        set_state(call.from_user.id, "adm_winter_photo", target="boss")
        prompt = get_text("winter_boss_photo_prompt")
    elif len(parts) == 3 and parts[1] == "tree" and parts[2].isdigit() and 1 <= int(parts[2]) <= 5:
        set_state(call.from_user.id, "adm_winter_photo", target="tree", level=int(parts[2]))
        prompt = get_text("winter_tree_photo_prompt").format(level=parts[2])
    else:
        bot.answer_callback_query(call.id, get_text("winter_photo_unknown_setting"), show_alert=True); return
    bot.answer_callback_query(call.id)
    bot.send_message(call.message.chat.id, prompt)


@bot.message_handler(content_types=['photo'], func=check_state("adm_winter_photo"))
def adm_winter_photo_receive(message):
    uid = message.from_user.id
    if not is_admin(uid): clear_state(uid); return
    state = user_states.get(uid, {})
    target = state.get("target")
    if not message.photo:
        bot.reply_to(message, get_text("winter_photo_read_error")); return
    file_id = message.photo[-1].file_id
    if target == "boss":
        winter_data["pumpkin_photo"] = file_id
        done = get_text("winter_photo_saved_boss")
    elif target == "tree":
        level = int(state.get("level", 1))
        winter_data.setdefault("tree_images", {})[str(level)] = file_id
        done = get_text("winter_photo_saved_tree").format(level=level)
    else:
        bot.reply_to(message, get_text("winter_photo_unknown_type")); clear_state(uid); return
    save_winter(); clear_state(uid)
    bot.reply_to(message, "✅ " + done)


@bot.message_handler(func=check_state("adm_winter_photo"))
def adm_winter_photo_cancel_or_retry(message):
    if (message.text or "").strip().lower() == "/cancel":
        clear_state(message.from_user.id); bot.reply_to(message, get_text("winter_photo_cancelled"))
    else:
        bot.reply_to(message, get_text("winter_photo_retry"))


@bot.callback_query_handler(func=lambda call: call.data.startswith("adm_winter_toggle:"))
def adm_winter_toggle(call):
    if not is_admin(call.from_user.id): bot.answer_callback_query(call.id); return
    key = call.data.split(":",1)[1]
    if key not in _winter_defaults()["settings"]:
        bot.answer_callback_query(call.id,"Неизвестная настройка",show_alert=True); return
    st = winter_data.setdefault("settings", _winter_defaults()["settings"].copy())
    st[key] = not bool(st.get(key, False))
    if key == "event_enabled" and not st[key]:
        # При выключении главного переключателя текущий босс сразу прекращается.
        winter_data["boss"] = None
    save_winter()
    bot.answer_callback_query(call.id, get_text("winter_enabled_alert") if key == "event_enabled" and st[key] else get_text("winter_settings_updated"))
    # Перерисовываем меню
    class _Call: pass
    adm_winter_menu(call)


# ============ ИВЕНТЫ ============

WINTER_EVENT_ID = "cbg_winter_season_2026"


def ensure_winter_season_event() -> None:
    """Запускает мягкий зимний сезон, не стирая карточки, монеты и VIP игроков."""
    events = settings.setdefault("custom_events", [])
    if any(evt.get("id") == WINTER_EVENT_ID for evt in events if isinstance(evt, dict)):
        return
    now = now_msk()
    # До конца января 2027 года; при более позднем запуске событие не создаём.
    until = datetime(2027, 1, 31, 23, 59, tzinfo=MSK)
    if now >= until:
        return
    events.append({
        "id": WINTER_EVENT_ID,
        "name": "❄️ Зимний сезон CBYT",
        "description": "Новый зимний сезон! Снежные бонусы для всех игроков. Постоянные коллекции и балансы сохранены.",
        "until": until.isoformat(),
        "buffs": {"exp_mult": 1.5, "coins_mult": 1.5, "rare_chance_mult": 1.25},
        "enabled": True,
        "paused_until": None,
    })
    save_settings()
    print("[WINTER] Зимний сезон активирован (без удаления постоянных данных)")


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
    for evt in active[:3]:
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
        "action": action,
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
    
    
# ============ ХЕЛПЕРЫ ДЛЯ TELEBOT ============

def send_media_by_type(chat_id: int, media_type: str, media: str, caption: str, 
                       reply_markup=None, reply_to: int = None):
    """
    Универсальная отправка медиа. 
    Заменяет bot.send_photo / bot.send_animation / bot.send_video из aiogram.
    """
    kwargs = {"caption": caption, "parse_mode": "HTML"}
    if reply_markup:
        kwargs["reply_markup"] = reply_markup
    if reply_to:
        kwargs["reply_to_message_id"] = reply_to

    try:
        if media_type == "animation":
            return bot.send_animation(chat_id, media, **kwargs)
        elif media_type == "video":
            return bot.send_video(chat_id, media, **kwargs)
        else:
            return bot.send_photo(chat_id, media, **kwargs)
    except Exception as e:
        logging.warning(f"Не удалось отправить медиа {media_type}: {e}")
        return None


def safe_edit_text(chat_id: int, message_id: int, text: str, reply_markup=None):
    """Безопасное редактирование текста."""
    try:
        bot.edit_message_text(
            text, chat_id=chat_id, message_id=message_id,
            reply_markup=reply_markup, parse_mode="HTML"
        )
        return True
    except Exception:
        return False


# ============ /START ============

@bot.message_handler(commands=['start'])
def start_handler(message):
    user_id = message.from_user.id if message.from_user else 0
    if user_id:
        log_activity(user_id)

    # Приветствие в зависимости от чата
    if message.chat.type == "private":
        text = get_text("start")
    else:
        text = get_text("start_group")

    # Баннер ивентов
    banner = get_event_banner()
    if banner:
        text = banner + "\n" + text

    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton(
        text="➕ Добавить в группу",
        url=f"https://t.me/{bot_username}?startgroup=start"
    ))

    bot.send_message(message.chat.id, text, reply_markup=markup)


# ============ /HELP ============

@bot.message_handler(commands=['help'])
def help_command(message):
    user_id = message.from_user.id if message.from_user else 0
    if user_id:
        log_activity(user_id)
    text = get_text("help")
    markup = InlineKeyboardMarkup(row_width=2)
    markup.add(
        InlineKeyboardButton(
            text="👨‍💻 Разработчик",
            url="https://t.me/BlockDavidYT"
        ),
        InlineKeyboardButton(
            text="🛟 Тех.поддержка",
            url="https://t.me/papaedetBvolgograd"
        )
    )
    bot.send_message(message.chat.id, text, reply_markup=markup)


# ============ ДОБАВЛЕНИЕ В ГРУППУ ============

@bot.message_handler(content_types=['new_chat_members'])
def bot_added_to_chat(message):
    if message.chat.type == "private":
        return
    me = bot.get_me()
    for member in message.new_chat_members:
        if member.id == me.id:
            text = get_text("start_group")
            markup = InlineKeyboardMarkup()
            markup.add(InlineKeyboardButton(
                text="➕ Добавить в группу",
                url=f"https://t.me/{bot_username}?startgroup=start"
            ))
            bot.send_message(message.chat.id, text, reply_markup=markup)
            return


# ============ TRACK_CHAT ============

def _track_chat_inner(message) -> None:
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


# ============ ВЫДАЧА КАРТОЧКИ (give_card) ============

def give_card(message, show_bonus_button: bool = True,
              skip_cooldown: bool = False,
              next_text_override: str = None,
              target_user_id: int = None,
              reply_to_id: int = None) -> None:
    """
    Выдаёт карточку (фото / GIF / видео).
    target_user_id — если задан, карта выдаётся этому игроку (для бонуса).
    """
    chat_id = message.chat.id

    # Определяем игрока
    if target_user_id is not None:
        user_id = target_user_id
        try:
            ch = bot.get_chat(target_user_id)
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
                bot.send_message(chat_id, text, reply_to_message_id=reply_to_id)
                return

    if not cards_db:
        bot.send_message(chat_id, "⚠️ В базе пока нет карточек!",
                         reply_to_message_id=reply_to_id)
        return

    rarity = roll_rarity()
    if not rarity:
        bot.send_message(chat_id, "⚠️ В настройках нет ни одной редкости!",
                         reply_to_message_id=reply_to_id)
        return

    card_name = get_random_card_by_rarity(rarity)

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
            bot.send_message(chat_id, "⚠️ Нет доступных карт!",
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
    if now_msk().weekday() >= 5:  # выходные: x2 монеты
        coins_reward *= 2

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

    # Кнопка «🎁 Бонус»
    markup = None
    if show_bonus_button:
        if is_bonus_available_sync(user_id):
            markup = InlineKeyboardMarkup()
            markup.add(InlineKeyboardButton(
                text=get_button("bonus_button"),
                callback_data=f"bonus_from_card:{user_id}",
            ))

    # Отправка медиа
    media_type, media = get_card_media(card_name)

    if media:
        result = send_media_by_type(chat_id, media_type, media, caption, markup, reply_to_id)
        if result:
            log_action(user_id, "Получил карту", f"{card_name} [{rarity}]")
            return

    # Fallback — текст
    bot.send_message(chat_id, caption, reply_markup=markup, reply_to_message_id=reply_to_id)
    log_action(user_id, "Получил карту", f"{card_name} [{rarity}]")


# ============ ОБРАБОТЧИКИ КАРТ ============

@bot.message_handler(commands=['countryball'])
def countryball_command(message):
    if not is_feature_enabled("cards", message.from_user.id):
        return
    give_card(message)


@bot.message_handler(func=lambda m: m.text and m.text.lower() in CARD_TRIGGERS)
def card_trigger(message):
    if not is_feature_enabled("cards", message.from_user.id):
        return
    give_card(message)
    
    
# ============ БОНУС: ПРОВЕРКА ПОДПИСКИ ============

def check_subscription(user_id: int) -> tuple[bool, bool]:
    """Возвращает (подписан_на_канал, подписан_на_чат)."""
    ch_ok = False
    chat_ok = False
    allowed = ("member", "administrator", "creator")

    try:
        ch = bot.get_chat_member(BONUS_CHANNEL, user_id)
        ch_ok = ch.status in allowed
    except Exception as e:
        print(f"[BONUS] Канал: {e}")

    try:
        ch2 = bot.get_chat_member(BONUS_CHAT, user_id)
        chat_ok = ch2.status in allowed
    except Exception as e:
        print(f"[BONUS] Чат: {e}")

    return ch_ok, chat_ok


def _send_bonus_subscription_msg(chat_id: int, ch_ok: bool, chat_ok: bool, 
                                  cooldown: int, reply_to: int = None) -> None:
    """Сообщение с кнопками подписки."""
    markup = InlineKeyboardMarkup()

    if not ch_ok:
        markup.add(InlineKeyboardButton(text="📢 Подписаться на канал", url=BONUS_CHANNEL_URL))
    if not chat_ok:
        markup.add(InlineKeyboardButton(text="💬 Подписаться на чат", url=BONUS_CHAT_URL))
    markup.add(InlineKeyboardButton(text="✅ Проверить подписку", callback_data="bonus_check"))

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
    bot.send_message(chat_id, text, reply_markup=markup, reply_to_message_id=reply_to)


def is_bonus_available_sync(user_id: int) -> bool:
    """Проверка для кнопки «🎁 Бонус» под картой."""
    if not is_admin(user_id):
        last = user_bonus.get(user_id, {}).get("last_used")
        if last:
            try:
                elapsed = (now_msk() - parse_dt(last)).total_seconds()
                if elapsed < BONUS_COOLDOWN:
                    return False
            except Exception:
                pass

    ch_ok, chat_ok = check_subscription(user_id)
    return ch_ok and chat_ok


# ============ ОБРАБОТЧИКИ БОНУСА ============

@bot.message_handler(commands=['daily', 'dailybonus'])
@bot.message_handler(func=lambda m: bool(m.text) and m.text.strip().lower() in {"ежедневка", "ежедневная награда"})
def daily_reward_command(message):
    """Ежедневная награда со streak-серией; сутки считаются по Москве."""
    user_id = message.from_user.id if message.from_user else 0
    if not user_id or not is_feature_enabled("daily_reward", user_id):
        return

    today = now_msk().date()
    record = daily_rewards.get(user_id, {})
    last_claim_raw = record.get("last_claim") if isinstance(record, dict) else None
    try:
        last_claim = datetime.fromisoformat(last_claim_raw).date() if last_claim_raw else None
    except (TypeError, ValueError):
        last_claim = None

    if last_claim == today:
        bot.reply_to(message,
            "🎁 <b>Ежедневная награда уже получена!</b>\n"
            "Возвращайтесь после <b>00:00 МСК</b> за следующей.")
        return

    streak = int(record.get("streak", 0)) if isinstance(record, dict) else 0
    if last_claim == today - timedelta(days=1):
        streak = min(streak + 1, 7)
    else:
        streak = 1

    coins_reward = 250 + (streak - 1) * 50
    exp_reward = 50 + (streak - 1) * 10
    user_coins[user_id] = int(user_coins.get(user_id, 0)) + coins_reward
    user_exp[user_id] = int(user_exp.get(user_id, 0)) + exp_reward
    daily_rewards[user_id] = {"last_claim": today.isoformat(), "streak": streak}

    save_coins()
    save_exp()
    save_daily_rewards()
    log_action(user_id, "Получил ежедневную награду", f"{coins_reward} монет, {exp_reward} опыта; серия {streak}")

    bot.reply_to(message,
        f"❄️ <b>ЗИМНЯЯ ЕЖЕДНЕВНАЯ НАГРАДА</b>\n{THICK_LINE}\n"
        f"🔥 Серия входов: <b>{streak}/7 дней</b>\n"
        f"💸 Монеты: <b>+{coins_reward}</b>\n"
        f"💎 Опыт: <b>+{exp_reward}</b>\n"
        f"{THICK_LINE}\n"
        f"Следующая награда — после <b>00:00 МСК</b>.")


@bot.message_handler(commands=['bonus'])
@bot.message_handler(func=lambda m: m.text and m.text.lower() in BONUS_TRIGGERS)
def bonus_command(message):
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
                    bot.reply_to(message, 
                        f"🚫 <b>Бонус ещё не готов!</b>\n"
                        f"{THICK_LINE}\n"
                        f"<blockquote>Возвращайтесь через: {format_time(remaining)}</blockquote>")
                    return
            except Exception:
                pass

    # Подписка
    ch_ok, chat_ok = check_subscription(user_id)
    if not ch_ok or not chat_ok:
        _send_bonus_subscription_msg(message.chat.id, ch_ok, chat_ok, cooldown,
                                      reply_to=message.message_id)
        return

    # Записываем кулдаун бонуса
    user_bonus[user_id] = {"last_used": now_msk().isoformat()}
    save_bonus()

    # Выдаём карту
    next_text = get_text("next_bonus").format(time=format_time(cooldown))
    give_card(message, show_bonus_button=False, skip_cooldown=True,
              next_text_override=next_text, target_user_id=user_id,
              reply_to_id=message.message_id)


@bot.callback_query_handler(func=lambda call: call.data == "bonus_check")
def bonus_check_callback(call):
    user_id = call.from_user.id
    cooldown = BONUS_COOLDOWN

    if user_id in user_bonus and not is_admin(user_id):
        last = user_bonus[user_id].get("last_used")
        if last:
            try:
                if (now_msk() - parse_dt(last)).total_seconds() < cooldown:
                    bot.answer_callback_query(call.id, "⏳ Бонус уже использован", show_alert=True)
                    return
            except Exception:
                pass

    ch_ok, chat_ok = check_subscription(user_id)
    if not (ch_ok and chat_ok):
        bot.answer_callback_query(call.id, "❌ Вы ещё не подписались!", show_alert=True)
        return

    bot.answer_callback_query(call.id, "✅ Подписка подтверждена!")

    user_bonus[user_id] = {"last_used": now_msk().isoformat()}
    save_bonus()

    next_text = get_text("next_bonus").format(time=format_time(cooldown))
    give_card(call.message, show_bonus_button=False, skip_cooldown=True,
              next_text_override=next_text, target_user_id=user_id, reply_to_id=None)

    # Убираем кнопки из старого сообщения
    try:
        bot.edit_message_reply_markup(chat_id=call.message.chat.id, 
                                      message_id=call.message.message_id, 
                                      reply_markup=None)
    except Exception:
        pass


@bot.callback_query_handler(func=lambda call: call.data.startswith("bonus_from_card:"))
def bonus_from_card_callback(call):
    try:
        owner_id = int(call.data.split(":", 1)[1])
    except Exception:
        bot.answer_callback_query(call.id, "❌ Ошибка", show_alert=True)
        return

    if call.from_user.id != owner_id:
        bot.answer_callback_query(call.id, get_text("wrong_user"), show_alert=True)
        return

    user_id = call.from_user.id
    cooldown = BONUS_COOLDOWN

    if user_id in user_bonus and not is_admin(user_id):
        last = user_bonus[user_id].get("last_used")
        if last:
            try:
                elapsed = (now_msk() - parse_dt(last)).total_seconds()
                if elapsed < cooldown:
                    remaining = cooldown - int(elapsed)
                    bot.answer_callback_query(call.id, 
                        f"⏳ Бонус ещё не готов. Через {format_time(remaining)}", 
                        show_alert=True)
                    return
            except Exception:
                pass

    ch_ok, chat_ok = check_subscription(user_id)
    if not (ch_ok and chat_ok):
        bot.answer_callback_query(call.id, "❌ Вы ещё не подписались!", show_alert=True)
        _send_bonus_subscription_msg(call.message.chat.id, ch_ok, chat_ok, cooldown)
        return

    bot.answer_callback_query(call.id, "✅ Бонус получен!")

    user_bonus[user_id] = {"last_used": now_msk().isoformat()}
    save_bonus()

    next_text = get_text("next_bonus").format(time=format_time(cooldown))
    give_card(call.message, show_bonus_button=False, skip_cooldown=True,
              next_text_override=next_text, target_user_id=user_id, reply_to_id=None)

    try:
        bot.edit_message_reply_markup(chat_id=call.message.chat.id,
                                      message_id=call.message.message_id,
                                      reply_markup=None)
    except Exception:
        pass

# ============ ИНВЕНТАРЬ ============

def _sorted_inventory_cards(user_id: int) -> list:
    cards = user_cards.get(user_id, [])
    counts = {}
    for c in cards:
        counts[c] = counts.get(c, 0) + 1
    rarities_order = list(get_rarities().keys())
    rarity_index = {name: i for i, name in enumerate(rarities_order)}

    def sort_key(card_name: str):
        r = get_card_rarity(card_name)
        return (-rarity_index.get(r, 999), card_name)

    return sorted(counts.keys(), key=sort_key)


def _inventory_counts(user_id: int) -> dict:
    counts = {}
    for c in user_cards.get(user_id, []):
        counts[c] = counts.get(c, 0) + 1
    return counts


def show_inventory(chat_id: int, user_id: int, page: int = 0,
                   message_id: int = None, reply_to: int = None, query: str = None) -> None:
    cards = user_cards.get(user_id, [])

    if not cards:
        text = (
            f"🎒 <b>ВАШ ИНВЕНТАРЬ</b>\n"
            f"{THICK_LINE}\n"
            f"📭 У вас пока нет карточек.\n\n"
            f"<i>Напишите «карта» или /countryball, чтобы получить первую!</i>"
        )
        if message_id:
            if safe_edit_text(chat_id, message_id, text):
                return
        bot.send_message(chat_id, text, reply_to_message_id=reply_to)
        return

    counts = _inventory_counts(user_id)
    sorted_cards = _sorted_inventory_cards(user_id)
    if query is None: query = inventory_filters.get(user_id, "")
    if query:
        q = query.strip()
        if q in {info.get("emoji", "") for info in get_rarities().values()}:
            sorted_cards = [c for c in sorted_cards if (get_rarity(get_card_rarity(c)) or {}).get("emoji", "") == q]
        else:
            sorted_cards = [c for c in sorted_cards if q.casefold() in c.casefold()]

    total_items = len(sorted_cards)
    total_pages = max(1, (total_items + INVENTORY_PER_PAGE - 1) // INVENTORY_PER_PAGE)
    page = max(0, min(page, total_pages - 1))
    start = page * INVENTORY_PER_PAGE
    page_items = sorted_cards[start:start + INVENTORY_PER_PAGE]

    markup = InlineKeyboardMarkup()
    for idx_in_page, card_name in enumerate(page_items):
        count = counts[card_name]
        rarity = get_card_rarity(card_name)
        icon = get_card_media_icon(card_name)
        global_idx = start + idx_in_page
        markup.add(InlineKeyboardButton(
            text=f"{(get_rarity(rarity) or {}).get('emoji', '❔')} {card_name} — {count} шт.",
            callback_data=f"inv_open:{user_id}:{page}:{global_idx}",
        ))

    # Навигация
    nav_buttons = []
    if page > 0:
        nav_buttons.append(InlineKeyboardButton(text="◀️", callback_data=f"inv_nav:{user_id}:{page - 1}"))
    nav_buttons.append(InlineKeyboardButton(text=f"{page + 1}/{total_pages}", callback_data="inv_noop"))
    if page < total_pages - 1:
        nav_buttons.append(InlineKeyboardButton(text="▶️", callback_data=f"inv_nav:{user_id}:{page + 1}"))
    
    if nav_buttons:
        markup.row(*nav_buttons)

    markup.add(InlineKeyboardButton(text="🔎 Поиск по названию / редкости", callback_data=f"inv_search:{user_id}"))
    if inventory_filters.get(user_id):
        markup.add(InlineKeyboardButton(text="✖️ Сбросить поиск", callback_data=f"inv_search_clear:{user_id}"))
    markup.add(InlineKeyboardButton(text=get_button("inv_close"), callback_data=f"inv_close:{user_id}"))

    text = (
        f"🎒 <b>ВАШ ИНВЕНТАРЬ</b>\n"
        f"{THICK_LINE}\n"
        f"{'Ничего не найдено по этому запросу.' if query and not page_items else 'Нажмите на карточку, чтобы открыть её.'}\n"
        f"🔎 Поиск: <b>{escape_html(query or 'не задан')}</b>"
    )

    if message_id:
        if safe_edit_text(chat_id, message_id, text, markup):
            return

    bot.send_message(chat_id, text, reply_markup=markup, reply_to_message_id=reply_to)


def show_inventory_card(chat_id: int, user_id: int, page: int,
                        global_idx: int, message_id: int) -> None:
    cards = user_cards.get(user_id, [])
    if not cards:
        return

    counts = _inventory_counts(user_id)
    sorted_cards = _sorted_inventory_cards(user_id)
    q = inventory_filters.get(user_id, "")
    if q:
        if q in {info.get("emoji", "") for info in get_rarities().values()}:
            sorted_cards = [c for c in sorted_cards if (get_rarity(get_card_rarity(c)) or {}).get("emoji", "") == q]
        else:
            sorted_cards = [c for c in sorted_cards if q.casefold() in c.casefold()]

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

    markup = InlineKeyboardMarkup()
    if is_feature_enabled("sell_cards", user_id) and price > 0:
        markup.add(InlineKeyboardButton(
            text=get_button("sell_one", price=price),
            callback_data=f"inv_sell_1:{user_id}:{page}:{global_idx}",
        ))
        markup.add(InlineKeyboardButton(
            text=get_button("sell_all", total=price * count),
            callback_data=f"inv_sell_all:{user_id}:{page}:{global_idx}",
        ))
    else:
        markup.add(InlineKeyboardButton(text="❌ Продажа недоступна", callback_data="inv_noop"))

    if is_feature_enabled("craft", user_id) and _craftable(user_id, card_name):
        merge_pending[user_id] = card_name
        markup.add(InlineKeyboardButton(text=f"⚒ Объединить {CRAFT_COST} → 1", callback_data=f"merge:{user_id}"))

    markup.add(InlineKeyboardButton(
        text=get_button("inv_back"),
        callback_data=f"inv_back:{user_id}:{page}",
    ))

    # ---- Пытаемся отредактировать текущее сообщение ----
    edited = False
    if media:
        try:
            if media_type == "photo":
                bot.edit_message_media(
                    chat_id=chat_id, message_id=message_id,
                    media=InputMediaPhoto(media=media, caption=caption, parse_mode="HTML"),
                    reply_markup=markup,
                )
                edited = True
            elif media_type == "video":
                bot.edit_message_media(
                    chat_id=chat_id, message_id=message_id,
                    media=InputMediaVideo(media=media, caption=caption, parse_mode="HTML"),
                    reply_markup=markup,
                )
                edited = True
            elif media_type == "animation":
                bot.edit_message_media(
                    chat_id=chat_id, message_id=message_id,
                    media=InputMediaAnimation(media=media, caption=caption, parse_mode="HTML"),
                    reply_markup=markup,
                )
                edited = True
        except Exception as e:
            print(f"[INV CARD] edit_message_media failed: {e}")
    else:
        # Нет медиа — просто текст
        if safe_edit_text(chat_id, message_id, caption, markup):
            edited = True

    if edited:
        return

    # ---- Fallback: удаляем старое, отправляем новое ----
    try:
        bot.delete_message(chat_id, message_id)
    except Exception:
        pass

    if media:
        result = send_media_by_type(chat_id, media_type, media, caption, markup)
        if result:
            return
        bot.send_message(
            chat_id,
            caption + "\n\n⚠️ <i>Не удалось открыть медиа — возможно, файл устарел или слишком большой.</i>",
            reply_markup=markup,
        )
        return

    bot.send_message(chat_id, caption, reply_markup=markup)


# ============ ОБРАБОТЧИКИ ИНВЕНТАРЯ ============

@bot.message_handler(commands=['inventory', 'inv'])
@bot.message_handler(func=lambda m: m.text and m.text.lower() in INVENTORY_TRIGGERS)
def inventory_command(message):
    if not is_feature_enabled("inventory", message.from_user.id):
        return
    raw = (message.text or "").split(maxsplit=1)
    query = raw[1].strip() if len(raw) > 1 else None
    if query is not None: inventory_filters[message.from_user.id] = query
    show_inventory(message.chat.id, message.from_user.id, page=0, reply_to=message.message_id, query=query)


@bot.callback_query_handler(func=lambda call: call.data.startswith("inv_search:"))
def inv_search_start(call):
    try: owner_id = int(call.data.split(":", 1)[1])
    except Exception: bot.answer_callback_query(call.id); return
    if call.from_user.id != owner_id:
        bot.answer_callback_query(call.id, get_text("wrong_user"), show_alert=True); return
    bot.answer_callback_query(call.id)
    set_state(owner_id, "inv_search")
    bot.send_message(call.message.chat.id, "🔎 Отправьте название карты или эмодзи редкости (например 🔵). Для отмены — /cancel.")


@bot.message_handler(func=check_state("inv_search"))
def inv_search_receive(message):
    uid = message.from_user.id
    q = (message.text or "").strip()
    if q.lower() == "/cancel":
        clear_state(uid); bot.reply_to(message, "Поиск отменён."); return
    if not q:
        bot.reply_to(message, "Введите название или эмодзи редкости."); return
    clear_state(uid); inventory_filters[uid] = q
    show_inventory(message.chat.id, uid, page=0, reply_to=message.message_id, query=q)


@bot.callback_query_handler(func=lambda call: call.data.startswith("inv_search_clear:"))
def inv_search_clear(call):
    try: owner_id = int(call.data.split(":", 1)[1])
    except Exception: bot.answer_callback_query(call.id); return
    if call.from_user.id != owner_id:
        bot.answer_callback_query(call.id, get_text("wrong_user"), show_alert=True); return
    inventory_filters.pop(owner_id, None)
    bot.answer_callback_query(call.id, "Поиск сброшен")
    show_inventory(call.message.chat.id, owner_id, 0, message_id=call.message.message_id, query="")


@bot.callback_query_handler(func=lambda call: call.data == "inv_noop")
def inv_noop(call):
    bot.answer_callback_query(call.id)


@bot.callback_query_handler(func=lambda call: call.data.startswith("inv_nav:"))
def inv_nav(call):
    try:
        _, owner_str, page_str = call.data.split(":")
        owner_id = int(owner_str)
        page = int(page_str)
    except Exception:
        bot.answer_callback_query(call.id, "❌ Ошибка", show_alert=True)
        return

    if call.from_user.id != owner_id:
        bot.answer_callback_query(call.id, get_text("wrong_user"), show_alert=True)
        return

    bot.answer_callback_query(call.id)
    show_inventory(call.message.chat.id, owner_id, page=page, message_id=call.message.message_id)


@bot.callback_query_handler(func=lambda call: call.data.startswith("inv_close:"))
def inv_close(call):
    try:
        owner_id = int(call.data.split(":", 1)[1])
    except Exception:
        bot.answer_callback_query(call.id, "❌ Ошибка", show_alert=True)
        return

    if call.from_user.id != owner_id:
        bot.answer_callback_query(call.id, get_text("wrong_user"), show_alert=True)
        return

    bot.answer_callback_query(call.id, "Закрыто")
    try:
        bot.delete_message(call.message.chat.id, call.message.message_id)
    except Exception:
        pass


@bot.callback_query_handler(func=lambda call: call.data.startswith("inv_open:"))
def inv_open_card(call):
    try:
        raw = call.data[len("inv_open:"):]
        owner_str, page_str, idx_str = raw.split(":")
        owner_id = int(owner_str)
        page = int(page_str)
        global_idx = int(idx_str)
    except Exception:
        bot.answer_callback_query(call.id, "❌ Ошибка", show_alert=True)
        return

    if call.from_user.id != owner_id:
        bot.answer_callback_query(call.id, get_text("wrong_user"), show_alert=True)
        return

    bot.answer_callback_query(call.id)
    show_inventory_card(call.message.chat.id, owner_id, page, global_idx, 
                        message_id=call.message.message_id)


@bot.callback_query_handler(func=lambda call: call.data.startswith("inv_back:"))
def inv_back(call):
    try:
        raw = call.data[len("inv_back:"):]
        parts = raw.split(":")
        owner_id = int(parts[0])
        page = int(parts[1]) if len(parts) > 1 else 0
    except Exception:
        bot.answer_callback_query(call.id, "❌ Ошибка", show_alert=True)
        return

    if call.from_user.id != owner_id:
        bot.answer_callback_query(call.id, get_text("wrong_user"), show_alert=True)
        return

    bot.answer_callback_query(call.id)
    try:
        bot.delete_message(call.message.chat.id, call.message.message_id)
    except Exception:
        pass
    show_inventory(call.message.chat.id, owner_id, page=page)


@bot.callback_query_handler(func=lambda call: call.data.startswith("inv_sell_1:"))
def inv_sell_one(call):
    try:
        raw = call.data[len("inv_sell_1:"):]
        owner_str, page_str, idx_str = raw.split(":")
        owner_id = int(owner_str)
        page = int(page_str)
        global_idx = int(idx_str)
    except Exception:
        bot.answer_callback_query(call.id, "❌ Ошибка", show_alert=True)
        return

    if call.from_user.id != owner_id:
        bot.answer_callback_query(call.id, get_text("wrong_user"), show_alert=True)
        return

    if not is_feature_enabled("sell_cards", owner_id):
        bot.answer_callback_query(call.id, "❌ Продажа карт выключена", show_alert=True)
        return

    sorted_cards = _sorted_inventory_cards(owner_id)
    if global_idx < 0 or global_idx >= len(sorted_cards):
        bot.answer_callback_query(call.id, "❌ Карта не найдена", show_alert=True)
        return

    card_name = sorted_cards[global_idx]
    count = _inventory_counts(owner_id).get(card_name, 0)
    if count <= 0:
        bot.answer_callback_query(call.id, "❌ Карта не найдена", show_alert=True)
        return

    rarity = get_card_rarity(card_name)
    price = get_sell_price(rarity)
    if price <= 0:
        bot.answer_callback_query(call.id, "❌ Продажа отключена", show_alert=True)
        return

    user_cards[owner_id].remove(card_name)
    save_user_cards()

    user_coins[owner_id] = user_coins.get(owner_id, 0) + price
    save_coins()

    log_action(owner_id, "Продал карту", f"{card_name} x1 (+{price})")

    bot.answer_callback_query(call.id, f"✅ Продано 1 шт. +{price} монет", show_alert=True)

    try:
        bot.delete_message(call.message.chat.id, call.message.message_id)
    except Exception:
        pass
    show_inventory(call.message.chat.id, owner_id, page=page)


@bot.callback_query_handler(func=lambda call: call.data.startswith("inv_sell_all:"))
def inv_sell_all(call):
    try:
        raw = call.data[len("inv_sell_all:"):]
        owner_str, page_str, idx_str = raw.split(":")
        owner_id = int(owner_str)
        page = int(page_str)
        global_idx = int(idx_str)
    except Exception:
        bot.answer_callback_query(call.id, "❌ Ошибка", show_alert=True)
        return

    if call.from_user.id != owner_id:
        bot.answer_callback_query(call.id, get_text("wrong_user"), show_alert=True)
        return

    if not is_feature_enabled("sell_cards", owner_id):
        bot.answer_callback_query(call.id, "❌ Продажа карт выключена", show_alert=True)
        return

    sorted_cards = _sorted_inventory_cards(owner_id)
    if global_idx < 0 or global_idx >= len(sorted_cards):
        bot.answer_callback_query(call.id, "❌ Карта не найдена", show_alert=True)
        return

    card_name = sorted_cards[global_idx]
    count = _inventory_counts(owner_id).get(card_name, 0)
    if count <= 0:
        bot.answer_callback_query(call.id, "❌ Карта не найдена", show_alert=True)
        return

    rarity = get_card_rarity(card_name)
    price = get_sell_price(rarity)
    if price <= 0:
        bot.answer_callback_query(call.id, "❌ Продажа отключена", show_alert=True)
        return

    total = price * count
    user_cards[owner_id] = [c for c in user_cards.get(owner_id, []) if c != card_name]
    save_user_cards()

    user_coins[owner_id] = user_coins.get(owner_id, 0) + total
    save_coins()

    log_action(owner_id, "Продал карту", f"{card_name} x{count} (+{total})")

    bot.answer_callback_query(call.id, f"✅ Продано {count} шт. +{total} монет", show_alert=True)

    try:
        bot.delete_message(call.message.chat.id, call.message.message_id)
    except Exception:
        pass
    show_inventory(call.message.chat.id, owner_id, page=page)
    
    
# ============ ПРОФИЛЬ ============

@bot.message_handler(commands=['profile', 'профиль'])
@bot.message_handler(func=lambda m: m.text and m.text.lower() in PROFILE_TRIGGERS)
def profile_command(message):
    if not is_feature_enabled("profile", message.from_user.id):
        return
    
    user_id = message.from_user.id
    username = message.from_user.first_name or "игрок"
    log_activity(user_id)

    # Инициализация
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
    winter_stats = winter_player(user_id)

    cd_lvl = get_upgrade_level(user_id, "cooldown")
    co_lvl = get_upgrade_level(user_id, "coins")
    ex_lvl = get_upgrade_level(user_id, "exp")

    vip_mark = " ⭐VIP" if has_active_vip(user_id) else ""
    vip_text = get_vip_expiry_text(user_id)

    try:
        body = get_text("profile_body").format(
            uid=user_id, name=escape_html(username), vip=vip_mark,
            cards=cards_count, total=total, exp=exp, coins=coins,
            cd_lvl=cd_lvl, co_lvl=co_lvl, ex_lvl=ex_lvl,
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

    body += (f"\n☃️ Снежки: <b>{int(winter_stats.get('snowballs', 0)):,}</b>"
             f"\n🍊 Мандаринки: <b>{int(winter_stats.get('mandarins', 0)):,}</b>").replace(",", " ")
    if title_suffix(user_id):
        body += f"\n🏷 Титул:{title_suffix(user_id)}"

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
    bot.reply_to(message, text)


# ============ ТОП ИГРОКОВ ============

PLAYER_NAME_CACHE_SECONDS = 6 * 60 * 60
PLAYER_AVATAR_CACHE_SECONDS = 24 * 60 * 60


def _get_user_avatar_data(uid: int) -> str | None:
    """Возвращает компактный JPEG-avatar как data URI (токен бота остаётся на сервере)."""
    if _PILImage is None:
        return None
    try:
        photos = bot.get_user_profile_photos(uid, offset=0, limit=1)
        if not photos or not photos.total_count or not photos.photos:
            return None
        photo = photos.photos[0][-1]
        file_info = bot.get_file(photo.file_id)
        file_url = f"https://api.telegram.org/file/bot{TOKEN}/{file_info.file_path}"
        response = requests.get(file_url, timeout=12)
        response.raise_for_status()
        image = _PILImage.open(io.BytesIO(response.content)).convert("RGB")
        resampling = getattr(_PILImage, "Resampling", _PILImage)
        image.thumbnail((64, 64), resampling.LANCZOS)
        output = io.BytesIO()
        image.save(output, format="JPEG", quality=68, optimize=True, progressive=True)
        encoded = base64.b64encode(output.getvalue()).decode("ascii")
        return "data:image/jpeg;base64," + encoded
    except Exception as exc:
        logging.debug("[RANK AVATAR] Не удалось получить фото %s: %s", uid, exc)
        return None


def _get_user_display_short(uid: int) -> str:
    """Обновляет публичный username/имя и фото профиля для рейтинга."""
    global _player_names_dirty
    uid = int(uid)
    key = str(uid)
    old = player_names.get(key, {})
    if not isinstance(old, dict):
        old = {}
    now_ts = time.time()
    name_fresh = (old.get("display_name_version") == 2 and bool(old.get("name")) and now_ts - float(old.get("checked_at", 0)) < PLAYER_NAME_CACHE_SECONDS)
    avatar_fresh = "avatar_checked_at" in old and now_ts - float(old.get("avatar_checked_at", 0)) < PLAYER_AVATAR_CACHE_SECONDS
    if name_fresh and avatar_fresh:
        return str(old.get("custom") or old["name"])

    record = dict(old)
    if name_fresh:
        display_name = str(old["name"]).lstrip("@")
        record["name"] = display_name
    else:
        try:
            ch = bot.get_chat(uid)
            username = (getattr(ch, "username", None) or "").lstrip("@")
            first = (getattr(ch, "first_name", None) or "").strip()
            last = (getattr(ch, "last_name", None) or "").strip()
            full_name = " ".join(part for part in (first, last) if part).strip()
            display_name = full_name or username or f"ID {uid}"
            record.update({"name": display_name, "username": username or None, "checked_at": now_ts, "display_name_version": 2})
        except Exception as exc:
            logging.debug("[RANK NAME] Не удалось получить имя %s: %s", uid, exc)
            display_name = str(old.get("name") or f"ID {uid}")

    if not avatar_fresh:
        record["avatar"] = _get_user_avatar_data(uid)
        record["avatar_checked_at"] = now_ts

    if record != old:
        player_names[key] = record
        _player_names_dirty = True
    return str(record.get("custom") or display_name)


def refresh_leaderboard_names() -> None:
    """Обновляет имена текущих лидеров; публикует JSON только при изменениях."""
    global _player_names_dirty
    if not isinstance(player_names, dict):
        return
    ids = set()
    for field in ("coins", "exp"):
        ids.update(int(uid) for uid, _ in _get_top_players(field, 10))
    winter_players = winter_data.get("players", {}) if isinstance(winter_data, dict) else {}
    for metric in ("snowballs", "mandarins"):
        ordered = sorted(winter_players.items(), key=lambda item: int(item[1].get(metric, 0)), reverse=True)[:10]
        ids.update(int(uid) for uid, _ in ordered)
    for uid in ids:
        _get_user_display_short(uid)
    if _player_names_dirty:
        save_player_names()
        _player_names_dirty = False


def _get_top_players(field: str, limit: int = 10) -> list:
    data = user_coins if field == "coins" else user_exp
    return sorted(data.items(), key=lambda x: x[1], reverse=True)[:limit]


@bot.message_handler(commands=['top'])
@bot.message_handler(func=lambda m: m.text and m.text.lower() in {"топ", "рейтинг"})
def top_command(message):
    if not is_feature_enabled("top", message.from_user.id):
        return
    user_id = message.from_user.id
    log_activity(user_id)

    medals = ["🥇", "🥈", "🥉"]

    def build_top(data: list, suffix: str = "") -> str:
        if not data:
            return "   <i>Пока пусто</i>"
        lines = []
        for i, (uid, value) in enumerate(data, start=1):
            medal = medals[i - 1] if i <= 3 else f"{i}."
            name = _get_user_display_short(uid) + title_suffix(uid)
            lines.append(f"{medal} {escape_html(name)} — <b>{value:,}</b>{suffix}")
        return "\n".join(lines)

    top_coins = _get_top_players("coins", 10)
    top_exp = _get_top_players("exp", 10)

    coins_text = build_top(top_coins)
    exp_text = build_top(top_exp)

    header = get_text("top_header")

    text = (
        f"{header}\n"
        f"{THICK_LINE}\n"
        f"💸 <b>ТОП ПО МОНЕТКАМ:</b>\n"
        f"<blockquote>{coins_text}</blockquote>\n"
        f"{THICK_LINE}\n"
        f"💎 <b>ТОП ПО ОПЫТУ:</b>\n"
        f"<blockquote>{exp_text}</blockquote>"
    )
    winter_players = winter_data.get("players", {})
    if winter_enabled_for("snowball_rating", user_id):
        rows = []
        for i, (uid, d) in enumerate(sorted(winter_players.items(), key=lambda x: int(x[1].get("snowballs", 0)), reverse=True)[:10], 1):
            rows.append(f"{i}. {escape_html(_get_user_display_short(int(uid)))} — <b>{int(d.get('snowballs', 0)):,}</b>".replace(",", " "))
        text += f"\n{THICK_LINE}\n☃️ <b>ТОП ПО СНЕЖКАМ:</b>\n<blockquote>{'\n'.join(rows) if rows else 'Пока пусто'}</blockquote>"
    if winter_enabled_for("mandarin_rating", user_id):
        rows = []
        for i, (uid, d) in enumerate(sorted(winter_players.items(), key=lambda x: int(x[1].get("mandarins", 0)), reverse=True)[:10], 1):
            rows.append(f"{i}. {escape_html(_get_user_display_short(int(uid)))} — <b>{int(d.get('mandarins', 0)):,}</b>".replace(",", " "))
        text += f"\n{THICK_LINE}\n🍊 <b>ТОП ПО МАНДАРИНКАМ:</b>\n<blockquote>{'\n'.join(rows) if rows else 'Пока пусто'}</blockquote>"
    text += f"\n{THICK_LINE}"

    refresh_leaderboard_names()
    bot.reply_to(message, text)

# ============ VIP: ОПИСАНИЕ ============

def show_vip_description(chat_id: int, user_id: int, message_id: int = None) -> None:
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
                reward_lines.append(f"  🃏 {rarity_emoji} <b>{escape_html(card_name)}</b> <i>[{rarity}]</i>")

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

    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton(
        text=get_button("vip_buy", price=price),
        callback_data=f"vip_buy:{user_id}",
    ))

    if message_id:
        if safe_edit_text(chat_id, message_id, text, markup):
            return
    bot.send_message(chat_id, text, reply_markup=markup)


@bot.message_handler(commands=['vip'])
def vip_command(message):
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
        bot.reply_to(message, text)
        return

    if message.chat.type != "private":
        bot.reply_to(message,
            f"⭐ <b>VIP можно купить только в личке с ботом.</b>\n"
            f"Напишите боту: @{bot_username}")
        return

    show_vip_description(message.chat.id, user_id)

# ============ VIP: ПОКУПКА ============

@bot.callback_query_handler(func=lambda call: call.data.startswith("vip_buy:"))
def vip_buy_callback(call):
    try:
        owner_id = int(call.data.split(":", 1)[1])
    except Exception:
        bot.answer_callback_query(call.id, "❌ Ошибка", show_alert=True)
        return

    if call.from_user.id != owner_id:
        bot.answer_callback_query(call.id, get_text("wrong_user"), show_alert=True)
        return

    user_id = call.from_user.id

    if has_active_vip(user_id):
        bot.answer_callback_query(call.id, "⭐ У вас уже есть VIP!", show_alert=True)
        return

    bot.answer_callback_query(call.id)

    price = get_vip_price()
    days = get_vip_duration_days()
    
    # В telebot для Stars (XTR) используется provider_token=""
    # ВАЖНО: для Stars цены указываются в звёздах, но если вы хотите рубли/доллары, 
    # нужен provider_token от платёжной системы (например, ЮKassa).
    # Здесь настроено под Stars (XTR).
    try:
        bot.send_invoice(
            chat_id=call.message.chat.id,
            title=f"⭐ VIP на {days} дней",
            description=f"×{get_vip_exp_mult()} опыт, ×{get_vip_coins_mult()} монеты, "
                        f"кулдаун карт {format_time(get_vip_cooldown())}",
            invoice_payload="vip_purchase",
            provider_token="", # Для Stars (XTR) оставляем пустым
            currency="XTR",
            prices=[LabeledPrice(label=f"VIP на {days} дней", amount=price)],
            start_parameter="vip",
        )
    except Exception as e:
        print(f"[VIP INVOICE] Ошибка: {e}")
        bot.send_message(call.message.chat.id, f"❌ Ошибка создания счёта: {e}")

# ============ ПЛАТЕЖИ: PRE-CHECKOUT и SUCCESSFUL ============

@bot.pre_checkout_query_handler(func=lambda query: True)
def pre_checkout(query):
    """Подтверждаем платёж."""
    bot.answer_pre_checkout_query(query.id, ok=True)


@bot.message_handler(content_types=['successful_payment'])
def got_payment(message):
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
                given_lines.append(f"  🃏 {rarity_emoji} <b>{escape_html(card_name)}</b> <i>[{rarity}]</i>")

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

    bot.send_message(
        message.chat.id,
        f"⭐ <b>VIP активирован на {days} дней!</b>\n"
        f"{THICK_LINE}\n"
        f"📅 До: <b>{expires.strftime('%d.%m.%Y %H:%M')} МСК</b>\n"
        f"{rewards_block}"
        f"{THICK_LINE}\n"
        f"🎁 <b>Бонусы VIP:</b>\n"
        f"• 💎 ×{get_vip_exp_mult()} опыт\n"
        f"• 💸 ×{get_vip_coins_mult()} монеты\n"
        f"• ⏱ Кулдаун карт: <b>{format_time(get_vip_cooldown())}</b>\n"
        f"{THICK_LINE}"
    )
    
    
# ============ АПГРЕЙД (ПРОКАЧКА) ============

def _show_upgrade_menu_text(user_id: int) -> str:
    rows = []
    for key, br in upgrade_branches().items():
        lvl, top = get_upgrade_level(user_id, key), get_upgrade_max_level(key)
        sign = "−" if br["effect"] == "cooldown" else "+"
        cost = f"{get_upgrade_cost(key, lvl):,}" if lvl < top else "ПРОЙДЕНО"
        rows.append(f"🔹 <b>{escape_html(br['title'])}</b>: ур. {lvl}/{top}\n   Бонус: <b>{sign}{branch_bonus(user_id, key):g}%</b>\n   Следующий: <b>{cost}</b>")
    return (f"⚡ <b>ПРОКАЧКА</b>\n{THICK_LINE}\n💸 Ваши монеты: <b>{user_coins.get(user_id, 0):,}</b>\n\n"
            + "\n\n".join(rows) + f"\n{THICK_LINE}\nВыберите, что прокачать:")


def _upgrade_menu_kb(user_id: int) -> InlineKeyboardMarkup:
    markup = InlineKeyboardMarkup()
    for key, br in upgrade_branches().items():
        lvl, top = get_upgrade_level(user_id, key), get_upgrade_max_level(key)
        label = get_button(f"upgrade_{key}", lvl=lvl, max=top) if key in UPGRADE_BASE else f"{br['title']} · {lvl}/{top}"
        markup.add(InlineKeyboardButton(text=label, callback_data=f"upg_{key}:{user_id}"))
    markup.add(InlineKeyboardButton(text=get_button("upgrade_close"), callback_data=f"upg_close:{user_id}"))
    return markup


@bot.message_handler(commands=['upgrade', 'upgrades'])
@bot.message_handler(func=lambda m: m.text and m.text.lower() in {"прокачка", "апгрейд"})
def upgrade_command(message):
    if not is_feature_enabled("upgrade", message.from_user.id):
        return
    user_id = message.from_user.id
    log_activity(user_id)

    if user_id not in user_upgrades:
        user_upgrades[user_id] = {"cooldown": 0, "coins": 0, "exp": 0}
        save_upgrades()
    if user_id not in user_coins:
        user_coins[user_id] = 0
        save_coins()

    text = _show_upgrade_menu_text(user_id)
    markup = _upgrade_menu_kb(user_id)
    bot.reply_to(message, text, reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data.startswith("upg_") and not call.data.startswith("upg_close"))
def upgrade_callback(call):
    try:
        parts = call.data.split(":")
        if len(parts) < 2:
            bot.answer_callback_query(call.id, get_text("wrong_user"), show_alert=True)
            return
        action = parts[0].replace("upg_", "")
        owner_id = int(parts[1])
    except Exception:
        bot.answer_callback_query(call.id, "❌ Ошибка", show_alert=True)
        return

    if call.from_user.id != owner_id:
        bot.answer_callback_query(call.id, get_text("wrong_user"), show_alert=True)
        return

    user_id = call.from_user.id

    if action not in upgrade_branches():
        bot.answer_callback_query(call.id, "❌ Неизвестная ветка", show_alert=True)
        return

    if user_id not in user_upgrades:
        user_upgrades[user_id] = {"cooldown": 0, "coins": 0, "exp": 0}
    if user_id not in user_coins:
        user_coins[user_id] = 0

    lvl = user_upgrades[user_id].get(action, 0)
    max_lvl = get_upgrade_max_level(action)

    if lvl >= max_lvl:
        bot.answer_callback_query(call.id, "🏅 Максимальный уровень!", show_alert=True)
        return

    cost = get_upgrade_cost(action, lvl)

    if user_coins[user_id] < cost:
        bot.answer_callback_query(call.id, 
            f"❌ Нужно {cost:,} монет.\nУ вас: {user_coins[user_id]:,}",
            show_alert=True)
        return

    user_coins[user_id] -= cost
    user_upgrades[user_id][action] = lvl + 1
    save_coins()
    save_upgrades()

    branch = upgrade_branches()[action]
    sign = "−" if branch["effect"] == "cooldown" else "+"

    log_action(user_id, "Прокачал", f"{action} → ур.{lvl + 1} (−{cost})")

    bot.answer_callback_query(call.id, 
        f"✅ {branch['title']} → ур. {lvl + 1} ({sign}{branch_bonus(user_id, action):g}%)",
        show_alert=True)

    text = _show_upgrade_menu_text(user_id)
    markup = _upgrade_menu_kb(user_id)
    safe_edit_text(call.message.chat.id, call.message.message_id, text, markup)


@bot.callback_query_handler(func=lambda call: call.data.startswith("upg_close:"))
def upgrade_close(call):
    try:
        owner_id = int(call.data.split(":", 1)[1])
    except Exception:
        bot.answer_callback_query(call.id, "❌ Ошибка", show_alert=True)
        return

    if call.from_user.id != owner_id:
        bot.answer_callback_query(call.id, get_text("wrong_user"), show_alert=True)
        return

    bot.answer_callback_query(call.id, "Закрыто")
    try:
        bot.delete_message(call.message.chat.id, call.message.message_id)
    except Exception:
        pass

# ============ ТРЕЙД: ХЕЛПЕРЫ ============

def _parse_trade_command(text: str):
    """Парсит «дать @user 100 М» / «дать 100 О»."""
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
    elif letter == "СН" or letter.startswith(("СНЕЖ", "СНЕЖИН")):
        currency = "snowballs"
    elif letter == "МД" or letter.startswith("МАНДАРИН"):
        currency = "mandarins"
    else:
        return None
    return target_username, amount, currency


def _find_user_by_username(username: str):
    """Ищет игрока по @username."""
    if not username:
        return None
    uname_clean = username.lstrip("@")
    if uname_clean:
        try:
            ch = bot.get_chat(f"@{uname_clean}")
            return ch.id
        except Exception:
            pass
    # Fallback — кэш имён, затем перебор
    uname = uname_clean.lower()
    for key, record in list(player_names.items()):
        if str(record.get("username") or "").lower() == uname:
            return int(key)
    all_uids = set(user_coins.keys()) | set(user_exp.keys()) | set(user_cards.keys())
    for uid in all_uids:
        try:
            ch = bot.get_chat(uid)
            if ch.username and ch.username.lower() == uname:
                return uid
        except Exception:
            continue
    return None


def _do_trade_currency(from_id: int, to_id: int, amount: int, currency: str):
    """Перевод валюты."""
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
        record_transfer(from_id, to_id, amount, "coins")
    elif currency == "exp":
        balance = user_exp.get(from_id, 0)
        if balance < amount:
            return False, f"❌ Недостаточно опыта.\nУ вас: <b>{balance:,}</b>\nНужно: <b>{amount:,}</b>"
        user_exp[from_id] = balance - amount
        user_exp[to_id] = user_exp.get(to_id, 0) + amount
        save_exp()
        cur_label = "💎 опыт"
    elif currency in ("snowballs", "mandarins"):
        if not winter_enabled_for("event_enabled", from_id):
            return False, "❄️ Зимний обмен сейчас отключён."
        if currency == "snowballs" and not winter_enabled_for("snowballs_enabled", from_id):
            return False, "☃️ Передача снежков отключена."
        if currency == "mandarins" and not winter_enabled_for("mandarins_enabled", from_id):
            return False, "🍊 Передача мандаринок отключена."
        sender = winter_player(from_id); receiver = winter_player(to_id)
        balance = int(sender.get(currency, 0))
        if balance < amount:
            return False, f"❌ Недостаточно валюты.\nУ вас: <b>{balance:,}</b>\nНужно: <b>{amount:,}</b>"
        sender[currency] = balance - amount
        receiver[currency] = int(receiver.get(currency, 0)) + amount
        save_winter()
        cur_label = "☃️ снежки" if currency == "snowballs" else "🍊 мандаринки"
    else:
        return False, "❌ Неизвестная валюта."

    log_action(from_id, "Трейд (отдал)", f"{amount} {currency} → {to_id}")
    log_action(to_id, "Трейд (получил)", f"{amount} {currency} ← {from_id}")
    return True, cur_label

# ============ ТРЕЙД ВАЛЮТЫ ============

@bot.message_handler(commands=['trade', 'трейд'])
def trade_help_command(message):
    if not is_feature_enabled("trade", message.from_user.id):
        return
    text = (
        f"💱 <b>ТРЕЙД</b>\n"
        f"{THICK_LINE}\n"
        f"<b>💸 Монеты / 💎 Опыт / ☃️ Снежки / 🍊 Мандаринки</b>\n\n"
        f"<i>Ответь</i> на сообщение игрока и напиши:\n"
        f"<code>Дать 100 М</code> — 100 монет\n"
        f"<code>Дать 100 О</code> — 100 опыта\n"
        f"<code>Дать 100 СН</code> — 100 снежков\n"
        f"<code>Дать 100 МД</code> — 100 мандаринок\n\n"
        f"Или укажи ник:\n"
        f"<code>Дать @username 100 М</code>\n"
        f"<code>Дать @username 100 О</code>\n"
        f"<code>Дать @username 100 СН</code>\n"
        f"<code>Дать @username 100 МД</code>\n"
        f"{THICK_LINE}\n"
        f"<b>🃏 Карточки</b>\n"
        f"<i>Ответь</i> на сообщение игрока и напиши:\n"
        f"<code>дать карточку</code>\n"
        f"или\n"
        f"<code>дать карточку @username</code>\n"
        f"{THICK_LINE}"
    )
    bot.reply_to(message, text)


@bot.message_handler(func=lambda m: m.text and TRADE_CURRENCY_PATTERN.match(m.text))
def trade_currency_command(message):
    if not is_feature_enabled("trade", message.from_user.id):
        return
    parsed = _parse_trade_command(message.text)
    if not parsed:
        return

    user_id = message.from_user.id
    target_username, amount, currency = parsed
    target_id = None
    target_name = None

    if message.reply_to_message and message.reply_to_message.from_user:
        target_id = message.reply_to_message.from_user.id
        target_name = message.reply_to_message.from_user.first_name or f"ID {target_id}"
    elif target_username:
        target_id = _find_user_by_username(target_username)
        if target_id is None:
            bot.reply_to(message, 
                f"❌ Пользователь <b>@{escape_html(target_username)}</b> не найден.\n\n"
                f"<i>Попроси его написать боту или ответь на его сообщение.</i>")
            return
        try:
            ch = bot.get_chat(target_id)
            target_name = ch.first_name or f"ID {target_id}"
        except Exception:
            target_name = f"ID {target_id}"
    else:
        bot.reply_to(message, 
            f"⚠️ <b>Ответь на сообщение игрока</b> или укажи его <code>@username</code>.\n\n"
            f"<b>Примеры:</b>\n"
            f"<code>Дать 100 М</code> (reply)\n"
            f"<code>Дать @user 100 М</code>")
        return

    if target_id == user_id:
        bot.reply_to(message, "❌ Нельзя передать самому себе.")
        return
    try:
        me = bot.get_me()
        if me.id == target_id:
            bot.reply_to(message, "❌ Нельзя передать боту.")
            return
    except Exception:
        pass

    ok, result = _do_trade_currency(user_id, target_id, amount, currency)

    if not ok:
        bot.reply_to(message, result)
        return

    cur_label = result
    target_link = f'<a href="tg://user?id={target_id}">{escape_html(target_name or "игрок")}</a>'

    bot.reply_to(message,
        f"✅ <b>Перевод выполнен!</b>\n"
        f"{THICK_LINE}\n"
        f"👤 Получатель: {target_link}\n"
        f"💠 Валюта: {cur_label}\n"
        f"🔢 Сумма: <b>{amount:,}</b>")

# ============ ТРЕЙД КАРТ ============

@bot.message_handler(func=lambda m: m.text and (
    m.text.lower() in CARDS_TRADE_TRIGGERS or 
    m.text.lower().startswith("дать карточку @") or 
    m.text.lower().startswith("дать карту @")
))
def trade_card_trigger(message):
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
                target_id = _find_user_by_username(p)
                if target_id:
                    try:
                        ch = bot.get_chat(target_id)
                        target_name = ch.first_name or p
                    except Exception:
                        target_name = p
                break

    if not target_id:
        bot.reply_to(message, 
            f"⚠️ <b>Ответь на сообщение игрока</b> или укажи <code>@username</code>.\n\n"
            f"<b>Пример:</b>\n"
            f"<code>дать карточку @user</code>\n"
            f"или reply + <code>дать карточку</code>")
        return

    if target_id == user_id:
        bot.reply_to(message, "❌ Нельзя передать самому себе.")
        return

    try:
        me = bot.get_me()
        if me.id == target_id:
            bot.reply_to(message, "❌ Нельзя передать боту.")
            return
    except Exception:
        pass

    inv = _inventory_counts(user_id)
    if not inv:
        bot.reply_to(message, "📭 У вас нет карточек для передачи.")
        return

    pending_card_trades[user_id] = {
        "target_id": target_id,
        "target_name": target_name,
        "page": 0,
    }

    _show_trade_cards_page(message.chat.id, user_id, page=0)


def _show_trade_cards_page(chat_id: int, user_id: int, page: int = 0, message_id: int = None):
    if user_id not in pending_card_trades:
        return

    session = pending_card_trades[user_id]
    target_name = session["target_name"]

    inv = _inventory_counts(user_id)
    if not inv:
        bot.send_message(chat_id, "📭 У вас нет карточек для передачи.")
        pending_card_trades.pop(user_id, None)
        return

    items = sorted(inv.items(), key=lambda x: x[0])
    total_items = len(items)
    total_pages = max(1, (total_items + TRADES_PER_PAGE - 1) // TRADES_PER_PAGE)
    page = max(0, min(page, total_pages - 1))
    session["page"] = page
    start = page * TRADES_PER_PAGE
    page_items = items[start:start + TRADES_PER_PAGE]

    markup = InlineKeyboardMarkup()
    for idx_in_page, (card_name, count) in enumerate(page_items):
        global_idx = start + idx_in_page
        rarity = get_card_rarity(card_name)
        emoji = (get_rarity(rarity) or {}).get("emoji", "⚪")
        icon = get_card_media_icon(card_name)
        markup.add(InlineKeyboardButton(
            text=f"{icon} {emoji} {card_name} [{rarity}] — {count} шт.",
            callback_data=f"tc_pick:{user_id}:{global_idx}",
        ))

    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton(text="◀️", callback_data=f"tc_nav:{user_id}:{page - 1}"))
    nav.append(InlineKeyboardButton(text=f"{page + 1}/{total_pages}", callback_data="tc_noop"))
    if page < total_pages - 1:
        nav.append(InlineKeyboardButton(text="▶️", callback_data=f"tc_nav:{user_id}:{page + 1}"))
    if nav:
        markup.row(*nav)

    markup.add(InlineKeyboardButton(text="❌ Отмена", callback_data=f"tc_cancel:{user_id}"))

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
        if safe_edit_text(chat_id, message_id, text, markup):
            return
    bot.send_message(chat_id, text, reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data == "tc_noop")
def tc_noop(call):
    bot.answer_callback_query(call.id)


@bot.callback_query_handler(func=lambda call: call.data.startswith("tc_nav:"))
def tc_nav(call):
    try:
        _, owner_str, page_str = call.data.split(":")
        owner_id = int(owner_str)
        page = int(page_str)
    except Exception:
        bot.answer_callback_query(call.id, "❌ Ошибка", show_alert=True)
        return

    if call.from_user.id != owner_id:
        bot.answer_callback_query(call.id, get_text("wrong_user"), show_alert=True)
        return

    if owner_id not in pending_card_trades:
        bot.answer_callback_query(call.id, "❌ Сессия истекла", show_alert=True)
        return

    pending_card_trades[owner_id]["page"] = page
    bot.answer_callback_query(call.id)
    _show_trade_cards_page(call.message.chat.id, owner_id, page=page, message_id=call.message.message_id)


@bot.callback_query_handler(func=lambda call: call.data.startswith("tc_cancel:"))
def tc_cancel(call):
    try:
        owner_id = int(call.data.split(":", 1)[1])
    except Exception:
        bot.answer_callback_query(call.id, "❌ Ошибка", show_alert=True)
        return

    if call.from_user.id != owner_id:
        bot.answer_callback_query(call.id, get_text("wrong_user"), show_alert=True)
        return

    pending_card_trades.pop(owner_id, None)
    bot.answer_callback_query(call.id, "❌ Отменено")
    try:
        bot.delete_message(call.message.chat.id, call.message.message_id)
    except Exception:
        pass


@bot.callback_query_handler(func=lambda call: call.data.startswith("tc_pick:"))
def tc_pick(call):
    try:
        _, owner_str, idx_str = call.data.split(":")
        owner_id = int(owner_str)
        global_idx = int(idx_str)
    except Exception:
        bot.answer_callback_query(call.id, "❌ Ошибка", show_alert=True)
        return

    if call.from_user.id != owner_id:
        bot.answer_callback_query(call.id, get_text("wrong_user"), show_alert=True)
        return

    if owner_id not in pending_card_trades:
        bot.answer_callback_query(call.id, "❌ Сессия истекла", show_alert=True)
        return

    session = pending_card_trades[owner_id]
    target_id = session["target_id"]
    target_name = session["target_name"]

    inv = _inventory_counts(owner_id)
    items = sorted(inv.items(), key=lambda x: x[0])

    if global_idx < 0 or global_idx >= len(items):
        bot.answer_callback_query(call.id, "❌ Карточка не найдена!", show_alert=True)
        return

    card_name, count = items[global_idx]
    if count <= 0 or card_name not in user_cards.get(owner_id, []):
        bot.answer_callback_query(call.id, "❌ Карточки нет!", show_alert=True)
        return

    user_cards[owner_id].remove(card_name)
    user_cards.setdefault(target_id, []).append(card_name)
    record_transfer(owner_id, target_id, 1, "card")
    save_user_cards()

    log_action(owner_id, "Трейд карты (отдал)", f"{card_name} → {target_id}")
    log_action(target_id, "Трейд карты (получил)", f"{card_name} ← {owner_id}")

    rarity = get_card_rarity(card_name)
    emoji = (get_rarity(rarity) or {}).get("emoji", "⚪")
    icon = get_card_media_icon(card_name)
    remaining = user_cards.get(owner_id, []).count(card_name)

    bot.answer_callback_query(call.id, "✅ Карточка передана!", show_alert=True)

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
    if not safe_edit_text(call.message.chat.id, call.message.message_id, text):
        bot.send_message(call.message.chat.id, text)

    pending_card_trades.pop(owner_id, None)

# ============ ДВИЖУХА (АДМИН) ============

@bot.callback_query_handler(func=lambda call: call.data == "adm_movement")
def adm_movement(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)

    if not is_feature_enabled("movement"):
        bot.send_message(call.message.chat.id, "❌ Механика «Движуха» выключена.")
        return

    set_state(call.from_user.id, S.SETTINGS_WAITING_VALUE, setting_key="movement")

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

    bot.send_message(call.message.chat.id, text)
    
    
# ============ АДМИН-ПАНЕЛЬ: ГЛАВНОЕ МЕНЮ ============

@bot.message_handler(commands=['admin'])
def admin_command(message):
    if not is_admin(message.from_user.id):
        return
    show_admin_menu(message)


def show_admin_menu(message_or_call):
    """Показывает главное меню админа. Работает и с message, и с call."""
    if hasattr(message_or_call, 'message'):
        # Это CallbackQuery
        chat_id = message_or_call.message.chat.id
        message_id = message_or_call.message.message_id
        send_func = lambda text, kb: safe_edit_text(chat_id, message_id, text, kb)
    else:
        # Это Message
        chat_id = message_or_call.chat.id
        send_func = lambda text, kb: bot.send_message(chat_id, text, reply_markup=kb)

    open_reports = len([r for r in reports if r.get("status") == "open"])
    reports_badge = f" ({open_reports})" if open_reports > 0 else ""

    text = "🛠️ <b>АДМИН-ПАНЕЛЬ</b>"
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton(text="🃏 Карты", callback_data="adm_cards_menu"))
    markup.add(InlineKeyboardButton(text="👤 Поиск игрока", callback_data="adm_players_menu"))
    markup.add(InlineKeyboardButton(text="📋 Список игроков", callback_data="adm_players_list"))
    markup.add(InlineKeyboardButton(text="📊 Статистика", callback_data="adm_stats_menu"))
    markup.add(InlineKeyboardButton(text="💬 Список чатов", callback_data="adm_chats_list"))
    markup.add(InlineKeyboardButton(text="⭐ VIP", callback_data="adm_vip_menu"))
    markup.add(InlineKeyboardButton(text="🎁 Промокоды", callback_data="adm_promo_menu"))
    markup.add(InlineKeyboardButton(text="🎉 Движуха", callback_data="adm_movement"))
    markup.add(InlineKeyboardButton(text="🎊 Ивенты", callback_data="adm_events_menu"))
    markup.add(InlineKeyboardButton(text="🎰 Деп-игры", callback_data="gadm:menu"))
    markup.add(InlineKeyboardButton(text=f"🚫 Модерация{reports_badge}", callback_data="adm_moder_menu"))
    markup.add(InlineKeyboardButton(text="⚙️ Механики", callback_data="adm_features"))
    markup.add(InlineKeyboardButton(text="📋 Белый список", callback_data="adm_wl_menu"))
    markup.add(InlineKeyboardButton(text="🔧 Тех. режим", callback_data="adm_tech_menu"))
    markup.add(InlineKeyboardButton(text="⚙️ Настройки", callback_data="adm_settings_menu"))
    markup.add(InlineKeyboardButton(text="❌ Закрыть", callback_data="adm_close"))
    send_func(text, markup)


@bot.callback_query_handler(func=lambda call: call.data == "adm_back")
def adm_back(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)
    try:
        bot.delete_message(call.message.chat.id, call.message.message_id)
    except Exception:
        pass
    show_admin_menu(call.message)


@bot.callback_query_handler(func=lambda call: call.data == "adm_close")
def adm_close(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id, "Закрыто")
    try:
        bot.delete_message(call.message.chat.id, call.message.message_id)
    except Exception:
        pass
# ============ МОДЕРАЦИЯ: БАН / РАЗБАН ============

def _resolve_target(message) -> tuple[int | None, str]:
    """Достаёт target_id из reply или из аргументов."""
    if message.reply_to_message and message.reply_to_message.from_user:
        t = message.reply_to_message.from_user
        return t.id, t.first_name or f"ID {t.id}"
    parts = (message.text or "").split(maxsplit=2)
    if len(parts) >= 2:
        arg = parts[1]
        if arg.lstrip("-").isdigit():
            try:
                ch = bot.get_chat(int(arg))
                return int(arg), ch.first_name or f"ID {arg}"
            except Exception:
                return int(arg), f"ID {arg}"
        if arg.startswith("@"):
            uid = _find_user_by_username(arg)
            if uid:
                try:
                    ch = bot.get_chat(uid)
                    return uid, ch.first_name or arg
                except Exception:
                    return uid, arg
    return None, ""


@bot.message_handler(commands=['ban'])
def ban_cmd(message):
    if not is_admin(message.from_user.id):
        return
    target_id, name = _resolve_target(message)
    if not target_id:
        bot.reply_to(message,
            "❌ Укажите ID/@username или ответьте на сообщение.\n"
            "<code>/ban 123456789 спам</code>")
        return
    if is_admin(target_id):
        bot.reply_to(message, "❌ Нельзя забанить админа.")
        return

    parts = (message.text or "").split(maxsplit=2)
    reason = parts[2] if len(parts) >= 3 else "без причины"

    blocked_users[target_id] = {
        "reason": reason,
        "until": None,
        "by": message.from_user.id,
        "time": now_msk().isoformat(),
    }
    save_blocked_users()
    log_block_action(target_id, message.from_user.id, "ban", reason)

    bot.reply_to(message,
        f"✅ <b>Забанен</b>\n{THICK_LINE}\n"
        f"👤 {escape_html(name)} (<code>{target_id}</code>)\n"
        f"📋 {escape_html(reason)}")


@bot.message_handler(commands=['unban'])
def unban_cmd(message):
    if not is_admin(message.from_user.id):
        return
    target_id, name = _resolve_target(message)
    if not target_id:
        bot.reply_to(message, "❌ Укажите ID/@username или ответьте на сообщение.")
        return
    if target_id not in blocked_users:
        bot.reply_to(message, "❌ Пользователь не забанен.")
        return
    blocked_users.pop(target_id, None)
    save_blocked_users()
    log_block_action(target_id, message.from_user.id, "unban")
    bot.reply_to(message,
        f"✅ <b>Разбанен</b>\n👤 {escape_html(name)} (<code>{target_id}</code>)")


# ============ АДМИН-МЕНЮ МОДЕРАЦИИ ============

@bot.callback_query_handler(func=lambda call: call.data == "adm_ban_prompt")
def adm_ban_prompt(call):
    if not is_admin(call.from_user.id):
        return
    bot.answer_callback_query(call.id)
    set_state(call.from_user.id, "adm_ban_id")
    bot.send_message(call.message.chat.id,
        f"🚫 <b>Бан</b>\n{THICK_LINE}\n"
        f"Отправьте <b>ID</b> игрока, затем причину.\n"
        f"Формат: <code>123456789 спам</code>\n\n<i>Отмена: /cancel</i>")


@bot.message_handler(func=check_state("adm_ban_id"))
def adm_ban_id(message):
    if not is_admin(message.from_user.id):
        clear_state(message.from_user.id); return
    if (message.text or "").strip().lower() == "/cancel":
        clear_state(message.from_user.id); bot.reply_to(message, "❌ Отменено"); return
    parts = (message.text or "").split(maxsplit=1)
    if not parts or not parts[0].lstrip("-").isdigit():
        bot.reply_to(message, "❌ Первым аргументом должен быть числовой ID.")
        return
    target_id = int(parts[0])
    reason = parts[1] if len(parts) > 1 else "без причины"
    if is_admin(target_id):
        bot.reply_to(message, "❌ Нельзя забанить админа."); return
    blocked_users[target_id] = {
        "reason": reason, "until": None,
        "by": message.from_user.id, "time": now_msk().isoformat(),
    }
    save_blocked_users()
    log_block_action(target_id, message.from_user.id, "ban", reason)
    clear_state(message.from_user.id)
    bot.reply_to(message, f"✅ Забанен <code>{target_id}</code>: {escape_html(reason)}")


@bot.callback_query_handler(func=lambda call: call.data == "adm_unban_prompt")
def adm_unban_prompt(call):
    if not is_admin(call.from_user.id):
        return
    bot.answer_callback_query(call.id)
    if not blocked_users:
        bot.send_message(call.message.chat.id, "📭 Список банов пуст."); return
    items = list(blocked_users.items())[:10]
    markup = InlineKeyboardMarkup()
    for uid, data in items:
        reason = (data.get("reason") or "без причины")[:30]
        markup.add(InlineKeyboardButton(
            text=f"✅ {uid} — {reason}",
            callback_data=f"adm_unban_do:{uid}",
        ))
    markup.add(InlineKeyboardButton(text="🔙 Назад", callback_data="adm_moder_menu"))
    safe_edit_text(call.message.chat.id, call.message.message_id,
        f"✅ <b>Выбери кого разбанить</b>\n{THICK_LINE}", markup)


@bot.callback_query_handler(func=lambda call: call.data.startswith("adm_unban_do:"))
def adm_unban_do(call):
    if not is_admin(call.from_user.id):
        return
    uid = int(call.data.split(":", 1)[1])
    blocked_users.pop(uid, None)
    save_blocked_users()
    log_block_action(uid, call.from_user.id, "unban")
    bot.answer_callback_query(call.id, f"✅ Разбанен {uid}", show_alert=True)
    adm_moder_menu(call)
    
    
# ============ КАРТЫ: МЕНЮ ============

@bot.callback_query_handler(func=lambda call: call.data == "adm_cards_menu")
def adm_cards_menu(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)

    text = (
        f"🃏 <b>КАРТЫ</b>\n{THICK_LINE}\n"
        f"Всего в базе: <b>{len(cards_db)}</b>"
    )
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton(text="➕ Добавить карту", callback_data="adm_add_card"))
    markup.add(InlineKeyboardButton(text="📋 Список карт", callback_data="adm_list_cards"))
    markup.add(InlineKeyboardButton(text="✏️ Редактор карт", callback_data="adm_edit_cards"))
    markup.add(InlineKeyboardButton(text="🔙 Назад", callback_data="adm_back"))
    safe_edit_text(call.message.chat.id, call.message.message_id, text, markup)

# ============ ДОБАВЛЕНИЕ КАРТЫ ============

@bot.callback_query_handler(func=lambda call: call.data == "adm_add_card")
def adm_add_card_start(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)
    set_state(call.from_user.id, S.ADD_CARD_NAME)
    bot.send_message(call.message.chat.id,
        f"🃏 <b>Добавление карты</b>\n{THICK_LINE}\n"
        f"Шаг 1/3: введите <b>название</b>.\n\n<i>Отмена: /cancel</i>")


@bot.message_handler(func=check_state(S.ADD_CARD_NAME))
def adm_add_card_name(message):
    if not is_admin(message.from_user.id):
        clear_state(message.from_user.id)
        return
    if message.text and message.text.strip().lower() == "/cancel":
        clear_state(message.from_user.id)
        bot.reply_to(message, "❌ Отменено.")
        return
    if not message.text:
        bot.reply_to(message, "❌ Введите название текстом.")
        return

    name = message.text.strip()
    if name in cards_db:
        bot.reply_to(message, f"❌ Карта «{escape_html(name)}» уже есть.\nВведите другое название (или /cancel):")
        return

    update_state_data(message.from_user.id, card_name=name)
    set_state(message.from_user.id, S.ADD_CARD_RARITY, card_name=name)

    rarities = get_rarities()
    markup = InlineKeyboardMarkup()
    row = []
    for rarity, info in rarities.items():
        row.append(InlineKeyboardButton(
            text=f"{info.get('emoji', '❔')} {rarity}",
            callback_data=f"adm_rarity:{rarity}"
        ))
        if len(row) == 2:
            markup.row(*row)
            row = []
    if row:
        markup.row(*row)
    markup.add(InlineKeyboardButton(text="❌ Отмена", callback_data="adm_add_card_cancel"))

    bot.reply_to(message,
        f"🃏 <b>{escape_html(name)}</b>\n{THICK_LINE}\nШаг 2/3: выберите <b>редкость</b>:",
        reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data.startswith("adm_rarity:"))
def adm_add_card_rarity(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return

    rarity = call.data.split(":", 1)[1]
    if rarity not in get_rarities():
        bot.answer_callback_query(call.id, "❌ Неверная редкость", show_alert=True)
        return

    user_id = call.from_user.id
    data = get_state_data(user_id)
    card_name = data.get("card_name")

    if not card_name:
        bot.answer_callback_query(call.id, "❌ Сессия истекла", show_alert=True)
        clear_state(user_id)
        return

    set_state(user_id, S.ADD_CARD_PHOTO, card_name=card_name, card_rarity=rarity)
    bot.answer_callback_query(call.id, f"✅ {rarity}")
    try:
        bot.delete_message(call.message.chat.id, call.message.message_id)
    except Exception:
        pass

    emoji = get_rarity(rarity).get("emoji", "❔")
    bot.send_message(call.message.chat.id,
        f"🃏 <b>{escape_html(card_name)}</b>\n"
        f"🎨 Редкость: <b>{emoji} {rarity}</b>\n"
        f"{THICK_LINE}\n"
        f"Шаг 3/3: отправьте <b>фото</b>, <b>GIF</b> или <b>видео</b>.\n"
        f"<i>Или «-» — без медиа.</i>\n\n"
        f"<i>Отмена: /cancel</i>")


@bot.message_handler(content_types=['photo', 'animation', 'video', 'text'], func=check_state(S.ADD_CARD_PHOTO))
def adm_add_card_photo(message):
    if not is_admin(message.from_user.id):
        clear_state(message.from_user.id)
        return
    if message.text and message.text.strip().lower() == "/cancel":
        clear_state(message.from_user.id)
        bot.reply_to(message, "❌ Отменено.")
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
        bot.reply_to(message,
            "❌ Отправьте <b>фото</b>, <b>GIF</b> или <b>видео</b>, или «-» (без медиа).\n"
            "Или /cancel.")
        return

    data = get_state_data(message.from_user.id)
    name = data.get("card_name")
    rarity = data.get("card_rarity", "Обычная")
    clear_state(message.from_user.id)

    if not name:
        bot.reply_to(message, "❌ Сессия истекла.")
        return

    cards_db[name] = {
        "rarity": rarity,
        "photo": media if media_type == "photo" else "",
        "media_type": media_type,
        "media": media if media_type != "photo" else "",
        "hidden": False,
        "available_until": None,
    }
    save_cards_db()

    emoji = (get_rarity(rarity) or {}).get("emoji", "❔")
    media_label = {"photo": "🖼 Фото", "animation": "🎞 GIF", "video": "🎬 Видео"}.get(media_type, "—")
    bot.reply_to(message,
        f"✅ <b>Карта добавлена!</b>\n{THICK_LINE}\n"
        f"🃏 <b>{escape_html(name)}</b>\n"
        f"🎨 <b>{emoji} {rarity}</b>\n"
        f"{media_label}: <b>{'✅ Есть' if media else '❌ Нет'}</b>")


@bot.callback_query_handler(func=lambda call: call.data == "adm_add_card_cancel")
def adm_add_card_cancel(call):
    clear_state(call.from_user.id)
    bot.answer_callback_query(call.id, "❌ Отменено")
    try:
        bot.delete_message(call.message.chat.id, call.message.message_id)
    except Exception:
        pass

# ============ СПИСОК КАРТ ============

def show_admin_cards_list(chat_id: int, page: int = 0, message_id: int = None):
    if not cards_db:
        text = f"📋 <b>СПИСОК КАРТ</b>\n{THICK_LINE}\n📭 База карт пуста."
        if message_id:
            if safe_edit_text(chat_id, message_id, text):
                return
        bot.send_message(chat_id, text)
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

    markup = InlineKeyboardMarkup()
    for idx_in_page, card_name in enumerate(page_items):
        rarity = get_card_rarity(card_name)
        info = get_rarity(rarity) or {}
        emoji = info.get("emoji", "❔")
        icon = get_card_media_icon(card_name)
        data = cards_db.get(card_name, {})
        hidden_mark = "👁‍🗨" if data.get("hidden") else ""
        timer_mark = "⏳" if data.get("available_until") else ""
        global_idx = start + idx_in_page
        markup.add(InlineKeyboardButton(
            text=f"{icon} {emoji} {card_name} [{rarity}] {hidden_mark}{timer_mark}",
            callback_data=f"adm_card_view:{page}:{global_idx}",
        ))

    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton(text="◀️", callback_data=f"adm_cards_page:{page - 1}"))
    nav.append(InlineKeyboardButton(text=f"{page + 1}/{total_pages}", callback_data="adm_noop"))
    if page < total_pages - 1:
        nav.append(InlineKeyboardButton(text="▶️", callback_data=f"adm_cards_page:{page + 1}"))
    if nav:
        markup.row(*nav)

    markup.add(InlineKeyboardButton(text="🔙 Назад", callback_data="adm_cards_menu"))

    text = (
        f"📋 <b>СПИСОК КАРТ ({total_items})</b>\n"
        f"{THICK_LINE}\n"
        f"<i>🖼 — фото, 🎞 — GIF, 🎬 — видео\n"
        f"👁‍🗨 — скрыта, ⏳ — с таймером</i>\n"
        f"Нажмите на карту для просмотра:"
    )

    if message_id:
        if safe_edit_text(chat_id, message_id, text, markup):
            return
    bot.send_message(chat_id, text, reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data == "adm_list_cards")
def adm_list_cards(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)
    show_admin_cards_list(call.message.chat.id, 0)


@bot.callback_query_handler(func=lambda call: call.data == "adm_noop")
def adm_noop(call):
    bot.answer_callback_query(call.id)


@bot.callback_query_handler(func=lambda call: call.data.startswith("adm_cards_page:"))
def adm_cards_page(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    try:
        page = int(call.data.split(":", 1)[1])
    except Exception:
        bot.answer_callback_query(call.id, "❌ Ошибка", show_alert=True)
        return
    bot.answer_callback_query(call.id)
    show_admin_cards_list(call.message.chat.id, page, message_id=call.message.message_id)

# ============ ПРОСМОТР КАРТЫ ============

@bot.callback_query_handler(func=lambda call: call.data.startswith("adm_card_view:"))
def adm_card_view(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return

    try:
        raw = call.data[len("adm_card_view:"):]
        page_str, idx_str = raw.split(":")
        page = int(page_str)
        global_idx = int(idx_str)
    except Exception:
        bot.answer_callback_query(call.id, "❌ Ошибка", show_alert=True)
        return

    bot.answer_callback_query(call.id)

    rarities_order = list(get_rarities().keys())
    rarity_index = {name: i for i, name in enumerate(rarities_order)}

    def sort_key(card_name: str):
        r = get_card_rarity(card_name)
        return (-rarity_index.get(r, 999), card_name)

    all_cards = sorted(cards_db.keys(), key=sort_key)

    if global_idx < 0 or global_idx >= len(all_cards):
        bot.answer_callback_query(call.id, "❌ Карта не найдена", show_alert=True)
        return

    card_name = all_cards[global_idx]
    if card_name not in cards_db:
        bot.answer_callback_query(call.id, "❌ Карта не найдена", show_alert=True)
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

    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton(
        text="✏️ Редактировать карту",
        callback_data=f"adm_ecard:{page}:{card_name}",
    ))
    markup.add(InlineKeyboardButton(
        text="🔙 К списку",
        callback_data=f"adm_cards_back:{page}",
    ))

    # Редактируем сообщение с медиа
    if media:
        try:
            if media_type == "photo":
                bot.edit_message_media(
                    chat_id=call.message.chat.id,
                    message_id=call.message.message_id,
                    media=InputMediaPhoto(media=media, caption=caption, parse_mode="HTML"),
                    reply_markup=markup,
                )
                return
            else:
                try:
                    bot.delete_message(call.message.chat.id, call.message.message_id)
                except Exception:
                    pass
                send_media_by_type(call.message.chat.id, media_type, media, caption, markup)
                return
        except Exception:
            try:
                bot.delete_message(call.message.chat.id, call.message.message_id)
            except Exception:
                pass
            send_media_by_type(call.message.chat.id, media_type, media, caption, markup)
            return

    # Без медиа
    if not safe_edit_text(call.message.chat.id, call.message.message_id, caption, markup):
        try:
            bot.delete_message(call.message.chat.id, call.message.message_id)
        except Exception:
            pass
        bot.send_message(call.message.chat.id, caption, reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data.startswith("adm_cards_back:"))
def adm_cards_back(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    try:
        page = int(call.data.split(":", 1)[1])
    except Exception:
        page = 0
    bot.answer_callback_query(call.id)
    try:
        bot.delete_message(call.message.chat.id, call.message.message_id)
    except Exception:
        pass
    show_admin_cards_list(call.message.chat.id, page)

# ============ РЕДАКТОР КАРТ (список) ============

def show_admin_card_editor_list(chat_id: int, page: int = 0, message_id: int = None):
    names = sorted(cards_db.keys())
    per_page = 10
    total_pages = max(1, (len(names) + per_page - 1) // per_page)
    page = max(0, min(page, total_pages - 1))
    page_names = names[page * per_page:(page + 1) * per_page]
    markup = InlineKeyboardMarkup()
    for name in page_names:
        rarity = get_card_rarity(name)
        emoji = (get_rarity(rarity) or {}).get("emoji", "❔")
        markup.add(InlineKeyboardButton(text=f"{emoji} {name}", callback_data=f"adm_ecard:{page}:{name}"))
    nav = []
    if page > 0: nav.append(InlineKeyboardButton(text="◀️", callback_data=f"adm_card_editor_page:{page-1}"))
    nav.append(InlineKeyboardButton(text=f"{page+1}/{total_pages}", callback_data="adm_noop"))
    if page < total_pages - 1: nav.append(InlineKeyboardButton(text="▶️", callback_data=f"adm_card_editor_page:{page+1}"))
    markup.row(*nav)
    markup.add(InlineKeyboardButton(text="🔙 Назад", callback_data="adm_cards_menu"))
    text = f"✏️ <b>РЕДАКТОР КАРТ</b>\n{THICK_LINE}\nВсего: <b>{len(names)}</b> · страница <b>{page+1}/{total_pages}</b>\nВыберите карту:"
    if message_id and safe_edit_text(chat_id, message_id, text, markup): return
    bot.send_message(chat_id, text, reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data.startswith("adm_card_editor_page:"))
def adm_card_editor_page(call):
    if not is_admin(call.from_user.id): bot.answer_callback_query(call.id); return
    try: page = int(call.data.split(":", 1)[1])
    except Exception: bot.answer_callback_query(call.id, "❌ Ошибка", show_alert=True); return
    bot.answer_callback_query(call.id)
    show_admin_card_editor_list(call.message.chat.id, page, call.message.message_id)


@bot.callback_query_handler(func=lambda call: call.data == "adm_edit_cards")
def adm_edit_cards_start(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)

    if not cards_db:
        bot.send_message(call.message.chat.id, "📭 База карт пуста.")
        return

    show_admin_card_editor_list(call.message.chat.id, page=0)

# ============ РЕДАКТОР КАРТЫ (просмотр) ============

@bot.callback_query_handler(func=lambda call: call.data.startswith("adm_ecard:"))
def adm_ecard_view(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)

    raw = call.data[len("adm_ecard:"):]
    parts = raw.split(":", 1)
    if len(parts) == 2 and parts[0].isdigit():
        page = int(parts[0])
        name = parts[1]
    else:
        page = 0
        name = raw

    if name not in cards_db:
        bot.send_message(call.message.chat.id, "❌ Карта не найдена.")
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
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton(text="📝 Название", callback_data=f"adm_ecard_f:{name}:name"))
    markup.add(InlineKeyboardButton(text="🎨 Редкость", callback_data=f"adm_ecard_f:{name}:rarity"))
    markup.add(InlineKeyboardButton(text="🖼 Медиа (фото/GIF/видео)", callback_data=f"adm_ecard_f:{name}:media"))
    markup.add(InlineKeyboardButton(
        text=f"{'👁 Показать' if data.get('hidden') else '👁‍🗨 Скрыть'}",
        callback_data=f"adm_ecard_hidden:{name}"
    ))
    markup.add(InlineKeyboardButton(text="⏳ Таймер доступности", callback_data=f"adm_ecard_f:{name}:timer"))
    markup.add(InlineKeyboardButton(text="🗑 Удалить карту", callback_data=f"adm_ecard_del:{page}:{name}"))
    markup.add(InlineKeyboardButton(text="🔙 К списку карт", callback_data=f"adm_cards_back:{page}"))

    bot.send_message(call.message.chat.id, text, reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data.startswith("adm_ecard_hidden:"))
def adm_ecard_hidden_toggle(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return

    name = call.data.split(":", 1)[1]
    if name not in cards_db:
        bot.answer_callback_query(call.id, "❌ Не найдена", show_alert=True)
        return

    cards_db[name]["hidden"] = not cards_db[name].get("hidden", False)
    save_cards_db()
    status = "скрыта" if cards_db[name]["hidden"] else "показана"
    bot.answer_callback_query(call.id, f"✅ Карта {status}", show_alert=True)

    # Перерисовываем
    call.data = f"adm_ecard:0:{name}"
    adm_ecard_view(call)

# ============ УДАЛЕНИЕ КАРТЫ ============

@bot.callback_query_handler(func=lambda call: call.data.startswith("adm_ecard_del:"))
def adm_ecard_delete(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return

    raw = call.data[len("adm_ecard_del:"):]
    parts = raw.split(":", 1)
    if len(parts) == 2 and parts[0].isdigit():
        page = int(parts[0])
        name = parts[1]
    else:
        page = 0
        name = raw

    if name not in cards_db:
        bot.answer_callback_query(call.id, "❌ Не найдена")
        return

    # 1. Удаляем из базы
    del cards_db[name]
    save_cards_db()

    # 2. Удаляем у ВСЕХ игроков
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

    log_action(call.from_user.id, "Удалил карту (админ)",
               f"{name} у {affected_users} игроков ({removed_total} шт.)")

    bot.answer_callback_query(call.id,
        f"✅ «{name}» удалена\nУбрано у {affected_users} игроков ({removed_total} шт.)",
        show_alert=True)

    try:
        bot.delete_message(call.message.chat.id, call.message.message_id)
    except Exception:
        pass
    show_admin_cards_list(call.message.chat.id, page)

# ============ РЕДАКТОР ПОЛЕЙ КАРТЫ ============

@bot.callback_query_handler(func=lambda call: call.data.startswith("adm_ecard_f:"))
def adm_ecard_field(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)

    raw = call.data.split(":", 2)
    name = raw[1]
    field = raw[2]

    if name not in cards_db:
        bot.send_message(call.message.chat.id, "❌ Карта не найдена.")
        return

    set_state(call.from_user.id, S.EDIT_CARD_VALUE, edit_card_name=name, edit_card_field=field)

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

    bot.send_message(call.message.chat.id,
        f"✏️ <b>Редактирование карты</b>\n{THICK_LINE}\n{hint}\n\n<i>Отмена: /cancel</i>")


@bot.message_handler(content_types=['text', 'photo', 'animation', 'video'], func=check_state(S.EDIT_CARD_VALUE))
def adm_ecard_save(message):
    if not is_admin(message.from_user.id):
        clear_state(message.from_user.id)
        return
    if message.text and message.text.strip().lower() == "/cancel":
        clear_state(message.from_user.id)
        bot.reply_to(message, "❌ Отменено.")
        return

    data = get_state_data(message.from_user.id)
    name = data.get("edit_card_name")
    field = data.get("edit_card_field")

    if name not in cards_db:
        clear_state(message.from_user.id)
        bot.reply_to(message, "❌ Карта исчезла.")
        return

    # Переименование
    if field == "name":
        if not message.text:
            bot.reply_to(message, "❌ Введите название текстом.")
            return
        new_name = message.text.strip()
        if new_name in cards_db and new_name != name:
            bot.reply_to(message, "❌ Карта с таким названием уже есть.")
            return
        cards_db[new_name] = cards_db.pop(name)
        for uid, cards_list in user_cards.items():
            user_cards[uid] = [new_name if c == name else c for c in cards_list]
        save_user_cards()
        save_cards_db()
        clear_state(message.from_user.id)
        bot.reply_to(message, f"✅ Переименовано: <b>{escape_html(name)}</b> → <b>{escape_html(new_name)}</b>")
        return

    # Редкость
    if field == "rarity":
        if not message.text:
            bot.reply_to(message, "❌ Введите редкость.")
            return
        new_rarity = message.text.strip()
        if new_rarity not in get_rarities():
            bot.reply_to(message, f"❌ Неверно. Доступно: {', '.join(get_rarities().keys())}")
            return
        cards_db[name]["rarity"] = new_rarity
        save_cards_db()
        clear_state(message.from_user.id)
        bot.reply_to(message, f"✅ Редкость «{escape_html(name)}» → <b>{new_rarity}</b>")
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
            bot.reply_to(message, "❌ Отправьте фото, GIF, видео или «-».")
            return
        cards_db[name]["media_type"] = media_type
        cards_db[name]["media"] = media if media_type != "photo" else ""
        if media_type == "photo":
            cards_db[name]["photo"] = media
        save_cards_db()
        clear_state(message.from_user.id)
        bot.reply_to(message, f"✅ Медиа «{escape_html(name)}» → <b>{media_type}</b>")
        return

    # Таймер
    if field == "timer":
        if not message.text:
            bot.reply_to(message, "❌ Введите дату или «нет».")
            return
        txt = message.text.strip().lower()
        if txt in ("нет", "0", "-"):
            cards_db[name]["available_until"] = None
            save_cards_db()
            clear_state(message.from_user.id)
            bot.reply_to(message, f"✅ Таймер снят с «{escape_html(name)}»")
            return
        try:
            dt = datetime.strptime(message.text.strip(), "%d.%m.%Y %H:%M").replace(tzinfo=MSK)
            cards_db[name]["available_until"] = dt.isoformat()
            save_cards_db()
            clear_state(message.from_user.id)
            bot.reply_to(message, f"✅ Карта «{escape_html(name)}» доступна до <b>{dt.strftime('%d.%m.%Y %H:%M')}</b>")
        except Exception:
            bot.reply_to(message, "❌ Неверный формат. Используйте <code>ДД.ММ.ГГГГ ЧЧ:ММ</code>")
        return

    clear_state(message.from_user.id)
    bot.reply_to(message, "❌ Неизвестное поле.")
    
    
# ============ ПОИСК ИГРОКА ============

@bot.callback_query_handler(func=lambda call: call.data == "adm_players_menu")
def adm_players_menu(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)

    set_state(call.from_user.id, S.PLAYER_WAITING_FIND)
    bot.send_message(call.message.chat.id,
        f"👤 <b>ПОИСК ИГРОКА</b>\n"
        f"{THICK_LINE}\n"
        f"Введите <b>ID</b>, <b>@username</b> или <b>имя</b>:\n\n"
        f"<i>Отмена: /cancel</i>")


@bot.message_handler(func=check_state(S.PLAYER_WAITING_FIND))
def adm_find_player(message):
    if not is_admin(message.from_user.id):
        clear_state(message.from_user.id)
        return
    if message.text and message.text.strip().lower() == "/cancel":
        clear_state(message.from_user.id)
        bot.reply_to(message, "❌ Отменено.")
        return

    raw = (message.text or "").strip()
    if not raw:
        bot.reply_to(message, "❌ Введите ID, @username или имя.")
        return

    target_id = None

    # 1. ID
    try:
        target_id = int(raw)
    except ValueError:
        target_id = None

    # 2. @username
    if target_id is None and raw.startswith("@"):
        try:
            ch = bot.get_chat(raw)
            target_id = ch.id
        except Exception as e:
            print(f"[FIND] @{raw}: {e}")

    # 3. Имя — перебор
    if target_id is None and not raw.isdigit() and not raw.startswith("@"):
        q = raw.lower()
        for uid in _all_players_ids():
            try:
                ch = bot.get_chat(uid)
                if ch.first_name and ch.first_name.lower() == q:
                    target_id = uid
                    break
                if ch.username and ch.username.lower() == q:
                    target_id = uid
                    break
            except Exception:
                continue

    if target_id is None:
        bot.reply_to(message, f"❌ Игрок <b>{escape_html(raw)}</b> не найден.\nПопробуйте снова (или /cancel):")
        return

    # Если шли из модерации
    data = get_state_data(message.from_user.id)
    mod_action = data.get("mod_action")
    clear_state(message.from_user.id)

    if mod_action == "block":
        start_block_flow(message.chat.id, message.from_user.id, target_id)
        return

    show_player_menu(message.chat.id, target_id)

# ============ МЕНЮ ИГРОКА ============

def show_player_menu(chat_id: int, target_id: int, message_id: int = None):
    try:
        ch = bot.get_chat(target_id)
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

    statuses = []
    if is_blocked(target_id):
        reason = get_block_reason(target_id)
        statuses.append(f"🚫 Забанен ({escape_html(reason[:40])})")
    if not statuses:
        statuses.append("✅ Активен")
    status_text = "\n".join(statuses)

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

    markup = InlineKeyboardMarkup()
    markup.row(
        InlineKeyboardButton(text="💸 Монеты", callback_data=f"plr_field:{target_id}:coins"),
        InlineKeyboardButton(text="💎 Опыт", callback_data=f"plr_field:{target_id}:exp")
    )
    markup.row(
        InlineKeyboardButton(text="🃏 Выдать карту", callback_data=f"plr_give_card:{target_id}"),
        InlineKeyboardButton(text="🗑 Забрать карту", callback_data=f"plr_take_card:{target_id}")
    )
    markup.row(
        InlineKeyboardButton(text="📦 Инвентарь", callback_data=f"plr_inventory:{target_id}"),
        InlineKeyboardButton(text="📥 Экспорт JSON", callback_data=f"plr_export:{target_id}")
    )
    markup.row(
        InlineKeyboardButton(text="⚡ Прокачка", callback_data=f"plr_upg_menu:{target_id}"),
        InlineKeyboardButton(text="⭐ VIP", callback_data=f"plr_vip_menu:{target_id}")
    )
    markup.row(
        InlineKeyboardButton(text="⏱ Сброс КД карт", callback_data=f"plr_reset_cd:{target_id}"),
        InlineKeyboardButton(text="🎁 Сброс КД бонуса", callback_data=f"plr_reset_bonus:{target_id}")
    )
    markup.row(
        InlineKeyboardButton(text="⏱ Установить КД", callback_data=f"plr_set_cd:{target_id}"),
        InlineKeyboardButton(text="🏷 Изменить ник", callback_data=f"plr_set_nick:{target_id}")
    )
    markup.row(
        InlineKeyboardButton(text="💸 Штраф", callback_data=f"plr_fine:{target_id}"),
        InlineKeyboardButton(text="📦 Очистить инвентарь", callback_data=f"plr_clear_inv:{target_id}")
    )
    markup.add(InlineKeyboardButton(text="❄️ Снежинки", callback_data=f"plr_field:{target_id}:snowballs"),
               InlineKeyboardButton(text="🍊 Мандаринки", callback_data=f"plr_field:{target_id}:mandarins"))
    markup.add(InlineKeyboardButton(text="📜 История", callback_data=f"plr_hist:{target_id}"))
    markup.add(InlineKeyboardButton(text="🧹 Очистить игрока", callback_data=f"plr_wipe:{target_id}"))
    markup.add(InlineKeyboardButton(text="🗑 УДАЛИТЬ ВЕЗДЕ", callback_data=f"plr_delete:{target_id}"))
    markup.add(InlineKeyboardButton(text="🔙 Закрыть", callback_data="plr_close"))

    if message_id:
        if safe_edit_text(chat_id, message_id, text, markup):
            return
    bot.send_message(chat_id, text, reply_markup=markup)

# ============ РЕДАКТИРОВАНИЕ ПОЛЕЙ ИГРОКА ============

@bot.callback_query_handler(func=lambda call: call.data.startswith("plr_field:"))
def plr_field_start(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)

    try:
        _, target_str, field = call.data.split(":")
        target_id = int(target_str)
    except Exception:
        bot.send_message(call.message.chat.id, "❌ Ошибка")
        return

    if field not in ("coins", "exp", "snowballs", "mandarins"):
        bot.send_message(call.message.chat.id, "❌ Неверное поле")
        return

    set_state(call.from_user.id, S.PLAYER_WAITING_VALUE, plr_target=target_id, plr_field=field)
    
    cur_val = (user_coins.get(target_id, 0) if field == "coins" else user_exp.get(target_id, 0) if field == "exp"
               else winter_player(target_id).get(field, 0))
    label = {"coins": "💸 Монеты", "exp": "💎 Опыт", "snowballs": "❄️ Снежинки", "mandarins": "🍊 Мандаринки"}[field]
    
    bot.send_message(call.message.chat.id,
        f"{label}\n"
        f"Игрок: <code>{target_id}</code>\n"
        f"{THICK_LINE}\n"
        f"Сейчас: <b>{cur_val:,}</b>\n\n"
        f"Введите новое значение (≥0):\n\n<i>Отмена: /cancel</i>")


@bot.message_handler(func=check_state(S.PLAYER_WAITING_VALUE))
def plr_value_input(message):
    """
    Единый обработчик для: монеты, опыт, VIP-дата, установка КД, ник.
    """
    if not is_admin(message.from_user.id):
        clear_state(message.from_user.id)
        return
    if message.text and message.text.strip().lower() == "/cancel":
        clear_state(message.from_user.id)
        bot.reply_to(message, "❌ Отменено.")
        return

    data = get_state_data(message.from_user.id)
    target_id = data.get("plr_target")
    field = data.get("plr_field")

    if not target_id or not field:
        clear_state(message.from_user.id)
        bot.reply_to(message, "❌ Сессия истекла.")
        return

    # VIP до даты
    if field == "vip_date":
        if not message.text:
            bot.reply_to(message, "❌ Введите дату.")
            return
        try:
            dt = datetime.strptime(message.text.strip(), "%d.%m.%Y %H:%M").replace(tzinfo=MSK)
            if dt <= now_msk():
                bot.reply_to(message, "❌ Дата должна быть в будущем.")
                return
        except Exception:
            bot.reply_to(message, "❌ Формат: <code>ДД.ММ.ГГГГ ЧЧ:ММ</code>")
            return

        user_vip_promos[target_id] = {"expires_at": dt}
        save_vip_promos()
        log_action(message.from_user.id, "Выдал VIP до даты (админ)", f"{target_id} до {dt.isoformat()}")
        clear_state(message.from_user.id)

        bot.reply_to(message, f"✅ VIP для <code>{target_id}</code> до <b>{dt.strftime('%d.%m.%Y %H:%M')} МСК</b>")
        show_player_menu(message.chat.id, target_id)
        return

    # Установить КД
    if field == "set_cd":
        if not message.text:
            bot.reply_to(message, "❌ Введите число секунд.")
            return
        try:
            seconds = int(message.text.strip())
            if seconds < 0:
                raise ValueError
        except ValueError:
            bot.reply_to(message, "❌ Введите целое число секунд (≥0).")
            return

        if seconds == 0:
            user_cooldowns.pop(target_id, None)
        else:
            cd = get_cooldown_for_user(target_id)
            if cd <= 0:
                user_cooldowns[target_id] = now_msk()
            else:
                user_cooldowns[target_id] = now_msk() - timedelta(seconds=cd - seconds)
        save_user_cooldowns()
        log_action(message.from_user.id, "Установил КД (админ)", f"{target_id} = {seconds}с")
        clear_state(message.from_user.id)

        bot.reply_to(message, f"✅ Кулдаун карт для <code>{target_id}</code>: <b>{seconds} сек</b>")
        show_player_menu(message.chat.id, target_id)
        return

    # Кастомный ник
    if field == "nick":
        if not message.text:
            bot.reply_to(message, "❌ Введите ник текстом (или «-» для сброса).")
            return

        nick = message.text.strip()

        if nick == "-":
            hist = user_history.get(target_id, [])
            user_history[target_id] = [e for e in hist if e.get("action") != "Кастомный ник"]
            save_history()
            clear_state(message.from_user.id)
            bot.reply_to(message, "✅ Ник сброшен.")
            show_player_menu(message.chat.id, target_id)
            return

        if len(nick) > 32:
            bot.reply_to(message, "❌ Максимум 32 символа.")
            return

        log_action(target_id, "Кастомный ник", nick)
        save_history()
        clear_state(message.from_user.id)

        bot.reply_to(message, f"✅ Кастомный ник для <code>{target_id}</code>: <b>{escape_html(nick)}</b>")
        show_player_menu(message.chat.id, target_id)
        return

    # Монеты / Опыт
    try:
        val = int((message.text or "").strip())
        if val < 0:
            raise ValueError
    except Exception:
        bot.reply_to(message, "❌ Введите целое число ≥0.")
        return

    if field == "coins":
        user_coins[target_id] = val
        save_coins()
        label = "💸 Монеты"
    elif field == "exp":
        user_exp[target_id] = val
        save_exp()
        label = "💎 Опыт"
    elif field in ("snowballs", "mandarins"):
        winter_player(target_id)[field] = val
        save_winter()
        label = "❄️ Снежинки" if field == "snowballs" else "🍊 Мандаринки"
    else:
        clear_state(message.from_user.id)
        bot.reply_to(message, "❌ Неизвестное поле.")
        return

    log_action(message.from_user.id, "Изменил поле игрока", f"{target_id} {field}={val}")
    clear_state(message.from_user.id)

    bot.reply_to(message, f"✅ {label} игрока <code>{target_id}</code> → <b>{val:,}</b>")
    show_player_menu(message.chat.id, target_id)

# ============ ИНВЕНТАРЬ ИГРОКА (ПРОСМОТР) ============

@bot.callback_query_handler(func=lambda call: call.data.startswith("plr_inventory:"))
def plr_inventory(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    try:
        target_id = int(call.data.split(":", 1)[1])
    except Exception:
        bot.answer_callback_query(call.id, "❌ Ошибка")
        return
    bot.answer_callback_query(call.id)
    show_admin_player_inventory(call.message.chat.id, target_id, 0, message_id=call.message.message_id)


def show_admin_player_inventory(chat_id: int, target_id: int, page: int = 0, message_id: int = None):
    inv = _inventory_counts(target_id)
    if not inv:
        text = (
            f"📦 <b>ИНВЕНТАРЬ ИГРОКА</b>\n"
            f"🆔 <code>{target_id}</code>\n"
            f"{THICK_LINE}\n"
            f"📭 Пусто."
        )
        markup = InlineKeyboardMarkup()
        markup.add(InlineKeyboardButton(text="🔙 К игроку", callback_data=f"plr_back:{target_id}"))
        if message_id:
            if safe_edit_text(chat_id, message_id, text, markup):
                return
        bot.send_message(chat_id, text, reply_markup=markup)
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

    markup = InlineKeyboardMarkup()
    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton(text="◀️", callback_data=f"plr_inv_page:{target_id}:{page - 1}"))
    nav.append(InlineKeyboardButton(text=f"{page + 1}/{total_pages}", callback_data="plr_noop"))
    if page < total_pages - 1:
        nav.append(InlineKeyboardButton(text="▶️", callback_data=f"plr_inv_page:{target_id}:{page + 1}"))
    if nav:
        markup.row(*nav)
    markup.add(InlineKeyboardButton(text="🔙 К игроку", callback_data=f"plr_back:{target_id}"))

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

    if message_id:
        if safe_edit_text(chat_id, message_id, text, markup):
            return
    bot.send_message(chat_id, text, reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data.startswith("plr_inv_page:"))
def plr_inv_page(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    try:
        raw = call.data[len("plr_inv_page:"):]
        target_str, page_str = raw.split(":")
        target_id = int(target_str)
        page = int(page_str)
    except Exception:
        bot.answer_callback_query(call.id, "❌ Ошибка")
        return
    bot.answer_callback_query(call.id)
    show_admin_player_inventory(call.message.chat.id, target_id, page, message_id=call.message.message_id)

# ============ ВОЗВРАТ К ИГРОКУ ============

@bot.callback_query_handler(func=lambda call: call.data.startswith("plr_back:"))
def plr_back(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    target_id = int(call.data.split(":")[1])
    bot.answer_callback_query(call.id)
    try:
        bot.delete_message(call.message.chat.id, call.message.message_id)
    except Exception:
        pass
    show_player_menu(call.message.chat.id, target_id)


@bot.callback_query_handler(func=lambda call: call.data == "plr_noop")
def plr_noop(call):
    bot.answer_callback_query(call.id)

# ============ ВЫДАЧА / ЗАБОР КАРТ ============

@bot.callback_query_handler(func=lambda call: call.data.startswith("plr_give_card:"))
def plr_give_card(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)
    target_id = int(call.data.split(":")[1])
    set_state(call.from_user.id, "plr_card_picker", plr_target=target_id, plr_card_mode="give")
    show_player_card_picker(call.message.chat.id, call.from_user.id, 0, message_id=call.message.message_id)


@bot.callback_query_handler(func=lambda call: call.data.startswith("plr_take_card:"))
def plr_take_card(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    target_id = int(call.data.split(":")[1])
    if not user_cards.get(target_id):
        bot.answer_callback_query(call.id, "❌ У игрока нет карт", show_alert=True)
        return
    bot.answer_callback_query(call.id)
    set_state(call.from_user.id, "plr_card_picker", plr_target=target_id, plr_card_mode="take")
    show_player_card_picker(call.message.chat.id, call.from_user.id, 0, message_id=call.message.message_id)


def show_player_card_picker(chat_id: int, user_id: int, page: int = 0, message_id: int = None):
    data = get_state_data(user_id)
    target_id = data.get("plr_target")
    mode = data.get("plr_card_mode", "give")

    if mode == "give":
        pool = sorted(cards_db.keys())
    else:
        pool = sorted(set(user_cards.get(target_id, [])))

    if not pool:
        bot.send_message(chat_id, "📭 Нет карт.")
        return

    total = len(pool)
    total_pages = max(1, (total + PLAYER_CARDS_PER_PAGE - 1) // PLAYER_CARDS_PER_PAGE)
    page = max(0, min(page, total_pages - 1))
    start = page * PLAYER_CARDS_PER_PAGE
    page_items = pool[start:start + PLAYER_CARDS_PER_PAGE]

    markup = InlineKeyboardMarkup()
    for idx_in_page, card_name in enumerate(page_items):
        rarity = get_card_rarity(card_name)
        emoji = (get_rarity(rarity) or {}).get("emoji", "❔")
        icon = get_card_media_icon(card_name)
        global_idx = start + idx_in_page
        markup.add(InlineKeyboardButton(
            text=f"{icon} {emoji} {card_name} [{rarity}]",
            callback_data=f"plr_pick_card:{global_idx}",
        ))

    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton(text="◀️", callback_data=f"plr_card_page:{page - 1}"))
    nav.append(InlineKeyboardButton(text=f"{page + 1}/{total_pages}", callback_data="plr_noop"))
    if page < total_pages - 1:
        nav.append(InlineKeyboardButton(text="▶️", callback_data=f"plr_card_page:{page + 1}"))
    if nav:
        markup.row(*nav)
    markup.add(InlineKeyboardButton(text="🔙 К игроку", callback_data=f"plr_back:{target_id}"))

    title = "🃏 Выдать карту" if mode == "give" else "🗑 Забрать карту"
    text = (
        f"{title}\n{THICK_LINE}\n"
        f"Игрок: <code>{target_id}</code>\n"
        f"Карт: <b>{total}</b>"
    )
    if message_id:
        if safe_edit_text(chat_id, message_id, text, markup):
            return
    bot.send_message(chat_id, text, reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data.startswith("plr_card_page:"))
def plr_card_page(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    page = int(call.data.split(":")[1])
    bot.answer_callback_query(call.id)
    show_player_card_picker(call.message.chat.id, call.from_user.id, page, message_id=call.message.message_id)


@bot.callback_query_handler(func=lambda call: call.data.startswith("plr_pick_card:"))
def plr_pick_card(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return

    global_idx = int(call.data.split(":")[1])
    data = get_state_data(call.from_user.id)
    target_id = data.get("plr_target")
    mode = data.get("plr_card_mode", "give")

    if mode == "give":
        pool = sorted(cards_db.keys())
        if global_idx < 0 or global_idx >= len(pool):
            bot.answer_callback_query(call.id, "❌ Не найдено", show_alert=True)
            return
        card_name = pool[global_idx]
        user_cards.setdefault(target_id, []).append(card_name)
        save_user_cards()
        log_action(call.from_user.id, "Выдал карту (админ)", f"{card_name} → {target_id}")
        bot.answer_callback_query(call.id, f"✅ Выдана: {card_name}", show_alert=True)
    else:
        pool = sorted(set(user_cards.get(target_id, [])))
        if global_idx < 0 or global_idx >= len(pool):
            bot.answer_callback_query(call.id, "❌ Не найдено", show_alert=True)
            return
        card_name = pool[global_idx]
        if card_name in user_cards.get(target_id, []):
            user_cards[target_id].remove(card_name)
            save_user_cards()
            log_action(call.from_user.id, "Забрал карту (админ)", f"{card_name} ← {target_id}")
            bot.answer_callback_query(call.id, f"🗑 Забрана: {card_name}", show_alert=True)
        else:
            bot.answer_callback_query(call.id, "❌ Уже нет", show_alert=True)
            return

    show_player_card_picker(call.message.chat.id, call.from_user.id, 0, message_id=call.message.message_id)

# ============ ОЧИСТКА ИНВЕНТАРЯ ============

@bot.callback_query_handler(func=lambda call: call.data.startswith("plr_clear_inv:"))
def plr_clear_inv(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    target_id = int(call.data.split(":")[1])
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton(text="✅ Да, очистить", callback_data=f"plr_clear_inv_confirm:{target_id}"))
    markup.add(InlineKeyboardButton(text="❌ Отмена", callback_data=f"plr_back:{target_id}"))
    bot.send_message(call.message.chat.id,
        f"⚠️ Очистить инвентарь игрока <code>{target_id}</code>?\n"
        f"Карт: {len(user_cards.get(target_id, []))}",
        reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data.startswith("plr_clear_inv_confirm:"))
def plr_clear_inv_confirm(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    target_id = int(call.data.split(":")[1])
    count = len(user_cards.get(target_id, []))
    user_cards[target_id] = []
    save_user_cards()
    log_action(call.from_user.id, "Очистил инвентарь (админ)", f"{target_id}, {count} карт")
    bot.answer_callback_query(call.id, f"✅ Очищено {count} карт", show_alert=True)
    try:
        bot.delete_message(call.message.chat.id, call.message.message_id)
    except Exception:
        pass
    show_player_menu(call.message.chat.id, target_id)

# ============ ИСТОРИЯ ============

@bot.callback_query_handler(func=lambda call: call.data.startswith("plr_hist:"))
def plr_hist(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    target_id = int(call.data.split(":")[1])
    history = user_history.get(target_id, [])

    if not history:
        bot.answer_callback_query(call.id, "📭 История пуста", show_alert=True)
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

    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton(text="🔙 К игроку", callback_data=f"plr_back:{target_id}"))
    bot.answer_callback_query(call.id)
    bot.send_message(call.message.chat.id, text, reply_markup=markup)

# ============ ОЧИСТКА ИГРОКА ============

@bot.callback_query_handler(func=lambda call: call.data.startswith("plr_wipe:"))
def plr_wipe(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    target_id = int(call.data.split(":")[1])
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton(text="✅ Да, очистить", callback_data=f"plr_wipe_confirm:{target_id}"))
    markup.add(InlineKeyboardButton(text="❌ Отмена", callback_data=f"plr_back:{target_id}"))
    bot.send_message(call.message.chat.id,
        f"⚠️ <b>Очистить игрока <code>{target_id}</code>?</b>\n"
        f"{THICK_LINE}\n"
        f"Будут сброшены: монеты, опыт, карты, VIP, кулдауны, прокачка, бонус.\n"
        f"<b>Необратимо!</b>",
        reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data.startswith("plr_wipe_confirm:"))
def plr_wipe_confirm(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    target_id = int(call.data.split(":")[1])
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
    log_action(call.from_user.id, "Очистил игрока (админ)", str(target_id))
    bot.answer_callback_query(call.id, "✅ Игрок очищен", show_alert=True)
    try:
        bot.delete_message(call.message.chat.id, call.message.message_id)
    except Exception:
        pass
    show_player_menu(call.message.chat.id, target_id)

# ============ ПОЛНОЕ УДАЛЕНИЕ ============

@bot.callback_query_handler(func=lambda call: call.data.startswith("plr_delete:"))
def plr_delete(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    target_id = int(call.data.split(":")[1])
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton(text="✅ ДА, УДАЛИТЬ ВЕЗДЕ", callback_data=f"plr_delete_confirm:{target_id}"))
    markup.add(InlineKeyboardButton(text="❌ Отмена", callback_data=f"plr_back:{target_id}"))
    bot.send_message(call.message.chat.id,
        f"⚠️ <b>ПОЛНОЕ УДАЛЕНИЕ <code>{target_id}</code></b>\n"
        f"{THICK_LINE}\n"
        f"Удалятся ВСЕ данные игрока, включая историю.\n"
        f"<b>Необратимо!</b>",
        reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data.startswith("plr_delete_confirm:"))
def plr_delete_confirm(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    target_id = int(call.data.split(":")[1])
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
    log_action(call.from_user.id, "ПОЛНОЕ УДАЛЕНИЕ игрока (админ)", str(target_id))
    bot.answer_callback_query(call.id, "✅ Удалено", show_alert=True)
    try:
        bot.delete_message(call.message.chat.id, call.message.message_id)
    except Exception:
        pass


@bot.callback_query_handler(func=lambda call: call.data == "plr_close")
def plr_close(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id, "Закрыто")
    try:
        bot.delete_message(call.message.chat.id, call.message.message_id)
    except Exception:
        pass
        
        
# ============ АКТИВАЦИЯ ПРОМОКОДА ИГРОКОМ ============

@bot.message_handler(commands=['promo'])
@bot.message_handler(func=lambda m: m.text and re.match(r"^(промо|промокод|промик)\b", m.text.lower()))
def promo_user_command(message):
    global promo_codes, _last_web_promo_sync
    if GITHUB_TOKEN and GITHUB_REPO and time.time() - _last_web_promo_sync > 25:
        latest = github_get_file(PROMO_FILE)
        if latest and isinstance(latest[0], dict):
            promo_codes = latest[0]
        _last_web_promo_sync = time.time()
    if not is_feature_enabled("promo", message.from_user.id):
        return
    try:
        user_id = message.from_user.id
        log_activity(user_id)

        raw = (message.text or "").replace("#", " ")
        args = [a for a in raw.split() if a]

        if len(args) < 2:
            bot.reply_to(message,
                f"🎁 <b>Активация промокода:</b>\n"
                f"<blockquote>промо #название</blockquote>\n\n"
                f"<i>Пример: промокод <b>#СТАРТ</b></i>")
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
            bot.reply_to(message, f"❌ Промокод «{code}» не найден!")
            return

        # Срок действия
        expires_at = promo.get("expires_at")
        if expires_at:
            try:
                if now_msk() > parse_dt(expires_at):
                    bot.reply_to(message, "❌ Срок действия промокода истёк!")
                    return
            except Exception:
                pass

        # Время работы
        time_from = promo.get("time_from")
        time_to = promo.get("time_to")
        if time_from and time_to:
            now_time = now_msk().strftime("%H:%M")
            if not (time_from <= now_time <= time_to):
                bot.reply_to(message,
                    f"❌ Промокод работает только с <b>{time_from}</b> до <b>{time_to}</b>.")
                return

        # Лимит активаций
        max_activations = promo.get("activations", 1)
        used_count = promo.get("used", 0)
        if used_count >= max_activations:
            bot.reply_to(message, "❌ Лимит активаций промокода исчерпан!")
            return

        # Лимит на пользователя
        user_limit = promo.get("per_user_limit", 1)
        if isinstance(promo.get("used_by"), list):
            user_activations = promo["used_by"].count(user_id)
        else:
            user_activations = 1 if user_id in (promo.get("used_by") or []) else 0

        if user_activations >= user_limit:
            bot.reply_to(message, "❌ Вы уже использовали этот промокод!")
            return

        # Ютуберский — 1 раз в жизни
        if promo.get("youtuber") and user_id in youtuber_activated_by:
            bot.reply_to(message,
                "❌ <b>Вы уже получили ранее ютуберский промокод!</b>\n\n"
                "Вы можете активировать промокод другого ютубера после удаления предыдущего.")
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

        snow, mand = int(promo.get("snowballs", 0) or 0), int(promo.get("mandarins", 0) or 0)
        if snow or mand:
            wp = winter_player(user_id)
            wp["snowballs"] += snow
            wp["mandarins"] += mand
            save_winter()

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
        if snow > 0:
            lines.append(f"  ❄️ <b>+{snow:,}</b> снежинок")
        if mand > 0:
            lines.append(f"  🍊 <b>+{mand:,}</b> мандаринок")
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

        bot.reply_to(message,
            f"🎉 <b>ПРОМОКОД АКТИВИРОВАН!</b>\n"
            f"{THICK_LINE}\n"
            f"🎁 Код: <code>{actual_code}</code>\n"
            f"{THICK_LINE}\n"
            f"📦 <b>Вам выдано:</b>\n"
            f"<blockquote>{rewards_text}</blockquote>\n"
            f"{THICK_LINE}\n"
            f"🔁 Использован: <b>{used_now}/{activations}</b>"
            f"{yt_block}")

    except Exception as e:
        print(f"[PROMO] Ошибка: {e}")
        try:
            bot.reply_to(message, f"❌ Ошибка: {e}")
        except Exception:
            pass

# ============ ПРОМО-АДМИН: МЕНЮ ============

@bot.callback_query_handler(func=lambda call: call.data == "adm_promo_menu")
def adm_promo_menu(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)

    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton(text="➕ Создать промо", callback_data="pb:new"))
    markup.add(InlineKeyboardButton(text="📊 Статистика", callback_data="adm_promo_stats"))
    markup.add(InlineKeyboardButton(text="📝 Редактор", callback_data="adm_promo_editor"))
    markup.add(InlineKeyboardButton(text="🗑 Удалить", callback_data="adm_promo_delete"))
    markup.add(InlineKeyboardButton(text="🔙 Назад", callback_data="adm_back"))

    safe_edit_text(call.message.chat.id, call.message.message_id,
        f"🎁 <b>ПРОМОКОДЫ</b>\n{THICK_LINE}\nВсего: <b>{len(promo_codes)}</b>",
        markup)

# ============ СОЗДАНИЕ ПРОМОКОДА ============

@bot.callback_query_handler(func=lambda call: call.data == "adm_promo_create")
def adm_promo_create(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)
    set_state(call.from_user.id, S.NEW_PROMO_CODE)
    bot.send_message(call.message.chat.id,
        f"🎁 <b>Создание промокода</b>\n{THICK_LINE}\n"
        f"Введите <b>код</b> (без #, например: SUMMER2026):\n\n"
        f"<i>Отмена: /cancel</i>")


@bot.message_handler(func=check_state(S.NEW_PROMO_CODE))
def np_code(message):
    if not is_admin(message.from_user.id):
        clear_state(message.from_user.id)
        return
    if message.text and message.text.strip().lower() == "/cancel":
        clear_state(message.from_user.id)
        bot.reply_to(message, "❌ Отменено.")
        return
    if not message.text:
        bot.reply_to(message, "❌ Введите код.")
        return

    code = message.text.strip().upper().lstrip("#")
    if code in promo_codes:
        bot.reply_to(message, f"❌ Промокод «{code}» уже есть. Введите другой:")
        return

    set_state(message.from_user.id, S.NEW_PROMO_COINS,
              promo_code=code, coins=0, exp=0, vip_days=0,
              activations=1, per_user_limit=1, youtuber=False,
              expires_at=None, time_from=None, time_to=None, cards=[])
    
    bot.reply_to(message,
        f"✅ Код: <code>{code}</code>\n{THICK_LINE}\n"
        f"💸 <b>Сколько монет?</b>\nВведите число (или 0):\n\n<i>/cancel</i>")


@bot.message_handler(func=check_state(S.NEW_PROMO_COINS))
def np_coins(message):
    if not is_admin(message.from_user.id):
        clear_state(message.from_user.id)
        return
    if message.text and message.text.strip().lower() == "/cancel":
        clear_state(message.from_user.id)
        bot.reply_to(message, "❌ Отменено.")
        return
    try:
        val = int((message.text or "").strip())
        if val < 0:
            raise ValueError
    except Exception:
        bot.reply_to(message, "❌ Введите число ≥0.")
        return

    update_state_data(message.from_user.id, coins=val)
    set_state(message.from_user.id, S.NEW_PROMO_EXP, **get_state_data(message.from_user.id))
    bot.reply_to(message,
        f"💎 <b>Сколько опыта?</b>\nВведите число (или 0):\n\n<i>/cancel</i>")


@bot.message_handler(func=check_state(S.NEW_PROMO_EXP))
def np_exp(message):
    if not is_admin(message.from_user.id):
        clear_state(message.from_user.id)
        return
    if message.text and message.text.strip().lower() == "/cancel":
        clear_state(message.from_user.id)
        bot.reply_to(message, "❌ Отменено.")
        return
    try:
        val = int((message.text or "").strip())
        if val < 0:
            raise ValueError
    except Exception:
        bot.reply_to(message, "❌ Введите число ≥0.")
        return

    update_state_data(message.from_user.id, exp=val)
    set_state(message.from_user.id, S.NEW_PROMO_VIP_DAYS, **get_state_data(message.from_user.id))
    bot.reply_to(message,
        f"⭐ <b>Сколько дней VIP?</b>\nВведите число (0 = без VIP):\n\n<i>/cancel</i>")


@bot.message_handler(func=check_state(S.NEW_PROMO_VIP_DAYS))
def np_vip_days(message):
    if not is_admin(message.from_user.id):
        clear_state(message.from_user.id)
        return
    if message.text and message.text.strip().lower() == "/cancel":
        clear_state(message.from_user.id)
        bot.reply_to(message, "❌ Отменено.")
        return
    try:
        val = int((message.text or "").strip())
        if val < 0:
            raise ValueError
    except Exception:
        bot.reply_to(message, "❌ Введите число ≥0.")
        return

    update_state_data(message.from_user.id, vip_days=val)
    set_state(message.from_user.id, S.NEW_PROMO_ACTIVATIONS, **get_state_data(message.from_user.id))
    bot.reply_to(message,
        f"🔁 <b>Сколько активаций разрешено?</b>\n"
        f"(общий лимит, ≥1)\n\nВведите число:\n\n<i>/cancel</i>")


@bot.message_handler(func=check_state(S.NEW_PROMO_ACTIVATIONS))
def np_activations(message):
    if not is_admin(message.from_user.id):
        clear_state(message.from_user.id)
        return
    if message.text and message.text.strip().lower() == "/cancel":
        clear_state(message.from_user.id)
        bot.reply_to(message, "❌ Отменено.")
        return
    try:
        val = int((message.text or "").strip())
        if val < 1:
            raise ValueError
    except Exception:
        bot.reply_to(message, "❌ Введите число ≥1.")
        return

    update_state_data(message.from_user.id, activations=val)
    set_state(message.from_user.id, S.NEW_PROMO_CARDS, **get_state_data(message.from_user.id))
    show_promo_card_picker(message.chat.id, message.from_user.id, 0)

# ============ ВЫБОР КАРТ ДЛЯ ПРОМОКОДА ============

def show_promo_card_picker(chat_id: int, user_id: int, page: int = 0, message_id: int = None):
    if not cards_db:
        bot.send_message(chat_id, "📭 База карт пуста. Пропускаю шаг.")
        set_state(user_id, S.NEW_PROMO_DATE, **get_state_data(user_id))
        markup = InlineKeyboardMarkup()
        markup.add(InlineKeyboardButton(text="⏭ Пропустить", callback_data="np_skip_date"))
        bot.send_message(chat_id,
            f"📅 <b>Дата окончания</b>\n"
            f"Введите <code>ДД.ММ.ГГГГ</code> или «Пропустить»:\n\n<i>/cancel</i>",
            reply_markup=markup)
        return

    data = get_state_data(user_id)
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

    markup = InlineKeyboardMarkup()
    for idx_in_page, card_name in enumerate(page_items):
        rarity = get_card_rarity(card_name)
        info = get_rarity(rarity) or {}
        emoji = info.get("emoji", "❔")
        icon = get_card_media_icon(card_name)
        mark = "✅" if card_name in selected else "➕"
        global_idx = start + idx_in_page
        markup.add(InlineKeyboardButton(
            text=f"{mark} {icon} {emoji} {card_name} [{rarity}]",
            callback_data=f"promo_cards_pick:{global_idx}",
        ))

    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton(text="◀️", callback_data=f"promo_cards_page:{page - 1}"))
    nav.append(InlineKeyboardButton(text=f"{page + 1}/{total_pages}", callback_data="promo_cards_noop"))
    if page < total_pages - 1:
        nav.append(InlineKeyboardButton(text="▶️", callback_data=f"promo_cards_page:{page + 1}"))
    if nav:
        markup.row(*nav)

    markup.add(InlineKeyboardButton(
        text=f"✅ Готово ({len(selected)} карт)",
        callback_data="promo_cards_done",
    ))
    markup.add(InlineKeyboardButton(text="🔙 Отмена", callback_data="promo_cards_cancel"))

    text = (
        f"🃏 <b>Выбор карт для промокода</b>\n"
        f"{THICK_LINE}\n"
        f"✅ — выбрана, ➕ — можно добавить\n"
        f"Выбрано: <b>{len(selected)}</b>\n"
        f"{THICK_LINE}\n"
        f"Нажмите на карту, чтобы добавить/убрать:"
    )
    if message_id:
        if safe_edit_text(chat_id, message_id, text, markup):
            return
    bot.send_message(chat_id, text, reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data == "promo_cards_noop")
def promo_cards_noop(call):
    bot.answer_callback_query(call.id)


@bot.callback_query_handler(func=lambda call: call.data.startswith("promo_cards_page:"))
def promo_cards_page(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    try:
        page = int(call.data.split(":", 1)[1])
    except Exception:
        bot.answer_callback_query(call.id, "❌ Ошибка")
        return
    bot.answer_callback_query(call.id)
    show_promo_card_picker(call.message.chat.id, call.from_user.id, page, message_id=call.message.message_id)


@bot.callback_query_handler(func=lambda call: call.data.startswith("promo_cards_pick:"))
def promo_cards_pick(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return

    try:
        global_idx = int(call.data.split(":", 1)[1])
    except Exception:
        bot.answer_callback_query(call.id, "❌ Ошибка")
        return

    rarities_order = list(get_rarities().keys())
    rarity_index = {name: i for i, name in enumerate(rarities_order)}

    def sort_key(card_name: str):
        r = get_card_rarity(card_name)
        return (-rarity_index.get(r, 999), card_name)

    all_cards = sorted(cards_db.keys(), key=sort_key)
    if global_idx < 0 or global_idx >= len(all_cards):
        bot.answer_callback_query(call.id, "❌ Карта не найдена", show_alert=True)
        return

    card_name = all_cards[global_idx]
    data = get_state_data(call.from_user.id)
    selected = list(data.get("cards", []))

    if card_name in selected:
        selected.remove(card_name)
        bot.answer_callback_query(call.id, f"➖ Убрана: {card_name}")
    else:
        selected.append(card_name)
        bot.answer_callback_query(call.id, f"➕ Добавлена: {card_name}")

    update_state_data(call.from_user.id, cards=selected)
    show_promo_card_picker(call.message.chat.id, call.from_user.id, 0, message_id=call.message.message_id)


@bot.callback_query_handler(func=lambda call: call.data == "promo_cards_done")
def promo_cards_done(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)

    data = get_state_data(call.from_user.id)
    selected = data.get("cards", [])

    try:
        bot.delete_message(call.message.chat.id, call.message.message_id)
    except Exception:
        pass

    set_state(call.from_user.id, S.NEW_PROMO_DATE, **get_state_data(call.from_user.id))
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton(text="⏭ Пропустить", callback_data="np_skip_date"))
    bot.send_message(call.message.chat.id,
        f"✅ Карт выбрано: <b>{len(selected)}</b>\n{THICK_LINE}\n"
        f"📅 <b>Дата окончания</b>\n"
        f"Введите <code>ДД.ММ.ГГГГ</code> или нажмите «Пропустить»:\n\n<i>/cancel</i>",
        reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data == "promo_cards_cancel")
def promo_cards_cancel(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)
    clear_state(call.from_user.id)
    try:
        bot.delete_message(call.message.chat.id, call.message.message_id)
    except Exception:
        pass
    bot.send_message(call.message.chat.id, "❌ Создание промокода отменено.")

# ============ ДАТА И ВРЕМЯ ============

@bot.callback_query_handler(func=lambda call: call.data == "np_skip_date")
def np_skip_date(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)
    update_state_data(call.from_user.id, expires_at=None)
    set_state(call.from_user.id, S.NEW_PROMO_TIME, **get_state_data(call.from_user.id))
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton(text="⏭ Пропустить", callback_data="np_skip_time"))
    bot.send_message(call.message.chat.id,
        f"⏰ <b>Время работы</b>\n"
        f"Введите <code>ЧЧ:ММ ЧЧ:ММ</code> (например: <code>10:00 22:00</code>),\n"
        f"или «Пропустить»:\n\n<i>/cancel</i>",
        reply_markup=markup)


@bot.message_handler(func=check_state(S.NEW_PROMO_DATE))
def np_date(message):
    if not is_admin(message.from_user.id):
        clear_state(message.from_user.id)
        return
    if message.text and message.text.strip().lower() == "/cancel":
        clear_state(message.from_user.id)
        bot.reply_to(message, "❌ Отменено.")
        return
    try:
        dt = datetime.strptime((message.text or "").strip(), "%d.%m.%Y").replace(tzinfo=MSK)
    except Exception:
        bot.reply_to(message, "❌ Неверный формат. Введите ДД.ММ.ГГГГ или нажмите «Пропустить».")
        return

    update_state_data(message.from_user.id, expires_at=dt.isoformat())
    set_state(message.from_user.id, S.NEW_PROMO_TIME, **get_state_data(message.from_user.id))
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton(text="⏭ Пропустить", callback_data="np_skip_time"))
    bot.reply_to(message,
        f"⏰ <b>Время работы</b>\n"
        f"Введите <code>ЧЧ:ММ ЧЧ:ММ</code> или «Пропустить»:\n\n<i>/cancel</i>",
        reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data == "np_skip_time")
def np_skip_time(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)
    update_state_data(call.from_user.id, time_from=None, time_to=None)
    finalize_new_promo(call.message.chat.id, call.from_user.id)


@bot.message_handler(func=check_state(S.NEW_PROMO_TIME))
def np_time(message):
    if not is_admin(message.from_user.id):
        clear_state(message.from_user.id)
        return
    if message.text and message.text.strip().lower() == "/cancel":
        clear_state(message.from_user.id)
        bot.reply_to(message, "❌ Отменено.")
        return

    parts = (message.text or "").strip().split()
    if len(parts) != 2:
        bot.reply_to(message, "❌ Формат: ЧЧ:ММ ЧЧ:ММ или «Пропустить».")
        return
    try:
        datetime.strptime(parts[0], "%H:%M")
        datetime.strptime(parts[1], "%H:%M")
    except Exception:
        bot.reply_to(message, "❌ Неверный формат времени.")
        return

    update_state_data(message.from_user.id, time_from=parts[0], time_to=parts[1])
    finalize_new_promo(message.chat.id, message.from_user.id)

# ============ ФИНАЛИЗАЦИЯ ПРОМОКОДА + QR ============

def finalize_new_promo(chat_id: int, user_id: int):
    data = get_state_data(user_id)
    clear_state(user_id)

    code = data.get("promo_code")
    if not code:
        bot.send_message(chat_id, "❌ Сессия истекла.")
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
            bot.send_photo(chat_id, qr_file, caption=caption)
            return
        except Exception as e:
            print(f"[QR] Ошибка отправки: {e}")

    bot.send_message(chat_id, caption)

# ============ ПРОМО-СТАТИСТИКА ============

@bot.callback_query_handler(func=lambda call: call.data == "adm_promo_stats")
def adm_promo_stats(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)

    if not promo_codes:
        bot.send_message(call.message.chat.id, "📭 Промокодов нет.")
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
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton(text="🔙 Назад", callback_data="adm_promo_menu"))
    bot.send_message(call.message.chat.id, text, reply_markup=markup)

# ============ ПРОМО-РЕДАКТОР (СПИСОК) ============

@bot.callback_query_handler(func=lambda call: call.data == "adm_promo_editor")
def adm_promo_editor(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)

    if not promo_codes:
        bot.send_message(call.message.chat.id, "📭 Промокодов нет.")
        return

    markup = InlineKeyboardMarkup()
    for code in sorted(promo_codes.keys()):
        markup.add(InlineKeyboardButton(
            text=f"✏️ {code}",
            callback_data=f"adm_promo_edit:{code}",
        ))
    markup.add(InlineKeyboardButton(text="🔙 Назад", callback_data="adm_promo_menu"))

    bot.send_message(call.message.chat.id,
        f"📝 <b>РЕДАКТОР ПРОМОКОДОВ</b>\n{THICK_LINE}\n"
        f"Выберите для редактирования:",
        reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data.startswith("adm_promo_edit:"))
def adm_promo_edit(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)

    code = call.data.split(":", 1)[1]
    if code not in promo_codes:
        bot.send_message(call.message.chat.id, "❌ Не найден.")
        return

    pending_promo_edit[call.from_user.id] = code
    show_promo_edit(call.message.chat.id, call.from_user.id, call.message.message_id)


def show_promo_edit(chat_id: int, user_id: int, message_id: int):
    code = pending_promo_edit.get(user_id)
    if not code or code not in promo_codes:
        bot.send_message(chat_id, "❌ Сессия истекла.")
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

    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton(text="💸 Монеты", callback_data="pm_edit_coins"))
    markup.add(InlineKeyboardButton(text="💎 Опыт", callback_data="pm_edit_exp"))
    markup.add(InlineKeyboardButton(text="⭐ VIP дни", callback_data="pm_edit_vip"))
    markup.add(InlineKeyboardButton(text="🔁 Активации", callback_data="pm_edit_acts"))
    markup.add(InlineKeyboardButton(text="👤 На игрока", callback_data="pm_edit_per_user"))
    markup.add(InlineKeyboardButton(text="🎬 Ютубер", callback_data="pm_edit_yt"))
    markup.add(InlineKeyboardButton(text="📅 Дата", callback_data="pm_edit_date"))
    markup.add(InlineKeyboardButton(text="⏰ Время", callback_data="pm_edit_time"))
    markup.add(InlineKeyboardButton(text="🃏 Карты", callback_data="pm_edit_cards"))
    markup.add(InlineKeyboardButton(text="♻️ Сбросить used_by", callback_data="pm_edit_reset_used"))
    markup.add(InlineKeyboardButton(text="🔙 К списку", callback_data="adm_promo_editor"))

    if not safe_edit_text(chat_id, message_id, text, markup):
        bot.send_message(chat_id, text, reply_markup=markup)

# ============ РЕДАКТИРОВАНИЕ ПОЛЕЙ ПРОМО ============

@bot.callback_query_handler(func=lambda call: call.data.startswith("pm_edit_"))
def pm_edit_field(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return

    field = call.data.replace("pm_edit_", "")
    code = pending_promo_edit.get(call.from_user.id)

    if not code or code not in promo_codes:
        bot.answer_callback_query(call.id, "❌ Сессия истекла", show_alert=True)
        return

    if field == "yt":
        promo_codes[code]["youtuber"] = not promo_codes[code].get("youtuber", False)
        save_promos()
        bot.answer_callback_query(call.id, "✅ Переключено")
        show_promo_edit(call.message.chat.id, call.from_user.id, call.message.message_id)
        return

    if field == "reset_used":
        promo_codes[code]["used_by"] = []
        promo_codes[code]["used"] = 0
        save_promos()
        bot.answer_callback_query(call.id, "✅ used_by и счётчик сброшены", show_alert=True)
        show_promo_edit(call.message.chat.id, call.from_user.id, call.message.message_id)
        return

    if field == "cards":
        bot.answer_callback_query(call.id)
        set_state(call.from_user.id, "pm_cards_mode")
        show_promo_edit_cards_picker(call.message.chat.id, code, 0, message_id=call.message.message_id)
        return

    bot.answer_callback_query(call.id)
    set_state(call.from_user.id, S.PROMO_EDIT_VALUE, pm_field=field)

    prompts = {
        "coins": "💸 Сколько монет? (число)",
        "exp":   "💎 Сколько опыта? (число)",
        "vip":   "⭐ Сколько дней VIP? (число)",
        "acts":  "🔁 Сколько активаций? (≥1)",
        "per_user": "👤 Сколько раз на 1 игрока? (≥1)",
        "date":  "📅 Дата окончания: <code>ДД.ММ.ГГГГ</code> или «нет»",
        "time":  "⏰ Время: <code>ЧЧ:ММ ЧЧ:ММ</code> или «весь день»",
    }
    bot.send_message(call.message.chat.id,
        f"✏️ {prompts.get(field, 'Введите значение:')}\n\n<i>/cancel</i>")


@bot.message_handler(func=check_state(S.PROMO_EDIT_VALUE))
def pm_edit_value(message):
    if not is_admin(message.from_user.id):
        clear_state(message.from_user.id)
        return
    if message.text and message.text.strip().lower() == "/cancel":
        clear_state(message.from_user.id)
        bot.reply_to(message, "❌ Отменено.")
        return

    data = get_state_data(message.from_user.id)
    field = data.get("pm_field")
    code = pending_promo_edit.get(message.from_user.id)
    clear_state(message.from_user.id)

    if not code or code not in promo_codes:
        bot.reply_to(message, "❌ Сессия истекла.")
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
            bot.reply_to(message, "❌ Неизвестное поле.")
            return
    except Exception:
        bot.reply_to(message, "❌ Неверное значение.")
        return

    save_promos()
    bot.reply_to(message, f"✅ Обновлено: {field}")

# ============ РЕДАКТОР КАРТ В ПРОМО ============

def show_promo_edit_cards_picker(chat_id: int, code: str, page: int = 0, message_id: int = None):
    if code not in promo_codes:
        return
    if not cards_db:
        bot.send_message(chat_id, "📭 База карт пуста.")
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

    markup = InlineKeyboardMarkup()
    for idx_in_page, card_name in enumerate(page_items):
        rarity = get_card_rarity(card_name)
        info = get_rarity(rarity) or {}
        emoji = info.get("emoji", "❔")
        icon = get_card_media_icon(card_name)
        mark = "✅" if card_name in selected else "➕"
        global_idx = start + idx_in_page
        markup.add(InlineKeyboardButton(
            text=f"{mark} {icon} {emoji} {card_name} [{rarity}]",
            callback_data=f"pm_cards_pick:{global_idx}",
        ))

    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton(text="◀️", callback_data=f"pm_cards_page:{page - 1}"))
    nav.append(InlineKeyboardButton(text=f"{page + 1}/{total_pages}", callback_data="pm_cards_noop"))
    if page < total_pages - 1:
        nav.append(InlineKeyboardButton(text="▶️", callback_data=f"pm_cards_page:{page + 1}"))
    if nav:
        markup.row(*nav)

    markup.add(InlineKeyboardButton(text="🔙 К промокоду", callback_data="pm_cards_back"))

    text = (
        f"🃏 <b>Карты промокода <code>{code}</code></b>\n"
        f"{THICK_LINE}\n"
        f"✅ — включена, ➕ — можно добавить\n"
        f"Выбрано: <b>{len(selected)}</b>\n"
        f"{THICK_LINE}\n"
        f"Нажмите, чтобы добавить/убрать:"
    )
    if message_id:
        if safe_edit_text(chat_id, message_id, text, markup):
            return
    bot.send_message(chat_id, text, reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data == "pm_cards_noop")
def pm_cards_noop(call):
    bot.answer_callback_query(call.id)


@bot.callback_query_handler(func=lambda call: call.data.startswith("pm_cards_page:"))
def pm_cards_page(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    code = pending_promo_edit.get(call.from_user.id)
    if not code:
        bot.answer_callback_query(call.id, "❌ Сессия истекла")
        return
    try:
        page = int(call.data.split(":", 1)[1])
    except Exception:
        bot.answer_callback_query(call.id, "❌ Ошибка")
        return
    bot.answer_callback_query(call.id)
    show_promo_edit_cards_picker(call.message.chat.id, code, page, message_id=call.message.message_id)


@bot.callback_query_handler(func=lambda call: call.data.startswith("pm_cards_pick:"))
def pm_cards_pick(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    code = pending_promo_edit.get(call.from_user.id)
    if not code or code not in promo_codes:
        bot.answer_callback_query(call.id, "❌ Сессия истекла")
        return

    try:
        global_idx = int(call.data.split(":", 1)[1])
    except Exception:
        bot.answer_callback_query(call.id, "❌ Ошибка")
        return

    rarities_order = list(get_rarities().keys())
    rarity_index = {name: i for i, name in enumerate(rarities_order)}

    def sort_key(card_name: str):
        r = get_card_rarity(card_name)
        return (-rarity_index.get(r, 999), card_name)

    all_cards = sorted(cards_db.keys(), key=sort_key)
    if global_idx < 0 or global_idx >= len(all_cards):
        bot.answer_callback_query(call.id, "❌ Карта не найдена", show_alert=True)
        return

    card_name = all_cards[global_idx]
    selected = list(promo_codes[code].get("cards", []))

    if card_name in selected:
        selected.remove(card_name)
        bot.answer_callback_query(call.id, f"➖ Убрана: {card_name}")
    else:
        selected.append(card_name)
        bot.answer_callback_query(call.id, f"➕ Добавлена: {card_name}")

    promo_codes[code]["cards"] = selected
    promo_codes[code].pop("card", None)
    save_promos()

    show_promo_edit_cards_picker(call.message.chat.id, code, 0, message_id=call.message.message_id)


@bot.callback_query_handler(func=lambda call: call.data == "pm_cards_back")
def pm_cards_back(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    code = pending_promo_edit.get(call.from_user.id)
    bot.answer_callback_query(call.id)
    if code and code in promo_codes:
        show_promo_edit(call.message.chat.id, call.from_user.id, call.message.message_id)
        
        
# ============ УДАЛЕНИЕ ПРОМО ============

@bot.callback_query_handler(func=lambda call: call.data == "adm_promo_delete")
def adm_promo_delete(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)

    if not promo_codes:
        bot.send_message(call.message.chat.id, "📭 Промокодов нет.")
        return

    markup = InlineKeyboardMarkup()
    for code in sorted(promo_codes.keys()):
        markup.add(InlineKeyboardButton(
            text=f"🗑 {code}",
            callback_data=f"adm_promo_del:{code}",
        ))
    markup.add(InlineKeyboardButton(text="🔙 Назад", callback_data="adm_promo_menu"))

    bot.send_message(call.message.chat.id,
        f"🗑 <b>УДАЛЕНИЕ ПРОМОКОДОВ</b>\n{THICK_LINE}\n"
        f"Выберите для удаления:",
        reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data.startswith("adm_promo_del:"))
def adm_promo_del(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return

    code = call.data.split(":", 1)[1]
    if code not in promo_codes:
        bot.answer_callback_query(call.id, "❌ Не найден")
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

        for uid in set(used_by):
            try:
                bot.send_message(uid,
                    f"🎬 <b>Ютуберский промокод удалён</b>\n"
                    f"<code>{code}</code>\n\n"
                    f"Теперь вы можете активировать новый.")
            except Exception:
                pass

    bot.answer_callback_query(call.id, f"✅ Удалён (сброшено: {removed})", show_alert=True)
    adm_promo_delete(call)
    
    
# ============ VIP-АДМИН: ГЛАВНОЕ МЕНЮ ============

@bot.callback_query_handler(func=lambda call: call.data == "adm_vip_menu")
def adm_vip_menu(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)

    total_vip = len(user_vip) + len(user_vip_promos)
    text = (
        f"⭐ <b>VIP</b>\n"
        f"{THICK_LINE}\n"
        f"👥 Всего с VIP: <b>{total_vip}</b>\n"
        f"💎 Вечных: <b>{len(user_vip)}</b>\n"
        f"⏱ Временных: <b>{len(user_vip_promos)}</b>\n"
        f"{THICK_LINE}"
    )
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton(text="✅ Выдать VIP", callback_data="adm_vip_give"))
    markup.add(InlineKeyboardButton(text="❌ Забрать VIP", callback_data="adm_vip_take"))
    markup.add(InlineKeyboardButton(text="⭐ Настройки VIP", callback_data="adm_set_vip"))
    markup.add(InlineKeyboardButton(text="🔙 Назад", callback_data="adm_back"))
    safe_edit_text(call.message.chat.id, call.message.message_id, text, markup)


@bot.callback_query_handler(func=lambda call: call.data == "adm_vip_give")
def adm_vip_give(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)
    set_state(call.from_user.id, S.VIP_WAITING_USER, vip_action="give")
    bot.send_message(call.message.chat.id,
        f"⭐ <b>Выдать VIP</b>\n{THICK_LINE}\n"
        f"Отправьте <b>ID</b> или <b>@username</b> игрока.\n\n<i>Отмена: /cancel</i>")


@bot.callback_query_handler(func=lambda call: call.data == "adm_vip_take")
def adm_vip_take(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)
    set_state(call.from_user.id, S.VIP_WAITING_USER, vip_action="take")
    bot.send_message(call.message.chat.id,
        f"⭐ <b>Забрать VIP</b>\n{THICK_LINE}\n"
        f"Отправьте <b>ID</b> или <b>@username</b> игрока.\n\n<i>Отмена: /cancel</i>")


def _resolve_target_id(raw: str):
    """Понимает ID и @username."""
    raw = raw.strip()
    try:
        return int(raw)
    except ValueError:
        pass
    if raw.startswith("@"):
        try:
            ch = bot.get_chat(raw)
            return ch.id
        except Exception as e:
            print(f"[RESOLVE] @{raw}: {e}")
    return None


@bot.message_handler(func=check_state(S.VIP_WAITING_USER))
def adm_vip_user_id(message):
    if not is_admin(message.from_user.id):
        clear_state(message.from_user.id)
        return
    if message.text and message.text.strip().lower() == "/cancel":
        clear_state(message.from_user.id)
        bot.reply_to(message, "❌ Отменено.")
        return
    if not message.text:
        bot.reply_to(message, "❌ Введите ID или @username.")
        return

    target_id = _resolve_target_id(message.text)

    if not target_id:
        bot.reply_to(message, "❌ Не удалось определить игрока. Попробуйте снова (или /cancel):")
        return

    data = get_state_data(message.from_user.id)
    action = data.get("vip_action")

    if action == "take":
        clear_state(message.from_user.id)
        had = target_id in user_vip or target_id in user_vip_promos
        user_vip.pop(target_id, None)
        user_vip_promos.pop(target_id, None)
        save_vip()
        save_vip_promos()

        if had:
            log_action(message.from_user.id, "Забрал VIP (админ)", str(target_id))
            bot.reply_to(message, f"✅ <b>VIP забран</b>\n{THICK_LINE}\n🆔 <code>{target_id}</code>")
        else:
            bot.reply_to(message, f"⚠️ У <code>{target_id}</code> не было VIP.")
        return

    update_state_data(message.from_user.id, target_id=target_id)
    set_state(message.from_user.id, S.VIP_WAITING_DAYS, **get_state_data(message.from_user.id))
    
    bot.reply_to(message,
        f"⭐ <b>Сколько дней VIP?</b>\n{THICK_LINE}\n"
        f"🆔 Игрок: <code>{target_id}</code>\n\n"
        f"Введите количество дней (например: <code>30</code>)\n"
        f"Или «0» — VIP навсегда.\n\n<i>Отмена: /cancel</i>")


@bot.message_handler(func=check_state(S.VIP_WAITING_DAYS))
def adm_vip_days(message):
    if not is_admin(message.from_user.id):
        clear_state(message.from_user.id)
        return
    if message.text and message.text.strip().lower() == "/cancel":
        clear_state(message.from_user.id)
        bot.reply_to(message, "❌ Отменено.")
        return
    if not message.text:
        bot.reply_to(message, "❌ Введите число.")
        return
    try:
        days = int(message.text.strip())
        if days < 0:
            raise ValueError
    except ValueError:
        bot.reply_to(message, "❌ Введите целое число ≥0.")
        return

    data = get_state_data(message.from_user.id)
    target_id = data.get("target_id")
    clear_state(message.from_user.id)

    if not target_id:
        bot.reply_to(message, "❌ Сессия истекла.")
        return

    if days == 0:
        user_vip[target_id] = True
        user_vip_promos.pop(target_id, None)
        save_vip()
        save_vip_promos()
        log_action(message.from_user.id, "Выдал VIP навсегда (админ)", str(target_id))
        bot.reply_to(message, f"✅ <b>VIP выдан навсегда</b>\n{THICK_LINE}\n🆔 <code>{target_id}</code>")
        try:
            bot.send_message(target_id, "⭐ <b>Вам выдан VIP навсегда!</b>\nПроверьте: /vip")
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

    bot.reply_to(message,
        f"✅ <b>VIP выдан на {days} дней</b>\n{THICK_LINE}\n"
        f"🆔 <code>{target_id}</code>\n"
        f"📅 До: <b>{expires.strftime('%d.%m.%Y %H:%M')} МСК</b>")
    try:
        bot.send_message(target_id,
            f"⭐ <b>Вам выдан VIP на {days} дней!</b>\n"
            f"До: <b>{expires.strftime('%d.%m.%Y %H:%M')} МСК</b>\n\n"
            f"Проверьте: /vip")
    except Exception:
        pass

# ============ НАСТРОЙКИ VIP ============

@bot.callback_query_handler(func=lambda call: call.data == "adm_set_vip")
def adm_set_vip(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)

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
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton(text=f"💰 Цена ({price} ⭐)", callback_data="adm_vip_field:price"))
    markup.add(InlineKeyboardButton(text=f"📅 Длительность ({days} дн.)", callback_data="adm_vip_field:days"))
    markup.add(InlineKeyboardButton(text=f"⏱ Кулдаун ({cd} сек)", callback_data="adm_vip_field:cooldown"))
    markup.add(InlineKeyboardButton(text=f"💎 Множитель опыта (×{exp_mult})", callback_data="adm_vip_field:exp_mult"))
    markup.add(InlineKeyboardButton(text=f"💸 Множитель монет (×{coins_mult})", callback_data="adm_vip_field:coins_mult"))
    markup.add(InlineKeyboardButton(text="🎁 Награды VIP", callback_data="adm_vip_rewards"))
    markup.add(InlineKeyboardButton(text="🔙 Назад", callback_data="adm_settings_menu"))
    
    safe_edit_text(call.message.chat.id, call.message.message_id, text, markup)


@bot.callback_query_handler(func=lambda call: call.data.startswith("adm_vip_field:"))
def adm_vip_field(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)

    field = call.data.split(":", 1)[1]
    if field not in ("price", "days", "cooldown", "exp_mult", "coins_mult"):
        bot.send_message(call.message.chat.id, "❌ Неизвестное поле.")
        return

    set_state(call.from_user.id, S.SETTINGS_WAITING_VALUE, setting_key=f"vip:{field}")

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

    bot.send_message(call.message.chat.id,
        f"⭐ <b>VIP — редактирование</b>\n{THICK_LINE}\n"
        f"{prompt}\n\n<i>Отмена: /cancel</i>")

# ============ VIP-НАГРАДЫ ============

@bot.callback_query_handler(func=lambda call: call.data == "adm_vip_rewards")
def adm_vip_rewards(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)
    show_vip_rewards_list(call.message.chat.id, message_id=call.message.message_id)


def show_vip_rewards_list(chat_id: int, message_id: int = None):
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

    markup = InlineKeyboardMarkup()
    for i, r in enumerate(rewards):
        enabled = "✅" if r.get("enabled", True) else "❌"
        markup.add(InlineKeyboardButton(
            text=f"{enabled} {i + 1}",
            callback_data=f"adm_vr_reward:{i}",
        ))
    markup.add(InlineKeyboardButton(text="➕ Добавить награду", callback_data="adm_vr_add"))
    markup.add(InlineKeyboardButton(text="🔙 Назад", callback_data="adm_set_vip"))

    if message_id:
        if safe_edit_text(chat_id, message_id, text, markup):
            return
    bot.send_message(chat_id, text, reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data.startswith("adm_vr_reward:"))
def adm_vr_reward(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)

    try:
        idx = int(call.data.split(":", 1)[1])
    except Exception:
        bot.send_message(call.message.chat.id, "❌ Ошибка.")
        return

    rewards = get_vip_rewards()
    if idx < 0 or idx >= len(rewards):
        bot.send_message(call.message.chat.id, "❌ Награда не найдена.")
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

    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton(
        text=f"{'❌ Отключить' if enabled else '✅ Включить'}",
        callback_data=f"adm_vr_toggle:{idx}",
    ))
    markup.add(InlineKeyboardButton(
        text="✏️ Изменить количество" if rtype != "card" else "✏️ Изменить карту",
        callback_data=f"adm_vr_amount:{idx}",
    ))
    markup.add(InlineKeyboardButton(
        text="🗑 Удалить награду",
        callback_data=f"adm_vr_delete:{idx}",
    ))
    markup.add(InlineKeyboardButton(
        text="🔙 К списку", callback_data="adm_vip_rewards",
    ))
    bot.send_message(call.message.chat.id, text, reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data.startswith("adm_vr_toggle:"))
def adm_vr_toggle(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    try:
        idx = int(call.data.split(":", 1)[1])
    except Exception:
        bot.answer_callback_query(call.id, "❌ Ошибка")
        return

    rewards = settings.get("vip_rewards", [])
    if 0 <= idx < len(rewards):
        rewards[idx]["enabled"] = not rewards[idx].get("enabled", True)
        save_settings()
        status = "включена" if rewards[idx]["enabled"] else "отключена"
        bot.answer_callback_query(call.id, f"✅ Награда {status}")
    else:
        bot.answer_callback_query(call.id, "❌ Не найдена")
    show_vip_rewards_list(call.message.chat.id, message_id=call.message.message_id)


@bot.callback_query_handler(func=lambda call: call.data.startswith("adm_vr_delete:"))
def adm_vr_delete(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    try:
        idx = int(call.data.split(":", 1)[1])
    except Exception:
        bot.answer_callback_query(call.id, "❌ Ошибка")
        return

    rewards = settings.get("vip_rewards", [])
    if 0 <= idx < len(rewards):
        del rewards[idx]
        settings["vip_rewards"] = rewards
        save_settings()
        bot.answer_callback_query(call.id, "🗑 Удалено")
    else:
        bot.answer_callback_query(call.id, "❌ Не найдена")
    show_vip_rewards_list(call.message.chat.id, message_id=call.message.message_id)


@bot.callback_query_handler(func=lambda call: call.data.startswith("adm_vr_amount:"))
def adm_vr_amount(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)

    try:
        idx = int(call.data.split(":", 1)[1])
    except Exception:
        bot.send_message(call.message.chat.id, "❌ Ошибка.")
        return

    rewards = get_vip_rewards()
    if idx < 0 or idx >= len(rewards):
        bot.send_message(call.message.chat.id, "❌ Награда не найдена.")
        return

    r = rewards[idx]
    rtype = r.get("type")

    if rtype == "card":
        set_state(call.from_user.id, "vip_card_picker", reward_idx=idx, new_type="card")
        show_vip_card_picker(call.message.chat.id, 0)
        return

    set_state(call.from_user.id, S.VIP_REWARD_WAITING_VALUE, reward_idx=idx)
    bot.send_message(call.message.chat.id,
        f"✏️ <b>Введите новое количество:</b>\n"
        f"Сейчас: {r.get('amount', 0)}\n\n"
        f"<i>Отмена: /cancel</i>")


@bot.message_handler(func=check_state(S.VIP_REWARD_WAITING_VALUE))
def adm_vr_value_input(message):
    if not is_admin(message.from_user.id):
        clear_state(message.from_user.id)
        return
    if message.text and message.text.strip().lower() == "/cancel":
        clear_state(message.from_user.id)
        bot.reply_to(message, "❌ Отменено.")
        return
    if not message.text:
        bot.reply_to(message, "❌ Введите число.")
        return
    try:
        val = int(message.text.strip())
        if val < 0:
            raise ValueError
    except ValueError:
        bot.reply_to(message, "❌ Введите целое число ≥0.")
        return

    data = get_state_data(message.from_user.id)
    idx = data.get("reward_idx")
    new_type = data.get("new_type")
    clear_state(message.from_user.id)

    rewards = settings.setdefault("vip_rewards", [])

    if idx is None and new_type:
        rewards.append({"type": new_type, "amount": val, "enabled": True})
        save_settings()
        bot.reply_to(message, f"✅ Добавлена награда: <b>{new_type} +{val:,}</b>")
        return

    if idx is None or idx < 0 or idx >= len(rewards):
        bot.reply_to(message, "❌ Награда не найдена.")
        return

    rewards[idx]["amount"] = val
    save_settings()
    bot.reply_to(message, f"✅ Награда #{idx + 1} → <b>{val:,}</b>")


@bot.callback_query_handler(func=lambda call: call.data == "adm_vr_add")
def adm_vr_add(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)

    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton(text="💸 Монеты", callback_data="adm_vr_type:coins"))
    markup.add(InlineKeyboardButton(text="💎 Опыт", callback_data="adm_vr_type:exp"))
    markup.add(InlineKeyboardButton(text="🃏 Карта", callback_data="adm_vr_type:card"))
    markup.add(InlineKeyboardButton(text="🔙 Назад", callback_data="adm_vip_rewards"))
    bot.send_message(call.message.chat.id,
        f"➕ <b>Добавление награды</b>\n{THICK_LINE}\nВыберите тип:",
        reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data.startswith("adm_vr_type:"))
def adm_vr_type(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)

    rtype = call.data.split(":", 1)[1]
    if rtype not in ("coins", "exp", "card"):
        bot.send_message(call.message.chat.id, "❌ Неизвестный тип.")
        return

    if rtype == "card":
        set_state(call.from_user.id, "vip_card_picker", new_type="card", reward_idx=None)
        show_vip_card_picker(call.message.chat.id, 0)
        return

    set_state(call.from_user.id, S.VIP_REWARD_WAITING_VALUE, reward_idx=None, new_type=rtype)
    labels = {"coins": "💸 монет", "exp": "💎 опыта"}
    bot.send_message(call.message.chat.id,
        f"✏️ <b>Сколько {labels[rtype]} выдавать?</b>\n\n"
        f"Введите число:\n\n<i>Отмена: /cancel</i>")

# ============ ВЫБОР КАРТЫ ДЛЯ VIP-НАГРАДЫ ============

def show_vip_card_picker(chat_id: int, page: int = 0, message_id: int = None):
    if not cards_db:
        bot.send_message(chat_id, "📭 База карт пуста.")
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

    markup = InlineKeyboardMarkup()
    for idx_in_page, card_name in enumerate(page_items):
        rarity = get_card_rarity(card_name)
        info = get_rarity(rarity) or {}
        emoji = info.get("emoji", "❔")
        icon = get_card_media_icon(card_name)
        global_idx = start + idx_in_page
        markup.add(InlineKeyboardButton(
            text=f"{icon} {emoji} {card_name} [{rarity}]",
            callback_data=f"adm_vr_pick_card:{global_idx}",
        ))

    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton(text="◀️", callback_data=f"adm_vr_card_page:{page - 1}"))
    nav.append(InlineKeyboardButton(text=f"{page + 1}/{total_pages}", callback_data="adm_vr_noop"))
    if page < total_pages - 1:
        nav.append(InlineKeyboardButton(text="▶️", callback_data=f"adm_vr_card_page:{page + 1}"))
    if nav:
        markup.row(*nav)

    markup.add(InlineKeyboardButton(text="🔙 Назад", callback_data="adm_vip_rewards"))

    text = (
        f"🃏 <b>Выбор карты для VIP-награды</b>\n"
        f"{THICK_LINE}\n"
        f"Всего карт: <b>{total}</b>\n"
        f"Нажмите на карту:"
    )
    if message_id:
        if safe_edit_text(chat_id, message_id, text, markup):
            return
    bot.send_message(chat_id, text, reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data == "adm_vr_noop")
def adm_vr_noop(call):
    bot.answer_callback_query(call.id)


@bot.callback_query_handler(func=lambda call: call.data.startswith("adm_vr_card_page:"))
def adm_vr_card_page(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    try:
        page = int(call.data.split(":", 1)[1])
    except Exception:
        bot.answer_callback_query(call.id, "❌ Ошибка")
        return
    bot.answer_callback_query(call.id)
    show_vip_card_picker(call.message.chat.id, page, message_id=call.message.message_id)


@bot.callback_query_handler(func=lambda call: call.data.startswith("adm_vr_pick_card:"))
def adm_vr_pick_card(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return

    try:
        global_idx = int(call.data.split(":", 1)[1])
    except Exception:
        bot.answer_callback_query(call.id, "❌ Ошибка")
        return

    rarities_order = list(get_rarities().keys())
    rarity_index = {name: i for i, name in enumerate(rarities_order)}

    def sort_key(card_name: str):
        r = get_card_rarity(card_name)
        return (-rarity_index.get(r, 999), card_name)

    all_cards = sorted(cards_db.keys(), key=sort_key)
    if global_idx < 0 or global_idx >= len(all_cards):
        bot.answer_callback_query(call.id, "❌ Карта не найдена", show_alert=True)
        return

    card_name = all_cards[global_idx]

    data = get_state_data(call.from_user.id)
    idx = data.get("reward_idx")
    new_type = data.get("new_type")

    rewards = settings.setdefault("vip_rewards", [])

    if idx is None and new_type == "card":
        rewards.append({"type": "card", "card_name": card_name, "enabled": True})
        save_settings()
        clear_state(call.from_user.id)
        bot.answer_callback_query(call.id, f"✅ Добавлена карта «{card_name}»", show_alert=True)
        try:
            bot.delete_message(call.message.chat.id, call.message.message_id)
        except Exception:
            pass
        show_vip_rewards_list(call.message.chat.id)
        return

    if idx is not None and 0 <= idx < len(rewards):
        rewards[idx]["card_name"] = card_name
        save_settings()
        clear_state(call.from_user.id)
        bot.answer_callback_query(call.id, f"✅ Заменено на «{card_name}»", show_alert=True)
        try:
            bot.delete_message(call.message.chat.id, call.message.message_id)
        except Exception:
            pass
        show_vip_rewards_list(call.message.chat.id)
        return

    bot.answer_callback_query(call.id, "❌ Ошибка сессии", show_alert=True)

# ============ ОБЩАЯ СТАТИСТИКА ============

def _all_players_ids() -> set:
    ids = set()
    ids.update(user_coins.keys())
    ids.update(user_cards.keys())
    ids.update(user_exp.keys())
    ids.update(user_upgrades.keys())
    ids.update(user_vip.keys())
    ids.update(user_vip_promos.keys())
    ids.update(user_bonus.keys())
    return ids


def _get_daily_played_users() -> set[int]:
    """Уникальные игроки, получившие хотя бы одну карту за текущие сутки МСК."""
    today = now_msk().date()
    played = set()
    for uid, entries in user_history.items():
        if not isinstance(entries, list):
            continue
        for entry in entries:
            if not isinstance(entry, dict) or entry.get("action") != "Получил карту":
                continue
            try:
                if parse_dt(entry.get("time", "")).astimezone(MSK).date() == today:
                    played.add(int(uid))
                    break
            except Exception:
                continue
    return played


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


@bot.callback_query_handler(func=lambda call: call.data == "adm_stats_menu")
def adm_stats_menu(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)

    econ = _get_economy_stats()
    online = len(get_online_players(15))
    daily_played = len(_get_daily_played_users())
    open_reports = len([r for r in reports if r.get("status") == "open"])

    text = (
        f"📊 <b>СТАТИСТИКА</b>\n"
        f"{THICK_LINE}\n"
        f"👥 Игроков: <b>{econ['total_users']:,}</b>\n"
        f"🎮 Играли сегодня: <b>{daily_played:,}</b>\n"
        f"🟢 Онлайн: <b>{online}</b>\n"
        f"🃏 Карт в базе: <b>{len(cards_db)}</b>\n"
        f"💬 Чатов: <b>{len(chat_activity)}</b>\n"
        f"⚠️ Жалоб открытых: <b>{open_reports}</b>\n"
        f"{THICK_LINE}\n"
        f"Выберите раздел:"
    )
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton(text="📈 Общая статистика", callback_data="adm_stats_general"))
    markup.add(InlineKeyboardButton(text="🎲 Редкости", callback_data="adm_stats_rarity"))
    markup.add(InlineKeyboardButton(text="🏆 Топы игроков", callback_data="adm_stats_top"))
    markup.add(InlineKeyboardButton(text="💰 Игроки в минусе", callback_data="adm_stats_negative"))
    markup.add(InlineKeyboardButton(text="💬 Активность чатов", callback_data="adm_stats_chats"))
    markup.add(InlineKeyboardButton(text="🔙 Назад", callback_data="adm_back"))
    safe_edit_text(call.message.chat.id, call.message.message_id, text, markup)
    
    
# ============ СТАТИСТИКА: ОБЩАЯ ============

@bot.callback_query_handler(func=lambda call: call.data == "adm_stats_general")
def adm_stats_general(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)

    econ = _get_economy_stats()
    total_users = econ["total_users"]
    total_coins = econ["total_coins"]
    total_exp = econ["total_exp"]
    avg_coins = econ["avg_coins"]

    total_vip = len(user_vip) + len(user_vip_promos)
    online_count = len(get_online_players(minutes=15))
    daily_played = len(_get_daily_played_users())
    total_chats = len(chat_activity)

    # Топ-1 по монетам
    top_coins = _get_top_players("coins", 1)
    top_coins_name = "—"
    if top_coins:
        top_coins_name = _get_user_display_short(top_coins[0][0])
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
        f"❄️ Активных игроков сегодня (МСК): <b>{daily_played}</b>\n"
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

    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton(text="🔙 К статистике", callback_data="adm_stats_menu"))
    safe_edit_text(call.message.chat.id, call.message.message_id, text, markup)

# ============ СТАТИСТИКА: РЕДКОСТИ ============

@bot.callback_query_handler(func=lambda call: call.data == "adm_stats_rarity")
def adm_stats_rarity(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)

    stats = {r: 0 for r in get_rarities().keys()}
    for cards in user_cards.values():
        for c in cards:
            r = get_card_rarity(c)
            if r in stats:
                stats[r] += 1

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

    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton(text="🔙 К статистике", callback_data="adm_stats_menu"))
    safe_edit_text(call.message.chat.id, call.message.message_id, text, markup)

# ============ СТАТИСТИКА: ТОПЫ ============

@bot.callback_query_handler(func=lambda call: call.data == "adm_stats_top")
def adm_stats_top(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)

    medals = ["🥇", "🥈", "🥉"]

    def build_top(data: list, suffix: str = "") -> str:
        if not data:
            return "   <i>пусто</i>"
        lines = []
        for i, (uid, value) in enumerate(data, 1):
            medal = medals[i - 1] if i <= 3 else f"{i}."
            name = _get_user_display_short(uid)
            lines.append(f"   {medal} {escape_html(name)} — <b>{value:,}</b>{suffix}")
        return "\n".join(lines)

    def _get_top_by_cards(limit: int = 5) -> list:
        counts = []
        for uid, cards in user_cards.items():
            unique = len(set(cards))
            if unique > 0:
                counts.append((uid, unique))
        counts.sort(key=lambda x: x[1], reverse=True)
        return counts[:limit]

    def _get_top_by_upgrade(limit: int = 5) -> list:
        scores = []
        for uid, upg in user_upgrades.items():
            total_lvl = sum(upg.values())
            if total_lvl > 0:
                scores.append((uid, total_lvl))
        scores.sort(key=lambda x: x[1], reverse=True)
        return scores[:limit]

    top_coins = _get_top_players("coins", 5)
    top_exp = _get_top_players("exp", 5)
    top_cards = _get_top_by_cards(5)
    top_upgrade = _get_top_by_upgrade(5)

    text = (
        f"🏆 <b>ТОПЫ ИГРОКОВ</b>\n"
        f"{THICK_LINE}\n"
        f"💸 <b>По монетам:</b>\n"
        f"{build_top(top_coins)}"
        f"\n{THICK_LINE}\n"
        f"💎 <b>По опыту:</b>\n"
        f"{build_top(top_exp)}"
        f"\n{THICK_LINE}\n"
        f"🃏 <b>По картам (уникальных):</b>\n"
        f"{build_top(top_cards, ' шт.')}"
        f"\n{THICK_LINE}\n"
        f"⚡ <b>По прокачке (сумма уровней):</b>\n"
        f"{build_top(top_upgrade, ' ур.')}"
        f"\n{THICK_LINE}"
    )

    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton(text="🔙 К статистике", callback_data="adm_stats_menu"))
    safe_edit_text(call.message.chat.id, call.message.message_id, text, markup)

# ============ СТАТИСТИКА: ИГРОКИ В МИНУСЕ ============

@bot.callback_query_handler(func=lambda call: call.data == "adm_stats_negative")
def adm_stats_negative(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)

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
                name = _get_user_display_short(uid)
                lines.append(f"   • {escape_html(name)} — <b>{v:,}</b>")
            if len(neg_coins) > 15:
                lines.append(f"   <i>...и ещё {len(neg_coins) - 15}</i>")

        if neg_exp:
            lines.append(f"\n💎 <b>Отрицательный опыт ({len(neg_exp)}):</b>")
            for uid, v in neg_exp[:15]:
                name = _get_user_display_short(uid)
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

    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton(text="🔙 К статистике", callback_data="adm_stats_menu"))
    safe_edit_text(call.message.chat.id, call.message.message_id, text, markup)

# ============ СТАТИСТИКА: ЧАТЫ ============

@bot.callback_query_handler(func=lambda call: call.data == "adm_stats_chats")
def adm_stats_chats(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)

    if not chat_activity:
        text = (
            f"💬 <b>СТАТИСТИКА ЧАТОВ</b>\n{THICK_LINE}\n"
            f"📭 Данных пока нет.\n\n"
            f"<i>Активность начнёт появляться, когда бот будет в группах.</i>"
        )
        markup = InlineKeyboardMarkup()
        markup.add(InlineKeyboardButton(text="🔙 К статистике", callback_data="adm_stats_menu"))
        safe_edit_text(call.message.chat.id, call.message.message_id, text, markup)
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
    medals_list = ["🥇", "🥈", "🥉"]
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

    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton(text="🔙 К статистике", callback_data="adm_stats_menu"))
    safe_edit_text(call.message.chat.id, call.message.message_id, text, markup)

# ============ СПИСОК ИГРОКОВ (АДМИН) ============

@bot.callback_query_handler(func=lambda call: call.data == "adm_players_list")
def adm_players_list(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)
    show_players_list(call.message.chat.id, 0, message_id=call.message.message_id)


def show_players_list(chat_id: int, page: int = 0, message_id: int = None):
    all_ids = sorted(_all_players_ids())
    if not all_ids:
        text = f"👥 <b>СПИСОК ИГРОКОВ</b>\n{THICK_LINE}\n📭 Пока пусто."
        markup = InlineKeyboardMarkup()
        markup.add(InlineKeyboardButton(text="🔙 Назад", callback_data="adm_back"))
        if message_id:
            if safe_edit_text(chat_id, message_id, text, markup):
                return
        bot.send_message(chat_id, text, reply_markup=markup)
        return

    total = len(all_ids)
    total_pages = max(1, (total + PLAYERS_LIST_PER_PAGE - 1) // PLAYERS_LIST_PER_PAGE)
    page = max(0, min(page, total_pages - 1))
    start = page * PLAYERS_LIST_PER_PAGE
    page_ids = all_ids[start:start + PLAYERS_LIST_PER_PAGE]

    markup = InlineKeyboardMarkup()
    for uid in page_ids:
        try:
            ch = bot.get_chat(uid)
            name = ch.first_name or f"ID {uid}"
            if ch.username:
                name += f" (@{ch.username})"
        except Exception:
            name = f"ID {uid}"

        coins = user_coins.get(uid, 0)
        exp = user_exp.get(uid, 0)
        vip_mark = " ⭐" if has_active_vip(uid) else ""
        ban_mark = " 🚫" if is_blocked(uid) else ""

        markup.add(InlineKeyboardButton(
            text=f"{name}{vip_mark}{ban_mark} — 💸{coins:,} 💎{exp:,}",
            callback_data=f"plr_view:{uid}",
        ))

    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton(text="◀️", callback_data=f"pl_list:{page - 1}"))
    nav.append(InlineKeyboardButton(text=f"{page + 1}/{total_pages}", callback_data="pl_noop"))
    if page < total_pages - 1:
        nav.append(InlineKeyboardButton(text="▶️", callback_data=f"pl_list:{page + 1}"))
    if nav:
        markup.row(*nav)
    markup.add(InlineKeyboardButton(text="🔙 Назад", callback_data="adm_back"))

    text = (
        f"👥 <b>СПИСОК ИГРОКОВ</b>\n"
        f"{THICK_LINE}\n"
        f"Всего: <b>{total}</b>\n"
        f"Страница: <b>{page + 1}/{total_pages}</b>\n"
        f"{THICK_LINE}\n"
        f"Нажмите на игрока, чтобы управлять:"
    )

    if message_id:
        if safe_edit_text(chat_id, message_id, text, markup):
            return
    bot.send_message(chat_id, text, reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data == "pl_noop")
def pl_noop(call):
    bot.answer_callback_query(call.id)


@bot.callback_query_handler(func=lambda call: call.data.startswith("pl_list:"))
def pl_list_nav(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    try:
        page = int(call.data.split(":", 1)[1])
    except Exception:
        bot.answer_callback_query(call.id, "❌ Ошибка")
        return
    bot.answer_callback_query(call.id)
    show_players_list(call.message.chat.id, page, message_id=call.message.message_id)


@bot.callback_query_handler(func=lambda call: call.data.startswith("plr_view:"))
def plr_view_from_list(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    try:
        target_id = int(call.data.split(":", 1)[1])
    except Exception:
        bot.answer_callback_query(call.id, "❌ Ошибка")
        return
    bot.answer_callback_query(call.id)
    try:
        bot.delete_message(call.message.chat.id, call.message.message_id)
    except Exception:
        pass
    show_player_menu(call.message.chat.id, target_id)

# ============ СПИСОК ЧАТОВ (АДМИН) ============

@bot.callback_query_handler(func=lambda call: call.data == "adm_chats_list")
def adm_chats_list(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)
    show_chats_list(call.message.chat.id, 0, message_id=call.message.message_id)


def show_chats_list(chat_id: int, page: int = 0, message_id: int = None):
    if not chat_activity:
        text = (
            f"💬 <b>СПИСОК ЧАТОВ</b>\n"
            f"{THICK_LINE}\n"
            f"📭 Пока пусто.\n\n"
            f"<i>Чаты появятся, когда бот будет добавлен в группы.</i>"
        )
        markup = InlineKeyboardMarkup()
        markup.add(InlineKeyboardButton(text="🔙 Назад", callback_data="adm_back"))
        if message_id:
            if safe_edit_text(chat_id, message_id, text, markup):
                return
        bot.send_message(chat_id, text, reply_markup=markup)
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

    markup = InlineKeyboardMarkup()
    for cid, data in page_items:
        title = data.get("title", f"Чат {cid}")
        msgs = data.get("messages", 0)
        users_count = len(data.get("users", []))
        markup.add(InlineKeyboardButton(
            text=f"{title[:30]} — 📨{msgs:,} 👥{users_count}",
            callback_data=f"ch_view:{cid}",
        ))

    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton(text="◀️", callback_data=f"ch_list:{page - 1}"))
    nav.append(InlineKeyboardButton(text=f"{page + 1}/{total_pages}", callback_data="ch_noop"))
    if page < total_pages - 1:
        nav.append(InlineKeyboardButton(text="▶️", callback_data=f"ch_list:{page + 1}"))
    if nav:
        markup.row(*nav)
    markup.add(InlineKeyboardButton(text="🔙 Назад", callback_data="adm_back"))

    text = (
        f"💬 <b>СПИСОК ЧАТОВ</b>\n"
        f"{THICK_LINE}\n"
        f"Всего: <b>{total}</b>\n"
        f"Страница: <b>{page + 1}/{total_pages}</b>\n"
        f"{THICK_LINE}\n"
        f"Нажмите на чат для подробностей:"
    )

    if message_id:
        if safe_edit_text(chat_id, message_id, text, markup):
            return
    bot.send_message(chat_id, text, reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data == "ch_noop")
def ch_noop(call):
    bot.answer_callback_query(call.id)


@bot.callback_query_handler(func=lambda call: call.data.startswith("ch_list:"))
def ch_list_nav(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    try:
        page = int(call.data.split(":", 1)[1])
    except Exception:
        bot.answer_callback_query(call.id, "❌ Ошибка")
        return
    bot.answer_callback_query(call.id)
    show_chats_list(call.message.chat.id, page, message_id=call.message.message_id)


@bot.callback_query_handler(func=lambda call: call.data.startswith("ch_view:"))
def ch_view_detail(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    try:
        cid = call.data.split(":", 1)[1]
    except Exception:
        bot.answer_callback_query(call.id, "❌ Ошибка")
        return

    if cid not in chat_activity:
        bot.answer_callback_query(call.id, "❌ Чат не найден", show_alert=True)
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
            ch = bot.get_chat(uid)
            name = ch.first_name or f"ID {uid}"
            if ch.username:
                name += f" (@{ch.username})"
        except Exception:
            name = f"ID {uid_str}"
        active_users_lines.append(f"  • {escape_html(name)}")
    active_users_text = "\n".join(active_users_lines) if active_users_lines else "  —"

    try:
        members_count = bot.get_chat_member_count(int(cid))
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

    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton(text="🔙 К списку чатов", callback_data="adm_chats_list"))
    bot.answer_callback_query(call.id)
    if not safe_edit_text(call.message.chat.id, call.message.message_id, text, markup):
        bot.send_message(call.message.chat.id, text, reply_markup=markup)
        
        
# ============ МОДЕРАЦИЯ: ГЛАВНОЕ МЕНЮ ============

@bot.callback_query_handler(func=lambda call: call.data == "adm_moder_menu")
def adm_moder_menu(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)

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

    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton(text="🚫 Заблокировать", callback_data="mod_block"))
    markup.add(InlineKeyboardButton(text="✅ Разблокировать", callback_data="mod_unblock"))
    markup.add(InlineKeyboardButton(text="📋 Список заблокированных", callback_data="mod_blocked_list"))
    markup.add(InlineKeyboardButton(text=f"⚠️ Жалобы ({open_reports})", callback_data="mod_reports"))
    markup.add(InlineKeyboardButton(text="📜 История блокировок", callback_data="mod_history"))
    markup.add(InlineKeyboardButton(text="🔙 Назад", callback_data="adm_back"))
    
    if not safe_edit_text(call.message.chat.id, call.message.message_id, text, markup):
        bot.send_message(call.message.chat.id, text, reply_markup=markup)

# ============ БЛОКИРОВКА ============

@bot.callback_query_handler(func=lambda call: call.data == "mod_block")
def mod_block_start(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)

    set_state(call.from_user.id, S.PLAYER_WAITING_FIND, mod_action="block")
    bot.send_message(call.message.chat.id,
        f"🚫 <b>Блокировка игрока</b>\n{THICK_LINE}\n"
        f"Введите <b>ID</b> или <b>@username</b>:\n\n<i>Отмена: /cancel</i>")


def start_block_flow(chat_id: int, admin_id: int, target_id: int):
    """Вызывается после того, как админ нашёл игрока."""
    set_state(admin_id, S.PLAYER_WAITING_FINE_REASON, mod_target=target_id, mod_action="block")
    
    # ВАЖНО: Используем состояние S.PLAYER_WAITING_FINE_REASON для ввода причины бана, 
    # но чтобы не путать с штрафом, добавим флаг mod_action. 
    # Однако в Части 9 этот обработчик уже занят штрафами. 
    # Создадим отдельное состояние.
    set_state(admin_id, "mod_waiting_reason", mod_target=target_id)

    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton(text="🚫 Навсегда", callback_data=f"mod_do_block:{target_id}:forever"))
    markup.add(InlineKeyboardButton(text="⏱ На 1 день", callback_data=f"mod_do_block:{target_id}:1d"))
    markup.add(InlineKeyboardButton(text="⏱ На 7 дней", callback_data=f"mod_do_block:{target_id}:7d"))
    markup.add(InlineKeyboardButton(text="⏱ На 30 дней", callback_data=f"mod_do_block:{target_id}:30d"))
    markup.add(InlineKeyboardButton(text="❌ Отмена", callback_data="adm_moder_menu"))

    bot.send_message(chat_id,
        f"🚫 <b>Блокировка</b>\n{THICK_LINE}\n"
        f"🆔 Игрок: <code>{target_id}</code>\n\n"
        f"Выберите срок блокировки:",
        reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data.startswith("mod_do_block:"))
def mod_do_block(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return

    try:
        _, target_str, duration = call.data.split(":")
        target_id = int(target_str)
    except Exception:
        bot.answer_callback_query(call.id, "❌ Ошибка")
        return

    # Запрашиваем причину
    set_state(call.from_user.id, "mod_waiting_reason", mod_target=target_id, mod_duration=duration)
    bot.answer_callback_query(call.id)
    
    bot.send_message(call.message.chat.id,
        f"📝 <b>Причина блокировки</b>\n{THICK_LINE}\n"
        f"🆔 Игрок: <code>{target_id}</code>\n"
        f"⏱ Срок: <b>{duration}</b>\n\n"
        f"Введите причину (или «-» — без причины):\n\n<i>Отмена: /cancel</i>")


@bot.message_handler(func=check_state("mod_waiting_reason"))
def mod_reason_input(message):
    if not is_admin(message.from_user.id):
        clear_state(message.from_user.id)
        return
    if message.text and message.text.strip().lower() == "/cancel":
        clear_state(message.from_user.id)
        bot.reply_to(message, "❌ Отменено.")
        return

    data = get_state_data(message.from_user.id)
    target_id = data.get("mod_target")
    duration = data.get("mod_duration")
    clear_state(message.from_user.id)

    if not target_id:
        bot.reply_to(message, "❌ Сессия истекла.")
        return

    reason = (message.text or "").strip()
    if reason == "-":
        reason = None
    elif len(reason) > 200:
        reason = reason[:200]

    # Вычисляем until
    until = None
    if duration != "forever":
        days_map = {"1d": 1, "7d": 7, "30d": 30}
        days = days_map.get(duration, 0)
        if days > 0:
            until = (now_msk() + timedelta(days=days)).isoformat()

    blocked_users[target_id] = {
        "reason": reason,
        "until": until,
        "by": message.from_user.id,
        "time": now_msk().isoformat(),
    }
    save_blocked_users()
    log_block_action(target_id, message.from_user.id, "block", reason or "без причины")
    log_action(message.from_user.id, "Забанил (админ)", f"{target_id} ({duration})")

    until_text = "навсегда" if not until else parse_dt(until).strftime('%d.%m.%Y %H:%M')
    
    bot.reply_to(message,
        f"✅ <b>Игрок заблокирован</b>\n{THICK_LINE}\n"
        f"🆔 <code>{target_id}</code>\n"
        f"⏱ До: <b>{until_text}</b>\n"
        f"📝 Причина: {escape_html(reason or 'без причины')}")

    try:
        bot.send_message(target_id,
            f"🚫 <b>Вы заблокированы</b>\n\n"
            f"<blockquote>Причина: {escape_html(reason or 'без причины')}</blockquote>\n"
            f"<blockquote>До: {until_text}</blockquote>")
    except Exception:
        pass

# ============ РАЗБЛОКИРОВКА ============

MOD_USERS_PER_PAGE = 8

@bot.callback_query_handler(func=lambda call: call.data == "mod_unblock")
def mod_unblock_start(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id); return
    bot.answer_callback_query(call.id)
    show_unblock_page(call.message.chat.id, 0, call.message.message_id)


def show_unblock_page(chat_id: int, page: int = 0, message_id: int = None):
    users = sorted(blocked_users.keys(), key=lambda x: int(x))
    markup = InlineKeyboardMarkup()
    if not users:
        text = f"✅ <b>Разблокировать</b>\n{THICK_LINE}\n📭 Список пуст."
    else:
        total_pages = max(1, (len(users) + MOD_USERS_PER_PAGE - 1) // MOD_USERS_PER_PAGE)
        page = max(0, min(int(page), total_pages - 1))
        for uid in users[page*MOD_USERS_PER_PAGE:(page+1)*MOD_USERS_PER_PAGE]:
            try:
                ch = bot.get_chat(uid); name = ch.first_name or f"ID {uid}"
            except Exception:
                name = f"ID {uid}"
            reason = get_block_reason(uid)
            markup.add(InlineKeyboardButton(text=f"✅ {name} — {reason[:20]}", callback_data=f"mod_unblock_do:{uid}"))
        nav=[]
        if page > 0: nav.append(InlineKeyboardButton(text="◀️", callback_data=f"mod_unblock_page:{page-1}"))
        nav.append(InlineKeyboardButton(text=f"{page+1}/{total_pages}", callback_data="mod_page_noop"))
        if page < total_pages-1: nav.append(InlineKeyboardButton(text="▶️", callback_data=f"mod_unblock_page:{page+1}"))
        markup.row(*nav)
        text = f"✅ <b>Разблокировать</b>\n{THICK_LINE}\nВсего: <b>{len(users)}</b> · Страница: <b>{page+1}/{total_pages}</b>\nНажмите на игрока:"
    markup.add(InlineKeyboardButton(text="🔙 Назад", callback_data="adm_moder_menu"))
    if message_id and safe_edit_text(chat_id, message_id, text, markup): return
    bot.send_message(chat_id, text, reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data == "mod_page_noop")
def mod_page_noop(call):
    bot.answer_callback_query(call.id)

@bot.callback_query_handler(func=lambda call: call.data.startswith("mod_unblock_page:"))
def mod_unblock_page(call):
    if not is_admin(call.from_user.id): bot.answer_callback_query(call.id); return
    try: page=int(call.data.split(":",1)[1])
    except (TypeError,ValueError): bot.answer_callback_query(call.id,"Некорректная страница",show_alert=True); return
    bot.answer_callback_query(call.id)
    show_unblock_page(call.message.chat.id,page,call.message.message_id)

@bot.callback_query_handler(func=lambda call: call.data.startswith("mod_unblock_do:"))
def mod_unblock_do(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    try:
        uid = int(call.data.split(":", 1)[1])
    except Exception:
        bot.answer_callback_query(call.id, "❌ Ошибка")
        return

    if uid not in blocked_users:
        bot.answer_callback_query(call.id, "❌ Не заблокирован", show_alert=True)
        return

    del blocked_users[uid]
    save_blocked_users()
    log_block_action(uid, call.from_user.id, "unblock")
    log_action(call.from_user.id, "Разблокировал (админ)", str(uid))

    bot.answer_callback_query(call.id, f"✅ ID {uid} разблокирован", show_alert=True)
    
    try:
        bot.send_message(uid, "✅ <b>Вы разблокированы!</b>\nТеперь можете пользоваться ботом.")
    except Exception:
        pass

    adm_moder_menu(call)

# ============ СПИСОК ЗАБЛОКИРОВАННЫХ ============

@bot.callback_query_handler(func=lambda call: call.data == "mod_blocked_list")
def mod_blocked_list(call):
    if not is_admin(call.from_user.id): bot.answer_callback_query(call.id); return
    bot.answer_callback_query(call.id)
    show_blocked_users_page(call.message.chat.id, 0, call.message.message_id)


def show_blocked_users_page(chat_id: int, page: int = 0, message_id: int = None):
    users = sorted(blocked_users.items(), key=lambda x: int(x[0]))
    total_pages = max(1, (len(users) + MOD_USERS_PER_PAGE - 1) // MOD_USERS_PER_PAGE)
    page = max(0, min(int(page), total_pages - 1))
    selected = users[page*MOD_USERS_PER_PAGE:(page+1)*MOD_USERS_PER_PAGE]
    lines=[]
    for uid,data in selected:
        try:
            ch=bot.get_chat(uid); name=ch.first_name or f"ID {uid}"
        except Exception: name=f"ID {uid}"
        reason=data.get("reason") or "без причины"
        until=data.get("until"); until_text=""
        if until:
            try: until_text=f" | до {parse_dt(until).strftime('%d.%m %H:%M')}"
            except Exception: pass
        lines.append(f"• <b>{escape_html(name)}</b> — {escape_html(reason)}{until_text}")
    text=(f"📋 <b>ЗАБЛОКИРОВАННЫЕ</b>\n{THICK_LINE}\n"
          f"Всего: <b>{len(users)}</b> · Страница: <b>{page+1}/{total_pages}</b>\n\n"
          + ("\n".join(lines) if lines else "📭 Список пуст."))
    markup=InlineKeyboardMarkup(); nav=[]
    if page>0: nav.append(InlineKeyboardButton(text="◀️",callback_data=f"mod_blocked_page:{page-1}"))
    nav.append(InlineKeyboardButton(text=f"{page+1}/{total_pages}",callback_data="mod_page_noop"))
    if page<total_pages-1: nav.append(InlineKeyboardButton(text="▶️",callback_data=f"mod_blocked_page:{page+1}"))
    markup.row(*nav); markup.add(InlineKeyboardButton(text="🔙 Назад",callback_data="adm_moder_menu"))
    if message_id and safe_edit_text(chat_id,message_id,text,markup): return
    bot.send_message(chat_id,text,reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith("mod_blocked_page:"))
def mod_blocked_page(call):
    if not is_admin(call.from_user.id): bot.answer_callback_query(call.id); return
    try: page=int(call.data.split(":",1)[1])
    except (TypeError,ValueError): bot.answer_callback_query(call.id,"Некорректная страница",show_alert=True); return
    bot.answer_callback_query(call.id)
    show_blocked_users_page(call.message.chat.id,page,call.message.message_id)

# ============ ЖАЛОБЫ ============

REPORTS_PER_PAGE = 8

@bot.callback_query_handler(func=lambda call: call.data == "mod_reports")
def mod_reports(call):
    if not is_admin(call.from_user.id): bot.answer_callback_query(call.id); return
    bot.answer_callback_query(call.id)
    show_reports_page(call.message.chat.id, 0, call.message.message_id)


def show_reports_page(chat_id: int, page: int = 0, message_id: int = None):
    open_list = sorted([r for r in reports if r.get("status") == "open"], key=lambda r: int(r.get("id",0)))
    total_pages=max(1,(len(open_list)+REPORTS_PER_PAGE-1)//REPORTS_PER_PAGE)
    page=max(0,min(int(page),total_pages-1))
    markup=InlineKeyboardMarkup()
    for r in open_list[page*REPORTS_PER_PAGE:(page+1)*REPORTS_PER_PAGE]:
        rid=r.get("id"); target=r.get("target")
        try:
            ch=bot.get_chat(target); target_name=ch.first_name or f"ID {target}"
        except Exception: target_name=f"ID {target}"
        markup.add(InlineKeyboardButton(text=f"#{rid} → {target_name}: {r.get('reason','')[:20]}",callback_data=f"report_view:{rid}"))
    nav=[]
    if page>0: nav.append(InlineKeyboardButton(text="◀️",callback_data=f"mod_reports_page:{page-1}"))
    nav.append(InlineKeyboardButton(text=f"{page+1}/{total_pages}",callback_data="mod_page_noop"))
    if page<total_pages-1: nav.append(InlineKeyboardButton(text="▶️",callback_data=f"mod_reports_page:{page+1}"))
    markup.row(*nav); markup.add(InlineKeyboardButton(text="🔙 Назад",callback_data="adm_moder_menu"))
    text=f"⚠️ <b>ЖАЛОБЫ</b>\n{THICK_LINE}\nОткрытых: <b>{len(open_list)}</b> · Страница: <b>{page+1}/{total_pages}</b>\nВыберите жалобу:"
    if message_id and safe_edit_text(chat_id,message_id,text,markup): return
    bot.send_message(chat_id,text,reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith("mod_reports_page:"))
def mod_reports_page(call):
    if not is_admin(call.from_user.id): bot.answer_callback_query(call.id); return
    try: page=int(call.data.split(":",1)[1])
    except (TypeError,ValueError): bot.answer_callback_query(call.id,"Некорректная страница",show_alert=True); return
    bot.answer_callback_query(call.id)
    show_reports_page(call.message.chat.id,page,call.message.message_id)

@bot.callback_query_handler(func=lambda call: call.data.startswith("report_view:"))
def report_view(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    try:
        rid = int(call.data.split(":", 1)[1])
    except Exception:
        bot.answer_callback_query(call.id, "❌ Ошибка")
        return

    report = next((r for r in reports if r.get("id") == rid), None)
    if not report:
        bot.answer_callback_query(call.id, "❌ Жалоба не найдена", show_alert=True)
        return

    target = report.get("target")
    try:
        ch = bot.get_chat(target)
        target_name = ch.first_name or f"ID {target}"
        if ch.username:
            target_name += f" (@{ch.username})"
    except Exception:
        target_name = f"ID {target}"

    from_uid = report.get("from")
    try:
        ch2 = bot.get_chat(from_uid)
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

    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton(text="🚫 Забанить нарушителя", callback_data=f"report_ban:{rid}"))
    markup.add(InlineKeyboardButton(text="❌ Отклонить жалобу", callback_data=f"report_reject:{rid}"))
    markup.add(InlineKeyboardButton(text="🔙 Назад", callback_data="mod_reports"))
    bot.answer_callback_query(call.id)
    if not safe_edit_text(call.message.chat.id, call.message.message_id, text, markup):
        bot.send_message(call.message.chat.id, text, reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data.startswith("report_ban:"))
def report_ban(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    try:
        rid = int(call.data.split(":", 1)[1])
    except Exception:
        bot.answer_callback_query(call.id, "❌ Ошибка")
        return

    report = next((r for r in reports if r.get("id") == rid), None)
    if not report:
        bot.answer_callback_query(call.id, "❌ Жалоба не найдена", show_alert=True)
        return

    target = report.get("target")
    reason = f"Жалоба #{rid}: {report.get('reason', '')[:50]}"

    blocked_users[target] = {
        "reason": reason,
        "until": None,
        "by": call.from_user.id,
        "time": now_msk().isoformat(),
    }
    save_blocked_users()
    log_block_action(target, call.from_user.id, "block", reason)
    log_action(call.from_user.id, "Забанил по жалобе", f"{target}: {reason}")

    report["status"] = "closed"
    report["action"] = "banned"
    save_reports()

    bot.answer_callback_query(call.id, f"✅ Игрок {target} забанен", show_alert=True)

    try:
        bot.send_message(target,
            f"🚫 <b>Вы заблокированы</b>\n\n"
            f"<blockquote>Причина: {escape_html(reason)}</blockquote>")
    except Exception:
        pass

    adm_moder_menu(call)


@bot.callback_query_handler(func=lambda call: call.data.startswith("report_reject:"))
def report_reject(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    try:
        rid = int(call.data.split(":", 1)[1])
    except Exception:
        bot.answer_callback_query(call.id, "❌ Ошибка")
        return

    report = next((r for r in reports if r.get("id") == rid), None)
    if not report:
        bot.answer_callback_query(call.id, "❌ Жалоба не найдена", show_alert=True)
        return

    report["status"] = "closed"
    report["action"] = "rejected"
    save_reports()

    bot.answer_callback_query(call.id, "❌ Жалоба отклонена", show_alert=True)
    adm_moder_menu(call)

# ============ ИСТОРИЯ БЛОКИРОВОК ============

@bot.callback_query_handler(func=lambda call: call.data == "mod_history")
def mod_history(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)

    if not block_history:
        bot.answer_callback_query(call.id, "📭 История пуста", show_alert=True)
        return

    lines = []
    for entry in block_history[-30:]:
        t = entry.get("time", "")[:16].replace("T", " ")
        uid = entry.get("uid")
        action = entry.get("action", "?")
        reason = entry.get("reason", "")
        emoji = "🚫" if action == "block" else "✅"
        try:
            ch = bot.get_chat(uid)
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

    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton(text="🔙 Назад", callback_data="adm_moder_menu"))
    bot.send_message(call.message.chat.id, text, reply_markup=markup)

# ============ ЖАЛОБА ОТ ИГРОКА (/report) ============
_last_report_at: dict = {}
REPORT_COOLDOWN = 60


def _report_target_problem(from_id: int, target_id: int) -> str | None:
    if target_id == from_id:
        return "❌ Нельзя пожаловаться на себя."
    try:
        if bot.get_me().id == target_id:
            return "❌ На бота жаловаться нельзя."
    except Exception:
        pass
    return None


def _submit_report(message, target_id: int, reason: str) -> None:
    global _report_counter
    uid = message.from_user.id
    left = REPORT_COOLDOWN - (time.time() - _last_report_at.get(uid, 0))
    if left > 0 and not is_admin(uid):
        bot.reply_to(message, f"⏳ Следующую жалобу можно отправить через {int(left) + 1} сек.")
        return
    _last_report_at[uid] = time.time()
    reason = reason.strip()[:200]
    _report_counter += 1
    reports.append({
        "id": _report_counter, "from": uid, "target": target_id, "reason": reason,
        "time": now_msk().isoformat(), "status": "open", "action": None,
    })
    save_reports()
    log_action(uid, "Отправил жалобу", f"#{_report_counter} → {target_id}")
    bot.reply_to(message, f"✅ <b>Жалоба #{_report_counter} отправлена</b>\n{THICK_LINE}\nАдмины её рассмотрят.")

    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton(text="🔎 Открыть", callback_data=f"report_view:{_report_counter}"))
    for admin_id in {CREATOR_ID, *admins}:
        try:
            bot.send_message(admin_id,
                f"⚠️ <b>Новая жалоба #{_report_counter}</b>\n"
                f"От: <code>{uid}</code>\nНа: <code>{target_id}</code>\n"
                f"Причина: {escape_html(reason)}", reply_markup=markup)
        except Exception:
            pass


@bot.message_handler(commands=['report'])
def report_command(message):
    uid = message.from_user.id
    if not is_feature_enabled("reports", uid):
        bot.reply_to(message, "❌ Жалобы сейчас выключены.")
        return

    parts = message.text.split(maxsplit=1)
    rest = parts[1].strip() if len(parts) > 1 else ""
    target_id = None
    reply = message.reply_to_message
    # в группах с темами «ответом» считается служебное сообщение темы — пропускаем
    if reply and reply.from_user and not getattr(reply, "forum_topic_created", None):
        target_id = reply.from_user.id
    elif rest.startswith("@"):
        name, _, rest = rest.partition(" ")
        target_id = _find_user_by_username(name)
        if not target_id:
            bot.reply_to(message, "❌ Не нашёл такого игрока. Ответь командой /report на его сообщение.")
            return

    if target_id:
        problem = _report_target_problem(uid, target_id)
        if problem:
            bot.reply_to(message, problem)
            return
        if len(rest.strip()) >= 5:
            clear_state(uid)
            _submit_report(message, target_id, rest)
            return
        set_state(uid, S.REPORT_REASON, report_target=target_id)
        bot.reply_to(message, "⚠️ Опиши нарушение (от 5 до 200 символов).\n<i>Отмена: /cancel</i>")
        return

    set_state(uid, S.REPORT_TARGET)
    bot.reply_to(message,
        f"⚠️ <b>ПОЖАЛОВАТЬСЯ</b>\n{THICK_LINE}\n"
        f"Отправь <b>@username</b> нарушителя.\n\n"
        f"Быстрее так: ответь на его сообщение <code>/report причина</code>\n"
        f"или напиши <code>/report @username причина</code>\n\n<i>Отмена: /cancel</i>")


@bot.message_handler(func=check_state(S.REPORT_TARGET))
def report_target_input(message):
    uid = message.from_user.id
    text = (message.text or "").strip()
    if text.lower() == "/cancel":
        clear_state(uid)
        bot.reply_to(message, "❌ Отменено.")
        return
    target_id = None
    if text.startswith("@"):
        target_id = _find_user_by_username(text.split()[0])
    elif message.reply_to_message and message.reply_to_message.from_user \
            and not message.reply_to_message.from_user.is_bot:
        target_id = message.reply_to_message.from_user.id
    if not target_id:
        bot.reply_to(message, "❌ Не удалось определить игрока. Попробуй снова (или /cancel):")
        return
    problem = _report_target_problem(uid, target_id)
    if problem:
        clear_state(uid)
        bot.reply_to(message, problem)
        return
    set_state(uid, S.REPORT_REASON, report_target=target_id)
    bot.reply_to(message, f"⚠️ <b>Причина жалобы</b>\n{THICK_LINE}\nОпиши нарушение (до 200 символов):\n\n<i>/cancel</i>")


@bot.message_handler(func=check_state(S.REPORT_REASON))
def report_reason_input(message):
    uid = message.from_user.id
    text = (message.text or "").strip()
    if text.lower() == "/cancel":
        clear_state(uid)
        bot.reply_to(message, "❌ Отменено.")
        return
    if len(text) < 5:
        bot.reply_to(message, "❌ Опиши причину подробнее (минимум 5 символов).")
        return
    target_id = get_state_data(uid).get("report_target")
    clear_state(uid)
    if not target_id:
        bot.reply_to(message, "❌ Сессия истекла.")
        return
    _submit_report(message, target_id, text)


# ============ БЕЛЫЙ СПИСОК ============

@bot.callback_query_handler(func=lambda call: call.data == "adm_wl_menu")
def adm_wl_menu(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)

    if not is_feature_enabled("whitelist"):
        bot.send_message(call.message.chat.id, "❌ Механика «Белый список» выключена.")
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

    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton(text=f"🔘 Переключить ({status})", callback_data="wl_toggle"))
    markup.add(InlineKeyboardButton(text="➕ Добавить ID", callback_data="wl_add"))
    markup.add(InlineKeyboardButton(text="📋 Показать список", callback_data="wl_remove"))
    markup.add(InlineKeyboardButton(text="🗑️ Очистить список", callback_data="wl_clear"))
    markup.add(InlineKeyboardButton(text="🔙 Назад", callback_data="adm_back"))

    if not safe_edit_text(call.message.chat.id, call.message.message_id, text, markup):
        bot.send_message(call.message.chat.id, text, reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data == "wl_toggle")
def wl_toggle(call):
    global whitelist_enabled
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return

    if not is_feature_enabled("whitelist"):
        bot.answer_callback_query(call.id, "❌ Механика выключена", show_alert=True)
        return

    whitelist_enabled = not whitelist_enabled
    save_whitelist()
    status = "🟢 ВКЛ" if whitelist_enabled else "🔴 ВЫКЛ"
    bot.answer_callback_query(call.id, f"Белый список: {status}", show_alert=True)
    adm_wl_menu(call)


@bot.callback_query_handler(func=lambda call: call.data == "wl_add")
def wl_add_start(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)

    if not is_feature_enabled("whitelist"):
        bot.answer_callback_query(call.id, "❌ Механика выключена", show_alert=True)
        return

    set_state(call.from_user.id, S.SETTINGS_WAITING_VALUE, setting_key="wl_add")
    bot.send_message(call.message.chat.id,
        f"📋 <b>Добавить ID в белый список</b>\n{THICK_LINE}\n"
        f"Введите ID пользователя:\n\n<i>Отмена: /cancel</i>")


WL_PER_PAGE = 10

def show_whitelist_page(chat_id: int, page: int = 0, message_id: int = None):
    ids = sorted(whitelist_ids)
    if not ids:
        text = f"📋 <b>ID В БЕЛОМ СПИСКЕ</b>\n{THICK_LINE}\n📭 Список пуст."
        markup = InlineKeyboardMarkup()
        markup.add(InlineKeyboardButton(text="🔙 Назад", callback_data="adm_wl_menu"))
    else:
        total_pages = max(1, (len(ids) + WL_PER_PAGE - 1) // WL_PER_PAGE)
        page = max(0, min(int(page), total_pages - 1))
        page_ids = ids[page * WL_PER_PAGE:(page + 1) * WL_PER_PAGE]
        markup = InlineKeyboardMarkup()
        for uid in page_ids:
            try:
                ch = bot.get_chat(uid)
                name = ch.first_name or f"ID {uid}"
            except Exception:
                name = f"ID {uid}"
            markup.add(InlineKeyboardButton(text=f"🗑 {name} ({uid})", callback_data=f"wl_rm:{uid}"))
        nav = []
        if page > 0:
            nav.append(InlineKeyboardButton(text="◀️", callback_data=f"wl_list_page:{page-1}"))
        nav.append(InlineKeyboardButton(text=f"{page+1}/{total_pages}", callback_data="wl_list_noop"))
        if page < total_pages - 1:
            nav.append(InlineKeyboardButton(text="▶️", callback_data=f"wl_list_page:{page+1}"))
        markup.row(*nav)
        markup.add(InlineKeyboardButton(text="🔙 Назад", callback_data="adm_wl_menu"))
        text = (f"📋 <b>ID В БЕЛОМ СПИСКЕ</b>\n{THICK_LINE}\n"
                f"Всего: <b>{len(ids)}</b> · Страница: <b>{page+1}/{total_pages}</b>\n"
                f"Нажмите на ID, чтобы удалить:")
    if message_id and safe_edit_text(chat_id, message_id, text, markup):
        return
    bot.send_message(chat_id, text, reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data == "wl_list_noop")
def wl_list_noop(call):
    bot.answer_callback_query(call.id)

@bot.callback_query_handler(func=lambda call: call.data.startswith("wl_list_page:"))
def wl_list_page(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id); return
    try:
        page = int(call.data.split(":", 1)[1])
    except (TypeError, ValueError):
        bot.answer_callback_query(call.id, "Некорректная страница", show_alert=True); return
    bot.answer_callback_query(call.id)
    show_whitelist_page(call.message.chat.id, page, call.message.message_id)

@bot.callback_query_handler(func=lambda call: call.data == "wl_remove")
def wl_remove(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id); return
    if not is_feature_enabled("whitelist"):
        bot.answer_callback_query(call.id, "❌ Механика выключена", show_alert=True); return
    bot.answer_callback_query(call.id)
    show_whitelist_page(call.message.chat.id, 0, call.message.message_id)


@bot.callback_query_handler(func=lambda call: call.data.startswith("wl_rm:"))
def wl_rm(call):
    global whitelist_ids
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return

    try:
        uid = int(call.data.split(":", 1)[1])
    except Exception:
        bot.answer_callback_query(call.id, "❌ Ошибка", show_alert=True)
        return

    whitelist_ids.discard(uid)
    save_whitelist()
    bot.answer_callback_query(call.id, f"✅ ID {uid} удалён", show_alert=True)
    wl_remove(call)


@bot.callback_query_handler(func=lambda call: call.data == "wl_clear")
def wl_clear(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)

    if not is_feature_enabled("whitelist"):
        bot.answer_callback_query(call.id, "❌ Механика выключена", show_alert=True)
        return

    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton(text="✅ Да, очистить", callback_data="wl_clear_confirm"))
    markup.add(InlineKeyboardButton(text="❌ Отмена", callback_data="adm_wl_menu"))
    bot.send_message(call.message.chat.id,
        f"⚠️ <b>Очистить весь белый список?</b>\n\n"
        f"Будет удалено: <b>{len(whitelist_ids)}</b> ID",
        reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data == "wl_clear_confirm")
def wl_clear_confirm(call):
    global whitelist_ids
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return

    count = len(whitelist_ids)
    whitelist_ids = set()
    save_whitelist()
    bot.answer_callback_query(call.id, f"✅ Очищено {count} ID", show_alert=True)
    adm_wl_menu(call)

# ============ ТЕХ. РЕЖИМ ============

@bot.callback_query_handler(func=lambda call: call.data == "adm_tech_menu")
def adm_tech_menu(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id); return
    bot.answer_callback_query(call.id)
    status = "🟢 ВКЛ" if tech_mode.get("enabled") else "🔴 ВЫКЛ"
    text = (
        f"🔧 <b>ТЕХ. РЕЖИМ</b>\n{THICK_LINE}\n"
        f"Статус: <b>{status}</b>\n"
        f"Сообщение:\n<blockquote>{escape_html(tech_mode.get('message', '—'))}</blockquote>\n"
        f"{THICK_LINE}\n"
        f"<i>При включении бот доступен только админам и белому списку.</i>"
    )
    markup = InlineKeyboardMarkup()
    if tech_mode.get("enabled"):
        markup.add(InlineKeyboardButton(text="🛑 Выключить", callback_data="adm_tech_toggle"))
    else:
        markup.add(InlineKeyboardButton(text="✅ Включить", callback_data="adm_tech_toggle"))
    markup.add(InlineKeyboardButton(text="✏️ Изменить сообщение", callback_data="adm_tech_setmsg"))
    markup.add(InlineKeyboardButton(text="🔙 Назад", callback_data="adm_back"))
    safe_edit_text(call.message.chat.id, call.message.message_id, text, markup)


@bot.callback_query_handler(func=lambda call: call.data == "adm_tech_toggle")
def adm_tech_toggle(call):
    if not is_admin(call.from_user.id):
        return
    tech_mode["enabled"] = not tech_mode.get("enabled", False)
    save_tech_mode()
    bot.answer_callback_query(
        call.id,
        "✅ Тех. режим включён" if tech_mode["enabled"] else "✅ Тех. режим выключен",
        show_alert=True,
    )
    adm_tech_menu(call)


@bot.callback_query_handler(func=lambda call: call.data == "adm_tech_setmsg")
def adm_tech_setmsg(call):
    if not is_admin(call.from_user.id):
        return
    bot.answer_callback_query(call.id)
    set_state(call.from_user.id, "adm_tech_setmsg")
    bot.send_message(call.message.chat.id,
        f"🔧 Отправьте новое сообщение для тех. режима.\n\n<i>Отмена: /cancel</i>")


@bot.message_handler(func=check_state("adm_tech_setmsg"))
def adm_tech_setmsg_handler(message):
    if not is_admin(message.from_user.id):
        clear_state(message.from_user.id); return
    if (message.text or "").strip().lower() == "/cancel":
        clear_state(message.from_user.id); bot.reply_to(message, "❌ Отменено"); return
    if not message.text:
        bot.reply_to(message, "❌ Отправьте текст."); return
    tech_mode["message"] = message.text.strip()
    save_tech_mode()
    clear_state(message.from_user.id)
    bot.reply_to(message, "✅ Сообщение обновлено.")

# ============ МЕХАНИКИ (FEATURES) ============

FEATURE_LABELS = {
    "country": "🏭 Симулятор страны и карта",
    "craft": "⚒ Объединение 10 карт в одну",
    "war": "⚔️ Войны стран",
    "rulers": "👑 Правители и события",
    "spy": "🕵️ Шпионаж",
    "city": "🏙 Столица",
    "trade": "🚢 Торговля и пираты",
    "alliance": "🤝 Альянсы",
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
    "auction": "🏛 Аукцион",
    "daily_reward": "❄️ Ежедневная награда",
    "game_roulette": "🎡 Деп: Рулетка",
    "game_wheel": "🎯 Деп: Колесо",
    "game_casino": "🎰 Казино (/casino)",
    "game_dice": "🎲 Кости (/dice)",
    "game_mines": "⛏ Шахта (/mines)",
    "game_dealer": "🃏 Дилер (/dealer)",
    "game_coin": "🪙 Монетка (/coin)",
    "game_roulette": "🎡 Рулетка (/roulette)",
    "game_wheel": "🎯 Колесо фортуны (/wheel)",
}


FEATURES_PER_PAGE = 10


def show_admin_features_page(chat_id: int, page: int = 0, message_id: int = None):
    items = list(FEATURE_LABELS.items())
    total_pages = max(1, (len(items) + FEATURES_PER_PAGE - 1) // FEATURES_PER_PAGE)
    page = max(0, min(page, total_pages - 1))
    start = page * FEATURES_PER_PAGE
    page_items = items[start:start + FEATURES_PER_PAGE]
    markup = InlineKeyboardMarkup()
    for key, label in page_items:
        enabled = features.get(key, True)
        mark = "✅" if enabled else "❌"
        markup.add(InlineKeyboardButton(
            text=f"{mark} {label}",
            callback_data=f"feat:{key}:{page}",
        ))
    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton(text="◀️", callback_data=f"adm_features_page:{page - 1}"))
    nav.append(InlineKeyboardButton(text=f"{page + 1}/{total_pages}", callback_data="adm_noop"))
    if page < total_pages - 1:
        nav.append(InlineKeyboardButton(text="▶️", callback_data=f"adm_features_page:{page + 1}"))
    markup.row(*nav)
    markup.add(InlineKeyboardButton(text="❄️ Зимние механики", callback_data="adm_winter_menu"))
    markup.add(InlineKeyboardButton(text="🔙 Назад", callback_data="adm_back"))
    text = (
        f"⚙️ <b>МЕХАНИКИ</b>\n{THICK_LINE}\n"
        f"Страница <b>{page + 1}/{total_pages}</b> · механик: <b>{len(items)}</b>\n"
        f"✅ — включено, ❌ — выключено. Нажмите, чтобы переключить.\n"
        f"{THICK_LINE}\n<i>Админы имеют доступ ко всем механикам.</i>"
    )
    if message_id:
        safe_edit_text(chat_id, message_id, text, markup)
    else:
        bot.send_message(chat_id, text, reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data == "adm_features")
def adm_features(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)
    show_admin_features_page(call.message.chat.id, 0, call.message.message_id)


@bot.callback_query_handler(func=lambda call: call.data.startswith("adm_features_page:"))
def adm_features_page(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    try:
        page = int(call.data.split(":", 1)[1])
    except (TypeError, ValueError):
        bot.answer_callback_query(call.id, "Некорректная страница", show_alert=True)
        return
    bot.answer_callback_query(call.id)
    show_admin_features_page(call.message.chat.id, page, call.message.message_id)


@bot.callback_query_handler(func=lambda call: call.data.startswith("feat:"))
def feat_toggle(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return

    parts = call.data.split(":")
    key = parts[1] if len(parts) > 1 else ""
    try:
        page = int(parts[2]) if len(parts) > 2 else 0
    except ValueError:
        page = 0
    if key not in FEATURE_LABELS:
        bot.answer_callback_query(call.id, "❌ Неизвестная механика", show_alert=True)
        return

    features[key] = not features.get(key, True)
    save_features()
    status = "✅ ВКЛ" if features[key] else "❌ ВЫКЛ"
    bot.answer_callback_query(call.id, f"{FEATURE_LABELS[key]}: {status}", show_alert=False)

    show_admin_features_page(call.message.chat.id, page, call.message.message_id)
    
    
# ============ НАСТРОЙКИ: ГЛАВНОЕ МЕНЮ ============

@bot.callback_query_handler(func=lambda call: call.data == "adm_settings_menu")
def adm_settings_menu(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)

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
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton(text="⏱ Кулдаун", callback_data="adm_set_cooldown"))
    markup.add(InlineKeyboardButton(text="🎨 Редкости", callback_data="adm_set_rarities"))
    markup.add(InlineKeyboardButton(text="💰 Цены продажи", callback_data="adm_set_sell_prices"))
    markup.add(InlineKeyboardButton(text="⚡ Апгрейдеры", callback_data="upa:menu:-"))
    markup.add(InlineKeyboardButton(text="💾 Скачать бэкап", callback_data="bk:go"))
    markup.add(InlineKeyboardButton(text="🕵️ Мультиаккаунты", callback_data="mx:go"))
    markup.add(InlineKeyboardButton(text="🔤 Замена любого текста и кнопки", callback_data="rep:menu:-"))
    markup.add(InlineKeyboardButton(text="📝 Тексты сообщений", callback_data="adm_set_texts"))
    markup.add(InlineKeyboardButton(text="🔘 Тексты кнопок", callback_data="adm_set_buttons"))
    markup.add(InlineKeyboardButton(text="📥 Экспорт/Импорт текстов", callback_data="adm_texts_export"))
    markup.add(InlineKeyboardButton(text="♻️ Сбросить всё к дефолту", callback_data="adm_set_reset"))
    markup.add(InlineKeyboardButton(text="🎨 QR-код", callback_data="adm_qr_menu"))
    markup.add(InlineKeyboardButton(text="🔙 Назад", callback_data="adm_back"))
    
    if not safe_edit_text(call.message.chat.id, call.message.message_id, text, markup):
        bot.send_message(call.message.chat.id, text, reply_markup=markup)

# ============ КУЛДАУН ============

@bot.callback_query_handler(func=lambda call: call.data == "adm_set_cooldown")
def adm_set_cooldown(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)

    set_state(call.from_user.id, S.SETTINGS_WAITING_VALUE, setting_key="cooldown")

    cd = get_cooldown()
    bot.send_message(call.message.chat.id,
        f"⏱ <b>Кулдаун получения карточки</b>\n{THICK_LINE}\n"
        f"Сейчас: <b>{cd}</b> сек ({format_time(cd)})\n\n"
        f"Введите новое значение в <b>секундах</b>:\n\n<i>Отмена: /cancel</i>")

# ============ РЕДКОСТИ: СПИСОК ============

@bot.callback_query_handler(func=lambda call: call.data == "adm_set_rarities")
def adm_set_rarities(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)
    show_rarities_menu(call.message.chat.id, message_id=call.message.message_id)


def show_rarities_menu(chat_id: int, message_id: int = None):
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

    markup = InlineKeyboardMarkup()
    for name in rarities.keys():
        markup.add(InlineKeyboardButton(text=f"✏️ {name}", callback_data=f"adm_rr:{name}"))
    markup.add(InlineKeyboardButton(text="➕ Добавить редкость", callback_data="adm_rr_add"))
    markup.add(InlineKeyboardButton(text="🔙 Назад", callback_data="adm_settings_menu"))

    if message_id:
        if safe_edit_text(chat_id, message_id, text, markup):
            return
    bot.send_message(chat_id, text, reply_markup=markup)

# ============ ПРОСМОТР РЕДКОСТИ ============

@bot.callback_query_handler(func=lambda call: call.data.startswith("adm_rr:") 
                          and not call.data.startswith("adm_rr_add") 
                          and not call.data.startswith("adm_rr_rename") 
                          and not call.data.startswith("adm_rr_f") 
                          and not call.data.startswith("adm_rr_del"))
def adm_rr_view(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)

    name = call.data.split(":", 1)[1]
    rarities = get_rarities()
    if name not in rarities:
        bot.send_message(call.message.chat.id, "❌ Редкость не найдена.")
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
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton(text="🎭 Эмодзи", callback_data=f"adm_rr_f:{name}:emoji"))
    markup.add(InlineKeyboardButton(text="🎲 Шанс", callback_data=f"adm_rr_f:{name}:chance"))
    markup.add(InlineKeyboardButton(text="💎 Опыт (мин-макс)", callback_data=f"adm_rr_f:{name}:exp"))
    markup.add(InlineKeyboardButton(text="💸 Монеты (мин-макс)", callback_data=f"adm_rr_f:{name}:coins"))
    markup.add(InlineKeyboardButton(text="📝 Переименовать", callback_data=f"adm_rr_rename:{name}"))
    markup.add(InlineKeyboardButton(text="🗑 Удалить редкость", callback_data=f"adm_rr_del:{name}"))
    markup.add(InlineKeyboardButton(text="🔙 К списку", callback_data="adm_set_rarities"))

    bot.send_message(call.message.chat.id, text, reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data.startswith("adm_rr_f:"))
def adm_rr_field(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)

    raw = call.data.split(":", 2)
    name = raw[1]
    field = raw[2]

    if name not in get_rarities():
        bot.send_message(call.message.chat.id, "❌ Редкость не найдена.")
        return

    set_state(call.from_user.id, S.SETTINGS_WAITING_VALUE, setting_key=f"rr:{name}:{field}")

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
        bot.send_message(call.message.chat.id, "❌ Неизвестное поле.")
        return

    bot.send_message(call.message.chat.id,
        f"🎨 <b>{escape_html(name)}</b>\n{THICK_LINE}\n"
        f"{prompt}\n\n<i>Отмена: /cancel</i>")

# ============ ПЕРЕИМЕНОВАНИЕ РЕДКОСТИ ============

@bot.callback_query_handler(func=lambda call: call.data.startswith("adm_rr_rename:"))
def adm_rr_rename_start(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)

    old_name = call.data.split(":", 1)[1]
    if old_name not in get_rarities():
        bot.answer_callback_query(call.id, "❌ Редкость не найдена", show_alert=True)
        return

    set_state(call.from_user.id, S.SETTINGS_WAITING_VALUE, setting_key=f"rr_rename:{old_name}")

    cards_count = sum(1 for d in cards_db.values() if d.get("rarity") == old_name)
    bot.send_message(call.message.chat.id,
        f"📝 <b>Переименование редкости</b>\n"
        f"{THICK_LINE}\n"
        f"Старое имя: <b>{escape_html(old_name)}</b>\n"
        f"🃏 Карт с этой редкостью: <b>{cards_count}</b>\n\n"
        f"Введите <b>новое название</b>:\n\n<i>Отмена: /cancel</i>")

# ============ УДАЛЕНИЕ РЕДКОСТИ ============

@bot.callback_query_handler(func=lambda call: call.data.startswith("adm_rr_del:"))
def adm_rr_delete(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return

    name = call.data.split(":", 1)[1]
    rarities = get_rarities()
    if name not in rarities:
        bot.answer_callback_query(call.id, "❌ Не найдена")
        return

    if len(rarities) <= 1:
        bot.answer_callback_query(call.id, "❌ Нельзя удалить последнюю редкость!", show_alert=True)
        return

    cards_with = [n for n, d in cards_db.items() if d.get("rarity") == name]
    if cards_with:
        bot.answer_callback_query(call.id, 
            f"❌ Сначала переназначь {len(cards_with)} карт(ы) на другую редкость",
            show_alert=True)
        return

    del rarities[name]
    settings["rarities"] = rarities
    save_settings()
    bot.answer_callback_query(call.id, f"✅ «{name}» удалена")
    show_rarities_menu(call.message.chat.id, message_id=call.message.message_id)

# ============ ДОБАВЛЕНИЕ РЕДКОСТИ ============

@bot.callback_query_handler(func=lambda call: call.data == "adm_rr_add")
def adm_rr_add_start(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)

    set_state(call.from_user.id, S.ADD_RARITY_NAME)
    bot.send_message(call.message.chat.id,
        f"➕ <b>Добавление редкости</b>\n{THICK_LINE}\n"
        f"Шаг 1/5: введите <b>название</b> редкости.\n"
        f"<i>Например: «Божественная», «Проклятая»</i>\n\n"
        f"<i>Отмена: /cancel</i>")


@bot.message_handler(func=check_state(S.ADD_RARITY_NAME))
def adm_rr_add_name(message):
    if not is_admin(message.from_user.id):
        clear_state(message.from_user.id)
        return
    if message.text and message.text.strip().lower() == "/cancel":
        clear_state(message.from_user.id)
        bot.reply_to(message, "❌ Отменено.")
        return
    if not message.text:
        bot.reply_to(message, "❌ Введите название текстом.")
        return

    name = message.text.strip()
    if name in get_rarities():
        bot.reply_to(message, f"❌ Редкость «{escape_html(name)}» уже есть. Введите другое название:")
        return

    set_state(message.from_user.id, S.ADD_RARITY_EMOJI, rr_name=name)
    bot.reply_to(message,
        f"🎨 <b>{escape_html(name)}</b>\n{THICK_LINE}\n"
        f"Шаг 2/5: отправьте <b>эмодзи</b>.\n"
        f"<i>Например: ✨, 💠, 🌟</i>\n\n<i>/cancel</i>")


@bot.message_handler(func=check_state(S.ADD_RARITY_EMOJI))
def adm_rr_add_emoji(message):
    if not is_admin(message.from_user.id):
        clear_state(message.from_user.id)
        return
    if message.text and message.text.strip().lower() == "/cancel":
        clear_state(message.from_user.id)
        bot.reply_to(message, "❌ Отменено.")
        return
    if not message.text:
        bot.reply_to(message, "❌ Отправьте эмодзи текстом.")
        return

    emoji = message.text.strip()
    data = get_state_data(message.from_user.id)
    set_state(message.from_user.id, S.ADD_RARITY_CHANCE, rr_name=data.get("rr_name"), rr_emoji=emoji)
    bot.reply_to(message,
        f"🎨 <b>{escape_html(data.get('rr_name', '—'))}</b> {emoji}\n"
        f"{THICK_LINE}\n"
        f"Шаг 3/5: введите <b>шанс</b> (в процентах, 0–100).\n"
        f"<i>Например: 0.5 или 5</i>\n\n<i>/cancel</i>")


@bot.message_handler(func=check_state(S.ADD_RARITY_CHANCE))
def adm_rr_add_chance(message):
    if not is_admin(message.from_user.id):
        clear_state(message.from_user.id)
        return
    if message.text and message.text.strip().lower() == "/cancel":
        clear_state(message.from_user.id)
        bot.reply_to(message, "❌ Отменено.")
        return
    try:
        chance = float((message.text or "").strip().replace(",", "."))
        if chance < 0 or chance > 100:
            raise ValueError
    except ValueError:
        bot.reply_to(message, "❌ Введите число от 0 до 100.")
        return

    update_state_data(message.from_user.id, rr_chance=chance)
    set_state(message.from_user.id, S.ADD_RARITY_EXP, **get_state_data(message.from_user.id))
    bot.reply_to(message,
        f"💎 Шаг 4/5: введите <b>награду опыта</b>: <code>мин макс</code>\n"
        f"<i>Например: 100 500</i>\n\n<i>/cancel</i>")


@bot.message_handler(func=check_state(S.ADD_RARITY_EXP))
def adm_rr_add_exp(message):
    if not is_admin(message.from_user.id):
        clear_state(message.from_user.id)
        return
    if message.text and message.text.strip().lower() == "/cancel":
        clear_state(message.from_user.id)
        bot.reply_to(message, "❌ Отменено.")
        return

    parts = (message.text or "").strip().split()
    if len(parts) != 2:
        bot.reply_to(message, "❌ Введите два числа через пробел: мин макс")
        return
    try:
        vmin, vmax = int(parts[0]), int(parts[1])
        if vmin < 0 or vmax < vmin:
            raise ValueError
    except ValueError:
        bot.reply_to(message, "❌ Некорректные числа (мин ≤ макс, оба ≥ 0).")
        return

    update_state_data(message.from_user.id, rr_exp=[vmin, vmax])
    set_state(message.from_user.id, S.ADD_RARITY_COINS, **get_state_data(message.from_user.id))
    bot.reply_to(message,
        f"💸 Шаг 5/5: введите <b>награду монет</b>: <code>мин макс</code>\n"
        f"<i>Например: 200 1000</i>\n\n<i>/cancel</i>")


@bot.message_handler(func=check_state(S.ADD_RARITY_COINS))
def adm_rr_add_coins(message):
    if not is_admin(message.from_user.id):
        clear_state(message.from_user.id)
        return
    if message.text and message.text.strip().lower() == "/cancel":
        clear_state(message.from_user.id)
        bot.reply_to(message, "❌ Отменено.")
        return

    parts = (message.text or "").strip().split()
    if len(parts) != 2:
        bot.reply_to(message, "❌ Введите два числа через пробел: мин макс")
        return
    try:
        vmin, vmax = int(parts[0]), int(parts[1])
        if vmin < 0 or vmax < vmin:
            raise ValueError
    except ValueError:
        bot.reply_to(message, "❌ Некорректные числа (мин ≤ макс, оба ≥ 0).")
        return

    data = get_state_data(message.from_user.id)
    clear_state(message.from_user.id)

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

    bot.reply_to(message,
        f"✅ <b>Редкость добавлена!</b>\n{THICK_LINE}\n"
        f"🎨 {emoji} <b>{escape_html(name)}</b>\n"
        f"🎲 Шанс: <b>{chance}%</b>\n"
        f"💎 Опыт: <b>{exp[0]}–{exp[1]}</b>\n"
        f"💸 Монеты: <b>{vmin}–{vmax}</b>\n"
        f"{THICK_LINE}\n"
        f"Теперь можно добавлять карты с этой редкостью.")

# ============ ЦЕНЫ ПРОДАЖИ ============

@bot.callback_query_handler(func=lambda call: call.data == "adm_set_sell_prices")
def adm_set_sell_prices(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)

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

    markup = InlineKeyboardMarkup()
    for name in rarities.keys():
        emoji = rarities[name].get("emoji", "❔")
        price = int(prices.get(name, 0))
        markup.add(InlineKeyboardButton(
            text=f"{emoji} {name} — {price}💸",
            callback_data=f"adm_sell:{name}",
        ))
    markup.add(InlineKeyboardButton(text="🔙 Назад", callback_data="adm_settings_menu"))

    bot.send_message(call.message.chat.id, text, reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data.startswith("adm_sell:"))
def adm_sell_edit(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)

    rarity = call.data.split(":", 1)[1]
    if rarity not in get_rarities():
        bot.send_message(call.message.chat.id, "❌ Редкость не найдена.")
        return

    set_state(call.from_user.id, S.SETTINGS_WAITING_VALUE, setting_key=f"sell:{rarity}")

    current = int(settings.get("sell_prices", {}).get(rarity, 0))
    bot.send_message(call.message.chat.id,
        f"💰 <b>{rarity}</b>\n{THICK_LINE}\n"
        f"Сейчас: <b>{current}💸</b>\n\n"
        f"Введите новую цену (≥0):\n\n"
        f"<i>0 — продажа отключена</i>\n<i>Отмена: /cancel</i>")

# ============ ЦЕНЫ АПГРЕЙДА ============

@bot.callback_query_handler(func=lambda call: call.data == "adm_set_upgrade_costs")
def adm_set_upgrade_costs(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)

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

    markup = InlineKeyboardMarkup()
    for branch, label in names.items():
        markup.add(InlineKeyboardButton(
            text=label, callback_data=f"adm_upg_branch:{branch}"
        ))
    markup.add(InlineKeyboardButton(text="🔙 Назад", callback_data="adm_settings_menu"))

    bot.send_message(call.message.chat.id, text, reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data.startswith("adm_upg_branch:"))
def adm_upg_branch(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)

    branch = call.data.split(":", 1)[1]
    if branch not in upgrade_costs:
        bot.send_message(call.message.chat.id, "❌ Неизвестная ветка.")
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

    markup = InlineKeyboardMarkup()
    for i, cost in enumerate(costs):
        markup.add(InlineKeyboardButton(
            text=f"Ур. {i+1} — {cost:,}",
            callback_data=f"adm_upg_set:{branch}:{i}",
        ))
    markup.add(InlineKeyboardButton(text="🔙 Назад", callback_data="adm_set_upgrade_costs"))

    bot.send_message(call.message.chat.id, text, reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data.startswith("adm_upg_set:"))
def adm_upg_set(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)

    try:
        _, branch, idx_str = call.data.split(":")
        idx = int(idx_str)
    except Exception:
        bot.send_message(call.message.chat.id, "❌ Ошибка.")
        return

    if branch not in upgrade_costs:
        bot.send_message(call.message.chat.id, "❌ Неизвестная ветка.")
        return

    costs = upgrade_costs[branch]
    if idx < 0 or idx >= len(costs):
        bot.send_message(call.message.chat.id, "❌ Уровень не найден.")
        return

    set_state(call.from_user.id, S.SETTINGS_WAITING_VALUE, setting_key=f"upg:{branch}:{idx}")

    names = {"cooldown": "⏱ Кулдаун", "coins": "💸 Монетки", "exp": "💎 Опыт"}
    bot.send_message(call.message.chat.id,
        f"⚡ <b>{names[branch]}</b>, уровень <b>{idx + 1}</b>\n"
        f"{THICK_LINE}\n"
        f"Текущая цена: <b>{costs[idx]:,}</b>\n\n"
        f"Введите новую цену (монет):\n\n<i>Отмена: /cancel</i>")

# ============ СБРОС НАСТРОЕК ============

@bot.callback_query_handler(func=lambda call: call.data == "adm_set_reset")
def adm_set_reset(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)

    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton(text="✅ Да, сбросить", callback_data="adm_set_reset_confirm"))
    markup.add(InlineKeyboardButton(text="❌ Отмена", callback_data="adm_settings_menu"))
    bot.send_message(call.message.chat.id,
        f"⚠️ <b>Сброс всех настроек</b>\n\n"
        f"Кулдаун, редкости, награды, тексты, кнопки вернутся к дефолтным.\n"
        f"<b>Карты не тронуты.</b>",
        reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data == "adm_set_reset_confirm")
def adm_set_reset_confirm(call):
    global settings
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return

    settings = _default_settings()
    save_settings()
    bot.answer_callback_query(call.id, "✅ Сброшено")
    adm_settings_menu(call)
    
    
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

# Автоматически включаем в редактор каждый текст из DEFAULT_SETTINGS, чтобы новые
# сообщения не оставались недоступными для администратора.
TEXT_KEYS.update({
    key: f"Дополнительный текст: {key}"
    for key in DEFAULT_SETTINGS.get("texts", {})
    if key not in TEXT_KEYS
})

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
# Включаем в редактор все подписи кнопок, объявленные в настройках по умолчанию.
BUTTON_KEYS.update({
    key: value for key, value in DEFAULT_SETTINGS.get("buttons", {}).items()
    if key not in BUTTON_KEYS
})

# ============ ТЕКСТЫ: СПИСОК ============

TEXTS_PER_PAGE = 8
BUTTONS_PER_PAGE = 8


def show_admin_texts_page(chat_id: int, page: int = 0, message_id: int = None):
    keys = list(TEXT_KEYS.items())
    total_pages = max(1, (len(keys) + TEXTS_PER_PAGE - 1) // TEXTS_PER_PAGE)
    page = max(0, min(page, total_pages - 1))
    start = page * TEXTS_PER_PAGE
    page_items = keys[start:start + TEXTS_PER_PAGE]
    markup = InlineKeyboardMarkup()
    for key, label in page_items:
        current = get_text(key)
        preview = current[:25] + ("…" if len(current) > 25 else "")
        preview = preview.replace("\n", " ")
        markup.add(InlineKeyboardButton(
            text=f"✏️ {label}: «{preview}»",
            callback_data=f"adm_text:{key}",
        ))
    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton(text="◀️", callback_data=f"adm_texts_page:{page - 1}"))
    nav.append(InlineKeyboardButton(text=f"{page + 1}/{total_pages}", callback_data="adm_noop"))
    if page < total_pages - 1:
        nav.append(InlineKeyboardButton(text="▶️", callback_data=f"adm_texts_page:{page + 1}"))
    markup.row(*nav)
    markup.add(InlineKeyboardButton(text="🔙 Назад", callback_data="adm_settings_menu"))
    text = (
        f"📝 <b>ТЕКСТЫ</b>\n{THICK_LINE}\n"
        f"Страница <b>{page + 1}/{total_pages}</b> · всего текстов: <b>{len(keys)}</b>\n"
        f"Выберите текст для редактирования.\n"
        f"{THICK_LINE}\n"
        f"<i>HTML разрешён. «-» — сброс к стандартному тексту.</i>"
    )
    if message_id:
        safe_edit_text(chat_id, message_id, text, markup)
    else:
        bot.send_message(chat_id, text, reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data == "adm_set_texts")
def adm_set_texts(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)
    show_admin_texts_page(call.message.chat.id, 0, call.message.message_id)


@bot.callback_query_handler(func=lambda call: call.data.startswith("adm_texts_page:"))
def adm_texts_page(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    try:
        page = int(call.data.split(":", 1)[1])
    except (TypeError, ValueError):
        bot.answer_callback_query(call.id, "Некорректная страница", show_alert=True)
        return
    bot.answer_callback_query(call.id)
    show_admin_texts_page(call.message.chat.id, page, call.message.message_id)


@bot.callback_query_handler(func=lambda call: call.data.startswith("adm_text:"))
def adm_text_value(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)

    key = call.data.split(":", 1)[1]
    if key not in TEXT_KEYS:
        bot.send_message(call.message.chat.id, "❌ Неверный ключ.")
        return

    set_state(call.from_user.id, S.SETTINGS_WAITING_VALUE, setting_key=f"text:{key}")
    current = get_text(key)
    preview = current[:3000]
    truncated = f"\n\n⚠️ <i>Показаны первые 3000 символов (всего {len(current)})</i>" if len(current) > 3000 else ""
    bot.send_message(call.message.chat.id,
        f"📝 <b>Редактирование: {escape_html(TEXT_KEYS[key])}</b>\n{THICK_LINE}\n"
        f"<b>Текущий:</b>\n<pre>{escape_html(preview)}</pre>{truncated}\n"
        f"{THICK_LINE}\nВведите новый текст:\n"
        f"<i>Отправьте «-», чтобы сбросить к стандартному.</i>\n\n<i>/cancel</i>")


# ============ КНОПКИ: СПИСОК ============


def show_admin_buttons_page(chat_id: int, page: int = 0, message_id: int = None):
    keys = list(BUTTON_KEYS.items())
    total_pages = max(1, (len(keys) + BUTTONS_PER_PAGE - 1) // BUTTONS_PER_PAGE)
    page = max(0, min(page, total_pages - 1))
    start = page * BUTTONS_PER_PAGE
    page_items = keys[start:start + BUTTONS_PER_PAGE]
    markup = InlineKeyboardMarkup()
    buttons_data = settings.get("buttons", {})
    for key, default in page_items:
        current = buttons_data.get(key, default)
        preview = current[:25] + ("…" if len(current) > 25 else "")
        markup.add(InlineKeyboardButton(
            text=f"✏️ {key}: «{preview}»",
            callback_data=f"adm_button:{key}",
        ))
    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton(text="◀️", callback_data=f"adm_buttons_page:{page - 1}"))
    nav.append(InlineKeyboardButton(text=f"{page + 1}/{total_pages}", callback_data="adm_noop"))
    if page < total_pages - 1:
        nav.append(InlineKeyboardButton(text="▶️", callback_data=f"adm_buttons_page:{page + 1}"))
    markup.row(*nav)
    markup.add(InlineKeyboardButton(text="🔙 Назад", callback_data="adm_settings_menu"))
    text = (
        f"🔘 <b>ТЕКСТЫ КНОПОК</b>\n{THICK_LINE}\n"
        f"Страница <b>{page + 1}/{total_pages}</b> · всего кнопок: <b>{len(keys)}</b>\n"
        f"Изменяйте подписи, не удаляя обязательные плейсхолдеры.\n"
        f"{THICK_LINE}\n"
        f"<i>Ограничение: 30 символов. «-» — стандартная подпись.</i>"
    )
    if message_id:
        safe_edit_text(chat_id, message_id, text, markup)
    else:
        bot.send_message(chat_id, text, reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data == "adm_set_buttons")
def adm_set_buttons(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)
    show_admin_buttons_page(call.message.chat.id, 0, call.message.message_id)


@bot.callback_query_handler(func=lambda call: call.data.startswith("adm_buttons_page:"))
def adm_buttons_page(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    try:
        page = int(call.data.split(":", 1)[1])
    except (TypeError, ValueError):
        bot.answer_callback_query(call.id, "Некорректная страница", show_alert=True)
        return
    bot.answer_callback_query(call.id)
    show_admin_buttons_page(call.message.chat.id, page, call.message.message_id)


@bot.callback_query_handler(func=lambda call: call.data.startswith("adm_button:"))
def adm_button_value(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)

    key = call.data.split(":", 1)[1]
    if key not in BUTTON_KEYS:
        bot.send_message(call.message.chat.id, "❌ Неверный ключ.")
        return

    set_state(call.from_user.id, S.SETTINGS_WAITING_VALUE, setting_key=f"button:{key}")
    buttons_data = settings.get("buttons", {})
    current = buttons_data.get(key, BUTTON_KEYS[key])
    bot.send_message(call.message.chat.id,
        f"🔘 <b>Редактирование кнопки</b>\n{THICK_LINE}\n"
        f"<b>Ключ:</b> <code>{key}</code>\n"
        f"<b>Текущий:</b> <code>{escape_html(current)}</code>\n"
        f"{THICK_LINE}\nВведите новую подпись (до 30 символов):\n"
        f"<i>Отправьте «-», чтобы сбросить к стандартной.</i>\n\n<i>/cancel</i>")

# ============ ЭКСПОРТ / ИМПОРТ ТЕКСТОВ ============

@bot.callback_query_handler(func=lambda call: call.data == "adm_texts_export")
def adm_texts_export(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)

    text = (
        f"📥 <b>ЭКСПОРТ / ИМПОРТ ТЕКСТОВ</b>\n"
        f"{THICK_LINE}\n"
        f"<b>Экспорт</b> — скачать JSON с текущими текстами и кнопками.\n"
        f"<b>Импорт</b> — загрузить JSON и заменить все тексты разом.\n"
        f"{THICK_LINE}\n"
        f"<i>Импорт заменит ТОЛЬКО texts и buttons.\n"
        f"Редкости, цены, кулдауны — не тронуты.</i>"
    )

    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton(text="📤 Скачать JSON", callback_data="texts_do_export"))
    markup.add(InlineKeyboardButton(text="📥 Загрузить JSON", callback_data="texts_do_import"))
    markup.add(InlineKeyboardButton(text="🔙 Назад", callback_data="adm_settings_menu"))

    bot.send_message(call.message.chat.id, text, reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data == "texts_do_export")
def texts_do_export(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)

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
        bot.send_document(
            call.message.chat.id, buf,
            caption=(
                f"📤 <b>Экспорт текстов</b>\n"
                f"{THICK_LINE}\n"
                f"📝 Текстов: <b>{len(export_data['texts'])}</b>\n"
                f"🔘 Кнопок: <b>{len(export_data['buttons'])}</b>\n"
                f"📅 {now_msk().strftime('%d.%m.%Y %H:%M')} МСК"
            )
        )
    except Exception as e:
        bot.send_message(call.message.chat.id, f"❌ Ошибка экспорта: {e}")


@bot.callback_query_handler(func=lambda call: call.data == "texts_do_import")
def texts_do_import(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)

    set_state(call.from_user.id, S.SETTINGS_WAITING_VALUE, setting_key="texts_import")

    bot.send_message(call.message.chat.id,
        f"📥 <b>Импорт текстов</b>\n{THICK_LINE}\n"
        f"Отправьте <b>.json</b> файл с экспортом текстов.\n\n"
        f"<b>Ожидаемый формат:</b>\n"
        f"<code>{{\"version\": 1, \"texts\": {{...}}, \"buttons\": {{...}}}}</code>\n\n"
        f"⚠️ <i>Текущие тексты будут заменены.</i>\n\n"
        f"<i>Отмена: /cancel</i>")
        
        
# ============ ОБРАБОТЧИК ВВОДА НАСТРОЕК ============

@bot.message_handler(content_types=['text', 'document'], func=check_state(S.SETTINGS_WAITING_VALUE))
def settings_value_input(message):
    if not is_admin(message.from_user.id):
        clear_state(message.from_user.id)
        return

    data = get_state_data(message.from_user.id)
    key = data.get("setting_key", "")

    # === Отмена (текстом) ===
    if message.text and message.text.strip().lower() == "/cancel":
        clear_state(message.from_user.id)
        bot.reply_to(message, "❌ Отменено.")
        return

    # === ИМПОРТ ТЕКСТОВ (документ JSON) ===
    if key == "texts_import":
        if not message.document:
            bot.reply_to(message,
                "❌ Отправьте <b>.json</b> файл.\nИли /cancel.")
            return

        try:
            file_info = bot.get_file(message.document.file_id)
            downloaded = bot.download_file(file_info.file_path)
            content = downloaded.decode("utf-8")
            imported = json.loads(content)
        except Exception as e:
            clear_state(message.from_user.id)
            bot.reply_to(message, f"❌ Ошибка чтения файла: {e}")
            return

        if not isinstance(imported, dict):
            bot.reply_to(message, "❌ JSON должен быть объектом.")
            return

        texts_imported = imported.get("texts", {})
        buttons_imported = imported.get("buttons", {})

        if not isinstance(texts_imported, dict) or not isinstance(buttons_imported, dict):
            bot.reply_to(message, "❌ Поля <code>texts</code> и <code>buttons</code> должны быть объектами.")
            return

        # Заменяем только разрешённые ключи
        settings["texts"] = dict(texts_imported)
        settings["buttons"] = dict(buttons_imported)
        save_settings()
        clear_state(message.from_user.id)

        bot.reply_to(message,
            f"✅ <b>Тексты импортированы!</b>\n"
            f"{THICK_LINE}\n"
            f"📝 Текстов: <b>{len(texts_imported)}</b>\n"
            f"🔘 Кнопок: <b>{len(buttons_imported)}</b>\n"
            f"{THICK_LINE}\n"
            f"<i>Перезапуск не нужен — изменения уже применились.</i>")
        return

    # === Всё остальное — текстом ===
    if not message.text:
        bot.reply_to(message, "❌ Введите текстом (или /cancel).")
        return

    text = message.text.strip()

    # ============ ДВИЖУХА ============
    if key == "movement":
        try:
            val = int(text)
            if val < 0:
                raise ValueError
        except ValueError:
            bot.reply_to(message, "❌ Введите целое число секунд (≥0).")
            return

        if val == 0:
            stop_movement()
            clear_state(message.from_user.id)
            bot.reply_to(message, "✅ Движуха остановлена.")
            return

        set_movement(val)
        clear_state(message.from_user.id)
        bot.reply_to(message,
            f"✅ <b>Движуха включена!</b>\n"
            f"{THICK_LINE}\n"
            f"⏳ Длительность: <b>{format_time(val)}</b>\n"
            f"⏱ Кулдаун карт: <b>{get_movement_cooldown()}</b> сек\n"
            f"{THICK_LINE}")
        return

    # ============ КУЛДАУН ============
    if key == "cooldown":
        try:
            val = int(text)
            if val < 0:
                raise ValueError
            settings["cooldown"] = val
            save_settings()
            clear_state(message.from_user.id)
            bot.reply_to(message, f"✅ Кулдаун → <b>{val}</b> сек ({format_time(val)})")
        except ValueError:
            bot.reply_to(message, "❌ Введите число секунд (≥0).")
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
                bot.reply_to(message, "❌ Введите целое число ≥1.")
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
            clear_state(message.from_user.id)
            bot.reply_to(message, f"✅ {label}")
            return

        if field in ("exp_mult", "coins_mult"):
            try:
                val = float(text.replace(",", "."))
                if val <= 0:
                    raise ValueError
            except ValueError:
                bot.reply_to(message, "❌ Введите число > 0.")
                return

            if field == "exp_mult":
                settings["vip_exp_mult"] = val
                label = f"💎 Множитель опыта → <b>×{val}</b>"
            else:
                settings["vip_coins_mult"] = val
                label = f"💸 Множитель монет → <b>×{val}</b>"
            save_settings()
            clear_state(message.from_user.id)
            bot.reply_to(message, f"✅ {label}")
            return

        clear_state(message.from_user.id)
        bot.reply_to(message, "❌ Неизвестное поле.")
        return

    # ============ БЕЛЫЙ СПИСОК ============
    if key == "wl_add":
        try:
            uid = int(text)
            if uid < 1:
                raise ValueError
        except ValueError:
            bot.reply_to(message, "❌ Введите корректный ID (число).")
            return
        whitelist_ids.add(uid)
        save_whitelist()
        clear_state(message.from_user.id)
        bot.reply_to(message, f"✅ ID <code>{uid}</code> добавлен в белый список.")
        return

    # ============ ТЕХ. РЕЖИМ ============
    if key == "tech_text":
        tech_mode["message"] = text
        save_tech_mode()
        clear_state(message.from_user.id)
        bot.reply_to(message, f"✅ Текст тех. режима обновлён.")
        return

    # ============ ПЕРЕИМЕНОВАНИЕ РЕДКОСТИ (ДО rr:!) ============
    if key.startswith("rr_rename:"):
        old_name = key.split(":", 1)[1]
        new_name = text.strip()

        if not new_name:
            bot.reply_to(message, "❌ Пустое имя.")
            return
        if new_name in get_rarities():
            bot.reply_to(message, f"❌ Редкость «{escape_html(new_name)}» уже есть.")
            return

        rarities = get_rarities()
        data_rr = rarities.pop(old_name, None)
        if data_rr is None:
            clear_state(message.from_user.id)
            bot.reply_to(message, "❌ Редкость исчезла.")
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
        clear_state(message.from_user.id)
        bot.reply_to(message,
            f"✅ Переименовано: <b>{escape_html(old_name)}</b> → <b>{escape_html(new_name)}</b>\n"
            f"🃏 Карт обновлено: <b>{changed}</b>")
        return

    # ============ РЕДКОСТИ ============
    if key.startswith("rr:"):
        parts = key.split(":", 2)
        if len(parts) < 3:
            clear_state(message.from_user.id)
            bot.reply_to(message, "❌ Ошибка сессии.")
            return
        _, name, field = parts
        rarities = get_rarities()
        if name not in rarities:
            clear_state(message.from_user.id)
            bot.reply_to(message, "❌ Редкость исчезла.")
            return

        if field == "emoji":
            rarities[name]["emoji"] = text
            save_settings()
            clear_state(message.from_user.id)
            bot.reply_to(message, f"✅ Эмодзи «{escape_html(name)}» → <b>{text}</b>")
            return

        if field == "chance":
            try:
                val = float(text.replace(",", "."))
                if val < 0 or val > 100:
                    raise ValueError
                rarities[name]["chance"] = val
                save_settings()
                clear_state(message.from_user.id)
                bot.reply_to(message, f"✅ Шанс «{escape_html(name)}» → <b>{val}%</b>")
            except ValueError:
                bot.reply_to(message, "❌ Введите число 0–100.")
            return

        if field in ("exp", "coins"):
            parts2 = text.split()
            if len(parts2) != 2:
                bot.reply_to(message, "❌ Введите два числа: мин макс")
                return
            try:
                vmin, vmax = int(parts2[0]), int(parts2[1])
                if vmin < 0 or vmax < vmin:
                    raise ValueError
            except ValueError:
                bot.reply_to(message, "❌ Некорректные числа (мин ≤ макс, оба ≥ 0).")
                return
            rarities[name][field] = [vmin, vmax]
            save_settings()
            clear_state(message.from_user.id)
            label = "💎 Опыт" if field == "exp" else "💸 Монеты"
            bot.reply_to(message, f"✅ {escape_html(name)} {label} → <b>{vmin}–{vmax}</b>")
            return

        clear_state(message.from_user.id)
        bot.reply_to(message, "❌ Неизвестное поле.")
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
            clear_state(message.from_user.id)
            bot.reply_to(message, f"✅ Цена «{rarity}» → <b>{val}💸</b>")
        except ValueError:
            bot.reply_to(message, "❌ Введите целое число ≥0.")
        return

    # ============ ЦЕНА АПГРЕЙДА ============
    if key.startswith("upg:"):
        parts = key.split(":")
        if len(parts) < 3:
            clear_state(message.from_user.id)
            bot.reply_to(message, "❌ Ошибка сессии.")
            return
        _, branch, idx_str = parts
        try:
            idx = int(idx_str)
            val = int(text)
            if val < 0:
                raise ValueError
        except ValueError:
            bot.reply_to(message, "❌ Введите целое число ≥0.")
            return

        if branch not in upgrade_costs:
            clear_state(message.from_user.id)
            bot.reply_to(message, "❌ Ветка не найдена.")
            return

        if idx < 0 or idx >= len(upgrade_costs[branch]):
            clear_state(message.from_user.id)
            bot.reply_to(message, "❌ Уровень не найден.")
            return

        upgrade_costs[branch][idx] = val
        save_upgrade_costs()
        clear_state(message.from_user.id)
        bot.reply_to(message, f"✅ Цена уровня {idx + 1} → <b>{val:,}</b>")
        return

    # ============ ТЕКСТЫ ============
    if key.startswith("text:"):
        tkey = key.split(":", 1)[1]
        if tkey not in TEXT_KEYS:
            clear_state(message.from_user.id)
            bot.reply_to(message, "❌ Неизвестный ключ.")
            return

        # «-» → сброс к дефолту
        if text == "-":
            if tkey in settings.get("texts", {}):
                del settings["texts"][tkey]
                save_settings()
                clear_state(message.from_user.id)
                bot.reply_to(message, f"✅ «{tkey}» сброшен к дефолту.")
            else:
                clear_state(message.from_user.id)
                bot.reply_to(message, "⚠️ Уже дефолтный.")
            return

        settings.setdefault("texts", {})[tkey] = text
        save_settings()
        clear_state(message.from_user.id)
        bot.reply_to(message, f"✅ Текст «{escape_html(TEXT_KEYS[tkey])}» обновлён.")
        return

    # ============ КНОПКИ ============
    if key.startswith("button:"):
        bkey = key.split(":", 1)[1]
        if bkey not in BUTTON_KEYS:
            clear_state(message.from_user.id)
            bot.reply_to(message, "❌ Неизвестный ключ.")
            return

        # «-» → сброс к дефолту
        if text == "-":
            if bkey in settings.get("buttons", {}):
                del settings["buttons"][bkey]
                save_settings()
                clear_state(message.from_user.id)
                bot.reply_to(message, f"✅ Кнопка «{bkey}» сброшена к дефолту.")
            else:
                clear_state(message.from_user.id)
                bot.reply_to(message, "⚠️ Уже дефолтная.")
            return

        # Валидация длины
        if len(text) > 30:
            bot.reply_to(message,
                f"❌ Слишком длинно (<b>{len(text)}</b>). Максимум <b>30</b> символов.\n"
                f"Попробуйте короче:")
            return

        # Валидация плейсхолдеров
        default = BUTTON_KEYS[bkey]
        required = set(re.findall(r"\{(\w+)\}", default))
        provided = set(re.findall(r"\{(\w+)\}", text))

        missing = required - provided
        if missing:
            bot.reply_to(message,
                f"❌ В тексте не хватает обязательных плейсхолдеров: "
                f"<code>{', '.join('{'+m+'}' for m in missing)}</code>\n\n"
                f"<i>Они нужны, чтобы бот подставил значения.</i>")
            return

        settings.setdefault("buttons", {})[bkey] = text
        save_settings()
        clear_state(message.from_user.id)
        bot.reply_to(message,
            f"✅ Кнопка «{escape_html(bkey)}» → <b>{escape_html(text)}</b>")
        return

    # ============ FALLBACK ============
    clear_state(message.from_user.id)
    bot.reply_to(message, "❌ Неизвестная настройка.")
    
    
# ============ ИВЕНТЫ: ГЛАВНОЕ МЕНЮ ============

@bot.callback_query_handler(func=lambda call: call.data == "adm_events_menu")
def adm_events_menu(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)

    if not is_feature_enabled("events"):
        bot.send_message(call.message.chat.id, "❌ Механика «Ивенты» выключена.")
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

    markup = InlineKeyboardMarkup()
    for i, evt in enumerate(active):
        eid = evt.get("id")
        markup.add(InlineKeyboardButton(
            text=f"⚙️ {evt.get('name', '—')}",
            callback_data=f"evt_manage:{eid}",
        ))
    markup.add(InlineKeyboardButton(text="➕ Создать ивент", callback_data="evt_create"))
    markup.add(InlineKeyboardButton(text="🔙 Назад", callback_data="adm_back"))

    if not safe_edit_text(call.message.chat.id, call.message.message_id, text, markup):
        bot.send_message(call.message.chat.id, text, reply_markup=markup)

# ============ СОЗДАНИЕ ИВЕНТА ============

@bot.callback_query_handler(func=lambda call: call.data == "evt_create")
def evt_create_start(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)

    set_state(call.from_user.id, S.NEW_EVENT_NAME)
    bot.send_message(call.message.chat.id,
        f"➕ <b>Новый ивент — Шаг 1/4</b>\n"
        f"{THICK_LINE}\n"
        f"Введите <b>название</b> ивента:\n"
        f"<i>Например: «Лавина монет»</i>\n\n"
        f"<i>Отмена: /cancel</i>")


@bot.message_handler(func=check_state(S.NEW_EVENT_NAME))
def evt_create_name(message):
    if not is_admin(message.from_user.id):
        clear_state(message.from_user.id)
        return
    if message.text and message.text.strip().lower() == "/cancel":
        clear_state(message.from_user.id)
        bot.reply_to(message, "❌ Отменено.")
        return
    if not message.text or len(message.text.strip()) < 2:
        bot.reply_to(message, "❌ Минимум 2 символа.")
        return

    set_state(message.from_user.id, S.NEW_EVENT_DESC, evt_name=message.text.strip()[:40])
    bot.reply_to(message,
        f"📝 <b>Шаг 2/4</b> — описание ивента (до 100 символов):\n"
        f"<i>Или «-» — без описания</i>\n\n<i>/cancel</i>")


@bot.message_handler(func=check_state(S.NEW_EVENT_DESC))
def evt_create_desc(message):
    if not is_admin(message.from_user.id):
        clear_state(message.from_user.id)
        return
    if message.text and message.text.strip().lower() == "/cancel":
        clear_state(message.from_user.id)
        bot.reply_to(message, "❌ Отменено.")
        return

    desc = (message.text or "").strip()
    if desc == "-":
        desc = ""
    desc = desc[:100]
    
    update_state_data(message.from_user.id, evt_desc=desc)
    set_state(message.from_user.id, S.NEW_EVENT_HOURS, **get_state_data(message.from_user.id))
    
    bot.reply_to(message,
        f"⏳ <b>Шаг 3/4</b> — длительность в <b>часах</b>:\n"
        f"<i>Например: 2 (два часа)</i>\n\n<i>/cancel</i>")


@bot.message_handler(func=check_state(S.NEW_EVENT_HOURS))
def evt_create_hours(message):
    if not is_admin(message.from_user.id):
        clear_state(message.from_user.id)
        return
    if message.text and message.text.strip().lower() == "/cancel":
        clear_state(message.from_user.id)
        bot.reply_to(message, "❌ Отменено.")
        return

    try:
        hours = float((message.text or "").strip().replace(",", "."))
        if hours <= 0 or hours > 720:  # максимум 30 дней
            raise ValueError
    except Exception:
        bot.reply_to(message, "❌ Введите число часов от 0.1 до 720.")
        return

    update_state_data(message.from_user.id, evt_hours=hours)
    set_state(message.from_user.id, S.NEW_EVENT_BUFFS, **get_state_data(message.from_user.id))
    
    bot.reply_to(message,
        f"🎁 <b>Шаг 4/4</b> — бонусы ивента\n"
        f"{THICK_LINE}\n"
        f"Введите <b>3 числа</b> через пробел:\n"
        f"<code>XP_mult COINS_mult RARE_mult</code>\n\n"
        f"<i>Например: <code>2 2 3</code> = ×2 опыт, ×2 монеты, ×3 шанс редких</i>\n"
        f"<i>Если бонус не нужен — ставьте 1</i>\n\n<i>/cancel</i>")


@bot.message_handler(func=check_state(S.NEW_EVENT_BUFFS))
def evt_create_buffs(message):
    if not is_admin(message.from_user.id):
        clear_state(message.from_user.id)
        return
    if message.text and message.text.strip().lower() == "/cancel":
        clear_state(message.from_user.id)
        bot.reply_to(message, "❌ Отменено.")
        return

    parts = (message.text or "").strip().split()
    if len(parts) != 3:
        bot.reply_to(message, "❌ Нужно ровно 3 числа: XP COINS RARE")
        return

    try:
        xp_mult = float(parts[0].replace(",", "."))
        coins_mult = float(parts[1].replace(",", "."))
        rare_mult = float(parts[2].replace(",", "."))
        if any(v <= 0 for v in (xp_mult, coins_mult, rare_mult)):
            raise ValueError
    except Exception:
        bot.reply_to(message, "❌ Все числа должны быть > 0.")
        return

    data = get_state_data(message.from_user.id)
    clear_state(message.from_user.id)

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

    bot.reply_to(message,
        f"✅ <b>Ивент создан!</b>\n"
        f"{THICK_LINE}\n"
        f"🎉 Название: <b>{escape_html(name)}</b>\n"
        f"📝 Описание: {escape_html(desc) if desc else '—'}\n"
        f"🎁 Бонусы: 💎×{xp_mult} | 💸×{coins_mult} | 🎲×{rare_mult}\n"
        f"⏳ До: <b>{until_dt.strftime('%d.%m.%Y %H:%M')} МСК</b>\n"
        f"{THICK_LINE}")

# ============ УПРАВЛЕНИЕ ИВЕНТОМ ============

@bot.callback_query_handler(func=lambda call: call.data.startswith("evt_manage:"))
def evt_manage(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)

    evt_id = call.data.split(":", 1)[1]
    events_list = settings.get("custom_events", [])
    evt = next((e for e in events_list if e.get("id") == evt_id), None)

    if not evt:
        bot.answer_callback_query(call.id, "❌ Ивент не найден", show_alert=True)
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

    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton(text="⏸ Пауза (на 1ч)", callback_data=f"evt_pause:{evt_id}"))
    markup.add(InlineKeyboardButton(text="⏩ Продлить на 1ч", callback_data=f"evt_extend:{evt_id}"))
    markup.add(InlineKeyboardButton(text="🗑 Удалить ивент", callback_data=f"evt_delete:{evt_id}"))
    markup.add(InlineKeyboardButton(text="🔙 К ивентам", callback_data="adm_events_menu"))

    if not safe_edit_text(call.message.chat.id, call.message.message_id, text, markup):
        bot.send_message(call.message.chat.id, text, reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data.startswith("evt_pause:"))
def evt_pause(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return

    evt_id = call.data.split(":", 1)[1]
    events_list = settings.get("custom_events", [])
    evt = next((e for e in events_list if e.get("id") == evt_id), None)

    if not evt:
        bot.answer_callback_query(call.id, "❌ Не найден")
        return

    # Пауза = сдвигаем until вперёд на 1 час
    try:
        until = parse_dt(evt["until"])
        evt["until"] = (until + timedelta(hours=1)).isoformat()
        evt["paused_until"] = (now_msk() + timedelta(hours=1)).isoformat()
        save_settings()
        bot.answer_callback_query(call.id, "⏸ Ивент на паузе 1 час", show_alert=True)
    except Exception as e:
        bot.answer_callback_query(call.id, f"❌ {e}", show_alert=True)

    evt_manage(call)


@bot.callback_query_handler(func=lambda call: call.data.startswith("evt_extend:"))
def evt_extend(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return

    evt_id = call.data.split(":", 1)[1]
    events_list = settings.get("custom_events", [])
    evt = next((e for e in events_list if e.get("id") == evt_id), None)

    if not evt:
        bot.answer_callback_query(call.id, "❌ Не найден")
        return

    try:
        until = parse_dt(evt["until"])
        evt["until"] = (until + timedelta(hours=1)).isoformat()
        save_settings()
        bot.answer_callback_query(call.id, "⏩ Продлён на 1 час", show_alert=True)
    except Exception as e:
        bot.answer_callback_query(call.id, f"❌ {e}", show_alert=True)

    evt_manage(call)


@bot.callback_query_handler(func=lambda call: call.data.startswith("evt_delete:"))
def evt_delete(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id)
        return

    evt_id = call.data.split(":", 1)[1]
    events_list = settings.get("custom_events", [])
    new_list = [e for e in events_list if e.get("id") != evt_id]

    if len(new_list) == len(events_list):
        bot.answer_callback_query(call.id, "❌ Не найден")
        return

    settings["custom_events"] = new_list
    save_settings()
    bot.answer_callback_query(call.id, "🗑 Ивент удалён", show_alert=True)
    adm_events_menu(call)
    
    
# ============ /ADMINS (ТОЛЬКО СОЗДАТЕЛЬ) ============

@bot.message_handler(commands=['admins'])
def admins_command(message):
    if not is_creator(message.from_user.id):
        return

    lines = [f"🛡️ <code>{CREATOR_ID}</code> — создатель"]
    if admins:
        for uid in sorted(admins):
            try:
                ch = bot.get_chat(uid)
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
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton(text="➕ Назначить админа", callback_data="adm_admin_add"))
    markup.add(InlineKeyboardButton(text="➖ Снять админа", callback_data="adm_admin_remove"))
    markup.add(InlineKeyboardButton(text="❌ Закрыть", callback_data="adm_admins_close"))
    bot.reply_to(message, text, reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data == "adm_admin_add")
def adm_admin_add(call):
    if not is_creator(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)
    set_state(call.from_user.id, S.ADMIN_WAITING_ID, action="add")
    bot.send_message(call.message.chat.id,
        f"👑 <b>Назначить админа</b>\n{THICK_LINE}\n"
        f"Отправьте <b>ID</b> или <b>@username</b>.\n\n"
        f"<i>Отмена: /cancel</i>")


@bot.callback_query_handler(func=lambda call: call.data == "adm_admin_remove")
def adm_admin_remove(call):
    if not is_creator(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)
    set_state(call.from_user.id, S.ADMIN_WAITING_ID, action="remove")
    bot.send_message(call.message.chat.id,
        f"👑 <b>Снять админа</b>\n{THICK_LINE}\n"
        f"Отправьте <b>ID</b> или <b>@username</b>.\n\n"
        f"<i>Отмена: /cancel</i>")


@bot.message_handler(func=check_state(S.ADMIN_WAITING_ID))
def adm_admin_id_input(message):
    if not is_creator(message.from_user.id):
        clear_state(message.from_user.id)
        return
    if message.text and message.text.strip().lower() == "/cancel":
        clear_state(message.from_user.id)
        bot.reply_to(message, "❌ Отменено.")
        return
    if not message.text:
        bot.reply_to(message, "❌ Введите ID или @username.")
        return

    target_id = _resolve_target_id(message.text)

    if not target_id:
        bot.reply_to(message, "❌ Не удалось определить игрока. Попробуйте снова (или /cancel):")
        return

    data = get_state_data(message.from_user.id)
    action = data.get("action")
    clear_state(message.from_user.id)

    if action == "add":
        if target_id == CREATOR_ID:
            bot.reply_to(message, "⚠️ Это вы — вы и так админ.")
            return
        if target_id in admins:
            bot.reply_to(message, f"⚠️ <code>{target_id}</code> уже админ.")
            return
        admins.add(target_id)
        save_admins()
        log_action(message.from_user.id, "Назначил админа", str(target_id))

        bot.reply_to(message,
            f"✅ <b>Назначен админ</b>\n{THICK_LINE}\n"
            f"🆔 <code>{target_id}</code>\n"
            f"👤 Всего назначенных: <b>{len(admins)}</b>")
        try:
            bot.send_message(target_id, "👑 Вам выданы права администратора.\nПроверьте: /admin")
        except Exception:
            pass

    elif action == "remove":
        if target_id == CREATOR_ID:
            bot.reply_to(message, "❌ Нельзя снять создателя.")
            return
        if target_id not in admins:
            bot.reply_to(message, f"⚠️ <code>{target_id}</code> не админ.")
            return
        admins.discard(target_id)
        save_admins()
        log_action(message.from_user.id, "Снял админа", str(target_id))

        bot.reply_to(message,
            f"✅ <b>Админ снят</b>\n{THICK_LINE}\n"
            f"🆔 <code>{target_id}</code>\n"
            f"👤 Всего назначенных: <b>{len(admins)}</b>")


@bot.callback_query_handler(func=lambda call: call.data == "adm_admins_close")
def adm_admins_close(call):
    if not is_creator(call.from_user.id):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id, "Закрыто")
    try:
        bot.delete_message(call.message.chat.id, call.message.message_id)
    except Exception:
        pass

# ============ /PING + UPTIME ============

@bot.message_handler(commands=['ping'])
def ping_command(message):
    if not is_admin(message.from_user.id):
        return

    t0 = time.time()
    try:
        bot.get_me()
        latency = int((time.time() - t0) * 1000)
    except Exception:
        latency = -1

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
    bot.reply_to(message, text)

# ============ ФОНОВЫЕ ЗАДАЧИ (THREADING) ============

def vip_expiry_loop():
    """Каждые 5 минут проверяет истёкшие VIP."""
    while True:
        try:
            time.sleep(300)
            now = now_msk()
            expired = []
            for uid, data in list(user_vip_promos.items()):
                exp = data.get("expires_at")
                if exp and now >= exp:
                    expired.append(uid)

            for uid in expired:
                del user_vip_promos[uid]
                try:
                    bot.send_message(uid,
                        "⭐ <b>Ваш VIP закончился!</b>\n\nПродлить: /vip")
                except Exception:
                    pass

            if expired:
                save_vip_promos()
                print(f"[VIP] Истёк у {len(expired)} игроков")
        except Exception as e:
            print(f"[VIP LOOP] Ошибка: {e}")
            time.sleep(60)


def chat_activity_save_loop():
    """Каждые 5 минут сохраняет chat_activity (только если были изменения)."""
    global _pending_chat_save
    while True:
        try:
            time.sleep(300)
            if _pending_chat_save:
                save_chat_activity()
                _pending_chat_save = False
                print(f"[CHAT SAVE] Сохранено {len(chat_activity)} чатов")
        except Exception as e:
            print(f"[CHAT SAVE LOOP] Ошибка: {e}")
            time.sleep(60)


def history_save_loop():
    """Раз в 5 минут сохраняет историю."""
    while True:
        try:
            time.sleep(300)
            if user_history:
                save_history()
        except Exception as e:
            print(f"[HISTORY SAVE] Ошибка: {e}")
            time.sleep(60)


def blocked_expiry_loop():
    """Раз в 5 минут снимает истёкшие временные баны."""
    while True:
        try:
            time.sleep(300)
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
            time.sleep(60)


def events_cleanup_loop():
    """Раз в 5 минут убирает истёкшие ивенты."""
    while True:
        try:
            time.sleep(300)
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
            time.sleep(60)



# ============ АУКЦИОН (МАРКЕТПЛЕЙС) ============
# Игрок выставляет карту по цене, другие покупают.
# Всё через /auction — меню с 3 кнопками.

AUCTIONS_FILE = "auctions.json"
AUCTION_LOTS_PER_PAGE = 8
AUCTION_MY_PER_PAGE = 8

auction_lots: dict = {}
_auction_counter: int = 1


def _load_auctions():
    global auction_lots, _auction_counter
    raw = _load_file(AUCTIONS_FILE, {})
    if isinstance(raw, dict):
        items = raw.get("items", {})
        auction_lots = {str(k): v for k, v in items.items()} if isinstance(items, dict) else {}
        _auction_counter = int(raw.get("counter", 1))
    else:
        auction_lots = {}
        _auction_counter = 1


def save_auctions():
    _save(AUCTIONS_FILE, {"items": auction_lots, "counter": _auction_counter})


def _active_lots() -> list:
    result = []
    for lid, lot in auction_lots.items():
        if not isinstance(lot, dict): continue
        if str(lot.get("status", "active")).strip().lower() not in ("active", "активен"): continue
        try:
            if not lot.get("card_name") or not lot.get("seller_id") or int(lot.get("price", 0) or 0) <= 0: continue
            int(lot.get("seller_id"))
        except Exception:
            continue
        result.append((str(lid), lot))
    result.sort(key=lambda x: x[1].get("created_at", ""), reverse=True)
    return result


def _my_lots(user_id: int) -> list:
    return [(lid, lot) for lid, lot in _active_lots() if int(lot["seller_id"]) == user_id]


def _get_lot(lid: str):
    lot = auction_lots.get(str(lid))
    if not isinstance(lot, dict) or str(lot.get("status", "active")).strip().lower() not in ("active", "активен"):
        return None
    return lot


def _fmt_lot_button(lot: dict) -> str:
    card = lot["card_name"]
    rarity = get_card_rarity(card)
    emoji = (get_rarity(rarity) or {}).get("emoji", "⚪")
    icon = get_card_media_icon(card)
    return f"{icon} {emoji} {card} — {int(lot['price']):,}"


# ---------- Главное меню ----------

def show_auction_menu(chat_id: int, user_id: int, message_id: int = None, reply_to: int = None):
    active = _active_lots()
    my = _my_lots(user_id)
    text = (
        f"🏛 <b>АУКЦИОН</b>\n"
        f"{THICK_LINE}\n"
        f"🛒 Лотов в продаже: <b>{len(active)}</b>\n"
        f"📦 Ваших лотов: <b>{len(my)}</b>\n"
        f"💸 Ваши монеты: <b>{user_coins.get(user_id, 0):,}</b>\n"
        f"{THICK_LINE}\n"
        f"<i>Выставляйте карты и покупайте карты других игроков.</i>"
    )
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton(text="📤 Выставить карту", callback_data=f"auc_sell:{user_id}:0"))
    markup.add(InlineKeyboardButton(text="🛒 Купить карту", callback_data=f"auc_buy:{user_id}:0"))
    markup.add(InlineKeyboardButton(text=f"📦 Мои карты ({len(my)})", callback_data=f"auc_my:{user_id}:0"))
    markup.add(InlineKeyboardButton(text="❌ Закрыть", callback_data=f"auc_close:{user_id}"))

    if message_id:
        if safe_edit_text(chat_id, message_id, text, markup):
            return
    bot.send_message(chat_id, text, reply_markup=markup, reply_to_message_id=reply_to)


@bot.message_handler(commands=['auction', 'auc', 'аукцион'])
@bot.message_handler(func=lambda m: m.text and m.text.lower() in {"аукцион", "аукционы", "лоты", "аук"})
def auction_cmd(message):
    if not is_feature_enabled("auction", message.from_user.id):
        return
    log_activity(message.from_user.id)
    show_auction_menu(message.chat.id, message.from_user.id, reply_to=message.message_id)


@bot.callback_query_handler(func=lambda call: call.data.startswith("auc_close:"))
def auc_close(call):
    try: owner_id = int(call.data.split(":", 1)[1])
    except Exception: bot.answer_callback_query(call.id); return
    if call.from_user.id != owner_id:
        bot.answer_callback_query(call.id, get_text("wrong_user"), show_alert=True); return
    bot.answer_callback_query(call.id, "Закрыто")
    try: bot.delete_message(call.message.chat.id, call.message.message_id)
    except Exception: pass


@bot.callback_query_handler(func=lambda call: call.data.startswith("auc_menu:"))
def auc_menu_back(call):
    try: owner_id = int(call.data.split(":", 1)[1])
    except Exception: bot.answer_callback_query(call.id); return
    if call.from_user.id != owner_id:
        bot.answer_callback_query(call.id, get_text("wrong_user"), show_alert=True); return
    bot.answer_callback_query(call.id)
    show_auction_menu(call.message.chat.id, owner_id, message_id=call.message.message_id)


@bot.callback_query_handler(func=lambda call: call.data == "auc_noop")
def auc_noop(call):
    bot.answer_callback_query(call.id)


# ---------- 📤 Выставить карту ----------

@bot.callback_query_handler(func=lambda call: call.data.startswith("auc_sell:"))
def auc_sell_list(call):
    try:
        _, owner_str, page_str = call.data.split(":")
        owner_id = int(owner_str); page = int(page_str)
    except Exception: bot.answer_callback_query(call.id); return
    if call.from_user.id != owner_id:
        bot.answer_callback_query(call.id, get_text("wrong_user"), show_alert=True); return
    if not is_feature_enabled("auction", owner_id):
        bot.answer_callback_query(call.id, "❌ Аукцион отключён", show_alert=True); return
    bot.answer_callback_query(call.id)

    sorted_cards = _sorted_inventory_cards(owner_id)
    if not sorted_cards:
        text = f"📤 <b>ВЫСТАВИТЬ КАРТУ</b>\n{THICK_LINE}\n📭 У вас нет карт в инвентаре."
        markup = InlineKeyboardMarkup()
        markup.add(InlineKeyboardButton(text="🔙 Назад", callback_data=f"auc_menu:{owner_id}"))
        if not safe_edit_text(call.message.chat.id, call.message.message_id, text, markup):
            bot.send_message(call.message.chat.id, text, reply_markup=markup)
        return

    counts = _inventory_counts(owner_id)
    total = len(sorted_cards)
    total_pages = max(1, (total + AUCTION_LOTS_PER_PAGE - 1) // AUCTION_LOTS_PER_PAGE)
    page = max(0, min(page, total_pages - 1))
    start = page * AUCTION_LOTS_PER_PAGE
    page_items = sorted_cards[start:start + AUCTION_LOTS_PER_PAGE]

    markup = InlineKeyboardMarkup()
    for i, card in enumerate(page_items):
        c = counts.get(card, 0)
        rarity = get_card_rarity(card)
        emoji = (get_rarity(rarity) or {}).get("emoji", "⚪")
        icon = get_card_media_icon(card)
        global_idx = start + i
        markup.add(InlineKeyboardButton(
            text=f"{icon} {emoji} {card} — {c} шт.",
            callback_data=f"auc_sell_pick:{owner_id}:{global_idx}",
        ))

    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton(text="◀️", callback_data=f"auc_sell:{owner_id}:{page-1}"))
    nav.append(InlineKeyboardButton(text=f"{page+1}/{total_pages}", callback_data="auc_noop"))
    if page < total_pages - 1:
        nav.append(InlineKeyboardButton(text="▶️", callback_data=f"auc_sell:{owner_id}:{page+1}"))
    if nav:
        markup.row(*nav)
    markup.add(InlineKeyboardButton(text="🔙 Назад", callback_data=f"auc_menu:{owner_id}"))

    text = f"📤 <b>ВЫСТАВИТЬ КАРТУ</b>\n{THICK_LINE}\nВыберите карту для продажи:"
    if not safe_edit_text(call.message.chat.id, call.message.message_id, text, markup):
        bot.send_message(call.message.chat.id, text, reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data.startswith("auc_sell_pick:"))
def auc_sell_pick(call):
    try:
        _, owner_str, idx_str = call.data.split(":")
        owner_id = int(owner_str); idx = int(idx_str)
    except Exception: bot.answer_callback_query(call.id); return
    if call.from_user.id != owner_id:
        bot.answer_callback_query(call.id, get_text("wrong_user"), show_alert=True); return

    sorted_cards = _sorted_inventory_cards(owner_id)
    if idx < 0 or idx >= len(sorted_cards):
        bot.answer_callback_query(call.id, "❌ Карта не найдена", show_alert=True); return
    card_name = sorted_cards[idx]
    if card_name not in user_cards.get(owner_id, []):
        bot.answer_callback_query(call.id, "❌ Карта не найдена", show_alert=True); return

    for lot in auction_lots.values():
        if (lot.get("status") == "active"
                and int(lot["seller_id"]) == owner_id
                and lot["card_name"] == card_name):
            bot.answer_callback_query(call.id, "❌ Эта карта уже выставлена", show_alert=True)
            return

    bot.answer_callback_query(call.id)
    set_state(owner_id, "auc_set_price", card_name=card_name, global_idx=idx)
    bot.send_message(call.message.chat.id,
        f"📤 <b>Выставление карты</b>\n{THICK_LINE}\n"
        f"🃏 <b>{escape_html(card_name)}</b>\n\n"
        f"Введите <b>цену</b> в монетах (1–10 000 000):\n\n<i>Отмена: /cancel</i>")


@bot.message_handler(func=check_state("auc_set_price"))
def auc_set_price(message):
    uid = message.from_user.id
    if (message.text or "").strip().lower() == "/cancel":
        clear_state(uid); bot.reply_to(message, "❌ Отменено"); return
    try:
        price = int((message.text or "").strip())
        if not 1 <= price <= 10_000_000: raise ValueError
    except Exception:
        bot.reply_to(message, "❌ Введите целое число от 1 до 10 000 000."); return

    data = get_state_data(uid)
    card_name = data.get("card_name")
    clear_state(uid)

    if not card_name or card_name not in user_cards.get(uid, []):
        bot.reply_to(message, "❌ Карта отсутствует."); return

    for lot in auction_lots.values():
        if (lot.get("status") == "active"
                and int(lot["seller_id"]) == uid
                and lot["card_name"] == card_name):
            bot.reply_to(message, "❌ Эта карта уже выставлена."); return

    global _auction_counter
    user_cards[uid].remove(card_name)
    save_user_cards()

    lid = str(_auction_counter); _auction_counter += 1
    auction_lots[lid] = {
        "card_name": card_name,
        "seller_id": uid,
        "seller_name": message.from_user.first_name or f"ID {uid}",
        "price": price,
        "created_at": now_msk().isoformat(),
        "status": "active",
    }
    save_auctions()
    log_action(uid, "Выставил на аукцион", f"{card_name} за {price}")

    bot.reply_to(message,
        f"✅ <b>Лот выставлен!</b>\n{THICK_LINE}\n"
        f"🃏 <b>{escape_html(card_name)}</b>\n"
        f"💰 Цена: <b>{price:,}</b>\n\nЛот уже добавлен в общий список аукциона.")


# ---------- 🛒 Купить карту ----------

@bot.callback_query_handler(func=lambda call: call.data.startswith("auc_buy:"))
def auc_buy_list(call):
    try:
        _, owner_str, page_str = call.data.split(":")
        owner_id = int(owner_str); page = int(page_str)
    except Exception: bot.answer_callback_query(call.id); return
    if call.from_user.id != owner_id:
        bot.answer_callback_query(call.id, get_text("wrong_user"), show_alert=True); return
    if not is_feature_enabled("auction", owner_id):
        bot.answer_callback_query(call.id, "❌ Аукцион отключён", show_alert=True); return
    bot.answer_callback_query(call.id)

    # Показываем все активные лоты, включая собственные; свои можно просмотреть,
    # но покупка собственного лота запрещена обработчиком карточки.
    lots = list(_active_lots())

    if not lots:
        text = f"🛒 <b>КУПИТЬ КАРТУ</b>\n{THICK_LINE}\n📭 Активных лотов нет."
        markup = InlineKeyboardMarkup()
        markup.add(InlineKeyboardButton(text="🔙 Назад", callback_data=f"auc_menu:{owner_id}"))
        if not safe_edit_text(call.message.chat.id, call.message.message_id, text, markup):
            bot.send_message(call.message.chat.id, text, reply_markup=markup)
        return

    total = len(lots)
    total_pages = max(1, (total + AUCTION_LOTS_PER_PAGE - 1) // AUCTION_LOTS_PER_PAGE)
    page = max(0, min(page, total_pages - 1))
    start = page * AUCTION_LOTS_PER_PAGE
    page_items = lots[start:start + AUCTION_LOTS_PER_PAGE]

    markup = InlineKeyboardMarkup()
    for lid, lot in page_items:
        markup.add(InlineKeyboardButton(
            text=_fmt_lot_button(lot),
            callback_data=f"auc_buy_view:{owner_id}:{lid}:{page}",
        ))

    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton(text="◀️", callback_data=f"auc_buy:{owner_id}:{page-1}"))
    nav.append(InlineKeyboardButton(text=f"{page+1}/{total_pages}", callback_data="auc_noop"))
    if page < total_pages - 1:
        nav.append(InlineKeyboardButton(text="▶️", callback_data=f"auc_buy:{owner_id}:{page+1}"))
    if nav:
        markup.row(*nav)
    markup.add(InlineKeyboardButton(text="🔙 Назад", callback_data=f"auc_menu:{owner_id}"))

    text = (
        f"🛒 <b>КУПИТЬ КАРТУ</b>\n{THICK_LINE}\n"
        f"📦 Лотов: <b>{total}</b>\n"
        f"💸 Ваши монеты: <b>{user_coins.get(owner_id, 0):,}</b>\n"
        f"Нажмите на лот:"
    )
    if not safe_edit_text(call.message.chat.id, call.message.message_id, text, markup):
        bot.send_message(call.message.chat.id, text, reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data.startswith("auc_buy_view:"))
def auc_buy_view(call):
    try:
        _, owner_str, lid, page_str = call.data.split(":")
        owner_id = int(owner_str); page = int(page_str)
    except Exception: bot.answer_callback_query(call.id); return
    if call.from_user.id != owner_id:
        bot.answer_callback_query(call.id, get_text("wrong_user"), show_alert=True); return

    lot = _get_lot(lid)
    if not lot:
        bot.answer_callback_query(call.id, "❌ Лот больше неактивен", show_alert=True); return
    is_own_lot = int(lot["seller_id"]) == owner_id
    bot.answer_callback_query(call.id)

    card = lot["card_name"]
    rarity = get_card_rarity(card)
    emoji = (get_rarity(rarity) or {}).get("emoji", "⚪")
    price = int(lot["price"])
    balance = user_coins.get(owner_id, 0)

    try:
        ch = bot.get_chat(int(lot["seller_id"]))
        seller_name = ch.first_name or f"ID {lot['seller_id']}"
    except Exception:
        seller_name = lot.get("seller_name") or f"ID {lot['seller_id']}"

    text = (
        f"🏛 <b>ЛОТ #{lid}</b>\n{THICK_LINE}\n"
        f"🃏 <b>{escape_html(card)}</b>\n"
        f"🎨 Редкость: <b>{emoji} {rarity}</b>\n"
        f"👤 Продавец: <b>{escape_html(seller_name)}</b>\n"
        f"{THICK_LINE}\n"
        f"💰 Цена: <b>{price:,}</b>\n"
        f"💸 У вас: <b>{balance:,}</b>\n"
        f"{THICK_LINE}"
    )
    markup = InlineKeyboardMarkup()
    if is_own_lot:
        markup.add(InlineKeyboardButton(text="📌 Это ваш лот", callback_data="auc_noop"))
    elif balance >= price:
        markup.add(InlineKeyboardButton(
            text=f"✅ Купить за {price:,}",
            callback_data=f"auc_buy_confirm:{owner_id}:{lid}:{page}",
        ))
    else:
        markup.add(InlineKeyboardButton(text="❌ Недостаточно монет", callback_data="auc_noop"))
    markup.add(InlineKeyboardButton(text="🔙 К списку", callback_data=f"auc_buy:{owner_id}:{page}"))

    if not safe_edit_text(call.message.chat.id, call.message.message_id, text, markup):
        bot.send_message(call.message.chat.id, text, reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data.startswith("auc_buy_confirm:"))
def auc_buy_confirm(call):
    try:
        _, owner_str, lid, page_str = call.data.split(":")
        owner_id = int(owner_str); page = int(page_str)
    except Exception: bot.answer_callback_query(call.id); return
    if call.from_user.id != owner_id:
        bot.answer_callback_query(call.id, get_text("wrong_user"), show_alert=True); return

    lot = _get_lot(lid)
    if not lot:
        bot.answer_callback_query(call.id, "❌ Лот больше неактивен", show_alert=True); return
    seller_id = int(lot["seller_id"])
    if seller_id == owner_id:
        bot.answer_callback_query(call.id, "❌ Это ваш лот", show_alert=True); return

    price = int(lot["price"])
    balance = user_coins.get(owner_id, 0)
    if balance < price:
        bot.answer_callback_query(call.id, f"❌ Нужно {price:,} монет", show_alert=True); return

    card = lot["card_name"]

    user_coins[owner_id] = balance - price
    user_coins[seller_id] = user_coins.get(seller_id, 0) + price
    user_cards.setdefault(owner_id, []).append(card)
    lot["status"] = "sold"
    lot["buyer_id"] = owner_id
    lot["sold_at"] = now_msk().isoformat()

    save_coins(); save_user_cards(); save_auctions()
    log_action(owner_id, "Купил на аукционе", f"{card} за {price}")
    log_action(seller_id, "Продал на аукционе", f"{card} за {price}")

    bot.answer_callback_query(call.id, f"✅ Куплено за {price:,}", show_alert=True)

    try:
        bot.send_message(seller_id,
            f"✅ <b>Вашу карту купили!</b>\n{THICK_LINE}\n"
            f"🃏 <b>{escape_html(card)}</b>\n"
            f"💰 Получено: <b>{price:,}</b>")
    except Exception:
        pass

    new_text = (
        f"✅ <b>Покупка успешна!</b>\n{THICK_LINE}\n"
        f"🃏 <b>{escape_html(card)}</b>\n"
        f"💰 Оплачено: <b>{price:,}</b>\n"
        f"{THICK_LINE}\n"
        f"Карта добавлена в инвентарь."
    )
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton(text="🔙 К списку лотов", callback_data=f"auc_buy:{owner_id}:{page}"))
    if not safe_edit_text(call.message.chat.id, call.message.message_id, new_text, markup):
        bot.send_message(call.message.chat.id, new_text, reply_markup=markup)


# ---------- 📦 Мои карты ----------

@bot.callback_query_handler(func=lambda call: call.data.startswith("auc_my:"))
def auc_my_list(call):
    try:
        _, owner_str, page_str = call.data.split(":")
        owner_id = int(owner_str); page = int(page_str)
    except Exception: bot.answer_callback_query(call.id); return
    if call.from_user.id != owner_id:
        bot.answer_callback_query(call.id, get_text("wrong_user"), show_alert=True); return
    bot.answer_callback_query(call.id)

    lots = _my_lots(owner_id)
    if not lots:
        text = f"📦 <b>МОИ ЛОТЫ</b>\n{THICK_LINE}\n📭 Вы не выставили ни одной карты."
        markup = InlineKeyboardMarkup()
        markup.add(InlineKeyboardButton(text="🔙 Назад", callback_data=f"auc_menu:{owner_id}"))
        if not safe_edit_text(call.message.chat.id, call.message.message_id, text, markup):
            bot.send_message(call.message.chat.id, text, reply_markup=markup)
        return

    total = len(lots)
    total_pages = max(1, (total + AUCTION_MY_PER_PAGE - 1) // AUCTION_MY_PER_PAGE)
    page = max(0, min(page, total_pages - 1))
    start = page * AUCTION_MY_PER_PAGE
    page_items = lots[start:start + AUCTION_MY_PER_PAGE]

    markup = InlineKeyboardMarkup()
    for lid, lot in page_items:
        markup.add(InlineKeyboardButton(
            text=_fmt_lot_button(lot),
            callback_data=f"auc_my_view:{owner_id}:{lid}:{page}",
        ))

    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton(text="◀️", callback_data=f"auc_my:{owner_id}:{page-1}"))
    nav.append(InlineKeyboardButton(text=f"{page+1}/{total_pages}", callback_data="auc_noop"))
    if page < total_pages - 1:
        nav.append(InlineKeyboardButton(text="▶️", callback_data=f"auc_my:{owner_id}:{page+1}"))
    if nav:
        markup.row(*nav)
    markup.add(InlineKeyboardButton(text="🔙 Назад", callback_data=f"auc_menu:{owner_id}"))

    text = f"📦 <b>МОИ ЛОТЫ ({total})</b>\n{THICK_LINE}\nНажмите на лот для управления:"
    if not safe_edit_text(call.message.chat.id, call.message.message_id, text, markup):
        bot.send_message(call.message.chat.id, text, reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data.startswith("auc_my_view:"))
def auc_my_view(call):
    try:
        _, owner_str, lid, page_str = call.data.split(":")
        owner_id = int(owner_str); page = int(page_str)
    except Exception: bot.answer_callback_query(call.id); return
    if call.from_user.id != owner_id:
        bot.answer_callback_query(call.id, get_text("wrong_user"), show_alert=True); return

    lot = _get_lot(lid)
    if not lot:
        bot.answer_callback_query(call.id, "❌ Лот неактивен", show_alert=True); return
    if int(lot["seller_id"]) != owner_id:
        bot.answer_callback_query(call.id, "❌ Это не ваш лот", show_alert=True); return
    bot.answer_callback_query(call.id)

    card = lot["card_name"]
    rarity = get_card_rarity(card)
    emoji = (get_rarity(rarity) or {}).get("emoji", "⚪")
    price = int(lot["price"])

    text = (
        f"📦 <b>ЛОТ #{lid}</b>\n{THICK_LINE}\n"
        f"🃏 <b>{escape_html(card)}</b>\n"
        f"🎨 Редкость: <b>{emoji} {rarity}</b>\n"
        f"💰 Цена: <b>{price:,}</b>\n"
        f"{THICK_LINE}"
    )
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton(
        text="🗑 Снять с продажи",
        callback_data=f"auc_my_cancel:{owner_id}:{lid}:{page}",
    ))
    markup.add(InlineKeyboardButton(text="🔙 К списку", callback_data=f"auc_my:{owner_id}:{page}"))

    if not safe_edit_text(call.message.chat.id, call.message.message_id, text, markup):
        bot.send_message(call.message.chat.id, text, reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data.startswith("auc_my_cancel:"))
def auc_my_cancel(call):
    try:
        _, owner_str, lid, page_str = call.data.split(":")
        owner_id = int(owner_str); page = int(page_str)
    except Exception: bot.answer_callback_query(call.id); return
    if call.from_user.id != owner_id:
        bot.answer_callback_query(call.id, get_text("wrong_user"), show_alert=True); return

    lot = _get_lot(lid)
    if not lot:
        bot.answer_callback_query(call.id, "❌ Лот неактивен", show_alert=True); return
    if int(lot["seller_id"]) != owner_id:
        bot.answer_callback_query(call.id, "❌ Это не ваш лот", show_alert=True); return

    card = lot["card_name"]
    user_cards.setdefault(owner_id, []).append(card)
    lot["status"] = "cancelled"
    lot["cancelled_at"] = now_msk().isoformat()
    save_user_cards(); save_auctions()
    log_action(owner_id, "Снял с аукциона", card)

    bot.answer_callback_query(call.id, "✅ Лот снят, карта возвращена", show_alert=True)
    auc_my_list(call)
# ============ HEALTH CHECK СЕРВЕР (FLASK) ============

# ============ ДЕП-ИГРЫ (только на игровые монетки) ============
# Казино, кости, шахта, дилер, монетка. Шансы и выплаты меняются в /admin → Деп-игры.
# /games всегда показывает игрокам текущие, настоящие значения.

try:
    from PIL import Image as _GImage, ImageDraw as _GDraw
except ImportError:
    _GImage = _GDraw = None

game_lock = threading.RLock()
game_sessions: dict = {}          # "uid:игра" -> партия шахты/дилера
_games_dirty = threading.Event()
_game_busy: dict = {}             # uid -> до какого времени идёт анимация
_used_choice_msgs: set = set()    # защита от двойного нажатия на выбор
ANIM_DELAY = 3.6

GAMES = {
    "roulette": {"icon": "🎡", "name": "Рулетка", "cmd": "/roulette 100 красное", "word": "рулетка 100 красное",
                 "desc": "Красное и чёрное платят x2, зеро x36."},
    "wheel": {"icon": "🎯", "name": "Колесо фортуны", "cmd": "/wheel 100", "word": "колесо 100",
              "desc": "Крути колесо: от x0 до x10."},
    "casino": {"icon": "🎰", "name": "Казино", "cmd": "/casino 100", "word": "казино 100",
               "desc": "Крутишь три барабана. 777 — джекпот, три одинаковых — крупный выигрыш, пара — небольшой."},
    "dice":   {"icon": "🎲", "name": "Кости", "cmd": "/dice 100 6", "word": "кости 100 6",
               "desc": "Ставишь на число 1–6. Выпало твоё — джекпот, соседнее — немного монет."},
    "mines":  {"icon": "⛏", "name": "Шахта", "cmd": "/mines 100 7", "word": "шахта 100 7",
               "desc": "Поле 5×5, бомб от 5 до 10. Открывай клетки и забирай выигрыш до взрыва."},
    "dealer": {"icon": "🃏", "name": "Дилер", "cmd": "/dealer 100", "word": "дилер 100",
               "desc": "Карты против дилера. Набери больше порога, но не больше 21, и обыграй дилера."},
    "coin":   {"icon": "🪙", "name": "Монетка", "cmd": "/coin 100 орел", "word": "монетка 100 орел",
               "desc": "Орёл или решка."},
}

# (ключ, подпись, минимум, максимум, целое?)
_BET_PARAMS = [("min_bet", "Мин. ставка", 1, 10**9, True), ("max_bet", "Макс. ставка", 1, 10**9, True)]
GAME_PARAMS = {
    "roulette": [("zero_chance", "Шанс зеро, %", 0, 100, False), ("color_mult", "Множитель цвета", 0, 1000, False),
                 ("zero_mult", "Множитель зеро", 0, 1000, False)],
    "wheel": [(f"x{k}_chance", f"Шанс x{v}, %", 0, 100, False) for k, v in (("05", "0.5"), ("15", "1.5"), ("2", "2"), ("5", "5"), ("10", "10"))],
    "casino": [("jackpot_chance", "Шанс 777, %", 0, 100, False), ("triple_chance", "Шанс трёх, %", 0, 100, False),
               ("pair_chance", "Шанс пары, %", 0, 100, False), ("jackpot_mult", "Множитель 777", 0, 1000, False),
               ("triple_mult", "Множитель трёх", 0, 1000, False), ("pair_mult", "Множитель пары", 0, 1000, False)],
    "dice":   [("edge_chance", "Точное (1 и 6), %", 0, 100, False), ("mid_chance", "Точное (2–5), %", 0, 100, False),
               ("near_chance", "Каждый сосед, %", 0, 50, False), ("jackpot_mult", "Множитель джекпота", 0, 1000, False),
               ("near_mult", "Множитель соседа", 0, 100, False)],
    "mines":  [("rtp", "Коэффициент выплат, %", 1, 200, False), ("dud_chance", "Шанс осечки бомбы, %", 0, 90, False),
               ("max_mult", "Макс. множитель", 1, 10000, False)],
    "dealer": [("min_score", "Порог очков (надо больше)", 11, 20, True), ("dealer_stand", "Дилер берёт до", 12, 20, True),
               ("player_luck", "Удача игрока, %", 0, 100, False), ("dealer_luck", "Удача дилера, %", 0, 100, False),
               ("win_mult", "Множитель победы", 1, 100, False), ("blackjack_mult", "Множитель 21 с двух карт", 1, 100, False)],
    "coin":   [("win_chance", "Шанс выигрыша, %", 0, 100, False), ("win_mult", "Множитель", 0, 100, False)],
}


def gcfg(game: str) -> dict:
    return {**DEFAULT_GAMES[game], **settings.get("games", {}).get(game, {})}


def _num(x) -> str:
    x = float(x)
    return str(int(x)) if x == int(x) else f"{x:g}"


def _bal(uid: int) -> str:
    return f"💸 Баланс: <b>{user_coins.get(uid, 0)}</b>"


def _player(user) -> str:
    return escape_html(user.first_name or "Игрок")


def _mark_games_dirty() -> None:
    _games_dirty.set()


def _check_bet(uid: int, game: str, bet: int) -> str | None:
    """Текст ошибки или None, если ставить можно."""
    g = GAMES[game]
    if not is_feature_enabled(f"game_{game}", uid):
        return f"❌ Игра «{g['name']}» сейчас выключена."
    cfg = gcfg(game)
    if bet < cfg["min_bet"] or bet > cfg["max_bet"]:
        return f"❌ Ставка от <b>{_num(cfg['min_bet'])}</b> до <b>{_num(cfg['max_bet'])}</b> монеток."
    if user_coins.get(uid, 0) < bet:
        return f"❌ Не хватает монеток. {_bal(uid)}"
    return None


# ---------- Картинки и гифки (рисуются Pillow, файлы не нужны) ----------

SLOT_SYMBOLS = ["seven", "diamond", "bell", "cherry", "lemon", "star"]
SLOT_EMOJI = {"seven": "7️⃣", "diamond": "💎", "bell": "🔔", "cherry": "🍒", "lemon": "🍋", "star": "⭐"}


def _draw_symbol(d, sym: str, cx: int, cy: int) -> None:
    if sym == "seven":
        d.polygon([(cx-28, cy-32), (cx+30, cy-32), (cx+30, cy-20), (cx+4, cy+34), (cx-14, cy+34),
                   (cx+10, cy-16), (cx-28, cy-16)], fill=(220, 30, 45))
    elif sym == "diamond":
        d.polygon([(cx, cy+34), (cx-33, cy-8), (cx-17, cy-28), (cx+17, cy-28), (cx+33, cy-8)], fill=(40, 185, 235))
        d.line([(cx-33, cy-8), (cx+33, cy-8)], fill=(230, 250, 255), width=3)
    elif sym == "bell":
        d.pieslice([cx-25, cy-32, cx+25, cy+20], 180, 360, fill=(245, 185, 30))
        d.polygon([(cx-25, cy-7), (cx+25, cy-7), (cx+33, cy+20), (cx-33, cy+20)], fill=(245, 185, 30))
        d.ellipse([cx-9, cy+18, cx+9, cy+34], fill=(160, 105, 20))
    elif sym == "cherry":
        d.line([(cx-16, cy+8), (cx+8, cy-32), (cx+18, cy+6)], fill=(60, 140, 50), width=5)
        d.ellipse([cx-32, cy+2, cx-2, cy+32], fill=(200, 20, 50))
        d.ellipse([cx+3, cy, cx+33, cy+30], fill=(225, 35, 60))
    elif sym == "lemon":
        d.ellipse([cx-33, cy-23, cx+33, cy+23], fill=(250, 220, 40))
        d.ellipse([cx-20, cy-14, cx-4, cy-4], fill=(255, 245, 150))
    else:  # star
        pts = [(0, -34), (9, -11), (33, -11), (14, 5), (21, 30), (0, 15), (-21, 30), (-14, 5), (-33, -11), (-9, -11)]
        d.polygon([(cx+x, cy+y) for x, y in pts], fill=(150, 80, 220))


import math

_GW, _GH = 420, 300
_BACKDROP = []


class _Scaled:
    """Рисует в 4 раза крупнее; после уменьшения края получаются гладкими."""
    def __init__(self, draw, k):
        self.draw, self.k = draw, k

    def __getattr__(self, name):
        def call(xy, *args, **kw):
            xy = [tuple(v * self.k for v in p) if isinstance(p, (tuple, list)) else p * self.k for p in xy]
            for key in ("width", "radius"):
                if key in kw:
                    kw[key] *= self.k
            return getattr(self.draw, name)(xy, *args, **kw)
        return call


def _sprite(w, h, painter):
    img = _GImage.new("RGBA", (w * 4, h * 4), (0, 0, 0, 0))
    painter(_Scaled(_GDraw.Draw(img), 4))
    return img.resize((w, h), _GImage.LANCZOS)


def _backdrop():
    if not _BACKDROP:
        from PIL import ImageFont
        ramp = _GImage.linear_gradient("L").resize((_GW, _GH))
        img = _GImage.composite(_GImage.new("RGB", (_GW, _GH), (40, 4, 40)), _GImage.new("RGB", (_GW, _GH), (128, 10, 44)), ramp)
        d = _GDraw.Draw(img)
        for angle in range(0, 360, 20):  # лучи
            d.pieslice((-120, -160, _GW + 120, _GH + 170), angle, angle + 9, fill=(128, 18, 52) if angle % 40 else (112, 12, 56))
        d.rounded_rectangle((10, 50, _GW - 10, _GH - 14), 26, fill=(34, 6, 40), outline=(150, 94, 20), width=9)
        d.rounded_rectangle((13, 53, _GW - 13, _GH - 17), 23, outline=(255, 214, 96), width=3)
        d.rounded_rectangle((28, 74, _GW - 28, 258), 20, fill=(176, 116, 24), outline=(255, 230, 140), width=3)
        d.rounded_rectangle((36, 80, _GW - 36, 252), 16, fill=(52, 10, 46))
        d.rounded_rectangle((92, 8, _GW - 92, 58), 18, fill=(190, 20, 52), outline=(255, 214, 96), width=4)
        _BACKDROP.append(img)
        _BACKDROP.append(ImageFont.load_default(size=25))
    return _BACKDROP[0].copy()


def _title(d, text: str, color=(255, 232, 130)):
    d.rounded_rectangle((97, 13, _GW - 97, 53), 14, fill=(190, 20, 52))
    d.text((_GW // 2, 33), text, font=_BACKDROP[1], anchor="mm", fill=color, stroke_width=2, stroke_fill=(90, 0, 24))


def _stage(i, party=False):
    img = _backdrop()
    d = _GDraw.Draw(img)
    _title(d, "CBYT CASINO")
    bulbs = [(x, _GH - 16) for x in range(34, _GW - 30, 25)] + [(12, y) for y in range(78, _GH - 30, 25)]
    bulbs += [(_GW - 12, y) for y in range(78, _GH - 30, 25)] + [(x, 52) for x in (34, 60, 360, 386)]
    for k, (x, y) in enumerate(bulbs):
        lit = i % 4 < 2 if party else (k + i // 3) % 3 == 0
        if lit:
            d.ellipse((x - 7, y - 7, x + 7, y + 7), fill=(186, 108, 30))
        d.ellipse((x - 4, y - 4, x + 4, y + 4), fill=(255, 244, 180) if lit else (130, 70, 60))
    return img, d


_SYMBOL_CACHE: dict = {}
_GLOSS = {  # цвет сверху, снизу
    "seven": ((255, 96, 70), (176, 0, 36)), "lemon": ((255, 246, 110), (240, 172, 0)), "cherry": ((255, 70, 90), (150, 0, 44)),
    "bell": ((255, 232, 100), (214, 130, 0)), "diamond": ((150, 244, 255), (0, 118, 214)), "star": ((214, 140, 255), (104, 30, 184)),
}


def _symbol_sprite(sym: str):
    """Объёмный символ с обводкой и бликом; рисуется один раз."""
    if sym in _SYMBOL_CACHE:
        return _SYMBOL_CACHE[sym]
    from PIL import ImageChops, ImageFilter
    size = (400, 400)
    mask = _GImage.new("L", size, 0)
    m = _GDraw.Draw(mask)
    if sym == "seven":
        m.polygon([(62, 52), (348, 52), (348, 122), (262, 250), (236, 352), (130, 352), (160, 236), (244, 132), (128, 132), (120, 164), (62, 164)], fill=255)
    elif sym == "lemon":
        m.ellipse((56, 104, 344, 310), fill=255)
        m.polygon([(30, 214), (84, 164), (90, 250)], fill=255)
        m.polygon([(372, 196), (316, 150), (312, 254)], fill=255)
    elif sym == "cherry":
        m.ellipse((48, 208, 200, 356), fill=255)
        m.ellipse((206, 186, 354, 332), fill=255)
    elif sym == "bell":
        m.pieslice((100, 62, 300, 300), 180, 360, fill=255)
        m.polygon([(100, 180), (300, 180), (348, 300), (52, 300)], fill=255)
        m.rounded_rectangle((40, 280, 360, 322), 20, fill=255)
        m.ellipse((168, 312, 232, 368), fill=255)
        m.ellipse((178, 38, 222, 82), fill=255)
    elif sym == "diamond":
        m.polygon([(200, 362), (42, 156), (116, 58), (284, 58), (358, 156)], fill=255)
    else:
        m.polygon([(200 + r * math.sin(k * math.pi / 5), 208 - r * math.cos(k * math.pi / 5))
                   for k, r in enumerate([176, 78] * 5)], fill=255)
    img = _GImage.new("RGBA", size, (0, 0, 0, 0))
    d = _GDraw.Draw(img)
    if sym == "cherry":  # черенки и лист
        for x, y in ((122, 230), (280, 208)):
            d.line([(x, y), ((x + 250) // 2 - 16, 128), (250, 52)], fill=(46, 120, 40, 255), width=18, joint="curve")
        d.ellipse((246, 34, 356, 96), fill=(70, 172, 60, 255), outline=(24, 90, 30, 255), width=8)
    img.paste((70, 10, 34, 255), (0, 0), mask.filter(ImageFilter.MaxFilter(21)))
    img.paste((255, 240, 190, 255), (0, 0), mask.filter(ImageFilter.MaxFilter(9)))
    top, bottom = _GLOSS[sym]
    ramp = _GImage.linear_gradient("L").resize(size)
    img.paste(_GImage.composite(_GImage.new("RGB", size, bottom), _GImage.new("RGB", size, top), ramp), (0, 0), mask)
    shine = _GImage.new("L", size, 0)
    _GDraw.Draw(shine).ellipse((74, 60, 270, 190), fill=130)
    img.paste((255, 255, 255, 255), (0, 0), ImageChops.multiply(shine.filter(ImageFilter.GaussianBlur(14)), mask))
    d = _GDraw.Draw(img)
    if sym == "diamond":  # грани
        for line in ([(42, 156), (358, 156)], [(116, 58), (150, 156), (200, 362)], [(284, 58), (250, 156), (200, 362)], [(150, 156), (200, 58), (250, 156)]):
            d.line(line, fill=(226, 252, 255, 255), width=7)
    if sym == "lemon":
        d.ellipse((222, 54, 330, 118), fill=(84, 180, 56, 255), outline=(34, 100, 30, 255), width=9)
    _SYMBOL_CACHE[sym] = img.resize((100, 100), _GImage.LANCZOS)
    return _SYMBOL_CACHE[sym]


def _ease_back(t):
    t -= 1
    return 1 + t * t * (2.0 * t + 1.0)


def _slot_frames(result: list):
    sprites = {s: _symbol_sprite(s) for s in SLOT_SYMBOLS}
    ghosts = {}
    for name, sprite in sprites.items():
        ghosts[name] = sprite.copy()
        ghosts[name].putalpha(sprite.getchannel("A").point(lambda a: a // 3))
    shade = _GImage.new("RGBA", (104, 160), (0, 0, 0, 0))
    for y in range(160):
        _GDraw.Draw(shade).line((0, y, 104, y), fill=(40, 14, 70, int(215 * (abs(y - 80) / 80) ** 2.2)))
    mask = _GImage.new("L", (104, 160), 0)
    _GDraw.Draw(mask).rounded_rectangle((0, 0, 103, 159), 14, fill=255)
    stops, travel, previous, frames = (26, 34, 42), (12, 17, 22), [0.0] * 3, []
    win = len(set(result)) < 3
    for f in range(52):
        done = f >= stops[-1]
        img, d = _stage(f, party=win and done)
        for i in range(3):
            pos = travel[i] * 100 * _ease_back(min(1.0, f / stops[i]))
            speed, previous[i] = abs(pos - previous[i]), pos
            reel = _GImage.new("RGB", (104, 160), (253, 249, 242))
            first = int(pos // 100)
            for k in range(first - 1, first + 3):
                name = result[i] if k == travel[i] else SLOT_SYMBOLS[(k * 5 + i * 2) % len(SLOT_SYMBOLS)]
                top = int(30 + pos - k * 100)
                if speed > 40:  # след при быстром вращении
                    for lag in (44, 22):
                        reel.paste(ghosts[name], (2, top - lag), ghosts[name])
                reel.paste(sprites[name], (2, top), sprites[name])
            reel.paste(shade, (0, 0), shade)
            x = 40 + i * 118
            img.paste(reel, (x, 86), mask)
            hit = done and result.count(result[i]) > 1
            color = ((255, 80, 120) if f % 4 < 2 else (255, 240, 130)) if hit else (255, 204, 80)
            d.rounded_rectangle((x - 3, 83, x + 106, 248), 16, outline=color, width=6 if hit else 3)
        d.polygon([(22, 156), (34, 166), (22, 176)], fill=(255, 80, 120))
        d.polygon([(_GW - 22, 156), (_GW - 34, 166), (_GW - 22, 176)], fill=(255, 80, 120))
        if done and win:  # надпись и дождь из монет
            _title(d, "JACKPOT!" if len(set(result)) == 1 else "YOU WIN!", (255, 255, 255) if f % 4 < 2 else (255, 214, 60))
            for k in range(26):
                x, y = 30 + (k * 97) % (_GW - 60), (k * 53 + (f - stops[-1]) * (14 + k % 4 * 3)) % _GH
                half = max(2, abs(int(7 * math.cos(f * 0.7 + k))))
                d.ellipse((x - half, y - 7, x + half, y + 7), fill=(255, 208, 50), outline=(170, 104, 0), width=2)
        frames.append(img)
    return frames


_PIPS = {1: [(1, 1)], 2: [(0, 0), (2, 2)], 3: [(0, 0), (1, 1), (2, 2)], 4: [(0, 0), (2, 0), (0, 2), (2, 2)],
         5: [(0, 0), (2, 0), (1, 1), (0, 2), (2, 2)], 6: [(0, 0), (2, 0), (0, 1), (2, 1), (0, 2), (2, 2)]}


def _die_image(value: int):
    """Объёмный кубик с золотым кантом и глянцевыми точками."""
    key = ("die", value)
    if key not in _SYMBOL_CACHE:
        from PIL import ImageFilter
        img = _GImage.new("RGBA", (480, 512), (0, 0, 0, 0))
        d = _GDraw.Draw(img)
        d.rounded_rectangle((6, 44, 474, 508), 112, fill=(92, 34, 128, 255))
        d.rounded_rectangle((6, 6, 474, 466), 112, fill=(255, 208, 84, 255))
        mask = _GImage.new("L", img.size, 0)
        _GDraw.Draw(mask).rounded_rectangle((24, 24, 456, 448), 96, fill=255)
        ramp = _GImage.linear_gradient("L").resize(img.size)
        img.paste(_GImage.composite(_GImage.new("RGB", img.size, (206, 188, 238)), _GImage.new("RGB", img.size, (255, 254, 250)), ramp), (0, 0), mask)
        d = _GDraw.Draw(img)
        for px, py in _PIPS[value]:
            x, y, r = 120 + px * 120, 116 + py * 120, 66 if value == 1 else 46
            dark, light = ((150, 0, 44), (245, 50, 90)) if value == 1 else ((34, 8, 66), (104, 46, 160))
            d.ellipse((x - r - 5, y - r - 5, x + r + 5, y + r + 5), fill=(255, 208, 84, 255))
            d.ellipse((x - r, y - r, x + r, y + r), fill=dark + (255,))
            d.ellipse((x - r * 0.7, y - r * 0.55, x + r * 0.7, y + r * 0.85), fill=light + (255,))
            d.ellipse((x - r * 0.55, y - r * 0.7, x - r * 0.05, y - r * 0.3), fill=(255, 255, 255, 255))
        _SYMBOL_CACHE[key] = img.filter(ImageFilter.SMOOTH).resize((120, 128), _GImage.LANCZOS)
    return _SYMBOL_CACHE[key]


def _shadow(d, cx, height):
    w = max(20, 70 - height * 0.4)
    d.ellipse((cx - w, 248, cx + w, 262), fill=(20, 8, 40))


def _dice_frames(result: int):
    faces = {v: _die_image(v) for v in range(1, 7)}
    frames = []
    for f in range(46):
        t = min(1.0, f / 36)
        ease = 1 - (1 - t) ** 3
        height = abs(math.sin(t * math.pi * 3)) * 80 * (1 - t)
        value = result if t > 0.82 else (f // 3 * 5 + result) % 6 + 1
        die = faces[value].rotate((1 - ease) * 900, expand=True, resample=_GImage.BICUBIC)
        cx, cy = int(-60 + 270 * ease), int(180 - height)
        img, d = _stage(f, party=t >= 1)
        _shadow(d, cx, height)
        if t >= 1:
            r = 88 + 6 * math.sin(f * 0.8)
            d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=(255, 214, 90), width=3)
        img.paste(die, (cx - die.width // 2, cy - die.height // 2), die)
        frames.append(img)
    return frames


def _coin_face(side: str):
    """Золотая монета: орёл — корона, решка — единица в звезде."""
    key = ("coin", side)
    if key not in _SYMBOL_CACHE:
        from PIL import ImageFilter
        img = _GImage.new("RGBA", (640, 640), (0, 0, 0, 0))
        d = _GDraw.Draw(img)

        def disc(radius, top, bottom):
            mask = _GImage.new("L", img.size, 0)
            _GDraw.Draw(mask).ellipse((320 - radius, 320 - radius, 320 + radius, 320 + radius), fill=255)
            ramp = _GImage.linear_gradient("L").resize(img.size)
            img.paste(_GImage.composite(_GImage.new("RGB", img.size, bottom), _GImage.new("RGB", img.size, top), ramp), (0, 0), mask)

        disc(318, (150, 92, 0), (96, 56, 0))
        disc(300, (255, 238, 140), (206, 138, 8))
        for k in range(72):  # насечки по краю
            a = k * math.pi / 36
            d.line((320 + 262 * math.cos(a), 320 + 262 * math.sin(a), 320 + 298 * math.cos(a), 320 + 298 * math.sin(a)), fill=(160, 100, 4, 255), width=9)
        disc(252, (255, 250, 190), (222, 150, 10))
        disc(230, (214, 142, 6), (255, 224, 90))
        if side == "heads":
            shape = [(150, 420), (130, 220), (232, 300), (320, 160), (408, 300), (510, 220), (490, 420)]
        else:
            shape = [(320 + r * math.sin(k * math.pi / 8), 320 - r * math.cos(k * math.pi / 8)) for k, r in enumerate([200, 140] * 8)]
        d.polygon([(x + 8, y + 12) for x, y in shape], fill=(130, 78, 0, 255))
        d.polygon(shape, fill=(255, 236, 130, 255), outline=(120, 70, 0, 255), width=9)
        if side == "heads":
            d.rounded_rectangle((150, 420, 490, 468), 18, fill=(255, 236, 130, 255), outline=(120, 70, 0, 255), width=9)
            for x, y, color in ((130, 215, (60, 200, 250)), (320, 152, (240, 40, 80)), (510, 215, (60, 200, 250)), (240, 376, (90, 210, 90)), (320, 370, (240, 40, 80)), (400, 376, (90, 210, 90))):
                d.ellipse((x - 27, y - 27, x + 27, y + 27), fill=color + (255,), outline=(120, 70, 0, 255), width=7)
                d.ellipse((x - 14, y - 17, x, y - 5), fill=(255, 255, 255, 255))
        else:
            one = [(262, 250), (322, 196), (366, 196), (366, 420), (408, 420), (408, 462), (246, 462), (246, 420), (300, 420), (300, 276), (262, 304)]
            d.polygon([(x - 6, y - 8) for x, y in one], fill=(170, 100, 0, 255), outline=(100, 56, 0, 255), width=8)
        shine = _GImage.new("L", img.size, 0)
        _GDraw.Draw(shine).ellipse((100, 60, 440, 290), fill=105)
        img.paste((255, 255, 255, 255), (0, 0), shine.filter(ImageFilter.GaussianBlur(26)))
        clip = _GImage.new("L", img.size, 0)
        _GDraw.Draw(clip).ellipse((2, 2, 638, 638), fill=255)
        img.putalpha(clip)
        _SYMBOL_CACHE[key] = img.resize((160, 160), _GImage.LANCZOS)
    return _SYMBOL_CACHE[key]


def _coin_frames(result: str):
    other = "tails" if result == "heads" else "heads"
    faces = {side: _coin_face(side) for side in (result, other)}
    frames = []
    for f in range(46):
        t = min(1.0, f / 36)
        turn = math.cos((1 - (1 - t) ** 2.2) * 10 * math.pi)
        height = math.sin(math.pi * t) * 46
        if t >= 1:
            height = abs(math.sin((f - 36) * 0.8)) * max(0, 12 - (f - 36) * 1.5)
        width = max(10, int(140 * abs(turn)))
        coin = faces[result if turn >= 0 else other].resize((width, 140), _GImage.LANCZOS)
        top, left = int(100 - height), _GW // 2 - width // 2
        img, d = _stage(f, party=t >= 1)
        _shadow(d, _GW // 2, height)
        d.ellipse((left, top + 8, left + width, top + 148), fill=(150, 96, 12))
        img.paste(coin, (left, top), coin)
        frames.append(img)
    return frames


def _make_animation(frames):
    """(гифка, финальный кадр) в памяти. Общая палитра убирает мерцание."""
    sheet = _GImage.new("RGB", (_GW * 4, _GH))
    for k, index in enumerate((0, len(frames) // 3, len(frames) * 2 // 3, -1)):
        sheet.paste(frames[index], (k * _GW, 0))
    palette = sheet.quantize(255)
    flat = [frame.quantize(palette=palette, dither=0) for frame in frames]
    gif = io.BytesIO()
    flat[0].save(gif, format="GIF", save_all=True, append_images=flat[1:], duration=[50] * (len(flat) - 1) + [4000], loop=0)
    gif.seek(0)
    gif.name = "game.gif"
    last = io.BytesIO()
    frames[-1].save(last, format="PNG")
    last.seek(0)
    last.name = "result.png"
    return gif, last


def _send_animated(chat_id: int, wait_text: str, result_text: str, frames_fn, reply_to=None) -> None:
    """Шлёт гифку, через пару секунд меняет это же сообщение на результат."""
    try:
        gif, last = _make_animation(frames_fn())
        sent = bot.send_animation(chat_id, gif, caption=wait_text, reply_to_message_id=reply_to)
    except Exception:
        logging.exception("[GAMES] Не удалось отправить гифку")
        bot.send_message(chat_id, result_text, reply_to_message_id=reply_to)
        return

    def reveal():
        try:
            bot.edit_message_media(InputMediaPhoto(last, caption=result_text, parse_mode="HTML"),
                                   chat_id=chat_id, message_id=sent.message_id)
        except Exception:
            try:
                bot.edit_message_caption(result_text, chat_id=chat_id, message_id=sent.message_id)
            except Exception:
                logging.exception("[GAMES] Не удалось показать результат")

    timer = threading.Timer(ANIM_DELAY, reveal)
    timer.daemon = True
    timer.start()


# ---------- Казино, кости, монетка ----------

def _roll_casino():
    cfg = gcfg("casino")
    r = random.random() * 100
    if r < cfg["jackpot_chance"]:
        return ["seven"] * 3, cfg["jackpot_mult"], "🔥 ДЖЕКПОТ 777"
    r -= cfg["jackpot_chance"]
    if r < cfg["triple_chance"]:
        return [random.choice(SLOT_SYMBOLS[1:])] * 3, cfg["triple_mult"], "🎉 Три в ряд"
    r -= cfg["triple_chance"]
    if r < cfg["pair_chance"]:
        a, b = random.sample(SLOT_SYMBOLS, 2)
        reels = [a, a, b]
        random.shuffle(reels)
        return reels, cfg["pair_mult"], "✨ Пара"
    return random.sample(SLOT_SYMBOLS, 3), 0, "💨 Мимо"


def _roll_dice(choice: int):
    cfg = gcfg("dice")
    exact = cfg["edge_chance"] if choice in (1, 6) else cfg["mid_chance"]
    near = [n for n in (choice - 1, choice + 1) if 1 <= n <= 6]
    r = random.random() * 100
    if r < exact:
        return choice, cfg["jackpot_mult"], "🔥 ДЖЕКПОТ"
    r -= exact
    for n in near:
        if r < cfg["near_chance"]:
            return n, cfg["near_mult"], "🤏 Рядом"
        r -= cfg["near_chance"]
    others = [n for n in range(1, 7) if n != choice and n not in near]
    return random.choice(others), 0, "💨 Мимо"


def play_instant(chat_id: int, user, game: str, bet: int, choice=None, reply_to=None) -> None:
    uid = user.id
    with game_lock:
        error = _check_bet(uid, game, bet)
        if not error and time.time() < _game_busy.get(uid, 0):
            error = "⏳ Дождись конца прошлой игры."
        if not error:
            if game == "casino":
                reels, mult, title = _roll_casino()
                shown = " | ".join(SLOT_EMOJI[s] for s in reels)
                frames_fn = lambda: _slot_frames(reels)
            elif game == "dice":
                value, mult, title = _roll_dice(choice)
                shown = f"Твоё число: <b>{choice}</b> · Выпало: <b>{value}</b>"
                frames_fn = lambda: _dice_frames(value)
            elif game == "roulette":
                cfg = gcfg("roulette")
                color = "zero" if random.random() * 100 < cfg["zero_chance"] else random.choice(("red", "black"))
                mult = (cfg["zero_mult"] if color == "zero" else cfg["color_mult"]) if color == choice else 0
                names = {"red": "🔴 красное", "black": "⚫ чёрное", "zero": "🟢 зеро"}
                shown = f"Ставка: {names[choice]} · Выпало: <b>{names[color]}</b>"
                title = "🎉 Угадал" if mult else "💨 Не угадал"
                place = random.choice([i for i, (_, c) in enumerate(ROULETTE) if c == ROULETTE_COLORS[color]])
                frames_fn = lambda: _wheel_frames(ROULETTE, place, bool(mult))
            elif game == "wheel":
                mult = _roll_wheel()
                shown = f"Сектор: <b>x{mult:g}</b>"
                title = "🎉 Выигрыш" if mult > 1 else "💨 Не повезло" if not mult else "↩️ Часть ставки вернулась"
                place = random.choice([i for i, (label, _) in enumerate(WHEEL) if label == f"x{mult:g}"])
                frames_fn = lambda: _wheel_frames(WHEEL, place, mult > 1)
            else:
                cfg = gcfg("coin")
                won = random.random() * 100 < cfg["win_chance"]
                side = choice if won else ("tails" if choice == "heads" else "heads")
                mult = cfg["win_mult"] if won else 0
                title = "🎉 Угадал" if won else "💨 Не угадал"
                shown = "Выпал <b>орёл</b>" if side == "heads" else "Выпала <b>решка</b>"
                frames_fn = lambda: _coin_frames(side)
            payout = int(bet * mult)
            user_coins[uid] = user_coins.get(uid, 0) - bet + payout
            _game_busy[uid] = time.time() + ANIM_DELAY
    if error:
        bot.send_message(chat_id, error, reply_to_message_id=reply_to)
        return
    _mark_games_dirty()
    g = GAMES[game]
    log_action(uid, f"Деп: {g['name']}", f"ставка {bet}, выплата {payout}")
    money = f"Выплата: <b>{payout}</b> (ставка {bet})" if payout else f"Проиграно: <b>{bet}</b>"
    head = f"{g['icon']} <b>{g['name'].upper()}</b> · {_player(user)}"
    result = f"{head}\n{THICK_LINE}\n{shown}\n<b>{title}</b>\n{money}\n{_bal(uid)}"
    _send_animated(chat_id, f"{head}\nСтавка: <b>{bet}</b>. Крутим…", result, frames_fn, reply_to)


# ---------- Шахта ----------

ROULETTE_COLORS = {"red": (196, 30, 52), "black": (30, 26, 36), "zero": (26, 140, 70)}
ROULETTE = [("0", ROULETTE_COLORS["zero"])] + [(str(n), ROULETTE_COLORS["red" if n % 2 else "black"]) for n in range(1, 13)]
WHEEL = [(f"x{m:g}", color) for m, color in zip((10, 0, 0.5, 1.5, 0, 2, 0.5, 0, 1.5, 5, 0, 0.5),
         ((250, 186, 30), (60, 50, 80), (70, 110, 220), (40, 160, 90), (60, 50, 80), (200, 60, 200),
          (70, 110, 220), (60, 50, 80), (40, 160, 90), (220, 50, 60), (60, 50, 80), (70, 110, 220)))]


def _roll_wheel() -> float:
    cfg, roll, total = gcfg("wheel"), random.random() * 100, 0.0
    for key, mult in (("x10", 10), ("x5", 5), ("x2", 2), ("x15", 1.5), ("x05", 0.5)):
        total += cfg[f"{key}_chance"]
        if roll < total:
            return mult
    return 0


def _wheel_frames(segments: list, landing: int, win: bool):
    from PIL import ImageFont
    step, frames = 360 / len(segments), []
    font = ImageFont.load_default(size=17)
    final = 360 * 4 - (landing * step + step / 2)
    for f in range(48):
        t = min(1.0, f / 40)
        turn = final * (1 - (1 - t) ** 3)
        img, d = _stage(f, party=win and t >= 1)
        box = (106, 62, 314, 270)
        d.ellipse((box[0] - 6, box[1] - 6, box[2] + 6, box[3] + 6), fill=(255, 214, 92))
        for i, (label, color) in enumerate(segments):
            start = i * step + turn - 90
            d.pieslice(box, start, start + step, fill=color, outline=(255, 232, 160))
            angle = math.radians(start + step / 2)
            d.text((210 + 80 * math.cos(angle), 166 + 80 * math.sin(angle)), label, font=font, anchor="mm", fill=(255, 255, 255))
        d.ellipse((190, 146, 230, 186), fill=(255, 214, 92), outline=(120, 70, 10), width=4)
        d.polygon([(196, 50), (224, 50), (210, 80)], fill=(255, 255, 255), outline=(160, 20, 40))
        frames.append(img)
    return frames


def _mines_mult(bombs: int, opened: int) -> float:
    cfg = gcfg("mines")
    mult = cfg["rtp"] / 100
    for i in range(opened):
        mult *= (25 - i) / (25 - bombs - i)
    return min(mult, cfg["max_mult"])


def _mines_view(uid: int, s: dict, over: str = None):
    opened = len(s["open"])
    mult = _mines_mult(s["n"], opened) if opened else 0
    kb = InlineKeyboardMarkup(row_width=5)
    cells = []
    for i in range(25):
        if i in s["open"]:
            label = "💰"
        elif i in s["duds"]:
            label = "🧯"
        elif over and i in s["bombs"]:
            label = "💣"
        else:
            label = "⬜️"
        cells.append(InlineKeyboardButton(label, callback_data=f"g:n:{uid}" if over else f"g:m:{uid}:{s['id']}:{i}"))
    kb.add(*cells)
    text = f"⛏ <b>ШАХТА</b> · {s['name']}\n{THICK_LINE}\nСтавка: <b>{s['bet']}</b> · Бомб: <b>{s['n']}</b>\n"
    if over:
        text += f"{over}\n{_bal(uid)}"
    else:
        text += f"Открыто: <b>{opened}</b> · Сейчас x<b>{mult:.2f}</b>"
        if s["duds"]:
            text += "\n🧯 Осечка! Бомба не сработала."
        if opened:
            kb.add(InlineKeyboardButton(f"💰 Забрать {int(s['bet'] * mult)}", callback_data=f"g:mc:{uid}:{s['id']}"))
    return text, kb


def _new_session(chat_id: int, user, game: str, bet: int, data: dict, view_fn, reply_to=None) -> None:
    uid = user.id
    key = f"{uid}:{game}"
    with game_lock:
        s = game_sessions.get(key)
        error = None
        if not s:
            error = _check_bet(uid, game, bet)
            if not error:
                user_coins[uid] -= bet
                s = {"id": f"{random.randrange(16**6):06x}", "bet": bet, "name": _player(user), **data}
                game_sessions[key] = s
        view = view_fn(uid, s) if s else None
    if error:
        bot.send_message(chat_id, error, reply_to_message_id=reply_to)
        return
    _mark_games_dirty()
    # незаконченная партия просто показывается заново, новая ставка не списывается
    bot.send_message(chat_id, view[0], reply_markup=view[1], reply_to_message_id=reply_to)


def start_mines(chat_id: int, user, bet: int, bombs: int, reply_to=None) -> None:
    data = {"n": bombs, "bombs": random.sample(range(25), bombs), "open": [], "duds": []}
    _new_session(chat_id, user, "mines", bet, data, _mines_view, reply_to)


def _finish_session(uid: int, game: str, payout: int) -> None:
    s = game_sessions.pop(f"{uid}:{game}")
    user_coins[uid] = user_coins.get(uid, 0) + payout
    log_action(uid, f"Деп: {GAMES[game]['name']}", f"ставка {s['bet']}, выплата {payout}")


def mines_action(uid: int, sid: str, cell: int | None):
    """cell=None — забрать выигрыш. Возвращает (текст, клавиатура) или None."""
    with game_lock:
        s = game_sessions.get(f"{uid}:mines")
        if not s or s["id"] != sid:
            return None
        if cell is not None:
            if cell in s["open"] or cell in s["duds"]:
                return None
            if cell in s["bombs"]:
                if random.random() * 100 < gcfg("mines")["dud_chance"]:
                    s["bombs"].remove(cell)
                    s["duds"].append(cell)
                    return _mines_view(uid, s)
                _finish_session(uid, "mines", 0)
                return _mines_view(uid, s, f"💥 <b>Бомба!</b> Проиграно: <b>{s['bet']}</b>")
            s["open"].append(cell)
        if not s["open"]:
            return None
        mult = _mines_mult(s["n"], len(s["open"]))
        no_safe_left = len(s["open"]) + len(s["duds"]) >= 25 - len(s["bombs"])
        if cell is None or mult >= gcfg("mines")["max_mult"] or no_safe_left:
            payout = int(s["bet"] * mult)
            _finish_session(uid, "mines", payout)
            return _mines_view(uid, s, f"✅ <b>Выигрыш: {payout}</b> (x{mult:.2f})")
        return _mines_view(uid, s)


# ---------- Дилер ----------

def _new_deck() -> list:
    deck = [r + s for r in ["2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K", "A"] for s in "♠♥♦♣"]
    random.shuffle(deck)
    return deck


def _score(hand: list) -> int:
    total, aces = 0, 0
    for card in hand:
        rank = card[:-1]
        if rank == "A":
            total += 11
            aces += 1
        else:
            total += 10 if rank in ("J", "Q", "K") else int(rank)
    while total > 21 and aces:
        total -= 10
        aces -= 1
    return total


def _draw(deck: list, hand: list, luck: float) -> None:
    card = deck.pop()
    if _score(hand + [card]) > 21 and random.random() * 100 < luck:
        for i, other in enumerate(deck):
            if _score(hand + [other]) <= 21:
                deck[i], card = card, other
                break
    hand.append(card)


def _dealer_settle(player: list, dealer: list, deck: list, cfg: dict):
    """(множитель выплаты, текст итога). Дилер добирает здесь же."""
    ps = _score(player)
    if ps > 21:
        return 0, "💥 Перебор!"
    natural = ps == 21 and len(player) == 2
    if natural and not (len(dealer) == 1 and _score(dealer + [deck[-1]]) == 21):
        return cfg["blackjack_mult"], "🔥 21 с двух карт!"
    while _score(dealer) < cfg["dealer_stand"]:
        _draw(deck, dealer, cfg["dealer_luck"])
    ds = _score(dealer)
    if natural and ds == 21 and len(dealer) == 2:
        return 1, "🤝 Ничья, ставка возвращена"
    if ds > 21 or ps > ds:
        return cfg["win_mult"], "🎉 Победа!"
    if ps == ds:
        return 1, "🤝 Ничья, ставка возвращена"
    return 0, "💨 Дилер сильнее"


def _dealer_view(uid: int, s: dict, over: str = None):
    cfg = gcfg("dealer")
    ps = _score(s["p"])
    kb = InlineKeyboardMarkup()
    text = (f"🃏 <b>ДИЛЕР</b> · {s['name']}\n{THICK_LINE}\nСтавка: <b>{s['bet']}</b>\n"
            f"Дилер: {' '.join(s['d'])}{'' if over else ' 🂠'} ({_score(s['d'])})\n"
            f"Ты: {' '.join(s['p'])} (<b>{ps}</b>)\n")
    if over:
        text += f"{THICK_LINE}\n{over}\n{_bal(uid)}"
    else:
        text += f"<i>Чтобы выиграть, нужно больше {_num(cfg['min_score'])} и не больше 21.</i>"
        buttons = [InlineKeyboardButton("➕ Карту", callback_data=f"g:d:{uid}:{s['id']}:hit")]
        if ps > cfg["min_score"]:
            buttons.append(InlineKeyboardButton("✋ Хватит", callback_data=f"g:d:{uid}:{s['id']}:stand"))
        kb.row(*buttons)
    return text, kb


def _dealer_open(uid: int, s: dict):
    """Первый показ партии: 21 с раздачи рассчитывается сразу."""
    if _score(s["p"]) == 21:
        return dealer_action(uid, s["id"], "stand")
    return _dealer_view(uid, s)


def start_dealer(chat_id: int, user, bet: int, reply_to=None) -> None:
    deck = _new_deck()
    data = {"p": [deck.pop(), deck.pop()], "d": [deck.pop()], "deck": deck}
    _new_session(chat_id, user, "dealer", bet, data, _dealer_open, reply_to)


def dealer_action(uid: int, sid: str, action: str):
    with game_lock:
        s = game_sessions.get(f"{uid}:dealer")
        if not s or s["id"] != sid:
            return None
        cfg = gcfg("dealer")
        if action == "hit":
            _draw(s["deck"], s["p"], cfg["player_luck"])
            if _score(s["p"]) < 21:
                return _dealer_view(uid, s)
        elif _score(s["p"]) <= cfg["min_score"] and _score(s["p"]) != 21:
            return None
        mult, title = _dealer_settle(s["p"], s["d"], s["deck"], cfg)
        payout = int(s["bet"] * mult)
        _finish_session(uid, "dealer", payout)
        money = f"Выплата: <b>{payout}</b>" if payout else f"Проиграно: <b>{s['bet']}</b>"
        return _dealer_view(uid, s, f"<b>{title}</b>\n{money}")


# ---------- Команды игроков ----------

def _choice_keyboard(game: str, uid: int, bet: int) -> InlineKeyboardMarkup:
    kb = InlineKeyboardMarkup(row_width=3)
    if game == "dice":
        options = [(f"🎲 {n}", n) for n in range(1, 7)]
    elif game == "mines":
        options = [(f"💣 {n}", n) for n in range(5, 11)]
    elif game == "roulette":
        options = [("🔴 Красное", "red"), ("⚫ Чёрное", "black"), ("🟢 Зеро", "zero")]
    else:
        options = [("🦅 Орёл", "heads"), ("1️⃣ Решка", "tails")]
    kb.add(*[InlineKeyboardButton(t, callback_data=f"g:c:{uid}:{game}:{bet}:{v}") for t, v in options])
    return kb


def _parse_choice(game: str, raw: str):
    raw = raw.lower().replace("ё", "е")
    if game == "roulette":
        return {"красное": "red", "red": "red", "черное": "black", "black": "black", "зеро": "zero", "zero": "zero", "0": "zero"}.get(raw)
    if game == "coin":
        return {"орел": "heads", "heads": "heads", "решка": "tails", "tails": "tails"}.get(raw)
    if raw.isdigit():
        n = int(raw)
        if (game == "dice" and 1 <= n <= 6) or (game == "mines" and 5 <= n <= 10):
            return n
    return None


def _run_game(chat_id: int, user, game: str, bet: int, choice, reply_to=None) -> None:
    if game == "mines":
        start_mines(chat_id, user, bet, choice, reply_to)
    elif game == "dealer":
        start_dealer(chat_id, user, bet, reply_to)
    else:
        play_instant(chat_id, user, game, bet, choice, reply_to)


def _handle_game_message(message, game: str) -> None:
    uid = message.from_user.id
    g = GAMES[game]
    if not is_feature_enabled(f"game_{game}", uid):
        bot.reply_to(message, f"❌ Игра «{g['name']}» сейчас выключена. Список: /games")
        return
    s = game_sessions.get(f"{uid}:{game}")
    if s:  # вернуть незаконченную партию
        view = (_mines_view if game == "mines" else _dealer_view)(uid, s)
        bot.reply_to(message, view[0], reply_markup=view[1])
        return
    parts = message.text.split()
    if len(parts) < 2 or not re.fullmatch(r"[0-9]{1,9}", parts[1]):
        bot.reply_to(message, f"{g['icon']} <b>{g['name']}</b>\n{g['desc']}\n\n"
                              f"Как играть: <code>{g['cmd']}</code> или «{g['word']}»\n{_bal(uid)}")
        return
    bet = int(parts[1])
    choice = _parse_choice(game, parts[2]) if len(parts) > 2 else None
    if game in ("dice", "mines", "coin", "roulette") and choice is None:
        error = _check_bet(uid, game, bet)
        if error:
            bot.reply_to(message, error)
            return
        question = {"roulette": "Красное, чёрное или зеро?", "dice": "На какое число ставишь?", "mines": "Сколько бомб?", "coin": "Орёл или решка?"}[game]
        bot.reply_to(message, f"{g['icon']} Ставка <b>{bet}</b>. {question}",
                     reply_markup=_choice_keyboard(game, uid, bet))
        return
    _run_game(message.chat.id, message.from_user, game, bet, choice, message.message_id)


@bot.message_handler(commands=['casino', 'dice', 'mines', 'dealer', 'coin', 'roulette', 'wheel'])
def game_command(message):
    game = message.text.split()[0][1:].split("@")[0].lower()
    _handle_game_message(message, game)


_GAME_WORDS = {"рулетка": "roulette", "колесо": "wheel", "казино": "casino", "кости": "dice", "шахта": "mines", "дилер": "dealer", "монетка": "coin"}
# только «слово + ставка», чтобы бот не отвечал на обычные разговоры
_GAME_TEXT_RE = re.compile(r"^\s*(казино|кости|шахта|дилер|монетка|рулетка|колесо)\s+\d+(\s+\S+)?\s*$", re.IGNORECASE)


@bot.message_handler(func=lambda m: bool(m.text) and bool(_GAME_TEXT_RE.match(m.text)))
def game_word(message):
    _handle_game_message(message, _GAME_WORDS[message.text.split()[0].lower()])


@bot.callback_query_handler(func=lambda call: call.data.startswith("g:"))
def game_callback(call):
    parts = call.data.split(":")
    kind, uid = parts[1], int(parts[2])
    if call.from_user.id != uid:
        bot.answer_callback_query(call.id, "Это чужая игра. Начни свою: /games", show_alert=True)
        return
    chat_id, msg_id = call.message.chat.id, call.message.message_id
    if kind == "n":  # клетки законченной партии
        bot.answer_callback_query(call.id)
        return

    if kind == "c":  # выбор числа / бомб / стороны
        game, bet, choice = parts[3], int(parts[4]), _parse_choice(parts[3], parts[5])
        with game_lock:
            if (chat_id, msg_id) in _used_choice_msgs:
                bot.answer_callback_query(call.id)
                return
            _used_choice_msgs.add((chat_id, msg_id))
        bot.answer_callback_query(call.id)
        try:
            bot.delete_message(chat_id, msg_id)
        except Exception:
            pass
        _run_game(chat_id, call.from_user, game, bet, choice)
        return

    if kind == "m":
        view = mines_action(uid, parts[3], int(parts[4]))
    elif kind == "mc":
        view = mines_action(uid, parts[3], None)
    else:
        view = dealer_action(uid, parts[3], parts[4])
    bot.answer_callback_query(call.id, None if view else "Этот ход уже недоступен")
    if view:
        _mark_games_dirty()
        safe_edit_text(chat_id, msg_id, view[0], view[1])


# ---------- /games ----------

def _odds_text(game: str) -> str:
    c = gcfg(game)
    n = _num
    if game == "casino":
        return (f"777: {n(c['jackpot_chance'])}% → x{n(c['jackpot_mult'])}\n"
                f"Три в ряд: {n(c['triple_chance'])}% → x{n(c['triple_mult'])}\n"
                f"Пара: {n(c['pair_chance'])}% → x{n(c['pair_mult'])}")
    if game == "dice":
        return (f"Точное число: {n(c['edge_chance'])}% (1 и 6), {n(c['mid_chance'])}% (2–5) → x{n(c['jackpot_mult'])}\n"
                f"Каждое соседнее: {n(c['near_chance'])}% → x{n(c['near_mult'])}")
    if game == "mines":
        return (f"Коэффициент выплат {n(c['rtp'])}%, максимум x{n(c['max_mult'])}, "
                f"осечка бомбы {n(c['dud_chance'])}%")
    if game == "dealer":
        return (f"Нужно больше {n(c['min_score'])}, дилер берёт до {n(c['dealer_stand'])}\n"
                f"Победа x{n(c['win_mult'])}, 21 с двух карт x{n(c['blackjack_mult'])}\n"
                f"Удача (шанс заменить карту с перебором): ты {n(c['player_luck'])}%, дилер {n(c['dealer_luck'])}%")
    if game == "roulette":
        return f"Зеро: {n(c['zero_chance'])}% → x{n(c['zero_mult'])}\nКрасное или чёрное → x{n(c['color_mult'])}"
    if game == "wheel":
        return " · ".join(f"x{v}: {n(c[f'x{k}_chance'])}%" for k, v in (("05", "0.5"), ("15", "1.5"), ("2", "2"), ("5", "5"), ("10", "10")))
    return f"Шанс выигрыша {n(c['win_chance'])}% → x{n(c['win_mult'])}"


@bot.message_handler(commands=['games'])
def games_command(message):
    blocks = []
    for key, g in GAMES.items():
        c = gcfg(key)
        status = "✅ включена" if features.get(f"game_{key}", True) else "❌ выключена"
        blocks.append(f"{g['icon']} <b>{g['name']}</b> — {status}\n"
                      f"<blockquote>{g['desc']}\n{_odds_text(key)}\n"
                      f"Ставка: {_num(c['min_bet'])}–{_num(c['max_bet'])}\n"
                      f"Команда: <code>{g['cmd']}</code> или «{g['word']}»</blockquote>")
    bot.reply_to(message, f"🎮 <b>ДЕП-ИГРЫ</b>\nИграют только на монетки. "
                          f"Множитель считается от ставки (x1 — вернули ставку).\n\n" + "\n".join(blocks))


# ---------- Админка деп-игр ----------

def _rtp_text(game: str) -> str:
    """Сколько в среднем возвращается игроку с каждой ставки."""
    c = gcfg(game)
    if game == "casino":
        value = sum(c[f"{k}_chance"] * c[f"{k}_mult"] for k in ("jackpot", "triple", "pair"))
    elif game == "dice":
        value = max(c["edge_chance"] * c["jackpot_mult"] + c["near_chance"] * c["near_mult"],
                    c["mid_chance"] * c["jackpot_mult"] + 2 * c["near_chance"] * c["near_mult"])
    elif game == "coin":
        value = c["win_chance"] * c["win_mult"]
    elif game == "roulette":
        value = max((100 - c["zero_chance"]) / 2 * c["color_mult"], c["zero_chance"] * c["zero_mult"])
    elif game == "wheel":
        value = sum(c[f"x{k}_chance"] * v for k, v in (("05", 0.5), ("15", 1.5), ("2", 2), ("5", 5), ("10", 10)))
    elif game == "mines":
        value = c["rtp"]
    else:
        total, rounds = 0.0, 20000
        for _ in range(rounds):
            deck = _new_deck()
            p, d = [deck.pop(), deck.pop()], [deck.pop()]
            while _score(p) <= c["min_score"] and _score(p) < 21:
                _draw(deck, p, c["player_luck"])
            total += _dealer_settle(p, d, deck, c)[0]
        value = total / rounds * 100
    warn = " ⚠️ игроки в плюсе, монеты будут печататься" if value > 100 else ""
    extra = " (с осечками выше)" if game == "mines" and c["dud_chance"] else ""
    return f"≈{value:.0f}%{extra}{warn}"


def _adm_games_menu(chat_id: int, message_id: int) -> None:
    kb = InlineKeyboardMarkup()
    for key, g in GAMES.items():
        mark = "✅" if features.get(f"game_{key}", True) else "❌"
        kb.add(InlineKeyboardButton(f"{mark} {g['icon']} {g['name']}", callback_data=f"gadm:g:{key}"))
    kb.add(InlineKeyboardButton("🔙 Назад", callback_data="adm_back"))
    safe_edit_text(chat_id, message_id, "🎰 <b>ДЕП-ИГРЫ: настройки</b>\nВыбери игру.", kb)


def _adm_game_view(game: str):
    c, g = gcfg(game), GAMES[game]
    enabled = features.get(f"game_{game}", True)
    kb = InlineKeyboardMarkup()
    kb.add(InlineKeyboardButton("❌ Выключить" if enabled else "✅ Включить", callback_data=f"gadm:t:{game}"))
    for key, label, *_ in GAME_PARAMS[game] + _BET_PARAMS:
        kb.add(InlineKeyboardButton(f"{label}: {_num(c[key])}", callback_data=f"gadm:s:{game}:{key}"))
    kb.add(InlineKeyboardButton("♻️ Сбросить", callback_data=f"gadm:r:{game}"))
    kb.add(InlineKeyboardButton("🔙 Назад", callback_data="gadm:menu"))
    text = (f"{g['icon']} <b>{g['name']}</b> — {'✅ включена' if enabled else '❌ выключена (админам доступна)'}\n"
            f"Средний возврат игроку: <b>{_rtp_text(game)}</b>")
    return text, kb


@bot.callback_query_handler(func=lambda call: call.data.startswith("gadm:"))
def adm_games_callback(call):
    uid = call.from_user.id
    if not is_admin(uid):
        bot.answer_callback_query(call.id)
        return
    bot.answer_callback_query(call.id)
    parts = call.data.split(":")
    action = parts[1]
    chat_id, msg_id = call.message.chat.id, call.message.message_id
    if action == "menu":
        _adm_games_menu(chat_id, msg_id)
        return
    game = parts[2]
    if action == "t":
        features[f"game_{game}"] = not features.get(f"game_{game}", True)
        save_features()
    elif action == "r":
        settings.setdefault("games", {})[game] = json.loads(json.dumps(DEFAULT_GAMES[game]))
        save_settings()
    elif action == "s":
        key = parts[3]
        label, low, high = next((p[1], p[2], p[3]) for p in GAME_PARAMS[game] + _BET_PARAMS if p[0] == key)
        set_state(uid, "adm_game_value", game=game, key=key)
        bot.send_message(chat_id, f"Новое значение «{label}» (от {_num(low)} до {_num(high)}).\n"
                                  f"Сейчас: <b>{_num(gcfg(game)[key])}</b>\nОтмена: /cancel")
        return
    safe_edit_text(chat_id, msg_id, *_adm_game_view(game))


@bot.message_handler(func=check_state("adm_game_value"))
def adm_games_value(message):
    uid = message.from_user.id
    if not is_admin(uid):
        clear_state(uid)
        return
    raw = message.text.strip().replace(",", ".")
    if raw.lower() == "/cancel":
        clear_state(uid)
        bot.reply_to(message, "Отменено.")
        return
    data = get_state_data(uid)
    game, key = data["game"], data["key"]
    _, label, low, high, is_int = next(p for p in GAME_PARAMS[game] + _BET_PARAMS if p[0] == key)
    try:
        value = float(raw)
        if not (low <= value <= high) or (is_int and value != int(value)):
            raise ValueError
    except ValueError:
        bot.reply_to(message, f"❌ Нужно {'целое ' if is_int else ''}число от {_num(low)} до {_num(high)}.")
        return
    value = int(value) if value == int(value) else value
    c = {**gcfg(game), key: value}
    problem = None
    if c["min_bet"] > c["max_bet"]:
        problem = "Мин. ставка больше максимальной."
    elif game == "casino" and c["jackpot_chance"] + c["triple_chance"] + c["pair_chance"] > 100:
        problem = "Сумма шансов больше 100%."
    elif game == "dice" and max(c["edge_chance"] + c["near_chance"], c["mid_chance"] + 2 * c["near_chance"]) > 100:
        problem = "Точное число и соседи вместе больше 100%."
    if problem:
        bot.reply_to(message, f"❌ {problem} Введи другое значение или /cancel.")
        return
    settings.setdefault("games", {})[game] = c
    save_settings()
    clear_state(uid)
    text, kb = _adm_game_view(game)
    bot.send_message(message.chat.id, text, reply_markup=kb)


# ---------- Сохранение ----------

def _load_game_sessions() -> None:
    raw = _load_file(GAME_SESSIONS_FILE, {})
    if isinstance(raw, dict):
        game_sessions.update(raw)


def flush_games() -> None:
    try:
        save_coins()
        with game_lock:
            snapshot = json.loads(json.dumps(game_sessions))
        _save(GAME_SESSIONS_FILE, snapshot)
    except Exception:
        logging.exception("[GAMES] Ошибка сохранения")
        _games_dirty.set()


def games_save_loop() -> None:
    """Пишем на GitHub не после каждого клика, а пачкой раз в 10 секунд."""
    while True:
        _games_dirty.wait()
        time.sleep(10)
        _games_dirty.clear()
        flush_games()


# ============ СТАБИЛЬНОСТЬ И МЕНЮ КОМАНД ============

def self_ping_loop() -> None:
    """Не даёт бесплатному Web Service на Render уснуть через 15 минут без запросов."""
    url = (os.getenv("RENDER_EXTERNAL_URL") or "").rstrip("/")
    if not url:
        return
    while True:
        time.sleep(600)
        try:
            requests.get(f"{url}/health", timeout=15)
        except Exception as exc:
            print(f"[PING] {exc}")


def register_bot_commands() -> None:
    """Добавляет новые команды в меню «/», не стирая уже настроенные."""
    base = [("start", "Запуск"), ("help", "Помощь"), ("countryball", "Получить карточку"),
            ("inventory", "Инвентарь"), ("profile", "Профиль"), ("top", "Топ игроков"), ("bonus", "Бонус")]
    new = [("games", "Деп-игры: правила и шансы"), ("casino", "Казино"), ("dice", "Кости"),
           ("mines", "Шахта"), ("dealer", "Дилер"), ("coin", "Монетка"), ("report", "Пожаловаться на игрока")]
    try:
        current = bot.get_my_commands() or [BotCommand(c, d) for c, d in base]
        have = {c.command for c in current}
        bot.set_my_commands(list(current) + [BotCommand(c, d) for c, d in new if c not in have])
    except Exception as exc:
        print(f"[COMMANDS] {exc}")


app = Flask(__name__)
app.config["JSON_AS_ASCII"] = False


@app.after_request
def _allow_site(response):
    response.headers["Access-Control-Allow-Origin"] = "*"  # панель состояния на сайте
    return response


if hasattr(app, "json"):
    app.json.ensure_ascii = False

# Состояние доступности Telegram API обновляется диагностическим потоком.
_health_state = {"started": time.time(), "telegram_ok": False, "telegram_checked": 0.0, "telegram_error": "not checked"}
_health_lock = threading.Lock()

@app.route("/", methods=["GET", "POST"])
@app.route("/health", methods=["GET", "POST"])
def health_handler():
    with _health_lock:
        state = dict(_health_state)
    age = int(time.time() - state["started"])
    telegram_age = int(time.time() - state["telegram_checked"]) if state["telegram_checked"] else -1
    # HTTP endpoint отвечает независимо от polling; статус Telegram показываем отдельно.
    return {
        "status": "http_ok",
        "uptime_seconds": age,
        "telegram_api_ok": state["telegram_ok"],
        "telegram_check_age_seconds": telegram_age,
        "telegram_error": state["telegram_error"] if not state["telegram_ok"] else None,
        "github": {
            "check": github_check(),
            "token_expires": _gh_status.get("expires"),
            "repo": GITHUB_REPO,
            "seconds_since_save": int(time.time() - _gh_status["saved_at"]) if _gh_status["saved_at"] else None,
            "last_error": _gh_status["error"],
            "waiting": sorted(_gh_pending),
            "not_loaded": sorted(_gh_broken),
        },
    }, 200


def telegram_watchdog_loop():
    """Проверяет доступность Telegram API и регулярно пишет heartbeat в Render logs."""
    failures = 0
    while True:
        try:
            # Проверка не использует getUpdates и не конфликтует с polling.
            bot.get_me()
            with _health_lock:
                _health_state["telegram_ok"] = True
                _health_state["telegram_checked"] = time.time()
                _health_state["telegram_error"] = ""
            failures = 0
            print("[HEARTBEAT] process alive; Telegram API OK; uptime=%s sec" % int(time.time() - _health_state["started"]))
        except Exception as exc:
            failures += 1
            with _health_lock:
                _health_state["telegram_ok"] = False
                _health_state["telegram_checked"] = time.time()
                _health_state["telegram_error"] = str(exc)[:300]
            logging.exception("[WATCHDOG] Telegram API check failed (%s/5)", failures)
            # Не завершаем процесс из-за временной сетевой ошибки: polling
            # и сам выполнит повторное подключение, а Render health endpoint
            # должен оставаться доступным. Повторная проверка — через 3 минуты.
        time.sleep(180)

def start_health_server():
    """Запускает HTTP health-check в отдельном потоке.

    Сервер поднимается до загрузки игровых JSON и подключения к Telegram,
    поэтому Render/UptimeRobot могут проверить процесс даже во время старта.
    """
    port = int(os.environ.get("PORT", 8080))
    try:
        app.run(
            host="0.0.0.0",
            port=port,
            debug=False,
            use_reloader=False,
            threaded=True,
        )
    except Exception as exc:
        logging.exception("[HEALTH] Не удалось запустить HTTP-сервер на порту %s: %s", port, exc)
        raise
    
    
# ============ ГЛАВНЫЙ TRACK_CHAT (ЛОВИТ ВСЁ) ============

@bot.message_handler(
    content_types=['text', 'photo', 'video', 'sticker', 'voice', 'document', 'audio', 'animation'],
    func=lambda m: True  # Ловит всё, что не поймали другие хендлеры
)
def track_chat(message):
    """
    Главный обработчик всех сообщений.
    Считает статистику чатов, проверяет бан/тех.режим/whitelist.
    ВАЖНО: должен быть зарегистрирован ПОСЛЕДНИМ, чтобы не перехватывать команды.
    """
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
                    bot.reply_to(message,
                        f"🚫 <b>Вы заблокированы</b>\n\n"
                        f"<blockquote>Причина: {escape_html(reason)}</blockquote>")
                    last_activity[key] = now_msk().timestamp()
            except Exception:
                pass
        return

# ============ FALLBACK CALLBACK ============

@bot.callback_query_handler(func=lambda call: True)
def fallback_callback(call):
    """Ловит все callback'и, которые не поймали другие хендлеры."""
    try:
        bot.answer_callback_query(call.id, "⚠️ Действие устарело, открой меню заново", show_alert=False)
    except Exception:
        pass

# ============ MAIN ============

def main():
    global bot_username, bot_start_time

    bot_start_time = now_msk()

    # Поднимаем HTTP health-check ПЕРВЫМ: Render/UptimeRobot не должны
    # получать 502, пока бот загружает JSON или ждёт ответ Telegram API.
    print("[START] Запуск health-check сервера...")
    threading.Thread(
        target=start_health_server,
        name="health-server",
        daemon=True,
    ).start()
    threading.Thread(
        target=telegram_watchdog_loop,
        name="telegram-watchdog",
        daemon=True,
    ).start()

    # Сначала параллельно читаем GitHub, чтобы первый запуск не зависал
    # на последовательных HTTP-запросах к каждому JSON-файлу.
    print("[START] Загрузка данных...")
    _prefetch_github_data()
    github_retry_broken()
    print(f"[GITHUB] проверка записи: {github_check()}")
    load_data()
    # необязательные шаги: их ошибка не должна ронять весь бот
    for step in (ensure_winter_season_event, _load_auctions, _load_game_sessions):
        try:
            step()
        except Exception:
            logging.exception("[START] Ошибка на шаге %s", step.__name__)
    threading.Thread(target=refresh_leaderboard_names, name="leaderboard-names", daemon=True).start()
    # Получаем username бота
    try:
        me = bot.get_me()
        bot_username = me.username
    except Exception as e:
        print(f"[START] Не удалось получить username: {e}")
        bot_username = "unknown_bot"

    _countries()  # читаем до конца загрузки, чтобы не затереть данные
    _transfers()
    _alliances()
    _gh_state["loading"] = False
    _migrate_countries()
    threading.Thread(target=_world, name="map-warmup", daemon=True).start()
    threading.Thread(target=_attack_loop, name="country-attacks", daemon=True).start()
    threading.Thread(target=_web_loop, name="web-commands", daemon=True).start()
    if __import__("hashlib").md5(settings.get("texts", {}).get("help", "").encode()).hexdigest() == "7e49c95ff24c456cfb1a6bf7d98afbde":
        settings["texts"]["help"] = _default_texts()["help"]
        save_settings()
    threading.Thread(target=github_flush_loop, name="github-flush", daemon=True).start()
    # Запускаем фоновые задачи в отдельных потоках
    print("[START] Запуск фоновых задач...")
    threading.Thread(target=vip_expiry_loop, daemon=True).start()
    threading.Thread(target=chat_activity_save_loop, daemon=True).start()
    threading.Thread(target=history_save_loop, daemon=True).start()
    threading.Thread(target=blocked_expiry_loop, daemon=True).start()
    threading.Thread(target=events_cleanup_loop, daemon=True).start()
    threading.Thread(target=winter_loop, name="winter-event-loop", daemon=True).start()
    threading.Thread(target=games_save_loop, name="games-save", daemon=True).start()
    threading.Thread(target=self_ping_loop, name="self-ping", daemon=True).start()
    register_bot_commands()

    # Статистика при запуске
    print(f"\n{'='*50}")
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
    print(f"{'='*50}\n")

    # Запуск polling с восстановлением после временных ошибок Telegram/сети.
    # infinity_polling сам обрабатывает часть ошибок, но цикл нужен на случай,
    # если библиотека всё-таки вернёт управление или выбросит исключение.
    print("[START] Бот запущен в режиме polling...")
    retry_delay = 3
    max_retry_delay = 60
    while True:
        try:
            bot.infinity_polling(
                timeout=30,
                long_polling_timeout=25,
                skip_pending=False,
            )
            # Нормальное возвращение из polling обычно означает остановку.
            # На Render процесс не должен завершаться из-за единичного возврата.
            print("[WARN] Polling завершился. Повторный запуск через 3 секунды...")
            time.sleep(3)
            retry_delay = 3
        except KeyboardInterrupt:
            print("\n[STOP] Получен сигнал остановки polling.")
            raise
        except Exception as exc:
            logging.exception("[POLLING] Ошибка polling; повтор через %s сек.: %s", retry_delay, exc)
            time.sleep(retry_delay)
            retry_delay = min(retry_delay * 2, max_retry_delay)

# ============ ТОЧКА ВХОДА ============

if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        stream=sys.stdout,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    # Render останавливает процесс сигналом SIGTERM — успеваем сохранить данные
    def _on_sigterm(signum, frame):
        raise SystemExit(0)
    signal.signal(signal.SIGTERM, _on_sigterm)
    try:
        main()
    except (KeyboardInterrupt, SystemExit):
        print("\n[STOP] Бот остановлен.")
        try:
            save_chat_activity()
            save_history()
            save_vip_promos()
            save_blocked_users()
            save_reports()
            if _games_dirty.is_set():
                flush_games()
            flush_github()
        except Exception:
            pass