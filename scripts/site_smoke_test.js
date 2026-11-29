// 站点脚本冒烟测试：DOM/localStorage 桩 + 可选解锁会员路径
const fs = require('fs');
const src = fs.readFileSync(process.argv[2], 'utf8');
const store = {};
global.document = {
  getElementById: (id) => store[id] || (store[id] = {
    innerHTML: '', textContent: '', value: '', style: {},
    addEventListener: () => {}, contains: () => false,
  }),
  addEventListener: () => {},
};
global.localStorage = { _d: {}, getItem(k) { return this._d[k] || null; }, setItem(k, v) { this._d[k] = v; } };
try {
  eval(src);
} catch (e) {
  console.log('RUNTIME ERROR: ' + e.message);
  process.exit(1);
}
if (process.argv[3]) {
  try {
    const ok = unlock(process.argv[3]);
    console.log('unlock(' + process.argv[3] + ') => ' + ok);
    if (!ok) process.exit(3);
    const bad2 = unlock('WRONG-CODE');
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
console.log('rendered ids: ' + Object.keys(store).join(', '));
if (bad.length) { console.log('PROBLEMS:\n' + bad.join('\n')); process.exit(2); }
console.log('All render OK');
