import { useRef, useState } from 'react';
import { Alert, App, Button, Checkbox, Empty, Form, Input, Modal, Select, Space, Switch, Tabs, Tag } from 'antd';
import { PlusOutlined, ReloadOutlined } from '@ant-design/icons';
import { errorText, request, type ApiData } from '../api';
import { useAdminActions } from '../components/admin-data';
import { modalFocus } from '../components/modal-focus';
import { ResourceState, useAdminResource } from './admin-operations';

const templateApi = '/admin/api/operations/templates';
const mediaApi = '/api/digital-human/admin/library/';
const versionStates: Record<string, string> = {
  draft: '待审核', validated: '已校验', published: '已发布', retired: '已停用',
};

function Templates() {
  const state = useAdminResource(templateApi);
  const actions = useAdminActions();
  const decide = (item: ApiData, action: 'approve' | 'disable' | 'default', version?: ApiData) => {
    const title = { approve: '审核通过并启用', disable: '停用模板', default: '设为全站默认' }[action];
    actions.confirm(title, '请确认处理“' + item.template_name + '”' + (version ? ' 第 ' + version.version + ' 版' : '') + '。此操作将影响全站模板目录。', async () => {
      await actions.run(templateApi + '/' + item.id, 'POST', { action, version_id: version?.id });
      actions.message.success('模板状态已更新');
      await state.reload();
    }, action === 'disable');
  };
  return <section>
    <div className="admin-toolbar">
      <Button onClick={state.reload} icon={<ReloadOutlined />} loading={state.loading}>刷新模板</Button>
      <Button disabled={actions.pending} onClick={() => actions.confirm('添加内置模板包', '将内置模板包加入待审核列表，审核成功后才对全站可见。', async () => {
        await actions.run(templateApi + '/builtin', 'POST'); await state.reload();
      })}>添加内置模板包</Button>
    </div>
    <ResourceState state={state} />
    {state.data && !state.data.items.length && <Empty description="暂无系统母版或模板包" />}
    {state.data?.items.map((item: ApiData) => <article className="lp-admin-record" key={item.id}>
      <div>
        <strong>{item.template_name}</strong>
        <p><Tag>{item.template_kind === 'package' ? '模板包' : '母版'}</Tag>
          <Tag color={item.is_active ? 'success' : 'default'}>{item.is_active ? '已启用' : '未启用'}</Tag>
          {item.is_default && <Tag color="processing">全站默认</Tag>}
        </p>
        {item.description && <p>{item.description}</p>}
        {item.versions.map((version: ApiData) => <p key={version.id}>
          第 {version.version} 版 · {versionStates[version.status] || version.status}
          {item.is_active && version.status === 'published' && (
            item.default_version_id === version.id ? <Tag color="processing">快速模式默认</Tag>
              : <Button type="link" disabled={actions.pending} onClick={() => decide(item, 'default', version)}>设为快速模式默认</Button>
          )}
          {version.status !== 'retired' && (!item.is_active || version.status !== 'published') &&
            <Button type="link" disabled={actions.pending} onClick={() => decide(item, 'approve', version)}>校验并审核通过</Button>}
        </p>)}
      </div>
      <Space wrap>
        {!item.is_active && item.template_kind !== 'package' && <Button disabled={actions.pending} onClick={() => decide(item, 'approve')}>审核通过并启用</Button>}
        {item.is_active && !item.is_default && item.template_kind !== 'package' && <Button disabled={actions.pending} onClick={() => decide(item, 'default')}>设为默认</Button>}
        {item.is_active && <Button danger disabled={actions.pending} onClick={() => decide(item, 'disable')}>停用</Button>}
      </Space>
    </article>)}
  </section>;
}

