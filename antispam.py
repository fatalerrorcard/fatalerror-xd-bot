"""Антиспам / флуд-контроль, автобан за рекламу и приветствие для новых участников."""

from __future__ import annotations

import re
import time
from collections import defaultdict

from aiogram import BaseMiddleware, Bot, Router, types
from aiogram.filters import Command

import settings
import warns
from config import config
from moderation import ban_user, mute_user

router = Router(name="antispam")

# user_id -> list[timestamps]
_flood: dict[int, list[float]] = defaultdict(list)

# Проверка на рекламу: сторонние каналы/чаты, биржи ссылок, рекламные маркеры.
# Используется только при включённом автобане (настройка чата /adban on).
_AD_LINK = re.compile(
    r"(?:t(?:elegram)?\.me/|t(?:elegram)?\.org/|vk\.com/|"
    r"https?://|www\.)(?!/bot|/addstickers)[\w\-./?=%@+&#]+",
    re.I,
)
_AD_TOKEN = re.compile(
    r"(?:канал|чат|группа|подпишись|подписка|зайди|заходи|перейди|"
    r"переходи|лотерея|розыгрыш|бесплатно|бонус|заработ(?:ок|ай)|"
    r"раскрут|реклам|баннер|спам)\b[\w\s\-@.]{0,40}",
    re.I,
)


def is_advertising(text: str) -> bool:
    """Эвристика: считаем сообщение рекламным."""
    if not text:
        return False
    low = text.lower()
    # ссылки на сторонние telegram-каналы/чаты и приглашения — обычно реклама
    if re.search(
        r"t(?:elegram)?\.(?:me|org)/(?!bot|addstickers)(?:\+[\w-]+|[\w@]{3,}(?:/joinchat)?)",
        low,
    ):
        return True
    # сторонняя ссылка + рекламный маркер рядом
    if _AD_LINK.search(text) and _AD_TOKEN.search(low):
        return True
    return False


def _is_flood(user_id: int) -> bool:
    now = time.time()
    stamps = [t for t in _flood[user_id] if now - t < config.flood_window_sec]
    stamps.append(now)
    _flood[user_id] = stamps
    return len(stamps) > config.flood_trigger


@router.message(Command("floodtest"))
async def _flood_test(message: types.Message):
    # служебная: посмотреть настройки флуд-защиты
    state = "ВКЛЮЧЕНА" if config.flood_enabled else "ВЫКЛЮЧЕНА (бот не удаляет и не мутит)"
    await message.reply(
        f"Флуд-защита: {state}\n"
        f"окно={config.flood_window_sec} сек, порог={config.flood_trigger}, "
        f"мут={config.flood_mute_min} мин"
    )


@router.message()
async def flood_check(message: types.Message):
    # Флуд-защита отключена по умолчанию (FLOOD_ENABLED=0).
    # Она НЕ должна удалять сообщения и мутить участников "просто так".
    if not config.flood_enabled:
        return
    chat = message.chat
    if chat.type == "private":
        return
    user = message.from_user
    if not user or user.is_bot:
        return
    if _is_flood(user.id):
        # админов не мутим
        try:
            member = await message.bot.get_chat_member(chat.id, user.id)
            if member.status in ("administrator", "creator"):
                return
        except Exception:
            pass
        try:
            await message.delete()
        except Exception:
            pass
        if config.flood_mute_min:
            try:
                await mute_user(
                    message.bot, chat.id, user.id, config.flood_mute_min
                )
                await message.answer(
                    f"Система: флуд-защита. {user.full_name} в муте "
                    f"на {config.flood_mute_min} мин."
                )
            except Exception as e:  # noqa: BLE001
                await message.answer(f"Не удалось замутить: {e}")


@router.message()
async def welcome_new_member(message: types.Message):
    if message.chat.type == "private":
        return
    new = message.new_chat_members
    if not new or not config.welcome_enabled:
        return
    for member in new:
        if member.is_bot:
            continue
        name = member.full_name or member.username or "гость"
        try:
            await message.answer(
                config.welcome_text.format(name=name), disable_web_page_preview=True
            )
        except Exception:
            text = config.welcome_text.replace("{name}", name)
            await message.answer(text, disable_web_page_preview=True)


