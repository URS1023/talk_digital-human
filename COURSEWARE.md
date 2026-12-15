# 云智课件使用与验收

本次融合以已有的用户、课件、页面和讲稿表作为主记录。教学资料、视觉源图和视频任务各有自己的生成过程，创作者使用同一套登录和项目权限。页面以稳定的页标识连接修订、讲稿和制片任务。

## 从哪里开始

登录后进入[创作空间](http://127.0.0.1:8000/dashboard)。平台采用三层浅色冰川玻璃布局：门户页（创作空间、我的课件、我的视频、教材与资料、数字人形象、声音库、我的定制、发布与分享、课件模板）带有左侧悬浮玻璃一级导航栏与右侧可收起快速入口；独立创作向导与制片页（`/create/*`、`/video-studio`、`/banana-slides`、`/eduslide*`）为无侧边栏全屏工作区；精修工坊（`/projects/{项目编号}/edit`）与全屏演示独占整个视口。各页面共用现有账号、权限、作品和后台。

| 入口 | 可以做什么 |
| --- | --- |
| [创作空间](http://127.0.0.1:8000/dashboard) | Bento 轮播主推卡、7 格热门推荐、17:22 六色数字人实景墙（支持弹窗试看）与最近作品直达。 |
| [新建课件](http://127.0.0.1:8000/create) | 选择并进入各自全屏独立的主题创建、导入文档、2K 视觉课件、教材拆章、PPTX 导入或 PPT 转视频。PPTX 支持最多 100 页、50 MB，跳过隐藏页，保留可见页画面和备注。再次导入同一文件会打开已有课件。 |
| [我的课件](http://127.0.0.1:8000/projects) | 直达所有可编辑 PPT 课件（常规矢量、2K 视觉、教材课件、导入 PPTX），顶部提供快捷新建卡片与来源筛选胶囊；全部作品检索与独立专题页（`/library/*`）继续可用。 |
| [我的视频](http://127.0.0.1:8000/library/videos) 与 [视频制作](http://127.0.0.1:8000/video-studio) | 独立全屏视频制片工坊支持选页、校对讲稿/指针、选择数字人与音色，草稿自动保留；在「我的视频」查看渲染进度与下载成片。 |
| [教材与资料](http://127.0.0.1:8000/library/textbooks) | 独立管理 PDF/扫描教材解析进度、课次拆章与本地讲稿恢复。 |
| [发布与分享](http://127.0.0.1:8000/distribution) | 先选作品，再核对互动讲解和视频的发布范围。两种交付可分别更新、复制和撤回。管理页不会自动发布。 |
| [数字人形象](http://127.0.0.1:8000/avatars) / [声音库](http://127.0.0.1:8000/voices) / [我的定制](http://127.0.0.1:8000/my-customizations) | 左侧栏一级直达，分别管理数字人实景形象、克隆音色与照片/视频/音色定制；管理员可从顶栏或账户菜单进入管理后台和模型中心。 |
| [课件模板](http://127.0.0.1:8000/templates) 与 [设计与资料](http://127.0.0.1:8000/resources) | 课件模板、模板包、素材图库、项目资料和导出文件分别管理。从课件进入资料或导出文件时只显示当前项目，可返回原页。 |

## 编辑同一份课件

- 默认编辑入口 `/projects/{项目编号}/edit` 直接打开完整 AI 幻灯片编辑器（左侧缩略图大纲、中间预览/代码/分屏/快速编辑画布、右侧 **AI 编辑助手**）。选定模板后无需经过独立等待页，直接在 AI 编辑器顶部实时流式生成并逐页渲染。
- 2K 图像校对与逐页讲稿精修工作台保留在 `/projects/{项目编号}/studio`，原图重绘与对比能力继续可用。
- 未完成的 2K 课件打开到原稿生成步骤。成图齐全后自动打开主课件。需要重绘原图时，可维护本页原图并回到主课件对比应用。作品库将已关联的原稿和主课件合并展示。
- 课件内可校对、插图、重绘、插页、查看历史和修订讲稿。「页面设计」按需打开同源工具窗口，复用既有矢量、模板、代码和 AI 编辑能力。关闭后同步已保存的页面。待应用的主稿改动会阻止打开工具。
- 「导出」在当前课件内按能力列出可用格式。整页图片和导入的 PPTX 保留原画面，图片中的文字不会自动拆成原生文本框。浏览器生成的文件请到下载目录查看。
- 有生成计划的项目可以从详情的进度概览进入内容规划、模板选择和生成进度。规划页修改大纲不会自动覆盖已生成的页面。

## 教材失败后如何继续

1. 在「我的教材」查看最近任务完成了几课。教材解析与课件生成分别显示状态。进入编排页可查阅原文和插图，选好课次后再核对生成范围和设置。
2. 在「生成记录」打开对应任务。若已有完整课件方案且可本地恢复，点击「从讲稿恢复课件」仅重建当前课的 PPTX 并尝试入库，不重复调用智能编写和配音。已完成的课次保持不变。
3. 点击「核对剩余课次」查看原任务还没完成的课程，按需取消勾选。提交时会创建新任务，之前的任务记录和教材课次编排保留。打开核对页不会执行生成。
4. 如当前课缺少完整方案，需核对后重新生成。需要语音或视频时，进入已生成课件的「制作视频」。原始 PPTX、讲稿和课程方案仍可从生成记录中下载。

## 外部服务和可见范围

- 在创作空间点击工具状态查看详情。保存了模型配置与服务探测成功分别标注。模型管理操作只对管理员开放。
- AI 写稿、重绘、教材深度解析和真人制片使用对应的已配置服务，受服务权限、可用性和计费规则影响。微软在线配音与备用音色需要用户主动选择，会将待朗读讲稿交给语音服务。
- 使用 127.0.0.1、localhost 或本机 IPv6 回环地址时，已发布的地址仍可查看、复制和预览，仅本机可访问。创建分享链接会允许取得链接的人免登录访问。管理页会先提示访问范围。打开管理页不会启动分享。
- 教材生成的原始 PPTX、原图和已发布版本各自保留。交付最新手工修改时，从主课件导出，或在管理页核对后更新发布内容。

## 本地运行

使用现有 Windows 项目环境和配置。依赖包括项目 Python 环境、Node、LibreOffice 渲染进程、Chromium、FFmpeg 和 ffprobe。启动脚本会检查已有服务并按配置启动本地 PPTX 渲染器。

```powershell
npm run check --prefix frontend
npm run test:controllers --prefix frontend
npm run build --prefix frontend
.\.venv\python.exe -X utf8 -u scripts\start_landppt.py --no-browser
```

## 回归和性能复核

涉及数据库的集成测试会创建样例用户、作品、任务和链接。以下命令为测试进程指定独立数据库和素材根目录。请在独立 PowerShell 窗口运行，避免后续启动应用时沿用测试变量。

```powershell
$folder = Join-Path $PWD ("temp/qa-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $folder | Out-Null
$env:DATABASE_URL = "sqlite:///" + $folder.Replace("\", "/") + "/qa.db"
$env:PYTHONPATH = Join-Path $PWD "src"
$env:LANDPPT_BOOTSTRAP_ADMIN_ENABLED = "true"
$env:LANDPPT_BOOTSTRAP_ADMIN_USERNAME = "qa_local"
$env:LANDPPT_BOOTSTRAP_ADMIN_PASSWORD = [guid]::NewGuid().ToString("N") + "Z!7"
$env:SECRET_KEY = [guid]::NewGuid().ToString("N")
$env:LANDPPT_EDUSLIDE_ROOT = Join-Path $folder "books"
$env:LANDPPT_BANANA_SLIDES_DIR = Join-Path $folder "artwork"
$env:LANDPPT_AVATAR_URL = "http://127.0.0.1:1"
$env:EDUSLIDE_MINERU_URL = "http://127.0.0.1:1"
.\.venv\python.exe -X utf8 -m pytest -q tests/test_project_workspace_security.py tests/test_textbook_recovery.py tests/test_library_textbook_status.py tests/test_creation_pages.py tests/test_courseware_project.py tests/test_courseware_styles.py tests/test_courseware_textbooks.py tests/test_courseware_studio_ui.py tests/test_courseware_workspace_ui.py tests/test_workspace_assets.py tests/test_published_editions.py tests/test_digital_human.py tests/test_digital_human_ui.py tests/test_distribution_pages_ui.py tests/test_workspace_redesign_ui.py
.\.venv\python.exe -X utf8 scripts\benchmark_courseware.py --parallel 4 --repeat 3 --output "$folder/timing.json"
```

基准使用固定 12 页大纲、固定响应延迟和一次受控断连。它运行实际页面调度、HTML 校验、SQLite 写入和 HTML 导出，用于对比相同条件下的队列耗时。生产任务在完成事件及阶段记录中提供 `timing`，包括创意设计、首个成功页、逐页生成、写入、重试和合并耗时。真实课件是否在三分钟内完成，需要将大纲、模板、模型响应、手动确认和导出分别计时。
