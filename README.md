# 多智能体自主学习平台 · 课程材料解析插件

插件以本地课程文件为输入，输出可定位、可复核的证据 JSON。插件保留原始文字与识别结果，导学、规划、测评、诊断和重学可以共用同一份解析结果。

## 安装

需要 Python 3.11 或更新版本。在仓库根目录执行。

```powershell
python -m venv .venv
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install -e ".[video,slides,vision,test]"
& $py -m pytest -q
```

仅提取 PPTX 原生文字时可安装 `.[slides]`。解析旧式二进制 PPT 需 LibreOffice Impress。把 `soffice` 加入 PATH，或通过 `--soffice` 指定安装路径。Windows 可以指定 LibreOffice 安装目录里的 `program\soffice.com`。旧式 PPT 会在临时目录转成 PPTX，证据的文件名和摘要仍对应原始上传文件。分页预览也使用 LibreOffice，具体版式受字体、格式和转换结果影响。[LibreOffice 转换过滤器](https://help.libreoffice.org/latest/en-GB/text/shared/guide/convertfilters.html?DbPAR=C&System=WIN)

MP4 使用 PyAV 解码，并通过 Faster-Whisper 在本机 CPU 上做中文转写。默认 `base` 模型首次运行时下载，也可用 `--model` 指定已下载的 CTranslate2 Whisper 目录。时长上限为 3 小时。启用视觉处理后，无音轨或转写失败的视频可继续尝试帧 OCR，结果会记录 ASR 未完成。

## 解析与验收

```powershell
& $py -m multimodal_plugin ".\课件.pptx" --course-id lesson-01 --source-id slides-v1 --out outputs/slides.json
& $py -m multimodal_plugin ".\图片课件.pptx" --course-id lesson-01 --source-id image-slides-v1 --vision --out outputs/image-slides.json
& $py -m multimodal_plugin ".\旧版课件.ppt" --course-id lesson-01 --source-id legacy-v1 --vision --render-slides --out outputs/legacy.json
& $py -m multimodal_plugin ".\截图.png" --course-id lesson-01 --source-id screenshot-v1 --vision --out outputs/screenshot.json
& $py -m multimodal_plugin ".\课程录像.mp4" --course-id lesson-01 --source-id video-v1 --vision --frame-count 6 --out outputs/video.json
```

`--vision` 使用本地 RapidOCR 处理 PNG、JPEG、WebP、BMP、单页 TIFF、课件嵌入的位图和 MP4 抽样帧。默认只对 PPT 图片形状做 OCR，可选的 `--render-slides` 会生成完整分页预览，覆盖页面背景、叠加内容和图表等。分页预览失败时尝试嵌入图片并记录问题。MP4 抽样采用实际帧时间，可调整至 1–24 个采样目标。抽样可能漏过短暂出现的画面。

每条命令使用新的 JSON 文件名。图片存放在 JSON 同级的同名 `.assets` 目录中。例如 `legacy.json` 中的 `images/…png` 相对于 `legacy.assets`。迁移或发布结果时一并保留该目录。 `images` 给出嵌入图片、整页图或时间点，平台可用它区分“查看图片”和“查看原页”。

建议验收时选一份有原生标题和空白页的 PPTX、一份纯图片课件、一张含中英文字的截图和一个有板书的短视频。对照原素材确认页码、帧时间及图片是否能打开。查看 `issues`，区分跳过的图片、无可用内容的页面、OCR 无文字和识别后端失败。若整份材料没有证据，命令返回错误，Python 调用抛出 `NoEvidenceError`，可读取其 `issues`。

## Python 接口与智能体协作

```python
from pathlib import Path

from multimodal_plugin import MultimodalParser, prepare_course_evidence

parser = MultimodalParser(asset_dir=Path("outputs/source-v1.assets"))
parsed = parser.parse(
    course_id="lesson-01", source_id="source-v1", path=Path("图片课件.pptx")
)
handoff = prepare_course_evidence([parsed])
```

不传 `asset_dir` 时保留原生文字和 ASR 入口。需用已有视觉模型解释箭头、公式结构或图表时，平台可传入 `visual_analyzer(png: bytes, context: ImageContext) -> Recognition | None`。回调只接收当前 PNG 及课程、来源、图像范围和定位信息。返回 `Recognition(text=...)` 生成独立的 `visual` 片段，有模型实际置信度时可加 `confidence`。回调失败记录 `visual_failed`，仍保留 OCR 和原生文字。CLI 默认只运行本地 OCR，实际语义理解取决于平台注入的视觉服务。

新输出为 `schema_version: "1.1"`，`TypeAdapter(CourseSource)` 也可以读取已有的 1.0 文件。同一课程使用同一 `course_id`，每个文件版本分配独立 `source_id`，引用由 `source_id + segment_id` 确定。 `content_sha256` 用于核对原文件版本。

| method | 内容 | 定位 |
| --- | --- | --- |
| `slide_text` | PPT 原生标题、正文、表格、备注，保留 `section` | 从 1 开始的 `page` |
| `asr` | 原始语音转写 | 秒级 `start_s`、`end_s` 可回放 |
| `ocr` | 逐行识别的图中文字 | `image_path` 加页码或帧时间点，独立图片由来源直接定位 |
| `visual` | 视觉服务对布局、图表或关系等的描述 | 与 OCR 共用相应图片及定位 |

帧片段的 `start_s`、`end_s` 相等，代表一张图的时点。ASR 在有词级概率时输出片段内最低词概率，OCR 输出识别器的行分值。两个分值均不能替代人工核实。平台接入时给角色传 `usable_evidence` 作为可引用内容，`pending_review` 用于复听、看图和解决冲突。源文件摘要、识别问题、图片引用和定位都随交接保留。人工复核后可向 `prepare_course_evidence` 传入 `EvidenceReview`，复核需要绑定原文摘要及片段 ID。原始 `text` 保留，复核文本在 `reviewed_text`，更改历史在 `reviews`。业务系统负责上传路径授权、资产访问控制、人工复核记录持久化和角色调用。

## 卷积示例

```powershell
& $py -m examples.make_slides outputs/convolution-retest.pptx
& $py -m multimodal_plugin outputs/convolution-retest.pptx --course-id cnn-01 --source-id slides-v2 --out outputs/slides-retest.json
& $py -m examples.check_convolution outputs/video.json outputs/slides-retest.json --input-size 32 --kernel 3 --stride 1 --padding 0
```

示例只核查调用方指定的一道二维等边卷积练习。历史样例的课件写 `30×30`，视频原话是 `32×32`。转写未清晰识别尺寸、存在歧义或片段待复核时，示例会返回 `needs_review`。公式计算过程仍可供核对。
