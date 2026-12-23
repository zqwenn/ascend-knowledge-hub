'use strict';
let opsRequest;
function agentPage(id){
  opsRequest?.abort();
  if(id!=='agents')return;
  $('opsLive').onclick=()=>loadAgents(false);
  $('opsDemo').onclick=()=>loadAgents(true);
  loadAgents(location.hash==='#agents/demo');
}
function opsMetrics(items){
  return '<div class="ops-grid">'+items.map(([title,value])=>
    '<div>'+title+'<strong>'+safe(value??'—')+'</strong></div>').join('')+'</div>';
}
async function loadAgents(demo){
  opsRequest?.abort();
  const request=opsRequest=new AbortController();
  const timer=setTimeout(()=>request.abort(),10000);
  const box=$('opsBody'), status=$('opsStatus');
  box.replaceChildren();
  status.textContent='正在读取…';
  history.replaceState(null,'',demo?'#agents/demo':'#agents');
  try{
    const res=await fetch(demo?'agent-demo.json':usageRoot+'stats/agents',
      {signal:request.signal,cache:'no-store'});
    if(!res.ok)throw Error();
    const {data,at}=await res.json();
    if(request!==opsRequest)return;
    status.textContent=(demo?'隔离回放 · ':'线上近 30 天 · ')+(at?new Date(at).toLocaleString():'等待首次聚合');
    const q=data.queries;
    const days=data.days||[], peak=Math.max(1,...days.map(d=>d.calls));
    const intro=demo?
      '<div class="lc-card ops-demo"><b>RMSNorm · PR #170 ｜ 隔离演示</b>'+
      '<p>实际复测 · 私有上传 → 下载校验 → NumPy CPU 独立复现。8 组均支持复用输出，0 组支持进一步改用倒数乘法。建议保留输出复用，暂不晋级倒数乘法。</p>'+
      '<p>以下运营数据来自 5 个模拟客户端，含失败和证据不足的测试。未写入线上统计。</p>'+
      '<a class="link" href="#lifecycle/ms/170/storage">查看轨迹与复现步骤 →</a></div>':
      '<p>仅统计自愿参与的客户端，约每 15 分钟聚合。每个分组至少需要 5 个不同客户端，空白表示样本不足。客户端数不等于人数。</p>';
    box.innerHTML=intro+'<div class="lc-card"><h3>MindSpeed-Agent · 知识检索</h3>'+
      opsMetrics([['匿名客户端',q?.devices],['调用次数',q?.calls],['未返回案例',q?.misses],
        ['案例命中率',q?pct(q.calls-q.misses,q.calls):null],['返回案例',q?.returned],
        ['公开版本匹配',q?pct(q.matched,q.returned):null]])+
      '<p>每次索引查询计一次调用。公开版本匹配率为内容与公开目录一致的案例数占全部返回案例数的比例。</p>'+
      '<h4>每日调用量 · UTC</h4>'+
      (days.map(d=>'<div class="ops-day">'+safe(d.day)+'<i style="width:'+100*d.calls/peak+'%"></i>'+safe(d.calls)+'</div>').join('')||'暂无达到展示门槛的日期')+'</div>'+
      '<div class="lc-card"><h3>各 Agent 的案例使用与反馈</h3>'+
      ((data.channels||[]).map(a=>'<h4>'+safe(label[a.channel])+'</h4>'+
        opsMetrics([['客户端',a.devices],['召回',a.retrieved],['采纳',a.adopted],['通过',a.verified],
          ['失败',a.rejected],['证据不足',a.inconclusive],['验证成功率',pct(a.verified,a.verified+a.rejected)],['主动评价',a.feedback]])).join('')||'暂无达到展示门槛的 Agent')+
      '<p>同一客户端、会话和案例版本按步骤去重。验证成功率只计通过和失败。网页浏览、私有上传均不计入。</p>'+
      '<a class="link" href="#rsi">案例演进 →</a>　<a class="link" href="#space">我的贡献 →</a></div>';
  }catch{
    if(request===opsRequest)status.textContent='读取失败，请重试';
  }finally{clearTimeout(timer)}
}