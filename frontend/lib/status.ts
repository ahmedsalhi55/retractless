// Labels and colours for finding statuses and severities.

export type Status = "fail" | "needs_review" | "pass" | "not_applicable";

export const STATUS_LABEL: Record<Status, string> = {
  fail: "To fix",
  needs_review: "To review",
  pass: "Passed",
  not_applicable: "Not applicable",
};

export const STATUS_DOT: Record<Status, string> = {
  fail: "bg-fail",
  needs_review: "bg-review",
  pass: "bg-pass",
  not_applicable: "bg-hairline",
};

export const STATUS_TEXT: Record<Status, string> = {
  fail: "text-fail",
  needs_review: "text-review",
  pass: "text-pass",
  not_applicable: "text-muted",
};

export const SEVERITIES: { key: string; label: string }[] = [
  { key: "must_fix", label: "Must fix" },
  { key: "should_fix", label: "Should fix" },
  { key: "check", label: "Check" },
];

export const NO_AI_NOTE = "AI review is not configured";

// Checklist categories (see backend ``domain/findings.py::Category``).
export type Category = "problem" | "confirm" | "read" | "found" | "not_applicable";

interface Classifiable {
  status: string;
  decided_by?: string | null;
}

export function categoryOf(finding: Classifiable): Category {
  if (finding.status === "fail") return "problem";
  if (finding.status === "pass") return "found";
  if (finding.status === "not_applicable") return "not_applicable";
  return finding.decided_by === "rules" || finding.decided_by == null ? "confirm" : "read";
}

export const CATEGORY_LABEL: Record<Category, string> = {
  problem: "Likely problems",
  confirm: "To confirm",
  read: "To read",
  found: "Found",
  not_applicable: "Not applicable",
};

export const CATEGORY_DOT: Record<Category, string> = {
  problem: "bg-fail",
  confirm: "bg-review",
  read: "bg-faint",
  found: "bg-pass",
  not_applicable: "bg-hairline",
};

export const CATEGORY_TEXT: Record<Category, string> = {
  problem: "text-fail",
  confirm: "text-review",
  read: "text-ink",
  found: "text-pass",
  not_applicable: "text-muted",
};

/** One line under each tab saying what the user should do with it. */
export const CATEGORY_HELP: Record<Category, string> = {
  problem:
    "Checks proven reliable on real releases, or confirmed by the AI second check. Fix these, or be ready to explain why not.",
  confirm:
    "A rule could not find something, or found something it is not sure about. Look at the highlighted text and confirm.",
  read: "These need a reader's judgment. Read each requirement against the draft.",
  found: "Requirements the draft addresses. Open one to see the text that covers it.",
  not_applicable: "",
};
