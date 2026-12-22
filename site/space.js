'use strict';
(()=>{
 const api='https://szoylewabiewzzkixpea.supabase.co/functions/v1/space/';
 const repos={ms:'MindSpeed-Agent',ie:'MindIE',cann:'CANNBot'};
 const states={private:'私有',pending:'审核中',returned:'待修改',accepted:'审核通过'};
 const errors={400:'请检查标题、文件格式和关联版本。',401:'无效密钥，请检查后重新打开。',404:'该版本不存在或无权访问。',409:'版本已变化。请先备份编辑内容，刷新后再修改。',413:'文件或个人空间超限。',429:'请求过于频繁，请稍后再试。',507:'共享存储额度已满，请联系维护者。'};
 const el=s=>$('mine'+s);
 let key='',versions=[],editing=null,waiting=false,selected='',login='';
 const callback='https://zqwenn.github.io/ascend-knowledge-hub/';
 const authSlot='akh.oauth.github.v1';
 const b64=bytes=>btoa(String.fromCharCode(...bytes)).replaceAll('+','-').replaceAll('/','_').replaceAll('=','');
 const random=()=>b64(crypto.getRandomValues(new Uint8Array(32)));
 const identify=v=>({asset:v.asset,revision:v.revision});
 const tag=v=>v.asset+'/'+v.revision;
 const find=id=>versions.find(v=>tag(v)===id);
 const head=id=>versions.filter(v=>v.asset===id).sort((a,b)=>b.revision-a.revision)[0];
 const fmt=n=>n<1024?n+' B':n<1048576?(n/1024).toFixed(1)+' KiB':(n/1048576).toFixed(2)+' MiB';
 function msg(s,err=false){el('Msg').textContent=s;el('Msg').className=err?'my-error':''}
 async function call(op,params={}){
  const form=params instanceof FormData;
  const headers=key?{authorization:'Bearer '+key}:{};
  if(selected&&login)headers['x-akh-space']=selected;
  if(!form)headers['content-type']='application/json';
  const res=await fetch(api+op,{method:'POST',headers,body:form?params:JSON.stringify(params),
    credentials:'omit',redirect:'error',referrerPolicy:'no-referrer',signal:AbortSignal.timeout(45000)});
  if(op==='bind'&&res.status===409)throw Error('此空间已绑定其他账号。');
  if(op==='github-login'&&res.status===401)throw Error('GitHub 授权无效或已过期，请重新登录。');
  if(login&&res.status===401)throw Error('登录已过期，请先备份编辑内容，再退出并重新登录。');
  if(!res.ok)throw Error(errors[res.status]||'服务暂不可用，请稍后重试。');
  return op==='read'?res.blob():res.json();
 }
 async function task(fn){
  if(waiting)return;
  waiting=true;el('Msg').textContent='正在处理…';
  const inputs=[...$('space').querySelectorAll('button,input,select,textarea')].filter(x=>!x.disabled);
  try{
   const work=fn();
   inputs.forEach(x=>x.disabled=true);
   await work;
   if(el('Msg').textContent==='正在处理…')msg('');
  }catch(e){
   msg(e instanceof TypeError||e.name==='TimeoutError'?'连接失败，请刷新确认保存状态。':e.message,true);
   el('Msg').scrollIntoView({block:'nearest'});
  }finally{
   inputs.forEach(x=>x.disabled=false);waiting=false;
  }
 }
 function screen(name){
  for(const id of ['Login','Backup','Desk'])el(id).hidden=id!==name;
  el('Account').hidden=name!=='Desk';
 }
 function closeForm(){
  editing=null;el('Form').reset();el('Form').hidden=true;el('Link').replaceChildren();
 }
 function logout(){
  key='';versions=[];selected='';login='';closeForm();msg('');
  el('Rotate').textContent='更换密钥';
  el('Legacy').value='';el('Spaces').replaceChildren();el('Bind').hidden=true;el('GithubTools').hidden=true;
  for(const id of ['Issued','Key'])el(id).value='';
  el('Items').replaceChildren();el('Size').textContent='';el('Id').textContent='';screen('Login');
 }
 async function issue(op){
  const data=await call(op);
  if(!login)key=data.key;
  el('Issued').type='password';el('Issued').value=data.key;el('Reveal').textContent='显示';
  screen('Backup');
 }
 el('Create').onclick=()=>task(()=>issue('create'));
 el('Rotate').onclick=()=>{
  if(!el('Form').hidden){msg('请先保存或取消编辑。');return}
  if(confirm('立即使原密钥失效并生成新密钥？其他设备需使用新密钥。'))task(()=>issue('rotate'));
 };
 el('Copy').onclick=()=>navigator.clipboard.writeText(el('Issued').value).then(()=>msg('已复制，请存入密码管理器。'),()=>msg('请点击显示并手动复制。'));
 el('Reveal').onclick=()=>{
  el('Issued').type=el('Issued').type==='text'?'password':'text';
  el('Reveal').textContent=el('Issued').type==='text'?'隐藏':'显示';
 };
 el('Saved').onclick=()=>task(refresh);
 el('Open').onsubmit=e=>{
  e.preventDefault();
  const entered=el('Key').value.trim();
  if(!/^akh1_[a-f0-9]{64}$/.test(entered)){msg(errors[401],true);return}
  task(async()=>{key=entered;try{await refresh()}catch(err){key='';throw err}});
 };
 el('Logout').onclick=()=>task(async()=>{
  if(editing&&!confirm('退出会丢弃未保存的编辑，确认退出？'))return;
  if(login){
   try{await call('logout')}catch{logout();msg('本地已退出，未确认服务端注销。会话最长有效 8 小时。',true);return}
  }
  logout();
 });
 window.addEventListener('pagehide',logout);
 el('Refresh').onclick=()=>task(refresh);
 async function refresh(){
  const data=await call('list');
  versions=data.versions;
  if(data.login){
   login=data.login;selected=data.space;
   el('Spaces').replaceChildren(...data.spaces.map(s=>new Option(s.id.slice(0,8)+' · '+time(s.bound),s.id)));
   el('Spaces').value=selected;
  }
  el('GithubTools').hidden=!login;
  el('Rotate').textContent=login?'生成或更换密钥':'更换密钥';
  el('Id').textContent=(login?'@'+login+' · ':'')+'空间 '+data.space.slice(0,8);
  el('Issued').value='';el('Key').value='';
  el('Size').textContent=versions.length+' / 200 个版本 · '+fmt(versions.reduce((sum,r)=>sum+r.bytes,0))+' / 50 MiB';
  screen('Desk');render();
 }
 function actions(v,latest){
  const button=(op,title)=>'<button class="link" data-action="'+op+'" data-ref="'+tag(v)+'">'+title+'</button>';
  return '<div class="flex my-actions">'+button('edit',latest?(v.kind==='case'?'编辑案例':'更新轨迹包'):'以此版新建修订')+
    button('download','下载')+(v.state==='pending'?button('withdraw','撤回送审'):v.state==='accepted'?'':button('submit','提交审核'))+'</div>';
 }
 function details(v,latest){
  const linked=find(v.linked+'/'+v.linked_revision);
  return '<div class="my-version"><div class="flex"><b>V'+v.revision+'</b><span class="lc-chip '+(v.state==='accepted'?'good':'')+'">'+states[v.state]+'</span><small>'+
   time(v.saved)+' · '+fmt(v.bytes)+' · '+v.digest.slice(0,10)+'</small></div>'+
   (!latest?'<p>'+safe(v.title)+' · '+repos[v.repo]+'</p>':'')+
   (linked?'<p>关联轨迹　'+safe(linked.title)+' V'+linked.revision+'</p>':'')+
   (v.response?'<p>审核反馈　'+safe(v.response)+'</p>':'')+actions(v,latest)+'</div>';
 }
 function render(){
  const assets=[...new Set(versions.map(v=>v.asset))];
  el('Items').innerHTML=assets.map(id=>{
   const v=head(id),older=versions.filter(x=>x.asset===id&&x.revision!==v.revision);
   return '<div class="lc-card"><div class="flex"><span class="lc-chip blue">'+(v.kind==='case'?'案例':'轨迹包')+'</span><small>'+repos[v.repo]+'</small><h3>'+
    safe(v.title)+'</h3></div>'+details(v,true)+(older.length?'<details><summary>历史版本（'+older.length+'）</summary>'+older.map(x=>details(x,false)).join('')+'</details>':'')+'</div>';
  }).join('')||'<div class="lc-card">空间里还没有内容。可先上传脱敏轨迹包，再新建案例并关联轨迹。</div>';
 }
 function links(id=''){
  const list=versions.filter(v=>v.kind==='trace'&&v.repo===el('Repo').value);
  el('Link').replaceChildren(new Option('暂不关联',''),...list.map(v=>new Option(v.title+' · V'+v.revision,tag(v))));
  if(list.some(v=>tag(v)===id))el('Link').value=id;
 }
 el('Repo').onchange=()=>links();
 async function edit(kind,v=null){
  if(editing&&!confirm('放弃当前编辑并打开另一项？'))return;
  const isCase=kind==='case';
  const content=isCase&&v?await (await call('read',identify(v))).text():'';
  closeForm();
  editing={kind,source:v,base:v?identify(head(v.asset)):{revision:0}};
  el('Heading').textContent=(v?'以 V'+v.revision+' 为基础保存 V'+(editing.base.revision+1):isCase?'新建案例':'上传轨迹包');
  el('Title').value=v?.title||'';
  el('Repo').value=v?.repo||'ms';
  el('Editor').hidden=!isCase;
  el('Text').value=content;
  el('UploadText').textContent=isCase?'导入 Markdown 文件（可选，最多 256 KiB）':'脱敏 ZIP（最多 5 MiB）'+(v?' · 不选文件将复用所选版本':'');
  el('Upload').accept=isCase?'.md,.markdown':'.zip';
  links(v?.linked+'/'+v?.linked_revision);
  el('Form').hidden=false;
  el('Form').scrollIntoView({block:'nearest'});
 }
 el('Trace').onclick=()=>task(()=>edit('trace'));
 el('Case').onclick=()=>task(()=>edit('case'));
 el('Cancel').onclick=closeForm;
 el('Upload').onchange=()=>task(async()=>{
  const file=el('Upload').files[0];
  if(!file)return;
  if(file.size>(editing.kind==='case'?262144:5242880))throw Error(errors[413]);
  if(editing.kind==='case'){
   if(el('Text').value&&!confirm('将文件内容载入编辑器，替换当前正文？')){el('Upload').value='';return}
   el('Text').value=new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer());
  }
  if(!el('Title').value)el('Title').value=file.name.replace(/\.[^.]+$/,'').slice(0,120);
 });
 el('Form').onsubmit=e=>{
  e.preventDefault();
  task(async()=>{
   const {kind,source,base}=editing;
   const meta={...base,kind,title:el('Title').value.trim(),repo:el('Repo').value};
   const linked=kind==='case'&&find(el('Link').value);
   if(linked){meta.linked=linked.asset;meta.linked_revision=linked.revision}
   let file=kind==='case'?new Blob([el('Text').value]):el('Upload').files[0];
   if(!file&&source)file=await call('read',identify(source));
   if(!file?.size)throw Error('请添加正文或选择文件。');
   const data=new FormData();
   data.append('meta',JSON.stringify(meta));data.append('file',file,kind==='case'?'case.md':'trace.zip');
   const saved=await call('save',data);
   closeForm();await refresh();msg('已保存私有版本 V'+saved.revision+'。');
  });
 };
 el('Items').onclick=e=>{
  const b=e.target.closest('button[data-ref]');
  if(!b)return;
  const v=find(b.dataset.ref),op=b.dataset.action;
  task(async()=>{
   if(op==='edit')return edit(v.kind,v);
   if(op==='download'){
    const blob=await call('read',identify(v));
    const a=document.createElement('a');a.href=URL.createObjectURL(blob);
    a.download=v.asset+'-v'+v.revision+(v.kind==='case'?'.md':'.zip');
    a.click();setTimeout(()=>URL.revokeObjectURL(a.href),30000);return;
   }
   if(op==='submit'&&!confirm('允许维护者查看「'+v.title+'」V'+v.revision+' 用于审核？关联轨迹需另行送审。确认已完成脱敏。'))return;
   await call(op,identify(v));await refresh();msg(op==='submit'?'已提交指定版本，尚未公开。':'已撤回送审。');
  });
 };
 el('Github').onclick=()=>task(async()=>{
  const {client}=await call('github-info');
  if(!client)throw Error('站点尚未完成 GitHub 应用注册。可先用密钥访问，之后再绑定。');
  const verifier=random(),state=random();
  const challenge=b64(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(verifier))));
  sessionStorage.setItem(authSlot,JSON.stringify({verifier,state,at:Date.now()}));
  const params=new URLSearchParams({client_id:client,redirect_uri:callback,state,
    code_challenge:challenge,code_challenge_method:'S256'});
  location.assign('https://github.com/login/oauth/authorize?'+params);
 });
 el('ShowBind').onclick=()=>{
  if(editing){msg('请先保存或取消编辑。');return}
  el('Bind').hidden=!el('Bind').hidden;
  el('Legacy').value='';
 };
 el('Bind').onsubmit=e=>{
  e.preventDefault();
  task(async()=>{
   if(editing)throw Error('请先保存或取消编辑。');
   const legacy=el('Legacy').value.trim();
   if(!/^akh1_[a-f0-9]{64}$/.test(legacy))throw Error('请输入完整空间密钥。');
   if(!confirm('确认将该密钥对应的空间绑定给 @'+login+'？绑定不会使原密钥失效。'))return;
   const result=await call('bind',{key:legacy});
   el('Legacy').value='';el('Bind').hidden=true;
   const old=selected;
   selected=result.space;
   try{await refresh()}catch(err){selected=old;throw err}
   msg('已绑定并打开对应空间，历史版本保持不变。');
  });
 };
 el('Spaces').onchange=()=>task(async()=>{
  const old=selected;
  if(editing){el('Spaces').value=old;throw Error('请先保存或取消编辑。')}
  selected=el('Spaces').value;
  try{await refresh()}catch(err){selected=old;el('Spaces').value=old;throw err}
 });
 const query=new URLSearchParams(location.search);
 if(query.has('state')&&(query.has('code')||query.has('error'))){
  history.replaceState(null,'',location.pathname+'#space');
  route();
  task(async()=>{
   const auth=JSON.parse(sessionStorage.getItem(authSlot)||'null');
   sessionStorage.removeItem(authSlot);
   if(!auth||auth.state!==query.get('state')||Date.now()-auth.at>600000)throw Error('登录请求无效或已过期，请重新登录。');
   if(query.has('error'))throw Error('GitHub 授权未完成，请重新登录。');
   const data=await call('github-login',{code:query.get('code'),verifier:auth.verifier});
   key=data.token;login=data.login;
   try{await refresh()}catch(err){logout();throw err}
  });
 }
})();
