import { useEffect, useRef, useState } from 'react';
import { Alert, App, Button, Input, InputNumber, Select } from 'antd';
import { ArrowRightOutlined, CheckOutlined, InfoCircleOutlined, SlidersOutlined } from '@ant-design/icons';
import { bananaApi, type BananaModuleStatus } from '../../components/banana-slides/types';
import { YUNZHI_ICONS, YunzhiIcon } from '../../components/yunzhi-assets';

const textHints = {
  idea: '说明授课对象、核心内容和期望的画面风格…',
  outline: '粘贴逐页大纲，每页包含标题和要点…',
  descriptions: '粘贴每页的文案、版式和配图说明…',
};
type Source = keyof typeof textHints;

const SOURCE_CARDS: Array<{ key: Source; label: string; desc: string; image: string }> = [
  { key: 'idea', label: '主题与要求', desc: '输入一句话主题，AI 自动规划视觉分页结构', image: YUNZHI_ICONS.mod2kRedraw },
  { key: 'outline', label: '分页大纲', desc: '粘贴已有大纲，逐页拆解为 2K 海报构图', image: YUNZHI_ICONS.wizOutline },
  { key: 'descriptions', label: '逐页描述', desc: '精确控制每页文案、元素排布与画面风格', image: YUNZHI_ICONS.wizDetailed },
];

const DEPTH_CARDS = [
  { value: 'default', label: '智能生成', desc: 'AI 按主题自动平衡画面构图与文字密度', image: YUNZHI_ICONS.wizSmart },
  { value: 'concise', label: '简洁视觉', desc: '大幅留白与核心金句，突出海报冲击力', image: YUNZHI_ICONS.wizConcise },
  { value: 'detailed', label: '详细展开', desc: '信息密度更充实，适合知识科普与教学课件', image: YUNZHI_ICONS.wizDetailed },
];

