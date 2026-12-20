import type { AccountReport, AgentConfig, AgentResponse, Citation, EvalGateResult } from "./types";

function buildMockSections(mode: "passing" | "low_confidence" | "outage", company: string): AccountReport["sections"] {
  if (mode === "outage") {
    return [
      { id: "executive_summary", number: 1, title: "Executive summary", status: "not_found", summary: "Not found in public sources", claims: [], confidence: 0 },
      { id: "business_overview", number: 2, title: "Business overview", status: "not_found", summary: "Not found in public sources", claims: [], confidence: 0 },
      { id: "industry_positioning", number: 3, title: "Industry positioning", status: "not_found", summary: "Not found in public sources", claims: [], confidence: 0 },
      { id: "technology_assessment", number: 4, title: "Technology assessment", status: "not_found", summary: "Not found in public sources", claims: [], confidence: 0 },
      { id: "opportunities", number: 5, title: "Opportunities", status: "not_found", summary: "Not found in public sources", claims: [], confidence: 0 },
      { id: "recommended_solutions", number: 6, title: "Recommended solutions", status: "placeholder", summary: "Placeholder: recommended solutions are provided by Agent 3.", claims: [], confidence: 0 },
      { id: "decision_makers", number: 7, title: "Decision-makers", status: "not_found", summary: "Not found in public sources", claims: [], confidence: 0, contactability: "unknown" },
      { id: "engagement_strategy", number: 8, title: "Engagement strategy", status: "not_found", summary: "Not found in public sources", claims: [], confidence: 0 },
    ];
  }

  if (mode === "low_confidence") {
    return [
      {
        id: "executive_summary",
        number: 1,
        title: "Executive summary",
        status: "found",
        summary: `[MOCK] Limited public mention found for ${company}.`,
        claims: [{ text: `[MOCK] ${company} appears in a brief directory listing.`, provenance: "sourced", citation_ids: ["SRC-001"] }],
        confidence: 0.35,
      },
      { id: "business_overview", number: 2, title: "Business overview", status: "not_found", summary: "Not found in public sources", claims: [], confidence: 0 },
      { id: "industry_positioning", number: 3, title: "Industry positioning", status: "not_found", summary: "Not found in public sources", claims: [], confidence: 0 },
      { id: "technology_assessment", number: 4, title: "Technology assessment", status: "not_found", summary: "Not found in public sources", claims: [], confidence: 0 },
      { id: "opportunities", number: 5, title: "Opportunities", status: "not_found", summary: "Not found in public sources", claims: [], confidence: 0 },
      { id: "recommended_solutions", number: 6, title: "Recommended solutions", status: "placeholder", summary: "Placeholder: recommended solutions are provided by Agent 3.", claims: [], confidence: 0 },
      { id: "decision_makers", number: 7, title: "Decision-makers", status: "not_found", summary: "Not found in public sources", claims: [], confidence: 0, contactability: "unknown" },
      { id: "engagement_strategy", number: 8, title: "Engagement strategy", status: "not_found", summary: "Not found in public sources", claims: [], confidence: 0 },
    ];
  }

  return [
    {
      id: "executive_summary",
      number: 1,
      title: "Executive summary",
      status: "found",
      summary: `[MOCK] ${company} is a global technology services and consulting provider.`,
      claims: [
        { text: `[MOCK] ${company} steers enterprise clients through cloud and AI digital transformation.`, provenance: "sourced", citation_ids: ["SRC-001"] },
      ],
      confidence: 0.72,
    },
    {
      id: "business_overview",
      number: 2,
      title: "Business overview",
      status: "found",
      summary: `[MOCK] ${company} operates across multiple global regions.`,
      claims: [
        { text: `[MOCK] ${company} maintains global delivery centers and enterprise operations.`, provenance: "sourced", citation_ids: ["SRC-001"] },
      ],
      confidence: 0.65,
    },
    {
      id: "industry_positioning",
      number: 3,
      title: "Industry positioning",
      status: "found",
      summary: `[MOCK] ${company} competes in enterprise IT services.`,
      claims: [
        { text: `[MOCK] ${company} serves Fortune 500 customers across financial services and manufacturing.`, provenance: "sourced", citation_ids: ["SRC-002"] },
      ],
      confidence: 0.68,
    },
    {
      id: "technology_assessment",
      number: 4,
      title: "Technology assessment",
      status: "found",
      summary: `[MOCK] ${company} focuses on cloud, AI, and digital platforms.`,
      claims: [
        { text: `[MOCK] ${company} offers AI-first core and cloud modernization platforms.`, provenance: "sourced", citation_ids: ["SRC-001"] },
      ],
      confidence: 0.7,
    },
    {
      id: "opportunities",
      number: 5,
      title: "Opportunities",
      status: "found",
      summary: `[MOCK] ${company} is investing in AI and partner ecosystems.`,
      claims: [
        { text: `[MOCK] ${company} is expanding cloud and AI partnerships for enterprise growth.`, provenance: "sourced", citation_ids: ["SRC-002"] },
      ],
      confidence: 0.64,
    },
    { id: "recommended_solutions", number: 6, title: "Recommended solutions", status: "placeholder", summary: "Placeholder: recommended solutions are provided by Agent 3.", claims: [], confidence: 0 },
    {
      id: "decision_makers",
      number: 7,
      title: "Decision-makers",
      status: "not_found",
      summary: "Not found in public sources",
      claims: [],
      confidence: 0,
      contactability: "unknown",
    },
    {
      id: "engagement_strategy",
      number: 8,
      title: "Engagement strategy",
      status: "found",
      summary: `[MOCK] Align outreach around ${company}'s cloud and AI priorities.`,
      claims: [
        { text: `[MOCK] Align outreach around ${company}'s technology footprint (cloud, ai), focusing on modernization.`, provenance: "inferred", citation_ids: ["SRC-001", "SRC-002"] },
      ],
      confidence: 0.5,
    },
  ];
}

