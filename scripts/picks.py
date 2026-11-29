# -*- coding: utf-8 -*-
"""
选号算法军火库：统系统计系 / 玄学道家系 / 天马行空系
统一接口: strat(hist, d) -> list[10]
  hist: 截止昨日的开奖列表(升序), d: 开奖日 date
所有玄学均按民俗规则实现，纯属娱乐。
"""
import random
from datetime import date

ZOD = ['鼠', '牛', '虎', '兔', '龙', '蛇', '马', '羊', '猴', '鸡', '狗', '猪']
CNY = {2023: (1, 22), 2024: (2, 10), 2025: (1, 29), 2026: (2, 17), 2027: (2, 6)}
ELEMENT_GROUPS = {  # 与澳门六合彩官网五行表一致
    '金': {2, 3, 10, 11, 24, 25, 32, 33, 40, 41},
    '木': {6, 7, 14, 15, 22, 23, 36, 37, 44, 45},
    '水': {12, 13, 20, 21, 28, 29, 42, 43},
    '火': {8, 9, 16, 17, 30, 31, 38, 39, 46, 47},
    '土': {1, 4, 5, 18, 19, 26, 27, 34, 35, 48, 49},
}
GEN = {'金': '土', '土': '火', '火': '木', '木': '水', '水': '金'}  # 生我者(母)
GAN = ['甲', '乙', '丙', '丁', '戊', '己', '庚', '辛', '壬', '癸']
GAN_WX = {'甲': '木', '乙': '木', '丙': '火', '丁': '火', '戊': '土', '己': '土',
          '庚': '金', '辛': '金', '壬': '水', '癸': '水'}
ZHI = ['子', '丑', '寅', '卯', '辰', '巳', '午', '未', '申', '酉', '戌', '亥']
SANHE_IDX = [{8, 0, 4}, {2, 6, 10}, {5, 9, 1}, {11, 3, 7}]  # 申子辰/寅午戌/巳酉丑/亥卯未 的地支索引
# 灵棋经数理吉凶(民俗传本): 吉数 38 个
LINGJI_JI = [1, 3, 4, 6, 7, 9, 10, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 23, 24,
             25, 26, 27, 28, 29, 30, 31, 33, 36, 37, 39, 41, 42, 43, 45, 46, 47, 48, 49]
ANCHOR = date(2000, 1, 1)   # 通书口径: 2000-01-01 为戊戌日(六十甲子序 34, 甲子=0)
ANCHOR_IDX = 34


def _mod49(x):
    return (x - 1) % 49 + 1


def _pad10(nums, seed):
    """去重后补足 10 个号（用 seed 确定性地补）"""
    out = sorted(set(nums))
    i = 0
    while len(out) < 10:
        cand = _mod49(seed + i * 7 + 3)
        if cand not in out:
            out.append(cand)
        i += 1
    return sorted(out[:10])


def _rot10(pool, seed):
    pool = sorted(pool)
    off = seed % len(pool)
    return sorted((pool[off:off + 10] + pool[:off])[:10])


def day_ganzhi(d):
    i = ((d - ANCHOR).days + ANCHOR_IDX) % 60
    return GAN[i % 10], ZHI[i % 12]


def year_animal(d):
    y = d.year
    if y in CNY:
        m, dd = CNY[y]
        if (d.month, d.day) < (m, dd):
            y -= 1
    return ZOD[(y - 2020) % 12]


def zodiac_of(n, d):
    a = ZOD.index(year_animal(d))
    return ZOD[(a - (n - 1)) % 12]


# ============ 统系统计系 ============
FIXED10 = sorted(random.Random(42).sample(range(1, 50), 10))


def s_random_daily(hist, d):
    """量子骰子: 每天按日期重新掷 10 个号(真随机基准)"""
    return sorted(random.Random(d.toordinal()).sample(range(1, 50), 10))


def s_random_fixed(hist, d):
    """天选 10 号: 一辈子只买同一组随机号"""
    return FIXED10


def s_hot(hist, d):
    f = {i: 0 for i in range(1, 50)}
    for x in hist:
        f[x["special"]] += 1
    return sorted(sorted(range(1, 50), key=lambda n: (-f[n], n))[:10])


def s_cold(hist, d):
    last = {i: -1 for i in range(1, 50)}
    for idx, x in enumerate(hist):
        last[x["special"]] = idx
    return sorted(sorted(range(1, 50), key=lambda n: (-(idx - last[n]), n))[:10])


def s_mean(hist, d):
    """回归中枢: 永远买离均值 24.5 最近的 20-29"""
    return list(range(20, 30))


