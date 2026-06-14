"""文本模式核心：把 data/ 里的标签脚本在二进制与可读文本之间互转。

分层工作流:
    python -m pvf.cli.unpack    Script.pvf data   # 解包成二进制
    python -m pvf.cli.decompile data              # 标签脚本/动画 二进制->文本(原地)
    (编辑 data/ 里的文本文件)
    python -m pvf.cli.compile   data              # 文本->二进制(原地) + 重建 stringtable.bin
    python -m pvf.cli.pack      data Script_new.pvf  # 打包

要点:
  - 文本文件首行标记 `#pvf tagged`，便于编译时识别(新建文件也照此即可)。
  - 文本以 UTF-8 存盘；字符串字面量在编译时按 big5(繁体)写回 stringtable。
  - stringtable.bin / n_string.lst 始终保持二进制(它们是索引权威，避免改动导致索引错位)。
    修改/新增字符串时只会向 stringtable 末尾追加，已有索引不变，不影响其它文件。
"""
import os

from . import script as S
from . import ani as A

MARKER = "#pvf tagged\n"
MARKER_B = MARKER.encode("utf-8")
ANI_MARKER_B = b"#pvf ani"
KEEP_BINARY = {"stringtable.bin", "n_string.lst"}


def _walk(data_dir):
    for root, _dirs, files in os.walk(data_dir):
        for name in files:
            fs = os.path.join(root, name)
            rel = os.path.relpath(fs, data_dir).replace(os.sep, "/")
            yield fs, rel


def load_stringtable(data_dir) -> S.StringTable:
    with open(os.path.join(data_dir, "stringtable.bin"), "rb") as f:
        return S.StringTable(f.read())


def decompile_dir(data_dir, progress=None):
    """把标签脚本文件原地转成文本。返回 (转换数, 跳过数)。"""
    st = load_stringtable(data_dir)
    st.reverse()
    done = skip = 0
    n = 0
    for fs, rel in _walk(data_dir):
        n += 1
        if rel in KEEP_BINARY:
            skip += 1
            continue
        with open(fs, "rb") as f:
            content = f.read()
        if content.startswith(MARKER_B) or content.startswith(ANI_MARKER_B):  # 已是文本
            skip += 1
            continue
        if S.is_tagged(content):
            text = MARKER + S.to_text(content, st)
        elif A.is_ani(content):
            text = A.to_text(content)        # 已含首行 "#pvf ani"
        else:
            skip += 1
            continue
        with open(fs, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        done += 1
        if progress and n % 50000 == 0:
            progress(n, done)
    return done, skip


def compile_dir(data_dir, progress=None):
    """把文本文件原地转回二进制，并在有新串时重建 stringtable.bin。
    返回 (编译数, 追加的字符串数)。"""
    st = load_stringtable(data_dir)
    st.reverse()
    done = 0
    n = 0
    for fs, rel in _walk(data_dir):
        n += 1
        if rel in KEEP_BINARY:
            continue
        with open(fs, "rb") as f:
            content = f.read()
        if content.startswith(MARKER_B):
            text = content[len(MARKER_B):].decode("utf-8")
            binary = S.to_binary(text, st, append=True)
        elif content.startswith(ANI_MARKER_B):
            binary = A.to_binary(content.decode("utf-8"))
        else:                                 # 非文本，保持原样
            continue
        with open(fs, "wb") as f:
            f.write(binary)
        done += 1
        if progress and n % 50000 == 0:
            progress(n, done)
    if st.dirty:
        with open(os.path.join(data_dir, "stringtable.bin"), "wb") as f:
            f.write(st.to_bytes())
    return done, st.appended
