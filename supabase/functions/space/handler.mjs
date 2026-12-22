// Owner is derived only from a 256-bit capability. Never forward caller headers to Storage.
const limit=5*1024*1024;
const uuid=/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;
const key=/^akh1_[0-9a-f]{64}$/;
const hex=bytes=>[...bytes].map(v=>v.toString(16).padStart(2,'0')).join('');
const hash=async bytes=>hex(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)));
const fingerprint=k=>hash(new TextEncoder().encode(k));
const headers={'access-control-allow-origin':'https://zqwenn.github.io',
 'access-control-allow-methods':'POST,OPTIONS','access-control-allow-headers':'authorization,content-type',
 'cache-control':'private, no-store','x-content-type-options':'nosniff'};
const reply=(data,status=200)=>Response.json(data,{headers,status});
const error=status=>reply({error:status},status);

async function read(req,max){
 const chunks=[];
 let size=0;
 if(!req.body)return null;
 for await(const chunk of req.body){
  size+=chunk.length;
  if(size>max)return null;
  chunks.push(chunk);
 }
 return new Uint8Array(await new Blob(chunks).arrayBuffer());
}
export async function handle(req,backend){
 if(req.method==='OPTIONS')return new Response(null,{headers,status:204});
 if(req.method!=='POST')return error(405);
 const op=new URL(req.url).pathname.split('/').pop();
 if(!['create','list','rotate','save','read','submit','withdraw'].includes(op))return error(404);
 const credential=req.headers.get('authorization')||'';
 if(op!=='create'&&(!credential.startsWith('Bearer ')||!key.test(credential.slice(7))))return error(401);
 const generated=()=> 'akh1_'+hex(crypto.getRandomValues(new Uint8Array(32)));
 const token=op==='create'?generated():credential.slice(7);
 const fp=await fingerprint(token);
 const rpc=(action,entry={})=>backend.rpc({fingerprint_in:fp,action_in:action,entry});
 try{
  if(op==='create'||op==='list'||op==='rotate'){
   const fresh=op==='rotate'?generated():token;
   const data=await rpc(op,op==='rotate'?{replacement:await fingerprint(fresh)}:{});
   if(data.error)return error(data.error);
   return reply(op==='list'?data:{space:data.space,key:fresh});
  }
  let meta,bytes;
  try{
   const raw=await read(req,op==='save'?limit+8192:1024);
   if(!raw)return error(413);
   if(op==='save'){
    const form=await new Response(raw,{headers:{'content-type':req.headers.get('content-type')||''}}).formData();
    meta=JSON.parse(form.get('meta'));
    const file=form.get('file');
    if(!file?.size||file.size>limit)return error(413);
    bytes=new Uint8Array(await file.arrayBuffer());
   }else meta=JSON.parse(new TextDecoder().decode(raw));
  }catch{return error(400)}
  if(!meta||typeof meta!=='object'||Array.isArray(meta))return error(400);
  const {asset,revision}=meta;
  if(!Number.isSafeInteger(revision)||revision<0||revision>200||
     !(op==='save'&&revision===0&&asset==null)&&!(revision>0&&typeof asset==='string'&&uuid.test(asset)))return error(400);
  const fields=op==='save'?['asset','revision','title','repo','kind','linked','linked_revision']:['asset','revision'];
  if(!Object.keys(meta).every(k=>fields.includes(k)))return error(400);
  if(op==='save'){
   if(typeof meta.title!=='string'||!meta.title.trim()||meta.title.length>120||/[\x00-\x1f]/.test(meta.title)||
      !['ms','cann','ie'].includes(meta.repo)||!['case','trace'].includes(meta.kind))return error(400);
   if(meta.linked!=null||meta.linked_revision!=null){
    if(meta.kind!=='case'||typeof meta.linked!=='string'||!uuid.test(meta.linked)||
       !Number.isInteger(meta.linked_revision)||meta.linked_revision<1||meta.linked_revision>200)return error(400);
   }
   if(meta.kind==='case'){
    if(bytes.length>262144)return error(413);
    try{
     const text=new TextDecoder('utf-8',{fatal:true}).decode(bytes);
     if(!text.trim()||text.includes('\0'))return error(400);
    }catch{return error(400)}
   }else if(bytes.length<22||bytes[0]!==80||bytes[1]!==75||bytes[2]!==3||bytes[3]!==4)return error(400);
   const entry={...meta,title:meta.title.trim(),bytes:bytes.length,digest:await hash(bytes),object:crypto.randomUUID()};
   const permit=await rpc('check',entry);
   if(permit.error)return error(permit.error);
   await backend.put(entry.object,bytes,meta.kind);
   const result=await rpc('save',entry);
   if(result.error){
    await backend.remove(entry.object);
    return error(result.error);
   }
   return reply(result,201);
  }
  const data=await rpc(op,{asset,revision});
  if(data.error)return error(data.error);
  if(op!=='read')return reply(data);
  const blob=await backend.get(data.object);
  if(await hash(blob)!==data.digest)return error(502);
  return new Response(blob,{headers:{...headers,'content-type':'application/octet-stream',
    'content-disposition':'attachment; filename="akh-v'+revision+(data.kind==='case'?'.md':'.zip')+'"'}});
 }catch{return error(503)}
}
