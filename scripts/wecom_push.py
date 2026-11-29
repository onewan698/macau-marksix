# -*- coding: utf-8 -*-
"""wecom_push.py — 每晚战报推送到企业微信群机器人
配置: 把机器人 Webhook 写进 data/wecom_webhook.txt（整行 URL）
     或设置环境变量 WECOM_WEBHOOK
用法: python wecom_push.py [--test]
"""
import json
import sys
import urllib.request
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CFG = ROOT / "data/wecom_webhook.txt"
SITE = "https://301399.xyz"


def load_hook():
    import os
    hook = os.environ.get("WECOM_WEBHOOK", "").strip()
    if hook:
        return hook
    if CFG.exists():
        return CFG.read_text(encoding="utf-8").strip()
    return ""


def build_content():
    draws = sorted(json.loads((ROOT / "data/draws_raw.json").read_text(encoding="utf-8")),
                   key=lambda d: d["expect"])
    last = draws[-1]
    lines = []
    lines.append("# 数据档案馆战报 · %s" % last["openTime"][:10])
    lines.append("> 期号 <font color=\"info\">%s</font> ｜ 特码 <font color=\"warning\">%02d</font> %s %s" % (
        last["expect"], last["special"], last["special_color"], last["special_zodiac"]))
    st = ROOT / "data/streak_status.json"
    if st.exists():
        s = json.loads(st.read_text(encoding="utf-8"))
        if s.get("signal"):
            lines.append("> <font color=\"warning\">🚨 进场信号：连黑 %d 期 → 下一期(%s) 第 9 档 100 元</font>" % (
                s["streak"], s["next_date"]))
        else:
            lines.append("> 观察模式：连黑 %d/%d 期（差 %d 期触发），下一期不下注" % (
                s["streak"], s["entry_after"], s["entry_after"] - s["streak"]))
    rb = ROOT / "data/real_bets.json"
    if rb.exists():
        r = json.loads(rb.read_text(encoding="utf-8"))
        pending = [b for b in r.get("bets", []) if b.get("state") == "pending"]
        if pending:
            b = pending[-1]
            lines.append("> 实票：%s 第%d档 %d 元 ｜ %s" % (
                b["date"], b.get("level", 1), b.get("stake", 0),
                " ".join("%02d" % x for x in b["picks"])))
    if SITE:
        lines.append("[打开网站](%s)" % SITE)
    return "\n".join(lines)


def send(content, hook):
    body = json.dumps({"msgtype": "markdown", "markdown": {"content": content}},
                      ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(hook, data=body,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


def main():
    hook = load_hook()
    if not hook:
        print("未配置 Webhook：请把企业微信群机器人地址写入 data/wecom_webhook.txt")
        sys.exit(2)
    content = build_content()
    if "--test" in sys.argv:
        content = "## 测试消息\n> 企业微信推送配置成功 · " + datetime.now().strftime("%Y-%m-%d %H:%M")
    try:
        r = send(content, hook)
    except Exception as e:
        print("推送失败:", type(e).__name__, e)
        sys.exit(1)
    if r.get("errcode") == 0:
        print("推送成功")
    else:
        print("推送返回错误:", r)
        sys.exit(1)
    print("---- 内容 ----")
    print(content)


if __name__ == "__main__":
    main()
