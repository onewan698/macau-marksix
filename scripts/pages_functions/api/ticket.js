// 签发短时票据（HMAC，绑定来访 IP）
const SECRET = "42fac4c05d3bcacb2cd9d1a774697a12";
async function hmacHex(msg){
  const enc = new TextEncoder();
  const k = await crypto.subtle.importKey('raw', enc.encode(SECRET), {name:'HMAC',hash:'SHA-256'}, false, ['sign']);
  const sig = await crypto.subtle.sign('HMAC', k, enc.encode(msg));
  return Array.from(new Uint8Array(sig)).map(b=>b.toString(16).padStart(2,'0')).join('');
}
export async function onRequestGet(context){
  const ip = context.request.headers.get('cf-connecting-ip') || '0.0.0.0';
  const t = Date.now();
  const sig = await hmacHex(t + '|' + ip);
  return new Response(JSON.stringify({t:t, sig:sig, v:1}), {
    headers: {'content-type':'application/json; charset=utf-8','cache-control':'no-store'}
  });
}
