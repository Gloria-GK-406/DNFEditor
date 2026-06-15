"""DNF 标签脚本格式编解码：二进制 <-> 可读文本（字节级无损往返）。

二进制结构: 2 字节文件头(恒为 b0d0) + 若干 5 字节单元[type(1) + value(4 LE)]。
单元类型:
  2,3 = 整数(int32)        4 = 浮点(float32)
  5,6,8 = stringtable 字符串   7 = stringtable 字符串(带引号)
  9 = n_string 引用(占两个单元: 本单元 + 下一个 type10 单元)
字符串以 stringtable 索引存储，台服编码 big5。

文本格式(尽量贴近 DNF Utility 风格):
  整数:        72
  浮点:        3.5
  标签(5):     [name]
  引号串(7):   `文本`
  罕见/特殊:   {{...}} 显式标注，保证无损:
    {{i3 N}}            type3 整数
    {{s6 IDX}} {{s8 IDX}}  type6/8 字符串(按索引)
    {{idxT IDX}}        指定类型T的字符串、且强制用 IDX(非规范索引时)
    {{rawT HEX}}        type T 字符串、big5 无法往返时存原始字节
    {{n V9 V10}}        n_string 引用(保留两个原始值)
"""
import math
import re
import struct

HEADER = b"\xb0\xd0"
STRING_TYPES = (5, 6, 7, 8)
VALID_TYPES = (2, 3, 4, 5, 6, 7, 8, 9, 10)
ENCODING = "big5"


# ---------------- stringtable ----------------

class StringTable:
    """结构: u32 count + (count+1) 个 u32 偏移 + 字符串 blob。
    string n = blob[offset[n]:offset[n+1]]，偏移相对 count 之后。"""

    def __init__(self, data: bytes):
        self.count = struct.unpack("<I", data[:4])[0]
        self.idx = data[4:]
        self._raw = None
        self._rev = None
        self.dirty = False
        self.appended = 0

    def get_bytes(self, n: int) -> bytes:
        if self._raw is not None:
            return self._raw[n]
        s, e = struct.unpack("<II", self.idx[n * 4: n * 4 + 8])
        return self.idx[s:e]

    def all_raw(self):
        if self._raw is None:
            self._raw = [self.get_bytes(n) for n in range(self.count)]
        return self._raw

    def reverse(self):
        """字节串 -> 规范(首次出现)索引"""
        if self._rev is None:
            rev = {}
            for i, r in enumerate(self.all_raw()):
                if r not in rev:
                    rev[r] = i
            self._rev = rev
        return self._rev

    def intern_bytes(self, raw: bytes, append: bool) -> int:
        """返回字符串索引；不存在时：append=True 追加到表尾，否则报错。"""
        rev = self.reverse()
        i = rev.get(raw)
        if i is not None:
            return i
        if not append:
            raise KeyError(f"stringtable 中无此字符串(需追加): {raw[:40]!r}")
        raws = self.all_raw()
        i = len(raws)
        raws.append(raw)
        rev[raw] = i
        self.count = len(raws)
        self.dirty = True
        self.appended += 1
        return i

    def to_bytes(self) -> bytes:
        raws = self.all_raw()
        count = len(raws)
        blob_start = (count + 1) * 4
        offsets = []
        pos = blob_start
        for r in raws:
            offsets.append(pos)
            pos += len(r)
        offsets.append(pos)  # offset[count]
        idx = b"".join(struct.pack("<I", o) for o in offsets) + b"".join(raws)
        return struct.pack("<I", count) + idx


# ---------------- 二进制 <-> 单元 ----------------

def parse_units(content: bytes):
    """返回 (header2, [(type, value_uint32), ...])；非标签格式返回 None。

    容忍末尾 1~3 个补齐到 4 字节边界的零字节(与 .ani 同款；这些字节不计入单元)。
    """
    if len(content) < 2 or content[:2] != HEADER:
        return None
    rem = (len(content) - 2) % 5
    if rem and (rem > 3 or any(content[len(content) - rem:])):
        return None                 # 仅容忍 1~3 个零补齐字节
    n = (len(content) - 2) // 5
    units = []
    for i in range(n):
        t = content[2 + i * 5]
        if t not in VALID_TYPES:
            return None
        v = struct.unpack("<I", content[3 + i * 5: 7 + i * 5])[0]
        units.append((t, v))
    return content[:2], units


