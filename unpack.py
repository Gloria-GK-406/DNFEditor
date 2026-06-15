"""便捷解包：删除现有 data/，再把指定 PVF 解包到 data/。

用法:
    python unpack.py <Script.pvf>

行为:
    - 若已存在 data/ 目录，先整盘删除(连同旧的 data.manifest.json)；
    - 将 <Script.pvf> 解密还原到 data/，并生成 data.manifest.json(打包所需元数据)。
"""
import os
import shutil
import sys

from pvf.cli.unpack import manifest_path_for, unpack

DATA = "data"


def main():
    if len(sys.argv) < 2:
        print("用法: python unpack.py <PVF文件路径>")
        sys.exit(1)
    pvf_path = sys.argv[1]
    if not os.path.isfile(pvf_path):
        print(f"找不到文件: {pvf_path}")
        sys.exit(1)

    if os.path.isdir(DATA):
        print(f"删除现有 {DATA}/ ...")
        shutil.rmtree(DATA)
    manifest = manifest_path_for(DATA)
    if os.path.isfile(manifest):
        os.remove(manifest)

    unpack(pvf_path, DATA)


if __name__ == "__main__":
    main()
