# 工具包、源码与验证 / Toolkit, source and verification

当前五组工具包为未发布版本（基于上游 XinmiaoZhao v0.5.1）。已经发布的版本、附件与对应提交见 [GitHub Releases](https://github.com/GoldJohnKing/NikonFirmwarePatch/releases)；功能变化见[更新日志](../CHANGELOG.md)。工具包版本与用户选择的固件版本相互独立。

## 发布附件

本 fork 的发布附件只有两个：

| 附件 | 内容 |
|---|---|
| `NikonFirmwarePatch-VERSION-toolkit.zip` | 命令行工具包，见下节 |
| `SHA256SUMS.txt` | 上面附件的 SHA-256 |

后期 F LUT 不作为附件发布，留在仓库的 `luts/` 目录，由 `validate_f_lut.py` 校验。本 fork 不发布 Mac app；上游 v0.5.0 自行发布其 DMG，所需运行文件在本工具包内仍可取得。

## 工具包内容

toolkit ZIP 只收构建和核验固件需要的文件：`patch.py`、`shutter_sound.py`、`verify.py` 与各功能的源码、配方和图标，测试与检查脚本，许可证、更新日志和文字说明（功能指南、已知问题、当前验证），以及二十二份经审阅的预编译补丁单元（十八份复用上游 v0.5.1 工具包字节，四份由本 fork 以 LLVM 19.1.7 编译钉定，其中 open-gate fixes 单元为去 `.org` 的字节等价重写）：

`precapture.bin`、`pixelshift.bin`、`pixelshift-af.bin`、`opengate.bin`、`anamorphic.bin`、`h265.bin`、`log.bin`、`quality.bin`、`shared.bin`、`heif-format.bin`、`heif-capture.bin`、`heif-srgb.bin`、`area-sizes.bin`、`area-formula.bin`、`area-quick.bin`、`area-thumbnail.bin`、`heif-drive.bin`、`heif-icc.bin`、`precapture-menu.bin`、`framing-fixes.bin`、`video-orientation.bin`、`shuttersound.bin`。

其中十八份复用上游 v0.5.0 发布工具包中的字节（打包时逐单元核对钉定配方），另外三份（上游公共单元 shared 的合并扩展、video-orientation、shuttersound）由本 fork 以 LLVM 19.1.7 编译钉定；上游复用单元钉定于 Apple clang 21.0.0。

仓库中的其他文件不进工具包，包括：README 和指南中的截图；色彩报告及其图表、数据和绘图脚本；后期 F LUT（留在 `luts/` 目录）；旧版本的验证页；仓库配置与发布者工具；macOS app 源码（本 fork 不发布 app）。这些文件可以在 GitHub 上查看，或从同一版本的 Source code 归档取得。`tools/check_release.py` 用两张清单把每个已跟踪文件归入“工具包”或“仅仓库”，发布工具拒绝未归类的文件。

不分发原厂或修改后的完整固件、实拍原片、运行库或编译器。Git 克隆与自动 Source code 归档不带补丁机器码；从源码构建时显式使用 `--code-source source`，或使用同一版本的 toolkit。默认预编译模式不调用编译器，也不自动下载缺失文件。

## 构建身份与独立核验

输入为完整原厂 C 3.11，99,051,117 字节，SHA-256 `d67413c2ede6b9ce8887175f20700bd9fbad2a973a4820968c45503d15d80d96`。

`resources/compiled.json` 绑定代码长度、哈希、符号、编译参数及源文件哈希，记录除快门声外的二十个单元；快门声单元由 `resources/shuttersound.json` 钉定。`resources/combinations.json` 记录 31 种五组组合的修改范围。manifest 保存来源提交、功能选择、输出身份与文件哈希。

`verify.py` 独立解封装，检查原始输入、声明窗口、未修改字节、其他模块、身份和校验值。传入 `--features --version --tag` 可同时核对期望的组合与身份。不同组合或不同内容使用不同固件身份。Z8 支持降级与同版本重刷。

## 发布者复现

从最终审阅的干净提交生成源码、文档与附件。先做两步准备：用 LLVM 从源码重编快门声单元，再取得上游 v0.5.0 工具包并核对摘要。下面的 `VERSION` 和 `COMMIT_SHA` 使用本次实际版本和提交：

```sh
python -B tests/test_compiled_paths.py
python -B tests/test_shuttersound_ids.py
python -B tests/test_videoorientation.py
python shutter_sound.py /path/to/Z_8_0311.bin --shutter-sound-only --version 00.01 --output /path/to/shutter-out --code-source source --llvm-bin /path/to/llvm-19.1.7/bin --keep /path/to/shutter-build
sha256sum /path/to/NikonFirmwarePatch-v0.5.0-toolkit.zip # f88181d69b55441dfff44cf7ac838d92d7493ddcdb7b1afef46ff3ed98516c18
python tools/build_release.py --tag VERSION --compiler clang --upstream-toolkit /path/to/NikonFirmwarePatch-v0.5.0-toolkit.zip --shutter-unit /path/to/shutter-build/shuttersound.bin --output /path/to/new-assets
python tools/check_release.py /path/to/new-assets/NikonFirmwarePatch-VERSION-toolkit.zip --commit COMMIT_SHA
python tests/validate_distribution.py --archive /path/to/new-assets/NikonFirmwarePatch-VERSION-toolkit.zip --archive-only --report /path/to/archive-report.json
python tests/validate_shuttersound.py --stock /path/to/Z_8_0311.bin --report /path/to/shuttersound-report.json --llvm-bin /path/to/llvm-19.1.7/bin
python tests/validate_combinations.py --stock /path/to/Z_8_0311.bin --report /path/to/combinations-report.json
python tests/validate_prebuilt_cli.py --stock /path/to/Z_8_0311.bin --report /path/to/prebuilt-cli-report.json
python tests/validate_f_lut.py
python tests/validate_gui_catalog.py
python tools/check_repository.py --all
cd /path/to/extracted/NikonFirmwarePatch-VERSION
python tests/validate_combinations.py --stock /path/to/Z_8_0311.bin --report /path/to/combinations-report.json
python tests/validate_prebuilt_cli.py --stock /path/to/Z_8_0311.bin --report /path/to/prebuilt-cli-report.json
```

`build_release.py` 只生成工具包 ZIP 和对应的 `SHA256SUMS.txt`，F LUT 不再单独打包，留在仓库的 `luts/` 目录由 `validate_f_lut.py` 校验。`--shutter-unit` 传入准备步骤在 `--keep` 目录产出的 `shuttersound.bin`（构建时与 `resources/shuttersound.json` 的钉定字节核对，对不上会拒绝），`--upstream-toolkit` 传入从上游 v0.5.1 发布页取得的工具包 zip（先用上面 `sha256sum` 一行的摘要核对），逐个核对沿用单元的固定字节后取用。发布工具只纳入明确列出的已提交文件。独立检查器核对成员、源码字节、代码及来源，额外固件、缺失文件和错误身份会被拒绝。附件保持不可变，修订发布新版本。

## Windows 状态

[Host checks](https://github.com/GoldJohnKing/NikonFirmwarePatch/actions/workflows/host-checks.yml) 包含跨平台路径检查。手动 Windows 作业按发布 SHA-256 下载最终 ZIP、对照当前提交核对全部成员，再分别用 Python 3.12 和 3.13 从解压目录构建两种组合，并把五组全选固件与指定回归输入的哈希比对。运行状态见上述 Actions 链接。

当前功能与测试范围见[验证记录](validation.md)，贡献者与许可见 [NOTICE](../NOTICE.md)。

## English

The five groups ship in the unreleased toolkit of this fork, based on upstream v0.5.1. A release has two assets: the command-line toolkit ZIP and `SHA256SUMS.txt` covering it. `build_release.py` writes both. The post-production F LUT is not a release asset; it stays in the repository's `luts/` directory and is checked by `validate_f_lut.py`. The fork does not ship the Mac app; upstream v0.5.1 publishes its own DMG, and the runtime files it needs remain in this toolkit.

The toolkit ZIP carries what builds and verifies firmware: `patch.py`, `shutter_sound.py`, `verify.py`, feature source, recipes and icons, tests and checkers, the license, changelog and text guides, plus twenty-two reviewed precompiled patch units. Eighteen of those units reuse the bytes of the upstream v0.5.1 release toolkit, and four (the merged extension of the upstream common unit `shared`, the `video-orientation` unit, the `shuttersound` unit and the open-gate fixes unit, whose `.org` layout is rewritten as byte-equivalent `.space` padding for this repository's address-coupling rules) are compiled and pinned in this fork with LLVM 19.1.7. Other tracked files stay in the repository and in GitHub’s source archive of the tag: screenshots, the colour report with its figures, data and plotting scripts, the F LUT in `luts/`, earlier validation pages, repository configuration, publisher-only tools, and the macOS app source. `tools/check_release.py` assigns every tracked file to one of the two lists, and the release tool refuses unassigned files. Original/full modified firmware, camera media, runtimes and compilers are not distributed.

Source checkouts use explicit source compilation or the toolkit of the same release. Independent verification checks the exact input, declared edits, untouched bytes, other modules and identities; `resources/combinations.json` records the 31 five-group selections. Release assets are built from a clean reviewed commit and retain that identity. Windows firmware jobs verify the published toolkit digest and source commit, then build from its extracted files on Python 3.12 and 3.13 and compare the five-group full-selection firmware against the supplied reference digest.

Publisher reproduction: from the final reviewed clean commit, first produce the shutter-sound unit by running `shutter_sound.py` on the stock input with `--shutter-sound-only --version 00.01 --output <dir> --code-source source --llvm-bin <llvm> --keep <dir>`; the unit is the `shuttersound.bin` written into the keep directory, and the build checks it against the pinned recipe in `resources/shuttersound.json`. Then fetch the upstream v0.5.0 toolkit ZIP from the upstream release page and digest-check it against SHA-256 `f88181d69b55441dfff44cf7ac838d92d7493ddcdb7b1afef46ff3ed98516c18` before feeding the unit and the archive to `build_release.py`. The full command block above also runs the unit suites `test_compiled_paths.py`, `test_shuttersound_ids.py` and `test_videoorientation.py` and the validators `validate_distribution.py`, `validate_shuttersound.py`, `validate_combinations.py`, `validate_prebuilt_cli.py`, `validate_f_lut.py`, `validate_gui_catalog.py` and `check_repository.py --all`, with `check_release.py` and `build_release.py` in the same sequence.
