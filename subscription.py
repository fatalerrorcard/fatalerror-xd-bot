"""Платная VIP-подписка.

Оплата — Telegram Stars через счёт бота (кнопки тарифов) или подарком:
подарок 30 ⭐ аккаунту @zfnugrxx = VIP на 1 месяц, затем ключ активации.
Также работают одноразовые ключи. Подписка действует глобально по user_id.

Тарифы (звёзды):
  VIP тест 1 день — 1 ⭐
  VIP на 1 месяц  — 30 ⭐
  VIP 90 дней     — 75 ⭐
  VIP навсегда    — 300 ⭐
"""

from __future__ import annotations

import re
import secrets
import time
from datetime import datetime, timedelta

from aiogram import F, Router, types
from aiogram.filters import Command
from aiogram.types import (
    CallbackQuery,
    ForceReply,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    LabeledPrice,
    Message,
    PreCheckoutQuery,
)

import storage
from config import config

router = Router(name="subscription")

_FILE = "subscriptions.json"

# Код валюты Telegram Stars
STAR_CURRENCY = "XTR"

# Тарифы: ключ -> (название, дней, цена в звёздах)
PLANS: dict[str, dict] = {
    "day": {"title": "VIP тест · 1 день", "days": 1, "price": 1},
    "month": {"title": "VIP на 1 месяц", "days": 30, "price": 30},
    "quarter": {"title": "VIP на 90 дней", "days": 90, "price": 75},
    "forever": {"title": "VIP навсегда", "days": None, "price": 300},
}


def _load() -> dict:
    return storage.load(_FILE, {})


def _save(data: dict) -> None:
    storage.save(_FILE, data)


def status(user_id: int) -> dict | None:
    """Возвращает активную подписку пользователя или None.

    Запись: {plan, until (timestamp) | None, purchased_at}.
    """
    rec = _load().get(str(user_id))
    if not isinstance(rec, dict):
        return None
    if rec.get("forever"):
        return rec
    until = rec.get("until")
    if isinstance(until, (int, float)) and until > time.time():
        return rec
    return None


def is_vip(user_id: int) -> bool:
    return status(user_id) is not None


