"""用真实 .ani 样本驱动 .ani 解析的红绿迭代。

每个 fixture 都断言两条不变量：
  1. is_ani(content)             —— 解析后再序列化与原字节一致
  2. to_binary(to_text(content)) —— 文本往返也与原字节一致
凡放进 tests/fixtures/ani/ 的样本都应满足。攻克新结构变体时，先把失败样本拷进来
(红)，再改 pvf/ani.py 让它绿。
"""
import pathlib

import pytest

from pvf import ani as A

FIXturES_DIR = pathlib.Path(__file__).parent / "fixtures" / "ani"
SAMPLES = sorted(FIXturES_DIR.glob("*.ani"))


@pytest.mark.parametrize("path", SAMPLES, ids=[p.name for p in SAMPLES])
def test_fixture_roundtrips(path):
    content = path.read_bytes()
    assert A.is_ani(content), f"{path.name}: 解析→序列化未字节一致"
    assert A.to_binary(A.to_text(content)) == content, f"{path.name}: 文本往返未字节一致"
