"""
clip-add-talking - 给视频片段添加讲话人画中画
"""

from .composer import (
    compose,
    compose_from_dict,
    Position,
    FrameStyle,
    PipConfig,
    PipPosition,
    PipStyle,
    PipSize,
    ComposeResult,
)

__version__ = "0.1.0"
__all__ = [
    "compose",
    "compose_from_dict",
    "Position",
    "FrameStyle",
    "PipConfig",
    "PipPosition",
    "PipStyle",
    "PipSize",
    "ComposeResult",
]
