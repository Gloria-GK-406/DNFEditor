# DNF PVF 解析文档

本目录按**文件类型**记录 DNF(台服) PVF 各层的二进制格式与解析方法。每篇文档对应
`pvf/` 下的一个解析器模块。

## 文档索引

| 文档 | 解析器 | 覆盖内容 |
| --- | --- | --- |
| [pvf-container.md](pvf-container.md) | `pvf/container.py` | `.pvf` 容器：头部 / 目录树 / 数据区 / 加解密 / CRC |
| [tagged-script.md](tagged-script.md) | `pvf/script.py` | 标签脚本(`.equ/.act/...`) + `stringtable.bin` |
| [ani-animation.md](ani-animation.md) | `pvf/ani.py` | `.ani` 动画 |

## 文件名 → 格式 → 解析器 对照

PVF 内部文件**按内容而非后缀**识别(见各解析器的 `is_*` 自检)。常见后缀归类如下：

| 后缀 / 文件名 | 格式 | 解析器 | 文本化 |
| --- | --- | --- | --- |
| `.pvf` | 容器 | `container` | — (解包成 `data/`) |
| `.equ .act .stk .key .ai .aic .atk .als .apd .ptl .chr .god .skl ...` | 标签脚本(头 `b0 d0`) | `script` | ✅ 完整往返 |
| `.lst` | 多为标签脚本；`n_string.lst` 例外，保持二进制 | `script` | ✅ / 保留 |
| `.ani` | 动画 | `ani` | ✅ 非空文件 100% 可往返(空/过短文件保留二进制) |
| `stringtable.bin` | 字符串表(索引权威) | `script.StringTable` | ❌ 始终保留二进制 |
| `.img .ogg .wav ...` | 资源(不在 Script.pvf 内) | — | — |

> 凡是 `script.is_tagged()` / `ani.is_ani()` **无法自检通过**的文件，一律保持二进制
> 原样打包，绝不破坏数据。文本化是"能无损就转，不能就留"。

## 工作流

```
python -m pvf.cli.unpack    Script.pvf data        # 1. 解包成二进制文件树 + manifest
python -m pvf.cli.decompile data                   # 2. 标签脚本/动画 二进制->明文(原地)
#   编辑 data/ 下的明文文件(新增/修改/删除)
python -m pvf.cli.compile   data                   # 3. 明文->二进制(原地) + 重建 stringtable
python -m pvf.cli.pack      data Script_new.pvf     # 4. 打包成可被游戏加载的 PVF
```

- 未做任何编辑时，`unpack` → `pack` 可得到与原文件**逐字节一致**的 PVF。
- 新增/修改的字符串按 **big5(繁体)** 编码写回 `stringtable.bin`，且只向表尾追加，
  已有索引不变。
- 路径字节以 latin-1 双射成文件名，含 CJK 的文件名在资源管理器里看似乱码，但字节
  完全保真。

## 测试

```
python -m pytest                       # 全部(集成测试缺 Script.pvf 时自动跳过)
python -m pytest -m "not integration"  # 仅自包含单元测试(秒级)
```
