# v0.5.1 验证范围 / Validation coverage

[简体中文](#简体中文) · [English](#english)

## 简体中文

输入为用户自行取得的原厂 Z8 C 3.11，SHA-256 `d67413c2ede6b9ce8887175f20700bd9fbad2a973a4820968c45503d15d80d96`。本版 v0.5.1 是本 fork（GoldJohnKing/NikonFirmwarePatch）基于上游 XinmiaoZhao v0.5.0（发布提交 edf1433）的版本：上游四组功能、fork 的第五组 `video-orientation` 与自定义快门声叠加合入同一套五组构建，非空组合 31 种。上游 v0.5.0 自己的实机与仿真证据属于上游发布记录；本 fork 扩展了 shared 单元，同样的四组选择产出与上游不同的固件字节，所以本版按自己的构建重新跑核验。

**本页尚未完成。** 下表标“已完成”的项已经跑通；标“未完成（待回填）”的项还没有结果，发布前必须补上。在补齐之前，请不要把本页当作完整的验证记录。

| 项目 | 状态 | 说明 |
|---|---|---|
| 单元测试 | 已完成 | `tests/test_compiled_paths.py`、`tests/test_shuttersound_ids.py`、`tests/test_videoorientation.py` 全部通过（需要外部固件或 unicorn 的用例按套件设计跳过） |
| 配方冻结 | 已完成 | `resources/combinations.json` 冻结全部 31 种五组组合的配方；`resources/compiled.json` 钉定除快门声外的二十个单元，`resources/shuttersound.json` 钉定快门声单元 |
| 离线全量验证 | 已完成（2026-11-22） | `validate_combinations.py` 31 腿全部构建并独立核验（每腿含错组名负控，旧组名 framing、video-quality、photo-tools 轮换拒绝，分别 10、11、10 次）；`validate_prebuilt_cli.py` 无编译器构建五组全选 04.07.p0，与发布工具包解包复算一致；`validate_shuttersound.py` 32 选择加 9 项负控全绿；`validate_distribution.py` 归档核验 49 项；`validate_f_lut.py` 数值检查、`validate_gui_catalog.py`、三个单元套件与 `check_repository.py --all` 全部通过 |
| 参考哈希 | 已完成（2026-11-22） | 由发布工具包解包、预编译模式复算：五组全选 04.07.p0 固件包 SHA-256 `ce25e9716a1b0248c37d22b8711ffb2a8e32fd67695773b66e416dbd14578346`（载荷 EG `8363e5c1fd937d14b7468da07d7985922507d10f448bf00570dfe485bc4a6319`）；叠加快门声 04.07.w0 固件包 `5087a9f108520ddaed83f22c52f43ccd41262cc3235c7c864462a2e853fbcb23`（载荷 EG `f18c7843d63b30b62a2ebe1dc8d1be428553c46c53b428ad521e2a24850a6974`）；发布页与 Windows 回归作业引用 04.07.p0 固件包哈希 |
| 仿真冒烟与菜单回归 | 部分完成（2026-11-22；菜单行回归三项待用户核验） | 04.07.p0 与 04.07.w0 在 z8-qemu 全系统仿真中均引导至拍摄就绪（各 208 项运行检查全部通过、零异常事件，就绪时刻分别约虚拟 12.3 秒）；两份固件均按公开固定键序完成脚本化 RAW 采集（3,926/3,941 项检查全部通过），卡上 DCIM/100NCZ_8/DSC_0001.NEF 完整（各 35,110,512 字节，SHA-256 分别 `9dc66bb2a1bcb29b5356386d76acb66bf9e2227f994c88e0ade6727aeba598e8` / `28350035112fe0950df993c84cc5f1ab33d57195b35bce09955107d5a145a61b`）；04.07.p0 按文档回放完成两轮 Record/Stop 视频冒烟（412 项检查全部通过、8 个触点、1,746 个 PCM 块），两个 MOV 各 724,741 字节、HEVC 3840×2160 29.97 fps + LPCM 24 bit 48 kHz 立体声约 1 秒、ffmpeg 全解码零错误、fsck 干净，且两容器均不带旋转矩阵（tkhd 显示矩阵为单位阵，与原厂横握一致；实机旋转验证见 v0.4.1 记录）。菜单行回归：仿真环境下原厂 EX 会话在视频模式无法打开任何菜单（照片模式可以；同一键序与时机在原厂固件上行为完全相同，属仿真环境限制而非本版固件迹象），故“记录视频方向”行的首开武装、OK 翻值、随库搬运三项未能在内存层驱动，待用户经 web 控制口人工导航或实机核验；幂等性在该会话内观察到重进不改字节（未武装前提下的平凡成立） |
| 实机验证 | 未完成（待回填） | 用户实机验证结论待补，发布前更新 |

上游 v0.4.0／v0.5.0 的行为证据见 [v0.4.0 验证](validation-v0.4.0.md)、[v0.3.1](validation-v0.3.1.md) 和 [v0.2.0](validation-v0.2.0.md)（这三页和 validation-summary.json 都是仅仓库文件，不在解包后的工具包内）；本 fork v0.4.1（旧组名五组）的仿真与实机结论见[更新日志](../CHANGELOG.md) v0.4.1 小节。本版重分组后，这些结论作为历史证据保留，不代替 v0.5.1 自己的回填项。

录像色彩见[色彩报告](log-colour-report.md)，当前限制见[已知问题](known-issues.md)。机器可读摘要 [validation-summary.json](validation-summary.json) 记录本次离线全量验证与仿真冒烟的结果。

## English

The input is the original Z8 C 3.11 firmware obtained by the user, SHA-256 `d67413c2ede6b9ce8887175f20700bd9fbad2a973a4820968c45503d15d80d96`. This release, v0.5.1 of this fork (GoldJohnKing/NikonFirmwarePatch), builds on upstream XinmiaoZhao v0.5.0 (release commit edf1433): the four upstream groups, the fork's fifth group `video-orientation` and the custom shutter sound overlay share one five-group compose with 31 nonempty combinations. Upstream v0.5.0 recorded its own camera and emulator evidence with its release. This fork extends the shared unit, so the same four-group selection builds bytes that differ from upstream, and this release reruns its own checks.

**This page is not finished.** The rows marked "done" have passed. The rows marked "pending" have no result yet and must be filled in before the release. Until then, do not read this page as a complete validation record.

| Item | Status | Notes |
|---|---|---|
| Unit suites | Done | `tests/test_compiled_paths.py`, `tests/test_shuttersound_ids.py` and `tests/test_videoorientation.py` all pass; cases needing an external firmware file or unicorn skip by design |
| Recipe freeze | Done | `resources/combinations.json` freezes the recipes of all 31 five-group selections; `resources/compiled.json` pins the twenty units besides the shutter sound, and `resources/shuttersound.json` pins the shutter-sound unit |
| Full offline battery | Done (2026-11-22) | `validate_combinations.py` built and independently verified all 31 selections (a wrong-feature negative control per leg, with the legacy names framing, video-quality and photo-tools rotated through the rejections 10, 11 and 10 times); `validate_prebuilt_cli.py` built the five-group full selection 04.07.p0 without a compiler, matching the rebuild from the shipped toolkit extraction; `validate_shuttersound.py` passed the 32-selection matrix with 9 negative controls; `validate_distribution.py` passed 49 archive checks; `validate_f_lut.py`, `validate_gui_catalog.py`, the three unit suites and `check_repository.py --all` all passed |
| Reference hashes | Done (2026-11-22) | Rebuilt in prebuilt mode from the shipped toolkit: the five-group full selection 04.07.p0 firmware SHA-256 `ce25e9716a1b0248c37d22b8711ffb2a8e32fd67695773b66e416dbd14578346` (EG payload `8363e5c1fd937d14b7468da07d7985922507d10f448bf00570dfe485bc4a6319`); the same selection stacked with the shutter sound 04.07.w0 firmware `5087a9f108520ddaed83f22c52f43ccd41262cc3235c7c864462a2e853fbcb23` (EG payload `f18c7843d63b30b62a2ebe1dc8d1be428553c46c53b428ad521e2a24850a6974`); the release page and the Windows regression job cite the 04.07.p0 firmware hash |
| Emulator smoke and menu regression | Partially done (2026-11-22; three menu-row checks await user verification) | Both 04.07.p0 and 04.07.w0 booted to shooting-ready in the z8-qemu full-system session (208/208 runtime checks each, zero exception events; ready at ~virtual 12.3 s); the scripted RAW capture with the published fixed key sequence passed on both firmwares (3,926/3,941 checks all green), each card carrying a complete DCIM/100NCZ_8/DSC_0001.NEF (35,110,512 bytes; SHA-256 `9dc66bb2a1bcb29b5356386d76acb66bf9e2227f994c88e0ade6727aeba598e8` / `28350035112fe0950df993c84cc5f1ab33d57195b35bce09955107d5a145a61b`); 04.07.p0 completed the documented two-round Record/Stop movie smoke (412/412 checks, 8 contacts, 1,746 PCM blocks) with two 724,741-byte MOVs, HEVC 3840x2160 29.97 fps + LPCM 24-bit 48 kHz stereo ~1 s, zero-error ffmpeg decode and a clean fsck, and neither container carries a rotation matrix (identity tkhd display matrices, matching stock landscape; on-camera rotation evidence is the v0.4.1 record). Menu-row regression: in this emulator's native-EX session no menu opens in movie mode at all (photo mode works; the identical key plan and timing behaves the same on the stock firmware, an environment limitation rather than a v0.5.1 indication), so the Record-video-orientation first-open arming, OK toggle and bank carrying could not be driven at memory level and remain pending user verification via manual web-port navigation or on camera; idempotence was observed as no-byte-change across re-entries (trivially, nothing was armed) |
| On-camera verification | Pending | The user's on-camera conclusions are pending and will be updated before the release |

Behaviour evidence for upstream v0.4.0/v0.5.0 is in the [v0.4.0 validation](validation-v0.4.0.md), [v0.3.1](validation-v0.3.1.md) and [v0.2.0](validation-v0.2.0.md) pages (these three pages and validation-summary.json are repository-only files, not present in the extracted toolkit), and this fork's v0.4.1 (the old five-group names) emulator and camera conclusions are in the v0.4.1 section of the [changelog](../CHANGELOG.md). After the regrouping these remain historical evidence; they do not replace the v0.5.1 rows above.

See the [colour report](log-colour-report.en.md) and [known issues](known-issues.md). The machine-readable [validation-summary.json](validation-summary.json) records this offline battery and the emulator smokes.