def days_left(user_id: int) -> int | None:
    """Остаток дней (None — навсегда, 0 — нет подписки)."""
    rec = status(user_id)
    if not rec:
        return None
    if rec.get("forever"):
        return None
    until = rec.get("until", 0)
    left = until - time.time()
    # округляем вверх: только что купленный «1 день» показывает 1, а не 0
    return max(int((left + 86399) // 86400), 0)


def _activate(user_id: int, plan: str) -> None:
    plan = plan if plan in PLANS else "month"
    p = PLANS[plan]
    data = _load()
    rec = data.setdefault(str(user_id), {})

    if plan == "forever":
        # навсегда: бессрочно, не перезаписываем дату окончания
        rec["forever"] = True
        rec["until"] = None
        rec["plan"] = "forever"
        rec["purchased_at"] = int(time.time())
    else:
        if rec.get("forever"):
            # уже навсегда — не понижаем подписку
            return
        # продление: добавляем дни к текущей подписке (или от текущего момента)
        old = rec.get("until")
        base = old if isinstance(old, (int, float)) and old > time.time() else time.time()
        rec["until"] = int(base) + p["days"] * 86400
        rec["forever"] = False
        rec["plan"] = plan
        rec["purchased_at"] = int(time.time())
    _save(data)


def plan_title(plan: str) -> str:
    return PLANS.get(plan, {}).get("title", plan)


def vip_badge(user_id: int) -> str:
    """Значок VIP для вывода рядом с именем."""
    return "⭐ VIP" if is_vip(user_id) else ""


# ---------- Ключи активации ----------

_KEYS_FILE = "vip_keys.json"
_KEY_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"

_PLAN_ALIASES = {
    "тест": "day",
    "тестовая": "day",
    "1": "day",
    "1д": "day",
    "1день": "day",
    "1 день": "day",
    "день": "day",
    "test": "day",
    "месяц": "month",
    "30": "month",
    "30д": "month",
    "30дней": "month",
    "30 дней": "month",
    "квартал": "quarter",
    "90": "quarter",
    "90д": "quarter",
    "3мес": "quarter",
    "3месяца": "quarter",
    "3 месяца": "quarter",
    "навсегда": "forever",
    "вечно": "forever",
}


def _norm_plan(raw: str) -> str:
    key = (raw or "").strip().lower()
    if key in PLANS:
        return key
    return _PLAN_ALIASES.get(key, "")


def _load_keys() -> dict:
    data = storage.load(_KEYS_FILE, {})
    return data if isinstance(data, dict) else {}


def _save_keys(data: dict) -> None:
    storage.save(_KEYS_FILE, data)


def _new_key_code() -> str:
    body = "".join(secrets.choice(_KEY_ALPHABET) for _ in range(8))
    return f"VIP-{body[:4]}-{body[4:]}"


def create_key(plan: str = "month", created_by: int | None = None) -> str:
    """Создаёт одноразовый ключ активации VIP. Возвращает код."""
    plan = plan if plan in PLANS else "month"
    data = _load_keys()
    code = _new_key_code()
    while code in data:
        code = _new_key_code()
    data[code] = {
        "plan": plan,
        "created_by": created_by,
        "created_at": int(time.time()),
        "used_by": None,
        "used_at": None,
    }
    _save_keys(data)
    return code


def _find_key(data: dict, code: str) -> str | None:
    code = (code or "").strip().upper().replace(" ", "")
    if not code:
        return None
    if code in data:
        return code
    compact = code.replace("-", "")
    for k in data:
        if k.replace("-", "") == compact:
            return k
    return None


def activate_key(user_id: int, code: str) -> tuple[bool, str]:
    """Активирует VIP по ключу. Возвращает (успех, текст ответа)."""
    data = _load_keys()
    found = _find_key(data, code)
    if found is None:
        return False, "Ключ не найден. Проверь код и попробуй ещё раз."
    rec = data[found]
    if not isinstance(rec, dict):
        return False, "Ключ повреждён."
    if rec.get("used_by"):
        return False, "Этот ключ уже использован."
    plan = rec.get("plan", "month")
    if plan not in PLANS:
        plan = "month"
    _activate(user_id, plan)
    rec["used_by"] = int(user_id)
    rec["used_at"] = int(time.time())
    _save_keys(data)
    return True, f"✅ Ключ активирован! {plan_title(plan)} теперь активна. ⭐"


def revoke_key(code: str) -> bool:
    data = _load_keys()
    found = _find_key(data, code)
    if found is None:
        return False
    del data[found]
    _save_keys(data)
    return True


def list_keys(used: bool = False) -> list[dict]:
    rows = []
    for code, rec in _load_keys().items():
        if not isinstance(rec, dict):
            continue
        if bool(rec.get("used_by")) != used:
            continue
        rows.append({"code": code, **rec})
    rows.sort(key=lambda r: r.get("created_at") or 0)
    return rows


def _is_owner(user) -> bool:
    if user is None:
        return False
    try:
        if int(user.id) in set(config.admin_ids):
            return True
    except Exception:  # noqa: BLE001
        pass
    username = (getattr(user, "username", "") or "").lower()
    owner = (config.owner_username or "").lower()
    return bool(owner and username == owner)


def _gift_text() -> str:
    acc = config.vip_gift_username or "zfnugrxx"
    stars = config.vip_gift_stars
    return (
        "🎁 Активация VIP подарком\n\n"
        f"Подарите подарок стоимостью {stars} ⭐ аккаунту @{acc} — "
        "это VIP-подписка на 1 месяц (30 дней).\n"
        "После подарка получите ключ активации у владельца бота.\n\n"
        "Как активировать ключ:\n"
        "• нажмите кнопку «🔑 Активировать ключ» ниже\n"
        "• или отправьте: /активировать VIP-XXXX-XXXX"
    )


def _keys_admin_text() -> str:
    unused = list_keys(used=False)
    used = list_keys(used=True)
    lines = ["🔑 Ключи активации VIP", ""]
    if unused:
        lines.append(f"Свободные ({len(unused)}):")
        for row in unused:
            created = datetime.fromtimestamp(row.get("created_at") or 0).strftime("%d.%m")
            lines.append(
                f"• {row['code']} — {plan_title(row.get('plan', 'month'))} · {created}"
            )
    else:
        lines.append("Свободных ключей нет.")
    if used:
        lines.append(f"Использовано: {len(used)}")
    lines += [
        "",
        "Создать: ключ создать [месяц|квартал|навсегда] [кол-во]",
        "Удалить: ключ удалить КОД",
    ]
    return "\n".join(lines)


# ---------- Команды ----------


def _plans_keyboard(user_id: int) -> InlineKeyboardMarkup:
    rows = [
        [
            InlineKeyboardButton(
                text=f"{PLANS['day']['title']} — {PLANS['day']['price']} ⭐",
                callback_data="sub:day",
            ),
            InlineKeyboardButton(
                text=f"{PLANS['month']['title']} — {PLANS['month']['price']} ⭐",
                callback_data="sub:month",
            ),
        ],
        [
            InlineKeyboardButton(
                text=f"{PLANS['quarter']['title']} — {PLANS['quarter']['price']} ⭐",
                callback_data="sub:quarter",
            ),
            InlineKeyboardButton(
                text=f"{PLANS['forever']['title']} — {PLANS['forever']['price']} ⭐",
                callback_data="sub:forever",
            ),
        ],
        [
            InlineKeyboardButton(
                text=f"🎁 VIP на 1 месяц — подарок {config.vip_gift_stars} ⭐",
                callback_data="sub:gift",
            )
        ],
        [
            InlineKeyboardButton(
                text="🔑 Активировать ключ",
                callback_data="sub:activate",
            )
        ],
        [
            InlineKeyboardButton(
                text="Статус",
                callback_data="sub:status",
            )
        ],
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _status_text(user_id: int) -> str:
    vip = status(user_id)
    if not vip:
        return (
            "У вас нет VIP-подписки.\n\n"
            "VIP на 1 месяц даёт бонусы:\n"
            "• ⭐ VIP-метка рядом с именем в чатах\n"
            "• Репутация ×2 (плюсы/минусы считаются двойными)\n"
            "• Бонусы в играх и особые предсказания\n"
            "• Эксклюзивная команда /статус\n\n"
            "Оплата звёздами через бота — выберите тариф кнопкой:\n"
            f"• тест на 1 день — {PLANS['day']['price']} ⭐\n"
            f"• 1 месяц — {PLANS['month']['price']} ⭐\n"
            f"• 90 дней — {PLANS['quarter']['price']} ⭐\n"
            f"• навсегда — {PLANS['forever']['price']} ⭐\n\n"
            "🎁 Или подарком: подарите подарок стоимостью "
            f"{config.vip_gift_stars} ⭐ аккаунту @{config.vip_gift_username} — "
            "это VIP на 1 месяц (30 дней), затем получите ключ активации "
            "у владельца бота и введите /активировать КОД."
        )
    left = days_left(user_id)
    days_part = "навсегда" if left is None else f"{left} дн."
    plan = plan_title(vip.get("plan", ""))
    lines = [
        f"⭐ VIP активна · {days_part}",
        f"Тариф: {plan}",
        "",
        "Ваши бонусы:",
        "• VIP-метка рядом с именем",
        "• Репутация ×2",
        "• Бонусы в играх и особые предсказания",
        "• Команда /статус",
    ]
    if left is not None and left <= 7:
        lines.append("")
        lines.append("⚠️ Подписка скоро закончится — продлите её!")
    return "\n".join(lines)


@router.message(Command("sub", "vip", "подписка"))
async def cmd_sub(message: Message):
    if not message.from_user:
        return
    user = message.from_user
    txt = _status_text(user.id)
    await message.reply(
        txt,
        reply_markup=_plans_keyboard(user.id),
    )


@router.message(Command("status", "статус"))
async def cmd_status(message: Message):
    if not message.from_user:
        return
    await message.reply(_status_text(message.from_user.id))


@router.message(Command("activate", "активировать"))
async def cmd_activate(message: Message):
    if not message.from_user:
        return
    parts = (message.text or "").split()
    code = parts[1] if len(parts) > 1 else ""
    if not code:
        return await message.reply(
            "Формат: /активировать VIP-XXXX-XXXX\n"
            "Ключ активации выдаёт владелец бота после получения подарка."
        )
    ok, text = activate_key(message.from_user.id, code)
    await message.reply(text)


@router.message(Command("key", "keys", "ключ", "ключи"))
async def cmd_key(message: Message):
    user = message.from_user
    if user is None:
        return
    parts = (message.text or "").split()
    args = parts[1:]
    admin = _is_owner(user)

    if not args:
        if admin:
            return await message.reply(_keys_admin_text())
        return await message.reply(
            "Чтобы активировать ключ, отправь: /активировать VIP-XXXX-XXXX"
        )

    sub = args[0].lower()

    if sub in ("новый", "новая", "создать", "new", "create", "gen", "выдать"):
        if not admin:
            return await message.reply("Ключи создаёт только владелец бота.")
        plan = _norm_plan(args[1]) if len(args) > 1 else "month"
        if not plan:
            return await message.reply(
                "Не понял тариф. Доступно: месяц, квартал, навсегда."
            )
        count = 1
        if len(args) > 2 and args[2].isdigit():
            count = max(1, min(int(args[2]), 20))
        codes = [create_key(plan, user.id) for _ in range(count)]
        lines = [f"🔑 Создано ключей: {count} · {plan_title(plan)}"] + codes
        return await message.reply("\n".join(lines))

    if sub in ("список", "list", "ls"):
        if not admin:
            return await message.reply("Список ключей доступен только владельцу бота.")
        return await message.reply(_keys_admin_text())

    if sub in ("удалить", "del", "delete", "отозвать", "revoke"):
        if not admin:
            return await message.reply("Удалять ключи может только владелец бота.")
        if len(args) < 2:
            return await message.reply("Формат: ключ удалить VIP-XXXX-XXXX")
        ok = revoke_key(args[1])
        return await message.reply("Ключ удалён." if ok else "Ключ не найден.")

    # Иначе пробуем воспринять аргумент как код активации
    if _find_key(_load_keys(), args[0]) is not None:
        ok, text = activate_key(user.id, args[0])
        return await message.reply(text)

    return await message.reply(
        "Не понял команду.\n"
        "• ключ создать [месяц|квартал|навсегда] [кол-во]\n"
        "• ключ список\n"
        "• ключ удалить КОД"
    )


@router.callback_query(F.data.startswith("sub:"))
async def on_sub_cb(cb: CallbackQuery):
    if not cb.from_user:
        return await cb.answer()
    action = cb.data.split(":", 1)[1]

    if action == "status":
        await cb.message.edit_text(_status_text(cb.from_user.id))
        return await cb.answer()

    if action == "gift":
        await cb.message.answer(
            _gift_text(), reply_markup=_plans_keyboard(cb.from_user.id)
        )
        return await cb.answer()

    if action == "activate":
        await cb.message.answer(
            "🔑 Активация ключа\n\n"
            "Отправьте ключ сообщением (например, VIP-XXXX-XXXX) "
            "или командой: /активировать VIP-XXXX-XXXX",
            reply_markup=ForceReply(
                selective=True, input_field_placeholder="VIP-XXXX-XXXX"
            ),
        )
        return await cb.answer()

    plan = action
    if plan not in PLANS:
        return await cb.answer("Такого тарифа нет.", show_alert=True)

    p = PLANS[plan]
    # Инвойс на Telegram Stars
    await cb.message.answer_invoice(
        title=p["title"],
        description=(
            "VIP-подписка бота. Оплата звёздами Telegram.\n"
            "Бонусы: VIP-метка, репутация ×2, бонусы в играх."
        ),
        payload=f"vip:{plan}:{cb.from_user.id}",
        currency=STAR_CURRENCY,
        prices=[LabeledPrice(label=p["title"], amount=p["price"])],
        provider_token="",  # для Stars токен не нужен
    )
    return await cb.answer()


# ---------- Оплата ----------


@router.pre_checkout_query()
async def on_pre_checkout(q: PreCheckoutQuery):
    # Подтверждаем оплату: Telegram уже проверил платёж.
    try:
        await q.answer(ok=True)
    except Exception:  # noqa: BLE001
        pass


@router.message(F.successful_payment)
async def on_successful_payment(message: Message):
    """Выдаём подписку после подтверждённой оплаты звёздами."""
    payment = message.successful_payment
    if not payment:
        return

    payload = payment.invoice_payload or ""
    if payload.startswith("vip:"):
        parts = payload.split(":")
        if len(parts) >= 3:
            plan = parts[1]
            user_id = int(parts[2])
            _activate(user_id, plan)
            await message.answer(
                f"✅ Оплата получена! {plan_title(plan)} активирована."
                "\nСпасибо за поддержку бота! ⭐"
            )
            return

    await message.answer("✅ Оплата получена. Спасибо!")


# ---------- Ввод ключа сообщением ----------

_KEY_TEXT_RE = re.compile(r"^VIP[-\s]?[A-Z0-9]{4}[-\s]?[A-Z0-9]{4}$", re.I)


def _is_key_text(message: Message) -> bool:
    return bool(message.text and _KEY_TEXT_RE.match(message.text.strip()))


@router.message(_is_key_text)
async def on_key_text(message: Message):
    if not message.from_user or not message.text:
        return
    ok, text = activate_key(message.from_user.id, message.text)
    await message.reply(text)


# ---------- Бонусы (для других модулей) ----------


def effective_rep_delta(user_id: int, base: int) -> int:
    """Бонус VIP: репутация ×2 (плюсы и минусы удваиваются)."""
    if is_vip(user_id):
        base *= 2
    return base