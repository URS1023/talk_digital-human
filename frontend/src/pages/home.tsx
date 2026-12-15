import { useState } from 'react';
import { Button } from 'antd';
import { ArrowRightOutlined, ArrowUpOutlined, PlayCircleOutlined } from '@ant-design/icons';
import type { ApiData } from '../api';
import { YUNZHI_BG, YUNZHI_ICONS, YunzhiIcon } from '../components/yunzhi-assets';
import './home.css';

const EXAMPLES = [
  {
    key: 'launch',
    label: '产品发布',
    badge: '矢量 + AI 精修',
    title: '新一代智能制造平台发布提案',
    subtitle: '强视觉层次、清晰数据指标与产品叙事结构，一键直出发布会质感演示。',
    bg: YUNZHI_BG.modulePpt,
    icon: YUNZHI_ICONS.wizKeynote,
    theme: 'launch',
    kicker: 'PRODUCT KEYNOTE · 2026',
    headline: '从算力到生产力：AI 原生智造引擎',
    metrics: [
      { value: '3.8×', label: '产线排程提效' },
      { value: '99.4%', label: '质检准确率' },
      { value: '-42%', label: '运维综合成本' },
    ],
    footer: '产品发布 / 品牌提案 / 商业路演',
  },
  {
    key: 'data',
    label: '数据洞察',
    badge: '可视化图表',
    title: 'Q4 增长复盘与市场策略洞察',
    subtitle: '自动把复杂报表与调研文档转化为论断清晰的图表页面，结论一眼可见。',
    bg: YUNZHI_BG.moduleTemplates,
    icon: YUNZHI_ICONS.sceneFinance,
    theme: 'data',
    kicker: 'EXECUTIVE ANALYTICS',
    headline: '高价值客群复购率连续 4 季度跃升',
    bars: [
      { label: 'Q1', pct: 42 },
      { label: 'Q2', pct: 58 },
      { label: 'Q3', pct: 74 },
      { label: 'Q4', pct: 94 },
    ],
    footer: '经营复盘 / 咨询分析 / 行业研究',
  },
  {
    key: 'course',
    label: '课程教学',
    badge: '教材 PDF 拆章',
    title: '人工智能通识课 · 第三章 机器学习直觉',
    subtitle: '上传原书教材自动识别目录与高清插图，按课次批量成稿并生成双语讲稿。',
    bg: YUNZHI_BG.moduleTextbook,
    icon: YUNZHI_ICONS.modChapterSplit,
    theme: 'course',
    kicker: 'SMART COURSEWARE · CHAPTER 03',
    headline: '三步看懂梯度下降与模型泛化',
    steps: [
      { icon: YUNZHI_ICONS.wizOutline, label: '数据特征提取' },
      { icon: YUNZHI_ICONS.actAiMagic, label: '损失函数寻优' },
      { icon: YUNZHI_ICONS.sceneEducation, label: '课堂实例验证' },
    ],
    footer: '高校教案 / 企业内训 / 知识科普',
  },
  {
    key: 'video',
    label: '数字人播讲',
    badge: '一键双链交付',
    title: '1080p 绿幕数字人 + 智能手势指针成片',
    subtitle: '同一份课件直接配音制片，支持极速 2D 与真人演播双轨，一键输出互动与视频双链。',
    bg: YUNZHI_BG.moduleVideo,
    icon: YUNZHI_ICONS.modPptVideo,
    theme: 'video',
    kicker: 'DIGITAL HUMAN VIDEO STUDIO',
    headline: '课件秒变专业级播讲微课视频',
    tags: ['真人绿幕抠像', '智能手势讲解指针', '字幕与品牌防盗水印'],
    footer: '在线课程 / 产品演示 / 企业培训视频',
  },
] as const;

const WORKFLOW = [
  {
    number: '01',
    title: '一句话或一份资料起步',
    description: '输入主题、上传 Word / PDF / 教材原书，或直接导入已有 PPTX，两步极简引导零负担进入创作。',
    icon: YUNZHI_ICONS.navCreate,
    tint: 'var(--ac-pastel-indigo)',
  },
  {
    number: '02',
    title: '矢量 + 2K 视觉双模精修',
    description: '自动修复排版、内置全页 AI 视觉对话审查与局部重绘，同时支持自由设计与企业级模板包。',
    icon: YUNZHI_ICONS.mod2kRedraw,
    tint: 'var(--ac-pastel-violet)',
  },
  {
    number: '03',
    title: '数字人播讲与双链交付',
    description: '逐页生成讲稿与手势指针，一键导出 PPTX / PDF / 1080p 讲解视频及带水印的互动分享双链。',
    icon: YUNZHI_ICONS.modPptVideo,
    tint: 'var(--ac-pastel-azure)',
  },
];

