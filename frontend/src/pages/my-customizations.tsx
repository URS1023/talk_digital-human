import { Button, Card, Empty, Space } from 'antd';
import { AudioOutlined, UserOutlined } from '@ant-design/icons';
import { useVoiceForm } from '../components/digital-human/voice-form';
import { useAvatarForms } from '../components/digital-human/avatar-forms';
import { useMediaPreview } from '../components/digital-human/use-media-preview';
import { MediaHeader, useMediaResource, videoHref, type DHAvatarItem, type DHVoiceItem } from '../components/digital-human/studio';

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
      <MediaHeader title="我的定制" description="管理你上传的数字人形象和个人音色。" icon={<UserOutlined />}
        loading={avatars.loading || voices.loading} error={avatars.error || voices.error}
        refresh={() => { void avatars.refresh(); void voices.refresh(); }} />
      <div className="dh-custom-grid">
        <Card loading={avatars.loading} title="我的形象" extra={<Button onClick={() => setUploadAvatarOpen(true)}>上传形象</Button>}>
          {!avatars.error && !customAvatars.length && <Empty description="还没有定制形象，可上传已获授权的照片或视频。" />}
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
        <Card loading={voices.loading} title="我的音色" extra={<Button onClick={() => setUploadVoiceOpen(true)}>定制声音</Button>}>
          {!voices.error && !customVoices.length && <Empty description="上传本人或已获授权的录音，制作个人音色。" />}
          {customVoices.map(voice => (
            <div className="dh-custom-row" key={voice.id}>
              <AudioOutlined /><strong>{voice.name}</strong>
              <Space wrap>
                <Button size="small" onClick={() => void openVoiceAudition(voice)}>试听</Button>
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
