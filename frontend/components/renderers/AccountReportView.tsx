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
  if (section.status === "found") {
    if (section.id === "engagement_strategy") {
      return (
        <span className="rounded-full border border-amber-200 bg-[var(--color-warn-bg)] px-2 py-0.5 font-mono text-[10px] text-[var(--color-warn)]">
          Derived (inferred) · not counted
        </span>
      );
    }
    return (
      <span className="rounded-full border border-ah-200 bg-ah-50 px-2 py-0.5 font-mono text-[10px] text-ah-700">
        Found
      </span>
    );
  }
  return (
    <span className="rounded-full border border-ink-200 bg-ink-50 px-2 py-0.5 font-mono text-[10px] text-ink-500">
      {String(section.status ?? "unknown")}
    </span>
  );
}

function ClaimRow({ claim, citationSet }: { claim: ReportClaim; citationSet: Set<string> }) {
  const isInferred = claim.provenance === "inferred";
  const cids = normalizeCitationIds(claim.citation_ids);

  return (
    <li
      className={`rounded-lg border p-2.5 text-xs leading-relaxed ${
        isInferred
          ? "border-amber-200 bg-[var(--color-warn-bg)]/50 text-ink-700"
          : "border-ink-100 bg-ink-50/40 text-ink-700"
      }`}
    >
      <div className="flex flex-wrap items-center gap-1.5">
        <span
          className={`rounded px-1.5 py-0.5 font-mono text-[10px] font-medium ${
            isInferred
              ? "bg-amber-100 text-[var(--color-warn)]"
              : "bg-ah-100 text-ah-700"
          }`}
        >
          {isInferred ? "Inferred" : "Sourced"}
        </span>
        {cids.map((cid) =>
          citationSet.has(cid) ? (
            <a
              key={cid}
              href={`#citation-${encodeURIComponent(cid)}`}
              className="rounded border border-ah-200 bg-white px-1.5 py-0.5 font-mono text-[10px] text-ah-700 hover:border-ah-400 hover:bg-ah-50"
            >
              {cid}
            </a>
          ) : (
            <span
              key={cid}
              className="rounded border border-ink-200 bg-white px-1.5 py-0.5 font-mono text-[10px] text-ink-500"
            >
              {cid}
            </span>
          ),
        )}
      </div>
      <p className="mt-1.5">{claim.text}</p>
    </li>
  );
}

export default function AccountReportView({ report, citations, isMock = false }: Props) {
  if (!report || !Array.isArray(report.sections)) {
    return null;
  }

  const citationSet = new Set((citations ?? []).map((c) => c.doc_id).filter(Boolean));
  const overallPct = Math.round((report.overall_confidence ?? 0) * 100);

  return (
    <div className="space-y-4">
      <div className="rounded-lg border border-ink-200 bg-ink-50/50 p-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <p className="font-mono text-[10px] tracking-widest text-ink-400">ACCOUNT INTELLIGENCE REPORT</p>
            <h2 className="mt-1 text-base font-semibold text-ink-900">{report.company_name || "Unknown company"}</h2>
          </div>
          {isMock && (
            <span className="rounded-full border border-amber-300 bg-[var(--color-warn-bg)] px-2.5 py-0.5 font-mono text-[10px] font-semibold text-[var(--color-warn)]">
              MOCK DATA
            </span>
          )}
        </div>

        <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-3">
          <div className="rounded-lg border border-ink-200 bg-white p-2.5">
            <p className="font-mono text-[10px] text-ink-400">OVERALL CONFIDENCE</p>
            <p className="mt-1 text-sm font-semibold text-ink-900">{(report.overall_confidence ?? 0).toFixed(2)} ({overallPct}%)</p>
          </div>
          <div className="rounded-lg border border-ink-200 bg-white p-2.5">
            <p className="font-mono text-[10px] text-ink-400">SECTIONS WITH EVIDENCE</p>
            <p className="mt-1 text-sm font-semibold text-ink-900">{report.sections_with_evidence ?? 0} / 8</p>
          </div>
          <div className="rounded-lg border border-ink-200 bg-white p-2.5">
            <p className="font-mono text-[10px] text-ink-400">SCORING NOTE</p>
            <p className="mt-1 text-xs text-ink-600">Section 8 is derived and not counted in overall confidence.</p>
          </div>
        </div>

        {report.ambiguous_name_guard && (
          <p className="mt-3 rounded-lg border border-amber-200 bg-[var(--color-warn-bg)] px-3 py-2 text-xs text-[var(--color-warn)]">
            Ambiguous company name guard active: overall confidence is capped at 0.50 and human review is required.
          </p>
        )}
      </div>

      <div className="space-y-3">
        {report.sections.map((section) => {
          const conf = typeof section.confidence === "number" ? section.confidence : 0;
          const pct = Math.max(0, Math.min(100, Math.round(conf * 100)));
          const claims = Array.isArray(section.claims) ? section.claims : [];

          return (
            <div key={section.id || section.number} className="rounded-lg border border-ink-200 bg-white p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono text-xs font-semibold text-ink-400">{section.number}.</span>
                  <h3 className="text-sm font-semibold text-ink-900">{section.title}</h3>
                  <SectionStatusBadge section={section} />
                  {section.contactability && (
                    <span className="rounded-full border border-ink-200 bg-ink-50 px-2 py-0.5 font-mono text-[10px] text-ink-600">
                      Contactability: {section.contactability}
                    </span>
                  )}
                </div>
                <div className="flex items-center gap-2">
                  <div className="h-1.5 w-20 overflow-hidden rounded-full bg-ink-100">
                    <div className="h-full rounded-full bg-ah-500" style={{ width: `${pct}%` }} />
                  </div>
                  <span className="font-mono text-xs text-ink-600">{conf.toFixed(2)}</span>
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
                <ul className="mt-3 space-y-2">
                  {claims.map((claim, idx) => (
                    <ClaimRow key={idx} claim={claim} citationSet={citationSet} />
                  ))}
                </ul>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
