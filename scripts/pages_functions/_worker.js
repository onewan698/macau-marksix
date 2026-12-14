// Pages 高级模式：/api/* 走签名票据，其余交给静态资源
const SECRET = "42fac4c05d3bcacb2cd9d1a774697a12";
const DATA = __DATA_JSON__;
async function hmacHex(msg){
  const enc = new TextEncoder();
  const k = await crypto.subtle.importKey('raw', enc.encode(SECRET), {name:'HMAC',hash:'SHA-256'}, false, ['sign']);
  const sig = await crypto.subtle.sign('HMAC', k, enc.encode(msg));
  return Array.from(new Uint8Array(sig)).map(b=>b.toString(16).padStart(2,'0')).join('');
}
function j(o, status){
  return new Response(JSON.stringify(o), {status:status||200, headers:{'content-type':'application/json; charset=utf-8','cache-control':'no-store'}});
}
export default {
  async fetch(request, env){
    const url = new URL(request.url);
    // 防跨站盗用接口：第三方站点发起的请求直接拒绝
    const sfs = request.headers.get('sec-fetch-site');
    // 只拦跨站调用接口；跨站打开页面（如从微信/企业微信点进来）放行
    if (sfs === 'cross-site' && url.pathname.startsWith('/api/')) return j({error:'forbidden'}, 403);
    const ip = request.headers.get('cf-connecting-ip') || '0.0.0.0';
    if (url.pathname === '/api/pushdata'){
      if (request.headers.get('x-push-key') !== SECRET) return j({error:'forbidden'}, 403);
      return new Response(DATA, {headers:{'content-type':'application/json; charset=utf-8','cache-control':'no-store'}});
    }
    if (url.pathname === '/api/ticket'){
      const t = Date.now();
      const sig = await hmacHex(t + '|' + ip);
      return j({t: t, sig: sig, v: 1});
    }
    if (url.pathname === '/api/data'){
      const t = parseInt(url.searchParams.get('t') || '0', 10);
      const sig = url.searchParams.get('sig') || '';
      if (!t || !sig) return j({error:'missing ticket'}, 401);
      if (Math.abs(Date.now() - t) > 300000) return j({error:'ticket expired'}, 401);
      if (await hmacHex(t + '|' + ip) !== sig) return j({error:'bad signature'}, 403);
      return new Response(DATA, {headers:{'content-type':'application/json; charset=utf-8','cache-control':'no-store'}});
    }
    return env.ASSETS.fetch(request);
  }
}
