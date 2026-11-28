import type {
  AssignmentDetail,
  ContentBlock,
  GlyphInfo,
  ProfileDetail,
  ProfileSummary,
  RenderSettings,
  StyleMetrics,
  VisionStatus,
} from "../types";

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init);
  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    try {
      const data = await res.json();
      if (data?.detail) msg = typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail);
    } catch {
      // ignore
    }
    throw new Error(msg);
  }
  return res.json() as Promise<T>;
}

export const api = {
  // Profiles
  listProfiles: () => request<ProfileSummary[]>("/api/profiles"),
  getProfile: (id: string) => request<ProfileDetail>(`/api/profiles/${id}`),
  createProfile: (name: string, description = "") =>
    request<ProfileDetail>("/api/profiles", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name, description }),
    }),
  updateProfile: (id: string, payload: { name?: string; description?: string; style_metrics?: StyleMetrics }) =>
    request<ProfileSummary>(`/api/profiles/${id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  deleteProfile: (id: string) =>
    request<{ deleted: boolean }>(`/api/profiles/${id}`, { method: "DELETE" }),

  uploadSamples: (profileId: string, files: File[]) => {
    const fd = new FormData();
    files.forEach((f) => fd.append("files", f));
    return request<ProfileDetail>(`/api/profiles/${profileId}/samples`, {
      method: "POST",
      body: fd,
    });
  },
  deleteSample: (profileId: string, sampleId: string) =>
    request<ProfileDetail>(`/api/profiles/${profileId}/samples/${sampleId}`, {
      method: "DELETE",
    }),

  listGlyphs: (profileId: string, char?: string) =>
    request<GlyphInfo[]>(
      `/api/profiles/${profileId}/glyphs${char ? `?char=${encodeURIComponent(char)}` : ""}`
    ),
  saveDrawnGlyph: (profileId: string, char: string, imageDataUrl: string, baselineOffset = 0) =>
    request<GlyphInfo>(`/api/profiles/${profileId}/glyphs/draw`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ char, image_data_url: imageDataUrl, baseline_offset: baselineOffset }),
    }),
  updateGlyph: (profileId: string, glyphId: string, char: string) =>
    request<GlyphInfo>(`/api/profiles/${profileId}/glyphs/${glyphId}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ char }),
    }),
  deleteGlyph: (profileId: string, glyphId: string) =>
    request<{ deleted: boolean }>(`/api/profiles/${profileId}/glyphs/${glyphId}`, {
      method: "DELETE",
    }),

  // Assignments
  listAssignments: () => request<AssignmentDetail[]>("/api/assignments"),
  getAssignment: (id: string) => request<AssignmentDetail>(`/api/assignments/${id}`),
  createAssignment: (payload: {
    title: string;
    profile_id: string | null;
    source_type: "paste" | "pdf" | "docx" | "image";
    source_filename?: string;
    raw_text: string;
    blocks: ContentBlock[];
    settings: RenderSettings;
  }) =>
    request<AssignmentDetail>("/api/assignments", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  updateAssignment: (
    id: string,
    payload: {
      title?: string;
      profile_id?: string | null;
      raw_text?: string;
      blocks?: ContentBlock[];
      settings?: RenderSettings;
    }
  ) =>
    request<AssignmentDetail>(`/api/assignments/${id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  deleteAssignment: (id: string) =>
    request<{ deleted: boolean }>(`/api/assignments/${id}`, { method: "DELETE" }),

  parseText: (rawText: string) => {
    const fd = new FormData();
    fd.append("raw_text", rawText);
    return request<{ raw_text: string; blocks: ContentBlock[] }>("/api/assignments/parse-text", {
      method: "POST",
      body: fd,
    });
  },
  parseUpload: (file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    return request<{
      title: string;
      source_type: "pdf" | "docx" | "image" | "paste";
      source_filename: string;
      raw_text: string;
      blocks: ContentBlock[];
      ocr_engine?: string;
    }>("/api/assignments/parse-upload", {
      method: "POST",
      body: fd,
    });
  },
  getVisionStatus: () => request<VisionStatus>("/api/vision/status"),
  updateVisionConfig: (payload: Record<string, any>) =>
    request<VisionStatus>("/api/vision/config", {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  downloadLocalQwen: () =>
    request<{ status: string; model_id: string; cache_dir: string; vision: VisionStatus }>(
      "/api/vision/download-qwen",
      { method: "POST" }
    ),
  generateAssignment: (
    id: string,
    payload: {
      profile_id: string | null;
      blocks: ContentBlock[];
      settings: RenderSettings;
      preview_dpi?: number;
    }
  ) =>
    request<AssignmentDetail>(`/api/assignments/${id}/generate`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  updatePageBlocks: (id: string, pageNumber: number, blocks: ContentBlock[], previewDpi = 150) =>
    request<AssignmentDetail>(`/api/assignments/${id}/pages/${pageNumber}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ blocks, preview_dpi: previewDpi }),
    }),
};
