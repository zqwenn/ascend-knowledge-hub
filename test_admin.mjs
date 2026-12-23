import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash,randomBytes,randomUUID} from 'node:crypto';
import {handle} from './supabase/functions/agent-admin/handler.mjs';

const token='akha_'+randomBytes(32).toString('hex');
const hash=createHash('sha256').update(token).digest('hex');
function request(key,body={},origin='https://zqwenn.github.io'){
  const headers={origin};
  if(key)headers.authorization='Bearer '+key;
  return new Request('https://example.org/agent-admin',{method:'POST',headers,body:JSON.stringify(body)});
}
test('admin statistics require a dedicated key before reading any data',async()=>{
  let calls=0;
  const report=()=>{calls++;return {}};
  for(const key of ['',token.replace('akha_','akh1_'),'akha_'+randomBytes(32).toString('hex')]){
    const res=await handle(request(key),hash,report);
    assert.equal(res.status,401);
    assert.deepEqual(await res.json(),{});
  }
  assert.equal((await handle(request(token),'',report)).status,503);
  assert.equal((await handle(request(token,{},'https://example.org'),hash,report)).status,403);
  for(const body of [{session:'bad'},{admin:true},{session:[]},null]){
    assert.equal((await handle(request(token,body),hash,report)).status,400);
  }
  assert.equal(calls,0);
});
test('single-device read is scoped, not cached and fails closed',async()=>{
  const data={queries:{devices:1,calls:1},channels:[{channel:'ms',retrieved:3,adopted:1,verified:1}]};
  for(const session of [null,randomUUID()]){
    const res=await handle(request(token,{session}),hash,s=>{assert.equal(s,session);return data});
    assert.equal(res.status,200);
    assert.match(res.headers.get('cache-control'),/no-store/);
    assert.deepEqual(await res.json(),data);
  }
  const res=await handle(request(token),hash,()=>{throw Error('sensitive')});
  assert.equal(res.status,503);
  assert.deepEqual(await res.json(),{});
});
