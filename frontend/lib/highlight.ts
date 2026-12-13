// Splits the document text into segments so findings can be highlighted without overlap.
// Pure function (unit-tested): red = fail, amber = needs review.

export type HighlightStatus = "fail" | "needs_review";

export interface Mark {
  start: number;
  end: number;
  status: HighlightStatus;
  ruleId: string;
}

export interface Segment {
  text: string;
  start: number;
  status: HighlightStatus | null;
  ruleIds: string[];
}

export function segments(text: string, marks: Mark[]): Segment[] {
  const valid = marks.filter((m) => m.start >= 0 && m.end <= text.length && m.end > m.start);
  const cuts = new Set<number>([0, text.length]);
  for (const m of valid) {
    cuts.add(m.start);
    cuts.add(m.end);
  }
  const points = [...cuts].sort((a, b) => a - b);
  const out: Segment[] = [];
  for (let i = 0; i < points.length - 1; i += 1) {
    const start = points[i] ?? 0;
    const end = points[i + 1] ?? text.length;
    if (end <= start) continue;
    const covering = valid.filter((m) => m.start <= start && m.end >= end);
    const status: HighlightStatus | null = covering.some((m) => m.status === "fail")
      ? "fail"
      : covering.length > 0
        ? "needs_review"
        : null;
    const ruleIds = [...new Set(covering.map((m) => m.ruleId))].sort();
    const previous = out[out.length - 1];
    if (previous && previous.status === status && previous.ruleIds.join() === ruleIds.join()) {
      previous.text += text.slice(start, end);
    } else {
      out.push({ text: text.slice(start, end), start, status, ruleIds });
    }
  }
  return out;
}

/** Marks that fall inside [start, end), shifted so they are relative to that block. */
export function blockMarks(marks: Mark[], start: number, end: number): Mark[] {
  return marks
    .filter((m) => m.start < end && m.end > start)
    .map((m) => ({ ...m, start: Math.max(m.start, start) - start, end: Math.min(m.end, end) - start }));
}

export interface Row {
  text: string;
  start: number;
  end: number;
}

/** Splits a table block's text (rows separated by newlines) into rows with absolute offsets. */
export function rowRanges(text: string, base: number): Row[] {
  const rows: Row[] = [];
  let start = base;
  for (const line of text.split("\n")) {
    rows.push({ text: line, start, end: start + line.length });
    start += line.length + 1;
  }
  return rows;
}
