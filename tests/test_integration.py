"""端到端：直接对真实 Script.pvf 抽样校验(缺文件时自动跳过)。

由 verify_disk.py 的"整盘字节级往返"思路改写为抽样版，几秒内完成，不依赖 600k
文件的 data/。完整整盘验证仍可手工执行 unpack + pack 后逐字节比对。
"""
import os

import pytest

from pvf import ani as A
from pvf import container as P
from pvf import script as S

pytestmark = pytest.mark.integration

PVF = "Script.pvf"


@pytest.fixture(scope="module")
def parsed():
    if not os.path.isfile(PVF):
        pytest.skip(f"缺少真实 {PVF}，跳过集成测试")
    with open(PVF, "rb") as f:
        raw = f.read()
    h = P.parse_header(raw)
    tree = P.decrypt(raw[h["header_end"]:h["data_start"]], h["dir_crc"])
    entries = P.parse_tree(tree, h["num_files"])
    return raw, h, entries


def _plain(raw, ds, e):
    enc = raw[ds + e.offset: ds + e.offset + e.padded_length]
    return P.decrypt(enc, e.crc)[:e.length]


def test_header_and_tree(parsed):
    _raw, h, entries = parsed
    assert h["num_files"] > 0
    assert len(entries) == h["num_files"]


def test_sample_files_crc_and_reencrypt(parsed):
    raw, h, entries = parsed
    ds = h["data_start"]
    checked = 0
    for e in entries:
        if e.padded_length == 0:
            continue
        enc = raw[ds + e.offset: ds + e.offset + e.padded_length]
        plain = P.decrypt(enc, e.crc)
        assert P.file_crc(plain, e.fn) == e.crc      # 文件 CRC 自洽
        assert P.encrypt(plain, e.crc) == enc        # 重加密字节一致
        checked += 1
        if checked >= 200:
            break
    assert checked > 0


def test_sample_tagged_and_ani_text_roundtrip(parsed):
    raw, h, entries = parsed
    ds = h["data_start"]
    st_entry = next((e for e in entries if e.path == b"stringtable.bin"), None)
    assert st_entry is not None, "PVF 中应含 stringtable.bin"
    st_plain = _plain(raw, ds, st_entry)
    st = S.StringTable(st_plain)
    st.reverse()

    tagged_ok = ani_ok = 0
    for e in entries:
        if e.padded_length == 0 or e.path in (b"stringtable.bin", b"n_string.lst"):
            continue
        plain = _plain(raw, ds, e)
        if tagged_ok < 50 and S.is_tagged(plain):
            back = S.to_binary(S.to_text(plain, st), S.StringTable(st_plain), append=True)
            assert back == plain, e.path
            tagged_ok += 1
        elif ani_ok < 50 and A.is_ani(plain):
            assert A.to_binary(A.to_text(plain)) == plain, e.path
            ani_ok += 1
        if tagged_ok >= 50 and ani_ok >= 50:
            break
    assert tagged_ok > 0, "未抽到标签脚本"
