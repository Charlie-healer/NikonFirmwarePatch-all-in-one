# 自定义快门声 / Custom Shutter Sound

简体中文 · [English](#english)

## 功能

**自定义快门声**是七个功能组之一，组名 `custom-shutter-sound`。它和视频录制、Log 色彩、照片工具、RAW 预拍、记录视频方向、SP 单点 AF 拍摄对象侦测一起组成唯一的产品，`patch.py` 一条命令全部安装。保留原厂 A–E 快门声音。在设定菜单 → 照相机声音 → 快门音类型中出现 **Load WAV from card** 行，选中后外层类型显示 **CUS**，选择保存在卡内 `M2SND0.CFG` / `M2SND1.CFG`。

移植自 [PIPA12344/z8-card-wav](https://github.com/PIPA12344/z8-card-wav)（GPL-3.0-or-later，Z9 祖先 s3lemming/z9-firmware-patch，出处见 `z8shuttersound/NOTICE`、根 `NOTICE.md` 与 `z8shuttersound/source-provenance.json`）。选择器标签 ID 使用 **0xD00–0xD14**，与功能组的字符串表 3137–3250 不相交（`tests/test_shuttersound_ids.py` 守护）；双次读取确认、有限重试与暂存 IO 始终启用。

本版之前，快门声由 `shutter_sound.py` 叠加在五组组合之上，模块 2 比原厂长 48,568 字节。本版把它改成原生功能组：单元链接进固件里一段原厂不用的代码空间，起始地址 0x40981000，模块 2 保持原厂长度 81,807,711 字节，`shutter_sound.py` 已经删除。本版的目标是功能行为不变，菜单结构、确认流程、卡上持久化和 0xD00 标签族都按原样设计。离线等价的证据是 unicorn 里的 27 项集成回归加 13 项暂存回归。实机上的依据是[验证记录](validation.md)的真机核验清单。用户于 2026-12-04 做完这份清单。九项都通过，没有报告异常。

## 构建与核验

```sh
python3 -m venv .venv && source .venv/bin/activate
python -m pip install -r requirements.txt
# 七组全选，含自定义快门声。命令没有选择功能组的参数。
python patch.py "/path/to/Z_8_0311.bin" --version 04.47 --tag p0 --output build/all
```

- 版本 `NN.NN`，标签是一位小写字母加一位数字，默认 `p0`。
- 默认用工具包里评审过的预编译单元，不需要编译器。加上 `--code-source source --compiler clang` 可以让全部单元从源码编译，编译结果必须与评审时固定的单元逐字节相同。快门声单元记录的编译器是 LLVM 19.1.7。
- 输出：`Z_8_<NNNN>.bin`、`manifest.json`、`SHA256SUMS.txt`。构建后自动独立核验：封装回读、原厂输入身份、补丁字节与评审配方一致、声明窗口之外没有改动、身份字段。
- `--keep DIR` 另外写出快门声仿真回归要用的三个文件：`payload.bin` 是去掉 CRC 的模块 2，`symbols.txt` 是单元符号表，`record-layouts.txt` 是单元的记录布局。DIR 必须不存在，而且不能在 `--output` 目录里面。

## 回归测试

`tests/validate_shuttersound.py` 不带参数。它先用 `patch.py --keep` 构建一次，再在 unicorn 里执行单元编译出的 ARM 代码：27 项集成场景加 13 项暂存与 IO 场景。需要 unicorn：

```sh
uv run --with capstone==5.0.7 --with unicorn==2.1.4 python3 -B tests/validate_shuttersound.py
```

缺原厂固件或预编译单元时，脚本输出 SKIP 并返回 0。

## WAV 文件要求

| 项目 | 要求 |
|---|---|
| 编码 | RIFF WAV，未压缩 16-bit little-endian PCM |
| 采样率/声道 | 48 kHz，立体声 |
| 时长 | 大于 0，最长 1.5 秒；PCM 最多 288,000 字节 |
| 容器 | 最多 524,288 字节；解析最多 512 个 chunk |
| 文件名 | 可打印 ASCII，含 `.wav` 扩展名最多 111 字符 |
| 存放 | 存储卡根目录 `CUSTOM_SOUND` 文件夹，最多 20 个文件 |

转换示例：`ffmpeg -i input.wav -ar 48000 -ac 2 -c:a pcm_s16le my_shutter.wav`（超长请先剪辑）。

行为：单拍每张从头播放、可打断；C15 用开头最多 50ms，其他 Cxx 最多 40ms；连拍停止后余段播放一次。每次开机最多缓存 20 种不同内容（每项预留 288,000 字节）。读取差异、复制校验失败或音频 BUSY 时不发布新 PCM、不消耗永久缓存槽。修改同名 WAV 后应重新选择。

## 验证范围

**未发布版（基于上游 v0.5.1）。** 快门声在本版是原生功能组。2026-12-04 的离线验证全部通过：`validate_shuttersound.py` 的 27 项集成回归与 13 项暂存回归，以及 `validate_combinations.py` 里针对快门声的 16 项组合契约负控。z8-qemu 全系统会话以六组全选 04.47.p0 到达拍摄就绪，运行检查全过，由会话方干净关停（2026-12-04）。空闲观测以本环境的自动关机结束。原厂固件在同样条件下也这样关机，细节见[验证记录](validation.md)。菜单交互核验和实机验证由用户在 2026-12-04 完成。两份产物都通过，用户没有报告异常。

**v0.4.1 的历史证据（旧组名，叠加构建）。** 32 种选择全矩阵构建加独立核验通过；ARM 27+13 回归通过；源码与预编译等价（LLVM 19.1.7）；四组功能与自定义快门声的全部功能组合完整实机验证通过。

本工具不写卡、不操作相机；实验固件风险见 `NOTICE.md`。

## English

The **custom shutter sound** is one of the seven feature groups, `custom-shutter-sound`. It forms the one product together with video recording, Log colour, still-photo tools, RAW pre-capture, video orientation and SP single-point AF subject detection, and `patch.py` installs all of them with one command. Stock A–E sounds remain; *Load WAV from card* appears under Setup menu → Camera sounds → Type, a custom selection shows **CUS**, and choices persist in `M2SND0.CFG`/`M2SND1.CFG` on the card.

Ported from [PIPA12344/z8-card-wav](https://github.com/PIPA12344/z8-card-wav) (GPL-3.0-or-later; Z9 ancestor s3lemming/z9-firmware-patch). Picker label IDs occupy **0xD00–0xD14**, disjoint from the feature string IDs 3137–3250 (guarded by `tests/test_shuttersound_ids.py`); confirmation, retry and staged IO are unconditional.

Before this version, `shutter_sound.py` stacked the shutter sound on the five-group combinations, and module 2 was 48,568 bytes longer than stock. This version makes it a native feature group: the unit links into the firmware code cave at 0x40981000, module 2 keeps its stock length of 81,807,711 bytes, and `shutter_sound.py` is deleted. The goal is unchanged behaviour: menu structure, confirmation flow, persistence on the card and the 0xD00 label family are designed to stay as they were. The offline evidence for equivalence is the 27 integration and the 13 staged regressions under unicorn. The on-camera evidence is the on-camera checklist in the [validation record](validation.md). The user ran it on 2026-12-04. All nine items passed, and the user reported no anomaly.

Build with `python patch.py <stock> --version 04.47 --tag p0 --output build/all`. The command takes no option that selects feature groups. The version is `NN.NN`, and the tag is one lowercase letter and one digit, `p0` by default. The build uses the reviewed prebuilt units of the toolkit and needs no compiler. With `--code-source source --compiler clang`, every unit compiles from source and must reproduce its pinned bytes. The pinned compiler of the shutter-sound unit is LLVM 19.1.7. Outputs are `Z_8_<NNNN>.bin`, `manifest.json` and `SHA256SUMS.txt`. Every build is followed by an independent audit: container roundtrip, official input identity, patch bytes equal to the reviewed recipe, no change outside the declared windows, and identity fields. `--keep DIR` also writes the three inputs of the shutter-sound emulation regressions: `payload.bin` (module 2 without its CRC), `symbols.txt` (the symbol table of the unit) and `record-layouts.txt` (the record layouts of the unit). DIR must not exist and must not lie inside the `--output` directory.

`tests/validate_shuttersound.py` takes no option. It builds once with `patch.py --keep`, then runs the ARM code of the compiled unit under unicorn: 27 integration scenarios and 13 staged and IO scenarios. It needs unicorn:

```sh
uv run --with capstone==5.0.7 --with unicorn==2.1.4 python3 -B tests/validate_shuttersound.py
```

Without the stock firmware or the prebuilt units, the script prints SKIP and returns 0.

WAV requirements: RIFF WAV, uncompressed 16-bit LE PCM, 48 kHz stereo, longer than 0 and at most 1.5 s (PCM ≤ 288,000 bytes), container ≤ 524,288 bytes, ≤ 512 chunks, printable-ASCII filename ≤ 111 characters including `.wav`, placed in `CUSTOM_SOUND` at the card root (max 20 files). Playback restarts each frame and can be interrupted; C15 leads with up to 50 ms of audio, other Cxx up to 40 ms, and the remainder plays once after a burst stops. Up to 20 distinct contents are cached per power-on (288,000 bytes reserved each); read differences, copy-verification failures or audio BUSY never publish PCM or consume a permanent cache slot. Re-select after replacing a same-named WAV.

Validation scope: **unreleased version (built on upstream v0.5.1).** The shutter sound is a native feature group in this version. The offline checks of 2026-12-04 all passed: the 27 integration and the 13 staged regressions of `validate_shuttersound.py`, and the 16 shutter-sound contract controls of `validate_combinations.py`. A z8-qemu full-system session took the six-group build 04.47.p0 to shooting-ready, every runtime check passed, and the session owner shut it down cleanly (2026-12-04). The idle observation ended with the auto power-off of this environment. The stock firmware powers down under the same conditions (details in the [validation record](validation.md)). The user completed the menu-level interactive verification and the on-camera verification on 2026-12-04. Both products passed, and the user reported no anomaly ([validation record](validation.md)). **Historical v0.4.1 evidence, on the old group names with the stacked build: the 32-selection offline matrix, the 27+13 ARM regressions and source/prebuilt parity passed, and the four-group-plus-shutter-sound package passed complete on-camera verification.** The tool never writes a card or operates a camera; see `NOTICE.md` for the experimental-firmware risks.
