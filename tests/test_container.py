"""pvf.container：加解密 / 校验和 / 头部 / 目录树 / 整盘往返。"""
import struct

import pytest

from pvf import container as P


def test_crypt_roundtrip():
    data = bytes(range(256)) * 4  # 1024 字节，4 对齐
    for key in (0, 1, 0x1234, 0xDEADBEEF, 0xFFFFFFFF):
        enc = P.encrypt(data, key)
        assert enc != data
        assert P.decrypt(enc, key) == data


def test_crypt_requires_alignment():
    with pytest.raises(ValueError):
        P.encrypt(b"abc", 0)
    with pytest.raises(ValueError):
        P.decrypt(b"abcde", 0)


def test_pad4():
    assert P.pad4(b"") == b""
    assert P.pad4(b"a") == b"a\x00\x00\x00"
    assert P.pad4(b"abcd") == b"abcd"
    assert P.pad4(b"abcde") == b"abcde\x00\x00\x00"


def test_file_crc_seed_matters():
    a = P.file_crc(b"hello\x00\x00\x00", 5)
    assert a == P.file_crc(b"hello\x00\x00\x00", 5)
    assert a != P.file_crc(b"hello\x00\x00\x00", 6)


def test_header_roundtrip():
    raw = P.build_header(b"uuid-xyz", 7, 100, 0xABCDEF, 42)
    h = P.parse_header(raw)
    assert h["uuid"] == b"uuid-xyz"
    assert h["version"] == 7
    assert h["dir_len"] == 100
    assert h["dir_crc"] == 0xABCDEF
    assert h["num_files"] == 42
    assert h["header_end"] == len(raw)
    assert h["data_start"] == len(raw) + 100


def test_tree_roundtrip_with_non_ascii_path():
    entries = [
        P.Entry(0, b"a/b.equ", 10, 0x111, 0),
        P.Entry(1, b"\xa6\x72/c.ani", 4, 0x222, 16),  # 含非 ASCII 字节(big5 路径)
    ]
    tree = P.pad4(P.build_tree(entries))
    got = P.parse_tree(tree, len(entries))
    assert [(e.fn, e.path, e.length, e.crc, e.offset) for e in got] == [
        (0, b"a/b.equ", 10, 0x111, 0),
        (1, b"\xa6\x72/c.ani", 4, 0x222, 16),
    ]


def test_tree_rejects_nonzero_padding():
    entries = [P.Entry(0, b"x", 0, 0, 0)]
    tree = P.build_tree(entries) + b"\x01"  # 非零补齐
    with pytest.raises(ValueError):
        P.parse_tree(tree, 1)


def test_full_container_roundtrip():
    """按 pack 的布局造一个迷你 PVF，再用 parse 全链路还原。"""
    files = [
        (0, b"a/x.equ", b"\xb0\xd0hello-data!!"),
        (1, b"b/y.bin", b""),                 # 含一个空文件
        (2, b"c/z.dat", b"four"),
    ]
    data = bytearray()
    entries = []
    for fn, path, content in files:
        padded = P.pad4(content)
        crc = P.file_crc(padded, fn) if content else 0
        offset = len(data)
        data += P.encrypt(padded, crc)
        entries.append(P.Entry(fn, path, len(content), crc, offset))
    tail = b"\x00signature"
    data += tail

    tree = P.pad4(P.build_tree(entries))
    dir_crc = P.tree_crc(tree, len(entries))
    tree_enc = P.encrypt(tree, dir_crc)
    header = P.build_header(b"u", 1, len(tree_enc), dir_crc, len(entries))
    pvf = header + tree_enc + bytes(data)

    h = P.parse_header(pvf)
    assert h["num_files"] == len(files)
    dec_tree = P.decrypt(pvf[h["header_end"]:h["data_start"]], h["dir_crc"])
    got = P.parse_tree(dec_tree, h["num_files"])
    ds = h["data_start"]
    for e, (fn, path, content) in zip(got, files):
        assert (e.fn, e.path, e.length) == (fn, path, len(content))
        if e.padded_length:
            enc = pvf[ds + e.offset: ds + e.offset + e.padded_length]
            assert P.decrypt(enc, e.crc)[:e.length] == content

    last_end = max(e.offset + e.padded_length for e in got)
    assert pvf[ds + last_end:] == tail
