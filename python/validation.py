from datetime import datetime, timezone


def integer(value, minimum=1, maximum=2**63 - 1):
    if isinstance(value, str) and value.isascii() and value.isdecimal():
        value = int(value)
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError("Целое число вне допустимого диапазона")
    return value


def account_id(value):
    return integer(value, maximum=2**32 - 1)


def optional_integer(value, minimum=0, maximum=32767):
    return None if value is None else integer(value, minimum, maximum)


def optional_text(value):
    if value is not None and not isinstance(value, str):
        raise ValueError("Ожидалась строка или null")
    return value


def optional_bool(value):
    if value is not None and type(value) is not bool:
        raise ValueError("Ожидалось логическое значение или null")
    return value


def timestamp(value):
    if value is None:
        return None
    return datetime.fromtimestamp(integer(value, 0, 253402300799), timezone.utc)


def page(value, maximum=None):
    if not isinstance(value, list) or (maximum is not None and len(value) > maximum):
        raise ValueError("Некорректный список в ответе STRATZ")
    if any(not isinstance(row, dict) for row in value):
        raise ValueError("Некорректный элемент списка STRATZ")
    return value
