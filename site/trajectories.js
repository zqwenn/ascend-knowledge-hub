'use strict';
const traceAdvice={
 candidate:'已有候选证据，安排同种子复测和新输入回归。',
 counterexample:'主方案未通过，保留反例并重新定位问题。',
 scope:'初始结果不一致，缩小适用范围后再提炼。',
 revise:'回归出现失败，复核失败种子并修订案例，暂缓晋级。',
 more_tests:'补齐原种子或新种子回归后再作判断。',
 supported:'主方案通过回归，保留当前建议并提交维护者审核。'
};
async function traceView(r,root,active){
 const response=await getReport('cards/'+r.card+'/trajectories');
 if(!active())return;
 const reports=response.data.filter(x=>x.repo===r.repo&&x.num===r.num);
 if(!reports.length){root.textContent='该 PR 暂无已核对的轨迹报告。';return}
 const isRms=reports.every(x=>x.protocol.names.join(',')==='dot,reuse,reciprocal')&&r.repo==='ms'&&r.num===170&&r.path.endsWith('/case-rmsnorm-dot-cpu.md');
 const group={source:'提炼依据',repeat:'同输入回归',holdout:'新输入回归'};
 const reasons={baseline:'基线异常',precision:'精度失败',latency:'降幅不足',wins:'胜次不足',accepted:'通过'};
 const tag=x=>isRms?({'b62d0d51':'V1','9882674c':'V2'}[x.version.slice(0,8)]||''):'';
 const select=reports.map((x,i)=>'<option value="'+i+'">'+tag(x)+' · '+safe(x.version.slice(0,8))+' · '+time(x.recorded)+'</option>').join('');
 root.innerHTML='<div class="lc-card"><div class="flex"><h2>执行轨迹与案例提炼</h2><span class="lc-chip good">实验数据 · 独立于使用统计</span></div>'+
  '<p>'+safe(r.title)+'</p><div class="flex"><label>查看报告 <select id="trReport">'+select+'</select></label>'+
  '<a class="link" href="#lifecycle/'+r.repo+'/'+r.num+'/'+r.card+'/storage">下载与复现 →</a><a class="link" href="#rsi/'+r.card+'">查看使用评价 →</a></div><div id="trIntro"></div></div><div id="trTable"></div>';
 const picker=$('trReport');
 function render(){
  const d=reports[+picker.value],p=d.protocol,env=p.environment;
  const groups=Object.keys(group).map(k=>[k,d.rows.filter(row=>row.kind===k)]).filter(x=>x[1].length);
  const count=(rows,i)=>rows.filter(a=>a.comparisons[i].passed).length;
  const sum=(rows,i)=>count(rows,i)+' / '+rows.length;
  const tests=d.rows.filter(a=>a.kind!=='source');
  const names=p.names.slice(1).map((v,i)=>safe(p.names[i])+' → '+safe(v));
  $('trIntro').innerHTML='<div class="tr-flow">'+
    [['采集',d.rows.length+' 组轨迹'],['提炼',sum(groups[0][1],0)+' 组支持'],['贡献','PR #'+d.num],['主方案回归',tests.length?sum(tests,0)+' 组通过':'未登记'],['RSI',d.decision==='supported'?'支持当前方案':d.decision==='candidate'?'待回归':'需复核']].map(([k,v])=>'<div><small>'+k+'</small><b>'+v+'</b></div>').join('')+'</div>'+
    '<p><strong>实验建议　</strong>'+safe(traceAdvice[d.decision])+'</p>'+
    (isRms&&tests.length?'<p><strong>附加方案　</strong>复用输出后改用倒数乘法，'+sum(tests,1)+' 组通过。'+(count(tests,1)===0?'保留原除法。':'检查适用范围后再决定是否替换。')+'</p>':'')+
    (isRms?'<p>原卡从单次观测修订为独立复测，两版共用 4 组历史证据。复用新输出数组可以减少一次分配。仅在中间数组独占时使用，勿改写输入。下方比较同轮算子实现，不能据此推断文档修订带来的性能提升。</p>':'')+
    '<small>使用侧 RSI　'+(d.usage_advice?.map(a=>safe(advice[a])).join('、')||'尚无公开建议')+' · '+(d.version===r.version?'当前 PR 版本':'历史 PR 版本')+' · 不自动晋级</small>';
  const table=$('trTable');
  if(p.mode==='steps'){
   const actions={retrieve:'检索',inspect:'检查',setup:'准备',build:'构建',patch:'修订',run:'执行',verify:'验收',rollback:'回退'};
   const outcome={pass:'通过',fail:'失败',inconclusive:'证据不足'};
   table.innerHTML='<div class="lc-card"><h3>执行与验收</h3>'+groups.map(([k,rows])=>'<h4>'+group[k]+'</h4>'+rows.map(x=>'<details><summary>任务 '+x.seed+' · '+outcome[x.comparisons[0].reason]+'</summary><p>'+x.comparisons[0].steps.map(s=>actions[s.action]+' '+outcome[s.outcome]).join(' → ')+'</p><code>'+safe(x.uid)+'</code></details>').join('')).join('')+'</div>';
   return;
  }
  table.innerHTML='<div class="lc-card"><h3>逐组验证</h3><p>'+safe([env.device,env.dtype,env.shape?.join(' × '),env.numpy&&'NumPy '+env.numpy].filter(Boolean).join(' · '))+
   '　预热 '+p.warmup+' 轮，每组 '+p.trials+' 轮。精度通过、中位耗时降低 ≥ '+ratio(p.min_gain)+'、配对胜次 ≥ '+p.min_wins+'。</p>'+
   '<div class="tr-switch">'+names.map((label,i)=>'<button type="button">'+label+'　'+(tests.length?'回归 '+sum(tests,i):'历史 '+sum(d.rows,i))+'</button>').join('')+'</div><div id="trRows"></div></div>'+
   '<div class="lc-card"><h3>复核与下一轮</h3><p>使用 <code>$capture-trajectory</code> 记录新对照，<code>$distill-case</code> 复核失败条件，再通过 <code>$contribute-case</code> 校验同一卡片的修订。</p>'+
   '<details><summary>实验参数与报告摘要</summary><p>'+safe(JSON.stringify(env))+'</p><code>'+safe(d.id)+'</code></details>'+
   (isRms?'<p>种子 44–47 来自原实验记录和本次复测，48–51 仅用于本次新输入回归。尾列 17 × 4097 仅验精度，结果限 CPU 前向。</p><a class="link" href="https://github.com/zqwenn/ascend-knowledge-hub/blob/main/TRAJECTORIES.md">查看复现实验与导入步骤 ↗</a>':'')+'</div>';
  const buttons=[...table.querySelectorAll('button')];
  function compare(i){
   buttons.forEach((b,k)=>b.setAttribute('aria-pressed',String(i===k)));
   const max=Math.max(...d.rows.flatMap(row=>[row.comparisons[i].before,row.comparisons[i].after]));
   const bar=(v,cls)=>'<span class="tr-bar"><i class="'+cls+'" style="width:'+100*v/max+'%"></i></span>';
   $('trRows').innerHTML='<p class="tr-key">● '+safe(p.names[i])+'　<span>● '+safe(p.names[i+1])+'</span>　中位耗时，单位 ms · 展开查看摘要与最大绝对误差</p>'+
   groups.map(([k,rows])=>'<h4>'+group[k]+'　'+sum(rows,i)+' 组通过</h4>'+rows.map(a=>{
     const m=a.comparisons[i];
     return '<details class="tr-line"><summary><b>Seed '+a.seed+'</b><span>'+bar(m.before,'old')+bar(m.after,'new')+'</span><span>'+
      (m.before/1000).toFixed(3)+' → '+(m.after/1000).toFixed(3)+'</span><b>'+(m.gain>=0?'降低 ':'增加 ')+ratio(Math.abs(m.gain))+'</b><span>胜 '+m.wins+'/'+p.trials+'</span><span class="lc-chip '+(m.passed?'good':'warning')+'">'+reasons[m.reason]+'</span></summary>'+
      '<p>最大绝对误差　'+a.errors[i].toExponential(3)+' → '+a.errors[i+1].toExponential(3)+'</p><p>轨迹　<code>'+safe(a.uid)+'</code></p><p>脚本　<code>'+safe(a.code)+'</code></p></details>';
   }).join('')).join('');
  }
  buttons.forEach((b,i)=>b.onclick=()=>compare(i));
  compare(0);
 }
 picker.onchange=render;
 render();
}
