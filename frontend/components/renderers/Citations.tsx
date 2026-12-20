import type { Citation } from "@/lib/types";

export default function Citations({ items }: { items?: Citation[] }) {
  if (!items?.length) return null;
  return (
    <div className="mt-4 space-y-2 border-l-2 border-ah-200 pl-3">
      <p className="font-mono text-[10px] tracking-widest text-ink-400">SOURCES</p>
      {items.map((c, i) => {
        const anchorId = c.doc_id ? `citation-${encodeURIComponent(c.doc_id)}` : undefined;
        return (
          <div key={c.doc_id || i} id={anchorId} className="scroll-mt-4 text-xs leading-relaxed text-ink-600">
            <span className="font-mono font-medium text-ah-700">{c.doc_id}</span>
            {c.section ? <span className="text-ink-500"> · {c.section}</span> : null}
            {c.url ? (
              <a
                href={c.url}
                target="_blank"
                rel="noopener noreferrer"
                className="ml-2 text-ah-600 underline hover:text-ah-700"
              >
                source
              </a>
            ) : null}
            {c.snippet ? <span className="block text-ink-400 italic">{c.snippet}</span> : null}
          </div>
        );
      })}
    </div>
  );
}
