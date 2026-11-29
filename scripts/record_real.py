# -*- coding: utf-8 -*-
"""
实票记分员（阶梯方案版）
每天开奖后（21:32+）先跑 fetch_draws.py，再跑本脚本：
  python record_real.py            # 结算 pending 票 + 自动补下一期（按档位算注额）
  python record_real.py --status   # 只看战绩
账本: data/real_bets.json
  - plan/strategy/ladder/min_profit/payout 定义方案
  - 每票记录 level(档位) / stake(注额) / picks / win / profit / equity
  - 中奖后 level 回 1（注额回 20）
"""
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, r"D:\澳门六合彩\scripts")
from picks import STRATS  # noqa: E402
from ladder_plan import LADDER, PAYOUT, NUMBERS, BANK0  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
rb_path = ROOT / "data/real_bets.json"
rb = json.loads(rb_path.read_text(encoding="utf-8"))
rb.setdefault("ladder", LADDER)
rb.setdefault("payout", PAYOUT)
rb.setdefault("numbers", NUMBERS)
rb.setdefault("bank0", BANK0)
LADDER = rb["ladder"]
PAYOUT = rb["payout"]
NUMBERS = rb.get("numbers", 10)

draws = sorted(json.loads((ROOT / "data/draws_raw.json").read_text(encoding="utf-8")),
               key=lambda d: d["openTime"])
by_date = {d["openTime"][:10]: d for d in draws}


def stake_at(level):
    return LADDER[min(max(level, 1), len(LADDER)) - 1]


def win_profit(stake):
    return round(stake * (PAYOUT / NUMBERS - 1))


# 1) 结算
settled_new = []
for b in rb["bets"]:
    if b["state"] == "pending":
        d = by_date.get(b["date"])
        if d is None:
            continue
        stake = b.get("stake", b.get("cost", 20))
        b["stake"] = stake
        b["cost"] = stake
        b["win"] = d["special"] in b["picks"]
        b["special"] = d["special"]
        b["profit"] = win_profit(stake) if b["win"] else -stake
        b["state"] = "settled"
        settled_new.append(b)

cum = rb["bank0"]
for b in rb["bets"]:
    if b["state"] == "settled":
        cum += b.get("profit") or 0
        b["equity"] = cum

# 2) 下一期档位 = 1 + 尾部连续未中次数
level = 1
for b in reversed(rb["bets"]):
    if b["state"] == "settled" and not b.get("win"):
        level += 1
    else:
        break

# 3) 补下一期票（已有 pending 则不补；watch 模式不自动下注，只提示信号）
MODE = rb.get("mode", "ladder")
if MODE == "watch":
    print("[观察模式] 不自动补票；连黑状态见 streak_watch.py")
elif "--status" not in sys.argv and not any(b["state"] == "pending" for b in rb["bets"]):
    last = max(rb["bets"], key=lambda b: b["date"]) if rb["bets"] else None
    base = last["date"] if last else draws[-1]["openTime"][:10]
    nd = datetime.strptime(base, "%Y-%m-%d").date() + timedelta(days=1)
    if str(nd) not in by_date:
        hist = [d for d in draws if d["openTime"][:10] < str(nd)]
        strat = STRATS[rb["strategy"]][1]
        stake = stake_at(level)
        rb["bets"].append({
            "date": str(nd), "level": level, "stake": stake, "cost": stake,
            "picks": sorted(int(x) for x in strat(hist, nd)),
            "state": "pending", "win": None, "special": None,
            "profit": None, "equity": None})
        print("已补票: %s 第%d档 注额%d 元" % (nd, level, stake))

rb_path.write_text(json.dumps(rb, ensure_ascii=False, indent=1), encoding="utf-8")

# 4) 战绩
settled = [b for b in rb["bets"] if b["state"] == "settled"]
wins = sum(1 for b in settled if b["win"])
total = sum(b["profit"] for b in settled)
print("方案: %s | 策略: %s | 已结算 %d 期 | 命中 %d (%.0f%%) | 累计 %+d 元 | 余额 %d 元" % (
    rb.get("plan", "-"), rb["strategy"], len(settled), wins,
    wins / len(settled) * 100 if settled else 0, total, rb["bank0"] + total))
print("当前档位: 第 %d 档（下一期注额 %d 元）" % (level, stake_at(level)))
if MODE == "watch":
    sp = ROOT / "data/streak_status.json"
    if sp.exists():
        s = json.loads(sp.read_text(encoding="utf-8"))
        if s.get("signal"):
            print("🚨 进场信号：连黑 %d 期 → 下一期(%s)进场，首注第 %d 档 %d 元" % (
                s["streak"], s["next_date"], s["entry_after"] + 1, s["next_stake_if_entry"]))
        else:
            print("观察中：连黑 %d/%d 期（差 %d 期触发进场）→ 下一期不买" % (
                s["streak"], s["entry_after"], s["entry_after"] - s["streak"]))
for b in settled_new:
    print("  %s 第%d档 注额%d 特码%02d -> %+d 元" % (
        b["date"], b.get("level", 1), b["stake"], b["special"], b["profit"]))
