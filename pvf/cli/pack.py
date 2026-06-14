"""PVF 打包器：把 data/ 目录重新打包成符合标准的 PVF 文件。

用法:
    python -m pvf.cli.pack [data] [Script_new.pvf] [--manifest <path>]

行为:
  - 修改文件: 直接编辑 data/ 里的文件，打包时自动重算长度/crc/偏移。
  - 新增文件: 把新文件放进 data/ 对应目录，打包时自动发现并分配新文件号。
  - 删除文件: 删掉 data/ 里的文件即可，打包时自动剔除。
  - manifest 提供 uuid/版本/原始顺序/空文件crc/尾部签名；未改动时可字节级还原原文件。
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


def manifest_path_for(in_dir: str) -> str:
    return in_dir.rstrip("/\\") + ".manifest.json"


def path_to_fs(in_dir: str, path_str: str) -> str:
    return os.path.join(in_dir, path_str.replace("/", os.sep))


def discover_new_files(in_dir: str, known: set) -> list:
    """遍历 data/，返回不在 manifest 中的新文件路径(latin-1 str)，排序去重。"""
    new = []
    in_dir_abs = os.path.abspath(in_dir)
    for root, _dirs, files in os.walk(in_dir):
        for name in files:
            fs = os.path.join(root, name)
            rel = os.path.relpath(fs, in_dir_abs).replace(os.sep, "/")
            if rel in known:
                continue
            new.append(rel)
    new.sort()
    return new


def make_fn_allocator(used_fns):
    used = set(used_fns)
    nxt = (max(used) + 1) if used else 0

    def alloc():
        nonlocal nxt
        while True:
            if nxt > 0xFFFFFFFF:
                nxt = 0
            cand = nxt
            nxt += 1
            if cand not in used:
                used.add(cand)
                return cand
    return alloc


def pack(in_dir: str, out_pvf: str, manifest_file: str):
    t0 = time.time()
    print(f"读取 manifest {manifest_file} ...")
    with open(manifest_file, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    uuid = manifest["uuid"].encode("latin-1")
    version = manifest["version"]
    tail = base64.b64decode(manifest["tail_b64"])
    empty_crc = manifest["empty_crc"]
    man_entries = manifest["entries"]               # [[fn, path], ...] 原始顺序
    known = {path for _fn, path in man_entries}

    # 1) 现存的已知文件（保留原顺序与文件号），剔除已删除的
    plan = []          # [(fn, path_str)]
    missing = 0
    for fn, path in man_entries:
        if os.path.isfile(path_to_fs(in_dir, path)):
            plan.append((fn, path))
        else:
            missing += 1

    # 2) 发现新文件，分配新文件号后追加
    new_paths = discover_new_files(in_dir, known)
    alloc = make_fn_allocator(fn for fn, _ in plan)
    for path in new_paths:
        try:
            path.encode("latin-1")
        except UnicodeEncodeError:
            print(f"  跳过无法编码为 PVF 路径的新文件(请用 ASCII 路径): {path!r}")
            continue
        plan.append((alloc(), path))

    num_files = len(plan)
    print(f"  已知现存 {num_files - len(new_paths)} 个，新增 {len(new_paths)} 个，"
          f"删除 {missing} 个 -> 共 {num_files} 个")

    # 3) 逐个读取/补齐/加密，连续排布算偏移
    print("加密打包文件数据 ...")
    data = bytearray()
    entries = []
    for i, (fn, path) in enumerate(plan):
        with open(path_to_fs(in_dir, path), "rb") as f:
            content = f.read()
        length = len(content)
        padded = P.pad4(content)
        if length == 0:
            crc = empty_crc.get(path, 0)
        else:
            crc = P.file_crc(padded, fn)
        offset = len(data)
        data += P.encrypt(padded, crc)
        entries.append(P.Entry(fn, path.encode("latin-1"), length, crc, offset))
        if (i + 1) % 50000 == 0:
            print(f"  {i + 1}/{num_files}  ({time.time() - t0:.0f}s)")
    data += tail   # 末尾签名

    # 4) 构建目录树并加密
    print("构建并加密目录树 ...")
    tree = P.pad4(P.build_tree(entries))
    dir_crc = P.tree_crc(tree, num_files)
    tree_enc = P.encrypt(tree, dir_crc)

    # 5) 写出
    header = P.build_header(uuid, version, len(tree_enc), dir_crc, num_files)
    print(f"写出 {out_pvf} ...")
    with open(out_pvf, "wb") as f:
        f.write(header)
        f.write(tree_enc)
        f.write(bytes(data))

    total = len(header) + len(tree_enc) + len(data)
    print(f"完成：{num_files} 个文件，输出 {total} 字节，耗时 {time.time() - t0:.0f}s")


def main():
    in_dir = "data"
    out_pvf = "Script_new.pvf"
    manifest_file = None
    args = sys.argv[1:]
    pos = []
    i = 0
    while i < len(args):
        if args[i] == "--manifest" and i + 1 < len(args):
            manifest_file = args[i + 1]; i += 2
        else:
            pos.append(args[i]); i += 1
    if len(pos) > 0:
        in_dir = pos[0]
    if len(pos) > 1:
        out_pvf = pos[1]
    if manifest_file is None:
        manifest_file = manifest_path_for(in_dir)
    if not os.path.isdir(in_dir):
        print(f"找不到目录: {in_dir}")
        sys.exit(1)
    if not os.path.isfile(manifest_file):
        print(f"找不到 manifest: {manifest_file}")
        sys.exit(1)
    pack(in_dir, out_pvf, manifest_file)


if __name__ == "__main__":
    main()
