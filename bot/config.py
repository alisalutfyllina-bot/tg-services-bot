"""Настройки бота из файла .env."""
import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Config:
    bot_token: str
    admin_ids: frozenset[int]
    webapp_url: str
    contact_username: str
    db_path: str


def _parse_ids(raw: str) -> frozenset[int]:
    ids = set()
    for part in raw.replace(" ", "").split(","):
        if not part:
            continue
        if not part.lstrip("-").isdigit():
            raise SystemExit(f"ADMIN_IDS: «{part}» — не число. Узнайте свой ID у @userinfobot")
        ids.add(int(part))
    return frozenset(ids)


def load_config() -> Config:
    token = os.getenv("BOT_TOKEN", "").strip()
    if not token or ":" not in token:
        raise SystemExit("Не задан BOT_TOKEN в файле .env (возьмите у @BotFather)")

    admin_ids = _parse_ids(os.getenv("ADMIN_IDS", ""))
    if not admin_ids:
        raise SystemExit("Не задан ADMIN_IDS в файле .env — иначе заявки некуда присылать")

    webapp_url = os.getenv("WEBAPP_URL", "").strip()
    if not webapp_url.startswith("https://"):
        raise SystemExit("WEBAPP_URL должен начинаться с https:// (адрес GitHub Pages)")

    return Config(
        bot_token=token,
        admin_ids=admin_ids,
        webapp_url=webapp_url,
        contact_username=os.getenv("CONTACT_USERNAME", "").strip().lstrip("@"),
        db_path=os.getenv("DB_PATH", "data/leads.db").strip() or "data/leads.db",
    )
