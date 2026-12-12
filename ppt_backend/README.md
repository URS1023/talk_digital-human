# PPT 制作后端

本地服务实现从项目创建、资料导入和大纲生成，到逐页编辑、校验和交付文件的流程。项目、历史版本、任务、导出记录和额度流水存入 SQLite，上传与生成的文件存入同一数据目录。

## 启动与登录

使用 Python 3.11 或更新版本，在仓库根目录执行。

```powershell
python -m pip install -r requirements-ppt.txt
.\start_local.ps1
```

在 [本地创作空间](http://127.0.0.1:8080/) 点击「PPT制作」。原页面的上传、大纲、模板、编辑和下载请求由本地适配器转给 PPT API，新作品也会显示在「我的PPT」。本地门户会自动使用本机工作区，每页消耗一个本地试验点。

在 [PPT 工作区管理](http://127.0.0.1:8080/manage/) 输入本地访问令牌后，可筛选大纲、逐页生成和导出任务，查看错误与进度，取消尚未结束的任务，搜索作品、下载历史产物和新建及预览模板。新增模板可在原创作页的「我的模版」中选择。

可从 [独立 PPT 工作台](http://127.0.0.1:8010/studio/) 直接访问 API 的创作界面。此入口使用 `.ppt-backend-data/local-token.txt` 中的单行访问令牌，令牌保存在当前浏览器标签页的会话中。

如需单独检查接口，打开 [Swagger](http://127.0.0.1:8010/docs) 并在 **Authorize** 中填入同一令牌。使用其他客户端时发送 `Authorization: Bearer <token>`。

`PPT_DATA_DIR` 可指定数据目录。需要两套独立测试组织时，可设置环境变量 `PPT_WORKSPACE_TOKENS`，值为把高熵 token 映射到组织名的 JSON 对象。不同组织的项目、资产、模板、任务、下载和流水隔离。原型以本地可信操作者为使用者，企业部署的个人账号、SSO、协作者角色及正式支付由后续服务接入。

## 用接口完成一份 PPT

所有路径以 `/api/v1` 开头。编辑时带上项目最新的 `revision`。历史版本继续可读，导出可指定已有版本。更改项目后，旧报价不能确认。任务状态可轮询，也可从 SSE 的最后事件序号恢复。

| 步骤 | 调用 | 主要参数或结果 |
|---|---|---|
| 资料与图 | `POST /assets` | Multipart 的 `file`，返回资产 ID、原文位置、解析警告。PDF 选用 OCR 时传 `?ocr_language=chi_sim+eng` |
| 模板 | `GET /templates`、`POST /templates` | 内置三套，或新增组织配色与字体方案 |
| 项目 | `POST /projects` | `title`、`topic`、`page_count`、`language`、`audience`、`depth`、`requirements`、`source_ids` 或 `source_text`、`template_id` |
| 生成大纲 | `POST /projects/{id}/outline-jobs` | `{"revision":1}`，重做时加 `"replace":true` |
| 修改与排序大纲 | `PATCH /projects/{id}` | 传 `revision` 与完整 `outline`，按数组顺序保存，保留已有页 ID |
| 确认逐页生成 | `POST /projects/{id}/generation-quotes` 再 `POST /projects/{id}/generation-jobs` | 报价传 `revision`，可用 `page_ids` 选页。确认传 `quote_id`。重复提交一个报价返回同一任务 |
| 编辑成片 | `PATCH /projects/{id}` | 传 `revision` 与完整 `slides`。支持标题、副标题、要点、讲稿、隐藏、页序、图片替代文本、原生表格或原生图表 |
| 预览与检查 | `GET /projects/{id}/slides/{slide_id}/preview`、`GET /projects/{id}/checks` | 单页 PNG，或页级文本尺寸、溢出、空内容和替代文本提示 |
| 导出 | `POST /projects/{id}/exports` | `{"revision":4,"format":"pptx"}`。亦支持 `pdf`、`png`（ZIP）及 `notes`（UTF-8）。可指定 `page_ids`、`include_hidden`、`include_notes` |
| 任务与下载 | `GET /jobs/{id}`、`GET /jobs/{id}/events`、`GET /jobs/{id}/download` | SSE 接受 `Last-Event-ID` 或 `?after=序号`。导出任务成功才可下载文件 |
| 恢复 | `GET /projects/{id}/revisions`、`POST /projects/{id}/revisions/{version}/restore` | 查看旧修订，恢复生成新修订。项目回收站查询用 `GET /projects?trash=true` |

上传以 20 MiB 为上限，支持 UTF-8 TXT/Markdown、PDF、DOCX、PPTX 和 PNG/JPEG/WebP。PPTX 也可通过 `POST /projects/{id}/import-pptx?asset_id=...` 把文字、表格文字及讲稿重新构建成可编辑页面。原文件会留存，原版复杂排版、图表对象、宏及动画的往返保真属于额外能力。OCR 选项由已配置 Tesseract 语言库提供，普通文字提取可独立使用。

轮询任务直到 `completed`、`partial`、`failed` 或 `cancelled`。失败页在 `result.failed` 中带页 ID 和原因，修正后可拿这些 ID 重新报价。重生成现有页用 `replace: true`，会用大纲重建所选页的标题、要点和讲稿，保留已有媒体和副标题。用 `POST /jobs/{id}/cancel` 取消任务。生成使用每个组织 1,000 点本地试验额度，每页预占 1 点并按成功提交的页结算。导出与大纲任务支持 `Idempotency-Key`。

检测到 OpenCode Go 配置时，启动脚本优先使用 `deepseek-v4.1-flash`。模型请求尚未产生正文且 DeepSeek 接口暂不可用时，系统尝试目录中已核实零费率的 `subq-savant-1.4-free`。可通过 `OPENCODE_GO_API_KEY` 指定已有凭据，或通过 `PPT_OPENCODE_GO_PROFILE` 选择现有 OpenCode 配置中的凭据项。可用 `PPT_MODEL_NAME=subq-savant-1.4-free` 显式使用免费模型。

要通过现有 OpenCode CLI 使用 Zen 免费模型，可指定 `PPT_MODEL_PROVIDER=opencode`。本机 CLI 路径可配置在数据目录的 `opencode-path.txt`，也可用 `PPT_OPENCODE_BIN` 指定。额度错误会出现在页面和任务详情中。启动脚本只启动页面和 API。

也支持使用 `PPT_MODEL_URL`、`PPT_MODEL_NAME` 和可选的 `PPT_MODEL_KEY` 连接 Chat Completions 兼容接口。网页流式展示当前页的正文、讲稿和规划，结构校验通过后再保存页面。选中页的 AI 编辑也走同一条流式生成链路。导出完成后，文件由本地后台分块传输。使用远程 AI 时，模型会接收主题、说明和相关资料摘录。

版式根据内容选用图文分栏、步骤、对照或重点版，网页编辑器和两个导出格式共用版面位置。正文采用浅色底，主题颜色用于重点和图表。上传带图片的 DOCX 时，系统可提取尺寸合适的配图。在开启配图的项目中，优先用一张匹配资料的图片做封面，其他图片按页分配。对于资料中的同单位两列表格，匹配到相关内容页时保留原始类别、数值、单位和来源，并导出为可编辑的 PPTX 图表。未配置模型时仍可使用本地规则完成整个流程。

## 生图转可编辑 PPT

从 [8080 的生图创作入口](http://127.0.0.1:8080/local-ppt) 进入。门户沿用原来的大纲、报价、逐页生成、修改、下载和任务事件接口。项目使用 `generation_mode=image` 启用新版排版，普通 PPT 制作和已有作品继续使用原有的编辑、播放和导出流程。

首次安装在项目的 Python 环境执行 `python -m playwright install chromium`。后端也会尝试使用本机的 Chrome 和 Edge。启动脚本会复用健康的服务，更新后端代码或配置后需重启 8010 服务。

1. 大纲模型为各页指定构图。按整份演示文稿统一颜色、字号、配图数量和风格，再并发生成各页的内容块、区域分布和讲稿。
2. 服务端将结构化结果转换为 HTML 和 CSS，原编辑器通过 `draft` 事件显示草稿。离线浏览器实测换行和边界，再转换成原系统的文本框、图形、图片、表格和图表。通过 `page` 事件返回定稿。
3. 有图页面优先使用已有素材。生成新图需配置 `AIPAIS_API_KEY` 或本机已保存的凭据，外部模型费用与工作区试验点分别计算。修改文字时默认保留已有配图。
4. 每页排版后检查越界、文字重叠、可读性和图片加载。部分带单位的数字及图表数值会与资料比对，业务含义仍需人工核实。系统最多再请求模型修改一次。任务结果中的 `layout_reviews` 可查看各页采用的布局、重试和审稿状态。

截图审稿是可选功能。启用后，会将单页截图、标题和决策说明发给指定的视觉模型。请使用允许处理这些内容的服务，并在启动后端前设置 `PPT_VISION_URL`（完整的 `/chat/completions` 地址）、`PPT_VISION_MODEL` 及 `PPT_VISION_KEY`。未配置时状态为 `unconfigured`，仍会执行浏览器和几何检查。如果浏览器在首次排版时不可用，允许配图的项目可以回退到旧版生图流程，任务结果会标明 `legacy`。

## PPT 生成技能

在生成大纲前选择创作技能，用于控制故事线、证据组织和每页写法。服务先规划整套标题和页面角色，再逐页发送核心判断、内容要点、图表或版式建议、来源、讲稿提示和转场。大纲确认后另选模板，也可以选择「不使用模板」自动排版。管理端记录所用的创作技能和模板来源。

本地库有 16 套原生 PPTX，预览来自实际样稿渲染。宽屏生成沿用所选文稿的母版、原生图形和文本框，编辑后可导出可编辑 PPTX 或 PDF。后台模板页可以单独下载每套样稿。

- **GordenPPTSkill** 有 3 套。使用原技能的 `build_pptx.py` 和内置素材制作企业经营、系统分层和生命周期样稿。原作者限制内置模板素材用于个人学习与研究。 [GordenPPTSkill 模板许可](https://github.com/GordenSun/GordenPPTSkill/blob/main/NOTICE.md)
- **PPT Master** 有 3 套。使用官方工作区导出架构、决策报告和通栏图文母版。 [PPT Master](https://github.com/hugohe3/ppt-master)
- **PengyuyanPPT** 有 3 套。依据技能的咨询蓝图和配色参考，制作证据分析、方案矩阵和实施路线图。 [PengyuyanPPT](https://github.com/GZPengyuyan/PengyuyanPPT)
- **CyberPPT** 有 3 套。依据技能的高密度配色参考和证据结构，制作数据决策、技术治理和董事会审议版。 [CyberPPT](https://github.com/crazyykhllc-bit/CyberPPT)
- **LandPPT** 有 2 套。使用它的原版 HTML 模板和 DOM 导出器制作科技风、书卷风课件。 [LandPPT](https://github.com/sligter/LandPPT)
- **Presentations** 有 2 套。用内置演示文稿工具制作带原生图表的运营审阅稿及管理方案比较稿。

逐页检查覆盖字号、对比度、文字重叠、画布边界、重复标题、重复要点和缺少讲稿。生成页文字较密时会比较宽版式，保留更易读的方案。PPTX 和 PDF 在发布下载前重新打开并核对页数。

## 联网搜索与页数

通过 `PPT_METASO_API_KEY` 或本机数据目录下的 `metaso-key.txt` 配置秘塔。主题创作在编写大纲前搜索主题，上传资料创作默认使用提供的文档。搜索结果以摘要和出处供模型引用，可点击的引用会进入网页、PPTX 和 PDF。后台可查看检索结果数量及错误信息。单独检索可用带工作区令牌的 `GET /api/v1/research?q=主题`。

8080 创作页的「精简」「标准」「长篇」分别对应 10、20、30 页。自定义页数按 1 至 50 页校验，生成前会核对提交的大纲数量。

## 验证

### 数字人讲解视频

启动脚本默认连接局域网的 Digital Human Studio `http://192.168.1.229:8600`，可用 `PPT_AVATAR_URL` 改写。使用 `uvicorn` 直接启动时须显式设置该变量。视频 worker 需要 PATH 中的 FFmpeg（含 libass）和 ffprobe。

从 [8080 创作门户](http://127.0.0.1:8080/) 点击「数字人专区」进入工作室，可以查看 Qwen 3 TTS 和 QuickTalk HD、选用或上传形象、试听或添加音色。录音样本需要填写原文。从「我的视频」可选已有 PPT，也可以从 PPT 编辑页点击「生成讲解视频」进入当前 PPT。选择当前页或全部可见页。所选页必须有讲稿，选择绿幕形象时默认应用抠像。工作台提供任务进度、重试与 1080p MP4 播放下载。

视频任务固定到提交时的 PPT 版本，逐页处理。两套 worker 分别处理视频及普通 PPT 作业。已有成功片段在重试时复用。提交接口为 `POST /api/v1/projects/{id}/video-jobs`，复用 `/api/v1/jobs/{id}`、`/events` 和 `/download`。自定义素材在工作台内按上传工作区显示，Digital Human Studio 应放在受控内网。

### PPT 流程测试

```powershell
python -m unittest discover -s tests -v
```

测试覆盖 DOCX 和图片导入、两组织隔离、重复确认、SSE、编辑冲突、版本恢复，以及 PPTX、PDF、PNG 和讲稿下载。PPTX 测试验证真实文字对象、表格、图表与讲稿，并重新编辑及保存文件。部署的办公软件和字体组合需要以目标版本完成兼容验收。

启动本地服务后，可运行下列网页验收。Playwright 会在当前工作区创建一份测试项目，并把浏览器下载和工作台截图保存到 `.ppt-backend-data/前端验收/`。可通过 `--base-url`、`--token-file`、`--output` 切到独立测试工作区。

```powershell
python -m pip install playwright
python -m playwright install chromium
python tests/portal_e2e.py
python tests/portal_e2e.py --model subq-savant-1.4-free
python tests/studio_e2e.py
```
