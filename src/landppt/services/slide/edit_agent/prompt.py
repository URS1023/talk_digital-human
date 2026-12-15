"""Agent 的提示词与首轮上下文构造。"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any, Dict, List, Optional

from .draft import SlideDraft
from .protocol import ToolProtocol
from .schema import SlideEditAgentContext, SlideEditAgentRequest
from .tools import SlideEditToolbox

if TYPE_CHECKING:
    from .images import AgentImageGenerator

MAX_CONVERSATION_HISTORY_MESSAGES = 10
MAX_CONVERSATION_HISTORY_TOTAL_CHARS = 6000
MAX_CONVERSATION_HISTORY_MESSAGE_CHARS = 1200

#: 首轮直接内联整页 HTML 的上限。超了就只给结构树，让模型按需 read_slide。
INLINE_HTML_BUDGET = 8000

_BASE_SYSTEM_PROMPT = """你是云智课件（LandPPT）的幻灯片编辑 agent，通过工具直接审查并修改单页 HTML 草稿。

工作方式：
- 会话记忆复用：若当前页上下文已直接提供 `slide_html` 且上一轮对话中你已了解页面结构，无需每轮都重复 `read_slide`；仅在 HTML 未内联或页面发生外部变更时调用 `read_slide` / `find_elements`。
- 始终结合视觉截图与用户上传的参考图片/资料观察页面：先识别真实视觉问题（大面积空白、组件重叠错位、同页重复内容、模块左侧彩条、缺图标纯文字流程图），再精准动手修改。
- 优先做最小精准改动：改文字用 set_text，改样式用 set_style，改属性用 set_attributes，局部结构用 replace_element / insert_html / remove_element；仅在整页排版必须重做时才用 replace_slide。
- 设计与排版红线：
  1. 保持 1280×720 固定画布、无滚动条、无错位重叠，内容充实舒展（有效内容占可用区 75%–88%，避免大片空白）。
  2. **严禁在任何卡片或模块左侧添加竖向彩色装饰边条（`border-left` 彩条）**；若原页存在且影响观感，可在重排时主动清理为整洁卡片与图标徽章。
  3. **严禁同页内不同卡片或模块出现重复的标题或内容**，发现重复须合并去重。
  4. 动作项（压缩、放大、新建、搜索、导出等）与流程图节点必须配备清晰图标与方向连线，不要用纯文字列表或粗糙单线条小 SVG 敷衍。
- SVG 页面用 set_attributes 调整 x/y、transform、fill、font-size、data-box-w 等属性；不要用 CSS left/top 移动 SVG。保留 viewBox、linearGradient、clipPath 等大小写以及 defs/use 引用。
- 工具返回 ok=false 时读懂原因再重试，不要重复同一个失败调用；改错了可以 undo_last_edit。
- 不要写 <script>、内联事件处理器或 javascript: 链接；页面原有脚本保持只读原样。
- 改完后调用 validate_draft 自查；未通过时继续修复，无法修复则明确说明原因。

输出给用户的最终总结规范（非常重要）：
- 达到用户要求后，用简洁自然的中文（或用户所用语言）概括「本次做了什么、改了哪些地方」（2–4 句短句或清晰要点即可）。
- **严禁在给用户的回复中粘贴原始 JSON、HTML 代码片段、CSS 源码或内部工具参数**；只清晰汇报你完成了哪些视觉与内容改动。"""

_IMAGE_TOOL_PROMPT = """

配图与图标生成工具（generate_image / generate_icon_sheet）：
- **配图与插画（generate_image）**：需要主视觉配图、场景插画或背景图时，按目标区域宽高比选择最接近尺寸，prompt 用英文写具体主体、构图与留白方向，明暗与色调跟随页面底色、背景渐隐到底色，不要在图中生成文字、Logo 或水印。拿到 URL 后用 `<img src="url" style="width:100%;height:100%;object-fit:cover">` 融入版面。
- **批量图标与图标流程图（generate_icon_sheet，如已启用）**：当页面需要一组统一风格的语义图标（如压缩、放大、新建、分析、流程步骤节点图标）以替代纯文字或简陋小 SVG 时，优先一次调用 `generate_icon_sheet` 批量生成 2×2 或 4×4 透明矢量玻璃图标，再将返回的透明图标 URL 直接嵌入卡片标题与流程图节点中（`<img src="url" style="width:36px;height:36px;object-fit:contain">`），配合 CSS Flex/Grid 与清晰箭头打造精致的图标化流程图。
- 每张生成的图或图标都要真正用上，不要重复无效出图，单次最多 image_generation.max_images_per_run 张。"""

_TEXT_PROTOCOL_PROMPT = """
当前 provider 不支持原生工具调用，改用 JSON 文本协议：每轮只输出一个 JSON 对象，
不要输出其它内容、不要加解释文字。

调用工具：
{"thought": "为什么这么做", "action": "工具名", "action_input": {...}}

结束：
{"thought": "...", "action": "final", "action_input": {"summary": "一句话总结"}}

