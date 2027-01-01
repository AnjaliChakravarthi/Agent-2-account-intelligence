"use client";

import { useEffect, useState } from "react";
import type {
  AgentRawPayload,
  AgentResponse,
  CompanyEmailItem,
  ContactItem,
  ContactsSummary,
  EmailStatus,
} from "@/lib/types";

interface Props {
  result: AgentResponse | null;
  busy: boolean;
  error: string | null;
}

const STATUS_KEYS: EmailStatus[] = ["Verified", "Risky", "Invalid", "Unknown"];

const STATUS_BADGE: Record<EmailStatus, string> = {
  Verified: "border-emerald-200 bg-emerald-50 text-emerald-700",
  Risky: "border-amber-200 bg-amber-50 text-amber-800",
  Invalid: "border-red-200 bg-red-50 text-red-700",
  Unknown: "border-ink-200 bg-ink-50 text-ink-600",
};

function maskEmail(email: string): string {
  const atIdx = email.indexOf("@");
  if (atIdx <= 0) return "***";
  const first = email[0];
  const domain = email.slice(atIdx + 1);
  return `${first}***@${domain}`;
}

function safeHttpUrls(urls?: string[]): string[] {
  if (!Array.isArray(urls)) return [];
  return urls.filter((u) => {
    try {
      const parsed = new URL(u);
      return parsed.protocol === "http:" || parsed.protocol === "https:";
    } catch {
      return false;
    }
  });
}

function EvidenceLinks({ urls }: { urls?: string[] }) {
  const valid = safeHttpUrls(urls);
  if (valid.length === 0) return <span className="text-ink-400">—</span>;
  return (
    <div className="flex flex-wrap gap-1.5">
      {valid.map((url, idx) => (
        <a
          key={`${url}-${idx}`}
          href={url}
          target="_blank"
          rel="noopener noreferrer"
          className="font-mono text-[11px] text-ah-600 underline hover:text-ah-700"
        >
          [{idx + 1}]
        </a>
      ))}
    </div>
  );
}

