# 标签脚本格式

解析器：`pvf/script.py`

DNF 的绝大多数脚本(`.equ .act .stk .key .ai .aic .atk .als .apd .ptl .chr .god
.skl` 等)都是同一种"标签脚本"二进制。识别方式是**内容**：开头两字节为 `b0 d0`，
其余为整数个 5 字节单元。

## 二进制结构

```
2 字节文件头 (恒为 b0 d0)
N × 单元[ type(1 字节) + value(4 字节小端) ]
(可选) 1~3 个零字节，将文件补齐到 4 字节边界
```

少数文件(部分 `.atk/.act/.ai/.ptl/.equ/.stk`)在单元之后还有 1~3 个补齐到 4 字节边界的
零字节，解析时容忍、并在文本里用 `#pad N` 记录以便字节级还原(与 `.ani` 同款)。

单元类型(`type`)：

| type | 含义 |
| --- | --- |
| 2, 3 | 整数(int32) |
| 4 | 浮点(float32) |
| 5, 6, 8 | stringtable 字符串 |
| 7 | stringtable 字符串(渲染时带引号) |
| 9 | n_string 引用(占两个单元：本单元 + 紧随的 type 10) |
| 10 | 配合 type 9 |

字符串单元的 `value` 是 `stringtable.bin` 里的**索引**，不是内联文本。

## stringtable.bin

全局字符串表，是所有脚本字符串的权威来源。结构：

```
u32 count
(count + 1) × u32 offset      # 偏移相对 count 字段之后
字符串 blob                   # string n = blob[offset[n] : offset[n+1]]
```

字符串字节按 **big5(繁体)** 编码。同一字节串可能出现在多个索引；`reverse()` 取**首次
出现**的索引为"规范索引"。

`StringTable.intern_bytes(raw, append=True)` 用于编辑：已存在则返回原索引，不存在则
**追加到表尾**并返回新索引。这样修改/新增字符串**不会改动已有索引**，不影响其它文件。
`stringtable.bin` 因此始终保持二进制，只在 `compile` 阶段按需重建。

## 文本格式

`decompile` 把单元渲染成贴近 DNF Utility 风格的明文(UTF-8 存盘)，首行标记
`#pvf tagged`：

| 单元 | 文本 |
| --- | --- |
| 整数(type2) | `72` |
| 浮点(type4) | `3.5`(保证能精确往返到同样 4 字节，否则 `{{f32 HEX}}`) |
| 标签(type5) | `[名称]`(每个标签另起一行) |
| 引号串(type7) | `` `文本` `` |

罕见/特殊情况用 `{{...}}` 显式标注以保证无损：

| 标注 | 含义 |
| --- | --- |
| `{{i3 N}}` | type3 整数 |
| `{{s6 IDX}}` `{{s8 IDX}}` | type6/8 字符串(按索引) |
| `{{idxT IDX}}` | 指定类型 T 的字符串，强制用非规范索引 IDX |
| `{{rawT HEX}}` | type T 字符串，big5 无法往返时直接存原始字节 |
| `{{n V9 V10}}` | n_string 引用(保留两个原始值) |
| `{{f32 HEX}}` | inf/nan 或无法往返的浮点，按原始位存 |

转义：标签/引号串内的 `\` `` ` `` `]` `\n` `\r` `\t` 及控制字符按 `\xNN` 转义。

## 编辑约束

- 新增/修改的字符串必须能用 **big5(繁体)** 编码；不可编码的字符无法写回。
- 文本里 type5 标签各自成行——这是反编译的规范布局，编译不依赖具体换行/制表，但
  再反编译会回到该布局(`decompile` 幂等)。

## 参考

`script.py` 的 `StringTable / parse_units / build_units / is_tagged / to_text /
to_binary`，测试见 `tests/test_script.py`。
