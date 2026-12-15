import { Button, Card, Empty, Space } from 'antd';
import { AudioOutlined, UserOutlined } from '@ant-design/icons';
import { useVoiceForm } from '../components/digital-human/voice-form';
import { VoiceActions } from '../components/digital-human/library-actions';
import { useAvatarForms } from '../components/digital-human/avatar-forms';
import { useMediaPreview } from '../components/digital-human/use-media-preview';
import { MediaHeader, useMediaResource, videoHref, type DHAvatarItem, type DHVoiceItem } from '../components/digital-human/studio';
import { YUNZHI_ASSETS, YUNZHI_BG, YUNZHI_ICONS } from '../components/yunzhi-assets';
import '../components/workspace-bento.css';

export default function Customizations() {
  const avatars = useMediaResource<DHAvatarItem[]>('avatars');
  const voices = useMediaResource<DHVoiceItem[]>('voices');
  const { preview, openAvatarPreview, openVoiceAudition } = useMediaPreview();
  const { avatarForms, setUploadAvatarOpen, openConfigureAvatar } = useAvatarForms(avatars.refresh, voices.result);
  const { voiceForm, setUploadVoiceOpen } = useVoiceForm(voices.refresh);
  const customAvatars = (avatars.result || []).filter(avatar => avatar.owned);
  const customVoices = (voices.result || []).filter(voice => voice.owned);

  return (
    <div className="dh-studio">
      <MediaHeader
        title="我的定制"
        description="上传已获授权的照片、视频或个人录音，打造专属数字讲师分身与音色。"
        icon={<UserOutlined />}
        iconSrc={YUNZHI_ICONS.navCustom}
        bannerBg={YUNZHI_BG.moduleCustom}
        loading={avatars.loading || voices.loading}
        error={avatars.error || voices.error}
        refresh={() => { void avatars.refresh(); void voices.refresh(); }}
      />

      {/* 3-Card Customization Launcher with Generated 3D Illustrations */}
      <section className="dh-custom-launcher ac-stagger" aria-label="选择定制类型">
        <button type="button" className="dh-custom-tile" onClick={() => setUploadAvatarOpen(true)}>
          <span className="dh-custom-tile__badge ac-badge ac-badge--new">推荐</span>
          <img className="ac-3d-icon ac-3d-icon--lg" src={YUNZHI_ASSETS.customPhoto} alt="" loading="lazy" />
          <strong>上传照片定制数字人</strong>
          <p>上传清晰正面照片，快速生成高保真专属 2D 讲师形象，适用于日常课件讲解。</p>
        </button>

        <button type="button" className="dh-custom-tile" onClick={() => setUploadAvatarOpen(true)}>
          <img className="ac-3d-icon ac-3d-icon--lg" src={YUNZHI_ASSETS.customVideo} alt="" loading="lazy" />
          <strong>上传视频定制数字人</strong>
          <p>上传绿幕或演播室录制视频片段，支持绿幕抠像与 1080p 真人口型合成。</p>
        </button>

        <button type="button" className="dh-custom-tile" onClick={() => setUploadVoiceOpen(true)}>
          <img className="ac-3d-icon ac-3d-icon--lg" src={YUNZHI_ASSETS.customVoice} alt="" loading="lazy" />
          <strong>声音音色定制</strong>
          <p>采集本人或授权音频样本并填写参考原文，克隆高度逼真的个人专属音色。</p>
        </button>
      </section>

      <div className="dh-custom-grid">
        <Card loading={avatars.loading} title={`我的形象 (${customAvatars.length})`} extra={<Button onClick={() => setUploadAvatarOpen(true)}>上传形象</Button>}>
          {!avatars.error && !customAvatars.length && <Empty description="还没有定制形象，点击上方卡片即可上传照片或视频。" />}
          {customAvatars.map(avatar => (
            <div className="dh-custom-row" key={avatar.id}>
              <img alt="" src={`/api/digital-human/avatars/${encodeURIComponent(avatar.id)}/preview`} />
              <strong>{avatar.name}</strong>
              <Space wrap>
                <Button size="small" onClick={() => openAvatarPreview(avatar)}>预览</Button>
                <Button size="small" onClick={() => openConfigureAvatar(avatar)}>设置</Button>
                <Button size="small" type="primary" href={videoHref({ avatar: avatar.id, voice: avatar.default_voice_id })}>用于制片</Button>
              </Space>
            </div>
          ))}
        </Card>
        <Card loading={voices.loading} title={`我的音色 (${customVoices.length})`} extra={<Button onClick={() => setUploadVoiceOpen(true)}>定制声音</Button>}>
          {!voices.error && !customVoices.length && <Empty description="上传本人或已获授权的录音，制作个人音色。" />}
          {customVoices.map(voice => (
            <div className="dh-custom-row" key={voice.id}>
              <AudioOutlined /><strong>{voice.name}</strong>
              <Space wrap>
                <Button size="small" onClick={() => void openVoiceAudition(voice)}>试听</Button>
                <VoiceActions voice={voice} refresh={voices.refresh} />
                <Button size="small" type="primary" href={videoHref({ voice: voice.id })}>用于制片</Button>
              </Space>
            </div>
          ))}
        </Card>
      </div>
      {avatarForms}
      {voiceForm}
      {preview}
    </div>
  );
}
