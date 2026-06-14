"""pvf.textmode：目录级 反编译/编译 调度的字节级往返。"""
import os
import struct

from pvf import ani as A
from pvf import script as S
from pvf import textmode as T


def _write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)


def _read(path):
    with open(path, "rb") as f:
        return f.read()


def test_decompile_compile_roundtrip(tmp_path, make_stringtable):
    data = str(tmp_path / "data")
    st = make_stringtable(["標籤", "引號"])

    samples = {
        "stringtable.bin": st.to_bytes(),               # KEEP_BINARY，保持二进制
        "n_string.lst": S.HEADER,                       # KEEP_BINARY，即便像标签也不转
        "etc/a.equ": S.build_units(S.HEADER, [(5, 0), (2, 7), (7, 1)]),
        "ani/b.ani": A.serialize_ani({
            "framesCount": 1, "resources": [b"x.img"], "gparams": [],
            "frames": [{"imgId": 0, "imgParam": 0, "x": 1, "y": 2,
                        "props": [(12, struct.pack("<i", 3))], "boxes": []}],
        }),
        "misc/c.bin": b"\x00\x01\x02\x03not-a-script",   # 普通二进制，原样保留
    }
    for rel, content in samples.items():
        _write(os.path.join(data, rel.replace("/", os.sep)), content)

    done, _skip = T.decompile_dir(data)
    assert done == 2  # 仅 .equ 与 .ani 被转

    assert _read(os.path.join(data, "etc", "a.equ")).startswith(T.MARKER_B)
    assert _read(os.path.join(data, "ani", "b.ani")).startswith(T.ANI_MARKER_B)
    assert _read(os.path.join(data, "misc", "c.bin")) == samples["misc/c.bin"]
    assert _read(os.path.join(data, "n_string.lst")) == S.HEADER  # 未被反编译

    comp, appended = T.compile_dir(data)
    assert comp == 2 and appended == 0

    for rel, content in samples.items():
        assert _read(os.path.join(data, rel.replace("/", os.sep))) == content, rel
