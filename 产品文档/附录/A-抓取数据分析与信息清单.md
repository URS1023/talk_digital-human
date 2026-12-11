# 附录 A · 抓取数据分析与信息清单

> 版本：v0.1 · 2026-12-10 · 状态：记录稿
> 用途：记录基线平台（kejian365.com / tdh-portal / "课件帮"）的抓取事实，作为需求与设计文档的**事实依据**；所有推断均标注来源或置信度。
> 隐私说明：本清单不包含任何真实用户姓名、手机号、身份证号等个人信息；抓取样本中的用户标识已省略或泛化。
> 更新说明：二轮素材（2026-12-10）已合并，统计更新至 1,669 条路由；增量分析见 `附录/B-二轮素材增量分析.md`。

---

## A.1 抓取方法与数据概况

| 项 | 值 |
|---|---|
| 数据来源 | 浏览器 HAR 三份合并：`kejian365.com.har`（约 232MB）、`kejian365.live.har`（约 177MB）、`kejian365.ppt-flow.har`（约 1.3MB）；二轮增量见附录 B |
| 抽取工具 | `replay_har.py`（支持 `--har` 合并多份抓取；抽取 200/206 响应并按内容哈希去重） |
| 抽取产物 | `replay-data/index.json`（路由清单）+ `replay-data/bodies/`（去重响应体，1,130 个文件） |
| 路由总数 | 1,669 条（首轮 1,221；二轮合并后 1,669） |
| API 路由 | 361 条（去重端点 61 个） |
| 域名 | 6 个：`kejian365.com`、`chatfiles.tydiczt.com`、`nbchat-prod.oss-cn-beijing.aliyuncs.com`、阿里云日志/RUM 域名、`res.wx.qq.com` |
| 前端资源 | 312 个 JS chunk（Vue 3 + Element Plus 风格组件 + Lucide 图标）、多套门户 CSS |
| 平台标识 | 标题「课件帮-智能数字人视频课件一站式创作平台」；描述「AIGC 智能课件创作平台，3 步即可完成视频创作」；关键词：PPT 转视频、文本资料转视频、虚拟教师、AIGC 数字人视频课件、智能出题、智能考核 |

页面入口：`/tdh-portal/`（登录渠道参数 `loginChannel=land`），本地回放：

```bash
python replay_har.py            # http://127.0.0.1:8080/tdh-portal/
python replay_har.py --extract  # 重建索引
```

## A.2 路由与业务域分布（抓取事实）

| 前缀 | 条数 | 推断业务域 |
|---|---|---|
| `/_har/chatfiles.tydiczt.com` | 602 | 媒体/素材 CDN（视频、封面、数字人图） |
| `/tdh-portal/assets` | 499 | 前端静态资源 |
| `/api/aippt` | 112 | AI PPT 生成、会话、导出、页级 QA |
| `/api/user` | 94 | 用户、消息、余额、VIP、设置 |
| `/api/train` | 73 | 课件创作、模板、数字人、作品 |
| `/api/admin` | 66 | 管理后台（字典/租户/角色/审核/日志） |
| 阿里云 RUM/日志 | 62 | 前端监控与行为上报 |
| `/square-portal/assets` | 21 | 课件广场静态资源 |
| `/oapi-portal/assets` | 9 | 开放平台控制台资源 |
| `/api/square` | 4 | 课件广场作品流 |
| `/tdh-portal`（HTML/图标） | 2 | 应用壳与 loading 图标 |
| `/pan-portal` | 1 | 知识库/网盘门户 |
| `/pages/*` | 3 | 智能培训、合作代理、企业合作页面快照 |
| 根 `/assets/*` | 97 | 独立站点静态资源 |

## A.3 关键 API 清单（按域）

### A.3.1 认证与用户

`/user/auth/login`、`/user/auth/logout`、`/user/auth/switch/tenant`、`/user/auth/login_check`、`/user/auth/suyan/login_check`、`/user/regist`、`/user/bind/phone`、`/user/sms/send`、`/user/account/update`、`/user/account/remove`、`/user/change/password`、`/user/info`、`/user/settings/save`、`/user/settings/bindcode/check`、`/user/wx/urllink/generate`、`/user/wx/scheme`、`/user/wx/qrcode`、`/auth/public-key`。

### A.3.2 消息与计费

