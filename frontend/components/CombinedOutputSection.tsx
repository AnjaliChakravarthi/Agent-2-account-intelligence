import type { AgentRawPayload, AgentResponse, ReportSection } from "@/lib/types";
import { confidenceBarColor } from "./renderers/AccountReportView";

interface Props {
  result: AgentResponse | null;
  isMock: boolean;
}

function sectionText(section: ReportSection): string {
  if (section.status === "not_found" || !Array.isArray(section.claims) || section.claims.length === 0) {
    return section.summary || "Not found in public sources";
  }
  return section.claims.map((c) => c.text).join(" ");
}

export default function CombinedOutputSection({ result, isMock }: Props) {
  const raw = (result?.raw && typeof result.raw === "object" ? result.raw : null) as AgentRawPayload | null;
  const report = raw?.report ?? null;
  const evalResult = raw?.eval ?? null;

  return (
    <section id="sec-combined" className="scroll-mt-16 rounded-xl border border-ink-200 bg-white p-5 lg:scroll-mt-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <p className="font-mono text-[10px] tracking-widest text-ink-400">04 · COMBINED OUTPUT</p>
          <h2 className="mt-1 text-base font-semibold text-ink-900">Combined Output</h2>
        </div>
        {report && isMock && (
          <span className="rounded-full border border-amber-300 bg-amber-50 px-2.5 py-0.5 font-mono text-[10px] font-semibold text-amber-800">
            MOCK DATA
          </span>
        )}
      </div>

      {!result ? (
        <p className="mt-3 text-xs text-ink-500">Run a search in Track A to see the combined output.</p>
      ) : !report ? (
        <div className="mt-3 space-y-2">
          <p className="text-xs font-medium text-ink-600">Structured sections not available for this run</p>
          {result.answer_text && (
            <p className="rounded-lg border border-ink-100 bg-ink-50 p-3 text-xs leading-relaxed text-ink-700">
              {result.answer_text}
            </p>
          )}
        </div>
      ) : (
        <div className="mt-4 space-y-4">
          <div className="grid grid-cols-2 gap-3 rounded-lg border border-ink-100 bg-ink-50 p-3 text-xs sm:grid-cols-4">
            <div>
              <p className="font-mono text-[10px] text-ink-400">COMPANY</p>
              <p className="mt-0.5 font-semibold text-ink-900">{report.company_name}</p>
            </div>
            <div>
              <p className="font-mono text-[10px] text-ink-400">OVERALL CONFIDENCE</p>
              <p className="mt-0.5 font-semibold text-ink-900">{report.overall_confidence.toFixed(2)}</p>
            </div>
            <div>
              <p className="font-mono text-[10px] text-ink-400">NEEDS HUMAN</p>
              <p className="mt-0.5 font-semibold text-ink-900">{report.needs_human ? "Yes" : "No"}</p>
            </div>
            <div>
              <p className="font-mono text-[10px] text-ink-400">GATE RESULT</p>
              <p className="mt-0.5 font-semibold text-ink-900">
                {evalResult ? (evalResult.eval_gate_passed ? "PASSED" : "FAILED") : "N/A"}
              </p>
            </div>
          </div>

          <div className="space-y-3">
            {[0, 3, 4].map((idx) => {
              const sec = report.sections[idx];
              if (!sec) return null;
              const hasClaims = Array.isArray(sec.claims) && sec.claims.length > 0;
              const conf = sec.status === "not_found" || !hasClaims ? 0 : sec.confidence;
              const barColor = confidenceBarColor(conf, sec.status);
              return (
                <div key={sec.id} className="rounded-lg border border-ink-200 p-3.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h3 className="text-xs font-semibold text-ink-900">
                      Section {idx + 1}: {sec.title}
                    </h3>
                    <div className="flex items-center gap-2">
                      <span className="h-2 w-12 overflow-hidden rounded-full bg-ink-100">
                        <span className={`block h-full ${barColor}`} style={{ width: `${Math.round(conf * 100)}%` }} />
                      </span>
                      <span className="font-mono text-[10px] text-ink-500">{conf.toFixed(2)}</span>
                    </div>
                  </div>
                  <p className="mt-2 text-xs leading-relaxed text-ink-700">{sectionText(sec)}</p>
                </div>
              );
            })}

            <div className="rounded-lg border border-ink-200 bg-ink-50 p-3.5">
              <div className="flex items-center justify-between gap-2">
                <h3 className="text-xs font-semibold text-ink-700">
                  Section 6: {report.sections[5]?.title ?? "Placeholder"}
                </h3>
                <span className="rounded-full border border-ink-200 bg-white px-2 py-0.5 font-mono text-[10px] text-ink-500">
                  Placeholder (grey)
                </span>
              </div>
              <p className="mt-1.5 text-xs text-ink-500">
                {report.sections[5]?.summary || "Placeholder (from Agent 3)"}
              </p>
            </div>

            <div className="rounded-lg border border-ink-200 bg-ink-50 p-3.5">
              <h3 className="text-xs font-semibold text-ink-700">Decision-makers</h3>
              <p className="mt-1 text-xs text-ink-500">Available after Track B</p>
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
