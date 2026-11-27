import { FileText, PenTool, Trash2, X } from "lucide-react";
import type { AssignmentDetail, ProfileSummary } from "../types";

interface HistoryDrawerProps {
  open: boolean;
  onClose: () => void;
  assignments: AssignmentDetail[];
  profiles: ProfileSummary[];
  activeAssignmentId: string | null;
  onSelectAssignment: (a: AssignmentDetail) => void;
  onDeleteAssignment: (id: string) => void;
  onSelectProfile: (id: string) => void;
}

export function HistoryDrawer({
  open,
  onClose,
  assignments,
  profiles,
  activeAssignmentId,
  onSelectAssignment,
  onDeleteAssignment,
  onSelectProfile,
}: HistoryDrawerProps) {
  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-black/30 backdrop-blur-xs">
      <div className="flex h-full w-full max-w-md flex-col bg-white shadow-2xl border-l border-[#E7E5E0]">
        <div className="flex items-center justify-between border-b border-[#E7E5E0] px-5 py-4">
          <div>
            <h2 className="font-serif-display text-xl font-semibold text-[#1A1917]">
              Saved Profiles & Assignments
            </h2>
            <p className="text-xs text-[#6B6860]">
              All handwriting profiles and generated assignments are saved locally on your drive.
            </p>
          </div>
          <button
            onClick={onClose}
            className="rounded-lg p-1.5 text-[#6B6860] hover:bg-[#F3F1EC] cursor-pointer"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-5 space-y-6">
          {/* Saved Handwriting Profiles */}
          <div>
            <h3 className="text-xs font-semibold uppercase tracking-wider text-[#8A867E] mb-2.5">
              Handwriting Profiles ({profiles.length})
            </h3>
            <div className="space-y-2">
              {profiles.map((p) => (
                <button
                  key={p.id}
                  onClick={() => {
                    onSelectProfile(p.id);
                    onClose();
                  }}
                  className="flex w-full items-center justify-between rounded-xl border border-[#E7E5E0] bg-[#FAF9F6] px-3.5 py-2.5 text-left hover:border-indigo-300 cursor-pointer"
                >
                  <div className="flex items-center gap-2.5 min-w-0">
                    <PenTool className="h-4 w-4 shrink-0 text-indigo-800" />
                    <div className="min-w-0">
                      <div className="truncate text-sm font-semibold text-[#1A1917]">{p.name}</div>
                      <div className="text-[11px] text-[#6B6860]">
                        {p.style_metrics.sample_count} sample pages • {p.style_metrics.glyph_count} glyphs
                      </div>
                    </div>
                  </div>
                </button>
              ))}
            </div>
          </div>

          {/* Saved Assignments */}
          <div>
            <h3 className="text-xs font-semibold uppercase tracking-wider text-[#8A867E] mb-2.5">
              Previous Assignments ({assignments.length})
            </h3>
            {assignments.length === 0 ? (
              <div className="rounded-xl border border-[#ECEAE4] bg-[#FAF9F6] p-4 text-center text-xs text-[#6B6860]">
                No saved assignments yet. Generate your first assignment to see it here!
              </div>
            ) : (
              <div className="space-y-2.5">
                {assignments.map((a) => {
                  const isCurrent = a.id === activeAssignmentId;
                  return (
                    <div
                      key={a.id}
                      className={`flex items-center justify-between rounded-xl border p-3 transition-colors ${
                        isCurrent
                          ? "border-indigo-800 bg-indigo-50/40"
                          : "border-[#E7E5E0] bg-white hover:bg-[#FAF9F6]"
                      }`}
                    >
                      <button
                        onClick={() => {
                          onSelectAssignment(a);
                          onClose();
                        }}
                        className="flex flex-1 items-center gap-3 text-left min-w-0 cursor-pointer"
                      >
                        <FileText className="h-4 w-4 shrink-0 text-indigo-800" />
                        <div className="min-w-0">
                          <div className="truncate text-sm font-semibold text-[#1A1917]">
                            {a.title}
                          </div>
                          <div className="text-[11px] text-[#6B6860]">
                            {a.page_count} page(s) • {a.source_type.toUpperCase()} •{" "}
                            {new Date(a.updated_at).toLocaleDateString()}
                          </div>
                        </div>
                      </button>
                      <button
                        onClick={() => onDeleteAssignment(a.id)}
                        title="Delete assignment"
                        className="ml-2 rounded-lg p-1.5 text-[#8A867E] hover:bg-red-50 hover:text-red-700 cursor-pointer"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
