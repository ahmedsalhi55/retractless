import { describe, expect, it } from "vitest";
import { categoryOf } from "./status";

describe("checklist category", () => {
  it("puts each finding in one checklist list", () => {
    expect(categoryOf({ status: "fail", decided_by: "rules" })).toBe("problem");
    expect(categoryOf({ status: "needs_review", decided_by: "rules" })).toBe("confirm");
    expect(categoryOf({ status: "needs_review", decided_by: "nobody" })).toBe("read");
    expect(categoryOf({ status: "needs_review", decided_by: "ai" })).toBe("read");
    expect(categoryOf({ status: "pass", decided_by: "rules" })).toBe("found");
    expect(categoryOf({ status: "not_applicable", decided_by: "rules" })).toBe("not_applicable");
  });
});
