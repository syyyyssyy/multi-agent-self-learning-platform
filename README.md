# 多智能体自主学习平台

第一版提供独立的 Python 课程解析模块。MP4 输出带时间戳的中文转写，PPTX 输出带原始页码的标题、正文、表格和备注。两种文件共用同一版本的证据格式。

## 安装

需要 Python 3.11 或更新版本。从仓库根目录执行。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[video,slides,test]"
$py = ".\.venv\Scripts\python.exe"
& $py -m pytest -q
```

只解析课件时可安装 `.[slides]`。MP4 使用 PyAV 和 Faster-Whisper 在本机 CPU 上运行。默认 base 模型首次运行时下载，也可通过 `--model` 指定已下载的 CTranslate2 Whisper 目录。视频须有音轨，时长上限 3 小时。

## 解析与引用

```powershell
& $py -m multimodal_plugin ".\课程录像.mp4" --course-id cnn-01 --source-id video-v1 --out outputs/video.json
& $py -m multimodal_plugin ".\课件.pptx" --course-id cnn-01 --source-id slides-v1 --out outputs/slides.json
```

重复解析时请使用新的输出文件名。Python 调用返回可序列化的字典。

```python
from pathlib import Path
from multimodal_plugin import MultimodalParser

result = MultimodalParser().parse(
    course_id="cnn-01", source_id="video-v1", path=Path("课程录像.mp4"),
)
```

结果中的 `schema_version` 为 `1.0`。同一课程使用同一个 `course_id`，每个文件版本分配独立的 `source_id`。引用用 `source_id + segment_id`，源文件校验用 `content_sha256`。

|来源|method|定位|原始内容|
|---|---|---|---|
|MP4|asr|以秒计的 start_s 和 end_s|语音识别原文|
|PPTX|slide_text|从 1 开始的 page|原生文本，section 标明标题、正文、表格或备注|

空白课件页仍计入总页数。字幕准确性取决于模型和音频，尤其要核对术语和公式。图片文字、关键帧、视觉理解、PDF 和自动时间轴对齐留待后续。

## 复现跨来源核查

先用下列命令生成含有 `输出尺寸为30×30` 的模拟课件。准备一段明确说出「输出尺寸为三十二乘三十二」的短中文 MP4，将两份材料解析为前面的 JSON 文件。

```powershell
& $py -m examples.make_slides outputs/convolution.pptx
& $py -m multimodal_plugin outputs/convolution.pptx --course-id cnn-01 --source-id slides-v1 --out outputs/slides.json
& $py -m examples.check_convolution outputs/video.json outputs/slides.json --input-size 32 --kernel 3 --stride 1 --padding 0
```

示例按材料解析、事实审核、教学资源三个步骤输出记录。它按同一道二维等边卷积练习核查，参数由调用者确认。若两条明确陈述分别为 32×32 和 30×30，报告标出冲突，附原文、时间范围、课件页码及计算过程。语音未识别出尺寸或任一来源包含多个不同尺寸时，报告保留待核实状态。可通过 `TypeAdapter(CourseSource)` 验证 JSON 后交给现有智能体或 Microsoft Agent Framework 适配器。当前示例直接执行规则与公式，框架运行时由后续集成提供。

本地用合成中文语音制作的 8 秒 MP4 完成了实测。字幕在 3.28–6.94 秒识别出「输出尺寸为32×32」，第 2 页写「输出尺寸为30×30」。报告返回 `conflict_checked`，计算结果为 30×30。实测用的是本地 base 模型，自动字幕把另一句里的「卷积」识别成了「选积」。

本模块复用了团队 [旧仓库的视频处理思路](https://github.com/TinjiYDon/mutilagent-on-education-for-final-term-homework/pull/13)，解析入口不依赖旧仓库的 Web、数据库或会诊代码。
