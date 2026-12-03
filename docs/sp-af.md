# SP 单点 AF 拍摄对象侦测 / SP Single-point AF Subject Detection

简体中文 · [English](#english)

## 功能

一条命令把官方 Z_8_0311.bin 构建成**全功能固件**：五个功能组全选（视频录制、Log 色彩、照片工具、RAW 预拍、记录视频方向）、**SP 单点 AF 拍摄对象侦测**、**自定义快门声**三层齐备。产物形态唯一：不提供功能子集组合，也不提供不含快门声的变体。既有 `patch.py` 与 `shutter_sound.py` 保持原样，它们各自的产物与 `sp_af.py` 的产物互不消费。

SP 层带来：照片拍摄菜单 A（photo A）a16 行之后新增一组复选框菜单，逐项控制各拍摄对象类型的侦测掩码；单点 AF 时出现拍摄对象检测框，与原厂 AF 框共存；勾选立即生效并持久保存，干净关机重启后保持。持久化走 SP 原有的设置事务记录（group 0x12），与五组功能自己的 DS 记录族（0xA03D5Cxxx）互不重叠。

数据来自 [South-Bridge/z8-single-point-subject-detection](https://github.com/South-Bridge/z8-single-point-subject-detection) 的 **v36-lite** 标签（GPL-3.0-only），vendor 快照方式引入 `vendor/SP-z8-spd-v36lite/`，`vendor/SP-z8-spd-v36lite.lock.json` 以实算 sha256 锁定快照全部文件。快照内两个二进制（`data/core_lite.bin`、`data/arena_v35.bin`）按本仓库 `*.bin` 惯例不进 git，用 `python3 tools/prepare_sp_af_vendor.py` 从上游钉定标签逐文件下载、校验哈希后落盘（`--verify` 离线核对，不联网）。派生字节与来源说明见 `vendor/SP-z8-spd-v36lite/NOTICE`。

实现路线是叠加层，设计文档为 `docs/superpowers/specs/2026-12-03-sp-af-overlay-design.md`：先建五组全选基底，再把 SP 快照叠上去；两边写入集求交仅两处重叠，由丢弃清单、Q3 钩子重定点与快门声链式补丁解决；`z8shuttersound` 一行不改。

## 构建与核验

```sh
python3 tools/prepare_sp_af_vendor.py   # 一次性：拉齐两个不进 git 的 vendor 二进制
python sp_af.py "/path/to/Z_8_0311.bin" --version 04.47 --tag a1 --output build/spaf
```

- 版本 `NN.NN` 与标签（一位小写字母加一位数字，默认 p0）由用户自选，示例 04.47 / a1；基底与最终固件共享同一身份。
- 依赖：`capstone` 为构建必需（`features` 与 `shutter_sound` 模块载入即导入）；`unicorn` 仅为部分核验所需。本机没有环境时可用 uv 直接运行：`uv run --with capstone==5.0.7 --with unicorn==2.1.4 python sp_af.py …`（同参数）。
- `--code-source` 只作用于快门声单元：默认 `prebuilt` 用发行工具包内评审过的预编译单元；`source` 需 `--llvm-bin`（或 `Z8_LLVM_BIN`）。五组功能基底始终使用预编译单元。
- `--check` 只读检查输入兼容性与 vendor 状态，不产任何文件。
- 输出：`Z_8_<NNNN>.bin`、`manifest.json`、`SHA256SUMS.txt`；manifest 状态 `BUILT_AND_LOCALLY_VERIFIED`，记录各层输入哈希、丢弃清单与产物哈希。

核验分三层：

- 构建期断言（进程内，任何一条失败即构建失败）：SP 各层逐条前像断言（span 前像须等于 stock，唯一例外是 NFP 钩子占据的 0x40F3E78C 四字节，按形状断言为指向 opengate 单元区的无条件分支）；core 与 arena 放置区全零；三层窗口并集审计（声明窗口的并集之外每个字节等于 stock）；身份字段唯一写入方；Q3 钩子重定点五步断言；指向链入口 0x4032E134 的分支全镜像恰一处（扫描在 SP 叠加后、快门声层叠加前执行；此后快门声层叠加出的 mark2 单元内指向 0x4032E134 的分支属预期行为，不在该断言范围）；boot 前缀逐字节等于官方。
- 独立核验（每次构建后自动执行）：容器回读、从官方输入完整独立重建并逐字节对拍、库存前缀合并窗口审计、身份字段、EG CRC。
- 确定性：同一输入两次构建逐字节一致。

本地测试回归（`test_spaf_vendor.py` 需要 prepare 之后的 vendor 二进制，属本地门禁，裸 CI checkout 上按设计失败，与 `tests/validate_*.py` 同类）：

```sh
python3 -B tests/test_spaf_vendor.py && python3 -B tests/test_spaf_overlay.py \
  && python3 -B tests/test_spaf_repoint.py && python3 -B tests/test_spaf_cli.py
python3 -B tests/validate_spaf.py   # 真固件全链路；固件或 vendor 二进制缺失时 SKIP
```

## 已知限制

- HUD 拍摄对象类型图标未实现：上游 SP 六次尝试均失败，列为非目标。
- 视频侧 g6 页：上游已接线，未真机验证。
- A/B 设置库切换与恢复出厂可能丢 SP 掩码：SP 无 0x410162EC 库钩子。
- SP 掩码无默认值兜底：空隙为零时菜单显示全部未勾选，勾一次即写入。
- 断电取电池属于不干净断电：SP 原机制走设置事务写入并经真机验证，叠加层原样保留（干净关机重启不受影响）。

## 维护规则

- NFP 侧未来改动触碰 SP 窗口时，SP 层前像断言会大声拒绝构建；届时人工重审写入并集。
- SP 上游升级时，重跑写入集求交与丢弃清单审计。
- 丢弃清单是 `z8spaf` 的常量，由 `tests/test_spaf_overlay.py` 固定。

## 验证范围

**未发布版（分支 sp-af-overlay）。** 离线证据已闭环：四套单元测试全绿；2026-12-03 在真实固件上 `tests/validate_spaf.py` 全链路 PASS（完整构建、独立核验、确定性、四个篡改负控、CLI 端到端，重定点值与设计文档 4.2.2 节一致），产物 sha256 `7f7ae14d14411c9597525e270dea766c60aef7a0e04d7230907046bae4d5fda7`。

z8-qemu 冒烟（2026-12-03）：全系统原生会话以补丁载荷（QEMU MAIN `7d0506d922d6e0a66a86d6a30397db5110061b37c9f5c0d7230907046bae4d5fda7`，81,856,277 B）加原厂 EX 启动，虚拟约 16 秒到达拍摄就绪（按 run_native 的就绪公式从末帧状态计算：raw 173、scanout 121、switch 1、ui_control 6），208 项运行检查全过、零错误、干净有序关停，串行帧 365/358；对照会话（90 墙钟秒）57 项全过同样干净。运行加长载荷需要 z8-qemu 的 `feature/experimental-grown-main` 分支（两提交：`runtime.py` 与 `full_guest.py` 的实验载荷长度区间化，SHA 钉仍为内容门）。菜单交互核验按用户决定跳过（2026-12-03），单点 AF 检测框、勾选持久化与视频 g6 归真机清单。

真机核验清单（设计文档 4.4 节）待执行：菜单项存在（photo A a16 后新页）、勾选即时刷新、单点 AF 双框共存、干净关机重启勾选保持、NFP 五组功能回归（opengate 快照归一化单独核验）、快门声回归、C1/动态/自动区域回归。实机结论由用户补充，回填后再发布。本工具不写卡、不操作相机；实验固件风险见 `NOTICE.md`。

## English

Builds the **all-features firmware** from the official Z_8_0311.bin in one command: all five feature groups (video recording, Log colour, still-photo tools, RAW pre-capture, video orientation) plus **SP single-point AF subject detection** plus the **custom shutter sound**. This is the only product shape: no feature subsets and no shutter-sound-free variant exist, and the existing `patch.py` and `shutter_sound.py` stay unchanged. The SP layer adds a checkbox menu after row a16 of photo shooting menu A, one toggle per subject type, effective immediately and persistent across a clean shutdown and restart; in single-point AF a subject-detection frame appears and coexists with the stock AF frame.

The SP data is vendored from [South-Bridge/z8-single-point-subject-detection](https://github.com/South-Bridge/z8-single-point-subject-detection) tag **v36-lite** (GPL-3.0-only) under `vendor/SP-z8-spd-v36lite`, every file pinned by a computed sha256 in the committed lock. The two `.bin` files follow the repo's no-bin convention and are fetched and verified by `python3 tools/prepare_sp_af_vendor.py` (`--verify` checks offline); see `vendor/SP-z8-spd-v36lite/NOTICE` for the Nikon-derived bytes. The implementation is an overlay (design doc `docs/superpowers/specs/2026-12-03-sp-af-overlay-design.md`): the five-group base builds first, the SP snapshot layers on top, the two byte collisions are resolved by a discard list plus the Q3 hook re-pointing and the shutter-sound chain patch, and `z8shuttersound` is untouched.

Build with `python sp_af.py <stock> --version 04.47 --tag a1 --output build/spaf` (version and tag are user-chosen; the example uses 04.47/a1). The build needs capstone, some checks need unicorn; with no local environment run `uv run --with capstone==5.0.7 --with unicorn==2.1.4 python sp_af.py ...` with the same arguments. Outputs are `Z_8_<NNNN>.bin`, `manifest.json` and `SHA256SUMS.txt`, and every build is followed by an in-process independent audit: per-layer preimage assertions (the sole span-preimage exception is the four NFP-hooked bytes at 0x40F3E78C, shape-checked as an unconditional branch into the opengate unit), a merged window audit where every byte outside the declared union equals stock, an independent full rebuild compared byte for byte, identity-field and CRC checks, the five-step hook re-pointing assertions, and the exactly-one branch scan at the chain entry 0x4032E134 (the scan runs after the SP overlay and before the shutter-sound layer is stacked; the mark2 unit's in-unit branch to 0x4032E134, written later by that stacking, is expected and outside the scan). Determinism is pinned by `tests/validate_spaf.py`, which ran the whole chain on the real firmware on 2026-12-03 and passed (output sha256 7f7ae14d...). The four unit suites are local gates: `test_spaf_vendor.py` needs the vendored binaries after prepare and is designed to fail on a bare CI checkout.

Known limits, ported as-is: no HUD subject-type icon (upstream failed six attempts); the video-side g6 page is wired but not verified on a real camera; A/B settings-bank switches and factory resets may drop the SP masks (no 0x410162EC bank hook); no default-value seeding, so a fresh gap shows all unchecked until the first toggle; pulling the battery is an unclean shutdown, and the original SP settings-transaction mechanism is preserved and was real-camera verified. Maintenance: future NFP edits touching SP windows fail the SP preimages loudly and need a re-audit; an SP upstream upgrade re-runs the intersection and discard-list audit; the discard list is a constant pinned by tests. The z8-qemu smoke (2026-12-03) passed: a full-system native session booted the patched payload (QEMU MAIN `7d0506d922d6e0a66a86d6a30397db5110061b37c9f5c0d7230907046bae4d5fda7`, 81,856,277 B) with the original EX to shooting-ready at about 16 virtual seconds (ready computed from the final published state row with run_native's own formula: raw 173, scanout 121, switch 1, ui_control 6), with 208 of 208 runtime checks, zero errors and an owned clean shutdown; a control session (90 wall seconds) passed 57 of 57 the same way. Running the grown payload needs the z8-qemu `feature/experimental-grown-main` branch (two commits turning the experimental payload length checks into a range; the pinned sha stays the content gate). Menu-level interactive verification was skipped by user decision (2026-12-03); single-point AF frames, checkbox persistence and the video g6 page belong to the on-camera checklist. That checklist (design doc section 4.4) is pending and runs before flashing; on-camera conclusions come from user verification and land in the [validation record](validation.md) before any release. The tool never writes a card or operates a camera; see `NOTICE.md` for the experimental-firmware risks.
