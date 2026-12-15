import { useState } from 'react';
import { App, Checkbox, Input, Modal, Space } from 'antd';

export function useVoiceForm(refreshAll: () => Promise<void>) {
  const { message } = App.useApp();
  const [uploadVoiceOpen, setUploadVoiceOpen] = useState(false);
  const [upVoName, setUpVoName] = useState('');
  const [upVoText, setUpVoText] = useState('');
  const [upVoAuth, setUpVoAuth] = useState(false);
  const [upVoFile, setUpVoFile] = useState<File | null>(null);
  const [busyAction, setBusyAction] = useState('');
  const handleUploadVoice = async () => {
    if (!upVoName.trim() || !upVoText.trim() || !upVoFile) {
      message.warning('请填写音色名称、录音原文并选择音频文件');
      return;
    }
    if (!upVoAuth) {
      message.warning('请勾选声音授权确认');
      return;
    }
    setBusyAction('upload-voice');
    try {
      const fd = new FormData();
      fd.append('name', upVoName.trim());
      fd.append('ref_text', upVoText.trim());
      fd.append('authorized', 'true');
      fd.append('file', upVoFile);
      const resp = await fetch('/api/digital-human/voices/upload', {
        method: 'POST',
        credentials: 'same-origin',
        body: fd,
      });
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok || data.success === false) throw new Error(data.detail || '上传失败');
      message.success('自定义音色已添加');
      setUploadVoiceOpen(false);
      setUpVoName('');
      setUpVoText('');
      setUpVoAuth(false);
      setUpVoFile(null);
      await refreshAll();
    } catch (err) {
      message.error((err as Error).message || '添加音色失败');
    } finally {
      setBusyAction('');
    }
  };


  const voiceForm = (
    <Modal
      destroyOnHidden
      open={uploadVoiceOpen}
      title="添加自定义音色"
      okText="添加音色"
      cancelText="取消"
      confirmLoading={busyAction === 'upload-voice'}
      onCancel={() => { setUploadVoiceOpen(false); setUpVoFile(null); setUpVoAuth(false); }}
      onOk={() => void handleUploadVoice()}
    >
      <Space orientation="vertical" size={12} style={{ width: '100%' }}>
        <Input placeholder="音色名称（必填）" maxLength={80} value={upVoName} onChange={e => setUpVoName(e.target.value)} />
        <Input.TextArea
          rows={3}
          maxLength={1000}
          placeholder="参考录音原文（必填，需与上传音频内容一致）"
          value={upVoText}
          onChange={e => setUpVoText(e.target.value)}
        />
        <div>
          <div style={{ fontSize: 12, marginBottom: 4 }}>参考录音文件（.wav/.mp3/.m4a/.flac，≤ 20 MiB）</div>
          <input
            type="file"
            accept=".wav,.mp3,.m4a,.flac"
            onChange={e => setUpVoFile(e.target.files?.[0] || null)}
          />
        </div>
        <Checkbox checked={upVoAuth} onChange={e => setUpVoAuth(e.target.checked)}>
          我确认拥有该声音样本的使用授权
        </Checkbox>
      </Space>
    </Modal>

  );
  return { setUploadVoiceOpen, voiceForm };
}
