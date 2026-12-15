import { useEffect, useState } from 'react';
import { Alert, Button, Select, Upload } from 'antd';
import { BookOutlined, CheckOutlined, SlidersOutlined } from '@ant-design/icons';
import { errorText, request, type ApiData } from '../api';
import { YUNZHI_ASSETS, YUNZHI_BG, YUNZHI_ICONS, YunzhiIcon } from '../components/yunzhi-assets';
import type { Summary } from './eduslide';
import '../components/ambient-wizard.css';

const booksApi = '/api/eduslide/projects';

export default function TextbookStart() {
  const [books, setBooks] = useState<Summary[]>([]);
  const [working, setWorking] = useState(false);
  const [parser, setParser] = useState('fast');
  const [capabilities, setCapabilities] = useState<ApiData>({});
  const [error, setError] = useState('');
  const open = (id: string) => location.assign('/eduslide?project=' + encodeURIComponent(id));

  useEffect(() => {
    const controller = new AbortController();
    void request(booksApi, 'GET', undefined, controller.signal)
      .then(items => { if (!controller.signal.aborted) setBooks(items as Summary[]); })
      .catch(e => { if (!controller.signal.aborted) setError(e.message); });
    void request('/api/eduslide/status', 'GET', undefined, controller.signal)
      .then(data => { if (!controller.signal.aborted) setCapabilities(data); }).catch(() => {});
    return () => controller.abort();
  }, []);

  async function upload(file: File) {
    setWorking(true);
    setError('');
    try {
      if (file.size > 150 * 1024 * 1024 || !file.name.toLowerCase().endsWith('.pdf')) {
        throw new Error('请选择不超过 150 MB 的 PDF 教材。');
      }
      const form = new FormData();
      form.append('file', file);
      form.append('parser', parser);
      const response = await fetch(booksApi, { method: 'POST', body: form, credentials: 'same-origin' });
      const value = await response.json();
      if (!response.ok) throw new Error(errorText(value.detail));
      open(value.id);
    } catch (err) {
      setError((err as Error).message);
      setWorking(false);
    }
    return false;
  }

  return (
    <section className="book-workspace book-start ac-wizard-wrap">
      <div className="ac-ambient-bg" aria-hidden="true">
        <div className="ac-ambient-blob ac-ambient-blob--blue" />
        <div className="ac-ambient-blob ac-ambient-blob--pink" />
        <div className="ac-ambient-blob ac-ambient-blob--purple" />
        <div className="ac-glass-ring ac-glass-ring--left" />
        <div className="ac-glass-ring ac-glass-ring--right" />
      </div>

      <div className="ac-module-banner" style={{ backgroundImage: `url(${YUNZHI_BG.moduleTextbook})`, marginBottom: 18 }}>
        <div className="ac-module-banner__lead">
          <span className="ac-module-banner__badge" aria-hidden="true">
            <YunzhiIcon src={YUNZHI_ICONS.modChapterSplit} size={38} />
          </span>
          <div className="ac-module-banner__copy">
            <h1>教材拆章</h1>
            <p>自动识别长教材章节并保留原书高清插图，按课次批量备课并登记主课件。</p>
          </div>
        </div>
        <div className="ac-module-banner__actions">
          <Button size="large" href="/library/textbooks" icon={<BookOutlined />}>我的教材</Button>
        </div>
      </div>

      <div className="ac-guide-bubble">
        <span className="ac-guide-bubble__dot" aria-hidden="true" />
        <span>选择解析方式后上传 PDF 教材，或从下方直接打开已上传的原书继续编排课次。</span>
      </div>

      {error && <Alert type="error" showIcon title={error} style={{ marginBottom: 16 }} />}

      <div className="ac-config-card">
        <div className="ac-config-card__header">
          <span className="ac-config-card__title">
            <SlidersOutlined aria-hidden />
            <span>上传新教材</span>
          </span>
        </div>

        <div className="ac-config-section">
          <div className="ac-config-section__label">
            <span>1. 选择教材解析方式 (Parser Mode)</span>
          </div>
          <div className="ac-select-grid" role="radiogroup" aria-label="教材解析方式">
            <button
              type="button"
              role="radio"
              aria-checked={parser === 'fast'}
              disabled={working}
              className={`ac-select-card${parser === 'fast' ? ' is-active' : ''}`}
              onClick={() => setParser('fast')}
            >
              <YunzhiIcon src={YUNZHI_ICONS.modTextbookFast} size={52} className="ac-select-card__img" />
              <div className="ac-select-card__body">
                <div className="ac-select-card__title">快速提取 · 文字版 PDF</div>
                <div className="ac-select-card__desc">极速读取文字章节目录与内嵌插图，适合常规电子版教材</div>
              </div>
              {parser === 'fast' && <span className="ac-select-card__check" aria-hidden><CheckOutlined /></span>}
            </button>

            <button
              type="button"
              role="radio"
              aria-checked={parser === 'mineru'}
              disabled={working}
              className={`ac-select-card${parser === 'mineru' ? ' is-active' : ''}`}
              onClick={() => setParser('mineru')}
            >
              <YunzhiIcon src={YUNZHI_ICONS.modTextbookMineru} size={52} className="ac-select-card__img" />
              <div className="ac-select-card__body">
                <div className="ac-select-card__title">深度解析 · 扫描件、公式与原图</div>
                <div className="ac-select-card__desc">通过 MinerU 高精识别复杂公式、扫描版面与高精度原书图注</div>
              </div>
              {parser === 'mineru' && <span className="ac-select-card__check" aria-hidden><CheckOutlined /></span>}
            </button>
          </div>
          {parser === 'mineru' && capabilities.mineru?.reachable === false && (
            <Alert type="warning" showIcon title="深度解析服务暂不可用，可先选用快速提取模式。" />
          )}
        </div>

        <div className="ac-config-section">
          <div className="ac-config-section__label">
            <span>2. 上传 PDF 原书文件</span>
          </div>
          <Upload.Dragger
            accept=".pdf,application/pdf"
            maxCount={1}
            disabled={working}
            showUploadList={false}
            beforeUpload={file => { void upload(file); return false; }}
          >
            <div className="ac-pptx-drop-hero">
              <img className="ac-3d-icon ac-3d-icon--lg" src={YUNZHI_ASSETS.modeTextbook} alt="" />
              <strong>{working ? '正在上传并解析教材…' : '拖入或点击选择 PDF 教材'}</strong>
              <span>支持最大 150 MB 的整本教材，解析后可按章节或页码灵活拆分课次。</span>
            </div>
          </Upload.Dragger>
        </div>

        {!!books.length && (
          <div className="ac-config-section">
            <div className="ac-config-section__label">
              <span>或继续编排已有教材</span>
              <small>共 {books.length} 本</small>
            </div>
            <Select
              size="large"
              aria-label="打开已有教材"
              placeholder="搜索并打开已有教材"
              showSearch
              optionFilterProp="label"
              disabled={working}
              options={books.map(b => ({ label: b.name, value: b.id }))}
              onChange={open}
            />
          </div>
        )}
      </div>
    </section>
  );
}
