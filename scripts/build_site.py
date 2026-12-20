# -*- coding: utf-8 -*-
"""
生成单文件静态站 site/index.html (v3: 会员制 + 防逆向)
- 游客区(明文): 警示、最新开奖、预测、随机性体检、心理学、实票战绩速览
- 会员区(XOR加密): 全部842期数据、频率/遗漏图、算法擂台、150期记录
- 会员卡密: data/members.json (列表)，只以 SHA-256 哈希进入 HTML
- 加密钥匙: data/site_key.txt (自动生成，勿提交到公开仓库)
用法: python build_site.py
"""
import base64
import hashlib
import itertools
import json
import random
import secrets
import sys
from datetime import datetime, timedelta
from functools import lru_cache
from math import comb as _comb
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fetch_draws import gammq  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
draws = json.loads((ROOT / "data/draws_raw.json").read_text(encoding="utf-8"))
draws.sort(key=lambda d: d["expect"])   # 防数据源倒序（fetch_draws 输出为最新在前）
backtest = json.loads((ROOT / "analysis/backtest2.json").read_text(encoding="utf-8"))
_real_path = ROOT / "data/real_bets.json"
real = json.loads(_real_path.read_text(encoding="utf-8")) if _real_path.exists() else None
_ws = None
_sp = ROOT / "data/streak_status.json"
if _sp.exists():
    try:
        _ws = json.loads(_sp.read_text(encoding="utf-8"))
    except ValueError:
        _ws = None

# ---- 会员/钥匙 ----
mem_path = ROOT / "data/members.json"
if mem_path.exists():
    codes = json.loads(mem_path.read_text(encoding="utf-8"))
else:
    codes = ["VIP-2026"]
    mem_path.write_text(json.dumps(codes, ensure_ascii=False, indent=1), encoding="utf-8")
key_path = ROOT / "data/site_key.txt"
if not key_path.exists():
    key_path.write_text(secrets.token_hex(16), encoding="utf-8")
KEY = key_path.read_text(encoding="utf-8").strip()
HASHES = [hashlib.sha256(c.encode()).hexdigest() for c in codes]

_dd = {}
for _x in draws:
    _k = _x["expect"]
    _prev = _dd.get(_k)
    if _prev is None or ((_x.get("zodiacs") and _x.get("colors")) and not (_prev.get("zodiacs") and _prev.get("colors"))):
        _dd[_k] = _x
draws = sorted(_dd.values(), key=lambda d: d["expect"])
n = len(draws)

_watchlog = []
if real and real.get("mode") == "watch":
    from picks import STRATS as _S0
    _strat0 = _S0[real["strategy"]][1]
    _bet_dates = {b["date"] for b in real.get("bets", [])}
    for _i in range(max(30, len(draws) - 20), len(draws)):
        _d0 = datetime.strptime(draws[_i]["openTime"][:10], "%Y-%m-%d").date()
        _hit0 = draws[_i]["special"] in _strat0(draws[:_i], _d0)
        _watchlog.append({"d": str(_d0), "e": draws[_i]["expect"], "s": draws[_i]["special"],
                          "hit": _hit0, "bet": str(_d0) in _bet_dates})

# ---- 实票方案：10 号（10 连黑 3 期 且 20 连黑 1 期 → 押第 4~8 期）----
TRACK_START = '2026-12-13'

T_LAD = [300, 400, 500, 600, 800]         # 10 号，每中净赚 ≈520
T_ENTRY = 3                               # 10 号：连黑 3 期
T_ENTRY20 = 0                             # 20 号方案已下线，10 号只看自身连黑
B_LAD = [100, 175, 300, 525, 925]      # B 组 20 号，每中净赚 ≈540
B_ENTRY = 3                               # B 组：20 号连黑 3 期

def _picks10(hist, date_):
    return set(int(x) for x in _STRAT_B(hist, date_))

def _picks20(hist, date_):
    base = sorted(_picks10(hist, date_))
    rng = random.Random(int(hashlib.md5(str(date_).encode()).hexdigest()[:12], 16))
    extra = rng.sample([x for x in range(1, 50) if x not in base], 20 - len(base))
    return set(base + extra)

def _sim_plan(lad, mult, entry10, entry20, bet="10", first_level=4, start=30, since=None, cool=0, switch=None):
    """观察期不买；10 号连黑 entry10 期且 20 号连黑 entry20 期后进场；中一次回观察；末档未中止损。"""
    bank = 0.0
    lvl = None
    s10 = s20 = mx = 0
    p10 = p20 = 0
    hits = bets = entries = stops = 0
    s_bets = s_ent = s_hits = 0
    s_pnl = 0.0
    peak = dd = 0.0
    eq = []
    log = []
    cool_left = 0
    for i in range(start, len(draws)):
        d = datetime.strptime(draws[i]["openTime"][:10], "%Y-%m-%d").date()
        pk10 = _picks10(draws[:i], d)
        pk20 = _picks20(draws[:i], d)
        sp = draws[i]["special"]
        h10 = sp in pk10
        h20 = sp in pk20
        _cool_use = cool
        if switch and str(d) < switch[0]:
            _cool_use = switch[1]
        if cool_left > 0:
            cool_left -= 1
            _cooling = True
        else:
            _cooling = False
        if not _cooling and lvl is None and p10 >= entry10 and p20 >= entry20:
            lvl = 0
            entries += 1
            if since and str(d) >= since:
                s_ent += 1
        lv_disp = None
        s = 0
        pnl = 0
        _hit = h10 if bet == "10" else h20
        if lvl is not None:
            lv_disp = lvl + first_level
            s = lad[lvl]
            bets += 1
            if _hit:
                pnl = round(s * mult)
                bank += pnl
                hits += 1
                lvl = None
            else:
                pnl = -s
                bank -= s
                lvl += 1
                if lvl >= len(lad):
                    stops += 1
                    lvl = None
                    cool_left = _cool_use
            if since and str(d) >= since:
                s_bets += 1
                s_pnl += pnl
                if _hit:
                    s_hits += 1
        s10 = 0 if h10 else s10 + 1
        s20 = 0 if h20 else s20 + 1
        _fire = (lv_disp is None and cool_left == 0 and s10 >= entry10 and s20 >= entry20)
        p10, p20 = s10, s20
        mx = max(mx, s10)
        eq.append(bank)
        peak = max(peak, bank)
        dd = max(dd, peak - bank)
        log.append({"d": str(d), "e": draws[i]["expect"], "s": sp,
                    "hit": _hit, "hit10": h10, "hit20": h20,
                    "level": lv_disp, "stake": s, "pnl": pnl, "fire": _fire})
    n_days = len(eq)
    stat = {"days": n_days, "bets": bets, "entries": entries, "hits": hits,
            "rate": round(hits / bets * 100, 1) if bets else 0,
            "profit": round(bank), "annual": round(bank / n_days * 365),
            "max_streak": mx, "drawdown": round(dd), "stops": stops,
            "since": {"entries": s_ent, "bets": s_bets, "hits": s_hits, "pnl": round(s_pnl)}}
    if lvl is None:
        need10 = max(0, entry10 - s10)
        need20 = max(0, entry20 - s20)
        if need10 == 0 and need20 == 0:
            nxt = "可以买：下一期第 %d 期 %d 元" % (first_level, lad[0])
        else:
            parts = []
            if need10:
                parts.append("10 号还差 %d 期" % need10)
            if need20:
                parts.append("20 号还差 %d 期" % need20)
            nxt = "观察中：%s（进场第 %d 期 %d 元）" % ("、".join(parts), first_level, lad[0])
        status = {"mode": "watch", "misses": s10, "need": entry10,
                  "misses20": s20, "need20": entry20, "level": None,
                  "stake": 0, "cycle_loss": 0, "cool": cool_left, "next_action": nxt}
    else:
        nxt = ("下一期第 %d 期 %d 元" % (lvl + first_level, lad[lvl]) if lvl + 1 < len(lad)
               else "第 %d 期仍未中即止损回观察" % (lvl + first_level))
        status = {"mode": "bet", "misses": s10, "need": entry10,
                  "misses20": s20, "need20": entry20, "level": lvl + first_level,
                  "stake": lad[lvl], "cycle_loss": sum(lad[:lvl]), "cool": cool_left, "next_action": nxt}
    return stat, status, log[-20:]

# ---- 三肖方案（三肖中特：当年肖三连 13 个号，每中约 +500）----
ORD = ["鼠", "牛", "虎", "兔", "龙", "蛇", "马", "羊", "猴", "鸡", "狗", "猪"]
ZIDX = {z: i for i, z in enumerate(ORD)}
Z_LAD = [195, 325, 455, 585, 845]   # 13 个号 × 每号注额(15/21/29/40/55)
Z_ENTRY = 4
Z_TRIO = ["马", "蛇", "龙"]
Z_MULT = 46.0 / 13 - 1
_ZCNY = [("2024-02-10", "龙"), ("2025-01-29", "蛇"), ("2026-02-17", "马"),
         ("2027-02-06", "羊"), ("2028-01-26", "猴"), ("2029-02-13", "鸡")]

def _yz_of(ds):
    z = _ZCNY[0][1]
    for d0, z0 in _ZCNY:
        if ds >= d0:
            z = z0
    return z

def _trio_of(ds):
    yi = ZIDX[_yz_of(ds)]
    return [ORD[yi], ORD[(yi - 1) % 12], ORD[(yi - 2) % 12]]

def _zodiac_nums(trio, ds):
    yi = ZIDX[_yz_of(ds)]
    return [x for x in range(1, 50) if ORD[(yi - (x - 1)) % 12] in trio]

def _sim_zodiac(entry, start=30):
    lvl = None
    streak = mx = prev = 0
    bank = 0.0
    hits = bets = entries = stops = 0
    peak = dd = 0.0
    eq = []
    log = []
    _zset = set(Z_TRIO)
    for i in range(start, len(draws)):
        ds = draws[i]["openTime"][:10]
        hit = draws[i]["special_zodiac"] in _zset
        if lvl is None and prev >= entry:
            lvl = 0
            entries += 1
        lv_disp = None
        s = 0
        pnl = 0
        if lvl is not None:
            lv_disp = lvl + entry + 1
            s = Z_LAD[lvl]
            bets += 1
            if hit:
                pnl = round(Z_MULT * s)
                bank += pnl
                hits += 1
                lvl = None
            else:
                pnl = -s
                bank -= s
                lvl += 1
                if lvl >= len(Z_LAD):
                    stops += 1
                    lvl = None
        streak = 0 if hit else streak + 1
        prev = streak
        mx = max(mx, streak)
        eq.append(bank)
        peak = max(peak, bank)
        dd = max(dd, peak - bank)
        log.append({"d": ds, "e": draws[i]["expect"], "s": draws[i]["special"],
                    "sz": draws[i]["special_zodiac"], "hit": hit, "level": lv_disp,
                    "stake": s, "pnl": pnl,
                    "fire": (lv_disp is None and streak >= entry)})
    n_days = len(eq)
    stat = {"days": n_days, "bets": bets, "entries": entries, "hits": hits,
            "rate": round(hits / bets * 100, 1) if bets else 0,
            "profit": round(bank), "annual": round(bank / n_days * 365),
            "max_streak": mx, "drawdown": round(dd), "stops": stops}
    if lvl is None:
        need = entry - streak
        nxt = ("可以买：下一期第 %d 期 %d 元" % (entry + 1, Z_LAD[0]) if need <= 0
               else "观察中：三肖还差 %d 期（进场第 %d 期 %d 元）" % (need, entry + 1, Z_LAD[0]))
        status = {"mode": "watch", "misses": streak, "need": entry, "level": None,
                  "stake": 0, "cycle_loss": 0, "next_action": nxt}
    else:
        nxt = ("下一期第 %d 期 %d 元" % (lvl + entry + 1, Z_LAD[lvl]) if lvl + 1 < len(Z_LAD)
               else "第 %d 期仍未中即止损回观察" % (lvl + entry + 1))
        status = {"mode": "bet", "misses": streak, "need": entry,
                  "level": lvl + entry + 1, "stake": Z_LAD[lvl],
                  "cycle_loss": sum(Z_LAD[:lvl]), "next_action": nxt}
    return stat, status, log[-20:]

# ---- 平三肖方案（3 生肖在 7 个开奖号里全部出现，1:10，每中约 +500）----
P_LAD = [50, 60, 70, 80, 90]
P_ENTRY = 30
P_MULT = 10.0
P_TRIO = ["蛇", "马", "狗"]

def _sim_ping(entry, start=30):
    lvl = None
    streak = mx = prev = 0
    bank = 0.0
    hits = bets = entries = stops = 0
    peak = dd = 0.0
    eq = []
    log = []
    _tset = set(P_TRIO)
    for i in range(start, len(draws)):
        ds = draws[i]["openTime"][:10]
        zs = set(draws[i]["zodiacs"]) | {draws[i]["special_zodiac"]}
        hit = _tset <= zs
        if lvl is None and prev >= entry:
            lvl = 0
            entries += 1
        lv_disp = None
        s = 0
        pnl = 0
        if lvl is not None:
            lv_disp = lvl + entry + 1
            s = P_LAD[lvl]
            bets += 1
            if hit:
                pnl = round(P_MULT * s)
                bank += pnl
                hits += 1
                lvl = None
            else:
                pnl = -s
                bank -= s
                lvl += 1
                if lvl >= len(P_LAD):
                    stops += 1
                    lvl = None
        streak = 0 if hit else streak + 1
        prev = streak
        mx = max(mx, streak)
        eq.append(bank)
        peak = max(peak, bank)
        dd = max(dd, peak - bank)
        log.append({"d": ds, "e": draws[i]["expect"], "s": draws[i]["special"],
                    "hit": hit, "level": lv_disp, "stake": s, "pnl": pnl,
                    "fire": (lv_disp is None and streak >= entry)})
    n_days = len(eq)
    stat = {"days": n_days, "bets": bets, "entries": entries, "hits": hits,
            "rate": round(hits / bets * 100, 1) if bets else 0,
            "profit": round(bank), "annual": round(bank / n_days * 365),
            "max_streak": mx, "drawdown": round(dd), "stops": stops}
    if lvl is None:
        need = entry - streak
        nxt = ("可以买：下一期第 %d 期 %d 元" % (entry + 1, P_LAD[0]) if need <= 0
               else "观察中：还差 %d 期（进场第 %d 期 %d 元）" % (need, entry + 1, P_LAD[0]))
        status = {"mode": "watch", "misses": streak, "need": entry, "level": None,
                  "stake": 0, "cycle_loss": 0, "next_action": nxt}
    else:
        nxt = ("下一期第 %d 期 %d 元" % (lvl + entry + 1, P_LAD[lvl]) if lvl + 1 < len(P_LAD)
               else "第 %d 期仍未中即止损回观察" % (lvl + entry + 1))
        status = {"mode": "bet", "misses": streak, "need": entry,
                  "level": lvl + entry + 1, "stake": P_LAD[lvl],
                  "cycle_loss": sum(P_LAD[:lvl]), "next_action": nxt}
    return stat, status, log[-20:]

@lru_cache(maxsize=None)
def _lian_prob(a, b, c):
    """三个生肖（各 a/b/c 个号）在 7 个开奖号里全部出现的概率"""
    tot = _comb(49, 7)
    good = 0
    r = 49 - a - b - c
    for i in range(1, a + 1):
        for j in range(1, b + 1):
            for k in range(1, c + 1):
                if i + j + k <= 7:
                    good += _comb(a, i) * _comb(b, j) * _comb(c, k) * _comb(r, 7 - i - j - k)
    return good / tot

# ---- 三连肖 220 组回测 ----
ZL_LAD = [50, 55, 60, 65, 75]
ZL_ENTRY = 6
ZL_MULT = 10.0

def _zl_rows():
    zsets = []
    theo = []
    for i in range(30, len(draws)):
        ds = draws[i]["openTime"][:10]
        zsets.append(set(draws[i]["zodiacs"]) | {draws[i]["special_zodiac"]})
        theo.append(ZIDX[_yz_of(ds)])
    out = []
    for trio in itertools.combinations(ORD, 3):
        tset = set(trio)
        p_sum = 0.0
        for k in range(len(zsets)):
            yi = theo[k]
            sizes = sorted((5 if ZIDX[z] == yi else 4 for z in trio), reverse=True)
            p_sum += _lian_prob(*sizes)
        p_theo = p_sum / len(zsets)
        lvl = None
        streak = prev = 0
        bank = 0.0
        hits = bets = entries = stops = 0
        peak = dd = 0.0
        for k in range(len(zsets)):
            hit = tset <= zsets[k]
            if lvl is None and prev >= ZL_ENTRY:
                lvl = 0
                entries += 1
            if lvl is not None:
                st = ZL_LAD[lvl]
                bets += 1
                if hit:
                    bank += ZL_MULT * st
                    hits += 1
                    lvl = None
                else:
                    bank -= st
                    lvl += 1
                    if lvl >= len(ZL_LAD):
                        stops += 1
                        lvl = None
            streak = 0 if hit else streak + 1
            prev = streak
            peak = max(peak, bank)
            dd = max(dd, peak - bank)
        out.append({"trio": "/".join(trio), "theo": round(p_theo * 100, 2),
                    "rate": round(100.0 * hits / bets, 1) if bets else 0,
                    "hit": hits, "bets": bets,
                    "profit": round(bank), "dd": round(dd), "entries": entries, "stops": stops})
    for r in out:
        r["buy"] = r["theo"] > 9.09
    out.sort(key=lambda r: -r["profit"])
    return out

