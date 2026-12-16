import logging
from datetime import datetime, timezone

import database
import validation


LOGGER = logging.getLogger(__name__)


def collect_ranks(fetch, take=250):
    ranks = {}
    skip = 0
    previous = 0
    total = None
    while True:
        season = fetch(skip, take)
        count = validation.integer(season["playerCount"], 1)
        if total is not None and total != count:
            raise ValueError("число строк рейтинга изменилось при пагинации")
        total = count
        rows = validation.page(season["players"], take)
        if not rows or skip + len(rows) > total:
            raise ValueError("некорректная страница рейтинга")
        for row in rows:
            rank = validation.integer(row["rank"], maximum=32767)
            account = validation.account_id(row["steamAccountId"])
            if row["divisionId"] != "EUROPE" or rank < previous:
                raise ValueError("неверный дивизион или нарушен порядок рейтинга")
            previous = rank
            if rank <= 500:
                ranks.setdefault(account, rank)
        skip += len(rows)
        if previous > 500 or skip == total:
            if not ranks:
                raise ValueError("рейтинг не содержит игроков с позицией до 500 с открытым профилем")
            return ranks


def compare_ranks(previous, current):
    return {
        "new": current.keys() - previous.keys(),
        "left": previous.keys() - current.keys(),
        "changed": {account: (previous[account], current[account])
                    for account in previous.keys() & current.keys()
                    if previous[account] != current[account]},
    }


def synchronize(connection, fetch):
    ranks = collect_ranks(fetch)
    changes = compare_ranks(database.latest_ranks(connection), ranks)
    database.save_snapshot(connection, ranks, datetime.now(timezone.utc))
    LOGGER.info("рейтинг сохранён. Игроков %d, новых %d, выбывших %d, сменили ранг %d",
                len(ranks), len(changes["new"]), len(changes["left"]), len(changes["changed"]))
    return changes
