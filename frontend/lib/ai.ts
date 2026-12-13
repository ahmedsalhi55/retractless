import type { components } from "./api-types";

export type ProviderPreset = components["schemas"]["ProviderPreset"];
export type AIUsage = components["schemas"]["AIUsageView"];

/** What the user chose in AI settings. The key is kept apart (see saveKey). */
export interface AIConfig {
  provider: string; // a preset id, or "off"
  model: string;
  baseUrl: string;
  scope: "verify" | "all";
  remember: boolean; // keep the key on this device after the tab closes
  consent: boolean; // agreed that drafts go to a cloud provider under their account
}

export const AI_OFF: AIConfig = {
  provider: "off",
  model: "",
  baseUrl: "",
  scope: "verify",
  remember: false,
  consent: false,
};

const CONFIG_KEY = "retractless.ai.config";
const KEY_KEY = "retractless.ai.key";

function storages(): { local: Storage; session: Storage } | null {
  if (typeof window === "undefined") return null;
  return { local: window.localStorage, session: window.sessionStorage };
}

export function loadConfig(): AIConfig {
  const store = storages();
  if (!store) return AI_OFF;
  try {
    const saved: unknown = JSON.parse(store.local.getItem(CONFIG_KEY) ?? "null");
    return saved && typeof saved === "object" ? { ...AI_OFF, ...(saved as Partial<AIConfig>) } : AI_OFF;
  } catch {
    return AI_OFF;
  }
}

export function saveConfig(config: AIConfig): void {
  storages()?.local.setItem(CONFIG_KEY, JSON.stringify(config));
}

/** The key stays in this browser: session storage by default (gone when the tab closes), or
 *  local storage when the user ticks "remember on this device". It is only ever sent to this
 *  app's own backend, with each request, which passes it to the chosen provider. */
export function loadKey(): string {
  const store = storages();
  if (!store) return "";
  return store.session.getItem(KEY_KEY) ?? store.local.getItem(KEY_KEY) ?? "";
}

export function saveKey(key: string, remember: boolean): void {
  const store = storages();
  if (!store) return;
  store.local.removeItem(KEY_KEY);
  store.session.removeItem(KEY_KEY);
  if (key) (remember ? store.local : store.session).setItem(KEY_KEY, key);
}

export function maskKey(key: string): string {
  return key ? `••••${key.slice(-4)}` : "";
}

/** The AI check runs only if a provider is chosen, a model is set where one is needed, and,
 *  for a cloud provider, the user agreed to send drafts to it. */
export function isActive(config: AIConfig, preset: ProviderPreset | undefined): boolean {
  if (config.provider === "off" || !preset) return false;
  if (!preset.local && !config.consent) return false;
  return Boolean(config.model || preset.default_model);
}

export function aiFields(config: AIConfig): [string, string][] {
  return [
    ["ai_provider", config.provider],
    ["ai_model", config.model],
    ["ai_base_url", config.baseUrl],
    ["ai_scope", config.scope],
  ];
}

export function aiHeaders(key: string): HeadersInit {
  return key ? { "X-AI-Key": key } : {};
}

async function detail(response: Response): Promise<string> {
  try {
    const body: unknown = await response.json();
    if (body && typeof body === "object" && "detail" in body && typeof body.detail === "string") return body.detail;
  } catch {
    // fall through
  }
  return `Request failed (${response.status})`;
}

export async function listModels(config: AIConfig, key: string): Promise<string[]> {
  const data = new FormData();
  data.append("provider", config.provider);
  data.append("base_url", config.baseUrl);
  const response = await fetch("/api/ai/models", { method: "POST", body: data, headers: aiHeaders(key) });
  if (!response.ok) throw new Error(await detail(response));
  const body = (await response.json()) as { models: string[] };
  return body.models;
}

export async function testConnection(config: AIConfig, key: string): Promise<{ ok: boolean; message: string }> {
  const data = new FormData();
  data.append("provider", config.provider);
  data.append("model", config.model);
  data.append("base_url", config.baseUrl);
  const response = await fetch("/api/ai/test", { method: "POST", body: data, headers: aiHeaders(key) });
  if (!response.ok) return { ok: false, message: await detail(response) };
  return (await response.json()) as { ok: boolean; message: string };
}

export function describeUsage(usage: AIUsage): string {
  const input = usage.input_tokens + usage.cache_write_tokens + usage.cache_read_tokens;
  const cached = usage.cache_read_tokens ? ` (${usage.cache_read_tokens.toLocaleString()} from cache)` : "";
  const calls = `${usage.requests} ${usage.requests === 1 ? "request" : "requests"}`;
  return `${calls} · ${input.toLocaleString()} input tokens${cached} · ${usage.output_tokens.toLocaleString()} output tokens`;
}