@router.message()
async def auto_ban_advertising(message: types.Message):
    """Автобан за рекламу: работает только в группах, где включён /adban on."""
    chat = message.chat
    if chat.type in ("private", "channel"):
        return
    if not settings.adban_enabled(chat.id):
        return
    user = message.from_user
    if not user or user.is_bot:
        return
    text = message.text or message.caption or ""
    if not is_advertising(text):
        return
    # админов не баним
    try:
        member = await message.bot.get_chat_member(chat.id, user.id)
        if member.status in ("administrator", "creator"):
            return
    except Exception:  # noqa: BLE001
        pass
    try:
        await ban_user(message.bot, chat.id, user.id)
        details = f"{user.full_name or '?'}"
        if user.username:
            details += f" (@{user.username})"
        details += f" [id:{user.id}]"
        await message.answer(
            f"Система: реклама запрещена. {details} забанен автоматически.",
            disable_web_page_preview=True,
        )
        import actionlog

        await actionlog.log_action(
            message.bot, chat.id, "АВТОБАН", f"{details} · источник: авто"
        )
    except Exception:  # noqa: BLE001
        pass


def matches_wordfilter(text: str, filter_: dict) -> str | None:
    """Возвращает первое слово фильтра, найденное в тексте (по подстроке), или None."""
    if not text or not filter_.get("words"):
        return None
    low = text.lower()
    for w in filter_["words"]:
        if w and w in low:
            return w
    return None


class WordFilterMiddleware(BaseMiddleware):
    """Фильтр слов (middleware, а не хендлер).

    Проверка выполняется ДО выбора хендлера: в aiogram 3 на сообщение
    срабатывает только первый подходящий хендлер, и catch-all хендлеры
    (ru_command, автосохранение) перехватывали бы текст раньше фильтра.
    """

    async def __call__(self, handler, event: types.Message, data: dict):
        bot = data.get("bot") or getattr(event, "bot", None)
        if bot is None:
            return await handler(event, data)
        try:
            matched = await self._check(bot, event)
        except Exception:  # noqa: BLE001
            matched = False
        if matched:
            # Сообщение нарушило фильтр: не передаём его дальше хендлерам
            # (удалённый спам не должен триггерить команды/ответы бота).
            return None
        return await handler(event, data)

    @staticmethod
    async def _check(bot: Bot, message: types.Message) -> bool:
        """True, если сообщение нарушило фильтр (действие выполнено)."""
        chat = message.chat
        if chat.type not in ("group", "supergroup"):
            return False
        user = message.from_user
        if not user or user.is_bot:
            return False
        text = (message.text or message.caption or "").strip()
        if not text:
            return False
        data = settings.wordfilter(chat.id)
        if not data["words"]:
            return False
        word = matches_wordfilter(text, data)
        if not word:
            return False

        # Админов и создателей не трогаем
        try:
            member = await bot.get_chat_member(chat.id, user.id)
            if member.status in ("administrator", "creator"):
                return False
        except Exception:  # noqa: BLE001
            pass

        details = f"{user.full_name or '?'}"
        if user.username:
            details += f" (@{user.username})"
        details += f" [id:{user.id}] · слово: «{word}»"

        action = data["action"]
        if action == "ban":
            try:
                await ban_user(bot, chat.id, user.id)
                await bot.send_message(chat.id, f"Система: запрещённое слово. {details} забанен.")
            except Exception as e:  # noqa: BLE001
                await bot.send_message(chat.id, f"Не удалось забанить: {e}")
        elif action == "mute":
            try:
                await mute_user(bot, chat.id, user.id, 60)
                await bot.send_message(chat.id, f"Система: запрещённое слово. {details} в муте 60 мин.")
            except Exception as e:  # noqa: BLE001
                await bot.send_message(chat.id, f"Не удалось замутить: {e}")
        elif action == "warn":
            try:
                warns.add_warn(chat.id, user.id, 3600, user.full_name or str(user.id))
                await bot.send_message(chat.id, f"Система: предупреждение за слово. {details}")
            except Exception as e:  # noqa: BLE001
                await bot.send_message(chat.id, f"Не удалось выдать варн: {e}")
        else:  # delete
            try:
                await bot.delete_message(chat.id, message.message_id)
            except Exception as e:  # noqa: BLE001
                await bot.send_message(chat.id, f"Не удалось удалить: {e}")

        try:
            import actionlog

            await actionlog.log_action(
                bot,
                chat.id,
                f"ФИЛЬТР ({action.upper()})",
                details,
            )
        except Exception:  # noqa: BLE001
            pass
        return True