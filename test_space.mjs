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
