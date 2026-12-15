import { useState } from 'react';
import { Button, Empty, Input, Popconfirm, Space, Tag } from 'antd';
import { ArrowDownOutlined, ArrowUpOutlined, DeleteOutlined, PlusOutlined, ReloadOutlined, SendOutlined, ThunderboltOutlined } from '@ant-design/icons';
import type { StageProps } from './shared';

type Props = StageProps & {
  linked: boolean;
  handleGenerateOutline: () => Promise<void>;
  handleMovePage: (id: string, direction: -1 | 1) => Promise<void>;
  handleDeletePage: (id: string) => Promise<void>;
  handleAddPage: () => Promise<void>;
};

export default function ArtworkOutline({ pages, busyAction, linked, handleGenerateOutline, handleAddPage, handleDeletePage,
  handleGenerateDescriptions, handleInlinePagePatch, handleMovePage, handleStartDeckGeneration, refine }: Props) {
  const [outlineRefineText, setOutlineRefineText] = useState('');
  async function handleRefineOutline() {
    if (await refine(outlineRefineText)) setOutlineRefineText('');
  }
  return (
    <Space orientation="vertical" size={14} style={{ width: '100%' }}>
      {!linked && <div className="banana-vibe-bar">
        <Input
          value={outlineRefineText}
          onChange={e => setOutlineRefineText(e.target.value)}
          onPressEnter={() => void handleRefineOutline()}
          placeholder="例如，精简到 6 页，并补充一个课堂练习"
        />
        <Button
          type="primary"
          icon={<SendOutlined />}
          loading={busyAction === 'refine-outline'}
          onClick={() => void handleRefineOutline()}
        >
          AI 调整大纲
        </Button>
      </div>}

      <Space wrap style={{ justifyContent: 'space-between', width: '100%' }}>
        <Space wrap>
          <Button icon={<PlusOutlined />} disabled={linked} onClick={() => void handleAddPage()}>
            新增一页
          </Button>
          {!linked && <Button icon={<ReloadOutlined />} loading={busyAction === 'outline'} onClick={() => void handleGenerateOutline()}>
            重新生成大纲
          </Button>}
        </Space>
        <Space wrap>
          <Button disabled={!pages.length} onClick={() => void handleStartDeckGeneration(true)} loading={busyAction === 'start-deck'}>
            直接绘制缺失页
          </Button>
          <Button
            type="primary"
            icon={<ThunderboltOutlined />}
            loading={busyAction === 'descriptions'}
            disabled={pages.length === 0}
            onClick={() => void handleGenerateDescriptions()}
          >
            生成逐页描述
          </Button>
        </Space>
      </Space>

      {pages.length === 0 ? (
        <Empty description="暂无大纲页面，点击「重新生成大纲」或「新增一页」" />
      ) : (
        <div className="banana-outline-list">
          {pages.map((page, idx) => (
            <div key={page.id} className="banana-page-card">
              <div className="banana-page-card-head">
                <Space size={6}>
                  <Tag color={idx === 0 ? 'gold' : 'default'}>{idx === 0 ? '封面 P1' : `P${idx + 1}`}</Tag>
                  {page.part && <Tag>{page.part}</Tag>}
                </Space>
                <Space size={4}>
                  <Button size="small" type="text" aria-label={'上移第 ' + (idx + 1) + ' 页'} icon={<ArrowUpOutlined />} disabled={idx === 0 || linked} onClick={() => void handleMovePage(page.id, -1)} />
                  <Button size="small" type="text" aria-label={'下移第 ' + (idx + 1) + ' 页'} icon={<ArrowDownOutlined />} disabled={idx === pages.length - 1 || linked} onClick={() => void handleMovePage(page.id, 1)} />
                  <Popconfirm title="删除该页？" onConfirm={() => void handleDeletePage(page.id)}>
                    <Button size="small" type="text" aria-label={'删除第 ' + (idx + 1) + ' 页'} danger disabled={linked} icon={<DeleteOutlined />} />
                  </Popconfirm>
                </Space>
              </div>
              <Input
                defaultValue={page.title}
                key={`${page.id}-t-${page.updated_at}`}
                onBlur={e => {
                  const val = e.target.value.trim();
                  if (val && val !== page.title) void handleInlinePagePatch(page.id, { title: val });
                }}
                placeholder="页面标题"
              />
              <Input.TextArea
                rows={3}
                defaultValue={page.outline_points.join('\n')}
                key={`${page.id}-p-${page.updated_at}`}
                onBlur={e => {
                  const pts = e.target.value
                    .split('\n')
                    .map(s => s.trim())
                    .filter(Boolean);
                  if (pts.join('\n') !== page.outline_points.join('\n')) {
                    void handleInlinePagePatch(page.id, { outline_points: pts });
                  }
                }}
                placeholder="每行一条核心要点"
              />
            </div>
          ))}
        </div>
      )}
    </Space>
  );
}
