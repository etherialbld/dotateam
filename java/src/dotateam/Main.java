package dotateam;

import java.sql.DriverManager;
import java.sql.SQLException;
import java.time.LocalDate;
import java.time.format.DateTimeParseException;
import java.util.HashMap;
import java.util.Locale;
import java.util.Map;
import java.util.Properties;
import java.util.Set;
import java.util.StringJoiner;

import dotateam.Analytics.CandidateFilter;
import dotateam.Analytics.Sort;

public final class Main {
    private static final String USAGE = """
            rank-history --account-id ID [--from YYYY-MM-DD] [--to YYYY-MM-DD]
            hero-performance --account-id ID [--min-matches N]
            candidates [--position 1..5] [--min-matches 0..50] [--min-winrate 0..100]
                       [--max-rank N] [--min-kda N] [--min-imp N]
                       [--sort rank|winrate|kda|gpm|xpm|imp] [--limit N]
            """;

    public static void main(String[] args) {
        try {
            run(args);
        } catch (IllegalArgumentException error) {
            System.err.println(error.getMessage());
            System.err.print(USAGE);
            System.exit(2);
        } catch (SQLException error) {
            System.err.println("Ошибка PostgreSQL/JDBC (SQLSTATE " + error.getSQLState() + ")");
            System.exit(1);
        }
    }

    private static void run(String[] args) throws SQLException {
        if (args.length == 0 || args.length == 1 && args[0].equals("--help")) {
            System.out.print(USAGE);
            return;
        }

        String command = args[0];
        Set<String> allowed = switch (command) {
            case "rank-history" -> Set.of("--account-id", "--from", "--to");
            case "hero-performance" -> Set.of("--account-id", "--min-matches");
            case "candidates" -> Set.of("--position", "--min-matches", "--min-winrate",
                    "--max-rank", "--min-kda", "--min-imp", "--sort", "--limit");
            default -> throw new IllegalArgumentException("Неизвестная команда");
        };
        Map<String, String> options = options(args, allowed);
        CandidateFilter filter = command.equals("candidates") ? candidateFilter(options) : null;
        long accountId = filter == null ? integer(options.get("--account-id"), "--account-id", 1, 4294967295L) : 0;
        LocalDate from = date(options.get("--from"), "--from");
        LocalDate to = date(options.get("--to"), "--to");
        if (from != null && to != null && from.isAfter(to)) {
            throw new IllegalArgumentException("Дата --from должна быть не позже --to");
        }
        int minHeroMatches = command.equals("hero-performance")
                ? (int) integer(options.getOrDefault("--min-matches", "1"), "--min-matches", 1, Integer.MAX_VALUE)
                : 1;

        String url = System.getenv("DOTATEAM_JDBC_URL");
        if (url == null || !url.startsWith("jdbc:postgresql:")) {
            throw new IllegalArgumentException("Задайте DOTATEAM_JDBC_URL для PostgreSQL");
        }
        var credentials = new Properties();
        credentials.setProperty("readOnly", "true");
        for (String key : Set.of("user", "password")) {
            String value = System.getenv("DOTATEAM_DB_" + key.toUpperCase(Locale.ROOT));
            if (value != null) credentials.setProperty(key, value);
        }

        try (var connection = DriverManager.getConnection(url, credentials)) {
            connection.setReadOnly(true);
            var repository = new PostgresRepository(connection);
            var analytics = new Analytics();
            if (filter != null) {
                var candidates = analytics.candidates(repository.currentCandidates(), filter);
                if (candidates.isEmpty()) {
                    System.out.println("Подходящие кандидаты не найдены");
                    return;
                }
                row("account_id", "nickname", "rank", "matches", "wins", "losses", "winrate", "kda",
                        "mean_gpm", "mean_xpm", "mean_imp", "position", "updated_at");
                for (var candidate : candidates) {
                    var stats = candidate.stats();
                    row(candidate.accountId(), candidate.nickname(), candidate.rank(), stats.matches(), stats.wins(),
                            stats.losses(), stats.winrate(), stats.kda(), stats.gpm(), stats.xpm(), stats.imp(),
                            stats.position(), stats.updatedAt());
                }
                return;
            }
            if (!repository.playerExists(accountId)) throw new IllegalArgumentException("Игрок не найден");
            if (command.equals("rank-history")) {
                var report = analytics.rankHistory(repository.snapshots(accountId), from, to);
                row("recorded_at", "rank", "status", "improvement");
                for (var change : report.changes()) {
                    row(change.snapshot().time(), change.snapshot().rank(), change.status(), change.improvement());
                }
                var summary = report.summary();
                System.out.println();
                row("known_ranks", "first_rank", "last_rank", "best_rank", "worst_rank", "average_rank", "delta", "trend");
                row(summary.knownRanks(), summary.firstRank(), summary.lastRank(), summary.bestRank(),
                        summary.worstRank(), summary.averageRank(), summary.delta(), summary.trend());
            } else {
                row("hero_id", "hero", "matches", "wins", "losses", "winrate", "mean_imp");
                for (var hero : analytics.heroResults(repository.recentHeroMatches(accountId), minHeroMatches)) {
                    row(hero.heroId(), hero.name(), hero.matches(), hero.wins(), hero.losses(), hero.winrate(), hero.meanImp());
                }
            }
        }
    }

