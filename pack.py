"""便捷打包：把 data/ 打包成 PVF，输出到 output/ 下。

用法:
    python pack.py [输出文件名]      # 默认 Script.pvf

行为:
    - 读取 data/ 与 data.manifest.json，打包成符合标准、游戏可加载的 PVF；
    - 输出到 output/<输出文件名>(默认 output/Script.pvf)，自动创建 output/。
"""
import os
import sys

from pvf.cli.pack import manifest_path_for, pack

DATA = "data"
OUT_DIR = "output"


def main():
    if not os.path.isdir(DATA):
        print(f"找不到目录: {DATA}（请先运行 unpack.py）")
        sys.exit(1)
    manifest = manifest_path_for(DATA)
    if not os.path.isfile(manifest):
        print(f"找不到 manifest: {manifest}（请先运行 unpack.py）")
        sys.exit(1)

    name = sys.argv[1] if len(sys.argv) > 1 else "Script.pvf"
    os.makedirs(OUT_DIR, exist_ok=True)
    out_pvf = os.path.join(OUT_DIR, name)
    pack(DATA, out_pvf, manifest)


if __name__ == "__main__":
    main()
