"use client";

import { useMemo, useState } from "react";
import { describeUsage } from "@/lib/ai";
import type { CheckResponse, Finding } from "@/lib/api";
import type { Mark } from "@/lib/highlight";
import {
  type Category,
  CATEGORY_HELP,
  CATEGORY_LABEL,
  CATEGORY_TEXT,
  NO_AI_NOTE,
  SEVERITIES,
  categoryOf,
} from "@/lib/status";
import { DocumentView } from "./DocumentView";
import { FindingRow } from "./FindingRow";

type Tab = Exclude<Category, "not_applicable">;

const REGIME_NAMES: Record<string, string> = { CA: "Canadian", AU: "Australian" };

const TABS: Tab[] = ["problem", "confirm", "read", "found"];

interface Props {
  result: CheckResponse;
  onExport: (format: "html" | "pdf" | "json") => void;
  onEdit: () => void;
  error: string | null;
}

/** Only open items the user must look at are marked: likely problems (red) and items to confirm
 *  (amber). Judgment checks to read would cover most of the draft, so they are not marked. */
function toMarks(findings: Finding[]): Mark[] {
  return findings.flatMap((f) => {
    const category = categoryOf(f);
    if (category !== "problem" && category !== "confirm") return [];
    const status: Mark["status"] = category === "problem" ? "fail" : "needs_review";
    return f.evidence.map((ev) => ({ start: ev.start, end: ev.end, status, ruleId: f.rule_id }));
  });
}

function tabOf(finding: Finding): Tab {
  const category = categoryOf(finding);
  return category === "not_applicable" ? "found" : category;
}

/** Scroll ``element`` to the middle of its own pane (not the window) when the pane scrolls. */
function reveal(element: Element | null, block: "center" | "nearest") {
  if (!element) return;
  const pane = element.closest("[data-pane]");
  if (!pane || pane.scrollHeight <= pane.clientHeight) {
    element.scrollIntoView({ behavior: "smooth", block });
    return;
  }
  const box = element.getBoundingClientRect();
  const frame = pane.getBoundingClientRect();
  if (block === "nearest" && box.top >= frame.top && box.bottom <= frame.bottom) return;
  const top = box.top - frame.top + pane.scrollTop - (pane.clientHeight - box.height) / 2;
  pane.scrollTo({ top, behavior: "smooth" });
}

function flash(element: Element | null) {
  if (!element) return;
  reveal(element, "center");
  element.classList.remove("flash");
  window.requestAnimationFrame(() => element.classList.add("flash"));
}

