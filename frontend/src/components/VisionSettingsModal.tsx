import { useEffect, useState } from "react";
import { CheckCircle2, Cpu, Download, Loader2, Sparkles, X } from "lucide-react";
import { api } from "../api/client";
import type { VisionStatus } from "../types";

interface VisionSettingsModalProps {
  open: boolean;
  onClose: () => void;
  onUpdated: (status: VisionStatus) => void;
}

export function VisionSettingsModal({ open, onClose, onUpdated }: VisionSettingsModalProps) {
  const [status, setStatus] = useState<VisionStatus | null>(null);
  const [mode, setMode] = useState<"auto" | "local_hf" | "ollama" | "api" | "paddle_only">("auto");
  const [hfModelId, setHfModelId] = useState("Qwen/Qwen3-VL-2B-Instruct");
  const [ollamaUrl, setOllamaUrl] = useState("http://127.0.0.1:11434");
  const [ollamaModel, setOllamaModel] = useState("qwen3-vl:2b");
  const [apiBaseUrl, setApiBaseUrl] = useState("");
  const [apiKey, setApiKey] = useState("");
  const [apiModel, setApiModel] = useState("Qwen/Qwen3-VL-8B-Instruct");
  const [enableSamples, setEnableSamples] = useState(true);
  const [enableAssignments, setEnableAssignments] = useState(true);

  const [saving, setSaving] = useState(false);
  const [downloading, setDownloading] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    api
      .getVisionStatus()
      .then((s) => {
        setStatus(s);
        setMode(s.config.mode);
        setHfModelId(s.config.hf_model_id);
        setOllamaUrl(s.config.ollama_url);
        setOllamaModel(s.config.ollama_model);
        setApiBaseUrl(s.config.api_base_url);
        setApiModel(s.config.api_model);
        setEnableSamples(s.config.enable_qwen_for_samples);
        setEnableAssignments(s.config.enable_qwen_for_assignments);
      })
      .catch((e) => setErr(e.message));
  }, [open]);

  if (!open) return null;

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setErr(null);
    setMsg(null);
    try {
      const payload: Record<string, any> = {
        mode,
        hf_model_id: hfModelId,
        ollama_url: ollamaUrl,
        ollama_model: ollamaModel,
        api_base_url: apiBaseUrl,
        api_model: apiModel,
        enable_qwen_for_samples: enableSamples,
        enable_qwen_for_assignments: enableAssignments,
      };
      if (apiKey.trim()) payload.api_key = apiKey.trim();
      const updated = await api.updateVisionConfig(payload);
      setStatus(updated);
      onUpdated(updated);
      setMsg("Saved Vision AI configuration.");
    } catch (e: any) {
      setErr(e.message);
    } finally {
      setSaving(false);
    }
  };

  const handleDownloadLocal = async () => {
    setDownloading(true);
    setErr(null);
    setMsg(null);
    try {
      const res = await api.downloadLocalQwen();
      setStatus(res.vision);
      onUpdated(res.vision);
      setMsg(`Downloaded & cached ${res.model_id} in ${res.cache_dir}`);
    } catch (e: any) {
      setErr(e.message);
    } finally {
      setDownloading(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4 backdrop-blur-xs">
      <div className="w-full max-w-xl rounded-2xl border border-[#E7E5E0] bg-white shadow-2xl overflow-hidden">
        <div className="flex items-center justify-between border-b border-[#E7E5E0] px-6 py-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-indigo-50 text-indigo-900">
              <Cpu className="h-5 w-5" />
            </div>
            <div>
              <h2 className="font-serif-display text-xl font-semibold text-[#1A1917]">
                Vision AI Engine (OpenCV + PaddleOCR + Qwen3-VL)
              </h2>
              <p className="text-xs text-[#6B6860]">
                Configure high-precision handwriting transcription & assignment OCR
              </p>
            </div>
          </div>
          <button
            onClick={onClose}
            className="rounded-lg p-1.5 text-[#6B6860] hover:bg-[#F3F1EC] cursor-pointer"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <form onSubmit={handleSave} className="p-6 space-y-4 max-h-[78vh] overflow-y-auto">
          {status && (
            <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3">
              <div className="rounded-xl border border-[#ECEAE4] bg-[#FAF9F6] p-2.5">
                <div className="text-[10px] uppercase text-[#6B6860]">OpenCV + PaddleOCR</div>
                <div className="mt-0.5 flex items-center gap-1 text-xs font-semibold text-emerald-800">
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  <span>{status.paddleocr_ready ? "Ready" : "Unavailable"}</span>
                </div>
              </div>
              <div className="rounded-xl border border-[#ECEAE4] bg-[#FAF9F6] p-2.5">
                <div className="text-[10px] uppercase text-[#6B6860]">Active Qwen3-VL</div>
                <div className="mt-0.5 truncate text-xs font-semibold text-indigo-900">
                  {status.active_qwen_backend === "paddle_only"
                    ? "Not cached/configured"
                    : status.active_qwen_backend}
                </div>
              </div>
              <div className="rounded-xl border border-[#ECEAE4] bg-[#FAF9F6] p-2.5 col-span-2 sm:col-span-1">
                <div className="text-[10px] uppercase text-[#6B6860]">Compute</div>
                <div className="mt-0.5 truncate text-xs font-semibold text-[#1A1917]">
                  {status.cuda_available ? status.gpu_name || "CUDA GPU" : "CPU Mode"}
                </div>
              </div>
            </div>
          )}

          {err && (
            <div className="rounded-xl border border-red-200 bg-red-50 px-3.5 py-2.5 text-xs text-red-800">
              {err}
            </div>
          )}
          {msg && (
            <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-3.5 py-2.5 text-xs text-emerald-900">
              {msg}
            </div>
          )}

          <div>
            <label className="block text-xs font-semibold text-[#1A1917] mb-1">
              Qwen3-VL Backend Mode
            </label>
            <select
              value={mode}
              onChange={(e) => setMode(e.target.value as any)}
              className="w-full rounded-xl border border-[#DCD9D0] bg-[#FAF9F6] px-3 py-2 text-sm text-[#1A1917]"
            >
              <option value="auto">Auto (API → Ollama → Local Qwen3-VL → PaddleOCR)</option>
              <option value="local_hf">Local HuggingFace (Qwen/Qwen3-VL-2B-Instruct on D:\)</option>
              <option value="ollama">Local Ollama (qwen3-vl:2b / qwen3-vl:4b)</option>
              <option value="api">Cloud OpenAI-Compatible API (DashScope / OpenRouter)</option>
              <option value="paddle_only">Fast Mode (OpenCV + PaddleOCR only)</option>
            </select>
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label className="block text-[11px] font-medium text-[#57544D] mb-1">
                Local HuggingFace Model ID
              </label>
              <input
                type="text"
                value={hfModelId}
                onChange={(e) => setHfModelId(e.target.value)}
                className="w-full rounded-xl border border-[#DCD9D0] bg-[#FAF9F6] px-3 py-1.5 text-xs"
              />
            </div>
            <div className="flex items-end">
              <button
                type="button"
                onClick={handleDownloadLocal}
                disabled={downloading}
                className="flex w-full items-center justify-center gap-1.5 rounded-xl border border-indigo-200 bg-indigo-50 px-3 py-2 text-xs font-semibold text-indigo-900 hover:bg-indigo-100 cursor-pointer disabled:opacity-60"
              >
                {downloading ? (
                  <>
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    <span>Downloading Qwen3-VL-2B...</span>
                  </>
                ) : (
                  <>
                    <Download className="h-3.5 w-3.5" />
                    <span>
                      {status?.qwen_hf_cached ? "Local Model Cached ✓" : "Download Local Qwen3-VL-2B"}
                    </span>
                  </>
                )}
              </button>
            </div>
          </div>

          <div className="grid gap-3 sm:grid-cols-2 border-t border-[#ECEAE4] pt-3">
            <div>
              <label className="block text-[11px] font-medium text-[#57544D] mb-1">
                Ollama Base URL
              </label>
              <input
                type="text"
                value={ollamaUrl}
                onChange={(e) => setOllamaUrl(e.target.value)}
                className="w-full rounded-xl border border-[#DCD9D0] bg-[#FAF9F6] px-3 py-1.5 text-xs"
              />
            </div>
            <div>
              <label className="block text-[11px] font-medium text-[#57544D] mb-1">
                Ollama Model Tag
              </label>
              <input
                type="text"
                value={ollamaModel}
                onChange={(e) => setOllamaModel(e.target.value)}
                className="w-full rounded-xl border border-[#DCD9D0] bg-[#FAF9F6] px-3 py-1.5 text-xs"
              />
            </div>
          </div>

          <div className="space-y-2.5 border-t border-[#ECEAE4] pt-3">
            <div className="text-[11px] font-semibold uppercase tracking-wider text-[#8A867E]">
              Optional Cloud Qwen3-VL API (OpenAI-Compatible)
            </div>
            <div className="grid gap-2.5 sm:grid-cols-2">
              <input
                type="text"
                placeholder="Base URL (e.g., https://openrouter.ai/api/v1)"
                value={apiBaseUrl}
                onChange={(e) => setApiBaseUrl(e.target.value)}
                className="rounded-xl border border-[#DCD9D0] bg-[#FAF9F6] px-3 py-1.5 text-xs"
              />
              <input
                type="text"
                placeholder="Model (e.g., Qwen/Qwen3-VL-8B-Instruct)"
                value={apiModel}
                onChange={(e) => setApiModel(e.target.value)}
                className="rounded-xl border border-[#DCD9D0] bg-[#FAF9F6] px-3 py-1.5 text-xs"
              />
            </div>
            <input
              type="password"
              placeholder={
                status?.api_configured
                  ? "API Key saved (leave blank to keep existing)"
                  : "API Key (optional)"
              }
              value={apiKey}
              onChange={(e) => setApiKey(e.target.value)}
              className="w-full rounded-xl border border-[#DCD9D0] bg-[#FAF9F6] px-3 py-1.5 text-xs"
            />
          </div>

          <div className="flex flex-wrap gap-4 border-t border-[#ECEAE4] pt-3 text-xs text-[#57544D]">
            <label className="flex items-center gap-2 cursor-pointer">
              <input
                type="checkbox"
                checked={enableSamples}
                onChange={(e) => setEnableSamples(e.target.checked)}
                className="accent-indigo-900"
              />
              <span>Use Qwen3-VL for sample handwriting refinement</span>
            </label>
            <label className="flex items-center gap-2 cursor-pointer">
              <input
                type="checkbox"
                checked={enableAssignments}
                onChange={(e) => setEnableAssignments(e.target.checked)}
                className="accent-indigo-900"
              />
              <span>Use Qwen3-VL for assignment image/PDF text</span>
            </label>
          </div>

          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={onClose}
              className="rounded-xl border border-[#DCD9D0] px-4 py-2 text-xs font-medium text-[#57544D] cursor-pointer"
            >
              Close
            </button>
            <button
              type="submit"
              disabled={saving}
              className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-900 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-800 cursor-pointer"
            >
              {saving ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Sparkles className="h-3.5 w-3.5" />}
              <span>Save Vision Settings</span>
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
