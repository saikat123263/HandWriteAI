import { useEffect, useState } from "react";
import { api } from "./api/client";
import { AssignmentStudio } from "./components/AssignmentStudio";
import { HistoryDrawer } from "./components/HistoryDrawer";
import { Navbar, type StudioStep } from "./components/Navbar";
import { PagePreviewEditor } from "./components/PagePreviewEditor";
import { SampleUploader } from "./components/SampleUploader";
import { VisionSettingsModal } from "./components/VisionSettingsModal";
import {
  DEFAULT_RENDER_SETTINGS,
  type AssignmentDetail,
  type ContentBlock,
  type ProfileDetail,
  type ProfileSummary,
  type RenderSettings,
  type VisionStatus,
} from "./types";

export default function App() {
  const [step, setStep] = useState<StudioStep>("train");
  const [profiles, setProfiles] = useState<ProfileSummary[]>([]);
  const [activeProfileId, setActiveProfileId] = useState<string>("");
  const [profileDetail, setProfileDetail] = useState<ProfileDetail | null>(null);

  const [assignments, setAssignments] = useState<AssignmentDetail[]>([]);
  const [activeAssignment, setActiveAssignment] = useState<AssignmentDetail | null>(null);

  // Composer state
  const [title, setTitle] = useState("My Assignment 1");
  const [sourceType, setSourceType] = useState<"paste" | "pdf" | "docx" | "image">("paste");
  const [sourceFilename, setSourceFilename] = useState("");
  const [rawText, setRawText] = useState("");
  const [blocks, setBlocks] = useState<ContentBlock[]>([]);
  const [settings, setSettings] = useState<RenderSettings>(DEFAULT_RENDER_SETTINGS);

  const [generating, setGenerating] = useState(false);
  const [historyOpen, setHistoryOpen] = useState(false);
  const [visionOpen, setVisionOpen] = useState(false);
  const [visionStatus, setVisionStatus] = useState<VisionStatus | null>(null);
  const [globalError, setGlobalError] = useState<string | null>(null);

  const refreshProfiles = async (selectId?: string) => {
    const list = await api.listProfiles();
    setProfiles(list);
    const targetId = selectId || activeProfileId || list[0]?.id || "";
    if (targetId) {
      setActiveProfileId(targetId);
      const detail = await api.getProfile(targetId);
      setProfileDetail(detail);
    }
  };

  const refreshAssignments = async () => {
    const list = await api.listAssignments();
    setAssignments(list);
  };

  useEffect(() => {
    refreshProfiles().catch((e) => setGlobalError(e.message));
    refreshAssignments().catch(() => {});
    api.getVisionStatus().then(setVisionStatus).catch(() => {});
  }, []);

  const handleSelectProfile = async (id: string) => {
    setActiveProfileId(id);
    const detail = await api.getProfile(id);
    setProfileDetail(detail);
  };

  const handleGenerate = async (overrideSeed?: number) => {
    setGenerating(true);
    setGlobalError(null);
    try {
      let currentBlocks = blocks;
      if (currentBlocks.length === 0 && rawText.trim()) {
        const parsed = await api.parseText(rawText);
        currentBlocks = parsed.blocks;
        setBlocks(currentBlocks);
      }
      if (currentBlocks.length === 0) {
        throw new Error("Please paste or upload assignment text first.");
      }

      const nextSettings: RenderSettings =
        overrideSeed !== undefined ? { ...settings, seed: overrideSeed } : settings;
      if (overrideSeed !== undefined) setSettings(nextSettings);

      let assignmentId = activeAssignment?.id;
      if (!assignmentId) {
        const created = await api.createAssignment({
          title,
          profile_id: activeProfileId || null,
          source_type: sourceType,
          source_filename: sourceFilename,
          raw_text: rawText,
          blocks: currentBlocks,
          settings: nextSettings,
        });
        assignmentId = created.id;
      } else {
        await api.updateAssignment(assignmentId, {
          title,
          profile_id: activeProfileId || null,
          raw_text: rawText,
          blocks: currentBlocks,
          settings: nextSettings,
        });
      }

      const generated = await api.generateAssignment(assignmentId, {
        profile_id: activeProfileId || null,
        blocks: currentBlocks,
        settings: nextSettings,
        preview_dpi: 150,
      });

      setActiveAssignment(generated);
      await refreshAssignments();
      setStep("preview");
    } catch (err: any) {
      setGlobalError(err.message || "Failed to generate handwritten assignment.");
    } finally {
      setGenerating(false);
    }
  };

  const handleSavePageBlocks = async (pageNumber: number, pageBlocks: ContentBlock[]) => {
    if (!activeAssignment) return;
    const updated = await api.updatePageBlocks(activeAssignment.id, pageNumber, pageBlocks, 150);
    setActiveAssignment(updated);
    setBlocks(updated.blocks);
    await refreshAssignments();
  };

  const handleSelectSavedAssignment = (a: AssignmentDetail) => {
    setActiveAssignment(a);
    setTitle(a.title);
    setRawText(a.raw_text);
    setBlocks(a.blocks);
    setSettings(a.settings);
    if (a.profile_id) handleSelectProfile(a.profile_id);
    setStep(a.pages.length > 0 ? "preview" : "compose");
  };

  const handleDeleteAssignment = async (id: string) => {
    await api.deleteAssignment(id);
    if (activeAssignment?.id === id) setActiveAssignment(null);
    await refreshAssignments();
  };

  const activeProfileSummary = profiles.find((p) => p.id === activeProfileId) || null;

  return (
    <div className="min-h-screen bg-[#F8F7F4] text-[#1A1917]">
      <Navbar
        activeStep={step}
        onSelectStep={setStep}
        activeProfile={activeProfileSummary}
        assignmentCount={assignments.length}
        visionStatus={visionStatus}
        onOpenVision={() => setVisionOpen(true)}
        onOpenHistory={() => setHistoryOpen(true)}
      />

      <main className="mx-auto max-w-7xl px-4 py-6 sm:px-6">
        {globalError && (
          <div className="mb-5 flex items-center justify-between rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
            <span>{globalError}</span>
            <button
              onClick={() => setGlobalError(null)}
              className="ml-4 text-xs font-semibold underline cursor-pointer"
            >
              Dismiss
            </button>
          </div>
        )}

        {step === "train" && (
          <SampleUploader
            profiles={profiles}
            activeProfileId={activeProfileId}
            profileDetail={profileDetail}
            onSelectProfile={handleSelectProfile}
            onRefreshProfiles={refreshProfiles}
            onNextStep={() => setStep("compose")}
          />
        )}

        {step === "compose" && (
          <AssignmentStudio
            title={title}
            rawText={rawText}
            blocks={blocks}
            settings={settings}
            generating={generating}
            onChangeTitle={setTitle}
            onChangeRawText={setRawText}
            onChangeBlocks={setBlocks}
            onChangeSettings={setSettings}
            onSourceMeta={(t, fn) => {
              setSourceType(t);
              setSourceFilename(fn);
            }}
            onGenerate={() => handleGenerate()}
          />
        )}

        {step === "preview" && (
          <PagePreviewEditor
            assignment={activeAssignment}
            settings={settings}
            generating={generating}
            onRegenerateSeed={() => handleGenerate(settings.seed + 1)}
            onSavePageBlocks={handleSavePageBlocks}
            onBackToStudio={() => setStep("compose")}
          />
        )}
      </main>

      <HistoryDrawer
        open={historyOpen}
        onClose={() => setHistoryOpen(false)}
        assignments={assignments}
        profiles={profiles}
        activeAssignmentId={activeAssignment?.id || null}
        onSelectAssignment={handleSelectSavedAssignment}
        onDeleteAssignment={handleDeleteAssignment}
        onSelectProfile={handleSelectProfile}
      />

      <VisionSettingsModal
        open={visionOpen}
        onClose={() => setVisionOpen(false)}
        onUpdated={setVisionStatus}
      />
    </div>
  );
}
