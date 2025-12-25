"""
核心合成逻辑 - 视频画中画叠加
"""

import os
import subprocess
import tempfile
import logging
from typing import Optional, Union
from dataclasses import dataclass, field
from enum import Enum

logger = logging.getLogger(__name__)


class Position(Enum):
    """画中画预设位置"""
    TOP_LEFT = "TL"
    TOP_RIGHT = "TR"
    BOTTOM_LEFT = "BL"
    BOTTOM_RIGHT = "BR"
    CENTER = "C"
    CUSTOM = "CUSTOM"  # 自定义坐标


class FrameStyle(Enum):
    """外框样式"""
    NONE = "none"           # 无边框
    SQUARE = "square"       # 正方形
    ROUNDED = "rounded"     # 圆角矩形
    CIRCLE = "circle"       # 圆形


@dataclass
class PipPosition:
    """
    画中画位置配置
    
    支持：
    - 预设位置：preset = "BR"
    - 自定义坐标：x=100, y=200
    - 百分比：x_percent=0.9, y_percent=0.9（相对于背景视频）
    """
    preset: Optional[str] = "BR"  # 预设位置
    x: Optional[int] = None       # 自定义 X 坐标
    y: Optional[int] = None       # 自定义 Y 坐标
    x_percent: Optional[float] = None  # X 百分比 (0.0-1.0)
    y_percent: Optional[float] = None  # Y 百分比 (0.0-1.0)
    margin: int = 20              # 边距（预设位置时使用）
    
    def to_expr(self, pip_width: int, pip_height: int) -> str:
        """生成 ffmpeg overlay 位置表达式"""
        # 自定义坐标（只要有一个就用坐标模式）
        if self.x is not None or self.y is not None:
            x = self.x if self.x is not None else 0
            y = self.y if self.y is not None else 0
            return f"{x}:{y}"
        
        # 百分比位置
        if self.x_percent is not None or self.y_percent is not None:
            x_pct = self.x_percent if self.x_percent is not None else 0.5
            y_pct = self.y_percent if self.y_percent is not None else 0.5
            x_expr = f"(main_w-overlay_w)*{x_pct}"
            y_expr = f"(main_h-overlay_h)*{y_pct}"
            return f"{x_expr}:{y_expr}"
        
        # 预设位置（fallback）
        m = self.margin
        presets = {
            "TL": f"{m}:{m}",
            "TR": f"main_w-overlay_w-{m}:{m}",
            "BL": f"{m}:main_h-overlay_h-{m}",
            "BR": f"main_w-overlay_w-{m}:main_h-overlay_h-{m}",
            "C": "(main_w-overlay_w)/2:(main_h-overlay_h)/2",
        }
        return presets.get(self.preset, presets["BR"])


@dataclass
class PipStyle:
    """
    画中画样式配置
    
    支持：
    - 形状：none, square, rounded, circle
    - 圆角半径
    - 边框颜色、宽度
    - 阴影效果
    """
    shape: str = "rounded"         # 形状
    corner_radius: int = 20        # 圆角半径
    border_width: int = 0          # 边框宽度
    border_color: str = "white"    # 边框颜色
    shadow: bool = False           # 是否有阴影
    shadow_opacity: float = 0.5    # 阴影透明度
    shadow_offset: int = 5         # 阴影偏移


@dataclass
class PipSize:
    """
    画中画大小配置
    
    支持：
    - 固定大小：width=320, height=320
    - 百分比：width_percent=0.25（占背景的 25%）
    """
    width: Optional[int] = 320
    height: Optional[int] = 320
    width_percent: Optional[float] = None   # 相对背景宽度的百分比
    height_percent: Optional[float] = None  # 相对背景高度的百分比
    
    def to_scale_expr(self) -> str:
        """生成 ffmpeg scale 表达式"""
        if self.width_percent is not None:
            w = f"iw*{self.width_percent}"
        else:
            w = str(self.width)
        
        if self.height_percent is not None:
            h = f"ih*{self.height_percent}"
        else:
            h = str(self.height)
        
        return f"{w}:{h}"


@dataclass
class PipConfig:
    """
    画中画完整配置（用于 Web 前端传参）
    """
    position: PipPosition = field(default_factory=PipPosition)
    style: PipStyle = field(default_factory=PipStyle)
    size: PipSize = field(default_factory=PipSize)
    
    @classmethod
    def from_dict(cls, data: dict) -> "PipConfig":
        """从字典创建配置（方便 Web API 调用）"""
        position = PipPosition(**data.get("position", {}))
        style = PipStyle(**data.get("style", {}))
        size = PipSize(**data.get("size", {}))
        return cls(position=position, style=style, size=size)


@dataclass
class ComposeResult:
    """合成结果"""
    success: bool
    output_path: Optional[str] = None
    error: Optional[str] = None


