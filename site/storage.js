'use strict';
async function storageView(pr,root,active){
 const traces=await getReport('cards/'+pr.card+'/trajectories');
 if(!active())return;
 const reports=traces.data.filter(r=>r.repo===pr.repo&&r.num===pr.num);
 const labels={reproduced:'已复现',review:'需要复核',supported:'实验支持',candidate:'候选',scope:'收窄范围',revise:'建议修订',counterexample:'保留反例',more_tests:'补充测试'};
 const label=v=>labels[v]||'待复核';
 if(!reports.length){root.textContent='该贡献尚未登记轨迹。';return}
 root.innerHTML='<div class="lc-card"><div class="flex"><h3>轨迹包与独立复现</h3><span class="lc-chip">Supabase Storage</span></div>'+
  '<p>'+safe(pr.title)+'</p><label>版本与报告　<select id="pkReport">'+reports.map((r,i)=>'<option value="'+i+'">'+safe(r.version.slice(0,8))+' · '+time(r.recorded)+'</option>').join('')+'</select></label>'+
  '<div id="pkInfo"></div></div><div id="pkResults"></div><div id="pkGuide"></div>';
 const select=$('pkReport'),info=$('pkInfo'),results=$('pkResults'),guide=$('pkGuide');
 let seq=0;
 async function show(){
  const token=++seq,d=reports[+select.value];
  results.replaceChildren();guide.replaceChildren();info.textContent='正在读取归档记录…';
  try{
   const {data}=await getReport('packages/'+d.id);
   if(!active()||token!==seq)return;
   if(!data.length){info.innerHTML='<p>该报告暂无已发布的轨迹包。请切换报告或查看原始回归。</p>';return}
   const p=data[0],runs=p.runs;
   if(!/^[0-9a-f]{64}$/.test(p.sha)||p.report!==d.id)throw Error();
   const url='https://szoylewabiewzzkixpea.supabase.co/storage/v1/object/public/akh-reviewed-traces/'+p.sha+'.zip';
   const canRun=p.profile==='rmsnorm-cpu-v1';
   info.innerHTML='<div class="tr-flow">'+[
    ['脱敏归档',d.rows.length+' 条轨迹'],['公开下载',(p.bytes/1024).toFixed(1)+' KiB'],
    ['已复核回传',runs.length+' 次'],['实验 RSI',label(p.prior)+' → '+label(p.decision)]
   ].map(([k,v])=>'<div><small>'+k+'</small><b>'+v+'</b></div>').join('')+'</div>'+
   '<div class="flex"><a class="pk-link" id="pkDownload" href="'+url+'?download=akh-'+p.sha.slice(0,8)+'.zip" rel="noreferrer">↓ 下载脱敏 ZIP</a>'+
   '<a class="link" href="#lifecycle/'+pr.repo+'/'+pr.num+'/'+pr.card+'/traces">对照原实验 →</a>'+
   '<small>归档于 '+time(p.published)+' 北京时间</small></div><p class="pk-hash">SHA256　<code>'+p.sha+'</code></p>'+
   '<small>建议仅适用于该报告与环境。回传次数不代表人数，未计入用户使用统计。'+(pr.version!==d.version?'这是历史版本。':'')+'</small>';
   if(runs.length){
    results.innerHTML='<div class="lc-card"><div class="flex"><h3>复测结果</h3><select aria-label="已审核的复测" id="pkRun">'+runs.map((r,i)=>'<option value="'+i+'">'+time(r.reviewed)+' · '+r.run.slice(0,8)+'</option>').join('')+'</select></div><div id="pkChart"></div></div>';
    const run=$('pkRun');
    const draw=()=>{
     const current=runs[+run.value];
     const max=Math.max(...current.results.flatMap(x=>x.slice(1,4)));
     const bar=(v,cls)=>'<span class="tr-bar"><i class="'+cls+'" style="width:'+100*v/max+'%"></i></span>';
     const titles=['dot → reuse','reuse → reciprocal'];
     $('pkChart').innerHTML='<p>验收要求精度通过、中位耗时下降至少 5%，且配对胜出至少 22/31 轮。</p><div class="tr-switch">'+
      titles.map((title,i)=>'<button type="button">'+title+'　'+[current.passed,current.alternative][i]+' / 8</button>').join('')+'</div><div id="pkRows"></div>'+
      '<p><strong>下一轮建议　</strong>'+(p.decision==='review'?'复核未通过的样本、环境差异及适用条件，修订后再验。':'保留主方案，'+(current.alternative?'检查附加方案的适用范围。':'暂不采用倒数乘法。'))+
      '最终晋级由上游维护者审核。</p><small>回传 '+time(current.received)+' · 复核 '+time(current.reviewed)+' 北京时间</small>';
     const buttons=[...results.querySelectorAll('button')];
     function compare(i){
      buttons.forEach((b,j)=>b.setAttribute('aria-pressed',String(i===j)));
      $('pkRows').innerHTML='<p class="tr-key">● 对照　<span>● 新方案</span>　中位耗时（ms） · 展开查看原实验对照</p>'+
       current.results.map(x=>{
        const a=x[i+1],b=x[i+2],wins=x[4+i],gain=1-b/a;
        const precise=(x[6]&(3<<i))===(3<<i);
        const verdict=!precise?'精度失败':b>a*.95?'降幅不足':wins<22?'胜次不足':'通过';
        const ref=d.rows.find(row=>row.seed===x[0]&&row.kind!=='source')?.comparisons[i];
        return '<details class="tr-line"><summary><b>Seed '+x[0]+'</b><span>'+bar(a,'old')+bar(b,'new')+'</span><span>'+(a/1000).toFixed(3)+' → '+(b/1000).toFixed(3)+'</span><b>'+(gain>=0?'降低 ':'增加 ')+ratio(Math.abs(gain))+'</b><span>胜 '+wins+'/31</span><span class="lc-chip '+(verdict==='通过'?'good':'warning')+'">'+verdict+'</span></summary>'+
        '<p>'+(ref?'原回归耗时变化率（下降为正） '+ratio(ref.gain)+'，胜 '+ref.wins+'/31。':'无原始回归对照。')+'本次精度'+(precise?'通过':'失败')+'。</p></details>';
       }).join('');
     }
     buttons.forEach((b,i)=>b.onclick=()=>compare(i));compare(0);
    };
    run.onchange=draw;draw();
   }
   guide.innerHTML='<div class="lc-card"><h3>在自己的环境中复现</h3><p>先核对 ZIP 的 SHA256，解压到空目录并审阅脚本。使用独立 Python 环境，在解压目录执行。</p>'+
    '<pre>python -I reproduce.py verify'+(canRun?'\n# Python 3.12.2\npython -I -m pip install --only-binary=:all: -r requirements.txt\npython -I reproduce.py run':'')+'</pre>'+
    (canRun?'<p>以上命令不会提交结果。查看 run/return.json 后，可自愿回传运行摘要、种子、计时中位数、胜次和精度通过位。复核后公开。</p><pre>python -I reproduce.py submit</pre>':'<p>该包支持历史证据重算，未配置自动重跑适配器。</p>')+
    '<a class="link" href="https://github.com/zqwenn/ascend-knowledge-hub/blob/main/STORAGE.md">查看复现、审核与上传说明 ↗</a>　<a class="link" href="#space">上传我的轨迹包 →</a></div>';
  }catch{if(active()&&token===seq)info.textContent='读取轨迹包失败，请刷新进度。'}
 }
 select.onchange=show;
 await show();
}
