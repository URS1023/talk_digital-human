import { useRef } from 'react';
import { Button, Dropdown, type ButtonProps, type MenuProps } from 'antd';
import { MoreOutlined } from '@ant-design/icons';

// One overflow trigger for secondary item actions. Cards and rows keep at
// most one visible primary action; everything else lives here.
export function MoreMenu({ label, items, disabled, loading, type, size, className }: {
  label: string; items: MenuProps['items']; disabled?: boolean; loading?: boolean; type?: ButtonProps['type']; size?: ButtonProps['size']; className?: string;
}) {
  const trigger = useRef<HTMLButtonElement>(null);
  const restoreTrigger = () => trigger.current?.focus({ preventScroll: true });
  return <Dropdown trigger={['click']} placement="bottomRight" disabled={disabled} menu={{ items }}
    popupRender={menu => <div
      // A dialog opened from the popup should restore focus to the persistent card button.
      onClickCapture={restoreTrigger}
      onKeyDownCapture={event => {
        if (event.key === 'Escape') queueMicrotask(restoreTrigger);
        if (event.key === 'Enter' || event.key === ' ') restoreTrigger();
      }}>{menu}</div>}>
    <Button ref={trigger} className={className} type={type} size={size} aria-label={label} title="更多操作"
      icon={<MoreOutlined aria-hidden />} loading={loading} disabled={disabled} />
  </Dropdown>;
}