`/user/msg/list`、`/user/msg/info`、`/user/msg/readAll`、`/user/msg/popup`、`/user/msg/tpInfo`、`/user/trade/balance/info`、`/user/trade/balance/deduct`、`/user/vip/trial/info`、`/user/vip/rights/query_self`、`/user/vip/rights/free`、`/user/vip/subscript/info`、`/user/vip/dou/recharge/list`、`/user/vip/dou/enterprise/recharge/list`。

### A.3.3 支付与订单

`/pay/goods/spu/list`、`/pay/goods/order/cache`、`/pay/goods/order/h5`、`/pay/order/query`、`/pay/order/paymid/info`、`/pay/order/paymid/update`、`/pay/order/user/order_list`、`/pay/promotion/price`、`/pay/subscription/cancel`、`/pay/invoice/user/apply`、`/pay/invoice/user/order_price`、`/pay/invoice/title/info`、`/pay/oversea/goods/order/cache`、`/wxPay`（页面）。

### A.3.4 AI PPT

`/aippt/v1/task/create`、`/aippt/v1/generate/outline/stream`、`/aippt/v1/ppt/{pptId}`、`/aippt/v1/ppt/{pptId}/status`、`/aippt/v1/ppt/{pptId}/qa`、`/aippt/v1/ppt/export`、`/aippt/v1/pptx/extract-html`、`/html-convert/v1/convert`。

### A.3.5 课件/视频创作（train/tdh）

`/train/ppt/query`、`/train/ppt/save`、`/train/ppt/theme/query`、`/train/ppt/layout/query`、`/train/ppt/copy/history`、`/train/tdh/template/list`、`/train/tdh/index/templates`、`/train/tdh/index/humans`、`/train/tdh/human/list`、`/train/tdh/anchor/list`、`/train/tdh/font/list`、`/train/tdh/subtitle/style/list`、`/train/tdh/draft/save`、`/train/tdh/draft/list`、`/train/tdh/draft/admin_list`、`/train/tdh/opus/list`、`/train/tdh/opus/delete`、`/train/tdh/opus/batch/delete`、`/train/tdh/opus/update`、`/train/tdh/anchor/update`、`/train/tdh/config`、`/train/tdh/task/stop`、`/train/tdh/creation/export_docx`、`/train/rp/op/save`、`/train/outer/resource/get`、`/train/outer/resource/save`、`/train/trajectory/analyze`。

### A.3.6 AI 视频（aigc）

`/aigc/video/session/info`、`/aigc/video/session/list`、`/aigc/video/session/update`、`/aigc/video/template/list`。

### A.3.7 音频与字幕

`/audio/v1/tts`、`/audio/v1/subtitles_update`、`/train/utils/doubao/image2image`、`/ai-edu/v1/video/import`、`/ai-edu/v1/video/url/download`、`/doctool/upload/parsing`。

### A.3.8 数字人定制与商品

`/train/tdh_customize/start`、`/train/tdh_customize/create_order`、`/train/tdh_customize/order_info`、`/train/tdh_customize/order_list`、`/train/tdh_customize/confirm_order`、`/train/tdh_customize/update`、`/train/tdh_customize/update/view_time`、`/train/tdh_customize/share/update`、`/train/tdh_customize/admin_list`、`/pay/goods/tdh_customize/price`、`/pay/goods/tdh_customize/qr_create`、`/pay/goods/tdh_customize/order_query`。

### A.3.9 企业/租户/组织/权限（admin）

`/admin/tenant/info`、`/admin/tenant/management/platform/info`、`/admin/tenant/user-tenants`、`/admin/tenant/users`、`/admin/tenant/user/info`、`/admin/tenant/user/update`、`/admin/tenant/user/remove`、`/admin/tenant/user/balance`、`/admin/tenant/user/limit`、`/admin/tenant/invite/create`、`/admin/tenant/invite/user/add`、`/admin/dept/info`、`/admin/dept/user/info`、`/admin/dept/user/update`、`/admin/sys/role/tenants`、`/admin/sys/role/select_list`、`/admin/post/list`、`/admin/sys/category/tree`、`/admin/sys/user/star/save`、`/admin/sys/user/star/delete`、`/admin/sys/update_log/new`。

### A.3.10 内容审核与运营

`/admin/upvote/report/list`、`/admin/report/save`、`/admin/dict/list`、`/admin/public/setting/info`、`/admin/platform/template/mergedConfigByTenant`、`/admin/temp/resource/info`、`/admin/temp/resource/save`、`/admin/talk/msg`、`/admin/user/enterprise/query`、`/admin/user/enterprise/save`、`/admin/user/operate/save`、`/admin/user/portrait/info`、`/admin/user/portrait/timeline`、`/admin/rp/ppt/analysis/usage/save`、`/admin/sls/rum/list`、`/admin/baidu/dataConversionCallback`、`/admin/qihu/dataConversionCallback`。

