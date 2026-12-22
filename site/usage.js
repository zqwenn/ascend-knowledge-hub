'use strict';
const usageRoot='https://szoylewabiewzzkixpea.supabase.co/functions/v1/usage/v1/';
const preference='akh.opt-in.v1';
const label={ms:'MindSpeed-Agent',cann:'CANNBot',ie:'MindIE'};
const advice={revise:'建议修订',match:'检查检索匹配及适用条件',idle:'连续 90 天无使用，建议复核',regress:'建议开展晋级回归'};
const ratio=n=>n==null?'—':(n*100).toFixed(1)+'%';
const number=n=>n==null?'—':num(n);
function client(){
 try{return localStorage.getItem(preference)}catch{return null}
}
let sending=new AbortController();
function optIn(){
 const box=$('optin');
 box.checked=!!client();
 box.onchange=()=>{
  try{
   if(box.checked)localStorage.setItem(preference,crypto.randomUUID());
   else{
    localStorage.removeItem(preference);
    sending.abort();sending=new AbortController();
   }
   $('notice').textContent=box.checked?'已启用，仅记录此浏览器之后的操作。':'已关闭，已清除本地标识。';
  }catch{box.checked=!!client();$('notice').textContent='浏览器限制了本地存储，设置未生效。'}
 };
}
async function emit(row,kind,session,reason){
 const actor=client();
 if(!actor||!row?.uid)return false;
 const event={id:crypto.randomUUID(),session,card:row.uid,version:row.version,channel:'web',kind,reason};
 const signal=sending.signal;
 for(let i=0;i<2&&client()===actor&&!signal.aborted;i++){
  try{
   const response=await fetch(usageRoot+(reason?'feedback':'events/batch'),{
    method:'POST',headers:{'Content-Type':'application/json'},referrerPolicy:'no-referrer',
    signal:AbortSignal.any([signal,AbortSignal.timeout(4000)]),keepalive:true,
    body:JSON.stringify({client:actor,events:[event]})
   });
   if(response.ok)return true;
   if(response.status<500)return false;
  }catch{}
 }
 return false;
}
function trackDetail(row,matches){
 const session=crypto.randomUUID();
 $('detail').querySelector('.primary').onclick=()=>emit(row,'source_clicked',session);
 $('detail').querySelectorAll('.related').forEach((a,i)=>a.onclick=()=>emit(matches[i][0],'source_clicked',crypto.randomUUID()));
 const bar=document.createElement('div');
 bar.className='usage-tools';
 $('detail').querySelector('.primary').after(bar);
 bar.innerHTML='<button class="link" id="versionStats">查看版本统计 →</button>';
 $('versionStats').onclick=()=>{$('modal').close();location.hash='rsi/'+row.uid};
 if(!client())return;
 emit(row,'opened',session);
 bar.insertAdjacentHTML('beforeend','<button id="take">已采纳</button><select aria-label="评价这张卡" id="rate"><option value="">评价这张卡</option><option value="helpful">有帮助</option><option value="unclear">不清楚</option><option value="incorrect">结论有误</option><option value="outdated">版本过旧</option><option value="incompatible">环境不兼容</option></select><span role="status"></span>');
 const msg=bar.querySelector('span'),take=$('take'),rate=$('rate');
 take.onclick=async()=>{
  take.disabled=true;
  if(!await emit(row,'adopted',session)){take.disabled=false;msg.textContent='记录失败，请重试';return}
  take.textContent='已记录采纳';
  const result=document.createElement('select');
  result.setAttribute('aria-label','报告验证结果');
  result.innerHTML='<option value="">报告验证结果</option><option value="verified">验证通过</option><option value="rejected">验证失败</option><option value="inconclusive">证据不足</option>';
  take.after(result);
  result.onchange=()=>submit(result,result.value);
 };
 async function submit(control,kind,reason){
  if(!control.value)return;
  control.disabled=true;
  if(await emit(row,kind,session,reason))msg.textContent='已记录，谢谢！';
  else{control.disabled=false;control.value='';msg.textContent='记录失败，请重试'}
 }
 rate.onchange=()=>submit(rate,'feedback',rate.value);
}
async function getReport(path){
 const res=await fetch(usageRoot+path,{signal:AbortSignal.timeout(8000),referrerPolicy:'no-referrer'});
 if(!res.ok)throw Error('report unavailable');
 return res.json();
}
function bars(values){
 const max=Math.max(1,...values.map(x=>x[1]||0));
 return values.map(([title,n])=>'<div class="meter"><span>'+safe(title)+'</span><progress max="'+max+'" value="'+(n||0)+'"></progress><b>'+number(n)+'</b></div>').join('');
}
function scoreLine(s){
 return '召回 '+num(s.retrieved)+' · 采纳 '+num(s.adopted)+' · 通过 '+num(s.verified)+' · 失败 '+num(s.rejected)+' · 证据不足 '+num(s.inconclusive)+' · 反馈 '+num(s.feedback);
}
function listInto(target,data,metric){
 let shown=0;
 target.replaceChildren();
 if(!data.length)target.textContent='暂无达到公开条件的记录。';
 function more(){
  const rows=data.slice(shown,shown+15);
  shown+=rows.length;
  target.insertAdjacentHTML('beforeend',rows.map(s=>'<a class="usage-row" href="#rsi/'+s.card+'"><span>'+safe(s.title)+'<small>'+label[s.repo]+(s.uses?' · '+scoreLine(s):'')+'</small></span><b>'+safe(metric(s))+' ↗</b></a>').join(''));
  if(shown<data.length){
   const btn=document.createElement('button');btn.className='link';btn.textContent='查看更多';
   btn.onclick=()=>{btn.remove();more()};target.append(btn);
  }
 }
 more();
}
function overview(root,stats,cards,unused){
 const {active,trend,funnel}=stats;
 const days=trend||[],total=days.reduce((a,b)=>a+b.hits,0);
 const panel=(name,body)=>'<div class="panel"><h3>'+name+'</h3>'+body+'</div>';
 root.innerHTML='<div class="grid">'+[1,7,30].map(n=>'<div class="kpi"><small>'+(n===1?'今日':'近 '+n+' 天')+'活跃客户端</small><b>'+number(active?.[n])+'</b></div>').join('')+'</div>'+
 panel('近 30 天 · 各仓事件量与占比','<p>仅按达到公开条件的每日分组计算。</p>'+bars(Object.keys(label).map(k=>{
  const sum=days.filter(d=>d.repo===k).reduce((a,b)=>a+b.hits,0);
  return [label[k]+' '+(sum?ratio(sum/total):''),sum||null];
 }))+'<details><summary>每日趋势</summary>'+ (days.length?bars(days.map(d=>[d.day+' '+label[d.repo],d.hits])):'暂无可公开的每日数据。')+'</details>')+
 panel('近 90 天 · 使用漏斗','<p>按同一客户端、会话、卡片及版本逐步匹配。独立打开网页不会被计作 Agent 召回。</p>'+bars([['检索召回',funnel?.retrieved],['其中已阅读',funnel?.read_after],['其中已采纳',funnel?.pick_after],['其中明确验证',funnel?.test_after]])+
 '<p>各阶段独立统计　阅读 '+number(funnel?.opened)+'　采纳 '+number(funnel?.adopted)+'　验证 '+number(funnel?.tested)+'</p>')+
 panel('近 90 天 · 当前版本排行','<select id="by" aria-label="排行方式"><option value="uses">使用会话数</option><option value="adoption">召回后采纳率</option><option value="success">验证成功率</option></select><div id="rank"></div>')+
 panel('尚无使用记录','<p>仅列出已有完整采集日的仓库，未授权的使用无法观测。</p><div id="unused"></div>');
 $('by').onchange=()=>{
  const k=$('by').value;
  listInto($('rank'),cards.filter(x=>x[k]!=null).sort((a,b)=>b[k]-a[k]),x=>k==='uses'?num(x.uses)+' 次':ratio(x[k]));
 };
 $('by').onchange();
 listInto($('unused'),unused,()=>'查看');
}
let lastRoute='',generation=0;
async function showReports(id,force=false){
 const hash=location.hash;
 if(!['usage','rsi'].includes(id)){lastRoute='';return}
 if(!force&&hash===lastRoute)return;
 lastRoute=hash;
 const seq=++generation,box=$(id),root=box.querySelector('article'),state=box.querySelector('[role=status]');
 state.textContent='正在读取聚合数据…';
 if(!force)root.replaceChildren();
 const card=/^#rsi\/([a-f0-9]{64})$/.exec(hash)?.[1];
 try{
  const [main,rank,unused]=await Promise.all((id==='usage'?['stats/overview','stats/cards','stats/unused']:[card?'cards/'+card+'/stats':'stats/rsi']).map(getReport));
  if(seq!==generation||location.hash!==hash)return;
  state.textContent=main.at?'聚合于 '+time(main.at)+' 北京时间':'暂无达到公开条件的数据';
  if(id==='usage')overview(root,main.data,rank.data,unused.data);
  else if(card){
   const row=all.find(x=>x.uid===card);
   root.innerHTML='<a href="#rsi">← 全部建议</a><span id="trBack"></span><h3>'+safe(row?.t||'单卡历史')+'</h3>'+ (main.data.map(s=>'<div class="panel"><h3>版本 '+s.version.slice(0,10)+(row?.version===s.version?' · 当前':'')+'　成功率 '+ratio(s.success)+'</h3><p>首次收录 '+time(s.since)+' · '+num(s.devices)+' 个客户端</p><p>'+scoreLine(s)+'</p><details><summary>历史每日事件</summary>'+ (s.history?bars(s.history.map(([d,k,v])=>[d+' '+k,v])):'暂无可公开的每日数据。')+'</details></div>').join('')||'<p>该卡暂无达到公开条件的版本数据。</p>');
   getReport('cards/'+card+'/trajectories').then(res=>{
    const d=res.data[0];
    if(d&&seq===generation&&location.hash===hash&&$('trBack'))$('trBack').innerHTML='　<a class="link" href="#lifecycle/'+d.repo+'/'+d.num+'/'+card+'/traces">查看轨迹回归 →</a>';
   }).catch(()=>{});
  }else listInto(root,main.data,s=>advice[s.advice]);
 }catch{if(seq===generation)state.textContent='统计暂不可用，请重试。索引检索可正常使用。'}
}
function startUsage(){
optIn();
for(const id of ['usage','rsi'])$(id).querySelector('button').onclick=()=>showReports(id,true);
setInterval(()=>{if(!document.hidden)showReports(location.hash.slice(1).split('/')[0],true)},900000);
}
