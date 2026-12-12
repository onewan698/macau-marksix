# -*- coding: utf-8 -*-
"""每晚把「下单清单」推送到企业微信群机器人。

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
ORD = "①②③④⑤⑥⑦⑧⑨⑩"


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


def fmt_nums(nums, per_line=10):
    if not nums:
        return ""
    parts = ["%02d" % n for n in nums]
    lines = [" ".join(parts[i:i + per_line]) for i in range(0, len(parts), per_line)]
    return "\n".join('<font color="comment">%s</font>' % ln for ln in lines)


def build_content(plan):
    if not plan or not plan.get("items"):
        d = datetime.now().strftime("%Y-%m-%d %H:%M")
        return "## 六合彩提醒\n> %s\n> 今晚没有可买入的方案（全部观察中）\n[打开网站](%s)" % (d, SITE)

    exp = plan.get("next_expect") or ""
    date = plan.get("next_date") or ""
    total = plan.get("total") or 0
    lines = []
    lines.append("## 六合彩 %s 期 · 下单清单" % exp)
    lines.append("> %s 开奖 ｜ 合计 **%d 元**" % (date, total))
    lines.append("")

    for i, it in enumerate(plan["items"]):
        mark = ORD[i] if i < len(ORD) else "%d." % (i + 1)
        lines.append("**%s %s ｜ 第 %s 期 ｜ %d 元**" % (mark, it["name"], it.get("lv", "-"), it["stake"]))
        note = it.get("note") or ""
        if note:
            lines.append("> %s" % note)
        n = fmt_nums(it.get("nums") or [])
        if n:
            lines.append(n)
        lines.append("")

    watch = plan.get("watch") or []
    if watch:
        head = "观察中（%d 个）：" % len(watch)
        lines.append(head + "；".join(watch))
        lines.append("")

    lines.append("[打开网站](%s)" % SITE)
    return "\n".join(lines)


def send(content, hook):
    body = json.dumps({"msgtype": "markdown", "markdown": {"content": content}},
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
        content = "## 六合彩提醒 测试 ✅\n> 推送通道已打通 · %s\n[打开网站](%s)" % (
            datetime.now().strftime("%Y-%m-%d %H:%M"), SITE)
    else:
        content = build_content(load_plan())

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