def build_units(header2: bytes, units) -> bytes:
    out = bytearray(header2)
    for t, v in units:
        out.append(t)
        out += struct.pack("<I", v & 0xFFFFFFFF)
    return bytes(out)


def is_tagged(content: bytes) -> bool:
    return parse_units(content) is not None


# ---------------- 字符串 文本<->字节 ----------------

def _esc(s: str, delim: str) -> str:
    out = []
    for ch in s:
        o = ord(ch)
        if ch == "\\":
            out.append("\\\\")
        elif ch == delim:
            out.append("\\" + ch)
        elif ch == "\n":
            out.append("\\n")
        elif ch == "\r":
            out.append("\\r")
        elif ch == "\t":
            out.append("\\t")
        elif o < 0x20:
            out.append(f"\\x{o:02x}")
        else:
            out.append(ch)
    return "".join(out)


_UNESC = re.compile(r"\\(\\|n|r|t|x[0-9a-fA-F]{2}|.)")


def _unesc(s: str) -> str:
    def rep(m):
        g = m.group(1)
        if g == "\\":
            return "\\"
        if g == "n":
            return "\n"
        if g == "r":
            return "\r"
        if g == "t":
            return "\t"
        if g and g[0] == "x":
            return chr(int(g[1:], 16))
        return g  # \] \` 等，去掉反斜杠
    return _UNESC.sub(rep, s)


def _str_token_text(t, idx, st, rev):
    """把一个字符串单元(type t, 索引 idx)渲染成文本 token。"""
    raw = st.get_bytes(idx)
    canonical = rev.get(raw) == idx
    # 能否 big5 无损往返
    decodable = False
    text = None
    try:
        text = raw.decode(ENCODING)
        decodable = (text.encode(ENCODING) == raw)
    except Exception:
        decodable = False
    if decodable and canonical:
        if t == 5:
            return "[" + _esc(text, "]") + "]"
        if t == 7:
            return "`" + _esc(text, "`") + "`"
        # type 6/8
        return "{{s%d %d}}" % (t, idx)  # 罕见，直接按索引(也是规范的)
    if decodable and not canonical:
        return "{{idx%d %d}}" % (t, idx)
    # 无法 big5 往返 -> 存原始字节
    return "{{raw%d %s}}" % (t, raw.hex())


# ---------------- 单元 <-> 文本 ----------------

def units_to_text(header2, units, st) -> str:
    rev = st.reverse()
    lines = []
    cur = []
    i = 0
    n = len(units)
    while i < n:
        t, v = units[i]
        if t in STRING_TYPES:
            tok = _str_token_text(t, v, st, rev)
            if t == 5:  # 标签另起一行
                if cur:
                    lines.append("\t".join(cur))
                cur = [tok]
            else:
                cur.append(tok)
        elif t == 2:
            cur.append(str(struct.unpack("<i", struct.pack("<I", v))[0]))
        elif t == 3:
            cur.append("{{i3 %d}}" % struct.unpack("<i", struct.pack("<I", v))[0])
        elif t == 4:
            f = struct.unpack("<f", struct.pack("<I", v))[0]
            cur.append(_float_text(f, v))
        elif t == 9:
            v10 = units[i + 1][1] if i + 1 < n and units[i + 1][0] == 10 else 0
            cur.append("{{n %d %d}}" % (v, v10))
            i += 1
        elif t == 10:
            cur.append("{{t10 %d}}" % v)  # 理论上已被 9 消费，兜底
        i += 1
    if cur:
        lines.append("\t".join(cur))
    # 头部若非标准则记录(恒为 b0d0，一般不触发)
    prefix = "" if header2 == HEADER else "#header %s\n" % header2.hex()
    return prefix + "\n".join(lines) + "\n"


