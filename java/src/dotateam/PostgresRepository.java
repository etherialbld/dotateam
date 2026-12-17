package dotateam;

import java.sql.Connection;
import java.sql.SQLException;
import java.time.OffsetDateTime;
import java.util.ArrayList;
import java.util.List;

import dotateam.Analytics.Candidate;
import dotateam.Analytics.HeroMatch;
import dotateam.Analytics.Snapshot;
import dotateam.Analytics.Statistics;

final class PostgresRepository {
    private final Connection connection;

    PostgresRepository(Connection connection) {
        this.connection = connection;
    }

    boolean playerExists(long accountId) throws SQLException {
        try (var query = connection.prepareStatement("SELECT 1 FROM player WHERE account_id = ?")) {
            query.setLong(1, accountId);
            try (var rows = query.executeQuery()) {
                return rows.next();
            }
        }
    }

    List<Snapshot> snapshots(long accountId) throws SQLException {
        var snapshots = new ArrayList<Snapshot>();
        try (var query = connection.prepareStatement("""
                SELECT s.recorded_at, r.rank
                FROM leaderboard_snapshot s
                LEFT JOIN rank_history r ON r.snapshot_id = s.snapshot_id AND r.account_id = ?
                ORDER BY s.recorded_at, s.snapshot_id
                """)) {
            query.setLong(1, accountId);
            try (var rows = query.executeQuery()) {
                while (rows.next()) {
                    snapshots.add(new Snapshot(rows.getObject("recorded_at", OffsetDateTime.class),
                            rows.getObject("rank", Integer.class)));
                }
            }
        }
        return snapshots;
    }

    List<HeroMatch> recentHeroMatches(long accountId) throws SQLException {
        var matches = new ArrayList<HeroMatch>();
        try (var query = connection.prepareStatement("""
                WITH recent AS (
                    SELECT pm.hero_id, pm.is_victory, pm.imp
                    FROM player_match pm JOIN match m USING (match_id)
                    WHERE pm.account_id = ?
                    ORDER BY m.start_time DESC NULLS LAST, pm.match_id DESC
                    LIMIT 50
                )
                SELECT recent.hero_id, COALESCE(h.display_name, h.name) AS hero_name, recent.is_victory, recent.imp
                FROM recent JOIN hero h USING (hero_id)
                """)) {
            query.setLong(1, accountId);
            try (var rows = query.executeQuery()) {
                while (rows.next()) {
                    matches.add(new HeroMatch(rows.getInt("hero_id"), rows.getString("hero_name"),
                            rows.getObject("is_victory", Boolean.class), rows.getObject("imp", Integer.class)));
                }
            }
        }
        return matches;
    }

    List<Candidate> currentCandidates() throws SQLException {
        var candidates = new ArrayList<Candidate>();
        try (var query = connection.prepareStatement("""
                SELECT r.account_id, p.nickname, r.rank, s.matches_count, s.wins, s.losses,
                       s.winrate, s.kda, s.mean_gpm, s.mean_xpm, s.mean_imp,
                       s.main_position_id, s.updated_at
                FROM rank_history r JOIN player p USING (account_id)
                JOIN player_statistics s USING (account_id)
                WHERE r.snapshot_id = (SELECT max(snapshot_id) FROM leaderboard_snapshot)
                """); var rows = query.executeQuery()) {
            while (rows.next()) {
                var stats = new Statistics(rows.getInt("matches_count"), rows.getInt("wins"), rows.getInt("losses"),
                        rows.getObject("winrate", Double.class), rows.getObject("kda", Double.class),
                        rows.getObject("mean_gpm", Double.class), rows.getObject("mean_xpm", Double.class),
                        rows.getObject("mean_imp", Double.class), rows.getObject("main_position_id", Integer.class),
                        rows.getObject("updated_at", OffsetDateTime.class));
                candidates.add(new Candidate(rows.getLong("account_id"), rows.getString("nickname"),
                        rows.getInt("rank"), stats));
            }
        }
        return candidates;
    }
}
