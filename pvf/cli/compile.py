"""把 data/ 里的文本文件原地编译回二进制，并重建 stringtable.bin。
用法: python -m pvf.cli.compile [data]"""
import os
import sys
import time

from pvf import textmode as T

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass


def main():
    data = sys.argv[1] if len(sys.argv) > 1 else "data"
    if not os.path.isdir(data):
        print(f"找不到目录: {data}")
        sys.exit(1)
    t0 = time.time()
    print(f"编译 {data}/ 中的文本脚本回二进制 ...")

    def prog(n, done):
        print(f"  扫描 {n}，已编译 {done}  ({time.time()-t0:.0f}s)")

    done, appended = T.compile_dir(data, progress=prog)
    print(f"完成：编译 {done} 个，向 stringtable 追加新串 {appended} 个，耗时 {time.time()-t0:.0f}s")
    if appended:
        print("  已重建 stringtable.bin")


if __name__ == "__main__":
    main()
