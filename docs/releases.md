# 工具包、源码与验证 / Toolkit, source and verification

当前七组工具包为未发布版本（基于上游 XinmiaoZhao v0.5.1）。已经发布的版本、附件与对应提交见 [GitHub Releases](https://github.com/GoldJohnKing/NikonFirmwarePatch/releases)；功能变化见[更新日志](../CHANGELOG.md)。工具包版本与用户选择的固件版本相互独立。

## 发布附件

本 fork 的发布附件只有两个：

| 附件 | 内容 |
|---|---|
| `NikonFirmwarePatch-VERSION-toolkit.zip` | 命令行工具包，见下节 |
| `SHA256SUMS.txt` | 上面附件的 SHA-256 |

后期 F LUT 不作为附件发布，留在仓库的 `luts/` 目录，由 `validate_f_lut.py` 校验。本 fork 的 macOS 应用已经移除，仓库和工具包里都不再有它的源码和说明。上游 v0.5.1 的 Mac app 由上游自己发布。

## 工具包内容

toolkit ZIP 只收构建和核验固件需要的文件：`patch.py`、`verify.py` 与各功能的源码、配方和图标，测试与检查脚本，许可证、更新日志和文字说明（功能指南、已知问题、当前验证），以及二十八份经审阅的预编译补丁单元（十八份复用上游 v0.5.1 工具包字节，十份由本 fork 以 LLVM 19.1.7 编译钉定，其中 open-gate fixes 单元为去 `.org` 的字节等价重写）：

`precapture.bin`、`pixelshift.bin`、`pixelshift-af.bin`、`opengate.bin`、`anamorphic.bin`、`h265.bin`、`log.bin`、`quality.bin`、`shared.bin`、`heif-format.bin`、`heif-capture.bin`、`heif-srgb.bin`、`area-sizes.bin`、`area-formula.bin`、`area-quick.bin`、`area-thumbnail.bin`、`heif-drive.bin`、`heif-icc.bin`、`precapture-menu.bin`、`framing-fixes.bin`、`video-orientation.bin`、`shuttersound.bin`、`spaf-arena.bin`、`spaf-core.bin`、`spaf-dualbox.bin`、`spaf-gate.bin`、`spaf-menu.bin`、`spaf-text.bin`。

其中十八份复用上游 v0.5.1 发布工具包中的字节（打包时逐单元核对钉定配方），其余十份（上游公共单元 shared 的合并扩展、video-orientation、shuttersound、open-gate fixes、六个 spaf 单元）由本 fork 以 LLVM 19.1.7 编译钉定；上游复用单元钉定于 Apple clang 21.0.0。

仓库中的其他文件不进工具包，包括：README 和指南中的截图；色彩报告及其图表、数据和绘图脚本；后期 F LUT（留在 `luts/` 目录）；旧版本的验证页；仓库配置与发布者工具。macOS 应用已经移除，仓库与工具包都不再带有它。这些文件可以在 GitHub 上查看，或从同一版本的 Source code 归档取得。`tools/check_release.py` 用两张清单把每个已跟踪文件归入“工具包”或“仅仓库”，发布工具拒绝未归类的文件。

不分发原厂或修改后的完整固件、实拍原片、运行库或编译器。Git 克隆与自动 Source code 归档不带补丁机器码；从源码构建时显式使用 `--code-source source`，或使用同一版本的 toolkit。默认预编译模式不调用编译器，也不自动下载缺失文件。

## 构建身份与独立核验

输入为完整原厂 C 3.11，99,051,117 字节，SHA-256 `d67413c2ede6b9ce8887175f20700bd9fbad2a973a4820968c45503d15d80d96`。

`resources/compiled.json` 绑定代码长度、哈希、符号、编译参数及源文件哈希，记录全部二十八个单元，快门声单元与六个 spaf 单元也在其中。`resources/shuttersound.json` 另存快门声单元的符号表、回填原厂指令后的哈希和记录布局。`resources/combinations.json` 只有一个档案，记录七组全选的修改范围。manifest 保存来源提交、功能组、输出身份与文件哈希。

`verify.py` 独立解封装，检查原始输入、声明窗口、未修改字节、其他模块、身份和校验值。功能组由它从钩子位点自动识别，命令行不再有 `--features`。传入 `--version --tag` 可同时核对期望的身份。不同内容使用不同固件身份。Z8 支持降级与同版本重刷。

## 发布者复现

从最终审阅的干净提交生成源码、文档与附件。准备只有一步：取得上游 v0.5.1 工具包并核对摘要。`build_release.py` 不需要预先编译快门声单元，它对每个单元按同一条规则取字节，见下文。发布工具包发布后，用仓库的 `workflow_dispatch` 手动触发 `firmware_smoke` 作业，`toolkit_sha256`、`regression_sha256`、`release_tag`（本次发布的 fork 标签）按发布值填写；`regression_version` 默认为参考构建身份 04.47。下面的 `VERSION` 和 `COMMIT_SHA` 使用本次实际版本和提交：

```sh
python -B tests/test_compiled_paths.py
python -B tests/test_shuttersound_ids.py
python -B tests/test_shuttersound_unit.py
python -B tests/test_shuttersound_patcher.py
python -B tests/test_patch_cli.py
python -B tests/test_videoorientation.py
python -B tests/test_spaf_compose.py
python -B tests/test_spaf_contract.py
python -B tests/test_spaf_data.py
python -B tests/test_spaf_diff_core.py
python -B tests/test_spaf_diff_dualbox.py
python -B tests/test_spaf_diff_gate.py
python -B tests/test_spaf_diff_lab.py
python -B tests/test_spaf_diff_menu_page.py
python -B tests/test_spaf_diff_menu_toggle.py
python -B tests/test_spaf_diff_shim.py
python -B tests/test_spaf_diff_text.py
python -B tests/test_spaf_freeze.py
python -B tests/test_spaf_patcher.py
python -B tests/test_spaf_toggle_unmocked.py
sha256sum /path/to/NikonFirmwarePatch-v0.5.1-toolkit.zip # 671121880acbd42d21aa1deb967e616b36cfae842d137e9df2b8e4ef51d8b979
python tools/build_release.py --tag VERSION --compiler clang --upstream-toolkit /path/to/NikonFirmwarePatch-v0.5.1-toolkit.zip --output /path/to/new-assets
python tools/check_release.py /path/to/new-assets/NikonFirmwarePatch-VERSION-toolkit.zip --commit COMMIT_SHA
python tests/validate_distribution.py --archive /path/to/new-assets/NikonFirmwarePatch-VERSION-toolkit.zip --archive-only --report /path/to/archive-report.json
python tests/validate_shuttersound.py
python tests/validate_combinations.py --stock /path/to/Z_8_0311.bin --report /path/to/combinations-report.json
python tests/validate_prebuilt_cli.py --stock /path/to/Z_8_0311.bin --report /path/to/prebuilt-cli-report.json
python tests/validate_f_lut.py
python tools/check_repository.py --all
cd /path/to/extracted/NikonFirmwarePatch-VERSION
python tests/validate_combinations.py --stock /path/to/Z_8_0311.bin --report /path/to/combinations-report.json
python tests/validate_prebuilt_cli.py --stock /path/to/Z_8_0311.bin --report /path/to/prebuilt-cli-report.json
```

`validate_shuttersound.py` 不带参数。它先用 `patch.py --keep` 构建七组全选固件，再跑快门声单元的 unicorn 回归，需要 unicorn。

命令块里的脚本需要三项依赖。capstone 是 `validate_combinations.py`、`validate_prebuilt_cli.py`、`validate_shuttersound.py` 和九个单元套件需要的，这九个套件是 `test_shuttersound_ids.py`、`test_shuttersound_unit.py`、`test_shuttersound_patcher.py`、`test_patch_cli.py`、`test_videoorientation.py`、`test_spaf_compose.py`、`test_spaf_contract.py`、`test_spaf_freeze.py`、`test_spaf_patcher.py`。`validate_shuttersound.py`、八个 `test_spaf_diff_*.py` 差分套件与 `test_spaf_toggle_unmocked.py` 另需 unicorn。`test_shuttersound_unit.py` 的编译类、差分套件与 `test_spaf_toggle_unmocked.py` 的单元编译需要 clang，固定版本是 19.1.7。`test_spaf_compose.py`、`test_spaf_contract.py`、`test_spaf_freeze.py`、`test_spaf_patcher.py` 与 `test_spaf_toggle_unmocked.py` 的完整形态需要真固件，缺件时相关类按仓库惯例跳过。

`validate_combinations.py` 只构建一个组合，就是七组全选。它用预编译模式构建，按请求和自动识别两种方式独立核验，再跑 `patch.py` 与 `verify.py` 的命令行端到端。负控分四类：全部真子集被守卫拒绝（第七组单独选也在其中），另有仅选第六组的显式负控，三个旧组名轮换被拒绝，未知的名字被拒绝。另有输入、身份和字节改动的负控，每一处字节改动都带着有效的固件校验和，独立核验必须靠内容认出它。源码与预编译等价按单元限定：固定记录来自本机编译器的单元必须逐字节复现，其余单元编译结果相同就通过，不同就记为推迟。`--compiler` 默认取 PATH 上的 `clang`。

`build_release.py` 只生成工具包 ZIP 和对应的 `SHA256SUMS.txt`，F LUT 不再单独打包，留在仓库的 `luts/` 目录由 `validate_f_lut.py` 校验。每个单元按同一条规则取字节：`--compiler` 指定的编译器从源码编译的结果，每个字段都与 `resources/compiled.json` 里记录的值相同，才采用本地编译结果。快门声单元记录的编译器是 LLVM 19.1.7。本地复现不了的单元必须来自 `--upstream-toolkit`，也就是从上游 v0.5.1 发布页取得的工具包 zip（先用上面 `sha256sum` 一行的摘要核对），逐个核对沿用单元的固定字节后取用。发布工具只纳入明确列出的已提交文件。独立检查器核对成员、源码字节、代码及来源，额外固件、缺失文件和错误身份会被拒绝。附件保持不可变，修订发布新版本。

## Windows 状态

[Host checks](https://github.com/GoldJohnKing/NikonFirmwarePatch/actions/workflows/host-checks.yml) 包含跨平台路径检查。手动 Windows 作业按发布 SHA-256 下载最终 ZIP、对照当前提交核对全部成员，再分别用 Python 3.12 和 3.13 从解压目录构建全选固件（工具包的唯一组合，默认身份 04.47.p0），并把结果与指定回归输入的哈希比对；回归默认摘要仍是六组时代的 04.47.p0 参考值，发布裁定后随七组参考更新。运行状态见上述 Actions 链接。

当前功能与测试范围见[验证记录](validation.md)，贡献者与许可见 [NOTICE](../NOTICE.md)。

## English

The seven groups ship in the unreleased toolkit of this fork, based on upstream v0.5.1. A release has two assets: the command-line toolkit ZIP and `SHA256SUMS.txt` covering it. `build_release.py` writes both. The post-production F LUT is not a release asset; it stays in the repository's `luts/` directory and is checked by `validate_f_lut.py`. The macOS app of this fork is removed: the repository and the toolkit no longer carry its source or its guide. Upstream v0.5.1 publishes its own Mac app.

The toolkit ZIP carries what builds and verifies firmware: `patch.py`, `verify.py`, feature source, recipes and icons, tests and checkers, the license, changelog and text guides, plus twenty-eight reviewed precompiled patch units. Eighteen of those units reuse the bytes of the upstream v0.5.1 release toolkit, and ten (the merged extension of the upstream common unit `shared`, the `video-orientation` unit, the `shuttersound` unit, the open-gate fixes unit, whose `.org` layout is rewritten as byte-equivalent `.space` padding for this repository's address-coupling rules, and the six spaf units) are compiled and pinned in this fork with LLVM 19.1.7. Other tracked files stay in the repository and in GitHub’s source archive of the tag: screenshots, the colour report with its figures, data and plotting scripts, the F LUT in `luts/`, earlier validation pages, repository configuration and publisher-only tools. `tools/check_release.py` assigns every tracked file to one of the two lists, and the release tool refuses unassigned files. Original/full modified firmware, camera media, runtimes and compilers are not distributed.

Source checkouts use explicit source compilation or the toolkit of the same release. Independent verification checks the exact input, declared edits, untouched bytes, other modules and identities. `verify.py` detects the groups from their hook sites, and its command line has no `--features`. `resources/compiled.json` pins all twenty-eight units, the shutter-sound unit and the six spaf units among them, and `resources/combinations.json` records the one seven-group selection. Release assets are built from a clean reviewed commit and retain that identity. Windows firmware jobs verify the published toolkit digest and source commit, then build from its extracted files on Python 3.12 and 3.13 and compare the full-selection firmware (the toolkit's one combination; the workflow's default reference identity is 04.47.p0) against the supplied reference digest, whose default is still the six-group 04.47.p0 reference until the release decision.

Publisher reproduction: from the final reviewed clean commit, first fetch the upstream v0.5.1 toolkit ZIP from the upstream release page and digest-check it against SHA-256 `671121880acbd42d21aa1deb967e616b36cfae842d137e9df2b8e4ef51d8b979` before feeding the archive to `build_release.py`. No unit needs a separate compile before that step. `build_release.py` takes every unit by one rule: it uses the bytes that `--compiler` produces from source only when every field equals the record in `resources/compiled.json`, and each other unit must come byte-identical from that upstream archive. The shutter-sound unit follows the same rule, and its pinned compiler is LLVM 19.1.7. After the release toolkit is published, trigger the `firmware_smoke` job by `workflow_dispatch` with `toolkit_sha256`, `regression_sha256` and `release_tag` (this release's fork tag) set to the published values; `regression_version` defaults to the reference-build identity 04.47. The full command block above runs the unit suites `test_compiled_paths.py`, `test_shuttersound_ids.py`, `test_shuttersound_unit.py`, `test_shuttersound_patcher.py`, `test_patch_cli.py`, `test_videoorientation.py` and the fourteen SP AF suites (the eight `test_spaf_diff_*` differential suites among them), and the validators `validate_distribution.py`, `validate_shuttersound.py`, `validate_combinations.py`, `validate_prebuilt_cli.py`, `validate_f_lut.py` and `check_repository.py --all`, with `check_release.py` and `build_release.py` in the same sequence. `validate_shuttersound.py` takes no option. It builds the seven groups with `patch.py --keep` and then runs the unicorn regressions of the shutter-sound unit. `validate_combinations.py` builds the one selection, all seven groups. It verifies the build by request and by detection, runs both CLIs end to end, and refuses every proper subset (the seventh group alone among them), the explicit sixth-group-alone control, the three legacy group names and an unknown name. Further controls change input, identity or single bytes with valid checksums, and the verification must refuse each one by content. Source/prebuilt equivalence is scoped per unit: a unit pinned with the local compiler must reproduce exactly, another unit passes when its bytes match and defers otherwise. `--compiler` defaults to `clang` on PATH.

The scripts of the command block need three dependencies. capstone is needed by `validate_combinations.py`, `validate_prebuilt_cli.py`, `validate_shuttersound.py` and nine unit suites: `test_shuttersound_ids.py`, `test_shuttersound_unit.py`, `test_shuttersound_patcher.py`, `test_patch_cli.py`, `test_videoorientation.py`, `test_spaf_compose.py`, `test_spaf_contract.py`, `test_spaf_freeze.py` and `test_spaf_patcher.py`. `validate_shuttersound.py`, the eight `test_spaf_diff_*.py` differential suites and `test_spaf_toggle_unmocked.py` also need unicorn. The compile classes of `test_shuttersound_unit.py`, the unit compiles of the differential suites and the unit compile of `test_spaf_toggle_unmocked.py` need clang. The pinned version is 19.1.7. The full form of `test_spaf_compose.py`, `test_spaf_contract.py`, `test_spaf_freeze.py`, `test_spaf_patcher.py` and `test_spaf_toggle_unmocked.py` needs the real firmware, and the fixture classes skip without it.
