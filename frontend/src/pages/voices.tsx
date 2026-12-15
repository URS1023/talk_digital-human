import { Button, Empty, Space, Spin, Tag } from 'antd';
import { AudioOutlined, SoundOutlined } from '@ant-design/icons';
import { useVoiceForm } from '../components/digital-human/voice-form';
import { SyncLibrary, VoiceActions } from '../components/digital-human/library-actions';
import { useMediaPreview } from '../components/digital-human/use-media-preview';
import { MediaHeader, MIMO_PROVIDER, useMediaResource, videoHref, type DHVoiceItem } from '../components/digital-human/studio';
import { YUNZHI_BG, YUNZHI_ICONS, YunzhiIcon } from '../components/yunzhi-assets';
import '../components/workspace-bento.css';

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
      <MediaHeader
        title="音色工坊"
        description="上传已获授权的录音，离线试听和管理本地样本。合成新语音时再连接算力节点。"
        icon={<SoundOutlined />}
        iconSrc={YUNZHI_ICONS.navVoices}
        bannerBg={YUNZHI_BG.moduleVoices}
        loading={loading}
        error={error}
        refresh={refresh}
      >
        <SyncLibrary refresh={refresh} />
        <Button type="primary" icon={<AudioOutlined />} onClick={() => setUploadVoiceOpen(true)}>
          添加自定义音色
        </Button>
      </MediaHeader>

      <div className="ac-section-card dh-studio-surface">
        {loading ? (
          <div style={{ textAlign: 'center', padding: 56 }}>
            <Spin />
          </div>
        ) : error && !voices.length ? null : !voices.length ? (
          <Empty description="暂无可用音色" />
        ) : (
          <div className="dh-voice-grid ac-stagger">
            {voices.map(voice => {
              const isMimo = voice.tts_provider === MIMO_PROVIDER;
              return (
                <article key={voice.id} className="dh-voice-card ac-media-card">
                  <div className="dh-voice-card__top">
                    <span className={`dh-voice-icon${isMimo ? ' is-mimo' : ''}`} aria-hidden>
                      <YunzhiIcon src={isMimo ? YUNZHI_ICONS.modAudition : YUNZHI_ICONS.navVoices} size={30} />
                    </span>
                    <div className="dh-voice-card__meta">
                      <strong title={voice.name}>{voice.name}</strong>
                      <Space size={4} wrap>
                        <Tag color={isMimo ? 'gold' : 'geekblue'} style={{ margin: 0 }}>
                          {isMimo ? '优选音色' : '自然音色'}
                        </Tag>
                        {voice.language && <Tag style={{ margin: 0 }}>{LANG_LABEL[voice.language] || voice.language}</Tag>}
                        {voice.gender && <Tag style={{ margin: 0 }}>{voice.gender}</Tag>}
                      </Space>
                    </div>
                  </div>
                  <div className="dh-voice-card__actions" style={{ flexWrap: 'wrap' }}>
                    <Button size="small" aria-label="试听" icon={<SoundOutlined />} onClick={() => void openVoiceAudition(voice)}>
                      试听
                    </Button>
                    <Button size="small" type="link" href={videoHref({ voice: voice.id })}>
                      用于制片
                    </Button>
                    <VoiceActions voice={voice} refresh={refresh} />
                  </div>
                </article>
              );
            })}
          </div>
        )}
      </div>
      {voiceForm}
      {preview}
    </div>
  );
}
