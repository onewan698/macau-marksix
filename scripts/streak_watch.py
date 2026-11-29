# -*- coding: utf-8 -*-
"""streak_watch.py — 连黑观察哨
计算「日干五行相生(10号)」当前连续未中次数, 并在达到进场条件时给出信号。
规则: 连黑 8 期 → 下一期(第 9 期)进场, 首注第 9 档 100 元, 第 12 档止损
用法: python streak_watch.py
"""
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, r"D:\澳门六合彩\scripts")
from picks import STRATS  # noqa: E402
from ladder_plan import LADDER  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
ENTRY_STREAK = 8          # 连黑达到 8 期 → 下一期进场
STOP_LEVEL = 12           # 第 12 档止损
STRATEGY = "日干五行相生"

draws = sorted(json.loads((ROOT / "data/draws_raw.json").read_text(encoding="utf-8")),
               key=lambda d: d["openTime"])
strat = STRATS[STRATEGY][1]

# 只算最后 80 期足够（连黑不会超过 30 期）
start = max(30, len(draws) - 80)
streak, last_win, hit_dates = 0, None, []
for i in range(start, len(draws)):
    d = datetime.strptime(draws[i]["openTime"][:10], "%Y-%m-%d").date()
    hit = draws[i]["special"] in strat(draws[:i], d)
    if hit:
        streak, last_win = 0, str(d)
    else:
        streak += 1

last_date = datetime.strptime(draws[-1]["openTime"][:10], "%Y-%m-%d").date()
next_date = last_date + timedelta(days=1)
hist = [d for d in draws if d["openTime"][:10] < str(next_date)]
next_picks = sorted(int(x) for x in strat(hist, next_date))

status = {
    "updated": draws[-1]["openTime"][:10],
    "strategy": STRATEGY,
    "streak": streak,
    "last_win": last_win,
    "entry_after": ENTRY_STREAK,
    "signal": streak >= ENTRY_STREAK - 0,       # 连黑 ≥8 → 下一期进场
    "next_date": str(next_date),
    "next_picks": next_picks,
    "next_stake_if_entry": LADDER[min(ENTRY_STREAK + 1, len(LADDER)) - 1],
    "stop_level": STOP_LEVEL,
    "stop_stake": LADDER[min(STOP_LEVEL, len(LADDER)) - 1],
}
(ROOT / "data/streak_status.json").write_text(
    json.dumps(status, ensure_ascii=False, indent=1), encoding="utf-8")

print("日干五行相生 · 连黑 %d 期（上次中奖 %s）" % (streak, last_win or "-"))
if streak >= ENTRY_STREAK:
    print("🚨 进场信号：连黑已达 %d 期 → 下一期(%s)可进场" % (streak, next_date))
    print("   首注：第 %d 档 %d 元；止损：第 %d 档 %d 元" % (
        ENTRY_STREAK + 1, status["next_stake_if_entry"], STOP_LEVEL, status["stop_stake"]))
else:
    print("距离进场信号还差 %d 期（连黑 %d/%d）" % (ENTRY_STREAK - streak, streak, ENTRY_STREAK))
print("下一期(%s)号码: %s" % (next_date, " ".join("%02d" % x for x in next_picks)))
