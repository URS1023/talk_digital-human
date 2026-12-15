import { useState } from 'react';
import { Button, Card, Input, Space, Switch, Tag, Tooltip } from 'antd';
import { CheckCircleOutlined, PlayCircleOutlined, ReloadOutlined, SendOutlined } from '@ant-design/icons';
import type { StageProps } from './shared';

type Props = StageProps & {
  taskRunning: boolean;
  onlyMissing: boolean;
  setOnlyMissing: (value: boolean) => void;
  useCoverAsRef: boolean;
  setUseCoverAsRef: (value: boolean) => void;
};

export default function ArtworkDescriptions({ pages, busyAction, taskRunning, onlyMissing, setOnlyMissing, useCoverAsRef,
  setUseCoverAsRef, handleGenerateDescriptions, handleInlinePagePatch, handleStartDeckGeneration, refine }: Props) {
  const [descRefineText, setDescRefineText] = useState('');
  async function handleRefineDescriptions() {
    if (await refine(descRefineText)) setDescRefineText('');
  }
  return (
    <Space orientation="vertical" size={14} style={{ width: '100%' }}>
      <div className="banana-vibe-bar">
        <Input
          value={descRefineText}
          onChange={e => setDescRefineText(e.target.value)}
          onPressEnter={() => void handleRefineDescriptions()}
          placeholder="例如，精简每页文字并补充配图建议"
        />
        <Button
          type="primary"
          icon={<SendOutlined />}
          loading={busyAction === 'refine-descriptions'}
          onClick={() => void handleRefineDescriptions()}
        >
          AI 批量修订
        </Button>
      </div>

      <Card size="small">
        <Space wrap style={{ justifyContent: 'space-between', width: '100%' }}>
          <Space wrap size={16}>
            <Tooltip title="未上传参考图时，先绘制封面，再用封面作为其余各页的风格参考。">
              <Space size={6}>
                <Switch checked={useCoverAsRef} onChange={setUseCoverAsRef} size="small" />
                <span style={{ fontSize: 13 }}>沿用封面风格</span>
              </Space>
            </Tooltip>
            <Space size={6}>
              <Switch checked={onlyMissing} onChange={setOnlyMissing} size="small" />
              <span style={{ fontSize: 13 }}>仅生成尚未出图的页面</span>
            </Space>
          </Space>

          <Space wrap>
            <Button icon={<ReloadOutlined />} loading={busyAction === 'descriptions'} onClick={() => void handleGenerateDescriptions()}>
              重新生成全部描述
            </Button>
            <Button
              type="primary"
              size="large"
              icon={<PlayCircleOutlined />}
              loading={busyAction === 'start-deck' || taskRunning}
              disabled={pages.length === 0}
              onClick={() => void handleStartDeckGeneration()}
            >
              开始绘制页面
            </Button>
          </Space>
        </Space>
      </Card>

      <div className="banana-outline-list">
        {pages.map((page, idx) => (
          <div key={page.id} className="banana-page-card">
            <div className="banana-page-card-head">
              <Space wrap>
                <Tag color={idx === 0 ? 'gold' : 'default'}>P{idx + 1}</Tag>
                <strong>{page.title}</strong>
              </Space>
              {page.image_url && (
                <Tag color="success" icon={<CheckCircleOutlined />}>
                  已出图 v{page.current_version_number}
                </Tag>
              )}
            </div>
            <Input.TextArea
              rows={4}
              defaultValue={page.description_text}
              key={`${page.id}-desc-${page.updated_at}`}
              onBlur={e => {
                if (e.target.value !== page.description_text) {
                  void handleInlinePagePatch(page.id, { description_text: e.target.value });
                }
              }}
              placeholder="页面文字（将直接渲染到幻灯片画面上）"
            />
            <Input
              addonBefore="配图/图表"
              defaultValue={page.visual_notes}
              key={`${page.id}-vis-${page.updated_at}`}
              onBlur={e => {
                if (e.target.value !== page.visual_notes) {
                  void handleInlinePagePatch(page.id, { visual_notes: e.target.value });
                }
              }}
              placeholder="需要绘制的图表、插画或可视化元素"
            />
            <Input
              addonBefore="版式重点"
              defaultValue={page.layout_notes}
              key={`${page.id}-lay-${page.updated_at}`}
              onBlur={e => {
                if (e.target.value !== page.layout_notes) {
                  void handleInlinePagePatch(page.id, { layout_notes: e.target.value });
                }
              }}
              placeholder="版面分区结构与第一视觉焦点"
            />
          </div>
        ))}
      </div>
    </Space>
  );
}
