import { type AIConfig, aiFields, aiHeaders } from "./ai";
import type { components } from "./api-types";

export type CheckResponse = components["schemas"]["CheckResponse"];
export type Finding = components["schemas"]["Finding"];
export type Report = components["schemas"]["Report"];
export type Question = components["schemas"]["Question"];
export type PrivacyNotice = components["schemas"]["PrivacyNotice"];

export interface CheckInput {
  text: string;
  file: File | null;
  answers: Record<string, string>;
}

function form(input: CheckInput, format: "json" | "html" | "pdf"): FormData {
  const data = new FormData();
  for (const [key, value] of Object.entries(input.answers)) {
    data.append(key, key === "first_disclosure" || key === "material_project"
      ? String(value === "yes")
      : value);
  }
  if (input.file) data.append("file", input.file);
  else data.append("text", input.text);
  data.append("format", format);
  return data;
}

async function errorMessage(response: Response): Promise<string> {
  try {
    const body: unknown = await response.json();
    if (body && typeof body === "object" && "detail" in body && typeof body.detail === "string") {
      return body.detail;
    }
  } catch {
    // fall through
  }
  return `Request failed (${response.status})`;
}

/** ``ai`` is passed only when the AI check is turned on; the key goes in a header, used by the
 *  backend for this request only. */
export async function runCheck(input: CheckInput, ai?: { config: AIConfig; key: string }): Promise<CheckResponse> {
  const body = form(input, "json");
  if (ai) for (const [name, value] of aiFields(ai.config)) body.append(name, value);
  const response = await fetch("/api/check", { method: "POST", body, headers: ai ? aiHeaders(ai.key) : {} });
  if (!response.ok) throw new Error(await errorMessage(response));
  return (await response.json()) as CheckResponse;
}

function save(blob: Blob, format: string) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `retractless-report.${format}`;
  link.click();
  URL.revokeObjectURL(url);
}

/** Downloads the finished result. It is never re-checked, so the AI is not asked (or billed)
 *  twice and the file matches what is on screen. */
export async function downloadReport(result: CheckResponse, format: "html" | "pdf" | "json"): Promise<void> {
  if (format === "json") {
    save(new Blob([JSON.stringify(result, null, 1)], { type: "application/json" }), format);
    return;
  }
  const response = await fetch("/api/render", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ format, report: result.report, document: result.document }),
  });
  if (!response.ok) throw new Error(await errorMessage(response));
  save(await response.blob(), format);
}

export async function getJson<T>(path: string): Promise<T> {
  const response = await fetch(path);
  if (!response.ok) throw new Error(await errorMessage(response));
  return (await response.json()) as T;
}
