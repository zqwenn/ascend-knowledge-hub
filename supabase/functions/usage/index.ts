import { handle } from "./handler.mjs";

const key = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!;
const root = Deno.env.get("SUPABASE_URL")!;
Deno.serve((request: Request) => handle(request, async (name: string, args: unknown) => {
  const result = await fetch(root + "/rest/v1/rpc/" + name, {
    method: "POST",
    headers: { apikey: key, Authorization: "Bearer " + key, "Content-Type": "application/json" },
    body: JSON.stringify(args), signal: AbortSignal.timeout(5000)
  });
  if (!result.ok) throw { status: result.status };
  return result.json();
}));