export default function ImagePage() {
  const { message } = App.useApp();
  const [settings, setSettings] = useState<BananaModuleStatus>();
  const [error, setError] = useState('');
  const [retry, setRetry] = useState(0);
  const initialSearch = new URLSearchParams(location.search);
  const [source, setSource] = useState<Source>('idea');
  const [title, setTitle] = useState(() => initialSearch.get('topic') || '');
  const [notes, setNotes] = useState(() => initialSearch.get('brief') || '');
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

  return (
    <div className="creation-image-form">
      <div className="ac-guide-bubble">
        <span className="ac-guide-bubble__dot" aria-hidden="true" />
        <span>已进入 2K 视觉生图配置。确认画面参数后，我将先生成逐页视觉大纲供你微调。</span>
      </div>

      <div className="ac-config-card">
        <div className="ac-config-card__header">
          <span className="ac-config-card__title">
            <YunzhiIcon src={YUNZHI_ICONS.mod2kRedraw} size={26} />
            <span>2K 视觉课件参数配置</span>
          </span>
        </div>

        {/* Section 1: Input Source */}
        <div className="ac-config-section">
          <div className="ac-config-section__label">
            <span>1. 输入来源 (Input Source)</span>
          </div>
          <div className="ac-select-grid ac-select-grid--3" role="radiogroup" aria-label="已有内容">
            {SOURCE_CARDS.map(item => {
              const active = source === item.key;
              return (
                <button
                  key={item.key}
                  type="button"
                  role="radio"
                  aria-checked={active}
                  disabled={locked}
                  className={`ac-select-card${active ? ' is-active' : ''}`}
                  onClick={() => setSource(item.key)}
                >
                  <img className="ac-select-card__img" src={item.image} alt="" />
                  <div className="ac-select-card__body">
                    <div className="ac-select-card__title">{item.label}</div>
                    <div className="ac-select-card__desc">{item.desc}</div>
                  </div>
                  {active && <span className="ac-select-card__check" aria-hidden><CheckOutlined /></span>}
                </button>
              );
            })}
          </div>

          <div className="ac-ai-prompt-box">
            <input
              value={title}
              onChange={event => setTitle(event.target.value)}
              maxLength={255}
              placeholder="输入 2K 视觉课件标题（必填）…"
              aria-label="2K 视觉课件标题"
              disabled={locked}
            />
            <textarea
              value={notes}
              onChange={event => setNotes(event.target.value)}
              placeholder={textHints[source]}
              aria-label="2K 视觉课件内容要求"
              disabled={locked}
            />
          </div>
        </div>

        {error && (
          <Alert
            showIcon
            type="error"
            title={error}
            action={<Button size="small" onClick={() => setRetry(v => v + 1)}>重新读取风格</Button>}
          />
        )}
        {settings?.image?.configured === false && (
          <Alert showIcon type="warning" title="图片生成暂不可用，可以先准备大纲。请联系管理员启用绘图服务。" />
        )}

        {/* Section 2: Core Specifications */}
        <div className="ac-config-section">
          <div className="ac-config-section__label">
            <span>2. 核心参数 (Specifications)</span>
          </div>
          <div className="ac-spec-row">
            <div className="ac-spec-pill">
              <span className="ac-spec-pill__label">风格</span>
              <Select
                aria-label="视觉风格"
                value={settings ? style : undefined}
                onChange={setStyle}
                placeholder="选择风格"
                disabled={!settings || locked}
                loading={!settings && !error}
                options={settings?.presets.map(p => ({ label: p.name, value: p.id }))}
              />
            </div>
            <div className="ac-spec-pill">
              <span className="ac-spec-pill__label">页数</span>
              <InputNumber
                aria-label="目标页数"
                variant="borderless"
                min={3}
                max={30}
                precision={0}
                value={pages}
                disabled={locked}
                style={{ width: '100%' }}
                onChange={v => setPages(v || 8)}
              />
            </div>
            <div className="ac-spec-pill">
              <span className="ac-spec-pill__label">清晰度</span>
              <Select
                aria-label="清晰度"
                value={resolution}
                onChange={setResolution}
                disabled={locked}
                options={settings?.supported_resolutions?.map(value => ({ value, label: value })) || [{ value: '2K', label: '2K' }]}
              />
            </div>
            <div className="ac-spec-pill">
              <span className="ac-spec-pill__label">比例</span>
              <Select
                aria-label="比例"
                value={ratio}
                onChange={setRatio}
                disabled={locked}
                options={settings?.supported_aspect_ratios?.map(value => ({ value, label: value })) || [{ value: '16:9', label: '16:9' }]}
              />
            </div>
            <div className="ac-spec-pill">
              <span className="ac-spec-pill__label">语言</span>
              <Select
                aria-label="语言"
                value={language}
                onChange={setLanguage}
                disabled={locked}
                options={[
                  { label: '中文', value: 'zh' },
                  { label: 'English', value: 'en' },
                  { label: '日本語', value: 'ja' },
                  { label: '自动', value: 'auto' },
                ]}
              />
            </div>
          </div>
        </div>

        {/* Section 3: Content Depth (Image 5 3-Card Grid) */}
        <div className="ac-config-section">
          <div className="ac-config-section__label">
            <span>3. 内容丰富度 (Content Depth)</span>
          </div>
          <div className="ac-select-grid ac-select-grid--3" role="radiogroup" aria-label="内容详略">
            {DEPTH_CARDS.map(item => {
              const active = detail === item.value;
              return (
                <button
                  key={item.value}
                  type="button"
                  role="radio"
                  aria-checked={active}
                  disabled={locked}
                  className={`ac-select-card${active ? ' is-active' : ''}`}
                  onClick={() => setDetail(item.value)}
                >
                  <img className="ac-select-card__img" src={item.image} alt="" />
                  <div className="ac-select-card__body">
                    <div className="ac-select-card__title">{item.label}</div>
                    <div className="ac-select-card__desc">{item.desc}</div>
                  </div>
                  {active && <span className="ac-select-card__check" aria-hidden><CheckOutlined /></span>}
                </button>
              );
            })}
          </div>
          <Input.TextArea
            rows={2}
            aria-label="补充风格要求"
            placeholder="补充视觉氛围要求（选填）：例如低饱和莫兰迪蓝、扁平插画、玻璃拟态数据卡片…"
            disabled={locked}
            value={extraStyle}
            onChange={event => setExtraStyle(event.target.value)}
          />
        </div>

        {draftError && (
          <Alert
            type="warning"
            showIcon
            title="大纲生成失败，原稿已保存"
            description={draftError.message}
            action={<Button href={draftError.href}>打开原稿重试</Button>}
          />
        )}

        <div className="creation-composer__footer">
          <span className="creation-composer__hint">
            <InfoCircleOutlined aria-hidden />
            <span>先生成逐页视觉大纲，确认每页内容后再批量出图与局部重绘。</span>
          </span>
          <button
            type="button"
            className="ac-btn-ai"
            disabled={!settings || locked}
            onClick={() => void create()}
          >
            <span>{saving ? '正在生成大纲…' : '生成大纲并确认'}</span>
            <ArrowRightOutlined aria-hidden />
          </button>
        </div>
      </div>
    </div>
  );
}
