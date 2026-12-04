# 六组安装选项 / Six feature groups

[简体中文](#简体中文) · [English](#english)

## 简体中文

| 功能组 | 安装内容 | 相机中的主要入口 |
|---|---|---|
| `video-recording` | N-RAW 12位 3:2（8.3K 30／25／24p，4.1K 120p 至 24p）、N-RAW 四档画质、反挤压显示、ProRes 四档与 HQ 星标、H.265 五档码率 | 视频文件类型、画面尺寸／帧频、视频品质、变形镜头还原显示 |
| `log-colour` | N-Log、S-Log3、Log3G10 选择及相关显示与标签 | Log 设定 |
| `still-photo-tools` | SDR HEIF、4:3／2.39:1／65:24 照片裁切、像素位移合成 | 色调模式 › SDR文件格式、选择图像区域、像素变化合成 |
| `raw-precapture` | C15／C30 RAW 预拍（FX／DX，HE／HE★，画质沿用普通菜单） | 释放模式、图像品质、RAW录制 |
| `video-orientation` | 记录视频方向：录像锁存竖拍／倒置姿态，把旋转元数据写入录像容器 | 视频拍摄菜单的“记录视频方向”行 |
| `custom-shutter-sound` | 自定义快门声：从存储卡导入 WAV，原厂 A 到 E 五档声音保留 | 设定菜单 → 照相机声音 → 快门音类型里的 Load WAV from card 行 |

六个功能组是一个产品，只有一种组合，就是六组全选。`patch.py` 没有选择功能组的参数，一条命令产出全部六组，模块 2 保持原厂长度。上一版未发布构建（五组）有 31 种非空组合，现在是 1 种，原来的 31 条配方已经退役。构建决定安装哪些功能，现在这一点是固定的，机内菜单决定每项功能如何使用。请从原厂包一次构建完整固件，不要在已经修改的固件上继续叠加。

### 构建

```sh
python patch.py Z_8_0311.bin --version 04.47 --tag p0 --output build/all
```

版本号 `04.47` 和标签 `p0` 只是示例，可以换成别的身份。`--features` 和 `--interactive` 两个参数已经删除，传入时命令直接报错，不写任何文件。六组全选 04.47.p0 的参考 SHA-256 记录在[验证记录](validation.md)。

照片菜单、i 菜单和指定的 Fn 键均可选择七种画幅。2.39:1 在各画质使用同一套几何参数。C15 至 C120 会临时切到 JPEG 并禁用 HEIF，退出后恢复当前菜单库的偏好。选择无损 RAW 时，C15/C30 显示高效率★；C15/C30 支持 RAW 预拍。像素位移合成需要无损压缩的源文件。

### 与旧组名的对应

本 fork v0.4.1 与上游 v0.4.0 使用旧组名，对应关系如下：

| 旧组名（v0.4.0／v0.4.1） | 当前组名（本版） |
|---|---|
| `framing`、`video-quality` | 合并为 `video-recording`，并新增 4.1K 3:2 |
| `log-colour` | `log-colour`（不变） |
| `photo-tools` | 拆为 `still-photo-tools`（像素位移合成，另含 SDR HEIF 与照片裁切）和 `raw-precapture`（预拍） |
| `video-orientation`（仅本 fork v0.4.1） | `video-orientation`（不变） |
| 自定义快门声（不是构建组，由 `shutter_sound.py` 叠加） | 第六组 `custom-shutter-sound` |

更早的 `prores / precapture / pixelshift / opengate-nraw` 同样是旧名字。当前 CLI 不接受任何组名，也不会自动把旧名换成新组。复现旧包时使用对应版本的源码或工具包，那些版本的 CLI 才带 `--features`。

### 第五组：记录视频方向

`video-orientation` 在视频拍摄菜单新增“记录视频方向”行：开启后相机在录像时锁存竖拍或 180° 倒置姿态，并把旋转元数据写入录像容器；横拍输出与原厂一致。该行按视频拍摄菜单库 A–D 保存，默认开，断电后回到默认开。此组自本 fork 的 v0.4.1 起发布，行为细节见[记录视频方向指南](video-orientation.md)。

### 第六组：自定义快门声

`custom-shutter-sound` 在设定菜单的快门音类型里新增 Load WAV from card 行，选中后外层类型显示 CUS。原厂 A 到 E 五档声音保留，选择保存在卡内的 `M2SND0.CFG` / `M2SND1.CFG`。此组在本版首次作为功能组提供：单元直接链接进固件里一段原厂不用的代码空间，固件模块保持原厂长度。WAV 要求与播放行为见[自定义快门声指南](custom-shutter-sound.md)。

功能指南：[N-RAW 3:2](opengate-nraw.md)、[反挤压](anamorphic.md)、[ProRes](prores.md)、[H.265](h265.md)、[Log](log-colour.md)、[SDR HEIF](sdr-heif.md)、[照片裁切](photo-crop.md)、[像素位移](pixelshift.md)、[RAW 预拍](raw-precapture.md)、[记录视频方向](video-orientation.md)、[自定义快门声](custom-shutter-sound.md)。

## English

| Feature group | Installs | Main camera entries |
|---|---|---|
| `video-recording` | N-RAW 12-bit 3:2 (8.3K 30/25/24p, 4.1K 120p to 24p), four N-RAW tiers, anamorphic desqueeze, four ProRes grades with an HQ star, five H.265 bitrates | Video file type, Frame size/frame rate, Video quality, Anamorphic desqueeze |
| `log-colour` | N-Log, S-Log3 and Log3G10 with matching display and labels | Log settings |
| `still-photo-tools` | SDR HEIF, 4:3 / 2.39:1 / 65:24 still crops, pixel-shift merge | Tone mode › SDR file format, Choose image area, Pixel shift merge |
| `raw-precapture` | C15/C30 RAW pre-capture (FX/DX, HE/HE★, ordinary quality menu) | Release mode, Image quality, RAW recording |
| `video-orientation` | Record video orientation: latches a portrait or upside-down pose while recording and writes rotation metadata into the recorded containers | The Record video orientation row in the movie shooting menu |
| `custom-shutter-sound` | Custom shutter sound: imports WAV files from the memory card, and the stock A to E sounds remain | The Load WAV from card row under Setup menu → Camera sounds → Type |

The six feature groups are one product, and it has one combination: all six together. `patch.py` takes no option that selects groups. One command builds all six, and module 2 keeps its stock length. The previous unreleased build (five groups) had 31 nonempty combinations. This release has 1, and the 31 old recipes are retired. The build no longer decides which features are installed, because that is fixed. Camera menus decide how each feature is used. Build the complete firmware once from the original package. Do not layer patches onto modified firmware.

### Build

```sh
python patch.py Z_8_0311.bin --version 04.47 --tag p0 --output build/all
```

The version `04.47` and the tag `p0` are an example identity. The `--features` and `--interactive` options are removed. The command stops with an error when you pass one, and it writes nothing. The [validation record](validation.md) holds the reference SHA-256 of the six-group build 04.47.p0.

The photo menu, i menu and assigned Fn button offer the same seven image areas. The 2.39:1 crop uses the same geometry at every quality. C15 through C120 select JPEG and disable HEIF until an ordinary release mode restores the active bank’s preference. Lossless RAW is shown as HE★ at C15 and C30. C15 and C30 support RAW pre-capture. Pixel-shift merge requires losslessly compressed source groups.

### Mapping from the old names

This fork's v0.4.1 and upstream v0.4.0 used the old names:

| Old name (v0.4.0/v0.4.1) | Current name (this release) |
|---|---|
| `framing`, `video-quality` | merged into `video-recording`, with 4.1K 3:2 added |
| `log-colour` | `log-colour` (unchanged) |
| `photo-tools` | split into `still-photo-tools` (pixel-shift merge plus SDR HEIF and the still crops) and `raw-precapture` (pre-capture) |
| `video-orientation` (this fork's v0.4.1 only) | `video-orientation` (unchanged) |
| The custom shutter sound (not a build group; `shutter_sound.py` stacked it) | The sixth group `custom-shutter-sound` |

The earlier names `prores / precapture / pixelshift / opengate-nraw` are old names as well. The current CLI accepts no group name and does not substitute new groups for old ones. Use the matching release's source or toolkit to reproduce an older package. The CLIs of those releases are the ones that take `--features`.

### The fifth group: record video orientation

`video-orientation` adds a Record video orientation row to the movie shooting menu. When On, the camera latches a portrait or 180-degree upside-down pose while recording and writes rotation metadata into the recorded containers. Landscape output matches stock. The row is saved per movie shooting bank A–D, defaults to On and returns to On after a power cycle. This group ships in this fork since v0.4.1. See the [video-orientation guide](video-orientation.md) for details.

### The sixth group: custom shutter sound

`custom-shutter-sound` adds a Load WAV from card row to the shutter sound type in the Setup menu, and the outer type shows CUS when it is selected. The stock A to E sounds remain, and the choice is stored in `M2SND0.CFG` / `M2SND1.CFG` on the card. This unreleased version provides the group as a feature group for the first time. The unit links directly into a code cave of the firmware, and the firmware module keeps its stock length. See the [custom shutter sound guide](custom-shutter-sound.md) for the WAV requirements and the playback behaviour.

Guides: [N-RAW 3:2](opengate-nraw.md), [desqueeze](anamorphic.md), [ProRes](prores.md), [H.265](h265.md), [Log](log-colour.md), [SDR HEIF](sdr-heif.md), [still crops](photo-crop.md), [pixel shift](pixelshift.md), [RAW pre-capture](raw-precapture.md), [video orientation](video-orientation.md), [custom shutter sound](custom-shutter-sound.md).
