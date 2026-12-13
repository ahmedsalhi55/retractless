"use client";

import type { CheckResponse } from "@/lib/api";
import { type Mark, blockMarks, rowRanges, segments } from "@/lib/highlight";

type DocumentData = CheckResponse["document"];
type BlockData = DocumentData["blocks"][number] & { text: string };

interface Props {
  document: DocumentData;
  marks: Mark[];
  selected: string | null;
  onSelect: (ruleId: string) => void;
}

function MarkedText({ text, marks, selected, onSelect }: { text: string } & Omit<Props, "document">) {
  return (
    <>
      {segments(text, marks).map((part) =>
        part.status ? (
          <mark
            key={part.start}
            data-rules={part.ruleIds.join(" ")}
            title={part.ruleIds.join(", ")}
            onClick={() => onSelect(part.ruleIds[0] ?? "")}
            className={`mark mark-${part.status} text-inherit ${
              selected && part.ruleIds.includes(selected) ? "mark-selected" : ""
            }`}
          >
            {part.text}
          </mark>
        ) : (
          <span key={part.start}>{part.text}</span>
        ),
      )}
    </>
  );
}

function Gutter({ marks, selected, onSelect }: Omit<Props, "document">) {
  const ordered = [...marks].sort((a, b) => (a.status === b.status ? 0 : a.status === "fail" ? -1 : 1));
  const ids = [...new Map(ordered.map((m) => [m.ruleId, m.status])).entries()];
  const shown = ids.find(([id]) => id === selected) ?? ids[0];
  if (!shown) return <div className="hidden sm:block" />;
  const [id, status] = shown;
  return (
    <div className="hidden pt-[6px] text-right font-mono text-[10.5px] leading-none sm:block">
      <button
        type="button"
        onClick={() => onSelect(id)}
        title={ids.map(([rule]) => rule).join(", ")}
        className={`hover:underline ${status === "fail" ? "text-fail" : "text-review"} ${
          selected === id ? "font-semibold underline" : ""
        }`}
      >
        {id}
      </button>
      {ids.length > 1 && <span className="ml-1 text-faint">+{ids.length - 1}</span>}
    </div>
  );
}

function TableBlock({ block, marks, selected, onSelect }: { block: BlockData } & Omit<Props, "document">) {
  const rows = rowRanges(block.text, block.start).map((row, index) => {
    const rowMarks = blockMarks(marks, row.start, row.end);
    const status = rowMarks.some((m) => m.status === "fail") ? "fail" : rowMarks.length ? "needs_review" : null;
    const ruleIds = [...new Set(rowMarks.map((m) => m.ruleId))];
    return { cells: row.text.split("\t"), index, status, ruleIds };
  });
  const [header, ...body] = rows;
  return (
    <div className="overflow-x-auto">
      <table className="w-full border-collapse font-sans text-[12.5px] tabular-nums">
        {header && (
          <thead>
            <tr className="border-y border-ink/70">
              {header.cells.map((cell, i) => (
                <th key={i} className="px-2 py-1.5 text-left font-semibold whitespace-nowrap">
                  {cell}
                </th>
              ))}
            </tr>
          </thead>
        )}
        <tbody>
          {body.map((row) => (
            <tr
              key={row.index}
              data-rules={row.ruleIds.join(" ")}
              onClick={row.ruleIds[0] ? () => onSelect(row.ruleIds[0] ?? "") : undefined}
              className={`border-b border-hairline ${row.status ? `mark mark-${row.status}` : ""} ${
                selected && row.ruleIds.includes(selected) ? "mark-selected" : ""
              }`}
            >
              {row.cells.map((cell, i) => (
                <td key={i} className="px-2 py-1.5 whitespace-nowrap">
                  {cell}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function BlockBody({ block, index, marks, selected, onSelect }: {
  block: BlockData;
  index: number;
} & Omit<Props, "document">) {
  const text = <MarkedText text={block.text} marks={marks} selected={selected} onSelect={onSelect} />;
  switch (block.kind) {
    case "heading":
      return index === 0 ? (
        <h2 className="font-serif text-[21px] leading-snug font-semibold tracking-[-0.01em] sm:text-[24px]">{text}</h2>
      ) : (
        <h3 className="font-serif text-[18px] leading-snug font-semibold">{text}</h3>
      );
    case "table":
      return <TableBlock block={block} marks={marks} selected={selected} onSelect={onSelect} />;
    case "list_item":
      return (
        <p className="relative pl-5 font-serif text-[16px] leading-[1.75]">
          <span aria-hidden className="absolute left-1 text-muted">•</span>
          {text}
        </p>
      );
    case "caption":
      return <p className="font-serif text-[14px] leading-relaxed text-muted italic">{text}</p>;
    case "footnote":
      return <p className="text-[12.5px] leading-relaxed text-muted">{text}</p>;
    default:
      return <p className="font-serif text-[16px] leading-[1.75]">{text}</p>;
  }
}

export function DocumentView({ document, marks, selected, onSelect }: Props) {
  return (
    <article className="border border-hairline bg-paper py-10 pr-6 pl-6 shadow-[0_1px_2px_rgba(30,25,15,0.06)] sm:pr-12 sm:pl-3">
      {document.blocks.map((raw, index) => {
        const block: BlockData = { ...raw, text: document.text.slice(raw.start, raw.end) };
        const local = blockMarks(marks, block.start, block.end);
        const absolute = marks.filter((m) => m.start < block.end && m.end > block.start);
        return (
          <div key={block.id} className="grid gap-4 pb-5 sm:grid-cols-[96px_minmax(0,1fr)]">
            <Gutter marks={absolute} selected={selected} onSelect={onSelect} />
            <BlockBody
              block={block}
              index={index}
              marks={block.kind === "table" ? absolute : local}
              selected={selected}
              onSelect={onSelect}
            />
          </div>
        );
      })}
    </article>
  );
}
