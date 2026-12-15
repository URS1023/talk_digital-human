import type { ReactNode } from 'react';
import { Button, Dropdown, Flex, Tooltip } from 'antd';
import { ArrowLeftOutlined, DownOutlined } from '@ant-design/icons';

type WorkspaceState = { hasOutline?: boolean; hasTemplate?: boolean; hasOutput?: boolean; generating?: boolean };

export function ProjectActions({ projectId, state = {} }: { projectId: string; state?: WorkspaceState }) {
  const base = '/projects/' + encodeURIComponent(projectId);
  const items = [
    { key: 'plan', label: <a href={base + '/todo?view=planning'}>内容规划</a> },
    ...(state.hasOutline && !state.generating ? [{ key: 'design', label: <a href={base + '/template-selection'}>选择模板</a> }] : []),
    ...(state.generating || state.hasOutline && (state.hasTemplate || state.hasOutput)
      ? [{ key: 'progress', label: <a href={base + '/todo'}>生成进度</a> }] : []),
  ];
  return <Dropdown trigger={['click']} menu={{ items }}>
    <Button size="small">创作操作 <DownOutlined aria-hidden /></Button>
  </Dropdown>;
}

export function ProjectWorkspaceHeader({ back, eyebrow, title, meta, actions }: { back: { href: string; label: string }; eyebrow?: ReactNode; title: string; meta?: ReactNode; actions?: ReactNode }) {
  return <header className="project-workspace-header">
    <Flex className="project-workspace-top" align="center" gap={12} wrap>
      <Tooltip title={back.label}><Button href={back.href} aria-label={back.label} icon={<ArrowLeftOutlined aria-hidden />} /></Tooltip>
      <div className="project-workspace-title">{eyebrow && <span className="project-workspace-eyebrow">{eyebrow}</span>}<h1 title={title}>{title}</h1>{meta && <div className="project-workspace-meta">{meta}</div>}</div>
      {actions && <div className="project-workspace-actions">{actions}</div>}
    </Flex>
  </header>;
}
