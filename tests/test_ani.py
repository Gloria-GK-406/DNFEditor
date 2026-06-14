"""pvf.ani：二进制 <-> AST <-> 文本 往返。"""
import struct

import pytest

from pvf import ani as A


def _ast():
    return {
        "framesCount": 2,
        "resources": [b"sprite/x.img", b"sprite/y.img"],
        "gparams": [(0, b"\x01"), (1, b"\x00")],  # LOOP / SHADOW
        "frames": [
            {
                "imgId": 0, "imgParam": 1, "x": 10, "y": -20,
                "props": [
                    (12, struct.pack("<i", 100)),        # delay
                    (3, struct.pack("<H", 2)),           # coord
                    (7, struct.pack("<ff", 1.5, 2.0)),   # rate(两个 float)
                    (9, struct.pack("<I", 0xAABBCCDD)),  # rgba
                    (16, struct.pack("<i", 5) + b"snd.x"),  # sound
                ],
                "boxes": [(15, struct.pack("<6i", 1, 2, 3, 4, 5, 6))],
            },
            {
                "imgId": 1, "imgParam": 0, "x": 0, "y": 0,
                "props": [(25, b""), (17, b"")],         # loopstart / preload
                "boxes": [],
            },
        ],
    }


def test_serialize_parse_roundtrip():
    ast = _ast()
    blob = A.serialize_ani(ast)
    assert A.is_ani(blob)
    assert A.parse_ani(blob) == ast


def test_text_roundtrip():
    blob = A.serialize_ani(_ast())
    text = A.to_text(blob)
    assert text.startswith("#pvf ani")
    assert A.to_binary(text) == blob


def test_text_is_human_readable():
    text = A.to_text(A.serialize_ani(_ast()))
    assert "frames 2" in text
    assert "res `sprite/x.img`" in text
    assert "delay 100" in text
    assert "rgba aabbccdd" in text
    assert "sound `snd.x`" in text


def test_is_ani_rejects_garbage():
    assert not A.is_ani(b"")
    assert not A.is_ani(b"\x00\x01\x02")
    assert A.parse_ani(b"\xff\xff\xff\xff" * 4) is None  # 帧数巨大 -> 越界
