# .ani 动画格式

解析器：`pvf/ani.py`（参考 DNF-Porting 的 `references/PvfAnimation.cpp`）

`.ani` 描述一段动画：引用若干 `.img` 精灵资源，再用若干帧串起来。

## 二进制结构

```
u16 framesCount
u16 resourceCount
resourceCount × [ i32 len + ascii(len) ]      # .img 资源路径
u16 globalParamCount
globalParamCount × [ u16 type + payload ]      # LOOP(0)/SHADOW(1)=int8(1)，其余类型=int16(2)
framesCount × Frame
```

Frame（判定框在帧首，与参考实现一致）：

```
u16 boxCount
boxCount × [ u16 type + 6 × i32 ]              # 14=damage / 15=attack 判定框
u16 imgId
u16 imgParam                                   # 仅当 imgId != 0xFFFF 时存在
i32 x
i32 y
u16 propertyCount
propertyCount × [ u16 type + 变长 payload ]
```

**无图像哨兵帧**：`imgId == 0xFFFF`(-1) 表示该帧没有精灵图，此时帧里**不写
`imgParam`**(参考实现因 `assert(imgId < sprites.size())` 而无法处理这种帧，是台服
特有的常见变体)。AST 中以 `imgParam=None` 表示；文本写作 `img 65535`(只一个数)。

## 属性 payload 长度(按 type)

| type | 名称 | payload |
| --- | --- | --- |
| 0 LOOP / 1 SHADOW / 10 INTERPOLATION | | int8 (1) |
| 3 COORD / 13 DAMAGE_TYPE / 24 FLIP | | u16 (2) |
| 8 ROTATE / 9 RGBA / 12 DELAY / 23 SET_FLAG / 26 LOOP_END | | (4) |
| 7 IMAGE_RATE | | 2×float (8) |
| 27 CLIP | | 4×int16 (8) |
| 11 GRAPHIC_EFFECT | | u16 itemType + (itemType=5→3 字节 / 6→4 字节 / 其它→0) |
| 16 PLAY_SOUND | | i32 len + ascii(len) |
| 17 PRELOAD / 25 LOOP_START | | 0(纯标记) |
| 2,4,5,6,14,15,18..22,28 | | 0 |

为保证无损，box / globalparam / 属性 payload 一律按**原始字节**保存与回写。

## 文本格式

`decompile` 输出明文，首行 `#pvf ani`：

```
#pvf ani
frames 2
res `sprite/x.img`
gp 0 01
frame
  img 0 1            # imgId imgParam
  pos 10 -20         # x y
  delay 100
  coord 2
  rate 1.5 2.0
  rgba aabbccdd
  sound `snd.x`
  box 15 1 2 3 4 5 6
frame
  ...
```

属性按可读名渲染(`loop/shadow/coord/rate/rotate/rgba/interp/effect/delay/dmgtype/
sound/preload/setflag/flip/loopstart/loopend/clip`)；未知 type 回退为
`prop <type> <hex>`。路径/声音字节按 latin-1 放进反引号并转义。

## 覆盖范围

`is_ani()` 用"解析→再序列化==原字节"自检。台服 40.4 万个 `.ani` 中，**所有非空文件
(404504 个)均 100% 自检通过、可完整文本往返**；仅 57 个 0~3 字节的空/过短文件无法成为
`.ani`(本就不需文本化，作为二进制照常打包)。回归由 `tests/fixtures/ani/` 真实样本 +
`tests/test_ani_fixtures.py` 守护。**万一遇到自检不通过的文件，一律保持二进制原样打包，
不会损坏。**

> 覆盖率演进(全程 TDD 红绿，每步全量实测)：
> 基础 front-box 布局 84.3% → `imgId==0xFFFF` 无图像哨兵帧 96.7%
> → 全局参数非 LOOP/SHADOW 读 int16 98.0% → SPECTRUM(18) 全局 payload 15 字节 99.7%
> → 容忍 1~3 字节尾部补齐(tailPad) **100%(非空)**。

> 因此对 `.ani` 而言，文本化是"能无损就转，不能就留二进制"。两种文件都能正常打包回
> 可被游戏加载的 PVF。

## 参考

`ani.py` 的 `parse_ani / serialize_ani / is_ani / to_text / to_binary`，测试见
`tests/test_ani.py`；第三方参考实现在 `references/PvfAnimation.{h,cpp}`。
