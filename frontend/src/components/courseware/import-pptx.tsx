import { useState } from 'react';
import { Alert, Button, Flex, Progress, Space, Upload } from 'antd';
import { YUNZHI_ASSETS } from '../yunzhi-assets';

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
    setFile(source);
    setError('');
    setLinks(undefined);
    if (!/\.pptx$/i.test(source.name) || source.size > 50 * 1024 * 1024 || !source.size) {
      setError('请选择不超过 50 MB 的非空 PPTX 文件');
      return;
    }
    setProgress(0);
    const xhr = new XMLHttpRequest();
    const data = new FormData();
    data.set('file', source);
    xhr.open('POST', '/api/courseware/import/pptx');
    xhr.responseType = 'json';
    xhr.upload.onprogress = e => {
      if (e.lengthComputable) setProgress(Math.round((e.loaded / e.total) * 100));
    };
    xhr.onload = () => {
      if (xhr.status === 200 && xhr.response?.edit_url) setLinks(xhr.response);
      else setError(typeof xhr.response?.detail === 'string' ? xhr.response.detail : '没有完成转换，请检查文稿后重试');
    };
    xhr.onerror = () => setError('上传中断，请检查连接后重试');
    xhr.onloadend = () => setProgress(undefined);
    xhr.send(data);
  }

  return (
    <Flex vertical gap={16}>
      <Upload.Dragger
        accept=".pptx"
        maxCount={1}
        showUploadList={false}
        disabled={busy}
        beforeUpload={f => {
          convert(f);
          return false;
        }}
      >
        <div className="ac-pptx-drop-hero">
          <img className="ac-3d-icon ac-3d-icon--lg" src={YUNZHI_ASSETS.modePptx} alt="" />
          <strong>{file?.name || '拖入本地 PPTX 文件，或点击选择上传'}</strong>
          <span>保留可见页画面与演讲者备注讲稿，自动跳过隐藏页。重复导入同一文件会直接打开原课件。</span>
          <div className="ac-pptx-feature-pills" aria-hidden="true">
            <span className="ac-pptx-feature-pill">最多 100 页</span>
            <span className="ac-pptx-feature-pill">单文件上限 50 MB</span>
            <span className="ac-pptx-feature-pill">自动提取备注讲稿</span>
          </div>
        </div>
      </Upload.Dragger>

      {busy && (
        <div role="status" className="ac-config-section">
          <span>{progress === 100 ? '正在转换原页并提取讲稿，完成后会存入我的课件…' : '正在上传 PPTX 文件…'}</span>
          <Progress
            percent={progress}
            status="active"
            showInfo={progress !== 100}
            strokeColor={{ from: '#4f46e5', to: '#8b5cf6' }}
          />
        </div>
      )}
      {error && (
        <Alert
          type="error"
          showIcon
          title={error}
          action={<Button onClick={() => file && convert(file)}>重新导入</Button>}
        />
      )}
      {links && (
        <Alert
          type="success"
          showIcon
          title="已成功存入「我的课件」"
          action={
            <Space wrap>
              <Button href={links.edit_url}>进入 AI 编辑器</Button>
              <Button type="primary" href={links.video_url}>制作数字人视频</Button>
            </Space>
          }
        />
      )}
    </Flex>
  );
}
