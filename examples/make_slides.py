"""Create the synthetic PowerPoint used by the convolution example."""

import argparse
from pathlib import Path

from pptx import Presentation


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    deck = Presentation()
    slide = deck.slides.add_slide(deck.slide_layouts[1])
    slide.shapes.title.text = "卷积输出尺寸核查"
    slide.placeholders[1].text = "输入 32×32，卷积核 3×3，步长 1，填充 0。"
    slide = deck.slides.add_slide(deck.slide_layouts[1])
    slide.shapes.title.text = "计算结果"
    slide.placeholders[1].text = "输出尺寸为30×30。"
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("xb") as output:
        deck.save(output)


if __name__ == "__main__":
    main()
