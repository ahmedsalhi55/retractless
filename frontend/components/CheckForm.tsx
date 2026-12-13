"use client";

import { type DragEvent, type FormEvent, type KeyboardEvent, useEffect, useState } from "react";
import { type CheckInput, type PrivacyNotice, type Question, getJson } from "@/lib/api";
import type { components } from "@/lib/api-types";
import { SegmentedControl } from "./SegmentedControl";

type PackSummary = components["schemas"]["PackSummary"];

const SHORT_LABELS: Record<string, string> = {
  ca: "Canada",
  au: "Australia",
  both: "Both",
  news_release: "News release",
  presentation: "Presentation",
  website: "Website",
  other: "Other",
  yes: "Yes",
  no: "No",
};
const ACCEPTED = [".docx", ".pdf", ".txt", ".md"];
const STYLED = [".docx", ".pdf"];

interface Props {
  draft: CheckInput;
  onChange: (draft: CheckInput) => void;
  onSubmit: () => void;
  busy: boolean;
  error: string | null;
  ai: { on: boolean; label: string | null };
  onOpenAI: () => void;
}

function extension(name: string): string {
  const dot = name.lastIndexOf(".");
  return dot >= 0 ? name.slice(dot).toLowerCase() : "";
}

function fileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function CheckForm({ draft, onChange, onSubmit, busy, error, ai, onOpenAI }: Props) {
  const [questions, setQuestions] = useState<Question[]>([]);
  const [privacy, setPrivacy] = useState<PrivacyNotice | null>(null);
  const [ruleCount, setRuleCount] = useState<number | null>(null);
  const [dragging, setDragging] = useState(false);
  const [fileError, setFileError] = useState<string | null>(null);

  useEffect(() => {
    getJson<Question[]>("/api/questions")
      .then((qs) => {
        setQuestions(qs);
        const defaults = Object.fromEntries(qs.map((q) => [q.id, q.default]));
        onChange({ ...draft, answers: { ...defaults, ...draft.answers } });
      })
      .catch(() => setQuestions([]));
    getJson<PrivacyNotice>("/api/privacy").then(setPrivacy).catch(() => setPrivacy(null));
    getJson<PackSummary[]>("/api/rulepacks")
      .then((packs) =>
        setRuleCount(packs.filter((p) => p.status !== "not_in_force").reduce((n, p) => n + p.enabled_rules, 0)),
      )
      .catch(() => setRuleCount(null));
    // Load once; the draft is only read to keep answers the user already gave.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  function chooseFile(file: File | null) {
    if (file && !ACCEPTED.includes(extension(file.name))) {
      setFileError(`${file.name} is not a supported file. Use .docx, .pdf, .txt or .md.`);
      return;
    }
    setFileError(null);
    onChange({ ...draft, file });
  }

  function onDrop(event: DragEvent) {
    event.preventDefault();
    setDragging(false);
    chooseFile(event.dataTransfer.files[0] ?? null);
  }

  const ready = !busy && (draft.file !== null || draft.text.trim().length > 0);

  function submit(event: FormEvent) {
    event.preventDefault();
    if (ready) onSubmit();
  }

  function onKeyDown(event: KeyboardEvent) {
    if ((event.metaKey || event.ctrlKey) && event.key === "Enter" && ready) onSubmit();
  }

  return (
    <form onSubmit={submit} className="mx-auto grid max-w-[1320px] gap-10 px-6 pt-10 pb-16 lg:grid-cols-[minmax(0,1fr)_300px]">
      <section>
        <h1 className="font-serif text-[24px] leading-tight tracking-[-0.01em] sm:text-[28px]">Check a draft before it goes out</h1>
        <p className="mt-2 max-w-[62ch] text-[15px] leading-relaxed text-muted">
          Paste a news release, investor presentation or web page, or drop the original file. Each flag points to the
          sentence that caused it and the rule behind it.
        </p>

        <div
          onDragOver={(e) => {
            e.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={onDrop}
          className="relative mt-6 border border-hairline bg-paper shadow-[0_1px_2px_rgba(30,25,15,0.06)]"
        >
          {draft.file ? (
            <div className="flex min-h-[280px] flex-col justify-center sm:min-h-[440px] px-10 py-12 sm:px-14">
              <p className="label">File to check</p>
              <p className="mt-3 font-serif text-[22px] break-all">{draft.file.name}</p>
              <p className="mt-1 text-[13px] text-muted">
                {fileSize(draft.file.size)} ·{" "}
                {STYLED.includes(extension(draft.file.name))
                  ? "formatting is kept, so cautionary statements are checked for equal prominence"
                  : "plain text, so prominence of cautionary statements cannot be checked"}
              </p>
              <button
                type="button"
                onClick={() => chooseFile(null)}
                className="mt-6 self-start text-[13px] underline decoration-hairline underline-offset-4 hover:decoration-ink"
              >
                Remove file and paste text instead
              </button>
            </div>
          ) : (
            <textarea
              id="draft"
              aria-label="Draft disclosure text"
              value={draft.text}
              onChange={(e) => onChange({ ...draft, text: e.target.value })}
              onKeyDown={onKeyDown}
              spellCheck={false}
              className="block min-h-[280px] w-full sm:min-h-[440px] resize-y bg-transparent px-10 py-9 font-serif text-[16px] leading-[1.7] outline-none placeholder:text-faint sm:px-14"
              placeholder="Paste the draft here…"
            />
          )}
          {dragging && (
            <div className="pointer-events-none absolute inset-0 flex items-center justify-center border-2 border-dashed border-ink/40 bg-paper/90">
              <p className="font-serif text-[18px]">Drop the file to check it</p>
            </div>
          )}
        </div>

        <div className="mt-3 flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1 text-[13px]">
          <label className="cursor-pointer underline decoration-hairline underline-offset-4 hover:decoration-ink">
            Upload a file
            <input
              type="file"
              accept={ACCEPTED.join(",")}
              className="sr-only"
              onChange={(e) => chooseFile(e.target.files?.[0] ?? null)}
            />
          </label>
          <span className="text-muted">
            {draft.file ? "" : `${draft.text.length.toLocaleString()} characters · `}.docx and .pdf keep formatting
          </span>
        </div>
        {fileError && <p className="mt-2 text-[13px] text-fail">{fileError}</p>}
      </section>

      <aside className="lg:pt-[118px]">
        <div className="space-y-6 lg:sticky lg:top-6">
          {questions.map((q) => (
            <SegmentedControl
              key={q.id}
              name={q.id}
              legend={q.text}
              help={q.help || undefined}
              value={draft.answers[q.id]}
              columns={q.options.length === 4 ? 2 : q.options.length}
              options={q.options.map((o) => ({ value: o.value, label: SHORT_LABELS[o.value] ?? o.label, title: o.label }))}
              onChange={(value) => onChange({ ...draft, answers: { ...draft.answers, [q.id]: value } })}
            />
          ))}

          <div className="border-t border-hairline pt-5">
            <div className="flex items-baseline justify-between gap-3 text-[13px]">
              <span className="font-medium">AI second check</span>
              <button
                type="button"
                onClick={onOpenAI}
                className="underline decoration-hairline underline-offset-4 hover:decoration-ink"
              >
                {ai.on ? "Change" : "Set up"}
              </button>
            </div>
            <p className="mt-1 truncate text-[12px] text-muted" title={ai.label ?? undefined}>
              {ai.on ? ai.label : "Off. Rules only, nothing leaves this computer."}
            </p>
          </div>

          <div className="border-t border-hairline pt-6">
            <button
              type="submit"
              disabled={!ready}
              className="flex h-11 w-full items-center justify-between rounded-[3px] bg-ink px-4 text-[14px] font-medium text-paper transition-opacity hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-30"
            >
              <span>{busy ? (ai.on ? "Checking with AI…" : "Checking…") : "Run the check"}</span>
              <kbd className="font-mono text-[11px] font-normal opacity-60">Ctrl/⌘ ↵</kbd>
            </button>
            <p className="mt-2 text-[12px] text-muted">
              {busy && ai.on
                ? "The AI re-reads each problem found. This can take a few minutes."
                : ruleCount
                  ? `${ruleCount} rules across Canadian, Australian and integrity packs.`
                  : " "}
            </p>
            {error && (
              <p role="alert" className="mt-3 text-[13px] leading-snug text-fail">
                {error}
              </p>
            )}
          </div>

          <details className="group border-t border-hairline pt-5 text-[13px]">
            <summary className="cursor-pointer list-none text-ink marker:hidden">
              <span className="underline decoration-hairline underline-offset-4 group-open:no-underline">
                What happens to my draft?
              </span>
            </summary>
            {privacy && (
              <dl className="mt-3 space-y-3 leading-relaxed text-muted">
                <div>
                  <dt className="text-ink">Sent to an AI provider</dt>
                  <dd>{privacy.sent_to_ai}</dd>
                </div>
                {privacy.your_own_ai && (
                  <div>
                    <dt className="text-ink">If you turn on the AI second check</dt>
                    <dd>{privacy.your_own_ai}</dd>
                  </div>
                )}
                <div>
                  <dt className="text-ink">Storage</dt>
                  <dd>{privacy.storage}</dd>
                </div>
                <div>
                  <dt className="text-ink">Retention</dt>
                  <dd>{privacy.retention}</dd>
                </div>
              </dl>
            )}
          </details>
        </div>
      </aside>
    </form>
  );
}