### A.3.11 文件与资源

`/admin/file/upload`、`/admin/file/batch/download`、`/admin/file/svg/upload`、`/admin/file/pre_put/create`、`/admin/file/pre_put/ok`、`/admin/file/pre_get/create`、`/admin/temp/resource/*`。

### A.3.12 培训/考试/课程（页面与接口线索）

页面：`/enterpriseTrain`、`/pcCourseManagement`、`/curriculumManagement`、`/curriculumEdit`、`/pcExamManagement`、`/pcExamDetail/:type/:courseId`、`/examPaperEdit`、`/examPaperView`、`/examStudentPaper`、`/aiExamManage`、`/aiQuestionBank`、`/pcStudyTask`、`/pcStudyTaskAnalysis`、`/taskCompleteManagement`、`/pcCertificateManageList`、`/pcCertificateStatisticsList`、`/pcPracticeManagement`、`/pcStudentManagement`、`/pcOrgManagement`、`/pcExemptionWhiteList`、`/pcAnalysis`、`/pcCourseAnalysis`、`/pcExamScoreManagementStudent`、`/pcExamScoreManagementCourse`。
接口：`/train/course/section/videos/list`、`/train/creation_admin/tdh/list`、`/train/creation_admin/ppt/list`。

### A.3.13 开放与集成线索

`/openapi`（页面）、`/oneberryTdh/sso`、`/oneberryExam/sso`、`/oneberryAIPpt/sso`、`/matchSyCloud`、`/matchECloud`、`/admin/baidu/dataConversionCallback`、`/admin/qihu/dataConversionCallback`。

## A.4 页面路由线索（关键页面）

| 类别 | 页面路由 |
|---|---|
| 工作台 | `/workspaceMyPpt`、`/workspaceperson`、`/workspacevthird`、`/myWorks`、`/myDrafts`、`/fileManager`、`/videoList` |
| 创作 | `/createSpace`、`/createSpaceNew`、`/createSpaceOld`、`/pptGenSyllabus`、`/pptGenView`、`/pptGenPreView`、`/pptGenerateHomeNext`、`/pptThemeStyle`、`/pptThemeTemplateEdit`、`/customPPTTemplate`、`/html2VideoEdit`、`/importFileGenerate*`、`/docGenerateVideo`、`/aiVideo`、`/aiVideoLayout`、`/materialEdit` |
| 数字人 | `/humanMoreList`、`/pcVirtualHumanCreate`、`/pcVirtualHumanCreateV2`、`/pcVirtualHumanCreateV3`、`/pcVirtualHumanCreateOverseas`、`/speakerCustomCommon`、`/humanCustomCommon`、`/customized` |
| 模板 | `/videoTemplates` |
| 分享 | `/workShare`、`/pptSharePreView`、`/aiVideoSharePreview`、`/linkShareExpired` |
| 会员/支付 | `/openVip`、`/orderPage`、`/promisePage`、`/userSet`、`/inviteGift`、`/paymentResult` |
| 企业/培训 | `/enterpriseTrain`、`/enterpriseBilling`、`/changeTanent`、`/chooseTenant`、`/enterpriseInvitation`、`/pcCourseManagement`、`/pcExamManagement`、`/pcStudyTask`、`/pcStudentManagement`、`/pcOrgManagement`、`/pcCertificateManageList`、`/pcAnalysis` 等 |
| 内容/发现 | `/inspiration`、`/postManagement`、`/knowledgeHome`、`/courseLibrary`、`/knowledgeBase/:courseName/:courseId/:category/:majorId?` |
| 账号 | `/login`、`/register`、`/privateLogin`、`/accountSettings`、`/informationBind`、`/telBind`、`/studentInfoBind`、`/agreement`、`/aiIConProtocol` |
| 状态 | `/404`、`/500`、`/noPermission`、`/invitationExpire` |
| 二轮新增 | `/videoCustom`（视频定制）、`/aiEdustudio`（AI 互动课）、`/questionSpace`（我的试题）、`/fileManager`（我的知识库）、`/square-portal/`（课件广场）、`/oapi-portal/`（开放平台控制台）、`/pages/*`（智能培训/合作代理/企业合作） |

