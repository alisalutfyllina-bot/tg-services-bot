"""Клавиатуры бота."""
from aiogram.filters.callback_data import CallbackData
from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
    WebAppInfo,
)

from bot import texts


class LeadAction(CallbackData, prefix="lead"):
    status: str
    lead_id: int


def main_menu(webapp_url: str) -> ReplyKeyboardMarkup:
    # Важно: мини-приложение открывается КНОПКОЙ КЛАВИАТУРЫ —
    # только так работает Telegram.WebApp.sendData() и заявка приходит боту.
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=texts.BTN_CATALOG, web_app=WebAppInfo(url=webapp_url))],
            [KeyboardButton(text=texts.BTN_FAQ), KeyboardButton(text=texts.BTN_CONTACT)],
        ],
        resize_keyboard=True,
        is_persistent=True,
        input_field_placeholder="Напишите вопрос или откройте каталог",
    )


def contact(username: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text=texts.BTN_WRITE, url=f"https://t.me/{username}")]]
    )


def lead_actions(lead_id: int, status: str) -> InlineKeyboardMarkup:
    buttons = []
    if status != "work":
        buttons.append(InlineKeyboardButton(
            text="🛠 В работу", callback_data=LeadAction(status="work", lead_id=lead_id).pack()))
    if status != "done":
        buttons.append(InlineKeyboardButton(
            text="✅ Закрыть", callback_data=LeadAction(status="done", lead_id=lead_id).pack()))
    if status != "new":
        buttons.append(InlineKeyboardButton(
            text="↩️ Новая", callback_data=LeadAction(status="new", lead_id=lead_id).pack()))
    return InlineKeyboardMarkup(inline_keyboard=[buttons])