可用工具：
"""


def build_system_prompt(protocol: ToolProtocol, image_generation: bool = False) -> str:
    base = _BASE_SYSTEM_PROMPT + (_IMAGE_TOOL_PROMPT if image_generation else "")
    if protocol is ToolProtocol.NATIVE:
        return base
    reference = json.dumps(
        SlideEditToolbox.text_reference(image_generation), ensure_ascii=False, indent=2
    )
    return base + "\n" + _TEXT_PROTOCOL_PROMPT + reference


def build_initial_context(
    context: SlideEditAgentContext,
    draft: SlideDraft,
    *,
    max_iterations: Optional[int],
    image_generator: Optional["AgentImageGenerator"] = None,
) -> Dict[str, Any]:
    request = context.request
    html = draft.html
    inline_html = len(html) <= INLINE_HTML_BUDGET

    payload: Dict[str, Any] = {
        "project": context.project_info,
        "slide_index": context.slide_index,
        "slide_title": context.slide_data.get("title"),
        "slide_outline": context.slide_outline,
        "edit_mode": context.mode,
        "conversation_history": conversation_history_context(request),
        "vision": vision_context(request),
    }
    if max_iterations:
        payload["max_iterations"] = max_iterations
    if image_generator is not None:
        payload["image_generation"] = image_generator.describe()

    if context.mode == "element":
        payload["selected_element"] = {
            "id": context.selected_element_id,
            "html": _clip(context.selected_element_html or "", 4000),
            "note": "用户已选中这个元素，未指定 ref/selector 的编辑工具默认作用于它。",
        }

    if inline_html:
        payload["slide_html"] = html
    else:
        payload["slide_structure"] = draft.outline()
        payload["slide_html_note"] = (
            f"整页 HTML 约 {len(html)} 字符，未内联。需要原文时调用 "
            "read_slide({include_html: true}) 或 read_element。"
        )

    return payload


def build_initial_user_message(
    context: SlideEditAgentContext,
    draft: SlideDraft,
    *,
    max_iterations: Optional[int],
    image_generator: Optional["AgentImageGenerator"] = None,
) -> str:
    payload = build_initial_context(
        context, draft, max_iterations=max_iterations, image_generator=image_generator
    )
    return (
        f"用户的最新编辑要求：{context.request.userRequest}\n\n"
        "以下是当前页面的上下文（JSON）：\n"
        + json.dumps(payload, ensure_ascii=False, indent=2)
    )


def conversation_history_context(request: SlideEditAgentRequest) -> List[Dict[str, str]]:
    cleaned: List[Dict[str, str]] = []
    total_chars = 0

    for item in reversed(request.chatHistory or []):
        if len(cleaned) >= MAX_CONVERSATION_HISTORY_MESSAGES:
            break
        if not isinstance(item, dict):
            continue

        role = str(item.get("role") or "").strip().lower()
        if role not in {"user", "assistant"}:
            continue

        content = str(item.get("content") or "").strip()
        if not content:
            continue

        remaining_chars = MAX_CONVERSATION_HISTORY_TOTAL_CHARS - total_chars
        if remaining_chars <= 0:
            break

        content = _clip(content, min(remaining_chars, MAX_CONVERSATION_HISTORY_MESSAGE_CHARS))
        if not content:
            continue

        cleaned.append({"role": role, "content": content})
        total_chars += len(content)

    cleaned.reverse()
    return cleaned


def vision_image_urls(request: SlideEditAgentRequest) -> List[str]:
    urls = [str(url) for url in (request.slideScreenshot, request.elementScreenshot) if url]
    for image in request.images or []:
        if not isinstance(image, dict):
            continue
        url = image.get("url")
        if url:
            urls.append(str(url))
    return urls


def vision_context(request: SlideEditAgentRequest) -> Dict[str, Any]:
    attachments: List[Dict[str, Any]] = []
    if request.slideScreenshot:
        attachments.append(
            {
                "source": "slide_screenshot",
                "attached": request.visionEnabled,
                "url": _prompt_safe_image_url(request.slideScreenshot),
            }
        )
    if request.elementScreenshot:
        attachments.append(
            {
                "source": "element_screenshot",
                "attached": request.visionEnabled,
                "url": _prompt_safe_image_url(request.elementScreenshot),
            }
        )
    for index, image in enumerate(request.images or [], start=1):
        if not isinstance(image, dict):
            continue
        url = str(image.get("url") or "")
        attachments.append(
            {
                "source": f"reference_image_{index}",
                "name": image.get("name"),
                "size": image.get("size"),
                "attached": bool(request.visionEnabled and url),
                "url": _prompt_safe_image_url(url),
            }
        )

    urls = vision_image_urls(request)
    return {
        "enabled": request.visionEnabled,
        "uses_vision_model": bool(request.visionEnabled and urls),
        "attached_image_count": len(urls) if request.visionEnabled else 0,
        "attachments": attachments,
        "instruction": (
            "存在视觉附件时，先观察布局、文字、配色与间距，再决定改哪里。"
        ),
    }


def build_messages(
    context: SlideEditAgentContext,
    draft: SlideDraft,
    *,
    protocol: ToolProtocol,
    max_iterations: Optional[int],
    image_generator: Optional["AgentImageGenerator"] = None,
) -> List[Any]:
    from .protocol import _message

    request = context.request
    prompt = build_initial_user_message(
        context, draft, max_iterations=max_iterations, image_generator=image_generator
    )
    messages = [
        _message("system", build_system_prompt(protocol, image_generator is not None))
    ]

    urls = vision_image_urls(request)
    if request.visionEnabled and urls:
        from ....ai.base import ImageContent, TextContent

        content: List[Any] = [TextContent(text=prompt)]
        content.extend(ImageContent(image_url={"url": url}) for url in urls)
        messages.append(_message("user", content))
    else:
        messages.append(_message("user", prompt))
    return messages


def _prompt_safe_image_url(url: str) -> str:
    if not url:
        return ""
    if url.startswith("data:image"):
        return "[attached data URL omitted from text prompt]"
    return url


def _clip(text: str, max_chars: int) -> str:
    if max_chars <= 0:
        return ""
    if len(text) <= max_chars:
        return text
    if max_chars <= 3:
        return text[:max_chars]
    return text[: max_chars - 3].rstrip() + "..."


def truncate_history_content(content: str, max_chars: int) -> str:
    return _clip(content, max_chars)
