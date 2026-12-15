import { useEffect, useState, useRef } from 'react';
import { App, Modal, Spin } from 'antd';
import { MIMO_PROVIDER, type DHAvatarItem, type DHVoiceItem } from './studio';

export function useMediaPreview() {
  const { message } = App.useApp();
  const pending = useRef<AbortController | null>(null);
  const [previewModal, setPreviewModal] = useState<{
    open: boolean;
    title: string;
    kind: 'video' | 'image' | 'audio';
    src: string;
    loading?: boolean;
  }>({ open: false, title: '', kind: 'image', src: '' });
  const previewObjectUrlRef = useRef<string>('');
  const revokePreviewUrl = () => {
    pending.current?.abort();
    if (previewObjectUrlRef.current) {
      URL.revokeObjectURL(previewObjectUrlRef.current);
      previewObjectUrlRef.current = '';
    }
  };

  useEffect(() => revokePreviewUrl, []);

  const openAvatarPreview = (avatar: DHAvatarItem) => {
    revokePreviewUrl();
    const isVideo = avatar.media_type === 'video';
    setPreviewModal({
      open: true,
      title: avatar.name,
      kind: isVideo ? 'video' : 'image',
      src: isVideo
        ? `/api/digital-human/avatars/${encodeURIComponent(avatar.id)}/video`
        : `/api/digital-human/avatars/${encodeURIComponent(avatar.id)}/preview`,
    });
  };

  const openVoiceAudition = async (voice: DHVoiceItem) => {
    revokePreviewUrl();
    if (!voice.preview_url && voice.tts_provider === MIMO_PROVIDER) {
      setPreviewModal({ open: true, title: `试听 · ${voice.name}`, kind: 'audio', src: '', loading: true });
      const controller = new AbortController();
      pending.current = controller;
      try {
        const resp = await fetch('/api/digital-human/voice-preview', {
          method: 'POST', signal: controller.signal,
          credentials: 'same-origin',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            voice_id: voice.id,
            text:
              voice.language === 'English'
                ? 'Welcome. This is a sample of the selected digital human voice.'
                : '你好，欢迎试听这段数字人讲解音色。',
            speech_rate: 1.0,
          }),
        });
        if (!resp.ok) {
          const err = await resp.json().catch(() => ({}));
          throw new Error(err.detail || '试听生成失败');
        }
        const blob = await resp.blob();
        if (controller.signal.aborted) return;
        const blobUrl = URL.createObjectURL(blob);
        previewObjectUrlRef.current = blobUrl;
        setPreviewModal({ open: true, title: `试听 · ${voice.name}`, kind: 'audio', src: blobUrl, loading: false });
      } catch (err) {
        if (controller.signal.aborted) return;
        message.error((err as Error).message || '试听失败');
        setPreviewModal({ open: false, title: '', kind: 'audio', src: '' });
      }
    } else {
      setPreviewModal({
        open: true,
        title: `试听 · ${voice.name}`,
        kind: 'audio',
        src: `/api/digital-human/voices/${encodeURIComponent(voice.id)}/preview`,
      });
    }
  };

  const openVideoPlayerModal = (title: string, videoUrl: string) => {
    revokePreviewUrl();
    setPreviewModal({ open: true, title, kind: 'video', src: videoUrl });
  };


  const preview = (
    <Modal
      open={previewModal.open}
      title={previewModal.title}
      footer={null}
      width={previewModal.kind === 'audio' ? 480 : 760}
      destroyOnHidden
      onCancel={() => {
        revokePreviewUrl();
        setPreviewModal({ open: false, title: '', kind: 'image', src: '' });
      }}
    >
      <div className="dh-media-preview-box">
        {previewModal.loading ? (
          <Spin tip="正在加载试听…" />
        ) : previewModal.kind === 'video' ? (
          <video src={previewModal.src} controls autoPlay playsInline />
        ) : previewModal.kind === 'audio' ? (
          <audio src={previewModal.src} controls autoPlay />
        ) : (
          <img src={previewModal.src} alt={previewModal.title} />
        )}
      </div>
    </Modal>
  );
  return { openAvatarPreview, openVoiceAudition, openVideoPlayerModal, preview };
}
