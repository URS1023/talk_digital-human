import { useState } from 'react';
import { Alert, Button, Flex, Progress, Space, Upload } from 'antd';
import { FilePptOutlined } from '@ant-design/icons';

type Links = { edit_url: string; studio_url: string; video_url: string; publish_url: string };

export async function openImageDeck(id: string, target: keyof Links, replace = false) {
  const res = await fetch('/api/courseware/from-image/' + encodeURIComponent(id), { method: 'POST' });
  const json = await res.json();
  if (!replace && target === 'edit_url' && res.status === 409 && json.detail?.code === 'partially_drawn') {
    location.assign('/courseware/artwork/' + encodeURIComponent(id));
    return;
  }
  if (target === 'video_url' && res.status === 409 && json.detail?.code === 'partially_drawn') {
    location.assign('/video-studio?source=banana&project=' + encodeURIComponent(id));
    return;
  }
  if (!res.ok || !json[target]) throw new Error(json.detail?.message || json.detail || '暂时无法打开课件，请稍后重试');
  if (replace) location.replace(json[target]);
  else location.assign(json[target]);
}

export default function ImportPptx() {
  const [file, setFile] = useState<File>();
  const [progress, setProgress] = useState<number>();
  const [links, setLinks] = useState<Links>();
  const [error, setError] = useState('');
  const busy = progress !== undefined;
  function convert(source: File) {
    if (busy) return;
    setFile(source); setError(''); setLinks(undefined);
    if (!/\.pptx$/i.test(source.name) || source.size > 50 * 1024 * 1024 || !source.size) {
      setError('请选择不超过 50 MB 的非空 PPTX 文件'); return;
    }
    setProgress(0);
    const xhr = new XMLHttpRequest();
    const data = new FormData();
    data.set('file', source);
    xhr.open('POST', '/api/courseware/import/pptx');
    xhr.responseType = 'json';
    xhr.upload.onprogress = e => { if (e.lengthComputable) setProgress(Math.round(e.loaded / e.total * 100)); };
    xhr.onload = () => {
      if (xhr.status === 200 && xhr.response?.edit_url) setLinks(xhr.response);
      else setError(typeof xhr.response?.detail === 'string' ? xhr.response.detail : '没有完成转换，请检查文稿后重试');
    };
    xhr.onerror = () => setError('上传中断，请检查连接后重试');
    xhr.onloadend = () => setProgress(undefined);
    xhr.send(data);
  }
  return <Flex vertical gap={12} style={{ marginBottom: 24 }}>
    <Upload.Dragger accept=".pptx" maxCount={1} showUploadList={false} disabled={busy}
      beforeUpload={f => { convert(f); return false; }}>
      <Space direction="vertical"><FilePptOutlined style={{ fontSize: 28, color: 'var(--ac-primary)' }} />
        <strong>{file?.name || '拖入本地 PPTX，或点击选择文件'}</strong>
        <span>保留可见页画面与备注讲稿，跳过隐藏页。最多 100 页、50 MB。重复导入会打开原课件。</span>
      </Space>
    </Upload.Dragger>
    {busy && <div role="status">{progress === 100 ? '正在转换原页并提取讲稿，完成后会保存到我的课件…' : '正在上传…'}
      <Progress percent={progress} status="active" showInfo={progress !== 100} /></div>}
    {error && <Alert type="error" showIcon title={error} action={<Button onClick={() => file && convert(file)}>重新导入</Button>} />}
    {links && <Alert type="success" showIcon title="已存入我的课件" action={<Space wrap>
      <Button href={links.edit_url}>编辑课件</Button><Button type="primary" href={links.video_url}>制作视频</Button>
    </Space>} />}
  </Flex>;
}
