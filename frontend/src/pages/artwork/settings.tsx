import { useEffect, useRef, useState } from 'react';
import { Alert, App, Button, Card, Input, Popconfirm, Select, Space, Spin } from 'antd';
import { SaveOutlined, UploadOutlined } from '@ant-design/icons';
import { bananaApi, type BananaProjectItem, type BananaStylePreset } from '../../components/banana-slides/types';

type Props = {
  project: BananaProjectItem;
  onChange: (project: BananaProjectItem) => void;
  busy: boolean;
  linked: boolean;
  onOutline: () => Promise<void>;
  onDelete: () => Promise<void>;
  onContinue: () => void;
};

export default function ArtworkSettings({ project, onChange, busy, linked, onOutline, onDelete, onContinue }: Props) {
  const { message } = App.useApp();
  const [presets, setPresets] = useState<BananaStylePreset[]>([]);
  const [ratios, setRatios] = useState(['16:9', '4:3', '9:16', '3:4', '1:1']);
  const [retry, setRetry] = useState(0);
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);
  const [draft, setDraft] = useState(() => {
    const legacy: Record<string, string> = { 'tech-dark': 'tech-modern', 'academic-clean': 'academic-formal', 'editorial-magazine': 'editorial' };
    const preset = project.style_preset_id || 'business-simple';
    return {
      title: project.title,
      style_preset_id: legacy[preset] || preset,
      style_prompt: project.style_prompt || '',
      aspect_ratio: project.aspect_ratio,
      resolution: project.resolution,
      detail_level: project.detail_level,
      extra_requirements: project.extra_requirements || '',
    };
  });
  const fileRef = useRef<HTMLInputElement>(null);
  const locked = busy || saving;
  useEffect(() => {
    let active = true;
    setError('');
    void bananaApi.getStatus().then(result => {
      if (!result.presets?.length) throw new Error('暂时没有可用的视觉风格');
      if (!active) return;
      setPresets(result.presets);
      if (result.supported_aspect_ratios?.length) setRatios(result.supported_aspect_ratios);
    }).catch(reason => { if (active) setError(reason.message || '风格加载失败'); });
    return () => { active = false; };
  }, [retry]);

  async function save(action: () => Promise<BananaProjectItem>, after?: () => void) {
    if (locked) return;
    setSaving(true);
    try {
      const updated = await action();
      onChange(updated);
      message.success('已保存');
      after?.();
    } catch (reason) {
      message.error((reason as Error).message || '保存失败');
    } finally { setSaving(false); }
  }

  const update = () => bananaApi.updateProject(project.id, { ...draft, title: draft.title.trim() || project.title });
  return <Card title="原稿设置">
    <Space orientation="vertical" size={16} style={{ width: '100%' }}>
      <Input aria-label="原稿标题" addonBefore="标题" maxLength={255} value={draft.title} onChange={e => setDraft({ ...draft, title: e.target.value })} />
      {error ? <Alert type="error" title={error} action={<Button onClick={() => setRetry(v => v + 1)}>重试</Button>} />
        : !presets.length ? <Spin /> : <div className="banana-preset-grid">
          {presets.map(preset => <button key={preset.id} type="button" aria-pressed={draft.style_preset_id === preset.id}
            className={'banana-preset-card' + (draft.style_preset_id === preset.id ? ' is-selected' : '')}
            onClick={() => setDraft({ ...draft, style_preset_id: preset.id })}>
            <span className="banana-preset-swatch" style={{ background: preset.bg_preview }}>
              <span className="banana-preset-dot" style={{ background: preset.accent }} />
            </span>
            <span className="banana-preset-name">{preset.name}</span>
            <span className="banana-preset-tagline">{preset.tagline}</span>
          </button>)}
        </div>}
      <Input.TextArea aria-label="补充风格要求" placeholder="补充风格要求" rows={2} value={draft.style_prompt}
        onChange={e => setDraft({ ...draft, style_prompt: e.target.value })} />
      <Space align="center" wrap>
        <input ref={fileRef} type="file" accept="image/*" hidden onChange={e => {
          const file = e.target.files?.[0];
          if (file) void save(() => bananaApi.uploadStyleImage(project.id, file));
          e.target.value = '';
        }} />
        <Button icon={<UploadOutlined />} disabled={locked} onClick={() => fileRef.current?.click()}>上传风格参考图</Button>
        {project.style_ref_image_url && <>
          <img src={project.style_ref_image_url} alt="风格参考图" style={{ height: 64, borderRadius: 8 }} />
          <Button danger disabled={locked} onClick={() => void save(() => bananaApi.deleteStyleImage(project.id))}>移除参考图</Button>
        </>}
      </Space>
      <Space wrap size={12}>
        <Select aria-label="画面比例" value={draft.aspect_ratio} style={{ width: 106 }}
          onChange={aspect_ratio => setDraft({ ...draft, aspect_ratio })}
          options={ratios.map(value => ({ value }))} />
        <Select aria-label="清晰度" value={draft.resolution} style={{ width: 106 }}
          onChange={resolution => setDraft({ ...draft, resolution })}
          options={['1K', '2K', '4K'].map(value => ({ value }))} />
        <Select aria-label="文字密度" value={draft.detail_level} style={{ width: 120 }}
          onChange={detail_level => setDraft({ ...draft, detail_level })}
          options={[{ label: '视觉精简', value: 'concise' }, { label: '适中', value: 'default' }, { label: '内容充实', value: 'detailed' }]} />
      </Space>
      <Input.TextArea aria-label="全局要求" placeholder="对所有页面生效的额外要求" rows={2}
        value={draft.extra_requirements} onChange={e => setDraft({ ...draft, extra_requirements: e.target.value })} />
      <Space wrap>
        <Button icon={<SaveOutlined />} disabled={locked} onClick={() => void save(update)}>保存设置</Button>
        <Button type="primary" disabled={locked} loading={saving} onClick={() => void save(update, project.pages?.length ? onContinue : onOutline)}>
          {project.pages?.length ? '保存并查看大纲' : '保存并生成大纲'}
        </Button>
        {!linked && <Popconfirm title="删除这份原稿？" description="所有原图版本也会删除，原稿的分享链接将失效。"
          okText="确认删除" cancelText="取消" okButtonProps={{ danger: true }} onConfirm={onDelete}>
          <Button type="text" danger disabled={locked}>删除原稿</Button>
        </Popconfirm>}
      </Space>
    </Space>
  </Card>;
}
