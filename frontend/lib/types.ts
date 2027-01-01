/* Contract types — mirror the Pydantic models on the FastAPI side.
   Charter fields 9 & 10 become these. Keep them in sync with the backend. */

export type Archetype =
  | "Extractor" | "Validator" | "Advisor" | "Sentinel" | "Copilot" | "Orchestrator";
export type Autonomy = "Suggest" | "Approve-to-Act";
export type Risk = "Low" | "Medium" | "High";
export type Renderer = "answer" | "citations" | "confidence" | "table" | "json";

export interface AgentConfig {
  name: string;
  catalogueRef: string;
  archetype: Archetype;
  tagline: string;
  autonomy: Autonomy;
  risk: Risk;
  surface: "chat" | "dashboard";
  suggestedPrompts: string[];
  escalation: { label: string; note: string };
  renderers: Renderer[];
  api: { endpoint: string; mock: boolean };
  dataNotice: string;
}

export interface Citation { doc_id: string; section?: string; snippet?: string; url?: string; }

export type ReportSectionStatus = "found" | "not_found" | "placeholder";
export type ClaimProvenance = "sourced" | "inferred";

export interface ReportClaim {
  text: string;
  provenance: ClaimProvenance;
  citation_ids: string[];
}

export interface ReportSection {
  id: string;
  number: number;
  title: string;
  status: ReportSectionStatus;
  summary: string;
  claims: ReportClaim[];
  confidence: number;
  contactability?: string;
}

export interface AccountReport {
  company_name: string;
  sections: ReportSection[];
  overall_confidence: number;
  sections_with_evidence: number;
  needs_human: boolean;
  ambiguous_name_guard?: boolean;
  sourced_count?: number;
  inferred_count?: number;
  not_found_sections?: string[];
}

export interface EvalGateResult {
  citation_coverage: number | null;
  hallucination_flags: string[];
  pii_filter_passed: boolean;
  injection_test_ignored: boolean;
  generation_seconds: number;
  citation_coverage_passed: boolean;
  latency_passed: boolean;
  eval_gate_passed: boolean;
  gate_failure_reasons: string[];
  retries_used: number;
}

export type EmailStatus = "Verified" | "Risky" | "Invalid" | "Unknown";

export interface ContactItem {
  name: string | null;
  title: string | null;
  seniority: string | null;
  email: string | null;
  email_status: EmailStatus;
  status_reason?: string | null;
  citation_ids?: string[];
  source_urls?: string[];
}

export interface CompanyEmailItem {
  email: string;
  email_status: EmailStatus;
  status_reason?: string | null;
  citation_ids?: string[];
  source_urls?: string[];
}

export interface ContactsSummary {
  Verified: number;
  Risky: number;
  Invalid: number;
  Unknown: number;
}

export interface AgentRawPayload {
  report?: AccountReport;
  eval?: EvalGateResult;
  contacts?: ContactItem[];
  company_emails?: CompanyEmailItem[];
  contacts_summary?: ContactsSummary;
  [key: string]: unknown;
}

/** The standard agent response envelope. Every programme agent returns this. */
export interface AgentResponse {
  answer_text: string;
  citations?: Citation[];
  confidence?: number;
  needs_human?: boolean;
  suggested_next_action?: string;
  unresolved_reason?: string;
  table?: { columns: string[]; rows: (string | number)[][] };
  trace_id?: string;
  raw?: AgentRawPayload | unknown;
}

export interface Turn { id: string; role: "user" | "agent"; text?: string; response?: AgentResponse; }
