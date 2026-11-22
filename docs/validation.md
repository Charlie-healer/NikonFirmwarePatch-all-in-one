# v0.5.1 验证范围 / Validation coverage

[简体中文](#简体中文) · [English](#english)

## 简体中文

输入为用户自行取得的原厂 Z8 C 3.11，SHA-256 `d67413c2ede6b9ce8887175f20700bd9fbad2a973a4820968c45503d15d80d96`。本版 v0.5.1 是本 fork（GoldJohnKing/NikonFirmwarePatch）基于上游 XinmiaoZhao v0.5.0（发布提交 edf1433）的版本：上游四组功能、fork 的第五组 `video-orientation` 与自定义快门声叠加合入同一套五组构建，非空组合 31 种。上游 v0.5.0 自己的实机与仿真证据属于上游发布记录；本 fork 扩展了 shared 单元，同样的四组选择产出与上游不同的固件字节，所以本版按自己的构建重新跑核验。

**本页尚未完成。** 下表标“已完成”的项已经跑通；标“未完成（待回填）”的项还没有结果，发布前必须补上。在补齐之前，请不要把本页当作完整的验证记录。

| 项目 | 状态 | 说明 |
|---|---|---|
| 单元测试 | 已完成 | `tests/test_compiled_paths.py`、`tests/test_shuttersound_ids.py`、`tests/test_videoorientation.py` 全部通过（需要外部固件或 unicorn 的用例按套件设计跳过） |
| 配方冻结 | 已完成 | `resources/combinations.json` 冻结全部 31 种五组组合的配方；`resources/compiled.json` 钉定除快门声外的二十个单元，`resources/shuttersound.json` 钉定快门声单元 |
| 离线全量验证 | 未完成（待回填） | `validate_combinations.py` 的 31 腿全量构建与独立核验、`validate_prebuilt_cli.py` 的无编译器构建、`validate_shuttersound.py` 的 32 选择矩阵、`validate_distribution.py` 的归档负控、`validate_f_lut.py` 的数值检查：实际运行结果与日期待回填 |
| 参考哈希 | 未完成（待回填） | 五组全选 04.07.p0 与叠加快门声 04.07.w0 的参考 SHA-256 待回填；发布页与 Windows 回归作业引用同一组值，回填前不得对外公布任何哈希 |
| 仿真冒烟与菜单回归 | 未完成（待回填） | z8-qemu 全系统引导到拍摄就绪、脚本化采集与菜单回归的结果待回填 |
| 实机验证 | 未完成（待回填） | 用户实机验证结论待补，发布前更新 |

上游 v0.4.0／v0.5.0 的行为证据见 [v0.4.0 验证](validation-v0.4.0.md)、[v0.3.1](validation-v0.3.1.md) 和 [v0.2.0](validation-v0.2.0.md)；本 fork v0.4.1（旧组名五组）的仿真与实机结论见[更新日志](../CHANGELOG.md) v0.4.1 小节。本版重分组后，这些结论作为历史证据保留，不代替 v0.5.1 自己的回填项。

录像色彩见[色彩报告](log-colour-report.md)，当前限制见[已知问题](known-issues.md)。机器可读摘要 [validation-summary.json](validation-summary.json) 仍是上游 v0.5.0 的记录，v0.5.1 的摘要随离线验证回填。

## English

The input is the original Z8 C 3.11 firmware obtained by the user, SHA-256 `d67413c2ede6b9ce8887175f20700bd9fbad2a973a4820968c45503d15d80d96`. This release, v0.5.1 of this fork (GoldJohnKing/NikonFirmwarePatch), builds on upstream XinmiaoZhao v0.5.0 (release commit edf1433): the four upstream groups, the fork's fifth group `video-orientation` and the custom shutter sound overlay share one five-group compose with 31 nonempty combinations. Upstream v0.5.0 recorded its own camera and emulator evidence with its release. This fork extends the shared unit, so the same four-group selection builds bytes that differ from upstream, and this release reruns its own checks.

**This page is not finished.** The rows marked "done" have passed. The rows marked "pending" have no result yet and must be filled in before the release. Until then, do not read this page as a complete validation record.

| Item | Status | Notes |
|---|---|---|
| Unit suites | Done | `tests/test_compiled_paths.py`, `tests/test_shuttersound_ids.py` and `tests/test_videoorientation.py` all pass; cases needing an external firmware file or unicorn skip by design |
| Recipe freeze | Done | `resources/combinations.json` freezes the recipes of all 31 five-group selections; `resources/compiled.json` pins the twenty units besides the shutter sound, and `resources/shuttersound.json` pins the shutter-sound unit |
| Full offline battery | Pending | The 31-leg build and independent verification of `validate_combinations.py`, the compiler-free builds of `validate_prebuilt_cli.py`, the 32-selection matrix of `validate_shuttersound.py`, the archive negative controls of `validate_distribution.py` and the numerical checks of `validate_f_lut.py`: results and dates to be filled in |
| Reference hashes | Pending | The reference SHA-256 values of the five-group full selection 04.07.p0 and of the same selection stacked with the shutter sound 04.07.w0 are to be filled in; the release page and the Windows regression job cite the same values, and no hash may be published before they exist |
| Emulator smoke and menu regression | Pending | The z8-qemu full-system boot to shooting-ready, the scripted capture and the menu regression results are to be filled in |
| On-camera verification | Pending | The user's on-camera conclusions are pending and will be updated before the release |

Behaviour evidence for upstream v0.4.0/v0.5.0 is in the [v0.4.0 validation](validation-v0.4.0.md), [v0.3.1](validation-v0.3.1.md) and [v0.2.0](validation-v0.2.0.md) pages, and this fork's v0.4.1 (the old five-group names) emulator and camera conclusions are in the v0.4.1 section of the [changelog](../CHANGELOG.md). After the regrouping these remain historical evidence; they do not replace the v0.5.1 rows above.

See the [colour report](log-colour-report.en.md) and [known issues](known-issues.md). The machine-readable [validation-summary.json](validation-summary.json) is still upstream v0.5.0's record; the v0.5.1 summary arrives with the offline battery.
