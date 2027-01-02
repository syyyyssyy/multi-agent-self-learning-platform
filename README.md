# 拾阶 · 多智能体自学平台

把一份课件、一段视频或一页笔记变成可以追溯原文的自学课程。学生给出目标和时间，学伴根据当前任务选择导师，生成知识点、计划、讲义和练习。答题后可以查看诊断，回到原课定位薄弱点。

## 先体验一轮

1. 注册并登录，在首页添加资料。可以先粘贴一小段文字，再试图片、PDF、PPTX 或 MP4。
2. 输入学习目标，例如“用 15 分钟理解核心概念，最后给我一道应用题”。点击「开始学习」后，进入「原课」查看左侧资料与右侧对应知识点。视频按 20 秒范围跟随播放进度，课件按页切换。停留在尚无知识点的一页或暂停的视频段落时，导师会提取该范围的知识点。
3. 可在课程顶部点击「追加资料」，让同一门课同时包含视频、课件和其他资料。点击课程底部「咨询学伴」打开侧栏，可在「学伴对话」和「导师群聊」之间切换、点名导师或展开群聊。关闭侧栏后，当前课程内的输入草稿会保留。切换「知识点」「学习路径」「练习」，通过出处返回页码、图片或视频时间。
4. 提交答案后查看学情。课程历史保留原始片段和修订版，后续导师请求只带可用版本。新上传资料产生的学习内容需要模型服务。示例课程仅供浏览。

## 教学设计与研究依据

### 图文信号提示与对照学习

学生选中知识点后，左栏展示引用的材料，右栏保留讲解。页码、片段编号、时间和来源按钮提供共同的定位线索。选择原课片段时，可反查关联讲义或知识点。多条引用代表多个相关片段，引用本身不能证明讲解中的每句话都有依据。没有关联时提示补充讲解。桌面端左右并排，窄屏上下对照。设计范围止于页或片段，不做页内坐标高亮。

Richter、Scheiter 与 Eitel（2016）的[图文信号提示元分析](https://www.sciencedirect.com/science/article/pii/S1747938X15000664)汇总 **27 项研究、45 组比较、2,464 名参与者**。在理解和迁移表现上，提示图文对应关系的材料呈现小到中等的正向平均效应，**r = 0.17，95% 置信区间 [0.11, 0.22]**，效果受先验知识影响。r 是效应量，不能解释为成绩提升 17%。研究支持突出对应关系的设计动机，尚不能证明拾阶双栏本身提升了学习效果。

### 自信程度与认知诊断（规划）

依据元认知监控理论，在提交答案后、公布反馈前收集把握程度，再由诊断导师结合答案、理由和提示使用记录判断需要什么帮助。[Butler 等（2008）](https://pubmed.ncbi.nlm.nih.gov/18605878/)发现，反馈也能改善低信心正确回答的后续保持。四种分支是待验证的教学策略，不能凭一次选择题给学生定性。

| 作答与把握 | 可能需要的支持 | 动态协作与停止条件 |
| --- | --- | --- |
| 正确、把握高 | 延迟巩固 | 规划导师记录复习项，停止本轮讲解 |
| 正确、把握低 | 排查猜对或理解不稳 | 测评导师请学生解释理由，证据充分就结束 |
| 错误、把握低 | 补足前置知识 | 导学导师定位原课，讲解导师提供具体示例，再试一道题 |
| 错误、把握高 | 验证疑似概念误解 | 先追问思路，核对原文后决定是否给反例。若题意含糊，优先修题并撤回本次判断 |

### 提取练习、迁移与间隔复习（部分能力已有）

现有平台可生成练习、接收答案、记录提示使用情况并给出诊断。后续拟提供「合上资料」独立回忆、同一知识点的不同情境应用题，以及隔日复测。测评导师保留评分依据，诊断导师区分有提示和无提示表现，规划导师据此调整复习时间。现有任务列表按完成状态排序，按日排程和推送仍待实现。

[Butler（2010）的迁移实验](https://pubmed.ncbi.nlm.nih.gov/20804289/)为改变题目情境后检验应用能力提供依据。[Cepeda 等（2006）的分散练习综述](https://pubmed.ncbi.nlm.nih.gov/16719566/)支持将练习分散到不同时间。隔日只是演示用的起始安排，最佳间隔还与预期保持时间有关。

### 视频定位的边界

建议使用 H.264 视频与 AAC 音频的 MP4，其他编码可能在浏览器中只有声音。上传后，语音转写保留起止时间，默认最多抽取 6 个代表性画面，画面保留单个时间点。确认片段后，导学导师可以引用材料提取知识点。点击带有引用的知识点，使用「播放本段」复听语音，或「从此画面播放」查看后续。切换同一视频中的片段复用播放器。原视频需保存在本机当前账号下，单独导入 JSON 不会带入视频。当前没有自动语义章节切分或逐秒跟随讲解。

## 导师协作与对照实验

- 动态群聊中，导学导师提取新知识点后，讲解导师检查可读性，必要时改写标题和正文。点击「知识点」可查看复核意见。复核只检查表述，仍需通过引用核对事实。
- 当诊断证据不足且复核需要更多信息时，咨询入口会提示补充。打开侧栏，在对应卡片内提交。补充请求通过 `clarification` 引用该卡片，普通消息不会关闭待补充卡片。后续请求会带上原问题与补充说明。
- 日常使用默认动态调度。实验时可对 `POST /api/learning-sessions/{session}/workspace/turns/{event}` 的请求体添加 `"baseline": true`，不指定单个导师。固定轮询使用预设顺序，仍遵守禁止出题的约束。模型选择与此开关相互独立，实验室会在相应轮次标记「固定轮询对照」。
- 对照实验应使用内容和初始状态一致的独立会话、相同输入与模型配置，分别运行两种策略。固定轮询也会写入学习成果，不要在同一事件上重复执行。按轮次对比角色、修订、调用次数、耗时与 Token。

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
- `POST /api/learning-sessions/{session}/workspace/materials` 导入结构化片段。TXT、Markdown 和已有插件 JSON 可以直接导入。外部 JSON 的媒体文件不会自动迁移，缺少媒体时显示文字和定位。课件保留页码和可提取图片。安装 LibreOffice 后，重新上传 PPT/PPTX 可生成整页预览。
- `POST /api/learning-sessions/{session}/workspace/materials/{key}/review` 保留给旧记录做可选修订。视频画面允许单个时间点，语音要求起止区间，平台读取时将语音转写统一转换为简体。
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

## 实验记录

- [动态调度 vs 固定轮询：最终对比实验报告](docs/experiments/fixed-polling-final-20270102.md)
- [六角色真实单测记录](docs/experiments/six-role-tests-20270102.md)
- [本次更新汇报（相对原仓库）](docs/experiments/update-summary-20270102.md)
- [实验目录与原始 JSON](docs/experiments/README.md)

本配置用于本机开发。发布前需另行配置生产鉴权、媒体保留策略及解析进程隔离。代码与素材来源见[项目说明](docs/ATTRIBUTION.md)和[许可文件](LICENSE)。
