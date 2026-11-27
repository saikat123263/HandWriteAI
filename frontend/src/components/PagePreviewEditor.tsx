import { useEffect, useState } from "react";
import {
  ChevronLeft,
  ChevronRight,
  Download,
  Edit3,
  FileArchive,
  FileDown,
  Highlighter,
  Loader2,
  RefreshCw,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import type { AssignmentDetail, ContentBlock, PenStyle, RenderSettings } from "../types";

interface PagePreviewEditorProps {
  assignment: AssignmentDetail | null;
  settings: RenderSettings;
  generating: boolean;
  onRegenerateSeed: () => void;
  onSavePageBlocks: (pageNumber: number, pageBlocks: ContentBlock[]) => Promise<void>;
  onBackToStudio: () => void;
}

export function PagePreviewEditor({
  assignment,
  settings,
  generating,
  onRegenerateSeed,
  onSavePageBlocks,
  onBackToStudio,
}: PagePreviewEditorProps) {
  const [activePageNum, setActivePageNum] = useState(1);
  const [zoom, setZoom] = useState(1.0);
  const [pageBlocksDraft, setPageBlocksDraft] = useState<ContentBlock[]>([]);
  const [savingPage, setSavingPage] = useState(false);

  const pages = assignment?.pages || [];
  const activePage = pages.find((p) => p.page_number === activePageNum) || pages[0];
  const penMap = Object.fromEntries(settings.pen_palette.map((p) => [p.id, p])) as Record<string, PenStyle>;

  useEffect(() => {
    if (pages.length > 0 && activePageNum > pages.length) {
      setActivePageNum(1);
    }
  }, [pages.length]);

  useEffect(() => {
    if (activePage) {
      setPageBlocksDraft(JSON.parse(JSON.stringify(activePage.blocks)));
    } else {
      setPageBlocksDraft([]);
    }
  }, [activePage?.page_number, activePage?.image_url]);

  if (!assignment || pages.length === 0) {
    return (
      <div className="rounded-2xl border border-[#E7E5E0] bg-white p-12 text-center shadow-2xs">
        <h2 className="font-serif-display text-2xl font-semibold text-[#1A1917]">
          No Handwritten Pages Generated Yet
        </h2>
        <p className="mt-2 text-sm text-[#6B6860]">
          Add your assignment text or upload a file in Step 2, then click "Generate Handwritten Assignment".
        </p>
        <button
          onClick={onBackToStudio}
          className="mt-5 rounded-xl bg-indigo-900 px-5 py-2.5 text-sm font-semibold text-white hover:bg-indigo-800 cursor-pointer"
        >
          Go to Assignment & Pens
        </button>
      </div>
    );
  }

  const updateDraftText = (idx: number, text: string) => {
    const next = [...pageBlocksDraft];
    const b = next[idx];
    const penId = b.spans[0]?.pen_id || "blue";
    const hl = b.spans[0]?.highlight || false;
    next[idx] = {
      ...b,
      spans: [{ text, pen_id: penId, highlight: hl, bold: b.type === "heading" || b.type === "subheading" }],
    };
    setPageBlocksDraft(next);
  };

  const setDraftPen = (idx: number, penId: string) => {
    const next = [...pageBlocksDraft];
    next[idx] = {
      ...next[idx],
      spans: next[idx].spans.map((sp) => ({ ...sp, pen_id: penId })),
    };
    setPageBlocksDraft(next);
  };

  const toggleDraftHighlight = (idx: number) => {
    const next = [...pageBlocksDraft];
    const isHl = next[idx].spans.some((s) => s.highlight);
    next[idx] = {
      ...next[idx],
      spans: next[idx].spans.map((sp) => ({
        ...sp,
        highlight: !isHl,
        highlight_color: "#FEF08A",
      })),
    };
    setPageBlocksDraft(next);
  };

  const handleApplyPageEdits = async () => {
    if (!activePage) return;
    setSavingPage(true);
    try {
      await onSavePageBlocks(activePage.page_number, pageBlocksDraft);
    } finally {
      setSavingPage(false);
    }
  };

  return (
    <div className="space-y-5">
      {/* Export & Controls Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#E7E5E0] bg-white px-5 py-3.5 shadow-2xs">
        <div className="flex items-center gap-3">
          <div className="flex items-center gap-1 rounded-xl border border-[#DCD9D0] bg-[#FAF9F6] p-1">
            <button
              onClick={() => setActivePageNum((p) => Math.max(1, p - 1))}
              disabled={activePage.page_number <= 1}
              className="rounded-lg p-1.5 text-[#1A1917] hover:bg-white disabled:opacity-40 cursor-pointer"
            >
              <ChevronLeft className="h-4 w-4" />
            </button>
            <span className="px-2.5 text-xs font-semibold text-[#1A1917]">
              Page {activePage.page_number} of {pages.length}
            </span>
            <button
              onClick={() => setActivePageNum((p) => Math.min(pages.length, p + 1))}
              disabled={activePage.page_number >= pages.length}
              className="rounded-lg p-1.5 text-[#1A1917] hover:bg-white disabled:opacity-40 cursor-pointer"
            >
              <ChevronRight className="h-4 w-4" />
            </button>
          </div>

          <div className="flex items-center gap-1 rounded-xl border border-[#DCD9D0] bg-[#FAF9F6] p-1">
            <button
              onClick={() => setZoom((z) => Math.max(0.55, +(z - 0.15).toFixed(2)))}
              className="rounded-lg p-1.5 text-[#57544D] hover:bg-white cursor-pointer"
            >
              <ZoomOut className="h-4 w-4" />
            </button>
            <span className="px-2 text-xs font-medium text-[#57544D]">{Math.round(zoom * 100)}%</span>
            <button
              onClick={() => setZoom((z) => Math.min(1.6, +(z + 0.15).toFixed(2)))}
              className="rounded-lg p-1.5 text-[#57544D] hover:bg-white cursor-pointer"
            >
              <ZoomIn className="h-4 w-4" />
            </button>
          </div>

          <button
            onClick={onRegenerateSeed}
            disabled={generating}
            className="inline-flex items-center gap-1.5 rounded-xl border border-[#DCD9D0] bg-white px-3 py-2 text-xs font-medium text-[#1A1917] hover:bg-[#FAF9F6] cursor-pointer"
          >
            {generating ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <RefreshCw className="h-3.5 w-3.5 text-indigo-800" />
            )}
            <span>New Variation Seed</span>
          </button>
        </div>

        {/* High-Quality Exports */}
        <div className="flex flex-wrap items-center gap-2">
          <a
            href={`/api/assignments/${assignment.id}/export/images?page=${activePage.page_number}&dpi=300`}
            className="inline-flex items-center gap-1.5 rounded-xl border border-[#DCD9D0] bg-white px-3.5 py-2 text-xs font-semibold text-[#1A1917] hover:bg-[#FAF9F6]"
          >
            <Download className="h-3.5 w-3.5 text-indigo-800" />
            <span>Page PNG</span>
          </a>
          <a
            href={`/api/assignments/${assignment.id}/export/images?dpi=300`}
            className="inline-flex items-center gap-1.5 rounded-xl border border-[#DCD9D0] bg-white px-3.5 py-2 text-xs font-semibold text-[#1A1917] hover:bg-[#FAF9F6]"
          >
            <FileArchive className="h-3.5 w-3.5 text-indigo-800" />
            <span>All Pages (ZIP)</span>
          </a>
          <a
            href={`/api/assignments/${assignment.id}/export/pdf?dpi=300`}
            className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-900 px-4 py-2 text-xs font-semibold text-white shadow-sm hover:bg-indigo-800"
          >
            <FileDown className="h-4 w-4" />
            <span>Download Print PDF (300 DPI)</span>
          </a>
        </div>
      </div>

      {/* Main Preview + Inline Page Editor */}
      <div className="grid gap-6 lg:grid-cols-12">
        {/* Rendered Page Canvas */}
        <div className="lg:col-span-8 flex flex-col items-center rounded-2xl border border-[#E7E5E0] bg-[#ECEAE3] p-6 overflow-auto max-h-[82vh]">
          <div
            style={{ width: `${Math.round(620 * zoom)}px` }}
            className="relative transition-all duration-150 shadow-2xl rounded-sm overflow-hidden bg-white"
          >
            <img
              src={activePage.image_url}
              alt={`Handwritten Page ${activePage.page_number}`}
              className="w-full h-auto block select-none"
            />
          </div>

          {/* Thumbnail strip for multi-page assignments */}
          {pages.length > 1 && (
            <div className="mt-5 flex flex-wrap justify-center gap-2.5">
              {pages.map((p) => (
                <button
                  key={p.page_number}
                  onClick={() => setActivePageNum(p.page_number)}
                  className={`overflow-hidden rounded-lg border-2 transition-all cursor-pointer ${
                    p.page_number === activePage.page_number
                      ? "border-indigo-900 ring-2 ring-indigo-300"
                      : "border-white/70 opacity-75 hover:opacity-100"
                  }`}
                >
                  <img
                    src={p.image_url}
                    alt={`Thumb ${p.page_number}`}
                    className="h-20 w-14 object-cover bg-white"
                  />
                </button>
              ))}
            </div>
          )}
        </div>

        {/* Inline Page Text & Color Editor */}
        <div className="lg:col-span-4 rounded-2xl border border-[#E7E5E0] bg-white p-5 shadow-2xs flex flex-col max-h-[82vh]">
          <div className="flex items-center justify-between mb-3">
            <div className="flex items-center gap-2">
              <Edit3 className="h-4 w-4 text-indigo-800" />
              <h3 className="text-sm font-semibold text-[#1A1917]">
                Edit Page {activePage.page_number} Before Exporting
              </h3>
            </div>
          </div>
          <p className="text-xs text-[#6B6860] mb-3">
            Fix typos or swap pen colors directly on this page, then apply to re-render cleanly.
          </p>

          <div className="flex-1 space-y-2.5 overflow-y-auto pr-1">
            {pageBlocksDraft
              .map((b, i) => ({ b, i }))
              .filter(({ b }) => b.type !== "spacer")
              .map(({ b, i }) => {
                const penId = b.spans[0]?.pen_id || "blue";
                const color = penMap[penId]?.color || "#163F94";
                const isHl = b.spans.some((s) => s.highlight);
                const text = b.spans.map((s) => s.text).join("");

                return (
                  <div
                    key={`${b.id}_${i}`}
                    className="rounded-xl border border-[#E7E5E0] bg-[#FAF9F6] p-2.5 space-y-2"
                  >
                    <div className="flex items-center justify-between">
                      <span className="text-[10px] font-semibold uppercase tracking-wider text-[#6B6860]">
                        {b.type}
                      </span>
                      <div className="flex items-center gap-1">
                        {settings.pen_palette.map((pen) => (
                          <button
                            key={pen.id}
                            type="button"
                            onClick={() => setDraftPen(i, pen.id)}
                            className={`h-4 w-4 rounded-full border cursor-pointer ${
                              penId === pen.id
                                ? "ring-2 ring-offset-1 ring-indigo-700 border-white"
                                : "border-black/15 opacity-75"
                            }`}
                            style={{ backgroundColor: pen.color }}
                          />
                        ))}
                        <button
                          type="button"
                          onClick={() => toggleDraftHighlight(i)}
                          className={`ml-1 rounded p-0.5 border cursor-pointer ${
                            isHl
                              ? "border-amber-300 bg-amber-100 text-amber-900"
                              : "border-[#DCD9D0] bg-white text-[#6B6860]"
                          }`}
                        >
                          <Highlighter className="h-3 w-3" />
                        </button>
                      </div>
                    </div>
                    <textarea
                      rows={text.length > 75 ? 3 : 2}
                      value={text}
                      onChange={(e) => updateDraftText(i, e.target.value)}
                      style={{ color }}
                      className="w-full rounded-lg border border-[#E2DFD7] bg-white px-2.5 py-1.5 text-xs focus:border-indigo-700 focus:outline-none"
                    />
                  </div>
                );
              })}
          </div>

          <div className="mt-4 pt-3 border-t border-[#ECEAE4] flex flex-col gap-2">
            <button
              onClick={handleApplyPageEdits}
              disabled={savingPage}
              className="flex w-full items-center justify-center gap-2 rounded-xl bg-[#1A1917] px-4 py-2.5 text-xs font-semibold text-white hover:bg-[#32302C] cursor-pointer"
            >
              {savingPage && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
              <span>Apply Page Edits & Re-render</span>
            </button>
            <button
              onClick={onBackToStudio}
              className="w-full rounded-xl border border-[#DCD9D0] bg-white px-4 py-2 text-xs font-medium text-[#57544D] hover:bg-[#FAF9F6] cursor-pointer"
            >
              Adjust Margins, Paper Style & Sliders
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
