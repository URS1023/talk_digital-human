import type { ApiData } from '../api';
import { YUNZHI_BG, YUNZHI_ICONS, YunzhiIcon } from '../components/yunzhi-assets';
import TemplatePackages from './template-packages';

export default function PackageLibrary({ data }: { data: ApiData }) {
  return (
    <div className="templates-page">
      <header className="ac-module-banner" style={{ backgroundImage: `url(${YUNZHI_BG.moduleTemplates})` }}>
        <div className="ac-module-banner__lead">
          <div className="ac-module-banner__badge">
            <YunzhiIcon src={YUNZHI_ICONS.wizPackage} size={38} />
          </div>
          <div className="ac-module-banner__copy">
            <h1>模板包</h1>
            <p>导入、预览与发布成套企业母版模板包，支持快速模式统一版式批量生成。</p>
          </div>
        </div>
      </header>
      <TemplatePackages admin={!!data.user?.is_admin} />
    </div>
  );
}