function PublicLibrary({ kind }: { kind: 'avatars' | 'voices' }) {
  const avatars = kind === 'avatars';
  const noun = avatars ? '形象' : '音色';
  const url = mediaApi + kind;
  const state = useAdminResource(url);
  const actions = useAdminActions();
  const { message } = App.useApp();
  const [form] = Form.useForm();
  const [editing, setEditing] = useState<ApiData | null>(null);
  const [voices, setVoices] = useState<ApiData[]>([]);
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);
  const lock = useRef(false);
  const file = useRef<HTMLInputElement>(null);

  async function open(item: ApiData) {
    setError(''); setEditing(item); form.resetFields();
    form.setFieldsValue({ name: item.name, green_screen: !!item.green_screen, default_voice_id: item.default_voice_id || '' });
    if (avatars && item.id) {
      try { setVoices((await request(mediaApi + 'voices')).items); }
      catch { message.warning('公共音色列表暂时无法加载，已保留当前绑定。'); }
    }
  }
  async function save(values: ApiData) {
    if (!editing || lock.current) return;
    lock.current = true; setSaving(true); setError('');
    try {
      if (!editing.id) {
        const source = file.current?.files?.[0];
        if (!source) throw new Error('请选择本地文件');
        const body = new FormData();
        body.append('file', source); body.append('name', values.name.trim()); body.append('authorized', 'true');
        if (!avatars) body.append('ref_text', values.ref_text.trim());
        const response = await fetch(url + '/upload', { method: 'POST', body, credentials: 'same-origin' });
        const result = await response.json().catch(() => ({}));
        if (!response.ok || result.success !== true) throw new Error(errorText(result.detail || result.message || '上传失败'));
      } else {
        await request(url + '/' + encodeURIComponent(editing.id), 'PATCH', {
          name: values.name.trim(),
          ...(avatars ? { green_screen: values.green_screen, default_voice_id: values.default_voice_id || '' } : {}),
        });
      }
      message.success('公共' + noun + '已保存'); setEditing(null); await state.reload();
    } catch (err) { setError((err as Error).message); }
    finally { lock.current = false; setSaving(false); }
  }
  return <section>
    <div className="admin-toolbar">
      <Button type="primary" icon={<PlusOutlined />} onClick={() => void open({})}>添加公共{noun}</Button>
      <Button onClick={state.reload} loading={state.loading}>刷新</Button>
      <Button disabled={actions.pending} onClick={() => actions.confirm('从算力节点同步', '仅在算力节点在线时同步可用素材。已有本地文件会保留。', async () => {
        const result = await actions.run('/api/digital-human/library/sync', 'POST');
        message.info('已导入 ' + result.imported + ' 项，跳过 ' + result.skipped + ' 项，失败 ' + result.failed + ' 项');
        await state.reload();
      })}>同步在线素材</Button>
    </div>
    <ResourceState state={state} />
    {state.data && !state.data.items.length && <Empty description={'暂无公共' + noun} />}
    {state.data?.items.map((item: ApiData) => <article className="lp-admin-record" key={item.id}>
      <div><strong>{item.name}</strong>
        {avatars && <p>{item.media_type === 'video' ? '视频形象' : '照片形象'}{item.green_screen ? ' · 已启用绿幕' : ''}</p>}
        {item.preview_url && <p>{!avatars
          ? <audio controls preload="none" src={item.preview_url} aria-label={'试听' + item.name} />
          : item.media_type === 'video'
            ? <video controls preload="metadata" src={item.video_url} poster={item.preview_url} aria-label={'预览' + item.name} />
            : <img loading="lazy" alt={item.name} src={item.preview_url} />}</p>}
      </div>
      <Space wrap>
        <Button onClick={() => void open(item)}>编辑</Button>
        <Button danger disabled={actions.pending} onClick={() => actions.confirm('移除公共' + noun, '所有创作者都将无法再选择“' + item.name + '”。', async () => {
          await actions.run(url + '/' + encodeURIComponent(item.id), 'DELETE');
          await state.reload();
        }, true)}>移除</Button>
      </Space>
    </article>)}
    <Modal open={!!editing} title={(editing?.id ? '编辑公共' : '添加公共') + noun}
      onCancel={() => { if (!saving) setEditing(null); }} modalRender={modalFocus}
      onOk={form.submit} okText="保存" cancelText="取消" confirmLoading={saving} destroyOnHidden>
      {error && <Alert type="error" title={error} />}
      <Form form={form} layout="vertical" onFinish={save} disabled={saving} preserve={false}>
        <Form.Item label="名称" name="name" rules={[{ required: true, whitespace: true, max: 80 }]}><Input maxLength={80} /></Form.Item>
        {!editing?.id ? <>
          <Form.Item label={avatars ? '上传图片或视频' : '上传录音'} htmlFor="publicMedia">
            <input className="lp-admin-file" type="file" ref={file} id="publicMedia" accept={avatars ? 'image/png,image/jpeg,image/webp,video/mp4,video/quicktime' : '.wav,.mp3'} />
          </Form.Item>
          {!avatars && <Form.Item name="ref_text" label="录音对应文本" rules={[{ required: true, whitespace: true }]}><Input.TextArea rows={3} maxLength={1000} /></Form.Item>}
          <Form.Item name="authorized" valuePropName="checked" rules={[{ validator: (_, checked) => checked ? Promise.resolve() : Promise.reject(new Error('请确认使用授权')) }]}>
            <Checkbox>我已取得授权，允许全站创作者使用此素材</Checkbox>
          </Form.Item>
        </> : avatars && <>
          <Form.Item name="green_screen" label="绿幕抠像" valuePropName="checked"><Switch /></Form.Item>
          <Form.Item name="default_voice_id" label="默认音色"><Select options={[
            { label: '不绑定', value: '' }, ...voices.map(v => ({ value: v.id, label: v.name })),
          ]} /></Form.Item>
        </>}
      </Form>
    </Modal>
  </section>;
}

export default function AdminAssets() {
  return <div className="lp-admin-stack">
    <div className="page-heading"><div><h1>公共资产与模板</h1><p>管理全站可用素材和模板。个人上传的私有资产不会出现在这里。</p></div></div>
    <div className="lp-admin-stat"><Tabs destroyOnHidden items={[
      { key: 'templates', label: '母版与模板包', children: <Templates /> },
      { key: 'avatars', label: '公共形象', children: <PublicLibrary kind="avatars" /> },
      { key: 'voices', label: '公共音色', children: <PublicLibrary kind="voices" /> },
    ]} /></div>
  </div>;
}
