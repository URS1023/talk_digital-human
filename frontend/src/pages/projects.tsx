import { useEffect, useState } from 'react';
import { Alert, App, AutoComplete, Button, Checkbox, Empty, Input, Modal, Pagination, Select, Space, Spin, Tabs, Tag, Tooltip } from 'antd';
import { CloseCircleFilled, FolderOpenOutlined, PushpinFilled, PushpinOutlined, SearchOutlined, StarFilled, StarOutlined } from '@ant-design/icons';
import { ProjectCollection, ProjectCover, ProjectStatus, projectStates, useProjectActions, type Project } from '../components/projects';
import { request, type ApiData } from '../api';
import { navigatePage } from '../navigation';
import { openImageDeck } from '../components/courseware/import-pptx';
import './projects.css';

interface Asset extends Project {
  source_kind?: string; source_id?: string;
  id: string; kind: 'landppt' | 'banana' | 'video' | 'textbook'; href: string; updated_at: number; folder: string;
  pages?: number; chapters?: number; ready_pages?: number; page_count?: number; finished?: number; total?: number; video_url?: string;
}
interface Library { items: Asset[]; total: number; page: number; folders: string[]; counts: Record<string, number> }
const tabs = { all: '全部项目', favorites: '我的收藏', vector: '矢量课件', banana: '2K 视觉课件', textbooks: '教材拆章', videos: '我的视频' };
const kindNames = { landppt: '矢量课件', banana: '图像课件', textbook: '教材', video: '讲解视频' };
const assetKey = (item: Asset) => item.kind + ':' + item.id;
const extraStatuses: Record<string, string> = { failed: '失败', cancelled: '已取消', interrupted: '已中断' };
function details(row: Asset) {
  switch (row.kind) {
    case 'textbook': return row.pages + ' 页 · ' + row.chapters + ' 章节 / 课次';
    case 'banana': return '已出图 ' + row.ready_pages + ' / ' + row.page_count + ' 页';
    case 'video': return '已合成 ' + row.finished + ' / ' + row.total + ' 页';
    default: return row.topic === row.title ? row.scenario : row.topic;
  }
}
function initialFilters(data: ApiData) {
  const url = new URLSearchParams(location.search);
  const tab = url.get('tab') || (data.favoriteFilter ? 'favorites' : 'all');
  return { tab: Object.hasOwn(tabs, tab) ? tab : 'all', search: String(data.searchQuery || ''),
    page: Math.max(1, Number(url.get('page')) || Number(data.currentPage) || 1), status: String(data.statusFilter || ''),
    folder: url.get('folder') || '', sort: String(data.sortOrder || 'pinned') };
}
type Filters = ReturnType<typeof initialFilters>;
function urlFor(f: Filters) {
  const url = new URL(location.href);
  const values = { ...f, page: f.page > 1 ? String(f.page) : '', sort: f.sort === 'pinned' ? '' : f.sort,
    tab: f.tab === 'all' ? '' : f.tab, favorite: f.tab === 'favorites' ? 'true' : '' };
  Object.entries(values).forEach(([key, value]) => value ? url.searchParams.set(key, value) : url.searchParams.delete(key));
  return url;
}

