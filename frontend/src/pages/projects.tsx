import { useEffect, useState } from 'react';
import { Alert, Button, Input } from 'antd';
import { ArrowRightOutlined, BookOutlined, FilePptOutlined, FolderOpenOutlined, PictureOutlined,
  ReadOutlined, SearchOutlined, StarOutlined, VideoCameraOutlined, FileTextOutlined } from '@ant-design/icons';
import { request } from '../api';
import { navigatePage } from '../navigation';
import { collections, type Collection } from './library/collections';
import './projects.css';

const groups: { title: string; entries: Collection[] }[] = [
  { title: '课件', entries: ['courseware', 'images', 'imports', 'lessons'] },
  { title: '教材与视频', entries: ['textbooks', 'videos'] },
  { title: '查找与整理', entries: ['favorites', 'all'] },
];
const icons = { courseware: FileTextOutlined, images: PictureOutlined, imports: FilePptOutlined,
  lessons: ReadOutlined, textbooks: BookOutlined, videos: VideoCameraOutlined, favorites: StarOutlined, all: FolderOpenOutlined };

export default function Projects() {
  const [counts, setCounts] = useState<Record<string, number>>();
  const [failed, setFailed] = useState(false);
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    setFailed(false);
    void request('/api/workspace/collections', 'GET', undefined, controller.signal).then(data => {
      if (!controller.signal.aborted && data.counts) setCounts(data.counts);
    }).catch(() => { if (!controller.signal.aborted) setFailed(true); });
    return () => controller.abort();
  }, [revision]);

  return <div className="library-index">
    <div className="page-heading"><h1>作品库</h1>
      <Input.Search allowClear role="searchbox" aria-label="搜索全部作品" maxLength={255} placeholder="按标题、主题或编号搜索全部作品"
        enterButton={<Button aria-label="搜索" icon={<SearchOutlined aria-hidden />} />}
        onSearch={value => { if (value.trim()) navigatePage('/library/all?search=' + encodeURIComponent(value.trim())); }} />
    </div>
    {failed && <Alert showIcon type="warning" title="暂时无法获取作品数量，仍可打开各分类"
      action={<Button onClick={() => setRevision(value => value + 1)}>重试</Button>} />}
    {groups.map(group => <section key={group.title} className="library-group">
      <h2>{group.title}</h2>
      <div className="library-links">{group.entries.map(key => {
        const entry = collections[key], Icon = icons[key], count = counts?.[entry.filter];
        return <a className={'library-link library-link--' + key} href={'/library/' + key} key={key}>
          <div className="library-link-top"><span className="library-symbol"><Icon aria-hidden /></span>
            {typeof count === 'number' && <span className="library-count">{count} 件</span>}
            <ArrowRightOutlined aria-hidden /></div>
          <strong>{entry.title}</strong><span className="subtle">{entry.description}</span>
        </a>;
      })}</div>
    </section>)}
  </div>;
}
