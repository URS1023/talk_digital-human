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
