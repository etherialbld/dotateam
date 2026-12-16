import os


def positive_env(name, default, maximum=None):
    value = int(os.environ.get(name, default))
    if value < 1 or (maximum is not None and value > maximum):
        raise ValueError(f"Недопустимое значение {name}")
    return value


def settings():
    return {
        "database_url": os.environ.get("DOTATEAM_DATABASE_URL", ""),
        "token": os.environ.get("STRATZ_API_TOKEN", "").strip(),
        "rank_interval": positive_env("DOTATEAM_RANK_INTERVAL", 3600),
        "match_interval": positive_env("DOTATEAM_MATCH_INTERVAL", 21600),
        "dictionary_interval": positive_env("DOTATEAM_DICTIONARY_INTERVAL", 86400),
        "recheck": positive_env("DOTATEAM_RECHECK_MATCHES", 10, 50),
    }
