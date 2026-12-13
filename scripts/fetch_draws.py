# -*- coding: utf-8 -*-
"""
澳门六合彩开奖数据抓取与分析 v1
数据源: https://history.macaumarksix.com/history/macaujc2/expect/{YYYYDDD}
  - 每天一期，期号 = 年份 + 当年第几天
  - openCode = 6个正码 + 第7个为特码
  - 注意: 澳门政府从未批准经营"澳门六合彩"，此数据源本身是非官方的
用法: python fetch_draws.py [--days 900] [--workers 12] [--out D:\\澳门六合彩\\data]
"""
import argparse
import csv
import http.client
import json
import math
import sys
import time
import urllib.request
import urllib.error
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta
from pathlib import Path

# 多源：主站 + 同族备用域名（同数据不同 CDN），任一可用即可
API_HOSTS = [
    "https://history.macaumarksix.com",
    "https://api.macaumarksix.com",
]
API = API_HOSTS[0] + "/history/macaujc2/expect/"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
    "Referer": "https://history.macaumarksix.com/",
    "Accept": "application/json",
    "Accept-Encoding": "identity",
}
TC2SC = {"龍": "龙", "馬": "马", "雞": "鸡", "豬": "猪", "蛇": "蛇", "羊": "羊", "猴": "猴", "狗": "狗", "兔": "兔", "虎": "虎", "牛": "牛", "鼠": "鼠"}
COLOR_MAP = {"red": "红波", "blue": "蓝波", "green": "绿波"}


def _fetch_from(host: str, issue: str, retries: int = 1):
    url = host + "/history/macaujc2/expect/" + issue
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8", "replace"))
            if not (data.get("result") and data.get("data")):
                return None
            item = data["data"][0]
            if str(item.get("type", "8")) != "8":
                return None
            nums = [int(x) for x in str(item.get("openCode", "")).split(",") if x.strip()]
            if len(nums) != 7 or not all(1 <= n <= 49 for n in nums):
                return None
            waves = [COLOR_MAP.get(w.strip().lower(), "?") for w in str(item.get("wave", "")).split(",")]
            zodiacs = [TC2SC.get(z.strip(), z.strip()) for z in str(item.get("zodiac", "")).split(",")]
            return {
                "expect": str(item.get("expect", issue)),
                "openTime": str(item.get("openTime", "")),
                "numbers": nums[:6],
                "special": nums[6],
                "colors": waves[:6],
                "special_color": waves[6] if len(waves) > 6 else "?",
                "zodiacs": zodiacs[:6],
                "special_zodiac": zodiacs[6] if len(zodiacs) > 6 else "?",
            }
        except Exception:
            if attempt < retries:
                time.sleep(1.0)
    return None


def fetch_year(host: str, year: str):
    """拉取某一年全部开奖（不同接口路径，用于交叉核验最新几期）。"""
    url = host + "/history/macaujc2/y/" + str(year)
    try:
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8", "replace"))
        if not (data.get("result") and data.get("data")):
            return {}
        out = {}
        for item in data["data"]:
            if str(item.get("type", "8")) != "8":
                continue
            nums = [int(x) for x in str(item.get("openCode", "")).split(",") if x.strip()]
            if len(nums) == 7:
                out[str(item["expect"])] = nums
        return out
    except Exception:
        return {}


def verify_recent(records, n=3):
    """用年度列表接口复核最近几期，返回不一致清单。"""
    bad = []
    for rec in records[:n]:
        exp = rec["expect"]
        year = exp[:4]
        want = rec["numbers"] + [rec["special"]]
        ok = False
        for host in API_HOSTS:
            m = fetch_year(host, year)
            got = m.get(exp)
            if got and got == want:
                ok = True
                break
            if got and got != want:
                print("⚠️ 年度接口不一致 %s：年度=%s / 单期=%s" % (exp, got, want), flush=True)
        if not ok:
            bad.append(exp)
    return bad


def fetch_one(issue: str, retries: int = 2):
    """依次尝试多个数据源；双源都拿到时做一致性校验，不一致以多数为准并告警。"""
    got = []
    for host in API_HOSTS:
        rec = _fetch_from(host, issue, retries)
        if rec:
            got.append((host, rec))
        if len(got) >= 2:
            break
    if not got:
        return None
    if len(got) == 1:
        return got[0][1]
    a = got[0][1]; b = got[1][1]
    if a["numbers"] == b["numbers"] and a["special"] == b["special"]:
        return a
    print("⚠️ 双源不一致 %s：%s=%s+%s / %s=%s+%s（以主源为准）" % (
        issue, got[0][0].split("//")[1], a["numbers"], a["special"],
        got[1][0].split("//")[1], b["numbers"], b["special"]), flush=True)
    return a


def issue_for_date(d: datetime) -> str:
    return "%d%03d" % (d.year, d.timetuple().tm_yday)


