import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Alert, App, Button, Card, Checkbox, Input, InputNumber, Modal, Segmented, Select, Space, Spin, Switch, Tag } from 'antd';
import { ArrowRightOutlined, DeleteOutlined, EyeOutlined, PlayCircleOutlined, PlusOutlined, SoundOutlined, VideoCameraOutlined } from '@ant-design/icons';
import { request, type ApiData } from '../api';
import { openImageDeck } from '../components/courseware/import-pptx';
import { PointerEditor, type Waypoint } from '../components/digital-human/PointerEditor';
import { MediaHeader, MIMO_PROVIDER, type DHAvatarItem, type DHVoiceItem, type DHModelsPayload } from '../components/digital-human/studio';
import { YUNZHI_ASSETS, YUNZHI_BG, YUNZHI_ICONS, YunzhiIcon } from '../components/yunzhi-assets';
import VideoTask, { type SourceMode, type DHJobItem } from '../components/digital-human/VideoTask';
import '../components/ambient-wizard.css';

interface PPTSourceProject {
  source_type: 'landppt' | 'banana';
  id: string;
  title: string;
  slide_count: number;
  updated_at: number;
}

interface DraftSlideScript {
  waypoints?: Waypoint[];
  key: string;
  slide_index?: number;
  slide_id?: string;
  title: string;
  script: string;
  selected: boolean;
}

const FAST_2D_OPTIONS = [
  { value: 'girl', label: '小雅（知性女讲师 · 2D 头像）', desc: '温和知性 · 适合课程与科普讲解', tone: 'linear-gradient(135deg, #6366f1, #ec4899)', icon: YUNZHI_ICONS.navAvatars },
  { value: 'pro', label: '小林（商务男主播 · 2D 头像）', desc: '稳重干练 · 适合汇报与企业培训', tone: 'linear-gradient(135deg, #2563eb, #0ea5e9)', icon: YUNZHI_ICONS.sceneBusiness },
  { value: 'boy', label: '小明（清爽科普 · 2D 头像）', desc: '活力亲切 · 适合青少年与通识课', tone: 'linear-gradient(135deg, #10b981, #3b82f6)', icon: YUNZHI_ICONS.sceneEducation },
  { value: 'robot', label: '小智（AI 助教 · 2D 头像）', desc: '科技感萌宠 · 适合 AI 与编程演示', tone: 'linear-gradient(135deg, #8b5cf6, #06b6d4)', icon: YUNZHI_ICONS.sceneTech },
];

const EDGE_OPTIONS = [
  { value: 'edge-xiaoxiao', label: '晓晓 · 中文女声（微软在线）', desc: '自然清晰 · 微软云端合成' },
  { value: 'edge-yunxi', label: '云希 · 中文男声（微软在线）', desc: '沉稳流畅 · 微软云端合成' },
  { value: 'edge-jenny', label: 'Jenny · 英语女声（微软在线）', desc: '标准美音 · 双语外语课件' },
];

const isOnlineVoice = (voiceId: string) => EDGE_OPTIONS.some(voice => voice.value === voiceId);

const POINTER_SHAPE_OPTIONS = [
  { value: 'hand', label: '大号指向手势（推荐）', glyph: '👆' },
  { value: 'arrow', label: '立体箭头', glyph: '➤' },
  { value: 'diamond', label: '菱形指示标', glyph: '◆' },
  { value: 'pin', label: '图钉定位', glyph: '📌' },
  { value: 'dot', label: '高亮点光斑', glyph: '●' },
  { value: 'crosshair', label: '十字准星', glyph: '✛' },
];

const POINTER_COLOR_OPTIONS = [
  { value: 'auto', label: '智能背景反色', swatch: 'linear-gradient(135deg, #111827 50%, #ffffff 50%)' },
  { value: '#ffffff', label: '高对比纯白', swatch: '#ffffff' },
  { value: '#111827', label: '深墨黑', swatch: '#111827' },
  { value: '#f43f5e', label: '珊瑚高亮红', swatch: '#f43f5e' },
];

