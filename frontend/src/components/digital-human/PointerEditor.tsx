import { useState } from 'react';
import { Alert, App, Button, Input, InputNumber, Modal, Space, Spin, Tag } from 'antd';
import { AimOutlined, DeleteOutlined, UndoOutlined } from '@ant-design/icons';
import { request } from '../../api';

export type Waypoint = { x: number; y: number; at: number };

type Props = {
  source: 'landppt' | 'banana';
  projectId: string;
  slideId: string;
  title: string;
  script: string;
  points?: Waypoint[];
  version?: number;
  onApply: (script: string, points?: Waypoint[], version?: number) => void;
  onClose: () => void;
};

export function PointerEditor(props: Props) {
  const { message } = App.useApp();
  const [script, setScript] = useState(props.script);
  const [points, setPoints] = useState<Waypoint[] | undefined>(props.points || undefined);
  const [previous, setPrevious] = useState<(Waypoint[] | undefined)[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [imageError, setImageError] = useState(false);
  const [busy, setBusy] = useState<'locate' | 'save'>();
  const [feedback, setFeedback] = useState('');
  const [refresh, setRefresh] = useState(0);
  const base = `/api/digital-human/sources/${props.source}/${encodeURIComponent(props.projectId)}`;
  const replace = (next?: Waypoint[]) => {
    setPrevious(prior => [...prior.slice(-30), points]);
    setPoints(next);
    setFeedback('');
  };
  const ordered = (points || []).slice().sort((a, b) => a.at - b.at);
  const duplicateTime = ordered.some((point, i) => i > 0 && point.at === ordered[i - 1].at);
  const locate = async () => {
    setBusy('locate');
    try {
      const result = await request(`${base}/locate`, 'POST', { slide_id: props.slideId, script });
      if (result.waypoints?.length) replace(result.waypoints);
      else setFeedback('没有在画面中找到与讲稿对应的文字。原有标点已保留，可以直接点击画面补充。');
    } catch (error) {
      setFeedback((error as Error).message || '文字识别暂不可用，可以手动标点。');
    } finally {
      setBusy(undefined);
    }
  };
  const apply = async (writeBack = false) => {
    if (duplicateTime) return;
    const sorted = points ? ordered : undefined;
    if (!writeBack) return props.onApply(script, sorted);
    setBusy('save');
    try {
      const result = await request(
        `/api/courseware/projects/${encodeURIComponent(props.projectId)}/slides/${encodeURIComponent(props.slideId)}`,
        'PATCH', { version: props.version, script, pointer_waypoints: sorted },
      );
      message.success('已更新原课件的本页讲稿与标点');
      props.onApply(script, sorted, result.version);
    } catch (error) {
      setFeedback((error as Error).message || '回写失败，可先保留在本次制片中。');
    } finally {
      setBusy(undefined);
    }
  };

  return (
    <Modal open width={890} title={`讲稿与指针 · ${props.title}`} onCancel={props.onClose}
      maskClosable={false} footer={<Space wrap>
        <Button onClick={props.onClose} disabled={!!busy}>取消</Button>
        {props.source === 'landppt' && props.version != null && (
          <Button onClick={() => void apply(true)} loading={busy === 'save'} disabled={!!busy || duplicateTime}>
            同时保存到原课件
          </Button>
        )}
        <Button type="primary" onClick={() => void apply()} disabled={!!busy || duplicateTime}>用于本次制片</Button>
      </Space>}>
      <Space orientation="vertical" size={10} style={{ width: '100%' }}>
        <Input.TextArea aria-label="本页讲稿" value={script} maxLength={4000} showCount rows={3}
          onChange={event => setScript(event.target.value)} disabled={!!busy} />
        <Space wrap>
          <Button icon={<AimOutlined />} onClick={() => void locate()} loading={busy === 'locate'}
            disabled={!script.trim() || !loaded || !!busy}>按讲稿定位</Button>
          <Button icon={<UndoOutlined />} disabled={!previous.length || !!busy} onClick={() => {
            setPoints(previous[previous.length - 1]);
            setPrevious(previous.slice(0, -1));
            setFeedback('');
          }}>撤销</Button>
          <Button disabled={!!busy} onClick={() => replace([])}>本页不显示指针</Button>
          <Tag>{points == null ? '生成时自动匹配' : `已标 ${points.length} 处`}</Tag>
        </Space>
        {feedback && <Alert showIcon type="warning" title={feedback} />}
        {imageError && <Alert showIcon type="warning" title="页面预览加载失败，请确认原课件仍可访问。"
          action={<Button onClick={() => { setImageError(false); setRefresh(n => n + 1); }}>重试</Button>} />}
        {!loaded && !imageError && <Spin />}
        <div className="dh-pointer-board">
          <button type="button" aria-label="在页面添加讲解标点，按回车可在中心添加" className="dh-pointer-hit"
            disabled={!!busy || !loaded || ordered.length >= 64}
            onClick={event => {
              const box = event.currentTarget.getBoundingClientRect();
              const x = event.detail === 0 ? 0.5 : (event.clientX - box.left) / box.width;
              const y = event.detail === 0 ? 0.5 : (event.clientY - box.top) / box.height;
              const at = ordered.length ? Math.round((ordered[ordered.length - 1].at + 1) * 500) / 1000 : 0;
              replace([...ordered, { x, y, at }]);
            }}>
            <img src={`${base}/frame?slide_id=${encodeURIComponent(props.slideId)}&retry=${refresh}`} alt={props.title}
              onLoad={() => setLoaded(true)} onError={() => setImageError(true)} hidden={imageError} />
            {(points || []).map(({ x, y }, i) => (
              <span key={i} style={{ left: `${x * 100}%`, top: `${y * 100}%` }}>{i + 1}</span>
            ))}
          </button>
        </div>
        <div className="dh-pointer-help">点击画面标记讲解重点。进度按本页配音时长计算，0% 表示开头。</div>
        {duplicateTime && <Alert type="error" title="多个标点处于同一时刻，请调整讲解进度。" />}
        <div className="dh-pointer-times">
          {(points || []).map((point, i) => (
            <Space key={i} size={4} wrap>
              <strong>{i + 1}</strong>
              {(['at', 'x', 'y'] as const).map(field => {
                const label = { at: '进度', x: '横向', y: '纵向' }[field];
                return <label key={field}>{label} <InputNumber size="small" min={0} max={field === 'at' ? 99.9 : 100}
                  aria-label={`第 ${i + 1} 个标点的${label}百分比`} step={0.1}
                  style={{ width: 74 }} value={Math.round(point[field] * 1000) / 10} disabled={!!busy}
                  onChange={value => value != null && replace((points || []).map((p, n) =>
                    n === i ? { ...p, [field]: Number(value) / 100 } : p))} />%</label>;
              })}
              <Button size="small" type="text" aria-label={`移除标点 ${i + 1}`} icon={<DeleteOutlined />}
                disabled={!!busy} onClick={() => replace((points || []).filter((_, n) => n !== i))} />
            </Space>
          ))}
        </div>
      </Space>
    </Modal>
  );
}
