import CreateComposer from '../../components/create-composer';
import type { ApiData } from '../../api';

export default function TopicPage({ data }: { data: ApiData }) {
  return <CreateComposer data={{ ...data, initialSourceTab: 'manual' }} />;
}
