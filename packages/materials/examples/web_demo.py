"""Loopback-only browser demo for the local multimodal parser."""

import argparse
from functools import lru_cache
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
import json
from pathlib import Path
import re
from shutil import rmtree
from tempfile import TemporaryDirectory
from threading import Lock
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

from multimodal_plugin import (
    GLMFlashAnalyzer,
    MultimodalParser,
    NoEvidenceError,
    SmolVLMAnalyzer,
    VisionAnalyzer,
)
from multimodal_plugin.slides import find_soffice
from multimodal_plugin.vision import IMAGE_FORMATS

WEB_FILES = Path(__file__).with_name("web_demo")
UPLOAD_LIMIT = 100 * 1024 * 1024
ASSET_ROUTE = re.compile(r"/assets/([a-f0-9]{32})/(images/[a-f0-9]{64}\.png)")
STATIC_FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/demo.css": ("demo.css", "text/css; charset=utf-8"),
    "/demo.js": ("demo.js", "text/javascript; charset=utf-8"),
}


@lru_cache(maxsize=1)
def sample_deck() -> bytes:
    from PIL import Image, ImageDraw, ImageFont
    from pptx import Presentation
    from pptx.util import Inches

    deck = Presentation()
    slide = deck.slides.add_slide(deck.slide_layouts[5])
    slide.shapes.title.text = "图像处理 · 卷积示例"
    box = slide.shapes.add_textbox(Inches(0.8), Inches(2), Inches(8), Inches(2))
    box.text = "输入 32×32，卷积核 3×3，步长 1，无填充。\n输出尺寸为 30×30。"
    slide.notes_slide.notes_text_frame.text = "对照第二页图像中的尺寸标注。"

    art = Image.new("RGB", (1000, 520), "#eef7f3")
    draw = ImageDraw.Draw(art)
    title_font = ImageFont.load_default(size=60)
    label_font = ImageFont.load_default(size=49)
    draw.text((90, 42), "CONVOLUTION", font=title_font, fill="#10352e")
    draw.rounded_rectangle((75, 195, 430, 400), 22, fill="#176ab3")
    draw.rounded_rectangle((572, 195, 928, 400), 22, fill="#bd5b0d")
    draw.polygon(
        [
            (455, 281),
            (506, 281),
            (506, 259),
            (547, 302),
            (506, 345),
            (506, 323),
            (455, 323),
        ],
        fill="#132d27",
    )
    draw.text((252, 298), "INPUT 32 x 32", font=label_font, anchor="mm", fill="white")
    draw.text((750, 298), "OUTPUT 30 x 30", font=label_font, anchor="mm", fill="white")
    image = BytesIO()
    art.save(image, format="PNG")
    image.seek(0)
    page = deck.slides.add_slide(deck.slide_layouts[6])
    page.shapes.add_picture(image, Inches(0.6), Inches(1.1), width=Inches(8.8))
    output = BytesIO()
    deck.save(output)
    return output.getvalue()


class DemoServer(ThreadingHTTPServer):
    def __init__(
        self,
        port: int,
        directory: Path,
        model: str,
        soffice: Path | None,
        analyzer: VisionAnalyzer | None,
    ):
        self.directory = directory
        self.model = model
        self.soffice = soffice
        try:
            find_soffice(soffice)
        except RuntimeError:
            self.slide_preview = False
        else:
            self.slide_preview = True
        self.analyzer = analyzer
        self.parse_lock = Lock()
        super().__init__(("127.0.0.1", port), DemoHandler)


