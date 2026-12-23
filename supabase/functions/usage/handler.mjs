const uuid = /^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$/;
const digest = /^[a-f0-9]{64}$/;
const kinds = ['retrieved','opened','source_clicked','adopted','verified','rejected','inconclusive','feedback'];
const reasons = ['helpful','incorrect','outdated','unclear','incompatible'];
function valid(e) {
  return e && Object.keys(e).every(k=>['id','session','card','version','channel','kind','reason'].includes(k))
    && [e.id,e.session].every(x=>typeof x==='string' && uuid.test(x))
    && [e.card,e.version].every(x=>typeof x==='string' && digest.test(x))
    && ['ms','cann','ie','web'].includes(e.channel) && kinds.includes(e.kind)
    && (e.kind==='feedback'?reasons.includes(e.reason):e.reason===undefined);
}

export async function handle(req, rpc) {
  const headers = {
    'access-control-allow-origin':'https://zqwenn.github.io',
    'access-control-allow-methods':'GET,POST,OPTIONS',
    'access-control-allow-headers':'content-type',
    'cache-control':'no-store'
  };
  const reply=(value,status=200)=>Response.json(value,{headers,status});
  if(req.method==='OPTIONS')return new Response(null,{headers,status:204});
  const path=new URL(req.url).pathname.replace(/^.*\/v1\/(?:usage\/v1\/)?/,'');
  try {
    if(req.method==='GET'){
      if(path==='stats/lifecycle')return reply(await rpc('akh_timeline',{}));
      const pack=/^packages\/([a-f0-9]{64})$/.exec(path);
      if(pack)return reply(await rpc('akh_package',{target:pack[1]}));
      const traces=/^cards\/([a-f0-9]{64})\/trajectories$/.exec(path);
      if(traces)return reply(await rpc('akh_trajectories',{target:traces[1]}));
      const match=/^cards\/([a-f0-9]{64})\/stats$/.exec(path);
      const report=match?'card/'+match[1]:/^stats\/(agents|overview|cards|rsi|unused)$/.exec(path)?.[1];
      if(!report)return reply({},404);
      return reply(await rpc('akh_read',{report}));
    }
    if(req.method!=='POST'||!['events/batch','feedback','lifecycle','reproductions'].includes(path))return reply({},404);
    if(!req.headers.get('content-type')?.startsWith('application/json'))return reply({},415);
    let text='';
    if(!req.body)return reply({},400);
    for await(const part of req.body.pipeThrough(new TextDecoderStream())){
      text+=part;
      if(text.length>24000)return reply({},413);
    }
    let body;
    try{body=JSON.parse(text)}catch{return reply({},400)}
    if(path==='events/batch' && body?.events?.[0]?.kind==='query'){
      const query=body.events[0];
      if(Object.keys(body).length!==2 || !Array.isArray(body.events) || body.events.length!==1 ||
         Object.keys(query).length!==6 || query.channel!=='ms' ||
         ![body.client,query.id,query.session].every(x=>typeof x==='string'&&uuid.test(x)) ||
         ![query.returned,query.matched].every(x=>Number.isInteger(x)&&x>=0&&x<=100000) ||
         query.matched>query.returned)return reply({},400);
      const accepted=await rpc('akh_query',{actor:body.client,item:query});
      return accepted<0?reply({},429):reply({accepted});
    }
    if(path==='reproductions'){
      const integer=(v,limit)=>Number.isInteger(v)&&v>=0&&v<=limit;
      if(!body||Object.keys(body).length!==4||
         !['run','report','manifest'].every(k=>typeof body[k]==='string'&&digest.test(body[k]))||
         !Array.isArray(body.results)||body.results.length!==8||
         !body.results.every((r,i)=>Array.isArray(r)&&r.length===7&&r[0]===44+i&&
           r.slice(1,4).every(x=>Number.isFinite(x)&&x>0&&x<1e9)&&
           integer(r[4],31)&&integer(r[5],31)&&integer(r[6],7)))return reply({},400);
      const status=await rpc('akh_submit_reproduction',{entry:body});
      return reply({status},{pending:202,duplicate:200,invalid:400,limited:429,conflict:409}[status]||503);
    }
    if(path==='lifecycle'){
      if(!body||!['ms','ie','cann'].includes(body.repo))return reply({},400);
      const submitted=body.stage==='submitted';
      const fields=submitted?['repo','stage','number']:['repo','stage','card','version','previous'];
      const hex=x=>typeof x==='string'&&digest.test(x);
      if(Object.keys(body).some(k=>!fields.includes(k)))return reply({},400);
      if(submitted){
        if(!Number.isSafeInteger(body.number)||body.number<1||body.number>2147483647)return reply({},400);
      }else if(!['prepared','checked'].includes(body.stage)||!hex(body.card)||!hex(body.version)||
               ('previous' in body&&!hex(body.previous)))return reply({},400);
      if(!await rpc('akh_track',{entry:body}))return reply({},429);
      return reply({queued:true},202);
    }
    if(!body||Object.keys(body).some(k=>!['client','events'].includes(k))||
      typeof body.client!=='string'||!uuid.test(body.client)||!Array.isArray(body.events)||
      !body.events.length||body.events.length>50||!body.events.every(valid)||
      (path==='feedback'&&body.events.some(e=>e.kind!=='feedback')))return reply({},400);
    const count=await rpc('akh_write',{actor:body.client,events:body.events});
    if(count<0){console.warn('usage rate limit');return reply({},429)}
    return reply({accepted:count});
  } catch(err) {
    if(err?.status===400)return reply({},400);
    console.warn('usage backend unavailable');
    return reply({},503);
  }
}
