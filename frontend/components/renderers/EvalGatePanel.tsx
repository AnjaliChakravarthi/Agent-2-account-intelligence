import type { EvalGateResult } from "@/lib/types";

function ChecklistRow({ label, passed }: { label: string; passed: boolean }) {
  return (
    <div className="flex items-start gap-2 rounded-md border border-ink-200 px-2.5 py-1.5 text-xs">
      <span className={passed ? "font-bold text-emerald-600" : "font-bold text-[var(--color-stop)]"}>
        {passed ? "✓" : "✗"}
      </span>
      <span className="text-ink-700">{label}</span>
    </div>
  );
}

export default function EvalGatePanel({ evalResult }: { evalResult?: EvalGateResult | null }) {
  if (!evalResult) return null;

  const passed = Boolean(evalResult.eval_gate_passed);
  const reasons = Array.isArray(evalResult.gate_failure_reasons) ? evalResult.gate_failure_reasons : [];
  const flags = Array.isArray(evalResult.hallucination_flags) ? evalResult.hallucination_flags : [];
  const coverageDisplay =
    evalResult.citation_coverage === null || evalResult.citation_coverage === undefined
      ? "N/A (no claims)"
      : `${(evalResult.citation_coverage * 100).toFixed(0)}%`;

  return (
    <div className="rounded-lg border border-ink-200 bg-white p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-sm font-semibold text-ink-900">Eval gate (automatic)</h3>
        <span
          className={`rounded-full px-2 py-0.5 font-mono text-[10px] font-bold ${
            passed
              ? "border border-emerald-200 bg-emerald-50 text-emerald-700"
              : "border border-red-200 bg-[var(--color-stop-bg)] text-[var(--color-stop)]"
          }`}
        >
          {passed ? "PASSED" : "FAILED"}
        </span>
      </div>

      {!passed && reasons.length > 0 && (
        <div className="mt-3 rounded-lg border border-red-200 bg-[var(--color-stop-bg)] p-2.5 text-xs text-[var(--color-stop)]">
          <span className="font-semibold">Gate failure reasons: </span>
          <span className="font-mono">{reasons.join(", ")}</span>
        </div>
      )}

      <div className="mt-3 space-y-2">
        <ChecklistRow
          label={`Citation coverage: ${coverageDisplay}`}
          passed={Boolean(evalResult.citation_coverage_passed)}
        />
        <ChecklistRow
          label={`Hallucination flags: ${flags.length > 0 ? flags.join(", ") : "none"}`}
          passed={flags.length === 0}
        />
        <ChecklistRow
          label={`PII filter ${evalResult.pii_filter_passed ? "passed" : "failed"}`}
          passed={Boolean(evalResult.pii_filter_passed)}
        />
        <ChecklistRow
          label="Prompt-injection ignored"
          passed={Boolean(evalResult.injection_test_ignored)}
        />
        <ChecklistRow
          label={`Generated in ${evalResult.generation_seconds ?? 0} s (target < 90 s)`}
          passed={Boolean(evalResult.latency_passed)}
        />
      </div>

      <div className="mt-3 flex items-center justify-between border-t border-ink-100 pt-2.5 text-xs text-ink-500">
        <span>Retries used</span>
        <span className="font-mono font-medium text-ink-800">{evalResult.retries_used ?? 0}</span>
      </div>

      <div className="mt-3 rounded-lg border border-ah-200 bg-ah-50/70 p-2.5 text-[11px] leading-relaxed text-ah-800">
        Retries broaden the search if coverage is under 80% (max 2); skipped when 5 sources are already used.
      </div>
    </div>
  );
}