def _build_pip_filter(config: PipConfig) -> str:
    """构建画中画滤镜表达式"""
    size = config.size
    style = config.style
    position = config.position
    
    # 获取尺寸
    if size.width_percent is not None or size.height_percent is not None:
        # 百分比尺寸需要在运行时计算，这里用固定值
        pip_w = size.width or 320
        pip_h = size.height or 320
    else:
        pip_w = size.width
        pip_h = size.height
    
    pos_expr = position.to_expr(pip_w, pip_h)
    shape = style.shape
    
    # 基础缩放
    scale_filter = f"scale={pip_w}:{pip_h}"
    
    if shape == "none" or shape == "square":
        # 无边框或正方形
        filter_expr = (
            f"[1:v]{scale_filter}[pip];"
            f"[0:v][pip]overlay={pos_expr}:shortest=1"
        )
    
    elif shape == "circle":
        # 圆形
        radius = min(pip_w, pip_h) // 2
        filter_expr = (
            f"[1:v]{scale_filter}[pip_scaled];"
            f"[pip_scaled]format=yuva420p,"
            f"geq=lum='p(X,Y)':a='if(gt(pow(X-{pip_w}/2,2)+pow(Y-{pip_h}/2,2),pow({radius},2)),0,255)'[pip];"
            f"[0:v][pip]overlay={pos_expr}:shortest=1"
        )
    
    elif shape == "rounded":
        # 圆角矩形
        r = style.corner_radius
        filter_expr = (
            f"[1:v]{scale_filter},format=yuva420p,"
            f"geq=lum='p(X,Y)':"
            f"a='if(lt(X,{r})*lt(Y,{r})*gt(pow(X-{r},2)+pow(Y-{r},2),pow({r},2))"
            f"+lt(X,{r})*gt(Y,{pip_h}-{r})*gt(pow(X-{r},2)+pow(Y-({pip_h}-{r}),2),pow({r},2))"
            f"+gt(X,{pip_w}-{r})*lt(Y,{r})*gt(pow(X-({pip_w}-{r}),2)+pow(Y-{r},2),pow({r},2))"
            f"+gt(X,{pip_w}-{r})*gt(Y,{pip_h}-{r})*gt(pow(X-({pip_w}-{r}),2)+pow(Y-({pip_h}-{r}),2),pow({r},2))"
            f",0,255)'[pip];"
            f"[0:v][pip]overlay={pos_expr}:shortest=1"
        )
    
    else:
        # 默认
        filter_expr = (
            f"[1:v]{scale_filter}[pip];"
            f"[0:v][pip]overlay={pos_expr}:shortest=1"
        )
    
    return filter_expr


def compose(
    background: str,
    talking: str,
    output: Optional[str] = None,
    config: Optional[PipConfig] = None,
    # 向后兼容的简化参数
    position: Union[Position, str, None] = None,
    style: Union[FrameStyle, str, None] = None,
    pip_width: Optional[int] = None,
    pip_height: Optional[int] = None,
    margin: Optional[int] = None,
    corner_radius: Optional[int] = None,
    video_codec: str = "libx264",
    audio_codec: str = "aac",
    crf: int = 23,
) -> ComposeResult:
    """
    将讲话人视频作为画中画叠加到背景视频上。
    
    Args:
        background: 背景视频路径
        talking: 讲话人视频路径
        output: 输出视频路径
        config: 完整配置对象（推荐，用于 Web API）
        
        # 简化参数（向后兼容）
        position: 预设位置
        style: 外框样式
        pip_width: 画中画宽度
        pip_height: 画中画高度
        margin: 边距
        corner_radius: 圆角半径
        
    Returns:
        ComposeResult
    """
    # 构建配置
    if config is None:
        config = PipConfig()
        
        # 应用简化参数
        if position is not None:
            if isinstance(position, Position):
                config.position.preset = position.value
            else:
                config.position.preset = position
        
        if style is not None:
            if isinstance(style, FrameStyle):
                config.style.shape = style.value
            else:
                config.style.shape = style
        
        if pip_width is not None:
            config.size.width = pip_width
        if pip_height is not None:
            config.size.height = pip_height
        if margin is not None:
            config.position.margin = margin
        if corner_radius is not None:
            config.style.corner_radius = corner_radius
    
    # 检查文件
    if not os.path.exists(background):
        return ComposeResult(success=False, error=f"Background not found: {background}")
    if not os.path.exists(talking):
        return ComposeResult(success=False, error=f"Talking video not found: {talking}")
    
    # 生成输出路径
    if not output:
        fd, output = tempfile.mkstemp(suffix=".mp4")
        os.close(fd)
    
    # 构建滤镜
    filter_complex = _build_pip_filter(config)
    
    # 构建 ffmpeg 命令
    cmd = [
        "ffmpeg",
        "-y",
        "-i", background,
        "-i", talking,
        "-filter_complex", filter_complex,
        "-c:v", video_codec,
        "-c:a", audio_codec,
        "-crf", str(crf),
        "-map", "0:a?",
        output,
    ]
    
    logger.info(f"Running: {' '.join(cmd)}")
    
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            check=True,
        )
        logger.info(f"Output: {output}")
        return ComposeResult(success=True, output_path=output)
        
    except subprocess.CalledProcessError as e:
        error_msg = e.stderr or str(e)
        logger.error(f"ffmpeg failed: {error_msg}")
        return ComposeResult(success=False, error=error_msg)
    
    except Exception as e:
        logger.error(f"Compose failed: {e}")
        return ComposeResult(success=False, error=str(e))


def compose_from_dict(
    background: str,
    talking: str,
    output: Optional[str] = None,
    pip_config: Optional[dict] = None,
    **kwargs,
) -> ComposeResult:
    """
    从字典配置合成（方便 Web API 调用）
    
    Example:
        compose_from_dict(
            "bg.mp4", "talking.mp4",
            pip_config={
                "position": {"preset": "BR", "margin": 30},
                "style": {"shape": "rounded", "corner_radius": 25},
                "size": {"width": 400, "height": 400}
            }
        )
    """
    config = PipConfig.from_dict(pip_config or {})
    return compose(background, talking, output, config=config, **kwargs)
