// 六合彩下单清单 · Cloudflare 定时推送 Worker
// 每天 17:30（北京时间）触发：拉取站点数据 → 生成清单 → 企业微信推送
// 当天没有可买方案则不推送。

const SITE = "https://301399.xyz";

function n2(nums) {
  return nums.map((n) => String(n).padStart(2, "0")).join(" ");
}

function perNum(stake, count) {
  if (!count) return stake;
  const v = stake / count;
  return Number.isInteger(v) ? v : Math.round(v * 10) / 10;
}

function formatFromData(d) {

  const exp = (d.plan10 && d.plan10.next_expect) || "";
  const date = (d.plan10 && d.plan10.next_date) || "";
  const items = [];
  const groups = {};

  const p10 = d.plan10;
  if (p10 && p10.status && p10.status.mode === "bet" && p10.status.stake > 0) {
    items.push(`10 号：特 ${n2(p10.picks || [])}  各${perNum(p10.status.stake, 10)}`);
  }
  const pB = d.planB;
  if (pB && pB.status && pB.status.mode === "bet" && pB.status.stake > 0) {
    items.push(`20 号：特 ${n2(pB.picks || [])}  各${perNum(pB.status.stake, 20)}`);
  }
  if (Array.isArray(d.numPlans)) {
    for (const np of d.numPlans) {
      if (!np || !np.status || np.status.mode !== "bet" || !(np.status.stake > 0)) continue;
      items.push(`${np.N} 号：特 ${n2(np.picks || [])}  各${perNum(np.status.stake, np.N)}`);
    }
  }
  if (d.p4 && Array.isArray(d.p4.rows)) {
    for (const r of d.p4.rows) {
      const st = r.status || {};
      if (st.mode === "bet" && st.stake > 0) {
        groups["三连肖："] = groups["三连肖："] || [];
        groups["三连肖："].push(`${(r.trio || "").replace(/\//g, " ")}-${st.stake}`);
      }
    }
  }

  let total = 0;
  if (p10 && p10.status && p10.status.mode === "bet") total += p10.status.stake || 0;
  if (pB && pB.status && pB.status.mode === "bet") total += pB.status.stake || 0;
  if (d.p4 && Array.isArray(d.p4.rows)) {
    for (const r of d.p4.rows) {
      const st = r.status || {};
      if (st.mode === "bet") total += st.stake || 0;
    }
  }
  if (Array.isArray(d.numPlans)) {
    for (const np of d.numPlans) {
      if (np && np.status && np.status.mode === "bet") total += np.status.stake || 0;
    }
  }

  if (total === 0) return { text: "", reason: "no-plans" };

  const lines = [`${exp} 期 · ${date}`, ""];
  lines.push(...items);
  if (items.length) lines.push("");
  for (const [title, rows] of Object.entries(groups)) {
    lines.push(title);
    lines.push(...rows);
    lines.push("");
  }
  lines.push(`合计：${total}`);
  return { text: lines.join("\n").trim(), reason: "ok" };
}

async function buildText(env) {
  const resp = await fetch(SITE + "/api/pushdata", {
    headers: { "x-push-key": env.PUSH_KEY },
    cf: { cacheTtl: 60 },
  });
  if (!resp.ok) return { text: "", reason: "pushdata " + resp.status };
  const d = await resp.json();
  return formatFromData(d);
}

async function sendWeCom(env, text) {
  const body = JSON.stringify({ msgtype: "text", text: { content: text } });
  const r = await fetch(env.WECOM_WEBHOOK, {
    method: "POST",
    headers: { "content-type": "application/json; charset=utf-8" },
    body,
  });
  return await r.json();
}

async function run(env) {
  const { text, reason } = await buildText(env);
  if (!text) return { ok: true, skipped: true, reason };
  const r = await sendWeCom(env, text);
  return { ok: r && r.errcode === 0, reason: "sent", resp: r, preview: text };
}

export default {
  async scheduled(event, env, ctx) {
    ctx.waitUntil(run(env));
  },
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.searchParams.get("test") === "1") {
      const r = await sendWeCom(env, "六合彩定时推送 测试 ✅\n" + new Date().toISOString());
      return new Response(JSON.stringify(r), { headers: { "content-type": "application/json" } });
    }
    if (url.searchParams.get("sim") === "1") {
      const fake = {
        plan10: { next_expect: "2026347", next_date: "2026-12-13", picks: [11,18,19,24,25,26,27,32,33,34], status: { mode: "bet", stake: 300 } },
        planB: { picks: [], status: { mode: "watch", stake: 0 } },
        p4: { rows: [
          { trio: "鼠/虎/蛇", status: { mode: "watch", stake: 0 } },
          { trio: "鼠/蛇/狗", status: { mode: "bet", stake: 100 } },
        ] },
      };
      return new Response(JSON.stringify(formatFromData(fake)), { headers: { "content-type": "application/json" } });
    }
    if (url.searchParams.get("dry") === "1") {
      const r = await buildText(env);
      return new Response(JSON.stringify(r), { headers: { "content-type": "application/json" } });
    }
    if (url.searchParams.get("run") === "1") {
      const r = await run(env);
      return new Response(JSON.stringify(r), { headers: { "content-type": "application/json" } });
    }
    return new Response("macau-cron ok");
  },
};
