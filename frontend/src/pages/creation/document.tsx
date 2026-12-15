import CreateComposer from '../../components/create-composer';
import type { ApiData } from '../../api';

export default function DocumentPage({ data }: { data: ApiData }) {
  const source = new URLSearchParams(location.search).get('source');
  return <CreateComposer data={{ ...data, initialSourceTab: source === 'url' ? 'url' : 'file' }} />;
}