export default function Projects({ data }: { data: ApiData }) {
  const { message } = App.useApp();
  const [filters, setFilters] = useState(() => initialFilters(data));
  const [search, setSearch] = useState(filters.search);
  const [library, setLibrary] = useState<Library | null>(null);
  const [failure, setFailure] = useState('');
  const [loading, setLoading] = useState(true);
  const [revision, setRevision] = useState(0);
  const [selected, setSelected] = useState<Asset[]>([]);
  const [view, setView] = useState<'cards' | 'list'>('cards');
  const [destination, setDestination] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [opening, setOpening] = useState('');
  const [fallback, setFallback] = useState<Project[]>(data.projects || []);
  const pageSize = data.pageSize || 12;
  const refresh = () => setRevision(v => v + 1);
  const { actions, renameDialog } = useProjectActions((id, title) => {
    setFallback(rows => rows.map(p => p.project_id === id ? { ...p, title } : p));
    refresh();
  }, async () => { if (library) refresh(); else location.reload(); });

  function change(next: Partial<Filters>) {
    const updated = { ...filters, page: 1, ...next };
    if (!library && failure) { navigatePage(urlFor(updated).href); return; }
    setFilters(updated); setSelected([]); setLoading(true);
    history.replaceState(history.state, '', urlFor(updated));
    window.dispatchEvent(new Event('workspace-tab'));
  }

  useEffect(() => {
    const controller = new AbortController();
    let timer: number | undefined;
    const params = new URLSearchParams({ ...filters, page: String(filters.page), page_size: String(pageSize) });
    async function load() {
      try {
        const response = await request('/api/workspace/assets?' + params, 'GET', undefined, controller.signal) as Library;
        if (!Array.isArray(response.items)) throw new Error('作品库暂时不可用');
        if (controller.signal.aborted) return;
        setLibrary(response); setFailure('');
        setSelected(previous => {
          const keys = new Set(previous.map(assetKey));
          return response.items.filter(row => keys.has(assetKey(row)));
        });
        if (response.page !== filters.page) {
          const corrected = { ...filters, page: response.page };
          setFilters(corrected); history.replaceState(history.state, '', urlFor(corrected));
        }
        if (response.items.some(row => row.status === 'in_progress')) {
          timer = window.setTimeout(() => { if (!document.hidden) void load(); }, 15000);
        }
      } catch (error) {
        if (!controller.signal.aborted) {
          setFailure((error as Error).message);
          if (data.projects?.some((row: Project) => row.status === 'in_progress')) {
            timer = window.setTimeout(load, 30000);
          }
        }
      } finally { if (!controller.signal.aborted) setLoading(false); }
    }
    function visible() { if (!document.hidden) refresh(); }
    document.addEventListener('visibilitychange', visible);
    void load();
    return () => { controller.abort(); window.clearTimeout(timer); document.removeEventListener('visibilitychange', visible); };
  }, [filters, pageSize, revision, data.projects]);

  async function organize(items: Asset[], fields: Record<string, string | boolean>) {
    setSaving(true);
    try {
      await request('/api/workspace/assets', 'PATCH', { items: items.map(({ id, kind }) => ({ id, kind })), ...fields });
      setDestination(null); setSelected([]); refresh(); message.success('作品整理已保存');
    } catch (error) { message.error((error as Error).message); }
    finally { setSaving(false); }
  }
  const rows = library?.items || [];
  const total = library?.total ?? (['all', 'favorites', 'vector'].includes(filters.tab) ? data.total : 0);
  async function openImage(id: string, target: Parameters<typeof openImageDeck>[1]) {
    setOpening(id);
    try { await openImageDeck(id, target); }
    catch (error) { message.error((error as Error).message); }
    finally { setOpening(''); }
  }
  const empty = <Empty description={filters.search ? '没有找到匹配的项目' : filters.status ? '没有符合当前状态的项目' : filters.tab === 'favorites' ? '还没有收藏的项目' : '暂无项目'}>
    <Space><Button type="primary" href="/create">创建项目</Button>
      {(filters.status || filters.search || filters.tab !== 'all' || filters.folder) && <Button href="/projects">查看全部</Button>}</Space>
  </Empty>;

  return <div className="projects-page">
    <div className="page-heading dashboard-header"><h1>项目列表</h1><Button type="primary" href="/create">新建作品</Button></div>
    <Tabs className="project-library-tabs" activeKey={filters.tab} onChange={tab => change({ tab })}
      items={Object.entries(tabs).map(([key, label]) => ({ key, label: !library || ['favorites', 'all'].includes(key) ? label : label + ' (' + library.counts[key] + ')' }))} />
    <div className="projects-toolbar">
      <Input.Search className="projects-search" role="searchbox" aria-label="搜索项目" placeholder="搜索标题、主题或项目 ID"
        value={search} onChange={e => setSearch(e.target.value)} allowClear={{ clearIcon: <CloseCircleFilled aria-label="清除搜索" /> }}
        enterButton={<Button aria-label="搜索" title="搜索" icon={<SearchOutlined aria-hidden />} />} onSearch={q => change({ search: q.trim() })} />
      <div className="projects-status-filter"><label className="sr-only" htmlFor="statusFilter">状态筛选</label>
        <Select id="statusFilter" value={filters.status} onChange={status => change({ status })}
          options={[{ value: '', label: '全部状态' }, ...Object.entries(projectStates).map(([value, [label]]) => ({ value, label })),
            ...Object.entries(extraStatuses).map(([value, label]) => ({ value, label }))]} /></div>
      <div className="projects-sort-filter"><label className="sr-only" htmlFor="projectSort">排序</label>
        <Select id="projectSort" value={filters.sort} onChange={sort => change({ sort })}
          options={[{ value: 'pinned', label: '置顶优先' }, { value: 'updated', label: '最近更新' }]} /></div>
      <span className="subtle">共 {total} 个项目</span>
    </div>
    {failure && <Alert type="warning" showIcon title={library ? '作品库刷新失败' : '暂时只能显示已有课件'} description={failure}
      action={<Button onClick={refresh}>重试</Button>} />}
    {library && <div className="cw-organize">
      <Space wrap><Select aria-label="作品文件夹" className="cw-folder" showSearch optionFilterProp="label" value={filters.folder}
        onChange={folder => change({ folder })} options={[{ value: '', label: '全部文件夹' }, ...Array.from(new Set([...library.folders, filters.folder])).filter(Boolean).map(value => ({ value, label: value }))]} />
        <Checkbox disabled={!rows.length} checked={!!rows.length && rows.every(r => selected.some(s => assetKey(s) === assetKey(r)))}
          indeterminate={selected.length > 0 && selected.length < rows.length} onChange={e => setSelected(e.target.checked ? rows : [])}>本页全选</Checkbox>
        <Button icon={<FolderOpenOutlined />} disabled={!selected.length || saving} onClick={() => setDestination('')}>移入文件夹{selected.length ? ' (' + selected.length + ')' : ''}</Button>
        {selected.length > 0 && <>
          <Button disabled={saving} onClick={() => void organize(selected, { is_favorite: !selected.every(r => r.is_favorite) })}>{selected.every(r => r.is_favorite) ? '取消收藏' : '批量收藏'}</Button>
          <Button disabled={saving} onClick={() => void organize(selected, { is_pinned: !selected.every(r => r.is_pinned) })}>{selected.every(r => r.is_pinned) ? '取消置顶' : '批量置顶'}</Button>
          {selected.some(r => r.folder) && <Button disabled={saving} onClick={() => void organize(selected, { folder: '' })}>移出文件夹</Button>}
        </>}
      </Space>
      <div className="project-view-switch" role="group" aria-label="项目显示方式">
        <Button aria-pressed={view === 'cards'} type={view === 'cards' ? 'primary' : 'default'} onClick={() => setView('cards')}>封面</Button>
        <Button aria-pressed={view === 'list'} type={view === 'list' ? 'primary' : 'default'} onClick={() => setView('list')}>列表</Button>
      </div>
    </div>}
    <Spin spinning={loading}>
      {library ? (rows.length ? <div className={'cw-assets cw-assets--' + view}>{rows.map(item => {
        const key = assetKey(item);
        const project = { ...item, project_id: item.id };
        const encoded = encodeURIComponent(item.id);
        const deck = item.kind === 'landppt' && item.status === 'completed';
        const completeImage = item.kind === 'banana' && !!item.ready_pages && item.ready_pages === item.page_count;
        const checked = selected.some(s => assetKey(s) === key);
        return <article key={key} className={'cw-asset project-library-card' + (checked ? ' cw-asset-selected' : '')}>
          {view === 'cards' && <a className="project-cover-link" href={item.href} aria-label={'打开项目 ' + item.title}><ProjectCover project={project} /></a>}
          <div className="cw-info">
            <div className="cw-title"><Checkbox aria-label={'选择 ' + item.title} checked={checked}
              onChange={e => setSelected(prev => e.target.checked ? [...prev, item] : prev.filter(s => assetKey(s) !== key))} />
              <a className="project-title" title={item.title} href={item.href}>{item.title}</a>
              {item.kind === 'landppt' ? <>{item.is_pinned && <PushpinFilled aria-label="已置顶" />}{item.is_favorite && <StarFilled aria-label="已收藏" />}</> : <>
                <Tooltip title={item.is_favorite ? '取消收藏' : '收藏'}><Button size="small" type="text" aria-label={item.is_favorite ? '取消收藏' : '收藏'} disabled={saving}
                  icon={item.is_favorite ? <StarFilled /> : <StarOutlined />} onClick={() => void organize([item], { is_favorite: !item.is_favorite })} /></Tooltip>
                <Tooltip title={item.is_pinned ? '取消置顶' : '置顶'}><Button size="small" type="text" disabled={saving} aria-label={item.is_pinned ? '取消置顶' : '置顶'}
                  icon={item.is_pinned ? <PushpinFilled /> : <PushpinOutlined />} onClick={() => void organize([item], { is_pinned: !item.is_pinned })} /></Tooltip>
              </>}
            </div>
            <div className="cw-detail subtle">{item.source_kind === 'banana' ? '图像课件' : item.source_kind === 'textbook' ? '教材课件' : item.source_kind === 'pptx' ? '导入课件' : kindNames[item.kind]} · {details(item)}{item.folder && ' · ' + item.folder}</div>
            <div className="cw-status">{extraStatuses[item.status] ? <Tag color="warning">{extraStatuses[item.status]}</Tag> : <ProjectStatus project={project} />}
              <time className="subtle">{new Date(item.updated_at * 1000).toLocaleDateString()}</time></div>
          </div>
          <Space wrap size={4} className="cw-actions">
            {completeImage && <>
              <Button size="small" type="primary" loading={opening === item.id} disabled={!!opening} onClick={() => void openImage(item.id, 'studio_url')}>精修课件</Button>
              <Button size="small" type="link" disabled={!!opening} onClick={() => void openImage(item.id, 'video_url')}>转视频</Button>
              <Button size="small" type="link" disabled={!!opening} onClick={() => void openImage(item.id, 'publish_url')}>发布</Button>
            </>}
            {item.kind === 'landppt' ? actions(project) : <Button size="small" type="link" href={item.href}>{item.kind === 'banana' ? completeImage ? '编辑原图' : '打开画布编辑' : item.kind === 'video' ? '查看任务' : '编排课次'}</Button>}
            {deck && <Button size="small" type="link" href={'/projects/' + encoded + '/edit?workspace=studio'}>精修课件</Button>}
            {item.source_kind === 'banana' && item.source_id && <Button size="small" type="link" href={'/banana-slides?project=' + encodeURIComponent(item.source_id)}>编辑原图</Button>}
            {deck && <Button size="small" type="link" href={'/digital-human?tab=video&source=' + item.kind + '&project=' + encoded}>转视频</Button>}
            {item.video_url && <Button size="small" type="link" href={item.video_url} target="_blank" rel="noopener">播放</Button>}
            {(deck || item.video_url) && <Button size="small" type="link" href={'/distribution?kind=' + item.kind + '&id=' + encoded}>发布</Button>}
          </Space>
        </article>;
      })}</div> : empty) : failure && ['all', 'favorites', 'vector'].includes(filters.tab)
        ? <ProjectCollection projects={fallback} actions={actions} empty={empty} /> : <div className="cw-wait" />}
    </Spin>
    <div className="projects-pagination"><Pagination current={library?.page || filters.page} pageSize={pageSize} total={total} showSizeChanger={false} showLessItems onChange={page => change({ page })} /></div>
    <Modal open={destination !== null} title={'移动 ' + selected.length + ' 件作品'} onCancel={() => setDestination(null)} confirmLoading={saving}
      okText="移动" cancelText="取消" okButtonProps={{ disabled: !destination?.trim() }} onOk={() => void organize(selected, { folder: destination!.trim() })}>
      <AutoComplete style={{ width: '100%' }} value={destination ?? ''} onChange={setDestination}
        options={(library?.folders || []).map(value => ({ value }))} filterOption={(input, option) => !!option?.value.includes(input)}>
        <Input placeholder="选择文件夹或输入新文件夹名称" aria-label="目标文件夹" maxLength={80} />
      </AutoComplete>
    </Modal>
    {renameDialog}
  </div>;
}
