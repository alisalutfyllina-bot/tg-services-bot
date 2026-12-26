"""Обработчики сообщений бота."""
import csv
import io
import json
import logging
import re
from datetime import datetime, timedelta, timezone
from html import escape

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import BaseFilter, Command, CommandObject, CommandStart
from aiogram.types import BufferedInputFile, CallbackQuery, Message

from bot import keyboards, texts
from bot.config import Config
from bot.db import STATUSES, LeadStore
from bot.keyboards import LeadAction
from bot.leads import LeadError, format_lead, format_short, parse_payload

log = logging.getLogger(__name__)
router = Router()

LEAD_COOLDOWN = timedelta(seconds=60)          # не чаще одной заявки в минуту от одного человека
USER_ID_RE = re.compile(r"🆔\s*(\d+)")           # метка, по которой админ отвечает клиенту


class IsAdmin(BaseFilter):
    async def __call__(self, event: Message | CallbackQuery, config: Config) -> bool:
        return event.from_user is not None and event.from_user.id in config.admin_ids


def user_link(user_id: int, name: str, username: str | None) -> str:
    link = f'<a href="tg://user?id={user_id}">{escape(name)}</a>'
    return link + (f" (@{escape(username)})" if username else "")


async def notify_admins(bot: Bot, config: Config, text: str, **kwargs) -> None:
    for admin_id in config.admin_ids:
        try:
            await bot.send_message(admin_id, text, **kwargs)
        except TelegramAPIError as exc:
            log.warning("Не удалось написать админу %s: %s (он нажал /start в боте?)", admin_id, exc)


# =====================================================================  Все пользователи

@router.message(CommandStart())
async def cmd_start(message: Message, config: Config) -> None:
    await message.answer(
        texts.START.format(name=escape(message.from_user.first_name)),
        reply_markup=keyboards.main_menu(config.webapp_url),
    )
    if message.from_user.id in config.admin_ids:
        await message.answer(texts.ADMIN_HELP)


@router.message(Command("catalog"))
async def cmd_catalog(message: Message, config: Config) -> None:
    await message.answer(
        "Нажмите кнопку «📋 Каталог услуг» внизу экрана 👇",
        reply_markup=keyboards.main_menu(config.webapp_url),
    )


@router.message(Command("faq"))
@router.message(F.text == texts.BTN_FAQ)
async def faq(message: Message) -> None:
    await message.answer(texts.FAQ)


@router.message(Command("contact"))
@router.message(F.text == texts.BTN_CONTACT)
async def contact(message: Message, config: Config) -> None:
    if config.contact_username:
        await message.answer(texts.CONTACT_WITH_USERNAME, reply_markup=keyboards.contact(config.contact_username))
    else:
        await message.answer(texts.CONTACT_NO_USERNAME)


@router.message(F.web_app_data)
async def lead_from_webapp(message: Message, bot: Bot, config: Config, store: LeadStore) -> None:
    """Заявка из мини-приложения (Telegram.WebApp.sendData)."""
    user = message.from_user
    try:
        lead = parse_payload(message.web_app_data.data, user)
    except LeadError as exc:
        log.warning("Плохая заявка от %s: %s", user.id, exc)
        await message.answer(texts.LEAD_BAD)
        return

    last = await store.last_time(user.id)
    if last and datetime.now(timezone.utc) - last < LEAD_COOLDOWN:
        await message.answer(texts.LEAD_TOO_OFTEN)
        return

    lead_id = await store.add(lead)
    row = await store.get(lead_id)
    log.info("Новая заявка №%s от %s", lead_id, user.id)

    await message.answer(
        texts.LEAD_THANKS.format(id=lead_id, name=escape(lead["name"])),
        reply_markup=keyboards.main_menu(config.webapp_url),
    )
    await notify_admins(bot, config, format_lead(row), reply_markup=keyboards.lead_actions(lead_id, row["status"]))


# =====================================================================  Админ

@router.message(Command("leads"), IsAdmin())
async def cmd_leads(message: Message, store: LeadStore) -> None:
    rows = await store.last(10)
    if not rows:
        await message.answer("Заявок пока нет.")
        return
    lines = [format_short(r) for r in rows]
    await message.answer("<b>Последние заявки</b>\n\n" + "\n".join(lines) + "\n\nКарточка: /lead N")