export default function VideoStudio({ data }: { data: ApiData }) {
  const { message } = App.useApp();
  const username = data.user?.username;
  const entry = useMemo(() => new URLSearchParams(window.location.search), []);
  const restored = useRef(false);
  const [previousScript, setPreviousScript] = useState('');
  const [reviewOpen, setReviewOpen] = useState(false);
  const [currentJob, setCurrentJob] = useState<DHJobItem>();
  const [focusedJobId, setFocusedJobId] = useState(entry.get('job') || '');
  const [sourceError, setSourceError] = useState('');
  const [version, setVersion] = useState<number>();
  const [editingPage, setEditingPage] = useState<DraftSlideScript>();
  const [sourceLoading, setSourceLoading] = useState(!!(entry.get('job') || entry.get('project')));
  const sourceRequest = useRef<AbortController | null>(null);
  const [loading, setLoading] = useState(true);
  const [modelsInfo, setModelsInfo] = useState<DHModelsPayload | null>(null);
  const [avatars, setAvatars] = useState<DHAvatarItem[]>([]);
  const [voices, setVoices] = useState<DHVoiceItem[]>([]);
  const [sources, setSources] = useState<{ landppt: PPTSourceProject[]; banana: PPTSourceProject[] }>({
    landppt: [],
    banana: [],
  });
  const [busyAction, setBusyAction] = useState('');

  // Video Generation state
  const [sourceMode, setSourceMode] = useState<SourceMode>(
    entry.get('source') === 'banana' ? 'banana' : entry.get('source') === 'custom' ? 'custom' : 'landppt',
  );
  const [pickedProjectId, setPickedProjectId] = useState(entry.get('project') || '');
  const [videoTitle, setVideoTitle] = useState('数字人讲解视频');
  const [draftPages, setDraftPages] = useState<DraftSlideScript[]>(sourceMode === 'custom'
    ? [{ key: 'custom-1', title: '开场讲解', script: '', selected: true }] : []);
  const [chosenAvatarId, setChosenAvatarId] = useState(entry.get('avatar') || '');
  const [chosenVoiceId, setChosenVoiceId] = useState(entry.get('voice') || '');
  const [edgeFallback, setEdgeFallback] = useState<string>();
  const [presenterMode, setPresenterMode] = useState<'realtime_dh' | 'fast_2d'>('realtime_dh');
  const [fast2dAvatar, setFast2dAvatar] = useState<'girl' | 'pro' | 'boy' | 'robot'>('girl');
  const [backgroundMode, setBackgroundMode] = useState<'original' | 'green'>('green');
  const [speechRate, setSpeechRate] = useState(1.0);
  const [burnSubtitles, setBurnSubtitles] = useState(true);
  const [pointerEnabled, setPointerEnabled] = useState(true);
  const [pointerShape, setPointerShape] = useState<'hand' | 'arrow' | 'diamond' | 'pin' | 'dot' | 'crosshair'>('hand');
  const [pointerColor, setPointerColor] = useState<'auto' | '#ffffff' | '#111827' | '#f43f5e'>('auto');
  const [voiceTestUrl, setVoiceTestUrl] = useState('');
  const [avatarModalOpen, setAvatarModalOpen] = useState(false);
  const voiceTestUrlRef = useRef('');

  const sampleRequest = useRef<AbortController | null>(null);
  useEffect(() => () => {
    sampleRequest.current?.abort();
    if (voiceTestUrlRef.current) URL.revokeObjectURL(voiceTestUrlRef.current);
  }, []);

  const refreshId = useRef(0);
  const refreshAll = useCallback(async () => {
    const generation = ++refreshId.current;
    const current = () => generation === refreshId.current;
    setLoading(true);
    // A slow or unavailable presenter must not block local scripts, the picker or existing videos.
    const catalogue = request('/api/digital-human/sources').then(result => {
      if (current()) setSources({ landppt: result.landppt || [], banana: result.banana || [] });
    }).catch(() => { if (current()) message.error('课件列表加载失败，请刷新重试。'); });
    try {
      const modelsRes = await request('/api/digital-human/models');
      if (!current()) return;
      setModelsInfo(modelsRes as DHModelsPayload);
      if (!modelsRes.online) {
        setAvatars([]);
        setVoices([]);
      } else {
        const [avRes, voRes] = await Promise.all([
          request('/api/digital-human/avatars'),
          request('/api/digital-human/voices'),
        ]);
        if (!current()) return;
        const nextAvatars: DHAvatarItem[] = avRes.items || [];
        const nextVoices: DHVoiceItem[] = voRes.items || [];
        setAvatars(nextAvatars);
        setVoices(nextVoices);

        const preferredAvatar = nextAvatars.find(a => a.green_screen) || nextAvatars[0];
        const preferredVoice = nextVoices.find(v => v.tts_provider !== MIMO_PROVIDER) || nextVoices[0];
        // A missing explicit choice must not silently substitute a different person or voice.
        setChosenAvatarId(prev => prev || preferredAvatar?.id || '');
        setChosenVoiceId(prev => prev || preferredVoice?.id || '');
        if (generation === 1 && !entry.get('job') && !restored.current) {
          const selected = entry.get('avatar') ? nextAvatars.find(item => item.id === entry.get('avatar')) : preferredAvatar;
          setBackgroundMode(selected?.green_screen ? 'green' : 'original');
          if (!entry.get('voice') && selected?.default_voice_id &&
              nextVoices.some(voice => voice.id === selected.default_voice_id)) {
            setChosenVoiceId(selected.default_voice_id);
          }
        }
      }
    } catch (err) {
      if (current()) {
        setModelsInfo({ online: false, service_url: '', models: [] });
        setAvatars([]);
        setVoices([]);
        message.error((err as Error).message || '加载数字人服务失败');
      }
    } finally {
      await catalogue;
      if (current()) setLoading(false);
    }
  }, [message, entry]);

  useEffect(() => {
    void refreshAll();
    return () => { ++refreshId.current; };
  }, [refreshAll]);

  const loadDraft = useCallback(async (mode: SourceMode, projectId: string, jobId = '') => {
    setCurrentJob(undefined);
    setPreviousScript('');
    sourceRequest.current?.abort();
    const controller = new AbortController();
    sourceRequest.current = controller;
    sampleRequest.current?.abort();
    if (voiceTestUrlRef.current) URL.revokeObjectURL(voiceTestUrlRef.current);
    voiceTestUrlRef.current = '';
    setVoiceTestUrl('');
    setSourceLoading(true);
    setEditingPage(undefined);
    setVersion(undefined);
    setSourceError('');
    setDraftPages([]);
    setVideoTitle('数字人讲解视频');
    setFocusedJobId(jobId);
    setPickedProjectId(projectId);
    setSourceMode(mode);
    try {
      if (jobId) {
        const result = await request(`/api/digital-human/jobs/${encodeURIComponent(jobId)}`, 'GET', undefined, controller.signal);
        if (controller.signal.aborted) return;
        const job: DHJobItem = result.job;
        setCurrentJob(job);
        setSourceMode(job.source_type);
        setPickedProjectId(job.source_project_id || '');
        setVideoTitle(job.title);
        setDraftPages(job.pages.map(page => ({
          key: `${job.id}-${page.position}`, slide_id: page.slide_id, slide_index: page.slide_index,
          title: page.title, script: page.script || '', waypoints: page.waypoints, selected: true,
        })));
        const options = job.options || {};
        setVersion(options.source_version ?? undefined);
        setPresenterMode(!entry.get('avatar') && options.presenter_mode === 'fast_2d' ? 'fast_2d' : 'realtime_dh');
        if (options.fast_2d_avatar) setFast2dAvatar(options.fast_2d_avatar as typeof fast2dAvatar);
        if (entry.get('avatar') || (job.avatar_id && options.presenter_mode !== 'fast_2d')) {
          setChosenAvatarId(entry.get('avatar') || job.avatar_id);
        }
        setChosenVoiceId(entry.get('voice') || job.voice_id);
        setEdgeFallback(options.edge_fallback);
        setSpeechRate(options.speech_rate || 1);
        setBackgroundMode(options.background || 'original');
        setBurnSubtitles(options.subtitles ?? true);
        setPointerEnabled(Boolean(options.pointer_enabled));
        setPointerShape((options.pointer_shape || 'hand') as typeof pointerShape);
        setPointerColor((options.pointer_color || 'auto') as typeof pointerColor);
      } else if (mode === 'custom') {
        setDraftPages([{ key: 'custom-1', title: '片段 1', script: '', selected: true }]);
      } else if (projectId) {
        const result = await request(`/api/digital-human/sources/${mode}/${encodeURIComponent(projectId)}/slides`,
          'GET', undefined, controller.signal);
        if (controller.signal.aborted) return;
        setVersion(result.version);
        setVideoTitle(result.title || '数字人讲解视频');
        setDraftPages((result.slides || []).map((slide: DraftSlideScript) => ({
          ...slide, key: `${mode}-${projectId}-${slide.slide_id}`, selected: true,
        })));
        if (!result.slides?.length) setSourceError('这份课件还没有可用页面，请先回到编辑器完成制作。');
      }
    } catch (err) {
      if (!controller.signal.aborted) setSourceError((err as Error).message || '无法读取作品，请检查访问权限。');
    } finally {
      if (!controller.signal.aborted) setSourceLoading(false);
    }
  }, [entry]);

  useEffect(() => {
    const mode = entry.get('source');
    const projectId = entry.get('project') || '';
    const jobId = entry.get('job') || '';
    if (projectId || jobId) void loadDraft(mode === 'banana' ? 'banana' : mode === 'custom' ? 'custom' : 'landppt',
      mode === 'custom' ? '' : projectId, jobId);
    return () => sourceRequest.current?.abort();
  }, [entry, loadDraft]);

  // Keep the draft on this browser history entry only. Recheck access and the source
  // version on reload before reapplying it, so a shared URL never imports another draft.
  const previousDraft = useRef(window.history.state?.videoDraft);
  useEffect(() => {
    if (sourceLoading) return;
    const saved = previousDraft.current;
    previousDraft.current = undefined;
    const sameSource = !sourceError && saved?.username && saved.username === username && saved.sourceMode === sourceMode &&
      saved.pickedProjectId === pickedProjectId && saved.focusedJobId === focusedJobId && Array.isArray(saved.draftPages);
    if (sameSource && saved.version === version &&
        (sourceMode === 'custom' || (saved.draftPages.length === draftPages.length &&
          draftPages.every((page, i) => page.slide_id && page.slide_id === saved.draftPages[i].slide_id)))) {
      restored.current = true;
      setPreviousScript(saved.previousScript || '');
      setDraftPages(saved.draftPages);
      setVideoTitle(saved.videoTitle);
      setChosenAvatarId(saved.chosenAvatarId);
      setChosenVoiceId(saved.chosenVoiceId);
      setPresenterMode(saved.presenterMode);
      setFast2dAvatar(saved.fast2dAvatar);
      setEdgeFallback(saved.edgeFallback);
      setBackgroundMode(saved.backgroundMode);
      setSpeechRate(saved.speechRate);
      setBurnSubtitles(saved.burnSubtitles);
      setPointerEnabled(saved.pointerEnabled);
      setPointerShape(saved.pointerShape);
      setPointerColor(saved.pointerColor);
      return;
    }
    if (sameSource && !focusedJobId && saved.draftPages.length) {
      setPreviousScript(saved.draftPages.map((page: DraftSlideScript) => page.title + '\n' + page.script).join('\n\n'));
    }
    const url = new URL(window.location.href);
    for (const [key, value] of [['source', sourceMode], ['project', pickedProjectId], ['job', focusedJobId]]) {
      if (value) url.searchParams.set(key, value);
      else url.searchParams.delete(key);
    }
    const videoDraft = sourceError ? undefined : {
      username, version, pickedProjectId, focusedJobId, sourceMode, draftPages, videoTitle, chosenAvatarId,
      chosenVoiceId, presenterMode, fast2dAvatar, edgeFallback, backgroundMode, speechRate, burnSubtitles,
      pointerEnabled, pointerShape, pointerColor, previousScript,
    };
    try {
      window.history.replaceState({ ...window.history.state, videoDraft }, '', url);
    } catch {
      // Browsers may limit the size or frequency of history writes. The live form stays intact.
    }
  }, [sourceLoading, sourceError, username, version, pickedProjectId, focusedJobId, sourceMode, draftPages,
    videoTitle, chosenAvatarId, chosenVoiceId, presenterMode, fast2dAvatar, edgeFallback, backgroundMode,
    speechRate, burnSubtitles, pointerEnabled, pointerShape, pointerColor, previousScript]);

  const unavailableAvatar = !loading && presenterMode === 'realtime_dh' && !!chosenAvatarId &&
    !avatars.some(avatar => avatar.id === chosenAvatarId);
  const unavailableVoice = !loading && !!chosenVoiceId && !voices.some(voice => voice.id === chosenVoiceId) &&
    !(presenterMode === 'fast_2d' && isOnlineVoice(chosenVoiceId));
  const handleVoiceTestInGenerator = async () => {
    if (!chosenVoiceId) return;
    const sample =
      draftPages.find(p => p.selected && p.script.trim())?.script.trim().slice(0, 160) ||
      '你好，欢迎试听这段数字人课件讲解。';
    setBusyAction('voice-test');
    sampleRequest.current?.abort();
    const controller = new AbortController();
    sampleRequest.current = controller;
    try {
      const resp = await fetch('/api/digital-human/voice-preview', {
        method: 'POST', signal: controller.signal,
        credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ voice_id: chosenVoiceId, text: sample, speech_rate: speechRate }),
      });
      if (!resp.ok) {
        const err = await resp.json().catch(() => ({}));
        throw new Error(err.detail || '试听生成失败');
      }
      const blob = await resp.blob();
      if (controller.signal.aborted) return;
      if (voiceTestUrlRef.current) URL.revokeObjectURL(voiceTestUrlRef.current);
      const url = URL.createObjectURL(blob);
      voiceTestUrlRef.current = url;
      setVoiceTestUrl(url);
    } catch (err) {
      if (!controller.signal.aborted) message.error((err as Error).message || '配音试听失败');
    } finally {
      setBusyAction('');
    }
  };

  const handleSubmitVideoJob = async () => {
    if (unavailableAvatar || unavailableVoice || !chosenVoiceId || (presenterMode === 'realtime_dh' && !chosenAvatarId)) {
      message.warning(presenterMode === 'fast_2d' ? '请先选择配音音色' : '请先选择数字人形象和音色');
      return;
    }
    const picked = draftPages.filter(p => p.selected);
    if (!picked.length) {
      message.warning('请至少勾选 1 页用于生成视频');
      return;
    }
    const missing = picked.filter(p => !p.script.trim());
    if (missing.length) {
      message.warning(`请先补全以下页面的讲解文案：${missing.map(m => m.title).join('、')}`);
      return;
    }
    setBusyAction('submit-job');
    try {
      const res = await request('/api/digital-human/jobs', 'POST', {
        version,
        source_type: sourceMode,
        source_project_id: sourceMode === 'custom' ? null : pickedProjectId || null,
        title: videoTitle.trim() || '数字人讲解视频',
        presenter_mode: presenterMode,
        fast_2d_avatar: fast2dAvatar,
        edge_fallback: presenterMode === 'fast_2d' && !isOnlineVoice(chosenVoiceId) ? edgeFallback : undefined,
        avatar_id: presenterMode === 'realtime_dh' ? chosenAvatarId : '',
        voice_id: chosenVoiceId,
        background: backgroundMode,
        speech_rate: speechRate,
        subtitles: burnSubtitles,
        pointer_enabled: sourceMode !== 'custom' && pointerEnabled,
        pointer_shape: pointerShape,
        pointer_color: pointerColor,
        pages: picked.map(p => ({
          slide_index: p.slide_index,
          slide_id: p.slide_id,
          title: p.title,
          script: p.script.trim(),
          waypoints: p.waypoints,
        })),
      });
      setCurrentJob(res.job);
      setFocusedJobId(res.job.id);
      message.success(presenterMode === 'fast_2d' ? '轻量 2D 讲解视频任务已提交' : '数字人讲解视频任务已提交');
    } catch (err) {
      message.error((err as Error).message || '提交任务失败');
    } finally {
      setBusyAction('');
    }
  };

  const sourceChoices = useMemo(() => [...sources.landppt, ...sources.banana]
    .sort((a, b) => b.updated_at - a.updated_at)
    .map(item => ({
      value: `${item.source_type}/${item.id}`,
      label: `${item.title}（${item.slide_count} 页）`,
      title: item.title,
      slideCount: item.slide_count,
      mode: item.source_type,
      id: item.id,
    })), [sources]);
  const selectedSource = pickedProjectId ? `${sourceMode}/${pickedProjectId}` : undefined;
  const selectedSourceMeta = sourceChoices.find(item => item.value === selectedSource);
  const selectedAvatarObj = avatars.find(a => a.id === chosenAvatarId);
  const selectedFast2dObj = FAST_2D_OPTIONS.find(a => a.value === fast2dAvatar) || FAST_2D_OPTIONS[0];
  const selectedVoiceObj = voices.find(v => v.id === chosenVoiceId);
  const selectedEdgeObj = EDGE_OPTIONS.find(v => v.value === chosenVoiceId);
  const selectedPointerShape = POINTER_SHAPE_OPTIONS.find(p => p.value === pointerShape) || POINTER_SHAPE_OPTIONS[0];
  const selectedPointerColor = POINTER_COLOR_OPTIONS.find(c => c.value === pointerColor) || POINTER_COLOR_OPTIONS[0];
  const hasSource = !!pickedProjectId && sourceMode !== 'custom';
  const firstPreviewSlide = draftPages.find(p => p.selected && p.slide_id) || draftPages.find(p => p.slide_id);
  const deckThumbUrl = sourceMode === 'banana' ? YUNZHI_BG.moduleImage2k : YUNZHI_ASSETS.coverDefaultDeck;

  return (
    <div className="dh-studio dh-studio--ambient">
      <div className="ac-ambient-bg" aria-hidden="true">
        <div className="ac-ambient-blob ac-ambient-blob--blue" />
        <div className="ac-ambient-blob ac-ambient-blob--pink" />
        <div className="ac-ambient-blob ac-ambient-blob--purple" />
        <div className="ac-glass-ring ac-glass-ring--left" />
        <div className="ac-glass-ring ac-glass-ring--right" />
      </div>

      <MediaHeader title="视频制作" description="选择讲解内容，实时预览课件画面、数字人形象与配音，一键合成播讲视频。"
        icon={<VideoCameraOutlined />} iconSrc={YUNZHI_ICONS.navVideo} bannerBg={YUNZHI_BG.moduleVideo} vivid loading={loading} refresh={refreshAll}>
        <Button size="large" href="/library/videos">我的视频</Button>
      </MediaHeader>
      {previousScript && <Alert type="info" showIcon closable onClose={() => setPreviousScript('')} title="原课件已更新，制片页已载入新版。"
        action={<Button onClick={() => setReviewOpen(true)}>查看之前的讲稿</Button>} />}
      <Modal title="之前的制片讲稿" open={reviewOpen} onCancel={() => setReviewOpen(false)} footer={null}>
        <p>可复制需要保留的段落，核对新版画面后再粘贴。</p>
        <Input.TextArea readOnly autoSize={{ minRows: 4, maxRows: 14 }} value={previousScript} />
      </Modal>
      {currentJob && <VideoTask key={currentJob.id} job={currentJob} onUpdate={setCurrentJob}
        onDelete={() => { setCurrentJob(undefined); setFocusedJobId(''); }} />}
      {modelsInfo && !modelsInfo.online && (
        <Alert type="warning" showIcon title="真人讲解服务暂时不可用"
          description="可继续校对讲稿，或选择轻量 2D 讲师和微软在线音色。"
          action={presenterMode !== 'fast_2d' ?
            <Button onClick={() => { setPresenterMode('fast_2d'); setChosenVoiceId(''); }}>切换到 2D</Button> : undefined} />
      )}
      {(unavailableAvatar || unavailableVoice) && modelsInfo?.online &&
        <Alert type="warning" showIcon title="之前选择的形象或音色已不可用，请重新选择。" />}
      <div className="dh-video-layout">
        {editingPage?.slide_id && sourceMode !== 'custom' && (
          <PointerEditor key={editingPage.key} title={editingPage.title} source={sourceMode}
            projectId={pickedProjectId} slideId={editingPage.slide_id} script={editingPage.script}
            points={editingPage.waypoints} version={version}
            onClose={() => setEditingPage(undefined)}
            onApply={(script, waypoints, savedVersion) => {
              if (savedVersion != null) setVersion(savedVersion);
              setDraftPages(pages => pages.map(page => page.key === editingPage.key ? { ...page, script, waypoints } : page));
              setEditingPage(undefined);
            }} />
        )}
        <Card
          className="dh-glass-card"
          title={
            <span className="dh-card-title-icon">
              <YunzhiIcon src={YUNZHI_ICONS.navDecks} size={24} />
              <span>1. 讲解内容与讲稿</span>
            </span>
          }
          extra={
            <Segmented
              value={sourceMode === 'custom' ? 'custom' : 'landppt'}
              onChange={v => void loadDraft(v as SourceMode, '')}
              options={[
                { label: '我的课件', value: 'landppt' },
                { label: '自由口播', value: 'custom' },
              ]}
            />
          }
        >
          <Space orientation="vertical" size={14} style={{ width: '100%' }}>
            {sourceMode !== 'custom' && (
              <>
                <Space wrap style={{ width: '100%' }}>
                  <Select
                    size="large"
                    style={{ width: 'min(380px, 72vw)' }}
                    placeholder="搜索或选择已有课件…"
                    value={selectedSource}
                    labelRender={({ label }) => (
                      <span className="ac-select-val">
                        <YunzhiIcon src={sourceMode === 'banana' ? YUNZHI_ICONS.mod2kRedraw : YUNZHI_ICONS.navDecks} size={18} />
                        <span>{label || (sourceLoading ? '正在读取课件…' : videoTitle)}</span>
                      </span>
                    )}
                    optionRender={opt => (
                      <div className="ac-select-opt">
                        <YunzhiIcon src={opt.data.mode === 'banana' ? YUNZHI_ICONS.mod2kRedraw : YUNZHI_ICONS.navDecks} size={26} />
                        <div className="ac-select-opt__copy">
                          <strong>{opt.data.title}</strong>
                          <small>
                            {opt.data.mode === 'banana' ? '2K 视觉课件' : '矢量课件'} · 共 {opt.data.slideCount} 页
                          </small>
                        </div>
                      </div>
                    )}
                    showSearch={{ optionFilterProp: 'label' }}
                    loading={sourceLoading}
                    onChange={key => {
                      const item = sourceChoices.find(source => source.value === key);
                      if (item) void loadDraft(item.mode, item.id);
                    }}
                    options={sourceChoices}
                  />
                  {draftPages.length > 1 && (
                    <Space size={6}>
                      <Button
                        size="small"
                        onClick={() => setDraftPages(prev => prev.map((p, i) => ({ ...p, selected: i === 0 })))}
                      >
                        仅选第一页
                      </Button>
                      <Button
                        size="small"
                        onClick={() => setDraftPages(prev => prev.map(p => ({ ...p, selected: true })))}
                      >
                        全选
                      </Button>
                    </Space>
                  )}
                </Space>

                {hasSource && (
                  <div className="dh-selected-preview">
                    <div className="dh-selected-preview__thumb dh-selected-preview__thumb--deck">
                      <img
                        src={deckThumbUrl}
                        alt={selectedSourceMeta?.title || videoTitle}
                        onError={event => {
                          event.currentTarget.onerror = null;
                          event.currentTarget.src = YUNZHI_ASSETS.coverDefaultDeck;
                        }}
                      />
                    </div>
                    <div className="dh-selected-preview__info">
                      <div className="dh-selected-preview__tags">
                        <Tag color={sourceMode === 'banana' ? 'purple' : 'blue'} style={{ margin: 0 }}>
                          {sourceMode === 'banana' ? '2K 视觉课件' : '矢量课件'}
                        </Tag>
                        <Tag style={{ margin: 0 }}>已选 {draftPages.filter(p => p.selected).length} / {draftPages.length} 页</Tag>
                      </div>
                      <strong>{selectedSourceMeta?.title || videoTitle}</strong>
                      <div className="dh-selected-preview__links">
                        {sourceMode === 'banana' ? (
                          <Button size="small" onClick={() => void openImageDeck(pickedProjectId, 'edit_url').catch(err => message.error(err.message))}>
                            返回课件编辑
                          </Button>
                        ) : (
                          <Button size="small" href={`/projects/${encodeURIComponent(pickedProjectId)}/edit`}>
                            返回课件编辑
                          </Button>
                        )}
                        {firstPreviewSlide?.slide_id && (
                          <Button size="small" icon={<EyeOutlined />} onClick={() => setEditingPage(firstPreviewSlide)}>
                            预览画面与指针
                          </Button>
                        )}
                      </div>
                    </div>
                  </div>
                )}
              </>
            )}

            {sourceLoading && <Spin tip="正在读取作品…"><div style={{ height: 60 }} /></Spin>}
            {sourceError && <Alert type="warning" showIcon title={sourceError} action={
              <Button size="small" onClick={() => void loadDraft(sourceMode, pickedProjectId, focusedJobId)}>重试</Button>
            } />}
            {focusedJobId && !sourceLoading && !sourceError && <Alert type="info" showIcon
              title="正在使用这条任务的选页与讲稿，再次生成会保留原视频。"
              action={hasSource ? <Button size="small" onClick={() => void loadDraft(sourceMode, pickedProjectId)}>载入当前课件</Button> : undefined} />}
            <Input aria-label="视频标题" maxLength={200} addonBefore="视频标题" value={videoTitle} onChange={e => setVideoTitle(e.target.value)} />

            {sourceMode !== 'custom' && !pickedProjectId && !focusedJobId &&
              <Alert showIcon type="info" title="先选择课件，或切换至自由口播来填写讲稿。" />}
            <div>
              <Space wrap style={{ justifyContent: 'space-between', width: '100%', marginBottom: 8 }}>
                <strong style={{ fontSize: 13 }}>
                  逐页讲解文案（已选 {draftPages.filter(p => p.selected).length}/{draftPages.length} 页）
                </strong>
                {sourceMode === 'custom' && (
                  <Button
                    size="small"
                    icon={<PlusOutlined />}
                    onClick={() =>
                      setDraftPages(prev => [
                        ...prev,
                        { key: `custom-${Date.now()}`, title: `片段 ${prev.length + 1}`, script: '', selected: true },
                      ])
                    }
                  >
                    新增片段
                  </Button>
                )}
              </Space>
              <div className="dh-slide-script-list">
                {draftPages.map((pg, idx) => (
                  <div key={pg.key} className="dh-slide-script-row">
                    <Space wrap style={{ justifyContent: 'space-between', width: '100%' }}>
                      <Checkbox
                        checked={pg.selected}
                        onChange={e =>
                          setDraftPages(prev =>
                            prev.map((item, i) => (i === idx ? { ...item, selected: e.target.checked } : item)),
                          )
                        }
                      >
                        <strong>
                          第 {(pg.slide_index ?? idx) + 1} 页 · {pg.title}
                        </strong>
                      </Checkbox>
                      {sourceMode !== 'custom' && pg.slide_id && (
                        <Button size="small" onClick={() => setEditingPage(pg)}>
                          查看画面 · {pg.waypoints == null ? '标注指针' : pg.waypoints.length ? `${pg.waypoints.length} 个标点` : '无指针'}
                        </Button>
                      )}
                      {sourceMode === 'custom' && draftPages.length > 1 && (
                        <Button
                          size="small"
                          type="text"
                          danger
                          icon={<DeleteOutlined />}
                          aria-label={`删除片段 ${idx + 1}`}
                          onClick={() => setDraftPages(prev => prev.filter((_, i) => i !== idx))}
                        />
                      )}
                    </Space>
                    <Input.TextArea
                      rows={2}
                      maxLength={4000}
                      value={pg.script}
                      onChange={e =>
                        setDraftPages(prev =>
                          prev.map((item, i) => (i === idx ? { ...item, script: e.target.value } : item)),
                        )
                      }
                      aria-label={`第 ${(pg.slide_index ?? idx) + 1} 页讲稿`}
                      placeholder="填写该页数字人要朗读的口播演讲稿…"
                    />
                  </div>
                ))}
              </div>
            </div>
          </Space>
        </Card>
        <Card
          className="dh-glass-card"
          title={
            <span className="dh-card-title-icon">
              <YunzhiIcon src={YUNZHI_ICONS.navAvatars} size={24} />
              <span>2. 讲师、音色与实时预览</span>
            </span>
          }
        >
          <Space orientation="vertical" size={14} style={{ width: '100%' }}>
            <Space wrap align="center" style={{ justifyContent: 'space-between', width: '100%' }}>
              <Segmented
                size="large"
                value={presenterMode}
                onChange={val => {
                  setPresenterMode(val as 'realtime_dh' | 'fast_2d');
                  if (val === 'realtime_dh' && isOnlineVoice(chosenVoiceId)) setChosenVoiceId(voices[0]?.id || '');
                }}
                options={[
                  { label: '真人讲师', value: 'realtime_dh' },
                  { label: '轻量 2D 讲师', value: 'fast_2d' },
                ]}
              />
              <Tag color={presenterMode === 'fast_2d' ? 'cyan' : 'purple'} style={{ margin: 0, borderRadius: 999, padding: '2px 10px' }}>
                {presenterMode === 'fast_2d' ? '极速 2D · 语音驱动口型' : '1080p 真人口播合成'}
              </Tag>
            </Space>

            {/* Presenter Selector + Live Visual Preview Card */}
            <div className="dh-visual-picker-block">
              <div className="dh-visual-picker-label">
                <span>{presenterMode === 'realtime_dh' ? '数字人形象' : '轻量 2D 讲师形象'}</span>
                <a href="/avatars" className="dh-jump-link">浏览全部形象库 <ArrowRightOutlined aria-hidden /></a>
              </div>

              {presenterMode === 'realtime_dh' ? (
                <>
                  <Select
                    size="large"
                    style={{ width: '100%' }}
                    aria-label="数字人形象"
                    value={chosenAvatarId || undefined}
                    placeholder="请选择数字人讲师形象…"
                    onChange={id => {
                      setChosenAvatarId(id);
                      const av = avatars.find(a => a.id === id);
                      if (av) {
                        setBackgroundMode(av.green_screen ? 'green' : 'original');
                        if (av.default_voice_id && voices.some(v => v.id === av.default_voice_id)) {
                          setChosenVoiceId(av.default_voice_id);
                        }
                      }
                    }}
                    options={avatars.map(a => ({
                      value: a.id,
                      label: `${a.name}${a.green_screen ? '（绿幕）' : ''}`,
                      avatar: a,
                    }))}
                    labelRender={item => {
                      const av = avatars.find(a => a.id === item.value);
                      return (
                        <span className="ac-select-val">
                          {av && (
                            <img
                              className="dh-select-mini-avatar"
                              src={`/api/digital-human/avatars/${encodeURIComponent(av.id)}/preview`}
                              alt=""
                            />
                          )}
                          <span>{item.label}</span>
                        </span>
                      );
                    }}
                    optionRender={opt => {
                      const av = opt.data.avatar as DHAvatarItem;
                      return (
                        <div className="ac-select-opt">
                          <img
                            className="dh-select-opt-avatar"
                            src={`/api/digital-human/avatars/${encodeURIComponent(av.id)}/preview`}
                            alt=""
                          />
                          <div className="ac-select-opt__copy">
                            <strong>{av.name}</strong>
                            <small>
                              {av.green_screen ? '绿幕透明抠像' : '原生实景'} · {av.media_type === 'video' ? '视频动态' : '高清照片'}
                            </small>
                          </div>
                        </div>
                      );
                    }}
                  />

                  {selectedAvatarObj && (
                    <div className="dh-selected-preview">
                      <button
                        type="button"
                        className="dh-selected-preview__thumb dh-selected-preview__thumb--portrait"
                        onClick={() => setAvatarModalOpen(true)}
                        aria-label={`放大预览 ${selectedAvatarObj.name}`}
                      >
                        <img
                          src={`/api/digital-human/avatars/${encodeURIComponent(selectedAvatarObj.id)}/preview`}
                          alt={selectedAvatarObj.name}
                        />
                        <span className="dh-selected-preview__zoom"><EyeOutlined /></span>
                      </button>
                      <div className="dh-selected-preview__info">
                        <div className="dh-selected-preview__tags">
                          <Tag color={selectedAvatarObj.green_screen ? 'green' : 'blue'} style={{ margin: 0 }}>
                            {selectedAvatarObj.green_screen ? '绿幕抠像' : '原景画面'}
                          </Tag>
                          <Tag style={{ margin: 0 }}>{selectedAvatarObj.media_type === 'video' ? '动态视频形象' : '照片驱动'}</Tag>
                        </div>
                        <strong>{selectedAvatarObj.name}</strong>
                        <div className="dh-selected-preview__links">
                          <Button size="small" icon={<EyeOutlined />} onClick={() => setAvatarModalOpen(true)}>大图试看</Button>
                          <Button size="small" href="/avatars">去形象库换人</Button>
                        </div>
                      </div>
                    </div>
                  )}
                </>
              ) : (
                <>
                  <Select
                    size="large"
                    style={{ width: '100%' }}
                    value={fast2dAvatar}
                    onChange={val => setFast2dAvatar(val as 'girl' | 'pro' | 'boy' | 'robot')}
                    options={FAST_2D_OPTIONS}
                    optionRender={opt => (
                      <div className="ac-select-opt">
                        <span className="dh-2d-pill-badge" style={{ background: opt.data.tone }}>
                          <YunzhiIcon src={opt.data.icon} size={22} />
                        </span>
                        <div className="ac-select-opt__copy">
                          <strong>{opt.data.label}</strong>
                          <small>{opt.data.desc}</small>
                        </div>
                      </div>
                    )}
                  />
                  <div className="dh-selected-preview">
                    <div className="dh-selected-preview__thumb dh-selected-preview__thumb--2d" style={{ background: selectedFast2dObj.tone }}>
                      <YunzhiIcon src={selectedFast2dObj.icon} size={46} />
                    </div>
                    <div className="dh-selected-preview__info">
                      <Tag color="cyan" style={{ width: 'fit-content', margin: 0 }}>极速 2D 讲师</Tag>
                      <strong>{selectedFast2dObj.label}</strong>
                      <span className="subtle" style={{ fontSize: 12.5 }}>{selectedFast2dObj.desc}</span>
                    </div>
                  </div>
                </>
              )}
            </div>

            {/* Voice Selector + Live Audition Preview Card */}
            <div className="dh-visual-picker-block">
              <div className="dh-visual-picker-label">
                <span>配音音色</span>
                <a href="/voices" className="dh-jump-link">前往音色工坊 <ArrowRightOutlined aria-hidden /></a>
              </div>
              <Select
                size="large"
                style={{ width: '100%' }}
                aria-label="音色"
                value={chosenVoiceId || undefined}
                onChange={setChosenVoiceId}
                placeholder="请选择讲解配音音色…"
                options={[
                  ...voices.map(v => ({
                    value: v.id,
                    label: v.name,
                    desc: v.tts_provider === MIMO_PROVIDER ? 'MiMo 云端拟真音色' : '本地高保真音色',
                    icon: v.tts_provider === MIMO_PROVIDER ? YUNZHI_ICONS.navVoices : YUNZHI_ICONS.modAudition,
                  })),
                  ...(presenterMode === 'fast_2d'
                    ? EDGE_OPTIONS.map(v => ({ ...v, icon: YUNZHI_ICONS.modAudition }))
                    : []),
                ]}
                labelRender={item => (
                  <span className="ac-select-val">
                    <YunzhiIcon src={YUNZHI_ICONS.modAudition} size={18} />
                    <span>{item.label}</span>
                  </span>
                )}
                optionRender={opt => (
                  <div className="ac-select-opt">
                    <YunzhiIcon src={opt.data.icon} size={24} />
                    <div className="ac-select-opt__copy">
                      <strong>{opt.data.label}</strong>
                      <small>{opt.data.desc}</small>
                    </div>
                  </div>
                )}
              />

              {(selectedVoiceObj || selectedEdgeObj) && (
                <div className="dh-selected-preview dh-selected-preview--compact">
                  <Space size={10} style={{ minWidth: 0, flex: 1 }}>
                    <YunzhiIcon src={YUNZHI_ICONS.navVoices} size={32} />
                    <div style={{ minWidth: 0 }}>
                      <strong style={{ display: 'block', fontSize: 14, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                        {selectedVoiceObj?.name || selectedEdgeObj?.label}
                      </strong>
                      <span className="subtle" style={{ fontSize: 12 }}>
                        {selectedEdgeObj ? '微软在线语音' : selectedVoiceObj?.tts_provider === MIMO_PROVIDER ? 'MiMo 音色引擎' : '工作区本地音色'} · 语速 {speechRate.toFixed(2)}x
                      </span>
                    </div>
                  </Space>
                  <Button
                    size="small"
                    icon={<SoundOutlined />}
                    loading={busyAction === 'voice-test'}
                    disabled={!chosenVoiceId || unavailableVoice}
                    onClick={() => void handleVoiceTestInGenerator()}
                  >
                    试听配音
                  </Button>
                </div>
              )}
              {voiceTestUrl && <audio src={voiceTestUrl} controls style={{ width: '100%', marginTop: 6 }} />}
            </div>

            {presenterMode === 'fast_2d' && <Space orientation="vertical" size={6}>
              {!isOnlineVoice(chosenVoiceId) && <Space wrap>
                <Checkbox checked={!!edgeFallback} onChange={event =>
                  setEdgeFallback(event.target.checked ? 'edge-xiaoxiao' : undefined)}>
                  工作区配音不可用时，改用微软在线音色
                </Checkbox>
                {edgeFallback && <Select options={EDGE_OPTIONS} value={edgeFallback}
                  style={{ minWidth: 220 }} onChange={setEdgeFallback} />}
              </Space>}
              {(isOnlineVoice(chosenVoiceId) || edgeFallback) && <Alert type="info" showIcon
                title="使用在线配音时，会将需要朗读的讲稿发送给微软语音服务。不会上传你的形象和录音。" />}
            </Space>}

            {/* Visual Screen & Pointer Fine-Tuning Box */}
            <div className="dh-tweak-panel">
              <div className="dh-tweak-panel__row">
                {presenterMode === 'realtime_dh' && (
                  <span className="dh-tweak-chip">
                    <span>人物背景</span>
                    <Select
                      size="small"
                      value={backgroundMode}
                      onChange={v => setBackgroundMode(v as 'original' | 'green')}
                      style={{ width: 124 }}
                      options={[
                        { label: '绿幕抠像', value: 'green' },
                        { label: '保留原背景', value: 'original' },
                      ]}
                    />
                  </span>
                )}
                <span className="dh-tweak-chip">
                  <span>语速</span>
                  <InputNumber
                    size="small"
                    min={0.7}
                    max={1.3}
                    step={0.05}
                    value={speechRate}
                    onChange={v => setSpeechRate(Number(v || 1.0))}
                    style={{ width: 74 }}
                  />
                </span>
                <Space size={6}>
                  <Switch size="small" checked={burnSubtitles} onChange={setBurnSubtitles} />
                  <span style={{ fontSize: 13.5, fontWeight: 600 }}>烧录中文字幕</span>
                </Space>
              </div>

              {sourceMode !== 'custom' && (
                <div className="dh-tweak-panel__row">
                  <Space size={6}>
                    <Switch size="small" checked={pointerEnabled} onChange={setPointerEnabled} />
                    <span style={{ fontSize: 13.5, fontWeight: 600 }}>智能手势讲解指针</span>
                  </Space>
                  {pointerEnabled && (
                    <>
                      <Select
                        size="small"
                        style={{ width: 172 }}
                        value={pointerShape}
                        onChange={v => setPointerShape(v as typeof pointerShape)}
                        options={POINTER_SHAPE_OPTIONS}
                        optionRender={opt => (
                          <span className="ac-select-val">
                            <span style={{ width: 18, textAlign: 'center' }}>{opt.data.glyph}</span>
                            <span>{opt.data.label}</span>
                          </span>
                        )}
                      />
                      <Select
                        size="small"
                        style={{ width: 140 }}
                        value={pointerColor}
                        onChange={v => setPointerColor(v as typeof pointerColor)}
                        options={POINTER_COLOR_OPTIONS}
                        optionRender={opt => (
                          <span className="ac-select-val">
                            <i className="dh-color-dot" style={{ background: opt.data.swatch }} />
                            <span>{opt.data.label}</span>
                          </span>
                        )}
                      />
                      <span className="dh-pointer-live-chip" title="当前指针样式预览">
                        <span style={{ color: pointerColor === 'auto' ? 'var(--ac-primary)' : pointerColor === '#ffffff' ? '#6366f1' : pointerColor }}>
                          {selectedPointerShape.glyph}
                        </span>
                        <small>{selectedPointerColor.label}</small>
                      </span>
                    </>
                  )}
                </div>
              )}
            </div>

            <div className="dh-submit-row">
              <Button
                size="large"
                type="primary"
                className="ac-btn-ai"
                style={{ width: '100%', height: 48, fontSize: 16 }}
                icon={<PlayCircleOutlined />}
                loading={busyAction === 'submit-job'}
                disabled={unavailableAvatar || unavailableVoice || (loading && !isOnlineVoice(chosenVoiceId)) || sourceLoading || !!sourceError || !draftPages.some(page => page.selected) || !chosenVoiceId || (presenterMode === 'realtime_dh' && !chosenAvatarId)}
                onClick={() => void handleSubmitVideoJob()}
              >
                {presenterMode === 'fast_2d' ? '生成 2D 讲解视频' : '生成数字人讲解视频'}
              </Button>
            </div>
          </Space>
        </Card>

      </div>

      <Modal
        open={avatarModalOpen && !!selectedAvatarObj}
        title={selectedAvatarObj ? `数字人试看 · ${selectedAvatarObj.name}` : ''}
        footer={selectedAvatarObj ? <Button type="primary" href="/avatars">前往数字人形象库</Button> : null}
        onCancel={() => setAvatarModalOpen(false)}
        destroyOnHidden
        width={520}
      >
        {selectedAvatarObj && (
          selectedAvatarObj.media_type === 'video' ? (
            <video
              src={`/api/digital-human/avatars/${encodeURIComponent(selectedAvatarObj.id)}/video`}
              controls
              autoPlay
              playsInline
              style={{ width: '100%', maxHeight: 440, borderRadius: 12, background: '#0f172a' }}
            />
          ) : (
            <img
              src={`/api/digital-human/avatars/${encodeURIComponent(selectedAvatarObj.id)}/preview`}
              alt={selectedAvatarObj.name}
              style={{ width: '100%', maxHeight: 440, objectFit: 'contain', borderRadius: 12 }}
            />
          )
        )}
      </Modal>
    </div>
  );
}
