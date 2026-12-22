import test from 'node:test';
import assert from 'node:assert/strict';
import {handle} from './supabase/functions/space/handler.mjs';

const url='https://example.org/space/';
const token='akh1_'+'1'.repeat(64);
const headers={authorization:'Bearer '+token};
const id='00000000-0000-4000-8000-000000000000';
const post=(name,body,options=headers)=>new Request(url+name,{method:'POST',body,headers:options});
const upload=(extra={},s='markdown')=>{
 const data=new FormData();
 data.append('meta',JSON.stringify({kind:'case',repo:'ms',revision:0,title:'private',...extra}));
 data.append('file',new Blob([s]),'never-store-name.md');
 return post('save',data);
};
test('anonymous requests cannot use personal actions',async()=>{
 for(const op of ['list','save','read','rotate','submit','withdraw']){
  assert.equal((await handle(post(op,'{}',{}),{})).status,401);
 }
});
test('backend only receives digest and generates an opaque object name',async()=>{
 const calls=[];
 const backend={rpc:async input=>{
  calls.push(input.action_in);
  assert.equal(JSON.stringify(input).includes(token),false);
  assert.equal(JSON.stringify(input).includes('never-store-name'),false);
  assert.match(input.fingerprint_in,/^[a-f0-9]{64}$/);
  return {ok:true};
 },put:async name=>{calls.push('upload');assert.match(name,/^[a-f0-9-]{36}$/)}};
 assert.equal((await handle(upload(),backend)).status,201);
 assert.deepEqual(calls,['check','upload','save']);
});
test('reject caller supplied identities, arbitrary object paths and invalid formats',async()=>{
 for(const req of [upload({owner:id}),upload({object:id}),upload({kind:'trace'}),upload({},'  '),
  post('read',JSON.stringify({asset:id,revision:1,owner:id}))]){
  assert.equal((await handle(req,{})).status,400);
 }
});
test('denied reads do not reach storage and conflicts clean up staged upload',async()=>{
 const denied={rpc:async()=>({error:404})};
 assert.equal((await handle(post('read',JSON.stringify({asset:id,revision:1})),denied)).status,404);
 assert.equal((await handle(upload(),denied)).status,404);
 let staged,removed;
 const conflict={rpc:async x=>x.action_in==='check'?{ok:true}:{error:409},
  put:async id=>{staged=id},remove:async id=>{removed=id}};
 assert.equal((await handle(upload(),conflict)).status,409);
 assert.ok(staged&&removed===staged);
});

import {identity} from './supabase/functions/space/github.mjs';
test('OAuth uses PKCE and trusts only the GitHub user response',async()=>{
 const calls=[];
 const verified=await identity({id:'demo',secret:'test'},'single-use','proof',async (url,opts)=>{
  calls.push(url);
  if(url.endsWith('access_token')){
   assert.equal(opts.body.get('code_verifier'),'proof');
   assert.equal(opts.body.get('redirect_uri'),'https://zqwenn.github.io/ascend-knowledge-hub/');
   return Response.json({access_token:'provider-token'});
  }
  assert.equal(opts.headers.Authorization,'Bearer provider-token');
  return Response.json({id:123,login:'demo',type:'User',email:'ignored'});
 });
 assert.deepEqual(verified,{id:123,login:'demo'});
 assert.deepEqual(calls,['https://github.com/login/oauth/access_token','https://api.github.com/user']);
 assert.equal(await identity({id:'demo',secret:'test'},'invalid','proof',async()=>Response.json({error:'bad_verification_code'})),null);
});
test('login hides the provider credential and ignores caller identity claims',async()=>{
 const req=()=>post('github-login',JSON.stringify({code:'a'.repeat(20),verifier:'b'.repeat(43),id:999}),{});
 const backend={client:'demo',identity:async()=>({id:123,login:'verified'}),github:async data=>{
   assert.equal(data.entry.id,123);
   assert.match(data.session_in,/^[a-f0-9]{64}$/);
   return {login:'verified'};
 }};
 const result=await (await handle(req(),backend)).json();
 assert.match(result.token,/^akhg_[0-9a-f]{64}$/);
 assert.equal((await handle(req(),{...backend,identity:async()=>null})).status,401);
 assert.equal((await handle(req(),{})).status,503);
});
test('binding requires both a session and a space key, and never accepts a supplied owner',async()=>{
 const auth={authorization:'Bearer akhg_'+'e'.repeat(64)};
 const backend={github:async args=>{
   assert.equal(args.action_in,'bind');
   assert.match(args.entry.legacy,/^[a-f0-9]{64}$/);
   assert.equal(JSON.stringify(args).includes(token),false);
   return {space:id};
 }};
 const body=JSON.stringify({key:token});
 assert.equal((await handle(post('bind',body),backend)).status,401);
 assert.equal((await handle(post('bind',JSON.stringify({key:token,owner:id}),auth),backend)).status,400);
 assert.equal((await handle(post('bind',body,auth),backend)).status,200);
});
test('all GitHub operations route through the session-checked RPC',async()=>{
 const auth={authorization:'Bearer akhg_'+'e'.repeat(64),'x-akh-space':id};
 for(const name of ['list','logout','read','rotate','submit','withdraw']){
  const res=await handle(post(name,JSON.stringify({asset:id,revision:1}),auth),{github:async params=>{
   assert.equal(params.space_in,id);
   assert.equal(params.action_in,name);
   return {error:401};
  }});
  assert.equal(res.status,401);
 }
});
