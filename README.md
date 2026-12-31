# 拾阶 · 多智能体自学平台

把一份课件、一段视频或一页笔记变成可以追溯原文的自学课程。学生给出目标和时间，学伴根据当前任务选择导师，生成知识点、计划、讲义和练习。答题后可以查看诊断，回到原课定位薄弱点。

## 先体验一轮

1. 注册并登录，在首页添加资料。可以先粘贴一小段文字，再试图片、PDF、PPTX 或 MP4。
2. 输入学习目标，例如“用 15 分钟理解核心概念，最后给我一道应用题”。对于语音转写、OCR 和视觉描述，在「原课」逐段核对，允许修改。至少有一段可用后，点击「用已确认资料开始学习」。
3. 可在课程顶部点击「追加资料」，让同一门课同时包含视频、课件和其他资料。追加后在右侧发起新一轮请求。切换「知识点」「学习路径」「练习」，通过出处返回页码、图片或视频时间。右侧默认读学伴回复，切换到协作过程可以看参与者的发言，也可以点名导师。
4. 提交答案后查看学情。课程历史保留原始片段和修订版，后续导师请求只带可用版本。新上传资料产生的学习内容需要模型服务。示例课程仅供浏览。

## 代码地图

| 位置 | 职责 |
| --- | --- |
| [apps/web](apps/web/src/workspace) | Vue 工作台、登录、材料核对、原课定位、导师群聊 |
| [services/api](services/api/src/main/java/com/visionary/workspace) | 账号、学习会话、材料存储、成果版本、证据引用和导师调用 |
| [services/mentors](services/mentors) | 学伴、导学、规划、讲解、出题和诊断六种角色，按请求与学习状态选择参与者 |
| [packages/materials](packages/materials/README.md) | 本地文件解析包、独立命令行、结构化片段与测试 |
| [infra](infra) 和 [scripts](scripts) | 本机数据服务与启动脚本 |

浏览器通过同源 `/api` 请求业务服务。业务服务在本机启动解析子进程，向导师服务发送可用片段和学习事件。原始视频、图片和模型密钥不随聊天请求发送。模型服务会收到选用的材料文本、学生输入与必要的学习上下文，请使用有权处理的材料。

## 本机运行 · Windows PowerShell

准备 JDK 21、Node.js 22.12+、Python 3.11 和 3.14、Docker Desktop（Linux 容器）。在仓库根目录运行。首次安装需要下载依赖，两个 Python 环境分开安装。

```powershell
py -3.11 -m venv packages/materials/.venv
packages/materials/.venv/Scripts/python.exe -m pip install -e "./packages/materials[slides,pdf,video,vision,test]"
py -3.14 -m venv services/mentors/.venv
services/mentors/.venv/Scripts/python.exe -m pip install -r services/mentors/requirements.txt
npm.cmd --prefix apps/web ci
$env:JAVA_HOME = Split-Path -Parent (Split-Path -Parent (Get-Command javac.exe).Source)
.\mvnw.cmd -f services/api/pom.xml "-Dtest=Workspace*Test,SystemKnowledgeCatalogServiceTest" package
```

可在当前终端配置 `ECNU_CHAT_API_KEY`，默认模型为 `ecnu-plus`。已有系统环境变量时重新打开终端即可。也可同时设置 `STUDY_BASE_URL`、`STUDY_API_KEY` 和 `STUDY_MODEL` 指向兼容服务。

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\start.ps1
```

打开 <http://127.0.0.1:5173>。本地启动使用网页 5173、业务 API 8080、导师 8765、MySQL 23306、Redis 26379。启动脚本生成本机凭据，关闭演示数据重置，使用独立的数据库卷。日志和本机凭据在 `.runtime/`，不要提交或在保留数据库时删除凭据。按 Ctrl+C 结束应用。如需停止数据服务，在根目录另开终端运行以下命令，保留数据库卷。

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -Command ". ./scripts/local.ps1; docker compose -f infra/compose.yaml down"
```

