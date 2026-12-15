import { useEffect, useState } from 'react';
import { Alert, App, Button, Input, InputNumber, Select } from 'antd';
import { ArrowLeftOutlined, ArrowRightOutlined, CheckOutlined, DownOutlined, EditOutlined, UpOutlined } from '@ant-design/icons';
import { bananaApi, type BananaModuleStatus } from '../../components/banana-slides/types';
import { type ImageDraft, type ImageSubmission, useCreationDraft } from '../../components/creation-draft';
import { YUNZHI_ICONS, YunzhiIcon } from '../../components/yunzhi-assets';
import { navigatePage } from '../../navigation';
import './image.css';

const textHints = {
  idea: '补充授课对象、核心内容和画面要求（选填）',
  outline: '粘贴逐页大纲，每页包含标题和要点…',
  descriptions: '粘贴每页的文案、版式和配图说明…',
};
type Source = keyof typeof textHints;

const formats = [
  ['16:9', '横屏演示'], ['9:16', '竖屏宣传册'], ['3:4', '宣传海报'], ['1:1', '社媒方图'],
];
const visuals = [
  ['commercial-brochure', YUNZHI_ICONS.wizEditorial],
  ['real-photography', YUNZHI_ICONS.modImageGallery],
  ['premium-infographic', YUNZHI_ICONS.wizDiagram],
  ['teaching-illustration', YUNZHI_ICONS.sceneEducation],
];
const depths = [['concise', '视觉精简'], ['default', '适中'], ['detailed', '内容充实']];