class DemoHandler(BaseHTTPRequestHandler):
    server: DemoServer

    def same_origin(self) -> bool:
        host = self.headers.get("Host")
        port = self.server.server_port
        origin = self.headers.get("Origin")
        return (
            host in {f"127.0.0.1:{port}", f"localhost:{port}"}
            and (origin is None or origin == f"http://{host}")
            and self.headers.get("Sec-Fetch-Site") not in {"cross-site", "same-site"}
        )

    def send_bytes(self, status, body, media_type):
        self.send_response(status)
        self.send_header("Content-Type", media_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; img-src 'self' blob:; media-src blob:; frame-ancestors 'none'; base-uri 'none'",
        )
        self.end_headers()
        self.wfile.write(body)

    def send_json(self, status, data):
        body = json.dumps(data, ensure_ascii=False, allow_nan=False).encode("utf-8")
        self.send_bytes(status, body, "application/json; charset=utf-8")

    def do_GET(self):
        if not self.same_origin():
            self.send_error(HTTPStatus.FORBIDDEN)
            return
        path = urlsplit(self.path).path
        if path in STATIC_FILES:
            filename, media_type = STATIC_FILES[path]
            self.send_bytes(
                HTTPStatus.OK, (WEB_FILES / filename).read_bytes(), media_type
            )
        elif path == "/capabilities":
            self.send_json(
                HTTPStatus.OK,
                {
                    "visual": self.server.analyzer is not None,
                    "cloud": isinstance(self.server.analyzer, GLMFlashAnalyzer),
                    "slide_preview": self.server.slide_preview,
                },
            )
        elif path == "/sample":
            try:
                data = sample_deck()
            except ImportError:
                self.send_json(
                    HTTPStatus.SERVICE_UNAVAILABLE,
                    {"error": "示例课件需要安装 slides 和 vision 依赖。"},
                )
                return
            self.send_bytes(
                HTTPStatus.OK,
                data,
                "application/vnd.openxmlformats-officedocument.presentationml.presentation",
            )
        elif match := ASSET_ROUTE.fullmatch(path):
            job_id, image_path = match.groups()
            asset = self.server.directory / job_id / image_path
            if not asset.is_file():
                self.send_error(HTTPStatus.NOT_FOUND)
                return
            self.send_bytes(HTTPStatus.OK, asset.read_bytes(), "image/png")
        else:
            self.send_error(HTTPStatus.NOT_FOUND)

    def do_POST(self):
        self.connection.settimeout(30)
        self.close_connection = True
        request = urlsplit(self.path)
        if not self.same_origin() or request.path != "/parse":
            self.send_json(
                HTTPStatus.FORBIDDEN, {"error": "当前请求无法访问本地解析服务。"}
            )
            return
        options = parse_qs(request.query)
        filename = re.split(r"[/\\]", options.get("filename", [""])[0])[-1]
        suffix = Path(filename).suffix.lower()
        if suffix not in (".ppt", ".pptx", ".pdf", ".mp4", *IMAGE_FORMATS):
            self.send_json(
                HTTPStatus.BAD_REQUEST,
                {"error": "请选择 PPT、PPTX、PDF、MP4 或受支持的图片。"},
            )
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            frame_count = int(options.get("frames", ["6"])[0])
            if length <= 0 or not 1 <= frame_count <= 24:
                raise ValueError
        except ValueError:
            self.send_json(
                HTTPStatus.BAD_REQUEST,
                {"error": "文件不能为空，视频抽帧数须在 1 到 24 之间。"},
            )
            return
        if length > UPLOAD_LIMIT:
            self.send_json(
                HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
                {"error": "单个文件不能超过 100 MB。"},
            )
            return
        if not self.server.parse_lock.acquire(blocking=False):
            self.send_json(
                HTTPStatus.CONFLICT, {"error": "当前正在解析另一个文件，请稍后再试。"}
            )
            return

        job = uuid4().hex
        directory = self.server.directory / job
        keep_assets = False
        try:
            with TemporaryDirectory(dir=self.server.directory) as temp:
                source = Path(temp) / f"upload{suffix}"
                with source.open("wb") as destination:
                    remaining = length
                    while remaining:
                        chunk = self.rfile.read(min(remaining, 1024 * 1024))
                        if not chunk:
                            raise ValueError("文件上传未完成。")
                        destination.write(chunk)
                        remaining -= len(chunk)
                parser = MultimodalParser(
                    self.server.model,
                    asset_dir=directory,
                    visual_analyzer=(
                        self.server.analyzer
                        if options.get(
                            "semantic",
                            [
                                "0"
                                if isinstance(self.server.analyzer, GLMFlashAnalyzer)
                                else "1"
                            ],
                        )[0]
                        == "1"
                        else None
                    ),
                    soffice=self.server.soffice,
                    render_slides=options.get("render", ["0"])[0] == "1"
                    and suffix in {".ppt", ".pptx"},
                    frame_count=frame_count,
                )
                result = parser.parse(
                    course_id="demo", source_id=f"local-{job}", path=source
                )
                result["filename"] = filename
            self.send_json(
                HTTPStatus.OK, {"result": result, "asset_base": f"/assets/{job}/"}
            )
            keep_assets = True
        except NoEvidenceError as exc:
            self.send_json(
                HTTPStatus.UNPROCESSABLE_ENTITY,
                {
                    "error": "没有提取到可查看的课程内容。",
                    "issues": [
                        item.model_dump(mode="json", exclude_none=True)
                        for item in exc.issues
                    ],
                },
            )
        except (ValueError, OSError, RuntimeError) as exc:
            self.send_json(HTTPStatus.UNPROCESSABLE_ENTITY, {"error": str(exc)})
        except Exception:
            self.log_error("Unexpected parser failure")
            self.send_json(
                HTTPStatus.INTERNAL_SERVER_ERROR,
                {"error": "解析失败，请检查文件格式后重试。"},
            )
        finally:
            if not keep_assets and directory.exists():
                rmtree(directory)
            self.server.parse_lock.release()


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--port", type=int, default=8765)
    cli.add_argument("--model", default="base")
    cli.add_argument("--soffice", type=Path)
    backend = cli.add_mutually_exclusive_group()
    backend.add_argument(
        "--glm-flash", action="store_true", help="使用智谱 GLM-4.6V-Flash。"
    )
    backend.add_argument("--vision-model", type=Path, help="本地 SmolVLM 模型目录。")
    args = cli.parse_args()
    try:
        analyzer = SmolVLMAnalyzer(args.vision_model) if args.vision_model else None
        if args.glm_flash:
            analyzer = GLMFlashAnalyzer()
    except ValueError as exc:
        cli.error(str(exc))
    with TemporaryDirectory(prefix="course-demo-") as temp:
        with DemoServer(
            args.port, Path(temp), args.model, args.soffice, analyzer
        ) as server:
            print(f"http://127.0.0.1:{server.server_port}", flush=True)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass


if __name__ == "__main__":
    main()
