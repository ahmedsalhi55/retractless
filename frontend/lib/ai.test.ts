import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { type AIConfig, type ProviderPreset, AI_OFF, aiFields, aiHeaders, isActive, loadKey, maskKey, saveKey } from "./ai";

class MemoryStorage {
  private items = new Map<string, string>();
  getItem(key: string) {
    return this.items.get(key) ?? null;
  }
  setItem(key: string, value: string) {
    this.items.set(key, value);
  }
  removeItem(key: string) {
    this.items.delete(key);
  }
  has(key: string) {
    return this.items.has(key);
  }
}

const local = new MemoryStorage();
const session = new MemoryStorage();

beforeEach(() => {
  vi.stubGlobal("window", { localStorage: local, sessionStorage: session });
});
afterEach(() => {
  vi.unstubAllGlobals();
  local.removeItem("retractless.ai.key");
  session.removeItem("retractless.ai.key");
});

const deepseek: ProviderPreset = {
  id: "deepseek",
  label: "DeepSeek",
  kind: "openai",
  base_url: "https://api.deepseek.com",
  needs_key: true,
  address_editable: false,
  default_model: null,
  local: false,
  note: "",
};
const ollama: ProviderPreset = { ...deepseek, id: "ollama", label: "Local model (Ollama)", kind: "ollama", needs_key: false, local: true };

describe("AI key storage", () => {
  it("keeps the key for this tab only unless the user asks to remember it", () => {
    saveKey("sk-abc", false);
    expect(session.has("retractless.ai.key")).toBe(true);
    expect(local.has("retractless.ai.key")).toBe(false);
    saveKey("sk-abc", true);
    expect(local.has("retractless.ai.key")).toBe(true);
    expect(session.has("retractless.ai.key")).toBe(false);
    expect(loadKey()).toBe("sk-abc");
  });

  it("forgets the key everywhere when it is cleared", () => {
    saveKey("sk-abc", true);
    saveKey("", false);
    expect(loadKey()).toBe("");
  });

  it("shows only the last four characters", () => {
    expect(maskKey("sk-0123456789a91f")).toBe("••••a91f");
  });
});

describe("AI on or off", () => {
  const config = (patch: Partial<AIConfig>): AIConfig => ({ ...AI_OFF, ...patch });

  it("needs consent before a cloud provider is used", () => {
    expect(isActive(config({ provider: "deepseek", model: "m" }), deepseek)).toBe(false);
    expect(isActive(config({ provider: "deepseek", model: "m", consent: true }), deepseek)).toBe(true);
  });

  it("needs a model, but no consent, for a local model", () => {
    expect(isActive(config({ provider: "ollama" }), ollama)).toBe(false);
    expect(isActive(config({ provider: "ollama", model: "m" }), ollama)).toBe(true);
  });

  it("sends the key only as a header and the rest as form fields", () => {
    expect(aiHeaders("sk-abc")).toEqual({ "X-AI-Key": "sk-abc" });
    expect(aiHeaders("")).toEqual({});
    expect(aiFields(config({ provider: "deepseek", model: "m" })).map(([name]) => name)).toEqual([
      "ai_provider",
      "ai_model",
      "ai_base_url",
      "ai_scope",
    ]);
  });
});
