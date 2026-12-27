import type { AccountReport, Citation, ReportClaim, ReportSection } from "@/lib/types";

interface Props {
  report?: AccountReport | null;
  citations?: Citation[];
  isMock?: boolean;
}

function normalizeCitationIds(rawIds: unknown): string[] {
  if (Array.isArray(rawIds)) return rawIds.filter((id): id is string => typeof id === "string" && id.length > 0);
  if (typeof rawIds === "string" && rawIds.trim()) return rawIds.trim().split(/\s+/);
  return [];
}

export function confidenceBarColor(conf: number, status?: string): string {
  if (status === "placeholder" || conf <= 0) return "bg-ink-300";
  if (conf >= 0.6) return "bg-emerald-600";
  if (conf >= 0.4) return "bg-amber-500";
  return "bg-red-500";
}

function SectionStatusBadge({ section }: { section: ReportSection }) {
  if (section.status === "placeholder") {
    return (
      <span className="rounded-full border border-ink-200 bg-ink-50 px-2 py-0.5 font-mono text-[10px] text-ink-600">
        Placeholder (from Agent 3)
      </span>
    );
  }
  if (section.status === "not_found") {
    return (
      <span className="rounded-full border border-ink-200 bg-ink-50 px-2 py-0.5 font-mono text-[10px] text-ink-500">
        Not found in public sources
      </span>
    );
  }
  if (section.status === "found" && section.id === "engagement_strategy") {
    return (
      <span className="rounded-full border border-amber-200 bg-[var(--color-warn-bg)] px-2 py-0.5 font-mono text-[10px] text-[var(--color-warn)]">
        Derived (inferred) · not counted
      </span>
    );
  }
  return null;
}

function ClaimSegment({ claim, citationSet }: { claim: ReportClaim; citationSet: Set<string> }) {
  const isInferred = claim.provenance === "inferred";
  const cids = normalizeCitationIds(claim.citation_ids);
  const validCids = cids.filter((cid) => citationSet.has(cid));

  return (
    <span className="mr-1.5 inline">
      <span
        className={
          isInferred
            ? "rounded bg-amber-100/80 px-1 py-0.5 text-amber-900"
            : "text-ink-700"
        }
      >
        {isInferred && <span className="font-semibold">Inferred: </span>}
        {claim.text}
      </span>{" "}
      {validCids.length > 0 ? (
        validCids.map((cid) => (
          <a
            key={cid}
            href={`#citation-${encodeURIComponent(cid)}`}
            className="mr-1 inline-block rounded-full border border-ah-200 bg-ah-50 px-2 py-0.2 font-mono text-[10px] text-ah-700 align-baseline hover:border-ah-400 hover:bg-ah-100"
          >
            {cid}
          </a>
        ))
      ) : (
        <span className="mr-1 inline-block rounded border border-amber-300 bg-[var(--color-warn-bg)] px-1.5 py-0.2 font-mono text-[10px] text-[var(--color-warn)] align-baseline">
          no source
        </span>
      )}
    </span>
  );
}

export default function AccountReportView({ report, citations, isMock = false }: Props) {
  if (!report || !Array.isArray(report.sections)) {
    return null;
  }

  const citationSet = new Set((citations ?? []).map((c) => c.doc_id).filter(Boolean));
  const overallPct = Math.round((report.overall_confidence ?? 0) * 100);

  return (
    <div className="rounded-lg border border-ink-200 border-l-4 border-l-ah-600 bg-white p-4 space-y-4">
      <div className="border-b border-ink-100 pb-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-base font-semibold text-ink-900">Company Intelligence Report</h2>
            <span className="rounded-full border border-ah-200 bg-ah-50 px-2.5 py-0.5 text-[11px] font-medium text-ah-700">
              A2 Account Intelligence
            </span>
          </div>
          {isMock && (
            <span className="rounded-full border border-amber-300 bg-[var(--color-warn-bg)] px-2.5 py-0.5 font-mono text-[10px] font-semibold text-[var(--color-warn)]">
              MOCK DATA
            </span>
          )}
        </div>

        <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-xs text-ink-600">
          <span className="font-medium text-ink-900">{report.company_name || "Unknown company"}</span>
          <div className="flex flex-wrap items-center gap-3 font-mono text-[11px] text-ink-500">
            <span>Confidence: {(report.overall_confidence ?? 0).toFixed(2)} ({overallPct}%)</span>
            <span>Evidence: {report.sections_with_evidence ?? 0} / 8</span>
          </div>
        </div>
        <p className="mt-1 text-[11px] text-ink-400">
          Heuristic score; Section 8 is derived and not counted in overall confidence.
        </p>

        {report.ambiguous_name_guard && (
          <p className="mt-2.5 rounded-lg border border-amber-200 bg-[var(--color-warn-bg)] px-3 py-2 text-xs text-[var(--color-warn)]">
            Ambiguous company name guard active: overall confidence is capped at 0.50 and human review is required.
          </p>
        )}
      </div>

      <div className="divide-y divide-ink-100">
        {report.sections.map((section) => {
          const conf = typeof section.confidence === "number" ? section.confidence : 0;
          const pct = Math.max(0, Math.min(100, Math.round(conf * 100)));
          const claims = Array.isArray(section.claims) ? section.claims : [];
          const barColor = confidenceBarColor(conf, section.status);

          return (
            <div key={section.id || section.number} className="py-3 first:pt-0 last:pb-0">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2">
                  <h3 className="text-sm font-semibold text-ink-900">
                    {section.number}. {section.title}
                  </h3>
                  <SectionStatusBadge section={section} />
                </div>
                <div className="flex items-center gap-2">
                  <div className="h-1.5 w-16 overflow-hidden rounded-full bg-ink-100">
                    <div className={`h-full rounded-full ${barColor}`} style={{ width: `${pct}%` }} />
                  </div>
                  <span className="font-mono text-xs font-bold text-ink-700">{conf.toFixed(2)}</span>
                </div>
              </div>

              {section.status === "placeholder" ? (
                <p className="mt-2 rounded-lg border border-dashed border-ink-200 bg-ink-50/50 p-2.5 text-xs text-ink-500">
                  {section.summary || "Placeholder: recommended solutions are provided by Agent 3."}
                </p>
              ) : section.status === "not_found" || claims.length === 0 ? (
                <p className="mt-2 text-xs italic text-ink-400">
                  {section.summary || "Not found in public sources"}
                </p>
              ) : (
                <p className="mt-2 text-xs leading-relaxed text-ink-700">
                  {claims.map((claim, idx) => (
                    <ClaimSegment key={idx} claim={claim} citationSet={citationSet} />
                  ))}
                </p>
              )}
            </div>
          );
        })}
      </div>

      <div className="rounded-lg border border-ah-200 bg-ah-50/70 p-3 text-xs leading-relaxed text-ah-900">
        <span className="font-semibold">A2 Account Intelligence is used here:</span> builds all 8 sections from public web pages with rule-based extraction (no LLM). Every factual sentence carries a citation; unsupported statements are dropped or labelled Inferred. Section 6 is a placeholder from Agent 3.
      </div>
    </div>
  );
}