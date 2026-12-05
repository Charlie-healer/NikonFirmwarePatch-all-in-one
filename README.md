# NikonFirmwarePatch — Nikon Z8 功能扩展

[简体中文](#简体中文) · [English](#english) · [功能预览 / Preview](#功能预览--feature-preview) · [介绍视频 / Intro video](https://www.bilibili.com/video/BV1siygzeEDW/) · [Changelog](CHANGELOG.md)

## 功能预览 / Feature preview

英文模拟器菜单，点击可查看原图。Select a panel to view the original emulator screenshot.

| **N-RAW 3:2 文件类型 / N-RAW 3:2 file type** | **N-RAW 3:2 画面尺寸 / N-RAW 3:2 frame sizes** | **N-RAW 四档 / N-RAW quality tiers** |
|---|---|---|
| <a href="docs/images/video-file-type-nraw32.png"><img src="docs/images/video-file-type-nraw32.png" width="240" alt="N-RAW 3:2 文件类型 / N-RAW 3:2 file type" /></a> | <a href="docs/images/opengate-frame-rates.png"><img src="docs/images/opengate-frame-rates.png" width="240" alt="N-RAW 3:2 画面尺寸 / N-RAW 3:2 frame sizes" /></a> | <a href="docs/images/nraw-quality-tiers.png"><img src="docs/images/nraw-quality-tiers.png" width="240" alt="N-RAW 四档 / N-RAW quality tiers" /></a> |
| **ProRes 画质 / ProRes quality** | **H.265 码率 / H.265 bitrate** | **视频菜单取值 / Saved video settings** |
| <a href="docs/images/prores-quality-options.png"><img src="docs/images/prores-quality-options.png" width="240" alt="ProRes 画质 / ProRes quality" /></a> | <a href="docs/images/h265-bitrate.png"><img src="docs/images/h265-bitrate.png" width="240" alt="H.265 码率 / H.265 bitrate" /></a> | <a href="docs/images/video-menu-values.png"><img src="docs/images/video-menu-values.png" width="240" alt="视频菜单取值 / Saved video settings" /></a> |
| **Log 与色域 / Log and gamut** | **反挤压倍率 / Desqueeze factor** | **SDR HEIF 色调模式 / Tone mode with SDR HEIF** |
| <a href="docs/images/log-settings.png"><img src="docs/images/log-settings.png" width="240" alt="Log 与色域 / Log and gamut" /></a> | <a href="docs/images/desqueeze-options.png"><img src="docs/images/desqueeze-options.png" width="240" alt="反挤压倍率 / Desqueeze factor" /></a> | <a href="docs/images/tone-mode-heif.png"><img src="docs/images/tone-mode-heif.png" width="240" alt="SDR HEIF 色调模式 / Tone mode with SDR HEIF" /></a> |
| **SDR 文件格式 / SDR file format** | **照片裁切比例 / Still crop ratios** | **照片菜单取值 / Saved photo settings** |
| <a href="docs/images/sdr-heif-format.png"><img src="docs/images/sdr-heif-format.png" width="240" alt="SDR 文件格式 / SDR file format" /></a> | <a href="docs/images/image-area-crops.png"><img src="docs/images/image-area-crops.png" width="240" alt="照片裁切比例 / Still crop ratios" /></a> | <a href="docs/images/photo-menu-values.png"><img src="docs/images/photo-menu-values.png" width="240" alt="照片菜单取值 / Saved photo settings" /></a> |

## 简体中文

Nikon Z8 C 3.11 实验补丁的离线构建工具。本仓库是 fork（GoldJohnKing/NikonFirmwarePatch），下一版未发布，将基于上游 XinmiaoZhao/NikonFirmwarePatch [v0.5.1](https://github.com/XinmiaoZhao/NikonFirmwarePatch/releases/tag/v0.5.1)。提供七个功能组，它们是一个产品，只有七组全选这一种组合，一条命令构建全部功能。上游 v0.5.0 与 v0.5.1 的全部功能在本版可用，包括 N-RAW 4.1K 3:2（最高 120p）、SDR HEIF、三种照片裁切比例，以及 v0.5.1 的 N-RAW 3:2 修复（取景冻结、录制中触屏对焦卡顿、取景器回放花屏，见[更新日志](CHANGELOG.md)）；fork 另有第五组 `video-orientation`（[记录视频方向](docs/video-orientation.md)）、第六组 `custom-shutter-sound`（[自定义快门声](docs/custom-shutter-sound.md)）和第七组 `sp-af`（[SP 单点 AF 拍摄对象侦测](docs/sp-af.md)）。[下载工具包与校验清单](https://github.com/GoldJohnKing/NikonFirmwarePatch/releases)。

**使用风险。** 这是实验固件，构建或安装可能造成数据丢失、卡损坏或相机故障。离线检查不等于实机安全保证，请勿用于不可替代的工作。无担保及责任条款见 [LICENSE](LICENSE) 和 [NOTICE](NOTICE.md)。

| 功能组 | 功能 |
|---|---|
| `video-recording` | N-RAW 12位 3:2（8.3K 30／25／24p，4.1K 120p 至 24p）、N-RAW 四档、反挤压显示、ProRes HQ／422／LT／Proxy 及 HQ 星标、H.265 五档码率 |
| `log-colour` | Log 菜单选择 N-Log／BT.2020、S-Log3／S-Gamut3.Cine、Log3G10／REDWideGamutRGB，含标签、图标和显示辅助 |
| `still-photo-tools` | SDR HEIF（10 位 `.HIF`）、4:3／2.39:1／65:24 照片裁切、机内像素位移合成 |
| `raw-precapture` | C15/C30 RAW 预拍（FX/DX，HE／HE★，画质沿用普通菜单） |
| `video-orientation` | 视频拍摄菜单新增“记录视频方向”行：录像锁存竖拍／倒置姿态并把旋转元数据写入录像容器；按视频拍摄菜单库保存，默认开 |
| `custom-shutter-sound` | 自定义快门声：设定菜单的快门音类型新增 Load WAV from card 行，从卡导入 WAV，外层类型显示 CUS。原厂 A 到 E 声音保留 |
| `sp-af` | SP 单点 AF 拍摄对象侦测：照片拍摄菜单 A a16 之后新增逐类型开关的勾选页，单点 AF 取景出现拍摄对象检测框，与原厂 AF 框共存 |

N-RAW 3:2 是单独的视频文件类型，ProRes 与 H.265 仍为 16:9；反挤压可关闭。SDR HEIF 与新增画幅用于普通照片。SDR HEIF 的写法针对 macOS、iPhone、Windows 11 照片和小米相册做了适配，见 [SDR HEIF 兼容性](docs/sdr-heif.md#兼容性)；新增画幅在照片菜单、i 菜单和指定的 Fn 键中均可选择。C15 至 C120 的压缩照片使用 JPEG，C15/C30 预拍沿用原有 FX/DX 和 NEF／JPEG 输出。像素位移合成需要完整的 FX 无损 NEF 组，预拍输出不适用。Log 录像使用经实拍标定的矩阵与常量 Cpxs；S-Log3 沿用原厂截零，Log3G10 录像不含 RED 的 F 映射。记录视频方向断电后回到默认“开”，采样时机因视频格式而异，见[记录视频方向指南](docs/video-orientation.md)。SP 单点 AF 拍摄对象侦测在照片拍摄菜单 A 提供按拍摄对象类型逐项开关的勾选页，单点 AF 取景出现拍摄对象检测框并与原厂 AF 框共存，勾选立即生效并持久保存，见[SP 拍摄对象侦测指南](docs/sp-af.md)。刷入其他固件之前，请先把照片的图像区域改回 FX。

七个功能组只有七组全选这一种组合，不再提供子集构建，`patch.py` 也没有选择功能组的参数。本 fork v0.4.1 的 `framing / video-quality / photo-tools`、上游 v0.4.0 及更早的 `prores / precapture / pixelshift / opengate-nraw` 都是旧组名，当前 CLI 不接受任何组名。新旧组的对应见[七组说明](docs/feature-groups.md)。需要复现旧包时使用对应旧发布源码与工具包。

### 获取固件与工具包

从 [GitHub Releases](https://github.com/GoldJohnKing/NikonFirmwarePatch/releases) 下载 toolkit ZIP 与 `SHA256SUMS.txt`，核对后解压；本版发布前，两个附件都不会出现。本 fork 的发布附件只有这两个文件。工具包含有构建和核验固件所需的全部文件，即源码、配方、测试和二十八个经审阅的预编译补丁单元：十八份复用上游 v0.5.1 发布工具包中的字节；其余十份（shared 的合并扩展、video-orientation、shuttersound、open-gate fixes 与六个 spaf 单元）由本 fork 以 LLVM 19.1.7 编译钉定，其中 open-gate fixes 单元把上游的 `.org` 布局改写为字节等价的 `.space` 填充以符合本仓库的地址耦合铁律。后期 F LUT 不作为发布附件，留在仓库 `luts/` 目录，可从 Git 克隆或 Source code 归档取得；本 fork 不发布 Mac app，上游 v0.5.1 的 DMG 见其发布页。截图和色彩报告同样只在仓库中。GitHub 自动生成的 Source code 归档和 Git 克隆不带预编译单元。工具源码、预编译单元及配方须来自同一版。

请自行取得 [Z8 C 3.11 原厂固件](https://web.archive.org/web/20260921081340id_/https://download.nikonimglib.com/archive8/wP5Vr003qbpC07ibhJ666rmRfF47/Z_8_0311.bin)，并遵守尼康的许可条款。尼康已撤下 C 3.11 的说明页和下载链接，现在只提供 C 3.12；上面的链接是 Internet Archive（Wayback Machine）保存的尼康原始下载，原说明页及其许可条款见[原说明页的 Wayback 快照](https://web.archive.org/web/20260920232234/https://downloadcenter.nikonimglib.com/en/download/fw/606.html)。文件从哪里取得都可以，工具会先核对下面的长度和 SHA-256。背景见 [issue #11](https://github.com/XinmiaoZhao/NikonFirmwarePatch/issues/11)。

### 构建与核验

输入必须是用户自行取得的**完整原厂 Z8 C 3.11** `Z_8_0311.bin`，99,051,117 字节，SHA-256：

```text
d67413c2ede6b9ce8887175f20700bd9fbad2a973a4820968c45503d15d80d96
```

不支持 C 3.12，不接受已经打补丁的固件。仓库不包含原厂固件、相机素材或运行库。工具只生成本地文件，不访问存储卡、不更新相机。

需要 Python 3.10+。从解压的工具包目录操作。macOS／Linux 建立虚拟环境：

```sh
python3 -m venv .venv
source .venv/bin/activate
```

Windows PowerShell 可用以下命令（示例选择 Python 3.12）：

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

激活后安装工具包固定的依赖：

```sh
python -m pip install -r requirements.txt
```

检查输入：

```sh
python patch.py Z_8_0311.bin --check
```

以下命令使用工具包的默认预编译模式。直接从 Git 源码构建时，在构建命令末尾加 `--code-source source --compiler clang`；上游复用的十八份单元钉定于 Apple clang 21.0.0（clang-2100.1.1.101），本 fork 编译的十份单元（shared 扩展、video-orientation、shuttersound、open-gate fixes 与六个 spaf 单元）钉定于 LLVM 19.1.7。其他编译器同样必须产生钉定的字节、符号与入口地址。缺少或损坏预编译单元时工具会停止。

```sh
# 构建全部七组，版本号用于标识本次输出。
python patch.py Z_8_0311.bin --version 04.47 --tag p0 --output build/all
# 构建减 video-orientation 的形态（fenestra 整合基底，普通用户不需要）：
python patch.py Z_8_0311.bin --without-video-orientation --version 04.47 --tag p0 --output build/base
# 七组全选的构建哈希记录见 docs/validation.md（原生门禁构建 04.47.n1）；回归参考
# 默认值仍是六组时代的 04.47.p0，发布裁定后随七组参考更新。本 fork 扩展了 shared 单元，
# 产出字节与上游 v0.5.1 公布的参考值不同。
```

`--without-video-orientation` 是命令行上唯一的形态选择，构建减 `video-orientation` 的形态：其余各组照常安装，模块 2 保持原厂长度，共享菜单、字符串表和 loader 相应不再带该组，配方另有一份冻结档案。公开产品的主形态仍是七组全选，这个选择不恢复任何其他子集构建，也不是公开产品的第二种组合；它是 fenestra 整合的基底形态，日常构建不需要它，详见[七组说明](docs/feature-groups.md)。

`patch.py` 没有 `--features` 和 `--interactive` 参数，传入时命令报错退出。自定义快门声是七组之一，随同一次构建安装，WAV 要求与行为见[自定义快门声指南](docs/custom-shutter-sound.md)。

构建输出为 `.bin`、`manifest.json` 和 `SHA256SUMS.txt`。输出目录必须不存在；输入原件不会被覆盖。本页各命令统一用 04.47 演示。不同版本或标签的构建可能使用相同文件名，保留各自的输出目录，按 manifest 中的身份和 SHA-256 区分。实际上机时建议给不同内容分配不同身份。`00.xx.t0` 仅用于离线测试，不能作为上机包。

独立核验示例：

```sh
python verify.py Z_8_0311.bin build/all/Z_8_0447.bin --version 04.47 --tag p0
```

`verify.py` 不导入构建器，独立检查封装、输入身份、补丁窗口和未改字节，并检查共享菜单、分组可见性、字符串边界与初始化状态。它不能证明相机上的硬件行为。

版本格式为 `NN.NN`，内部 tag 为一个小写字母加一位数字。Z8 支持降级或同版本重刷；恢复时使用此前能正常工作的完整固件包。工具不能读取当前机身版本。每次均从原厂输入构建，以新目录接收输出。

### 功能说明与验证

- [七组结构与迁移](docs/feature-groups.md)
- [N-RAW 3:2 与 N-RAW 四档](docs/opengate-nraw.md)、[反挤压](docs/anamorphic.md)
- [ProRes](docs/prores.md)、[H.265](docs/h265.md)、[记录视频方向](docs/video-orientation.md)
- [Log 设置与后期流程](docs/log-colour.md)、[色彩报告：中文](docs/log-colour-report.md)／[English](docs/log-colour-report.en.md)、[后期 F LUT](luts/README.md)
- [SDR HEIF](docs/sdr-heif.md)、[照片裁切比例](docs/photo-crop.md)、[像素位移合成](docs/pixelshift.md)
- [RAW 预拍](docs/raw-precapture.md)、[自定义快门声](docs/custom-shutter-sound.md)、[SP 拍摄对象侦测](docs/sp-af.md)
- [当前验证](docs/validation.md)、[已知问题](docs/known-issues.md)、[更新日志](CHANGELOG.md)

[发布包内容和验证流程](docs/releases.md)列出维护者回归命令；构建回归可运行 `python tests/validate_combinations.py --stock /path/to/Z_8_0311.bin --report build/combinations.json`，需要 PATH 上有审阅过的源码编译器（默认 `clang`）。

若发现 `Z8PRESTP.BIN` 或预期 RAW 却只写出 JPEG，请停止连拍、等待写入结束，并保留两张卡上的文件。即使空的同名停止文件也会生效。见[停止文件指南](docs/stop-file.md)。

### 色彩测试与后期 LUT

[中文版色彩报告](docs/log-colour-report.md)与[英文版](docs/log-colour-report.en.md)分别展示当前录像与同场 N-RAW 的实拍色差，以及简化矩阵、原厂色相表和恒等 Cpxs 的模拟偏色。当前后期操作见 [Log 设置与 Resolve／FCP 流程](docs/log-colour.md)：明确指定输入色域与曲线，检查自动识别，并避免重复转换。

[65³ 后期 F LUT](luts/README.md)以 RWG／Log3G10 输入和输出，给当前无 F 素材近似补上 RED 解码 N-RAW 时引入的饱和度映射，再接显示变换。LUT、生成脚本和独立数值核验随仓库提供，本 fork 不单独发布 LUT 附件。

源码和自编译补丁采用 GPL-3.0-only。Nikon 固件适用其原有许可。本项目与 Nikon 无隶属关系。见 [LICENSE](LICENSE)、[NOTICE](NOTICE.md)。

## English

This offline toolkit builds experimental patches for the original Nikon Z8 C 3.11 firmware. This repository is a fork (GoldJohnKing/NikonFirmwarePatch). The next release is unpublished and will be built on upstream XinmiaoZhao/NikonFirmwarePatch [v0.5.1](https://github.com/XinmiaoZhao/NikonFirmwarePatch/releases/tag/v0.5.1). It provides seven feature groups. The seven groups are one product with one combination, all seven together, and one command builds every feature. Everything in upstream v0.5.0 and v0.5.1 is available here, including N-RAW 4.1K 3:2 up to 120p, SDR HEIF, three still crop ratios, and the v0.5.1 N-RAW 3:2 fixes (live-view freeze, touch-AF stalls during recording, viewfinder playback corruption; see the [changelog](CHANGELOG.md)). The fork adds the fifth build group `video-orientation` ([record video orientation](docs/video-orientation.md)), the sixth build group `custom-shutter-sound` ([custom shutter sound](docs/custom-shutter-sound.md)) and the seventh build group `sp-af` ([SP single-point AF subject detection](docs/sp-af.md#english)). [Download the toolkit and checksums](https://github.com/GoldJohnKing/NikonFirmwarePatch/releases).

**Risk of use.** Building or installing experimental firmware can cause data loss, card corruption or camera malfunction. Offline checks cannot guarantee safe operation on a camera. Avoid using experimental firmware for irreplaceable work. See the warranty and liability terms in [LICENSE](LICENSE) and [NOTICE](NOTICE.md).

| Feature group | Included features |
|---|---|
| `video-recording` | N-RAW 12-bit 3:2 (8.3K 30/25/24p, 4.1K 120p to 24p), four N-RAW tiers, anamorphic desqueeze, ProRes HQ/422/LT/Proxy with an HQ star, five H.265 bitrates |
| `log-colour` | N-Log / BT.2020, S-Log3 / S-Gamut3.Cine or Log3G10 / REDWideGamutRGB, with labels, icons and view assist |
| `still-photo-tools` | SDR HEIF (10-bit `.HIF`), 4:3 / 2.39:1 / 65:24 still crops and in-camera pixel-shift merge |
| `raw-precapture` | C15/C30 RAW pre-capture in FX/DX with HE/HE★, using the ordinary quality menu |
| `video-orientation` | New "Record video orientation" row in the movie menu: latches a portrait or upside-down pose while recording and writes rotation metadata into the recorded containers; saved per movie bank, default On |
| `custom-shutter-sound` | Custom shutter sound: a new Load WAV from card row in the shutter sound type of the Setup menu imports WAV files from the card, and the outer type shows CUS; the stock A to E sounds remain |
| `sp-af` | SP single-point AF subject detection: a checkbox page after a16 of photo shooting menu A, one toggle per subject type, and a subject-detection frame that coexists with the stock AF frame in single-point AF |

N-RAW 3:2 is a separate movie file type; ProRes and H.265 stay 16:9, and desqueeze can be turned off. SDR HEIF and the added image areas apply to ordinary photos. SDR HEIF is written to display correctly in macOS, iPhone, Windows 11 Photos and the Xiaomi gallery; see [SDR HEIF compatibility](docs/sdr-heif.md#compatibility). The added areas are available in the photo menu, the i menu and an assigned Fn button. C15 through C120 use JPEG for compressed photos, and C15/C30 pre-capture keeps its FX/DX and NEF/JPEG output. Pixel-shift merging requires a complete group of lossless FX NEFs, which excludes pre-capture output. Log recording uses camera-calibrated matrices and constant chroma compensation (Cpxs). S-Log3 retains stock clipping at zero; Log3G10 recording omits RED’s F mapping. Record video orientation returns to the default On after a power cycle, and its sampling moment depends on the video format; see the [video-orientation guide](docs/video-orientation.md). SP single-point AF subject detection adds a per-subject-type checkbox page to photo shooting menu A, shows a subject-detection frame alongside the stock AF frame in single-point AF, and applies each toggle at once and persistently; see the [SP subject-detection guide](docs/sp-af.md#english). Return the photo image area to FX before installing other firmware.

The seven feature groups have one combination, all seven together. Subset builds are gone, and `patch.py` has no option that selects groups. This fork's v0.4.1 names `framing / video-quality / photo-tools` and the upstream v0.4.0 and earlier names `prores / precapture / pixelshift / opengate-nraw` are old group names. The current CLI accepts no group name. [The group guide](docs/feature-groups.md#english) maps old groups to new ones. To reproduce an earlier package, use that release’s source and toolkit.

### Get the firmware and toolkit

Download the toolkit ZIP and `SHA256SUMS.txt` from [GitHub Releases](https://github.com/GoldJohnKing/NikonFirmwarePatch/releases) and check them against each other; before this release is published, neither asset is available. These two files are the fork's only release assets. The toolkit holds everything needed to build and verify firmware: source, recipes, tests and twenty-eight reviewed precompiled patch units. Eighteen of those units reuse the bytes of the upstream v0.5.1 release toolkit, and ten (the merged extension of the upstream common unit `shared`, the `video-orientation` unit, the `shuttersound` unit, the open-gate fixes unit, whose `.org` layout is rewritten as byte-equivalent `.space` padding for this repository's address-coupling rules, and the six spaf units) are compiled and pinned in this fork with LLVM 19.1.7. The post-production F LUT is not a release asset; it stays in the repository's `luts/` directory, available from a Git clone or the Source code archive. The fork does not ship the Mac app; upstream v0.5.1 publishes its own DMG. Screenshots and the colour report stay in the repository as well. Git clones and GitHub’s automatic source archives do not include the precompiled units. Use tools, patch units and recipes from the same release.

Obtain the [original Z8 C 3.11 firmware](https://web.archive.org/web/20260921081340id_/https://download.nikonimglib.com/archive8/wP5Vr003qbpC07ibhJ666rmRfF47/Z_8_0311.bin) under Nikon's license terms. Nikon has withdrawn the C 3.11 landing page and its downloads and now offers only C 3.12. The link above is Nikon's original download as preserved by the Internet Archive (Wayback Machine); the [Wayback snapshot of the original instructions](https://web.archive.org/web/20260920232234/https://downloadcenter.nikonimglib.com/en/download/fw/606.html) preserves the landing page and its license terms. Any copy will do: the tool checks the length and SHA-256 below first. See [issue #11](https://github.com/XinmiaoZhao/NikonFirmwarePatch/issues/11) for the background.

### Build and verify

Use the complete, original Z8 C 3.11 file `Z_8_0311.bin` (99,051,117 bytes). Its SHA-256 is

```text
d67413c2ede6b9ce8887175f20700bd9fbad2a973a4820968c45503d15d80d96
```

C 3.12 and previously patched inputs are unsupported. The repository excludes original firmware, camera media and runtimes. The tool generates local files only and does not access memory cards or update the camera.

Use Python 3.10+ and work in the extracted toolkit directory. On macOS or Linux, create a virtual environment with

```sh
python3 -m venv .venv
source .venv/bin/activate
```

In Windows PowerShell, the following example selects Python 3.12.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Activate the environment, then install the pinned dependency.

```sh
python -m pip install -r requirements.txt
```

Check the input firmware.

```sh
python patch.py Z_8_0311.bin --check
```

The commands below use the toolkit’s default prebuilt mode. When building directly from Git source, append `--code-source source --compiler clang` to the build command. The eighteen units reused from upstream are pinned to Apple clang 21.0.0 (clang-2100.1.1.101); the ten units compiled in this fork (the shared extension, video-orientation, shuttersound, the open-gate fixes unit and the six spaf units) are pinned to LLVM 19.1.7. Any other compiler must reproduce the same pinned bytes, symbols and entry addresses. Missing or damaged prebuilt units stop the build.

```sh
# Build all seven groups; the version identifies the output.
python patch.py Z_8_0311.bin --version 04.47 --tag p0 --output build/all
# Build the form without video-orientation (the fenestra integration base;
# an ordinary user does not need it):
python patch.py Z_8_0311.bin --without-video-orientation --version 04.47 --tag p0 --output build/base
# The build hash of the seven-group firmware is recorded in docs/validation.md
# (the native gate build 04.47.n1); the pinned regression reference is still
# the six-group-era 04.47.p0, to follow the seven-group reference after the
# release decision. This fork extends the shared unit, so the output bytes
# differ from the reference values that upstream v0.5.1 published.
```

`--without-video-orientation` is the only form choice on the command line, and it builds the form without that one group: every other group installs as usual, module 2 keeps its stock length, and the shared menu, the string tables and the loader no longer carry the group; its recipe is a second frozen profile. The public product stays the all-seven form. The choice brings back no other subset build and is not a second public combination; it is the base form of the fenestra integration, an ordinary build does not need it, and the [group guide](docs/feature-groups.md#english) has the details.

`patch.py` has no `--features` or `--interactive` option, and it stops with an error when you pass one. The custom shutter sound is one of the seven groups and is installed by the same build. See the [custom shutter sound guide](docs/custom-shutter-sound.md) for the WAV requirements and the behaviour.

Each build produces a firmware `.bin`, `manifest.json` and `SHA256SUMS.txt`. Choose an output directory that does not already exist. The original input is preserved. All examples use 04.47. Builds with different versions or tags can share a filename. Keep their output directories separate and identify each package by the identity and the SHA-256 in its manifest. Assign distinct identities to different packages for camera use. Reserve `00.xx.t0` for offline testing.

Independently verify the example build.

```sh
python verify.py Z_8_0311.bin build/all/Z_8_0447.bin --version 04.47 --tag p0
```

`verify.py` checks the container, original input identity, patch windows and preserved bytes independently of the builder. It also checks shared menus, feature visibility, string boundaries and initial state. Hardware behaviour requires camera testing.

The version format is `NN.NN`; the internal tag is one lowercase letter followed by one digit. The Z8 supports downgrades and same-version reinstalls. For recovery, use a complete firmware package that previously worked on the camera. The toolkit cannot read the installed camera version. Always build from the original input into a new output directory.

### Feature guides and verification

- [Seven feature groups and migration](docs/feature-groups.md#english)
- [N-RAW 3:2 and N-RAW tiers](docs/opengate-nraw.md#english) and [desqueeze](docs/anamorphic.md)
- [ProRes](docs/prores.md), [H.265](docs/h265.md) and [video orientation](docs/video-orientation.md)
- [Log settings and grading workflow](docs/log-colour.md#english), colour report in [Chinese](docs/log-colour-report.md) or [English](docs/log-colour-report.en.md), and [F LUT for post](luts/README.md)
- [SDR HEIF](docs/sdr-heif.md#english), [still crop ratios](docs/photo-crop.md#english) and [pixel-shift merge](docs/pixelshift.md#english)
- [RAW pre-capture](docs/raw-precapture.md#english), the [custom shutter sound](docs/custom-shutter-sound.md) and [SP subject detection](docs/sp-af.md#english)
- [Current validation](docs/validation.md), [known limits](docs/known-issues.md) and [changelog](CHANGELOG.md)

[Release contents and verification](docs/releases.md) lists the maintainer checks. Run the build regression with `python tests/validate_combinations.py --stock /path/to/Z_8_0311.bin --report build/combinations.json`. It needs the reviewed source compiler on PATH (`clang` by default).

If `Z8PRESTP.BIN` appears or a RAW selection unexpectedly produces only JPEG, stop the burst, wait for writes to finish and preserve the files on both cards. Even an empty stop file takes effect. Follow the [stop-file guide](docs/stop-file.md#english-summary).

### Colour tests and the post-production LUT

The [Chinese](docs/log-colour-report.md) and [English](docs/log-colour-report.en.md) reports compare recorded footage with same-scene N-RAW. They also simulate colour shifts with simplified matrices, the stock hue table and identity Cpxs. The [Resolve and Final Cut Pro guide](docs/log-colour.md#english) explains how to set the input gamut and curve, check automatic identification and avoid applying a conversion twice.

The [65³ F LUT](luts/README.md) takes RWG / Log3G10 input and produces RWG / Log3G10 output. It approximates the saturation mapping introduced by RED’s N-RAW decode for footage recorded without F. Apply the display transform after this step. The repository includes the LUT, its generator and the independent numerical checks; the fork does not publish the LUT as a separate release asset.

Original source and compiled patches use GPL-3.0-only. Nikon firmware retains its own licensing. This project is independent of Nikon. See [LICENSE](LICENSE) and [NOTICE](NOTICE.md).

## 致谢 / Acknowledgements

感谢以下贡献者，**排名不分先后**。Acknowledgements are in no particular order.

- [@Mei-MingLe（日月）](https://github.com/Mei-MingLe)：提供研究思路和分析。 Research ideas and analysis.
- [@heavensabove（pai）](https://github.com/heavensabove)：提供像素位移合成的基础代码和基础工作。 Foundational pixel-shift merge work and base code.
- [@y-g-jiang（Jiang Yaogeng）](https://github.com/y-g-jiang) 和“地上相机AAA”：提供研究思路、建议与技术讨论。 Research ideas, suggestions and technical discussions.
- [@YouKakou（时雨）](https://github.com/YouKakou)：开展 Log3G10 色彩的基础探索。 Foundational exploration of Log3G10 colour.
- [@ShiSheng233（锂化溴）](https://github.com/ShiSheng233)：提供开放门的思路、框架及相关参考实现。 Open-gate ideas, implementation framework and reference implementation.
- [@aoyukkk（傲宇）](https://github.com/aoyukkk)、[@South-Bridge（琴岛唯一指定哥布林）](https://github.com/South-Bridge)和“追晚霞的流浪汉”：协助开发、开展实机测试并反馈问题。 Development assistance, camera testing and feedback.
- [@PIPA12344（ZengXu）](https://github.com/PIPA12344)与 [s3lemming](https://github.com/s3lemming)：卡内 WAV 快门声的 Z9 原始实现与 Z8 移植。 Z9 ancestor implementation and the Z8 port of the card WAV shutter sound.

感谢 [RdWing/z8-qemu](https://github.com/RdWing/z8-qemu)、[WonderLantern/z9-qemu](https://github.com/WonderLantern/z9-qemu)、[WonderLantern/z7-qemu](https://github.com/WonderLantern/z7-qemu)与 [QEMU](https://www.qemu.org/) 的基础工作。We thank these emulator projects for the underlying models, tools and protocol references. See [NOTICE](NOTICE.md) for dependency credits and licensing.
