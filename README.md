# 澳门六合彩 · 数据档案馆（非官方）

主站 https://301399.xyz （Cloudflare Pages）· 备用 https://onewan698.github.io/macau-marksix/

## 自动化（GitHub Actions，无需本机）

每天北京时间 **21:32** `nightly.yml` 自动执行：

1. 抓最新开奖（没刷到 10 秒后重试，脚本内部还会轮询最长 240 秒）
2. 结算实票（观察模式）→ `data/real_bets.json`
3. 「日干五行相生」连黑观察 → `data/streak_status.json`
4. `scripts/build_site.py` 重建 → `site/index.html` 并复制到根 `index.html`（GitHub Pages 直接服务）
5. 冒烟测试（node）
6. 提交并推送数据 + 站点
7. 企业微信推送（Secret `WECOM_WEBHOOK`，未配置时跳过）
8. 部署 Cloudflare Pages（Secret `CLOUDFLARE_API_TOKEN` / `CLOUDFLARE_ACCOUNT_ID`）

也可在 Actions 页手动 **Run workflow** 立即刷新。

## 目录

| 路径 | 说明 |
|---|---|
| `index.html` | 线上站点（构建产物，勿手改） |
| `scripts/` | 全流程 Python/JS 脚本（仅标准库） |
| `data/` | 开奖数据、实票账本、连黑状态、会员卡密、站点密钥 |
| `analysis/` | 站点构建依赖的回测结果 |

## 维护

- 加会员卡密：编辑 `data/members.json` 后 push，Actions 会自动重建部署。
- 所有脚本时区以 `TZ=Asia/Shanghai` 运行；路径全部相对仓库根，本机/Linux 通用。
- 数据源：history.macaumarksix.com（非官方）。