def s_trend(hist, d):
    """特码线性趋势外推: 取最近30期特码拟合直线, 明天落在哪就买最近10个号"""
    n = len(hist)
    ys = [x["special"] for x in hist[-30:]]
    xs = list(range(n - 30, n))
    mx = sum(xs) / 30
    my = sum(ys) / 30
    den = sum((x - mx) ** 2 for x in xs) or 1
    b = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / den
    yhat = my + b * (n - mx)
    return sorted(sorted(range(1, 50), key=lambda v: (abs(v - yhat), v))[:10])


# ============ 玄学道家系 ============
def s_wuxing(hist, d):
    """日干五行相生: 当日天干五行 + 生我者五行的号, 按日轮转取10"""
    g, _z = day_ganzhi(d)
    me = GAN_WX[g]
    mother = GEN[me]
    return _rot10(ELEMENT_GROUPS[me] | ELEMENT_GROUPS[mother], d.toordinal())


def s_zodiac(hist, d):
    """日支三合: 当日地支三合局对应生肖的全部号码, 按日轮转取10"""
    _g, z = day_ganzhi(d)
    bi = ZHI.index(z)
    grp = next(it for it in SANHE_IDX if bi in it)
    zods = {ZOD[i] for i in grp}
    nums = [n for n in range(1, 50) if zodiac_of(n, d) in zods]
    return _rot10(nums, d.toordinal())


def s_lingji(hist, d):
    """灵棋经吉数: 38 个民俗吉数, 按日轮转取10"""
    return _rot10(LINGJI_JI, d.toordinal())


def s_yijing(hist, d):
    """梅花易数(简化): 年支序+月+日 起上卦, 加亥时(开奖时刻)起下卦, 卦序演化10号"""
    ynum = (d.year - 1984) % 12 + 1
    total = ynum + d.month + d.day
    up = total % 8 or 8
    down = (total + 12) % 8 or 8
    moving = (total + 12) % 6 or 6
    gua = up * 8 + down
    base = _mod49(gua * 7 + moving)
    return _pad10([_mod49(base + i * 4 + i * i % 7) for i in range(12)], d.day)


def s_sum10(hist, d):
    """合数法: 押“下期特码十位数+个位数”——按上期特码的数字根与头数展开10号"""
    s = hist[-1]["special"]
    a, b = s // 10, s % 10
    return _pad10([a, b, a + b, abs(a - b) or 9, _mod49(a * b * 7),
                   _mod49(s + 10), _mod49(s - 10), 10 * a + b if 10 * a + b <= 49 else 49],
                  s + d.day)


# ============ 天马行空系 ============
def s_drift7(hist, d):
    """特码漂移: 上期特码 +7×k (k=1..10) 绕圈"""
    s = hist[-1]["special"]
    return sorted({_mod49(s + 7 * k) for k in range(1, 11)})


def s_mirror(hist, d):
    """镜像对称: 50 - 上期 7 个号, 再补 3 个"""
    s = hist[-1]["special"]
    nums = {50 - s} | {50 - x for x in hist[-1]["numbers"]}
    for k in range(25, 30):
        nums.add(_mod49(s + k))
    return _pad10(nums, s)


def s_repeat(hist, d):
    """恋旧者: 上期开过的 7 个号必买, 再带它们的邻居 3 个"""
    prev = hist[-1]["numbers"] + [hist[-1]["special"]]
    nums = set(prev)
    for k in range(1, 4):
        nums.add(_mod49(prev[0] + k))
    return _pad10(nums, prev[0])


def s_datecode(hist, d):
    """日期密码学: 20261111 拆出数字/两位数窗/年月日余数, 拼 10 个号"""
    s = "%d%02d%02d" % (d.year, d.month, d.day)
    vals = []
    for ch in s:
        if ch != '0':
            vals.append(int(ch))
    for i in range(len(s) - 1):
        w = int(s[i:i + 2])
        if 1 <= w <= 49:
            vals.append(w)
    vals += [d.year % 49, d.month * 2, d.day, _mod49(d.toordinal())]
    return _pad10(vals, d.day)


STRATS = {
    "量子骰子(每日随机)": ("统计", s_random_daily),
    "天选10号(终身一组)": ("统计", s_random_fixed),
    "热号10": ("统计", s_hot),
    "冷号10(追遗漏)": ("统计", s_cold),
    "回归中枢20-29": ("统计", s_mean),
    "特码趋势外推": ("统计", s_trend),
    "日干五行相生": ("玄学", s_wuxing),
    "日支三合生肖": ("玄学", s_zodiac),
    "灵棋经吉数": ("玄学", s_lingji),
    "梅花易数起卦": ("玄学", s_yijing),
    "上期数字合数法": ("玄学", s_sum10),
    "特码+7漂移": ("天马", s_drift7),
    "镜像50对称": ("天马", s_mirror),
    "恋旧 repeats": ("天马", s_repeat),
    "日期密码学": ("天马", s_datecode),
}