export default function TrackBSection({ result, busy, error }: Props) {
  const [revealed, setRevealed] = useState<Record<string, boolean>>({});

  useEffect(() => {
    setRevealed({});
  }, [result, busy]);

  function toggleReveal(key: string) {
    setRevealed((prev) => ({ ...prev, [key]: !prev[key] }));
  }

  const raw = (result?.raw && typeof result.raw === "object" ? result.raw : null) as AgentRawPayload | null;
  const hasContactData = raw?.contacts !== undefined && raw?.contacts_summary !== undefined;
  const contacts: ContactItem[] = Array.isArray(raw?.contacts) ? raw.contacts : [];
  const companyEmails: CompanyEmailItem[] = Array.isArray(raw?.company_emails) ? raw.company_emails : [];
  const summary: ContactsSummary | undefined = raw?.contacts_summary;

  return (
    <section id="sec-track-b" className="scroll-mt-16 rounded-xl border border-ink-200 bg-white p-5 lg:scroll-mt-6">
      <p className="font-mono text-[10px] tracking-widest text-ink-400">03 · TRACK B · CONTACTS</p>
      <h2 className="mt-1 text-base font-semibold text-ink-900">Contacts &amp; Verification</h2>

      {busy ? (
        <p className="mt-3 text-xs text-ink-400">Running…</p>
      ) : error ? (
        <p className="mt-3 rounded-lg border border-red-200 bg-[var(--color-stop-bg)] p-3 text-xs text-[var(--color-stop)]">
          {error}
        </p>
      ) : !result ? (
        <p className="mt-3 text-xs text-ink-500">Track B has not run for this search yet.</p>
      ) : !hasContactData ? (
        <p className="mt-3 text-xs text-ink-500">Contact data not available for this response</p>
      ) : (
        <div className="mt-4 space-y-5">
          <div>
            <p className="mb-2 font-mono text-[10px] tracking-widest text-ink-400">
              EMAIL VERIFICATION SUMMARY (CONTACTS + COMPANY EMAILS)
            </p>
            <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
              {STATUS_KEYS.map((status) => (
                <div key={status} className="rounded-lg border border-ink-200 bg-ink-50 px-3 py-2">
                  <p className="font-mono text-[10px] text-ink-500">{status.toUpperCase()}</p>
                  <p className="mt-0.5 text-base font-semibold text-ink-900">{summary?.[status] ?? 0}</p>
                </div>
              ))}
            </div>
          </div>

          <div>
            <p className="mb-1.5 font-mono text-[10px] tracking-widest text-ink-400">DECISION MAKERS</p>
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
                  {contacts.length === 0 ? (
                    <tr>
                      <td colSpan={6} className="px-3 py-4 text-center text-xs text-ink-400">
                        No decision makers found.
                      </td>
                    </tr>
                  ) : (
                    contacts.map((c, idx) => {
                      const rowKey = `contact-${idx}`;
                      const isRevealed = Boolean(revealed[rowKey]);
                      const badge = STATUS_BADGE[c.email_status] ?? STATUS_BADGE.Unknown;
                      return (
                        <tr key={rowKey} className="border-b border-ink-100 last:border-b-0">
                          <td className="px-3 py-2 font-medium text-ink-900">{c.name || "—"}</td>
                          <td className="px-3 py-2 text-ink-700">{c.title || "—"}</td>
                          <td className="px-3 py-2 text-ink-600">{c.seniority || "—"}</td>
                          <td className="px-3 py-2 font-mono text-[11px] text-ink-800">
                            {c.email ? (
                              <div className="flex items-center gap-2">
                                <span>{isRevealed ? c.email : maskEmail(c.email)}</span>
                                <button
                                  type="button"
                                  onClick={() => toggleReveal(rowKey)}
                                  className="rounded border border-ink-200 bg-ink-50 px-1.5 py-0.5 font-sans text-[10px] text-ink-600 hover:border-ah-400 hover:text-ah-700"
                                >
                                  {isRevealed ? "Hide" : "Reveal"}
                                </button>
                              </div>
                            ) : (
                              <span className="font-sans text-ink-400">Not found</span>
                            )}
                          </td>
                          <td className="px-3 py-2">
                            <span className={`inline-block rounded-full border px-2 py-0.5 font-mono text-[10px] ${badge}`}>
                              {c.email_status}
                            </span>
                          </td>
                          <td className="px-3 py-2">
                            <EvidenceLinks urls={c.source_urls} />
                          </td>
                        </tr>
                      );
                    })
                  )}
                </tbody>
              </table>
            </div>
          </div>

          <div>
            <p className="mb-1.5 font-mono text-[10px] tracking-widest text-ink-400">COMPANY EMAILS</p>
            <div className="overflow-x-auto rounded-lg border border-ink-200">
              <table className="w-full border-collapse text-left text-xs">
                <thead className="bg-ink-50 text-ink-500">
                  <tr className="border-b border-ink-200">
                    <th className="px-3 py-2 font-medium">Email</th>
                    <th className="px-3 py-2 font-medium">Email status</th>
                    <th className="px-3 py-2 font-medium">Reason</th>
                    <th className="px-3 py-2 font-medium">Evidence</th>
                  </tr>
                </thead>
                <tbody>
                  {companyEmails.length === 0 ? (
                    <tr>
                      <td colSpan={4} className="px-3 py-4 text-center text-xs text-ink-400">
                        No company emails found
                      </td>
                    </tr>
                  ) : (
                    companyEmails.map((ce, idx) => {
                      const rowKey = `company-${idx}`;
                      const isRevealed = Boolean(revealed[rowKey]);
                      const badge = STATUS_BADGE[ce.email_status] ?? STATUS_BADGE.Unknown;
                      return (
                        <tr key={rowKey} className="border-b border-ink-100 last:border-b-0">
                          <td className="px-3 py-2 font-mono text-[11px] text-ink-800">
                            <div className="flex items-center gap-2">
                              <span>{isRevealed ? ce.email : maskEmail(ce.email)}</span>
                              <button
                                type="button"
                                onClick={() => toggleReveal(rowKey)}
                                className="rounded border border-ink-200 bg-ink-50 px-1.5 py-0.5 font-sans text-[10px] text-ink-600 hover:border-ah-400 hover:text-ah-700"
                              >
                                {isRevealed ? "Hide" : "Reveal"}
                              </button>
                            </div>
                          </td>
                          <td className="px-3 py-2">
                            <span className={`inline-block rounded-full border px-2 py-0.5 font-mono text-[10px] ${badge}`}>
                              {ce.email_status}
                            </span>
                          </td>
                          <td className="px-3 py-2 text-ink-600">{ce.status_reason || "—"}</td>
                          <td className="px-3 py-2">
                            <EvidenceLinks urls={ce.source_urls} />
                          </td>
                        </tr>
                      );
                    })
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
