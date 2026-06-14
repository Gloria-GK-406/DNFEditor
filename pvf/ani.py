"""DNF .ani 动画格式编解码：二进制 <-> AST <-> 文本（字节级无损往返）。

二进制结构(参考 DNF-Porting/PvfAnimation.cpp)：
  u16 framesCount
  u16 resourceCount
  resourceCount × [i32 len + ascii(len)]        # .img 资源路径
  u16 globalParamCount
  globalParamCount × [u16 type + payload]        # LOOP(0)/SHADOW(1)=int8，其余=int16
  framesCount × Frame
  (可选) 1~3 个零字节，将文件补齐到 4 字节边界(AST 记为 tailPad)
Frame:
  u16 boxCount
  boxCount × [u16 type(14=damage/15=attack) + 6×i32]
  u16 imgId                                       # 0xFFFF=无图像哨兵帧
  u16 imgParam                                    # 仅 imgId!=0xFFFF 时存在
  i32 x
  i32 y
  u16 propertyCount
  propertyCount × [u16 type + 按类型变长 payload]

属性 payload 长度(按 type)：
  0 LOOP/1 SHADOW/10 INTERPOLATION = int8(1)
  3 COORD/13 DAMAGE_TYPE/24 FLIP = u16(2)
  8 ROTATE/9 RGBA/12 DELAY/23 SET_FLAG/26 LOOP_END = (4)
  7 IMAGE_RATE = 2×float(8)   27 CLIP = 4×int16(8)
  11 GRAPHIC_EFFECT = u16 itemType + (5→3字节 / 6→4字节 / 其它→0)
  16 PLAY_SOUND = i32 len + ascii(len)
  17 PRELOAD/25 LOOP_START = 0(纯标记)
  其它(2,4,5,6,14,15,18..22,28...) = 0
为保证无损，property/box/globalparam 的 payload 按原始字节保存与回写。
"""
import struct

# 固定 payload 长度
_FIXED = {0: 1, 1: 1, 10: 1, 3: 2, 13: 2, 24: 2,
          8: 4, 9: 4, 12: 4, 23: 4, 26: 4, 7: 8, 27: 8, 17: 0, 25: 0}
_ZERO = {2, 4, 5, 6, 14, 15, 18, 19, 20, 21, 22, 28}

# 全局参数 payload 字节数。参考实现只定义了 LOOP/SHADOW(int8)；其余为台服实测：
# SPECTRUM(18)=15 字节，其它类型(如 COORD/OPERATION)默认 int16(2)。
_GP_SIZE = {0: 1, 1: 1, 18: 15}
_GP_DEFAULT = 2


class _R:
    __slots__ = ("b", "p")

    def __init__(self, b):
        self.b = b
        self.p = 0

    def u16(self):
        v = struct.unpack_from("<H", self.b, self.p)[0]; self.p += 2; return v

    def i32(self):
        v = struct.unpack_from("<i", self.b, self.p)[0]; self.p += 4; return v

    def raw(self, n):
        v = self.b[self.p:self.p + n]; self.p += n; return v


def _read_prop_payload(r: _R, t: int) -> bytes:
    start = r.p
    if t == 11:                       # GRAPHIC_EFFECT
        it = r.u16()
        if it == 5:
            r.raw(3)
        elif it == 6:
            r.raw(4)
    elif t == 16:                     # PLAY_SOUND
        ln = r.i32(); r.raw(ln)
    elif t in _FIXED:
        r.raw(_FIXED[t])
    elif t in _ZERO:
        pass
    else:
        pass                          # 未知 type 视为 0 载荷(与参考实现一致)
    return r.b[start:r.p]


