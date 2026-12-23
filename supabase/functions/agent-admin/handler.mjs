import {createHash, timingSafeEqual} from 'node:crypto';

const origin='https://zqwenn.github.io';
const headers={'access-control-allow-origin':origin,
  'access-control-allow-methods':'POST,OPTIONS',
  'access-control-allow-headers':'authorization,content-type',
  'cache-control':'private, no-store','x-content-type-options':'nosniff'};
const reply=(data,status=200)=>Response.json(data,{headers,status});
const uuid=/^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$/i;

export async function handle(req,fingerprint,report){
  if(req.method==='OPTIONS')return new Response(null,{headers,status:204});
  if(req.method!=='POST')return reply({},405);
  if(req.headers.has('origin')&&req.headers.get('origin')!==origin)return reply({},403);
  if(!/^[a-f0-9]{64}$/.test(fingerprint||''))return reply({},503);
  const credential=req.headers.get('authorization')||'';
  if(!/^Bearer akha_[a-f0-9]{64}$/.test(credential))return reply({},401);
  const digest=createHash('sha256').update(credential.slice(7)).digest('hex');
  const encode=new TextEncoder();
  if(!timingSafeEqual(encode.encode(digest),encode.encode(fingerprint)))return reply({},401);
  let scope;
  try{
    const body=await req.json();
    if(!body||typeof body!=='object'||Array.isArray(body)||
       Object.keys(body).some(k=>k!=='session'))return reply({},400);
    scope=body.session??null;
    if(scope!==null&&(typeof scope!=='string'||!uuid.test(scope)))return reply({},400);
  }catch{return reply({},400)}
  try{return reply(await report(scope))}catch{return reply({},503)}
}
