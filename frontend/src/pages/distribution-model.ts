export type Kind = 'landppt' | 'banana' | 'video';
export type Channel = 'ppt' | 'video';
export type Settings = {
  watermark_enabled: boolean;
  watermark_text: string;
  watermark_opacity: number;
  watermark_spacing: number;
  watermark_size: number;
  pointer_enabled: boolean;
  pointer_shape: 'hand' | 'arrow' | 'diamond' | 'pin' | 'dot' | 'crosshair';
};
export type Policy = Settings & {
  id?: string | null;
  inherited?: boolean;
  share_ppt_enabled: boolean;
  share_ppt_url?: string | null;
  share_video_enabled: boolean;
  share_video_url?: string | null;
  ppt_page_count?: number;
  video_page_count?: number;
  ppt_published_at?: number;
  video_published_at?: number;
};

export type Target = {
  target_kind: Kind;
  target_id: string;
  source_kind?: string;
  source_id?: string;
  latest_video_id?: string;
  artwork_id?: string;
  master_id?: string;
  title: string;
  subtitle: string;
  page_count: number;
  has_ppt: boolean;
  has_video: boolean;
  legacy_share_enabled?: boolean;
  legacy_share_url?: string;
  updated_at: number;
  policy: Policy;
};

export const keyOf = (t: Target) => t.target_kind + ':' + t.target_id;
export const pathOf = (t: Target) => t.target_kind + '/' + encodeURIComponent(t.target_id);
export const isLive = (t: Target) => t.legacy_share_enabled || t.policy.share_ppt_enabled || t.policy.share_video_enabled;
export const dateOf = (timestamp: number) => new Date(timestamp * 1000).toLocaleString('zh-CN', { hour12: false });

export const targetKinds = { landppt: '普通课件', banana: '2K 图像课件', video: '讲解视频' };
export type TargetFilter = Kind | 'all' | 'live';

export function filterOf(value: string | null): TargetFilter {
  return value && (Object.hasOwn(targetKinds, value) || value === 'live') ? value as TargetFilter : 'all';
}

export function displayKind(item: Target): Kind {
  return item.target_kind === 'landppt' && item.artwork_id ? 'banana' : item.target_kind;
}

export function targetSubtitle(item: Target): string {
  return item.target_kind === 'landppt' && item.artwork_id
    ? '2K 图像课件 · ' + item.page_count + ' 页' : item.subtitle;
}

export function findTarget(targets: Target[], params: URLSearchParams) {
  const id = params.get('id'), kind = params.get('kind');
  if (!kind || !id) return;
  const exact = targets.find(t => t.target_kind === kind && t.target_id === id);
  // Keep live historical links manageable. Only follow an unambiguous conversion
  // when the old artwork no longer owns an active publication.
  if (kind !== 'banana' || (exact && (!exact.master_id || isLive(exact)))) return exact;
  const matches = targets.filter(t => t.target_kind === 'landppt' && t.artwork_id === id);
  return matches.length === 1 ? matches[0] : undefined;
}

export function distributionUrl(filter: TargetFilter, search: string, item?: Target) {
  const query = new URLSearchParams();
  if (item) { query.set('kind', item.target_kind); query.set('id', item.target_id); }
  if (filter !== 'all') query.set('type', filter);
  if (search.trim()) query.set('q', search.trim());
  return '/distribution' + (query.size ? '?' + query : '');
}
