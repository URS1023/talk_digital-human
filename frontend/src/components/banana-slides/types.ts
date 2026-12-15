import { request } from '../../api';

export interface BananaStylePreset {
  id: string;
  name: string;
  tagline: string;
  color: string;
  accent: string;
  bg_preview: string;
  prompt: string;
}

export interface BananaModuleStatus {
  image: {
    configured: boolean;
    provider: string;
    model: string;
    api_base_host: string;
    quality: string;
    supports_edits: boolean;
    supports_mask: boolean;
  };
  llm: {
    configured: boolean;
    provider: string;
    model: string;
  };
  presets: BananaStylePreset[];
  supported_aspect_ratios: string[];
  supported_resolutions: string[];
}

export interface MaskBBox {
  x1: number;
  y1: number;
  x2: number;
  y2: number;
}

export interface BananaPageItem {
  id: string;
  project_id: string;
  order_index: number;
  part: string;
  title: string;
  outline_points: string[];
  description_text: string;
  visual_notes: string;
  layout_notes: string;
  status: 'DRAFT' | 'DESCRIPTION_GENERATED' | 'GENERATING' | 'COMPLETED' | 'FAILED' | string;
  image_url: string | null;
  current_version_number: number;
  error_message: string | null;
  created_at: number;
  updated_at: number;
}

export interface BananaPageVersionItem {
  id: string;
  page_id: string;
  project_id: string;
  version_number: number;
  image_url: string;
  edit_instruction: string;
  mask_bboxes: MaskBBox[] | null;
  is_current: boolean;
  created_at: number;
}

export interface BananaMaterialItem {
  id: string;
  project_id: string;
  filename: string;
  url: string;
  note: string;
  created_at: number;
}

export interface BananaTaskInfo {
  task_id: string;
  project_id: string;
  task_type: string;
  status: 'running' | 'completed' | 'failed' | 'cancelled' | string;
  total: number;
  completed: number;
  failed: number;
  current_message: string;
  error: string | null;
  started_at: number;
  finished_at: number | null;
}

export interface BananaProjectItem {
  id: string;
  user_id: number;
  title: string;
  creation_type: 'idea' | 'outline' | 'descriptions' | string;
  idea_prompt: string;
  outline_text: string;
  description_text: string;
  target_page_count: number;
  style_preset_id: string | null;
  style_prompt: string;
  style_ref_image_url: string | null;
  aspect_ratio: string;
  resolution: string;
  language: string;
  detail_level: string;
  extra_requirements: string;
  status: string;
  page_count: number;
  completed_image_count: number;
  cover_image_url: string | null;
  created_at: number;
  updated_at: number;
  pages?: BananaPageItem[];
  materials?: BananaMaterialItem[];
  active_task?: BananaTaskInfo | null;
  linked_slides?: Record<string, { id: string; version: number }>;
}

