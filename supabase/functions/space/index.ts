import { handle } from "./handler.mjs";
import { identity } from "./github.mjs";

const root=Deno.env.get("SUPABASE_URL")!;
const key=Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!;
const bucket="/storage/v1/object/akh-personal/";
async function request(path:string,method:string,body?:BodyInit,mime="application/json"){
  const response=await fetch(root+path,{method,body,redirect:"error",signal:AbortSignal.timeout(20000),
    headers:{apikey:key,authorization:"Bearer "+key,"content-type":mime,"x-upsert":"false"}});
  if(!response.ok)throw Error("backend unavailable");
  return response;
}
const config={id:Deno.env.get("AKH_GITHUB_CLIENT_ID")||"",secret:Deno.env.get("AKH_GITHUB_CLIENT_SECRET")||""};
const backend={
  client:config.id&&config.secret?config.id:null,
  identity:(code:string,verifier:string)=>identity(config,code,verifier),
  github:async(data:unknown)=>(await request("/rest/v1/rpc/akh_github","POST",JSON.stringify(data))).json(),
  rpc:async (data:unknown)=>(await request("/rest/v1/rpc/akh_space","POST",JSON.stringify(data))).json(),
  put:async (id:string,body:Uint8Array,kind:string)=>(await request(bucket+id,"POST",body,
    kind==="trace"?"application/zip":"text/plain")).text(),
  get:async (id:string)=>new Uint8Array(await (await request(bucket+id,"GET")).arrayBuffer()),
  remove:async (id:string)=>(await request(bucket+id,"DELETE")).text()
};
Deno.serve(req=>handle(req,backend));
