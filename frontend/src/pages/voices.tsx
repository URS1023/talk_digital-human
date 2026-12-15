import { Button, Card, Empty, Space, Spin, Tag } from 'antd';
import { AudioOutlined, SoundOutlined } from '@ant-design/icons';
import { useVoiceForm } from '../components/digital-human/voice-form';
import { useMediaPreview } from '../components/digital-human/use-media-preview';
import { MediaHeader, MIMO_PROVIDER, useMediaResource, videoHref, type DHVoiceItem } from '../components/digital-human/studio';

const LANG_LABEL: Record<string, string> = {
  Chinese: '中文',
  English: '英语',
  zh: '中文',
  en: '英语',
};

export default function Voices() {
  const { result: voices = [], refresh, loading, error } = useMediaResource<DHVoiceItem[]>('voices');
  const { preview, openVoiceAudition } = useMediaPreview();
  const { voiceForm, setUploadVoiceOpen } = useVoiceForm(refresh);

  return (
    <div className="dh-studio">
      <MediaHeader title="音色工坊" description="试听可用的声音，或上传自己的录音定制音色。"
        icon={<SoundOutlined />} loading={loading} error={error} refresh={refresh}>
        <Button type="primary" icon={<AudioOutlined />} onClick={() => setUploadVoiceOpen(true)}>添加自定义音色</Button>
      </MediaHeader>
      {loading ? (
        <div style={{ textAlign: 'center', padding: 48 }}>
          <Spin />
        </div>
      ) : error && !voices.length ? null : !voices.length ? (
        <Empty description="暂无可用音色" />
      ) : (
        <div className="dh-voice-grid">
          {voices.map(voice => {
            const isMimo = voice.tts_provider === MIMO_PROVIDER;
            return (
              <Card key={voice.id} size="small">
                <Space orientation="vertical" size={8} style={{ width: '100%' }}>
                  <strong style={{ fontSize: 14 }}>{voice.name}</strong>
                  <Space size={4} wrap>
                    <Tag color={isMimo ? 'gold' : 'blue'}>{isMimo ? '优选音色' : '自然音色'}</Tag>
                    {voice.language && <Tag>{LANG_LABEL[voice.language] || voice.language}</Tag>}
                    {voice.gender && <Tag>{voice.gender}</Tag>}
                  </Space>
                  <Button size="small" type="primary" href={videoHref({ voice: voice.id })}>用于制片</Button>
                  <Button size="small" icon={<SoundOutlined />} onClick={() => void openVoiceAudition(voice)}>
                    试听
                  </Button>
                </Space>
              </Card>
            );
          })}
        </div>
      )}
      {voiceForm}
      {preview}
    </div>
  );
}
