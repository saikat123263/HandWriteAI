import { BookOpen, Cpu, FolderClock, PenTool, Sparkles } from "lucide-react";
import type { ProfileSummary, VisionStatus } from "../types";

export type StudioStep = "train" | "compose" | "preview";

interface NavbarProps {
  activeStep: StudioStep;
  onSelectStep: (step: StudioStep) => void;
  activeProfile: ProfileSummary | null;
  assignmentCount: number;
  visionStatus: VisionStatus | null;
  onOpenVision: () => void;
  onOpenHistory: () => void;
}

export function Navbar({
  activeStep,
  onSelectStep,
  activeProfile,
  assignmentCount,
  visionStatus,
  onOpenVision,
  onOpenHistory,
}: NavbarProps) {
  const steps: { id: StudioStep; num: string; label: string; icon: typeof PenTool }[] = [
    { id: "train", num: "1", label: "Handwriting Profile", icon: PenTool },
    { id: "compose", num: "2", label: "Assignment & Pens", icon: BookOpen },
    { id: "preview", num: "3", label: "Preview & Export", icon: Sparkles },
  ];

  return (
    <header className="sticky top-0 z-30 border-b border-[#E7E5E0] bg-white/90 backdrop-blur-md">
      <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6">
        {/* Brand */}
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-indigo-900 text-white shadow-sm">
            <PenTool className="h-5 w-5" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <span className="font-serif-display text-xl font-semibold tracking-tight text-[#1A1917]">
                HandWrite AI
              </span>
              <span className="rounded-full bg-indigo-50 px-2 py-0.5 text-[11px] font-medium text-indigo-800 border border-indigo-100">
                Local Studio
              </span>
            </div>
            <p className="text-xs text-[#6B6860]">
              {activeProfile
                ? `Profile: ${activeProfile.name} (${activeProfile.style_metrics.glyph_count} glyphs)`
                : "Personal handwriting synthesizer"}
            </p>
          </div>
        </div>

        {/* Stepper */}
        <nav className="flex items-center gap-1.5 rounded-xl bg-[#F3F1EC] p-1">
          {steps.map((st) => {
            const Icon = st.icon;
            const active = activeStep === st.id;
            return (
              <button
                key={st.id}
                onClick={() => onSelectStep(st.id)}
                className={`flex items-center gap-2 rounded-lg px-3.5 py-2 text-xs sm:text-sm font-medium transition-all cursor-pointer ${
                  active
                    ? "bg-white text-[#1A1917] shadow-sm"
                    : "text-[#6B6860] hover:text-[#1A1917]"
                }`}
              >
                <span
                  className={`flex h-5 w-5 items-center justify-center rounded-full text-[11px] font-semibold ${
                    active ? "bg-indigo-900 text-white" : "bg-[#E2DFD7] text-[#57544D]"
                  }`}
                >
                  {st.num}
                </span>
                <Icon className="hidden h-4 w-4 sm:block" />
                <span>{st.label}</span>
              </button>
            );
          })}
        </nav>

        {/* Vision AI & Saved Work */}
        <div className="flex items-center gap-2">
          <button
            onClick={onOpenVision}
            className="flex items-center gap-1.5 rounded-xl border border-[#E2DFD7] bg-white px-3 py-2 text-xs font-medium text-[#1A1917] shadow-2xs hover:bg-[#FAF9F6] transition-colors cursor-pointer"
            title="Configure OpenCV + PaddleOCR + Qwen3-VL"
          >
            <Cpu className="h-3.5 w-3.5 text-indigo-800" />
            <span className="hidden md:inline">
              {visionStatus && visionStatus.active_qwen_backend !== "paddle_only"
                ? "PaddleOCR + Qwen3-VL"
                : "PaddleOCR + Vision"}
            </span>
          </button>

          <button
            onClick={onOpenHistory}
            className="flex items-center gap-2 rounded-xl border border-[#E2DFD7] bg-white px-3.5 py-2 text-xs sm:text-sm font-medium text-[#1A1917] shadow-2xs hover:bg-[#FAF9F6] transition-colors cursor-pointer"
          >
            <FolderClock className="h-4 w-4 text-indigo-800" />
            <span>Saved Work</span>
            {assignmentCount > 0 && (
              <span className="rounded-full bg-[#F3F1EC] px-2 py-0.5 text-xs font-semibold text-[#4B4842]">
                {assignmentCount}
              </span>
            )}
          </button>
        </div>
      </div>
    </header>
  );
}
