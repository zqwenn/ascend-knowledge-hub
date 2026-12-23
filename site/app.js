'use strict';
const $=id=>document.getElementById(id);
const safe=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const num=x=>x.toLocaleString('en-US'), pct=(a,b)=>b?(100*a/b).toFixed(1)+'%':'—';
const colors={ms:'#255aec',cann:'#00877b',ie:'#8055cf'},symbols={ms:'MS',cann:'CN',ie:'IE'};
const names={'Case Study':'案例',Reference:'参考',Optimization:'优化',Runbook:'排障与操作',Guide:'指南',Concept:'概念',Operator:'算子',Example:'示例',Glossary:'术语',sop:'操作规程',workflow:'工作流',axiom:'原理',measurement:'测量',mutator:'调优模式',API:'API'};
const terms=['RMSNorm','DeepSeek','Qwen','Attention','FlashAttention','MoE','MLA','HCCL','RoPE','Triton','AscendC','PyPTO','FSDP','LoRA','Matmul','KV Cache','vLLM','SGLang','AllReduce','Embedding','FP8','BF16','Softmax','GEMM','AllGather','LayerNorm','通信','量化','混合精度','预取','算子融合','并行','显存','流水线','分布式','推理','训练'];
const normalize=q=>q.toLowerCase().replace(/[\s_\-./]/g,'');
const time=x=>new Date(x).toLocaleString('zh-CN',{hour12:false,timeZone:'Asia/Shanghai'});
const out=(url,label,cls='')=>'<a class="'+cls+'" target="_blank" rel="noopener noreferrer" href="'+safe(url)+'">'+safe(label)+'</a>';
const link=r=>r.src.url+'/blob/'+r.src.sha+'/'+r.p.split('/').map(encodeURIComponent).join('/');
const badge=s=>'<span class="badge" style="--color:'+colors[s.key]+'">'+safe(s.name)+'</span>';
const stale=s=>!s.ok||Date.now()-Date.parse(s.checked)>3600000;
let sources=[],all=[],topics=[],filtered=[],mode='all',page=1,busy=false;
const pageSize=12;
function draw(){
 let art='<defs><linearGradient id="wave"><stop stop-color="#4c80fc" stop-opacity="0"/><stop offset=".5" stop-color="#548bff"/><stop offset="1" stop-color="#70e9fe"/></linearGradient></defs>';
 for(let n=0;n<38;n++){
  const y=80+n*3.6;
  art+='<path d="M0 '+y+' C200 '+(y+175)+' 255 '+(-105+n*4)+' 405 '+(100+n*2)+' S560 '+(195-n*6)+' 660 '+(10+n*3)+'" fill="none" stroke="url(#wave)" stroke-opacity=".47" stroke-width=".85"/>';
 }
 for(const [x,y,name] of [[222,98,'MindSpeed'],[385,160,'CANNBot'],[480,61,'MindIE']]){
  art+='<circle cx="'+x+'" cy="'+y+'" r="18" fill="#70daff" opacity=".15"/><circle cx="'+x+'" cy="'+y+'" r="10" fill="none" stroke="#b7f2ff" opacity=".55"/><circle cx="'+x+'" cy="'+y+'" r="4" fill="#bafcf5"/><text x="'+(x+15)+'" y="'+(y-13)+'" fill="#d4eeff" font-family="monospace" font-size="12">'+name+'</text>';
 }
 $('graph').innerHTML=art;
}
function cards(){
 $('numbers').innerHTML='<span><b>'+sources.length+'</b>个独立仓库</span><i></i><span><b>'+num(all.length)+'</b>条索引</span><i></i><span><b>'+all.filter(r=>r.c).length+'</b>条明确案例</span>';
 $('time').textContent='源仓最近检查 '+time(Math.max(...sources.map(s=>Date.parse(s.checked))))+' · 计划每 15 分钟同步';
 $('sources').innerHTML=sources.map(s=>{
  const groups=Object.entries(s.types).sort((a,b)=>b[1]-a[1]),parts=groups.slice(0,groups.length>3?2:3);
  if(groups.length>3)parts.push(['其他',groups.slice(2).reduce((sum,v)=>sum+v[1],0)]);
  return '<button class="source" data-src="'+s.key+'" style="--color:'+colors[s.key]+'"><div class="flex"><span class="badge">'+symbols[s.key]+'</span><strong>'+safe(s.name)+'</strong><span class="arrow">↗</span></div><div class="amount"><b>'+num(s.total)+'</b> 条索引<span class="'+(stale(s)?'warn':'')+'">'+(stale(s)?'上次快照':s.key==='ie'?Object.keys(s.domains||{}).length+' 个领域':s.cases+' 条明确案例')+'</span></div><div class="segments">'+parts.map(([k,n],i)=>'<i style="opacity:'+[1,.58,.28][i]+';flex:'+n+'"></i>').join('')+'</div><div class="legend">'+parts.map(([k,n],i)=>'<span><i style="opacity:'+[1,.58,.28][i]+'"></i>'+safe(names[k]||k)+' '+num(n)+'</span>').join('')+'</div></button>';
 }).join('');
 document.querySelectorAll('[data-src]').forEach(b=>b.onclick=()=>{let k=b.dataset.src;reset();$('repo').value=k;goIndex()});
}
function score(s,label,val){
 return '<div class="score">'+safe(label)+' <b>'+pct(val,s.total)+'</b>　<span class="note">'+num(val)+' / '+num(s.total)+'</span><div class="score-meter"><i style="width:'+pct(val,s.total)+'"></i></div></div>';
}
function delta(s){
 if(!s.delta)return '<p>首次收录 · 等待上游下一次提交</p>';
 return '<p>与 '+safe(s.prior.slice(0,8))+' 相比，索引新增 '+s.delta.added+' 条，索引更新 '+s.delta.updated+' 条，移除 '+s.delta.removed+' 条。</p>';
}
function panels(){
 $('topics').innerHTML='<h2>跨仓主题</h2><p>在标题和文件名中匹配规范化关键词，展示至少两个仓库共有的主题。点击查看各仓对应条目。关联仅是检索线索，不代表实现等价。</p><div class="grid panel">'+topics.map(t=>'<button class="topic"><h3>'+safe(t.label)+'</h3>'+sources.filter(s=>t.by[s.key]).map(s=>'<span class="badge" style="--color:'+colors[s.key]+'">'+symbols[s.key]+' · '+t.by[s.key]+'</span>').join('')+'</button>').join('')+'</div>';
 document.querySelectorAll('.topic').forEach((b,i)=>b.onclick=()=>{reset();$('q').value=topics[i].label;mode='common';goIndex()});
 $('quality').innerHTML='<h2>元数据覆盖评估</h2><p>只统计字段是否存在，不评价技术结论。不同仓库的编写规范不同，覆盖率不用于排名。点击查看缺少外部引用的条目。</p>'+sources.map(s=>'<div class="panel" style="--color:'+colors[s.key]+'"><div class="flex">'+badge(s)+'<button class="link" data-missing="'+s.key+'">查看未列引用的条目 ↗</button></div><div class="grid">'+score(s,'列出来源',s.rows.filter(r=>r.ref).length)+score(s,'标注硬件范围',s.rows.filter(r=>r.h.length).length)+score(s,'关联跨仓主题',s.rows.filter(r=>r.terms.length).length)+'</div><p>'+Object.entries(s.types).map(([k,n])=>safe(k)+' '+num(n)).join('　·　')+'</p></div>').join('')+'<div class="panel"><h3>统计口径</h3><p>明确案例只计 MindSpeed 的 Case Study 和 CANNBot 的 cases 子目录。MindIE 全部领域按知识单元 ID 去重，证据文件另计。其他仓库按文件路径计数，排除导航页、模板和 README。跨仓不合并相似条目。</p><p>来源指 sources[].resource 或 provenance.evidence_refs 有值。卡内实测也可能未列外部引用。硬件范围取 platforms、conditions.chips、hardware 或 platforms，包含平台无关标记。主题覆盖取当前词表下的跨仓匹配。</p></div>';
 document.querySelectorAll('[data-missing]').forEach(b=>b.onclick=()=>{reset();$('repo').value=b.dataset.missing;$('citation').value='no';goIndex()});
 $('sync').innerHTML='<h2>同步状态</h2><p>每 15 分钟轮询上游默认分支，调度与 CDN 可能延迟。页面每分钟检查已发布版本。单仓失败保留上次索引，超过一小时未成功更新时标记为快照。时间均为北京时间。</p>'+sources.map(s=>'<div class="panel"><div class="flex">'+badge(s)+'<b class="'+(stale(s)?'warn':'ok')+'">'+(stale(s)?'快照 · 等待更新':'● 检查正常')+'</b></div><p>'+safe(s.folder)+'　·　'+num(s.total)+' 条索引　·　解析跳过 '+s.skipped.length+' 条</p><p>成功检查 '+time(s.checked)+'　·　上游提交 '+time(s.date)+'</p>'+delta(s)+'<div class="flex">'+out(s.url+'/tree/'+s.sha+'/'+s.folder,'浏览原仓 ↗')+out(s.url+'/commit/'+s.sha,'版本 '+s.sha.slice(0,8)+' ↗')+out('data/'+s.key+'.txt','源仓许可 ↗')+'</div></div>').join('')+'<div class="panel">'+out('https://github.com/zqwenn/ascend-knowledge-hub/actions/workflows/sync.yml','查看完整同步日志与手动更新入口 ↗')+'</div>';
}
function options(id,label,items){
 const select=$(id),old=select.value;
 select.replaceChildren(new Option(label,''),...items.map(([k,v])=>new Option(v,k)));
 if([...select.options].some(o=>o.value===old))select.value=old;
}
function reset(){
 for(const id of ['repo','domain','type','q','platform','citation'])$(id).value='';
 mode='all';page=1;
}
function filter(){
 const words=$('q').value.trim().split(/\s+/).map(normalize).filter(Boolean),src=$('repo').value,kind=$('type').value,chip=$('platform').value,ref=$('citation').value;
 $('mindie').hidden=src!=='ie';
 if(src!=='ie')$('domain').value='';
 const domain=$('domain').value;
 filtered=all.filter(r=>(!domain||r.p.split('/')[2]===domain)&&(!src||r.src.key===src)&&(!kind||r.k===kind)&&(!chip||r.h.includes(chip))&&(!ref||r.ref===(ref==='yes'))&&(mode==='all'||(mode==='case'?r.c:r.terms.length))&&words.every(w=>r.search.includes(w)));
 document.querySelectorAll('[data-src]').forEach(b=>b.classList.toggle('on',b.dataset.src===src));
 document.querySelectorAll('[data-mode]').forEach(b=>b.classList.toggle('active',b.dataset.mode===mode));
 $('count').textContent=num(filtered.length)+' 条结果';
 page=1;render();
}
function render(){
 const n=Math.max(1,Math.ceil(filtered.length/pageSize));
 const visible=filtered.slice((page-1)*pageSize,page*pageSize);
 $('items').innerHTML=visible.map(r=>'<div class="entry"><button>'+safe(r.t)+'<small>'+safe(r.h.slice(0,2).join(' · ')||r.p.split('/').slice(1,-1).join(' / '))+'</small></button>'+badge(r.src)+'<span class="note">'+safe((r.c?'案例':names[r.k]||r.k)+(r.l?' · '+r.l:''))+'</span><span class="note evidence">'+(r.ref?'已列引用':'未列引用')+'</span>'+out(link(r),'↗','external')+'</div>').join('')||($('repo').value==='ie'&&mode==='case'?'<div class="empty">MindIE 按知识单元分级。请切换到“全部知识”查看该仓条目。</div>':'<div class="empty">没有符合条件的条目。试试重置筛选或缩短关键词。</div>');
 document.querySelectorAll('.entry button').forEach((b,i)=>b.onclick=()=>openItem(visible[i]));
 $('items').querySelectorAll('.external').forEach((a,i)=>{a.title='打开源仓文件';a.onclick=()=>emit(visible[i],'source_clicked',crypto.randomUUID())});
 $('page').textContent=page+' / '+num(n)+' 页';$('prev').disabled=page===1;$('next').disabled=page===n;
}
function openItem(r){
 const matches=sources.filter(s=>s!==r.src).map(s=>s.rows.map(a=>[a,a.terms.filter(t=>r.terms.includes(t))]).filter(a=>a[1].length).sort((a,b)=>b[1].length-a[1].length).slice(0,3)).flat();
 $('detail').innerHTML=badge(r.src)+'<h2>'+safe(r.t)+'</h2><p>'+safe([r.k,r.l,r.s,r.e,...r.h].filter(Boolean).join(' · '))+'</p><p>'+safe(r.p)+'</p>'+out(link(r),'打开源仓原文 ↗','primary')+'<div class="panel"><h3>其他仓库的相关条目</h3>'+ (matches.map(([a,t])=>out(link(a),symbols[a.src.key]+' · '+a.t+' ↗','related')+'<small>共同主题　'+safe(t.join('、'))+'</small>').join('')||'<p>当前词表未找到跨仓关联。</p>')+'</div>';
 trackDetail(r,matches);
 $('modal').showModal();$('modal').scrollTop=0;
}
function route(){
 const tab=location.hash.slice(1).split('/')[0];
 const id=['topics','quality','sync','agents','usage','rsi','lifecycle','space'].includes(tab)?tab:'index';
 showReports(id);flow(id);agentPage(id);
 document.querySelector('main').classList.toggle('my-page',id==='space');
 document.querySelectorAll('section').forEach(s=>s.hidden=s.id!==id);
 document.querySelectorAll('nav a').forEach(a=>a.classList.toggle('active',a.hash==='#'+id));
}
function goIndex(){history.replaceState(null,'',location.pathname+location.search);route();filter()}
function error(msg){$('message').textContent=msg}
async function request(path,signal){
 const res=await fetch('data/'+path,{cache:'no-store',signal});
 if(!res.ok)throw Error('HTTP '+res.status);
 return res;
}
async function update(manual=false){
 if(busy)return;
 busy=true;
 const button=$('refresh'),controller=new AbortController(),{signal}=controller;
 let timer,expired=false,success=false;
 function deadline(ms){
  clearTimeout(timer);
  timer=setTimeout(()=>{expired=true;controller.abort()},ms);
 }
 button.disabled=true;
 button.textContent='检查中…';
 try{
  deadline(10000);
  const stamp=manual?Date.now():Math.floor(Date.now()/60000);
  const next=(await (await request('manifest.json?m='+stamp,signal)).json()).sources;
  if(next.length!==3||!['ms','cann','ie'].every(key=>next.some(s=>s.key===key&&s.digest)))throw Error('incomplete manifest');
  const changed=next.some((s,i)=>s.key!==sources[i]?.key||s.digest!==sources[i]?.digest);
  if(changed){
   button.textContent='加载索引…';
   deadline(25000);
   await Promise.all(next.map(async s=>{
    const cached=sources.find(old=>old.key===s.key&&old.digest===s.digest&&old.rows.length===s.total);
    if(cached){
     s.rows=cached.rows.map(r=>({...r,src:s}));
     return;
    }
    const raw=await (await request(s.key+'.json?v='+s.digest,signal)).arrayBuffer();
    if(crypto.subtle){
     const hash=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',raw)),n=>n.toString(16).padStart(2,'0')).join('');
     if(hash!==s.digest)throw Error('version mismatch');
    }
    s.rows=JSON.parse(new TextDecoder().decode(raw));
    if(s.rows.length!==s.total)throw Error('row count mismatch');
    for(const r of s.rows){r.src=s;r.match=normalize(r.t+' '+r.p.split('/').pop());r.search=normalize([r.t,r.p,r.i,r.k,...r.h].join(' '))}
   }));
   signal.throwIfAborted();
   sources=next;
   all=sources.flatMap(s=>s.rows).sort((a,b)=>Number(b.c)-Number(a.c));
   topics=terms.map(label=>({label,by:Object.fromEntries(sources.map(s=>[s.key,s.rows.filter(r=>r.match.includes(normalize(label))).length]))})).filter(t=>Object.values(t.by).filter(Boolean).length>=2);
   for(const r of all)r.terms=topics.filter(t=>r.match.includes(normalize(t.label))).map(t=>t.label);
   options('repo','全部仓库',sources.map(s=>[s.key,s.name]));
   if(!$('domain').options.length&&new URLSearchParams(location.search).get('repo')==='ie')$('repo').value='ie';
   const ie=sources.find(s=>s.key==='ie');
   options('domain','全部领域 · '+num(ie.total),Object.entries(ie.domains||{}).sort((a,b)=>b[1]-a[1]).map(([k,n])=>[k,k+' · '+num(n)]));
   options('type','全部类型',[...new Set(all.map(r=>r.k))].map(k=>[k,names[k]+' · '+k]));
   options('platform','全部硬件',[...new Set(all.flatMap(r=>r.h))].sort().map(h=>[h,h]));
  }else next.forEach((s,i)=>Object.assign(sources[i],s));
  const info=sources.find(s=>s.key==='ie');
  $('levels').textContent=info.levels?'全仓分级　'+Object.entries(info.levels).sort().map(([k,n])=>k+' '+num(n)).join(' · ')+'　另有 '+num(info.evidence_files)+' 份证据文件，未计入总数':'';
  cards();panels();route();
  if(changed&&location.hash.startsWith('#rsi/'))showReports('rsi',true);
  if(changed)filter();
  else document.querySelectorAll('[data-src]').forEach(b=>b.classList.toggle('on',b.dataset.src===$('repo').value));
  error(sources.some(stale)?'部分源仓的索引未及时更新，当前展示保留的快照。请查看同步状态。':'');
  $('lastRead').textContent='页面检查 '+time(Date.now()).split(' ').pop()+' · '+(changed?'已加载最新索引':'索引无变化')+'（北京时间）';
  success=true;
 }catch(e){
  controller.abort();
  error((expired?'刷新超时。':'索引加载失败。')+(all.length?'已保留上次成功结果。':'')+'可点击重试，页面也会在下一轮自动检查。');
  console.warn(e);
 }finally{
  clearTimeout(timer);
  busy=false;
  button.disabled=false;
  button.textContent=success?'↻ 刷新索引':'↻ 重试';
 }
}
startUsage();draw();route();update();
$('refresh').onclick=()=>update(true);
setInterval(()=>{if(!document.hidden)update()},60000);
$('search').onsubmit=e=>{e.preventDefault();goIndex();$('index').scrollIntoView({behavior:'smooth'})};
$('q').oninput=goIndex;
for(const id of ['repo','domain','type','platform','citation'])$(id).onchange=filter;
$('clear').onclick=()=>{reset();filter()};
document.querySelectorAll('[data-mode]').forEach(b=>b.onclick=()=>{mode=b.dataset.mode;filter()});
for(const id of ['prev','next'])$(id).onclick=()=>{page+=id==='prev'?-1:1;render();$('index').scrollIntoView()};
$('close').onclick=()=>$('modal').close();
window.onhashchange=route;

