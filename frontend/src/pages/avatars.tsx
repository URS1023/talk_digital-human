import { useState, useEffect } from 'react';
import { App, Button, Checkbox, Empty, Popconfirm, Space, Spin, Tag } from 'antd';
import { CloudUploadOutlined, DeleteOutlined, EyeOutlined, SettingOutlined, UserOutlined } from '@ant-design/icons';
import { request } from '../api';
import { useAvatarForms } from '../components/digital-human/avatar-forms';
import { useMediaPreview } from '../components/digital-human/use-media-preview';
import { MediaHeader, useMediaResource, videoHref, type DHAvatarItem } from '../components/digital-human/studio';

export default function AvatarLibrary() {
  const { message } = App.useApp();
  const { result, refresh: refreshAll, loading, error } = useMediaResource<DHAvatarItem[]>('avatars');
  const avatars = result || [];
  const { preview, openAvatarPreview } = useMediaPreview();
  const { avatarForms, setUploadAvatarOpen, openConfigureAvatar } = useAvatarForms(refreshAll);
  const [selectedAvatarIds, setSelectedAvatarIds] = useState<string[]>([]);
  const [busyAction, setBusyAction] = useState('');

  useEffect(() => {
    if (result) setSelectedAvatarIds(selected => selected.filter(id => result.some(avatar => avatar.id === id)));
  }, [result]);

  const handleBatchDeleteAvatars = async () => {
    if (!selectedAvatarIds.length) return;
    setBusyAction('delete-avatars');
    try {
      await request('/api/digital-human/avatars', 'DELETE', { ids: selectedAvatarIds });
      message.success(`已从当前工作区删除 ${selectedAvatarIds.length} 个形象`);
      setSelectedAvatarIds([]);
      await refreshAll();
    } catch (err) {
      message.error((err as Error).message || '删除失败');
    } finally {
      setBusyAction('');
    }
  };

  const allAvatarsSelected = avatars.length > 0 && selectedAvatarIds.length === avatars.length;
  const someAvatarsSelected = selectedAvatarIds.length > 0 && selectedAvatarIds.length < avatars.length;

  return (
    <div className="dh-studio">
      <MediaHeader title="数字人形象库" description="预览讲师形象，设置默认音色和人物背景。" icon={<UserOutlined />}
        loading={loading} error={error} refresh={refreshAll} />
      <div>
        <div className="dh-library-toolbar">
          <Space size={10} wrap>
            {avatars.length > 0 && (
              <>
                <Checkbox
                  checked={allAvatarsSelected}
                  indeterminate={someAvatarsSelected}
                  onChange={e => setSelectedAvatarIds(e.target.checked ? avatars.map(a => a.id) : [])}
                >
                  全选
                </Checkbox>
                <Popconfirm
                  title={`确定从当前工作区删除所选的 ${selectedAvatarIds.length} 个形象？`}
                  onConfirm={() => void handleBatchDeleteAvatars()}
                  disabled={selectedAvatarIds.length === 0}
                >
                  <Button
                    size="small"
                    danger
                    icon={<DeleteOutlined />}
                    disabled={selectedAvatarIds.length === 0}
                    loading={busyAction === 'delete-avatars'}
                  >
                    删除所选{selectedAvatarIds.length ? ` (${selectedAvatarIds.length})` : ''}
                  </Button>
                </Popconfirm>
              </>
            )}
          </Space>
          <Button type="primary" icon={<CloudUploadOutlined />} onClick={() => setUploadAvatarOpen(true)}>
            上传数字人形象
          </Button>
        </div>

        {loading ? (
          <div style={{ textAlign: 'center', padding: 48 }}>
            <Spin />
          </div>
        ) : error && !avatars.length ? null : !avatars.length ? (
          <Empty description="还没有形象，可上传已获授权的照片或视频。" />
        ) : (
          <div className="dh-avatar-grid">
            {avatars.map(avatar => {
              const isVideo = avatar.media_type === 'video';
              const picked = selectedAvatarIds.includes(avatar.id);
              return (
                <div key={avatar.id} className={`dh-avatar-card${picked ? ' is-selected' : ''}`}>
                  <div className="dh-card-checkbox">
                    <Checkbox
                      checked={picked}
                      aria-label={`选择${avatar.name}`}
                      onChange={e =>
                        setSelectedAvatarIds(prev =>
                          e.target.checked ? [...prev, avatar.id] : prev.filter(id => id !== avatar.id),
                        )
                      }
                    />
                  </div>
                  <button
                    type="button"
                    className="dh-avatar-thumb"
                    aria-label={`预览${avatar.name}`}
                    onClick={() => openAvatarPreview(avatar)}
                  >
                    <img
                      src={`/api/digital-human/avatars/${encodeURIComponent(avatar.id)}/preview`}
                      alt={avatar.name}
                      loading="lazy"
                    />
                  </button>
                  <div className="dh-avatar-body">
                    <div className="dh-avatar-name" title={avatar.name}>
                      {avatar.name}
                    </div>
                    <Space size={4} wrap>
                      <Tag color={avatar.green_screen ? 'green' : isVideo ? 'blue' : 'default'}>
                        {avatar.green_screen && isVideo ? '绿幕视频' : isVideo ? '视频形象' : '照片形象'}
                      </Tag>
                      {avatar.gender && <Tag>{avatar.gender}</Tag>}
                    </Space>
                    <div className="dh-avatar-desc" title={avatar.description || ''}>
                      {avatar.description || ''}
                    </div>
                    <Space size={6} wrap>
                      <Button size="small" type="primary" href={videoHref({ avatar: avatar.id, voice: avatar.default_voice_id })}>用于制片</Button>
                      <Button size="small" icon={<EyeOutlined />} onClick={() => openAvatarPreview(avatar)}>
                        预览
                      </Button>
                      <Button size="small" icon={<SettingOutlined />} onClick={() => openConfigureAvatar(avatar)}>
                        配置
                      </Button>
                    </Space>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>
      {avatarForms}
      {preview}
    </div>
  );
}
