import test from 'node:test';
import assert from 'node:assert/strict';
import {handle} from './supabase/functions/usage/handler.mjs';

const id='4'.repeat(64);
const body={report:id,manifest:id,run:id,results:Array.from({length:8},(_,i)=>[i+44,120,90,85,29,17,7])};
function submit(data,rpc){
  return handle(new Request('https://example.org/v1/reproductions',{
    method:'POST',body:JSON.stringify(data),headers:{'content-type':'application/json'}
  }),rpc);
}
test('reject extra fields, wrong counts, out-of-range and unordered seeds before RPC',async()=>{
  let calls=0;
  for(const value of [{...body,username:'secret'},{...body,results:[]},
    {...body,results:body.results.slice().reverse()},
    {...body,results:body.results.map(r=>[...r.slice(0,6),8])}]){
    assert.equal((await submit(value,async()=>{calls++})).status,400);
  }
  assert.equal(calls,0);
});
test('submission never grants approval',async()=>{
  for(const [value,status] of Object.entries({pending:202,duplicate:200,invalid:400,limited:429,conflict:409})){
    const response=await submit(body,async(name,payload)=>{
      assert.equal(name,'akh_submit_reproduction');
      assert.deepEqual(payload.entry,body);
      return value;
    });
    assert.equal(response.status,status);
  }
});