export default function ImagePage() {
  const { message } = App.useApp();
  const [settings, setSettings] = useState<BananaModuleStatus>();
  const [error, setError] = useState('');
  const [retry, setRetry] = useState(0);
  const { draft } = useCreationDraft();
  const [initial] = useState<ImageDraft>(() => {
    const entry = location.pathname + location.search;
    const query = new URLSearchParams(location.search);
    const title = query.get('topic') || '';
    const saved = draft.current.image;
    // Back/Forward restores the original URL even when the user has edited the pill.
    if (saved?.entry === entry) return saved;
    return { entry, title, notes: query.get('brief') || '' };
  });
  const options = initial.options;
  const [expanded, setExpanded] = useState(!initial.title.trim());
  const [advanced, setAdvanced] = useState(options?.advanced ?? false);
  const [source, setSource] = useState<Source>(options?.source ?? 'idea');
  const [title, setTitle] = useState(initial.title);
  const [notes, setNotes] = useState(initial.notes);
  const [pages, setPages] = useState(options?.pages ?? 8);
  const [style, setStyle] = useState(options?.style ?? visuals[0][0]);
  const [detail, setDetail] = useState(options?.detail ?? 'default');
  const [ratio, setRatio] = useState(options?.ratio ?? '16:9');
  const [resolution, setResolution] = useState(options?.resolution ?? '2K');
  const [language, setLanguage] = useState(options?.language ?? 'zh');
  const [extraStyle, setExtraStyle] = useState(options?.extraStyle ?? '');
  const [submission, setSubmission] = useState(initial.submission);
  const [draftError, setDraftError] = useState<{ href: string; message: string }>();
  const saving = !!submission && !draftError;

  useEffect(() => {
    draft.current.image = {
      entry: initial.entry, title, notes, submission,
      options: { source, pages, style, detail, ratio, resolution, language, extraStyle, advanced },
    };
  }, [draft, initial.entry, title, notes, submission, source, pages, style, detail, ratio, resolution, language, extraStyle, advanced]);

  useEffect(() => {
    if (!submission) return;
    let active = true;
    async function resume(task: ImageSubmission) {
      let href = '';
      try {
        const project = await task.project;
        if (!active) return;
        href = '/courseware/artwork/' + encodeURIComponent(project.id);
        task.outline ??= bananaApi.generateOutline(project.id);
        await task.outline;
        if (active && draft.current.image?.submission === task) {
          draft.current.image = undefined;
          location.assign(href);
        }
      } catch (reason) {
        if (!active) return;
        const why = (reason as Error).message || '请稍后重试';
        if (href) setDraftError({ href, message: why });
        else {
          setSubmission(undefined);
          message.error(why);
        }
      }
    }
    void resume(submission);
    return () => { active = false; };
  }, [draft, message, submission]);

  useEffect(() => {
    let active = true;
    setError('');
    void bananaApi.getStatus().then(value => {
      if (!active) return;
      if (!value.presets?.length) throw new Error('暂时没有可用的视觉风格');
      setSettings(value);
      setStyle(current => value.presets.some(p => p.id === current) ? current : value.presets[0].id);
      const ratios = value.supported_aspect_ratios;
      const resolutions = value.supported_resolutions;
      if (ratios?.length) setRatio(current => ratios.includes(current) ? current : ratios[0]);
      if (resolutions?.length) setResolution(current => resolutions.includes(current) ? current : resolutions[0]);
    }).catch(reason => { if (active) setError(reason.message || '风格载入失败'); });
    return () => { active = false; };
  }, [retry]);

  function create() {
    const idea = [title.trim(), notes.trim()].filter(Boolean).join('\n');
    if (!idea || (source !== 'idea' && !notes.trim())) {
      setExpanded(true);
      return void message.warning(source === 'idea' ? '请输入课件主题或内容要求' : '请填写要导入的内容');
    }
    const image = draft.current.image;
    if (!image || image.submission || !settings?.presets.some(p => p.id === style)) return;
    image.submission = {
      project: bananaApi.createProject({
        title: title.trim() || idea.slice(0, 40),
        creation_type: source,
        idea_prompt: source === 'idea' ? idea : '',
        outline_text: source === 'outline' ? notes.trim() : '',
        description_text: source === 'descriptions' ? notes.trim() : '',
        target_page_count: pages,
        style_preset_id: style,
        style_prompt: extraStyle.trim(),
        detail_level: detail,
        language,
        resolution,
        aspect_ratio: ratio,
      }),
    };
    setSubmission(image.submission);
  }

  const locked = saving || !!draftError;
  const presets = settings?.presets ?? [];
  const featured = visuals.flatMap(([id, image]) => {
    const preset = presets.find(p => p.id === id);
    return preset ? [{ ...preset, image }] : [];
  });
  const cards = featured.length ? featured : presets.slice(0, 4).map(p => ({ ...p, image: YUNZHI_ICONS.wizEditorial }));
  const selectedStyle = presets.find(p => p.id === style);
  const ratios = settings?.supported_aspect_ratios;
  const extraFormat = !formats.some(([value]) => value === ratio);
  const extraPreset = selectedStyle && !cards.some(p => p.id === style);

  return (
    <div className="creation-composer creation-image-form image-wizard ac-stagger">
      <div className="ac-wizard-topbar">
        <div className="ac-guide-bubble">
          <span className="ac-guide-bubble__dot" aria-hidden="true" />
          选好画幅和风格，先看看每一页的大纲。
        </div>
        <div className="image-wizard__actions">
          {!!title.trim() && (
            <button type="button" className="ac-topic-pill" disabled={locked} title={title.trim()}
              aria-expanded={expanded} aria-controls="image-topic" onClick={() => setExpanded(v => !v)}>
              <EditOutlined aria-hidden />
              <span className="ac-topic-pill__text">{title.trim()}</span>
              <span className="ac-topic-pill__edit">{expanded ? '收起' : '修改'}</span>
            </button>
          )}
          <Button icon={<ArrowLeftOutlined aria-hidden />} disabled={saving} onClick={() => navigatePage('/create')}>上一步</Button>
        </div>
      </div>
      <div className="ac-config-card">
        <div className="ac-config-card__header">
          <span className="ac-config-card__title">
            <YunzhiIcon src={YUNZHI_ICONS.mod2kRedraw} size={26} />
            2K 视觉课件
          </span>
          <span className="image-wizard__summary">{ratio} · {selectedStyle?.name || '载入风格中'} · {pages} 页</span>
        </div>
        <div id="image-topic" hidden={!expanded}>
          <div className="ac-config-section">
            <Select<Source> aria-label="已有内容" value={source} disabled={locked} onChange={setSource}
              options={[{ value: 'idea', label: '主题与要求' }, { value: 'outline', label: '分页大纲' }, { value: 'descriptions', label: '逐页描述' }]} />
            <div className="ac-ai-prompt-box">
              <input value={title} onChange={event => setTitle(event.target.value)} maxLength={255}
                placeholder="课件主题" aria-label="2K 视觉课件标题" disabled={locked} />
              <textarea value={notes} onChange={event => setNotes(event.target.value)} rows={3}
                placeholder={textHints[source]} aria-label="2K 视觉课件内容要求" disabled={locked} />
            </div>
          </div>
        </div>
        {error && <Alert showIcon type="error" title={error}
          action={<Button size="small" onClick={() => setRetry(v => v + 1)}>重新读取风格</Button>} />}
        {settings?.image?.configured === false && (
          <Alert showIcon type="warning" title="图片生成暂不可用，可以先准备大纲。请联系管理员启用绘图服务。" />
        )}
        <div className="ac-config-section">
          <div className="ac-config-section__label">画幅与形态{extraFormat && ' · ' + ratio}</div>
          <div className="image-wizard__grid" role="radiogroup" aria-label="画幅与形态">
            {formats.map(([value, name]) => (
              <label key={value} className="image-choice">
                <input type="radio" name="aspect" aria-label={value + ' ' + name} checked={ratio === value}
                  disabled={locked || (!!ratios?.length && !ratios.includes(value))} onChange={() => setRatio(value)} />
                <span className="image-choice__shape" aria-hidden><i style={{ aspectRatio: value.replace(':', '/') }} /></span>
                <span className="image-choice__copy"><strong>{name}</strong><small>{value}</small></span>
                {ratio === value && <CheckOutlined aria-hidden />}
              </label>
            ))}
          </div>
        </div>
        <div className="ac-config-section">
          <div className="ac-config-section__label">视觉风格{extraPreset && ' · ' + selectedStyle.name}</div>
          <div className="image-wizard__grid" role="radiogroup" aria-label="视觉风格" aria-busy={!settings && !error}>
            {cards.map(p => (
              <label key={p.id} className="image-choice">
                <input type="radio" name="visual-style" aria-label={p.name} checked={style === p.id}
                  disabled={locked} onChange={() => setStyle(p.id)} />
                <YunzhiIcon src={p.image} size={42} />
                <span className="image-choice__copy"><strong>{p.name}</strong><small>{p.tagline}</small></span>
                {style === p.id && <CheckOutlined aria-hidden />}
              </label>
            ))}
          </div>
        </div>
        <div className="image-wizard__depth">
          <span className="ac-config-section__label">内容详略</span>
          <div className="image-wizard__segments" role="radiogroup" aria-label="内容详略">
            {depths.map(([key, name]) => (
              <label key={key}><input type="radio" name="depth" checked={detail === key}
                disabled={locked} onChange={() => setDetail(key)} />{name}</label>
            ))}
          </div>
        </div>
        <button type="button" className="ac-advanced-toggle" aria-expanded={advanced} aria-controls="image-advanced"
          onClick={() => setAdvanced(v => !v)}>
          更多高级选项{advanced ? <UpOutlined aria-hidden /> : <DownOutlined aria-hidden />}
        </button>
        <div id="image-advanced" hidden={!advanced}>
          <div className="image-wizard__advanced">
            <label>目标页数<InputNumber aria-label="目标页数" min={3} max={30} precision={0} value={pages}
              disabled={locked} onChange={v => setPages(v ?? 8)} /></label>
            <label>分辨率<Select aria-label="分辨率" value={resolution} onChange={setResolution} disabled={locked}
              options={(settings?.supported_resolutions || ['2K']).map(value => ({ value, label: value }))} /></label>
            <label>全部画幅<Select aria-label="全部画幅" value={ratio} onChange={setRatio} disabled={locked}
              options={(ratios || formats.map(([value]) => value)).map(value => ({ value, label: value }))} /></label>
            <label>语言<Select aria-label="语言" value={language} onChange={setLanguage} disabled={locked}
              options={[{ label: '中文', value: 'zh' }, { label: 'English', value: 'en' },
                { label: '日本語', value: 'ja' }, { label: '自动', value: 'auto' }]} /></label>
            <label>全部风格<Select aria-label="全部风格" value={selectedStyle?.id} onChange={setStyle} disabled={!settings || locked}
              options={presets.map(p => ({ label: p.name, value: p.id }))} /></label>
          </div>
          <Input.TextArea rows={2} aria-label="补充风格要求" placeholder="补充风格要求，例如暖色调、增加图注（选填）"
            disabled={locked} value={extraStyle} onChange={event => setExtraStyle(event.target.value)} />
        </div>
        {draftError && (
          <Alert type="warning" showIcon title="大纲生成失败，原稿已保存" description={draftError.message}
            action={<Button href={draftError.href}>打开原稿重试</Button>} />
        )}
        <div className="creation-composer__footer">
          <span className="creation-composer__hint">确认大纲后再绘制页面，生成的图片可以框选重绘。</span>
          <button type="button" className="ac-btn-ai" disabled={!settings || locked} onClick={() => void create()}>
            <span>{saving ? '正在生成大纲…' : '生成大纲并确认'}</span><ArrowRightOutlined aria-hidden />
          </button>
        </div>
      </div>
    </div>
  );
}
