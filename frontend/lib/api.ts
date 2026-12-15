import type { AgentConfig, AgentResponse } from "./types";
function mockResponse(q: string): AgentResponse {
  return { answer_text: `Mock mode is enabled. No live research was performed for: ${q}. Start the FastAPI backend and set NEXT_PUBLIC_MOCK=false to run the real Agent 2 workflow.`, citations: [], confidence: 0, needs_human: true, unresolved_reason: "Mock mode — no sources were searched or fetched." };
}
export async function callAgent(cfg: AgentConfig, query: string): Promise<AgentResponse> {
  if (cfg.api.mock) return mockResponse(query);
  // company_name mirrors query because the dashboard has a single input; the backend uses company_name for the search text when present, otherwise query, so behaviour is identical.
  const res=await fetch(cfg.api.endpoint,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({query,company_name:query})});
  if(!res.ok) throw new Error(`Agent service returned ${res.status}`);
  return await res.json() as AgentResponse;
}
