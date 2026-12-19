"""Новогодний ивент: меню, мини-игры и снежинки.

Команды: /event (ивент, новый год), /загадки, /снежок (ответом),
/снежинки, /письмо <желание>. Кнопки меню — callback-префиксы ny: и nyr:.
"""

from __future__ import annotations

import random
import time
from datetime import date, datetime

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

import newyear
import snowflakes

router = Router(name="newyear_event")

# ---------- Меню ивента ----------


def _countdown_text() -> str:
    now = datetime.now()
    ny = datetime(now.year + 1, 1, 1)
    delta = ny - now
    days = delta.days
    hours, rem = divmod(delta.seconds, 3600)
    minutes, seconds = divmod(rem, 60)
    return f"⏳ До Нового года: {days} дн. {hours} ч. {minutes} мин. {seconds} сек."


def _hub_keyboard() -> InlineKeyboardMarkup:
    rows = [
        [
            InlineKeyboardButton(text="🎁 Колесо фортуны", callback_data="ny:wheel"),
            InlineKeyboardButton(text="🧩 Загадки", callback_data="ny:riddles"),
        ],
        [
            InlineKeyboardButton(text="🎄 Адвент-календарь", callback_data="ny:advent"),
            InlineKeyboardButton(text="💌 Письмо Деду Морозу", callback_data="ny:letter"),
        ],
        [
            InlineKeyboardButton(text="❄️ Мои снежинки и топ", callback_data="ny:top"),
        ],
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _hub_text(chat_id: int, user) -> str:
    mine = snowflakes.points(chat_id, user.id)
    return (
        "🎄 НОВОГОДНИЙ ИВЕНТ 🎄\n"
        f"{_countdown_text()}\n\n"
        "Собирай ❄️ снежинки за игры и попадай в топ чата!\n\n"
        "🎁 Колесо фортуны — раз в день, +1…5 ❄️\n"
        "🧩 Загадки — 5 вопросов, +по 1 ❄️ за ответ\n"
        "🎄 Адвент-календарь — окошко дня, +1 ❄️\n"
        "💌 Письмо Деду Морозу — +1 ❄️\n"
        "❄️ Снежки — ответь на сообщение словом «снежок» (до 5 ❄️ в день)\n"
        "🏆 Ещё снежинки: /викторина, /число, /крестики\n\n"
        "Музыка и предсказания: /музыка · /предсказание\n"
        "Таймер: /countdown\n\n"
        f"Твои снежинки: {mine} ❄️"
    )


@router.message(Command("event", "ивент", "новый_год", "новогодний_ивент", "newyear"))
async def cmd_event(message: Message):
    if not message.from_user:
        return
    await message.reply(
        _hub_text(message.chat.id, message.from_user),
        reply_markup=_hub_keyboard(),
        disable_web_page_preview=True,
    )


# ---------- Колесо фортуны ----------

_WHEEL_PRIZES = {
    1: "Снегопад удачи — держи +1 ❄️!",
    2: "Двойная порция оливье — +2 ❄️!",
    3: "Мандаринка судьбы — +3 ❄️!",
    4: "Подарок под ёлкой — +4 ❄️!",
    5: "Джекпот! Дед Мороз в восторге — +5 ❄️!",
}


# ---------- Письмо Деду Морозу ----------

LETTERS = [
    (
        "Дорогой друг! Твоё письмо дошло до Великого Устюга с опозданием — "
        "олени ушли пастись. Зато я проверил твой список желаний: половина уже "
        "в пути, остальное появится само, если начнёшь высыпаться. 🎅"
    ),
    (
        "Здравствуй! Мой посох показал, что в следующем году тебя ждёт удача — "
        "но только если перестанешь откладывать важные дела на потом. "
        "Начни прямо сейчас! ❄️"
    ),
    (
        "Приветствую! Снегурочка говорит, что ты вёл себя хорошо. Я "
        "перепроверил дважды. Подарки согласованы. Осталось дождаться "
        "полуночи! 🎁"
    ),
    (
        "Слушай, я Дед Мороз, и я не осуждаю, но твой новогодний список "
        "желаний видел весь Великий Устюг. Сократи его до трёх пунктов — "
        "и всё сбудется. 😄"
    ),
    (
        "Официально уведомляю: мандарины у тебя в этом году особенные. "
        "Съешь один — и загадай желание. Работает! 🍊"
    ),
    (
        "Дорогой друг! Если читаешь это — значит, год прошёл не зря. "
        "Спасибо, что был собой. Впереди — много хорошего. 🎄"
    ),
    (
        "Письмо получено! Запасы снега на зиму — 100%, настроение — 120%, "
        "чудеса — по адресу. Не забудь поздравить тех, кто тебе дорог. 🎅"
    ),
]


@router.message(Command("письмо", "letter"))
async def cmd_letter(message: Message):
    if not message.from_user:
        return
    parts = (message.text or "").split(maxsplit=1)
    wish = parts[1].strip() if len(parts) > 1 else ""
    if not wish:
        return await message.reply(
            "💌 Напиши письмо Деду Морозу: /письмо <твоё желание>\n"
            "Например: /письмо хочу много снега и пятёрку по математике"
        )
    ok, total = snowflakes.claim_daily(
        message.chat.id,
        message.from_user.id,
        "letter",
        1,
        message.from_user.full_name or "",
        message.from_user.username or "",
    )
    note = (
        f"\n\n❄️ +1 снежинка! Всего: {total}"
        if ok
        else "\n\nСнежинка за письмо на сегодня уже получена."
    )
    await message.reply(
        f"📮 Твоё письмо Деду Морозу:\n«{wish[:200]}»\n\n"
        f"🎅 Дед Мороз отвечает:\n{random.choice(LETTERS)}{note}"
    )


# ---------- Новогодние загадки ----------

RIDDLES: list[dict] = [
    {
        "q": "Кто главный новогодний волшебник в России?",
        "options": [
            "Санта-Клаус",
            "Дед Мороз",
            "Кощей Бессмертный",
            "Гарри Поттер",
        ],
        "answer": 1,
    },
    {
        "q": "Как зовут внучку Деда Мороза?",
        "options": ["Василиса", "Алёнушка", "Снегурочка", "Марья"],
        "answer": 2,
    },
    {
        "q": "Что принято наряжать на Новый год?",
        "options": ["Берёзу", "Ёлку", "Кактус", "Мандарин"],
        "answer": 1,
    },
    {
        "q": "Какой салат — классика новогоднего стола?",
        "options": ["Борщ", "Цезарь", "Оливье", "Пельмени"],
        "answer": 2,
    },
    {
        "q": "Что бьёт в полночь 31 декабря?",
        "options": ["Будильник", "Ворота", "Барабаны", "Куранты"],
        "answer": 3,
    },
]

_riddles: dict[tuple[int, int], dict] = {}


def _riddle_kb(chat_id: int, user_id: int, idx: int) -> InlineKeyboardMarkup:
    q = RIDDLES[idx]
    rows = []
    for i, opt in enumerate(q["options"]):
        rows.append(
            [
                InlineKeyboardButton(
                    text=opt,
                    callback_data=f"nyr:{chat_id}:{user_id}:{i}",
                )
            ]
        )
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def _send_riddles(message: Message, chat_id: int, user) -> None:
    _riddles[(chat_id, user.id)] = {"idx": 0, "score": 0}
    q = RIDDLES[0]
    await message.answer(
        f"🧩 Новогодние загадки — вопрос 1/{len(RIDDLES)}\n\n{q['q']}",
        reply_markup=_riddle_kb(chat_id, user.id, 0),
    )


@router.message(Command("загадки", "riddles"))
async def cmd_riddles(message: Message):
    if not message.from_user:
        return
    await _send_riddles(message, message.chat.id, message.from_user)


@router.callback_query(F.data.startswith("nyr:"))
async def on_riddle(cb: CallbackQuery):
    try:
        _, chat_raw, user_raw, opt_raw = cb.data.split(":")
        chat_id = int(chat_raw)
        user_id = int(user_raw)
        opt = int(opt_raw)
    except (ValueError, IndexError):
        return await cb.answer("Старые загадки — начни заново: /загадки", show_alert=True)
    if cb.from_user.id != user_id:
        return await cb.answer("Это не твоя игра", show_alert=True)
    st = _riddles.get((chat_id, user_id))
    if not st:
        return await cb.answer("Загадки уже закончились — начни новые: /загадки", show_alert=True)

    q = RIDDLES[st["idx"]]
    correct = opt == q["answer"]
    if correct:
        st["score"] += 1
    st["idx"] += 1

    if st["idx"] >= len(RIDDLES):
        score = st["score"]
        del _riddles[(chat_id, user_id)]
        if score > 0:
            ok, total = snowflakes.claim_daily(
                chat_id,
                user_id,
                "riddles",
                score,
                cb.from_user.full_name or "",
                cb.from_user.username or "",
            )
            if ok:
                note = f"❄️ +{score} снежинок! Всего: {total}"
            else:
                note = "Снежинки за загадки на сегодня уже получены — но ты молодец!"
        else:
            note = "Правильных ответов нет — попробуй ещё раз!"
        await cb.message.edit_text(
            f"🧩 Загадки окончены! Результат: {score}/{len(RIDDLES)}\n{note}"
        )
        return await cb.answer()

    nq = RIDDLES[st["idx"]]
    await cb.message.edit_text(
        f"{'Верно! ✅' if correct else 'Мимо ❌'} Счёт: {st['score']}\n\n"
        f"Вопрос {st['idx'] + 1}/{len(RIDDLES)}:\n{nq['q']}",
        reply_markup=_riddle_kb(chat_id, user_id, st["idx"]),
    )
    return await cb.answer()


# ---------- Снежки ----------

_snow_cd: dict[int, float] = {}

_SNOW_HIT = [
    "{thrower} метнул снежок в {target} — прямо в цель! ❄️🎯",
    "{thrower} запустил снежок в {target} — попал! ❄️💥",
    "{thrower} слепил отличный снежок и попал в {target}! ❄️⛄",
]
_SNOW_MISS = [
    "{thrower} кинул снежок в {target} — мимо, снежок улетел в сугроб! ❄️😄",
    "{thrower} запустил снежок в {target}, но {target} уклонился! ❄️🌀",
    "{thrower} бросил снежок в {target} — и попал в ёлку! 🎄❄️",
]


@router.message(Command("снежок", "snowball"))
async def cmd_snowball(message: Message):
    if not message.from_user:
        return
    reply = message.reply_to_message
    if not reply or not reply.from_user:
        return await message.reply(
            "Ответь на сообщение участника и напиши «снежок» — кинем снежок! ❄️"
        )
    target = reply.from_user
    if target.is_bot:
        return await message.reply("Бот не участвует в снежном бою 🙂")
    if target.id == message.from_user.id:
        return await message.reply("В себя снежок не кинешь — выбери кого-нибудь другого!")

    now = time.time()
    if now - _snow_cd.get(message.from_user.id, 0) < 3:
        return await message.reply("Снежок ещё лепится... подожди пару секунд ⛄")
    _snow_cd[message.from_user.id] = now

    thrower = message.from_user.full_name or "Кто-то"
    target_name = target.full_name or "сосед"
    if random.random() < 0.5:
        line = random.choice(_SNOW_HIT).format(thrower=thrower, target=target_name)
        got, total = snowflakes.claim_snowball(
            message.chat.id,
            message.from_user.id,
            message.from_user.full_name or "",
            message.from_user.username or "",
        )
        if got:
            tail = f"\n+1 ❄️ (всего: {total})"
        else:
            tail = "\nСегодня снежинки за снежки уже набраны (максимум 5 в день)."
        await message.reply(line + tail)
    else:
        line = random.choice(_SNOW_MISS).format(thrower=thrower, target=target_name)
        await message.reply(line)


# ---------- Снежинки и топ ----------


def _snowflakes_text(chat_id: int, user) -> str:
    mine = snowflakes.points(chat_id, user.id)
    rows = snowflakes.top(chat_id, 10)
    lines = [f"❄️ Твои снежинки: {mine}", ""]
    if rows:
        lines.append("🏆 Топ чата:")
        for i, row in enumerate(rows, start=1):
            who = (
                f"@{row['username']}"
                if row["username"]
                else (row["name"] or str(row["id"]))
            )
            lines.append(f"{i}. {who} — {row['points']} ❄️")
    else:
        lines.append("Пока ни у кого нет снежинок — стань первым! 🎄")
    return "\n".join(lines)


@router.message(Command("снежинки", "snowflakes"))
async def cmd_snowflakes(message: Message):
    if not message.from_user:
        return
    await message.reply(_snowflakes_text(message.chat.id, message.from_user))


# ---------- Кнопки меню ивента ----------


@router.callback_query(F.data.startswith("ny:"))
async def on_ny_cb(cb: CallbackQuery):
    if not cb.from_user or not cb.message:
        return await cb.answer()
    action = cb.data.split(":", 1)[1]
    chat_id = cb.message.chat.id
    user = cb.from_user

    if action == "advent":
        today = date.today()
        if not (today.month == 12 and 1 <= today.day <= 31):
            return await cb.answer("Адвент-календарь работает в декабре 🎄", show_alert=True)
        box = newyear.ADVENT.get(today.day) or random.choice(list(newyear.ADVENT.values()))
        ok, total = snowflakes.claim_daily(
            chat_id, user.id, "advent", 1, user.full_name or "", user.username or ""
        )
        note = (
            f"❄️ +1 снежинка! Всего: {total}"
            if ok
            else "Снежинка за сегодняшнее окошко уже получена."
        )
        await cb.message.answer(f"🎄 Адвент-календарь • {today.day} декабря\n\n{box}\n\n{note}")
        return await cb.answer()

    if action == "wheel":
        prize = random.randint(1, 5)
        ok, total = snowflakes.claim_daily(
            chat_id, user.id, "wheel", prize, user.full_name or "", user.username or ""
        )
        if not ok:
            return await cb.answer(
                "Ты уже крутил колесо сегодня — возвращайся завтра! 🎡",
                show_alert=True,
            )
        await cb.message.answer(
            f"🎡 Колесо фортуны крутится...\n\n{_WHEEL_PRIZES[prize]}\n"
            f"Всего снежинок: {total} ❄️"
        )
        return await cb.answer()

    if action == "letter":
        await cb.message.answer(
            "💌 Напиши письмо Деду Морозу сообщением:\n"
            "/письмо <твоё желание>\n"
            "Например: /письмо хочу много снега и пятёрку по математике"
        )
        return await cb.answer()

    if action == "top":
        await cb.message.answer(_snowflakes_text(chat_id, user))
        return await cb.answer()

    if action == "countdown":
        await cb.message.answer(_countdown_text())
        return await cb.answer()

    if action == "riddles":
        await _send_riddles(cb.message, chat_id, user)
        return await cb.answer()

    return await cb.answer()
