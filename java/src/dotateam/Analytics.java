package dotateam;

import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.time.ZoneOffset;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.HashMap;
import java.util.List;
import java.util.function.Function;

final class Analytics {
    record Snapshot(OffsetDateTime time, Integer rank) {}
    record RankChange(Snapshot snapshot, String status, Integer improvement) {}
    record RankReport(List<RankChange> changes, RankSummary summary) {}
    record HeroMatch(int heroId, String name, Boolean victory, Integer imp) {}
    record HeroResult(int heroId, String name, int matches, int wins, int losses, Double winrate, double meanImp) {}
    record Statistics(int matches, int wins, int losses, Double winrate, Double kda,
                      Double gpm, Double xpm, Double imp, Integer position, OffsetDateTime updatedAt) {}
    record Candidate(long accountId, String nickname, int rank, Statistics stats) {}

    enum Sort {
        RANK, WINRATE, KDA, GPM, XPM, IMP;

        Comparator<Candidate> comparator() {
            if (this == RANK) return Comparator.comparingInt(Candidate::rank);
            Function<Candidate, Double> metric = candidate -> switch (this) {
                case WINRATE -> candidate.stats().winrate();
                case KDA -> candidate.stats().kda();
                case GPM -> candidate.stats().gpm();
                case XPM -> candidate.stats().xpm();
                case IMP -> candidate.stats().imp();
                case RANK -> throw new IllegalStateException();
            };
            return Comparator.comparing(metric, Comparator.nullsLast(Comparator.reverseOrder()))
                    .thenComparingInt(Candidate::rank);
        }
    }

    record CandidateFilter(Integer position, Integer maxRank, int minMatches, Double minWinrate,
                           Double minKda, Double minImp, Sort sort, int limit) {
        boolean accepts(Candidate candidate) {
            Statistics stats = candidate.stats();
            return stats.matches() >= minMatches
                    && (position == null || position.equals(stats.position()))
                    && (maxRank == null || candidate.rank() <= maxRank)
                    && meetsMinimum(stats.winrate(), minWinrate)
                    && meetsMinimum(stats.kda(), minKda)
                    && meetsMinimum(stats.imp(), minImp);
        }

        private static boolean meetsMinimum(Double value, Double minimum) {
            return minimum == null || value != null && value >= minimum;
        }
    }

    RankReport rankHistory(List<Snapshot> snapshots, LocalDate from, LocalDate to) {
        if (from != null && to != null && from.isAfter(to)) {
            throw new IllegalArgumentException("Дата --from должна быть не позже --to");
        }
        var series = new ArrayList<RankChange>();
        Integer previous = null;
        Integer first = null, last = null, best = null, worst = null;
        int known = 0;
        long sum = 0;
        for (Snapshot snapshot : snapshots) {
            Integer rank = snapshot.rank();
            LocalDate utcDate = snapshot.time().withOffsetSameInstant(ZoneOffset.UTC).toLocalDate();
            if (from != null && utcDate.isBefore(from)) {
                previous = rank;
                continue;
            }
            if (to != null && utcDate.isAfter(to)) break;
            String status;
            Integer improvement = null;
            if (rank == null) {
                status = previous == null ? "outside" : "left";
            } else if (previous == null) {
                status = "entered";
            } else {
                status = "ranked";
                improvement = previous - rank;
            }
            series.add(new RankChange(snapshot, status, improvement));
            previous = rank;
            if (rank != null) {
                if (known == 0) first = best = worst = rank;
                best = Math.min(best, rank);
                worst = Math.max(worst, rank);
                last = rank;
                known++;
                sum += rank;
            }
        }
        Integer delta = known == 0 ? null : first - last;
        RankTrend trend = known < 2 ? RankTrend.INSUFFICIENT_DATA
                : switch (Integer.signum(delta)) {
                    case 1 -> RankTrend.IMPROVED;
                    case -1 -> RankTrend.DECLINED;
                    default -> RankTrend.UNCHANGED;
                };
        return new RankReport(List.copyOf(series), new RankSummary(
                known, first, last, best, worst, known == 0 ? null : (double) sum / known, delta, trend));
    }

    List<HeroResult> heroResults(List<HeroMatch> recentMatches, int minMatches) {
        var heroes = new HashMap<Integer, HeroTotals>();
        for (HeroMatch match : recentMatches) {
            heroes.computeIfAbsent(match.heroId(), id -> new HeroTotals(id, match.name())).add(match);
        }
        return heroes.values().stream().filter(hero -> hero.matches >= minMatches && hero.knownImp > 0)
                .map(HeroTotals::result)
                .sorted(Comparator.comparingDouble(HeroResult::meanImp).reversed()
                        .thenComparing(Comparator.comparingInt(HeroResult::matches).reversed())
                        .thenComparingInt(HeroResult::heroId))
                .toList();
    }

    List<Candidate> candidates(List<Candidate> players, CandidateFilter filter) {
        return players.stream().filter(filter::accepts)
                .sorted(filter.sort().comparator().thenComparingLong(Candidate::accountId))
                .limit(filter.limit()).toList();
    }

    private static final class HeroTotals {
        final int id;
        final String name;
        int matches;
        int wins;
        int losses;
        int knownImp;
        long totalImp;

        HeroTotals(int id, String name) {
            this.id = id;
            this.name = name;
        }

        void add(HeroMatch match) {
            matches++;
            if (Boolean.TRUE.equals(match.victory())) wins++;
            if (Boolean.FALSE.equals(match.victory())) losses++;
            if (match.imp() != null) {
                knownImp++;
                totalImp += match.imp();
            }
        }

        HeroResult result() {
            int knownResults = wins + losses;
            return new HeroResult(id, name, matches, wins, losses,
                    knownResults == 0 ? null : wins * 100.0 / knownResults, (double) totalImp / knownImp);
        }
    }
}
