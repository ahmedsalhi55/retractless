"use client";

import { useState } from "react";
import type { Finding } from "@/lib/api";
import { CATEGORY_DOT, NO_AI_NOTE, categoryOf } from "@/lib/status";

interface Props {
  finding: Finding;
  open: boolean;
  onToggle: () => void;
}

const QUOTE_LIMIT = 260;

function clip(text: string): string {
  return text.length > QUOTE_LIMIT ? `${text.slice(0, QUOTE_LIMIT).trimEnd()}…` : text;
}

export function FindingRow({ finding, open, onToggle }: Props) {
  const [copied, setCopied] = useState(false);
  const category = categoryOf(finding);
  const found = category === "found";
  const notes = (finding.notes ?? []).filter((note) => !note.startsWith(NO_AI_NOTE));
  const quotes = (finding.evidence ?? []).slice(0, 2);

  async function copyFix() {
    if (!finding.fix) return;
    await navigator.clipboard.writeText(finding.fix);
    setCopied(true);
    window.setTimeout(() => setCopied(false), 1500);
  }

  return (
    <li id={`finding-${finding.rule_id}`} className="border-b border-hairline last:border-b-0">
      <button
        type="button"
        onClick={onToggle}
        aria-expanded={open}
        className="flex w-full items-start gap-3 py-3 text-left hover:bg-desk/40"
      >
        <span className={`mt-[6px] h-2 w-2 shrink-0 rounded-full ${CATEGORY_DOT[category]}`} aria-hidden />
        <span className="min-w-0 flex-1">
          <span className="block text-[14px] leading-snug">{finding.title}</span>
          <span className="mt-1 block font-mono text-[11px] text-muted">{finding.rule_id}</span>
        </span>
        <span aria-hidden className="w-4 pt-px text-center text-[15px] leading-none text-muted">
          {open ? "–" : "+"}
        </span>
      </button>

      {open && (
        <div className="pb-5 pl-5 text-[13.5px] leading-relaxed">
          {found ? (
            <p className="label">{quotes.length ? "Found in the draft" : "Nothing to show"}</p>
          ) : (
            <p>{finding.message}</p>
          )}

          {quotes.map((ev) => (
            <blockquote
              key={`${ev.start}-${ev.end}`}
              className="mt-3 border-l-2 border-hairline pl-3 font-serif text-[14.5px] leading-relaxed text-ink/80 italic"
            >
              {clip(ev.quote)}
            </blockquote>
          ))}

          {finding.missing_items.length > 0 && (
            <div className="mt-4">
              <p className="label">{category === "problem" ? "Missing" : "Not found in the draft"}</p>
              <ul className="mt-1.5 space-y-1">
                {finding.missing_items.map((item) => (
                  <li key={item} className="relative pl-4">
                    <span aria-hidden className="absolute left-0 text-muted">–</span>
                    {item}
                  </li>
                ))}
              </ul>
            </div>
          )}

          {notes.map((note) => (
            <p key={note} className="mt-3 text-[12.5px] text-muted">
              {note}
            </p>
          ))}

          {finding.fix && (
            <div className="mt-4 border border-hairline bg-desk/50 px-3 py-2.5">
              <div className="flex items-baseline justify-between gap-4">
                <p className="label">Suggested fix</p>
                <button
                  type="button"
                  onClick={copyFix}
                  className="text-[12px] underline decoration-hairline underline-offset-4 hover:decoration-ink"
                >
                  {copied ? "Copied" : "Copy"}
                </button>
              </div>
              <p className="mt-1">{finding.fix}</p>
            </div>
          )}

          <p className="mt-4 text-[12.5px] text-muted">
            {finding.source_url ? (
              <a
                href={finding.source_url}
                target="_blank"
                rel="noreferrer"
                className="underline decoration-hairline underline-offset-4 hover:text-ink hover:decoration-ink"
              >
                {finding.source_ref}
              </a>
            ) : (
              finding.source_ref
            )}
          </p>
        </div>
      )}
    </li>
  );
}
