import { useEffect, useRef, useState } from 'react';
import { Alert, App, Button, Modal, Spin } from 'antd';

export type PageTool = 'design' | 'export';

export default function PageTools({ pid, slide, tool, onClose }: {
  pid: string; slide: string; tool: PageTool; onClose: (slide: string) => void;
}) {
  const { modal, message } = App.useApp();
  const frame = useRef<HTMLIFrameElement>(null);
  const [loaded, setLoaded] = useState(false);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const exporting = tool === 'export';
  const src = '/projects/' + pid + '/page-tools?' + new URLSearchParams({ slide, tool });
  const title = exporting ? '导出课件' : '页面设计';
  useEffect(() => {
    if (loaded) return;
    const timer = window.setTimeout(() => setFailed(true), 30000);
    return () => window.clearTimeout(timer);
  }, [attempt, loaded]);
  function close() {
    const doc = frame.current?.contentDocument;
    const state = doc?.documentElement.dataset;
    const pending = doc?.querySelector('[data-exporting="true"]');
    const done = () => onClose(state?.slide || slide);
    if (pending || state?.toolBusy === 'true' || state?.toolDraft === 'true') {
      modal.confirm({ title: pending || state?.toolBusy === 'true' ? '操作仍在进行，确定关闭吗？' : '确认关闭页面工具？',
        content: '未保存的修改或正在进行的下载可能丢失。', okText: '仍要关闭', cancelText: '继续操作', onOk: done });
    } else done();
  }
  return <Modal open title={title} width={exporting ? 620 : '98vw'} centered footer={null}
    onCancel={close} mask={{ closable: false }} className="cw-native-dialog" keyboard={false}>
    {!loaded && !failed && <Spin description="正在准备工具" />}
    {failed && <Alert type="error" title="工具加载失败，请重试或重新登录。" action={<Button onClick={() => {
      setFailed(false); setLoaded(false); setAttempt(n => n + 1);
    }}>重试</Button>} />}
    <iframe key={attempt} title={title} ref={frame} src={src}
      style={{ width: '100%', height: exporting ? 'min(65dvh, 580px)' : '84dvh', border: 0, display: failed ? 'none' : 'block' }}
      onLoad={() => {
        const doc = frame.current?.contentDocument;
        if (!doc?.body.classList.contains('landppt-editor')) {
          setFailed(true); message.error('页面工具暂时无法打开'); return;
        }
        setLoaded(true); setFailed(false);
      }} />
  </Modal>;
}
