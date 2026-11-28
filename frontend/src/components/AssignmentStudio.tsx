import { useRef, useState } from "react";
import {
  ArrowDown,
  ArrowUp,
  FileUp,
  Highlighter,
  Loader2,
  Plus,
  Sparkles,
  Trash2,
  Type,
  Wand2,
} from "lucide-react";
import { api } from "../api/client";
import type { BlockType, ContentBlock, PenStyle, RenderSettings } from "../types";
import { CustomizationPanel } from "./CustomizationPanel";

interface AssignmentStudioProps {
  title: string;
  rawText: string;
  blocks: ContentBlock[];
  settings: RenderSettings;
  generating: boolean;
  onChangeTitle: (t: string) => void;
  onChangeRawText: (t: string) => void;
  onChangeBlocks: (b: ContentBlock[]) => void;
  onChangeSettings: (s: RenderSettings) => void;
  onSourceMeta: (type: "paste" | "pdf" | "docx" | "image", filename: string) => void;
  onGenerate: () => void;
}

const SAMPLE_ASSIGNMENT = `# Assignment 1: Laws of Thermodynamics

Q1. State and explain the First Law of Thermodynamics.
The First Law of Thermodynamics is a version of the law of conservation of energy, adapted for thermodynamic processes. **Energy can neither be created nor destroyed; it can only be transformed from one form to another.**

Important: Mathematically, it is expressed as dU = dQ - dW, where dU is the change in internal energy.

Example: ==In a steam engine, thermal energy from burning fuel is converted into mechanical work.==

## Key Applications
- Heat engines and power generation plants
- Refrigerators and heat pump cycles
- Biological metabolic energy conversion`;

