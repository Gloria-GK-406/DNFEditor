"""测试公共夹具。"""
import struct

import pytest

from pvf import script as S

# count=0 的最小 stringtable：u32 count(0) + u32 offset[0](=4)
_EMPTY_ST = struct.pack("<I", 0) + struct.pack("<I", 4)


def build_stringtable(items):
    """用一组字符串构造只读 StringTable。

    items 中每项可为 str(按 big5 编码)或 bytes(原样)。返回重新解析过的、
    干净的 StringTable，便于测试索引/追加/往返。
    """
    st = S.StringTable(_EMPTY_ST)
    for it in items:
        raw = it if isinstance(it, bytes) else it.encode(S.ENCODING)
        st.intern_bytes(raw, append=True)
    return S.StringTable(st.to_bytes())


@pytest.fixture
def make_stringtable():
    """返回 build_stringtable 工厂，测试里按需构造 stringtable。"""
    return build_stringtable
