import type { EvalGateResult } from "@/lib/types";

function CheckRow({ label, passed }: { label: string; passed: boolean }) {
  return (
    <div className="flex items-center justify-between rounded-lg border border-ink-100 bg-ink-50/40 px-3 py-2 text-xs">
      <span className="text-ink-700">{label}</span>
      <span
        className={`rounded-full px-2 py-0.5 font-mono text-[10px] font-semibold ${
          passed
            ? "bg-emerald-50 text-emerald-700 border border-emerald-200"
            : "bg-[var(--color-stop-bg)] text-[var(--color-stop)] border border-red-200"
        }`}
      >
        {passed ? "PASS" : "FAIL"}
      </span>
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
      : `${(evalResult.citation_coverage * 100).toFixed(0)}% (${evalResult.citation_coverage.toFixed(2)})`;

  return (
    <div className="mt-4 rounded-lg border border-ink-200 bg-white p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="font-mono text-[10px] tracking-widest text-ink-400">EVAL GATE</p>
        <span
          className={`rounded-full px-2.5 py-0.5 font-mono text-[10px] font-semibold ${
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

      <div className="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-2">
        <CheckRow label="Citation coverage" passed={Boolean(evalResult.citation_coverage_passed)} />
        <CheckRow label="PII filter" passed={Boolean(evalResult.pii_filter_passed)} />
        <CheckRow label="Prompt injection ignored" passed={Boolean(evalResult.injection_test_ignored)} />
        <CheckRow label="Latency" passed={Boolean(evalResult.latency_passed)} />
      </div>

      <div className="mt-3 grid grid-cols-2 gap-2 text-xs sm:grid-cols-4">
        <div className="rounded border border-ink-100 p-2">
          <p className="font-mono text-[10px] text-ink-400">COVERAGE</p>
          <p className="mt-0.5 font-mono text-ink-800">{coverageDisplay}</p>
        </div>
        <div className="rounded border border-ink-100 p-2">
          <p className="font-mono text-[10px] text-ink-400">LATENCY</p>
          <p className="mt-0.5 font-mono text-ink-800">{evalResult.generation_seconds ?? 0}s</p>
        </div>
        <div className="rounded border border-ink-100 p-2">
          <p className="font-mono text-[10px] text-ink-400">RETRIES</p>
          <p className="mt-0.5 font-mono text-ink-800">{evalResult.retries_used ?? 0}</p>
        </div>
        <div className="rounded border border-ink-100 p-2">
          <p className="font-mono text-[10px] text-ink-400">HALLUCINATION FLAGS</p>
          <p className="mt-0.5 font-mono text-ink-800">{flags.length > 0 ? flags.join(", ") : "none"}</p>
        </div>
      </div>
    </div>
  );
}
