import { useEffect, useMemo, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { App, Button, Progress, Space, Tag } from 'antd';
import {
  CaretRightOutlined,
  CheckCircleOutlined,
  CloseOutlined,
  PauseOutlined,
  StopOutlined,
  ThunderboltOutlined,
} from '@ant-design/icons';
import type { ApiData } from '../api';
import { modalFocus } from './modal-focus';
import { GeneratorWizard } from './generator-wizard';
import { createGeneratorController } from '../controllers/generator-controller';
import { createTemplateWizardController } from '../controllers/template-wizard-controller';
import { YUNZHI_ICONS, YunzhiIcon } from './yunzhi-assets';
import './editor-live-generation.css';

/**
 * Compact live-streaming generation strip mounted inside the AI Slides Editor
 * when entering directly from template selection (?auto_start=true) or while a
 * background slide-generation run is in progress.
 */
export function EditorLiveGeneration({ data }: { data: ApiData }) {
  const { modal } = App.useApp();
  const [dismissed, setDismissed] = useState(false);
  const autoStartFromUrl = useMemo(() => {
    try {
      return new URLSearchParams(location.search).get('auto_start') === 'true';
    } catch {
      return false;
    }
  }, []);
  const shouldActivate =
    window.parent === window &&
    !!data.projectId &&
    (autoStartFromUrl || !!data.autoStart || !!data.unattendedActive || !!data.workspace?.generating);

  const dialogs = useRef(new Set<() => void>());
  const ask = (text: string, signal: AbortSignal) =>
    new Promise<boolean>(resolve => {
      if (signal.aborted) {
        resolve(false);
        return;
      }
      let done = false;
      const finish = (answer: boolean) => {
        if (done) return;
        done = true;
        signal.removeEventListener('abort', cancel);
        dialogs.current.delete(cancel);
        resolve(answer);
      };
      const cancel = () => {
        finish(false);
        dialog.destroy();
      };
      const dialog = modal.confirm({
        title: '操作确认',
        content: <p className="generator-confirm-text">{text}</p>,
        okText: '确认',
        cancelText: '取消',
        modalRender: modalFocus,
        onOk: () => finish(true),
        onCancel: () => finish(false),
      });
      dialogs.current.add(cancel);
      signal.addEventListener('abort', cancel, { once: true });
    });

  const templateController = useMemo(
    () =>
      shouldActivate
        ? createTemplateWizardController(
            { projectId: String(data.projectId), ...data.templateInitial, unattended: !!data.unattendedActive },
            { ask, navigate: path => location.assign(path) },
          )
        : null,
    [shouldActivate, data],
  );

  const controller = useMemo(
    () =>
      shouldActivate && templateController
        ? createGeneratorController(
            {
              projectId: String(data.projectId),
              ...data.generationInitial,
              autoStart: autoStartFromUrl || !!data.autoStart,
              unattended: !!data.unattendedActive,
              generating: !!data.workspace?.generating,
            },
            {
              prepare: templateController.prepare,
              confirm: text => ask(text, new AbortController().signal),
            },
          )
        : null,
    [shouldActivate, data, templateController, autoStartFromUrl],
  );

  const [state, setState] = useState(() => controller?.getSnapshot() || null);
  const [waitingHost, setWaitingHost] = useState<HTMLElement | null>(null);
  const lastSignature = useRef('');

  useEffect(() => {
    const host = document.getElementById('editorWaitingStage');
    setWaitingHost(host);
    const staticCard = document.getElementById('editorWaitingStaticCard');
    if (shouldActivate && staticCard) {
      staticCard.style.display = 'none';
    }
    return () => {
      if (staticCard) staticCard.style.display = '';
    };
  }, [shouldActivate]);

  useEffect(() => {
    if (!controller || !templateController) return;
    if (autoStartFromUrl) {
      const cleaned = new URL(location.href);
      cleaned.searchParams.delete('auto_start');
      history.replaceState(history.state, '', cleaned);
    }
    const unsubscribe = controller.subscribe(next => setState(next));
    const visibility = () => controller.setVisible(!document.hidden);
    const hide = () => {
      templateController.cancel();
      controller.suspend();
      dialogs.current.forEach(cancel => cancel());
    };
    const show = (event: PageTransitionEvent) => {
      if (event.persisted) controller.resume();
    };
    templateController.mount();
    controller.setVisible(!document.hidden);
    controller.mount();
    document.addEventListener('visibilitychange', visibility);
    window.addEventListener('pagehide', hide);
    window.addEventListener('pageshow', show);
    return () => {
      unsubscribe();
      templateController.dispose();
      controller.dispose();
      dialogs.current.forEach(cancel => cancel());
      document.removeEventListener('visibilitychange', visibility);
      window.removeEventListener('pagehide', hide);
      window.removeEventListener('pageshow', show);
    };
  }, [controller, templateController, autoStartFromUrl]);

  useEffect(() => {
    if (!state?.slides?.length) return;
    const usable = state.slides.filter(s => s.html_content && (!s.generation_failed || s.is_user_edited));
    if (!usable.length) return;
    const sig = usable.map(s => `${s.page_number}:${s.html_content.length}`).join('|');
    if (sig === lastSignature.current) return;
    lastSignature.current = sig;
    (window as any).LandPPTEditorEngine?.applyLiveSlides?.(usable);
  }, [state?.slides]);

  if (!shouldActivate || !controller || !templateController || !state || dismissed) {
    return null;
  }

  const running = ['preparing', 'running', 'reconnecting', 'recovering'].includes(state.phase);
  const paused = state.phase === 'paused';
  const complete = state.phase === 'complete';
  const hasError = state.phase === 'error' || state.state === 'error';
  const usableSlides = (state.slides || []).filter(s => s.html_content && (!s.generation_failed || s.is_user_edited));
  const totalCount = Math.max(Number(state.total || 0), usableSlides.length);
  const pct = Math.max(0, Math.min(100, Math.round(state.percent || 0)));

  function jumpToSlide(zeroIndex: number) {
    const win = window as any;
    if (typeof win.selectSlide === 'function') {
      win.selectSlide(zeroIndex);
      return;
    }
    const thumb = document.querySelector<HTMLElement>(`.slide-thumbnail[data-slide-index="${zeroIndex}"]`);
    thumb?.click();
  }

  const slotItems = Array.from({ length: Math.min(totalCount, 30) }, (_, idx) => {
    const ready = usableSlides.find(s => Number(s.page_number) === idx + 1) || usableSlides[idx];
    const isGeneratingNow = !ready && running && idx === usableSlides.length;
    return {
      idx,
      pageNumber: idx + 1,
      ready: !!ready,
      title: ready?.title || `第 ${idx + 1} 页`,
      isGeneratingNow,
    };
  });

  const stageOverlay =
    waitingHost && waitingHost.isConnected && usableSlides.length === 0
      ? createPortal(
          <div className="editor-live-stage-card" role="status" aria-live="polite">
            <div className="editor-live-stage-hero" aria-hidden="true">
              <YunzhiIcon src={YUNZHI_ICONS.actAiMagic} size={46} />
            </div>
            <h3>{hasError ? '生成暂时中断' : paused ? '生成已暂停' : 'AI 正在实时构建每一页幻灯片'}</h3>
            <p>
              {state.message ||
                (totalCount
                  ? `已完成 ${usableSlides.length} / ${totalCount} 页，每完成一页将自动同步到左侧列表与实时画布。`
                  : '正在解析视觉母版与排版网格，首张成稿即将实时呈现…')}
            </p>
            <div className="editor-live-stage-mockup" aria-hidden="true">
              <div className="editor-live-stage-bars">
                <span style={{ width: '48%' }} />
                <span style={{ width: '74%', height: 7 }} />
              </div>
              <div className="editor-live-stage-cols">
                <div />
                <div />
                <div />
              </div>
            </div>
            <div style={{ width: 'min(420px, 100%)' }}>
              <Progress
                percent={pct}
                status={hasError ? 'exception' : complete ? 'success' : 'active'}
                strokeColor={{ from: '#4f46e5', to: '#8b5cf6' }}
              />
            </div>
            <div className="editor-live-stage-steps">
              <span className="editor-live-stage-step">1. 解析母版与配色</span>
              <span className="editor-live-stage-step">2. 逐页流式绘制 HTML</span>
              <span className="editor-live-stage-step">3. 自动防错位排版自检</span>
              <span className="editor-live-stage-step">4. 实时同步编辑器预览</span>
            </div>
          </div>,
          waitingHost,
        )
      : null;

  return (
    <>
      <GeneratorWizard controller={templateController} />
      {stageOverlay}
      <div
        className={`editor-live-gen-shell${complete ? ' is-complete' : ''}${hasError ? ' is-error' : ''}`}
        role="status"
        aria-live="polite"
      >
        <div className={`editor-live-gen-bar${complete ? ' is-complete' : ''}${hasError ? ' is-error' : ''}`}>
          <div className="editor-live-gen-bar__left">
            {complete ? (
              <CheckCircleOutlined className="editor-live-gen-bar__icon is-done" aria-hidden />
            ) : (
              <ThunderboltOutlined className="editor-live-gen-bar__icon" aria-hidden />
            )}
            <Tag color={complete ? 'success' : hasError ? 'error' : paused ? 'warning' : 'processing'} style={{ margin: 0 }}>
              {complete ? '生成完成' : hasError ? '生成中断' : paused ? '已暂停' : '实时生成中'}
            </Tag>
            <span className="editor-live-gen-bar__msg">
              {state.message || (totalCount ? `已完成 ${usableSlides.length} / ${totalCount} 页` : '正在准备生成幻灯片…')}
            </span>
          </div>

          <div className="editor-live-gen-bar__progress">
            <Progress
              percent={pct}
              size="small"
              status={hasError ? 'exception' : complete ? 'success' : 'active'}
              strokeColor={{ from: '#4f46e5', to: '#8b5cf6' }}
            />
          </div>

          <Space size={6} className="editor-live-gen-bar__actions">
            {!data.unattendedActive && running && (
              <Button size="small" icon={<PauseOutlined />} disabled={state.busy} onClick={() => controller.pause()}>
                暂停
              </Button>
            )}
            {!data.unattendedActive && paused && (
              <Button size="small" type="primary" icon={<CaretRightOutlined />} loading={state.busy} onClick={() => void controller.resumeGeneration()}>
                继续
              </Button>
            )}
            {!data.unattendedActive && (running || paused) && (
              <Button size="small" danger icon={<StopOutlined />} disabled={state.busy} onClick={() => void controller.stop()}>
                停止
              </Button>
            )}
            {!data.unattendedActive && !running && !paused && !complete && state.canStart && (
              <Button size="small" type="primary" icon={<CaretRightOutlined />} loading={state.busy} onClick={() => void controller.start()}>
                {state.startLabel || '开始生成'}
              </Button>
            )}
            {(complete || hasError || state.phase === 'stopped') && (
              <Button size="small" type="text" aria-label="关闭生成进度条" icon={<CloseOutlined />} onClick={() => setDismissed(true)} />
            )}
          </Space>
        </div>

        {slotItems.length > 0 && (
          <div className="editor-live-gen-pills" aria-label="逐页实时状态与直达链接">
            {slotItems.map(slot => (
              <button
                key={slot.pageNumber}
                type="button"
                disabled={!slot.ready}
                className={`editor-live-pill${slot.ready ? ' is-ready' : slot.isGeneratingNow ? ' is-active-gen' : ' is-pending'}`}
                onClick={() => slot.ready && jumpToSlide(slot.idx)}
                title={slot.ready ? `点击实时渲染第 ${slot.pageNumber} 页：${slot.title}` : `第 ${slot.pageNumber} 页等待生成`}
              >
                <span className="editor-live-pill__dot" aria-hidden="true" />
                <span>
                  第 {slot.pageNumber} 页 · {slot.ready ? '实时渲染 ↗' : slot.isGeneratingNow ? '绘制中…' : '排队中'}
                </span>
              </button>
            ))}
          </div>
        )}
      </div>
    </>
  );
}
