import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Alert,
  App,
  Button,
  Card,
  Empty,
  Input,
  Segmented,
  Select,
  Slider,
  Space,
  Spin,
  Switch,
  Tag,
} from 'antd';
import {
  CopyOutlined,
  ExportOutlined,
  ReloadOutlined,
  SafetyCertificateOutlined,
  ShareAltOutlined,
  SyncOutlined,
  VideoCameraOutlined,
  FilePptOutlined,
} from '@ant-design/icons';
import { request, type ApiData } from '../api';
import '../components/distribution.css';

interface SharePolicy {
  id?: string | null;
  target_kind: 'landppt' | 'banana' | 'video';
  target_id: string;
  watermark_enabled: boolean;
  watermark_text: string;
  watermark_opacity: number;
  watermark_spacing: number;
  watermark_size: number;
  share_ppt_enabled: boolean;
  share_ppt_token?: string | null;
  share_ppt_url?: string | null;
  share_video_enabled: boolean;
  share_video_token?: string | null;
  share_video_url?: string | null;
  pointer_enabled: boolean;
  pointer_shape: 'hand' | 'arrow' | 'diamond' | 'pin' | 'dot' | 'crosshair';
  updated_at?: number | null;
}

interface DistributionTarget {
  target_kind: 'landppt' | 'banana' | 'video';
  target_id: string;
  title: string;
  subtitle: string;
  has_ppt: boolean;
  has_video: boolean;
  updated_at: number;
  policy: SharePolicy;
}

const KIND_LABELS: Record<DistributionTarget['target_kind'], { text: string; color: string }> = {
  landppt: { text: '向量 PPT', color: 'geekblue' },
  banana: { text: '2K 视觉课件', color: 'purple' },
  video: { text: '数字人视频', color: 'cyan' },
};

const POINTER_SHAPES = [
  { value: 'hand', label: '大号指向手势（推荐）' },
  { value: 'arrow', label: '立体箭头' },
  { value: 'diamond', label: '菱形标' },
  { value: 'pin', label: '图钉' },
  { value: 'dot', label: '高亮点' },
  { value: 'crosshair', label: '十字准星' },
];

