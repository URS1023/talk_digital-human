import { useEffect, useRef, useState } from 'react';
import { Alert, App, Button, Collapse, Input, InputNumber, Select, Space } from 'antd';
import { ThunderboltOutlined } from '@ant-design/icons';
import { bananaApi, type BananaModuleStatus } from '../../components/banana-slides/types';

const textHints = {
  idea: '说明授课对象、核心内容和期望的画面风格。',
  outline: '粘贴逐页大纲，每页包含标题和要点。',
  descriptions: '粘贴每页的文案、版式和配图说明。',
};
type Source = keyof typeof textHints;

export default function ImagePage() {
  const { message } = App.useApp();
  const [settings, setSettings] = useState<BananaModuleStatus>();
  const [error, setError] = useState('');
  const [retry, setRetry] = useState(0);
  const [source, setSource] = useState<Source>('idea');
  const [title, setTitle] = useState('');
  const [notes, setNotes] = useState('');
  const [pages, setPages] = useState<number>(8);
  const [style, setStyle] = useState('business-simple');
  const [detail, setDetail] = useState('default');
  const [ratio, setRatio] = useState('16:9');
  const [resolution, setResolution] = useState('2K');
  const [language, setLanguage] = useState('zh');
  const [extraStyle, setExtraStyle] = useState('');
  const [saving, setSaving] = useState(false);
  const [draftError, setDraftError] = useState<{ href: string; message: string }>();
  const submitting = useRef(false);
  const mounted = useRef(false);
  useEffect(() => {
    mounted.current = true;
    return () => { mounted.current = false; };
  }, []);
  useEffect(() => {
    let active = true;
    setError('');
    void bananaApi.getStatus().then(value => {
      if (!active) return;
      if (!value.presets?.length) throw new Error('暂时没有可用的视觉风格');
      setSettings(value);
      setStyle(current => value.presets.some(p => p.id === current) ? current : value.presets[0].id);
    }).catch(reason => { if (active) setError(reason.message || '风格载入失败'); });
    return () => { active = false; };
  }, [retry]);

  async function create() {
    const idea = [title.trim(), notes.trim()].filter(Boolean).join('\n');
    if (!idea || (source !== 'idea' && !notes.trim())) {
      return void message.warning(source === 'idea' ? '请输入课件主题或内容要求' : '请填写要导入的内容');
    }
    if (submitting.current || !settings?.presets.some(p => p.id === style)) return;
    submitting.current = true;
    setSaving(true);
    let href = '';
    try {
      const project = await bananaApi.createProject({
        title: title.trim() || idea.slice(0, 40), creation_type: source,
        idea_prompt: source === 'idea' ? idea : '',
        outline_text: source === 'outline' ? notes.trim() : '',
        description_text: source === 'descriptions' ? notes.trim() : '',
        target_page_count: pages, style_preset_id: style, style_prompt: extraStyle.trim(),
        detail_level: detail, language, resolution, aspect_ratio: ratio,
      });
      href = '/courseware/artwork/' + encodeURIComponent(project.id);
      if (!mounted.current) return;
      await bananaApi.generateOutline(project.id);
      if (mounted.current) location.assign(href);
    } catch (reason) {
      if (!mounted.current) return;
      const why = (reason as Error).message || '请稍后重试';
      if (href) setDraftError({ href, message: why });
      else {
        submitting.current = false;
        message.error(why);
      }
      setSaving(false);
    }
  }

  const locked = saving || !!draftError;
  return <div className="ac-wizard-panel creation-image-form">
    <Space wrap>
      <span>已有内容</span>
      <Select aria-label="已有内容" value={source} onChange={setSource} disabled={locked} options={[
        { label: '主题与要求', value: 'idea' }, { label: '分页大纲', value: 'outline' }, { label: '逐页描述', value: 'descriptions' },
      ]} />
    </Space>
    <div className="ac-ai-prompt-box">
      <input value={title} onChange={event => setTitle(event.target.value)} maxLength={255}
        placeholder="输入课件标题" aria-label="2K 视觉课件标题" disabled={locked} />
      <textarea value={notes} onChange={event => setNotes(event.target.value)} placeholder={textHints[source]}
        aria-label="2K 视觉课件内容要求" disabled={locked} />
    </div>
    {error && <Alert showIcon type="error" title={error}
      action={<Button size="small" onClick={() => setRetry(v => v + 1)}>重新读取风格</Button>} />}
    {settings?.image?.configured === false && <Alert showIcon type="warning" title="图片生成暂不可用，可以先准备大纲。请联系管理员启用绘图服务。" />}
    <div className="creation-fields">
      <label>目标页数<InputNumber aria-label="目标页数" min={3} max={30} precision={0} value={pages} disabled={locked} onChange={v => setPages(v || 8)} /></label>
      <label>视觉风格<Select aria-label="视觉风格" value={settings ? style : undefined} onChange={setStyle}
        placeholder="选择风格" disabled={!settings || locked} loading={!settings && !error}
        options={settings?.presets.map(p => ({ label: p.name, value: p.id }))} /></label>
      <label>内容详略<Select aria-label="内容详略" value={detail} onChange={setDetail} disabled={locked} options={[
        { value: 'concise', label: '精简' }, { value: 'default', label: '标准' }, { value: 'detailed', label: '详细' },
      ]} /></label>
    </div>
    <Collapse ghost items={[{ key: 'advanced', label: '画面比例、清晰度与语言', children: <Space orientation="vertical" size={16} style={{ width: '100%' }}>
      <div className="creation-fields">
        <label>比例<Select aria-label="比例" value={ratio} onChange={setRatio} disabled={locked}
          options={settings?.supported_aspect_ratios?.map(value => ({ value }))} /></label>
        <label>清晰度<Select aria-label="清晰度" value={resolution} onChange={setResolution} disabled={locked}
          options={settings?.supported_resolutions?.map(value => ({ value }))} /></label>
        <label>语言<Select aria-label="语言" value={language} onChange={setLanguage} disabled={locked}
          options={[{ label: '中文', value: 'zh' }, { label: 'English', value: 'en' }, { label: '日本語', value: 'ja' }, { label: '自动', value: 'auto' }]} /></label>
      </div>
      <Input.TextArea rows={2} aria-label="补充风格要求" placeholder="补充风格要求，例如主色、字体、视觉氛围" disabled={locked}
        value={extraStyle} onChange={event => setExtraStyle(event.target.value)} />
    </Space> }]} />
    {draftError && <Alert type="warning" showIcon title="大纲生成失败，原稿已保存" description={draftError.message}
      action={<Button href={draftError.href}>打开原稿重试</Button>} />}
    <div className="ac-wizard-param-bar">
      <span>先生成大纲。逐页确认后再开始绘图。</span>
      <Button type="primary" icon={<ThunderboltOutlined />} loading={saving} disabled={!settings || locked}
        onClick={() => void create()}>{saving ? '正在生成大纲…' : '生成大纲并确认'}</Button>
    </div>
  </div>;
}