const CAPABILITIES = [
  {
    icon: YUNZHI_ICONS.wizSmart,
    title: '原生可编辑矢量课件 · 永不锁死排版',
    description: '每一页文字、图标与图表均可自由双击编辑或对话式 AI 定点修改，内置自动排版巡检防止错位与空白。',
  },
  {
    icon: YUNZHI_ICONS.modChapterSplit,
    title: '教材 PDF 深度拆章 · 保留原书插图',
    description: '智能解析长篇教材目录结构，精准提取原书图表与公式，按课次一键批量生成整学期教学课件。',
  },
  {
    icon: YUNZHI_ICONS.navAvatars,
    title: '本地数字人形象库 & 音色工坊',
    description: '专属讲师形象与克隆音色集中沉淀，搭配智能手势讲解指针与字幕烧录，让静态课件开口讲课。',
  },
  {
    icon: YUNZHI_ICONS.navShare,
    title: '互动课件 + 视频双链与品牌防盗水印',
    description: '支持按作品分别管理互动讲解链接与视频成片链接，叠加定制水印与只读权限，安全交付每一堂课。',
  },
];

export default function Home(_props: { data: ApiData }) {
  const [selected, setSelected] = useState(0);
  const example = EXAMPLES[selected];

  return (
    <div className="home-showcase">
      {/* Ambient full-bleed color backdrop */}
      <div className="home-aurora" aria-hidden="true">
        <span className="home-aurora__a" />
        <span className="home-aurora__b" />
        <span className="home-aurora__c" />
      </div>

      {/* Hero Section */}
      <section className="home-hero home-wrap" aria-labelledby="homeTitle">
        <div className="home-hero-copy">
          <div className="home-hero-pill">
            <YunzhiIcon src={YUNZHI_ICONS.actAiMagic} size={20} />
            <span>云智课件 · 新一代 AI 多模态课件与播讲视频创作平台</span>
          </div>
          <h1 id="homeTitle">
            让想法，<br />
            <span className="home-hero-gradient">成为好演示。</span>
          </h1>
          <p className="home-lead">
            从主题灵感、长篇文档或教材 PDF 出发，AI 为你一站式完成大纲规划、矢量排版、2K 视觉画册与数字人播讲成片。
          </p>
          <div className="home-hero-actions">
            <Button
              type="primary"
              size="large"
              className="ac-btn-ai"
              href="/dashboard"
              icon={<ArrowRightOutlined aria-hidden />}
              iconPlacement="end"
            >
              开始创建 PPT
            </Button>
            <Button size="large" className="home-secondary-btn" href="/global-master-templates">
              探索模板库
            </Button>
          </div>
          <div className="home-hero-stats" aria-label="平台核心亮点">
            <div><strong>双模引擎</strong><span>可编辑矢量 + 2K 整页生图</span></div>
            <div><strong>一稿多出</strong><span>PPTX / PDF / 播讲视频 / 双链</span></div>
            <div><strong>开箱即用</strong><span>默认自动修复排版防错位</span></div>
          </div>
        </div>

        {/* Interactive Rich Deck Showcase */}
        <figure className="home-showreel" aria-label="演示设计示例">
          <div
            className={`home-deck home-deck--${example.theme}`}
            style={{ backgroundImage: `url(${example.bg})` }}
          >
            <div className="home-deck-inner" key={example.key}>
              <div className="home-slide-top">
                <span className="home-slide-kicker">{example.kicker}</span>
                <span className="home-slide-badge">{example.badge}</span>
              </div>

              <div className="home-slide-main">
                <div className="home-slide-head">
                  <span className="home-slide-icon-box">
                    <YunzhiIcon src={example.icon} size={36} />
                  </span>
                  <h2>{example.headline}</h2>
                </div>

                {example.theme === 'launch' && (
                  <div className="home-sample-metrics">
                    {example.metrics.map(item => (
                      <div className="home-sample-metric" key={item.label}>
                        <strong>{item.value}</strong>
                        <span>{item.label}</span>
                      </div>
                    ))}
                  </div>
                )}

                {example.theme === 'data' && (
                  <div className="home-sample-chart">
                    <div className="home-sample-chart__trend">
                      <ArrowUpOutlined aria-hidden />
                      <span>季度复购率 +38.6% YoY</span>
                    </div>
                    <div className="home-sample-bars">
                      {example.bars.map(bar => (
                        <div className="home-sample-bar" key={bar.label}>
                          <div className="home-sample-bar__track">
                            <span style={{ height: `${bar.pct}%` }} />
                          </div>
                          <small>{bar.label}</small>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {example.theme === 'course' && (
                  <div className="home-sample-flow">
                    {example.steps.map((step, idx) => (
                      <div className="home-sample-flow__node" key={step.label}>
                        <YunzhiIcon src={step.icon} size={30} />
                        <strong>0{idx + 1} · {step.label}</strong>
                      </div>
                    ))}
                  </div>
                )}

                {example.theme === 'video' && (
                  <div className="home-sample-video">
                    <div className="home-sample-video__stage">
                      <PlayCircleOutlined aria-hidden />
                      <span>1080p 真人绿幕播讲预览</span>
                    </div>
                    <div className="home-sample-video__tags">
                      {example.tags.map(tag => (
                        <span key={tag}>{tag}</span>
                      ))}
                    </div>
                  </div>
                )}
              </div>

              <div className="home-slide-bottom">
                <span>{example.footer}</span>
                <span>云智课件 · 示例直出 ↗</span>
              </div>
            </div>
          </div>

          <figcaption>
            <div className="home-example-caption" aria-live="polite" aria-atomic="true">
              <strong>{example.title}</strong>
              <span>{example.subtitle}</span>
            </div>
            <span className="home-example-count">
              0{selected + 1}<span> / 0{EXAMPLES.length}</span>
            </span>
          </figcaption>

          <div className="home-example-options" role="group" aria-label="切换设计示例">
            {EXAMPLES.map((item, index) => (
              <button
                type="button"
                key={item.key}
                aria-pressed={selected === index}
                onClick={() => setSelected(index)}
              >
                <YunzhiIcon src={item.icon} size={20} />
                <span>{item.label}</span>
              </button>
            ))}
          </div>
        </figure>
      </section>

      {/* Gallery Strip of Real Scenario Examples */}
      <section className="home-gallery home-wrap" aria-labelledby="homeGalleryTitle">
        <div className="home-section-heading">
          <div>
            <span className="home-section-kicker">精选成品示例</span>
            <h2 id="homeGalleryTitle">覆盖课堂授课、商业提案与视频微课</h2>
          </div>
          <a className="home-text-link" href="/global-master-templates">
            探索模板广场 <ArrowRightOutlined aria-hidden />
          </a>
        </div>
        <div className="home-gallery-grid ac-stagger">
          {EXAMPLES.map((item, idx) => (
            <button
              key={item.key}
              type="button"
              className={`home-gallery-card${selected === idx ? ' is-selected' : ''}`}
              onClick={() => setSelected(idx)}
            >
              <div className="home-gallery-card__cover" style={{ backgroundImage: `url(${item.bg})` }}>
                <span className="home-gallery-card__badge">{item.badge}</span>
                <span className="home-gallery-card__icon">
                  <YunzhiIcon src={item.icon} size={42} />
                </span>
              </div>
              <div className="home-gallery-card__body">
                <strong>{item.title}</strong>
                <p>{item.subtitle}</p>
              </div>
            </button>
          ))}
        </div>
      </section>

      {/* Workflow Section */}
      <section className="home-workflow home-wrap" aria-labelledby="homeWorkflowTitle">
        <div className="home-section-heading">
          <div>
            <span className="home-section-kicker">三步成稿工作流</span>
            <h2 id="homeWorkflowTitle">从想法出发，一路走到呈现与播讲</h2>
          </div>
        </div>
        <ol className="home-workflow-list ac-stagger" aria-label="创建流程">
          {WORKFLOW.map(step => (
            <li key={step.number} style={{ background: step.tint }}>
              <div className="home-workflow-top">
                <span className="home-workflow-num">{step.number}</span>
                <span className="home-workflow-badge">
                  <YunzhiIcon src={step.icon} size={36} />
                </span>
              </div>
              <h3>{step.title}</h3>
              <p>{step.description}</p>
            </li>
          ))}
        </ol>
      </section>

      {/* Capabilities Section */}
      <section className="home-capabilities" aria-labelledby="homeCapabilitiesTitle">
        <div className="home-capabilities-inner home-wrap">
          <div className="home-capabilities-intro">
            <span className="home-section-kicker">全链路产品力</span>
            <h2 id="homeCapabilitiesTitle">好课件，不止好看，<br />更能直接讲出来。</h2>
            <p>AI 帮你完成 80% 的繁重排版与成片工作，同时把每一页结构、讲稿、指针与风格的控制权牢牢留在你手里。</p>
            <a className="home-text-link" href="/dashboard">
              立即进入工作台 <ArrowRightOutlined aria-hidden />
            </a>
          </div>
          <div className="home-capability-list">
            {CAPABILITIES.map(item => (
              <article key={item.title}>
                <span className="home-capability-icon">
                  <YunzhiIcon src={item.icon} size={32} />
                </span>
                <div>
                  <h3>{item.title}</h3>
                  <p>{item.description}</p>
                </div>
              </article>
            ))}
          </div>
        </div>
      </section>

      {/* Finale Banner */}
      <section
        className="home-finale home-wrap"
        style={{ backgroundImage: `linear-gradient(115deg, rgba(66, 99, 247, 0.92), rgba(124, 77, 255, 0.92)), url(${YUNZHI_BG.modulePpt})` }}
        aria-labelledby="homeFinaleTitle"
      >
        <div>
          <h2 id="homeFinaleTitle">下一场精彩演示，从你的第一句话开始。</h2>
          <p>支持主题生成、文档导入、教材 PDF 拆章、2K 视觉画册与数字人播讲视频。</p>
        </div>
        <Button size="large" href="/dashboard" icon={<ArrowRightOutlined aria-hidden />} iconPlacement="end">
          创建我的演示文稿
        </Button>
      </section>
    </div>
  );
}
