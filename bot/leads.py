"""Разбор заявки из мини-приложения и оформление карточки для админа."""
import json
from datetime import datetime
from html import escape
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from aiogram.types import User

from bot.db import STATUSES

try:
    DISPLAY_TZ = ZoneInfo("Europe/Moscow")
except ZoneInfoNotFoundError:  # на сервере без tzdata
    DISPLAY_TZ = None

# Ограничения длины полей (те же, что в форме)
LIMITS = {"name": 80, "contact": 100, "segment": 60, "budget": 60, "message": 1000}
MAX_SERVICES = 30
MAX_SERVICE_LEN = 80


class LeadError(ValueError):
    """Заявка пришла в неверном формате."""


def _text(data: dict, key: str, required: bool = False) -> str:
    value = data.get(key, "")
    if not isinstance(value, str):
        raise LeadError(f"Поле {key} должно быть строкой")
    value = value.strip()[: LIMITS[key]]
    if required and not value:
        raise LeadError(f"Не заполнено поле {key}")
    return value


def parse_payload(raw: str, user: User) -> dict:
    """Проверяет JSON из Telegram.WebApp.sendData и возвращает словарь для БД."""
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise LeadError("Некорректный JSON") from exc
    if not isinstance(data, dict) or data.get("v") != 1:
        raise LeadError("Неизвестный формат заявки")
    if data.get("consent") is not True:
        raise LeadError("Нет согласия на обработку данных")

    services = data.get("services", [])
    if not isinstance(services, list):
        raise LeadError("services должен быть списком")
    services = [s.strip()[:MAX_SERVICE_LEN] for s in services if isinstance(s, str) and s.strip()]
    services = services[:MAX_SERVICES]

    return {
        "user_id": user.id,
        "username": user.username,
        "tg_name": user.full_name,
        "name": _text(data, "name", required=True),
        "contact": _text(data, "contact", required=True),
        "segment": _text(data, "segment"),
        "services": services,
        "budget": _text(data, "budget"),
        "message": _text(data, "message"),
    }


def _format_time(iso: str) -> str:
    dt = datetime.fromisoformat(iso)
    if DISPLAY_TZ:
        dt = dt.astimezone(DISPLAY_TZ)
    return dt.strftime("%d.%m.%Y %H:%M")


def format_lead(row) -> str:
    """HTML-карточка заявки для админа. Все данные клиента экранируются."""
    services = json.loads(row["services"] or "[]")
    who = f'<a href="tg://user?id={row["user_id"]}">{escape(row["tg_name"] or row["name"])}</a>'
    if row["username"]:
        who += f" (@{escape(row['username'])})"

    lines = [
        f"<b>Заявка №{row['id']}</b> · {STATUSES.get(row['status'], row['status'])}",
        f"🕒 {_format_time(row['created_at'])}",
        "",
        f"👤 <b>Имя:</b> {escape(row['name'])}",
        f"📞 <b>Контакт:</b> {escape(row['contact'])}",
        f"💬 <b>Telegram:</b> {who}",
        f"🆔 {row['user_id']}",
    ]
    if row["segment"]:
        lines.append(f"🏷 <b>Кто:</b> {escape(row['segment'])}")
    if row["budget"]:
        lines.append(f"💰 <b>Бюджет:</b> {escape(row['budget'])}")
    if services:
        lines.append("")
        lines.append("<b>Услуги:</b>")
        lines += [f"• {escape(s)}" for s in services]
    if row["message"]:
        lines.append("")
        lines.append("<b>Задача:</b>")
        lines.append(f"<blockquote>{escape(row['message'])}</blockquote>")
    return "\n".join(lines)


def format_short(row) -> str:
    """Одна строка для списка /leads."""
    services = json.loads(row["services"] or "[]")
    first = services[0] if services else "без услуг"
    more = f" +{len(services) - 1}" if len(services) > 1 else ""
    return (
        f"{STATUSES.get(row['status'], '')[:1]} <b>№{row['id']}</b> · {_format_time(row['created_at'])} · "
        f"{escape(row['name'])} · {escape(first)}{more}"
    )
