function maskEmailString(value: string): string {
  return value.replace(
    /([A-Za-z0-9._%+-])([A-Za-z0-9._%+-]*)@([A-Za-z0-9.-]+\.[A-Za-z]{2,})/g,
    (_, first: string, _rest: string, domain: string) => `${first}***@${domain}`,
  );
}

function maskEmailsInValue(val: unknown): unknown {
  if (typeof val === "string") return maskEmailString(val);
  if (Array.isArray(val)) return val.map(maskEmailsInValue);
  if (val && typeof val === "object") {
    const out: Record<string, unknown> = {};
    for (const [k, v] of Object.entries(val as Record<string, unknown>)) {
      out[k] = maskEmailsInValue(v);
    }
    return out;
  }
  return val;
}

export default function RawJson({ data }: { data?: unknown }) {
  if (data === undefined) return null;
  const masked = maskEmailsInValue(data);
  return (
    <details className="mt-3">
      <summary className="cursor-pointer font-mono text-[10px] tracking-widest text-ink-400 hover:text-ah-600">
        RAW OUTPUT
      </summary>
      <pre className="mt-2 overflow-x-auto rounded-lg bg-ink-900 p-3 font-mono text-[11px] leading-relaxed text-ink-100">
        {JSON.stringify(masked, null, 2)}
      </pre>
    </details>
  );
}
