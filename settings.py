"""Настройки чата: журнал действий, правила и прочее."""

from __future__ import annotations

import storage

_FILE = "settings.json"


def _all() -> dict:
    return storage.load(_FILE, {})


def get(section: str, chat_id: int, default=None):
    return _all().get(section, {}).get(str(chat_id), default)


def set_value(section: str, chat_id: int, value) -> None:
    data = _all()
    data.setdefault(section, {})[str(chat_id)] = value
    storage.save(_FILE, data)


def unset(section: str, chat_id: int) -> None:
    data = _all()
    bucket = data.get(section, {})
    bucket.pop(str(chat_id), None)
    data[section] = bucket
    storage.save(_FILE, data)


def log_chat(chat_id: int):
    return get("logs", chat_id)


def set_log_chat(chat_id: int, target) -> None:
    set_value("logs", chat_id, target)


def rules(chat_id: int) -> str | None:
    return get("rules", chat_id)


def set_rules(chat_id: int, text: str) -> None:
    set_value("rules", chat_id, text)


def adban_enabled(chat_id: int) -> bool:
    return bool(get("adban", chat_id, False))


def set_adban(chat_id: int, enabled: bool) -> None:
    set_value("adban", chat_id, bool(enabled))


# ---------- Фильтр слов ----------

_WORD_ACTIONS = ("delete", "warn", "mute", "ban")


def wordfilter(chat_id: int) -> dict:
    """Словарь фильтра: {'words': [...], 'action': 'delete|warn|mute|ban'}."""
    data = get("wordfilter", chat_id)
    if not isinstance(data, dict):
        data = {}
    words = data.get("words")
    if not isinstance(words, list):
        words = []
    action = data.get("action", "delete")
    if action not in _WORD_ACTIONS:
        action = "delete"
    return {"words": [str(w).lower() for w in words if str(w).strip()], "action": action}


def wordfilter_add_words(chat_id: int, words: list[str]) -> list[str]:
    """Добавляет слова в список. Возвращает фактически добавленные (новые)."""
    cur = wordfilter(chat_id)
    existing = set(cur["words"])
    new = []
    for w in words:
        w = str(w).strip().lower()
        if w and w not in existing:
            existing.add(w)
            new.append(w)
    cur["words"] = sorted(existing)
    set_value("wordfilter", chat_id, cur)
    return new


def wordfilter_remove_word(chat_id: int, word: str) -> bool:
    """Удаляет слово из списка. Возвращает True, если слово было."""
    cur = wordfilter(chat_id)
    w = str(word).strip().lower()
    if w not in cur["words"]:
        return False
    cur["words"].remove(w)
    set_value("wordfilter", chat_id, cur)
    return True


def wordfilter_set_action(chat_id: int, action: str) -> bool:
    """Устанавливает действие фильтра. Возвращает True, если действие валидно."""
    action = str(action).strip().lower()
    if action not in _WORD_ACTIONS:
        return False
    cur = wordfilter(chat_id)
    cur["action"] = action
    set_value("wordfilter", chat_id, cur)
    return True


# ---------- Кастомные команды ----------

def custom_commands(chat_id: int) -> dict:
    """Кастомные команды чата: {имя (lower): 'ответ'}."""
    data = get("custom", chat_id)
    if not isinstance(data, dict):
        return {}
    return {str(k).lower(): str(v) for k, v in data.items() if str(k).strip()}


def custom_commands_format(chat_id: int) -> dict:
    """Кастомные команды с регистром как задал админ (для вывода)."""
    data = get("custom", chat_id)
    if not isinstance(data, dict):
        return {}
    return {str(k): str(v) for k, v in data.items() if str(k).strip()}


def custom_command_set(chat_id: int, name: str, text: str) -> str:
    """Создаёт/обновляет кастомную команду. Возвращает имя в нижнем регистре."""
    name = str(name).strip().lower().lstrip("/!").replace(" ", "_")
    if not name:
        return ""
    data = get("custom", chat_id)
    if not isinstance(data, dict):
        data = {}
    data[name] = str(text).strip()
    set_value("custom", chat_id, data)
    return name


def custom_command_del(chat_id: int, name: str) -> bool:
    """Удаляет кастомную команду. Возвращает True, если была."""
    name = str(name).strip().lower().lstrip("/!")
    data = get("custom", chat_id)
    if not isinstance(data, dict):
        return False
    if name not in data:
        return False
    del data[name]
    set_value("custom", chat_id, data)
    return True