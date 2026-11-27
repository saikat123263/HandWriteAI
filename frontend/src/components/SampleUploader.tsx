import { useEffect, useRef, useState } from "react";
import {
  CheckCircle2,
  Download,
  Eraser,
  ImagePlus,
  Loader2,
  PenLine,
  Plus,
  Sliders,
  Trash2,
  Upload,
} from "lucide-react";
import { api } from "../api/client";
import type { GlyphInfo, ProfileDetail, ProfileSummary, StyleMetrics } from "../types";

interface SampleUploaderProps {
  profiles: ProfileSummary[];
  activeProfileId: string;
  profileDetail: ProfileDetail | null;
  onSelectProfile: (id: string) => void;
  onRefreshProfiles: (selectId?: string) => Promise<void>;
  onNextStep: () => void;
}

const CHARSET_GROUPS = [
  { label: "Uppercase A–Z", chars: "ABCDEFGHIJKLMNOPQRSTUVWXYZ".split("") },
  { label: "Lowercase a–z", chars: "abcdefghijklmnopqrstuvwxyz".split("") },
  { label: "Digits & Punctuation", chars: "0123456789.,?!:;-()'\"/+=".split("") },
];

export function SampleUploader({
  profiles,
  activeProfileId,
  profileDetail,
  onSelectProfile,
  onRefreshProfiles,
  onNextStep,
}: SampleUploaderProps) {
  const [creating, setCreating] = useState(false);
  const [newName, setNewName] = useState("");
  const [newDesc, setNewDesc] = useState("");
  const [uploading, setUploading] = useState(false);
  const [dragActive, setDragActive] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  // Glyph inspector & Draw pad
  const [selectedChar, setSelectedChar] = useState<string>("a");
  const [charGlyphs, setCharGlyphs] = useState<GlyphInfo[]>([]);
  const [loadingGlyphs, setLoadingGlyphs] = useState(false);
  const [savingDraw, setSavingDraw] = useState(false);

  // Style DNA fine-tune
  const [dnaDraft, setDnaDraft] = useState<StyleMetrics | null>(null);
  const [savingDna, setSavingDna] = useState(false);

  const fileInputRef = useRef<HTMLInputElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const drawingRef = useRef(false);

  useEffect(() => {
    if (profileDetail) {
      setDnaDraft(profileDetail.style_metrics);
    }
  }, [profileDetail]);

  useEffect(() => {
    if (!activeProfileId || !selectedChar) return;
    setLoadingGlyphs(true);
    api
      .listGlyphs(activeProfileId, selectedChar)
      .then(setCharGlyphs)
      .catch(() => setCharGlyphs([]))
      .finally(() => setLoadingGlyphs(false));
  }, [activeProfileId, selectedChar, profileDetail?.style_metrics.glyph_count]);

  const handleCreateProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newName.trim()) return;
    setError(null);
    try {
      const created = await api.createProfile(newName.trim(), newDesc.trim());
      setCreating(false);
      setNewName("");
      setNewDesc("");
      await onRefreshProfiles(created.id);
      setStatusMsg(`Created profile "${created.name}". Now upload handwriting sample pages!`);
    } catch (err: any) {
      setError(err.message);
    }
  };

  const handleDeleteProfile = async () => {
    if (!activeProfileId || profiles.length <= 1) return;
    if (!confirm("Delete this handwriting profile and all its learned samples?")) return;
    try {
      await api.deleteProfile(activeProfileId);
      await onRefreshProfiles();
    } catch (err: any) {
      setError(err.message);
    }
  };

  const handleSampleFiles = async (files: FileList | File[]) => {
    const arr = Array.from(files).filter((f) =>
      /\.(png|jpe?g|webp|bmp)$/i.test(f.name)
    );
    if (arr.length === 0) {
      setError("Please select PNG, JPG, or WEBP images of handwriting.");
      return;
    }
    setError(null);
    setStatusMsg(null);
    setUploading(true);
    try {
      const updated = await api.uploadSamples(activeProfileId, arr);
      await onRefreshProfiles(updated.id);
      setStatusMsg(
        `Processed ${arr.length} page(s)! Learned ${updated.style_metrics.glyph_count} total glyphs across ${updated.style_metrics.unique_chars} unique characters.`
      );
    } catch (err: any) {
      setError(err.message || "Failed to process handwriting samples.");
    } finally {
      setUploading(false);
    }
  };

  const handleDeleteSample = async (sampleId: string) => {
    try {
      await api.deleteSample(activeProfileId, sampleId);
      await onRefreshProfiles(activeProfileId);
    } catch (err: any) {
      setError(err.message);
    }
  };

  const handleDeleteGlyph = async (glyphId: string) => {
    try {
      await api.deleteGlyph(activeProfileId, glyphId);
      setCharGlyphs((prev) => prev.filter((g) => g.id !== glyphId));
      await onRefreshProfiles(activeProfileId);
    } catch (err: any) {
      setError(err.message);
    }
  };

  // Draw Pad Logic
  const clearCanvas = () => {
    const cvs = canvasRef.current;
    if (!cvs) return;
    const ctx = cvs.getContext("2d");
    if (!ctx) return;
    ctx.clearRect(0, 0, cvs.width, cvs.height);
  };

  const getPos = (e: React.PointerEvent<HTMLCanvasElement>) => {
    const cvs = canvasRef.current!;
    const rect = cvs.getBoundingClientRect();
    return {
      x: ((e.clientX - rect.left) / rect.width) * cvs.width,
      y: ((e.clientY - rect.top) / rect.height) * cvs.height,
    };
  };

  const onPointerDown = (e: React.PointerEvent<HTMLCanvasElement>) => {
    const cvs = canvasRef.current;
    if (!cvs) return;
    cvs.setPointerCapture(e.pointerId);
    drawingRef.current = true;
    const ctx = cvs.getContext("2d")!;
    const { x, y } = getPos(e);
    ctx.strokeStyle = "#18181B";
    ctx.lineWidth = 4.2;
    ctx.lineCap = "round";
    ctx.lineJoin = "round";
    ctx.beginPath();
    ctx.moveTo(x, y);
  };

  const onPointerMove = (e: React.PointerEvent<HTMLCanvasElement>) => {
    if (!drawingRef.current || !canvasRef.current) return;
    const ctx = canvasRef.current.getContext("2d")!;
    const { x, y } = getPos(e);
    ctx.lineTo(x, y);
    ctx.stroke();
  };

  const onPointerUp = () => {
    drawingRef.current = false;
  };

  const handleSaveDrawnGlyph = async () => {
    const cvs = canvasRef.current;
    if (!cvs) return;
    setSavingDraw(true);
    setError(null);
    try {
      const dataUrl = cvs.toDataURL("image/png");
      await api.saveDrawnGlyph(activeProfileId, selectedChar, dataUrl, 0);
      clearCanvas();
      await onRefreshProfiles(activeProfileId);
      const refreshed = await api.listGlyphs(activeProfileId, selectedChar);
      setCharGlyphs(refreshed);
      setStatusMsg(`Saved your drawn "${selectedChar}" variant!`);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setSavingDraw(false);
    }
  };

  const handleSaveDna = async () => {
    if (!dnaDraft) return;
    setSavingDna(true);
    try {
      await api.updateProfile(activeProfileId, { style_metrics: dnaDraft });
      await onRefreshProfiles(activeProfileId);
      setStatusMsg("Saved style calibration settings.");
    } catch (err: any) {
      setError(err.message);
    } finally {
      setSavingDna(false);
    }
  };

  const coverage = profileDetail?.glyph_coverage || {};
  const learnedCoreCount = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"
    .split("")
    .filter((c) => (coverage[c] || 0) > 0).length;

  return (
    <div className="space-y-6">
      {/* Top Profile Bar */}
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-[#E7E5E0] bg-white p-5 shadow-2xs">
        <div className="flex flex-wrap items-center gap-3">
          <div>
            <label className="block text-[11px] font-semibold uppercase tracking-wider text-[#6B6860] mb-1">
              Active Handwriting Profile
            </label>
            <div className="flex items-center gap-2">
              <select
                value={activeProfileId}
                onChange={(e) => onSelectProfile(e.target.value)}
                className="rounded-xl border border-[#DCD9D0] bg-[#FAF9F6] px-3.5 py-2 text-sm font-medium text-[#1A1917] focus:border-indigo-700 focus:outline-none"
              >
                {profiles.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name} ({p.style_metrics.sample_count} samples, {p.style_metrics.glyph_count} glyphs)
                  </option>
                ))}
              </select>
              <button
                onClick={() => setCreating((v) => !v)}
                className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-900 px-3.5 py-2 text-sm font-medium text-white hover:bg-indigo-800 transition-colors cursor-pointer"
              >
                <Plus className="h-4 w-4" />
                <span>New Profile</span>
              </button>
              {profiles.length > 1 && (
                <button
                  onClick={handleDeleteProfile}
                  title="Delete Profile"
                  className="rounded-xl border border-[#E7E5E0] p-2 text-[#6B6860] hover:border-red-200 hover:bg-red-50 hover:text-red-700 transition-colors cursor-pointer"
                >
                  <Trash2 className="h-4 w-4" />
                </button>
              )}
            </div>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <a
            href="/api/calibration-sheet"
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-2 rounded-xl border border-[#DCD9D0] bg-white px-3.5 py-2 text-xs sm:text-sm font-medium text-[#1A1917] hover:bg-[#FAF9F6] transition-colors"
          >
            <Download className="h-4 w-4 text-indigo-800" />
            <span>Download Calibration Sheet (PDF)</span>
          </a>
          <button
            onClick={onNextStep}
            className="inline-flex items-center gap-2 rounded-xl bg-[#1A1917] px-4 py-2 text-xs sm:text-sm font-medium text-white hover:bg-[#32302C] transition-colors cursor-pointer"
          >
            <span>Continue to Assignment →</span>
          </button>
        </div>
      </div>

      {/* New Profile Form */}
      {creating && (
        <form
          onSubmit={handleCreateProfile}
          className="rounded-2xl border border-indigo-200 bg-indigo-50/40 p-5 space-y-3"
        >
          <h3 className="text-sm font-semibold text-[#1A1917]">Create New Handwriting Profile</h3>
          <div className="grid gap-3 sm:grid-cols-2">
            <input
              type="text"
              required
              placeholder="Profile Name (e.g., My Neat Blue Ballpoint)"
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
              className="rounded-xl border border-[#DCD9D0] bg-white px-3.5 py-2 text-sm focus:border-indigo-700 focus:outline-none"
            />
            <input
              type="text"
              placeholder="Optional description (e.g., College notebook notes)"
              value={newDesc}
              onChange={(e) => setNewDesc(e.target.value)}
              className="rounded-xl border border-[#DCD9D0] bg-white px-3.5 py-2 text-sm focus:border-indigo-700 focus:outline-none"
            />
          </div>
          <div className="flex gap-2">
            <button
              type="submit"
              className="rounded-xl bg-indigo-900 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-800 cursor-pointer"
            >
              Save Profile
            </button>
            <button
              type="button"
              onClick={() => setCreating(false)}
              className="rounded-xl border border-[#DCD9D0] bg-white px-4 py-2 text-sm font-medium text-[#57544D] cursor-pointer"
            >
              Cancel
            </button>
          </div>
        </form>
      )}

      {error && (
        <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
          {error}
        </div>
      )}
      {statusMsg && (
        <div className="flex items-center gap-2 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-900">
          <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-700" />
          <span>{statusMsg}</span>
        </div>
      )}

      {/* Main 2-column Training Studio */}
      <div className="grid gap-6 lg:grid-cols-12">
        {/* Left: Upload Multiple Pages + Sample Gallery */}
        <div className="space-y-6 lg:col-span-7">
          <div className="rounded-2xl border border-[#E7E5E0] bg-white p-6 shadow-2xs">
            <div className="mb-4">
              <h2 className="font-serif-display text-2xl font-semibold text-[#1A1917]">
                Upload Your Handwriting Pages
              </h2>
              <p className="mt-1 text-sm text-[#6B6860]">
                Upload 1 to 10 clear photos or scans of your handwritten notes (plain or ruled paper). HandWrite AI removes paper lines, measures slant & stroke weight, and extracts individual letter variants.
              </p>
            </div>

            <div
              onDragOver={(e) => {
                e.preventDefault();
                setDragActive(true);
              }}
              onDragLeave={() => setDragActive(false)}
              onDrop={(e) => {
                e.preventDefault();
                setDragActive(false);
                if (e.dataTransfer.files?.length) handleSampleFiles(e.dataTransfer.files);
              }}
              onClick={() => fileInputRef.current?.click()}
              className={`flex flex-col items-center justify-center rounded-2xl border-2 border-dashed p-8 text-center transition-all cursor-pointer ${
                dragActive
                  ? "border-indigo-700 bg-indigo-50/60"
                  : "border-[#D6D3CD] bg-[#FAF9F6] hover:border-indigo-400 hover:bg-indigo-50/20"
              }`}
            >
              <input
                ref={fileInputRef}
                type="file"
                multiple
                accept="image/png,image/jpeg,image/webp,image/bmp"
                className="hidden"
                onChange={(e) => {
                  if (e.target.files?.length) handleSampleFiles(e.target.files);
                  e.target.value = "";
                }}
              />
              {uploading ? (
                <>
                  <Loader2 className="h-10 w-10 animate-spin text-indigo-800 mb-3" />
                  <p className="text-sm font-semibold text-[#1A1917]">
                    Extracting ink strokes & learning your handwriting...
                  </p>
                  <p className="mt-1 text-xs text-[#6B6860]">
                    Removing ruled lines, running OCR alignment & building glyph atlas
                  </p>
                </>
              ) : (
                <>
                  <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-2xl bg-indigo-100 text-indigo-900">
                    <Upload className="h-6 w-6" />
                  </div>
                  <p className="text-sm font-semibold text-[#1A1917]">
                    Drop multiple handwriting sample images here, or click to browse
                  </p>
                  <p className="mt-1 text-xs text-[#6B6860]">
                    Supports PNG, JPG, WEBP • Multiple pages supported at once
                  </p>
                </>
              )}
            </div>

            {/* Uploaded Sample Pages */}
            <div className="mt-6">
              <div className="flex items-center justify-between mb-3">
                <h3 className="text-sm font-semibold text-[#1A1917]">
                  Uploaded Sample Pages ({profileDetail?.samples.length || 0})
                </h3>
                <span className="text-xs text-[#6B6860]">
                  Core character coverage: {learnedCoreCount}/62 chars
                </span>
              </div>

              {!profileDetail?.samples.length ? (
                <div className="rounded-xl border border-[#ECEAE4] bg-[#FAF9F6] p-5 text-center text-xs text-[#6B6860]">
                  No sample pages uploaded yet for this profile. Even without samples, HandWrite AI can synthesize a clean starter script — upload your own pages above to match your exact handwriting!
                </div>
              ) : (
                <div className="grid gap-3 sm:grid-cols-2">
                  {profileDetail.samples.map((s) => (
                    <div
                      key={s.id}
                      className="group relative flex items-center gap-3 rounded-xl border border-[#E7E5E0] bg-[#FAF9F6] p-2.5"
                    >
                      <img
                        src={s.image_url}
                        alt={s.filename}
                        className="h-16 w-14 shrink-0 rounded-lg border border-[#DCD9D0] object-cover bg-white"
                      />
                      <div className="min-w-0 flex-1">
                        <p className="truncate text-xs font-semibold text-[#1A1917]">
                          {s.filename}
                        </p>
                        <p className="mt-0.5 text-[11px] text-[#6B6860]">
                          {s.detected_lines} text lines • {s.extracted_glyphs_count} glyphs
                        </p>
                      </div>
                      <button
                        onClick={() => handleDeleteSample(s.id)}
                        title="Remove sample"
                        className="rounded-lg p-1.5 text-[#8A867E] hover:bg-red-50 hover:text-red-700 cursor-pointer"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>

          {/* Style DNA Card */}
          {dnaDraft && (
            <div className="rounded-2xl border border-[#E7E5E0] bg-white p-6 shadow-2xs">
              <div className="flex items-center justify-between mb-4">
                <div className="flex items-center gap-2">
                  <Sliders className="h-4 w-4 text-indigo-800" />
                  <h3 className="text-base font-semibold text-[#1A1917]">
                    Measured Handwriting DNA
                  </h3>
                </div>
                <button
                  onClick={handleSaveDna}
                  disabled={savingDna}
                  className="rounded-lg border border-[#DCD9D0] px-3 py-1.5 text-xs font-medium text-[#1A1917] hover:bg-[#FAF9F6] cursor-pointer"
                >
                  {savingDna ? "Saving..." : "Save Calibration"}
                </button>
              </div>

              <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 mb-5">
                <div className="rounded-xl bg-[#FAF9F6] p-3 border border-[#ECEAE4]">
                  <div className="text-[11px] text-[#6B6860]">Slant Angle</div>
                  <div className="mt-0.5 text-base font-semibold text-[#1A1917]">
                    {dnaDraft.slant_deg.toFixed(1)}°
                  </div>
                </div>
                <div className="rounded-xl bg-[#FAF9F6] p-3 border border-[#ECEAE4]">
                  <div className="text-[11px] text-[#6B6860]">Pen Stroke</div>
                  <div className="mt-0.5 text-base font-semibold text-[#1A1917]">
                    {dnaDraft.stroke_width.toFixed(1)} px
                  </div>
                </div>
                <div className="rounded-xl bg-[#FAF9F6] p-3 border border-[#ECEAE4]">
                  <div className="text-[11px] text-[#6B6860]">X-Height</div>
                  <div className="mt-0.5 text-base font-semibold text-[#1A1917]">
                    {dnaDraft.x_height.toFixed(0)} px
                  </div>
                </div>
                <div className="rounded-xl bg-[#FAF9F6] p-3 border border-[#ECEAE4]">
                  <div className="text-[11px] text-[#6B6860]">Learned Glyphs</div>
                  <div className="mt-0.5 text-base font-semibold text-indigo-900">
                    {dnaDraft.glyph_count}
                  </div>
                </div>
              </div>

              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <div className="flex justify-between text-xs mb-1">
                    <span className="text-[#57544D]">Slant Angle (for synthesized fallback)</span>
                    <span className="font-medium">{dnaDraft.slant_deg.toFixed(1)}°</span>
                  </div>
                  <input
                    type="range"
                    min={-22}
                    max={22}
                    step={0.5}
                    value={dnaDraft.slant_deg}
                    onChange={(e) =>
                      setDnaDraft({ ...dnaDraft, slant_deg: parseFloat(e.target.value) })
                    }
                    className="w-full accent-indigo-900"
                  />
                </div>
                <div>
                  <div className="flex justify-between text-xs mb-1">
                    <span className="text-[#57544D]">Stroke Thickness</span>
                    <span className="font-medium">{dnaDraft.stroke_width.toFixed(1)} px</span>
                  </div>
                  <input
                    type="range"
                    min={1.4}
                    max={5.0}
                    step={0.1}
                    value={dnaDraft.stroke_width}
                    onChange={(e) =>
                      setDnaDraft({ ...dnaDraft, stroke_width: parseFloat(e.target.value) })
                    }
                    className="w-full accent-indigo-900"
                  />
                </div>
              </div>
            </div>
          )}
        </div>

        {/* Right: Interactive Glyph Inspector & Draw Pad */}
        <div className="space-y-6 lg:col-span-5">
          <div className="rounded-2xl border border-[#E7E5E0] bg-white p-6 shadow-2xs">
            <div className="flex items-center justify-between mb-3">
              <div>
                <h3 className="text-base font-semibold text-[#1A1917]">
                  Character Bank & Teach Pad
                </h3>
                <p className="text-xs text-[#6B6860]">
                  Green = learned from your pages. Amber = style-matched fallback. Click any character to inspect or draw it!
                </p>
              </div>
            </div>

            <div className="space-y-3 max-h-56 overflow-y-auto pr-1">
              {CHARSET_GROUPS.map((grp) => (
                <div key={grp.label}>
                  <div className="text-[11px] font-semibold uppercase tracking-wider text-[#8A867E] mb-1.5">
                    {grp.label}
                  </div>
                  <div className="flex flex-wrap gap-1">
                    {grp.chars.map((ch) => {
                      const count = coverage[ch] || 0;
                      const isSel = selectedChar === ch;
                      return (
                        <button
                          key={ch}
                          onClick={() => setSelectedChar(ch)}
                          className={`h-7 min-w-[28px] rounded-md px-1.5 text-xs font-mono font-semibold transition-all cursor-pointer border ${
                            isSel
                              ? "border-indigo-900 bg-indigo-900 text-white ring-2 ring-indigo-200"
                              : count > 0
                              ? "border-emerald-200 bg-emerald-50 text-emerald-900 hover:bg-emerald-100"
                              : "border-amber-200/80 bg-amber-50/50 text-amber-900 hover:bg-amber-100/70"
                          }`}
                          title={
                            count > 0
                              ? `"${ch}": ${count} real sample(s)`
                              : `"${ch}": synthesized from your DNA (click to draw)`
                          }
                        >
                          {ch}
                        </button>
                      );
                    })}
                  </div>
                </div>
              ))}
            </div>

            {/* Selected Character Inspector */}
            <div className="mt-5 border-t border-[#ECEAE4] pt-4">
              <div className="flex items-center justify-between mb-2">
                <span className="text-xs font-semibold text-[#1A1917]">
                  Extracted Variants for{" "}
                  <span className="inline-flex h-6 w-6 items-center justify-center rounded bg-indigo-50 font-mono text-indigo-900">
                    {selectedChar}
                  </span>
                </span>
                <span className="text-[11px] text-[#6B6860]">
                  {charGlyphs.length} saved
                </span>
              </div>

              {loadingGlyphs ? (
                <div className="py-4 text-center text-xs text-[#6B6860]">Loading glyphs...</div>
              ) : charGlyphs.length === 0 ? (
                <div className="rounded-xl bg-[#FAF9F6] p-3 text-xs text-[#6B6860]">
                  No extracted crop for "{selectedChar}" yet — HandWrite AI will synthesize it matching your slant & thickness, or you can draw it below!
                </div>
              ) : (
                <div className="flex flex-wrap gap-2">
                  {charGlyphs.map((g) => (
                    <div
                      key={g.id}
                      className="group relative flex h-12 w-12 items-center justify-center rounded-xl border border-[#E2DFD7] bg-[#FAF9F6] p-1.5"
                    >
                      <img
                        src={g.image_url}
                        alt={g.char}
                        className="max-h-full max-w-full object-contain"
                      />
                      <button
                        onClick={() => handleDeleteGlyph(g.id)}
                        title="Remove crop"
                        className="absolute -right-1.5 -top-1.5 hidden h-5 w-5 items-center justify-center rounded-full bg-red-600 text-white shadow group-hover:flex cursor-pointer"
                      >
                        ×
                      </button>
                    </div>
                  ))}
                </div>
              )}

              {/* Draw Pad */}
              <div className="mt-4">
                <div className="flex items-center justify-between mb-1.5">
                  <span className="flex items-center gap-1.5 text-xs font-medium text-[#57544D]">
                    <PenLine className="h-3.5 w-3.5 text-indigo-800" />
                    Draw "{selectedChar}" directly to teach style
                  </span>
                  <button
                    onClick={clearCanvas}
                    className="inline-flex items-center gap-1 text-[11px] text-[#6B6860] hover:text-[#1A1917] cursor-pointer"
                  >
                    <Eraser className="h-3 w-3" /> Clear
                  </button>
                </div>
                <div className="relative rounded-xl border border-[#DCD9D0] bg-[#FFFEFA] overflow-hidden">
                  <div className="pointer-events-none absolute inset-x-0 bottom-7 border-b border-dashed border-sky-200" />
                  <canvas
                    ref={canvasRef}
                    width={280}
                    height={120}
                    onPointerDown={onPointerDown}
                    onPointerMove={onPointerMove}
                    onPointerUp={onPointerUp}
                    onPointerCancel={onPointerUp}
                    className="h-28 w-full touch-none cursor-crosshair"
                  />
                </div>
                <button
                  onClick={handleSaveDrawnGlyph}
                  disabled={savingDraw}
                  className="mt-2.5 flex w-full items-center justify-center gap-2 rounded-xl border border-indigo-200 bg-indigo-50 px-3 py-2 text-xs font-semibold text-indigo-900 hover:bg-indigo-100 transition-colors cursor-pointer"
                >
                  {savingDraw ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <ImagePlus className="h-3.5 w-3.5" />
                  )}
                  <span>Add Drawn "{selectedChar}" to Profile</span>
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