_zl = None
try:
    _zl_rows_list = _zl_rows()
    _buy = [r for r in _zl_rows_list if r["buy"]]
    _no = [r for r in _zl_rows_list if not r["buy"]]
    _zl = {
        "total": len(_zl_rows_list),
        "profit_n": sum(1 for r in _zl_rows_list if r["profit"] > 0),
        "avg_rate": round(sum(r["rate"] for r in _zl_rows_list) / len(_zl_rows_list), 2),
        "median": sorted(r["profit"] for r in _zl_rows_list)[len(_zl_rows_list) // 2],
        "buy_n": len(_buy),
        "buy_avg_theo": round(sum(r["theo"] for r in _buy) / len(_buy), 2) if _buy else 0,
        "no_n": len(_no),
        "no_avg_theo": round(sum(r["theo"] for r in _no) / len(_no), 2) if _no else 0,
        "top": _zl_rows_list[:10],
        "buy_top": sorted(_buy, key=lambda r: -r["profit"])[:6],
        "buy_profit_n": sum(1 for r in _buy if r["profit"] > 0),
        "year_zodiac": _yz_of(_nd_date) if "_nd_date" in dir() else "",
    }
except Exception as _e:
    _zl = None

# ---- 三中三 ----
_sz = None
try:
    from math import comb as _cmb
    _p7 = _cmb(46, 4) / _cmb(49, 7)
    _p6 = _cmb(46, 3) / _cmb(49, 6)
    _n = len(draws) - 30

    def _sz_hits(trio, with_sp):
        _t = set(trio)
        _c = 0
        for _d in draws[30:]:
            _nums = set(_d["numbers"]) | ({_d["special"]} if with_sp else set())
            if _t <= _nums:
                _c += 1
        return _c

    # 方案模拟：随机 60 组三号，五档止损 50-90，不同进场门槛
    import random as _rnd
    _rng = _rnd.Random(7)
    _trios = [tuple(sorted(_rng.sample(range(1, 50), 3))) for _ in range(60)]
    _numsets = [set(d["numbers"]) for d in draws[30:]]
    _sz_plan = []
    for _e in (3, 6, 10, 20, 50):
        _banks = []
        _ents = []
        _stops = []
        _hs = []
        for _t in _trios:
            _ts = set(_t)
            _lvl = None
            _prev = 0
            _bank = 0.0
            _ent = _bets = _h = _st = 0
            for _ns in _numsets:
                _hit = _ts <= _ns
                if _lvl is None and _prev >= _e:
                    _lvl = 0
                    _ent += 1
                if _lvl is not None:
                    _s2 = [50, 60, 70, 80, 90][_lvl]
                    if _hit:
                        _bank += 600 * _s2
                        _h += 1
                        _lvl = None
                    else:
                        _bank -= _s2
                        _lvl += 1
                        if _lvl >= 5:
                            _st += 1
                            _lvl = None
                _prev = 0 if _hit else _prev + 1
            _banks.append(round(_bank))
            _ents.append(_ent)
            _stops.append(_st)
            _hs.append(_h)
        _sz_plan.append({"e": _e,
                         "bank": round(sum(_banks) / len(_banks)),
                         "entries": round(sum(_ents) / len(_ents), 1),
                         "stops": round(sum(_stops) / len(_stops), 1),
                         "hits": round(sum(_hs) / len(_hs), 2)})

    _ex = []
    for _trio in [(1, 2, 3), (11, 22, 33), (5, 15, 25), (7, 17, 27)]:
        _ex.append({"trio": "/".join("%02d" % x for x in _trio),
                    "a": _sz_hits(_trio, True), "b": _sz_hits(_trio, False)})
    _sz = {
        "n": _n,
        "p7": round(_p7 * 100, 4), "p6": round(_p6 * 100, 4),
        "per7": round(1 / _p7), "per6": round(1 / _p6),
        "fair7": round((1 - _p7) / _p7), "fair6": round((1 - _p6) / _p6),
        "exp7": round(_n * _p7, 1), "exp6": round(_n * _p6, 1),
        "ev": [{"odds": o, "a": round(100 * (o * _p7 - (1 - _p7)), 1),
                "b": round(100 * (o * _p6 - (1 - _p6)), 1)} for o in (400, 480, 500, 600, 920)],
        "streak": [{"k": k, "p": round(100 * (1 - _p7) ** k, 1)} for k in (100, 300, 526)],
        "examples": _ex,
        "plan": _sz_plan,
    }
except Exception:
    _sz = None

# ---- 三连肖全部组合（30 期门槛简易表）----
ZL2_ENTRY = 30
ZL2_LAD = [50, 60, 70, 80, 90]
_zl2 = None
try:
    _zl2_rows = []
    _zs2 = [set(d["zodiacs"]) | {d["special_zodiac"]} for d in draws[30:]]
    _yi2 = ZIDX[_yz_of(draws[-1]["openTime"][:10])]
    for _trio2 in itertools.combinations(ORD, 3):
        _ts2 = set(_trio2)
        _h2 = [_ts2 <= z for z in _zs2]
        _cur = 0
        for _x in reversed(_h2):
            if _x:
                break
            _cur += 1
        _lvl = None
        _prev = 0
        _bank = 0.0
        _ent = _hh = 0
        for _x in _h2:
            if _lvl is None and _prev >= ZL2_ENTRY:
                _lvl = 0
                _ent += 1
            if _lvl is not None:
                _s3 = ZL2_LAD[_lvl]
                if _x:
                    _bank += 10 * _s3
                    _hh += 1
                    _lvl = None
                else:
                    _bank -= _s3
                    _lvl += 1
                    if _lvl >= 5:
                        _lvl = None
                        _cool5 = 5
                        _cool4 = 5
            _prev = 0 if _x else _prev + 1
        _sizes = sorted((5 if ZIDX[z] == _yi2 else 4 for z in _trio2), reverse=True)
        _zl2_rows.append({"trio": "/".join(_trio2), "cur": _cur,
                          "rate": round(100.0 * sum(_h2) / len(_h2), 2),
                          "theo": round(_lian_prob(*_sizes) * 100, 2),
                          "profit": round(_bank), "entries": _ent, "hits": _hh})
    _zl2_rows.sort(key=lambda r: (-(r["cur"] >= ZL2_ENTRY), -r["cur"], -r["profit"]))
    _zl2 = {"rows": _zl2_rows, "total": len(_zl2_rows), "lad": ZL2_LAD,
            "buy_n": sum(1 for r in _zl2_rows if r["cur"] >= ZL2_ENTRY),
            "entry": ZL2_ENTRY}
except Exception as _e:
    _zl2 = None

# ---- 三连肖命中率前三组合 ----
_zl3 = None
try:
    _TOP3 = [("鼠", "虎", "蛇"), ("虎", "蛇", "猴"), ("鼠", "蛇", "狗")]
    _yi3 = ZIDX[_yz_of(draws[-1]["openTime"][:10])]
    _zs3 = [set(d["zodiacs"]) | {d["special_zodiac"]} for d in draws[30:]]
    _rows3 = []
    for _t3 in _TOP3:
        _set3 = set(_t3)
        _h3 = [_set3 <= z for z in _zs3]
        _cur3 = 0
        for _x in reversed(_h3):
            if _x:
                break
            _cur3 += 1
        _lvl = None
        _prev = 0
        _bank = 0.0
        _ent = _bets = _win = 0
        for _x in _h3:
            if _lvl is None and _prev >= 30:
                _lvl = 0
                _ent += 1
            if _lvl is not None:
                _s4 = [50, 60, 70, 80, 90][_lvl]
                _bets += 1
                if _x:
                    _bank += 10 * _s4
                    _win += 1
                    _lvl = None
                else:
                    _bank -= _s4
                    _lvl += 1
                    if _lvl >= 5:
                        _lvl = None
            _prev = 0 if _x else _prev + 1
        _rows3.append({
            "trio": "/".join(_t3),
            "cur": _cur3,
            "nums": [x for x in range(1, 50)
                     if ORD[(_yi3 - (x - 1)) % 12] in _set3],
            "profit": round(_bank),
            "entries": _ent,
            "hits": _win,
            "buy": _cur3 >= 30,
        })
    _zl3 = {"rows": _rows3, "entry": 30, "lad": [50, 60, 70, 80, 90]}
except Exception:
    _zl3 = None

# ---- 三连肖命中率前 4 组合（4 张卡数据）----
_P4_TRIOS = [("鼠", "虎", "蛇"), ("鼠", "蛇", "狗"), ("蛇", "马", "狗")]
_P4_ENTRY = {("鼠", "虎", "蛇"): 40, ("鼠", "蛇", "狗"): 30, ("蛇", "马", "狗"): 30}
_p4 = None
try:
    _yi4 = ZIDX[_yz_of(draws[-1]["openTime"][:10])]
    _zs4 = [set(d["zodiacs"]) | {d["special_zodiac"]} for d in draws[30:]]
    _p4rows = []
    for _t4 in _P4_TRIOS:
        _en4 = _P4_ENTRY[tuple(_t4)]
        _set4 = set(_t4)
        _h4 = [_set4 <= z for z in _zs4]
        _cur4 = 0
        for _x in reversed(_h4):
            if _x:
                break
            _cur4 += 1
        _lvl = None
        _prev = 0
        _cool4 = 0
        _log4 = []
        _s_ent = _s_bets = _s_hits = 0
        _s_pnl = 0.0
        for _i4, _x in enumerate(_h4):
            if _cool4 > 0:
                _cool4 -= 1
                _ent = False
            else:
                _ent = _lvl is None and _prev >= _en4
            _in_since = _d4_date = draws[30 + _i4]["openTime"][:10] >= TRACK_START
            if _ent:
                _lvl = 0
                if _in_since:
                    _s_ent += 1
            _lv_disp = None
            _st = 0
            if _lvl is not None:
                _lv_disp = _lvl + _en4 + 1
                _st = [100, 120, 140, 160, 180][_lvl]
                if _x:
                    _lvl = None
                else:
                    _lvl += 1
                    if _lvl >= 5:
                        _lvl = None
                if _in_since:
                    _s_bets += 1
                    _s_pnl += (10 * _st) if _x else -_st
                    if _x:
                        _s_hits += 1
            _prev = 0 if _x else _prev + 1
            _d4 = draws[30 + _i4]
            _log4.append({"d": _d4["openTime"][:10], "e": _d4["expect"], "s": _d4["special"],
                          "hit": _x, "level": _lv_disp, "stake": _st,
                          "fire": (_lv_disp is None and _prev >= _en4)})
        if _lvl is None and _cool4 > 0:
            _need4 = max(0, _en4 - _cur4)
            _st4 = {"mode": "watch", "misses": _cur4, "need": _en4, "level": None,
                    "stake": 0, "cool": _cool4,
                    "next_action": "冷却中：还剩 %d 期（之后再看连黑）" % _cool4}
        elif _lvl is None:
            _need4 = max(0, _en4 - _cur4)
            _nxt4 = ("可以买：下一期第 %d 期 100 元" % (_en4 + 1) if _need4 == 0
                     else "观察中：还差 %d 期（进场第 %d 期 100 元）" % (_need4, _en4 + 1))
            _st4 = {"mode": "watch", "misses": _cur4, "need": _en4, "level": None,
                    "stake": 0, "next_action": _nxt4}
        else:
            _st4 = {"mode": "bet", "misses": 0, "need": _en4, "level": _lvl + _en4 + 1,
                    "stake": [100, 120, 140, 160, 180][_lvl],
                    "cycle_loss": sum([100, 120, 140, 160, 180][:_lvl]),
                    "next_action": "下一期第 %d 期 %d 元" % (_lvl + _en4 + 1, [100, 120, 140, 160, 180][_lvl]) if _lvl < 4 else "第 5 期未中止损"}
        _p4rows.append({"trio": "/".join(_t4),
                        "nums": [x for x in range(1, 50)
                                 if ORD[(_yi4 - (x - 1)) % 12] in _set4],
                        "cur": _cur4, "entry": _en4, "status": _st4, "log": _log4[-20:],
                        "since": {"entries": _s_ent, "bets": _s_bets, "hits": _s_hits, "pnl": round(_s_pnl)}})
    _p4 = {"rows": _p4rows, "entry": 30, "lad": [100, 120, 140, 160, 180]}
except Exception:
    _p4 = None

# ---- 三肖中特命中率前 4 组合 ----
_Z4_TRIOS = []
_Z4_ENTRY = {}
_z4 = None
try:
    _yi5 = ZIDX[_yz_of(draws[-1]["openTime"][:10])]
    _sz5 = [d["special_zodiac"] for d in draws[30:]]
    _z4rows = []
    for _t5 in _Z4_TRIOS:
        _en5 = _Z4_ENTRY[tuple(_t5)]
        _set5 = set(_t5)
        _h5 = [z in _set5 for z in _sz5]
        _cov5 = sum(5 if ZIDX[z] == _yi5 else 4 for z in _t5)
        _per5 = []
        _cum5 = 0
        for _j in range(5):
            _k = int(-((500 + _cum5) // -(46 - _cov5)))
            _k = ((_k + 4) // 5) * 5   # 每号注额必须是 5 的倍数
            if _k < 1:
                _k = 1
            _per5.append(_k)
            _cum5 += _cov5 * _k
        _lad5 = [_cov5 * k for k in _per5]
        _cur5 = 0
        for _x in reversed(_h5):
            if _x:
                break
            _cur5 += 1
        _lvl = None
        _prev = 0
        _cool5 = 0
        _log5 = []
        _s_ent5 = _s_bets5 = _s_hits5 = 0
        _s_pnl5 = 0.0
        for _i5, _x in enumerate(_h5):
            _in_since5 = draws[30 + _i5]["openTime"][:10] >= TRACK_START
            if _cool5 > 0:
                _cool5 -= 1
                _cool_ent = False
            else:
                _cool_ent = _lvl is None and _prev >= _en5
            if _cool_ent:
                _lvl = 0
                if _in_since5:
                    _s_ent5 += 1
            _lv = None
            _st5 = 0
            if _lvl is not None:
                _lv = _lvl + _en5 + 1
                _st5 = _lad5[_lvl]
                if _x:
                    _lvl = None
                else:
                    _lvl += 1
                    if _lvl >= 5:
                        _lvl = None
                if _in_since5:
                    _s_bets5 += 1
                    _s_pnl5 += (round(_st5 * (46.0 / _cov5 - 1)) if _x else -_st5)
                    if _x:
                        _s_hits5 += 1
            _prev = 0 if _x else _prev + 1
            _d5 = draws[30 + _i5]
            _log5.append({"d": _d5["openTime"][:10], "e": _d5["expect"], "s": _d5["special"],
                          "hit": _x, "level": _lv, "stake": _st5,
                          "pnl": (round(_st5 * (46.0 / _cov5 - 1)) if (_lv and _x) else -_st5),
                          "fire": (_lv is None and _prev >= _en5)})
        _z4rows.append({"trio": "/".join(_t5), "cov": _cov5, "lad": _lad5, "per": _per5,
                        "stop": sum(_lad5),
                        "rate": round(100.0 * sum(_h5) / len(_h5), 2),
                        "be": round(100.0 * _cov5 / 46, 2),
                        "nums": [x for x in range(1, 50) if ORD[(_yi5 - (x - 1)) % 12] in _set5],
                        "cur": _cur5, "entry": _en5, "cool": _cool5, "log": _log5[-20:],
                        "since": {"entries": _s_ent5, "bets": _s_bets5, "hits": _s_hits5, "pnl": round(_s_pnl5)}})
    _z4 = {"rows": _z4rows, "entry": 4}
except Exception:
    _z4 = None

# ---- 四连肖 Top3（20 元起、每期 +5，连黑 40 期进场）----
P4_ENTRY = 40
P4_CAP = 80
P4_BASE = 20
P4_STEP = 5
P4_ODDS = 30
_P4X = []
_P4X_ENTRY = {}
_p4x = None
try:
    _yi6 = ZIDX[_yz_of(draws[-1]["openTime"][:10])]
    _zs6 = [set(d["zodiacs"]) | {d["special_zodiac"]} for d in draws[30:]]
    _d6 = [d["openTime"][:10] for d in draws[30:]]
    _ex6 = [d["expect"] for d in draws[30:]]
    _sp6 = [d["special"] for d in draws[30:]]

    def _stake4(lv):
        return P4_BASE + P4_STEP * lv

    def _sim4(trio, entry):
        _s = set(trio)
        _lvl = None
        _prev = 0
        _bank = 0.0
        _bets = _wins = _ent = 0
        _peak = _dd = 0.0
        _mx = 0
        for _i in range(len(_zs6)):
            _h = _s <= _zs6[_i]
            if _lvl is None and _prev >= entry:
                _lvl = 0
                _ent += 1
            if _lvl is not None:
                _st = _stake4(_lvl)
                _bets += 1
                _mx = max(_mx, _st)
                if _h:
                    _bank += P4_ODDS * _st
                    _wins += 1
                    _lvl = None
                else:
                    _bank -= _st
                    _lvl += 1
                    if _lvl >= P4_CAP:
                        _lvl = None
            _prev = 0 if _h else _prev + 1
            _peak = max(_peak, _bank)
            _dd = max(_dd, _peak - _bank)
        return {"bank": round(_bank), "bets": _bets, "wins": _wins,
                "dd": round(_dd), "ent": _ent, "maxstake": _mx}

    _rows6 = []
    for _t6 in _P4X:
        _en6 = _P4X_ENTRY[tuple(_t6)]
        _set6 = set(_t6)
        _hits6 = [_set6 <= z for z in _zs6]
        _cur6 = 0
        for _x6 in reversed(_hits6):
            if _x6:
                break
            _cur6 += 1
        _lvl = None
        _prev = 0
        _log6 = []
        _s_ent6 = _s_bets6 = _s_hits6 = 0
        _s_pnl6 = 0.0
        for _i in range(len(_zs6)):
            _h = _hits6[_i]
            _in_since6 = _d6[_i] >= TRACK_START
            if _lvl is None and _prev >= _en6:
                _lvl = 0
                if _in_since6:
                    _s_ent6 += 1
            _st = _stake4(_lvl) if _lvl is not None else 0
            _pnl = (P4_ODDS * _st) if (_lvl is not None and _h) else (-_st if _lvl is not None else 0)
            if _lvl is not None and _in_since6:
                _s_bets6 += 1
                _s_pnl6 += _pnl
                if _h:
                    _s_hits6 += 1
            _fire = (_lvl is None and _prev >= _en6)
            _log6.append({"d": _d6[_i], "e": _ex6[_i], "s": _sp6[_i], "hit": _h,
                          "lv": (_lvl + 1) if _lvl is not None else None,
                          "stake": _st, "pnl": _pnl, "fire": _fire})
            if _lvl is not None:
                if _h:
                    _lvl = None
                else:
                    _lvl += 1
                    if _lvl >= P4_CAP:
                        _lvl = None
            _prev = 0 if _h else _prev + 1
        _rows6.append({"trio": "/".join(_t6),
                       "nums": [x for x in range(1, 50)
                                if ORD[(_yi6 - (x - 1)) % 12] in _set6],
                       "cur": _cur6, "entry": _en6, "log": _log6[-20:], "stat": _sim4(_t6, _en6),
                       "since": {"entries": _s_ent6, "bets": _s_bets6, "hits": _s_hits6, "pnl": round(_s_pnl6)}})
    _p4x = {"entry": P4_ENTRY, "cap": P4_CAP, "base": P4_BASE, "step": P4_STEP,
            "odds": P4_ODDS, "rows": _rows6}
except Exception:
    _p4x = None

# ---- 复式三肖（选4肖买4组三肖；20 元起、每期 +20，连黑 10 期进场）----
P3F_ENTRY = 10
P3F_BASE = 20
P3F_STEP = 20
P3F_ODDS = 10
_P3F = []
_p3f = None
try:
    _yi7 = ZIDX[_yz_of(draws[-1]["openTime"][:10])]
    _zs7 = [set(d["zodiacs"]) | {d["special_zodiac"]} for d in draws[30:]]
    _d7 = [d["openTime"][:10] for d in draws[30:]]
    _e7 = [d["expect"] for d in draws[30:]]
    _s7 = [d["special"] for d in draws[30:]]

    def _cost3(lv):
        return P3F_BASE + P3F_STEP * lv

    def _hitn3(trio, z):
        return sum(1 for _x in itertools.combinations(trio, 3) if set(_x) <= z)

    def _sim3f(trio, entry):
        _s = set(trio)
        _lvl = None
        _prev = 0
        _bank = 0.0
        _bets = _wins = _ent = 0
        _peak = _dd = 0.0
        _mx = 0
        for _i in range(len(_zs7)):
            _z = _zs7[_i]
            _h = len(_s & _z) >= 3
            if _lvl is None and _prev >= entry:
                _lvl = 0
                _ent += 1
            if _lvl is not None:
                _cost = _cost3(_lvl)
                _per = _cost // 4
                _mx = max(_mx, _cost)
                _bets += 1
                if _h:
                    _bank += P3F_ODDS * _per * _hitn3(trio, _z) - _cost
                    _wins += 1
                    _lvl = None
                else:
                    _bank -= _cost
                    _lvl += 1
            _prev = 0 if _h else _prev + 1
            _peak = max(_peak, _bank)
            _dd = max(_dd, _peak - _bank)
        return {"bank": round(_bank), "bets": _bets, "wins": _wins,
                "dd": round(_dd), "ent": _ent, "maxstake": _mx}

    _rows7 = []
    for _pair7 in _P3F:
        _t7, _en7 = _pair7
        _set7 = set(_t7)
        _hits7 = [len(_set7 & z) >= 3 for z in _zs7]
        _cur7 = 0
        for _x7 in reversed(_hits7):
            if _x7:
                break
            _cur7 += 1
        _mx7 = _c7 = 0
        for _x7 in _hits7:
            if _x7:
                _c7 = 0
            else:
                _c7 += 1
                _mx7 = max(_mx7, _c7)
        _lvl = None
        _prev = 0
        _log7 = []
        for _i in range(len(_zs7)):
            _z = _zs7[_i]
            _h = _hits7[_i]
            if _lvl is None and _prev >= _en7:
                _lvl = 0
            _cost = _cost3(_lvl) if _lvl is not None else 0
            _pnl = 0
            if _lvl is not None:
                _pnl = (P3F_ODDS * (_cost // 4) * _hitn3(_t7, _z) - _cost) if _h else -_cost
            _fire = (_lvl is None and _prev >= _en7)
            _log7.append({"d": _d7[_i], "e": _e7[_i], "s": _s7[_i], "hit": _h,
                          "lv": (_lvl + 1) if _lvl is not None else None,
                          "stake": _cost, "pnl": _pnl, "fire": _fire})
            if _lvl is not None:
                _lvl = None if _h else _lvl + 1
            _prev = 0 if _h else _prev + 1
        _rows7.append({"trio": "/".join(_t7),
                       "nums": [x for x in range(1, 50)
                                if ORD[(_yi7 - (x - 1)) % 12] in _set7],
                       "cur": _cur7, "maxk": _mx7, "entry": _en7, "log": _log7[-20:],
                       "stat": _sim3f(_t7, _en7)})
    _p3f = {"entry": P3F_ENTRY, "base": P3F_BASE, "step": P3F_STEP,
            "odds": P3F_ODDS, "rows": _rows7}
except Exception:
    _p3f = None

# ---- 号码冷热（近 10 期 >=3 次=热；近 10 期未出=冷）----
_heat = {}
try:
    _seg = draws[30:]
    def _nums_of(d):
        return list(d["numbers"]) + [int(d["special"])]
    _cnt = {}
    for _d in _seg[-10:]:
        for _n in set(_nums_of(_d)):
            _cnt[_n] = _cnt.get(_n, 0) + 1
    for _n in range(1, 50):
        _c = _cnt.get(_n, 0)
        if _c >= 3:
            _heat[str(_n)] = 1
        elif _c == 0:
            _heat[str(_n)] = -1
except Exception:
    _heat = {}

_t_stat = _t_status = None
_b_stat = _b_status = None
_t_log = []
_b_log = []
_t_picks_next = None
_b_picks_next = None
try:
    from picks import STRATS as _SB
    _STRAT_B = _SB["日干五行相生"][1]
    _last_d = datetime.strptime(draws[-1]["openTime"][:10], "%Y-%m-%d").date()
    _nd = _last_d + timedelta(days=1)
    _hist_next = [d for d in draws if d["openTime"][:10] < str(_nd)]
    _t_picks_next = sorted(_picks10(_hist_next, _nd))
    _b_picks_next = sorted(_picks20(_hist_next, _nd))
    _t_stat, _t_status, _t_log = _sim_plan(T_LAD, 3.6, T_ENTRY, T_ENTRY20, bet="10", first_level=4, since=TRACK_START, cool=10)
    _b_stat, _b_status, _b_log = _sim_plan(B_LAD, 1.3, 0, B_ENTRY, bet="20", first_level=B_ENTRY + 1, since=TRACK_START, cool=5)
    _b_stat = _b_status = _b_log = None   # 20 号方案已下线
    _last_ds = draws[-1]["openTime"][:10]
    _today_s = datetime.now().strftime("%Y-%m-%d")
    if _last_ds < _today_s:
        _nd_date = _today_s
        _nd_expect = str(int(draws[-1]["expect"])
                         + (datetime.strptime(_today_s, "%Y-%m-%d")
                            - datetime.strptime(_last_ds, "%Y-%m-%d")).days)
    else:
        _nd_date = (datetime.strptime(_last_ds, "%Y-%m-%d")
                    + timedelta(days=1)).strftime("%Y-%m-%d")
        _nd_expect = str(int(draws[-1]["expect"]) + 1)
    _p_stat, _p_status, _p_log = _sim_ping(P_ENTRY)
    _p_compare = []
    for _N in (1, 2, 4, 6, 8):
        _r = _sim_ping(_N)[0]
        _p_compare.append({"n": _N, "profit": _r["profit"], "annual": _r["annual"],
                           "entries": _r["entries"], "rate": _r["rate"],
                           "drawdown": _r["drawdown"]})
    _z_stat, _z_status, _z_log = _sim_zodiac(Z_ENTRY)
    _z_trio = Z_TRIO
    _z_nums = _zodiac_nums(Z_TRIO, _nd_date)
    _z_compare = []
    for _N in (1, 2, 4, 6):
        _r = _sim_zodiac(_N)[0]
        _z_compare.append({"n": _N, "profit": _r["profit"], "annual": _r["annual"],
                           "entries": _r["entries"], "rate": _r["rate"],
                           "drawdown": _r["drawdown"]})
except Exception as _e:
    _t_stat = _t_status = None

# ---- 统计 ----
freq = {i: 0 for i in range(1, 50)}
sp_freq = {i: 0 for i in range(1, 50)}
last = {i: -1 for i in range(1, 50)}
color_cnt = {"红波": 0, "蓝波": 0, "绿波": 0}
zodiac_cnt = {}
for idx, d in enumerate(draws):
    for x in d["numbers"]:
        freq[x] += 1
    s = d["special"]
    freq[s] += 1
    sp_freq[s] += 1
    last[s] = idx
    if d["special_color"] in color_cnt:
        color_cnt[d["special_color"]] += 1
    zodiac_cnt[d["special_zodiac"]] = zodiac_cnt.get(d["special_zodiac"], 0) + 1

exp_any = n * 7 / 49
chi2_any = sum((freq[i] - exp_any) ** 2 / exp_any for i in range(1, 50))
p_any = gammq(24.0, chi2_any / 2)
exp_sp = n / 49
chi2_sp = sum((sp_freq[i] - exp_sp) ** 2 / exp_sp for i in range(1, 50))
p_sp = gammq(24.0, chi2_sp / 2)
missing = [n - 1 - last[i] if last[i] >= 0 else n for i in range(1, 50)]

# ---- 三肖下期参考（四种口径并列，纯统计娱乐）----

dates = [d["openTime"][:10] for d in draws]
gaps = []
for a, b in zip(dates, dates[1:]):
    da = datetime.strptime(a, "%Y-%m-%d")
    db = datetime.strptime(b, "%Y-%m-%d")
    if (db - da).days >= 3:
        gaps.append({"from": a, "to": b, "days": (db - da).days - 1})

tn = backtest["tonight"]["picks"]
flagship = backtest["flagship"]
pred = {"flagship": tn[flagship], "flag_name": flagship}
# 实票方案优先：显示正在下注的那一期的票面号码
_pend = [b for b in (real or {}).get("bets", []) if b.get("state") == "pending"]
if _pend and _pend[-1].get("picks"):
    pred["flagship"] = _pend[-1]["picks"]
    pred["flag_name"] = "%s（实票同款）" % (real or {}).get("strategy", flagship)
elif real and real.get("mode") == "watch":
    # 观察模式无在途票：直接算下一期策略号
    from datetime import timedelta as _td
    from picks import STRATS as _S
    _last = datetime.strptime(draws[-1]["openTime"][:10], "%Y-%m-%d").date()
    _nd = _last + _td(days=1)
    _hist = [d for d in draws if d["openTime"][:10] < str(_nd)]
    pred["flagship"] = sorted(int(x) for x in _S[real["strategy"]][1](_hist, _nd))
    pred["flag_name"] = "%s（观察模式·下一期参考）" % real["strategy"]

def draw_pack(d):
    return {"e": d["expect"], "d": d["openTime"][:10], "n": d["numbers"],
            "s": d["special"], "sc": d["special_color"], "sz": d["special_zodiac"],
            "c": d["colors"], "z": d["zodiacs"]}

# ---- 号码数方案（5 号 / 8 号，五行选号 + 日期轮转取 N）----
def _wux10(hist, d):
    return sorted(int(x) for x in _picks10(hist, d))

def _subsetN(nums, n, d):
    base = sorted(nums)[:10]
    off = d.toordinal() % 10
    out = []
    i = 0
    while len(out) < n:
        x = base[(off + i) % 10]
        if x not in out:
            out.append(x)
        i += 1
    return sorted(out)

def _sim_num(N, lad, entry, cool, switch=None):
    lvl = None
    prev = 0
    bank = 0.0
    peak = dd = 0.0
    cool_left = 0
    bets = hits = stops = ent = 0
    s_bets = s_hits = s_ent = 0
    s_pnl = 0.0
    log = []
    for i in range(30, len(draws)):
        d = datetime.strptime(draws[i]["openTime"][:10], "%Y-%m-%d").date()
        pk = _subsetN(_wux10(draws[:i], d), N, d)
        sp = draws[i]["special"]
        hit = sp in pk
        _in = draws[i]["openTime"][:10] >= TRACK_START
        _ent_use, _cool_use = entry, cool
        if switch and str(d) < switch[0]:
            _ent_use, _cool_use = switch[1], switch[2]
        if cool_left > 0:
            cool_left -= 1
            _cooling = True
        else:
            _cooling = False
        if not _cooling and lvl is None and prev >= _ent_use:
            lvl = 0
            ent += 1
            if _in:
                s_ent += 1
        pnl = 0.0
        stake = 0
        lv = None
        if lvl is not None:
            stake = lad[lvl]
            lv = lvl + entry + 1
            bets += 1
            if hit:
                pnl = round(stake * (46.0 / N - 1))
                hits += 1
                lvl = None
            else:
                pnl = -stake
                lvl += 1
                if lvl >= 5:
                    stops += 1
                    lvl = None
                    cool_left = _cool_use
            if _in:
                s_bets += 1
                s_pnl += pnl
                if hit:
                    s_hits += 1
        prev = 0 if hit else prev + 1
        bank += pnl
        peak = max(peak, bank)
        dd = max(dd, peak - bank)
        log.append({"d": draws[i]["openTime"][:10], "e": draws[i]["expect"], "s": sp,
                    "hit": hit, "level": lv, "stake": stake, "pnl": pnl,
                    "fire": (lv is None and cool_left == 0 and prev >= entry)})
    _nd_d = datetime.strptime(_nd_date, "%Y-%m-%d").date()
    picks_next = _subsetN(_wux10(draws, _nd_d), N, _nd_d)
    stat = {"bets": bets, "entries": ent, "hits": hits, "stops": stops,
            "rate": round(hits / bets * 100, 1) if bets else 0,
            "profit": round(bank), "drawdown": round(dd),
            "since": {"entries": s_ent, "bets": s_bets, "hits": s_hits, "pnl": round(s_pnl)}}
    if lvl is None:
        need = max(0, entry - prev)
        if cool_left > 0:
            nxt = "冷却中：还剩 %d 期" % cool_left
        elif need == 0:
            nxt = "可以买：下一期第 %d 注 %d 元" % (entry + 1, lad[0])
        else:
            nxt = "观察中：还差 %d 期（进场第 %d 注 %d 元）" % (need, entry + 1, lad[0])
        status = {"mode": "watch", "misses": prev, "need": entry, "level": None,
                  "stake": 0, "cool": cool_left, "next_action": nxt}
    else:
        nxt = "下一期第 %d 注 %d 元" % (lvl + entry + 1, lad[lvl]) if lvl < 4 else "第 5 注未中止损"
        status = {"mode": "bet", "misses": 0, "need": entry, "level": lvl + entry + 1,
                  "stake": lad[lvl], "cool": 0, "next_action": nxt}
    return {"N": N, "lad": lad, "entry": entry, "cool": cool,
            "picks": picks_next, "stat": stat, "status": status, "log": log[-20:]}

_p5 = _p8 = None
try:
    _p5 = _sim_num(5, [100, 150, 200, 250, 300], 5, 5)
    _p5["name"] = "5 号特码方案"
    _p8 = _sim_num(8, [120, 200, 280, 360, 440], 3, 5)
    _p8["name"] = "8 号特码方案"
except Exception as _e:
    print("号码数方案生成失败:", _e)

# 整站跟踪：2026-12-18 之前按旧参数，之后按新参数
try:
    _t_sw = _sim_plan(T_LAD, 3.6, T_ENTRY, T_ENTRY20, bet="10", first_level=4,
                      since=TRACK_START, cool=10, switch=("2026-12-18", 8))
    _t_stat["since"] = _t_sw[0]["since"]
    _p5_sw = _sim_num(5, [100, 150, 200, 250, 300], 5, 5, switch=("2026-12-18", 6, 5))
    _p5["stat"]["since"] = _p5_sw["stat"]["since"]
    _p8_sw = _sim_num(8, [120, 200, 280, 360, 440], 3, 5, switch=("2026-12-18", 5, 3))
    _p8["stat"]["since"] = _p8_sw["stat"]["since"]
except Exception as _e:
    print("跟踪切换模拟失败:", _e)

_track_rows = []
def _tk(name, sc):
    if not sc:
        return
    _track_rows.append({"name": name, "entries": sc.get("entries", 0),
                        "bets": sc.get("bets", 0), "hits": sc.get("hits", 0),
                        "pnl": sc.get("pnl", 0)})
if _t_stat and _t_stat.get("since"):
    _tk("10 号特码方案", _t_stat["since"])
if _b_stat and _b_stat.get("since"):
    _tk("20 号特码方案", _b_stat["since"])
if _p4:
    for _r in _p4["rows"]:
        _tk("三连肖 " + _r["trio"], _r.get("since"))
if _z4:
    for _r in _z4["rows"]:
        _tk("三肖中特 " + _r["trio"], _r.get("since"))
if _p4x:
    for _r in _p4x["rows"]:
        _tk("四连肖 " + _r["trio"], _r.get("since"))
for _np in (_p5, _p8):
    if _np:
        _tk(_np["name"], _np["stat"].get("since"))
_track = {"start": TRACK_START, "rows": _track_rows,
          "total": {"entries": sum(r["entries"] for r in _track_rows),
                    "bets": sum(r["bets"] for r in _track_rows),
                    "hits": sum(r["hits"] for r in _track_rows),
                    "pnl": sum(r["pnl"] for r in _track_rows)}}

# ---- 每日下单清单（供企业微信推送）----
_push = {"next_date": None, "next_expect": None, "items": [], "watch": [], "total": 0}
try:
    _push["next_date"] = _nd_date
    _push["next_expect"] = _nd_expect
    def _add(name, lv, stake, note=None, nums=None):
        _push["items"].append({"name": name, "lv": lv, "stake": int(stake),
                               "note": note or "", "nums": list(nums or [])})
        _push["total"] += int(stake)
    # 10 号 / 20 号
    if _t_status and _t_status.get("mode") == "bet":
        _add("10 号特码方案", _t_status["level"], _t_status["stake"],
             "10 个号 · 每号 %d 元" % round(_t_status["stake"] / 10), _t_picks_next)
    elif _t_status:
        _push["watch"].append("10 号特码方案（观察中）")
    if _b_status and _b_status.get("mode") == "bet":
        _add("20 号特码方案", _b_status["level"], _b_status["stake"],
             "20 个号 · 每号 %d 元" % round(_b_status["stake"] / 20), _b_picks_next)
    elif _b_status:
        _push["watch"].append("20 号特码方案（%s）" % _b_status.get("next_action", "观察中"))
    # 三连肖
    for _r in (_p4.get("rows") if _p4 else []):
        _s = _r.get("status") or {}
        if _s.get("mode") == "bet":
            _add("三连肖 %s" % _r["trio"], _s.get("level"), _s.get("stake"),
                 "三肖全中 · 号码 %d 个" % len(_r.get("nums", [])), _r.get("nums"))
    # 5 号 / 8 号
    for _np in (_p5, _p8):
        if not _np:
            continue
        _st = _np.get("status") or {}
        if _st.get("mode") == "bet":
            _add(_np["name"], _st.get("level"), _st.get("stake"),
                 "%d 个号 · 每号 %s 元" % (_np["N"], round(_st["stake"] / _np["N"], 1)),
                 _np.get("picks"))
    # 三肖中特（下一期 = 已下注档位 +1）
    if _z4:
        for _r in _z4.get("rows", []):
            _log = _r.get("log") or []
            _last = _log[-1] if _log else None
            _lad = _r.get("lad") or []
            if _last and _last.get("level") and not _last.get("hit"):
                _nlv = _last["level"] + 1
                _idx = _nlv - (Z_ENTRY + 1)
                if 0 <= _idx < len(_lad):
                    _add("三肖中特 %s" % _r["trio"], _nlv, _lad[_idx],
                         "12 个号 · 每号 %d 元" % round(_lad[_idx] / len(_r.get("nums", [1]))), _r.get("nums"))
                else:
                    _push["watch"].append("三肖中特 %s（本轮止损）" % _r["trio"])
            elif _last and _last.get("fire"):
                _add("三肖中特 %s" % _r["trio"], Z_ENTRY + 1, _lad[0] if _lad else 0,
                     "12 个号 · 每号 %d 元" % round((_lad[0] if _lad else 0) / 12), _r.get("nums"))
            else:
                _push["watch"].append("三肖中特 %s（已连黑 %d 期，满 %d 期进场）" % (_r["trio"], _r.get("cur", 0), Z_ENTRY))
    # 四连肖（20 起、每期 +5）
    if _p4x:
        for _r in _p4x.get("rows", []):
            _log = _r.get("log") or []
            _last = _log[-1] if _log else None
            _base, _step, _en = _p4x["base"], _p4x["step"], _p4x["entry"]
            if _last and _last.get("lv") and not _last.get("hit"):
                _nlv = _last["lv"] + 1
                _stake = _base + _step * (_nlv - 1)
                _add("四连肖 %s" % _r["trio"], _nlv, _stake, "四肖：%s" % _r["trio"], _r.get("nums"))
            elif _r.get("cur", 0) >= _en:
                _add("四连肖 %s" % _r["trio"], 1, _base, "四肖：%s" % _r["trio"], _r.get("nums"))
            else:
                _push["watch"].append("四连肖 %s（已连黑 %d 期，满 %d 期进场）" % (_r["trio"], _r.get("cur", 0), _en))
    # 复式三肖（20 起、每期 +20）
    if _p3f:
        for _r in _p3f.get("rows", []):
            _log = _r.get("log") or []
            _last = _log[-1] if _log else None
            _en = _r.get("entry") or _p3f["entry"]
            _base, _step = _p3f["base"], _p3f["step"]
            if _last and _last.get("lv") and not _last.get("hit"):
                _nlv = _last["lv"] + 1
                _add("复式三肖 %s" % _r["trio"], _nlv, _base + _step * (_nlv - 1),
                     "4 组三肖 · 每注 %d 元" % round((_base + _step * (_nlv - 1)) / 4), _r.get("nums"))
            elif _r.get("cur", 0) >= _en:
                _add("复式三肖 %s" % _r["trio"], 1, _base, "4 组三肖 · 每注 %d 元" % round(_base / 4), _r.get("nums"))
            else:
                _push["watch"].append("复式三肖 %s（已连黑 %d 期，满 %d 期进场）" % (_r["trio"], _r.get("cur", 0), _en))
    (ROOT / "data/daily_push.json").write_text(json.dumps(_push, ensure_ascii=False, indent=1), encoding="utf-8")
except Exception as _e:
    print("下单清单生成失败:", _e)

guest = {
    "track": _track,
    "updated": datetime.now().strftime("%Y-%m-%d %H:%M"),
    "n": n, "range": [dates[0], dates[-1]],
    "latest": draw_pack(draws[-1]),
    "recent15": [draw_pack(d) for d in draws[-15:]],
    "chi2": {"any": [round(chi2_any, 1), round(p_any, 3)], "sp": [round(chi2_sp, 1), round(p_sp, 3)]},
    "color": color_cnt, "zodiac": zodiac_cnt, "gaps": gaps, "pred": pred,
    "zl": _zl,
    "zl2": _zl2,
    "zl3": _zl3,
    "p4": _p4,
    "p4x": _p4x,
    "p3f": _p3f,
    "heat": _heat,
    "numPlans": [_p5, _p8],
    "z4": _z4,
    "sz": _sz,
    "planP": ({"trio": P_TRIO,
               "nums": [x for x in range(1, 50)
                        if ORD[(ZIDX[_yz_of(_nd_date)] - (x - 1)) % 12] in P_TRIO], "lad": P_LAD, "entry": P_ENTRY,
               "mult": P_MULT, "stat": _p_stat, "status": _p_status, "log": _p_log,
               "compare": _p_compare, "next_date": _nd_date, "next_expect": _nd_expect}),
    "planZ": ({"trio": _z_trio, "nums": _z_nums, "lad": Z_LAD, "entry": Z_ENTRY,
               "mult": Z_MULT, "stat": _z_stat, "status": _z_status, "log": _z_log,
               "compare": _z_compare, "next_date": _nd_date, "next_expect": _nd_expect}),
"planB": None,   # 20 号方案已下线
    "plan10": ({"picks": _t_picks_next, "lad": T_LAD, "entry": T_ENTRY, "entry20": T_ENTRY20, "first": 4,
                "mult": 3.6, "stat": _t_stat, "status": _t_status, "log": _t_log,
                "next_date": _nd_date, "next_expect": _nd_expect}
               if _t_picks_next else None),
    "real": ({"plan": real.get("plan"), "mode": real.get("mode", "ladder"),
              "strategy": real["strategy"],
              "bank0": real.get("bank0"), "ladder": real.get("ladder"),
              "min_profit": real.get("min_profit"),
              "watch": (_ws if (real and real.get("mode") == "watch") else None),
              "watchlog": _watchlog,
              "bets": real["bets"][-5:],
              "settled": sum(1 for b in real["bets"] if b["state"] != "pending"),
              "wins": sum(1 for b in real["bets"] if b.get("win")),
              "cum": sum(b["profit"] or 0 for b in real["bets"] if b["state"] != "pending"),
              "total_bets": len(real["bets"])} if real else None),
}
member_data = {
    "freq": [freq[i] for i in range(1, 50)],
    "expAny": round(exp_any, 1),
    "missing": missing,
    "draws": [draw_pack(d) for d in draws],
    "bt": backtest, "real": real,
}

raw = json.dumps(member_data, ensure_ascii=True).encode()
enc = bytes(b ^ ord(KEY[i % len(KEY)]) for i, b in enumerate(raw))
ENC = base64.b64encode(enc).decode()

HTML = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="referrer" content="no-referrer">
<title>数据档案馆</title>
<meta name="application-name" content="数据档案馆">
<meta name="apple-mobile-web-app-title" content="数据档案馆">
<meta property="og:title" content="数据档案馆">
<meta property="og:site_name" content="数据档案馆">
<style>
  :root{--bg:#f2f6fc;--panel:#ffffff;--line:#e3e9f3;--tx:#172033;--dim:#5f6b7f;
        --red:#d93a3a;--blue:#2563eb;--green:#1f9d5c;--gold:#b4801a;}
  *{box-sizing:border-box;margin:0;padding:0}
  body{background:linear-gradient(180deg,#f8fbff,#eef4fd 40%,#f2f6fc);color:var(--tx);font-family:"Microsoft YaHei",system-ui,sans-serif;line-height:1.6}
  .wrap{max-width:1100px;margin:0 auto;padding:16px;user-select:none}
  header h1{font-size:26px;margin:8px 0 2px}
  header .sub{color:var(--dim);font-size:13px}
  .grid{display:grid;grid-template-columns:1fr 1fr;gap:14px;margin-top:14px}
  @media(max-width:820px){.grid{grid-template-columns:1fr}}
  .card{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:18px;box-shadow:0 10px 26px -22px rgba(23,43,77,.55)}
  .card h2{font-size:15px;color:var(--gold);margin-bottom:10px}
  .balls{display:flex;gap:8px;flex-wrap:wrap;align-items:center}
  .ball{width:38px;height:38px;border-radius:50%;display:flex;align-items:center;justify-content:center;font-weight:700;color:#fff;font-size:15px}
  .ball.sm{width:26px;height:26px;font-size:12px}
    .ballwrap{display:inline-flex;flex-direction:column;align-items:center;gap:3px;margin-right:6px}
    .ballwrap .zod{font-size:11px;color:#8a94a8;line-height:1}
    .ballwrap.sm{gap:2px;margin-right:4px}
    .ballwrap.sm .zod{font-size:10px}
  .r{background:var(--red)}.b{background:var(--blue)}.g{background:var(--green)}
  .kpi{display:flex;gap:22px;flex-wrap:wrap;margin-top:6px}
  .kpi div{font-size:13px;color:var(--dim)}
  .kpi b{display:block;font-size:20px;color:var(--tx)}
  table{width:100%;border-collapse:collapse;font-size:13px}
  th,td{padding:6px 8px;border-bottom:1px solid var(--line);text-align:left}
  th{color:var(--dim);font-weight:400}
  .num{font-variant-numeric:tabular-nums}
  .pos{color:var(--red)}.neg{color:var(--green)}
  .chips{display:flex;gap:6px;flex-wrap:wrap;margin:4px 0}
  .chip{background:#f1f5fd;border:1px solid #dbe4f3;border-radius:16px;padding:2px 10px;font-size:13px}
  .legend{font-size:12px;color:var(--dim);margin-top:6px}
  .dot{display:inline-block;width:10px;height:10px;border-radius:50%;margin:0 4px 0 10px;vertical-align:middle}
  .muted{color:var(--dim);font-size:12px}
  footer{margin:26px 0 40px;color:var(--dim);font-size:12px}
  footer a{color:#7fb2e5}
  svg{width:100%;height:auto;display:block}
  #memberWrap{display:none}
  .lockcard{border:1px dashed #3a4152;border-radius:12px;padding:26px;margin-top:14px;text-align:center;color:var(--dim)}
  .lockcard .big{font-size:17px;color:var(--tx)}
  .lockcard .gold{color:var(--gold)}
  .login input{background:#0f1115;border:1px solid var(--line);border-radius:8px;color:var(--tx);padding:9px 12px;font-size:14px;width:220px}
  .login button{background:var(--gold);border:none;border-radius:8px;color:#1a1200;font-weight:700;padding:10px 18px;font-size:14px;margin-left:8px;cursor:pointer}
  #wm{position:fixed;right:10px;bottom:8px;font-size:11px;color:#555d6d;pointer-events:none;z-index:99}
  #mask{position:fixed;inset:0;display:none}

  /* ---- 方案卡片折叠（多米诺）+ 现代观感 ---- */
  .card h2{cursor:pointer;font-size:16px;letter-spacing:.4px;display:flex;align-items:center;gap:6px;user-select:none}
  .card h2 .foldTip{font-size:12px;font-weight:400;color:#8b93a1;margin-left:8px;transition:color .2s}
  .card h2:hover .foldTip{color:#d9a441}
  .tblWrap{overflow:hidden;transition:max-height .38s cubic-bezier(.33,1,.68,1);will-change:max-height}
  @keyframes rowIn{from{opacity:0;transform:translateY(-5px)}to{opacity:1;transform:none}}
  .card.open table tr:nth-child(n+5){animation:rowIn .3s ease both}
  body{background:radial-gradient(900px 520px at 10% -10%, rgba(217,164,65,.10), transparent 62%),
       radial-gradient(820px 520px at 95% -5%, rgba(74,144,217,.10), transparent 58%), #0d0f14;
       font-family:"PingFang SC","Microsoft YaHei",system-ui,-apple-system,sans-serif;-webkit-font-smoothing:antialiased}
  .wrap{max-width:1080px;padding:18px 16px 44px}
  header h1{font-size:28px;letter-spacing:.6px;background:linear-gradient(92deg,#3b82f6,#2563eb 55%,#1e40af);
       -webkit-background-clip:text;background-clip:text;color:transparent}
  .card{background:linear-gradient(180deg,rgba(30,34,44,.94),rgba(21,24,31,.94));
       border:1px solid rgba(255,255,255,.07);border-radius:18px;padding:20px;
       box-shadow:0 12px 34px -20px rgba(0,0,0,.95), inset 0 1px 0 rgba(255,255,255,.035);
       transition:transform .25s ease, box-shadow .25s ease, border-color .25s ease}
  .card:hover{transform:translateY(-1px);border-color:rgba(217,164,65,.24);
       box-shadow:0 18px 44px -24px rgba(0,0,0,1)}
  .chip{background:#20242e;border:1px solid rgba(255,255,255,.07);border-radius:999px;padding:3px 11px;
       transition:transform .15s ease, background .15s ease}
  .chip:hover{transform:translateY(-1px);background:#282d3a}
  table{font-size:13.5px}
  th,td{padding:9px 10px}
  table tr:hover{background:rgba(255,255,255,.025)}
  .pos{color:#ef6a6a}.neg{color:#4bd18b}

  /* ---- 动效层（依据 awesome-web-effects：进入揭示 / 透视倾斜与高光 / 呼吸光晕）---- */
  body::before{content:'';position:fixed;inset:-20% -10% auto -10%;height:70vh;pointer-events:none;z-index:0;
    background:radial-gradient(60% 60% at 30% 20%, rgba(217,164,65,.10), transparent 70%),
               radial-gradient(50% 50% at 75% 10%, rgba(74,144,217,.09), transparent 70%);
    filter:blur(6px);animation:breathe 14s ease-in-out infinite alternate}
  @keyframes breathe{from{transform:translate3d(-1%,0,0) scale(1)}to{transform:translate3d(1%,1%,0) scale(1.05)}}
  .wrap{position:relative;z-index:1}
  .card{position:relative;overflow:hidden;transform:perspective(1100px) rotateX(var(--rx,0deg)) rotateY(var(--ry,0deg)) translateY(var(--ty,0px));
        transition:transform .18s ease-out, box-shadow .25s ease, border-color .25s ease}
  .card::after{content:'';position:absolute;inset:0;pointer-events:none;opacity:0;transition:opacity .3s;
        background:radial-gradient(340px circle at var(--mx,50%) var(--my,50%), rgba(217,164,65,.16), transparent 62%)}
  .card:hover{--ty:-2px}
  .card:hover::after{opacity:1}
  .card.pre{opacity:0;filter:blur(3px)}
  .card.reveal{animation:fadeUp .62s cubic-bezier(.33,1,.68,1)}
  @keyframes fadeUp{from{opacity:0;filter:blur(3px)}to{opacity:1;filter:none}}
  #toTop{position:fixed;right:16px;bottom:18px;width:44px;height:44px;border-radius:50%;border:1px solid #dbe4f3;
        background:#fff;color:#2563eb;font-size:18px;cursor:pointer;opacity:0;pointer-events:none;
        transition:opacity .3s, transform .3s;z-index:50;backdrop-filter:blur(6px)}
  #toTop.show{opacity:1;pointer-events:auto}
  #toTop:hover{transform:translateY(-2px)}

  #planArea{display:flex;flex-direction:column;gap:14px;margin-top:14px}
  #planArea>.card{margin-top:0 !important}
  /* ---- 移动端适配 ---- */
  html,body{max-width:100%;overflow-x:hidden}
  .tblWrap{overflow-x:auto;overflow-y:hidden;-webkit-overflow-scrolling:touch}
  @media (max-width: 640px){
    html,body{width:100%;overflow-x:hidden}
    .wrap{width:100%;max-width:100%;padding:12px 10px 36px;overflow-x:hidden}
    .card{width:100%;max-width:100%}
    header .sub{overflow-wrap:anywhere;word-break:break-word}
    header h1{font-size:22px}
    header .sub{font-size:11px;line-height:1.5}
    .card{padding:14px 12px;border-radius:14px}
    .card h2{font-size:14px;line-height:1.45;flex-wrap:wrap}
    .card h2 .foldTip{display:block;width:100%;margin-left:0;font-size:11px}
    .legend,.muted{font-size:11px;line-height:1.5}
    .chips{gap:5px}
    .chip{font-size:12px;padding:2px 8px}
    .ball{width:32px;height:32px;font-size:13px}
    .ball.sm{width:24px;height:24px;font-size:11px}
    .kpi{gap:14px}
    .kpi b{font-size:16px}
    .card, .card div, .card p, .card span, .card b, .card i{overflow-wrap:anywhere;word-break:break-word}
    .card h2{overflow-wrap:anywhere}
    /* 表格改为竖向卡片，避免横向溢出 */
    .card table{display:block;width:100%;min-width:0;font-size:12.5px}
    .card table tr{display:grid;grid-template-columns:1fr 1fr;gap:3px 10px;
                   padding:9px 0;border-bottom:1px solid var(--line)}
    .card table tr:first-child{display:none}
    .card table td{border:0;padding:0;white-space:normal;overflow-wrap:anywhere}
    .card table td::before{color:#8b93a1;margin-right:5px}
    .card table td:nth-child(1)::before{content:"日期 "}
    .card table td:nth-child(2)::before{content:"期号 "}
    .card table td:nth-child(3)::before{content:"特码 "}
    .card table td:nth-child(4)::before{content:"策略 "}
    .card table td:nth-child(5)::before{content:"状态 "}
    .card table td:nth-child(6)::before{content:"金额 "}
    .card table td:nth-child(7)::before{content:"结果 "}
    .card table td:nth-child(7){grid-column:1 / -1}
    .card.collapsed .tblWrap{max-height:none !important;overflow:visible}
    .card.collapsed table tr:nth-child(n+5){display:none}
    .kpi{flex-wrap:wrap}
    .grid{gap:10px;margin-top:10px}
    .card[style*="margin-top:14px"]{margin-top:10px !important}
    #toTop{right:12px;bottom:14px;width:40px;height:40px;font-size:16px}
  }
  @media (max-width: 380px){
    table{min-width:460px;font-size:11px}
    .card h2{font-size:13px}
  }

  /* ---- 亮色主题微调 ---- */
  body{background:radial-gradient(900px 520px at 8% -12%, rgba(37,99,235,.10), transparent 62%),
       radial-gradient(820px 520px at 96% -8%, rgba(180,128,26,.08), transparent 58%), #f5f8fe !important;
       color:#172033}
  body::before{opacity:.9}
  .card{background:linear-gradient(180deg,#ffffff,#fbfdff);border:1px solid #e3e9f3;
        box-shadow:0 12px 30px -24px rgba(23,43,77,.6), inset 0 1px 0 #fff}
  .card:hover{border-color:#c7d7f2;box-shadow:0 16px 36px -26px rgba(23,43,77,.7)}
  .card::after{background:radial-gradient(340px circle at var(--mx,50%) var(--my,50%), rgba(37,99,235,.10), transparent 62%)}
  body::before{background:radial-gradient(60% 60% at 25% 10%, rgba(37,99,235,.10), transparent 70%),
               radial-gradient(50% 50% at 80% 0%, rgba(180,128,26,.10), transparent 70%)}
  th{color:#6b7789}
  th,td{border-bottom:1px solid #eef2f9}
  table tr:hover{background:rgba(37,99,235,.04)}
  .rownow{background:rgba(37,99,235,.07)}
  .pos{color:#d93a3a}.neg{color:#1f9d5c}
  .legend,.muted,footer{color:#55637a}
  .kpi b{color:#172033}
  .card h2{color:#1e4fbf}
  .card h2 .foldTip{color:#7a8699}
  header .sub{color:#64708a}
  .chip{background:#f1f5fd;border:1px solid #dbe4f3;color:#1b2437}
  .chip:hover{background:#e6effd;color:#12326e}
  .ballwrap .zod{color:#6b7789}
  .foldTip{transition:color .2s}
  .card h2:hover .foldTip{color:#1e4fbf}
  #toTop{box-shadow:0 8px 18px -10px rgba(23,43,77,.5)}

  /* ---- 载入遮罩 / 骨架 ---- */
  #bootMask{position:fixed;inset:0;z-index:999;display:flex;align-items:center;justify-content:center;
    background:linear-gradient(180deg,#f8fbff,#eef4fd);transition:opacity .35s ease}
  #bootMask.hide{opacity:0;pointer-events:none}
  .bootCard{display:flex;flex-direction:column;align-items:center;gap:14px;padding:26px 34px;
    background:#fff;border:1px solid #e3e9f3;border-radius:18px;box-shadow:0 20px 50px -30px rgba(23,43,77,.6)}
  .bootTxt{color:#5f6b7f;font-size:13px}
  .spinner{width:30px;height:30px;border-radius:50%;border:3px solid #dbe6f7;border-top-color:#2563eb;
    animation:spin .8s linear infinite}
  @keyframes spin{to{transform:rotate(360deg)}}
  .bootErr{color:#d93a3a;font-size:14px;margin-bottom:6px}
  .bootBtn{margin-top:4px;border:1px solid #2563eb;background:#2563eb;color:#fff;border-radius:10px;
    padding:8px 18px;font-size:14px;cursor:pointer}
  .bootBtn:hover{background:#1d4ed8}

  /* ---- 最新开奖两栏 ---- */
  .latestGrid{display:grid;grid-template-columns:1.12fr .88fr;gap:22px;align-items:start}
  .latestSide{border-left:1px dashed #dfe7f4;padding-left:22px}
  .sideLabel{font-size:12px;color:#6b7789;letter-spacing:.3px}
  .countdown{margin-top:6px;font-size:13px;color:#4a566b}
  .countdown b{color:#b4801a}
  @media (max-width:820px){
    .latestGrid{grid-template-columns:1fr;gap:16px}
    .latestSide{border-left:0;border-top:1px dashed #dfe7f4;padding-left:0;padding-top:14px}
  }
  /* ---- 折叠提示胶囊 ---- */
  .card .foldTip{position:absolute;top:16px;right:16px;margin:0;padding:3px 10px;border-radius:999px;
    border:1px solid #dbe4f3;background:#f4f8ff;color:#5b6b86;font-size:11px;line-height:1.6;
    transition:background .2s,color .2s,border-color .2s}
  .card:hover .foldTip{background:#e8f0fd;border-color:#c7d7f2;color:#1e4fbf}
  .card h2{padding-right:104px}
  @media (max-width:640px){ .card h2{padding-right:84px} .card .foldTip{top:12px;right:12px;font-size:10px;padding:2px 8px} }

  /* ---- 锚点导航 ---- */
  html{scroll-behavior:smooth}
  .anchorNav{position:sticky;top:0;z-index:30;display:flex;gap:8px;overflow-x:auto;padding:10px 0 8px;
    margin-top:10px;background:rgba(245,248,254,.92);backdrop-filter:blur(8px);
    border-bottom:1px solid rgba(219,228,243,.9);scrollbar-width:none}
  .anchorNav::-webkit-scrollbar{display:none}
  .anchorNav a{flex:0 0 auto;font-size:12.5px;color:#4a566b;text-decoration:none;padding:5px 12px;
    border:1px solid #dbe4f3;border-radius:999px;background:#fff;transition:all .18s}
  .anchorNav a:hover{color:#1e4fbf;border-color:#c7d7f2;background:#eef4ff}
  .card[id]{scroll-margin-top:66px}
  /* ---- 桌面表格列宽收紧 ---- */
  @media (min-width:641px){
    .card table:has(th:nth-child(7)){table-layout:fixed;width:100%}
    .card table:has(th:nth-child(7)) th:nth-child(1),.card table:has(th:nth-child(7)) td:nth-child(1){width:13%}
    .card table:has(th:nth-child(7)) th:nth-child(2),.card table:has(th:nth-child(7)) td:nth-child(2){width:13%}
    .card table:has(th:nth-child(7)) th:nth-child(3),.card table:has(th:nth-child(7)) td:nth-child(3){width:8%}
    .card table:has(th:nth-child(7)) th:nth-child(4),.card table:has(th:nth-child(7)) td:nth-child(4){width:24%}
    .card table:has(th:nth-child(7)) th:nth-child(5),.card table:has(th:nth-child(7)) td:nth-child(5){width:14%}
    .card table:has(th:nth-child(7)) th:nth-child(6),.card table:has(th:nth-child(7)) td:nth-child(6){width:14%;text-align:right}
    .card table:has(th:nth-child(7)) th:nth-child(7),.card table:has(th:nth-child(7)) td:nth-child(7){width:14%}
  }

  /* ---- 冷热着色 ---- */
  .chip.num.hot{border-color:#f0b3ae;background:#fdeeea;color:#c23b30;font-weight:600}
  .chip.num.cold{border-color:#b9d0f5;background:#eef4ff;color:#2f6bd6;font-weight:600}
  .rownow td:first-child{box-shadow:inset 3px 0 0 #2563eb}
  /* ---- 深色模式 ---- */
  .modeBtn{position:fixed;right:18px;bottom:78px;z-index:60;width:44px;height:44px;border-radius:50%;
    border:1px solid #dbe4f3;background:#fff;color:#3a4760;font-size:19px;cursor:pointer;
    box-shadow:0 8px 24px -12px rgba(23,43,77,.55);display:flex;align-items:center;justify-content:center}
  .modeBtn:hover{border-color:#c7d7f2;background:#f4f8ff}
  body.dark{background:#0e141d !important;color:#c3cee0 !important}
  body.dark #bootMask{background:linear-gradient(180deg,#0e141d,#131b26)}
  body.dark .bootCard{background:#151d2a;border-color:#243044}
  body.dark .card{background:linear-gradient(160deg,#151d2a,#121924) !important;border-color:#243044 !important;
    box-shadow:0 18px 40px -30px rgba(0,0,0,.9)}
  body.dark .card h2,body.dark header h1{color:#7fb0ff !important}
  body.dark .legend,body.dark .muted,body.dark footer,body.dark .sideLabel{color:#8b99ad !important}
  body.dark .anchorNav{background:rgba(14,20,29,.92);border-bottom-color:#243044}
  body.dark .anchorNav a{background:#151d2a;border-color:#2a3a52;color:#9fb0c8}
  body.dark .anchorNav a:hover{background:#1b2740;border-color:#3a5378;color:#9fc4ff}
  body.dark .chip{background:#1b2434;border-color:#2a3a52;color:#c3cee0}
  body.dark .chip.num.hot{background:#3a1f1c;border-color:#7a3b33;color:#ff9d92}
  body.dark .chip.num.cold{background:#16233a;border-color:#2f4a75;color:#8fb8ff}
  body.dark .card table th{color:#8b99ad}
  body.dark .card table td,body.dark .card table th{border-color:#243044}
  body.dark .card table tr:nth-child(even){background:#131b26}
  body.dark .rownow{background:#1b2740 !important}
  body.dark .rownow td:first-child{box-shadow:inset 3px 0 0 #3b82f6}
  body.dark .pos{color:#f87171}
  body.dark .neg{color:#4ade80}
  body.dark .foldTip{background:#1b2434;border-color:#2a3a52;color:#9fb0c8}
  body.dark .modeBtn{background:#151d2a;border-color:#2a3a52;color:#c3cee0}

  /* ---- 可买入筛选 ---- */
  #planArea.filterBuy .card[data-has="0"]{display:none}
  .anchorNav a.on{background:#1e4fbf;border-color:#1e4fbf;color:#fff}
  .anchorNav a.on:hover{background:#1b46a8;color:#fff}
  body.dark .anchorNav a.on{background:#2563eb;border-color:#2563eb;color:#fff}
</style>
</head>
<body>
<button id="modeBtn" class="modeBtn" title="切换深色/浅色" aria-label="切换深色/浅色">🌙</button>
<script>
(function(){
  try{
    var t=localStorage.getItem('theme');
    if(t==='dark'){document.body.classList.add('dark');}
  }catch(e){}
  document.addEventListener('click',function(ev){
    var b=ev.target.closest&&ev.target.closest('#modeBtn');
    if(!b) return;
    var dark=document.body.classList.toggle('dark');
    b.textContent = dark ? '☀️' : '🌙';
    try{ localStorage.setItem('theme', dark?'dark':'light'); }catch(e){}
  });
  document.addEventListener('DOMContentLoaded',function(){
    var b=document.getElementById('modeBtn');
    if(b) b.textContent = document.body.classList.contains('dark') ? '☀️' : '🌙';
  });
})();
</script>
<div id="bootMask">
  <div class="bootCard">
    <div class="spinner"></div>
    <div class="bootTxt">正在加载数据…</div>
  </div>
</div>
<div class="wrap">
  <header>
    <h1>数据档案馆</h1>
  </header>

  <nav class="anchorNav">
    <a href="#planArea" id="filterBuy">可买入方案</a>
    <a href="#card10">10 号</a>
    <a href="#cardNum8">8 号</a>
    <a href="#cardNum5">5 号</a>
    <a href="#cardP4">三连肖</a>
    <a href="#cardTrack">整站跟踪</a>
  </nav>


    <div class="card" id="cardLatest" style="margin-top:14px">
    <h2>最新开奖</h2>
    <div class="latestGrid">
      <div id="latest"></div>
      <div class="latestSide">
        <div class="sideLabel">下一期参考（纯统计娱乐）</div>
        <div class="chips" id="pFlag" style="margin-top:8px"></div>
        <div class="sideLabel" style="margin-top:18px">距下期开奖</div>
        <div class="countdown">每天 <b>21:32:50</b> 开奖 · 本站自动刷新 <b id="cd">--:--:--</b></div>
      </div>
    </div>
  </div>

  <div id="planArea">
  <div class="card" id="card10" data-plan="1" style="margin-top:14px">
    <h2>🥇 10 号特码方案</h2>
    <div class="muted" id="pTStatus" style="margin-top:2px"></div>
    <div class="muted">本期参考 10 号</div>
    <div class="chips" id="p10c" style="margin-top:6px"></div>
    <div id="planLedger" style="margin-top:10px"></div>
  </div>

  </div>


  <div class="card" id="cardTrack" style="margin-top:14px">
    <h2>整站跟踪 · 自 2026-12-10 起模拟买卖</h2>
    <div class="legend" id="tkSum"></div>
    <div id="tkTable" style="margin-top:10px"></div>
    <div class="legend" id="tkNote" style="margin-top:10px"></div>
  </div>

<script>
// ---- 已删除区块的占位保护（找不到元素时返回哑对象，避免整页脚本中断）----
(function(){
  var _orig = document.getElementById.bind(document);
  function _ctx(){var n=function(){};return {clearRect:n,fillRect:n,beginPath:n,closePath:n,moveTo:n,lineTo:n,stroke:n,fill:n,arc:n,fillText:n,strokeText:n,save:n,restore:n,setLineDash:n,translate:n,scale:n,rotate:n,drawImage:n,measureText:function(){return {width:0};},createLinearGradient:function(){return {addColorStop:n};},createRadialGradient:function(){return {addColorStop:n};}};}
  function _dummy(){return {style:{},classList:{add:function(){},remove:function(){},toggle:function(){},contains:function(){return false;}},
    innerHTML:'',textContent:'',value:'',dataset:{},children:[],childNodes:[],disabled:false,
    addEventListener:function(){},removeEventListener:function(){},appendChild:function(){},removeChild:function(){},
    setAttribute:function(){},getAttribute:function(){return null;},focus:function(){},click:function(){},
    querySelector:function(){return null;},querySelectorAll:function(){return [];},
    getContext:function(){return _ctx();},getBoundingClientRect:function(){return {width:0,height:0,left:0,top:0};}};}
  document.getElementById = function(id){ return _orig(id) || _dummy(); };
})();

var G = null;
var ENC = "__ENC__";
function __bootG(){
var KH = "__KHA__" + "__KHB__";
var HASHES = __HASHES__;
var K1 = "__K1__", K2 = "__K2__";var CMAP = {"红波":"r","蓝波":"b","绿波":"g"};
var CVAL = {"红波":"#e05252","蓝波":"#4a90d9","绿波":"#3aa76d"};
var RED = new Set([1,2,7,8,12,13,18,19,23,24,29,30,34,35,40,45,46]);
var BLU = new Set([3,4,9,10,14,15,20,25,26,31,36,37,41,42,47,48]);

function sha256(msg){
  function rotr(x,n){return ((x>>>n)|(x<<(32-n)))>>>0;}
  var K=[0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5,0x3956c25b,0x59f111f1,0x923f82a4,0xab1c5ed5,
         0xd807aa98,0x12835b01,0x243185be,0x550c7dc3,0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174,
         0xe49b69c1,0xefbe4786,0x0fc19dc6,0x240ca1cc,0x2de92c6f,0x4a7484aa,0x5cb0a9dc,0x76f988da,
         0x983e5152,0xa831c66d,0xb00327c8,0xbf597fc7,0xc6e00bf3,0xd5a79147,0x06ca6351,0x14292967,
         0x27b70a85,0x2e1b2138,0x4d2c6dfc,0x53380d13,0x650a7354,0x766a0abb,0x81c2c92e,0x92722c85,
         0xa2bfe8a1,0xa81a664b,0xc24b8b70,0xc76c51a3,0xd192e819,0xd6990624,0xf40e3585,0x106aa070,
         0x19a4c116,0x1e376c08,0x2748774c,0x34b0bcb5,0x391c0cb3,0x4ed8aa4a,0x5b9cca4f,0x682e6ff3,
         0x748f82ee,0x78a5636f,0x84c87814,0x8cc70208,0x90befffa,0xa4506ceb,0xbef9a3f7,0xc67178f2];
  var H=[0x6a09e667,0xbb67ae85,0x3c6ef372,0xa54ff53a,0x510e527f,0x9b05688c,0x1f83d9ab,0x5be0cd19];
  var bytes=[],i,t;
  for(i=0;i<msg.length;i++){var c0=msg.charCodeAt(i);if(c0>127)return null;bytes.push(c0);}
  var bitLen=bytes.length*8;
  bytes.push(0x80);
  while(bytes.length%64!==56)bytes.push(0);
  bytes.push(0,0,0,0,(bitLen>>>24)&255,(bitLen>>>16)&255,(bitLen>>>8)&255,bitLen&255);
  var W=new Array(64);
  for(var off=0;off<bytes.length;off+=64){
    for(t=0;t<16;t++)W[t]=((bytes[off+4*t]<<24)|(bytes[off+4*t+1]<<16)|(bytes[off+4*t+2]<<8)|bytes[off+4*t+3])>>>0;
    for(t=16;t<64;t++){
      var x=W[t-15],y=W[t-2];
      W[t]=(W[t-16]+((rotr(x,7)^rotr(x,18)^(x>>>3))>>>0)+W[t-7]+((rotr(y,17)^rotr(y,19)^(y>>>10))>>>0))>>>0;
    }
    var a=H[0],b=H[1],c2=H[2],d=H[3],e=H[4],f=H[5],g=H[6],h=H[7];
    for(t=0;t<64;t++){
      var t1=(h+((rotr(e,6)^rotr(e,11)^rotr(e,25))>>>0)+((e&f)^(~e&g))+K[t]+W[t])>>>0;
      var t2=(((rotr(a,2)^rotr(a,13)^rotr(a,22))>>>0)+((a&b)^(a&c2)^(b&c2)))>>>0;
      h=g;g=f;f=e;e=(d+t1)>>>0;d=c2;c2=b;b=a;a=(t1+t2)>>>0;
    }
    H[0]=(H[0]+a)>>>0;H[1]=(H[1]+b)>>>0;H[2]=(H[2]+c2)>>>0;H[3]=(H[3]+d)>>>0;
    H[4]=(H[4]+e)>>>0;H[5]=(H[5]+f)>>>0;H[6]=(H[6]+g)>>>0;H[7]=(H[7]+h)>>>0;
  }
  var out='';
  for(t=0;t<8;t++)out+=('00000000'+H[t].toString(16)).slice(-8);
  return out;
}
function pad2(x){return String(x).padStart(2,'0');}
function ball(num,color,small){
  return '<span class="ball '+(small?'sm ':'')+CMAP[color]+'">'+pad2(num)+'</span>';
}
function chips(id,nums){
  document.getElementById(id).innerHTML=nums.map(function(x){return '<span class="chip num">'+pad2(x)+'</span>';}).join('');
}

// ================= 游客区 =================
document.getElementById('sample').textContent=G.n+' 期（'+G.range[0]+' ~ '+G.range[1]+'）';
var L=G.latest;
chips('pFlag',G.pred.flagship);
document.getElementById('latest').innerHTML=
  '<div class="muted">第 '+L.e+' 期 · '+L.d+' · 每天 21:32 开奖</div>'+
  '<div class="balls" style="margin-top:8px">'+L.n.map(function(x,i){return '<span class="ballwrap">'+ball(x,L.c[i])+'<span class="zod">'+(L.z[i]||'')+'</span></span>';}).join('')+'</div>'+
  '<div class="balls" style="margin-top:10px"><span class="muted" style="margin-right:6px">特码</span>'+
  ball(L.s,L.sc)+'<span class="muted">'+L.sc+' · '+L.sz+'</span></div>'+
  '<div class="muted" style="margin-top:10px">最近 15 期特码走势：'+G.recent15.map(function(d){return pad2(d.s);}).join(' → ')+'</div>';

var kpi=document.getElementById('kpis');
function kpiItem(l,v,s){kpi.innerHTML+='<div>'+l+'<b>'+v+'</b><span class="muted">'+s+'</span></div>';}
kpiItem('全部位置均匀性','p = '+G.chi2.any[1],'卡方 '+G.chi2.any[0]+'（df=48）');
kpiItem('特码均匀性','p = '+G.chi2.sp[1],'卡方 '+G.chi2.sp[0]);
kpiItem('理论中奖率','20.4%','10/49，任何算法都改变不了');
kpiItem('日投 20 元的期望盈亏','-1.23 元/期','赔率 46：46/49-1 = 6.12% 抽水');
document.getElementById('cz').innerHTML=
  Object.entries(G.color).map(function(p){return '<span style="color:'+CVAL[p[0]]+'">'+p[0]+' '+p[1]+'</span>';}).join(' ｜ ')+
  '<br>生肖: '+Object.entries(G.zodiac).sort(function(a,b){return b[1]-a[1];}).map(function(p){return p[0]+' '+p[1];}).join(' · ');
document.getElementById('gapNote').innerHTML='数据断档：'+
  G.gaps.map(function(g){return g.from+' → '+g.to+'（缺 '+g.days+' 天）';}).join('；')+
  '。<b class="neg">天天开奖的彩种连续近两个月停开，是"非官方"最直观的注脚。</b>';

// ---- 10 号方案 明细 ----
(function(){
  var p=G.plan10; if(!p)return;
  var st=p.status;
  var stopAmt=p.lad.reduce(function(a,b){return a+b;},0);
  var L='<table><tr><th>日期</th><th>期号</th><th>特码</th><th>10 号策略</th><th>当时状态</th><th>建议买入金额</th><th>结果</th></tr>';
  var _fire=(st.mode!=='bet'&&st.misses>=st.need);
  var pst,amt,pres;
  if(st.mode==='bet'){ pst='第 '+st.level+' 注'; amt=st.stake; pres='<span style="color:#d9a441">待开奖</span>'; }
  else if(_fire){ pst='买入（第 '+(p.entry+1)+' 注）'; amt=p.lad[0]; pres='<span style="color:#d9a441">待开奖</span>'; }
  else { pst='观察'; amt='—'; pres='<span class="muted">不买</span>'; }
  L+='<tr class="rownow"><td class="num">'+p.next_date+'</td><td class="num">'+p.next_expect+
     '</td><td style="color:#d9a441">待开</td><td class="muted">待开</td><td>'+pst+'</td><td class="num">'+amt+'</td><td>'+pres+'</td></tr>';
  p.log.slice().reverse().forEach(function(r){
    var lv=r.level?('第 '+r.level+' 注'):'观察';
    var res=r.level?(r.hit?'<span class="pos">命中 +'+r.pnl+'</span>':'<span class="neg">没中 −'+r.stake+'</span>')
      :'<span class="muted">不买</span>';
    L+='<tr><td class="num">'+r.d+'</td><td class="num">'+r.e+'</td><td class="num">'+pad2(r.s)+'</td>'+
       '<td>'+(r.hit?'<span class="pos">命中</span>':'<span class="neg">没中</span>')+'</td><td>'+lv+
       '</td><td class="num">'+(r.stake||'—')+'</td><td>'+res+'</td></tr>';
  });
  document.getElementById('planLedger').innerHTML=L+'</table>';
})();

// ---- 庄家心理学 ----
(function(){
  var pk=document.getElementById('psyKpi');
  function pi(l,v,s){pk.innerHTML+='<div>'+l+'<b>'+v+'</b><span class="muted">'+s+'</span></div>';}
  var p20=Math.pow(39/49,20);
  pi('庄家抽水率','6.12%','46 = 49 × 0.939，写死在赔率里');
  pi('若日投注池 100 万','庄家日赚 6.12 万','大数定律：池子越大，利润率越平');
  pi('散户日投 20 元的期望','-449 元/年','0.0408 × 20 × 365');
  pi('连续 20 天颗粒无收',''+(p20*100).toFixed(1)+'%','全样本里期望出现 ≈'+Math.round(G.n*p20*(39/49))+' 次——倍投杀手');
  var rows=[
    ['你追「41 已遗漏 126 期，该出了」','固定赔率不因遗漏改变：遗漏 126 期和 1 期的票一个价','追冷 = 原价买随机票，抽水照付'],
    ['你连红加注，「手感来了」','投注额翻倍，抽水同比例翻倍','你的火热手感是庄家的成交量'],
    ['你连黑 10 期后倍投','限红与你的本金卡死指数增长','庄家资金无限，你的不是'],
    ['你 +74 立刻拿奖金再买 94','「庄家的钱」标签让你免痛续注','刚赢的方差立刻还给数学'],
    ['你每晚研究走势图再下单','免费走势图 & 冷热榜是最强的推销员','你 21:32 准时打卡上贡'],
  ];
  var t='<table><tr><th>你的动作</th><th>庄家的对策</th><th>结局</th></tr>';
  rows.forEach(function(r){t+='<tr><td>'+r[0]+'</td><td>'+r[1]+'</td><td class="muted">'+r[2]+'</td></tr>';});
  document.getElementById('psyTable').innerHTML=t+'</table>';
})();

// ================= 会员区 =================
function memberHTML(){
  return '<div class="card" style="margin-top:14px"><h2>号码出现频率（全部 7 个位置，虚线 = 期望值）</h2><div id="freqChart"></div></div>'+
  '<div class="card" style="margin-top:14px"><h2>特码遗漏（距上次开出的期数）</h2><div id="missChart"></div></div>'+
  '<div class="card" style="margin-top:14px"><h2>算法擂台：15 种算法交叉回测 · 每天 10 个特码号 × 2 元，押 1 赔 46（本金 500 元）</h2><div id="btTable"></div>'+
  '<h2 style="margin-top:18px">样本外验证：上半场冠军 → 下半场表现</h2><div id="oosTable"></div>'+
  '<h2 style="margin-top:18px">资金曲线（线性刻度，粗线 = 保本 500 元，中途断线 = 爆仓出局）</h2><div id="eqChart"></div><div class="legend" id="btNote"></div></div>'+
  '<div class="card" style="margin-top:14px"><h2>实票完整账本 <span id="realFull"></span></h2><div id="realTable2"></div></div>'+
  '<div class="card" style="margin-top:14px"><h2>开奖记录（最近 <span id="tblN"></span> 期）</h2><div id="tbl"></div></div>';
}
function bars(vals,colors,expected,height){
  var W=1060,H=height||240,P=24,max=Math.max.apply(null,vals.concat(expected?[expected]:[]))*1.08;
  var bw=(W-P*2)/vals.length;
  var s='<svg viewBox="0 0 '+W+' '+H+'" xmlns="http://www.w3.org/2000/svg">';
  if(expected){var yE=H-24-(expected/max)*(H-48);
    s+='<line x1="'+P+'" y1="'+yE+'" x2="'+(W-P)+'" y2="'+yE+'" stroke="#9aa3b2" stroke-dasharray="5,5" stroke-width="1"/>';}
  vals.forEach(function(v,i){
    var h=(v/max)*(H-48),x=P+i*bw+bw*0.12;
    s+='<rect x="'+x.toFixed(1)+'" y="'+(H-24-h).toFixed(1)+'" width="'+(bw*0.76).toFixed(1)+'" height="'+h.toFixed(1)+'" fill="'+(colors?colors(i):'#4a90d9')+'" rx="1"><title>'+(i+1)+': '+v+'</title></rect>';
    s+='<text x="'+(x+bw*0.38).toFixed(1)+'" y="'+(H-8)+'" font-size="10" fill="#9aa3b2" text-anchor="middle">'+(i+1)+'</text>';
  });
  return s+'</svg>';
}
function renderMember(D){
  var wColor=function(i){var v=i+1;return RED.has(v)?CVAL['红波']:BLU.has(v)?CVAL['蓝波']:CVAL['绿波'];};
  document.getElementById('freqChart').innerHTML=bars(D.freq,wColor,D.expAny,260);
  var maxMiss=Math.max.apply(null,D.missing);
  document.getElementById('missChart').innerHTML=bars(D.missing,function(i){return D.missing[i]>maxMiss*0.7?'#d9a441':'#5b6577';},null,220);

  var runs=D.bt.runs;
  function fmtP(v){return v==null?'爆仓':(v>=0?'+':'')+v.toLocaleString();}
  var t='<table><tr><th>算法</th><th>门派</th><th>中奖率</th><th>盈亏</th><th>最大回撤</th><th>最长连黑</th><th>爆仓日</th><th>上半场</th><th>下半场</th></tr>';
  runs.forEach(function(r){
    t+='<tr><td>'+r.name+'</td><td>'+r.cat+'</td><td class="num">'+(r.win_rate*100).toFixed(1)+'%</td>'+
       '<td class="num '+(r.profit>=0?'pos':'neg')+'">'+fmtP(r.profit)+'</td>'+
       '<td class="num">'+r.max_drawdown.toLocaleString()+'</td><td class="num">'+r.worst_loss_streak+'</td>'+
       '<td>'+(r.ruin_date||'—')+'</td><td class="num">'+fmtP(r.half1_profit)+'</td><td class="num">'+fmtP(r.half2_profit)+'</td></tr>';
  });
  document.getElementById('btTable').innerHTML=t+'</table>';
  var o='<table><tr><th>上半场冠军</th><th>上半场盈亏</th><th>下半场（样本外）</th></tr>';
  D.bt.oos_top3.forEach(function(x){o+='<tr><td>'+x.name+'（'+x.cat+'）</td><td class="num">'+fmtP(x.half1)+'</td><td class="num '+(x.half2==null?'':(x.half2>=0?'pos':'neg'))+'">'+fmtP(x.half2)+'</td></tr>';});
  document.getElementById('oosTable').innerHTML=o+'</table>';

  (function(){
    var W=1060,H=360,P=56,lo=0,hi=D.bt.rule.bank0;
    runs.forEach(function(r){r.equity.forEach(function(p){if(p.equity!=null){lo=Math.min(lo,p.equity);hi=Math.max(hi,p.equity);}});});
    var N=runs[0].equity.length;
    var cols=['#4a90d9','#e05252','#3aa76d','#d9a441','#9a6dd9','#d96d9a','#6dd9c9','#8a8f9c','#c98a4a','#4a6dd9','#6dd94a','#d94a9a','#4ad9c9','#c9c94a','#7a7aff'];
    var y=function(v){return H-30-((v-lo)/(hi-lo))*(H-60);};
    var s='<svg viewBox="0 0 '+W+' '+H+'" xmlns="http://www.w3.org/2000/svg">';
    [lo,0,D.bt.rule.bank0,hi].forEach(function(v){
      s+='<line x1="'+P+'" y1="'+y(v)+'" x2="'+(W-16)+'" y2="'+y(v)+'" stroke="#262b36" stroke-width="'+(v===D.bt.rule.bank0?1.6:0.6)+'"/>'+
         '<text x="'+(P-6)+'" y="'+(y(v)+4)+'" font-size="10" fill="#9aa3b2" text-anchor="end">'+Math.round(v)+'</text>';
    });
    runs.forEach(function(r,ri){
      var pts='',pen=false;
      r.equity.forEach(function(p,i){if(p.equity==null)return;
        var x=P+(i/N)*(W-P-16);pts+=(pen?'L':'M')+x.toFixed(1)+' '+y(p.equity).toFixed(1)+' ';pen=true;});
      s+='<path d="'+pts+'" fill="none" stroke="'+cols[ri%15]+'" stroke-width="1.3"/>';
    });
    s+='</svg>';
    var lg='';
    runs.forEach(function(r,ri){lg+='<span class="dot" style="background:'+cols[ri%15]+'"></span>'+r.name;});
    document.getElementById('eqChart').innerHTML=s+'<div class="legend">'+lg+'</div>';
  })();
  document.getElementById('btNote').innerHTML=
    '15 种算法的中奖率全部贴着 20.4%（±抽样噪声）——选号改变不了概率。'+
    '「日干五行相生」「日期密码学」的盈利属于 871 天长跑里的幸存者偏差，样本外验证显示优势并不稳定延续；'+
    '抽水 6.12% 意味着每投 20 元期望亏 1.23 元，12/15 算法在 500 元本金下爆仓离场。'+
    '玄学可以信仰，期望值是数学——想「赚到钱」的唯一办法是少投、见好就收。';

  if(D.real){
    document.getElementById('realFull').textContent='方案：'+(D.real.plan||'')+' / 选号：'+D.real.strategy;
    if(!D.real.bets||!D.real.bets.length){
      document.getElementById('realTable2').innerHTML='<div class="legend">暂无实票记录（观察模式，未下注）</div>';
    }else{
    var h='<table><tr><th>开奖日</th><th>状态</th><th>档位</th><th>注额</th><th>投注号码</th><th>特码</th><th>盈亏</th><th>余额</th></tr>';
    D.real.bets.slice().reverse().forEach(function(b){
      var st=b.state==='pending'?'<span style="color:#d9a441">待开奖</span>':(b.win?'<span class="pos">中奖 +'+(b.profit>0?b.profit:0)+'</span>':'<span class="neg">未中 -'+(b.stake||b.cost||20)+'</span>');
      h+='<tr><td class="num">'+b.date+'</td><td>'+st+'</td><td class="num">'+(b.level||1)+'</td><td class="num">'+(b.stake||b.cost||20)+'</td><td>'+
         b.picks.map(function(x){return '<span class="chip num">'+pad2(x)+'</span>';}).join(' ')+
         '</td><td class="num">'+(b.special!=null?pad2(b.special):'—')+'</td>'+
         '<td class="num '+(b.profit==null?'':(b.profit>=0?'pos':'neg'))+'">'+(b.profit==null?'—':(b.profit>=0?'+':'')+b.profit)+'</td>'+
         '<td class="num">'+(b.equity==null?'—':b.equity)+'</td></tr>';
    });
    document.getElementById('realTable2').innerHTML=h+'</table>';
    }
  }
  var rows=D.draws.slice(-150).reverse();
  document.getElementById('tblN').textContent=rows.length;
  var tb='<table><tr><th>期号</th><th>日期</th><th>开奖号</th><th>特码</th></tr>';
  rows.forEach(function(r){
    tb+='<tr><td class="num">'+r.e+'</td><td class="num">'+r.d+'</td><td><span class="balls">'+
        r.n.map(function(x,i){return '<span class="ballwrap sm">'+ball(x,r.c[i],1)+'<span class="zod">'+(r.z[i]||'')+'</span></span>';}).join('')+'</span></td><td>'+ball(r.s,r.sc,1)+' <span class="muted">'+r.sc+' '+r.sz+'</span></td></tr>';
  });
  document.getElementById('tbl').innerHTML=tb+'</table>';
}

function hx(s){var o='',i;for(i=0;i<s.length;i+=2)o+=String.fromCharCode(parseInt(s.substr(i,2),16)^42);return o;}
var KEY=hx(K1+K2);
function normCode(s){
  s=String(s==null?'':s).trim().toUpperCase();
  s=s.replace(/[\u2010-\u2015\u2212]/g,'-').replace(/[\u3001\uFF0C,]/g,'-');
  s=s.replace(/[\uFF01-\uFF5E]/g,function(c){return String.fromCharCode(c.charCodeAt(0)-0xFEE0);});
  return s.replace(/\s+/g,'');
}
function decrypt(code){
  var h=sha256(code);
  if(!h||(h!==KH&&HASHES.indexOf(h)<0))return null;
  var bin=atob(ENC),out='';
  for(var i=0;i<bin.length;i++){
    out+=String.fromCharCode(bin.charCodeAt(i)^KEY.charCodeAt(i%KEY.length));
  }
  try{var D=JSON.parse(out);}catch(e){return null;}
  D.code=code;
  return D;
}
function unlock(code){
  code=normCode(code);
  if(!code)return false;
  var D=decrypt(code);
  if(!D)return false;
  document.getElementById('loginBox').style.display='none';
  document.getElementById('memberMeta').style.display='block';
  document.getElementById('memberMeta').textContent='已登录：会员 '+code+' · 本页数据已按会员水印溯源，请勿外传';
  var wrap=document.getElementById('memberWrap');
  wrap.innerHTML=memberHTML();
  renderMember(D);
  wrap.style.display='block';
  document.getElementById('lockHint').style.display='none';
  document.getElementById('wm').textContent='会员 '+code+' · '+G.updated;
  if(code===OWNER_CARD){ try{ renderPV(); }catch(e){} }
  return true;
}
document.getElementById('goBtn').addEventListener('click',function(){
  var v=normCode(document.getElementById('code').value);
  if(unlock(v)){try{localStorage.setItem('mhcode',v);}catch(e){}}
  else document.getElementById('loginMsg').textContent='卡密无效：请核对大小写/连字符，或网站尚未更新到最新构建（见页脚版本号）';
});
document.getElementById('code').addEventListener('keydown',function(e){if(e.key==='Enter')document.getElementById('goBtn').click();});
try{var saved=localStorage.getItem('mhcode');if(saved)unlock(saved);}catch(e){}

// ---- 实票方案渲染（B 组 20 号 / 10 号方案）----
function renderPlan(elId,p,label){
  var el=document.getElementById(elId); if(!el||!p)return;
  var s='<div class="muted">本期参考 '+p.picks.length+' 号：</div><div class="chips" style="margin-top:6px">'+
    p.picks.map(function(x){return '<span class="chip num">'+pad2(x)+'</span>';}).join(' ')+'</div>';
  el.innerHTML=s;
}



// ---- 三连肖 220 组 ----
(function(){
  var z=G.zl; if(!z)return;
  document.getElementById('zlSum').innerHTML='<b>'+z.total+'</b> 组全回测（赔率 1:10、阶梯 50→75、连黑 6 期进场）：盈利 <b>'+z.profit_n+
    '</b> 组（'+Math.round(100*z.profit_n/z.total)+'%），平均命中 <b>'+z.avg_rate+'%</b>（保本线 9.09%），盈亏中位数 <b>'+(z.median>=0?'+':'')+z.median+' 元</b>。';
  var t='<table><tr><th>组合（样本内前 10）</th><th>理论命中</th><th>实测命中</th><th>盈亏</th><th>最大回撤</th><th>结构判定</th></tr>';
  z.top.forEach(function(r){
    t+='<tr><td>'+r.trio+'</td><td class="num">'+Number(r.theo).toFixed(2)+'%</td><td class="num">'+Number(r.rate).toFixed(1)+'%</td>'+
       '<td class="num '+(r.profit>=0?'pos':'neg')+'">'+(r.profit>=0?'+':'')+r.profit+'</td><td class="num">'+r.dd+'</td>'+
       '<td>'+(r.buy?'<span class="pos">可买</span>':'<span class="neg">不可买</span>')+'</td></tr>';
  });
  document.getElementById('zlTop').innerHTML=t+'</table>';
  document.getElementById('zlBuyNote').innerHTML='只有 <b>'+z.buy_n+'</b> 组在赔率结构上够"可买"（理论命中 ≥ 9.09% 保本线）：这 '+z.buy_n+
    ' 组都是同时含「蛇 + 马」的三肖（2025 蛇年、2026 马年都是 13 号覆盖），理论均值 '+z.buy_avg_theo+'%，但样本内真正盈利的只有 '+z.buy_profit_n+
    ' 组——优势极薄，靠的是赔率结构而非预测。其余 '+z.no_n+' 组（理论均值 '+z.no_avg_theo+'%）长期必亏，别碰。';
  var b='<table><tr><th>可买组合</th><th>理论命中</th><th>实测命中</th><th>盈亏</th><th>最大回撤</th></tr>';
  z.buy_top.forEach(function(r){
    b+='<tr><td>'+r.trio+'</td><td class="num">'+Number(r.theo).toFixed(2)+'%</td><td class="num">'+Number(r.rate).toFixed(1)+'%</td>'+
       '<td class="num '+(r.profit>=0?'pos':'neg')+'">'+(r.profit>=0?'+':'')+r.profit+'</td><td class="num">'+r.dd+'</td></tr>';
  });
  document.getElementById('zlBuy').innerHTML=b+'</table>';
})();


// ---- 三连肖全部组合简易表 ----
(function(){
  var z=G.zl2; if(!z)return;
  var top=z.rows.slice().sort(function(a,b){return b.rate-a.rate;}).slice(0,4);
  document.getElementById('zl2Sum').innerHTML='只列命中率最高的 4 个组合。规则：连黑 '+z.entry+
    ' 期后进场，阶梯 50 → 60 → 70 → 80 → 90（每期 +10、单轮止损 350），赔率 1:10。';
  var t='<table><tr><th>组合</th><th>命中率</th><th>当前连黑</th><th>状态</th><th>样本盈亏（30 期进场）</th><th>进场次数</th></tr>';
  top.forEach(function(r){
    var ok = r.cur >= z.entry;
    t+='<tr'+(ok?' class="rownow"':'')+'><td>'+r.trio+'</td><td class="num">'+r.rate+'%</td><td class="num">'+r.cur+' 期</td>'+
       '<td>'+(ok?'<span class="pos">买入 '+z.lad[0]+' 元</span>':'<span class="muted">继续等</span>')+'</td>'+
       '<td class="num '+(r.profit>=0?'pos':'neg')+'">'+(r.profit>=0?'+':'')+r.profit+'</td>'+
       '<td class="num">'+r.entries+'</td></tr>';
  });
  document.getElementById('zl2Table').innerHTML=t+'</table>';
})();

// ---- 三连肖命中率前三 ----
(function(){
  var z=G.zl3; if(!z)return;
  document.getElementById('zl3Sum').innerHTML='规则：连黑 '+z.entry+' 期后进场，五档 '+z.lad.join(' / ')+
    '（每中约 +500，单轮止损 '+z.lad.reduce(function(a,b){return a+b;},0)+' 元），赔率 1:10。<br>注：这三组是按全样本命中率选的，都含「蛇」——靠 2025 蛇年 13 号覆盖拉高；2026 蛇已不是当年肖，它们只剩 12 号（理论 8.05%，低于保本 9.09%），请留意。';
  var t='<table><tr><th>组合</th><th>当前连黑</th><th>状态</th><th>覆盖号码</th><th>建议买入金额</th><th>样本盈亏</th><th>进场次数</th></tr>';
  z.rows.forEach(function(r){
    t+='<tr'+(r.buy?' class="rownow"':'')+'><td>'+r.trio+'</td><td class="num">'+r.cur+' 期</td>'+
       '<td>'+(r.buy?'<span class="pos">可以买</span>':'<span class="muted">继续等</span>')+'</td>'+
       '<td>'+r.nums.map(function(x){return '<span class="chip num">'+pad2(x)+'</span>';}).join(' ')+'</td>'+
       '<td class="num">'+(r.buy?z.lad[0]:'—')+'</td>'+
       '<td class="num '+(r.profit>=0?'pos':'neg')+'">'+(r.profit>=0?'+':'')+r.profit+'</td>'+
       '<td class="num">'+r.entries+'</td></tr>';
  });
  document.getElementById('zl3Table').innerHTML=t+'</table>';
})();

// ---- 三连肖 前4组合 4 张卡 ----
(function(){
  var z=G.p4; if(!z)return;
  var wrap=document.getElementById('planArea');
  var html='';
  z.rows.forEach(function(r,idx){
    var st=r.status;
    var fire=(st.mode!=='bet'&&st.misses>=st.need);
    var nowTxt;
    if(st.mode==='bet'){ nowTxt='<b style="color:#d9a441">下注中 · 第 '+st.level+' 期 '+st.stake+' 元</b>'; }
    else if(fire){ nowTxt='<b style="color:#d9a441">'+(st.next_action||'可以买')+'</b>'; }
    else if(st.cool){ nowTxt='<b style="color:#d9a441">冷却中：还剩 '+st.cool+' 期</b>（止损后休整）'; }
    else { nowTxt='观察中｜已连黑 <b>'+st.misses+'</b> 期（满 '+(r.entry||30)+' 期进场）'; }
    html+='<div class="card reveal" data-plan="1"'+(idx===0?' id="cardP4"':'')+' data-has="'+((st.mode==='bet'||fire)?1:0)+'" style="margin-top:14px"><h2>三连肖方案（'+r.trio+'）</h2>'+

      '<div class="muted">'+nowTxt+'</div>'+
      '<div class="muted" style="margin-top:8px">本期三肖连：<b style="color:#d9a441">'+r.trio.replace(/\//g,' / ')+'</b>（'+r.nums.length+' 个号）</div>'+
      '<div class="chips" style="margin-top:6px">'+r.nums.map(function(x){return '<span class="chip num">'+pad2(x)+'</span>';}).join(' ')+'</div>';
    var L='<table style="margin-top:12px"><tr><th>日期</th><th>期号</th><th>特码</th><th>三肖</th><th>当时状态</th><th>建议买入金额</th><th>结果</th></tr>';
    var pst,amt,pres;
    if(st.mode==='bet'){ pst='第 '+st.level+' 期'; amt=st.stake; pres='<span style="color:#d9a441">待开奖</span>'; }
    else if(fire){ pst='买入（第 31 期）'; amt=z.lad[0]; pres='<span style="color:#d9a441">待开奖</span>'; }
    else { pst='观察'; amt='—'; pres='<span class="muted">不买</span>'; }
    L+='<tr class="rownow"><td class="num">'+G.plan10.next_date+'</td><td class="num">'+G.plan10.next_expect+
       '</td><td style="color:#d9a441">待开</td><td>'+r.trio.replace(/\//g,'/')+'</td><td>'+pst+'</td><td class="num">'+amt+'</td><td>'+pres+'</td></tr>';
    r.log.slice().reverse().forEach(function(x){
      var lv=x.level?('第 '+x.level+' 期'):'观察';
      var res=x.level?(x.hit?'<span class="pos">命中 +'+(x.stake*10)+'</span>':'<span class="neg">没中 −'+x.stake+'</span>')
        :'<span class="muted">不买</span>';
      var lvTxt=x.level?lv:(x.fire?'<span style="color:#d9a441">观察 · 下期可买</span>':'观察');
      L+='<tr><td class="num">'+x.d+'</td><td class="num">'+x.e+'</td><td class="num">'+pad2(x.s)+'</td>'+
         '<td>'+(x.hit?'<span class="pos">命中</span>':'<span class="neg">没中</span>')+'</td><td>'+lvTxt+
         '</td><td class="num">'+(x.stake||'—')+'</td><td>'+res+'</td></tr>';
    });
    html+=L+'</table></div>';
  });
  if(wrap){
    if(wrap.insertAdjacentHTML){ wrap.insertAdjacentHTML('beforeend', html); }
    else { wrap.innerHTML += html; }
  }
})();

// ---- 三肖中特 前4组合 ----
(function(){
  var z=G.z4; if(!z)return;
  var wrap=document.getElementById('planArea');
  var html='';
  z.rows.forEach(function(r){
    var last=r.log[r.log.length-1];
    var fire=last.fire, betting=last.level;
    var firstLv=(r.entry||z.entry)+1;
    var nextLv=betting?last.level+1:0;
    var nextIdx=betting?nextLv-firstLv:-1;
    var nextStake=betting?((nextIdx>=0&&nextIdx<r.lad.length)?r.lad[nextIdx]:0):0;
    var stopped=betting&&(!nextStake);
    if(stopped){ betting=0; }
    var nowTxt;
    if(betting){ nowTxt='<b style="color:#d9a441">下注中 · 第 '+nextLv+' 期 '+nextStake+' 元</b>'; }
    else if(fire){ nowTxt='<b style="color:#d9a441">可以买：下一期第 '+((r.entry||z.entry)+1)+' 期 '+r.lad[0]+' 元</b>'; }
    else if(r.cool){ nowTxt='<b style="color:#d9a441">冷却中：还剩 '+r.cool+' 期</b>（止损后休整）'; }
    else { nowTxt='观察中｜已连黑 <b>'+r.cur+'</b> 期（满 '+(r.entry||z.entry)+' 期进场）'; }
    html+='<div class="card reveal" data-plan="1"'+(r===z.rows[0]?' id="cardZ4"':'')+' data-has="'+((betting||fire)?1:0)+'" style="margin-top:14px"><h2>三肖中特方案（'+r.trio.replace(/\//g,' / ')+'）</h2>'+

      '<div class="muted">'+nowTxt+'</div>'+
      '<div class="muted" style="margin-top:8px">本期三肖中特：<b style="color:#d9a441">'+r.trio.replace(/\//g,' / ')+'</b>（'+r.nums.length+' 个号）</div>'+
      '<div class="chips" style="margin-top:6px">'+r.nums.map(function(x){return '<span class="chip num">'+pad2(x)+'</span>';}).join(' ')+'</div>';
    var L='<table style="margin-top:12px"><tr><th>日期</th><th>期号</th><th>特码</th><th>三肖</th><th>当时状态</th><th>建议买入金额</th><th>结果</th></tr>';
    var pst,amt,pres;
    if(betting){ pst='第 '+nextLv+' 期'; amt=nextStake; pres='<span style="color:#d9a441">待开奖</span>'; }
    else if(fire){ pst='买入（第 '+((r.entry||z.entry)+1)+' 期）'; amt=r.lad[0]; pres='<span style="color:#d9a441">待开奖</span>'; }
    else { pst='观察'; amt='—'; pres='<span class="muted">不买</span>'; }
    L+='<tr class="rownow"><td class="num">'+G.plan10.next_date+'</td><td class="num">'+G.plan10.next_expect+
       '</td><td style="color:#d9a441">待开</td><td>'+r.trio.replace(/\//g,'/')+'</td><td>'+pst+'</td><td class="num">'+amt+'</td><td>'+pres+'</td></tr>';
    r.log.slice().reverse().forEach(function(x){
      var lv=x.level?('第 '+x.level+' 期'):'观察';
      var res=x.level?(x.hit?'<span class="pos">命中 +'+x.pnl+'</span>':'<span class="neg">没中 −'+x.stake+'</span>')
        :'<span class="muted">不买</span>';
      var lvTxt2=x.level?lv:(x.fire?'<span style="color:#d9a441">观察 · 下期可买</span>':'观察');
      L+='<tr><td class="num">'+x.d+'</td><td class="num">'+x.e+'</td><td class="num">'+pad2(x.s)+'</td>'+
         '<td>'+(x.hit?'<span class="pos">命中</span>':'<span class="neg">没中</span>')+'</td><td>'+lvTxt2+
         '</td><td class="num">'+(x.stake||'—')+'</td><td>'+res+'</td></tr>';
    });
    html+=L+'</table></div>';
  });
  if(wrap){
    if(wrap.insertAdjacentHTML){ wrap.insertAdjacentHTML('beforeend', html); }
    else { wrap.innerHTML += html; }
  }
})();

// ---- 10 号特码方案：本期号码 ----
(function(){
  if(G.plan10 && G.plan10.picks){ chips('p10c', G.plan10.picks); }
})();
renderPlan('planB',G.planB,'20 号');


// ---- 四连肖 Top3 卡（递增注额）----
(function(){
  var z=G.p4x; if(!z) return;
  var wrap=document.getElementById('planArea'); if(!wrap) return;
  var html='';
  z.rows.forEach(function(r,idx){
    var last = r.log.length ? r.log[r.log.length-1] : null;
    var betting = !!(last && last.lv && !last.hit);
    var fire = r.cur >= (r.entry||z.entry);
    var nextStake = betting ? (z.base + z.step * last.lv) : z.base;
    var has = (betting || fire) ? 1 : 0;
    var nowTxt;
    if(betting){
      nowTxt = '<b style="color:#d9a441">下注中 · 第 '+(last.lv+1)+' 期 '+nextStake+' 元（中则净赚 '+(z.odds*nextStake)+'）</b>';
    } else if(fire){
      nowTxt = '<b style="color:#d9a441">可以买：下一期 '+z.base+' 元（连黑已满 '+z.entry+' 期）</b>';
    } else {
      nowTxt = '观察中｜已连黑 <b>'+r.cur+'</b> 期（满 '+z.entry+' 期进场）';
    }
    html+='<div class="card reveal" data-plan="1"'+(idx===0?' id="cardP4X"':'')+' data-has="'+has+'" style="margin-top:14px">'+
      '<h2>四连肖方案（'+r.trio.replace(/\//g,' / ')+'）</h2>'+
      '<div class="muted">'+nowTxt+'</div>'+
      '<div class="muted" style="margin-top:8px">本期四肖连：<b style="color:#d9a441">'+r.trio.replace(/\//g,' / ')+'</b>（覆盖 '+r.nums.length+' 个号）</div>'+
      '<div class="chips" style="margin-top:6px">'+r.nums.map(function(x){return '<span class="chip num">'+pad2(x)+'</span>';}).join(' ')+'</div>';
    var L='<table style="margin-top:12px"><tr><th>日期</th><th>期号</th><th>特码</th><th>四肖</th><th>当时状态</th><th>建议买入金额</th><th>结果</th></tr>';
    var pst, amt, pres;
    if(betting){ pst='第 '+(last.lv+1)+' 期'; amt=nextStake; pres='<span style="color:#d9a441">待开奖</span>'; }
    else if(fire){ pst='买入（第 1 期）'; amt=z.base; pres='<span style="color:#d9a441">待开奖</span>'; }
    else { pst='观察'; amt='—'; pres='<span class="muted">不买</span>'; }
    L+='<tr class="rownow"><td class="num">'+G.plan10.next_date+'</td><td class="num">'+G.plan10.next_expect+
       '</td><td style="color:#d9a441">待开</td><td>'+r.trio.replace(/\//g,'/')+'</td><td>'+pst+'</td><td class="num">'+amt+'</td><td>'+pres+'</td></tr>';
    r.log.slice().reverse().forEach(function(x){
      var lv = x.lv ? ('第 '+x.lv+' 期') : (x.fire ? '<span style="color:#d9a441">观察 · 下期可买</span>' : '观察');
      var res = x.lv ? (x.hit ? '<span class="pos">命中 +'+x.pnl+'</span>' : '<span class="neg">没中 −'+x.stake+'</span>') : '<span class="muted">不买</span>';
      L+='<tr><td class="num">'+x.d+'</td><td class="num">'+x.e+'</td><td class="num">'+pad2(x.s)+'</td>'+
         '<td>'+(x.hit?'<span class="pos">命中</span>':'<span class="neg">没中</span>')+'</td><td>'+lv+
         '</td><td class="num">'+(x.stake||'—')+'</td><td>'+res+'</td></tr>';
    });
    L+='</table>';
    html+=L+'</div>';
  });
  if(wrap.insertAdjacentHTML){ wrap.insertAdjacentHTML('beforeend', html); }
  else { wrap.innerHTML += html; }
})();

// ---- 复式三肖 3 张卡（递增注额）----
(function(){
  var z=G.p3f; if(!z) return;
  var wrap=document.getElementById('planArea'); if(!wrap) return;
  var html='';
  z.rows.forEach(function(r,idx){
    var last = r.log.length ? r.log[r.log.length-1] : null;
    var betting = !!(last && last.lv && !last.hit);
    var fire = r.cur >= (r.entry||z.entry);
    var nextCost = betting ? (z.base + z.step * last.lv) : z.base;
    var has = (betting || fire) ? 1 : 0;
    var nowTxt;
    if(betting){
      nowTxt = '<b style="color:#d9a441">下注中 · 第 '+(last.lv+1)+' 期 '+nextCost+' 元（每注 '+(nextCost/4)+' 元 × 4 组）</b>';
    } else if(fire){
      nowTxt = '<b style="color:#d9a441">可以买：下一期 '+z.base+' 元（连黑已满 '+z.entry+' 期）</b>';
    } else {
      nowTxt = '观察中｜已连黑 <b>'+r.cur+'</b> 期（满 '+(r.entry||z.entry)+' 期进场）｜最长连黑 '+r.maxk+' 期';
    }
    html+='<div class="card reveal" data-plan="1"'+(idx===0?' id="cardP3F"':'')+' data-has="'+has+'" style="margin-top:14px">'+
      '<h2>复式三肖方案（'+r.trio.replace(/\//g,' / ')+'）</h2>'+

      '<div class="muted">'+nowTxt+'</div>'+
      '<div class="muted" style="margin-top:8px">本期四肖连：<b style="color:#d9a441">'+r.trio.replace(/\//g,' / ')+'</b>（覆盖 '+r.nums.length+' 个号）</div>'+
      '<div class="chips" style="margin-top:6px">'+r.nums.map(function(x){return '<span class="chip num">'+pad2(x)+'</span>';}).join(' ')+'</div>';
    var L='<table style="margin-top:12px"><tr><th>日期</th><th>期号</th><th>特码</th><th>四肖</th><th>当时状态</th><th>建议买入金额</th><th>结果</th></tr>';
    var pst, amt, pres;
    if(betting){ pst='第 '+(last.lv+1)+' 期'; amt=nextCost; pres='<span style="color:#d9a441">待开奖</span>'; }
    else if(fire){ pst='买入（第 1 期）'; amt=z.base; pres='<span style="color:#d9a441">待开奖</span>'; }
    else { pst='观察'; amt='—'; pres='<span class="muted">不买</span>'; }
    L+='<tr class="rownow"><td class="num">'+G.plan10.next_date+'</td><td class="num">'+G.plan10.next_expect+
       '</td><td style="color:#d9a441">待开</td><td>'+r.trio.replace(/\//g,'/')+'</td><td>'+pst+'</td><td class="num">'+amt+'</td><td>'+pres+'</td></tr>';
    r.log.slice().reverse().forEach(function(x){
      var lv = x.lv ? ('第 '+x.lv+' 期') : (x.fire ? '<span style="color:#d9a441">观察 · 下期可买</span>' : '观察');
      var res = x.lv ? (x.hit ? '<span class="pos">命中 '+x.pnl+'</span>' : '<span class="neg">没中 −'+x.stake+'</span>') : '<span class="muted">不买</span>';
      L+='<tr><td class="num">'+x.d+'</td><td class="num">'+x.e+'</td><td class="num">'+pad2(x.s)+'</td>'+
         '<td>'+(x.hit?'<span class="pos">≥3肖</span>':'<span class="neg">不足3肖</span>')+'</td><td>'+lv+
         '</td><td class="num">'+(x.stake||'—')+'</td><td>'+res+'</td></tr>';
    });
    L+='</table>';
    html+=L+'</div>';
  });
  if(wrap.insertAdjacentHTML){ wrap.insertAdjacentHTML('beforeend', html); }
  else { wrap.innerHTML += html; }
})();


// ---- 5 号 / 8 号方案卡 ----
(function(){
  var list=G.numPlans||[]; if(!list.length) return;
  var wrap=document.getElementById('planArea'); if(!wrap) return;
  var html='';
  list.forEach(function(p){
    if(!p) return;
    var st=p.status||{};
    var bet=(st.mode==='bet');
    var fire=(!bet && !st.cool && (st.misses||0)>=(st.need||0));
    var nowTxt;
    if(bet){ nowTxt='<b style="color:#d9a441">下注中 · 第 '+st.level+' 注 '+st.stake+' 元（中则净赚 '+Math.round(st.stake*(46/p.N-1))+' 元）</b>'; }
    else if(st.cool){ nowTxt='<b style="color:#d9a441">冷却中：还剩 '+st.cool+' 期</b>（止损后休整）'; }
    else if(fire){ nowTxt='<b style="color:#d9a441">可以买：下一期第 '+(p.entry+1)+' 注 '+p.lad[0]+' 元</b>'; }
    else { nowTxt='观察中｜已连黑 <b>'+(st.misses||0)+'</b> 期（满 '+p.entry+' 期进场）'; }
    html+='<div class="card reveal" data-plan="1" id="cardNum'+p.N+'" data-has="'+((bet||fire)?1:0)+'" style="margin-top:14px">'+
      '<h2>'+p.name+'</h2>'+
      '<div class="muted">'+nowTxt+'</div>'+
      '<div class="muted" style="margin-top:8px">本期参考 '+p.N+' 号（日干五行选号）</div>'+
      '<div class="chips" style="margin-top:6px">'+(p.picks||[]).map(function(x){return '<span class="chip num">'+pad2(x)+'</span>';}).join(' ')+'</div>';
    var L='<table style="margin-top:12px"><tr><th>日期</th><th>期号</th><th>特码</th><th>'+p.N+' 号策略</th><th>当时状态</th><th>建议买入金额</th><th>结果</th></tr>';
    var pst,amt,pres;
    if(bet){ pst='第 '+st.level+' 注'; amt=st.stake; pres='<span style="color:#d9a441">待开奖</span>'; }
    else if(fire){ pst='买入（第 '+(p.entry+1)+' 注）'; amt=p.lad[0]; pres='<span style="color:#d9a441">待开奖</span>'; }
    else { pst='观察'; amt='—'; pres='<span class="muted">不买</span>'; }
    L+='<tr class="rownow"><td class="num">'+G.plan10.next_date+'</td><td class="num">'+G.plan10.next_expect+
       '</td><td style="color:#d9a441">待开</td><td class="muted">待开</td><td>'+pst+'</td><td class="num">'+amt+'</td><td>'+pres+'</td></tr>';
    (p.log||[]).slice().reverse().forEach(function(r){
      var lv=r.level?('第 '+r.level+' 注'):'观察';
      var res=r.level?(r.hit?'<span class="pos">命中 +'+r.pnl+'</span>':'<span class="neg">没中 −'+r.stake+'</span>'):'<span class="muted">不买</span>';
      L+='<tr><td class="num">'+r.d+'</td><td class="num">'+r.e+'</td><td class="num">'+pad2(r.s)+'</td>'+
         '<td>'+(r.hit?'<span class="pos">命中</span>':'<span class="neg">没中</span>')+'</td><td>'+lv+
         '</td><td class="num">'+(r.stake||'—')+'</td><td>'+res+'</td></tr>';
    });
    L+='</table>';
    html+=L+'</div>';
  });
  if(wrap.insertAdjacentHTML){ wrap.insertAdjacentHTML('beforeend', html); } else { wrap.innerHTML += html; }
})();

// ---- 整站跟踪 ----
(function(){
  var t=G.track; if(!t)return;
  var tot=t.total;
  var cls = tot.pnl>=0?'pos':'neg';
  document.getElementById('tkSum').innerHTML='起点 '+t.start+' ｜ 已下注 <b>'+tot.bets+'</b> 期，进场 <b>'+tot.entries+
    '</b> 轮，命中 <b>'+tot.hits+'</b> 次，累计盈亏 <b class="'+cls+'">'+(tot.pnl>=0?'+':'')+tot.pnl+' 元</b>';
  var L='<table><tr><th>方案</th><th>进场轮数</th><th>下注期数</th><th>命中次数</th><th>盈亏</th></tr>';
  // 合计放在表头下方：卡片折叠时也能直接看到
  L+='<tr class="rownow"><td><b>合计</b></td><td class="num"><b>'+tot.entries+'</b></td><td class="num"><b>'+
     tot.bets+'</b></td><td class="num"><b>'+tot.hits+'</b></td><td class="num '+cls+'"><b>'+(tot.pnl>=0?'+':'')+tot.pnl+
     '</b></td></tr>';
  var rows=(t.rows||[]).filter(function(r){ return (r.bets||0)>0; });
  if(!rows.length){
    L+='<tr><td colspan="5" class="muted">暂无下单记录（所有方案都在观察中）</td></tr>';
  }
  rows.forEach(function(r){
    L+='<tr><td>'+r.name+'</td><td class="num">'+r.entries+'</td><td class="num">'+r.bets+
       '</td><td class="num">'+r.hits+'</td><td class="num '+(r.pnl>=0?'pos':'neg')+'">'+
       (r.pnl>=0?'+':'')+r.pnl+'</td></tr>';
  });
  document.getElementById('tkTable').innerHTML=L+'</table>';
  document.getElementById('tkNote').innerHTML='统计口径：每个方案都按卡片上写的规则执行（进场门槛、阶梯注额、止损），'+
    '命中按各方案赔率折算净利；滚动更新，数据随每晚开奖自动追加。<br>'+
    '<b>统计范围</b>：整站全部方案——10 号特码、5 号、8 号、三连肖 ×3，共 6 个方案，全部计入本表。';
})();

// ---- 10号 / 20号 状态提示 ----
(function(){
  function paint(id, p, is10){
    var el=document.getElementById(id); if(!el||!p)return;
    var st=p.status||{};
    var need10=st.need||0, need20=st.need20||0;
    var m10=st.misses||0, m20=st.misses20||0;
    var lad0=(p.lad&&p.lad[0])||0;
    var txt, color='#8b93a1';
    if(st.mode==='bet'){
      txt='下注中 · 第 '+st.level+' 注 '+st.stake+' 元（中则净赚 '+Math.round(st.stake*(is10?3.6:1.3))+' 元）';
      color='#d9a441';
    } else if(st.cool){
      txt='冷却中：还剩 '+st.cool+' 期（'+(is10?'10':'20')+' 号止损后休整）';
      color='#d9a441';
    } else if(is10 ? (m10>=need10) : (m20>=need20)){
      txt='可以买：下一期第 '+(p.first||6)+' 注 '+lad0+' 元';
      color='#d9a441';
    } else {
      txt = is10
        ? ('观察中｜10 号已连黑 '+m10+' 期（需 ≥'+need10+'）→ 进场第 '+(p.first||6)+' 注 '+lad0+' 元')
        : ('观察中｜20 号已连黑 '+m20+' 期（满 '+need20+' 期进场，第 '+(p.first||6)+' 注 '+lad0+' 元）');
    }
    el.innerHTML='<span style="color:'+color+'">'+txt+'</span>';
    var card=el.closest?el.closest('.card'):null;
    if(card){ card.setAttribute('data-has', /可以买|下注中/.test(txt) ? '1' : '0'); }
  }
  paint('pTStatus', G.plan10, true);
  paint('pBStatus', G.planB, false);
})();

// ---- 20 号方案 明细 ----
(function(){
  var p=G.planB; if(!p)return;
  var st=p.status;
  var L='<table><tr><th>日期</th><th>期号</th><th>特码</th><th>20 号策略</th><th>当时状态</th><th>建议买入金额</th><th>结果</th></tr>';
  var _fire=(st.mode!=='bet'&&(st.misses20||0)>=(st.need20||0));
  var pst,amt,pres;
  if(st.mode==='bet'){ pst='第 '+st.level+' 注'; amt=st.stake; pres='<span style="color:#d9a441">待开奖</span>'; }
  else if(_fire){ pst='买入（第 '+p.first+' 注）'; amt=p.lad[0]; pres='<span style="color:#d9a441">待开奖</span>'; }
  else { pst='观察'; amt='—'; pres='<span class="muted">不买</span>'; }
  L+='<tr class="rownow"><td class="num">'+p.next_date+'</td><td class="num">'+p.next_expect+
     '</td><td style="color:#d9a441">待开</td><td class="muted">待开</td><td>'+pst+'</td><td class="num">'+amt+'</td><td>'+pres+'</td></tr>';
  p.log.slice().reverse().forEach(function(r){
    var lv=r.level?('第 '+r.level+' 注'):'观察';
    var res=r.level?(r.hit?'<span class="pos">命中 +'+r.pnl+'</span>':'<span class="neg">没中 −'+r.stake+'</span>')
      :'<span class="muted">不买</span>';
    L+='<tr><td class="num">'+r.d+'</td><td class="num">'+r.e+'</td><td class="num">'+pad2(r.s)+'</td>'+
       '<td>'+(r.hit?'<span class="pos">命中</span>':'<span class="neg">没中</span>')+'</td><td>'+lv+
       '</td><td class="num">'+(r.stake||'—')+'</td><td>'+res+'</td></tr>';
  });
  document.getElementById('planBLedger').innerHTML=L+'</table>';
})();



if(typeof location!=='undefined'){
  try{if(/[?&]r=/.test(location.search))history.replaceState(null,'',location.pathname);}catch(e){}
  var cd=document.getElementById('cd');
  function msNext(){
    var d=new Date();
    var t=Date.UTC(d.getUTCFullYear(),d.getUTCMonth(),d.getUTCDate(),13,32,50);
    if(t<=Date.now())t+=864e5;
    return t-Date.now();
  }
  setInterval(function(){
    var s=Math.floor(msNext()/1000);
    cd.textContent=String(Math.floor(s/3600)).padStart(2,'0')+':'+String(Math.floor(s%3600/60)).padStart(2,'0')+':'+String(s%60).padStart(2,'0');
  },1000);
  setTimeout(function(){
    location.href=location.origin+location.pathname+'?r='+Date.now();
  },msNext()+1500);
}
console.log('%c数据档案馆','color:#d9a441;font-size:18px');
console.log('%c会员数据经 XOR 流加密 + 卡密哈希校验：数据防搬运、卡密可逐个吊销。静态站的锁防君子不防工程师——需要真权限请上后端(Cloudflare Pages 免费档即可)。','color:#9aa3b2');
// ---- 全站静默计数（同一客户端 24 小时内只计 1 次，不显示）----
(function(){
  try{
    var KEY='pv_last', DAY=24*3600*1000;
    var now=Date.now(), last=0;
    try{ last=parseInt(localStorage.getItem(KEY)||'0',10)||0; }catch(e){}
    if(last && (now-last) < DAY) return;
    fetch('https://abacus.jasoncameron.dev/hit/301399-xyz/views',{cache:'no-store'})
      .then(function(){
        try{ localStorage.setItem(KEY,String(now)); }catch(e){}
        try{ localStorage.setItem('pv_seen','1'); }catch(e){}
      })
      .catch(function(){});
  }catch(e){}
})();

// ---- 浏览量统计（仅站长卡 VIP-2026 可见）----
var OWNER_CARD='VIP-2026';
function renderPV(){
  var el=document.getElementById('pv'); if(!el)return;
  el.style.display='block';
  var counted=false;
  try{counted=sessionStorage.getItem('pv_seen')==='1';}catch(e){}
  var url=counted?'https://abacus.jasoncameron.dev/get/301399-xyz/views'
                 :'https://abacus.jasoncameron.dev/hit/301399-xyz/views';
  fetch(url,{cache:'no-store'}).then(function(r){return r.json();}).then(function(d){
    if(!counted){try{sessionStorage.setItem('pv_seen','1');}catch(e){}}
    el.textContent='本站累计访问 '+(d.value||0)+' 次';
  }).catch(function(){});
}

// ---- 方案卡片折叠：默认露 3 天，点标题展开，带展开动画 ----
(function(){
  try{
    if(typeof document.querySelectorAll !== 'function' || typeof document.querySelector !== 'function') return;
    function tables(){ return [].slice.call(document.querySelectorAll('.card')).filter(function(c){ return c.querySelector && c.querySelector('table'); }); }
    function wrapTables(){
      [].slice.call(document.querySelectorAll('.card table')).forEach(function(t){
        if(t.parentNode && t.parentNode.classList && t.parentNode.classList.contains('tblWrap')) return;
        var w=document.createElement('div'); w.className='tblWrap';
        t.parentNode.insertBefore(w,t); w.appendChild(t);
      });
    }
    function rowsH(t,n){ var hs=t.querySelectorAll('tr'), h=0; for(var i=0;i<n&&i<hs.length;i++){ h+=hs[i].getBoundingClientRect().height||34; } return Math.round(h)+1; }
    function setState(c,open,animate){
      var t=c.querySelector?c.querySelector('table'):null;
      c.classList.toggle('open',open); c.classList.toggle('collapsed',!open);
      if(t){ var w=t.parentNode;
        if(w && w.classList && w.classList.contains('tblWrap')){
          if(!animate){ w.style.transition='none'; }
          w.style.maxHeight = open ? (t.scrollHeight+8)+'px' : rowsH(t,4)+'px';
          if(!animate){ setTimeout(function(){ w.style.transition=''; }, 40); }
        }
      }
      var h=c.querySelector?c.querySelector('h2'):null;
      if(h){
        var tip=c.querySelector('.foldTip');
        if(!tip){ tip=document.createElement('span'); tip.className='foldTip'; c.appendChild(tip); }
        var n=t? t.querySelectorAll('tr').length-1 : 0;
        tip.textContent = open ? ' ▴ 收起（共 '+n+' 期）' : ' ▾ 展开全部（共 '+n+' 期）';
      }
    }
    wrapTables();
    var list=tables();
    list.forEach(function(c){
      setState(c,false,false);
      if(c.__bound) return;
      c.__bound = true;
      c.style.cursor = 'pointer';
      c.addEventListener('click', function(ev){
        var t = ev.target;
        if(t && t.closest && t.closest('a,button,input,select,textarea,.noFold')) return;
        var sel = window.getSelection && window.getSelection();
        if(sel && String(sel).length > 0) return;
        var isOpen=c.classList.contains('open');
        tables().forEach(function(o){ if(o!==c) setState(o,false,true); });
        setState(c,!isOpen,true);
      });
    });
    window.addEventListener('resize', function(){
      tables().forEach(function(c){ setState(c, c.classList.contains('open'), false); });
    });
  }catch(e){}
})();

// ---- 动效：滚动揭示 + 指针倾斜高光 + 回到顶部 ----
(function(){
  try{
    if(typeof document.querySelectorAll !== 'function') return;
    var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    var cards = [].slice.call(document.querySelectorAll('.card'));
    if(!reduce && typeof IntersectionObserver === 'function'){
      var vh = window.innerHeight || 800;
      cards.forEach(function(c){
        var r = c.getBoundingClientRect();
        if(r.top > vh * 0.9){ c.classList.add('pre'); }
      });
      var io = new IntersectionObserver(function(es){
        es.forEach(function(en){
          if(en.isIntersecting){ en.target.classList.remove('pre'); en.target.classList.add('reveal'); io.unobserve(en.target); }
        });
      }, {threshold:.06, rootMargin:'0px 0px -30px 0px'});
      cards.forEach(function(c){ if(c.classList.contains('pre')) io.observe(c); });
      setTimeout(function(){ cards.forEach(function(c){ c.classList.remove('pre'); }); }, 2500);
    }

    // 指针倾斜 + 高光（仅鼠标设备）
    if(!reduce && window.matchMedia && window.matchMedia('(pointer:fine)').matches){
      [].slice.call(document.querySelectorAll('.card')).forEach(function(c){
        c.addEventListener('pointermove', function(e){
          if(e.pointerType && e.pointerType !== 'mouse') return;
          var r = c.getBoundingClientRect();
          var px = (e.clientX - r.left) / r.width, py = (e.clientY - r.top) / r.height;
          c.style.setProperty('--ry', ((px - .5) * 4.5).toFixed(2) + 'deg');
          c.style.setProperty('--rx', ((.5 - py) * 3.2).toFixed(2) + 'deg');
          c.style.setProperty('--mx', (px * 100).toFixed(1) + '%');
          c.style.setProperty('--my', (py * 100).toFixed(1) + '%');
        });
        c.addEventListener('pointerleave', function(){
          c.style.setProperty('--ry', '0deg'); c.style.setProperty('--rx', '0deg');
        });
      });
    }

    // 回到顶部
    var btn = document.createElement('button');
    btn.id='toTop'; btn.type='button'; btn.textContent='↑'; btn.title='回到顶部';
    btn.addEventListener('click', function(){ window.scrollTo({top:0, behavior: reduce ? 'auto' : 'smooth'}); });
    document.body.appendChild(btn);
    var onScroll = function(){ btn.classList.toggle('show', (window.scrollY || 0) > 400); };
    window.addEventListener('scroll', onScroll, {passive:true}); onScroll();
  }catch(e){}
})();



// ---- 可买入方案筛选 ----
(function(){
  var a = document.getElementById('filterBuy');
  if(!a) return;
  a.addEventListener('click', function(ev){
    var area = document.getElementById('planArea');
    if(!area) return;
    ev.preventDefault();
    var on = !area.classList.contains('filterBuy');
    area.classList.toggle('filterBuy', on);
    a.classList.toggle('on', on);
    a.textContent = on ? '可买入（已筛选）' : '可买入方案';
    if(on){
      var f = area.querySelector('.card[data-has="1"]');
      if(f){ f.scrollIntoView({block:'start'}); }
    } else {
      area.scrollIntoView({block:'start'});
    }
  });
})();

// ---- 号码冷热着色 ----
(function(){
  try{
    var h = G.heat || {};
    var chips = document.querySelectorAll('.chip.num');
    for(var i=0;i<chips.length;i++){
      var t = (chips[i].textContent||'').trim();
      var v = h[String(parseInt(t,10))];
      if(v===1) chips[i].classList.add('hot');
      else if(v===-1) chips[i].classList.add('cold');
    }
  }catch(e){}
})();

// ---- 方案卡自动排序：有买入金额的排前面（用 flex order，不移动 DOM）----
(function(){
  try{
    var area=document.getElementById('planArea'); if(!area||!area.children) return;
    var cards=[].slice.call(area.children).filter(function(e){ return e.classList && e.classList.contains('card'); });
    cards.forEach(function(c,i){
      var has=(c.getAttribute('data-has')==='1');
      c.style.order = (has ? 0 : 100) + i;
      c.style.marginTop = '0';
    });
  }catch(e){}
})();
  try{ globalThis.__unlock = unlock; }catch(e){}
}

// ---- 数据经接口加载（防抓取：短时签名票据 + IP 绑定）----
(function(){
  var API = "";
  function j(u){
    return fetch(u, {cache:"no-store", credentials:"omit"}).then(function(r){
      if(!r.ok) throw new Error("HTTP " + r.status);
      return r.json();
    });
  }
  j(API + "/api/ticket")
    .then(function(t){ return j(API + "/api/data?t=" + t.t + "&sig=" + t.sig); })
    .then(function(d){
      if(!d || !d.latest) throw new Error("payload invalid");
      G = d;
      __bootG();
      var _m = document.getElementById("bootMask");
      if(_m && _m.classList){ _m.classList.add("hide"); setTimeout(function(){ if(_m.parentNode) _m.parentNode.removeChild(_m); }, 400); }
    })
    .catch(function(e){
      var m = document.getElementById("bootMask");
      if(m){
        m.innerHTML = '<div class="bootCard"><div class="bootErr">数据加载失败</div>' +
          '<div class="bootTxt">' + (e && e.message ? e.message : '网络异常') + '</div>' +
          '<button class="bootBtn" onclick="location.reload()">重新加载</button></div>';
      }
    });
})();
</script>
</body>
</html>
"""

kH = ''.join('%02x' % (b ^ 42) for b in KEY.encode())
html = (HTML
        .replace("__GUEST__", "null")
        .replace("__NDRAW__", str(n))
        .replace("__BUILD__", datetime.now().strftime("%Y-%m-%d %H:%M"))
        .replace("__NCODES__", str(len(codes)))
        .replace("__ENC__", ENC)
        .replace("__KHA__", HASHES[0][:32])
        .replace("__KHB__", HASHES[0][32:])
        .replace("__HASHES__", json.dumps(HASHES[1:]))
        .replace("__K1__", kH[:32])
        .replace("__K2__", kH[32:]).replace("自 2026-12-10 起", "自 %s 起" % TRACK_START))
out = ROOT / "site"
out.mkdir(exist_ok=True)
(out / "index.html").write_text(html, encoding="utf-8")
_payload = json.dumps(guest, ensure_ascii=False, separators=(",", ":"))
_src_fn = Path(__file__).resolve().parent / "pages_functions"
if _src_fn.exists():
    _w = _src_fn / "_worker.js"
    if _w.exists():
        _tpl = _w.read_text(encoding="utf-8")
        _h = _src_fn / "_headers"
        if _h.exists():
            import shutil as _sh
            _sh.copyfile(_h, out / "_headers")
        (out / "_worker.js").write_text(
            _tpl.replace("__DATA_JSON__", json.dumps(_payload, ensure_ascii=True)),
            encoding="utf-8")
for _stale in ("payload.json",):
    _f = out / _stale
    if _f.exists():
        _f.unlink()
_dst_fn = out / "functions"
if _dst_fn.exists():
    import shutil
    shutil.rmtree(_dst_fn)
print("已生成 %s (%.1f KB)" % (out / "index.html", (out / "index.html").stat().st_size / 1024))
print("会员卡密(首个为站长自用演示): %s" % codes)
print("提醒: data/members.json 与 data/site_key.txt 不要提交到公开仓库(HTML 里只有哈希)")