def parse_ani(content: bytes):
    """解析为 AST；非法/解析不尽则返回 None。

    帧结构(与参考实现一致)：boxCount u16 + boxes[type u16 + 6×i32]
    + imgId u16 + imgParam u16 + x i32 + y i32 + propCount u16 + props。
    特例：imgId==0xFFFF 是"无图像"哨兵帧，此时**不带 imgParam 字段**(AST 中记为 None)。
    """
    try:
        r = _R(content)
        frames_count = r.u16()
        res_count = r.u16()
        resources = [r.raw(r.i32()) for _ in range(res_count)]
        gp = []
        for _ in range(r.u16()):
            t = r.u16()
            gp.append((t, r.raw(_GP_SIZE.get(t, _GP_DEFAULT))))
        frames = []
        for _ in range(frames_count):
            boxes = []
            for _ in range(r.u16()):
                bt = r.u16()
                boxes.append((bt, r.raw(24)))
            img_id = r.u16()
            # imgId==0xFFFF 是"无图像"哨兵帧，不带 imgParam 字段
            img_param = None if img_id == 0xFFFF else r.u16()
            x = r.i32()
            y = r.i32()
            props = []
            for _ in range(r.u16()):
                t = r.u16()
                props.append((t, _read_prop_payload(r, t)))
            frames.append({"boxes": boxes, "imgId": img_id, "imgParam": img_param,
                           "x": x, "y": y, "props": props})
        rest = content[r.p:]
        if rest and (len(rest) > 3 or any(rest)):
            return None              # 仅容忍 1~3 个补齐到 4 字节边界的零字节
        ast = {"framesCount": frames_count, "resources": resources,
               "gparams": gp, "frames": frames}
        if rest:
            ast["tailPad"] = len(rest)
        return ast
    except (struct.error, IndexError):
        return None


def serialize_ani(ast) -> bytes:
    out = bytearray()
    out += struct.pack("<H", ast["framesCount"])
    out += struct.pack("<H", len(ast["resources"]))
    for res in ast["resources"]:
        out += struct.pack("<i", len(res)); out += res
    out += struct.pack("<H", len(ast["gparams"]))
    for t, pl in ast["gparams"]:
        out += struct.pack("<H", t); out += pl
    for fr in ast["frames"]:
        out += struct.pack("<H", len(fr["boxes"]))
        for bt, bb in fr["boxes"]:
            out += struct.pack("<H", bt); out += bb
        out += struct.pack("<H", fr["imgId"])
        if fr["imgId"] != 0xFFFF:
            out += struct.pack("<H", fr["imgParam"])
        out += struct.pack("<i", fr["x"])
        out += struct.pack("<i", fr["y"])
        out += struct.pack("<H", len(fr["props"]))
        for t, pl in fr["props"]:
            out += struct.pack("<H", t); out += pl
    out += b"\x00" * ast.get("tailPad", 0)
    return bytes(out)


def is_ani(content: bytes) -> bool:
    """仅当能解析且序列化回去字节一致时才认定为 .ani。"""
    if len(content) < 4:
        return False
    ast = parse_ani(content)
    return ast is not None and serialize_ani(ast) == content


# ---------------- AST <-> 可读文本 ----------------
# 属性类型名(用于可读输出)
_PROP_NAME = {0: "loop", 1: "shadow", 3: "coord", 7: "rate", 8: "rotate",
              9: "rgba", 10: "interp", 11: "effect", 12: "delay", 13: "dmgtype",
              16: "sound", 17: "preload", 23: "setflag", 24: "flip",
              25: "loopstart", 26: "loopend", 27: "clip"}
_NAME_PROP = {v: k for k, v in _PROP_NAME.items()}


def _q(b: bytes) -> str:
    """字节(路径/声音, latin-1)渲染成带反引号、转义的字符串。"""
    s = b.decode("latin-1")
    s = s.replace("\\", "\\\\").replace("`", "\\`").replace("\n", "\\n")
    return "`" + s + "`"


def _unq(s: str) -> bytes:
    s = s[1:-1]  # 去反引号
    out = []
    i = 0
    while i < len(s):
        if s[i] == "\\" and i + 1 < len(s):
            c = s[i+1]
            out.append({"\\": "\\", "`": "`", "n": "\n"}.get(c, c)); i += 2
        else:
            out.append(s[i]); i += 1
    return "".join(out).encode("latin-1")


def _floats(payload: bytes):
    return struct.unpack("<ff", payload)


def _render_prop(t: int, pl: bytes) -> str:
    name = _PROP_NAME.get(t)
    if t in (0, 1, 10):                      # int8
        return f"{name} {pl[0]}"
    if t in (3, 13, 24):                     # u16
        return f"{name} {struct.unpack('<H', pl)[0]}"
    if t in (8, 12, 23, 26):                 # i32
        return f"{name} {struct.unpack('<i', pl)[0]}"
    if t == 9:                               # rgba u32 -> hex
        return f"rgba {struct.unpack('<I', pl)[0]:08x}"
    if t == 7:                               # 2 floats
        fx, fy = _floats(pl)
        return f"rate {fx!r} {fy!r}"
    if t == 27:                              # 4 int16
        a, b, c, d = struct.unpack("<4h", pl)
        return f"clip {a} {b} {c} {d}"
    if t == 16:                              # i32 len + ascii
        return f"sound {_q(pl[4:])}"
    if t == 11:                              # itemType u16 + extra
        it = struct.unpack('<H', pl[:2])[0]
        extra = pl[2:].hex()
        return f"effect {it} {extra}" if extra else f"effect {it}"
    if t in (17, 25):                        # 纯标记
        return name
    # 未知/零载荷
    return f"prop {t} {pl.hex()}"