async function uploadFormData(url: string, formData: FormData): Promise<Record<string, any>> {
  const response = await fetch(url, {
    method: 'POST',
    credentials: 'same-origin',
    body: formData,
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok || data.success === false) {
    throw new Error(String(data.detail || data.message || `上传失败（${response.status}）`));
  }
  return data;
}

export const bananaApi = {
  getStatus: () => request('/api/banana-slides/status') as Promise<BananaModuleStatus>,
  listProjects: async (): Promise<BananaProjectItem[]> => {
    const res = await request('/api/banana-slides/projects');
    return res.projects || [];
  },
  createProject: async (payload: Record<string, unknown>): Promise<BananaProjectItem> => {
    const res = await request('/api/banana-slides/projects', 'POST', payload);
    return res.project;
  },
  getProject: async (projectId: string): Promise<BananaProjectItem> => {
    const res = await request(`/api/banana-slides/projects/${encodeURIComponent(projectId)}`);
    return res.project;
  },
  updateProject: async (projectId: string, payload: Record<string, unknown>): Promise<BananaProjectItem> => {
    const res = await request(`/api/banana-slides/projects/${encodeURIComponent(projectId)}`, 'PATCH', payload);
    return res.project;
  },
  deleteProject: (projectId: string) =>
    request(`/api/banana-slides/projects/${encodeURIComponent(projectId)}`, 'DELETE'),

  uploadStyleImage: async (projectId: string, file: File): Promise<BananaProjectItem> => {
    const fd = new FormData();
    fd.append('file', file);
    const res = await uploadFormData(`/api/banana-slides/projects/${encodeURIComponent(projectId)}/style-image`, fd);
    return res.project;
  },
  deleteStyleImage: async (projectId: string): Promise<BananaProjectItem> => {
    const res = await request(`/api/banana-slides/projects/${encodeURIComponent(projectId)}/style-image`, 'DELETE');
    return res.project;
  },

  uploadMaterial: async (projectId: string, file: File, note = ''): Promise<BananaMaterialItem> => {
    const fd = new FormData();
    fd.append('file', file);
    fd.append('note', note);
    const res = await uploadFormData(`/api/banana-slides/projects/${encodeURIComponent(projectId)}/materials`, fd);
    return res.material;
  },
  deleteMaterial: (projectId: string, materialId: string) =>
    request(`/api/banana-slides/projects/${encodeURIComponent(projectId)}/materials/${encodeURIComponent(materialId)}`, 'DELETE'),

  generateOutline: async (projectId: string): Promise<BananaProjectItem> => {
    const res = await request(`/api/banana-slides/projects/${encodeURIComponent(projectId)}/generate-outline`, 'POST', {});
    return res.project;
  },
  refineOutline: async (projectId: string, instruction: string): Promise<BananaProjectItem> => {
    const res = await request(`/api/banana-slides/projects/${encodeURIComponent(projectId)}/refine-outline`, 'POST', { instruction });
    return res.project;
  },
  generateDescriptions: async (projectId: string): Promise<BananaProjectItem> => {
    const res = await request(`/api/banana-slides/projects/${encodeURIComponent(projectId)}/generate-descriptions`, 'POST', {});
    return res.project;
  },
  refineDescriptions: async (projectId: string, instruction: string): Promise<BananaProjectItem> => {
    const res = await request(`/api/banana-slides/projects/${encodeURIComponent(projectId)}/refine-descriptions`, 'POST', { instruction });
    return res.project;
  },

  addPage: async (projectId: string, payload: Record<string, unknown>): Promise<BananaPageItem> => {
    const res = await request(`/api/banana-slides/projects/${encodeURIComponent(projectId)}/pages`, 'POST', payload);
    return res.page;
  },
  updatePage: async (projectId: string, pageId: string, payload: Record<string, unknown>): Promise<BananaPageItem> => {
    const res = await request(`/api/banana-slides/projects/${encodeURIComponent(projectId)}/pages/${encodeURIComponent(pageId)}`, 'PATCH', payload);
    return res.page;
  },
  deletePage: (projectId: string, pageId: string) =>
    request(`/api/banana-slides/projects/${encodeURIComponent(projectId)}/pages/${encodeURIComponent(pageId)}`, 'DELETE'),
  reorderPages: async (projectId: string, pageIds: string[]): Promise<BananaProjectItem> => {
    const res = await request(`/api/banana-slides/projects/${encodeURIComponent(projectId)}/pages/reorder`, 'POST', { page_ids: pageIds });
    return res.project;
  },

  startDeckImages: async (
    projectId: string,
    options: { only_missing?: boolean; use_cover_as_ref?: boolean; concurrency?: number },
  ): Promise<BananaTaskInfo> => {
    const res = await request(`/api/banana-slides/projects/${encodeURIComponent(projectId)}/generate-images`, 'POST', options);
    return res.task;
  },
  pollTask: async (projectId: string): Promise<{ task: BananaTaskInfo | null; project: BananaProjectItem }> => {
    const res = await request(`/api/banana-slides/projects/${encodeURIComponent(projectId)}/tasks/latest`);
    return { task: res.task || null, project: res.project };
  },
  cancelTask: (projectId: string) =>
    request(`/api/banana-slides/projects/${encodeURIComponent(projectId)}/tasks/cancel`, 'POST', {}),

  generateSinglePage: async (
    projectId: string,
    pageId: string,
    options: { use_cover_as_ref?: boolean; material_ids?: string[]; extra_instruction?: string; detail_level?: string },
  ): Promise<BananaPageItem> => {
    const res = await request(
      `/api/banana-slides/projects/${encodeURIComponent(projectId)}/pages/${encodeURIComponent(pageId)}/generate-image`,
      'POST',
      options,
    );
    return res.page;
  },
  editPageImage: async (
    projectId: string,
    pageId: string,
    payload: { edit_instruction: string; edit_mode: 'redraw' | 'erase' | 'replace'; version?: number; detail_level?: string; mask_bboxes: MaskBBox[]; material_ids: string[] },
  ): Promise<BananaPageItem> => {
    const res = await request(
      `/api/banana-slides/projects/${encodeURIComponent(projectId)}/pages/${encodeURIComponent(pageId)}/edit-image`,
      'POST',
      payload,
    );
    return res.page;
  },
  listVersions: async (projectId: string, pageId: string): Promise<BananaPageVersionItem[]> => {
    const res = await request(
      `/api/banana-slides/projects/${encodeURIComponent(projectId)}/pages/${encodeURIComponent(pageId)}/versions`,
    );
    return res.versions || [];
  },
  activateVersion: async (projectId: string, pageId: string, versionId: string): Promise<BananaPageItem> => {
    const res = await request(
      `/api/banana-slides/projects/${encodeURIComponent(projectId)}/pages/${encodeURIComponent(pageId)}/versions/${encodeURIComponent(versionId)}/activate`,
      'POST',
      {},
    );
    return res.page;
  },

  pptxExportUrl: (projectId: string) => `/api/banana-slides/projects/${encodeURIComponent(projectId)}/export/pptx`,
  pdfExportUrl: (projectId: string) => `/api/banana-slides/projects/${encodeURIComponent(projectId)}/export/pdf`,
};
