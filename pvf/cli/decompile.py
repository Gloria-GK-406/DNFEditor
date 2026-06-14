"""把 data/ 里的标签脚本/动画文件原地反编译成可读文本。
用法: python -m pvf.cli.decompile [data]"""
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
    print(f"载入 stringtable 并反编译 {data}/ 中的标签脚本 ...")

    def prog(n, done):
        print(f"  扫描 {n}，已转 {done}  ({time.time()-t0:.0f}s)")

    done, skip = T.decompile_dir(data, progress=prog)
    print(f"完成：转文本 {done} 个，跳过(非标签/已转/保留二进制) {skip} 个，耗时 {time.time()-t0:.0f}s")


if __name__ == "__main__":
    main()
