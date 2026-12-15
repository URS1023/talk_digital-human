import { useEffect, useState } from 'react';
import { Button } from 'antd';

export function useResourceSearch() {
  const [search, setSearch] = useState(() => new URLSearchParams(location.search).get('q') || '');
  const [query, setQuery] = useState(search);
  useEffect(() => {
    const timer = window.setTimeout(() => setQuery(search), 200);
    return () => window.clearTimeout(timer);
  }, [search]);
  useEffect(() => {
    const url = new URL(location.href);
    if (query) url.searchParams.set('q', query);
    else url.searchParams.delete('q');
    history.replaceState(history.state, '', url);
  }, [query]);
  return { search, setSearch, query, setQuery };
}

export function ResourceReturn({ project }: { project: string }) {
  if (!project) return <Button href="/projects">打开项目</Button>;
  const base = '/projects/' + encodeURIComponent(project);
  const slide = new URLSearchParams(location.search).get('slide');
  return slide ? <Button href={base + '/edit?slide=' + encodeURIComponent(slide)}>返回课件</Button>
    : <Button href={base}>返回项目</Button>;
}
