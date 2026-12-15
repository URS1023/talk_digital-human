import type { ApiData } from '../api';
import TemplatePackages from './template-packages';
export default function PackageLibrary({ data }: { data: ApiData }) {
  return <div className="templates-page"><div className="page-heading"><h1>模板包</h1></div><TemplatePackages admin={!!data.user?.is_admin} /></div>;
}
