"""课程插件接口。运行 python course_plugin.py example.json 检查返回格式。"""
import json
import math
import sys
from pathlib import Path
from typing import Protocol


class CoursePlugin(Protocol):
    def parse(self, *, course_id: str, source_id: str, path: Path) -> dict:
        """一次处理一个本地文件，返回 JSON 可序列化字典。解析失败时抛出异常。"""
        ...


def validate(data: dict) -> None:
    def require(ok, field):
        if not ok:
            raise ValueError(field)

    def nonempty(value):
        return isinstance(value, str) and bool(value.strip())

    require(isinstance(data, dict), "返回值必须为对象")
    for key in ("course_id", "source_id"):
        require(nonempty(data.get(key)), key)
    kind = data.get("kind")
    require(kind in ("video", "pptx"), "kind")
    items = data.get("segments")
    require(isinstance(items, list) and items, "segments 不能为空")
    seen = set()
    for i, item in enumerate(items):
        prefix = f"segments[{i}] "
        require(isinstance(item, dict), prefix + "必须为对象")
        key = item.get("segment_id")
        require(nonempty(key) and key not in seen, prefix + "segment_id 缺失或重复")
        seen.add(key)
        require(nonempty(item.get("text")), prefix + "text")
        methods = ("asr", "ocr", "visual") if kind == "video" else ("slide_text", "ocr", "visual")
        require(item.get("method") in methods, prefix + "method")
        if kind == "video":
            a, b = item.get("start_s"), item.get("end_s")
            require(all(type(t) in (int, float) and math.isfinite(t) for t in (a, b))
                    and 0 <= a < b, prefix + "时间范围无效")
        else:
            require(type(item.get("page")) is int and item["page"] >= 1, prefix + "page 从 1 开始")
    json.dumps(data, allow_nan=False)


if __name__ == "__main__":
    for arg in sys.argv[1:]:
        validate(json.loads(Path(arg).read_text(encoding="utf-8-sig")))
        print("OK:", arg)
