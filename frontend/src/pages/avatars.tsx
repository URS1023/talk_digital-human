import { useEffect, useMemo, useState } from 'react';
import { App, Button, Checkbox, Empty, Popconfirm, Space, Spin, Tag } from 'antd';
import { CloudUploadOutlined, DeleteOutlined, EyeOutlined, PlayCircleOutlined, SettingOutlined, UserOutlined } from '@ant-design/icons';
import { request } from '../api';
import { useAvatarForms } from '../components/digital-human/avatar-forms';
import { SyncLibrary } from '../components/digital-human/library-actions';
import { useMediaPreview } from '../components/digital-human/use-media-preview';
import { MediaHeader, useMediaResource, videoHref, type DHAvatarItem } from '../components/digital-human/studio';
import { YUNZHI_BG, YUNZHI_ICONS } from '../components/yunzhi-assets';
import '../components/workspace-bento.css';

const STUDIO_BACKDROPS = [
  'linear-gradient(180deg, #ffbbb25c, #ffe5e020)',
  'linear-gradient(180deg, #0083ff5c, #0083ff14)',
  'linear-gradient(180deg, #0501fe33, #0501fe4d)',
  'linear-gradient(180deg, #006bff5c, #006bff66)',
  'linear-gradient(180deg, #ff8f005c, #ff8f0014)',
  'linear-gradient(180deg, #b2f8e3, #e8f9f4)',
];

type AvatarFilter = 'all' | 'green' | 'video' | 'image';

export default function AvatarLibrary() {
  const { message } = App.useApp();
  const { result, refresh: refreshAll, loading, error } = useMediaResource<DHAvatarItem[]>('avatars');
  const avatars = result || [];
  const { preview, openAvatarPreview } = useMediaPreview();
  const { avatarForms, setUploadAvatarOpen, openConfigureAvatar } = useAvatarForms(refreshAll);
  const [selectedAvatarIds, setSelectedAvatarIds] = useState<string[]>([]);
  const [filter, setFilter] = useState<AvatarFilter>('all');
  const [busyAction, setBusyAction] = useState('');

  useEffect(() => {
    if (result) setSelectedAvatarIds(selected => selected.filter(id => result.some(avatar => avatar.id === id)));
  }, [result]);

  const visibleAvatars = useMemo(() => {
    if (filter === 'green') return avatars.filter(a => a.green_screen);
    if (filter === 'video') return avatars.filter(a => a.media_type === 'video');
    if (filter === 'image') return avatars.filter(a => a.media_type !== 'video');
    return avatars;
  }, [avatars, filter]);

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

  const allAvatarsSelected = visibleAvatars.length > 0 && visibleAvatars.every(a => selectedAvatarIds.includes(a.id));
  const someAvatarsSelected = visibleAvatars.some(a => selectedAvatarIds.includes(a.id)) && !allAvatarsSelected;

  const filterChips: Array<{ key: AvatarFilter; label: string; count: number }> = [
    { key: 'all', label: '全部形象', count: avatars.length },
    { key: 'green', label: '绿幕抠像', count: avatars.filter(a => a.green_screen).length },
    { key: 'video', label: '视频形象', count: avatars.filter(a => a.media_type === 'video').length },
    { key: 'image', label: '照片形象', count: avatars.filter(a => a.media_type !== 'video').length },
  ];

  return (
    <div className="dh-studio">
      <MediaHeader
        title="数字人形象库"
        description="按风格挑选演播室讲师形象，弹窗试看高清预览或配置默认音色与绿幕参数。"
        icon={<UserOutlined />}
        iconSrc={YUNZHI_ICONS.navAvatars}
        bannerBg={YUNZHI_BG.moduleAvatar}
        vivid
        loading={loading}
        error={error}
        refresh={refreshAll}
      >
        <SyncLibrary refresh={refreshAll} />
        <Button type="primary" icon={<CloudUploadOutlined />} onClick={() => setUploadAvatarOpen(true)}>
          上传数字人形象
        </Button>
      </MediaHeader>

      <div className="ac-section-card dh-studio-surface">
        <div className="dh-library-toolbar">
          <div className="dh-filter-pills" role="tablist" aria-label="形象筛选">
            {filterChips.map(chip => (
              <button
                key={chip.key}
                type="button"
                role="tab"
                aria-selected={filter === chip.key}
                className={`dh-filter-pill${filter === chip.key ? ' is-active' : ''}`}
                onClick={() => setFilter(chip.key)}
              >
                <span>{chip.label}</span>
                <span className="dh-filter-count">{chip.count}</span>
              </button>
            ))}
          </div>

          <Space size={10} wrap>
            {visibleAvatars.length > 0 && (
              <>
                <Checkbox
                  checked={allAvatarsSelected}
                  indeterminate={someAvatarsSelected}
                  onChange={e =>
                    setSelectedAvatarIds(e.target.checked ? visibleAvatars.map(a => a.id) : [])
                  }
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
        </div>

        {loading ? (
          <div style={{ textAlign: 'center', padding: 56 }}>
            <Spin />
          </div>
        ) : error && !avatars.length ? null : !visibleAvatars.length ? (
          <Empty description={avatars.length ? '该分类下暂无形象' : '还没有形象，可上传已获授权的照片或视频。'} />
        ) : (
          <div className="dh-avatar-grid">
            {visibleAvatars.map((avatar, idx) => {
              const isVideo = avatar.media_type === 'video';
              const picked = selectedAvatarIds.includes(avatar.id);
              return (
                <div key={avatar.id} className={`dh-avatar-card ac-media-card${picked ? ' is-selected' : ''}`}>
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
                    style={{ background: STUDIO_BACKDROPS[idx % STUDIO_BACKDROPS.length] }}
                    aria-label={`预览${avatar.name}`}
                    onClick={() => openAvatarPreview(avatar)}
                  >
                    <img
                      src={`/api/digital-human/avatars/${encodeURIComponent(avatar.id)}/preview`}
                      alt={avatar.name}
                      loading="lazy"
                    />
                    <span className="dh-avatar-badge">
                      {avatar.green_screen && isVideo ? '绿幕' : isVideo ? '视频' : '照片'}
                      {isVideo && <PlayCircleOutlined aria-hidden style={{ marginLeft: 4 }} />}
                    </span>
                  </button>
                  <div className="dh-avatar-body">
                    <div className="dh-avatar-name-row">
                      <span className="dh-avatar-name" title={avatar.name}>{avatar.name}</span>
                      {avatar.gender && <Tag style={{ margin: 0 }}>{avatar.gender}</Tag>}
                    </div>
                    {avatar.description && (
                      <div className="dh-avatar-desc" title={avatar.description}>
                        {avatar.description}
                      </div>
                    )}
                    <div className="dh-avatar-actions">
                      <Button size="small" icon={<EyeOutlined />} onClick={() => openAvatarPreview(avatar)}>
                        预览
                      </Button>
                      <Button size="small" icon={<SettingOutlined />} onClick={() => openConfigureAvatar(avatar)}>
                        配置
                      </Button>
                      <Button
                        size="small"
                        type="link"
                        href={videoHref({ avatar: avatar.id, voice: avatar.default_voice_id })}
                      >
                        用于制片
                      </Button>
                    </div>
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
