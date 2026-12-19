"""Снежинки ❄️ — очки Новогоднего ивента (хранятся per-chat)."""

from __future__ import annotations

from datetime import date

import storage

_FILE = "newyear_points.json"

# Максимум снежинок за попадания снежками в день
SNOWBALL_DAILY_LIMIT = 5


def _load() -> dict:
    return storage.load(_FILE, {})


def _save(data: dict) -> None:
    storage.save(_FILE, data)


def _chat(data: dict, chat_id: int) -> dict:
    return data.setdefault(str(chat_id), {})


def _rec(chat: dict, user_id: int) -> dict:
    return chat.setdefault(
        str(user_id), {"points": 0, "name": "", "username": ""}
    )


def _today() -> str:
    return date.today().isoformat()


def _points(rec: dict) -> int:
    try:
        return int(rec.get("points", 0))
    except (TypeError, ValueError):
        return 0


def _touch(rec: dict, name: str = "", username: str = "") -> None:
    if name:
        rec["name"] = name
    if username:
        rec["username"] = username


def points(chat_id: int, user_id: int) -> int:
    rec = _chat(_load(), chat_id).get(str(user_id)) or {}
    if not isinstance(rec, dict):
        return 0
    return _points(rec)


def award(
    chat_id: int,
    user_id: int,
    amount: int,
    name: str = "",
    username: str = "",
) -> int:
    """Начисляет снежинки безусловно. Возвращает новый счёт."""
    data = _load()
    chat = _chat(data, chat_id)
    rec = _rec(chat, user_id)
    rec["points"] = _points(rec) + int(amount)
    _touch(rec, name, username)
    _save(data)
    return rec["points"]


def claim_daily(
    chat_id: int,
    user_id: int,
    field: str,
    amount: int,
    name: str = "",
    username: str = "",
) -> tuple[bool, int]:
    """Начисляет снежинки один раз в день за активность `field`.

    Возвращает (начислено ли, всего снежинок).
    """
    data = _load()
    chat = _chat(data, chat_id)
    rec = _rec(chat, user_id)
    cur = _points(rec)
    if rec.get(field) == _today():
        return False, cur
    rec[field] = _today()
    rec["points"] = cur + int(amount)
    _touch(rec, name, username)
    _save(data)
    return True, rec["points"]


def claim_snowball(
    chat_id: int,
    user_id: int,
    name: str = "",
    username: str = "",
) -> tuple[int, int]:
    """+1 снежинка за попадание снежком (не больше 5 в день).

    Возвращает (начислено, всего снежинок).
    """
    data = _load()
    chat = _chat(data, chat_id)
    rec = _rec(chat, user_id)
    cur = _points(rec)
    today = _today()
    if rec.get("snow_day") != today:
        rec["snow_day"] = today
        rec["snow_cnt"] = 0
    try:
        cnt = int(rec.get("snow_cnt", 0))
    except (TypeError, ValueError):
        cnt = 0
    if cnt >= SNOWBALL_DAILY_LIMIT:
        return 0, cur
    rec["snow_cnt"] = cnt + 1
    rec["points"] = cur + 1
    _touch(rec, name, username)
    _save(data)
    return 1, rec["points"]


def top(chat_id: int, limit: int = 10) -> list[dict]:
    chat = _chat(_load(), chat_id)
    rows: list[dict] = []
    for uid, rec in chat.items():
        if not isinstance(rec, dict):
            continue
        val = _points(rec)
        if val <= 0:
            continue
        rows.append(
            {
                "id": uid,
                "points": val,
                "name": rec.get("name") or "",
                "username": rec.get("username") or "",
            }
        )
    rows.sort(key=lambda r: (-r["points"], r["name"].lower()))
    return rows[:limit]