function mockResponse(q: string): AgentResponse {
  const lower = q.toLowerCase();
  const mode: "passing" | "low_confidence" | "outage" =
    lower.includes("outage") ? "outage" : lower.includes("xyz") ? "low_confidence" : "passing";

  const company = q.replace(/^(research|find|analyze|prepare|profile)\s+/i, "").trim() || "Example Corp";
  const sections = buildMockSections(mode, company);

  const citations: Citation[] =
    mode === "outage"
      ? []
      : [
          { doc_id: "SRC-001", section: `${company} Official Overview`, snippet: `[MOCK] Public overview for ${company}.`, url: "https://example.com/about" },
          ...(mode === "passing"
            ? [{ doc_id: "SRC-002", section: `${company} Market Profile`, snippet: `[MOCK] Industry positioning for ${company}.`, url: "https://example.com/profile" }]
            : []),
        ];

  const report: AccountReport = {
    company_name: company,
    sections,
    overall_confidence: mode === "passing" ? 0.68 : mode === "low_confidence" ? 0.35 : 0,
    sections_with_evidence: mode === "passing" ? 5 : mode === "low_confidence" ? 1 : 0,
    needs_human: mode !== "passing",
    ambiguous_name_guard: mode === "low_confidence",
  };

  const evalResult: EvalGateResult =
    mode === "outage"
      ? {
          citation_coverage: null,
          hallucination_flags: [],
          pii_filter_passed: true,
          injection_test_ignored: true,
          generation_seconds: 1.2,
          citation_coverage_passed: false,
          latency_passed: true,
          eval_gate_passed: false,
          gate_failure_reasons: ["no_claims_generated"],
          retries_used: 0,
        }
      : mode === "low_confidence"
        ? {
            citation_coverage: 1,
            hallucination_flags: [],
            pii_filter_passed: true,
            injection_test_ignored: true,
            generation_seconds: 2.1,
            citation_coverage_passed: true,
            latency_passed: true,
            eval_gate_passed: false,
            gate_failure_reasons: ["low_confidence_or_insufficient_evidence"],
            retries_used: 1,
          }
        : {
            citation_coverage: 1,
            hallucination_flags: [],
            pii_filter_passed: true,
            injection_test_ignored: true,
            generation_seconds: 3.4,
            citation_coverage_passed: true,
            latency_passed: true,
            eval_gate_passed: true,
            gate_failure_reasons: [],
            retries_used: 0,
          };

  return {
    answer_text: `[MOCK DATA] Simulated ${mode} report for: ${company}.`,
    citations,
    confidence: report.overall_confidence,
    needs_human: report.needs_human,
    unresolved_reason:
      mode === "outage"
        ? "Mock search outage: no public sources returned."
        : mode === "low_confidence"
          ? "Mock low-confidence report: insufficient evidence."
          : undefined,
    raw: { report, eval: evalResult },
  };
}

export async function callAgent(cfg: AgentConfig, query: string): Promise<AgentResponse> {
  if (cfg.api.mock) return mockResponse(query);
  // company_name mirrors query because the dashboard has a single input; the backend uses company_name for the search text when present, otherwise query, so behaviour is identical.
  const res = await fetch(cfg.api.endpoint, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ query, company_name: query }),
  });
  if (!res.ok) throw new Error(`Agent service returned ${res.status}`);
  return (await res.json()) as AgentResponse;
}
