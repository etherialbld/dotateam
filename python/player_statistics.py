from collections import Counter
from itertools import islice

import database


MATCH_LIMIT = 50
AVERAGE_FIELDS = ("gpm", "xpm", "imp")


def summarize(matches):
    """Строки рейтинговых матчей передаются от новых к старым."""
    matches_count = wins = losses = 0
    complete_kda = kills = deaths = assists = 0
    positions = Counter()
    sums = dict.fromkeys(AVERAGE_FIELDS, 0)
    counts = dict.fromkeys(AVERAGE_FIELDS, 0)

    for row in islice(matches, MATCH_LIMIT):
        matches_count += 1
        wins += row.get("is_victory") is True
        losses += row.get("is_victory") is False
        if all(row.get(field) is not None for field in ("kills", "deaths", "assists")):
            complete_kda += 1
            kills += row["kills"]
            deaths += row["deaths"]
            assists += row["assists"]
        for field in AVERAGE_FIELDS:
            value = row.get(field)
            if value is not None:
                sums[field] += value
                counts[field] += 1
        position = row.get("position_id")
        if position is not None:
            positions[position] += 1

    return {
        "matches_count": matches_count,
        "wins": wins,
        "losses": losses,
        "winrate": 100 * wins / (wins + losses) if wins + losses else None,
        "kda": (kills + assists) / max(1, deaths) if complete_kda else None,
        **{f"mean_{field}": sums[field] / counts[field] if counts[field] else None
           for field in AVERAGE_FIELDS},
        "main_position_id": min(positions, key=lambda pos: (-positions[pos], pos)) if positions else None,
    }


def recalculate(connection, account):
    with connection.transaction():
        rows = database.recent_matches(connection, account, MATCH_LIMIT)
        database.save_statistics(connection, account, summarize(rows))
