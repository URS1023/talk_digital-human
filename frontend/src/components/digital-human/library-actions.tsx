import { useState } from 'react';
import { App, Button, Dropdown, Input, Modal } from 'antd';
import { CloudDownloadOutlined, MoreOutlined } from '@ant-design/icons';
import { request } from '../../api';
import type { DHVoiceItem } from './studio';

type Refresh = () => Promise<void>;

export function SyncLibrary({ refresh }: { refresh: Refresh }) {
  const { message } = App.useApp();
  const [syncing, setSyncing] = useState(false);
  async function sync() {
    setSyncing(true);
    try {
      const result = await request('/api/digital-human/library/sync', 'POST');
      await refresh();
      const summary = `已缓存 ${result.imported} 项，跳过 ${result.skipped} 项`;
      if (result.failed) message.warning(`${summary}，${result.failed} 项失败，可稍后重试`);
      else message.success(summary);
    } catch (error) {
      message.warning((error as Error).message || '算力节点离线，仍可管理和试听本地素材。');
    } finally { setSyncing(false); }
  }
  return <Button icon={<CloudDownloadOutlined />} loading={syncing} onClick={sync}
    title="从在线算力节点拉取可用的形象和音色，已缓存的素材可以离线使用">同步到本地</Button>;
}

export function VoiceActions({ voice, refresh }: { voice: DHVoiceItem; refresh: Refresh }) {
  const { message, modal } = App.useApp();
  const [name, setName] = useState('');
  const [editing, setEditing] = useState(false);
  const [saving, setSaving] = useState(false);
  if (!voice.owned) return null;
  async function update(remove: boolean) {
    setSaving(true);
    try {
      const path = '/api/digital-human/voices';
      if (remove) await request(path, 'DELETE', { ids: [voice.id] });
      else await request(path + '/' + encodeURIComponent(voice.id), 'PATCH', { name: name.trim() });
      setEditing(false);
      message.success(remove ? '已删除音色' : '已更新音色名称');
      await refresh();
    } catch (error) {
      message.error((error as Error).message || '修改未完成，请重试');
    } finally { setSaving(false); }
  }
  return <>
    <Dropdown trigger={['click']} menu={{
      items: [{ key: 'rename', label: '重命名' }, { key: 'delete', danger: true, label: '删除音色' }],
      onClick: ({ key }) => {
        if (key === 'rename') { setName(voice.name); setEditing(true); }
        else modal.confirm({
          title: `删除“${voice.name}”？`, content: '已生成的视频会保留。使用此音色的形象需重新选择默认音色。',
          okText: '删除', cancelText: '取消', okButtonProps: { danger: true }, onOk: () => update(true),
        });
      },
    }}>
      <Button size="small" type="text" icon={<MoreOutlined />} aria-label={`管理音色 ${voice.name}`} />
    </Dropdown>
    <Modal title="重命名音色" open={editing} onCancel={() => setEditing(false)} confirmLoading={saving}
      okButtonProps={{ disabled: !name.trim() }} onOk={() => update(false)} okText="保存" cancelText="取消">
      <Input aria-label="音色名称" maxLength={80} value={name} onChange={e => setName(e.target.value)}
        onPressEnter={() => { if (!saving && name.trim()) void update(false); }} />
    </Modal>
  </>;
}
