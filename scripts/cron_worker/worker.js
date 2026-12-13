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
  const pB = d.planB;
  // 号码去重：先生效的方案占用号码，后面的方案只推未覆盖的号
  let numPlansTotal = 0;
  {
    const seq = [];
    if (p10 && p10.status && p10.status.mode === "bet" && p10.status.stake > 0)
      seq.push({ picks: p10.picks || [], N: 10, stake: p10.status.stake });
    if (pB && pB.status && pB.status.mode === "bet" && pB.status.stake > 0)
      seq.push({ picks: pB.picks || [], N: 20, stake: pB.status.stake });
    if (Array.isArray(d.numPlans)) {
      d.numPlans
        .filter((np) => np && np.status && np.status.mode === "bet" && np.status.stake > 0)
        .sort((a, b) => a.N - b.N)
        .forEach((np) => seq.push({ picks: np.picks || [], N: np.N, stake: np.status.stake }));
    }
    const used = new Set();
    for (const it of seq) {
      const left = it.picks.filter((n) => !used.has(n));
      for (const n of it.picks) used.add(n);
      if (!left.length) continue;
      const per = perNum(it.stake, it.N);
      numPlansTotal += Math.round(per * left.length);
      items.push(`特 ${n2(left)}  各${per}`);
    }
  }

  let total = 0;
  if (d.p4 && Array.isArray(d.p4.rows)) {
    for (const r of d.p4.rows) {
      const st = r.status || {};
      if (st.mode === "bet") total += st.stake || 0;
    }
  }
  total += numPlansTotal;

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
        plan10: { next_expect: "2026347", next_date: "2026-12-13",
          picks: [11,18,19,24,25,26,27,32,33,34], status: { mode: "bet", stake: 300 } },
        planB: { picks: [11,18,19,24,25,26,27,32,33,34,7,9,16,21,23,30,31,35,40,45],
          status: { mode: "bet", stake: 100 } },
        numPlans: [
          { N: 5, picks: [25,26,27,32,33], status: { mode: "bet", stake: 200 } },
          { N: 8, picks: [18,25,26,27,32,33,34,35], status: { mode: "bet", stake: 360 } },
        ],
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
