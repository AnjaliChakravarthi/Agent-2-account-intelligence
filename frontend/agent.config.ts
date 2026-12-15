// GENERATED FROM ../agent.yaml — DO NOT EDIT.
// Run `npm run sync` after changing agent.yaml (dev and build do this for you).

import type { AgentConfig } from "@/lib/types";

const config: AgentConfig = {
  name: "Account Intelligence Agent",
  catalogueRef: "GrowthOS · Agent 2 · Account Intelligence",
  archetype: "Orchestrator",
  tagline: "Researches a company using public webpages and documents, then returns an evidence-linked account intelligence report.",
  autonomy: "Suggest",
  risk: "Medium",
  surface: "dashboard",
  suggestedPrompts: [
    "Research Tata Consultancy Services and prepare an account intelligence report",
    "Find public company information, products, leadership and recent business signals for Infosys",
    "Research a company using its official website: https://www.example.com"
  ],
  escalation: {
    "label": "Manual review required",
    "note": "Research gaps, conflicting sources, or unsupported claims require human verification."
  },
  renderers: [
    "answer",
    "citations",
    "confidence",
    "table",
    "json"
  ],
  dataNotice: "Public-web research prototype. Verify important claims against original sources; no LLM-generated synthesis is used.",
  api: {
    endpoint: process.env.NEXT_PUBLIC_AGENT_API ?? "/api/agent",
    mock: (process.env.NEXT_PUBLIC_MOCK ?? "true") === "true"
  }
};

export default config;
