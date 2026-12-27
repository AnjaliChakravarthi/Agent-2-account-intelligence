"use client";

import { useEffect, useState } from "react";

const NAV_ITEMS = [
  { id: "sec-overview", num: "01", label: "Overview" },
  { id: "sec-track-a", num: "02", label: "Track A · Research" },
  { id: "sec-track-b", num: "03", label: "Track B · Contacts" },
  { id: "sec-combined", num: "04", label: "Combined Output" },
] as const;

export default function SidebarNav() {
  const [activeId, setActiveId] = useState<string>("sec-overview");

  useEffect(() => {
    const elements = NAV_ITEMS.map((item) => document.getElementById(item.id)).filter(
      (el): el is HTMLElement => el !== null
    );
    if (elements.length === 0) return;

    const observer = new IntersectionObserver(
      (entries) => {
        const visible = entries
          .filter((e) => e.isIntersecting)
          .sort((a, b) => a.boundingClientRect.top - b.boundingClientRect.top);
        if (visible.length > 0) {
          setActiveId(visible[0].target.id);
        }
      },
      { rootMargin: "-15% 0px -65% 0px", threshold: 0 }
    );

    elements.forEach((el) => observer.observe(el));
    return () => observer.disconnect();
  }, []);

  return (
    <aside className="sticky top-0 z-10 -mx-5 border-b border-ink-200 bg-ink-50/95 px-5 py-2.5 backdrop-blur lg:static lg:mx-0 lg:w-56 lg:shrink-0 lg:border-b-0 lg:bg-transparent lg:px-0 lg:py-0 lg:backdrop-blur-none">
      <div className="lg:sticky lg:top-6 lg:rounded-xl lg:border lg:border-ink-200 lg:bg-white lg:p-4">
        <nav aria-label="Section navigation" className="flex gap-1.5 overflow-x-auto lg:flex-col lg:gap-1">
          {NAV_ITEMS.map((item) => {
            const active = activeId === item.id;
            return (
              <a
                key={item.id}
                href={`#${item.id}`}
                onClick={() => setActiveId(item.id)}
                className={`flex shrink-0 items-center gap-2 rounded-lg px-2.5 py-1.5 text-xs transition ${
                  active
                    ? "bg-ah-50 font-semibold text-ah-700"
                    : "text-ink-600 hover:bg-ink-100 hover:text-ink-900"
                }`}
              >
                <span className="font-mono text-[10px] text-ink-400">{item.num}</span>
                <span>{item.label}</span>
              </a>
            );
          })}
        </nav>

        <p className="mt-4 hidden border-t border-ink-100 pt-3 font-mono text-[10px] leading-relaxed text-ink-400 lg:block">
          Public sources · no LLM · no outreach
        </p>
      </div>
    </aside>
  );
}
