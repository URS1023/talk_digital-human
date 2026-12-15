import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  Alert,
  App,
  Button,
  Card,
  Checkbox,
  Empty,
  Input,
  InputNumber,
  Modal,
  Popconfirm,
  Progress,
  Segmented,
  Select,
  Space,
  Spin,
  Switch,
  Tabs,
  Tag,
} from 'antd';
import {
  AudioOutlined,
  CloudUploadOutlined,
  DeleteOutlined,
  DownloadOutlined,
  EyeOutlined,
  PlayCircleOutlined,
  PlusOutlined,
  ReloadOutlined,
  SettingOutlined,
  ShareAltOutlined,
  SoundOutlined,
  StopOutlined,
  VideoCameraOutlined,
} from '@ant-design/icons';
import { request, type ApiData } from '../api';
import { PointerEditor, type Waypoint } from '../components/digital-human/PointerEditor';
import '../components/digital-human/digital-human.css';

interface DHModelItem {
  id: string;
  name: string;
  category: string;
  provider: string;
  enabled: boolean;
  is_default?: boolean;
  model_name?: string;
  has_api_key?: boolean;
}

interface DHModelsPayload {
  online: boolean;
  service_url: string;
  gpu?: string;
  version?: string;
  error?: string;
  models: DHModelItem[];
}

interface DHAvatarItem {
  owned?: boolean;
  id: string;
  name: string;
  gender: string;
  media_type: 'video' | 'image' | string;
  default_voice_id?: string;
  description?: string;
  green_screen: boolean;
}

interface DHVoiceItem {
  owned?: boolean;
  id: string;
  name: string;
  gender?: string;
  language?: string;
  duration_sec?: number;
  tts_provider: string;
}

interface PPTSourceProject {
  source_type: 'landppt' | 'banana';
  id: string;
  title: string;
  slide_count: number;
  updated_at: number;
}

type StudioTab = 'avatars' | 'voices' | 'custom' | 'video' | 'models';
type SourceMode = 'landppt' | 'banana' | 'custom';

interface DraftSlideScript {
  waypoints?: Waypoint[];
  key: string;
  slide_index?: number;
  slide_id?: string;
  title: string;
  script: string;
  selected: boolean;
}

interface DHJobPage {
  slide_id?: string;
  script?: string;
  waypoints?: Waypoint[];
  position: number;
  slide_index?: number;
  title: string;
  status: string;
  detail?: string | null;
  duration?: number | null;
  video_url?: string | null;
}

interface DHJobItem {
  id: string;
  source_type: SourceMode;
  source_project_id?: string | null;
  title: string;
  status: string;
  avatar_id: string;
  voice_id: string;
  options?: {
    source_version?: number;
    speech_rate?: number;
    background?: 'green' | 'original';
    subtitles?: boolean;
    presenter_mode?: 'realtime_dh' | 'fast_2d' | string;
    fast_2d_avatar?: string;
    edge_fallback?: string;
    pointer_enabled?: boolean;
    pointer_shape?: string;
    pointer_color?: string;
  };
  finished: number;
  total: number;
  output_filename?: string | null;
  video_url?: string | null;
  error?: string | null;
  cancel_requested: boolean;
  pages: DHJobPage[];
  created_at: number;
}

const FAST_2D_OPTIONS = [
  { value: 'girl', label: '小雅（知性女讲师 · 2D 头像）' },
  { value: 'pro', label: '小林（商务男主播 · 2D 头像）' },
  { value: 'boy', label: '小明（清爽科普 · 2D 头像）' },
  { value: 'robot', label: '小智（AI 助教 · 2D 头像）' },
];

const EDGE_OPTIONS = [
  { value: 'edge-xiaoxiao', label: '晓晓 · 中文女声（微软在线）' },
  { value: 'edge-yunxi', label: '云希 · 中文男声（微软在线）' },
  { value: 'edge-jenny', label: 'Jenny · 英语女声（微软在线）' },
];

const isOnlineVoice = (voiceId: string) => EDGE_OPTIONS.some(voice => voice.value === voiceId);

const POINTER_SHAPE_OPTIONS = [
  { value: 'hand', label: '大号指向手势（推荐）' },
  { value: 'arrow', label: '立体箭头' },
  { value: 'diamond', label: '菱形指示标' },
  { value: 'pin', label: '图钉定位' },
  { value: 'dot', label: '高亮点光斑' },
  { value: 'crosshair', label: '十字准星' },
];

const POINTER_COLOR_OPTIONS = [
  { value: 'auto', label: '智能背景反色' },
  { value: '#ffffff', label: '高对比纯白' },
  { value: '#111827', label: '深墨黑' },
  { value: '#f43f5e', label: '珊瑚高亮红' },
];

const MIMO_PROVIDER = 'xiaomi_mimo_tts';

const STATUS_LABELS: Record<string, { text: string; color: string }> = {
  queued: { text: '排队中', color: 'default' },
  running: { text: '生成中', color: 'processing' },
  submitting: { text: '提交中', color: 'processing' },
  rendering: { text: '口播渲染中', color: 'processing' },
  completed: { text: '已完成', color: 'success' },
  partial: { text: '部分完成', color: 'warning' },
  failed: { text: '失败', color: 'error' },
  cancelled: { text: '已取消', color: 'default' },
};

const LANG_LABEL: Record<string, string> = {
  Chinese: '中文',
  English: '英语',
  zh: '中文',
  en: '英语',
};

function jobActive(job: DHJobItem): boolean {
  return job.status === 'queued' || job.status === 'running';
}