export default function DistributionPage(_props: { data: ApiData }) {
  const { message } = App.useApp();
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [targets, setTargets] = useState<DistributionTarget[]>([]);
  const [kindFilter, setKindFilter] = useState<'all' | 'landppt' | 'banana' | 'video'>('all');
  const [selectedKey, setSelectedKey] = useState<string>('');
  const [stageBg, setStageBg] = useState<'light' | 'dark'>('light');

  // Editable draft for currently selected target
  const [draft, setDraft] = useState<SharePolicy | null>(null);

  const loadTargets = useCallback(async () => {
    setLoading(true);
    try {
      const res = await request('/api/distribution/targets');
      const list: DistributionTarget[] = Array.isArray(res?.targets) ? res.targets : [];
      setTargets(list);

      const params = new URLSearchParams(location.search);
      const qKind = params.get('kind');
      const qId = params.get('id');
      const wantedKey = qKind && qId ? `${qKind}:${qId}` : '';

      setSelectedKey(prev => {
        if (wantedKey && list.some(t => `${t.target_kind}:${t.target_id}` === wantedKey)) {
          return wantedKey;
        }
        if (prev && list.some(t => `${t.target_kind}:${t.target_id}` === prev)) {
          return prev;
        }
        return list[0] ? `${list[0].target_kind}:${list[0].target_id}` : '';
      });
    } catch (err) {
      message.error((err as Error).message || '加载分发作品列表失败');
    } finally {
      setLoading(false);
    }
  }, [message]);

  useEffect(() => {
    void loadTargets();
  }, [loadTargets]);

  const filteredTargets = useMemo(
    () => (kindFilter === 'all' ? targets : targets.filter(t => t.target_kind === kindFilter)),
    [targets, kindFilter],
  );

  const selectedTarget = useMemo(
    () => targets.find(t => `${t.target_kind}:${t.target_id}` === selectedKey) || filteredTargets[0] || null,
    [targets, filteredTargets, selectedKey],
  );

  useEffect(() => {
    if (selectedTarget) {
      setDraft({ ...selectedTarget.policy });
    } else {
      setDraft(null);
    }
  }, [selectedTarget]);

  const previewUrl = useMemo(() => {
    if (!draft || !draft.watermark_enabled) return '';
    const qs = new URLSearchParams({
      text: draft.watermark_text || '云天智慧',
      opacity: String(draft.watermark_opacity),
      spacing: String(draft.watermark_spacing),
      size: String(draft.watermark_size),
      enabled: 'true',
    });
    return `/api/distribution/watermark-preview?${qs.toString()}`;
  }, [draft]);

  const savePolicy = async (patch: Record<string, unknown>, successText = '水印与分发配置已保存') => {
    if (!selectedTarget || !draft) return;
    setSaving(true);
    try {
      const payload = {
        watermark_enabled: draft.watermark_enabled,
        watermark_text: draft.watermark_text.trim() || '云天智慧',
        watermark_opacity: draft.watermark_opacity,
        watermark_spacing: draft.watermark_spacing,
        watermark_size: draft.watermark_size,
        share_ppt_enabled: draft.share_ppt_enabled,
        share_video_enabled: draft.share_video_enabled,
        pointer_enabled: draft.pointer_enabled,
        pointer_shape: draft.pointer_shape,
        ...patch,
      };
      const res = await request(
        `/api/distribution/policy/${encodeURIComponent(selectedTarget.target_kind)}/${encodeURIComponent(selectedTarget.target_id)}`,
        'PUT',
        payload,
      );
      if (res?.policy) {
        const nextPolicy = res.policy as SharePolicy;
        setDraft(nextPolicy);
        setTargets(prev =>
          prev.map(t =>
            t.target_kind === selectedTarget.target_kind && t.target_id === selectedTarget.target_id
              ? { ...t, policy: nextPolicy, has_video: Boolean(res.has_video ?? t.has_video) }
              : t,
          ),
        );
        message.success(successText);
      }
    } catch (err) {
      message.error((err as Error).message || '更新分发策略失败');
    } finally {
      setSaving(false);
    }
  };

  const copyLink = async (relativeUrl?: string | null) => {
    if (!relativeUrl) return;
    const full = `${location.origin}${relativeUrl}`;
    try {
      await navigator.clipboard.writeText(full);
      message.success('已复制只读外链到剪贴板');
    } catch {
      message.info(full);
    }
  };

  return (
    <div className="dist-page">
      <div className="dist-hero">
        <div>
          <h1>
            <SafetyCertificateOutlined style={{ marginRight: 8, color: '#6366f1' }} />
            品牌水印与双链只读分发中心
          </h1>
          <p>
            统一管理全平台作品的防盗水印（预览、互动课件、MP4 成片实时同步）与独立双链权限：PPT 逐页交互讲解链与完整 MP4 视频链互相解耦，随时开关或一键重置口令。
          </p>
        </div>
        <Button icon={<ReloadOutlined />} loading={loading} onClick={() => void loadTargets()}>
          刷新作品列表
        </Button>
      </div>

      {loading ? (
        <div style={{ padding: 64, textAlign: 'center' }}>
          <Spin size="large" />
        </div>
      ) : targets.length === 0 ? (
        <Card>
          <Empty description="还没有可分发的课件或数字人视频，先去「AI 一键创作」生成一个吧！" />
        </Card>
      ) : (
        <div className="dist-grid">
          {/* Left: Target Picker */}
          <Card
            size="small"
            title={`全部可分发作品 (${filteredTargets.length})`}
            extra={
              <Select
                size="small"
                value={kindFilter}
                onChange={v => setKindFilter(v as typeof kindFilter)}
                style={{ width: 118 }}
                options={[
                  { value: 'all', label: '全部类型' },
                  { value: 'landppt', label: '向量 PPT' },
                  { value: 'banana', label: '2K 视觉课件' },
                  { value: 'video', label: '数字人视频' },
                ]}
              />
            }
          >
            <div className="dist-target-list">
              {filteredTargets.map(item => {
                const key = `${item.target_kind}:${item.target_id}`;
                const active = selectedTarget && `${selectedTarget.target_kind}:${selectedTarget.target_id}` === key;
                const badge = KIND_LABELS[item.target_kind];
                return (
                  <button
                    key={key}
                    type="button"
                    className={`dist-target-item${active ? ' is-active' : ''}`}
                    onClick={() => setSelectedKey(key)}
                  >
                    <Space size={6} wrap style={{ justifyContent: 'space-between', width: '100%' }}>
                      <Tag color={badge.color} style={{ margin: 0 }}>{badge.text}</Tag>
                      <Space size={4}>
                        {item.policy.share_ppt_enabled && <Tag color="green" style={{ margin: 0 }}>PPT链已开</Tag>}
                        {item.policy.share_video_enabled && <Tag color="blue" style={{ margin: 0 }}>视频链已开</Tag>}
                      </Space>
                    </Space>
                    <div className="dist-target-title">{item.title}</div>
                    <div className="dist-target-meta">{item.subtitle}</div>
                  </button>
                );
              })}
            </div>
          </Card>

          {/* Right: Watermark + Dual Share Workbench */}
          {selectedTarget && draft && (
            <Space orientation="vertical" size={16} style={{ width: '100%' }}>
              {/* Section 1: Brand Watermark */}
              <Card
                title={
                  <Space size={8}>
                    <span>品牌防盗水印配置</span>
                    <Tag color={draft.watermark_enabled ? 'purple' : 'default'}>
                      {draft.watermark_enabled ? `水印：${draft.watermark_text}` : '水印已关闭'}
                    </Tag>
                  </Space>
                }
                extra={
                  <Space size={10}>
                    <Segmented
                      size="small"
                      value={stageBg}
                      onChange={v => setStageBg(v as 'light' | 'dark')}
                      options={[
                        { label: '浅色页预览', value: 'light' },
                        { label: '深色页预览', value: 'dark' },
                      ]}
                    />
                    <Switch
                      checked={draft.watermark_enabled}
                      checkedChildren="开启水印"
                      unCheckedChildren="关闭"
                      onChange={checked => setDraft(prev => (prev ? { ...prev, watermark_enabled: checked } : prev))}
                    />
                  </Space>
                }
              >
                <Space orientation="vertical" size={14} style={{ width: '100%' }}>
                  <div className={`dist-wm-stage${stageBg === 'dark' ? ' dist-wm-stage--dark' : ''}`}>
                    <div className="dist-wm-stage-kicker">CLOUD COURSEWARE · LIVE WATERMARK</div>
                    <h3>{selectedTarget.title}</h3>
                    <p>
                      当前预览实时调用后端水印引擎生成 23° 斜向错位平铺层（浅描边自适配深/浅底色），将统一作用于只读 PPT 外链与 MP4 视频流。
                    </p>
                    {previewUrl && <img className="dist-wm-overlay" src={previewUrl} alt="水印实时预览" />}
                  </div>

                  <Space wrap size={16} style={{ width: '100%' }}>
                    <div style={{ minWidth: 200, flex: 1 }}>
                      <div style={{ fontSize: 12, marginBottom: 4 }}>品牌水印文字（单行，最多 24 字）</div>
                      <Input
                        maxLength={24}
                        value={draft.watermark_text}
                        onChange={e => setDraft(prev => (prev ? { ...prev, watermark_text: e.target.value } : prev))}
                        placeholder="云天智慧"
                      />
                    </div>
                    <div style={{ minWidth: 160, flex: 1 }}>
                      <div style={{ fontSize: 12 }}>透明度：{Math.round(draft.watermark_opacity * 100)}%</div>
                      <Slider
                        min={0.02}
                        max={0.35}
                        step={0.01}
                        value={draft.watermark_opacity}
                        onChange={v => setDraft(prev => (prev ? { ...prev, watermark_opacity: v } : prev))}
                      />
                    </div>
                    <div style={{ minWidth: 160, flex: 1 }}>
                      <div style={{ fontSize: 12 }}>平铺密度：{draft.watermark_spacing}%</div>
                      <Slider
                        min={65}
                        max={200}
                        step={5}
                        value={draft.watermark_spacing}
                        onChange={v => setDraft(prev => (prev ? { ...prev, watermark_spacing: v } : prev))}
                      />
                    </div>
                    <div style={{ minWidth: 140, flex: 1 }}>
                      <div style={{ fontSize: 12 }}>字号：{draft.watermark_size}px</div>
                      <Slider
                        min={14}
                        max={42}
                        step={1}
                        value={draft.watermark_size}
                        onChange={v => setDraft(prev => (prev ? { ...prev, watermark_size: v } : prev))}
                      />
                    </div>
                  </Space>

                  <Space>
                    <Button
                      type="primary"
                      loading={saving}
                      onClick={() => void savePolicy({}, '品牌水印策略已保存并生效')}
                    >
                      保存水印配置
                    </Button>
                  </Space>
                </Space>
              </Card>

              {/* Section 2: Dual Independent Read-Only Share Links */}
              <Card
                title={
                  <Space size={8}>
                    <ShareAltOutlined style={{ color: '#6366f1' }} />
                    <span>独立双链只读分享（免登录浏览 · 禁止下载源文件）</span>
                  </Space>
                }
              >
                <div className="dist-share-grid">
                  {/* Link 1: Interactive PPT */}
                  <div className={`dist-share-card${draft.share_ppt_enabled ? ' is-live' : ''}`}>
                    <Space style={{ justifyContent: 'space-between', width: '100%' }}>
                      <Space size={6}>
                        <FilePptOutlined style={{ color: '#6366f1', fontSize: 16 }} />
                        <strong>PPT 逐页交互讲解链</strong>
                      </Space>
                      <Switch
                        loading={saving}
                        checked={draft.share_ppt_enabled}
                        checkedChildren="公开"
                        unCheckedChildren="关闭"
                        onChange={checked =>
                          void savePolicy(
                            { share_ppt_enabled: checked },
                            checked ? 'PPT 逐页交互只读链已开启' : 'PPT 只读链已关闭（原链接立即失效）',
                          )
                        }
                      />
                    </Space>
                    <div style={{ fontSize: 12, color: 'var(--lp-secondary)' }}>
                      免登录逐页翻看课件，叠加品牌水印与自动讲解字幕，支持 SVG 智能手势指针轨迹演播，禁用源文件导出。
                    </div>
                    <Space wrap size={8} align="center">
                      <Switch
                        size="small"
                        checked={draft.pointer_enabled}
                        onChange={checked => {
                          setDraft(prev => (prev ? { ...prev, pointer_enabled: checked } : prev));
                          void savePolicy({ pointer_enabled: checked }, '互动指针设置已更新');
                        }}
                      />
                      <span style={{ fontSize: 12 }}>启用互动讲解指针</span>
                      {draft.pointer_enabled && (
                        <Select
                          size="small"
                          style={{ width: 150 }}
                          value={draft.pointer_shape}
                          onChange={shape => {
                            setDraft(prev => (prev ? { ...prev, pointer_shape: shape } : prev));
                            void savePolicy({ pointer_shape: shape }, '互动指针样式已更新');
                          }}
                          options={POINTER_SHAPES}
                        />
                      )}
                    </Space>

                    {draft.share_ppt_enabled && draft.share_ppt_url ? (
                      <>
                        <div className="dist-link-box">
                          <span style={{ flex: 1 }}>{`${location.origin}${draft.share_ppt_url}`}</span>
                        </div>
                        <Space wrap size={8}>
                          <Button size="small" type="primary" icon={<CopyOutlined />} onClick={() => void copyLink(draft.share_ppt_url)}>
                            复制外链
                          </Button>
                          <Button size="small" icon={<ExportOutlined />} href={draft.share_ppt_url} target="_blank">
                            新窗口打开
                          </Button>
                          <Button
                            size="small"
                            icon={<SyncOutlined />}
                            loading={saving}
                            onClick={() => void savePolicy({ rotate_ppt_token: true }, '已重置 PPT 分享口令，旧链接立即失效')}
                          >
                            重置口令
                          </Button>
                        </Space>
                      </>
                    ) : (
                      <Alert type="info" showIcon title="开启上方开关即可生成免登录只读 PPT 链接" />
                    )}
                  </div>

                  {/* Link 2: Branded Watermarked MP4 Video */}
                  <div className={`dist-share-card${draft.share_video_enabled ? ' is-live' : ''}`}>
                    <Space style={{ justifyContent: 'space-between', width: '100%' }}>
                      <Space size={6}>
                        <VideoCameraOutlined style={{ color: '#0ea5e9', fontSize: 16 }} />
                        <strong>完整 MP4 视频只读链</strong>
                      </Space>
                      <Switch
                        loading={saving}
                        disabled={!selectedTarget.has_video}
                        checked={draft.share_video_enabled}
                        checkedChildren="公开"
                        unCheckedChildren="关闭"
                        onChange={checked =>
                          void savePolicy(
                            { share_video_enabled: checked },
                            checked ? '视频只读外链已开启（自动叠加品牌水印）' : '视频只读链已关闭（原链接立即失效）',
                          )
                        }
                      />
                    </Space>
                    <div style={{ fontSize: 12, color: 'var(--lp-secondary)' }}>
                      面向客户或学员的只读在线播放页，自动调用 FFmpeg 烧录品牌水印并缓存成片，与 PPT 外链独立控制启停。
                    </div>

                    {!selectedTarget.has_video ? (
                      <Alert
                        type="warning"
                        showIcon
                        title="该课件尚未生成数字人讲解视频"
                        action={
                          <Button size="small" type="link" href="/digital-human">
                            去生成
                          </Button>
                        }
                      />
                    ) : draft.share_video_enabled && draft.share_video_url ? (
                      <>
                        <div className="dist-link-box">
                          <span style={{ flex: 1 }}>{`${location.origin}${draft.share_video_url}`}</span>
                        </div>
                        <Space wrap size={8}>
                          <Button size="small" type="primary" icon={<CopyOutlined />} onClick={() => void copyLink(draft.share_video_url)}>
                            复制外链
                          </Button>
                          <Button size="small" icon={<ExportOutlined />} href={draft.share_video_url} target="_blank">
                            新窗口播放
                          </Button>
                          <Button
                            size="small"
                            icon={<SyncOutlined />}
                            loading={saving}
                            onClick={() => void savePolicy({ rotate_video_token: true }, '已重置视频分享口令，旧链接立即失效')}
                          >
                            重置口令
                          </Button>
                        </Space>
                      </>
                    ) : (
                      <Alert type="info" showIcon title="开启上方开关即可生成带水印的只读视频播放链" />
                    )}
                  </div>
                </div>
              </Card>
            </Space>
          )}
        </div>
      )}
    </div>
  );
}
