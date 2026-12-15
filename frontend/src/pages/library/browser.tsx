import { useEffect, useRef, useState, type ReactNode } from 'react';
import { Alert, App, AutoComplete, Button, Checkbox, Empty, Input, Modal, Pagination, Select, Space, Spin } from 'antd';
import { CloseCircleFilled, FolderOpenOutlined, SearchOutlined } from '@ant-design/icons';
import { projectStates, useProjectActions } from '../../components/projects';
import { request } from '../../api';
import { openImageDeck } from '../../components/courseware/import-pptx';
import { AssetCard, assetKey, extraStatuses, type Asset } from './asset-card';
import { collections, readFilters, saveFilters, type Collection, type Filters } from './collections';
import { YUNZHI_BG, YunzhiIcon } from '../../components/yunzhi-assets';
import '../../components/workspace-bento.css';
import '../projects.css';

interface Library { items: Asset[]; total: number; page: number; folders: string[]; counts?: Record<string, number> }

export interface QuickActionCard {
  title: string;
  sub: string;
  href: string;
  bg: string;
  badge?: { text: string; tone: 'new' | 'hot' | 'indigo' };
  icon?: ReactNode;
  image?: string;
  vectorIcon?: string;
}

export interface SubFilterOption {
  collection: Collection;
  label: string;
  countKey?: string;
}

interface Props {
  collection: Collection;
  pageSize: number;
  action: string;
  href: string;
  empty: string;
  statuses?: string[];
  titleOverride?: string;
  quickActions?: QuickActionCard[];
  subFilters?: SubFilterOption[];
  showParentLink?: boolean;
  bannerBg?: string;
  bannerVivid?: boolean;
  bannerIcon?: string;
  bannerDescription?: string;
}

const allStates = [
  ...Object.entries(projectStates).map(([value, [label]]) => ({ value, label })),
  ...Object.entries(extraStatuses).map(([value, label]) => ({ value, label })),
];