> 二轮新增路由与接口的完整证据见 `附录/B-二轮素材增量分析.md` §B.3–B.4。

## A.5 UI 文案线索（抓取词频摘要）

| 主题 | 提取到的文案（节选） |
|---|---|
| 计费 | 算力点、您当前可用算力点、计费说明、支付方式、支付成功、开通会员、立即开通、权益、体验会员、普通用户 |
| 会员 | 普通会员、专业会员、高级会员、有效期、续费（推断）、团队 |
| 创作 | 开始创作、重新开始创作、生成、生成中、重新生成、生成失败、停止生成、一键成片、智能生成、自定义创作、创作空间 |
| PPT | 大纲、封面页、目录页、章节页、内容页、结束页、排版美化、应用所有页面、应用当前页面、改为仅当前页 |
| 视频 | 视频、生成视频、横屏、竖屏、片头、片尾、片段、场景、转场、动画、素材、BGM（推断） |
| 数字人 | 数字人、数字人专区、形象、声音定制、定制数字人、照片数字人、写实形象、卡通形象（数据字段） |
| 字幕/配音 | 双语字幕、黄字黑边、花字、艺术字、字幕重点标记中、中文、粤语、繁体中文、德语、法语、英语（推断） |
| 上传/文件 | 上传、重新上传、上传失败、文件过大、单个文档大小限制、解析中、网页解析失败、粘贴文本资料 |
| 交互 | 取消、确定、确认、删除、重命名、收藏、全选、清空、撤销、恢复默认、收起配置、预览 |
| 后台 | 后台首页、企业首页、左侧菜单、悬浮侧边栏、学员管理、权限、企业名称 |

## A.6 数据模型样本（脱敏摘要）

### A.6.1 用户信息（`/api/user/info`）

字段：`userId、tenantCode、appId、name、phone（脱敏）、avatar、status、regTime、settings{hasSurveyed, robotType}、subSystems{tenantCode→{tenantName, depts, roles, posts, realName}}、tenantCodeList、vipInfo{vipType, vipDesc, vipStatus, isCompany, vipStart, vipEnd, vipVersion}、grayFeatures`。

推断：一账号多租户（`subSystems`/`tenantCodeList`）、灰度开关（`grayFeatures` 如 `aiedu`、`aivideo`、`ppt_ai_image`）、VIP 状态机。

### A.6.2 AI PPT 记录（`/api/aippt/v1/ppt/{id}`）

字段：`ppt_id、tenant_code、user_id、theme_id、creation_name、creation_content{creationType, pptPageLength, outlineWorkflowStage, uploadedFile*, sceneDetectResult, themeForMarkdownConfig{theme, settingLanguage, settingAudience, settingPages, contentDepth, fontSizeType, illustration, sourceMode}, outline{main_title, narrative{objective, core_message, mode, mode_behavior, reading_mode}, pages[{title, narrative_role, core_message, audience_move, page_rhythm, page_type, page_number, content, layout_desc, image_count, images[], chapter_number}]}}`。

推断：大纲驱动逐页生成、页面角色/节奏/配图计划、"保持原文"等来源模式。

### A.6.3 数字人形象（`/train/tdh/human/list`）

字段：`tdhId、tdhName、gender、tdhType（2.5d_wp / 2.5d_mtk2 / 2d_gif 等）、tdhTags（hot…）、temperament、customTag（正装；教师；中文）、ageGroup、tdhGroup（写实形象/卡通形象）、effectVideo、tdhImg/tdhImgThu、vipFlag、targetVoice、shareStatus、isFavorite`。

### A.6.4 音色（`/train/tdh/anchor/list`）

字段：`anchorId、name、gender、ageGroup、type（通用场景）、voice、style（普通话男声）、language/languageType、emotion[{name,value,url}]、anchorConfig（volcengine 等）、demoUrl、audioConfig{languages{中文{url,text}}}、paidVoice、vipFlag`。

### A.6.5 视频模板（`/aigc/video/template/list`）

字段：`templateId、name（如"极简主义_理致学思"）、ratio（9:16/16:9）、coverUrl、previewUrl、bgmUrl、config{bgmVolume, voiceId, voiceEnable, subtitleEnable}、themeId/themeName、styleCategory、styleSummary、colorFamilies、brightness、recommendedScenarios、isStar/isCommonly、useCount`。

### A.6.6 PPT 主题/版式（`/train/ppt/layout/query`）

