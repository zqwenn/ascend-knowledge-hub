// Only the edge can exchange the short-lived GitHub authorization code.
// Do not persist the provider token, requested email, or repository information.
const callback='https://zqwenn.github.io/ascend-knowledge-hub/';
export async function identity(config,code,verifier,request=fetch){
 const params=new URLSearchParams({client_id:config.id,client_secret:config.secret,
  redirect_uri:callback,code,code_verifier:verifier});
 const exchange=await request('https://github.com/login/oauth/access_token',{
  method:'POST',body:params,headers:{Accept:'application/json'},redirect:'error',signal:AbortSignal.timeout(12000)});
 if(!exchange.ok)return null;
 const data=await exchange.json();
 if(typeof data.access_token!=='string'||!data.access_token)return null;
 const user=await request('https://api.github.com/user',{headers:{
   Authorization:'Bearer '+data.access_token,'User-Agent':'Ascend-Knowledge-Hub',Accept:'application/vnd.github+json'},
   redirect:'error',signal:AbortSignal.timeout(12000)});
 if(!user.ok)return null;
 const {id,login,type}=await user.json();
 if(!Number.isSafeInteger(id)||id<1||typeof login!=='string'||!login||login.length>100||type!=='User')return null;
 return {id,login};
}
