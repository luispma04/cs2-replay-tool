from backend.parser import load_demo
from backend.statistics import calculate_scoreboard, _compute_match_averages
from backend.round_swing import calculate_all_rounds_swing
from backend.rating import calculate_rating, sub_ratings

demo = load_demo('inner-circle-vs-spirit-m2-dust2.dem')
swing_data = calculate_all_rounds_swing(demo)
players = calculate_scoreboard(demo, swing_data)
match_avgs = _compute_match_averages(players)

print(f"{'Player':<20} {'kill':>6} {'dmg':>6} {'surv':>6} {'kast':>6} {'mk':>7} {'swing':>7} | {'rating':>7}")
print('-' * 76)
for p in players:
    sr = sub_ratings(p, match_avgs)
    r = calculate_rating(p, match_avgs)
    surv = 1.0 - p.deaths / p.rounds_played
    line = (
        f"{p.player_name:<20} {sr['kill']:>6.3f} {sr['damage']:>6.3f} {sr['survival']:>6.3f}"
        f" {sr['kast']:>6.3f} {sr['multikill']:>7.3f} {sr['swing']:>7.3f} | {r:>7.3f}"
        f"   (ADR={p.adr:.1f} KAST={p.kast:.0%} surv={surv:.0%} mk={p.multi_kill_rating:.2f})"
    )
    print(line)
