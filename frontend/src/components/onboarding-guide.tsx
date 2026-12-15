import { useEffect, useRef, useState } from 'react';
import { Button, Input } from 'antd';
import { ArrowRightOutlined, CloseOutlined, SendOutlined } from '@ant-design/icons';
import { YUNZHI_ASSETS, YUNZHI_ICONS, YunzhiIcon } from './yunzhi-assets';
import './onboarding-guide.css';

const STORAGE_KEY = 'yunzhi_dh_onboarding_seen_v1';

interface GuideModule {
  id: string;
  tag: string;
  title: string;
  desc: string;
  highlights: string[];
  href: string;
  cta: string;
  icon: string;
}

const GUIDE_MODULES: GuideModule[] = [
  {
    id: 'create',
    tag: '模块 1 / 5 · 智能起稿',
    title: 'AI 两步极速创作 PPT',
    desc: '在「AI 创作」输入主题或上传 Word / PDF 文档，系统先实时规划可编辑大纲，再自选高颜值母版直达编辑器流式出图，默认开启自动排版防错位。',
    highlights: ['实时大纲动画', '即时效果概览', '自动修复排版'],
    href: '/create',
    cta: '前往 AI 创作',
    icon: YUNZHI_ICONS.navCreate,
  },
  {
    id: 'image2k',
    tag: '模块 2 / 5 · 视觉画册',
    title: '2K 视觉画册与局部框选重绘',
    desc: '适合新品发布会、竖屏宣传手册与海报级视觉展示。支持自定义横竖画幅、参考图风格迁移与框选局部精修重绘。',
    highlights: ['2K 海报级画质', '横竖屏画册', '框选局部重绘'],
    href: '/create/image2k',
    cta: '体验 2K 视觉画册',
    icon: YUNZHI_ICONS.mod2kRedraw,
  },
  {
    id: 'textbook',
    tag: '模块 3 / 5 · 备课神器',
    title: '教材 PDF 智能拆章备课',
    desc: '上传整本教材 PDF，自动按章节目录拆分为多节课次课件并保留原书高清图表，生成后可直接进入编辑器精修或一键转视频。',
    highlights: ['按课次自动分章', '保留原书插图', '一键入库复用'],
    href: '/eduslide',
    cta: '打开教材拆章',
    icon: YUNZHI_ICONS.modChapterSplit,
  },
  {
    id: 'video',
    tag: '模块 4 / 5 · 视频制片',
    title: '数字人播讲视频 & 形象音色定制',
    desc: '任意课件均可一键进入「视频制作」，搭配本地数字人形象库与克隆音色，支持极速 2D 与 1080p 真人绿幕播讲、智能讲解指针和字幕烧录。',
    highlights: ['本地形象/音色库', '智能讲解指针', '双轨播讲合成'],
    href: '/video-studio',
    cta: '前往视频制作',
    icon: YUNZHI_ICONS.modPptVideo,
  },
  {
    id: 'share',
    tag: '模块 5 / 5 · 交付分发',
    title: '互动课件 + 视频双链交付',
    desc: '在「发布与分享」中按作品统一管理互动讲解链接与成片视频链接，支持访问密码、只读权限及品牌防盗水印，安全交付每一次课程或提案。',
    highlights: ['互动+视频双链', '品牌防盗水印', '随时更新状态'],
    href: '/distribution',
    cta: '查看发布与分享',
    icon: YUNZHI_ICONS.navShare,
  },
];

const QUICK_FAQS = [
  '如何快速生成一份专业 PPT？',
  '怎么把 PPT 转成数字人讲解视频？',
  '2K 视觉画册和普通矢量 PPT 有什么区别？',
  '教材 PDF 怎么按章节批量备课？',
  '如何同时分享互动课件和视频链接？',
  '生成后发现排版空洞或组件错位怎么办？',
];

interface QaMessage {
  id: string;
  role: 'bot' | 'user';
  text: string;
  href?: string;
  linkLabel?: string;
}

