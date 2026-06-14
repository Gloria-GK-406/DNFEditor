"""PVF 解包器：把 PVF 解密还原成 data/ 下的普通文件，并生成 manifest。

用法:
    python -m pvf.cli.unpack [Script.pvf] [data]

输出:
    <data>/...                每个游戏文件按原始路径还原
    <data>.manifest.json      打包所需元数据（uuid/版本/文件号/顺序/空文件crc/尾部签名）

说明:
  - 路径字节用 latin-1 映射成文件名（0-255 双射，无损往返）；
    含 CJK 的极少数文件名看起来会像乱码，但字节完全保真。
  - 解包+原样打包可得到与原文件逐字节一致的 PVF（见 tests/test_integration.py）。
"""
import base64
import json
import os
import sys
import time

from pvf import container as P

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass


def manifest_path_for(out_dir: str) -> str:
    return out_dir.rstrip("/\\") + ".manifest.json"


def unpack(pvf_path: str, out_dir: str):
    t0 = time.time()
    print(f"读取 {pvf_path} ...")
    with open(pvf_path, "rb") as fp:
        raw = fp.read()

    h = P.parse_header(raw)
    data_start = h["data_start"]
    print(f"  uuid={h['uuid'].decode('latin-1')} 版本={h['version']} 文件数={h['num_files']}")
    print("解密目录树 ...")
    tree = P.decrypt(raw[h["header_end"]:data_start], h["dir_crc"])
    entries = P.parse_tree(tree, h["num_files"])

    # 数据区末尾的尾部签名（不属于任何文件）
    last_end = max((e.offset + e.padded_length for e in entries), default=0)
    tail = raw[data_start + last_end:]

    os.makedirs(out_dir, exist_ok=True)
    made_dirs = {out_dir}
    sep = os.sep

    manifest_entries = []     # [[fn, path_str], ...] 按目录树顺序
    empty_crc = {}            # path_str -> crc，仅空文件需保留
    n = len(entries)
    print(f"解包 {n} 个文件到 {out_dir}/ ...")
    for i, e in enumerate(entries):
        path_str = e.path.decode("latin-1")
        fs_path = os.path.join(out_dir, path_str.replace("/", sep))
        d = os.path.dirname(fs_path)
        if d not in made_dirs:
            os.makedirs(d, exist_ok=True)
            made_dirs.add(d)

        plen = e.padded_length
        if plen:
            enc = raw[data_start + e.offset: data_start + e.offset + plen]
            plain = P.decrypt(enc, e.crc)
            content = plain[:e.length]
        else:
            content = b""
            empty_crc[path_str] = e.crc  # 空文件 crc 不可由内容推导，需保留

        with open(fs_path, "wb") as f:
            f.write(content)

        manifest_entries.append([e.fn, path_str])
        if (i + 1) % 50000 == 0:
            print(f"  {i + 1}/{n}  ({time.time() - t0:.0f}s)")

    manifest = {
        "format": "dnf-pvf-manifest/1",
        "uuid": h["uuid"].decode("latin-1"),
        "version": h["version"],
        "tail_b64": base64.b64encode(tail).decode("ascii"),
        "empty_crc": empty_crc,
        "entries": manifest_entries,
    }
    mpath = manifest_path_for(out_dir)
    print(f"写入 manifest {mpath} ...")
    with open(mpath, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False)

    print(f"完成：{n} 个文件，空文件 {len(empty_crc)} 个，尾部 {len(tail)} 字节，"
          f"耗时 {time.time() - t0:.0f}s")


def main():
    pvf_path = sys.argv[1] if len(sys.argv) > 1 else "Script.pvf"
    out_dir = sys.argv[2] if len(sys.argv) > 2 else "data"
    if not os.path.isfile(pvf_path):
        print(f"找不到文件: {pvf_path}")
        sys.exit(1)
    unpack(pvf_path, out_dir)


if __name__ == "__main__":
    main()
