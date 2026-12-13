import { describe, expect, it } from "vitest";
import { blockMarks, rowRanges, segments } from "./highlight";

describe("segments", () => {
  it("returns the plain text when there are no marks", () => {
    expect(segments("abc", [])).toEqual([{ text: "abc", start: 0, status: null, ruleIds: [] }]);
  });

  it("splits overlapping marks and prefers fail over needs_review", () => {
    const result = segments("0123456789", [
      { start: 2, end: 6, status: "needs_review", ruleId: "B" },
      { start: 4, end: 8, status: "fail", ruleId: "A" },
    ]);
    expect(result.map((s) => [s.text, s.status, s.ruleIds.join()])).toEqual([
      ["01", null, ""],
      ["23", "needs_review", "B"],
      ["45", "fail", "A,B"],
      ["67", "fail", "A"],
      ["89", null, ""],
    ]);
  });

  it("keeps the text intact and ignores invalid marks", () => {
    const text = "Hole AB-25-01 intersected 12.4 g/t Au over 3.0 m.";
    const result = segments(text, [
      { start: 5, end: 13, status: "fail", ruleId: "X" },
      { start: 40, end: 400, status: "fail", ruleId: "Y" },
    ]);
    expect(result.map((s) => s.text).join("")).toBe(text);
  });
});

describe("blockMarks", () => {
  it("clips marks to a block and makes them relative", () => {
    const marks = [
      { start: 0, end: 5, status: "fail" as const, ruleId: "A" },
      { start: 8, end: 20, status: "needs_review" as const, ruleId: "B" },
      { start: 30, end: 40, status: "fail" as const, ruleId: "C" },
    ];
    expect(blockMarks(marks, 10, 25)).toEqual([
      { start: 0, end: 10, status: "needs_review", ruleId: "B" },
    ]);
  });
});

describe("rowRanges", () => {
  it("gives absolute offsets for each table row", () => {
    expect(rowRanges("a\tb\ncc\tdd", 100)).toEqual([
      { text: "a\tb", start: 100, end: 103 },
      { text: "cc\tdd", start: 104, end: 109 },
    ]);
  });
});