function answerPlatformQuestion(question: string): { text: string; href?: string; linkLabel?: string } {
  const q = question.toLowerCase();
  if (/视频|数字人|播讲|音色|形象|绿幕|指针|口播/.test(q)) {
    return {
      text: '把课件转成数字人视频只需 3 步：\n1. 进入「视频制作」选择已有课件（或切换自由口播）；\n2. 在「数字人形象 / 音色工坊」挑选本地形象与声音，并开启智能讲解指针与字幕；\n3. 点击「生成数字人讲解视频」即可一键合成，算力服务器离线时也可先完成选页、校对讲稿与本地素材配置。',
      href: '/video-studio',
      linkLabel: '前往视频制作 ↗',
    };
  }
  if (/2k|画册|海报|图片ppt|重绘|生图|竖屏|宣传/.test(q)) {
    return {
      text: '「2K 视觉画册」采用整页艺术级图像渲染，非常适合发布会主视觉、竖屏/横屏宣传册和创意海报；普通矢量 PPT 则适合需要逐字精修与导出可编辑元素的汇报课件。2K 画册还支持画布上直接框选任意区域进行 AI 局部重绘。',
      href: '/create/image2k',
      linkLabel: '体验 2K 视觉画册 ↗',
    };
  }
  if (/教材|pdf|拆章|课本|原书|备课/.test(q)) {
    return {
      text: '进入「教材 PDF 拆章」上传电子教材后，系统会自动识别章节结构与原书插图，支持勾选特定章节批量生成教学 PPT 课件，并自动纳入「我的课件」统一编辑与转视频。',
      href: '/eduslide',
      linkLabel: '前往教材拆章 ↗',
    };
  }
  if (/分享|双链|发布|水印|链接|导出/.test(q)) {
    return {
      text: '在「发布与分享」中心可以为同一份作品分别生成「互动讲解链接」与「视频成片链接」，支持独立开关、访问权限控制以及叠加品牌防盗水印；编辑器内也支持一键导出 PPTX 和 PDF。',
      href: '/distribution',
      linkLabel: '打开发布与分享 ↗',
    };
  }
  if (/排版|错位|空白|修复|彩条|重复|编辑|对话/.test(q)) {
    return {
      text: '系统已默认开启「自动修复排版」并在全局提示词中禁止大面积留白、重复组件与模块左侧彩条。进入编辑器后，您还可以直接在右侧 AI 对话中让助手逐页或全套审查并修改版式，或双击任意元素快速微调。',
      href: '/projects',
      linkLabel: '打开我的课件 ↗',
    };
  }
  if (/模板|母版|预览|创建/.test(q)) {
    return {
      text: '在「模板广场」或创建流程的选模板阶段，顶部新增了「即时效果概览」栏——直接输入您的主题与重点要求，所有母版缩略图都会实时带入您的真实内容展示效果；新建母版时也支持右侧实时填充预览。',
      href: '/global-master-templates',
      linkLabel: '浏览模板广场 ↗',
    };
  }
  return {
    text: '您好！在云智课件中，您可以按需要从任意入口开始：\n• 主题/文档极速成稿 →「AI 创作」\n• 海报级整页视觉 →「2K 视觉画册」\n• 长篇教材按章备课 →「教材 PDF 拆章」\n• 课件转播讲视频 →「视频制作」\n• 互动与视频双链交付 →「发布与分享」\n您可以继续问我任意模块的操作细节！',
    href: '/create',
    linkLabel: '立即开始 AI 创作 ↗',
  };
}

