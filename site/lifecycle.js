'use strict';
const flow = (() => {
 const roots={ms:'https://gitcode.com/Ascend/MindSpeed-Agent',cann:'https://gitcode.com/cann/cannbot-knowledge',ie:'https://github.com/mindie-agent/mindie-agent'};
 const gateNames={unknown:'尚无结果',running:'检查中',passed:'已通过',failed:'未通过',markdownlint_failed:'Markdown 格式未通过'};
 const evidence={reproduced_empirical:'独立复测',single_observation:'单次观测',hardware_spec:'硬件规格'};
 const key=r=>r.repo+'/'+r.num+'/'+r.card;
 const short=s=>safe(s?.slice(0,8)||'—');
 const stamp=t=>t?time(t):'无历史记录';
 const gateName=g=>gateNames[g]||'尚无结果';
 const chip=(title,tone='')=>'<span class="lc-chip '+tone+'">'+safe(title)+'</span>';
 const prUrl=r=>roots[r.repo]+(r.repo==='ie'?'/pull/':'/merge_requests/')+r.num;
 let rows=[],last='',epoch=0;
 function track(steps){
  return '<ol class="lc-track">'+steps.map(([term,hint,done,active],i)=>
   '<li class="'+(done?'done':active?'current':'')+'"><strong>'+(done?'✓':i+1)+'</strong><b>'+safe(term)+'</b><small>'+safe(hint)+'</small></li>').join('')+'</ol>';
 }
 function revisionList(r){
  const seen=[];
  for(const v of r.history){
   const prior=seen.at(-1);
   if(prior?.head===v.head){prior.gates.add(v.gate);continue}
   seen.push({...v,gates:new Set([v.gate])});
  }
  return '<h3>提交与审核记录</h3><ol class="lc-log">'+seen.reverse().map(v=>{
   const gates=[...v.gates].filter(g=>g!=='unknown');
   return '<li><b>'+out(roots[r.repo]+'/commit/'+v.head,short(v.head)+' ↗','link')+'</b>　'+
    chip(evidence[v.evidence]||v.evidence||'未标等级')+' '+(gates.length?gates:['unknown']).map(g=>chip(gateName(g),g.includes('failed')?'warning':g==='passed'?'good':'')).join(' ')+
    '<p>版本 <code>'+short(v.version)+'</code>'+(v.previous?'　来自 <code>'+short(v.previous)+'</code>':'')+'</p><small>首次跟踪 '+stamp(v.observed)+'</small></li>';
  }).join('')+'</ol>';
 }
 function real(r){
  const reviewed=r.state==='merged', closed=r.state==='closed', m=r.metrics;
  const source=r.history[0],isFail=r.gate.includes('failed');
  const status=closed?'已关闭，未合入':!reviewed?(isFail?'需要修订':'审核中'):r.indexed?'已收录':r.published_at?'已有后续版本':'等待索引匹配';
  const alerts=r.advice||[];
  const stage=!reviewed?'上游合入后，Hub 会核对卡片 ID 与内容摘要。':'公开统计按版本分组，至少需要 5 个不同的授权客户端。';
  return '<div class="lc-card"><div class="flex">'+chip(label[r.repo]+' · PR #'+r.num)+' '+chip(status,closed||isFail?'warning':r.indexed?'good':'blue')+
   out(prUrl(r),'查看上游 PR ↗','link lc-open')+'</div><h2>'+safe(r.title)+'</h2>'+
   '<small>版本 '+short(r.version)+'　·　最近核对 '+stamp(r.checked)+' 北京时间</small>'+
   (r.failures||Date.now()-Date.parse(r.checked)>3600000?'<p class="lc-warning">同步延迟，以下为上次成功核对的结果。</p>':'')+
   track([['生成候选',source.prepared?'已登记':'从 PR 发现',true],
          ['质量校验',r.validated?'已检查':'无校验记录',!!r.validated],
          ['提交 PR','#'+r.num,true],['上游审核',closed?'已关闭':reviewed?'已合入':r.gate==='passed'?'文档通过，待合入':gateName(r.gate),reviewed,!closed&&!reviewed],
          ['索引收录',r.indexed?'版本匹配':r.published_at?'历史版本':'未匹配',!!r.published_at,reviewed&&!r.published_at],
          ['使用反馈',m?m.devices+' 个客户端':'暂无公开数据',!!m,!!r.published_at&&!m],
          ['RSI 评价',alerts.length?alerts.length+' 条建议':'等待信号',alerts.length>0,!!m&&!alerts.length]])+'</div>'+
   '<div class="lc-cols"><div class="lc-card"><h3>贡献与审核</h3><dl>'+
   [['首次生成',stamp(source.prepared)],['本版校验登记',stamp(r.validated)],['证据来源',r.observations+' 条'],['创建 PR',stamp(r.opened)],['上游讨论',r.comments+' 条评论，含 '+r.suggestions+' 条行内评论'],['批准记录',r.approvals],['当前文档门禁',gateName(r.gate)],['上游合入',r.merged?stamp(r.merged):'尚未合入']].map(([k,v])=>'<div><dt>'+k+'</dt><dd>'+safe(v)+'</dd></div>').join('')+
   '</dl><small>生成和校验时间由贡献端登记。评论数包含机器人消息。门禁结果取自可识别的上游通知，不代表人工批准。</small></div>'+
   '<div class="lc-card">'+revisionList(r)+'</div></div>'+
   '<div class="lc-card"><div class="flex"><h3>本版使用与 RSI 建议</h3>'+chip('近 90 天')+'</div>'+
   (m?'<p>'+scoreLine(m)+'</p>'+bars([['召回',m.retrieved],['采纳',m.adopted],['验证通过',m.verified],['验证失败',m.rejected]])+'<p>验证成功率 '+ratio(m.success)+'</p>':'<p>'+stage+' 未公开的数据不会记为零。</p>')+
   (alerts.length?alerts.map(a=>chip(advice[a],'blue')).join(' '):'<p>暂无本版建议。</p>')+
   (r.signals?.length?'<h4>历次信号</h4>'+r.signals.map(s=>'<p><code>'+short(s.version)+'</code>　'+safe(advice[s.kind]||'达到公开门槛')+'　'+stamp(s.first_seen)+'</p>').join(''):'')+
   (r.published_at?'<a class="link" href="#rsi/'+r.card+'">对比已收录版本 →</a>':'')+
   (alerts.length?'<p>用 <code>$contribute-case</code> 复核原始证据，沿用原卡 ID 并以当前摘要作为修订基线。</p><code>'+safe(r.version)+'</code>':'')+'</div>';
 }
 async function replay(r){
  const res=await fetch('rmsnorm-replay.json',{signal:AbortSignal.timeout(6000)});
  const data=await res.json();
  if(data.mode!=='simulation'||data.card!==r.card||!data.results.every(x=>r.history.some(h=>h.version===x.version)))throw Error('replay mismatch');
  const [a,b]=data.results;
  return '<div class="lc-card lc-sim">'+chip('隔离数据库 · 模拟使用数据','warning')+
   '<h2>如果两版都已合入，RSI 如何给出建议？</h2><p>用 #170 的两份真实内容摘要，模拟合入、索引和 5 个客户端的使用。以下成功率仅说明评估规则，不能衡量算子提速或真实用户体验。测试已回滚。</p>'+
   track([['初版收录','模拟合入',true],['反馈',a.tested+' 次验证',true],['评价',advice[a.advice],true],['修订','同 ID 新版本',true],['再验证',b.tested+' 次验证',true],['晋级回归','等待维护者',false,true]])+'</div>'+
   '<div class="lc-cols">'+[a,b].map((s,i)=>'<div class="lc-card"><h3>模拟 '+(i?'V2':'V1')+'　<code>'+short(s.version)+'</code></h3><div class="lc-rate">'+ratio(s.success)+'</div><p>验证成功率 · '+s.verified+' 次通过，'+s.rejected+' 次失败</p>'+
   bars([['召回',s.retrieved],['阅读',s.opened],['采纳',s.adopted],['验证通过',s.verified]])+chip(advice[s.advice],i?'good':'warning')+
   '<p>'+(i?'新版完成至少 30 次明确验证，成功率提高 '+Math.round(100*(b.success-a.success))+' 个百分点，超过 10 个百分点的门槛。':'明确验证至少 20 次，成功率低于 60%，触发修订建议。')+'</p></div>').join('')+'</div>'+
   '<div class="lc-card"><h3>下一步由维护者决定</h3><p>复核数据可比性和回归证据，再决定是否晋级。模拟回放不会修改上游卡片、生产统计或 PR 审核状态。</p></div>';
 }
 async function load(id,force=false){
  document.querySelector('main').classList.toggle('lc-page',id==='lifecycle');
  if(id!=='lifecycle'){last='';epoch++;return}
  const hash=location.hash;
  if(last===hash&&!force)return;
  const token=++epoch,root=$('lcBody'),msg=$('lcStatus');
  if(last!==hash){root.replaceChildren();$('lcTabs').replaceChildren()}
  last=hash;
  msg.textContent='正在核对数据库…';
  try{
   const result=await getReport('stats/lifecycle');
   if(token!==epoch)return;
   rows=result.data;
   const wanted=hash.slice('#lifecycle/'.length).replace(/\/(?:replay|traces|storage)$/,'');
   const r=rows.find(x=>key(x)===wanted||x.repo+'/'+x.num===wanted)||(!wanted?rows[0]:null);
   $('lcSelect').replaceChildren(...rows.map(x=>new Option(label[x.repo]+' #'+x.num+' · '+x.title,key(x))));
   $('lcSelect').onchange=()=>location.hash='lifecycle/'+$('lcSelect').value;
   msg.textContent=rows.length+' 条贡献 · 北京时间';
   if(!r){root.textContent='没有匹配的公开记录。';return}
   $('lcSelect').value=key(r);
   const demo=r.repo==='ms'&&r.num===170&&r.path.endsWith('/case-rmsnorm-dot-cpu.md');
   const storage=hash.endsWith('/storage');
   const traces=hash.endsWith('/traces');
   const sim=demo&&hash.endsWith('/replay');
   const url='#lifecycle/'+key(r);
   $('lcTabs').innerHTML='<a href="'+url+'" class="'+(!sim&&!traces&&!storage?'selected':'')+'">真实进度</a>'+
    '<a href="'+url+'/traces" class="'+(traces?'selected':'')+'">轨迹与回归</a>'+
    '<a href="'+url+'/storage" class="'+(storage?'selected':'')+'">下载与复现</a>'+
    (demo?'<a href="'+url+'/replay" class="'+(sim?'selected':'')+'">模拟闭环</a>':'');
   if(storage){await storageView(r,root,()=>token===epoch);return}
   if(traces){await traceView(r,root,()=>token===epoch);return}
   const html=sim?await replay(r):real(r);
   if(token===epoch)root.innerHTML=html;
  }catch{if(token===epoch)msg.textContent='读取失败，请稍后重试。'}
 }
 document.getElementById('lcReload').onclick=()=>load('lifecycle',true);
 setInterval(()=>{if(!document.hidden&&location.hash.startsWith('#lifecycle')&&!location.hash.endsWith('/traces')&&!location.hash.endsWith('/storage'))load('lifecycle',true)},60000);
 return load;
})();