export function AssignmentStudio({
  title,
  rawText,
  blocks,
  settings,
  generating,
  onChangeTitle,
  onChangeRawText,
  onChangeBlocks,
  onChangeSettings,
  onSourceMeta,
  onGenerate,
}: AssignmentStudioProps) {
  const [inputMode, setInputMode] = useState<"paste" | "upload">("paste");
  const [parsing, setParsing] = useState(false);
  const [ocrEngine, setOcrEngine] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const penMap = Object.fromEntries(settings.pen_palette.map((p) => [p.id, p])) as Record<string, PenStyle>;

  const handleParseText = async (textToParse = rawText) => {
    if (!textToParse.trim()) return;
    setParsing(true);
    setError(null);
    try {
      const res = await api.parseText(textToParse);
      onChangeBlocks(res.blocks);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setParsing(false);
    }
  };

  const handleUploadFile = async (file: File) => {
    setParsing(true);
    setError(null);
    try {
      const res = await api.parseUpload(file);
      onChangeTitle(res.title || title);
      onChangeRawText(res.raw_text);
      onChangeBlocks(res.blocks);
      onSourceMeta(res.source_type, res.source_filename);
      setOcrEngine(res.ocr_engine || null);
      setInputMode("paste");
    } catch (err: any) {
      setError(err.message || "Failed to extract text from uploaded file.");
    } finally {
      setParsing(false);
    }
  };

  const handleLoadSample = async () => {
    onChangeTitle("Thermodynamics Assignment 1");
    onChangeRawText(SAMPLE_ASSIGNMENT);
    onSourceMeta("paste", "");
    await handleParseText(SAMPLE_ASSIGNMENT);
  };

  const updateBlockText = (idx: number, newText: string) => {
    const next = [...blocks];
    const b = next[idx];
    const defaultPen = b.spans[0]?.pen_id || "blue";
    const hl = b.spans[0]?.highlight || false;
    next[idx] = {
      ...b,
      spans: [{ text: newText, pen_id: defaultPen, highlight: hl, bold: b.type === "heading" || b.type === "subheading" }],
    };
    onChangeBlocks(next);
  };

  const setBlockPen = (idx: number, penId: string) => {
    const next = [...blocks];
    const b = next[idx];
    next[idx] = {
      ...b,
      spans: b.spans.map((sp) => ({
        ...sp,
        pen_id: penId,
        highlight: penId === "green" ? sp.highlight : false,
      })),
    };
    onChangeBlocks(next);
  };

  const toggleBlockHighlight = (idx: number) => {
    const next = [...blocks];
    const b = next[idx];
    const currentlyHl = b.spans.some((s) => s.highlight);
    next[idx] = {
      ...b,
      spans: b.spans.map((sp) => ({
        ...sp,
        highlight: !currentlyHl,
        highlight_color: "#FEF08A",
      })),
    };
    onChangeBlocks(next);
  };

  const setBlockType = (idx: number, bType: BlockType) => {
    const next = [...blocks];
    const autoPen =
      bType === "heading" || bType === "subheading"
        ? "black"
        : bType === "important"
        ? "red"
        : bType === "quote"
        ? "green"
        : "blue";
    next[idx] = {
      ...next[idx],
      type: bType,
      indent_level: bType === "bullet" ? 1 : 0,
      spans: next[idx].spans.map((sp) => ({ ...sp, pen_id: autoPen })),
    };
    onChangeBlocks(next);
  };

  const moveBlock = (idx: number, dir: -1 | 1) => {
    const target = idx + dir;
    if (target < 0 || target >= blocks.length) return;
    const next = [...blocks];
    [next[idx], next[target]] = [next[target], next[idx]];
    onChangeBlocks(next);
  };

  const deleteBlock = (idx: number) => {
    onChangeBlocks(blocks.filter((_, i) => i !== idx));
  };

  const addBlock = (bType: BlockType = "paragraph") => {
    const pen =
      bType === "heading"
        ? "black"
        : bType === "important"
        ? "red"
        : bType === "quote"
        ? "green"
        : "blue";
    onChangeBlocks([
      ...blocks,
      {
        id: Math.random().toString(36).slice(2, 10),
        type: bType,
        indent_level: bType === "bullet" ? 1 : 0,
        spans: [{ text: bType === "bullet" ? "• New bullet point" : "New line of text...", pen_id: pen }],
      },
    ]);
  };

  const insertSyntax = (snippet: string) => {
    const next = rawText ? `${rawText}\n${snippet}` : snippet;
    onChangeRawText(next);
  };

  return (
    <div className="grid gap-6 lg:grid-cols-12">
      {/* Left 7 cols: Assignment Input + Pen-Color Block Editor */}
      <div className="space-y-6 lg:col-span-7">
        {/* Input Card */}
        <div className="rounded-2xl border border-[#E7E5E0] bg-white p-6 shadow-2xs">
          <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
            <div className="flex-1 min-w-[200px]">
              <label className="block text-[11px] font-semibold uppercase tracking-wider text-[#6B6860] mb-1">
                Assignment Title
              </label>
              <input
                type="text"
                value={title}
                onChange={(e) => onChangeTitle(e.target.value)}
                placeholder="e.g., Physics Assignment 2"
                className="w-full rounded-xl border border-[#DCD9D0] bg-[#FAF9F6] px-3.5 py-2 text-sm font-semibold text-[#1A1917] focus:border-indigo-700 focus:outline-none"
              />
            </div>

            <div className="flex items-center gap-1.5 rounded-xl bg-[#F3F1EC] p-1 self-end">
              <button
                type="button"
                onClick={() => setInputMode("paste")}
                className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium cursor-pointer ${
                  inputMode === "paste" ? "bg-white text-[#1A1917] shadow-2xs" : "text-[#6B6860]"
                }`}
              >
                <Type className="h-3.5 w-3.5" /> Paste Text
              </button>
              <button
                type="button"
                onClick={() => setInputMode("upload")}
                className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium cursor-pointer ${
                  inputMode === "upload" ? "bg-white text-[#1A1917] shadow-2xs" : "text-[#6B6860]"
                }`}
              >
                <FileUp className="h-3.5 w-3.5" /> Upload PDF / DOCX / Img
              </button>
            </div>
          </div>

          {error && (
            <div className="mb-4 rounded-xl border border-red-200 bg-red-50 px-4 py-2.5 text-xs text-red-800">
              {error}
            </div>
          )}
          {ocrEngine && (
            <div className="mb-4 rounded-xl border border-indigo-200 bg-indigo-50/70 px-3.5 py-2 text-xs text-indigo-900">
              Extracted using <span className="font-semibold">{ocrEngine}</span>
            </div>
          )}

          {inputMode === "upload" ? (
            <div
              onClick={() => fileInputRef.current?.click()}
              onDragOver={(e) => e.preventDefault()}
              onDrop={(e) => {
                e.preventDefault();
                if (e.dataTransfer.files?.[0]) handleUploadFile(e.dataTransfer.files[0]);
              }}
              className="flex flex-col items-center justify-center rounded-2xl border-2 border-dashed border-[#D6D3CD] bg-[#FAF9F6] p-8 text-center hover:border-indigo-400 cursor-pointer"
            >
              <input
                ref={fileInputRef}
                type="file"
                accept=".pdf,.docx,.txt,.md,image/*"
                className="hidden"
                onChange={(e) => {
                  if (e.target.files?.[0]) handleUploadFile(e.target.files[0]);
                  e.target.value = "";
                }}
              />
              {parsing ? (
                <>
                  <Loader2 className="h-9 w-9 animate-spin text-indigo-800 mb-2" />
                  <p className="text-sm font-semibold text-[#1A1917]">Extracting assignment content & semantic colors...</p>
                </>
              ) : (
                <>
                  <FileUp className="h-9 w-9 text-indigo-800 mb-2" />
                  <p className="text-sm font-semibold text-[#1A1917]">
                    Drop your assignment file here, or click to upload
                  </p>
                  <p className="mt-1 text-xs text-[#6B6860]">
                    Supports PDF (including scanned PDFs), DOCX, PNG/JPG images, and TXT
                  </p>
                </>
              )}
            </div>
          ) : (
            <div>
              {/* Quick Formatting Bar */}
              <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-1.5">
                  <button
                    type="button"
                    onClick={() => insertSyntax("# Heading Title")}
                    className="rounded-lg border border-[#DCD9D0] bg-[#FAF9F6] px-2.5 py-1 text-[11px] font-medium text-[#18181B] hover:bg-stone-200/60 cursor-pointer"
                  >
                    + Black Heading
                  </button>
                  <button
                    type="button"
                    onClick={() => insertSyntax("**Important key point here**")}
                    className="rounded-lg border border-red-200 bg-red-50 px-2.5 py-1 text-[11px] font-medium text-red-800 hover:bg-red-100 cursor-pointer"
                  >
                    + Red Important
                  </button>
                  <button
                    type="button"
                    onClick={() => insertSyntax("==Highlighted example or note==")}
                    className="rounded-lg border border-emerald-200 bg-emerald-50 px-2.5 py-1 text-[11px] font-medium text-emerald-800 hover:bg-emerald-100 cursor-pointer"
                  >
                    + Green Highlight
                  </button>
                </div>
                <button
                  type="button"
                  onClick={handleLoadSample}
                  className="text-xs font-medium text-indigo-800 hover:underline cursor-pointer"
                >
                  Load Sample Assignment
                </button>
              </div>

              <textarea
                rows={7}
                value={rawText}
                onChange={(e) => onChangeRawText(e.target.value)}
                placeholder="Paste your assignment here... Use # for black headings, **text** for red important points, ==text== for green highlights, or [black]/[blue]/[red]/[green] tags."
                className="w-full rounded-xl border border-[#DCD9D0] bg-[#FAF9F6] p-3.5 text-sm text-[#1A1917] leading-relaxed focus:border-indigo-700 focus:outline-none"
              />

              <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
                <span className="text-[11px] text-[#6B6860]">
                  Tip: Click "Auto-Colorize Blocks" after editing raw text to refresh the pen-color blocks below.
                </span>
                <button
                  type="button"
                  onClick={() => handleParseText(rawText)}
                  disabled={parsing || !rawText.trim()}
                  className="inline-flex items-center gap-1.5 rounded-xl border border-[#DCD9D0] bg-white px-3.5 py-2 text-xs font-semibold text-[#1A1917] hover:bg-[#FAF9F6] disabled:opacity-50 cursor-pointer"
                >
                  {parsing ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Wand2 className="h-3.5 w-3.5 text-indigo-800" />}
                  <span>Auto-Colorize Blocks</span>
                </button>
              </div>
            </div>
          )}
        </div>

        {/* Structured Pen-Color Block Editor */}
        <div className="rounded-2xl border border-[#E7E5E0] bg-white p-6 shadow-2xs">
          <div className="flex flex-wrap items-center justify-between gap-2 mb-4">
            <div>
              <h3 className="text-base font-semibold text-[#1A1917]">
                Pen Color & Content Blocks ({blocks.filter((b) => b.type !== "spacer").length})
              </h3>
              <p className="text-xs text-[#6B6860]">
                Fine-tune each line's pen color (Black headings, Blue text, Red important, Green highlights) before generating.
              </p>
            </div>
            <button
              type="button"
              onClick={() => addBlock("paragraph")}
              className="inline-flex items-center gap-1 rounded-xl border border-[#DCD9D0] bg-[#FAF9F6] px-3 py-1.5 text-xs font-medium text-[#1A1917] hover:bg-stone-100 cursor-pointer"
            >
              <Plus className="h-3.5 w-3.5" /> Add Line
            </button>
          </div>

          {blocks.length === 0 ? (
            <div className="rounded-xl border border-[#ECEAE4] bg-[#FAF9F6] p-6 text-center text-xs text-[#6B6860]">
              Paste or upload an assignment above to see your color-coded blocks here.
            </div>
          ) : (
            <div className="space-y-2.5 max-h-[520px] overflow-y-auto pr-1">
              {blocks.map((block, idx) => {
                if (block.type === "spacer") {
                  return (
                    <div
                      key={block.id}
                      className="flex items-center justify-between rounded-lg border border-dashed border-[#E2DFD7] px-3 py-1 text-[11px] text-[#8A867E]"
                    >
                      <span>Blank line spacing</span>
                      <button
                        type="button"
                        onClick={() => deleteBlock(idx)}
                        className="hover:text-red-700 cursor-pointer"
                      >
                        Remove
                      </button>
                    </div>
                  );
                }

                const primaryPenId = block.spans[0]?.pen_id || "blue";
                const primaryColor = penMap[primaryPenId]?.color || "#163F94";
                const isHl = block.spans.some((s) => s.highlight);
                const fullText = block.spans.map((s) => s.text).join("");

                return (
                  <div
                    key={block.id}
                    className="rounded-xl border border-[#E7E5E0] bg-[#FAF9F6] p-3 space-y-2"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-1.5">
                        <select
                          value={block.type}
                          onChange={(e) => setBlockType(idx, e.target.value as BlockType)}
                          className="rounded-lg border border-[#DCD9D0] bg-white px-2 py-1 text-[11px] font-medium text-[#1A1917]"
                        >
                          <option value="heading">Heading</option>
                          <option value="subheading">Subheading / Q</option>
                          <option value="paragraph">Body Text</option>
                          <option value="bullet">Bullet</option>
                          <option value="important">Important</option>
                          <option value="quote">Note / Example</option>
                        </select>

                        {/* Pen Color Swatches */}
                        <div className="flex items-center gap-1 pl-1">
                          {settings.pen_palette.map((pen) => (
                            <button
                              key={pen.id}
                              type="button"
                              onClick={() => setBlockPen(idx, pen.id)}
                              title={`${pen.label} (${pen.role})`}
                              className={`h-5 w-5 rounded-full border transition-transform cursor-pointer ${
                                primaryPenId === pen.id
                                  ? "scale-110 ring-2 ring-offset-1 ring-indigo-700 border-white"
                                  : "border-black/15 opacity-75 hover:opacity-100"
                              }`}
                              style={{ backgroundColor: pen.color }}
                            />
                          ))}
                          <button
                            type="button"
                            onClick={() => toggleBlockHighlight(idx)}
                            title="Toggle marker highlight behind text"
                            className={`ml-1 rounded-md p-1 text-[11px] border cursor-pointer ${
                              isHl
                                ? "border-amber-300 bg-amber-100 text-amber-900"
                                : "border-[#DCD9D0] bg-white text-[#6B6860]"
                            }`}
                          >
                            <Highlighter className="h-3 w-3" />
                          </button>
                        </div>
                      </div>

                      <div className="flex items-center gap-1">
                        <button
                          type="button"
                          onClick={() => moveBlock(idx, -1)}
                          className="rounded p-1 text-[#6B6860] hover:bg-white cursor-pointer"
                        >
                          <ArrowUp className="h-3.5 w-3.5" />
                        </button>
                        <button
                          type="button"
                          onClick={() => moveBlock(idx, 1)}
                          className="rounded p-1 text-[#6B6860] hover:bg-white cursor-pointer"
                        >
                          <ArrowDown className="h-3.5 w-3.5" />
                        </button>
                        <button
                          type="button"
                          onClick={() => deleteBlock(idx)}
                          className="rounded p-1 text-[#6B6860] hover:bg-red-50 hover:text-red-700 cursor-pointer"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    </div>

                    <textarea
                      rows={fullText.length > 100 ? 3 : 1}
                      value={fullText}
                      onChange={(e) => updateBlockText(idx, e.target.value)}
                      style={{ color: primaryColor }}
                      className={`w-full rounded-lg border border-[#E2DFD7] bg-white px-3 py-1.5 text-sm focus:border-indigo-700 focus:outline-none ${
                        isHl ? "bg-yellow-50/80" : ""
                      } ${block.type === "heading" ? "font-semibold" : ""}`}
                    />
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>

      {/* Right 5 cols: Customization Panel + Generate Button */}
      <div className="space-y-5 lg:col-span-5">
        <button
          type="button"
          onClick={onGenerate}
          disabled={generating || (blocks.length === 0 && !rawText.trim())}
          className="flex w-full items-center justify-center gap-2.5 rounded-2xl bg-indigo-900 px-6 py-4 text-base font-semibold text-white shadow-md hover:bg-indigo-800 disabled:opacity-50 transition-all cursor-pointer"
        >
          {generating ? (
            <>
              <Loader2 className="h-5 w-5 animate-spin" />
              <span>Writing Handwritten Pages...</span>
            </>
          ) : (
            <>
              <Sparkles className="h-5 w-5" />
              <span>Generate Handwritten Assignment</span>
            </>
          )}
        </button>

        <CustomizationPanel settings={settings} onChange={onChangeSettings} />
      </div>
    </div>
  );
}
