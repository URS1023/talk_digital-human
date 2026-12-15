import { useState } from 'react';
import { Alert, App, Button, Card, Checkbox, Empty, Modal, Result, Space, Tag } from 'antd';
import { SettingOutlined } from '@ant-design/icons';
import { request, type ApiData } from '../api';
import { MediaHeader, MIMO_PROVIDER, useMediaResource, type DHModelsPayload } from '../components/digital-human/studio';

export default function ModelCenter({ data }: { data: ApiData }) {
  const { message } = App.useApp();
  const admin = data.user?.is_admin === true;
  const { result: modelsInfo, loading, error, refresh: refreshAll } = useMediaResource<DHModelsPayload>('models', admin);
  const [mimoModalOpen, setMimoModalOpen] = useState(false);
  const [mimoEnabledDraft, setMimoEnabledDraft] = useState(true);

  const [busyAction, setBusyAction] = useState('');

  const handleSaveMimo = async () => {
    setBusyAction('save-mimo');
    try {
      await request('/api/digital-human/models/mimo', 'PATCH', { enabled: mimoEnabledDraft });
      message.success(mimoEnabledDraft ? '已启用 MiMo 音色' : '已停用 MiMo 音色');
      setMimoModalOpen(false);
      await refreshAll();
    } catch (err) {
      message.error((err as Error).message || '更新 MiMo 配置失败');
    } finally {
      setBusyAction('');
    }
  };

  const mimoModel = modelsInfo?.models.find(m => m.provider === MIMO_PROVIDER);

  if (!admin) return <Result status="403" title="需要管理员权限" />;
  return (
    <div className="dh-studio">
      <MediaHeader title="数字人模型中心" description="查看合成服务状态，管理工作区可用的模型。"
        icon={<SettingOutlined />} loading={loading} error={error} refresh={refreshAll}>
        {modelsInfo && <>
          <Tag color={modelsInfo.online ? 'success' : 'error'}>
            {modelsInfo.online ? `服务在线 · ${modelsInfo.service_url}` : '服务离线'}
          </Tag>
          {modelsInfo.gpu && <Tag color="processing">{modelsInfo.gpu}</Tag>}
        </>}
      </MediaHeader>
      {modelsInfo && !modelsInfo.online && <Alert type="error" title={modelsInfo.error || '真人讲解服务暂时不可用'} />}
      <div className="dh-model-grid">
        {(modelsInfo?.models || []).map(item => {
          const isMimo = item.provider === MIMO_PROVIDER;
          const displayName = isMimo
            ? 'MiMo TTS'
            : item.category === 'tts'
              ? 'Qwen 3 TTS'
              : 'QuickTalk HD';
          return (
            <Card
              key={item.id}
              title={displayName}
              extra={<Tag color={item.enabled ? 'success' : 'default'}>{item.enabled ? '已启用' : '已停用'}</Tag>}
            >
              <Space orientation="vertical" size={8} style={{ width: '100%' }}>
                <Tag>{item.category === 'tts' ? '语音合成' : '口型视频'}</Tag>
                <div style={{ fontSize: 13, color: 'var(--lp-secondary)' }}>{item.model_name || item.name}</div>
                {isMimo && (
                  <Button
                    size="small"
                    icon={<SettingOutlined />}
                    onClick={() => {
                      setMimoEnabledDraft(Boolean(item.enabled));
                      setMimoModalOpen(true);
                    }}
                  >
                    配置
                  </Button>
                )}
              </Space>
            </Card>
          );
        })}
        {!loading && modelsInfo?.online && !modelsInfo.models.length && (
          <Empty description="暂无可用模型，请检查数字人服务连接" />
        )}
      </div>
      <Modal
        open={admin && mimoModalOpen}
        title="配置 MiMo TTS"
        okText="保存配置"
        cancelText="取消"
        confirmLoading={busyAction === 'save-mimo'}
        onCancel={() => setMimoModalOpen(false)}
        onOk={() => void handleSaveMimo()}
      >
        <Space orientation="vertical" size={12} style={{ width: '100%' }}>
          <div style={{ fontSize: 13, color: 'var(--lp-secondary)' }}>
            模型：{mimoModel?.model_name || 'mimo-v2.5-tts'} · API 密钥{mimoModel?.has_api_key ? '已配置' : '未配置'}
          </div>
          <Checkbox checked={mimoEnabledDraft} onChange={e => setMimoEnabledDraft(e.target.checked)}>
            启用 MiMo 音色
          </Checkbox>
        </Space>
      </Modal>
    </div>
  );
}
