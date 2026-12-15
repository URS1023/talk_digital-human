import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react';
import { Alert, Button, Space } from 'antd';
import { ReloadOutlined } from '@ant-design/icons';
import { request } from '../../api';
import { YunzhiIcon } from '../yunzhi-assets';
import './digital-human.css';

export interface DHModelItem {
  id: string;
  name: string;
  category: string;
  provider: string;
  enabled: boolean;
  is_default?: boolean;
  model_name?: string;
  has_api_key?: boolean;
}

export interface DHModelsPayload {
  online: boolean;
  service_url: string;
  gpu?: string;
  version?: string;
  error?: string;
  models: DHModelItem[];
}

export interface DHAvatarItem {
  owned?: boolean;
  id: string;
  name: string;
  gender: string;
  media_type: 'video' | 'image' | string;
  default_voice_id?: string;
  description?: string;
  green_screen: boolean;
}

export interface DHVoiceItem {
  preview_url?: string;
  owned?: boolean;
  id: string;
  name: string;
  gender?: string;
  language?: string;
  duration_sec?: number;
  tts_provider: string;
}

export const MIMO_PROVIDER = 'xiaomi_mimo_tts';

export function MediaHeader({ title, description, icon, iconSrc, bannerBg, vivid, refresh, loading, error, children }: {
  title: string;
  description: string;
  icon: ReactNode;
  iconSrc?: string;
  bannerBg?: string;
  vivid?: boolean;
  refresh: () => void;
  loading: boolean;
  error?: string;
  children?: ReactNode;
}) {
  return <>
    {bannerBg ? (
      <div
        className={`ac-module-banner${vivid ? ' is-vivid' : ''}`}
        style={{ backgroundImage: `url(${bannerBg})` }}
      >
        <div className="ac-module-banner__lead">
          <span className="ac-module-banner__badge" aria-hidden="true">
            {iconSrc ? <YunzhiIcon src={iconSrc} size={36} /> : icon}
          </span>
          <div className="ac-module-banner__copy">
            <h1>{title}</h1>
            <p>{description}</p>
          </div>
        </div>
        <div className="ac-module-banner__actions">
          {children}
          <Button icon={<ReloadOutlined />} loading={loading} onClick={refresh}>刷新</Button>
        </div>
      </div>
    ) : (
      <div className="dh-header">
        <div className="dh-title-row">
          <span className="dh-icon-badge" aria-hidden>{iconSrc ? <YunzhiIcon src={iconSrc} size={28} /> : icon}</span>
          <div><h1>{title}</h1><p className="dh-sub">{description}</p></div>
        </div>
        <Space wrap size={8}>
          {children}
          <Button icon={<ReloadOutlined />} loading={loading} onClick={refresh}>刷新</Button>
        </Space>
      </div>
    )}
    {error && <Alert showIcon type="error" title={error}
      action={<Button onClick={refresh} loading={loading}>重试</Button>} />}
  </>;
}

// Each page requests only its own resources. Superseded loads must not replace a newer edit.
export function useMediaResource<T>(kind: 'models' | 'avatars' | 'voices', enabled = true) {
  const [result, setResult] = useState<T>();
  const [loading, setLoading] = useState(enabled);
  const [error, setError] = useState('');
  const active = useRef<AbortController | null>(null);
  const refresh = useCallback(async () => {
    if (!enabled) return;
    active.current?.abort();
    const controller = new AbortController();
    active.current = controller;
    setLoading(true);
    setError('');
    try {
      const payload = await request('/api/digital-human/' + kind, 'GET', undefined, controller.signal);
      if (!controller.signal.aborted) setResult((kind === 'models' ? payload : payload.items || []) as T);
    } catch (err) {
      if (!controller.signal.aborted) setError((err as Error).message || '暂时无法加载，请稍后重试。');
    } finally {
      if (!controller.signal.aborted) setLoading(false);
    }
  }, [kind, enabled]);
  useEffect(() => {
    void refresh();
    return () => active.current?.abort();
  }, [refresh]);
  return { result, loading, error, refresh };
}

// Do not copy unrelated query strings (including auth and sharing parameters) between tools.
export function videoHref(selection: { avatar: string; voice?: string } | { voice: string }) {
  const entry = new URLSearchParams(window.location.search);
  const next = new URLSearchParams();
  for (const key of ['source', 'project', 'job', 'avatar', 'voice']) {
    const value = entry.get(key);
    if (value) next.set(key, value);
  }
  for (const [key, value] of Object.entries(selection)) {
    if (value) next.set(key, value);
  }
  return '/video-studio?' + next;
}