def _float_text(f, v) -> str:
    """保证 float 文本能精确往返到同样的 4 字节。"""
    if math.isfinite(f):
        s = repr(f)
        if struct.pack("<f", float(s)) == struct.pack("<I", v):
            if "." not in s and "e" not in s and "E" not in s:
                s += ".0"
            return s
    return "{{f32 %08x}}" % v  # inf/nan 或无法往返时按原始位存


# 文本 token 解析
_TOKEN_RE = re.compile(
    r"""\{\{(?P<exp>[^}]*)\}\}        # {{...}} 显式
      | \[(?P<tag>(?:\\.|[^\]\\])*)\] # [tag]
      | `(?P<q>(?:\\.|[^`\\])*)`      # `quoted`
      | (?P<num>[^\s\[\]`]+)          # 数字等裸 token
    """,
    re.VERBOSE,
)
_INT_RE = re.compile(r"^-?\d+$")
_FLOAT_RE = re.compile(r"^-?(\d+\.\d*|\.\d+|\d+)([eE][+-]?\d+)?$")


def text_to_units(text: str, st, append: bool = False) -> tuple:
    header2 = HEADER
    body = text
    if body.startswith("#header "):
        line, _, body = body.partition("\n")
        header2 = bytes.fromhex(line[len("#header "):].strip())
    units = []
    for m in _TOKEN_RE.finditer(body):
        if m.group("exp") is not None:
            units.extend(_parse_explicit(m.group("exp"), st, append))
        elif m.group("tag") is not None:
            idx = st.intern_bytes(_unesc(m.group("tag")).encode(ENCODING), append)
            units.append((5, idx))
        elif m.group("q") is not None:
            idx = st.intern_bytes(_unesc(m.group("q")).encode(ENCODING), append)
            units.append((7, idx))
        else:
            units.append(_parse_number(m.group("num")))
    return header2, units


def _parse_number(tok: str):
    if _INT_RE.match(tok):
        return (2, struct.unpack("<I", struct.pack("<i", int(tok)))[0])
    if _FLOAT_RE.match(tok):
        return (4, struct.unpack("<I", struct.pack("<f", float(tok)))[0])
    raise ValueError(f"无法解析的裸 token: {tok!r}")


def _parse_explicit(body: str, st, append: bool):
    parts = body.split()
    kind = parts[0]
    if kind == "i3":
        return [(3, struct.unpack("<I", struct.pack("<i", int(parts[1])))[0])]
    if kind == "f32":
        return [(4, int(parts[1], 16))]
    if kind == "n":
        return [(9, int(parts[1])), (10, int(parts[2]))]
    if kind == "t10":
        return [(10, int(parts[1]))]
    if kind.startswith("s"):       # s6 / s8 : 按索引
        t = int(kind[1:]); return [(t, int(parts[1]))]
    if kind.startswith("idx"):     # idx5 / idx7 : 强制索引
        t = int(kind[3:]); return [(t, int(parts[1]))]
    if kind.startswith("raw"):     # raw5/raw7/... : 原始字节
        t = int(kind[3:]); raw = bytes.fromhex(parts[1])
        return [(t, st.intern_bytes(raw, append))]
    raise ValueError(f"未知显式 token: {body!r}")


# ---------------- 顶层便捷 ----------------

def to_text(content: bytes, st) -> str:
    parsed = parse_units(content)
    if parsed is None:
        return None
    text = units_to_text(parsed[0], parsed[1], st)
    pad = (len(content) - 2) % 5            # 末尾补齐零字节数(0~3)
    if pad:
        text = "#pad %d\n" % pad + text
    return text


def to_binary(text: str, st, append: bool = False) -> bytes:
    pad = 0
    if text.startswith("#pad "):
        line, _, text = text.partition("\n")
        pad = int(line[len("#pad "):])
    header2, units = text_to_units(text, st, append)
    return build_units(header2, units) + b"\x00" * pad
