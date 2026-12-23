import {test} from 'node:test';
import assert from 'node:assert/strict';
import {randomUUID} from 'node:crypto';
import {handle} from './supabase/functions/usage/handler.mjs';

test('anonymous Agent query validates counts and blocks arbitrary metadata', async()=>{
  const query={kind:'query',channel:'ms',id:randomUUID(),session:randomUUID(),returned:0,matched:0};
  const client=randomUUID();
  const send=(events,rpc)=>handle(new Request('https://example.org/v1/events/batch',{
    method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({client,events})
  }),rpc);
  for(const change of [{path:'private'},{returned:-1},{matched:1},{session:'invalid'},{channel:'web'}]){
    assert.equal((await send([{...query,...change}])).status,400);
  }
  assert.equal((await send([query,query])).status,400);
  const response=await send([query],async(name,args)=>{
    assert.equal(name,'akh_query');
    assert.deepEqual(args,{actor:client,item:query});
    return 1;
  });
  assert.deepEqual(await response.json(),{accepted:1});
  assert.equal((await send([query],async()=>-1)).status,429);
  const stats=await handle(new Request('https://example.org/v1/stats/agents'),async(name,args)=>{
    assert.equal(name,'akh_read');
    return args.report;
  });
  assert.equal(await stats.json(),'agents');
});