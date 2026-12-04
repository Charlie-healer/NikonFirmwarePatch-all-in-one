# 更新日志 / Changelog

## Unreleased — 六组单产品，基于上游 v0.5.1 / Six groups as one product, on upstream v0.5.1

发布日期与版本号待定，发布前按上游版本序列取号。本版是本 fork（GoldJohnKing/NikonFirmwarePatch）的第二版，基于上游 [XinmiaoZhao/NikonFirmwarePatch](https://github.com/XinmiaoZhao/NikonFirmwarePatch) v0.5.1（发布提交 25fefa1，2026-11-23 发布）。上游 v0.5.0 与 v0.5.1 的功能变化与修复（N-RAW 4.1K 3:2、SDR HEIF、照片裁切比例、N-RAW 3:2 四项修复等）见下文各节，本版全部继承；fork 的第五组 `video-orientation` 与第六组 `custom-shutter-sound`（自定义快门声）也在其中。六个功能组是一个产品，只有六组全选这一种组合。工具包预编译单元由十一份增至二十二份：十八份复用上游 v0.5.1 发布工具包中的字节（打包时逐单元核对钉定配方），其余四份（上游公共单元 shared 的合并扩展、video-orientation 单元、shuttersound 单元、上游 v0.5.1 新增的 open-gate fixes 单元）由本 fork 以 LLVM 19.1.7 编译钉定；其中 open-gate fixes 单元为满足本仓库的地址耦合铁律，把上游源码的 `.org` 布局改写为字节等价的 `.space` 固定偏移填充，汇编产物与上游 v0.5.1 工具包中的单元逐字节一致。上游 v0.5.1 的修复只改视频录制组，配方已包含它的 fix_sites。因 shared 单元扩展，本版固件的字节与上游 v0.5.1 的全选包不同（与 v0.4.1 时的情形相同）。

### 分组改名映射

本 fork v0.4.1（及上游 v0.4.0）的旧组名到本版新组名的对应：

| 旧组名 | 本版组名 |
|---|---|
| `framing`、`video-quality` | 合并为 `video-recording`，并含上游 v0.5.0 新增的 N-RAW 4.1K 3:2 |
| `log-colour` | `log-colour`（不变） |
| `photo-tools` | 拆为 `still-photo-tools`（SDR HEIF、照片裁切、像素位移合成）与 `raw-precapture`（RAW 预拍） |
| `video-orientation`（仅本 fork v0.4.1） | `video-orientation`（不变） |
| 自定义快门声（`shutter_sound.py` 叠加，不是构建组） | 第六组 `custom-shutter-sound` |

v0.4.1 及更早的组名不能用于本版。当前 CLI 不接受任何组名，`--features` 与 `--interactive` 两个参数已经删除。复现旧包时使用对应版本的源码或工具包。

### 六组单产品与原生快门声

- **一个产品。** 六组全选是唯一支持的组合。此前的 31 条五组配方退役，`resources/combinations.json` 只剩一个档案（`z8-c311-groups-v2-111111`）。任何子集请求都会被守卫明确拒绝，不会抛出 KeyError。
- **单产品命令行。** `python patch.py Z_8_0311.bin --version 04.47 --tag p0 --output build/all` 一条命令构建全部六组。`verify.py` 不再接受 `--features`，它从钩子位点自动识别功能组。
- **快门声原生化。** 快门声单元重新链接进固件里一段原厂不用的代码空间，起始地址 0x40981000。三张只读表放在 0x40986000、0x40987000、0x40988000。原来的 27 条补丁里有 2 条只服务追加区（RX 映射与 RO 结束界），随追加区一起取消，其余 25 条和三张表都转成了配方编辑。模块 2 回到原厂长度 81,807,711 字节，不再有追加区和容器重排。
- **退役。** `shutter_sound.py` 与 `z8shuttersound/stack.py` 删除。`z8shuttersound/builder.py` 降级为维护者的冻结工具，只保留编译、零槽清零、配方生成和记录布局转储。
- **目标是功能行为不变。** 菜单结构、确认流程、卡上持久化、0xD00 标签族都按原样设计。离线等价的证据是 unicorn 里的 27 项集成回归加 13 项暂存回归。实机上的行为是否与原来相同还没有验证，要等用户按[验证记录](docs/validation.md)的真机核验清单逐项验证后才有结论。`z8shuttersound/firmware/` 的九个 vendored 文件零改动，新增的 `z8shuttersound/src/firmware.c` 把它们并成一个翻译单元。新增 `z8shuttersound/patcher.py`，构建期从用户输入回填十个原厂指令槽，并核对回填后的哈希。
- **SP 产物。** `sp_af.py` 的基底改为六组全选，快门声第四层随之取消。它删除了 `--code-source`、`--llvm-bin`、`--keep` 三个参数，产物同样是原厂长度的模块 2。
- **测试与回归参考。** `tests/validate_shuttersound.py` 改为不带参数，先用 `patch.py --keep` 构建，再跑 27 项集成与 13 项暂存回归。32 选择的叠加矩阵退役。`tests/validate_combinations.py` 改为一次构建加四类负控，`--compiler` 默认取 PATH 上的 `clang`。`tests/validate_prebuilt_cli.py` 与 host-checks 工作流的默认参考身份和哈希同步为六组全选 04.47.p0。

### fork 功能（自 v0.4.1 延续）

- **自定义快门声（第六组，原生）。** `custom-shutter-sound` 是六个功能组之一，随 `patch.py` 的一条命令安装，模块 2 保持原厂长度 81,807,711 字节。原厂 A–E 声音保留；快门音类型菜单新增 Load WAV from card 行，选中显示 CUS，选择保存于卡内 `M2SND0.CFG`/`M2SND1.CFG`。移植自 PIPA12344/z8-card-wav（GPL-3.0-or-later，Z9 祖先 s3lemming/z9-firmware-patch，出处见 NOTICE）。选择器标签 ID 使用 0xD00–0xD14，与功能组字符串表 3137–3250 不相交（`tests/test_shuttersound_ids.py` 守护）。零槽预编译单元随工具包分发，构建时从用户输入回填十个原厂指令槽。源码模式固定为 LLVM 19.1.7。每次构建后独立核验。详见[自定义快门声指南](docs/custom-shutter-sound.md)。
- **第五组 `video-orientation`（记录视频方向）。** 视频拍摄菜单新增“记录视频方向”行，插入在“图像区域”之前，按视频拍摄菜单库 A–D 保存，默认开。开启时相机锁定持机姿态：两个方向的竖拍与 180° 倒置把 QuickTime tkhd 显示矩阵（旋转元数据）写入录像容器；横拍不写矩阵，与原厂一致。写入经由相机唯一的视频封装路径，覆盖相机录制的全部格式，同一段录像的全部容器构建（断电恢复快照、同录代理、终稿）携带同一标记。关闭或横拍时容器与原厂输出逐字节一致。断电后各菜单库回到默认“开”。详见[记录视频方向指南](docs/video-orientation.md)。

### 验证状态

2026-12-04 在六组单产品上重跑了离线全量验证，全部通过：`validate_combinations.py`（六组全选构建一次，119 项负控全被拒绝）、`validate_shuttersound.py`（unicorn 27 项加 13 项）、`validate_prebuilt_cli.py`（无编译器构建 04.47.p0，与参考哈希一致）、`validate_spaf.py`、`validate_distribution.py`、`validate_f_lut.py`、十个单元测试套件与 `check_repository.py --all`。参考哈希：六组全选 04.47.p0 固件包 SHA-256 `5988daa7e50d626d2c48eb6400c3cc11ba7973073678b7d7918fbbfedd969ad5`，SP 产物 04.47.a1 固件包 `24a9326c2912d03e38c3317425964e011e2dadb059b33dc6b95c79fb52739eae`。发布链（`tools/build_release.py`、`tools/check_release.py`、`tests/validate_distribution.py --archive`）在同一提交上实跑通过。z8-qemu 全系统会话以两份产物到达拍摄就绪，运行检查全过，经控制口干净关停。两份产物的空闲观测都以本环境的自动关机结束。原厂固件在同样条件下也这样关机，细节见[验证记录](docs/validation.md)。菜单交互核验与实机验证尚未完成，结论待回填，见[验证记录](docs/validation.md)。实机验证结论由用户补充，发布前更新。

### 移除与发布工具

- macOS 应用已移除。本 fork 不再提供 Z8 Patch Builder。`macos/` 下的应用源码、`docs/macos-app.md` 指南、八张应用截图、`resources/gui-catalog.json` 与 `tests/validate_gui_catalog.py` 一并删除。上游 v0.5.1 的 Mac app 仍由上游发布，本 fork 不再维护自己的应用。
- 发布工具包的 manifest 升到 schema 4。快门声单元和其它单元一样记在 `resources/compiled.json` 里，manifest 不再有单独的 `shuttersound_unit` 段。`tools/build_release.py` 取消 `--shutter-unit` 参数，改为用 `--compiler` 选定的编译器从源码编译这个单元，再把每个字段与 `resources/compiled.json` 里记录的值比对。记录的编译器是 LLVM 19.1.7。新的 `tools/check_release.py` 只接受 schema 4，会拒绝 schema 3 及更早的归档。核对旧归档时，使用对应旧标签的工具链。

### English

The release date and version are pending and will be set at release time following the upstream version sequence. This is the second release of this fork (GoldJohnKing/NikonFirmwarePatch), built on upstream [XinmiaoZhao/NikonFirmwarePatch](https://github.com/XinmiaoZhao/NikonFirmwarePatch) v0.5.1 (release commit 25fefa1, released 2026-11-23). The upstream v0.5.0 and v0.5.1 feature changes and fixes (N-RAW 4.1K 3:2, SDR HEIF, the still crop ratios, the four N-RAW 3:2 fixes and the rest) are described in the sections below and carry over in full. The fork's fifth group `video-orientation` and its sixth group `custom-shutter-sound` (the custom shutter sound) are part of the same product. The six feature groups are one product with one combination, all six together. The toolkit grows from eleven to twenty-two precompiled units: eighteen reuse the bytes of the upstream v0.5.1 release toolkit, each checked against its pinned recipe at packaging, and four (the merged extension of the upstream common unit `shared`, the `video-orientation` unit, the `shuttersound` unit and the open-gate fixes unit new in upstream v0.5.1) are compiled and pinned in this fork with LLVM 19.1.7. The open-gate fixes unit rewrites upstream's `.org` layout as byte-equivalent `.space` fixed-offset padding to satisfy this repository's address-coupling iron rule; its assembled bytes are identical to the unit in the upstream v0.5.1 toolkit. The upstream v0.5.1 fixes touch only the video recording group, and the recipe carries their fix_sites. Because `shared` is extended, the firmware bytes of this release differ from the all-groups package of upstream v0.5.1, as at v0.4.1.

**Group renaming**

| Old name | This release's name |
|---|---|
| `framing`, `video-quality` | merged into `video-recording`, which also carries upstream's new N-RAW 4.1K 3:2 |
| `log-colour` | `log-colour` (unchanged) |
| `photo-tools` | split into `still-photo-tools` (SDR HEIF, still crops, pixel-shift merge) and `raw-precapture` (RAW pre-capture) |
| `video-orientation` (this fork's v0.4.1 only) | `video-orientation` (unchanged) |
| The custom shutter sound (stacked by `shutter_sound.py`, not a build group) | The sixth group `custom-shutter-sound` |

Names from v0.4.1 and earlier cannot be used with this release. The current CLI accepts no group name, and the `--features` and `--interactive` options are removed. To reproduce an older package, use that release's source or toolkit.

**Six groups as one product, and the native shutter sound**

- **One product.** All six groups together are the only supported combination. The earlier 31 five-group recipes are retired, and `resources/combinations.json` holds one profile (`z8-c311-groups-v2-111111`). The guard refuses every subset request with a clear message, not a KeyError.
- **One-product command line.** `python patch.py Z_8_0311.bin --version 04.47 --tag p0 --output build/all` builds all six groups with one command. `verify.py` no longer takes `--features`. It detects the groups from their hook sites.
- **Native shutter sound.** The shutter-sound unit links into the firmware code cave at 0x40981000, and three read-only tables sit at 0x40986000, 0x40987000 and 0x40988000. Of the earlier 27 patches, the 2 that served the appended area only (the RX mapping and the RO end bound) go away with that area. The other 25 and the three tables are recipe edits now. Module 2 returns to its stock length of 81,807,711 bytes, without an appended area or a container repack.
- **Retired.** `shutter_sound.py` and `z8shuttersound/stack.py` are deleted. `z8shuttersound/builder.py` is a maintainer freeze tool now: it keeps the compile, the zero-slot clearing, the recipe generation and the record-layout dump.
- **The goal is unchanged behaviour.** Menu structure, confirmation flow, persistence on the card and the 0xD00 label family are designed to stay as they were. The offline evidence for equivalence is the 27 integration and the 13 staged scenarios under unicorn, run by `validate_shuttersound.py`. Equivalence on the camera is not verified yet. It waits for the on-camera checklist in the [validation record](docs/validation.md). The nine vendored files of `z8shuttersound/firmware/` are unchanged, and the new `z8shuttersound/src/firmware.c` joins them into one translation unit. The new `z8shuttersound/patcher.py` fills the ten displaced-instruction slots from the user's input at build time and checks the hash of the filled unit.
- **The SP product.** The base of `sp_af.py` is the six-group build, and the fourth shutter-sound layer is gone. The script drops its `--code-source`, `--llvm-bin` and `--keep` options, and its module 2 has the stock length as well.
- **Tests and the regression reference.** `tests/validate_shuttersound.py` takes no option: it builds with `patch.py --keep` first, then runs the 27 integration and the 13 staged scenarios. The 32-selection stacked matrix is retired. `tests/validate_combinations.py` runs one build leg and four classes of negative controls, and its `--compiler` defaults to `clang` on PATH. The default reference identity and hash of `tests/validate_prebuilt_cli.py` and of the host-checks workflow now follow the six-group build 04.47.p0.

**Fork features (carried from v0.4.1)**

- `custom-shutter-sound` is one of the six feature groups. `patch.py` installs it with one command, and module 2 keeps its stock length of 81,807,711 bytes. Stock A–E sounds remain; the shutter sound type menu gains a Load WAV from card row that shows CUS and stores the choice in `M2SND0.CFG`/`M2SND1.CFG` on the card. Ported from PIPA12344/z8-card-wav (GPL-3.0-or-later; Z9 ancestor s3lemming/z9-firmware-patch; see NOTICE). Picker label IDs occupy 0xD00–0xD14, disjoint from the feature string tables 3137–3250, guarded by `tests/test_shuttersound_ids.py`. The zero-slot prebuilt unit ships with the toolkit, and the build fills its ten displaced-instruction slots from the user's input. Source builds are pinned to LLVM 19.1.7. Every build is independently verified. See the [custom shutter sound guide](docs/custom-shutter-sound.md).
- The fifth build group, `video-orientation` (record video orientation), adds a Record video orientation row before Image area in the video shooting menu, stored per movie shooting bank A–D and defaulting to On. When On, the camera locks its grip orientation: both portrait directions and 180-degree upside-down write a QuickTime tkhd display matrix (rotation metadata) into the movie container, and landscape writes no matrix, exactly like stock. The write goes through the camera's single movie-muxing path and covers every format the camera records, and every container build of one clip carries the same mark. When Off, or when recording in landscape, the container is byte-identical to stock. A power cycle returns every bank to the default On. See the [video-orientation guide](docs/video-orientation.md).

**Validation status**

The full offline battery was rerun on the six-group product and passed on 2026-12-04: `validate_combinations.py` (one build leg of all six groups, with all 119 negative controls refused), `validate_shuttersound.py` (27 plus 13 unicorn scenarios), `validate_prebuilt_cli.py` (it builds 04.47.p0 without a compiler, and the hash equals the reference), `validate_spaf.py`, `validate_distribution.py`, `validate_f_lut.py`, the ten unit suites and `check_repository.py --all`. Reference hashes: the six-group build 04.47.p0 has the package SHA-256 `5988daa7e50d626d2c48eb6400c3cc11ba7973073678b7d7918fbbfedd969ad5`, and the SP build 04.47.a1 has the package `24a9326c2912d03e38c3317425964e011e2dadb059b33dc6b95c79fb52739eae`. The release chain (`tools/build_release.py`, `tools/check_release.py` and `tests/validate_distribution.py --archive`) ran and passed on the same commit. A z8-qemu full-system session took each product to shooting-ready, every runtime check passed, and the session owner shut each one down cleanly through the control port. The idle observation of each product ended with the auto power-off of this environment. The stock firmware powers down under the same conditions (details in the [validation record](docs/validation.md)). Menu-level interactive verification and the on-camera verification are not finished. Their results are pending in the [validation record](docs/validation.md). The on-camera conclusions come from user verification and will be updated before the release.

**Removal and release tooling**

- The macOS app is removed. This fork no longer provides Z8 Patch Builder. The app source in `macos/`, the guide `docs/macos-app.md`, the eight app screenshots, `resources/gui-catalog.json` and `tests/validate_gui_catalog.py` are deleted. Upstream v0.5.1 still publishes its own Mac app. This fork does not maintain an app of its own.
- The release toolkit manifest moves to schema 4. `resources/compiled.json` now pins the shutter sound unit like each other unit, and the manifest no longer has a separate `shuttersound_unit` section. `tools/build_release.py` drops the `--shutter-unit` option. The tool compiles the unit from source with the compiler that `--compiler` selects and compares each field with the pin. The pinned compiler is LLVM 19.1.7. The new `tools/check_release.py` accepts schema 4 only and rejects schema 3 and older archives. Use the toolchain of the matching old tag to check an old archive.

## [v0.5.1](https://github.com/XinmiaoZhao/NikonFirmwarePatch/releases/tag/v0.5.1) — N-RAW 3:2 修复 / N-RAW 3:2 fixes

2026-11-23 发布。以下变化相对于 v0.5.0，只涉及视频录制组；不含视频录制的 7 种组合与 v0.5.0 逐字节相同。

### 修复

- **4.1K 3:2 待机取景冻结。** 修复[问题 #57](https://github.com/XinmiaoZhao/NikonFirmwarePatch/issues/57)。N-RAW 3:2 选 4.1K 后，即使不开始录制，取景也可能在约十秒内卡死，开关机无响应，需取出电池；120p 下先变得极慢，重启后可能粉屏。原因是 AF 区域仍按 16:9 换算，算出的对焦矩形超出坐标范围。现在 4.1K 3:2 的 AF 区域按 3:2 换算。
- **4.1K 3:2 录制中触屏对焦卡顿。** 录制中在自动区域 AF 下触屏启动跟踪后，取景严重卡顿，按 REC 也不能恢复；120p 单点触屏会提示录制已终止。录制时的 AF 区域同样改为按 3:2 换算。
- **取景器回放 3:2 短片花屏。** 修复[问题 #34](https://github.com/XinmiaoZhao/NikonFirmwarePatch/issues/34)。在取景器中播放 N-RAW 3:2 短片时出现绿色和品红色错块，因为每帧比原厂回放缓冲的一格多 240 KiB。缓冲格加大到能放下 1280×848 的 3:2 画面，取景器回放保持满宽；后屏回放和普通 16:9 短片的显示不变。
- **3:2 自动区域 AF 绿框。** N-RAW 3:2 下自动区域 AF 的合焦绿框被拉高，行距也比普通视频大。现在单框高度与普通视频相同，各行按原厂照片模式的网格排列；反挤压倍率照常生效。

### 已知问题

- N-RAW 3:2 下，自动区域 AF 和对象跟踪 AF 可能不会启用画面最上、最下各一行对焦点，见[已知问题](docs/known-issues.md)。

### English

Released 2026-11-23. Changes are relative to v0.5.0 and affect only the video recording group; the seven selections without video recording are byte-identical to v0.5.0.

**Fixed**

- 4.1K 3:2 live view no longer freezes before recording ([issue #57](https://github.com/XinmiaoZhao/NikonFirmwarePatch/issues/57)). With N-RAW 3:2 at 4.1K, live view could lock up within about ten seconds even without recording, the power switch had no effect and the battery had to be removed; at 120p it first slowed to a crawl and could show a pink screen after a restart. The AF area was still converted as 16:9, so the focus rectangle fell outside its coordinate range. 4.1K 3:2 now converts the AF area as 3:2.
- Touch AF during 4.1K 3:2 recording no longer stalls live view. Starting tracking by touch in auto-area AF could slow live view severely, and REC did not recover it; a single-point touch at 120p could end the recording. Recording now uses the same 3:2 AF conversion.
- Playing an N-RAW 3:2 clip in the viewfinder no longer shows green and magenta blocks ([issue #34](https://github.com/XinmiaoZhao/NikonFirmwarePatch/issues/34)). Each frame was 240 KiB larger than one slot of the stock playback buffer. The slots now hold a 1280×848 3:2 frame, so viewfinder playback keeps its full width; monitor playback and ordinary 16:9 clips look as before.
- Auto-area AF in-focus boxes in N-RAW 3:2 are no longer stretched or spread out. Each box now has the height of an ordinary video box, and the rows follow the stock photo-mode grid; desqueeze factors still apply.

**Known issue**

- In N-RAW 3:2, auto-area AF and subject-tracking AF may not use the top and bottom rows of focus points; see [known issues](docs/known-issues.md).

## [v0.5.0](https://github.com/XinmiaoZhao/NikonFirmwarePatch/releases/tag/v0.5.0) — 四组补丁重新分组 / Regrouped feature set

2026-11-21 发布。以下变化相对于 v0.4.0。

### 新增

- **N-RAW 4.1K 3:2。** N-RAW 3:2 改为独立的视频文件类型“N-RAW 12位 3:2(NEV)”，带专用的 10 项画面尺寸列表和取景画幅标志。除原有 8.3K 30／25／24p 外，新增 4.1K（4128×2752）120／100／60／50／30／25／24p；4.1K 30／25／24p 由 8280×5520 全幅读出按 2:1 过采样。列表中的 `[FX 3:2]` 改为 `[FX]`。
- **SDR HEIF。** “色调模式”的 SDR 行可选 JPEG 或 HEIF，普通照片无需切换 HLG 即可保存 10 位 `.HIF`；照片菜单显示 SDR-J／SDR-H。颜色与同场 JPEG 一致，sRGB 与 Adobe RGB 均可用。
- **照片裁切比例。** “选择图像区域”新增 4:3、2.39:1 和 65:24（XPan），取景、JPEG／HEIF 与 NEF 均按比例裁切，L／M／S 各有对应尺寸。照片拍摄菜单、i 菜单和指定的 Fn 键（按住并转动拨盘）都可选择七种画幅。
- **Mac app。** 新增图形界面的 Z8 补丁构建器（Apple 芯片，macOS 14 或更高），内置同一版工具包，按顺序完成输入检查、构建、独立核验和读回校验，界面有简体中文、繁體中文和英文。见 Mac app 说明（`docs/macos-app.md`，本 fork 已删除这份文档）。

### 修改与修复

- **分组。** 构建选项改为 `video-recording`、`log-colour`、`still-photo-tools`、`raw-precapture`。原 `framing` 与 `video-quality` 合并为视频录制；原 `photo-tools` 拆为照片工具和 RAW 预拍，只装预拍时不再附带像素位移合成。v0.4.0 的组名会被拒绝。
- **像素位移页面。** 改用原厂菜单的按键、可点按底栏（MENU 取消／OK 确定）和字形宽度；左键与 MENU 一样返回，确认页取消回到列表，有损压缩的组提示“仅支持无损压缩”。合成引擎不变。
- **ProRes 文件类型帮助。** 装入视频录制组后，文件类型帮助页里的 ProRes 422 说明不再写 HQ，与菜单中的 ProRes 行一致。
- **高速画面捕捉的照片格式。** 在 C15、C30、C60、C120 中，压缩照片临时使用 JPEG，HEIF 禁用；C15/C30 中无损压缩选项禁用，保存的无损按高效率★记录。回到普通释放模式即恢复当前菜单库的偏好。
- **Adobe RGB JPEG。** 安装照片工具后，Adobe RGB 的 SDR JPEG 嵌入 Nikon Adobe RGB ICC，macOS 预览、小米相册等软件因此按 Adobe RGB 显示。
- **分发。** 工具包只收构建与核验所需的文件和文字说明，带十九份与源码匹配的编译单元。截图、色彩报告与数据和 macOS app 源码只留在仓库中。

### English

Released 2026-11-21. Changes are relative to v0.4.0.

**Added**

- N-RAW 3:2 is now its own movie file type, N-RAW 12-bit 3:2 (NEV), with a ten-entry frame size list and a separate live-view framing mark. Besides 8.3K 30/25/24p it adds 4.1K (4128×2752) at 120/100/60/50/30/25/24p; 4.1K 30/25/24p is oversampled 2:1 from the full 8280×5520 readout. `[FX 3:2]` in the list becomes `[FX]`.
- The SDR row of Tone mode chooses JPEG or HEIF, so ordinary photos can be saved as 10-bit `.HIF` without HLG; the photo menu shows SDR-J or SDR-H. Colours match a same-scene JPEG in sRGB and Adobe RGB.
- Choose image area adds 4:3, 2.39:1 and 65:24 (XPan). Live view, JPEG/HEIF and NEF are cropped, with matching L/M/S sizes. The photo shooting menu, the i menu and an assigned Fn button (hold and turn the dial) all offer the seven areas.
- Z8 Patch Builder, a Mac app for Apple silicon and macOS 14 or later, bundles the same toolkit and runs the input check, build, independent verification and read-back in one pass, in Simplified Chinese, Traditional Chinese and English. See the Mac app guide (`docs/macos-app.md`, deleted in this fork).

**Changed and fixed**

- Build options are now `video-recording`, `log-colour`, `still-photo-tools` and `raw-precapture`. `framing` and `video-quality` merge into video recording; `photo-tools` splits into the still-photo tools and RAW pre-capture, so pre-capture alone no longer brings pixel-shift merge. v0.4.0 group names are rejected.
- The pixel-shift page uses the stock menu keys, a tappable footer (MENU Cancel / OK) and stock glyph widths. The left key goes back like MENU, Cancel on the confirmation page returns to the list, and lossy groups show "Use lossless". The merge engine is unchanged.
- With video recording installed, the file type help describes ProRes 422 without HQ, matching the ProRes row in the menu.
- In C15, C30, C60 and C120, compressed photos use JPEG and HEIF is disabled; C15/C30 disable the lossless option and record a saved lossless setting as HE★. An ordinary release mode restores the active bank’s preferences.
- With the still-photo tools installed, Adobe RGB SDR JPEGs embed the Nikon Adobe RGB ICC profile, so apps such as macOS Preview and the Xiaomi gallery display them as Adobe RGB.
- The toolkit now carries only the files that build and verify firmware, plus the text guides, with nineteen matching compiled units. Screenshots, the colour report and its data and the macOS app source stay in the repository.

## [v0.4.1](https://github.com/GoldJohnKing/NikonFirmwarePatch/releases/tag/v0.4.1) — 自定义快门声与记录视频方向 / Custom shutter sound and video orientation

2026-11-15 发布，是本 fork（GoldJohnKing/NikonFirmwarePatch）的第一版，基于上游 [XinmiaoZhao/NikonFirmwarePatch](https://github.com/XinmiaoZhao/NikonFirmwarePatch) v0.4.0。新增自定义快门声叠加（`shutter_sound.py`）与第五个构建选项 `video-orientation`，非空组合由 15 种增至 31 种。工具包预编译单元由九份增至十一份：八份复用上游 v0.4.0 发布包中的字节，上游公共单元 shared 的扩展、video-orientation 单元与 shuttersound 单元由本 fork 以 LLVM 19.1.7 编译钉定；因 shared 单元扩展，同样四组组合在本 fork 产出的固件字节与上游 v0.4.0 不同。

### 新增

- **自定义快门声（叠加构建）。** 新增 `shutter_sound.py`：在功能组任意非空组合（含第五组 `video-orientation`，非空组合共 31 种）或 `--shutter-sound-only` 版本戳基底之上叠加自定义快门声，产出模块 2 变长的完整更新包。原厂 A–E 声音保留；菜单快门音类型新增 Load WAV from card 行，选中显示 CUS，选择保存于卡内 `M2SND0.CFG`/`M2SND1.CFG`。移植自 PIPA12344/z8-card-wav（GPL-3.0-or-later，上游 s3lemming/z9-firmware-patch，见 NOTICE）。选择器标签 ID 使用 0xD00–0xD14，与功能组字符串表不相交（`tests/test_shuttersound_ids.py` 守护，覆盖五组）；双次读取确认、有限重试与暂存 IO 始终启用。零槽单元以源码提交，`resources/shuttersound.json` 钉配方，`--code-source source` 以 LLVM 19.1.7 逐字节复现钉定单元，预编译单元随 Release 工具包分发；功能基底始终用评审过的预编译单元，`patch.py`/`verify.py`/配方体系零改动。每次构建后独立核验：容器回读、从原厂输入全量重建、库存前缀窗口审计与身份字段。离线验证：32 种选择全矩阵 + 源码/预编译等价 + 7 项负控全部通过；上游 27+13 项 ARM 回归通过。全部功能（四组 + 自定义快门声）完整实机验证通过，见 `docs/custom-shutter-sound.md`。

- **第五组构建选项 `video-orientation`（记录视频方向）。** 视频拍摄菜单新增“记录视频方向”行（标题逐字对齐经用户确认的 36 语言表，取值复用原厂开／关文案，以原厂布尔开关样式渲染），插入在“图像区域”之前，按视频拍摄菜单库 A–D 保存，默认开。开启时相机锁定持机姿态：两个方向的竖拍与 180° 倒置在开录时刻采样，并把 QuickTime tkhd 显示矩阵（旋转元数据）写入录像容器；横拍不写入矩阵，与原厂一致。同一段录像的全部容器构建（断电恢复快照、同录代理、终稿）携带同一标记；锁存在录像收尾时清除，回放与传送分析不复用过期姿态。写入经由相机唯一的视频封装路径，覆盖全部录像格式——MP4（H.264）、H.265、ProRes 422 HQ、ProRes RAW 与 N-RAW（含同录代理 MP4）；其中 8-bit 格式（H.264 8-bit、H.265 8-bit）由停录后启动的交付写者写入，在停录瞬间采样（见已知问题）。关闭或横拍时容器与原厂输出逐字节一致；不选择该组的构建菜单保持原厂行集。断电后各菜单库回到默认“开”（与 H.265 档位同一类会话语义）。非空组合增至 31 种并冻结全部配方；单元测试、`verify.py` 与全系统仿真引导／菜单回归通过；实机验证：菜单行为与已发布的 H.265 档位完全一致，相机录制的全部格式逐握持验证旋转标记正确（全部文件经 ffprobe 核验）。此组随本 fork 的 v0.4.1 发布。

### English

Released 2026-11-15, the first release of this fork (GoldJohnKing/NikonFirmwarePatch), built on top of upstream [XinmiaoZhao/NikonFirmwarePatch](https://github.com/XinmiaoZhao/NikonFirmwarePatch) v0.4.0. It adds the custom shutter sound overlay (`shutter_sound.py`) and a fifth build group, `video-orientation`; nonempty combinations grow from 15 to 31. The toolkit grows from nine to eleven precompiled units: eight reuse the bytes from the upstream v0.4.0 release, and the extended upstream common unit `shared`, the `video-orientation` unit and the `shuttersound` unit are compiled and pinned in this fork with LLVM 19.1.7; because `shared` is extended, the same four-group combination now builds firmware bytes that differ from upstream v0.4.0.

**Added**

- `shutter_sound.py` layers a custom shutter sound on any combination of the feature groups (including the fifth, `video-orientation`) or a version-stamped stock base via `--shutter-sound-only`, and repacks the container with the longer module 2. Ported from PIPA12344/z8-card-wav (GPL-3.0-or-later; Z9 ancestor s3lemming/z9-firmware-patch). Picker label IDs occupy 0xD00–0xD14, disjoint from the feature string tables, with unconditional confirmation, retry and staged IO. The zero-slot unit ships as source with the recipe pinned in `resources/shuttersound.json`; source builds byte-match the pinned unit under LLVM 19.1.7 and prebuilt units follow the Release toolkit policy. Every build is independently verified (container roundtrip, full rebuild from the stock input, window audit, identity checks). The 32-selection offline matrix, source/prebuilt parity and seven negative controls pass; upstream ARM suites pass. The four feature groups plus the custom shutter sound passed complete on-camera verification; see `docs/custom-shutter-sound.md`.
- A fifth build group, `video-orientation` (record video orientation), new in this fork's v0.4.1. It inserts a "Record video orientation" row before "Image area" in the video shooting menu -- titles verbatim from the user-confirmed 36-language table, values rendered through the camera's own boolean switch with its localized On/Off texts -- stored per movie shooting bank A-D and defaulting to On. When On, the camera locks its grip orientation: both portrait directions and 180-degree upside-down are sampled at recording start and written into the movie container as a QuickTime tkhd display matrix (rotation metadata); landscape writes no matrix, exactly like stock. Every container build of one clip -- crash-recovery snapshots, a simultaneous proxy writer and the final build -- carries the same mark, and the latch clears when the clip ends, so playback or transfer analysis can never reuse a stale pose. The write goes through the camera's single muxing path and covers every recorded format -- MP4 (H.264), H.265, ProRes 422 HQ, ProRes RAW and N-RAW, including simultaneous proxy MP4s; the 8-bit formats (H.264 8-bit, H.265 8-bit) are written by a delivery writer that starts right after the recording stops and sample at that moment (see known issues). When Off, or when recording in landscape, the container is byte-identical to stock, and builds without this group keep the stock menu rows. A power cycle returns every bank to the default On, the same session semantics as the H.265 tier. Nonempty combinations grow to 31 with all recipes frozen; the unit suite, `verify.py` and the full-system emulator boot/menu regression pass. On the camera, the menu behaviour matches the shipped H.265 tier exactly, and every format the camera records is verified per grip, with every file checked through ffprobe.

## [v0.4.0](https://github.com/XinmiaoZhao/NikonFirmwarePatch/releases/tag/v0.4.0) — 四组补丁 / Four feature groups

2026-11-10 发布。以下变化相对于上一公开功能系列 v0.3.0／v0.3.0-r1。v0.4.0 的源码、九份预编译补丁单元和固件补丁与预发布版 v0.4.0-rc.2 相同，只更新版本标注和下载链接；RC2 补全了 README 使用说明、致谢和模拟器截图，固件补丁与 RC1 相同。

### 新增

- **构建选项。** 可独立选择画幅、视频品质、Log 色彩和照片工具，或从原厂 C 3.11 一次构建任意非空组合，共 15 种。分别使用 `framing`、`video-quality`、`log-colour`、`photo-tools`；原来的四个 CLI 名称仅适用于对应旧工具包。
- **反挤压监看。** 画幅组新增关闭及 1.25× 至 2.00× 共七种校正倍率；按视频菜单库保存，用于取景、放大导航和回放，录像保留原始像素比例。开放门和 N-RAW 四档画质仍归同一组。
- **H.265 码率。** 视频品质组提供原厂标称码率的 100%、60%、45%、30%、20%，菜单可显示当前模式的目标 Mbps。100% 使用星标。ProRes 的 HQ／422／LT／Proxy 继续按菜单库保存，新增 HQ 星标。
- **Log 录像与监看。** 视频菜单可选 N-Log／BT.2020、S-Log3／S-Gamut3.Cine、Log3G10／REDWideGamutRGB。两种新增 Log 使用实拍标定的线性矩阵与色度补偿，具有对应的图标、片段名称和显示辅助。
- **DX RAW 预拍。** 照片工具扩展 C15/C30 的 DX 输出，保留完整 DX 预览，并按所选画质写出 RAW 或 RAW+JPEG。FX 和 DX 的无损选项在预拍时回退为 HE★。
- **后期与复核。** 增加中英文色彩报告、实拍／模拟色差图、两套机内监看表的来源、Resolve／Final Cut Pro 输入设置，以及供后期使用的 65³ F LUT。

### 修改与修复

- **像素位移组识别。** 修复[问题 #17](https://github.com/XinmiaoZhao/NikonFirmwarePatch/issues/17)。扫描器按文件类型、卡槽、文件夹和起始编号分别读取组身份；过去从 0001、2049 等之外的编号起拍时，完整组可能在列表中消失。现在无需重置文件编号，同一文件夹连续多组、跨 DSC_9999 边界和副卡组也可识别。常规完整性、曝光及位移检查仍然生效。
- **N-RAW 代理回放。** 详情页名称与显示辅助根据片段自己的 Log 名称选择。机身实测覆盖旧录与新录素材；回取景时恢复录像菜单选择。保留 RAW 本体的原厂色调分类，便于后期按 RAW 解码。
- **显示几何。** 反挤压状态下同步调整 AF 框、亮起的 AF 点与触控映射。影片回放按当前反挤压倍率显示。
- **视频菜单与编码。** ProRes 和 H.265 的星标按格式分流；离开 H.265 模式时，码率行显示百分比。调整 H.265 保护计时，避免部分 4K50/60 模式选 60% 后意外变成全帧内编码。
- **组合与分发。** 四组共享菜单布局、语言资源及菜单库字段复制。完整 toolkit 提供九份与源码匹配的编译单元。Windows CI 使用经哈希验证的发行 ZIP 构建固件，并将全选输出与提供的参考哈希比较。

### English

Released 2026-11-10. Changes are relative to the previous public series, v0.3.0/v0.3.0-r1. The source, nine compiled patch units and firmware patches of v0.4.0 match pre-release v0.4.0-rc.2; only version labels and download links changed.

**Added**

- Choose any of four build groups from stock Z8 C 3.11. The CLI supports all 15 nonempty combinations and has an interactive selection mode.
- Framing adds seven anamorphic desqueeze factors (1.25× through 2.00×) plus Off. The factor follows the movie bank in live view and is selectable for playback. Open gate and the four N-RAW quality tiers stay together.
- Video quality adds five H.265 bitrate targets (100/60/45/30/20%) and a displayed target in Mbps. The highest H.265 setting and ProRes HQ have format-specific stars.
- Select N-Log, S-Log3 or Log3G10 in the recording menu. Both new Log modes have calibrated recording matrices, chroma compensation, clip labels, icons and dedicated monitoring transforms.
- C15/C30 RAW pre-capture supports DX geometry and previews as well as FX. Lossless selection produces HE★ in pre-capture.
- The bilingual colour report, measurements, control simulations, grading instructions and optional 65³ F LUT document the capture-to-post workflow.

**Changed and fixed**

- Pixel-shift group discovery now checks the fields in the burst-start word individually. Complete groups can start at any file number, share a folder, roll over DSC_9999 or reside on the secondary card. This fixes the empty-list symptom in [issue #17](https://github.com/XinmiaoZhao/NikonFirmwarePatch/issues/17).
- N-RAW proxy playback selects the label and assist transform from the clip’s own Log name. The tester confirmed both on existing and new recordings. Returning to live view restores the recording selection.
- Desqueeze adjusts lit AF points, AF overlays and touch mapping. ProRes and H.265 share icon resources while keeping format-specific indicators and independent saved settings.
- The H.265 row shows a percentage outside H.265 mode. A protection-timer correction prevents an unintended all-intra pattern in certain 4K50/60 modes at the 60% setting.
- The toolkit bundles nine reviewed compiled units. Windows CI downloads and verifies the release ZIP before building and checking the reference full-selection firmware. RC2 restores the bilingual setup and recovery guidance, contributor credits and emulator gallery; its firmware patches match RC1.

## [v0.3.0-r1](https://github.com/XinmiaoZhao/NikonFirmwarePatch/releases/tag/v0.3.0-r1) — 2026-10-29

- v0.3.0 的第一次主机工具修订，修复 [issue #12](https://github.com/XinmiaoZhao/NikonFirmwarePatch/issues/12)：Windows 的反斜杠路径被误判为源码不匹配。
- 源码身份键统一为 `/`；仍逐字节校验源码与预编译补丁，不改变哈希要求。
- 加入 Windows／POSIX 路径回归、缺失与损坏文件负控，以及 Windows 默认预编译构建检查。
- 四份补丁机器码、15 种组合配方、原厂 C 3.11 输入要求及机内功能均与 v0.3.0 相同。原 v0.3.0 标签与附件保持不变。

English: first host-tool revision of v0.3.0. Fixes Windows source-path comparison by using forward-slash manifest keys, while preserving exact byte/hash checks. Adds cross-platform path regression, integrity negative controls and Windows prebuilt CLI checks. Firmware code, all 15 recipes and the required C 3.11 input are unchanged; the original v0.3.0 tag and assets are retained.

## [v0.3.0](https://github.com/XinmiaoZhao/NikonFirmwarePatch/releases/tag/v0.3.0) — 2026-10-29

- 新增机内像素位移组浏览、选择与 NEFX 合成，支持 4／8／16／32 张无损 NEF 组。
- 新增 FX 3:2 N-RAW 开放门，支持 8.3K 30／25／24p。
- 新增 N-RAW Fine／Basic，形成 High／Fine／Normal／Basic 四档，并提供相应菜单、文件标识与剩余录制时间估算。
- 四个功能选项可独立选择，共 15 种非空组合；ProRes 可与“开放门＋N-RAW”分别构建。
- 改进 RAW 预拍剩余张数：计入 NEF，并随 RAW 压缩、JPEG 档位及 ★ 设置刷新。
- 改进 RAW 预拍的登记拒绝处理：只尝试 JPEG 回退，不再绕过数据库直接写 NEF；后续帧可继续尝试正常 NEF 写入。停止文件机制仍保留。

English: adds in-camera pixel-shift merging, FX 3:2 N-RAW at 8.3K 30/25/24p, four N-RAW quality tiers, and independent selection of four features. Improves pre-capture remaining counts and database-refusal handling; the stop-file mechanism remains in use.

## [v0.2.0](https://github.com/XinmiaoZhao/NikonFirmwarePatch/releases/tag/v0.2.0)

- RAW 连拍／预拍新增 HE★，可在机内“RAW 记录”选择 HE／HE★。
- 移除对 `Z8PRE.CFG` 的依赖，直接使用机内设置；旧配置文件不再读取。
- QUAL／f2、i 菜单和取景画质标识使用普通“画质”设置。
- 完善双卡备份及 RAW／JPEG 分卡规则，每帧使用提交时的主卡槽和副卡槽设置。
- 保留 ProRes 四档与菜单库分别保存功能。

English: adds HE★ RAW capture, removes the CFG dependency, aligns quality controls/displays with the ordinary menu, and extends dual-card routing using the settings stored when each frame is submitted.

## [v0.1.0](https://github.com/XinmiaoZhao/NikonFirmwarePatch/releases/tag/v0.1.0)

- 首次公开面向官方 Nikon Z8 C 3.11 的补丁构建工具。
- 提供 ProRes HQ／Standard／LT／Proxy，支持按拍摄菜单库分别保存。
- 提供 C15／C30 HE RAW 连拍与预拍，使用普通画质菜单选择 RAW／RAW+JPEG／JPEG；NEF 带整幅预览并支持机内回放。
- ProRes 与 RAW 预拍可单独或组合构建。
- 提供源码、预编译补丁工具包和独立固件核验工具。

English: first public release for official Z8 C 3.11, with four ProRes grades, per-bank settings, C15/C30 HE RAW/pre-capture, selectable feature combinations, precompiled patch distribution and independent output verification.
