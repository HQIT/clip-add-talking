"""
命令行接口
"""

import argparse
import logging
import sys

from .composer import compose, PipConfig, PipPosition, PipStyle, PipSize


def main():
    parser = argparse.ArgumentParser(
        prog="clip-add-talking",
        description="给视频片段添加讲话人画中画",
    )
    
    parser.add_argument("background", help="背景视频路径")
    parser.add_argument("talking", help="讲话人视频路径")
    parser.add_argument("-o", "--output", help="输出视频路径")
    
    # 位置参数（坐标）
    parser.add_argument("--x", type=int, help="画中画 X 坐标")
    parser.add_argument("--y", type=int, help="画中画 Y 坐标")
    
    # 样式参数
    parser.add_argument(
        "-s", "--shape",
        choices=["none", "square", "rounded", "circle"],
        default="rounded",
        help="外框形状 (默认: rounded)",
    )
    parser.add_argument("--corner-radius", type=int, default=20, help="圆角半径 (默认: 20)")
    
    # 大小参数
    parser.add_argument("--pip-width", type=int, default=320, help="画中画宽度 (默认: 320)")
    parser.add_argument("--pip-height", type=int, default=320, help="画中画高度 (默认: 320)")
    
    # 编码参数
    parser.add_argument("--crf", type=int, default=23, help="视频质量 (默认: 23)")
    parser.add_argument("-v", "--verbose", action="store_true", help="详细输出")
    parser.add_argument("--version", action="version", version="%(prog)s 0.1.0")
    
    args = parser.parse_args()
    
    # 配置日志
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(levelname)s: %(message)s",
    )
    
    # 构建配置
    config = PipConfig(
        position=PipPosition(
            x=args.x,
            y=args.y,
        ),
        style=PipStyle(
            shape=args.shape,
            corner_radius=args.corner_radius,
        ),
        size=PipSize(
            width=args.pip_width,
            height=args.pip_height,
        ),
    )
    
    # 执行合成
    result = compose(
        background=args.background,
        talking=args.talking,
        output=args.output,
        config=config,
        crf=args.crf,
    )
    
    if result.success:
        print(f"✓ 输出: {result.output_path}")
    else:
        print(f"✗ 失败: {result.error}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
