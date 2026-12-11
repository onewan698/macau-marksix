// 站点脚本冒烟测试（外壳化版本）：DOM/localStorage/fetch 桩 + 可选解锁会员路径
const fs = require('fs');
const path = require('path');
const src = fs.readFileSync(process.argv[2], 'utf8');
const code = process.argv[3];
const store = {};
global.document = {
  getElementById: (id) => store[id] || (store[id] = {
    innerHTML: '', textContent: '', value: '', style: {},
    addEventListener: () => {}, contains: () => false,
  }),
  addEventListener: () => {},
  querySelectorAll: () => [],
  querySelector: () => null,
};
global.window = global;
global.localStorage = { _d: {}, getItem(k) { return this._d[k] || null; }, setItem(k, v) { this._d[k] = v; } };
function loadPayload(){
  const pjson = path.join(process.cwd(), 'site', 'payload.json');
  if (fs.existsSync(pjson)) return JSON.parse(fs.readFileSync(pjson, 'utf8'));
  const w = fs.readFileSync(path.join(process.cwd(), 'site', '_worker.js'), 'utf8');
  const mm = w.match(/const DATA = ("(?:[^"\\]|\\.)*");/);
  if (!mm) throw new Error('worker 内未找到 DATA');
  return JSON.parse(JSON.parse(mm[1]));
}
global.fetch = async (u) => {
  if (String(u).indexOf('/api/ticket') >= 0) return { ok: true, json: async () => ({ t: 1, sig: 'stub' }) };
  const p = loadPayload();
  return { ok: true, json: async () => p };
};
(async () => {
  try {
    eval(src);
  } catch (e) {
    console.log('RUNTIME ERROR: ' + e.message);
    process.exit(1);
  }
  for (let i = 0; i < 50 && typeof globalThis.__unlock !== 'function'; i++) await new Promise(r => setTimeout(r, 20));
  if (typeof globalThis.__unlock !== 'function') { console.log('BOOT FAILED: __unlock 未注册'); process.exit(1); }
  if (code) {
    try {
      const ok = globalThis.__unlock(code);
      console.log('unlock(' + code + ') => ' + ok);
      if (!ok) process.exit(3);
      const bad2 = globalThis.__unlock('WRONG-CODE');
      if (bad2) { console.log('负例失败: 错误卡密也能解锁!'); process.exit(4); }
      console.log('负例通过: 错误卡密被拒');
    } catch (e) {
      console.log('UNLOCK ERROR: ' + e.message);
      process.exit(2);
    }
  }
  const bad = [];
  for (const [k, v] of Object.entries(store)) {
    const s = (v.innerHTML || '') + '|' + (v.textContent || '');
    if (/NaN|undefined|\[object/.test(s)) bad.push(k + ' => ' + s.replace(/\s+/g, ' ').slice(0, 140));
  }
  console.log('rendered ids: ' + Object.keys(store).length + ' 个');
  if (bad.length) { console.log('PROBLEMS:\n' + bad.join('\n')); process.exit(2); }
  console.log('All render OK');
})();
// trigger nightly 2026-12-11 22:28
