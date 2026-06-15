# DNF 台服 PVF 工具

把 DNF 台服的 `Script.pvf` 解密还原成普通文件，把标签脚本与动画在二进制与**可读明文**
之间互转，编辑后再打包回**符合标准、游戏可加载**的 PVF。

## 安装

```
pip install -e .            # 安装 pvf 包及依赖(numpy)
pip install -e .[test]      # 额外装 pytest
```

也可不安装、直接在仓库根目录用 `python -m pvf.cli.<命令>` 运行。

## 工作流

```
python -m pvf.cli.unpack    Script.pvf data        # 1. 解包成二进制文件树 + manifest
python -m pvf.cli.decompile data                   # 2. 标签脚本/动画 二进制->明文(原地)
#   编辑 data/ 下的明文文件(新增 / 修改 / 删除)
python -m pvf.cli.compile   data                   # 3. 明文->二进制(原地) + 重建 stringtable
python -m pvf.cli.pack      data Script_new.pvf     # 4. 打包成可加载的 PVF
```

装好后也可用控制台命令：`pvf-unpack` / `pvf-decompile` / `pvf-compile` / `pvf-pack`。

**根目录便捷脚本**（最常用的解包/打包，固定走 `data/` 与 `output/`）：

```
python unpack.py <Script.pvf>      # 删除现有 data/，把 PVF 解包到 data/
python pack.py   [输出文件名]       # 把 data/ 打包到 output/(默认 output/Script.pvf)
```

- 不做编辑时，`unpack` → `pack` 得到与原文件**逐字节一致**的 PVF。
- 步骤 2、3 可跳过——若只想增删/替换二进制文件，直接 `unpack` 后 `pack` 即可。
- 新增/修改的字符串按 **big5(繁体)** 编码写回 `stringtable.bin`，只向表尾追加，已有
  索引不变。
- 无法无损文本化的文件(非标签脚本/非 `.ani`)保持二进制，照常打包；标签脚本与非空
  `.ani` 均 100% 支持文本往返。

## 项目结构

```
pvf/                核心库
  container.py      PVF 容器(头/目录树/数据区/加解密/CRC)
  script.py         标签脚本 + stringtable
  ani.py            .ani 动画
  textmode.py       目录级 反编译/编译 调度
  cli/              命令行入口(unpack/pack/decompile/compile)
tests/              单元测试 + 集成测试
docs/               各文件类型的格式与解析文档
references/         第三方参考(PvfAnimation.cpp/.h)
```

格式细节见 [`docs/`](docs/README.md)：
[容器](docs/pvf-container.md) · [标签脚本](docs/tagged-script.md) · [动画](docs/ani-animation.md)。

## 测试

```
python -m pytest                       # 全部
python -m pytest -m "not integration"  # 仅自包含单元测试(秒级)
```

集成测试(`tests/test_integration.py`)会对真实 `Script.pvf` 抽样校验 CRC、重加密与
文本往返；缺少该文件时自动跳过。

## 说明

- 路径字节用 latin-1 双射成文件名(无损往返)；含 CJK 的文件名在资源管理器里看似乱码，
  但字节完全保真，可正常编辑。
- `data/`、`*.pvf`、`*.manifest.json` 体积大且可由 `Script.pvf` 复现，已在 `.gitignore`
  中排除，不纳入版本控制。
