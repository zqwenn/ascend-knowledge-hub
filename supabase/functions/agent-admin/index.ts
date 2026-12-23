import {handle} from "./handler.mjs";

const url=Deno.env.get("SUPABASE_URL")!+"/rest/v1/rpc/akh_admin_agents";
const key=Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!;
const fingerprint=Deno.env.get("AKH_ADMIN_SHA256");
async function report(scope_session:string|null){
  const r=await fetch(url,{method:"POST",redirect:"error",signal:AbortSignal.timeout(10000),
    headers:{apikey:key,authorization:"Bearer "+key,"content-type":"application/json"},
    body:JSON.stringify({scope_session})});
  if(!r.ok)throw Error("unavailable");
  return r.json();
}
Deno.serve(req=>handle(req,fingerprint,report));
