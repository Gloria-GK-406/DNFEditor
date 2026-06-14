# PVF 容器格式

解析器：`pvf/container.py`

PVF 是一个加密的文件容器。整体结构：

```
[头部]    不加密
[目录树]  用 dirTreeCrc32 作密钥整体加密
[数据区]  每个文件用自身 fileCrc32 作密钥单独加密，按目录树顺序连续排布
[尾部]    一段签名字节(不属于任何文件)，原样保留
```

## 头部(明文)

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| uuidLen | i32 | uuid 字节数 |
| uuid | bytes[uuidLen] | 包标识 |
| version | i32 | 版本号 |
| dirTreeLength | u32 | 加密后的目录树字节数 |
| dirTreeCrc32 | u32 | 目录树校验和，同时**用作目录树解密密钥** |
| numFiles | u32 | 文件数 |

数据区紧跟在 `头部 + dirTreeLength` 之后。

## 目录树(解密后)

`numFiles` 条记录，每条：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| fn | u32 | 文件号(也用作该文件的加密密钥种子) |
| pathLen | u32 | 路径字节数 |
| path | bytes[pathLen] | 原始路径(保留大小写；含 CJK 时为 big5 字节) |
| fileLength | u32 | 文件真实长度(未补齐) |
| fileCrc32 | u32 | 文件校验和，**用作该文件的解密密钥** |
| relativeOffset | u32 | 在数据区内的相对偏移 |

整棵目录树会补齐到 4 字节，尾部可能有 0~3 个 `\x00`。

## 加解密

按每 4 字节一个小端 `uint32` 块处理，`xorkey = key ^ 0x81A79011`：

```
解密: 明文 = ROR(密文 ^ xorkey, 6)
加密: 密文 = ROL(明文, 6) ^ xorkey
```

`container.crypt()` 用 numpy 向量化整段处理。要求数据长度为 4 的倍数(故文件需先补齐)。

## 校验和

均为 `zlib.crc32(data, seed)`：

- `fileCrc32 = crc32(补齐后的文件明文, seed=该文件的 fn)`
- `dirTreeCrc32 = crc32(补齐后的目录树, seed=numFiles)`

**空文件特例**：`fileLength == 0` 的文件，其 `fileCrc32` 在原包中**有的存 0、有的存
`crc32(b"", fn)`**，不可统一推导。`unpack` 把这些值记进 `manifest.empty_crc`，`pack`
时原样回填，保证字节级还原。

## manifest

`unpack` 在 `data/` 旁生成 `<data>.manifest.json`，供 `pack` 还原元数据：

| 键 | 说明 |
| --- | --- |
| `uuid` / `version` | 头部字段(uuid 以 latin-1 存为字符串) |
| `tail_b64` | 数据区尾部签名(base64) |
| `empty_crc` | `{路径: crc}`，仅空文件需要 |
| `entries` | `[[fn, path], ...]`，保留原始顺序与文件号 |

`pack` 行为：
- **改文件**：直接编辑 `data/` 里的文件，打包时自动重算 长度/crc/偏移。
- **加文件**：放进 `data/` 对应目录，自动发现并从 `max(fn)+1` 分配新文件号(路径须
  可 latin-1 编码)。
- **删文件**：删掉即可，打包时自动剔除。

## 参考

`container.py` 的 `crypt / decrypt / encrypt / pad4 / file_crc / tree_crc /
Entry / parse_header / parse_tree / build_tree / build_header`，测试见
`tests/test_container.py`。