@router.message(Command("lead"), IsAdmin())
async def cmd_lead(message: Message, command: CommandObject, store: LeadStore) -> None:
    if not command.args or not command.args.strip().isdigit():
        await message.answer("Укажите номер: /lead 5")
        return
    row = await store.get(int(command.args.strip()))
    if not row:
        await message.answer("Такой заявки нет.")
        return
    await message.answer(format_lead(row), reply_markup=keyboards.lead_actions(row["id"], row["status"]))


@router.message(Command("stats"), IsAdmin())
async def cmd_stats(message: Message, store: LeadStore) -> None:
    counts = await store.counts()
    total = sum(counts.values())
    lines = [f"{title}: <b>{counts.get(key, 0)}</b>" for key, title in STATUSES.items()]
    await message.answer(f"<b>Всего заявок: {total}</b>\n" + "\n".join(lines))


@router.message(Command("export"), IsAdmin())
async def cmd_export(message: Message, store: LeadStore) -> None:
    rows = await store.all()
    if not rows:
        await message.answer("Заявок пока нет.")
        return
    buf = io.StringIO()
    writer = csv.writer(buf, delimiter=";")  # «;» — чтобы Excel в русской локали разбил по колонкам
    writer.writerow(["№", "Дата (UTC)", "Статус", "Имя", "Контакт", "Telegram ID", "Username",
                     "Кто", "Услуги", "Бюджет", "Задача"])
    for r in rows:
        writer.writerow([
            r["id"], r["created_at"], STATUSES.get(r["status"], r["status"]), r["name"], r["contact"],
            r["user_id"], r["username"] or "", r["segment"] or "",
            ", ".join(json.loads(r["services"] or "[]")), r["budget"] or "", r["message"] or "",
        ])
    data = buf.getvalue().encode("utf-8-sig")  # BOM — чтобы Excel правильно показал кириллицу
    name = f"leads_{datetime.now():%Y-%m-%d}.csv"
    await message.answer_document(BufferedInputFile(data, filename=name), caption=f"Заявок: {len(rows)}")


@router.callback_query(LeadAction.filter(), IsAdmin())
async def lead_status(callback: CallbackQuery, callback_data: LeadAction, store: LeadStore) -> None:
    row = await store.set_status(callback_data.lead_id, callback_data.status)
    if not row:
        await callback.answer("Заявка не найдена", show_alert=True)
        return
    if isinstance(callback.message, Message):  # очень старые сообщения редактировать нельзя
        try:
            await callback.message.edit_text(
                format_lead(row), reply_markup=keyboards.lead_actions(row["id"], row["status"])
            )
        except TelegramAPIError:
            pass  # текст не изменился
    await callback.answer(STATUSES[row["status"]])


@router.message(IsAdmin(), F.reply_to_message)
async def admin_reply(message: Message, bot: Bot) -> None:
    """Админ отвечает (Reply) на сообщение или заявку клиента — бот пересылает ответ клиенту."""
    source = message.reply_to_message.text or message.reply_to_message.caption or ""
    match = USER_ID_RE.search(source)
    if not match:
        await message.answer("Не понял, кому отвечать: ответьте на сообщение со значком 🆔.")
        return
    user_id = int(match.group(1))
    try:
        await bot.copy_message(chat_id=user_id, from_chat_id=message.chat.id, message_id=message.message_id)
    except TelegramAPIError as exc:
        await message.answer(f"Не удалось отправить: {escape(str(exc))}")
        return
    await message.answer("✅ Отправлено клиенту")


@router.message(IsAdmin())
async def admin_other(message: Message) -> None:
    await message.answer(texts.ADMIN_HELP)


# =====================================================================  Любые другие сообщения клиентов

@router.message()
async def user_message(message: Message, bot: Bot, config: Config) -> None:
    """Вопрос клиента в свободной форме — пересылаем админу."""
    if message.text and message.text.startswith("/"):
        await message.answer("Не знаю такой команды. Нажмите /start, чтобы открыть меню.")
        return

    user = message.from_user
    who = user_link(user.id, user.full_name, user.username) + f"\n🆔 {user.id}"

    if message.text:
        await notify_admins(bot, config, texts.ADMIN_USER_MESSAGE.format(who=who, text=escape(message.text)))
    else:
        # фото, голосовое, файл и т.п.: сначала подпись «от кого», затем копия сообщения
        await notify_admins(bot, config, texts.ADMIN_USER_MESSAGE.format(who=who, text="(вложение ниже)"))
        for admin_id in config.admin_ids:
            try:
                await message.copy_to(admin_id)
            except TelegramAPIError as exc:
                log.warning("Не удалось переслать вложение админу %s: %s", admin_id, exc)

    await message.answer(texts.MESSAGE_FORWARDED)