# ---------- 卡方检验 p 值（正则化上不完全伽马函数 Q(a, x/2)） ----------
def _gammln(x):
    c = [76.18009172947146, -86.50532032941677, 24.01409824083091,
         -1.231739572450155, 0.1208650973866179e-2, -0.5395239384953e-5]
    y, tmp = x, x + 5.5
    tmp -= (x + 0.5) * math.log(tmp)
    ser = 1.000000000190015
    for j in range(6):
        y += 1
        ser += c[j] / y
    return -tmp + math.log(2.5066282746310005 * ser / x)


def gammq(a, x):
    if x <= 0 or a <= 0:
        return 1.0
    if x < a + 1:  # 级数
        ap, summ, delta = a, 1.0 / a, 1.0 / a
        for _ in range(500):
            ap += 1
            delta *= x / ap
            summ += delta
            if abs(delta) < abs(summ) * 1e-10:
                break
        return 1.0 - summ * math.exp(-x + a * math.log(x) - _gammln(a))
    tiny = 1e-30  # 连分式
    b, c, d, h = x + 1.0 - a, 1.0 / tiny, 1.0 / (x + 1.0 - a), 1.0 / (x + 1.0 - a)
    for i in range(1, 500):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        if abs(d) < tiny:
            d = tiny
        c = b + an / c
        if abs(c) < tiny:
            c = tiny
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-10:
            break
    return math.exp(-x + a * math.log(x) - _gammln(a)) * h


