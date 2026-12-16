CREATE TABLE IF NOT EXISTS player (
    account_id BIGINT PRIMARY KEY CHECK (account_id BETWEEN 1 AND 4294967295),
    nickname TEXT,
    first_seen_at TIMESTAMPTZ NOT NULL,
    last_seen_at TIMESTAMPTZ NOT NULL CHECK (last_seen_at >= first_seen_at),
    matches_initialized BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE TABLE IF NOT EXISTS leaderboard_snapshot (
    snapshot_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    recorded_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS rank_history (
    snapshot_id BIGINT REFERENCES leaderboard_snapshot,
    account_id BIGINT REFERENCES player,
    rank SMALLINT NOT NULL CHECK (rank BETWEEN 1 AND 500),
    PRIMARY KEY (snapshot_id, account_id)
);

CREATE TABLE IF NOT EXISTS hero (
    hero_id SMALLINT PRIMARY KEY CHECK (hero_id > 0),
    name TEXT,
    display_name TEXT
);

CREATE TABLE IF NOT EXISTS position (
    position_id SMALLINT PRIMARY KEY CHECK (position_id BETWEEN 1 AND 5),
    name TEXT NOT NULL
);

INSERT INTO position VALUES
    (1, 'Carry'), (2, 'Mid'), (3, 'Offlane'), (4, 'Soft Support'), (5, 'Hard Support')
ON CONFLICT DO NOTHING;

CREATE TABLE IF NOT EXISTS game_version (
    version_id SMALLINT PRIMARY KEY CHECK (version_id > 0),
    name TEXT,
    release_date TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS match (
    match_id BIGINT PRIMARY KEY CHECK (match_id > 0),
    version_id SMALLINT REFERENCES game_version,
    start_time TIMESTAMPTZ,
    game_mode TEXT,
    lobby_type TEXT CHECK (lobby_type = 'RANKED'),
    did_radiant_win BOOLEAN
);

CREATE TABLE IF NOT EXISTS player_match (
    account_id BIGINT REFERENCES player,
    match_id BIGINT REFERENCES match,
    hero_id SMALLINT REFERENCES hero,
    position_id SMALLINT REFERENCES position,
    kills SMALLINT CHECK (kills >= 0),
    deaths SMALLINT CHECK (deaths >= 0),
    assists SMALLINT CHECK (assists >= 0),
    gpm SMALLINT CHECK (gpm >= 0),
    xpm SMALLINT CHECK (xpm >= 0),
    is_radiant BOOLEAN,
    is_victory BOOLEAN,
    imp SMALLINT,
    PRIMARY KEY (account_id, match_id)
);

CREATE INDEX IF NOT EXISTS rank_history_account_idx ON rank_history (account_id, snapshot_id);
CREATE INDEX IF NOT EXISTS player_match_match_idx ON player_match (match_id);

CREATE TABLE IF NOT EXISTS player_statistics (
    account_id BIGINT PRIMARY KEY REFERENCES player (account_id),
    matches_count INTEGER NOT NULL CHECK (matches_count BETWEEN 0 AND 50),
    wins INTEGER NOT NULL CHECK (wins BETWEEN 0 AND matches_count),
    losses INTEGER NOT NULL CHECK (losses BETWEEN 0 AND matches_count - wins),
    winrate DOUBLE PRECISION CHECK (winrate BETWEEN 0 AND 100),
    kda DOUBLE PRECISION CHECK (kda BETWEEN 0 AND 3276700),
    mean_gpm DOUBLE PRECISION CHECK (mean_gpm BETWEEN 0 AND 32767),
    mean_xpm DOUBLE PRECISION CHECK (mean_xpm BETWEEN 0 AND 32767),
    mean_imp DOUBLE PRECISION CHECK (mean_imp BETWEEN -32768 AND 32767),
    main_position_id SMALLINT REFERENCES position (position_id),
    updated_at TIMESTAMPTZ NOT NULL,
    CHECK ((winrate IS NULL) = (wins + losses = 0)),
    CHECK (matches_count > 0 OR
           (kda IS NULL AND mean_gpm IS NULL AND mean_xpm IS NULL
            AND mean_imp IS NULL AND main_position_id IS NULL))
);
