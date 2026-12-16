from contextlib import contextmanager
from pathlib import Path


def connect(url):
    import psycopg
    from psycopg.rows import dict_row

    return psycopg.connect(url, autocommit=True, row_factory=dict_row)


@contextmanager
def operation_lock(connection, operation):
    key = {"dictionaries": 681401, "leaderboard": 681402, "matches": 681403}[operation]
    acquired = connection.execute(
        "SELECT pg_try_advisory_lock(%s) AS acquired", (key,)
    ).fetchone()["acquired"]
    try:
        yield acquired
    finally:
        if acquired:
            connection.execute("SELECT pg_advisory_unlock(%s)", (key,))


def init_db(connection):
    schema = Path(__file__).resolve().parents[1] / "sql" / "schema.sql"
    with connection.transaction():
        connection.execute(schema.read_text(encoding="utf-8"))


def latest_ranks(connection):
    rows = connection.execute("""
        SELECT account_id, rank FROM rank_history
        WHERE snapshot_id = (SELECT max(snapshot_id) FROM leaderboard_snapshot)
        ORDER BY rank, account_id
    """)
    return {row["account_id"]: row["rank"] for row in rows}


def save_snapshot(connection, ranks, recorded_at):
    with connection.transaction(), connection.cursor() as cursor:
        snapshot = cursor.execute(
            "INSERT INTO leaderboard_snapshot (recorded_at) VALUES (%s) RETURNING snapshot_id",
            (recorded_at,),
        ).fetchone()["snapshot_id"]
        cursor.executemany("""
            INSERT INTO player (account_id, first_seen_at, last_seen_at) VALUES (%s, %s, %s)
            ON CONFLICT (account_id) DO UPDATE SET last_seen_at = EXCLUDED.last_seen_at
        """, [(account, recorded_at, recorded_at) for account in ranks])
        cursor.executemany(
            "INSERT INTO rank_history (snapshot_id, account_id, rank) VALUES (%s, %s, %s)",
            [(snapshot, account, rank) for account, rank in ranks.items()],
        )


def save_dictionaries(connection, heroes, versions):
    with connection.transaction(), connection.cursor() as cursor:
        cursor.executemany("""
            INSERT INTO hero VALUES (%s, %s, %s)
            ON CONFLICT (hero_id) DO UPDATE SET name = EXCLUDED.name,
                display_name = EXCLUDED.display_name
        """, heroes)
        cursor.executemany("""
            INSERT INTO game_version VALUES (%s, %s, %s)
            ON CONFLICT (version_id) DO UPDATE SET name = EXCLUDED.name,
                release_date = EXCLUDED.release_date
        """, versions)


def match_state(connection, account):
    return connection.execute("""
        SELECT matches_initialized,
               (SELECT max(match_id) FROM player_match WHERE account_id = %s) AS last_id
        FROM player WHERE account_id = %s
    """, (account, account)).fetchone()


def save_matches(connection, account, nickname, records):
    with connection.transaction(), connection.cursor() as cursor:
        inserted = 0
        for match, stats in records:
            if match[1] is not None:
                cursor.execute("INSERT INTO game_version (version_id) VALUES (%s) ON CONFLICT DO NOTHING", (match[1],))
            if stats[1] is not None:
                cursor.execute("INSERT INTO hero (hero_id) VALUES (%s) ON CONFLICT DO NOTHING", (stats[1],))
            cursor.execute("""
                INSERT INTO match VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT (match_id) DO UPDATE SET
                    version_id = COALESCE(EXCLUDED.version_id, match.version_id),
                    start_time = COALESCE(EXCLUDED.start_time, match.start_time),
                    game_mode = COALESCE(EXCLUDED.game_mode, match.game_mode),
                    lobby_type = COALESCE(EXCLUDED.lobby_type, match.lobby_type),
                    did_radiant_win = COALESCE(EXCLUDED.did_radiant_win, match.did_radiant_win)
            """, match)
            cursor.execute("""
                INSERT INTO player_match VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT DO NOTHING
            """, (account, *stats))
            if cursor.rowcount:
                inserted += 1
            else:
                cursor.execute("""
                    UPDATE player_match SET
                        hero_id = COALESCE(%s, hero_id), position_id = COALESCE(%s, position_id),
                        kills = COALESCE(%s, kills), deaths = COALESCE(%s, deaths),
                        assists = COALESCE(%s, assists), gpm = COALESCE(%s, gpm),
                        xpm = COALESCE(%s, xpm), is_radiant = COALESCE(%s, is_radiant),
                        is_victory = COALESCE(%s, is_victory), imp = COALESCE(%s, imp)
                    WHERE account_id = %s AND match_id = %s
                """, (*stats[1:], account, stats[0]))
        cursor.execute("""
            UPDATE player SET matches_initialized = TRUE, nickname = COALESCE(%s, nickname)
            WHERE account_id = %s
        """, (nickname, account))
    return inserted


def recent_matches(connection, account, limit):
    return connection.execute("""
        SELECT pm.* FROM player_match pm JOIN match m USING (match_id)
        WHERE account_id = %s
        ORDER BY m.start_time DESC NULLS LAST, match_id DESC LIMIT %s
    """, (account, limit)).fetchall()


def player_accounts(connection):
    rows = connection.execute("SELECT account_id FROM player ORDER BY account_id")
    return [row["account_id"] for row in rows]


def save_statistics(connection, account, statistics):
    connection.execute("""
        INSERT INTO player_statistics (
            account_id, matches_count, wins, losses, winrate, kda,
            mean_gpm, mean_xpm, mean_imp, main_position_id, updated_at
        ) VALUES (
            %(account_id)s, %(matches_count)s, %(wins)s, %(losses)s, %(winrate)s, %(kda)s,
            %(mean_gpm)s, %(mean_xpm)s, %(mean_imp)s, %(main_position_id)s, clock_timestamp()
        )
        ON CONFLICT (account_id) DO UPDATE SET
            matches_count = EXCLUDED.matches_count, wins = EXCLUDED.wins,
            losses = EXCLUDED.losses, winrate = EXCLUDED.winrate, kda = EXCLUDED.kda,
            mean_gpm = EXCLUDED.mean_gpm, mean_xpm = EXCLUDED.mean_xpm,
            mean_imp = EXCLUDED.mean_imp, main_position_id = EXCLUDED.main_position_id,
            updated_at = EXCLUDED.updated_at
    """, {**statistics, "account_id": account})


def get_statistics(connection, account):
    return connection.execute(
        "SELECT * FROM player_statistics WHERE account_id = %s", (account,)
    ).fetchone()