## 模型设置与 PDF 性能

登录后点击顶栏「模型设置」。生成式 Agent 可用系统默认配置，或单独选择 ChatECNU、智谱、阿里云百炼并输入对应密钥。多模态 Agent 默认使用本地识别。选择智谱 GLM-4.6V-Flash 或百炼 Qwen-VL-Plus 时需要另填视觉密钥，图像将发送至对应服务。百炼使用北京地域接口。语音仍由本地 Whisper 转写。应用设置只影响后续请求，不会自动重新解析已有课程。

密钥仅在当前页面内存中保留，刷新、退出或点击「清除并恢复默认」后需重新填写。密钥随相应请求发往本机业务后端，解析子进程从标准输入读取视觉配置，导师服务在单次讨论内读取生成配置。请勿在非本机的明文 HTTP 环境填写密钥。

PDF 默认提取文字层。达到 40 个非空白字符的页面跳过渲染和 OCR，也不会发送给视觉模型。扫描页、稀疏文字页仍走图像流程。含图表、公式或质量差的隐藏文字层时，在选择文件前勾选「逐页识别图表」。云端鉴权失败或限流后，本次文件剩余页面继续使用本地能力。大文件逐页识别仍可能超时。

运行启动脚本时，在 `.runtime/api.log` 搜索 `parse start` 和 `parse end` 查看总时间，在 `.runtime/api.err.log` 搜索 `pdf page` 和 `ocr_ms` 查看各页文字提取、图像处理、OCR 和视觉描述耗时。计时不包含后续导师生成。

## 材料接口与边界

- 登录后调用 `POST /api/materials/parse`，以 multipart 字段 `file` 上传。单文件上限 100 MB，单实例同时解析一个任务，最长 9 分钟。原始 MP4 和提取图片保存在 `.runtime/materials/<用户编号>/`，需自行管理磁盘空间。取消导入不会自动回收已解析媒体。
- `POST /api/learning-sessions/{session}/workspace/materials` 导入结构化片段。TXT、Markdown 和已有插件 JSON 可以直接导入。外部 JSON 的媒体文件不会自动迁移，缺少媒体时显示文字和定位。课件保留页码和可提取图片，不提供完整 Office 排版预览。
- `POST /api/learning-sessions/{session}/workspace/materials/{key}/review` 接收 `{"text":"核对后的文字"}`。视频画面允许单个时间点，语音要求起止区间。对未核对片段，服务端会在导师调用前排除。
- 视频默认使用 Whisper base，首次可能下载模型。离线可将 `WHISPER_MODEL` 指向本机 faster-whisper 模型目录。旧版 PPT 需要 LibreOffice，可设置 `SOFFICE`。视觉语义描述为选装功能，按[解析说明](packages/materials/README.md)安装 semantic 依赖并设置 `MATERIAL_VISION_MODEL`。独立解析演示请换用空闲端口，避免占用导师端口。

## 验证

```powershell
npm.cmd --prefix apps/web run build
Push-Location packages/materials
.\.venv/Scripts/python.exe -m pytest -q
Pop-Location
Push-Location services/mentors
.\.venv/Scripts/python.exe -m unittest test_v3 test_v4
Pop-Location
```

浏览器联调需先启动平台，设置测试账号 `E2E_USER`、`E2E_PASS` 和单段文字图片绝对路径 `E2E_FILE`。安装 Chrome 后设置 `E2E_CHANNEL=chrome`，在 apps/web 下运行 `npx playwright test tests/e2e/materials.spec.js`。测试会创建一门课程。可用 `E2E_SLIDES` 和 `E2E_VIDEO` 指定追加验证的 PPTX 和 MP4 文件。额外设置 `E2E_MODEL=1` 才会发出真实模型请求并消耗额度。

本配置用于本机开发。发布前需另行配置生产鉴权、媒体保留策略及解析进程隔离。代码与素材来源见[项目说明](docs/ATTRIBUTION.md)和[许可文件](LICENSE)。
