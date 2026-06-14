"""PVF 格式底层读写。

PVF 文件结构：
  [头部]      不加密，含 uuid / 版本 / 目录树长度 / 目录树CRC / 文件数
  [目录树]    用 dirTreeCrc32 作密钥加密；解密后是 numFiles 条记录，
              每条 = fn(u32) + pathLen(u32) + path + fileLength(u32) + fileCrc32(u32) + relativeOffset(u32)
  [数据区]    每个文件用自己的 fileCrc32 作密钥加密；按目录树顺序、补齐到4字节连续排布

加解密（每 4 字节一个 uint32 块，xorkey = key ^ 0x81A79011）：
  解密: 明文 = ROR(密文 ^ xorkey, 6)
  加密: 密文 = ROL(明文, 6) ^ xorkey

校验和（均为 zlib.crc32(data, seed)）：
  fileCrc32    = crc32(补齐后的文件明文, seed=该文件的 fn)
  dirTreeCrc32 = crc32(解密后的目录树,   seed=numFiles)
"""
import struct
import zlib
import numpy as np

XKEY = 0x81A79011


def crypt(data: bytes, key: int, decrypt: bool) -> bytes:
    """对 4 字节对齐的数据做 PVF 加/解密。"""
    if len(data) % 4 != 0:
        raise ValueError(f"数据长度必须是 4 的倍数，得到 {len(data)}")
    xorkey = np.uint32((key ^ XKEY) & 0xFFFFFFFF)
    arr = np.frombuffer(data, dtype="<u4")
    if decrypt:
        x = arr ^ xorkey
        res = (x >> np.uint32(6)) | (x << np.uint32(26))
    else:
        r = (arr << np.uint32(6)) | (arr >> np.uint32(26))
        res = r ^ xorkey
    return np.ascontiguousarray(res, dtype="<u4").tobytes()


def decrypt(data: bytes, key: int) -> bytes:
    return crypt(data, key, True)


def encrypt(data: bytes, key: int) -> bytes:
    return crypt(data, key, False)


def pad4(b: bytes) -> bytes:
    """末尾补 0 到 4 字节对齐。"""
    r = (-len(b)) % 4
    return b + b"\x00" * r if r else b


def file_crc(padded_content: bytes, fn: int) -> int:
    return zlib.crc32(padded_content, fn) & 0xFFFFFFFF


def tree_crc(tree_bytes: bytes, num_files: int) -> int:
    return zlib.crc32(tree_bytes, num_files) & 0xFFFFFFFF


class Entry:
    """目录树中的一条记录。length 为文件真实(未补齐)长度。"""
    __slots__ = ("fn", "path", "length", "crc", "offset")

    def __init__(self, fn, path, length, crc, offset):
        self.fn = fn          # 文件号（uint32）
        self.path = path      # 原始路径字节（保留大小写）
        self.length = length  # 真实长度（未补齐）
        self.crc = crc        # fileCrc32
        self.offset = offset  # 在数据区内的相对偏移

    @property
    def padded_length(self) -> int:
        return (self.length + 3) & 0xFFFFFFFC


def parse_header(raw: bytes) -> dict:
    off = 0
    (uuid_len,) = struct.unpack_from("<i", raw, off); off += 4
    uuid = raw[off:off + uuid_len]; off += uuid_len
    (version,) = struct.unpack_from("<i", raw, off); off += 4
    (dir_len,) = struct.unpack_from("<I", raw, off); off += 4
    (dir_crc,) = struct.unpack_from("<I", raw, off); off += 4
    (num_files,) = struct.unpack_from("<I", raw, off); off += 4
    return {
        "uuid": uuid, "version": version, "dir_len": dir_len,
        "dir_crc": dir_crc, "num_files": num_files,
        "header_end": off, "data_start": off + dir_len,
    }


def parse_tree(tree: bytes, num_files: int) -> list:
    entries = []
    p = 0
    uf = struct.unpack_from
    for _ in range(num_files):
        fn = uf("<I", tree, p)[0]; p += 4
        plen = uf("<I", tree, p)[0]; p += 4
        path = tree[p:p + plen]; p += plen
        length = uf("<I", tree, p)[0]; p += 4
        crc = uf("<I", tree, p)[0]; p += 4
        offset = uf("<I", tree, p)[0]; p += 4
        entries.append(Entry(fn, path, length, crc, offset))
    # 目录树整体补齐到 4 字节，末尾可能有 0~3 个补齐字节
    trailing = len(tree) - p
    if trailing < 0 or trailing >= 4:
        raise ValueError(f"目录树解析长度异常: 解析 {p} 字节, 实际 {len(tree)} 字节")
    if tree[p:] != b"\x00" * trailing:
        raise ValueError(f"目录树尾部补齐非零: {tree[p:]!r}")
    return entries


def build_tree(entries: list) -> bytes:
    out = bytearray()
    pack = struct.pack
    for e in entries:
        out += pack("<I", e.fn)
        out += pack("<I", len(e.path))
        out += e.path
        out += pack("<I", e.length)
        out += pack("<I", e.crc)
        out += pack("<I", e.offset)
    return bytes(out)


def build_header(uuid: bytes, version: int, dir_len: int, dir_crc: int, num_files: int) -> bytes:
    out = bytearray()
    out += struct.pack("<i", len(uuid))
    out += uuid
    out += struct.pack("<i", version)
    out += struct.pack("<I", dir_len)
    out += struct.pack("<I", dir_crc)
    out += struct.pack("<I", num_files)
    return bytes(out)
