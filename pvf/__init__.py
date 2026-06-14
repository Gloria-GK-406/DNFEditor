"""DNF PVF 工具库：解包/打包 PVF，并在标签脚本与动画的二进制与可读文本间互转。

子模块
  container  PVF 容器格式(头/目录树/数据区/加解密/CRC)
  script     标签脚本编解码(.equ/.act/... + stringtable)
  ani        .ani 动画编解码
  textmode   目录级 反编译/编译 调度(识别标记、保留二进制)

命令行(见 pvf.cli)：
  python -m pvf.cli.unpack    Script.pvf data
  python -m pvf.cli.decompile data
  python -m pvf.cli.compile   data
  python -m pvf.cli.pack      data Script_new.pvf
"""
from . import ani, container, script, textmode

__all__ = ["container", "script", "ani", "textmode"]
__version__ = "0.1.0"