export default function LibraryBrowser({
  collection: initialCollection,
  pageSize,
  action,
  href,
  empty,
  statuses,
  titleOverride,
  quickActions,
  subFilters,
  showParentLink = false,
  bannerBg,
  bannerVivid = false,
  bannerIcon,
  bannerDescription,
}: Props) {
  const { message } = App.useApp();
  const requested = new URLSearchParams(location.search).get('collection');
  const initialTab = subFilters?.find(item => item.collection === requested)?.collection ?? initialCollection;
  const [activeCollection, setActiveCollection] = useState<Collection>(initialTab);
  useEffect(() => { setActiveCollection(initialTab); }, [initialTab]);

  const entry = collections[activeCollection];
  const [filters, setFilters] = useState(readFilters);
  const [search, setSearch] = useState(filters.search);
  const [library, setLibrary] = useState<Library | null>(null);
  const [failure, setFailure] = useState('');
  const [loading, setLoading] = useState(true);
  const [revision, setRevision] = useState(0);
  const [selected, setSelected] = useState<Asset[]>([]);
  const [view, setView] = useState<'cards' | 'list'>(() => new URLSearchParams(location.search).get('view') === 'list' ? 'list' : 'cards');
  const [coversShown, setCoversShown] = useState(view === 'cards');
  const [destination, setDestination] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [opening, setOpening] = useState('');
  const locked = useRef(false);
  const refresh = () => setRevision(value => value + 1);

  function applySaved(keys: Set<string>, fields: Record<string, string | boolean>) {
    setLibrary(previous => {
      if (!previous) return previous;
      const items = previous.items
        .map(row => (keys.has(assetKey(row)) ? { ...row, ...fields } : row))
        .filter(row => (activeCollection !== 'favorites' || row.is_favorite) && (!filters.folder || row.folder === filters.folder));
      return { ...previous, items, total: previous.total - (previous.items.length - items.length) };
    });
    setSelected(previous => previous.filter(row => !keys.has(assetKey(row))));
    refresh();
  }

  const { menuItems, renameDialog } = useProjectActions(
    (id, title) => applySaved(new Set(['landppt:' + id]), { title }),
    async (id, flags) => applySaved(new Set(['landppt:' + id]), { is_pinned: !!flags.is_pinned, is_favorite: !!flags.is_favorite }),
  );
  const rows = library?.items || [];
  const filtered = !!(filters.folder || filters.status || filters.search);

  function change(next: Partial<Filters>) {
    const updated = { ...filters, page: 1, ...next };
    setFilters(updated);
    setSelected([]);
    setLibrary(null);
    setFailure('');
    setLoading(true);
    saveFilters(updated, view, subFilters ? activeCollection : undefined);
  }

  function switchCollection(next: Collection) {
    if (next === activeCollection) return;
    setActiveCollection(next);
    setSelected([]);
    setLibrary(null);
    setFailure('');
    setLoading(true);
    const updated = { ...filters, page: 1 };
    setFilters(updated);
    saveFilters(updated, view, next);
  }

  function switchView(next: 'cards' | 'list') {
    if (next === 'cards') setCoversShown(true);
    setView(next);
    saveFilters(filters, next, subFilters ? activeCollection : undefined);
  }

  useEffect(() => {
    const controller = new AbortController();
    let timer: number | undefined;
    let pending = false;
    // Keep refreshing known running jobs after a transient error, including
    // when the first request after returning to this tab fails.
    let running = library?.items.some(row => row.status === 'in_progress') ?? false;
    const params = new URLSearchParams({ ...filters, tab: entry.filter, page: String(filters.page), page_size: String(pageSize) });
    async function load() {
      if (pending || controller.signal.aborted || document.hidden) return;
      window.clearTimeout(timer);
      pending = true;
      try {
        const response = await request('/api/workspace/assets?' + params, 'GET', undefined, controller.signal) as Library;
        if (!Array.isArray(response.items)) throw new Error('作品库暂时不可用');
        if (controller.signal.aborted) return;
        setLibrary(response);
        setFailure('');
        setSelected(previous => {
          const keys = new Set(previous.map(assetKey));
          return response.items.filter(row => keys.has(assetKey(row)));
        });
        if (response.page !== filters.page) {
          const corrected = { ...filters, page: response.page };
          setFilters(corrected);
          const current = new URL(location.href);
          if (response.page > 1) current.searchParams.set('page', String(response.page));
          else current.searchParams.delete('page');
          history.replaceState(history.state, '', current);
        }
        running = response.items.some(row => row.status === 'in_progress');
      } catch (error) {
        if (!controller.signal.aborted) setFailure((error as Error).message);
      } finally {
        pending = false;
        if (!controller.signal.aborted) {
          setLoading(false);
          if (running && !document.hidden) timer = window.setTimeout(load, 15000);
        }
      }
    }
    function visible() {
      if (document.hidden) window.clearTimeout(timer);
      else void load();
    }
    document.addEventListener('visibilitychange', visible);
    void load();
    return () => { controller.abort(); window.clearTimeout(timer); document.removeEventListener('visibilitychange', visible); };
  }, [entry.filter, filters, pageSize, revision]);

  async function organize(items: Asset[], fields: Record<string, string | boolean>) {
    if (!items.length || locked.current) return;
    locked.current = true;
    setSaving(true);
    try {
      await request('/api/workspace/assets', 'PATCH', { items: items.map(({ id, kind }) => ({ id, kind })), ...fields });
      setDestination(null);
      applySaved(new Set(items.map(assetKey)), fields);
      message.success('作品整理已保存');
    } catch (error) { message.error((error as Error).message); }
    finally { locked.current = false; setSaving(false); }
  }

  async function openImage(id: string, target: Parameters<typeof openImageDeck>[1]) {
    if (locked.current) return;
    locked.current = true;
    setOpening(id);
    try { await openImageDeck(id, target); }
    catch (error) { message.error((error as Error).message); }
    finally { locked.current = false; setOpening(''); }
  }

  const allFilters = new URLSearchParams(location.search);
  allFilters.delete('page');
  const actionHref = initialCollection === 'favorites' && allFilters.size ? href + '?' + allFilters : href;

  return (
    <div className="projects-page library-browser">
      {bannerBg && (
        <header
          className={`ac-module-banner${bannerVivid ? ' is-vivid' : ''}`}
          style={{ backgroundImage: `url(${bannerBg})` }}
        >
          <div className="ac-module-banner__lead">
            {bannerIcon && (
              <div className="ac-module-banner__badge">
                <YunzhiIcon src={bannerIcon} size={38} />
              </div>
            )}
            <div className="ac-module-banner__copy">
              {showParentLink && <a className="library-parent" href="/projects">我的课件</a>}
              <h1>{titleOverride || entry.title}</h1>
              {bannerDescription && <p>{bannerDescription}</p>}
            </div>
          </div>
          <div className="ac-module-banner__actions">
            <Button type="primary" size="large" href={actionHref}>{action}</Button>
          </div>
        </header>
      )}

      {quickActions && quickActions.length > 0 && (
        <section className="ac-lib-quick-grid ac-stagger" aria-label="快捷创作入口">
          {quickActions.map(card => (
            <a key={card.title} className="ac-lib-quick-card" style={{ background: card.bg }} href={card.href}>
              <div className="ac-lib-quick-copy">
                <div className="ac-lib-quick-title">
                  <span>{card.title}</span>
                  {card.badge && <span className={`ac-badge ac-badge--${card.badge.tone}`}>{card.badge.text}</span>}
                </div>
                <div className="ac-lib-quick-sub">{card.sub}</div>
              </div>
              {card.vectorIcon ? (
                <span className="ac-lib-quick-vec" aria-hidden="true">
                  <YunzhiIcon src={card.vectorIcon} size={38} />
                </span>
              ) : card.image ? (
                <img className="ac-3d-icon ac-lib-quick-img" src={card.image} alt="" loading="lazy" />
              ) : (
                <span className="ac-lib-quick-icon" aria-hidden>{card.icon}</span>
              )}
            </a>
          ))}
        </section>
      )}

      <div className="ac-section-card ac-lib-surface">
        {!bannerBg ? (
          <div className="page-heading ac-lib-heading">
            <div>
              {showParentLink && <a className="library-parent" href="/projects">我的课件</a>}
              <div className="ac-lib-title-row">
                <h1>{titleOverride || entry.title}</h1>
                {library && <span className="library-total">共 {library.total} 件</span>}
              </div>
            </div>
            <Button type="primary" href={actionHref}>{action}</Button>
          </div>
        ) : (
          <div className="page-heading ac-lib-heading">
            <div className="ac-lib-title-row">
              <span className="ac-lib-subhead">作品列表</span>
              {library && <span className="library-total">共 {library.total} 件</span>}
            </div>
          </div>
        )}

        {subFilters && subFilters.length > 0 && (
          <div className="ac-subfilter-row" role="tablist" aria-label="课件来源筛选">
            {subFilters.map(item => {
              const active = item.collection === activeCollection;
              const cnt = item.countKey && library?.counts ? library.counts[item.countKey] : undefined;
              return (
                <button
                  key={item.collection}
                  type="button"
                  role="tab"
                  aria-selected={active}
                  className={`ac-subfilter-pill${active ? ' is-active' : ''}`}
                  onClick={() => switchCollection(item.collection)}
                >
                  <span>{item.label}</span>
                  {typeof cnt === 'number' && <span className="ac-subfilter-count">{cnt}</span>}
                </button>
              );
            })}
          </div>
        )}

        <div className="projects-toolbar">
          <Input.Search
            className="projects-search"
            role="searchbox"
            aria-label="搜索项目"
            maxLength={255}
            placeholder="搜索标题、主题或编号"
            value={search}
            onChange={event => setSearch(event.target.value)}
            allowClear={{ clearIcon: <CloseCircleFilled aria-label="清除搜索" /> }}
            enterButton={<Button aria-label="搜索" title="搜索" icon={<SearchOutlined aria-hidden />} />}
            onSearch={q => change({ search: q.trim() })}
          />
          <div className="projects-status-filter">
            <label className="sr-only" htmlFor="statusFilter">状态筛选</label>
            <Select
              id="statusFilter"
              value={filters.status}
              onChange={status => change({ status })}
              options={[
                { value: '', label: '全部状态' },
                ...allStates.filter(state => !statuses || statuses.includes(state.value) || filters.status === state.value),
              ]}
            />
          </div>
          <div className="projects-sort-filter">
            <label className="sr-only" htmlFor="projectSort">排序</label>
            <Select
              id="projectSort"
              value={filters.sort}
              onChange={sort => change({ sort })}
              options={[{ value: 'pinned', label: '置顶优先' }, { value: 'updated', label: '最近更新' }]}
            />
          </div>
          <Select
            aria-label="作品文件夹"
            className="cw-folder"
            showSearch
            optionFilterProp="label"
            value={filters.folder}
            onChange={folder => change({ folder })}
            options={[
              { value: '', label: '全部文件夹' },
              ...Array.from(new Set([...(library?.folders || []), filters.folder])).filter(Boolean).map(value => ({ value, label: value })),
            ]}
          />
          {filtered && (
            <Button type="link" onClick={() => { setSearch(''); change({ folder: '', search: '', status: '' }); }}>
              清除筛选
            </Button>
          )}
        </div>

        {failure && (
          <Alert
            type="warning"
            showIcon
            title={library ? '作品库刷新失败，已保留上次结果' : '无法载入作品'}
            description={failure}
            action={<Button onClick={() => { setLoading(true); refresh(); }}>重试</Button>}
          />
        )}

        {library && (
          <div className="cw-organize">
            <Space wrap>
              <Checkbox
                disabled={!rows.length || saving}
                checked={!!rows.length && selected.length === rows.length}
                indeterminate={selected.length > 0 && selected.length < rows.length}
                onChange={event => setSelected(event.target.checked ? rows : [])}
              >
                本页全选
              </Checkbox>
              {selected.length > 0 && (
                <>
                  <Button size="small" icon={<FolderOpenOutlined />} disabled={saving} onClick={() => setDestination('')}>
                    移入文件夹 ({selected.length})
                  </Button>
                  <Button size="small" disabled={saving} onClick={() => void organize(selected, { is_favorite: !selected.every(r => r.is_favorite) })}>
                    {selected.every(r => r.is_favorite) ? '取消收藏' : '批量收藏'}
                  </Button>
                  <Button size="small" disabled={saving} onClick={() => void organize(selected, { is_pinned: !selected.every(r => r.is_pinned) })}>
                    {selected.every(r => r.is_pinned) ? '取消置顶' : '批量置顶'}
                  </Button>
                  {selected.some(r => r.folder) && (
                    <Button size="small" disabled={saving} onClick={() => void organize(selected, { folder: '' })}>
                      移出文件夹
                    </Button>
                  )}
                </>
              )}
            </Space>
            <div className="project-view-switch" role="group" aria-label="项目显示方式">
              <Button size="small" aria-pressed={view === 'cards'} type={view === 'cards' ? 'primary' : 'default'} onClick={() => switchView('cards')}>封面</Button>
              <Button size="small" aria-pressed={view === 'list'} type={view === 'list' ? 'primary' : 'default'} onClick={() => switchView('list')}>列表</Button>
            </div>
          </div>
        )}

        <Spin spinning={loading}>
          {rows.length ? (
            <div className={'cw-assets cw-assets--' + view}>
              {rows.map(item => {
                const key = assetKey(item);
                return (
                  <AssetCard
                    key={key}
                    item={item}
                    cards={coversShown}
                    saving={saving}
                    opening={opening}
                    checked={selected.some(row => assetKey(row) === key)}
                    toggle={checked => setSelected(previous => (checked ? [...previous, item] : previous.filter(row => assetKey(row) !== key)))}
                    projectMenu={menuItems}
                    organize={fields => void organize([item], fields)}
                    openImage={openImage}
                  />
                );
              })}
            </div>
          ) : library ? (
            <Empty
              className="ac-lib-empty"
              image={YUNZHI_BG.emptyStudio}
              description={filters.search ? '没有找到匹配的作品' : filtered ? '没有符合当前筛选的作品' : empty}
            />
          ) : loading && <div className="cw-wait" />}
        </Spin>

        {library && library.total > pageSize && (
          <div className="projects-pagination">
            <Pagination
              current={library.page}
              pageSize={pageSize}
              total={library.total}
              showSizeChanger={false}
              showLessItems
              onChange={page => change({ page })}
            />
          </div>
        )}
      </div>

      <Modal
        open={destination !== null}
        title={'移动 ' + selected.length + ' 件作品'}
        onCancel={() => setDestination(null)}
        confirmLoading={saving}
        okText="移动"
        cancelText="取消"
        okButtonProps={{ disabled: !destination?.trim() || !selected.length }}
        onOk={() => void organize(selected, { folder: destination!.trim() })}
      >
        <AutoComplete
          style={{ width: '100%' }}
          value={destination ?? ''}
          onChange={setDestination}
          options={(library?.folders || []).map(value => ({ value }))}
          filterOption={(input, option) => !!option?.value.includes(input)}
        >
          <Input placeholder="选择文件夹或输入新文件夹名称" aria-label="目标文件夹" maxLength={80} />
        </AutoComplete>
      </Modal>
      {renameDialog}
    </div>
  );
}