字段：`layoutId、layoutName、layoutType（01 封面/02 目录/03 章节/04 内容/…）、layoutContent{url, configInfo{type}}、previewUrl、category=aippt、themeId、vipFlag、isDefault、orderIndex`；`pptConfig{size, quality, resolution}`。

### A.6.7 字典（`/admin/dict/list`）

样本：`tdh_xfade` 转场字典 30+ 项（闭幕/垂直开幕/淡入淡出/放大/溶解/向上运镜/向上溶解/向下叠加/窗格/顺时针/闪灰…），每项含预览 GIF。

## A.7 推断结论与待确认项

### 7.1 高置信推断（多处证据相互印证）

1. 平台核心闭环为 **AI PPT → 数字人视频课件 → 智能题库/考核 → 企业培训**。
2. 支持 **多租户 + 企业 SSO + 品牌化**：`tenantCode`、`subSystems`、`platform/info`、`oneberry*/sso`。
3. 计费体系为 **会员 + 算力点（score）+ 订单/发票/优惠券**，且有企业余额。
4. 数字人体系含 **形象库、音色库、定制数字人（照片/视频克隆）** 与质检/授权字段。
5. 模板体系含 **视频模板 + PPT 主题/版式 + 自定义模板**，并有收藏/推荐/使用统计。
6. 编辑器具备 **多页画布、图层、形状、文字/艺术字、动画/转场、时间轴、快捷键、水印** 能力。
7. 培训模块覆盖 **课程、任务、题库、考试、证书、学员、分析**。
8. 后台覆盖 **字典、租户、角色、审核、举报、更新日志、RUM/日志、用户画像**。

### 7.2 中低置信/待确认

| 项 | 说明 |
|---|---|
| "课件帮"品牌与 kejian365.com 的关系 | 域名与品牌文案同时出现，推断为同一产品；需产品方确认正式命名 |
| 高级/专业/普通会员的具体权益与价格 | 仅见等级与权益字样，价格未在抓取中确认（需运营提供） |
| 协作编辑/评论能力 | 仅有分享与广场线索，未见协同接口；按规划新增（P2） |
| OpenAPI 具体规范 | 仅见 `/openapi` 页面与回调接口，需研发确认既有契约 |
| 存储配额与时长上限 | 文案见"单个文档大小限制"，具体阈值需确认（本规划暂定 100MB） |
| 内容审核供应商 | 未见明确接口，按规划补充；现有 CSP/水印为初步安全措施 |
| 海外版范围 | 有 `overseas*` 页面与接口，业务范围待确认 |
| 数据合规备案情况 | 需法务确认生成式 AI/算法备案进度 |

## A.8 抓取事实 → 规划模块映射

| 抓取事实 | 规划模块 |
|---|---|
| `/aippt/*` | M04 AI PPT |
| `/train/tdh/*`、`/audio/v1/*` | M05 PPT 转视频、M08 数字人/音色、M09 编辑器 |
| `/aigc/video/*` | M06 AI 视频 |
| `/doctool/*`、`/importFileGenerate*`、`/ai-edu/v1/video/import` | M07 导入生成 |
| `/train/ppt/*`、`/videoTemplates` | M10 模板与主题 |
| `/user/msg/*` | M14 消息 |
| `/user/vip/*`、`/pay/*`、`/user/trade/*`、`/rebate/*` | M12 会员计费、M13 营销 |
| `/training/课程/考试`页面 | M15 培训管理 |
| `/admin/tenant/*`、`/admin/sys/role/*`、`/oneberry*/sso` | M16 多租户与权限 |
| `/admin/dict/*`、`/admin/public/setting/*`、`/admin/upvote/report/*`、`/admin/sls/rum/*` | M17 管理后台 |
| `/openapi`、`/admin/baidu|qihu/dataConversionCallback` | M18 开放平台 |
| `questionFeedbackModal`、`/helpCenter` | M19 客服反馈 |

## A.9 复现分析的方法（供后续验证）

1. `python replay_har.py --extract` 重建索引；
2. 用 `python -c` 读取 `replay-data/index.json` 按前缀统计；
3. 检索 `replay-data/bodies/` 中的 HTML/JS/CSS/JSON 了解页面与文案；
4. 抓取样本仅用于产品分析，**不得**将原始用户数据导入生产环境或对外发布。

## 版本记录

| 版本 | 日期 | 变更 |
|---|---|---|
| v0.1 | 2026-12-10 | 初版：方法、路由/接口清单、文案与模型摘要、推断与映射 |
