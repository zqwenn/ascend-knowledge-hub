'use strict';
(()=>{
 const el=id=>document.getElementById(id);
 const names={ms:'MindSpeed-Agent',ie:'MindIE',cann:'CANNBot'};
 const url='https://szoylewabiewzzkixpea.supabase.co/functions/v1/agent-admin';
 const node=(tag,value)=>{const n=document.createElement(tag);n.textContent=value;return n};
 let key='',active,timer;
 function logout(){
   key='';active?.abort();active=null;clearTimeout(timer);
   el('report').replaceChildren();el('stamp').textContent='';el('status').textContent='';
   el('session').value='';el('key').value='';
   el('panel').hidden=el('exit').hidden=true;el('login').hidden=false;
 }
 function table(rows,columns){
   if(!rows.length)return node('p','所选范围内没有记录。');
   const box=node('div',''),grid=node('table','');
   box.className='scroll';box.tabIndex=0;box.append(grid);
   const head=grid.createTHead().insertRow(),body=grid.createTBody();
   for(const label of Object.values(columns))head.append(node('th',label));
   for(const row of rows){
     const tr=body.insertRow();
     for(const field of Object.keys(columns)){
       const cell=tr.insertCell(),v=row[field];
       cell.textContent=field==='channel'?names[v]||v:v;
       if(v && field==='verified')cell.className='pass';
       if(v && field==='rejected')cell.className='fail';
     }
   }
   return box;
 }
 function render(data,session){
   const q=data.queries,stats=node('div','');
   const ms=data.channels.find(row=>row.channel==='ms')||{};
   stats.className='stats';
   for(const [label,value] of [['查询客户端',q.devices],['检索次数',q.calls],['召回案例',ms.retrieved],
     ['实际采用',ms.adopted],['验证通过',ms.verified],['验证失败',ms.rejected]]){
     const item=node('div',label);item.append(node('strong',value??0));stats.append(item);
   }
   const metrics={channel:'来源',devices:'客户端',retrieved:'召回',adopted:'采用',verified:'通过',
     rejected:'失败',inconclusive:'证据不足',feedback:'主动评价'};
   el('stamp').textContent='最近 30 天 · '+(session?'会话 '+session:'全部会话')+
     ' · 更新于 '+new Date(data.at).toLocaleString('zh-CN');
   el('report').replaceChildren(node('h2','MindSpeed-Agent 检索与验证'),stats,
     node('p','未命中 '+q.misses+' 次 · 返回 '+q.returned+' 张 · 公开版本匹配 '+q.matched+' 张'),
     node('h2','各 Agent 使用情况'),table(data.channels,metrics),
     node('h2','案例明细'),table(data.cards,{title:'案例',...metrics}),
     node('p','显示最近活跃的 100 个案例与来源组合，合并同一卡片的不同版本。验证结果和主动评价分别统计。'));
 }
 async function load(){
   const session=el('session').value.trim();
   if(session&&!/^[a-f\d]{8}-[a-f\d]{4}-4[a-f\d]{3}-[89ab][a-f\d]{3}-[a-f\d]{12}$/i.test(session)){
     el('status').textContent='请输入完整的 UUIDv4 会话编号。';return;
   }
   active?.abort();
   const ctrl=active=new AbortController();
   const timeout=setTimeout(()=>ctrl.abort(),15000);
   el('status').textContent='正在查询…';
   el('stamp').textContent='';el('report').replaceChildren();
   try{
     const r=await fetch(url,{method:'POST',credentials:'omit',cache:'no-store',redirect:'error',
       headers:{authorization:'Bearer '+key,'content-type':'application/json'},
       body:JSON.stringify({session:session||null}),signal:ctrl.signal});
     if(active!==ctrl)return;
     if(r.status===401||r.status===403){logout();el('status').textContent='密钥无效或已失效。';return}
     if(!r.ok)throw Error();
     const data=await r.json();
     if(active!==ctrl)return;
     render(data,session);
     el('login').hidden=true;el('panel').hidden=el('exit').hidden=false;
     el('status').textContent='';
     clearTimeout(timer);timer=setTimeout(logout,15*60*1000);
   }catch{
     if(active!==ctrl)return;
     if(el('panel').hidden)key='';
     el('status').textContent='查询失败，请检查网络或稍后重试。';
   }finally{clearTimeout(timeout)}
 }
 el('unlock').onsubmit=e=>{e.preventDefault();key=el('key').value.trim();el('key').value='';load()};
 el('filter').onsubmit=e=>{e.preventDefault();load()};
 el('reset').onclick=()=>{el('session').value='';load()};
 el('exit').onclick=logout;
 window.addEventListener('pagehide',logout);
})();
