export default function TrackBSection() {
  return (
    <section id="sec-track-b" className="scroll-mt-16 rounded-xl border border-ink-200 bg-white p-5 lg:scroll-mt-6">
      <p className="font-mono text-[10px] tracking-widest text-ink-400">03 · TRACK B · CONTACTS</p>
      <h2 className="mt-1 text-base font-semibold text-ink-900">Contacts &amp; Verification</h2>
      <p className="mt-1 text-xs text-ink-600">Track B has not run for this search yet.</p>
      <p className="mt-2 text-[11px] text-ink-500">
        Planned email status values: <span className="font-mono">Verified</span>,{" "}
        <span className="font-mono">Risky</span>, <span className="font-mono">Invalid</span>,{" "}
        <span className="font-mono">Unknown</span>.
      </p>

      <div className="mt-4 space-y-4">
        <div>
          <p className="mb-1.5 font-mono text-[10px] tracking-widest text-ink-400">CONTACTS</p>
          <div className="overflow-x-auto rounded-lg border border-ink-200">
            <table className="w-full border-collapse text-left text-xs">
              <thead className="bg-ink-50 text-ink-500">
                <tr className="border-b border-ink-200">
                  <th className="px-3 py-2 font-medium">Name</th>
                  <th className="px-3 py-2 font-medium">Title</th>
                  <th className="px-3 py-2 font-medium">Seniority</th>
                  <th className="px-3 py-2 font-medium">Email</th>
                  <th className="px-3 py-2 font-medium">Email status</th>
                  <th className="px-3 py-2 font-medium">Evidence</th>
                </tr>
              </thead>
              <tbody>
                <tr>
                  <td colSpan={6} className="px-3 py-4 text-center text-xs text-ink-400">
                    Track B has not run for this search yet.
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>

        <div>
          <p className="mb-1.5 font-mono text-[10px] tracking-widest text-ink-400">EXCLUDED CONTACTS</p>
          <div className="overflow-x-auto rounded-lg border border-ink-200">
            <table className="w-full border-collapse text-left text-xs">
              <thead className="bg-ink-50 text-ink-500">
                <tr className="border-b border-ink-200">
                  <th className="px-3 py-2 font-medium">Role</th>
                  <th className="px-3 py-2 font-medium">Reason</th>
                </tr>
              </thead>
              <tbody>
                <tr>
                  <td colSpan={2} className="px-3 py-4 text-center text-xs text-ink-400">
                    Track B has not run for this search yet.
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </section>
  );
}
