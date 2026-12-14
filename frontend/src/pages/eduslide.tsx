import { useCallback, useEffect, useState } from 'react';
import { Alert, Button, Space, Spin, Tag, Tooltip } from 'antd';
import { BookOutlined, ExportOutlined, ReloadOutlined, SettingOutlined } from '@ant-design/icons';
import { request, type ApiData } from '../api';

interface EduSlideStatus {
  mineru: {
    configured: boolean;
    reachable: boolean;
    url: string;
    endpoint?: string;
    error?: string;
  };
  llm: {
    configured: boolean;
    protocol: string;
    model: string;
    base_url: string;
  };
  tts: {
    configured: boolean;
    protocol: string;
    model: string;
  };
}

export default function EduSlidePage({ data: _data }: { data?: ApiData }) {
  const [status, setStatus] = useState<EduSlideStatus | null>(null);
  const [loadingStatus, setLoadingStatus] = useState(true);
  const [frameKey, setFrameKey] = useState(0);

  const loadStatus = useCallback(async () => {
    setLoadingStatus(true);
    try {
      const res = (await request('/api/eduslide/status')) as EduSlideStatus;
      setStatus(res);
    } catch {
      /* keep iframe usable even if status probe fails */
    } finally {
      setLoadingStatus(false);
    }
  }, []);

  useEffect(() => {
    void loadStatus();
  }, [loadStatus]);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: 'calc(100vh - 56px)', padding: '12px 18px 16px', gap: 10 }}>
      <div
        style={{
          display: 'flex',
          flexWrap: 'wrap',
          alignItems: 'center',
          justifyContent: 'space-between',
          gap: 10,
          paddingBottom: 8,
          borderBottom: '1px solid var(--lp-border)',
        }}
      >
        <Space size={10} align="center">
          <span
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              justifyContent: 'center',
              width: 32,
              height: 32,
              borderRadius: 9,
              background: 'var(--lp-info-bg)',
              color: 'var(--lp-info)',
              border: '1px solid var(--lp-border)',
              fontSize: 16,
            }}
          >
            <BookOutlined />
          </span>
          <div>
            <strong style={{ fontSize: 16, color: 'var(--lp-text)' }}>教材工坊 · EduSlide AI</strong>
            <span style={{ marginLeft: 10, fontSize: 12, color: 'var(--lp-secondary)' }}>
              PDF 教材 → MinerU 深度解析 → 课次编排 → PPTX 课件 + 配音字幕视频
            </span>
          </div>
        </Space>

        <Space size={8} wrap>
          {loadingStatus && !status ? (
            <Spin size="small" />
          ) : (
            status && (
              <>
                <Tooltip title={status.mineru.reachable ? `已连通 ${status.mineru.url}` : status.mineru.error || '无法连通 MinerU'}>
                  <Tag color={status.mineru.reachable ? 'success' : 'error'}>
                    MinerU：{status.mineru.reachable ? status.mineru.url : '未连通'}
                  </Tag>
                </Tooltip>
                <Tag color={status.llm.configured ? 'processing' : 'warning'}>
                  文本模型：{status.llm.model || status.llm.protocol}
                </Tag>
                <Tag color={status.tts.configured ? 'success' : 'default'}>
                  配音 TTS：{status.tts.configured ? status.tts.model : '按需在工作台配置'}
                </Tag>
              </>
            )
          )}
          <Button size="small" icon={<ReloadOutlined />} loading={loadingStatus} onClick={() => { void loadStatus(); setFrameKey(k => k + 1); }}>
            刷新
          </Button>
          <Button size="small" icon={<ExportOutlined />} href="/eduslide/app" target="_blank">
            新窗口打开
          </Button>
          <Button size="small" icon={<SettingOutlined />} href="/ai-config">
            系统配置
          </Button>
        </Space>
      </div>

      {status && !status.mineru.reachable && (
        <Alert
          type="warning"
          showIcon
          title={`远程 MinerU 服务（${status.mineru.url || '未配置'}）当前无法连通：${status.mineru.error || '请检查局域网服务状态'}`}
          description="您仍可选择「快速文字提取」解析可搜索 PDF，或待 192.168.1.229:7860 启动后点击刷新。"
        />
      )}

      <div
        style={{
          flex: 1,
          minHeight: 0,
          borderRadius: 12,
          overflow: 'hidden',
          border: '1px solid var(--lp-border)',
          background: '#fff',
        }}
      >
        <iframe
          key={frameKey}
          src="/eduslide/app"
          title="教材工坊 · EduSlide AI"
          style={{ width: '100%', height: '100%', border: 'none', display: 'block' }}
        />
      </div>
    </div>
  );
}
