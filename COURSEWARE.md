# 云智课件使用与验收

本次融合以已有的用户、课件、页面和讲稿表作为主记录。教学资料、视觉源图和视频任务各有自己的生成过程，创作者使用同一套登录和项目权限。页面以稳定的页标识连接修订、讲稿和制片任务。

## 从哪里开始

| 目标 | 操作 | 结果 |
| --- | --- | --- |
| 编辑已有文稿 | 在创作向导选择「PPT 转数字人视频」，拖入 PPTX | 保留可见页画面及备注，跳过隐藏页。支持最多 100 页、50 MB。再次导入同一文件会打开之前保存的课件 |
| 从资料备课 | 在创作向导选择「教材 PDF 拆章」，核对课次后生成 | 每节课保存到我的课件。可以查看引用的原书页、插图和讲稿。未配置专用批量配音时可继续在演播室制片 |
| 制作图像页 | 在创作向导选择视觉生图，选风格、生成和确认大纲 | 完成的图片可进入精修台。原图更新时先对比，再决定是否替换主课件的相应页面 |
| 组合不同类型的页 | 在我的课件中打开「精修课件」，选择「插页」 | 在当前页之后插入矢量页、本地图片页或按选定顺序插入已有视觉课件的图片页。既有讲稿和音频跟随原页 |
| 校对、重绘与改稿 | 在精修台选择「校对」「插图」「重绘」或底部讲稿栏 | OCR 在本机处理。可采用原文、拖动或缩放插图、对比重绘效果、审阅 AI 建议稿。保存后可查看本页历史 |
| 编辑与导出 | 用「编辑与导出」返回当前页 | 继续使用矢量编辑、AI 改页、模板、整套讲稿和导出工具。导入 PPTX 或生成的整页图片保留画面，图内文字不会自动拆成原生文本框 |
| 制作视频 | 选择「制作视频」，选页、校对讲稿和指针，然后选择 2D 或真人 | 制片按所选页保存原画和讲稿。要同步改稿，使用回写原课件。2D 和真人独立排队，已成功片段可复用 |
| 发布与撤回 | 进入「发布与分享」，选择作品，核对范围并分别发布 | 互动讲解与成片独立管理。按成片发布互动讲解只能使用该次选页。更新原稿不会扩大已发布内容。旧链接仍可单独撤回 |

## 外部服务和可见范围

- 在工作台顶栏查看工具状态。保存了模型配置与服务探测成功分别标注。模型管理操作只对管理员开放。
- AI 写稿、重绘、教材深度解析和真人制片使用对应的已配置服务，受服务权限、可用性和计费规则影响。微软在线配音与备用音色需要用户主动选择，会将待朗读讲稿交给语音服务。
- 本机地址只供运行该服务的设备访问。创建分享链接会允许取得链接的人免登录访问。管理页会先提示访问范围。打开管理页不会启动分享。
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
.\.venv\python.exe -X utf8 -m pytest -q tests/test_courseware_project.py tests/test_courseware_styles.py tests/test_courseware_textbooks.py tests/test_courseware_studio_ui.py tests/test_courseware_workspace_ui.py tests/test_workspace_assets.py tests/test_published_editions.py tests/test_digital_human.py tests/test_digital_human_ui.py
.\.venv\python.exe -X utf8 scripts\benchmark_courseware.py --parallel 4 --repeat 3 --output "$folder/timing.json"
```

基准使用固定 12 页大纲、固定响应延迟和一次受控断连。它运行实际页面调度、HTML 校验、SQLite 写入和 HTML 导出，用于对比相同条件下的队列耗时。生产任务在完成事件及阶段记录中提供 `timing`，包括创意设计、首个成功页、逐页生成、写入、重试和合并耗时。真实课件是否在三分钟内完成，需要将大纲、模板、模型响应、手动确认和导出分别计时。
