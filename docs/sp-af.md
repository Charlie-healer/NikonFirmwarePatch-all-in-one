# SP 单点 AF 拍摄对象侦测 / SP Single-point AF Subject Detection

简体中文 · [English](#english)

## 功能

一条命令把官方 Z_8_0311.bin 构建成**全功能固件**：基底是六个功能组全选（视频录制、Log 色彩、照片工具、RAW 预拍、记录视频方向、自定义快门声），上面再叠 **SP 单点 AF 拍摄对象侦测**。产物形态唯一：不提供功能子集，也不提供不含快门声的变体。`patch.py` 产出不含 SP 的六组固件，`sp_af.py` 产出含 SP 的六组固件，两个产物互不消费。

SP 层带来：照片拍摄菜单 A（photo A）a16 行之后新增一组复选框菜单，逐项控制各拍摄对象类型的侦测掩码；单点 AF 时出现拍摄对象检测框，与原厂 AF 框共存；勾选立即生效并持久保存，干净关机重启后保持。持久化走 SP 原有的设置事务记录（group 0x12），与功能组自己的 DS 记录族（0xA03D5Cxxx）互不重叠。

数据来自 [South-Bridge/z8-single-point-subject-detection](https://github.com/South-Bridge/z8-single-point-subject-detection) 的 **v36-lite** 标签（GPL-3.0-only），vendor 快照方式引入 `vendor/SP-z8-spd-v36lite/`，`vendor/SP-z8-spd-v36lite.lock.json` 以实算 sha256 锁定快照全部文件。快照内两个二进制（`data/core_lite.bin`、`data/arena_v35.bin`）按本仓库 `*.bin` 惯例不进 git，用 `python3 tools/prepare_sp_af_vendor.py` 从上游钉定标签逐文件下载、校验哈希后落盘（`--verify` 离线核对，不联网）。派生字节与来源说明见 `vendor/SP-z8-spd-v36lite/NOTICE`。

实现路线是叠加层：先建六组全选基底，再把 SP 快照叠上去。基底里的自定义快门声是原生功能组，单元放在固件里一段原厂不用的代码空间里，起始地址 0x40981000。两边的写入由三样东西协调。第一样是丢弃清单，它挡下会与六组基底写入相撞的 SP 写入：三个身份字段、语言 35 的目录指针，以及 0x4032E130 的快门声钩子位点（span 与 hook 都丢弃），这个位点归快门声单元。第二样是 Q3 钩子重定点。第三样是一条链补丁：叠加层在下一条指令 0x4032E134 写一条分支，给 SP 的文本查找桩一个入口，全镜像指向这个入口的分支必须恰好两处，一处是 SP 大 span 的尾调，一处是快门声单元里标签钩子的回跳。boot 前缀逐字节等于官方，唯一豁免是文件偏移 0x80E8（VA 0x401680E8）的 8 字节，那是基底为快门声单元状态改写的 BSS 尺寸字，值必须是 0x2090000。`z8spaf/overlay.py` 读 `resources/combinations.json` 里六组全选的单档案。`z8shuttersound/firmware/` 的九个 vendored 文件零改动。原设计文档是 `2026-12-03-sp-af-overlay-design.md`，存放在主仓 `Nikon_Z8_RE` 的 `docs/superpowers/specs/` 下，不在本仓库里。它描述的是五组加叠加快门声的旧形态。两种形态的共处以同一目录下 `2026-12-03-native-shutter-sound-design.md` 的第 4.10 节为准。

## 构建与核验

```sh
python3 tools/prepare_sp_af_vendor.py   # 一次性：拉齐两个不进 git 的 vendor 二进制
python sp_af.py "/path/to/Z_8_0311.bin" --version 04.47 --tag a1 --output build/spaf
```

- 版本 `NN.NN` 与标签（一位小写字母加一位数字，默认 p0）由用户自选，示例 04.47 / a1；基底与最终固件共享同一身份。
- 依赖：`capstone` 为构建必需（`features` 模块载入即导入）；`unicorn` 仅为部分核验所需。本机没有环境时可用 uv 直接运行：`uv run --with capstone==5.0.7 --with unicorn==2.1.4 python sp_af.py …`（同参数）。
- 基底始终使用评审过的预编译单元。`sp_af.py` 没有源码模式，`--code-source`、`--llvm-bin`、`--keep` 三个参数已经删除。
- `--check` 只读检查输入兼容性与 vendor 状态，不产任何文件。
- 输出：`Z_8_<NNNN>.bin`、`manifest.json`、`SHA256SUMS.txt`；manifest 状态 `BUILT_AND_LOCALLY_VERIFIED`，记录基底哈希、SP 叠加层的窗口、丢弃清单、重定点值与产物哈希。

核验分三层：

- 构建期断言（进程内，任何一条失败即构建失败）：SP 各层逐条前像断言（span 前像须等于 stock，唯一例外是 NFP 钩子占据的 0x40F3E78C 四字节，按形状断言为指向 opengate 单元区的无条件分支）。core 与 arena 放置区全零。SP 层窗口审计要求 SP 声明的窗口之外每个字节等于六组基底。身份字段只能由基底写入。Q3 钩子重定点有五步断言。链补丁位点在基底里等于官方字节。指向链入口 0x4032E134 的分支全镜像恰两处，两处的字分别等于 SP span 的字节和基底的字。boot 前缀除 0x80E8 的 8 字节外逐字节等于官方，这 8 字节等于 0x2090000。
- 独立核验（每次构建后自动执行）：容器回读、从官方输入完整独立重建并逐字节对拍、基底窗口与 SP 窗口与身份字段合并后的窗口审计（窗口之外每个字节等于官方）、身份字段、EG CRC。
- 确定性：同一输入两次构建逐字节一致。

本地测试回归（`test_spaf_vendor.py` 需要 prepare 之后的 vendor 二进制，属本地门禁，裸 CI checkout 上按设计失败，与 `tests/validate_*.py` 同类）：

```sh
python3 -B tests/test_spaf_vendor.py && python3 -B tests/test_spaf_overlay.py \
  && python3 -B tests/test_spaf_repoint.py && python3 -B tests/test_spaf_cli.py
python3 -B tests/validate_spaf.py   # 真固件全链路，不带参数；固件或 vendor 二进制缺失时 SKIP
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

**未发布版，六组原生基底（2026-12-04）。** `tests/validate_spaf.py` 在真实固件上全链路 PASS：完整构建、独立核验、确定性、四个篡改负控、CLI 端到端，重定点值 T=0x40951510、R=0x40951534 与设计文档 4.2.2 节一致。产物身份 04.47.a1，固件包 SHA-256 `24a9326c2912d03e38c3317425964e011e2dadb059b33dc6b95c79fb52739eae`，模块 2 等于原厂长度 81,807,711 字节，产物里不再有叠加快门声层。参考哈希见[验证记录](validation.md)。

z8-qemu 冒烟（2026-12-04）：以这份 04.47.a1 产物做了一次全系统原生会话。虚拟 12.29 秒到达拍摄就绪（photo 模式，控制权在原厂 EX），210 项运行检查全过，零 irq 事件，串行帧 821/791，经控制口 `/stop` 干净关停。会话由脚本启动和结束，没有按键、没有采集、没有菜单操作。载荷是原厂长度，不需要 z8-qemu 的 `feature/experimental-grown-main` 分支。对照会话和细节见[验证记录](validation.md)。

z8-qemu 交互核验（2026-12-04）：用户经 web 控制口自己操作这份 04.47.a1 产物，做了菜单交互核验。结论是通过，用户没有报告异常。

**历史记录，旧形态（2026-12-03）。** 当时的产物是五组全选加 SP 加叠加快门声。`tests/validate_spaf.py` 在真实固件上全链路 PASS，产物 sha256 `7f7ae14d14411c9597525e270dea766c60aef7a0e04d7230907046bae4d5fda7`。z8-qemu 全系统原生会话以加长的补丁载荷（QEMU MAIN `7d0506d922d6e0a66a86d6a30397db5110061b37c9f5c0d7230907046bae4d5fda7`，81,856,277 B）加原厂 EX 启动，虚拟约 16 秒到达拍摄就绪（按 run_native 的就绪公式从末帧状态计算：raw 173、scanout 121、switch 1、ui_control 6），208 项运行检查全过、零错误、干净有序关停，串行帧 365/358；对照会话（90 墙钟秒）57 项全过同样干净。运行加长载荷需要 z8-qemu 的 `feature/experimental-grown-main` 分支（两提交：`runtime.py` 与 `full_guest.py` 的实验载荷长度区间化，SHA 钉仍为内容门）。菜单交互核验按用户决定跳过（2026-12-03）。这些结论只属于旧产物。

真机核验清单（设计文档 4.4 节）已由用户于 2026-12-04 在 04.47.a1 上执行。结论是通过，用户没有报告异常。清单是：菜单项存在（photo A a16 后新页）、勾选即时刷新、单点 AF 双框共存、干净关机重启勾选保持、六组功能回归（opengate 快照归一化单独核验）、C1/动态/自动区域回归。这里只记用户报告的结论，逐项的操作细节和现象没有记录。本工具不写卡、不操作相机；实验固件风险见 `NOTICE.md`。

## English

Builds the **all-features firmware** from the official Z_8_0311.bin in one command: the base is all six feature groups (video recording, Log colour, still-photo tools, RAW pre-capture, video orientation and the custom shutter sound), and the **SP single-point AF subject detection** layer goes on top. This is the only product shape: no feature subsets and no shutter-sound-free variant exist. `patch.py` builds the six groups without SP, `sp_af.py` builds the six groups with SP, and the two products do not consume each other.

The SP layer adds a checkbox menu after row a16 of photo shooting menu A, one toggle per subject type, effective immediately and persistent across a clean shutdown and restart. In single-point AF a subject-detection frame appears and coexists with the stock AF frame. Persistence uses the SP settings-transaction record (group 0x12), which does not overlap the DS record family of the feature groups (0xA03D5Cxxx).

The SP data is vendored from [South-Bridge/z8-single-point-subject-detection](https://github.com/South-Bridge/z8-single-point-subject-detection) tag **v36-lite** (GPL-3.0-only) under `vendor/SP-z8-spd-v36lite`, every file pinned by a computed sha256 in the committed lock. The two `.bin` files follow the repo's no-bin convention and are fetched and verified by `python3 tools/prepare_sp_af_vendor.py` (`--verify` checks offline); see `vendor/SP-z8-spd-v36lite/NOTICE` for the Nikon-derived bytes.

The implementation is an overlay: the six-group base builds first, then the SP snapshot layers on top. The custom shutter sound of the base is a native feature group, with its unit in the code cave at 0x40981000. Three things coordinate the writes of the two sides. The first is the discard list, which keeps out the SP writes that would collide with the writes of the six-group base: the three identity fields, the language-35 directory pointer, and the shutter-sound hook site at 0x4032E130 (both its span and its hook), because the shutter-sound unit owns that site. The second is the Q3 hook re-pointing. The third is a chain patch: the overlay writes one branch at the next instruction, 0x4032E134, to give the SP text-lookup stub an entry, and exactly two branches in the whole image may point at that entry. One is the tail call of the big SP span, the other is the back-jump of the label hook inside the shutter-sound unit. The boot prefix is byte-identical to the official payload except for the 8 bytes at file offset 0x80E8 (VA 0x401680E8): that qword is the BSS size word that the base changes for the shutter-sound unit state, and it must hold 0x2090000. `z8spaf/overlay.py` reads the single six-group profile of `resources/combinations.json`. The nine vendored files of `z8shuttersound/firmware/` are unchanged. The original design document is `2026-12-03-sp-af-overlay-design.md`, kept under `docs/superpowers/specs/` of the parent repository `Nikon_Z8_RE` and not in this repository. It describes the earlier shape, five groups plus SP plus the stacked shutter sound. Section 4.10 of `2026-12-03-native-shutter-sound-design.md` in the same directory is the reference for how the two layers coexist now.

Build with `python sp_af.py <stock> --version 04.47 --tag a1 --output build/spaf` (version and tag are user-chosen; the example uses 04.47/a1). The build needs capstone, some checks need unicorn; with no local environment run `uv run --with capstone==5.0.7 --with unicorn==2.1.4 python sp_af.py ...` with the same arguments. The base always uses the reviewed prebuilt units: `sp_af.py` has no source mode, and its `--code-source`, `--llvm-bin` and `--keep` options are removed. Outputs are `Z_8_<NNNN>.bin`, `manifest.json` and `SHA256SUMS.txt`. Every build is followed by an in-process independent audit.

The checks come in three layers:

- Build-time assertions, in process, and any failure fails the build: per-layer preimage assertions (the sole span-preimage exception is the four NFP-hooked bytes at 0x40F3E78C, shape-checked as an unconditional branch into the opengate unit). The core and arena placement regions are zero. The SP window audit requires that every byte outside the declared SP windows equals the six-group base. Only the base writes the identity fields. The hook re-pointing has five assertions. The chain patch site carries stock bytes in the base. Exactly two branches in the whole image point at the chain entry 0x4032E134, and their words equal the SP span bytes and the base bytes respectively. The boot prefix is byte-identical to the official payload except the 8 bytes at 0x80E8, which hold 0x2090000.
- The independent audit after every build: container roundtrip, an independent full rebuild compared byte for byte, a merged window audit where every byte outside the base windows, the SP windows and the identity fields equals the official payload, identity-field and CRC checks.
- Determinism: two builds of one input give the same bytes.

The four unit suites are local gates: `test_spaf_vendor.py` needs the vendored binaries after prepare and is designed to fail on a bare CI checkout. `python3 -B tests/validate_spaf.py` takes no option and runs the whole chain on the real firmware; it skips without the firmware or the vendor binaries.

Known limits, ported as-is: no HUD subject-type icon (upstream failed six attempts); the video-side g6 page is wired but not verified on a real camera; A/B settings-bank switches and factory resets may drop the SP masks (no 0x410162EC bank hook); no default-value seeding, so a fresh gap shows all unchecked until the first toggle; pulling the battery is an unclean shutdown, and the original SP settings-transaction mechanism is preserved and was real-camera verified. Maintenance: future NFP edits touching SP windows fail the SP preimages loudly and need a re-audit; an SP upstream upgrade re-runs the intersection and discard-list audit; the discard list is a constant pinned by tests.

Validation scope, unreleased version on the six-group native base (2026-12-04): `tests/validate_spaf.py` passed the whole chain on the real firmware (full build, independent audit, determinism, four tamper controls, CLI end to end), and the re-pointing values T=0x40951510 and R=0x40951534 match section 4.2.2 of the design document. The product identity is 04.47.a1, its firmware SHA-256 is `24a9326c2912d03e38c3317425964e011e2dadb059b33dc6b95c79fb52739eae`, and module 2 equals the stock length of 81,807,711 bytes. Reference hashes are in the [validation record](validation.md).

z8-qemu smoke (2026-12-04): one full-system native session ran this 04.47.a1 product. It reached shooting-ready at virtual 12.29 s (photo mode, the original EX in control), all 210 runtime checks passed with zero irq events, the serial frame counters were 821 and 791, and the session ended cleanly through `/stop` on the control port. A script launched and ended the session: no button, no capture and no menu input. The payload has the stock length, so it needs no `feature/experimental-grown-main` branch of z8-qemu. The control sessions and the details are in the [validation record](validation.md).

z8-qemu interactive verification (2026-12-04): over the web control port, the user operated this 04.47.a1 product by hand and verified the menus. The verdict is a pass, and the user reported no anomaly.

Historical record, the earlier shape (2026-12-03): that product was the five groups plus SP plus the stacked shutter sound. `tests/validate_spaf.py` passed the whole chain on the real firmware (output sha256 7f7ae14d...). A full-system native session booted the grown payload (QEMU MAIN `7d0506d922d6e0a66a86d6a30397db5110061b37c9f5c0d7230907046bae4d5fda7`, 81,856,277 B) with the original EX to shooting-ready at about 16 virtual seconds (ready computed from the final published state row with run_native's own formula: raw 173, scanout 121, switch 1, ui_control 6), with 208 of 208 runtime checks, zero errors and an owned clean shutdown; the serial frame counters were 365 and 358. A control session (90 wall seconds) passed 57 of 57 the same way. Running the grown payload needed the z8-qemu `feature/experimental-grown-main` branch (two commits turning the experimental payload length checks into a range; the pinned sha stays the content gate). Menu-level interactive verification was skipped by user decision (2026-12-03). These conclusions belong to that earlier product only.

The user ran the on-camera checklist (design doc section 4.4) on 04.47.a1 on 2026-12-04. The verdict is a pass, and the user reported no anomaly. The six items are:

- The presence of the menu item, as a new page after a16 of photo A
- The immediate refresh after a toggle
- The coexistence of the subject-detection frame and the stock AF frame in single-point AF
- The persistence of the toggles across a clean shutdown and a restart
- The regression of the six feature groups, with the opengate snapshot normalisation checked on its own
- The regression of C1, dynamic-area AF and auto-area AF

This record gives the verdict that the user reported. The item-level steps and observations are not recorded. The tool never writes a card or operates a camera; see `NOTICE.md` for the experimental-firmware risks.
