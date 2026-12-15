import { useState } from 'react';
import { Alert, App, Checkbox, Input, Modal, Select, Space } from 'antd';
import { request } from '../../api';
import { useMediaResource, type DHAvatarItem, type DHVoiceItem } from './studio';

export function useAvatarForms(refreshAll: () => Promise<void>, voiceLibrary?: DHVoiceItem[]) {
  const { message } = App.useApp();
  const [uploadAvatarOpen, setUploadAvatarOpen] = useState(false);
  const [upAvName, setUpAvName] = useState('');
  const [upAvGender, setUpAvGender] = useState<'' | '男' | '女'>('');
  const [upAvVoice, setUpAvVoice] = useState('');
  const [upAvDesc, setUpAvDesc] = useState('');
  const [upAvGreen, setUpAvGreen] = useState(false);
  const [upAvAuth, setUpAvAuth] = useState(false);
  const [upAvFile, setUpAvFile] = useState<File | null>(null);
  const [configAvatarTarget, setConfigAvatarTarget] = useState<DHAvatarItem | null>(null);
  const [cfgName, setCfgName] = useState('');
  const [cfgGender, setCfgGender] = useState<'' | '男' | '女'>('');
  const [cfgVoice, setCfgVoice] = useState('');
  const [cfgDesc, setCfgDesc] = useState('');
  const [cfgGreen, setCfgGreen] = useState(false);
  const [busyAction, setBusyAction] = useState('');

  const dialogOpen = uploadAvatarOpen || !!configAvatarTarget;
  const voiceChoices = useMediaResource<DHVoiceItem[]>('voices', dialogOpen && !voiceLibrary);
  const voices = voiceLibrary || voiceChoices.result || [];

  const handleUploadAvatar = async () => {
    if (!upAvName.trim() || !upAvFile) {
      message.warning('请填写形象名称并选择照片或视频文件');
      return;
    }
    if (!upAvAuth) {
      message.warning('请勾选素材授权确认');
      return;
    }
    setBusyAction('upload-avatar');
    try {
      const fd = new FormData();
      fd.append('name', upAvName.trim());
      fd.append('gender', upAvGender);
      fd.append('default_voice_id', upAvVoice);
      fd.append('description', upAvDesc.trim());
      fd.append('green_screen', String(upAvGreen));
      fd.append('authorized', 'true');
      fd.append('file', upAvFile);
      const resp = await fetch('/api/digital-human/avatars/upload', {
        method: 'POST',
        credentials: 'same-origin',
        body: fd,
      });
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok || data.success === false) throw new Error(data.detail || '上传失败');
      message.success('数字人形象已上传');
      setUploadAvatarOpen(false);
      setUpAvName('');
      setUpAvGender('');
      setUpAvVoice('');
      setUpAvDesc('');
      setUpAvGreen(false);
      setUpAvAuth(false);
      setUpAvFile(null);
      await refreshAll();
    } catch (err) {
      message.error((err as Error).message || '上传形象失败');
    } finally {
      setBusyAction('');
    }
  };

  const openConfigureAvatar = (avatar: DHAvatarItem) => {
    setConfigAvatarTarget(avatar);
    setCfgName(avatar.name);
    setCfgGender((avatar.gender as '' | '男' | '女') || '');
    setCfgVoice(avatar.default_voice_id || '');
    setCfgDesc(avatar.description || '');
    setCfgGreen(Boolean(avatar.green_screen));
  };

  const handleSaveAvatarConfig = async () => {
    if (!configAvatarTarget || !cfgName.trim()) return;
    setBusyAction('save-avatar');
    try {
      await request(`/api/digital-human/avatars/${encodeURIComponent(configAvatarTarget.id)}`, 'PATCH', {
        name: cfgName.trim(),
        gender: cfgGender,
        default_voice_id: cfgVoice,
        description: cfgDesc.trim(),
        green_screen: cfgGreen,
      });
      message.success('形象配置已保存');
      setConfigAvatarTarget(null);
      await refreshAll();
    } catch (err) {
      message.error((err as Error).message || '保存失败');
    } finally {
      setBusyAction('');
    }
  };


  const avatarForms = <>
    <Modal
      destroyOnHidden
      open={uploadAvatarOpen}
      title="上传数字人形象"
      okText="上传形象"
      cancelText="取消"
      confirmLoading={busyAction === 'upload-avatar'}
      onCancel={() => { setUploadAvatarOpen(false); setUpAvFile(null); setUpAvAuth(false); }}
      onOk={() => void handleUploadAvatar()}
    >
      <Space orientation="vertical" size={12} style={{ width: '100%' }}>
        {voiceChoices.error && <Alert type="warning" title="默认音色列表暂时不可用" />}
        <Input placeholder="形象名称（必填）" maxLength={80} value={upAvName} onChange={e => setUpAvName(e.target.value)} />
        <Space wrap style={{ width: '100%' }}>
          <Select
            style={{ width: 120 }}
            value={upAvGender}
            onChange={v => setUpAvGender(v as '' | '男' | '女')}
            options={[
              { label: '性别未指定', value: '' },
              { label: '男', value: '男' },
              { label: '女', value: '女' },
            ]}
          />
          <Select
            style={{ width: 'min(260px, 68vw)' }}
            value={upAvVoice}
            onChange={setUpAvVoice}
            options={[
              { label: '默认音色：跟随项目设置', value: '' },
              ...voices.map(v => ({ label: v.name, value: v.id })),
            ]}
          />
        </Space>
        <Input.TextArea
          rows={2}
          maxLength={240}
          placeholder="形象说明（可选）"
          value={upAvDesc}
          onChange={e => setUpAvDesc(e.target.value)}
        />
        <Checkbox checked={upAvGreen} onChange={e => setUpAvGreen(e.target.checked)}>
          默认使用绿幕抠像
        </Checkbox>
        <div>
          <div style={{ fontSize: 12, marginBottom: 4 }}>选择照片或视频（.png/.jpg/.webp/.mp4/.mov，≤ 20 MiB）</div>
          <input
            type="file"
            accept=".png,.jpg,.jpeg,.webp,.mp4,.mov"
            onChange={e => setUpAvFile(e.target.files?.[0] || null)}
          />
        </div>
        <Checkbox checked={upAvAuth} onChange={e => setUpAvAuth(e.target.checked)}>
          我确认拥有该数字人形象的使用授权
        </Checkbox>
      </Space>
    </Modal>

    {/* Configure Avatar Modal */}
    <Modal
      destroyOnHidden
      open={Boolean(configAvatarTarget)}
      title="配置数字人形象"
      okText="保存配置"
      cancelText="取消"
      confirmLoading={busyAction === 'save-avatar'}
      onCancel={() => setConfigAvatarTarget(null)}
      onOk={() => void handleSaveAvatarConfig()}
    >
      <Space orientation="vertical" size={12} style={{ width: '100%' }}>
        {voiceChoices.error && <Alert type="warning" title="默认音色列表暂时不可用" />}
        <Input addonBefore="形象名称" maxLength={80} value={cfgName} onChange={e => setCfgName(e.target.value)} />
        <Space wrap style={{ width: '100%' }}>
          <Select
            style={{ width: 120 }}
            value={cfgGender}
            onChange={v => setCfgGender(v as '' | '男' | '女')}
            options={[
              { label: '未指定', value: '' },
              { label: '男', value: '男' },
              { label: '女', value: '女' },
            ]}
          />
          <Select
            style={{ width: 'min(260px, 68vw)' }}
            value={cfgVoice}
            onChange={setCfgVoice}
            options={[
              { label: '默认音色：跟随项目设置', value: '' },
              ...voices.map(v => ({ label: v.name, value: v.id })),
            ]}
          />
        </Space>
        <Input.TextArea
          rows={2}
          maxLength={240}
          placeholder="形象说明"
          value={cfgDesc}
          onChange={e => setCfgDesc(e.target.value)}
        />
        <Checkbox checked={cfgGreen} onChange={e => setCfgGreen(e.target.checked)}>
          默认使用绿幕抠像
        </Checkbox>
      </Space>
    </Modal>

  </>;
  return { setUploadAvatarOpen, openConfigureAvatar, avatarForms };
}