export function Results({ result, onExport, onEdit, error }: Props) {
  const { report, document } = result;
  const marks = useMemo(() => toMarks(report.findings), [report.findings]);
  const count = (category: Category) => report.findings.filter((f) => categoryOf(f) === category).length;
  const firstTab: Tab = TABS.find((t) => count(t) > 0) ?? "found";
  const [tab, setTab] = useState<Tab>(firstTab);
  const [selected, setSelected] = useState<string | null>(null);

  const inTab = report.findings.filter((f) => tabOf(f) === tab);
  // Open items are grouped by severity; found items are a flat list (a severity heading such as
  // "Must fix" over a requirement the draft meets reads as if something is wrong).
  const groups =
    tab === "found"
      ? [
          { key: "found", label: "Found in the draft", group: inTab.filter((f) => categoryOf(f) === "found") },
          { key: "not_applicable", label: "Not applicable", group: inTab.filter((f) => categoryOf(f) === "not_applicable") },
        ]
      : SEVERITIES.map(({ key, label }) => ({ key, label, group: inTab.filter((f) => f.severity === key) }));
  const notRun = report.findings.filter(
    (f) => f.decided_by === "nobody" && (f.notes ?? []).some((n) => n.startsWith(NO_AI_NOTE)),
  ).length;

  function selectFromDocument(ruleId: string) {
    const finding = report.findings.find((f) => f.rule_id === ruleId);
    if (!finding) return;
    setTab(tabOf(finding));
    setSelected(ruleId);
    window.requestAnimationFrame(() => reveal(window.document.getElementById(`finding-${ruleId}`), "nearest"));
  }

  function toggleFromList(ruleId: string) {
    if (selected === ruleId) {
      setSelected(null);
      return;
    }
    setSelected(ruleId);
    window.requestAnimationFrame(() => flash(window.document.querySelector(`[data-rules~="${ruleId}"]`)));
  }

  return (
    <>
      <div className="sticky top-0 z-20 border-b border-hairline bg-paper lg:static">
        <div className="mx-auto flex min-h-14 max-w-[1320px] flex-wrap items-center gap-x-8 gap-y-2 px-6 py-2">
          <button
            type="button"
            onClick={onEdit}
            className="text-[13px] underline decoration-hairline underline-offset-4 hover:decoration-ink"
          >
            ← Edit draft
          </button>
          <p className="flex flex-wrap items-baseline gap-x-5 gap-y-1 text-[13px]">
            <span>
              <b className="font-semibold text-fail tabular-nums">{count("problem")}</b>{" "}
              {count("problem") === 1 ? "likely problem" : "likely problems"}
            </span>
            <span>
              <b className="font-semibold text-review tabular-nums">{count("confirm")}</b> to confirm
            </span>
            <span>
              <b className="font-semibold tabular-nums">{count("read")}</b> to read
            </span>
            <span className="text-muted">
              <b className="font-semibold text-ink tabular-nums">{count("found")}</b> found
            </span>
          </p>
          <div className="ml-auto flex items-baseline gap-3 text-[13px]">
            <span className="text-muted">Download report</span>
            {(["html", "pdf", "json"] as const).map((format) => (
              <button
                key={format}
                type="button"
                onClick={() => onExport(format)}
                className="uppercase underline decoration-hairline underline-offset-4 hover:decoration-ink"
              >
                {format}
              </button>
            ))}
          </div>
        </div>
      </div>

      <div className="mx-auto grid w-full max-w-[1320px] gap-8 px-6 lg:min-h-0 lg:flex-1 lg:grid-cols-[minmax(0,1fr)_minmax(340px,420px)] lg:grid-rows-[minmax(0,1fr)]">
        <section aria-label="Document" data-pane className="pt-6 pb-2 lg:overflow-y-auto lg:pr-2 lg:pb-10">
          {count("problem") + count("confirm") + count("read") === 0 && (
            <p className="mb-4 max-w-[60ch] font-serif text-[18px] leading-snug">{report.summary}</p>
          )}
          <p className="mb-4 text-[12.5px] text-muted">
            {report.checks_applied} {report.checks_applied === 1 ? "check" : "checks"} applied ·{" "}{report.regimes.map((r) => REGIME_NAMES[r] ?? r).join(" and ")} rules ·{" "}
            {document.has_style_info ? "formatting checked" : "plain text, so prominence of cautions was not checked"}
          </p>
          {result.ai && (
            <p className="mb-4 text-[12.5px] text-muted">
              AI second check: {result.ai.provider} ({result.ai.model}) · {describeUsage(result.ai)}.{" "}
              {result.ai.local ? "Ran on this computer; nothing was sent out." : "Billed by the provider to your account."}
            </p>
          )}
          {error && <p role="alert" className="mb-4 text-[13px] text-fail">{error}</p>}
          <DocumentView document={document} marks={marks} selected={selected} onSelect={selectFromDocument} />
        </section>

        <section aria-label="Findings" data-pane className="pb-10 lg:overflow-y-auto lg:pr-1">
          <div role="tablist" className="sticky top-0 z-10 flex gap-6 border-b border-hairline bg-desk pt-5">
            {TABS.map((key) => (
              <button
                key={key}
                role="tab"
                type="button"
                aria-selected={tab === key}
                onClick={() => setTab(key)}
                className={`-mb-px border-b-2 py-2.5 text-[13px] ${
                  tab === key ? "border-ink text-ink" : "border-transparent text-muted hover:text-ink"
                }`}
              >
                {CATEGORY_LABEL[key]}{" "}
                <span className={`tabular-nums ${tab === key ? CATEGORY_TEXT[key] : ""}`}>{count(key)}</span>
              </button>
            ))}
          </div>

          {CATEGORY_HELP[tab] && (
            <p className="mt-4 text-[12.5px] leading-relaxed text-muted">{CATEGORY_HELP[tab]}</p>
          )}

          {tab === "read" && notRun > 0 && (
            <p className="mt-4 border-l-2 border-review pl-3 text-[12.5px] leading-relaxed text-muted">
              No AI read {notRun === 1 ? "this one" : `these ${notRun}`}. You can let the AI read them first: AI second
              check &rsaquo; &ldquo;Also let the AI read the judgment checks&rdquo;.
            </p>
          )}

          {inTab.length === 0 && (
            <p className="mt-6 text-[13px] text-muted">
              {tab === "problem"
                ? "No likely problems. Work through the items to confirm and to read."
                : "Nothing in this list."}
            </p>
          )}

          {groups.map(({ key, label, group }) => {
            if (!group.length) return null;
            return (
              <div key={key} className="mt-6">
                <p className="label">
                  {label} <span className="tabular-nums">· {group.length}</span>
                </p>
                <ul className="mt-1">
                  {group.map((finding) => (
                    <FindingRow
                      key={finding.rule_id}
                      finding={finding}
                      open={selected === finding.rule_id}
                      onToggle={() => toggleFromList(finding.rule_id)}
                    />
                  ))}
                </ul>
              </div>
            );
          })}
        </section>
      </div>
    </>
  );
}
