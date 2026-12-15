import { Button } from 'antd';
import { ArrowRightOutlined } from '@ant-design/icons';
import ImportPptx from '../../components/courseware/import-pptx';
import { YUNZHI_ICONS, YunzhiIcon } from '../../components/yunzhi-assets';

export default function UploadPage() {
  return (
    <div className="creation-composer">
      <div className="ac-guide-bubble">
        <YunzhiIcon src={YUNZHI_ICONS.actExportPptx} size={22} />
        <span>上传本地 PPTX 文件，系统会自动保留可见页画面与演讲者备注，直接进入 AI 编辑或配音制片。</span>
      </div>
      <div className="ac-config-card">
        <ImportPptx />
        <div className="creation-composer__footer">
          <span className="creation-composer__hint">已经在「我的课件」中？可以直接前往视频制片工坊生成播讲视频。</span>
          <Button size="large" href="/video-studio" icon={<ArrowRightOutlined />} iconPlacement="end">
            选择已有课件制片
          </Button>
        </div>
      </div>
    </div>
  );
}
