# 附录 B · 二轮素材增量分析

> 版本：v0.2 · 日期：2026-12-10 · 分析对象：2026-12-10 14:39–15:04 期间新增/更新的素材
> 关联：`附录/A-抓取数据分析与信息清单.md`（首轮基线） · `README.md`（版本记录）

---

## B.1 素材变化清单

| 素材 | 类型/大小 | 时间 | 说明 |
|---|---|---|---|
| `kejian365.live.har` | HAR · 185,975,292 字节 | 14:39 | 实时抓取（登录态导航、制作入口、课件广场、开放平台等） |
| `kejian365.ppt-flow.har` | HAR · 1,387,201 字节 | 14:59 | PPT 全流程实跑：建题→大纲→生成→编辑→导出 |
| `platform-capture.json` | 记录 · 8,437 字节 | 14:39 | 实点功能与页面采集：15 个产品功能、补充响应 373 条、本轮新增 145 条 |
| `ppt-capture/` | 导出目录 · 671 个文件 | 13:43 | 静态资源与 PPT 页面：assets 654、API 记录 98、幻灯片 14 页、缺失响应体 260 条、大纲 25,554 字符 |
| `ppt-flow/` | 导出目录 · 42 个文件 | 14:47–14:59 | 五页 PPT 实跑证据：`progress.json`、`outline.json`、5 个页面 HTML、`meeting-workflow.pdf`（1,356,324 字节）、页面列表与口播稿 JSON |
| `replay_har.py` | 代码 · 17,219 字节（首轮 9,450） | 15:04 | 支持合并多个 HAR（`--har` 可重复）、`/replay/` 覆盖目录、`/ppt-capture/` 与 `/ppt-flow/` 本地素材服务、PPT 快照恢复（口播稿缓存按保存版本回放） |
| `replay_catalog.py` | 新增代码 | — | 从主 bundle 解析路由声明、Vite 依赖与缺失 chunk，生成覆盖目录 |
| `export_ppt_capture.py` | 新增代码 | — | 把 HAR 中的静态资源、PPT 页面、模板 HTML 与证据索引导出到 `ppt-capture/` |
| `replay-data/` | 重建数据 · index 448KB / bodies 1,130 | 15:00 | 三份 HAR 合并重建索引：路由 1,669 条 |
| `.git` | 版本库 · 初始提交 `e42702b` | 15:04 | 仓库初始化（首轮分析时尚未纳入 Git） |

## B.2 数据指标对比

| 指标 | 首轮（`kejian365.com.har`） | 二轮（三份 HAR 合并） | 变化 |
|---|---|---|---|
| 路由总数 | 1,221 | **1,669** | +448 |
| GET 请求 | 918 | **1,321** | +403 |
| POST 请求 | 303 | **348** | +45 |
| 206 分段响应 | 188 | **240** | +52 |
| 去重 JS 资源 | 272 | **312** | +40 |
| API 路由 | 299 | **361** | +62 |
| 去重 API 端点 | 约 60 | **61** | 新增若干工作流端点 |
| 文件体（bodies） | — | **1,130** | 按内容哈希去重 |
| 域名 | 6 | **6** | 无新增域名 |
| 门户 | 1（tdh-portal） | **5** | 新增 `square-portal`（23 条路由）、`oapi-portal`（12 条）、`pan-portal`（1 条）、`/pages/*`（3 条页面）、根 `/assets/*`（97 条） |

> 统计口径：`replay-data/index.json`（三份 HAR 合并后的 200/206 响应）；根 `/assets/*` 97 条为独立静态站点（广场/官网类）资源。

## B.3 新增产品面（实点记录 + 路由证据）

