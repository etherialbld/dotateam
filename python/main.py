import argparse
import json
import logging
from functools import partial

import config
import database
import dictionaries
import leaderboard
import matches
import scheduler
import stratz_api
from player_statistics import recalculate
from validation import account_id, integer


LOGGER = logging.getLogger("dotateam")


def arguments():
    parser = argparse.ArgumentParser(description="Мониторинг кандидатов Dota 2")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("init-db", "sync-dictionaries", "sync-leaderboard"):
        commands.add_parser(name)
    match_command = commands.add_parser("sync-matches")
    selection = match_command.add_mutually_exclusive_group(required=True)
    selection.add_argument("--account-id", type=account_id)
    selection.add_argument("--limit", type=integer)
    selection.add_argument("--all", action="store_true")
    stats = commands.add_parser("stats")
    stats.add_argument("--account-id", type=account_id, required=True)
    recalculate_command = commands.add_parser("recalculate-stats")
    selection = recalculate_command.add_mutually_exclusive_group(required=True)
    selection.add_argument("--account-id", type=account_id)
    selection.add_argument("--all", action="store_true")
    run = commands.add_parser("run")
    run.add_argument("--all", action="store_true", help="разрешить обновление матчей всех игроков рейтинга")
    return parser.parse_args()


def sync_operation(operation, work):
    LOGGER.info("Начало операции %s", operation)
    try:
        with database.connect(work["database_url"]) as connection:
            with database.operation_lock(connection, operation) as acquired:
                if not acquired:
                    LOGGER.info("Пропуск %s, операция уже выполняется", operation)
                    return 0
                api = work["api"]
                if operation == "dictionaries":
                    heroes, versions = dictionaries.synchronize(connection, api)
                    LOGGER.info("Справочники обновлены. Героев %d, патчей %d", heroes, versions)
                elif operation == "leaderboard":
                    leaderboard.synchronize(connection, partial(stratz_api.rank_page, api))
                else:
                    accounts = work["accounts"]
                    if accounts is None:
                        accounts = list(database.latest_ranks(connection))[:work["limit"]]
                    matches.sync_accounts(connection, accounts,
                                          partial(stratz_api.ranked_matches, api), work["recheck"])
        LOGGER.info("Операция %s завершена", operation)
        return 0
    except Exception as error:
        log_failure(error)
        return 1


def log_failure(error):
    if type(error) is RuntimeError:
        LOGGER.error("%s", error)
    elif type(error).__module__.startswith("psycopg"):
        LOGGER.error("Ошибка PostgreSQL (%s)", type(error).__name__)
    elif isinstance(error, ImportError):
        LOGGER.error("Установите зависимости из requirements.txt (%s)", type(error).__name__)
    else:
        LOGGER.error("Ошибка конфигурации или валидации данных (%s)", type(error).__name__)


def statistics_command(connection, args):
    if args.command == "stats":
        result = database.get_statistics(connection, args.account_id)
        if result is None:
            LOGGER.error("Для аккаунта %d нет сохранённой статистики", args.account_id)
            return 1
        result["updated_at"] = result["updated_at"].isoformat()
        print(json.dumps(result, indent=2))
        return 0

    with database.operation_lock(connection, "matches") as acquired:
        if not acquired:
            LOGGER.error("Идёт синхронизация матчей или пересчёт статистики")
            return 1
        if args.all:
            accounts = database.player_accounts(connection)
        elif database.match_state(connection, args.account_id) is not None:
            accounts = [args.account_id]
        else:
            LOGGER.error("Аккаунт %d не найден", args.account_id)
            return 1
        for account in accounts:
            recalculate(connection, account)
        LOGGER.info("Пересчитана статистика для %d аккаунтов", len(accounts))
    return 0


def main():
    args = arguments()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        work = config.settings()
        if not work["database_url"]:
            LOGGER.error("Не задан DOTATEAM_DATABASE_URL")
            return 1
        if args.command in ("init-db", "stats", "recalculate-stats"):
            with database.connect(work["database_url"]) as connection:
                if args.command == "init-db":
                    database.init_db(connection)
                    LOGGER.info("Схема PostgreSQL инициализирована")
                else:
                    return statistics_command(connection, args)
            return 0
        if not work["token"]:
            LOGGER.error("Задайте STRATZ_API_TOKEN")
            return 1
        work["api"] = partial(stratz_api.request, work["token"], stratz_api.limiter())
        account = getattr(args, "account_id", None)
        work["accounts"] = [account] if account is not None else None
        work["limit"] = getattr(args, "limit", None)
        if args.command != "run":
            return sync_operation(args.command.removeprefix("sync-"), work)
        jobs = [
            (work["dictionary_interval"], partial(sync_operation, "dictionaries", work)),
            (work["rank_interval"], partial(sync_operation, "leaderboard", work)),
        ]
        if args.all:
            jobs.append((work["match_interval"], partial(sync_operation, "matches", work)))
        scheduler.run(jobs)
    except KeyboardInterrupt:
        LOGGER.info("Остановлено пользователем")
        return 130
    except Exception as error:
        log_failure(error)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