def _parse_prop(parts):
    kw = parts[0]
    if kw == "prop":
        t = int(parts[1]); pl = bytes.fromhex(parts[2]) if len(parts) > 2 else b""
        return t, pl
    t = _NAME_PROP[kw]
    if t in (0, 1, 10):
        return t, bytes([int(parts[1])])
    if t in (3, 13, 24):
        return t, struct.pack("<H", int(parts[1]))
    if t in (8, 12, 23, 26):
        return t, struct.pack("<i", int(parts[1]))
    if t == 9:
        return t, struct.pack("<I", int(parts[1], 16))
    if t == 7:
        return t, struct.pack("<ff", float(parts[1]), float(parts[2]))
    if t == 27:
        return t, struct.pack("<4h", *(int(x) for x in parts[1:5]))
    if t == 16:
        raw = _unq(" ".join(parts[1:]))
        return t, struct.pack("<i", len(raw)) + raw
    if t == 11:
        it = int(parts[1]); extra = bytes.fromhex(parts[2]) if len(parts) > 2 else b""
        return t, struct.pack("<H", it) + extra
    if t in (17, 25):
        return t, b""
    raise ValueError(kw)


def ani_to_text(ast) -> str:
    L = ["#pvf ani", f"frames {ast['framesCount']}"]
    for res in ast["resources"]:
        L.append("res " + _q(res))
    for t, pl in ast["gparams"]:
        L.append(f"gp {t} {pl.hex()}")
    for fr in ast["frames"]:
        L.append("frame")
        if fr["imgParam"] is None:                 # 无图像哨兵帧
            L.append(f"  img {fr['imgId']}")
        else:
            L.append(f"  img {fr['imgId']} {fr['imgParam']}")
        L.append(f"  pos {fr['x']} {fr['y']}")
        for t, pl in fr["props"]:
            L.append("  " + _render_prop(t, pl))
        for bt, bb in fr["boxes"]:
            vals = " ".join(str(v) for v in struct.unpack("<6i", bb))
            L.append(f"  box {bt} {vals}")
    if ast.get("tailPad"):                          # 末尾补齐到 4 字节的零字节数
        L.append(f"pad {ast['tailPad']}")
    return "\n".join(L) + "\n"


def text_to_ani(text: str):
    resources, gparams, frames = [], [], []
    cur = None
    tail_pad = 0
    for raw_line in text.split("\n"):
        line = raw_line.strip()
        if not line or line == "#pvf ani" or line.startswith("frames "):
            continue
        parts = line.split()
        kw = parts[0]
        if kw == "res":
            resources.append(_unq(line[4:].strip()))
        elif kw == "gp":
            gparams.append((int(parts[1]), bytes.fromhex(parts[2]) if len(parts) > 2 else b""))
        elif kw == "frame":
            cur = {"imgId": 0, "imgParam": 0, "x": 0, "y": 0, "props": [], "boxes": []}
            frames.append(cur)
        elif kw == "img":
            cur["imgId"] = int(parts[1])
            cur["imgParam"] = int(parts[2]) if len(parts) > 2 else None
        elif kw == "pos":
            cur["x"] = int(parts[1]); cur["y"] = int(parts[2])
        elif kw == "box":
            cur["boxes"].append((int(parts[1]), struct.pack("<6i", *(int(v) for v in parts[2:8]))))
        elif kw == "pad":
            tail_pad = int(parts[1])
        else:
            cur["props"].append(_parse_prop(parts))
    ast = {"framesCount": len(frames), "resources": resources,
           "gparams": gparams, "frames": frames}
    if tail_pad:
        ast["tailPad"] = tail_pad
    return ast


def to_text(content: bytes):
    ast = parse_ani(content)
    if ast is None or serialize_ani(ast) != content:
        return None
    return ani_to_text(ast)


def to_binary(text: str) -> bytes:
    return serialize_ani(text_to_ani(text))