| 功能面 | 路径 | 证据 | 对规划的影响 |
|---|---|---|---|
| **课件广场** | `/square-portal/`；`/api/square/list` | 独立门户 + 作品流接口：`count=570` 条作品；字段含封面、时长、播放数、点赞数、作者名、发布时间 | 补齐 M11 广场为独立产品面；新增作品发布/审核/运营需求 |
| **开放平台控制台** | `/oapi-portal/#/` | 12 条路由、仪表盘页面；既有 `/openapi` 入口 | 补齐 M18：应用管理、密钥、用量、文档 |
| **AI 互动课** | `/tdh-portal/#/aiEdustudio`；`/api/ai-edu/v1/video/list` | 创作与列表入口；接口返回 `total/page/pageSize/rows`（实点为空） | 规划新增互动课创作/播放（P2），与 M15 培训结合 |
| **试题讲解视频** | 创作方式入口（`workspaceperson` 的"选择创作方式"）；`/api/exam/user/creation/list` | 四种创作方式之一；试题工作区 `/questionSpace` | M05/M15 新增"从试题生成讲解视频"链路 |
| **视频定制** | `/tdh-portal/#/videoCustom`；`videoModal` 组件 | 页面文案"上传视频，轻松定制 / 选择创建方式"，拖放上传 | M05/M06 新增上传视频定制链路 |
| **我的知识库 / 文件管理** | `/tdh-portal/#/fileManager`；`/pan-portal/` | 文件管理入口 + 独立 pan 门户（1 条路由） | M03 资产中心扩展为"知识库/文件"能力 |
| **我的试题** | `/tdh-portal/#/questionSpace` | 试题列表页（实点记录） | M15 题库/试题工作区补全 |
| **邀请有礼（积分商城）** | `/tdh-portal/#/inviteGift` | 页面文案：积分当钱花、积分兑礼品 | M13 由"返利"扩展为积分账户 + 兑换 |
| **智能培训官网（AI 陪练）** | `/pages/companyHome/` | 渲染快照：让每个员工都有专属 AI 陪练教练；培训难在哪；三步开启 AI 陪练；场景推荐 | M15 产品叙事补充：AI 陪练/情景演练 |
| **合作代理 / 企业合作** | `/pages/cooperationAgent/`、`/pages/enterpriseCooperation/` | 页面快照与网络记录 | 营销与渠道规划补充：代理加盟、企业合作页 |
| **创作方式（4 种）** | `workspaceperson` 控件 | 选择创作方式：PPT/文档转视频、AI 一键成片、试题讲解视频、自由创作 | M05/M06 入口与新手引导按 4 方式重排 |

## B.4 新增与补全接口

| 接口 | 方法 | 关键返回/用途 |
|---|---|---|
| `/api/square/list` | POST | 广场作品流：`count=570`；`previewUrl/videoDuration/views/likes/publishTime/userName` |
| `/api/ai-edu/v1/video/list` | POST | 互动课视频列表（`total/page/pageSize/rows`） |
| `/api/train/tdh/opus/list` | POST | 视频作品列表：`taskState/verifyState(未检测出风险)/waterMark/square/partCountTotal/partCountDone/videoUrl/playUrl` |
| `/api/train/tdh/portfolio/list` | POST | 作品集/作品夹列表（实点为空） |
| `/api/train/tdh/human/index/list` | POST | 数字人首页索引（166 条，含收藏、形象类型、效果视频） |
| `/api/exam/user/creation/list` | POST | 用户试题/讲解作品列表（实点为空） |
| `/api/train/ppt/query/content` | POST | ① 单作品完整内容；关键标志：`isLimited/isLocked/isCouponUsed/hasInteractive/illustrationMode/taskStatus/pptType` |
| `/api/train/ppt/query/create/history` | POST | 创作历史：`partCount/processCount/status/taskStatus/previewUrl` |
| `/api/aippt/v1/sse/session/{id}` | GET | PPT 生成事件流会话 |
| `/api/aippt/v1/session/{fileId}` | GET | 会话数据（实点 `data=[]`） |
| `/api/aippt/v1/ppt/{id}/regenerate/last-record/{recordId}` | GET | 单页重新生成的历史记录（实点暂无记录） |
| `/api/aippt/v1/ppt/update-title` | POST | 修改作品标题 |
| `/api/aippt/v1/ppt/{id}/batch-update` | POST | 批量页面更新 |
| `/api/aippt/v1/ppt/export/{exportId}/status` | GET | 导出任务状态 |
| `/api/aippt/v1/pptx/extract-tasks` | POST | PPTX 解析任务 |

**PPT 工作流资产结构（新发现）**：`generate_pages/页面列表$0..$4.json`（逐页内容）、`generate_script/口播稿列表.json`（逐页口播稿），印证"PPT 生成 → 逐页脚本 → 视频课件"的管线；`ppt_template/经典_智蓝商务/` 提供封面页、目录页、章节页、结束页四类 HTML + JPG 缩略图，说明模板以"版式 HTML"为最小单元，可独立预览与复用。

## B.5 PPT 全流程实跑证据（重要）

来源：`ppt-flow/progress.json`、`outline.json`、`outline-initial.json`、`meeting-workflow.pdf`。

| 步骤 | 记录事实 |
|---|---|
| 主题输入 | "高效团队会议：从会前准备到会后跟进"；要求中文、约 6 页、简洁商务风、原创示例 |
| 大纲生成 | 6 页、中文、"简洁"、少图；大纲可编辑，检测到 6 个页面控件 |
| 计费预估 | 6 页预估 **54 算力点**；确认后按 54 点生成 |
| 页面调整 | 因余额不足精简为 5 页（移除"常见误区避坑指南"） |
| 重新预估 | 5 页预估 **46 算力点** |
| 生成完成 | 状态 `completed`，进度 100%，无失败页 |
| 手工编辑 | 修改封面演讲稿（"会后 24 小时内把结论、责任人和截止时间写进共享清单"），刷新后编辑仍持久化 |
| 导出 PDF | 成功，`meeting-workflow.pdf` 1,356,324 字节，5 页 |
| 导出 PPTX | **会员专属**（页面显示"PPTX 文档 / 会员专属"） |

