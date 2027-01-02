export default function OverviewSection() {
  return (
    <section id="sec-overview" className="scroll-mt-16 rounded-xl border border-ink-200 bg-white p-5 lg:scroll-mt-6">
      <p className="font-mono text-[10px] tracking-widest text-ink-400">01 · OVERVIEW</p>
      <h2 className="mt-1 text-base font-semibold text-ink-900">Account Intelligence Agent</h2>
      <p className="mt-1 text-xs leading-relaxed text-ink-600">
        Researches a target company from public web sources using an extractive, deterministic pipeline (no LLM, no
        outreach) and produces a structured 8-section account report with per-claim citations and an automatic eval gate.
      </p>

      <div className="mt-4 grid grid-cols-1 gap-4 md:grid-cols-2">
        <div className="rounded-lg border border-ink-100 bg-ink-50 p-3.5">
          <p className="font-mono text-[10px] tracking-widest text-ink-500">PIPELINE</p>
          <ol className="mt-2 space-y-1 text-xs text-ink-700">
            <li>1. Guard (input validation &amp; name-ambiguity check)</li>
            <li>2. SearXNG search (public web results)</li>
            <li>3. Fetch (extract non-boilerplate text)</li>
            <li>4. Extractive report (8 sections, per-claim citations)</li>
            <li>5. Eval gate (coverage, latency, PII &amp; hallucination checks)</li>
          </ol>
        </div>

        <div className="rounded-lg border border-ink-100 bg-ink-50 p-3.5">
          <p className="font-mono text-[10px] tracking-widest text-ink-500">CONFIDENCE &amp; EVAL RULES</p>
          <ul className="mt-2 space-y-1 text-xs text-ink-700">
            <li>
              <span className="font-mono text-[11px]">
                confidence = company_match * (0.35*domain_score + 0.40*section_term_score + 0.25*length_score)
              </span>
            </li>
            <li>
              <span className="font-mono text-[11px]">domain_score = min(distinct_domains / 3, 1)</span> ·{" "}
              <span className="font-mono text-[11px]">length_score = min(non_boilerplate_chars / 600, 1)</span>
            </li>
            <li>Caps: 1 distinct domain caps at 0.60; all-inferred caps at 0.50; ambiguity guard caps overall confidence at 0.50.</li>
            <li>
              <span className="font-mono text-[11px]">needs_human</span>: overall &lt; 0.50, or sections_with_evidence &lt; 3, or the name-ambiguity guard applies.
            </li>
            <li>Eval gate: citation coverage threshold 0.80 · latency limit 90 s · retry max 2.</li>
          </ul>
        </div>
      </div>

      <div className="mt-4 overflow-x-auto">
        <table className="w-full border-collapse text-left text-xs">
          <thead>
            <tr className="border-b border-ink-200 text-ink-500">
              <th className="py-2 pr-4 font-mono text-[10px] tracking-wider">GROUP</th>
              <th className="py-2 font-mono text-[10px] tracking-wider">ITEMS</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-ink-100 text-ink-700">
            <tr>
              <td className="py-2 pr-4 align-top font-semibold text-emerald-700">Done</td>
              <td className="py-2">Track A pipeline, eval gate, report UI, Track B contacts with email status screen</td>
            </tr>
            <tr>
              <td className="py-2 pr-4 align-top font-semibold text-ah-700">Proposed</td>
              <td className="py-2">
                Crawl-time injection quarantine, number check in
                citation validation, research history and report versions
              </td>
            </tr>
            <tr>
              <td className="py-2 pr-4 align-top font-semibold text-ink-600">Known limitations</td>
              <td className="py-2">
                Public web sources only (no paywalled or authenticated data); extractive only (no LLM synthesis);
                runs are saved without emails, with no history view or report versions yet.
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
  );
}
