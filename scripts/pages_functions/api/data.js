// 校验票据后下发数据
const SECRET = "42fac4c05d3bcacb2cd9d1a774697a12";
const PAYLOAD = "https://raw.githubusercontent.com/onewan698/macau-marksix/main/payload.json";
async function hmacHex(msg){
  const enc = new TextEncoder();
  const k = await crypto.subtle.importKey('raw', enc.encode(SECRET), {name:'HMAC',hash:'SHA-256'}, false, ['sign']);
  const sig = await crypto.subtle.sign('HMAC', k, enc.encode(msg));
  return Array.from(new Uint8Array(sig)).map(b=>b.toString(16).padStart(2,'0')).join('');
}
export async function onRequestGet(context){
  const url = new URL(context.request.url);
  const t = parseInt(url.searchParams.get('t') || '0', 10);
  const sig = url.searchParams.get('sig') || '';
  const ip = context.request.headers.get('cf-connecting-ip') || '0.0.0.0';
  const bad = (msg, code) => new Response(JSON.stringify({error:msg}), {status:code||401, headers:{'content-type':'application/json; charset=utf-8','cache-control':'no-store'}});
  if(!t || !sig) return bad('missing ticket');
  if(Math.abs(Date.now() - t) > 300000) return bad('ticket expired');
  if(await hmacHex(t + '|' + ip) !== sig) return bad('bad signature', 403);
  let body = null;
  try { const a = await context.env.ASSETS.fetch(new URL('/payload.json', url)); if (a.ok) body = await a.text(); } catch(e) {}
  if (!body) {
    const bust = Math.floor(Date.now() / 60000);
    const r = await fetch(PAYLOAD + "?v=" + bust, {cf:{cacheTtl:60, cacheEverything:true}});
    if (r.ok) body = await r.text();
  }
  if(!body) return bad('payload unavailable', 502);
  return new Response(body, {headers:{'content-type':'application/json; charset=utf-8','cache-control':'no-store'}});
}
