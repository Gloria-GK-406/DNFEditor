"""pvf.script：stringtable / 单元解析 / 文本往返(含 big5 追加与原始字节兜底)。"""
import struct

import pytest

from pvf import script as S


def _tagged(units):
    return S.build_units(S.HEADER, units)


# ---------------- stringtable ----------------

def test_stringtable_roundtrip_and_canonical():
    # 真实游戏表里同一字节串会出现在多个物理索引，这里直接拼一张含重复项的表
    st = S.StringTable(_build_raw_st([b"foo", b"bar", b"foo"]))
    rev = st.reverse()
    assert rev[b"foo"] == 0          # 规范索引取首次出现
    assert rev[b"bar"] == 1
    assert st.get_bytes(2) == b"foo"  # 索引 2 的物理字节仍是 foo
    st2 = S.StringTable(st.to_bytes())
    assert [st2.get_bytes(i) for i in range(st2.count)] == \
           [st.get_bytes(i) for i in range(st.count)]


def test_intern_append(make_stringtable):
    st = make_stringtable(["a"])
    assert st.intern_bytes(b"a", append=False) == 0
    with pytest.raises(KeyError):
        st.intern_bytes(b"new", append=False)
    i = st.intern_bytes(b"new", append=True)
    assert i == 1 and st.dirty and st.appended == 1


# ---------------- 单元 <-> 二进制 ----------------

def test_parse_build_units_roundtrip():
    content = _tagged([(2, 7), (4, 0x40000000)])
    h2, units = S.parse_units(content)
    assert h2 == S.HEADER and units == [(2, 7), (4, 0x40000000)]
    assert S.build_units(h2, units) == content


def test_is_tagged():
    assert S.is_tagged(S.HEADER)                                   # 0 单元也合法
    assert S.is_tagged(_tagged([(2, 1)]))
    assert not S.is_tagged(b"\xb0\xd0\x01")                        # 长度非 5 的倍数
    assert not S.is_tagged(b"XXdata!")                             # 文件头不对
    assert not S.is_tagged(S.HEADER + bytes([99]) + b"\x00\x00\x00\x00")  # 非法 type


# ---------------- 文本往返 ----------------

def test_text_roundtrip_basic_types(make_stringtable):
    st = make_stringtable(["標籤", "引號文字"])  # big5 繁体
    units = [
        (5, 0),                                                # [標籤]
        (2, struct.unpack("<I", struct.pack("<i", -42))[0]),  # 整数 -42
        (4, struct.unpack("<I", struct.pack("<f", 3.5))[0]),  # 浮点 3.5
        (7, 1),                                               # `引號文字`
    ]
    content = _tagged(units)
    text = S.to_text(content, st)
    back = S.to_binary(text, S.StringTable(st.to_bytes()), append=True)
    assert back == content


def test_text_roundtrip_nstring_and_int3(make_stringtable):
    st = make_stringtable(["x"])
    units = [(3, 5), (9, 11), (10, 22), (5, 0)]  # type3 整数 + n_string 引用 + 标签
    content = _tagged(units)
    text = S.to_text(content, st)
    back = S.to_binary(text, S.StringTable(st.to_bytes()), append=True)
    assert back == content


def test_decompile_is_idempotent(make_stringtable):
    """文本再编译再反编译应得到同样的文本。"""
    st = make_stringtable(["甲", "乙"])
    content = _tagged([(5, 0), (2, 1), (7, 1), (4, struct.unpack("<I", struct.pack("<f", 1.25))[0])])
    text1 = S.to_text(content, st)
    binary = S.to_binary(text1, S.StringTable(st.to_bytes()), append=True)
    text2 = S.to_text(binary, st)
    assert text1 == text2


def test_big5_new_string_appends(make_stringtable):
    st = make_stringtable(["原有"])
    text = "[原有]\n[測試]\n"  # 第二个标签是新串，需 big5 编码并追加
    binary = S.to_binary(text, st, append=True)
    assert st.appended == 1
    # 用更新后的表反编译应还原同样文本(type5 各自成行)
    st2 = S.StringTable(st.to_bytes())
    assert S.to_text(binary, st2) == text


def test_non_big5_bytes_use_raw_fallback():
    # 直接构造一张含非 big5 字节串的表
    st = S.StringTable(_build_raw_st([b"\xff\xfe\x01"]))
    content = _tagged([(5, 0)])
    text = S.to_text(content, st)
    assert "{{raw5" in text          # 无法 big5 往返 -> 存原始字节
    back = S.to_binary(text, S.StringTable(_build_raw_st([b"\xff\xfe\x01"])), append=True)
    assert back == content


def test_tagged_trailing_pad_roundtrips(make_stringtable):
    """容忍末尾 1~3 个补齐到 4 字节边界的零字节(与 .ani 同款)。"""
    st = make_stringtable(["甲", "乙"])
    base = _tagged([(5, 0), (2, 7), (7, 1)])  # 2 + 3*5 = 17 字节
    for pad in (1, 2, 3):
        content = base + b"\x00" * pad
        assert S.is_tagged(content), f"pad={pad} 应被识别为标签"
        text = S.to_text(content, st)
        back = S.to_binary(text, S.StringTable(st.to_bytes()), append=True)
        assert back == content, f"pad={pad} 未字节往返"


def test_tagged_nonzero_trailing_rejected():
    base = _tagged([(2, 7)])           # 2 + 5 = 7 字节
    assert not S.is_tagged(base + b"\x01")      # 尾部非零 -> 不是标签
    assert not S.is_tagged(base + b"\x00\x00\x00\x00")  # 4 个补齐字节(>3) -> 不容忍


def _build_raw_st(raws):
    """直接拼出含任意字节串的 stringtable.bin。"""
    count = len(raws)
    blob_start = (count + 1) * 4
    offsets, pos = [], blob_start
    for r in raws:
        offsets.append(pos); pos += len(r)
    offsets.append(pos)
    idx = b"".join(struct.pack("<I", o) for o in offsets) + b"".join(raws)
    return struct.pack("<I", count) + idx
