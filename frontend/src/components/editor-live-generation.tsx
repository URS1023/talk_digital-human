import { useEffect, useMemo, useRef, useState } from 'react';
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
  const lastSignature = useRef('');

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

  return (
    <>
      <GeneratorWizard controller={templateController} />
      <div
        className={`editor-live-gen-bar${complete ? ' is-complete' : ''}${hasError ? ' is-error' : ''}`}
        role="status"
        aria-live="polite"
      >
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
            {state.message || (state.total ? `已完成 ${state.completed} / ${state.total} 页` : '正在准备生成幻灯片…')}
          </span>
        </div>

        <div className="editor-live-gen-bar__progress">
          <Progress
            percent={Math.max(0, Math.min(100, Math.round(state.percent || 0)))}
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
    </>
  );
}
