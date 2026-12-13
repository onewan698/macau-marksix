# -*- coding: utf-8 -*-
"""每晚把「下单清单」推送到企业微信群机器人（简洁下单格式）。

数据来源：data/daily_push.json（由 build_site.py 生成）
Webhook：环境变量 WECOM_WEBHOOK（GitHub Secret），或 data/wecom_webhook.txt（本地）
用法：python scripts/wecom_push.py [--test] [--dry]
"""
import json
import os
import sys
import urllib.request
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITE = "https://301399.xyz"


def load_hook():
    hook = os.environ.get("WECOM_WEBHOOK", "").strip()
    if hook:
        return hook
    cfg = ROOT / "data/wecom_webhook.txt"
    if cfg.exists():
        return cfg.read_text(encoding="utf-8").strip()
    return ""


def load_plan():
    p = ROOT / "data/daily_push.json"
    if not p.exists():
        return None
    return json.loads(p.read_text(encoding="utf-8"))


def n2(nums):
    return " ".join("%02d" % n for n in nums)


def per_num(stake, count):
    return max(1, round(stake / count)) if count else stake


def build_content(plan):
    if not plan or not plan.get("items"):
        d = datetime.now().strftime("%Y-%m-%d %H:%M")
        return "%s\n今晚无可买入方案（全部观察中）\n%s" % (d, SITE)

    exp = plan.get("next_expect") or ""
    date = plan.get("next_date") or ""
    total = plan.get("total") or 0
    items = plan["items"]

    special_lines = []      # 特码类（号码 / 三肖）
    groups = {}             # 其他玩法：标题 -> 行列表

    for it in items:
        name = it["name"]
        nums = it.get("nums") or []
        stake = int(it["stake"])
        if name.startswith("10 号") or name.startswith("20 号"):
            special_lines.append("特 %s  各%d" % (n2(nums), per_num(stake, len(nums) or 1)))
        elif name.startswith("三肖中特"):
            trio = name.replace("三肖中特 ", "")
            special_lines.append("特  %s  各%d" % (trio, per_num(stake, len(nums) or 12)))
        elif name.startswith("四连肖"):
            groups.setdefault("四连肖：", []).append("%s-%d" % (name.replace("四连肖 ", "").replace("/", " "), stake))
        elif name.startswith("三连肖"):
            groups.setdefault("三连肖：", []).append("%s-%d" % (name.replace("三连肖 ", "").replace("/", " "), stake))
        elif name.startswith("复式三肖"):
            groups.setdefault("复式三肖：", []).append("%s-%d" % (name.replace("复式三肖 ", "").replace("/", " "), stake))
        else:
            groups.setdefault("其他：", []).append("%s-%d" % (name, stake))

    lines = ["%s 期 · %s" % (exp, date), ""]
    lines.extend(special_lines)
    if special_lines:
        lines.append("")
    for title, rows in groups.items():
        lines.append(title)
        lines.extend(rows)
        lines.append("")
    lines.append("合计：%d" % total)
    return "\n".join(lines).rstrip()


def send(content, hook):
    body = json.dumps({"msgtype": "text", "text": {"content": content}},
                      ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(hook, data=body,
                                 headers={"Content-Type": "application/json; charset=utf-8"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


def main():
    hook = load_hook()
    if not hook:
        print("未配置 Webhook：请设置环境变量 WECOM_WEBHOOK 或写入 data/wecom_webhook.txt")
        sys.exit(2)

    if "--test" in sys.argv:
        content = "六合彩提醒 测试 ✅\n推送通道已打通 · %s\n%s" % (
            datetime.now().strftime("%Y-%m-%d %H:%M"), SITE)
    else:
        plan = load_plan()
        if not plan or not plan.get("items"):
            print("今日无可买入方案，跳过推送")
            return
        content = build_content(plan)

    if "--dry" in sys.argv:
        print(content)
        return

    try:
        r = send(content, hook)
    except Exception as e:
        print("推送失败:", type(e).__name__, e)
        sys.exit(1)

    if r.get("errcode") == 0:
        print("推送成功")
        print("---- 内容 ----")
        print(content)
    else:
        print("推送返回错误:", r)
        sys.exit(1)


if __name__ == "__main__":
    main()