    private static Map<String, String> options(String[] args, Set<String> allowed) {
        var result = new HashMap<String, String>();
        for (int i = 1; i < args.length; i += 2) {
            if (!allowed.contains(args[i]) || i + 1 == args.length
                    || result.putIfAbsent(args[i], args[i + 1]) != null) {
                throw new IllegalArgumentException("Некорректный набор параметров");
            }
        }
        return result;
    }

    private static CandidateFilter candidateFilter(Map<String, String> options) {
        Integer position = options.containsKey("--position")
                ? (int) integer(options.get("--position"), "--position", 1, 5) : null;
        int minMatches = (int) integer(options.getOrDefault("--min-matches", "1"), "--min-matches", 0, 50);
        int limit = (int) integer(options.getOrDefault("--limit", "20"), "--limit", 1, Integer.MAX_VALUE);
        Integer maxRank = options.containsKey("--max-rank")
                ? (int) integer(options.get("--max-rank"), "--max-rank", 1, Integer.MAX_VALUE) : null;
        Sort sort;
        try {
            sort = Sort.valueOf(options.getOrDefault("--sort", "rank").toUpperCase(Locale.ROOT));
        } catch (IllegalArgumentException error) {
            throw new IllegalArgumentException("Некорректное значение --sort");
        }
        return new CandidateFilter(position, maxRank, minMatches,
                decimal(options, "--min-winrate", 0, 100),
                decimal(options, "--min-kda", 0, Double.MAX_VALUE),
                decimal(options, "--min-imp", -Double.MAX_VALUE, Double.MAX_VALUE), sort, limit);
    }

    private static Double decimal(Map<String, String> options, String name, double minimum, double maximum) {
        if (!options.containsKey(name)) return null;
        try {
            double number = Double.parseDouble(options.get(name));
            if (number >= minimum && number <= maximum) return number;
        } catch (NumberFormatException ignored) {
        }
        throw new IllegalArgumentException("Некорректное значение " + name);
    }

    private static LocalDate date(String value, String name) {
        if (value == null) return null;
        try {
            if (value.matches("[0-9]{4}-[0-9]{2}-[0-9]{2}")) return LocalDate.parse(value);
        } catch (DateTimeParseException ignored) {
        }
        throw new IllegalArgumentException("Некорректная дата " + name + " (ожидается YYYY-MM-DD)");
    }

    private static long integer(String value, String name, long minimum, long maximum) {
        try {
            long number = Long.parseLong(value);
            if (number >= minimum && number <= maximum) return number;
        } catch (NumberFormatException ignored) {
            // Diagnostics below are shared with out-of-range values.
        }
        throw new IllegalArgumentException("Некорректное значение " + name);
    }

    private static void row(Object... columns) {
        var line = new StringJoiner("\t");
        for (Object value : columns) {
            line.add(value == null ? "" : value.toString()
                    .replace('\t', ' ').replace('\r', ' ').replace('\n', ' '));
        }
        System.out.println(line);
    }
}