def analyze(draws):
    n = len(draws)
    stats = {"total_draws": n,
             "first": {"expect": draws[-1]["expect"], "date": draws[-1]["openTime"]},
             "last": {"expect": draws[0]["expect"], "date": draws[0]["openTime"]}}
    # 号码频率（正码+特码全部出现）
    all_freq = {i: 0 for i in range(1, 50)}
    sp_freq = {i: 0 for i in range(1, 50)}
    for d in draws:
        for x in d["numbers"]:
            all_freq[x] += 1
        all_freq[d["special"]] += 1
        sp_freq[d["special"]] += 1
    # 特码均匀性卡方
    expected = n / 49.0
    chi2 = sum((sp_freq[i] - expected) ** 2 / expected for i in range(1, 50))
    p = gammq(48 / 2.0, chi2 / 2.0)
    # 任意位置频率卡方（df=48，期望 n*7/49）
    exp_all = n * 7 / 49.0
    chi2_all = sum((all_freq[i] - exp_all) ** 2 / exp_all for i in range(1, 50))
    p_all = gammq(24.0, chi2_all / 2.0)
    # 遗漏（以特码计，从最新期往回数）
    missing = {}
    for num in range(1, 50):
        gap = 0
        for d in draws:
            if d["special"] == num:
                break
            gap += 1
        missing[num] = gap
    hot = sorted(sp_freq.items(), key=lambda kv: (-kv[1], kv[0]))
    stats["special"] = {
        "chi2": round(chi2, 2), "df": 48, "p_value": round(p, 4),
        "chi2_any_position": round(chi2_all, 2), "p_value_any_position": round(p_all, 4),
        "freq": sp_freq, "freq_any_position": all_freq,
        "hot_top10": [{"num": k, "count": v} for k, v in hot[:10]],
        "cold_top10": [{"num": k, "count": v} for k, v in hot[::-1][:10]],
        "missing_top10": sorted(({"num": k, "missing": v} for k, v in missing.items()),
                                key=lambda x: -x["missing"])[:10],
    }
    odd = sum(1 for d in draws if d["special"] % 2 == 1)
    big = sum(1 for d in draws if d["special"] >= 25)
    color = {}
    zodiac = {}
    for d in draws:
        color[d["special_color"]] = color.get(d["special_color"], 0) + 1
        zodiac[d["special_zodiac"]] = zodiac.get(d["special_zodiac"], 0) + 1
    stats["special"]["odd_even"] = {"odd": odd, "even": n - odd}
    stats["special"]["big_small"] = {"big(25-49)": big, "small(1-24)": n - big}
    stats["special"]["color"] = color
    stats["special"]["zodiac"] = zodiac
    # 日期覆盖检查（相邻期是否真的每天一期）
    dates = sorted(d["openTime"][:10] for d in draws)
    gaps = []
    for a, b in zip(dates, dates[1:]):
        da = datetime.strptime(a, "%Y-%m-%d")
        db = datetime.strptime(b, "%Y-%m-%d")
        if (db - da).days > 1:
            gaps.append({"from": a, "to": b, "days_missing": (db - da).days - 1})
    stats["coverage"] = {"date_range": [dates[0], dates[-1]],
                        "distinct_dates": len(dates),
                        "expected_if_daily": (datetime.strptime(dates[-1], "%Y-%m-%d")
                                              - datetime.strptime(dates[0], "%Y-%m-%d")).days + 1,
                        "gaps": gaps}
    return stats


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=900)
    ap.add_argument("--workers", type=int, default=12)
    ap.add_argument("--out", default=str(Path(__file__).resolve().parents[1] / "data"))
    args = ap.parse_args()

    now = datetime.now()
    # 开奖 21:32:32 出数; 21:32 后即可抓当天, 早于开奖才退回昨天
    draw_time = now.replace(hour=21, minute=32, second=0, microsecond=0)
    start = now if now >= draw_time else now - timedelta(days=1)
    issues = [issue_for_date(start - timedelta(days=i)) for i in range(args.days)]

    t0 = time.time()
    draws = []
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = {ex.submit(fetch_one, iss): iss for iss in issues}
        done = 0
        for fut in as_completed(futs):
            done += 1
            rec = fut.result()
            if rec:
                draws.append(rec)
            if done % 200 == 0:
                print("进度 %d/%d, 已获 %d 期" % (done, len(issues), len(draws)), flush=True)
    # 增量合并: 保留历史开奖, 按期号覆盖更新(防止小天数抓取覆盖全量库)
    out = Path(args.out)
    try:
        old = json.loads((out / "draws_raw.json").read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        old = []
    merged = {d["expect"]: d for d in old}
    for d in draws:
        merged[d["expect"]] = d
    # 源站发布时间有延迟: 21:32 后若当晚这期还没出, 最多等 4 分钟
    today_issue = issue_for_date(now)
    if now >= draw_time and today_issue not in merged:
        print("源站尚未发布 %s, 等待中(最多240秒)..." % today_issue, flush=True)
        for _ in range(16):
            time.sleep(15)
            rec = fetch_one(today_issue)
            if rec:
                merged[rec["expect"]] = rec
                print("已获取: %s 特码=%d" % (rec["expect"], rec["special"]), flush=True)
                break
    # 校验最近 3 期：重抓覆盖，防止源站短暂异常/串期
    _recent = []
    for _off in range(3):
        _rec = fetch_one(issue_for_date(now - timedelta(days=_off)))
        if _rec:
            merged[_rec["expect"]] = _rec
            _recent.append(_rec)
    _bad = verify_recent(_recent) if _recent else []
    if _bad:
        print("⚠️ 最近几期未能通过年度接口核验：", ",".join(_bad), flush=True)
    draws = sorted(merged.values(), key=lambda d: d["expect"], reverse=True)
    out.mkdir(parents=True, exist_ok=True)
    (out / "draws_raw.json").write_text(json.dumps(draws, ensure_ascii=False, indent=1), encoding="utf-8")
    with open(out / "draws.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["expect", "openTime", "n1", "n2", "n3", "n4", "n5", "n6",
                    "special", "special_color", "special_zodiac", "colors", "zodiacs"])
        for d in draws:
            w.writerow([d["expect"], d["openTime"], *d["numbers"], d["special"],
                        d["special_color"], d["special_zodiac"],
                        ",".join(d["colors"]), ",".join(d["zodiacs"])])

    if not draws:
        print("没有抓到任何数据，API 可能不可达。")
        sys.exit(1)

    stats = analyze(draws)
    (out / "stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=1), encoding="utf-8")

    sp = stats["special"]
    print("\n===== 抓取完成 (%.1fs) =====" % (time.time() - t0))
    print("共 %d 期 | %s ~ %s" % (stats["total_draws"], stats["first"]["date"][:10], stats["last"]["date"][:10]))
    cov = stats["coverage"]
    print("日期覆盖: %s ~ %s, %d 天数据 / 应有 %d 天, 缺口 %d 处" % (
        cov["date_range"][0], cov["date_range"][1], cov["distinct_dates"],
        cov["expected_if_daily"], len(cov["gaps"])))
    print("\n[特码均匀性卡方] X2=%.1f (df=48), p=%.4f  -> %s" % (
        sp["chi2"], sp["p_value"], "不拒绝均匀(看起来随机)" if sp["p_value"] > 0.05 else "偏离均匀!"))
    print("[任意位置卡方]   X2=%.1f, p=%.4f" % (sp["chi2_any_position"], sp["p_value_any_position"]))
    print("特码热号TOP10: " + ", ".join("%02d(%d)" % (x["num"], x["count"]) for x in sp["hot_top10"]))
    print("特码冷号TOP10: " + ", ".join("%02d(%d)" % (x["num"], x["count"]) for x in sp["cold_top10"]))
    print("特码遗漏TOP10: " + ", ".join("%02d(漏%d)" % (x["num"], x["missing"]) for x in sp["missing_top10"]))
    oe, bs = sp["odd_even"], sp["big_small"]
    print("特码 单/双: %d/%d | 大/小: %d/%d" % (oe["odd"], oe["even"], bs["big(25-49)"], bs["small(1-24)"]))
    print("特码波色: " + ", ".join("%s=%d" % kv for kv in sorted(sp["color"].items())))
    print("特码生肖: " + ", ".join("%s=%d" % kv for kv in sorted(sp["zodiac"].items(), key=lambda x: -x[1])))
    print("\n已保存: %s\\draws.csv / draws_raw.json / stats.json" % out)


if __name__ == "__main__":
    main()