export function DigitalHumanOnboardingGuide() {
  const [open, setOpen] = useState(false);
  const [mode, setMode] = useState<'tour' | 'qa'>('tour');
  const [step, setStep] = useState(0);
  const [draft, setDraft] = useState('');
  const [messages, setMessages] = useState<QaMessage[]>([
    {
      id: 'welcome',
      role: 'bot',
      text: '你好，我是云智课件数字人导览助手！点击下方常见问题，或直接输入想了解的功能，我会马上为您解答。',
    },
  ]);
  const listRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    try {
      const seen = localStorage.getItem(STORAGE_KEY);
      if (!seen && window.innerWidth >= 1024) {
        const timer = window.setTimeout(() => setOpen(true), 700);
        return () => window.clearTimeout(timer);
      }
    } catch {
      /* Ignore storage restrictions in private contexts. */
    }
  }, []);

  useEffect(() => {
    if (mode === 'qa' && listRef.current) {
      listRef.current.scrollTop = listRef.current.scrollHeight;
    }
  }, [messages, mode]);

  function markSeenAndClose() {
    try {
      localStorage.setItem(STORAGE_KEY, '1');
    } catch {
      /* ignore */
    }
    setOpen(false);
  }

  function handleAsk(rawText: string) {
    const q = rawText.trim();
    if (!q) return;
    const reply = answerPlatformQuestion(q);
    setMessages(prev => [
      ...prev,
      { id: `u-${Date.now()}`, role: 'user', text: q },
      { id: `b-${Date.now() + 1}`, role: 'bot', text: reply.text, href: reply.href, linkLabel: reply.linkLabel },
    ]);
    setDraft('');
    setMode('qa');
  }

  const current = GUIDE_MODULES[step];

  return (
    <aside className="dh-guide-root" aria-label="数字人导览与智能问答助手">
      {open && (
        <div className="dh-guide-panel" role="dialog" aria-label="云智课件数字人讲解与问答窗口">
          <div className="dh-guide-header">
            <div className="dh-guide-header__left">
              <span className="dh-guide-avatar-ring">
                <img src={YUNZHI_ASSETS.customVideo} alt="云智数字人助手" />
                <span className="dh-guide-status-dot" aria-hidden="true" />
              </span>
              <div className="dh-guide-header__meta">
                <strong>云智数字人导览助手</strong>
                <span>
                  <span className="dh-voice-wave" aria-hidden="true"><i /><i /><i /></span>
                  {mode === 'tour' ? '正在为您讲解平台核心模块' : '随时解答功能与操作疑问'}
                </span>
              </div>
            </div>
            <button type="button" className="dh-guide-close" aria-label="收起数字人助手" onClick={markSeenAndClose}>
              <CloseOutlined />
            </button>
          </div>

          <div className="dh-guide-tabs" role="tablist">
            <button
              type="button"
              role="tab"
              aria-selected={mode === 'tour'}
              className={`dh-guide-tab${mode === 'tour' ? ' is-active' : ''}`}
              onClick={() => setMode('tour')}
            >
              模块功能讲解
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={mode === 'qa'}
              className={`dh-guide-tab${mode === 'qa' ? ' is-active' : ''}`}
              onClick={() => setMode('qa')}
            >
              智能问答小窗
            </button>
          </div>

          {mode === 'tour' ? (
            <div className="dh-guide-tour">
              <div className="dh-tour-card" key={current.id}>
                <div className="dh-tour-card__head">
                  <span className="dh-tour-card__badge">
                    <YunzhiIcon src={current.icon} size={32} />
                  </span>
                  <div>
                    <span>{current.tag}</span>
                    <strong>{current.title}</strong>
                  </div>
                </div>
                <p>{current.desc}</p>
                <div className="dh-tour-highlights">
                  {current.highlights.map(tag => (
                    <span key={tag}>{tag}</span>
                  ))}
                </div>
                <div>
                  <Button type="primary" size="small" href={current.href} icon={<ArrowRightOutlined />} iconPlacement="end">
                    {current.cta}
                  </Button>
                </div>
              </div>

              <div className="dh-tour-dots" aria-label="讲解步骤">
                {GUIDE_MODULES.map((item, idx) => (
                  <button
                    key={item.id}
                    type="button"
                    aria-label={`查看第 ${idx + 1} 个模块：${item.title}`}
                    className={idx === step ? 'is-active' : undefined}
                    onClick={() => setStep(idx)}
                  />
                ))}
              </div>

              <div className="dh-tour-actions">
                <Button size="small" disabled={step === 0} onClick={() => setStep(s => Math.max(0, s - 1))}>
                  上一项
                </Button>
                <Button size="small" type="link" onClick={() => setMode('qa')}>
                  有疑问？问问我
                </Button>
                {step < GUIDE_MODULES.length - 1 ? (
                  <Button size="small" type="primary" onClick={() => setStep(s => s + 1)}>
                    下一项
                  </Button>
                ) : (
                  <Button size="small" type="primary" onClick={markSeenAndClose}>
                    开始使用
                  </Button>
                )}
              </div>
            </div>
          ) : (
            <div className="dh-guide-qa">
              <div className="dh-qa-messages" ref={listRef}>
                {messages.map(msg => (
                  <div key={msg.id} className={`dh-qa-bubble is-${msg.role}`}>
                    <div>{msg.text}</div>
                    {msg.href && msg.linkLabel && (
                      <a className="dh-qa-bubble__link" href={msg.href}>
                        {msg.linkLabel}
                      </a>
                    )}
                  </div>
                ))}
              </div>
              <div className="dh-qa-chips" aria-label="常见问题快捷提问">
                {QUICK_FAQS.slice(0, 4).map(q => (
                  <button key={q} type="button" className="dh-qa-chip" onClick={() => handleAsk(q)}>
                    {q}
                  </button>
                ))}
              </div>
              <form
                className="dh-qa-input"
                onSubmit={e => {
                  e.preventDefault();
                  handleAsk(draft);
                }}
              >
                <Input
                  size="middle"
                  aria-label="向数字人助手提问"
                  placeholder="输入功能或操作问题，回车提问…"
                  value={draft}
                  onChange={e => setDraft(e.target.value)}
                />
                <Button type="primary" htmlType="submit" aria-label="发送提问" icon={<SendOutlined />} />
              </form>
            </div>
          )}
        </div>
      )}

      <button
        type="button"
        className="dh-guide-fab"
        aria-expanded={open}
        aria-label={open ? '收起数字人导览助手' : '打开数字人导览与问答小窗'}
        onClick={() => {
          if (open) {
            markSeenAndClose();
          } else {
            setOpen(true);
          }
        }}
      >
        <span className="dh-guide-avatar-ring">
          <img src={YUNZHI_ASSETS.customVideo} alt="" aria-hidden="true" />
          <span className="dh-guide-status-dot" aria-hidden="true" />
        </span>
        <span className="dh-guide-fab__label">
          <strong>数字人小助教</strong>
          <span>{open ? '点击收起' : '功能讲解 · 问答'}</span>
        </span>
      </button>
    </aside>
  );
}