export default function DigitalHumanPage({ data: _data }: { data?: ApiData }) {
  const { message } = App.useApp();
  const admin = _data?.user?.is_admin === true;

  const entry = useMemo(() => new URLSearchParams(window.location.search), []);
  const initialTab = entry.get('tab') as StudioTab;
  const [activeTab, setActiveTab] = useState<StudioTab>(
    ['video', 'voices', 'avatars', 'custom', ...(admin ? ['models'] : [])].includes(initialTab) ? initialTab : 'avatars',
  );
  const [focusedJobId, setFocusedJobId] = useState(entry.get('job') || '');
  const [sourceError, setSourceError] = useState('');
  const [version, setVersion] = useState<number>();
  const [editingPage, setEditingPage] = useState<DraftSlideScript>();
  const [sourceLoading, setSourceLoading] = useState(false);
  const sourceRequest = useRef<AbortController | null>(null);
  const [loading, setLoading] = useState(true);
  const [modelsInfo, setModelsInfo] = useState<DHModelsPayload | null>(null);
  const [avatars, setAvatars] = useState<DHAvatarItem[]>([]);
  const [voices, setVoices] = useState<DHVoiceItem[]>([]);
  const [sources, setSources] = useState<{ landppt: PPTSourceProject[]; banana: PPTSourceProject[] }>({
    landppt: [],
    banana: [],
  });
  const [jobs, setJobs] = useState<DHJobItem[]>([]);

  // Avatar multi-select deletion
  const [selectedAvatarIds, setSelectedAvatarIds] = useState<string[]>([]);

  // Modals: Preview (video/image/audio), Upload Avatar, Upload Voice, Configure Avatar, Configure MiMo
  const [previewModal, setPreviewModal] = useState<{
    open: boolean;
    title: string;
    kind: 'video' | 'image' | 'audio';
    src: string;
    loading?: boolean;
  }>({ open: false, title: '', kind: 'image', src: '' });
  const previewObjectUrlRef = useRef<string>('');

  const [uploadAvatarOpen, setUploadAvatarOpen] = useState(false);
  const [upAvName, setUpAvName] = useState('');
  const [upAvGender, setUpAvGender] = useState<'' | '男' | '女'>('');
  const [upAvVoice, setUpAvVoice] = useState('');
  const [upAvDesc, setUpAvDesc] = useState('');
  const [upAvGreen, setUpAvGreen] = useState(false);
  const [upAvAuth, setUpAvAuth] = useState(false);
  const [upAvFile, setUpAvFile] = useState<File | null>(null);

  const [uploadVoiceOpen, setUploadVoiceOpen] = useState(false);
  const [upVoName, setUpVoName] = useState('');
  const [upVoText, setUpVoText] = useState('');
  const [upVoAuth, setUpVoAuth] = useState(false);
  const [upVoFile, setUpVoFile] = useState<File | null>(null);

  const [configAvatarTarget, setConfigAvatarTarget] = useState<DHAvatarItem | null>(null);
  const [cfgName, setCfgName] = useState('');
  const [cfgGender, setCfgGender] = useState<'' | '男' | '女'>('');
  const [cfgVoice, setCfgVoice] = useState('');
  const [cfgDesc, setCfgDesc] = useState('');
  const [cfgGreen, setCfgGreen] = useState(false);

  const [mimoModalOpen, setMimoModalOpen] = useState(false);
  const [mimoEnabledDraft, setMimoEnabledDraft] = useState(true);

  const [busyAction, setBusyAction] = useState('');

  // Video Generation state
  const [sourceMode, setSourceMode] = useState<SourceMode>(
    entry.get('source') === 'banana' ? 'banana' : entry.get('source') === 'custom' ? 'custom' : 'landppt',
  );
  const [pickedProjectId, setPickedProjectId] = useState(entry.get('project') || '');
  const [videoTitle, setVideoTitle] = useState('数字人讲解视频');
  const [draftPages, setDraftPages] = useState<DraftSlideScript[]>(sourceMode === 'custom'
    ? [{ key: 'custom-1', title: '开场讲解', script: '', selected: true }] : []);
  const [chosenAvatarId, setChosenAvatarId] = useState('');
  const [chosenVoiceId, setChosenVoiceId] = useState('');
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
  const voiceTestUrlRef = useRef('');

  const revokePreviewUrl = () => {
    if (previewObjectUrlRef.current) {
      URL.revokeObjectURL(previewObjectUrlRef.current);
      previewObjectUrlRef.current = '';
    }
  };

  useEffect(() => {
    return () => {
      revokePreviewUrl();
      if (voiceTestUrlRef.current) URL.revokeObjectURL(voiceTestUrlRef.current);
    };
  }, []);

  const fetchJobs = useCallback(async () => {
    const { jobs: recent = [] } = await request('/api/digital-human/jobs');
    if (!focusedJobId) return recent;
    const first = recent.find((job: DHJobItem) => job.id === focusedJobId)
      || (await request(`/api/digital-human/jobs/${encodeURIComponent(focusedJobId)}`).catch(() => ({} as ApiData))).job;
    return first ? [first, ...recent.filter((job: DHJobItem) => job.id !== focusedJobId)] : recent;
  }, [focusedJobId]);

  const refreshId = useRef(0);
  const refreshAll = useCallback(async () => {
    const generation = ++refreshId.current;
    const current = () => generation === refreshId.current;
    setLoading(true);
    // A slow or unavailable presenter must not block local scripts, the picker or existing videos.
    const catalogue = request('/api/digital-human/sources').then(result => {
      if (current()) setSources({ landppt: result.landppt || [], banana: result.banana || [] });
    }).catch(() => { if (current()) message.error('课件列表加载失败，请刷新重试。'); });
    const history = fetchJobs().then(result => {
      if (current()) setJobs(result);
    }).catch(() => { if (current()) message.error('视频记录加载失败，请刷新重试。'); });
    try {
      const modelsRes = await request('/api/digital-human/models');
      if (!current()) return;
      setModelsInfo(modelsRes as DHModelsPayload);
      if (modelsRes.online) {
        const [avRes, voRes] = await Promise.all([
          request('/api/digital-human/avatars'),
          request('/api/digital-human/voices'),
        ]);
        if (!current()) return;
        const nextAvatars: DHAvatarItem[] = avRes.items || [];
        const nextVoices: DHVoiceItem[] = voRes.items || [];
        setAvatars(nextAvatars);
        setVoices(nextVoices);
        setSelectedAvatarIds(prev => prev.filter(id => nextAvatars.some(a => a.id === id)));

        setChosenAvatarId(prev => {
          if (prev && nextAvatars.some(a => a.id === prev)) return prev;
          const preferred = nextAvatars.find(a => a.green_screen) || nextAvatars[0];
          if (preferred) setBackgroundMode(preferred.green_screen ? 'green' : 'original');
          return preferred?.id || '';
        });
        setChosenVoiceId(prev => {
          if (isOnlineVoice(prev) || (prev && nextVoices.some(v => v.id === prev))) return prev;
          const preferred = nextVoices.find(v => v.tts_provider !== MIMO_PROVIDER) || nextVoices[0];
          return preferred?.id || '';
        });
      }
    } catch (err) {
      if (current()) {
        setModelsInfo({ online: false, service_url: '', models: [] });
        message.error((err as Error).message || '加载数字人服务失败');
      }
    } finally {
      await Promise.all([catalogue, history]);
      if (current()) setLoading(false);
    }
  }, [message, fetchJobs]);

  useEffect(() => {
    void refreshAll();
    return () => { ++refreshId.current; };
  }, [refreshAll]);

  // Auto-poll active digital human jobs
  const hasRunningJobs = useMemo(() => jobs.some(jobActive), [jobs]);
  useEffect(() => {
    if (!hasRunningJobs) return;
    let stopped = false;
    const timer = window.setInterval(async () => {
      try {
        const recent = await fetchJobs();
        if (!stopped) setJobs(recent);
      } catch {
        /* ignore transient polling error */
      }
    }, 2400);
    return () => {
      stopped = true;
      window.clearInterval(timer);
    };
  }, [hasRunningJobs, fetchJobs]);

  useEffect(() => {
    const url = new URL(window.location.href);
    url.searchParams.set('tab', activeTab);
    for (const [key, value] of [['source', sourceMode], ['project', pickedProjectId], ['job', focusedJobId]]) {
      if (value && (activeTab === 'video' || pickedProjectId || focusedJobId)) url.searchParams.set(key, value);
      else url.searchParams.delete(key);
    }
    window.history.replaceState(window.history.state, '', url);
    window.dispatchEvent(new Event('digital-human-tab'));
  }, [activeTab, sourceMode, pickedProjectId, focusedJobId]);

  const loadDraft = useCallback(async (mode: SourceMode, projectId: string, jobId = '') => {
    sourceRequest.current?.abort();
    const controller = new AbortController();
    sourceRequest.current = controller;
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
        setSourceMode(job.source_type);
        setPickedProjectId(job.source_project_id || '');
        setVideoTitle(job.title);
        setDraftPages(job.pages.map(page => ({
          key: `${job.id}-${page.position}`, slide_id: page.slide_id, slide_index: page.slide_index,
          title: page.title, script: page.script || '', waypoints: page.waypoints, selected: true,
        })));
        const options = job.options || {};
        setVersion(options.source_version);
        setPresenterMode(options.presenter_mode === 'fast_2d' ? 'fast_2d' : 'realtime_dh');
        if (options.fast_2d_avatar) setFast2dAvatar(options.fast_2d_avatar as typeof fast2dAvatar);
        if (job.avatar_id && options.presenter_mode !== 'fast_2d') setChosenAvatarId(job.avatar_id);
        setChosenVoiceId(job.voice_id);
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
  }, []);

  useEffect(() => {
    const mode = entry.get('source');
    const projectId = entry.get('project') || '';
    const jobId = entry.get('job') || '';
    if (projectId || jobId) void loadDraft(mode === 'banana' ? 'banana' : 'landppt', projectId, jobId);
    return () => sourceRequest.current?.abort();
  }, [entry, loadDraft]);

  const useAvatar = (avatar: DHAvatarItem) => {
    setChosenAvatarId(avatar.id);
    setPresenterMode('realtime_dh');
    if (isOnlineVoice(chosenVoiceId)) setChosenVoiceId(voices[0]?.id || '');
    setBackgroundMode(avatar.green_screen ? 'green' : 'original');
    if (avatar.default_voice_id && voices.some(voice => voice.id === avatar.default_voice_id)) {
      setChosenVoiceId(avatar.default_voice_id);
    }
    setActiveTab('video');
  };

  const useVoice = (voice: DHVoiceItem) => {
    setChosenVoiceId(voice.id);
    setActiveTab('video');
  };

  // ------------------------------------------------------------------
  // Popup Preview Handlers (Video / Image / Audio)
  // ------------------------------------------------------------------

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
    if (voice.tts_provider === MIMO_PROVIDER) {
      setPreviewModal({ open: true, title: `试听 · ${voice.name}`, kind: 'audio', src: '', loading: true });
      try {
        const resp = await fetch('/api/digital-human/voice-preview', {
          method: 'POST',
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
        const blobUrl = URL.createObjectURL(await resp.blob());
        previewObjectUrlRef.current = blobUrl;
        setPreviewModal({ open: true, title: `试听 · ${voice.name}`, kind: 'audio', src: blobUrl, loading: false });
      } catch (err) {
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

  // ------------------------------------------------------------------
  // CRUD Actions
  // ------------------------------------------------------------------

  const handleUploadAvatar = async () => {
    if (!upAvName.trim() || !upAvFile) {
      message.warning('请填写形象名称并选择照片或视频文件');
      return;
    }
    if (!upAvAuth) {
      message.warning('请勾选素材授权确认');
      return;
    }
    setBusyAction('upload-avatar');
    try {
      const fd = new FormData();
      fd.append('name', upAvName.trim());
      fd.append('gender', upAvGender);
      fd.append('default_voice_id', upAvVoice);
      fd.append('description', upAvDesc.trim());
      fd.append('green_screen', String(upAvGreen));
      fd.append('authorized', 'true');
      fd.append('file', upAvFile);
      const resp = await fetch('/api/digital-human/avatars/upload', {
        method: 'POST',
        credentials: 'same-origin',
        body: fd,
      });
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok || data.success === false) throw new Error(data.detail || '上传失败');
      message.success('数字人形象已上传');
      setUploadAvatarOpen(false);
      setUpAvName('');
      setUpAvGender('');
      setUpAvVoice('');
      setUpAvDesc('');
      setUpAvGreen(false);
      setUpAvAuth(false);
      setUpAvFile(null);
      await refreshAll();
    } catch (err) {
      message.error((err as Error).message || '上传形象失败');
    } finally {
      setBusyAction('');
    }
  };

  const handleUploadVoice = async () => {
    if (!upVoName.trim() || !upVoText.trim() || !upVoFile) {
      message.warning('请填写音色名称、录音原文并选择音频文件');
      return;
    }
    if (!upVoAuth) {
      message.warning('请勾选声音授权确认');
      return;
    }
    setBusyAction('upload-voice');
    try {
      const fd = new FormData();
      fd.append('name', upVoName.trim());
      fd.append('ref_text', upVoText.trim());
      fd.append('authorized', 'true');
      fd.append('file', upVoFile);
      const resp = await fetch('/api/digital-human/voices/upload', {
        method: 'POST',
        credentials: 'same-origin',
        body: fd,
      });
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok || data.success === false) throw new Error(data.detail || '上传失败');
      message.success('自定义音色已添加');
      setUploadVoiceOpen(false);
      setUpVoName('');
      setUpVoText('');
      setUpVoAuth(false);
      setUpVoFile(null);
      await refreshAll();
    } catch (err) {
      message.error((err as Error).message || '添加音色失败');
    } finally {
      setBusyAction('');
    }
  };

  const openConfigureAvatar = (avatar: DHAvatarItem) => {
    setConfigAvatarTarget(avatar);
    setCfgName(avatar.name);
    setCfgGender((avatar.gender as '' | '男' | '女') || '');
    setCfgVoice(avatar.default_voice_id || '');
    setCfgDesc(avatar.description || '');
    setCfgGreen(Boolean(avatar.green_screen));
  };

  const handleSaveAvatarConfig = async () => {
    if (!configAvatarTarget || !cfgName.trim()) return;
    setBusyAction('save-avatar');
    try {
      await request(`/api/digital-human/avatars/${encodeURIComponent(configAvatarTarget.id)}`, 'PATCH', {
        name: cfgName.trim(),
        gender: cfgGender,
        default_voice_id: cfgVoice,
        description: cfgDesc.trim(),
        green_screen: cfgGreen,
      });
      message.success('形象配置已保存');
      setConfigAvatarTarget(null);
      await refreshAll();
    } catch (err) {
      message.error((err as Error).message || '保存失败');
    } finally {
      setBusyAction('');
    }
  };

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

  const handleVoiceTestInGenerator = async () => {
    if (!chosenVoiceId) return;
    const sample =
      draftPages.find(p => p.selected && p.script.trim())?.script.trim().slice(0, 160) ||
      '你好，欢迎试听这段数字人课件讲解。';
    setBusyAction('voice-test');
    try {
      const resp = await fetch('/api/digital-human/voice-preview', {
        method: 'POST',
        credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ voice_id: chosenVoiceId, text: sample, speech_rate: speechRate }),
      });
      if (!resp.ok) {
        const err = await resp.json().catch(() => ({}));
        throw new Error(err.detail || '试听生成失败');
      }
      if (voiceTestUrlRef.current) URL.revokeObjectURL(voiceTestUrlRef.current);
      const url = URL.createObjectURL(await resp.blob());
      voiceTestUrlRef.current = url;
      setVoiceTestUrl(url);
    } catch (err) {
      message.error((err as Error).message || '配音试听失败');
    } finally {
      setBusyAction('');
    }
  };

  const handleSubmitVideoJob = async () => {
    if (!chosenVoiceId || (presenterMode === 'realtime_dh' && !chosenAvatarId)) {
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
      setJobs(prev => [res.job, ...prev]);
      setFocusedJobId(res.job.id);
      message.success(presenterMode === 'fast_2d' ? '轻量 2D 讲解视频任务已提交' : '数字人讲解视频任务已提交');
    } catch (err) {
      message.error((err as Error).message || '提交任务失败');
    } finally {
      setBusyAction('');
    }
  };

  const handleJobAction = async (jobId: string, action: 'retry' | 'cancel' | 'delete') => {
    try {
      if (action === 'delete') {
        await request(`/api/digital-human/jobs/${encodeURIComponent(jobId)}`, 'DELETE');
        setJobs(prev => prev.filter(j => j.id !== jobId));
        if (focusedJobId === jobId) setFocusedJobId('');
        message.success('任务已删除');
      } else {
        const res = await request(`/api/digital-human/jobs/${encodeURIComponent(jobId)}/${action}`, 'POST', {});
        setJobs(prev => prev.map(j => (j.id === jobId ? res.job : j)));
        message.info(action === 'retry' ? '已重试未完成页（已完成片段自动复用）' : '已请求取消任务');
      }
    } catch (err) {
      message.error((err as Error).message || '操作失败');
    }
  };

  // ------------------------------------------------------------------
  // Derived data & renders
  // ------------------------------------------------------------------

  const sourceChoices = useMemo(() => [...sources.landppt, ...sources.banana]
    .sort((a, b) => b.updated_at - a.updated_at)
    .map(item => ({
      value: `${item.source_type}/${item.id}`, label: `${item.title}（${item.slide_count} 页）`,
      mode: item.source_type, id: item.id,
    })), [sources]);
  const selectedSource = pickedProjectId ? `${sourceMode}/${pickedProjectId}` : undefined;
  const customAvatars = avatars.filter(avatar => avatar.owned);
  const customVoices = voices.filter(voice => voice.owned);
  const editorUrl = pickedProjectId && sourceMode !== 'custom'
    ? (sourceMode === 'banana' ? `/banana-slides?project=${encodeURIComponent(pickedProjectId)}`
      : `/projects/${encodeURIComponent(pickedProjectId)}/edit?workspace=studio`) : '';
  const mimoModel = modelsInfo?.models.find(m => m.provider === MIMO_PROVIDER);
  const allAvatarsSelected = avatars.length > 0 && selectedAvatarIds.length === avatars.length;
  const someAvatarsSelected = selectedAvatarIds.length > 0 && selectedAvatarIds.length < avatars.length;

  return (
    <div className="dh-studio">
      <div className="dh-header">
        <div className="dh-title-row">
          <span className="dh-icon-badge" aria-hidden>
            <VideoCameraOutlined />
          </span>
          <div>
            <h1>{activeTab === 'video' ? '视频制片' : '数字人专区'}</h1>
            <p className="dh-sub">
              {activeTab === 'video' ? '按页校对讲稿与指针，选择讲师后生成讲解视频。' : '选择讲师与声音，或定制自己的形象和音色。'}
            </p>
          </div>
        </div>
        <Space wrap size={8}>
          {admin && activeTab === 'models' && modelsInfo && (
            <>
              <Tag color={modelsInfo.online ? 'success' : 'error'}>
                数字人服务：{modelsInfo.online ? `在线 (${modelsInfo.service_url})` : '离线'}
              </Tag>
              {modelsInfo.gpu && <Tag color="processing">{modelsInfo.gpu}</Tag>}
            </>
          )}
          <Button size="small" icon={<ReloadOutlined />} loading={loading} onClick={() => void refreshAll()}>
            刷新状态
          </Button>
        </Space>
      </div>

      {modelsInfo && !modelsInfo.online && (
        <Alert
          type="error"
          showIcon
          title="真人讲解服务暂时不可用"
          description={admin && activeTab === 'models' ? modelsInfo.error : '可以先编辑讲稿，也可选轻量 2D 讲师和微软在线音色继续制片。'}
          action={activeTab === 'video' && presenterMode !== 'fast_2d' ? (
            <Button onClick={() => { setPresenterMode('fast_2d'); setChosenVoiceId(''); }}>切换到 2D</Button>
          ) : undefined}
        />
      )}

      <Tabs
        activeKey={activeTab}
        onChange={k => setActiveTab(k as StudioTab)}
        items={[
          ...(admin ? [{
            key: 'models',
            label: '模型中心',
            children: (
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
                {!loading && !(modelsInfo?.models || []).length && (
                  <Empty description="暂无可用模型，请检查数字人服务连接" />
                )}
              </div>
            ),
          }] : []),
          {
            key: 'avatars',
            label: `数字人形象库 (${avatars.length})`,
            children: (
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
                ) : avatars.length === 0 ? (
                  <Empty description="暂无数字人形象，点击右上角「上传数字人形象」添加" />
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
                              {avatar.description || '点击预览查看素材或进入配置'}
                            </div>
                            <Space size={6} wrap>
                              <Button size="small" type="primary" onClick={() => useAvatar(avatar)}>用于制片</Button>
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
            ),
          },
          {
            key: 'voices',
            label: `音色工坊 (${voices.length})`,
            children: (
              <div>
                <div className="dh-library-toolbar">
                  <span style={{ fontSize: 13, color: 'var(--lp-secondary)' }}>
                    试听喜欢的声音，或上传自己的录音定制音色。
                  </span>
                  <Button type="primary" icon={<AudioOutlined />} onClick={() => setUploadVoiceOpen(true)}>
                    添加自定义音色
                  </Button>
                </div>
                {loading ? (
                  <div style={{ textAlign: 'center', padding: 48 }}>
                    <Spin />
                  </div>
                ) : voices.length === 0 ? (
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
                            <Button size="small" type="primary" onClick={() => useVoice(voice)}>用于制片</Button>
                            <Button size="small" icon={<SoundOutlined />} onClick={() => void openVoiceAudition(voice)}>
                              试听
                            </Button>
                          </Space>
                        </Card>
                      );
                    })}
                  </div>
                )}
              </div>
            ),
          },
          {
            key: 'custom',
            label: '我的定制',
            children: (
              <div className="dh-custom-grid">
                <Card title="我的形象" extra={<Button onClick={() => setUploadAvatarOpen(true)}>上传形象</Button>}>
                  {!customAvatars.length && <Empty description="还没有定制形象，可上传已获授权的照片或视频。" />}
                  {customAvatars.map(avatar => (
                    <div className="dh-custom-row" key={avatar.id}>
                      <img alt="" src={`/api/digital-human/avatars/${encodeURIComponent(avatar.id)}/preview`} />
                      <strong>{avatar.name}</strong>
                      <Space wrap>
                        <Button size="small" onClick={() => openAvatarPreview(avatar)}>预览</Button>
                        <Button size="small" onClick={() => openConfigureAvatar(avatar)}>设置</Button>
                        <Button size="small" type="primary" onClick={() => useAvatar(avatar)}>用于制片</Button>
                      </Space>
                    </div>
                  ))}
                </Card>
                <Card title="我的音色" extra={<Button onClick={() => setUploadVoiceOpen(true)}>定制声音</Button>}>
                  {!customVoices.length && <Empty description="上传本人或已获授权的录音，制作个人音色。" />}
                  {customVoices.map(voice => (
                    <div className="dh-custom-row" key={voice.id}>
                      <AudioOutlined /><strong>{voice.name}</strong>
                      <Space wrap>
                        <Button size="small" onClick={() => void openVoiceAudition(voice)}>试听</Button>
                        <Button size="small" type="primary" onClick={() => useVoice(voice)}>用于制片</Button>
                      </Space>
                    </div>
                  ))}
                </Card>
              </div>
            ),
          },
          {
            key: 'video',
            label: '视频制片',
            children: (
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
                {/* Left: Source + Script + Generation Settings */}
                <Card
                  title="讲解来源与生成设置"
                  extra={
                    <Segmented
                      size="small"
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
                      <Space wrap style={{ width: '100%' }}>
                        <Select
                          style={{ width: 'min(300px, 66vw)' }}
                          placeholder="搜索或选择已有课件…"
                          value={selectedSource}
                          labelRender={({ label }) => label || (sourceLoading ? '正在读取课件…' : videoTitle)}
                          showSearch={{ optionFilterProp: 'label' }}
                          loading={sourceLoading}
                          onChange={key => {
                            const item = sourceChoices.find(source => source.value === key);
                            if (item) void loadDraft(item.mode, item.id);
                          }}
                          options={sourceChoices}
                        />
                        {editorUrl && <Button href={editorUrl}>返回课件编辑</Button>}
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
                    )}

                    {sourceLoading && <Spin tip="正在读取作品…"><div style={{ height: 60 }} /></Spin>}
                    {sourceError && <Alert type="warning" showIcon title={sourceError} action={
                      <Button size="small" onClick={() => void loadDraft(sourceMode, pickedProjectId, focusedJobId)}>重试</Button>
                    } />}
                    {focusedJobId && !sourceLoading && !sourceError && <Alert type="info" showIcon
                      title="正在使用这条任务的选页与讲稿，再次生成会保留原视频。"
                      action={editorUrl ? <Button size="small" onClick={() => void loadDraft(sourceMode, pickedProjectId)}>载入当前课件</Button> : undefined} />}
                    <Input addonBefore="视频标题" value={videoTitle} onChange={e => setVideoTitle(e.target.value)} />

                    <div>
                      <Space style={{ justifyContent: 'space-between', width: '100%', marginBottom: 8 }}>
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
                            <Space style={{ justifyContent: 'space-between', width: '100%' }}>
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
                              placeholder="填写该页数字人要朗读的口播演讲稿…"
                            />
                          </div>
                        ))}
                      </div>
                    </div>

                    <Card size="small" title="讲师与讲解设置">
                      <Space orientation="vertical" size={12} style={{ width: '100%' }}>
                        <Space wrap align="center" style={{ justifyContent: 'space-between', width: '100%' }}>
                          <Segmented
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
                          <Tag color={presenterMode === 'fast_2d' ? 'cyan' : 'purple'}>
                            {presenterMode === 'fast_2d' ? '跟随语音自动匹配口型' : '1080p 真人口播合成'}
                          </Tag>
                        </Space>

                        <Space wrap size={12} style={{ width: '100%' }}>
                          {presenterMode === 'realtime_dh' ? (
                            <div style={{ minWidth: 210, flex: 1 }}>
                              <div style={{ fontSize: 12, marginBottom: 4 }}>数字人形象</div>
                              <Select
                                style={{ width: '100%' }}
                                value={chosenAvatarId || undefined}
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
                                }))}
                              />
                            </div>
                          ) : (
                            <div style={{ minWidth: 210, flex: 1 }}>
                              <div style={{ fontSize: 12, marginBottom: 4 }}>轻量 2D 讲师形象</div>
                              <Select
                                style={{ width: '100%' }}
                                value={fast2dAvatar}
                                onChange={val => setFast2dAvatar(val as 'girl' | 'pro' | 'boy' | 'robot')}
                                options={FAST_2D_OPTIONS}
                              />
                            </div>
                          )}
                          <div style={{ minWidth: 230, flex: 1 }}>
                            <div style={{ fontSize: 12, marginBottom: 4 }}>音色</div>
                            <Select
                              style={{ width: '100%' }}
                              value={chosenVoiceId || undefined}
                              onChange={setChosenVoiceId}
                              placeholder="选择配音"
                              options={[
                                ...voices.map(v => ({ value: v.id, label: v.name })),
                                ...(presenterMode === 'fast_2d' ? EDGE_OPTIONS : []),
                              ]}
                            />
                          </div>
                        </Space>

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

                        <Space wrap size={16}>
                          {presenterMode === 'realtime_dh' && (
                            <span>
                              人物背景：
                              <Select
                                size="small"
                                value={backgroundMode}
                                onChange={v => setBackgroundMode(v as 'original' | 'green')}
                                style={{ width: 120 }}
                                options={[
                                  { label: '绿幕抠像', value: 'green' },
                                  { label: '保留素材背景', value: 'original' },
                                ]}
                              />
                            </span>
                          )}
                          <span>
                            语速：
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
                            <span style={{ fontSize: 13 }}>烧录中文字幕</span>
                          </Space>
                        </Space>

                        {sourceMode !== 'custom' && <Space wrap size={12} align="center">
                          <Space size={6}>
                            <Switch size="small" checked={pointerEnabled} onChange={setPointerEnabled} />
                            <span style={{ fontSize: 13, fontWeight: 500 }}>智能手势讲解指针</span>
                          </Space>
                          {pointerEnabled && (
                            <>
                              <Select
                                size="small"
                                style={{ width: 158 }}
                                value={pointerShape}
                                onChange={v => setPointerShape(v as typeof pointerShape)}
                                options={POINTER_SHAPE_OPTIONS}
                              />
                              <Select
                                size="small"
                                style={{ width: 132 }}
                                value={pointerColor}
                                onChange={v => setPointerColor(v as typeof pointerColor)}
                                options={POINTER_COLOR_OPTIONS}
                              />
                            </>
                          )}
                        </Space>}

                        <Space wrap>
                          <Button
                            icon={<SoundOutlined />}
                            loading={busyAction === 'voice-test'}
                            disabled={!chosenVoiceId}
                            onClick={() => void handleVoiceTestInGenerator()}
                          >
                            试听配音
                          </Button>
                          <Button
                            type="primary"
                            icon={<PlayCircleOutlined />}
                            loading={busyAction === 'submit-job'}
                            disabled={sourceLoading || !!sourceError || !draftPages.some(page => page.selected) || !chosenVoiceId || (presenterMode === 'realtime_dh' && !chosenAvatarId)}
                            onClick={() => void handleSubmitVideoJob()}
                          >
                            {presenterMode === 'fast_2d' ? '生成 2D 讲解视频' : '生成数字人讲解视频'}
                          </Button>
                        </Space>

                        {voiceTestUrl && <audio src={voiceTestUrl} controls style={{ width: '100%' }} />}
                      </Space>
                    </Card>
                  </Space>
                </Card>

                {/* Right: Jobs & Output Playback */}
                <Card
                  title="最近的视频任务"
                  extra={
                    <Button size="small" icon={<ReloadOutlined />} onClick={() => void refreshAll()}>
                      刷新
                    </Button>
                  }
                >
                  {jobs.length === 0 ? (
                    <Empty description="提交数字人讲解任务后，实时进度与 1080p 成片将显示在这里" />
                  ) : (
                    <div className="dh-job-list">
                      {jobs.map(job => {
                        const st = STATUS_LABELS[job.status] || { text: job.status, color: 'default' };
                        const pct = job.total > 0 ? Math.round((job.finished / job.total) * 100) : 0;
                        return (
                          <Card
                            key={job.id}
                            className={focusedJobId === job.id ? 'dh-current-job' : undefined}
                            size="small"
                            title={
                              <Space size={6} wrap>
                                <span>{job.title}</span>
                                <Tag color={job.options?.presenter_mode === 'fast_2d' ? 'cyan' : 'purple'} style={{ margin: 0 }}>
                                  {job.options?.presenter_mode === 'fast_2d' ? '轻量 2D' : '真人演播室'}
                                </Tag>
                                {job.options?.pointer_enabled && (
                                  <Tag color="geekblue" style={{ margin: 0 }}>
                                    智能指针
                                  </Tag>
                                )}
                              </Space>
                            }
                            extra={<Tag color={st.color}>{st.text}</Tag>}
                          >
                            <Progress percent={pct} status={job.status === 'failed' ? 'exception' : jobActive(job) ? 'active' : undefined} />
                            <div style={{ fontSize: 12, color: 'var(--lp-secondary)', marginBottom: 6 }}>
                              已完成 {job.finished} / {job.total} 页 · {new Date(job.created_at * 1000).toLocaleString('zh-CN')}
                            </div>
                            {job.error && <Alert type="error" title={job.error} style={{ marginBottom: 8 }} />}

                            <div className="dh-job-pages">
                              {job.pages.map(pg => {
                                const pst = STATUS_LABELS[pg.status] || { text: pg.status, color: 'default' };
                                return (
                                  <div key={pg.position} className="dh-job-page-row">
                                    <span>
                                      第 {pg.position} 页 · {pg.title}
                                      {pg.duration ? ` (${pg.duration}s)` : ''}
                                      {pg.detail ? ` · ${pg.detail}` : ''}
                                    </span>
                                    <Space size={6}>
                                      <Tag color={pst.color} style={{ margin: 0 }}>
                                        {pst.text}
                                      </Tag>
                                      {pg.video_url && (
                                        <Button
                                          size="small"
                                          type="link"
                                          style={{ padding: 0 }}
                                          onClick={() => openVideoPlayerModal(`${job.title} · 第 ${pg.position} 页`, pg.video_url!)}
                                        >
                                          播放
                                        </Button>
                                      )}
                                    </Space>
                                  </div>
                                );
                              })}
                            </div>

                            <Space wrap size={8} style={{ marginTop: 10 }}>
                              <Button size="small" onClick={() => void loadDraft(job.source_type, job.source_project_id || '', job.id)}>
                                复用选页与讲稿
                              </Button>
                              {job.video_url && (
                                <>
                                  <Button
                                    size="small"
                                    type="primary"
                                    icon={<PlayCircleOutlined />}
                                    onClick={() => openVideoPlayerModal(job.title, job.video_url!)}
                                  >
                                    播放成片
                                  </Button>
                                  <Button size="small" icon={<DownloadOutlined />} href={`${job.video_url}?download=true`}>
                                    下载 MP4
                                  </Button>
                                  <Button
                                    size="small"
                                    icon={<ShareAltOutlined />}
                                    href={`/distribution?kind=video&id=${encodeURIComponent(job.id)}`}
                                  >
                                    分享与水印
                                  </Button>
                                </>
                              )}
                              {(job.status === 'failed' || job.status === 'partial' || job.status === 'cancelled') && (
                                <Button size="small" icon={<ReloadOutlined />} onClick={() => void handleJobAction(job.id, 'retry')}>
                                  继续未完成页
                                </Button>
                              )}
                              {jobActive(job) && !job.cancel_requested && (
                                <Button size="small" danger icon={<StopOutlined />} onClick={() => void handleJobAction(job.id, 'cancel')}>
                                  取消任务
                                </Button>
                              )}
                              {!jobActive(job) && (
                                <Popconfirm title="删除该视频任务及成片？" onConfirm={() => void handleJobAction(job.id, 'delete')}>
                                  <Button size="small" type="text" danger icon={<DeleteOutlined />} />
                                </Popconfirm>
                              )}
                            </Space>
                          </Card>
                        );
                      })}
                    </div>
                  )}
                </Card>
              </div>
            ),
          },
        ]}
      />

      {/* Popup Preview Modal (Video / Photo / Audio) */}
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

      {/* Upload Digital Human Avatar Modal (Top-Right trigger) */}
      <Modal
        open={uploadAvatarOpen}
        title="上传数字人形象"
        okText="上传形象"
        cancelText="取消"
        confirmLoading={busyAction === 'upload-avatar'}
        onCancel={() => setUploadAvatarOpen(false)}
        onOk={() => void handleUploadAvatar()}
      >
        <Space orientation="vertical" size={12} style={{ width: '100%' }}>
          <Input placeholder="形象名称（必填）" maxLength={80} value={upAvName} onChange={e => setUpAvName(e.target.value)} />
          <Space style={{ width: '100%' }}>
            <Select
              style={{ width: 120 }}
              value={upAvGender}
              onChange={v => setUpAvGender(v as '' | '男' | '女')}
              options={[
                { label: '性别未指定', value: '' },
                { label: '男', value: '男' },
                { label: '女', value: '女' },
              ]}
            />
            <Select
              style={{ minWidth: 260, flex: 1 }}
              value={upAvVoice}
              onChange={setUpAvVoice}
              options={[
                { label: '默认音色：跟随项目设置', value: '' },
                ...voices.map(v => ({ label: v.name, value: v.id })),
              ]}
            />
          </Space>
          <Input.TextArea
            rows={2}
            maxLength={240}
            placeholder="形象说明（可选）"
            value={upAvDesc}
            onChange={e => setUpAvDesc(e.target.value)}
          />
          <Checkbox checked={upAvGreen} onChange={e => setUpAvGreen(e.target.checked)}>
            默认使用绿幕抠像
          </Checkbox>
          <div>
            <div style={{ fontSize: 12, marginBottom: 4 }}>选择照片或视频（.png/.jpg/.webp/.mp4/.mov，≤ 20 MiB）</div>
            <input
              type="file"
              accept=".png,.jpg,.jpeg,.webp,.mp4,.mov"
              onChange={e => setUpAvFile(e.target.files?.[0] || null)}
            />
          </div>
          <Checkbox checked={upAvAuth} onChange={e => setUpAvAuth(e.target.checked)}>
            我确认拥有该数字人形象的使用授权
          </Checkbox>
        </Space>
      </Modal>

      {/* Configure Avatar Modal */}
      <Modal
        open={Boolean(configAvatarTarget)}
        title="配置数字人形象"
        okText="保存配置"
        cancelText="取消"
        confirmLoading={busyAction === 'save-avatar'}
        onCancel={() => setConfigAvatarTarget(null)}
        onOk={() => void handleSaveAvatarConfig()}
      >
        <Space orientation="vertical" size={12} style={{ width: '100%' }}>
          <Input addonBefore="形象名称" maxLength={80} value={cfgName} onChange={e => setCfgName(e.target.value)} />
          <Space style={{ width: '100%' }}>
            <Select
              style={{ width: 120 }}
              value={cfgGender}
              onChange={v => setCfgGender(v as '' | '男' | '女')}
              options={[
                { label: '未指定', value: '' },
                { label: '男', value: '男' },
                { label: '女', value: '女' },
              ]}
            />
            <Select
              style={{ minWidth: 260, flex: 1 }}
              value={cfgVoice}
              onChange={setCfgVoice}
              options={[
                { label: '默认音色：跟随项目设置', value: '' },
                ...voices.map(v => ({ label: v.name, value: v.id })),
              ]}
            />
          </Space>
          <Input.TextArea
            rows={2}
            maxLength={240}
            placeholder="形象说明"
            value={cfgDesc}
            onChange={e => setCfgDesc(e.target.value)}
          />
          <Checkbox checked={cfgGreen} onChange={e => setCfgGreen(e.target.checked)}>
            默认使用绿幕抠像
          </Checkbox>
        </Space>
      </Modal>

      {/* Upload Custom Voice Modal */}
      <Modal
        open={uploadVoiceOpen}
        title="添加自定义音色"
        okText="添加音色"
        cancelText="取消"
        confirmLoading={busyAction === 'upload-voice'}
        onCancel={() => setUploadVoiceOpen(false)}
        onOk={() => void handleUploadVoice()}
      >
        <Space orientation="vertical" size={12} style={{ width: '100%' }}>
          <Input placeholder="音色名称（必填）" maxLength={80} value={upVoName} onChange={e => setUpVoName(e.target.value)} />
          <Input.TextArea
            rows={3}
            maxLength={1000}
            placeholder="参考录音原文（必填，需与上传音频内容一致）"
            value={upVoText}
            onChange={e => setUpVoText(e.target.value)}
          />
          <div>
            <div style={{ fontSize: 12, marginBottom: 4 }}>参考录音文件（.wav/.mp3/.m4a/.flac，≤ 20 MiB）</div>
            <input
              type="file"
              accept=".wav,.mp3,.m4a,.flac"
              onChange={e => setUpVoFile(e.target.files?.[0] || null)}
            />
          </div>
          <Checkbox checked={upVoAuth} onChange={e => setUpVoAuth(e.target.checked)}>
            我确认拥有该声音样本的使用授权
          </Checkbox>
        </Space>
      </Modal>

      {/* Configure MiMo TTS Modal */}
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
