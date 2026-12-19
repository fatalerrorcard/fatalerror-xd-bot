"""Платная VIP-подписка за Telegram Stars.

Оплата проходит через Telegram Stars (currency="XTR"), без карт и
настроек платёжного провайдера. Звёзды автоматически зачисляются на
баланс бота (владельцу). Подписка действует глобально по user_id —
во всех чатах, где есть бот.

Тарифы (звёзды):
  VIP 30 дней   — 100 ⭐
  VIP 90 дней   — 250 ⭐
  VIP навсегда  — 1000 ⭐

Выдача подписки происходит в обработчике successful_payment —
Telegram подтверждает оплату, подделать её нельзя.
"""

from __future__ import annotations

import time
from datetime import datetime, timedelta

from aiogram import F, Router, types
from aiogram.filters import Command
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    LabeledPrice,
    Message,
    PreCheckoutQuery,
)

import storage

router = Router(name="subscription")

_FILE = "subscriptions.json"

# Код валюты Telegram Stars
STAR_CURRENCY = "XTR"

# Тарифы: ключ -> (название, дней, цена в звёздах)
PLANS: dict[str, dict] = {
    "month": {"title": "VIP на 30 дней", "days": 30, "price": 100},
    "quarter": {"title": "VIP на 90 дней", "days": 90, "price": 250},
    "forever": {"title": "VIP навсегда", "days": None, "price": 1000},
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
    return max(int((until - time.time()) // 86400), 0)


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


# ---------- Команды ----------


def _plans_keyboard(user_id: int) -> InlineKeyboardMarkup:
    rows = []
    for key, p in PLANS.items():
        rows.append([
            InlineKeyboardButton(
                text=f"{p['title']} — {p['price']} ⭐",
                callback_data=f"sub:{key}",
            )
        ])
    rows.append([
        InlineKeyboardButton(
            text="Статус",
            callback_data="sub:status",
        )
    ])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _status_text(user_id: int) -> str:
    vip = status(user_id)
    if not vip:
        return (
            "У вас нет VIP-подписки.\n\n"
            "Оформите её за Telegram Stars — звёзды придут владельцу бота, "
            "а вам откроются бонусы:\n"
            "• ⭐ VIP-метка рядом с именем в чатах\n"
            "• Репутация ×2 (плюсы/минусы считаются двойными)\n"
            "• Бонусы в играх и особые предсказания\n"
            "• Эксклюзивная команда /статус"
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


@router.callback_query(F.data.startswith("sub:"))
async def on_sub_cb(cb: CallbackQuery):
    if not cb.from_user:
        return await cb.answer()
    action = cb.data.split(":", 1)[1]

    if action == "status":
        await cb.message.edit_text(_status_text(cb.from_user.id))
        return await cb.answer()

    plan = action
    if plan not in PLANS:
        return await cb.answer("Такого тарифа нет.", show_alert=True)

    p = PLANS[plan]
    # Инвойс на Telegram Stars
    await cb.message.answer_invoice(
        title=p["title"],
        description=(
            "VIP-подписка бота. Звёзды приходят владельцу бота.\n"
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
    # Подтверждаем любую оплату: Telegram уже проверил платёж.
    # Звёзды автоматически зачисляются на баланс бота (владельцу).
    try:
        await q.answer(ok=True)
    except Exception:  # noqa: BLE001
        pass


@router.message(F.successful_payment)
async def on_successful_payment(message: Message):
    """Выдаём подписку после подтверждённой оплаты."""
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


# ---------- Бонусы (для других модулей) ----------


def effective_rep_delta(user_id: int, base: int) -> int:
    """Бонус VIP: репутация ×2 (плюсы и минусы удваиваются)."""
    if is_vip(user_id):
        base *= 2
    return base