**推论**：
1. 计费约 **9 算力点/页**（6 页 54、5 页 46，差值 8–9 点/页），存在页数与深度的组合系数；正式计费表需运营确认。
2. **PDF 免费、可编辑 PPTX 为会员权益**——付费点设计明确。
3. 编辑持久化、刷新恢复通过验证，可作为 M03 自动保存与 M04 编辑链路的验收基准。
4. 渲染作品带质量检测状态（`verifyDesc`："未检测出风险"）与 `waterMark` 标志，印证 M21。

## B.6 规则修正与补充（以抓取文案为准）

| 项 | 首轮假设/未记录 | 二轮实测 | 修订动作 |
|---|---|---|---|
| 文档导入大小 | 暂定 100MB | 上传文档（.pdf/.docx/.txt）**单文件 ≤ 20MB** | PRD-002 M07 修正 |
| 排版美化 | 未记录 | 支持 .pdf/.ppt，**≤ 50MB、≤ 50 页** | 新增需求 |
| PPT 导入 | 未记录 | PPT/PDF/Word **≤ 100MB**；特殊字体建议 PDF | 补充到 M05 |
| 导出权益 | 按会员等级（模糊） | **PDF 免费；PPTX 会员专属** | 明确 M04-06 验收 |
| 创作方式 | 4 大类模块 | 实际 4 种：PPT/文档转视频、AI 一键成片、试题讲解视频、自由创作 | M02/M05/M06 入口调整 |
| 广场规模 | 仅链接分享/广场概念 | 570 条作品，独立门户 `/square-portal/` | M11 升级为独立产品面 |
| 作品质量状态 | 未记录 | `verifyState=1`（未检测出风险）、`waterMark=1`、`square=0` | M21 质检/水印补充 |

## B.7 对规划文档的修订对照

| 文档 | 修订 |
|---|---|
| `需求文档/02-功能需求规格说明书.md` | 新增 §5「二轮素材补充需求」：14 条需求（上传约束、排版美化、单页重生成记录、标题/批量更新、试题讲解视频、视频定制、模板页资产、课件广场、积分商城、AI 互动课、知识库、开放平台控制台等） |
| `界面设计文档/01-页面总谱与关键页面设计.md` | 新增 §5：7 个页面（PG-21 视频定制、PG-22 AI 互动课、PG-23 我的试题、PG-24 我的知识库、PG-25 课件广场、PG-26 开放平台控制台、PG-27 营销快照页） |
| `UX文档/01-信息架构与用户旅程.md` | 新增 §5：IA 增加课件广场/开放平台/积分商城/知识库/试题/AI 互动课；补充"广场发现→学习"旅程 |
| `附录/A` | 更新统计口径与门户清单；补充二轮说明 |
| `README.md` | 文档地图新增附录 B；版本记录 v0.2 |

## B.8 置信度与待确认

| 结论 | 置信度 | 依据 |
|---|---|---|
| 新增门户与路由 | 高 | index.json 直接统计 |
| 4 种创作方式、上传限制、导出权益 | 高 | platform-capture.json 控件文案 + PPT 实跑 |
| 课件广场规模与字段 | 高 | `/api/square/list` 返回 `count=570` + 样本字段 |
| 计费约 9 点/页 | 中 | 两个样本点（54/46），公式未确认 |
| AI 互动课形态 | 低 | 接口与页面存在，但列表为空，未见创作详情 |
| 视频定制完整流程 | 低 | 仅见上传与创建方式入口 |
| 积分商城规则 | 中 | 页面文案（积分当钱花/兑礼品），规则未捕获 |

**待确认**：260 条缺失响应体（多为流式/无体响应）、两次采集均记录 `eventBufferGap: true`（事件缓冲存在缺口）；广场仅 1 条样本；口播稿 JSON 是否覆盖全部页面；`/api/train/ppt/query/content` 中 `isLocked/isLimited` 的权益语义；开放平台控制台的具体功能模块。

## B.9 复现命令

```bash
python replay_har.py --extract                                  # 合并重建索引
python replay_har.py --har kejian365.live.har --har kejian365.ppt-flow.har --extract
python export_ppt_capture.py                                    # 导出 PPT 素材/页面/证据
python -X utf8 replay_har.py --port 8080                        # 本地回放
# 访问：/tdh-portal/（创作空间）、/replay/（路由覆盖目录）、
#       /ppt-capture/（PPT 成片/模板/大纲）、/ppt-flow/（五页实跑与 PDF）
```

## 版本记录

| 版本 | 日期 | 变更 |
|---|---|---|
| v0.2 | 2026-12-10 | 初版：二轮素材变化、指标对比、新增产品面、接口与实跑证据、规则修订、文档修订对照 |
