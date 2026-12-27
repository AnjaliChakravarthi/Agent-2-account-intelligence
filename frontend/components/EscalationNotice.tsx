import cfg from "@/agent.config";

export default function EscalationNotice({
  reason,
  heading,
  evalPassed,
}: {
  reason?: string;
  heading?: string;
  evalPassed?: boolean;
}) {
  return (
    <div className="mt-3 rounded-lg border border-amber-200 bg-[var(--color-warn-bg)] p-3">
      <p className="text-xs font-semibold text-[var(--color-warn)]">{heading ?? cfg.escalation.label}</p>
      {reason ? <p className="mt-1 text-xs text-ink-600">{reason}</p> : null}
      {evalPassed ? (
        <p className="mt-1 text-xs text-ink-600">
          Eval gate PASSED means every claim appears in its cited source. It does not measure how complete the report is.
        </p>
      ) : null}
      <p className="mt-1.5 text-xs leading-relaxed text-ink-500">{cfg.escalation.note}</p>
    </div>
  );
}
