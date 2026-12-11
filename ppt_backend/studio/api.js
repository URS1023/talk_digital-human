const tokenKey = "ppt-studio.token";
export const inPortal = ["/local-ppt/studio/", "/tdh-portal/"].some((prefix) => location.pathname.startsWith(prefix));
let token = sessionStorage.getItem(tokenKey) || "";

export class ApiError extends Error {
  constructor(status, payload) {
    super(payload.message || "服务暂时无法处理此请求");
    this.status = status;
    this.code = payload.code;
  }
}

export function setToken(value) {
  token = value.trim();
  if (token) sessionStorage.setItem(tokenKey, token);
  else sessionStorage.removeItem(tokenKey);
}

export function hasToken() {
  return inPortal || Boolean(token);
}

const messages = {
  unauthorized: "令牌无效或登录已失效，请重新连接工作台。",
  revision_conflict: "项目已在另一处更新。请复制当前改动后重新打开项目。",
  quote_expired: "报价已过期，请重新获取报价。",
  insufficient_credits: "当前额度不足，请减少生成页数。",
  nothing_to_generate: "没有待生成的页面。可以添加新页，或选择重新生成。",
  invalid_project: "请检查标题、页数、资料引用和页面内容。",
  file_too_large: "文件超过 20 MiB，请压缩或拆分后重试。",
  encrypted_pdf: "请先解除 PDF 密码保护，再重新上传。",
  no_readable_text: "未读取到文字。请上传可搜索的 PDF、文档，或粘贴文字。",
  unsupported_file: "请选择工作台支持的文件格式。",
  invalid_file: "文件无法读取，请检查格式后重新上传。",
  invalid_source_reference: "有页面引用了已移除的资料，请重新检查来源。",
  empty_export: "没有可导出的页面，请检查范围和隐藏页。",
  text_overflow: "部分文字超出页面。请先精简内容或拆成两页。",
  model_failed: "大纲模型暂时无法返回结果，请重试或手工编写大纲。",
};

export function describe(error) {
  if (error instanceof ApiError) return messages[error.code] || error.message;
  if (error instanceof TypeError) return "无法连接本地服务，请确认服务正在运行后重试。";
  return error.message || "操作失败，请重试。";
}

export async function api(path, { method = "GET", body, binary = false, stream = false, key, signal } = {}) {
  const url = new URL(path.startsWith("/api/v1/") ? path : "/api/v1" + path, location.origin);
  if (url.origin !== location.origin || !url.pathname.startsWith("/api/v1/")) {
    throw new Error("下载地址无效。");
  }
  const headers = inPortal ? { "X-PPT-Portal": "studio" } : { Authorization: `Bearer ${token}` };
  if (inPortal) url.pathname = url.pathname.replace("/api/v1/", "/local-ppt/studio-api/");
  if (key) headers["Idempotency-Key"] = key;
  if (body !== undefined && !(body instanceof FormData)) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(body);
  }
  const response = await fetch(url, { method, headers, body, signal, cache: "no-store" });
  if (!response.ok) {
    const payload = await response.json().catch(() => ({}));
    if (Array.isArray(payload.detail)) {
      payload.message = "输入不符合格式或长度要求，请检查当前表单。";
    }
    throw new ApiError(response.status, payload);
  }
  if (stream) return response.body;
  return binary ? response.blob() : response.status === 204 ? null : response.json();
}

export function loadTemplateThumbnails(root) {
  for (const image of root.querySelectorAll("img[data-template-preview]")) {
    const id = image.dataset.templatePreview;
    if (inPortal) {
      image.src = "/local-ppt/themes/" + encodeURIComponent(id) + "/cover.png";
      continue;
    }
    api("/templates/" + encodeURIComponent(id) + "/preview", { binary: true })
      .then(blob => {
        if (!image.isConnected) return;
        const url = URL.createObjectURL(blob);
        image.onload = image.onerror = () => URL.revokeObjectURL(url);
        image.src = url;
      }).catch(() => { image.alt += "（预览暂不可用）"; });
  }
}

export async function* jobEvents(id, after) {
  const body = await api(`/jobs/${id}/events?after=${after}`, { stream: true });
  const reader = body.pipeThrough(new TextDecoderStream()).getReader();
  let pending = "";
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) return;
      pending += value;
      let end;
      while ((end = pending.indexOf("\n\n")) >= 0) {
        const block = pending.slice(0, end);
        pending = pending.slice(end + 2);
        const type = block.match(/^event: (.+)$/m)?.[1];
        const data = block.match(/^data: (.+)$/m)?.[1];
        if (type && data) yield { type, data: JSON.parse(data), cursor: Number(block.match(/^id: (\d+)$/m)?.[1] || 0) };
      }
    }
  } finally {
    await reader.cancel();
    reader.releaseLock();
  }
}

export async function upload(file) {
  if (file.size > 20 * 1024 * 1024) throw new ApiError(413, { code: "file_too_large" });
  const body = new FormData();
  body.append("file", file);
  return api("/assets", { method: "POST", body });
}

export function jobFinished(job) {
  return ["completed", "partial", "failed", "cancelled"].includes(job.status);
}
