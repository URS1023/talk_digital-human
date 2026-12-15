import { errorText, request } from '../api';

export const studioApi = '/api/image-studio';
export const ratios = ['16:9', '9:16', '3:4', '4:3', '1:1'];
export type StudioDraft = {
  prompt: string; negative_prompt: string; style: string; aspect_ratio: string; resolution: string; count: number;
};
export const blankDraft: StudioDraft = {
  prompt: '', negative_prompt: '', style: '', aspect_ratio: '16:9', resolution: '2K', count: 1,
};
export type StudioSettings = {
  configured: boolean; reason: string; references: boolean; auto_gallery?: boolean;
  styles: { id: string; name: string; color: string; accent: string }[];
};
export type StudioPicture = { index: number; width?: number; height?: number; image_id?: string; error?: string };
export type StudioJob = {
  id: string; running: boolean; stopping?: boolean; created_at: number;
  options: StudioDraft & { reference_count: number }; results: StudioPicture[];
};

export function jobPath(id: string) { return studioApi + '/jobs/' + id; }
export function picturePath(id: string, index: number) { return jobPath(id) + '/images/' + index; }
export function draftFromJob(job: StudioJob): StudioDraft {
  const { prompt, negative_prompt, style, aspect_ratio, resolution, count } = job.options;
  return { prompt, negative_prompt, style, aspect_ratio, resolution, count };
}

export function checkedJob(data: any): StudioJob {
  const valid = data && typeof data.id === 'string' && /^[a-f0-9]{32}$/.test(data.id) &&
    typeof data.running === 'boolean' && typeof data.options?.prompt === 'string' &&
    [1, 2, 3, 4].includes(data.options.count) && Array.isArray(data.results) &&
    data.results.length <= data.options.count && (data.running || data.results.length === data.options.count) &&
    new Set(data.results.map((item: StudioPicture) => item?.index)).size === data.results.length &&
    data.results.every((item: StudioPicture) => item && Number.isInteger(item.index) && item.index >= 0 &&
      item.index < data.options.count && ((typeof item.error === 'string' && !!item.error) ||
        (Number.isInteger(item.width) && Number.isInteger(item.height) && item.width! > 0 && item.height! > 0)));
  if (!valid) throw new Error('未收到完整的生成记录。请先刷新进度，避免重复绘制。');
  return data;
}

export async function readStudio(signal: AbortSignal, lookup = '') {
  const data = await request(studioApi + (lookup ? '?lookup=' + encodeURIComponent(lookup) : ''), 'GET', undefined, signal);
  if (!data.settings || !Array.isArray(data.jobs) || !Array.isArray(data.settings.styles)) {
    throw new Error('暂时无法读取生成记录，请稍后重试。');
  }
  return { settings: data.settings as StudioSettings, jobs: data.jobs.map(checkedJob) as StudioJob[],
    maxBatches: Number(data.max_batches || 20), recoveredId: data.recovered_id as string | null };
}

export function submissionId() {
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  return Array.from(bytes, b => b.toString(16).padStart(2, '0')).join('');
}

export async function submitStudio(draft: StudioDraft, references: File[], requestId: string) {
  const body = new FormData();
  body.set('options', JSON.stringify({ ...draft, request_id: requestId, prompt: draft.prompt.trim() }));
  for (const file of references) body.append('references', file);
  const response = await fetch(studioApi + '/jobs', { method: 'POST', body, credentials: 'same-origin' });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(errorText(data.detail || '提交失败，请先刷新进度再试。'));
  return checkedJob(data);
}

export async function validateReferences(files: File[]) {
  if (files.length > 4) throw new Error('一次最多使用 4 张参考图，请先移除部分图片。');
  if (files.reduce((sum, file) => sum + file.size, 0) > 24 * 1024 * 1024) throw new Error('参考图合计不能超过 24 MB。');
  for (const file of files) {
    if (!/^image\/(png|jpeg|webp)$/i.test(file.type) || file.size > 12 * 1024 * 1024 || !file.size)
      throw new Error('请选择 12 MB 以内的 JPG、PNG 或 WebP 图片。');
    const url = URL.createObjectURL(file);
    try {
      const img = new Image(); img.src = url;
      await img.decode().catch(() => { throw new Error('参考图无法读取，请更换图片。'); });
      if (img.naturalWidth * img.naturalHeight > 25_000_000 || Math.max(img.naturalWidth, img.naturalHeight) > 16000)
        throw new Error('参考图尺寸过大，请使用 2500 万像素以内的图片。');
    } finally { URL.revokeObjectURL(url); }
  }
}
