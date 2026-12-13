"use client";

import { useCallback, useEffect, useState } from "react";
import {
  type AIConfig,
  type ProviderPreset,
  AI_OFF,
  isActive,
  loadConfig,
  loadKey,
  saveConfig,
  saveKey,
} from "@/lib/ai";
import { type CheckInput, type CheckResponse, downloadReport, getJson, runCheck } from "@/lib/api";
import { AISettings } from "./AISettings";
import { CheckForm } from "./CheckForm";
import { Results } from "./Results";

export const FOOTER =
  "Retractless is a pre-check tool, not legal or professional advice. A qualified person and legal counsel must review all disclosure.";

const EMPTY: CheckInput = { text: "", file: null, answers: {} };

export function CheckApp() {
  const [draft, setDraft] = useState<CheckInput>(EMPTY);
  const [result, setResult] = useState<CheckResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [presets, setPresets] = useState<ProviderPreset[]>([]);
  const [aiConfig, setAiConfig] = useState<AIConfig>(AI_OFF);
  const [aiKey, setAiKey] = useState("");
  const [settingsOpen, setSettingsOpen] = useState(false);

  useEffect(() => {
    // Browser storage is only readable after mount.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setAiConfig(loadConfig());
    setAiKey(loadKey());
    getJson<ProviderPreset[]>("/api/ai/providers").then(setPresets).catch(() => setPresets([]));
  }, []);

  const preset = presets.find((p) => p.id === aiConfig.provider);
  const aiOn = isActive(aiConfig, preset);

  function saveSettings(config: AIConfig, key: string) {
    setAiConfig(config);
    setAiKey(key);
    saveConfig(config);
    saveKey(config.provider === "off" ? "" : key, config.remember);
    setSettingsOpen(false);
  }

  const closeSettings = useCallback(() => setSettingsOpen(false), []);

  async function submit() {
    setBusy(true);
    setError(null);
    try {
      setResult(await runCheck(draft, aiOn ? { config: aiConfig, key: aiKey } : undefined));
      window.scrollTo({ top: 0 });
    } catch (err) {
      setError(err instanceof Error ? err.message : "The check could not be completed.");
    } finally {
      setBusy(false);
    }
  }

  async function exportAs(format: "html" | "pdf" | "json") {
    try {
      if (result) await downloadReport(result, format);
    } catch (err) {
      setError(err instanceof Error ? err.message : "The report could not be downloaded.");
    }
  }

  return (
    <div className={`flex min-h-screen flex-col ${result ? "lg:h-screen lg:overflow-hidden" : ""}`}>
      <header className="border-b border-hairline bg-paper">
        <div className="mx-auto flex h-14 max-w-[1320px] items-center justify-between gap-6 px-6">
          <div className="flex items-baseline gap-4">
            <span className="font-serif text-[20px] tracking-[-0.01em]">Retractless</span>
            <span className="hidden text-[13px] text-muted md:inline">
              Disclosure pre-check for NI 43-101 and ASX Chapter 5 / JORC 2012
            </span>
          </div>
          <span className="hidden text-[12px] text-muted sm:inline">Advisory only · not a compliance opinion</span>
        </div>
      </header>

      <main className={result ? "flex flex-1 flex-col lg:min-h-0" : "flex-1"}>
        {result ? (
          <Results
            result={result}
            onExport={exportAs}
            onEdit={() => setResult(null)}
            error={error}
          />
        ) : (
          <CheckForm
            draft={draft}
            onChange={setDraft}
            onSubmit={submit}
            busy={busy}
            error={error}
            ai={{ on: aiOn, label: aiOn && preset ? `${preset.label} · ${aiConfig.model || preset.default_model}` : null }}
            onOpenAI={() => setSettingsOpen(true)}
          />
        )}
      </main>

      {settingsOpen && (
        <AISettings
          presets={presets}
          config={aiConfig}
          apiKey={aiKey}
          onSave={saveSettings}
          onClose={closeSettings}
        />
      )}

      <footer className="border-t border-hairline">
        <p className={`mx-auto max-w-[1320px] px-6 text-[12px] leading-relaxed text-muted ${result ? "py-3" : "py-5"}`}>
          {FOOTER}
        </p>
      </footer>
    </div>
  );
}
