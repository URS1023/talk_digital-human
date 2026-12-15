import { Button } from 'antd';
import ImportPptx from '../../components/courseware/import-pptx';

export default function UploadPage() {
  return <div className="ac-wizard-panel">
    <ImportPptx />
    <div className="ac-wizard-param-bar">
      <span>已经在作品库里？可以直接选择课件制作视频。</span>
      <Button href="/video-studio">选择已有课件</Button>
    </div>
  </div>;
}
