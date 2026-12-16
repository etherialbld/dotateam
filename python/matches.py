import logging

import database
from player_statistics import recalculate
import validation as v


LOGGER = logging.getLogger(__name__)
PAGE_SIZE = 50
POSITIONS = {f"POSITION_{number}": number for number in range(1, 6)}


def normalize_page(player, account, take, after=None):
    if not isinstance(player, dict) or v.account_id(player["steamAccountId"]) != account:
        raise ValueError("Ответ не содержит запрошенного игрока")
    profile = player.get("steamAccount")
    nickname = v.optional_text(profile.get("name")) if profile is not None else None
    rows = v.page(player["matches"], take)
    records = {}
    previous = after
    for row in rows:
        match_id = v.integer(row["id"])
        if after is not None and (match_id <= after or match_id < previous):
            raise ValueError("Нарушен порядок страницы после курсора")
        previous = match_id
        lobby = v.optional_text(row["lobbyType"])
        if lobby not in (None, "RANKED"):
            raise ValueError("Получен матч с неожиданным типом лобби")
        participants = v.page(row["players"])
        if len(participants) != 1 or v.account_id(participants[0]["steamAccountId"]) != account:
            raise ValueError("Нет однозначной статистики запрошенного игрока")
        stats = participants[0]
        match = (match_id, v.optional_integer(row["gameVersionId"], 1),
                 v.timestamp(row["startDateTime"]), v.optional_text(row["gameMode"]),
                 lobby, v.optional_bool(row["didRadiantWin"]))
        personal = (
            match_id, v.optional_integer(stats["heroId"], 1), POSITIONS.get(stats["position"]),
            v.optional_integer(stats["kills"]), v.optional_integer(stats["deaths"]),
            v.optional_integer(stats["assists"]), v.optional_integer(stats["goldPerMinute"]),
            v.optional_integer(stats["experiencePerMinute"]), v.optional_bool(stats["isRadiant"]),
            v.optional_bool(stats["isVictory"]), v.optional_integer(stats["imp"], -32768),
        )
        records.setdefault(match_id, (match, personal))
    return nickname, list(records.values()), len(rows) - len(records)


def synchronize(account, state, fetch, save, recheck):
    last_id = state["last_id"]
    inserted = duplicates = 0

    def process(take, after=None, ceiling=None):
        nickname, records, repeated = normalize_page(fetch(account, take, after), account, take, after)
        if ceiling is not None:
            records = [record for record in records if record[0][0] <= ceiling]
        added = save(account, nickname, records)
        return records, added, repeated + len(records) - added

    if not state["matches_initialized"] or last_id is None:
        _, inserted, duplicates = process(PAGE_SIZE)
    else:
        while True:
            records, added, repeated = process(PAGE_SIZE, last_id)
            inserted += added
            duplicates += repeated
            if not records:
                break
            last_id = records[-1][0][0]
        _, added, repeated = process(recheck, ceiling=last_id)
        inserted += added
        duplicates += repeated

    LOGGER.info("Аккаунт %d, новых матчей %d, повторов %d", account, inserted, duplicates)
    return inserted, duplicates


def sync_accounts(connection, accounts, fetch, recheck):
    totals = [0, 0]
    for account in accounts:
        state = database.match_state(connection, account)
        if state is None:
            raise ValueError("Аккаунт отсутствует в базе. Сначала обновите рейтинг")
        added, repeated = synchronize(
            account, state, fetch,
            lambda account, nickname, records: database.save_matches(connection, account, nickname, records),
            recheck,
        )
        recalculate(connection, account)
        totals[0] += added
        totals[1] += repeated
    LOGGER.info("Обработано игроков %d, новых матчей %d, повторов %d", len(accounts), *totals)
