# 五组安装选项 / Five feature groups

[简体中文](#简体中文) · [English](#english)

## 简体中文

| 构建选项 | 安装内容 | 相机中的主要入口 |
|---|---|---|
| `video-recording` | N-RAW 12位 3:2（8.3K 30／25／24p，4.1K 120p 至 24p）、N-RAW 四档画质、反挤压显示、ProRes 四档与 HQ 星标、H.265 五档码率 | 视频文件类型、画面尺寸／帧频、视频品质、变形镜头还原显示 |
| `log-colour` | N-Log、S-Log3、Log3G10 选择及相关显示与标签 | Log 设定 |
| `still-photo-tools` | SDR HEIF、4:3／2.39:1／65:24 照片裁切、像素位移合成 | 色调模式 › SDR文件格式、选择图像区域、像素变化合成 |
| `raw-precapture` | C15／C30 RAW 预拍（FX／DX，HE／HE★，画质沿用普通菜单） | 释放模式、图像品质、RAW录制 |
| `video-orientation` | 记录视频方向：录像锁存竖拍／倒置姿态，把旋转元数据写入录像容器 | 视频拍摄菜单的“记录视频方向”行 |

每组都可以单独从原厂 C 3.11 构建，也可一次选择多组，共 31 种非空组合。构建选项决定安装哪些功能，机内菜单决定每项功能如何使用。先选好所需的组，再从原厂包一次构建完整固件；不要在已经修改的固件上继续叠加。

照片菜单、i 菜单和指定的 Fn 键均可选择七种画幅。2.39:1 在各画质使用同一套几何参数。C15 至 C120 会临时切到 JPEG 并禁用 HEIF，退出后恢复当前菜单库的偏好。选择无损 RAW 时，C15/C30 显示高效率★；C15/C30 支持 RAW 预拍。像素位移合成需要无损压缩的源文件。

自定义快门声不属于构建组：`shutter_sound.py` 把它叠加在任意非空组合或仅打版本戳的原厂基底上，见[自定义快门声指南](custom-shutter-sound.md)。

### 与旧组名的对应

本 fork v0.4.1 与上游 v0.4.0 使用旧组名，对应关系如下：

| 旧组名（v0.4.0／v0.4.1） | 当前组名（本版） |
|---|---|
| `framing`、`video-quality` | 合并为 `video-recording`，并新增 4.1K 3:2 |
| `log-colour` | `log-colour`（不变） |
| `photo-tools` | 拆为 `still-photo-tools`（像素位移合成，另含 SDR HEIF 与照片裁切）和 `raw-precapture`（预拍） |
| `video-orientation`（仅本 fork v0.4.1） | `video-orientation`（不变） |

更早的 `prores / precapture / pixelshift / opengate-nraw` 同样不被接受。旧组名不能用于当前 CLI，也不会自动换成新组。复现旧包时使用对应版本的源码或工具包。

### 第五组：记录视频方向

`video-orientation` 在视频拍摄菜单新增“记录视频方向”行：开启后相机在录像时锁存竖拍或 180° 倒置姿态，并把旋转元数据写入录像容器；横拍输出与原厂一致。该行按视频拍摄菜单库 A–D 保存，默认开，断电后回到默认开。此组自本 fork 的 v0.4.1 起发布，行为细节见[记录视频方向指南](video-orientation.md)。

功能指南：[N-RAW 3:2](opengate-nraw.md)、[反挤压](anamorphic.md)、[ProRes](prores.md)、[H.265](h265.md)、[Log](log-colour.md)、[SDR HEIF](sdr-heif.md)、[照片裁切](photo-crop.md)、[像素位移](pixelshift.md)、[RAW 预拍](raw-precapture.md)、[记录视频方向](video-orientation.md)。

## English

| Build option | Installs | Main camera entries |
|---|---|---|
| `video-recording` | N-RAW 12-bit 3:2 (8.3K 30/25/24p, 4.1K 120p to 24p), four N-RAW tiers, anamorphic desqueeze, four ProRes grades with an HQ star, five H.265 bitrates | Video file type, Frame size/frame rate, Video quality, Anamorphic desqueeze |
| `log-colour` | N-Log, S-Log3 and Log3G10 with matching display and labels | Log settings |
| `still-photo-tools` | SDR HEIF, 4:3 / 2.39:1 / 65:24 still crops, pixel-shift merge | Tone mode › SDR file format, Choose image area, Pixel shift merge |
| `raw-precapture` | C15/C30 RAW pre-capture (FX/DX, HE/HE★, ordinary quality menu) | Release mode, Image quality, RAW recording |
| `video-orientation` | Record video orientation: latches a portrait or upside-down pose while recording and writes rotation metadata into the recorded containers | The Record video orientation row in the movie shooting menu |

Each group builds on its own from the original C 3.11 image, and several groups can be combined in one build: 31 nonempty combinations. Build options decide which features are installed; camera menus decide how each one is used. Choose the groups first and build the complete firmware once from the original package; do not layer patches onto modified firmware.

The photo menu, i menu and assigned Fn button offer the same seven image areas. The 2.39:1 crop uses the same geometry at every quality. C15 through C120 select JPEG and disable HEIF until an ordinary release mode restores the active bank’s preference. Lossless RAW is shown as HE★ at C15 and C30. C15 and C30 support RAW pre-capture. Pixel-shift merge requires losslessly compressed source groups.

The custom shutter sound is not a build group; `shutter_sound.py` stacks it on any nonempty combination or on a version-stamped stock base (see the [custom shutter sound guide](custom-shutter-sound.md)).

### Mapping from the old names

This fork's v0.4.1 and upstream v0.4.0 used the old names:

| Old name (v0.4.0/v0.4.1) | Current name (this release) |
|---|---|
| `framing`, `video-quality` | merged into `video-recording`, with 4.1K 3:2 added |
| `log-colour` | `log-colour` (unchanged) |
| `photo-tools` | split into `still-photo-tools` (pixel-shift merge plus SDR HEIF and the still crops) and `raw-precapture` (pre-capture) |
| `video-orientation` (this fork's v0.4.1 only) | `video-orientation` (unchanged) |

The earlier names `prores / precapture / pixelshift / opengate-nraw` are also rejected. Group names from v0.4.1 and earlier are not accepted by the current CLI; it rejects them rather than substituting new groups. Use the matching release's source or toolkit to reproduce an older package.

### The fifth group: record video orientation

`video-orientation` adds a Record video orientation row to the movie shooting menu. When On, the camera latches a portrait or 180-degree upside-down pose while recording and writes rotation metadata into the recorded containers; landscape output matches stock. The row is saved per movie shooting bank A–D, defaults to On and returns to On after a power cycle. This group ships in this fork since v0.4.1; see the [video-orientation guide](video-orientation.md) for details.

Guides: [N-RAW 3:2](opengate-nraw.md), [desqueeze](anamorphic.md), [ProRes](prores.md), [H.265](h265.md), [Log](log-colour.md), [SDR HEIF](sdr-heif.md), [still crops](photo-crop.md), [pixel shift](pixelshift.md), [RAW pre-capture](raw-precapture.md), [video orientation](video-orientation.md).
