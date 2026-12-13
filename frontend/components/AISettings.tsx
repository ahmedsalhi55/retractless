"use client";

import { type FormEvent, useEffect, useId, useRef, useState } from "react";
import {
  type AIConfig,
  type ProviderPreset,
  AI_OFF,
  listModels,
  maskKey,
  testConnection,
} from "@/lib/ai";

interface Props {
  presets: ProviderPreset[];
  config: AIConfig;
  apiKey: string;
  onSave: (config: AIConfig, key: string) => void;
  onClose: () => void;
}

type Status = { tone: "muted" | "pass" | "fail"; text: string } | null;

const TONE: Record<"muted" | "pass" | "fail", string> = {
  muted: "text-muted",
  pass: "text-pass",
  fail: "text-fail",
};

const inputClass =
  "h-9 w-full rounded-[3px] border border-hairline bg-paper px-3 text-[13px] outline-none focus:border-ink disabled:bg-desk disabled:text-muted";

export function AISettings({ presets, config, apiKey, onSave, onClose }: Props) {
  const [draft, setDraft] = useState<AIConfig>(config);
  const [key, setKey] = useState(apiKey);
  const [editingKey, setEditingKey] = useState(!apiKey);
  const [models, setModels] = useState<string[]>([]);
  const [status, setStatus] = useState<Status>(null);
  const [working, setWorking] = useState(false);
  const dialog = useRef<HTMLDivElement>(null);
  const titleId = useId();

  const preset = presets.find((p) => p.id === draft.provider);
  const cloud = preset ? !preset.local : false;

  useEffect(() => {
    dialog.current?.querySelector<HTMLElement>("input, select, button")?.focus();
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  function choose(provider: string) {
    const next = presets.find((p) => p.id === provider);
    setDraft({
      ...draft,
      provider,
      model: next?.default_model ?? "",
      baseUrl: next?.address_editable ? next.base_url : "",
      consent: provider === config.provider ? draft.consent : false,
    });
    setModels([]);
    setStatus(null);
  }

  async function loadModels() {
    setWorking(true);
    setStatus({ tone: "muted", text: "Asking the provider for its models…" });
    try {
      const found = await listModels(draft, key);
      setModels(found);
      const first = found[0];
      if (first && !found.includes(draft.model)) setDraft({ ...draft, model: first });
      setStatus(
        found.length
          ? { tone: "muted", text: `${found.length} ${found.length === 1 ? "model" : "models"} available.` }
          : { tone: "fail", text: "The provider returned no models. Type the model name instead." },
      );
    } catch (error) {
      setStatus({ tone: "fail", text: error instanceof Error ? error.message : "Could not load models." });
    } finally {
      setWorking(false);
    }
  }

  async function test() {
    setWorking(true);
    setStatus({ tone: "muted", text: "Sending a tiny test request…" });
    const result = await testConnection(draft, key);
    setStatus({ tone: result.ok ? "pass" : "fail", text: result.message });
    setWorking(false);
  }

  function save(event: FormEvent) {
    event.preventDefault();
    onSave(draft, draft.provider === "off" ? "" : key);
  }

  const needsModel = draft.provider !== "off" && !preset?.default_model;
  const canTest = draft.provider !== "off" && (!preset?.needs_key || key) && (!needsModel || draft.model);
  const canSave =
    draft.provider === "off" ||
    ((!cloud || draft.consent) && (!preset?.needs_key || key) && (!needsModel || draft.model));

  return (
    <div className="fixed inset-0 z-40 flex items-start justify-center overflow-y-auto bg-ink/25 px-4 py-10" onMouseDown={onClose}>
      <div
        ref={dialog}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        onMouseDown={(event) => event.stopPropagation()}
        className="w-full max-w-[560px] border border-hairline bg-paper shadow-[0_8px_30px_rgba(30,25,15,0.18)]"
      >
        <form onSubmit={save}>
          <div className="border-b border-hairline px-7 pt-6 pb-4">
            <h2 id={titleId} className="font-serif text-[22px] leading-tight">AI second check</h2>
            <p className="mt-1.5 text-[13px] leading-relaxed text-muted">
              Optional. An AI model re-reads every problem the rules find and drops the ones it can prove wrong by
              quoting the draft. Findings it disagrees with move to &ldquo;To review&rdquo;; nothing is ever passed by
              the AI alone.
            </p>
          </div>

          <fieldset className="space-y-px px-7 pt-5">
            <legend className="label mb-2">Provider</legend>
            {[{ id: "off", label: "Off", note: "Checklist only. Nothing leaves this computer.", local: true } as const, ...presets].map(
              (option) => (
                <label
                  key={option.id}
                  className={`flex cursor-pointer items-baseline gap-3 rounded-[3px] px-3 py-2 text-[13px] ${
                    draft.provider === option.id ? "bg-desk" : "hover:bg-desk/60"
                  }`}
                >
                  <input
                    type="radio"
                    name="provider"
                    value={option.id}
                    checked={draft.provider === option.id}
                    onChange={() => choose(option.id)}
                    className="translate-y-[1px] accent-ink"
                  />
                  <span className="min-w-0">
                    <span className="font-medium">{option.label}</span>
                    {option.id !== "off" && (
                      <span className="ml-2 text-[12px] text-muted">
                        {option.local ? "on this computer" : option.id === "other" ? "any OpenAI-format service" : "cloud, your own key"}
                      </span>
                    )}
                    {draft.provider === option.id && option.note && (
                      <span className="mt-0.5 block text-[12px] leading-snug text-muted">{option.note}</span>
                    )}
                  </span>
                </label>
              ),
            )}
          </fieldset>

          {draft.provider !== "off" && preset && (
            <div className="space-y-4 px-7 pt-5">
              {preset.needs_key || preset.id === "other" ? (
                <div>
                  <label className="mb-1.5 block text-[13px] font-medium" htmlFor="ai-key">
                    API key {preset.needs_key ? "" : <span className="font-normal text-muted">(if the service needs one)</span>}
                  </label>
                  {editingKey ? (
                    <input
                      id="ai-key"
                      type="password"
                      autoComplete="off"
                      spellCheck={false}
                      value={key}
                      onChange={(e) => setKey(e.target.value.trim())}
                      placeholder={`Your ${preset.label} key`}
                      className={`${inputClass} font-mono`}
                    />
                  ) : (
                    <div className="flex items-center gap-3">
                      <span className="font-mono text-[13px]">{maskKey(key)}</span>
                      <button type="button" onClick={() => { setKey(""); setEditingKey(true); }} className="text-[13px] underline decoration-hairline underline-offset-4 hover:decoration-ink">
                        Replace
                      </button>
                    </div>
                  )}
                  <label className="mt-2 flex items-center gap-2 text-[12px] text-muted">
                    <input
                      type="checkbox"
                      checked={draft.remember}
                      onChange={(e) => setDraft({ ...draft, remember: e.target.checked })}
                      className="accent-ink"
                    />
                    Remember the key on this device (otherwise it is forgotten when this tab closes)
                  </label>
                </div>
              ) : null}

              {preset.address_editable && (
                <div>
                  <label className="mb-1.5 block text-[13px] font-medium" htmlFor="ai-url">Address</label>
                  <input
                    id="ai-url"
                    value={draft.baseUrl}
                    onChange={(e) => setDraft({ ...draft, baseUrl: e.target.value.trim() })}
                    placeholder="https://… or http://localhost:…"
                    className={`${inputClass} font-mono`}
                  />
                </div>
              )}

              <div>
                <div className="mb-1.5 flex items-baseline justify-between">
                  <label className="text-[13px] font-medium" htmlFor="ai-model">Model</label>
                  <button
                    type="button"
                    onClick={loadModels}
                    disabled={working || (preset.needs_key && !key)}
                    className="text-[12px] underline decoration-hairline underline-offset-4 hover:decoration-ink disabled:no-underline disabled:opacity-40"
                  >
                    Load models
                  </button>
                </div>
                {models.length ? (
                  <select
                    id="ai-model"
                    value={draft.model}
                    onChange={(e) => setDraft({ ...draft, model: e.target.value })}
                    className={`${inputClass} font-mono`}
                  >
                    {models.map((m) => (
                      <option key={m} value={m}>
                        {m}
                      </option>
                    ))}
                  </select>
                ) : (
                  <input
                    id="ai-model"
                    value={draft.model}
                    onChange={(e) => setDraft({ ...draft, model: e.target.value.trim() })}
                    placeholder={preset.default_model ?? "Load the list, or type the model name"}
                    className={`${inputClass} font-mono`}
                  />
                )}
                <p className="mt-1.5 text-[12px] leading-snug text-muted">
                  Results depend on the model. Larger models catch more; small local models may miss nuance.
                </p>
              </div>

              <label className="flex items-start gap-2 text-[13px]">
                <input
                  type="checkbox"
                  checked={draft.scope === "all"}
                  onChange={(e) => setDraft({ ...draft, scope: e.target.checked ? "all" : "verify" })}
                  className="mt-[3px] accent-ink"
                />
                <span>
                  Also let the AI read the judgment checks
                  <span className="block text-[12px] text-muted">
                    About 20–40 more requests per draft. Without it, those checks stay on your list to read yourself.
                  </span>
                </span>
              </label>

              {cloud && (
                <label className="flex items-start gap-2 border-l-2 border-review bg-desk/60 py-2 pr-3 pl-3 text-[13px] leading-snug">
                  <input
                    type="checkbox"
                    checked={draft.consent}
                    onChange={(e) => setDraft({ ...draft, consent: e.target.checked })}
                    className="mt-[3px] accent-ink"
                  />
                  <span>
                    I understand that drafts will be sent to <b className="font-medium">{preset.label}</b> under my
                    own account, and that I have checked {preset.label}&rsquo;s terms on how it uses and stores data.
                    Usage is billed to my account.
                  </span>
                </label>
              )}

              <div className="flex items-baseline gap-4">
                <button
                  type="button"
                  onClick={test}
                  disabled={working || !canTest}
                  className="h-8 shrink-0 whitespace-nowrap rounded-[3px] border border-ink px-3 text-[13px] hover:bg-desk disabled:cursor-not-allowed disabled:border-hairline disabled:text-faint"
                >
                  Test connection
                </button>
                {status && <p role="status" className={`min-w-0 text-[12.5px] leading-snug ${TONE[status.tone]}`}>{status.text}</p>}
              </div>
            </div>
          )}

          <div className="mt-6 flex items-center justify-between gap-4 border-t border-hairline px-7 py-4">
            <button
              type="button"
              onClick={() => onSave(AI_OFF, "")}
              className="text-[13px] text-muted underline decoration-hairline underline-offset-4 hover:text-ink hover:decoration-ink"
            >
              Turn off and forget the key
            </button>
            <div className="flex items-center gap-3">
              <button type="button" onClick={onClose} className="h-9 px-3 text-[13px] hover:underline">
                Cancel
              </button>
              <button
                type="submit"
                disabled={!canSave}
                className="h-9 rounded-[3px] bg-ink px-4 text-[13px] font-medium text-paper hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-30"
              >
                Save
              </button>
            </div>
          </div>
        </form>
      </div>
    </div>
  );
}
