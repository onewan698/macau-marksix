# -*- coding: utf-8 -*-
"""ladder_plan.py — 正式方案: 真倍投阶梯（每中一次至少赚 30 元）

号码: 每期 10 个特码（日干五行相生策略）, 押 1 赔 47
注额: 按「连续未中档位」递增; 中一次即回 20 元重新计数
      20,20,20,30,40,50,60,80,100,130,160,200,260,330,420,530,680,860,1090,1390,
      1760,2240,2840,3610,4590,5830,7400,9400,11940,15170
约束: 任意档位中奖净利 >= 30 元（已验证）
本金: 全表 30 档走完需 71250 元; 10 连空 550 元; 15 连空 1920 元; 20 连空 6470 元
"""
LADDER = [20, 20, 20, 30, 40, 50, 60, 80, 100, 130,
          160, 200, 260, 330, 420, 530, 680, 860, 1090, 1390,
          1760, 2240, 2840, 3610, 4590, 5830, 7400, 9400, 11940, 15170]
MIN_PROFIT = 30
PAYOUT = 47
NUMBERS = 10
UNIT = 2          # 第 1 期: 10 个号 × 2 元 = 20 元
BANK0 = 71250     # 撑满 30 连空所需本金


def stake_at(level: int) -> int:
    """level 从 1 开始（连续未中档位）; 超过表长按最高档"""
    return LADDER[min(max(level, 1), len(LADDER)) - 1]


def win_profit(stake: int) -> int:
    """10 个号均分注额, 中一注回 47×(注额/10), 净赚 3.7×注额"""
    return round(stake * (PAYOUT / NUMBERS - 1))


def table():
    rows, L = [], 0
    for k, s in enumerate(LADDER, 1):
        rows.append((k, s, L, win_profit(s), win_profit(s) - L))
        L += s
    return rows


if __name__ == "__main__":
    print("%3s %7s %10s %10s %8s" % ("期", "注额", "此前累计亏", "中则净赚", "中后净利"))
    for k, s, L, g, net in table():
        print("%3d %6d %9d %9d %+8d" % (k, s, L, g, net))
    acc = 0
    for n in (10, 15, 20):
        acc = sum(x[1] for x in table()[:n])
        print("撑过 %d 连空需本金 %d 元" % (n, acc))
