import { agentUrl, noStore } from "@/lib/server";

export const dynamic = "force-dynamic";

/** The few settings in agent/config.yaml that the screens need. Without the agent, the app uses its own defaults. */
export async function GET() {
  try {
    const res = await fetch(agentUrl("/app-settings"), { cache: "no-store", signal: AbortSignal.timeout(3000) });
    return noStore(res.ok ? await res.json() : {});
  } catch {
    return noStore({});
  }
}
