import { FileText, Palette, SlidersHorizontal, Sparkles } from "lucide-react";
import type { PageStyle, PenStyle, RenderSettings } from "../types";

interface CustomizationPanelProps {
  settings: RenderSettings;
  onChange: (next: RenderSettings) => void;
}

const PAGE_STYLES: { id: PageStyle; name: string; desc: string; previewClass: string }[] = [
  { id: "ruled", name: "Classic Ruled", desc: "Blue lines + red margin", previewClass: "bg-[#FDFCF8] border-sky-200" },
  { id: "college_ruled", name: "College Ruled", desc: "Tighter lines", previewClass: "bg-[#FDFCF8] border-sky-300" },
  { id: "grid", name: "Graph Grid", desc: "5mm engineering grid", previewClass: "bg-[#FDFCF8] border-slate-300" },
  { id: "dotted", name: "Dot Grid", desc: "Bullet journal dots", previewClass: "bg-[#FDFCF8] border-stone-300" },
  { id: "blank", name: "Plain A4", desc: "Clean unruled paper", previewClass: "bg-white border-stone-200" },
  { id: "vintage", name: "Vintage Cream", desc: "Warm parchment grain", previewClass: "bg-[#F7EFDC] border-amber-300" },
];

export function CustomizationPanel({ settings, onChange }: CustomizationPanelProps) {
  const updatePen = (penId: string, patch: Partial<PenStyle>) => {
    onChange({
      ...settings,
      pen_palette: settings.pen_palette.map((p) => (p.id === penId ? { ...p, ...patch } : p)),
    });
  };

  return (
    <div className="space-y-6 rounded-2xl border border-[#E7E5E0] bg-white p-5 shadow-2xs">
      {/* Pen Colors */}
      <div>
        <div className="flex items-center gap-2 mb-3">
          <Palette className="h-4 w-4 text-indigo-800" />
          <h3 className="text-sm font-semibold text-[#1A1917]">Pen Colors & Roles</h3>
        </div>
        <div className="space-y-2.5">
          {settings.pen_palette.map((pen) => (
            <div
              key={pen.id}
              className="flex items-center justify-between gap-2 rounded-xl border border-[#ECEAE4] bg-[#FAF9F6] px-3 py-2"
            >
              <div className="flex items-center gap-2.5 min-w-0">
                <input
                  type="color"
                  value={pen.color}
                  onChange={(e) => updatePen(pen.id, { color: e.target.value })}
                  className="h-7 w-7 shrink-0 cursor-pointer rounded-lg border border-[#DCD9D0] bg-transparent p-0.5"
                />
                <div className="min-w-0">
                  <div className="truncate text-xs font-semibold text-[#1A1917]">{pen.label}</div>
                  <div className="truncate text-[11px] text-[#6B6860]">{pen.role}</div>
                </div>
              </div>
              <button
                type="button"
                onClick={() =>
                  updatePen(pen.id, { mode: pen.mode === "ink" ? "highlight" : "ink" })
                }
                className={`shrink-0 rounded-lg px-2 py-1 text-[11px] font-medium transition-colors cursor-pointer ${
                  pen.mode === "highlight"
                    ? "bg-amber-100 text-amber-900 border border-amber-300"
                    : "bg-white text-[#57544D] border border-[#DCD9D0]"
                }`}
                title="Toggle between colored pen ink and marker highlight"
              >
                {pen.mode === "highlight" ? "Highlighter" : "Pen Ink"}
              </button>
            </div>
          ))}
        </div>
      </div>

      {/* Notebook Page Style */}
      <div className="border-t border-[#ECEAE4] pt-5">
        <div className="flex items-center justify-between mb-3">
          <div className="flex items-center gap-2">
            <FileText className="h-4 w-4 text-indigo-800" />
            <h3 className="text-sm font-semibold text-[#1A1917]">Notebook Page Style</h3>
          </div>
          <select
            value={settings.page_size}
            onChange={(e) =>
              onChange({ ...settings, page_size: e.target.value as "a4" | "letter" })
            }
            className="rounded-lg border border-[#DCD9D0] bg-[#FAF9F6] px-2 py-1 text-xs font-medium text-[#1A1917]"
          >
            <option value="a4">A4 (210×297mm)</option>
            <option value="letter">US Letter</option>
          </select>
        </div>

        <div className="grid grid-cols-2 gap-2">
          {PAGE_STYLES.map((ps) => {
            const active = settings.page_style === ps.id;
            return (
              <button
                key={ps.id}
                type="button"
                onClick={() => onChange({ ...settings, page_style: ps.id })}
                className={`rounded-xl border p-2.5 text-left transition-all cursor-pointer ${
                  active
                    ? "border-indigo-900 bg-indigo-50/40 ring-1 ring-indigo-900"
                    : "border-[#E7E5E0] bg-white hover:bg-[#FAF9F6]"
                }`}
              >
                <div className={`mb-1.5 h-3 w-full rounded border ${ps.previewClass}`} />
                <div className="text-xs font-semibold text-[#1A1917]">{ps.name}</div>
                <div className="text-[10px] text-[#6B6860]">{ps.desc}</div>
              </button>
            );
          })}
        </div>
      </div>

      {/* Layout & Realism Sliders */}
      <div className="border-t border-[#ECEAE4] pt-5 space-y-3.5">
        <div className="flex items-center gap-2">
          <SlidersHorizontal className="h-4 w-4 text-indigo-800" />
          <h3 className="text-sm font-semibold text-[#1A1917]">Size, Spacing & Margins</h3>
        </div>

        <div>
          <div className="flex justify-between text-xs mb-1">
            <span className="text-[#57544D]">Handwriting Size</span>
            <span className="font-medium">{Math.round(settings.handwriting_size * 100)}%</span>
          </div>
          <input
            type="range"
            min={0.65}
            max={1.65}
            step={0.05}
            value={settings.handwriting_size}
            onChange={(e) =>
              onChange({ ...settings, handwriting_size: parseFloat(e.target.value) })
            }
            className="w-full accent-indigo-900"
          />
        </div>

        <div>
          <div className="flex justify-between text-xs mb-1">
            <span className="text-[#57544D]">Line Spacing</span>
            <span className="font-medium">{settings.line_spacing.toFixed(2)}×</span>
          </div>
          <input
            type="range"
            min={0.75}
            max={1.65}
            step={0.05}
            value={settings.line_spacing}
            onChange={(e) =>
              onChange({ ...settings, line_spacing: parseFloat(e.target.value) })
            }
            className="w-full accent-indigo-900"
          />
        </div>

        <div className="grid grid-cols-2 gap-3">
          <div>
            <div className="flex justify-between text-[11px] mb-1">
              <span className="text-[#57544D]">Left Margin</span>
              <span>{settings.margin_left}mm</span>
            </div>
            <input
              type="range"
              min={10}
              max={42}
              step={1}
              value={settings.margin_left}
              onChange={(e) =>
                onChange({ ...settings, margin_left: parseFloat(e.target.value) })
              }
              className="w-full accent-indigo-900"
            />
          </div>
          <div>
            <div className="flex justify-between text-[11px] mb-1">
              <span className="text-[#57544D]">Top Margin</span>
              <span>{settings.margin_top}mm</span>
            </div>
            <input
              type="range"
              min={10}
              max={40}
              step={1}
              value={settings.margin_top}
              onChange={(e) =>
                onChange({ ...settings, margin_top: parseFloat(e.target.value) })
              }
              className="w-full accent-indigo-900"
            />
          </div>
          <div>
            <div className="flex justify-between text-[11px] mb-1">
              <span className="text-[#57544D]">Right Margin</span>
              <span>{settings.margin_right}mm</span>
            </div>
            <input
              type="range"
              min={8}
              max={35}
              step={1}
              value={settings.margin_right}
              onChange={(e) =>
                onChange({ ...settings, margin_right: parseFloat(e.target.value) })
              }
              className="w-full accent-indigo-900"
            />
          </div>
          <div>
            <div className="flex justify-between text-[11px] mb-1">
              <span className="text-[#57544D]">Word Spacing</span>
              <span>{settings.word_spacing.toFixed(1)}×</span>
            </div>
            <input
              type="range"
              min={0.6}
              max={1.8}
              step={0.1}
              value={settings.word_spacing}
              onChange={(e) =>
                onChange({ ...settings, word_spacing: parseFloat(e.target.value) })
              }
              className="w-full accent-indigo-900"
            />
          </div>
        </div>

        <div className="grid grid-cols-2 gap-3 pt-1">
          <div>
            <div className="flex justify-between text-[11px] mb-1">
              <span className="text-[#57544D]">Human Wobble</span>
              <span>{Math.round(settings.natural_variation * 100)}%</span>
            </div>
            <input
              type="range"
              min={0}
              max={1.4}
              step={0.05}
              value={settings.natural_variation}
              onChange={(e) =>
                onChange({ ...settings, natural_variation: parseFloat(e.target.value) })
              }
              className="w-full accent-indigo-900"
            />
          </div>
          <div>
            <div className="flex justify-between text-[11px] mb-1">
              <span className="text-[#57544D]">Ink Realism</span>
              <span>{Math.round(settings.ink_realism * 100)}%</span>
            </div>
            <input
              type="range"
              min={0}
              max={1.0}
              step={0.05}
              value={settings.ink_realism}
              onChange={(e) =>
                onChange({ ...settings, ink_realism: parseFloat(e.target.value) })
              }
              className="w-full accent-indigo-900"
            />
          </div>
        </div>

        {/* Header & Options */}
        <div className="border-t border-[#ECEAE4] pt-4 space-y-2.5">
          <div className="flex items-center justify-between">
            <span className="flex items-center gap-1.5 text-xs font-medium text-[#57544D]">
              <Sparkles className="h-3.5 w-3.5 text-indigo-800" />
              Page Header & Date
            </span>
            <input
              type="checkbox"
              checked={settings.show_header}
              onChange={(e) => onChange({ ...settings, show_header: e.target.checked })}
              className="h-4 w-4 accent-indigo-900"
            />
          </div>
          {settings.show_header && (
            <div className="grid grid-cols-2 gap-2">
              <input
                type="text"
                placeholder="Header Title (e.g., Physics Lab)"
                value={settings.header_title}
                onChange={(e) => onChange({ ...settings, header_title: e.target.value })}
                className="rounded-lg border border-[#DCD9D0] bg-[#FAF9F6] px-2.5 py-1.5 text-xs focus:border-indigo-700 focus:outline-none"
              />
              <input
                type="text"
                placeholder="Date (e.g., 27/11/2026)"
                value={settings.header_date}
                onChange={(e) => onChange({ ...settings, header_date: e.target.value })}
                className="rounded-lg border border-[#DCD9D0] bg-[#FAF9F6] px-2.5 py-1.5 text-xs focus:border-indigo-700 focus:outline-none"
              />
            </div>
          )}
          <div className="flex items-center justify-between">
            <span className="text-xs text-[#57544D]">Snap writing to ruled lines</span>
            <input
              type="checkbox"
              checked={settings.snap_to_lines}
              onChange={(e) => onChange({ ...settings, snap_to_lines: e.target.checked })}
              className="h-4 w-4 accent-indigo-900"
            />
          </div>
          <div className="flex items-center justify-between">
            <span className="text-xs text-[#57544D]">Show handwritten page numbers</span>
            <input
              type="checkbox"
              checked={settings.show_page_numbers}
              onChange={(e) => onChange({ ...settings, show_page_numbers: e.target.checked })}
              className="h-4 w-4 accent-indigo-900"
            />
          </div>
        </div>
      </div>
    </div>
  );
}
