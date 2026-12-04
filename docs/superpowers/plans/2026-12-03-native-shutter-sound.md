# 自定义快门声原生化实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 把自定义快门声从叠加层改成 features.py 组合体系内的第六个原生功能组，六组全选成为唯一支持的组合。

**Architecture:** 单元以 unity 翻译单元重编译进代码洞 0x40981000，零槽机制保留，25 条补丁与 3 张只读表全部转配方编辑，叠加器、macOS 应用与旧 31 条配方退役，sp_af.py 去掉快门声第四层并改为消费等长基底（spec 4.10 两阶段）。先备好单元与钉定并退役叠加链（T1 到 T4），再一次性翻转组合守卫并重冻结（T5、T6），最后接 CLI、unicorn、发布链与文档（T7 到 T10）。

**Tech Stack:** Python 3 + capstone 5.0.7 + unicorn 2.1.4（uv 管理）、LLVM 19.1.7（clang/ld.lld/llvm-nm/llvm-objcopy/llvm-objdump）、AArch64 裸机 C 与文件级汇编。

**Spec:** docs/superpowers/specs/2026-12-03-native-shutter-sound-design.md（同分支。编辑集、钩子表、洞普查、先例、SP 共处见 spec 第 2、4 节，计划不重复表格，只引用节号。）

## Global Constraints

- 工作树：/home/gjk/git-repos/Nikon_Z8_RE/refs/NikonFirmwarePatch/.worktrees/native-shutter-sound，分支 feature/native-shutter-sound，基线 all-in-one 64e954d（sp-af 已并入，两阶段适配见 spec 4.10）。主工作树在 all-in-one，不得改动其状态。
- 前置一（环境）：每次 shell 会话先 `source /home/gjk/git-repos/Nikon_Z8_RE/tools/env.sh`，把 LLVM 19.1.7 的 clang/ld.lld/llvm-nm/llvm-objcopy/llvm-objdump 放进 PATH。
- 前置二（预编译单元）：工作树的 resources/ 下没有任何 .bin（*.bin 被 gitignore）。首次开工前从主工作树拷贝全部 22 个：`cp /home/gjk/git-repos/Nikon_Z8_RE/refs/NikonFirmwarePatch/resources/*.bin resources/`。它们是本地工件，不进 git。
- 前置三（输入）：`ln -s /home/gjk/git-repos/Nikon_Z8_RE/refs/NikonFirmwarePatch/firmware/Z_8_0311.bin firmware/Z_8_0311.bin`。SP 回归另需 vendor 二进制：从主工作树 `vendor/SP-z8-spd-v36lite/data/` 拷 core_lite.bin 与 arena_v35.bin。缺项测试按仓库惯例 SKIP。
- 单元源禁 `.org`。被外部冻结字节引用的数据放固定子窗。emit 区内指向单元跨度的 qword 只允许指向已登记入口。
- 仓库不携带原厂指令字节：槽位回填字节来自用户输入，配方只存哈希。
- vendored 九文件（z8shuttersound/firmware/）零改动：重名标签与入口转发一律用 include 前宏包裹，不改 vendored 文本。
- 组名 `custom-shutter-sound`。组合唯一档案 id `z8-c311-groups-v2-111111`。
- 固定地址：洞窗 0x40981000..0x40990000，SPECS limit 0x40986000（链接器守住数据子窗起点），rp 0x40986000、ep 0x40987000、cp 0x40988000。
- 验证特征点 0x40E3133C。loader 组地板 custom-shutter-sound 取 0x40990000。
- 提交信息用仓库英文风格（feat:/fix:/docs:/test:/freeze:）。
- 每个测试命令一律加 `python3 -B` 前缀。三个验证脚本的 --stock 与 --report 是必填参数，Run 命令显式传参。

## Review Focus

1. 子集选择请求（例如 compose(['video-recording']) 或 patch.py --check 的子集）：必须得到守卫的明确拒绝，不能抛 KeyError。测试在 T6 的 validate_combinations 负控与 test_videoorientation 子集负控。
2. 输入固件在钩子位点的字节与钉定不符（换固件或篡改输入）：回填后的 filled_sha256 断言必须让构建大声失败。测试在 T5 的 doctored 输入负控。
3. 旧 schema-3 归档喂给新 check_release：必须被明确拒绝（不做兼容层，校验旧归档用旧标签的工具链）。测试在 T9 的拒绝负控。
4. `--keep` 产物的 symbols.txt 格式漂移：unicorn Lab 按 nm -n 三列解析，格式错则 27 项全崩。测试即 T8 的 verify_integration 重跑本身。
5. patch.py 无参数调用：必须直接构建全选产物，不得停留在交互菜单等输入。测试在 T7 的 CLI 端到端。
6. SP 的 boot 前缀：除 0x80E8 的 8 字节豁免外，改坏任何前缀字节都必须让 sp_af 构建失败。测试在 T6 的 SP 负控。

---

### Task 1: unity 源与 SPECS 登记

**Files:**
- Create: `z8shuttersound/src/firmware.c`
- Modify: `z8patch/compiled.py`（SPECS 字典加条目；`source_files()` 加 z8shuttersound/src 与 z8shuttersound/firmware 的枚举分支）
- Modify: `z8patch/linker.py`（对未定义且形如 original_<hex> 的符号按绝对地址解析，照 z8patch/asm.py:36-38 的先例；保留 ±128 MB 范围检查。实现者裁定 Ruling 3 从 T2 挪入：T1 的链接验收依赖它）
- Test: `tests/test_shuttersound_unit.py`（新建，含 LinkerOriginalSymbolTests）

**Interfaces:**
- Produces: `SPECS['shuttersound'] = dict(source='z8shuttersound/src/firmware.c', flags=FLAGS+['-fno-pic','-march=armv8-a','-mno-outline-atomics','-DM2_CONFIRM_IMPORT=1','-DM2_CONFIRM_RETRY=1','-DM2_STAGED_CONFIRM=1'], cave=0x40981000, limit=0x40986000, entry='m2_notice_slot')`。后续任务用 `z8patch.compiled.compile_unit('shuttersound', compiler)` 与 `load('shuttersound', ...)` 访问它。
- Produces: 单元符号集须含 `m2_notice_slot`（入口转发桩）、`m2_notice_slot_impl`、`hook_api` 等十组 hook 与 `displaced_*`、`notice_slot_0..63`、`callback_slots`、`mark2_discovery_submit`、`mark2_sound_refresh`、`mark2_outer_type_text`、`mark2_discovery_label`，以及 verify_integration 按名取用的 13 个符号（m2_notice_slot、m2_notice_retired、m2_composite、m2_cxx_stop、m2_flags、m2_restore_for_audio、m2_bind_file、m2_import、mark2_outer_type_text、mark2_picker_label、m2_native_import、m2_native_import_buffered、buffered_read，以 verify_integration.py 的 SYMS 与 import 事件键为准）。

- [ ] **Step 1: 写失败测试**

`tests/test_shuttersound_unit.py`，`ShuttersoundUnitTests`（编译器缺失时整类 SKIP）：

```python
def test_entry_at_cave_base_and_size_bound(self):
    code, symbols = self.compile()   # 经 z8patch.compiled.compile_unit + link
    self.assertEqual(symbols['m2_notice_slot']['va'], '0x40981000')
    self.assertLessEqual(len(code), 0x40986000 - 0x40981000)

def test_displaced_slots_are_zero(self):
    # displaced_api/pcm/flags/terminal/fast_timer/composite/cxx_stop/
    # notice_sync_end/notice_async_end/label 十个符号处 4 字节全零

def test_unicorn_symbols_present(self):
    # verify_integration 依赖的 13 个符号名全部存在（防未来内联删除，含 import 事件键 m2_import）

def test_source_has_no_org_and_pinned_label_constants(self):
    # firmware.c 源文本不含 .org；0xD00 与 0xD15 出现且与 spec 钉值一致

def test_linker_resolves_original_symbols(self):
    # 最小 .c：文件级 __asm__ 含 "b original_40e31340"，经 link() 链接后
    # 该指令解码为到 0x40E31340 的直接分支；出 ±128 MB 的符号抛错
```

- [ ] **Step 2: 运行确认失败**

Run: `source /home/gjk/git-repos/Nikon_Z8_RE/tools/env.sh && uv run --with capstone==5.0.7 python3 -B tests/test_shuttersound_unit.py`
Expected: FAIL（SPECS 无 shuttersound 条目，源文件不存在）。

- [ ] **Step 3: 实现 firmware.c 与 SPECS 条目**

firmware.c 按 spec 4.2 写 unity 包装。include 顺序 adapter.c（入口用 `#define m2_notice_slot m2_notice_slot_impl` 包裹，随后在文件级汇编的 .text.entry 里放 4 字节 `b m2_notice_slot_impl` 转发桩）、hooks 文件级 `__asm__` 块、picker.c（用 `#define file picker_file` 包裹，隔离与 profile_native.c 的 struct file 重名）、mark2_import.c、mark2_native_file.c、profile.c、profile_native.c、runtime.c。hooks 块的内容按 `z8shuttersound/builder.py:78-104` 的生成逻辑移植：十个回跳写 `b original_<hex>`（未定义符号，如 `b original_40e31340`，约定同 z8videoorientation/src/hooks.S:228）、十个回放槽写 `.inst 0`、64 个 notice_slot thunk、`.rodata.callbacks` 的 64 个 `.quad`、`mark2_discovery_label` 拦截。z8patch/linker.py 在解析重定位时遇到未定义符号且名字匹配 original_[0-9a-f]+ 时，取其十六进制为绝对地址，走与分支重定位相同的距离检查。SPECS 条目按 Interfaces 块的值写入。`source_files()` 的指纹须覆盖 unity 源与 vendored firmware/ 全部文件。

- [ ] **Step 4: 运行确认通过**

Run: `uv run --with capstone==5.0.7 python3 -B tests/test_shuttersound_unit.py`
Expected: PASS（编译器在 PATH 时）。

- [ ] **Step 5: 回归既有套件**

Run: `uv run --with capstone==5.0.7 python3 -B tests/test_compiled_paths.py`
Expected: PASS（UNITS 未动，叠加产品未触碰）。

- [ ] **Step 6: 提交**

```bash
git add z8shuttersound/src/firmware.c z8patch/compiled.py z8patch/linker.py tests/test_shuttersound_unit.py
git commit -m "feat: the unity shutter sound unit and original-symbol resolution"
```

### Task 2: 冻结工具

**Files:**
- Modify: `z8shuttersound/builder.py`（新增 freeze 路径；本任务不删旧函数，删除在 T3）
- Modify: `tools/compile_units.py`（为请求 record layouts 的单元补 `-Xclang -fdump-record-layouts -fsyntax-only` 转储）
- Test: `tests/test_shuttersound_unit.py`（追加 `ShuttersoundFreezeTests`，需固件与编译器齐备）

**Interfaces:**
- Produces: `z8shuttersound/builder.py::freeze(compiler: str, stock_eg: bytes) -> dict`。返回 recipe dict，键与现有 resources/shuttersound.json 的 schema 一致：`bytes`、`sha256`（零槽版）、`filled_sha256`（回填版）、`compiler`、`symbols`（nm -n 文本）、`record_layouts`（转储文本）。T4 用它装钉。
- Consumes: T1 的 SPECS 条目、已解析的 original_<hex> 回跳与入口转发。

- [ ] **Step 1: 写失败测试**

```python
def test_freeze_recipe_shape(self):
    recipe = builder.freeze(CLANG, stock_eg)
    self.assertEqual(set(recipe), {'bytes','sha256','filled_sha256','compiler','symbols','record_layouts'})
    self.assertNotEqual(recipe['sha256'], recipe['filled_sha256'])

def test_freeze_fill_matches_stock_words(self):
    # 回填后的单元在十个 displaced 符号处的字节 == stock_eg 在 spec 2.3 十个位点的字节

def test_record_layouts_cover_state_and_picker(self):
    # 'struct state' 与 'struct picker' 出现在转储里
```

- [ ] **Step 2: 运行确认失败**

Run: `uv run --with capstone==5.0.7 python3 -B tests/test_shuttersound_unit.py`
Expected: FAIL（freeze 不存在）。固件缺失时先建 Global Constraints 里的软链。

- [ ] **Step 3: 实现 freeze**

freeze 用 `z8patch.compiled.compile_unit('shuttersound', compiler)` 编译链接，断言 `.inst 0` 落位，从 stock_eg 读十个原厂字回填（位点形状断言沿用 builder.py:79 与 :149 的两条 BL 检查），计算两个 sha 与符号表，产出 record layouts 转储。不动 builder 旧的 build/pack 路径。

- [ ] **Step 4: 运行确认通过**

Run: `uv run --with capstone==5.0.7 python3 -B tests/test_shuttersound_unit.py`
Expected: PASS。

- [ ] **Step 5: 提交**

```bash
git add z8shuttersound/builder.py tools/compile_units.py tests/test_shuttersound_unit.py
git commit -m "feat: the shutter sound freeze tool with record layouts"
```

### Task 3: 叠加产品退役与 SP 适配一阶段

**Files:**
- Delete: `shutter_sound.py`、`z8shuttersound/stack.py`、`tests/validate_shuttersound.py`
- Modify: `z8shuttersound/builder.py`（删除旧 build/pack/RX/BSS 编辑路径，只留冻结）
- Modify: `sp_af.py`（按 spec 4.10 第一阶段：删 `from z8shuttersound import stack` 及 stack.LLVM 两处引用（:135、:180）；删 `from shutter_sound import module_name/identity`（:48、:74），内化为自有常量；第四层 stack.stack/stack.pack（:59、:62）换成 `package.replace_eg` 等长打包（先例 patch.py:58）；独立回读 stack.unpack（:78）改 `Package(candidate).eg`；删只服务快门声层的 --code-source、--llvm-bin、--keep 三参（:146-149、:163-164）；:79 的 len(eg) > STOCK_BYTES 改为等于；manifest 与 --check 输出删 shutter_sound、shutter_sound_patches 与旧 module_name 字段（:129、:176-177、:205、:211）；窗口并集审计的 sound patches 并入 base edits）
- Modify: `tests/test_spaf_cli.py`、`tests/validate_spaf.py`（无第四层流程）
- Modify: `tools/check_repository.py`（修基线存量红：vendor 目录显式豁免，按 vendor/SP-z8-spd-v36lite.lock.json 的锁哈希核对后放行）
- Modify: `tools/check_release.py`、`tests/test_compiled_paths.py`（名单与 CODE_FILES 算术去掉叠加专属条目，最小改动保绿；manifest 与发布链的完整改造在 T9）
- Modify: `z8shuttersound/source-provenance.json`（public_port_files_sha256 段记录的 builder.py 与 stack.py 哈希过期，更新或删除该段）
- Test: 既有套件回归（无新测试文件）

**Interfaces:**
- Consumes: T2 的 freeze 已可用（builder 不再被 stack.py 引用）。
- Produces: 仓库里不再存在叠加构建入口。sp_af 产物为五组加 SP，暂无自定义快门声（分支内过渡态，T6 恢复）。`z8shuttersound/verify_integration.py` 与 `verify_staged.py` 保留为孤儿文件，T8 重接。

- [ ] **Step 1: 删除叠加链并改造 sp_af.py**

删三个文件与 builder.py 里 stack.py 调用过的追加、layout.ld 生成、pack、RX、BSS 编辑函数。sp_af.py 按 Files 块与 spec 4.10 第一阶段改造，产物模块 2 回到等长。

- [ ] **Step 2: 修 check_repository 的 vendor 豁免**

vendor 六个已提交文件按锁哈希核对后放行，配负控：篡改任一 vendor 文件时 check_repository 必须仍然拒绝。修完在主基线口径上确认 `check_repository.py --all` 退出码 0。

- [ ] **Step 3: 名单与算术同步到绿**

Run: `uv run --with capstone==5.0.7 python3 -B tests/test_compiled_paths.py && uv run python3 tools/check_repository.py --all`
Expected: PASS（含 vendor 豁免与负控）。

- [ ] **Step 4: 五组产品回归对照**

Run: `source /home/gjk/git-repos/Nikon_Z8_RE/tools/env.sh && uv run --with capstone==5.0.7 python3 patch.py firmware/Z_8_0311.bin --features video-recording log-colour still-photo-tools raw-precapture video-orientation --version 04.07 --tag p0 --output /tmp/opencode/ss-regression`
Expected: 构建成功，产物包 sha256 等于 8120be17cf9dd937c0d14e1e414bb7169ff3c322813a186aa215b1f6ea456b64（docs/validation.md 钉定的五组全选 04.07.p0 参考值）。

- [ ] **Step 5: SP 产品回归对照**

Run: `uv run --with capstone==5.0.7 python3 -B tests/validate_spaf.py --stock firmware/Z_8_0311.bin`
Expected: PASS（无第四层流程下全链路：构建、独立核验、确定性、负控、CLI 端到端）。需要 vendor 二进制与真固件，见 Global Constraints 前置三。

- [ ] **Step 6: 提交**

```bash
git add -A
git commit -m "feat: retire the stacked shutter sound and drop the sp-af sound layer"
```

### Task 4: 装钉

**Files:**
- Modify: `resources/compiled.json`（加 shuttersound 条目）
- Modify: `resources/shuttersound.bin`（重生成，零槽，新基址；不进 git，只随发布工具包分发）
- Modify: `resources/shuttersound.json`（重生成）
- Modify: `tests/test_compiled_paths.py`（UNITS 与 FOLDERS 加 shuttersound，CODE_FILES 算术定稿）
- Test: `tests/test_compiled_paths.py`

**Interfaces:**
- Produces: `z8patch.compiled.load('shuttersound', 'prebuilt')` 与 `load('shuttersound', 'source', compiler)` 都可用且逐字节一致。T5/T6 依赖此接口。
- Produces: `resources/shuttersound.json` 的 `filled_sha256` 是 T5 回填断言的钉值。

- [ ] **Step 1: 写失败测试**

test_compiled_paths 的 UNITS 加 `'shuttersound'`，FOLDERS 相应加映射。预编译装载测试要求 resources/shuttersound.bin 的长度与 sha256 与 compiled.json 一致。

Run: `uv run --with capstone==5.0.7 python3 -B tests/test_compiled_paths.py`
Expected: FAIL（钉未装）。

- [ ] **Step 2: 跑冻结并装钉**

用 T2 的 freeze 与 tools/compile_units.py 产出候选：compiled.json 条目、shuttersound.bin、shuttersound.json。核对三项后装进 resources/。装钉时断言单元尺寸不超过 0x40986000 - 0x40981000。审计口径按 spec 4.5：字级增量差异只作参考（段序与函数序重排属预期），验收是 T8 的 unicorn 27 加 13 项行为等价与本任务的结构断言（入口在洞基址、零槽、符号齐全）。

- [ ] **Step 3: 运行确认通过**

Run: `uv run --with capstone==5.0.7 python3 -B tests/test_compiled_paths.py && uv run --with capstone==5.0.7 python3 -B tests/test_shuttersound_unit.py`
Expected: PASS。

- [ ] **Step 4: 提交**

```bash
git add resources/compiled.json resources/shuttersound.json tests/test_compiled_paths.py
git commit -m "freeze: the native shuttersound unit pin"
```

（resources/shuttersound.bin 受 *.bin gitignore 约束不进 git，不加入提交。）

### Task 5: patcher 与静态契约

**Files:**
- Create: `z8shuttersound/patcher.py`
- Modify: `z8patch/contract.py`（`C_UNIT_ENTRY_CONTRACT` 加 `'shuttersound': ('mark2_discovery_submit', 'mark2_sound_refresh')`）
- Modify: `tests/test_videoorientation.py`（`CENSUS` 加行 `(0x40981000, 0x40990000, 'shuttersound unit window')`，SPECS 不相交断言自然覆盖）
- Modify: `z8patch/shared.py`（loader 组地板表加 `custom-shutter-sound: 0x40990000`）
- Test: `tests/test_shuttersound_patcher.py`（新建）

**Interfaces:**
- Produces: `z8shuttersound/patcher.py::build_main(eg: bytes, code: bytearray, symbols: dict, img, detail: dict) -> None`。eg 为 stock 载荷；code 为零槽单元字节（bytearray，函数内回填并放置）；symbols 为名字到 int VA 的符号表（含 `displaced_*`）；img 为 `z8prores.menu.Image`；detail 填 `detail['custom-shutter-sound']` 事实字典。T6 的 compose 分支按此签名调用。
- 常量：`CAVE=0x40981000`、`UNIT_LIMIT=0x40986000`、`RP_AT=0x40986000`、`EP_AT=0x40987000`、`CP_AT=0x40988000`、`DETECTION=0x40E3133C`。
- 编辑集：spec 4.3 的 25 条加 3 张表加单元落洞，前像值全部来自 spec 2.3 与 2.4 表。

- [ ] **Step 1: 写失败测试**

`tests/test_shuttersound_patcher.py`（固件缺失时 SKIP；单元用 `load('shuttersound','prebuilt')` 取钉定字节）：

```python
def test_fills_slots_and_pins_filled_sha(self):
    # build_main 后 code 十个槽 == eg 对应位点字节；sha256(code) == recipe['filled_sha256']

def test_edit_inventory(self):
    # img 编辑含：单元落洞（expect_zero）；rp/ep/cp 三个子窗；
    # 0x40E3133C 分支目标为 hook_api 的 VA；0xA028CB040 写 0x40986000；
    # 0xA028CB050 写 6；0x401680E8 写 0x2090000；0x405A5618 为 BL；
    # 无 0xA02AAB050/0xA02AAB120 两条（RX 已取消）

def test_doctored_hook_site_rejected(self):
    # 篡改 eg 在 0x40E3133C 的 4 字节后 build_main 必须抛异常

def test_store_census_on_hand_written_asm(self):
    # assert_no_cave_store_targets 只对 .text.hooks 与 .text.labels 两段跑
    # （按符号表切区间），零白名单（spec 4.4）
```

- [ ] **Step 2: 运行确认失败**

Run: `uv run --with capstone==5.0.7 python3 -B tests/test_shuttersound_patcher.py`
Expected: FAIL（模块不存在）。

- [ ] **Step 3: 实现 patcher**

按 spec 4.2 与 4.3 实现：零槽回填加 filled_sha256 断言；单元单条 expect_zero 落洞；三张表按 spec 2.4 的构成从 eg 克隆生成（rp 第 6 行 label id 0xD00、value id 0x7E20；ep 的 21 份克隆自 0x43D64E70 处的首 qword 0x43D9EDC0；cp 的 0xC40 加 41 份 0x00）写入三个子窗；25 条编辑按 spec 4.3 六组逐条 `img.put`，分支与 BL 用 z8patch/image.py 的编码助手；分类器四条由全镜像 MOVZ/MOVK 链扫描定位并断言恰一组；存储普查按 Interfaces 只跑两段手写汇编，零白名单。detail 事实含洞零断言结果、单元 sha、槽回填、编辑计数。

- [ ] **Step 4: 运行确认通过**

Run: `uv run --with capstone==5.0.7 python3 -B tests/test_shuttersound_patcher.py && uv run --with capstone==5.0.7 python3 -B tests/test_videoorientation.py`
Expected: PASS。

- [ ] **Step 5: 提交**

```bash
git add z8shuttersound/patcher.py z8patch/contract.py z8patch/shared.py tests/test_videoorientation.py tests/test_shuttersound_patcher.py
git commit -m "feat: the native shutter sound patcher with the contract entries"
```

### Task 6: 组合并与产品翻转

**Files:**
- Modify: `features.py`（FEATURES 加 `custom-shutter-sound`；`selected_features()` 加全选守卫；compose 分支）
- Modify: `tools/review_recipes.py`（单档案模式）
- Modify: `resources/combinations.json`（31 档案退役为 1 档案 `z8-c311-groups-v2-111111`）
- Modify: `tools/check_repository.py`（REVIEWED_RECIPES_SHA 重算）
- Modify: `verify.py`（order 元组、探测点表加 `custom-shutter-sound: 0x40E3133C`；删除 --features 参数）
- Modify: `z8patch/contract.py`（verify_contract 加 custom-shutter-sound 固定事实段）
- Modify: `z8spaf/overlay.py`（spec 4.10 第二阶段：ALL_FEATURES_PROFILE 改读六组全选单档案键；链安全扫描改恰两处，洞内回跳与 0x40F41290 两处分别校验字节来源；`_check_boot_prefix` 加 0x80E8 的 8 字节豁免，值须等于 0x2090000，其余前缀逐字节等于 stock）
- Modify: `tests/validate_combinations.py`（单腿加负控）
- Modify: `tests/test_videoorientation.py`（九处子集 compose 调用点 :1201、:1232、:1311、:1401、:1851、:1870、:1910、:1928、:1944 改为六组全选断言或子集拒绝负控；改用 prebuilt 模式；:1404 的 verify_contract features 同步）
- Modify: `tests/test_spaf_repoint.py`（PROFILE_KEY 夹具改六组键；「第二指向者」负控改「第三指向者」）
- Modify: `tests/test_spaf_overlay.py`（build_synth 夹具补一条合成洞内回跳）
- Modify: `tests/validate_prebuilt_cli.py`（六组全选；本任务仍传六组 --features，T7 才删参数）
- Test: 上述测试文件

**Interfaces:**
- Consumes: T5 的 `patcher.build_main(eg, code, symbols, img, detail)` 与 T4 的 `load('shuttersound', ...)`。
- Produces: `features.compose(eg, features, ...)` 只接受六组全选；`features.build(...)` 产出六组全选固件。

- [ ] **Step 1: 写失败测试**

validate_combinations 重写为：一只构建腿（六组全选、prebuilt 与 source 两态、构建后请求式与探测式验证）加四类负控（`['video-recording']` 子集拒绝、`['custom-shutter-sound']` 单选拒绝、旧组名 `framing`/`video-quality`/`photo-tools` 轮换拒绝、`'not-a-feature'` 未知名拒绝）。断言模块长度恒为 81,807,711。

Run: `source /home/gjk/git-repos/Nikon_Z8_RE/tools/env.sh && uv run --with capstone==5.0.7 python3 -B tests/validate_combinations.py --stock firmware/Z_8_0311.bin --report /tmp/opencode/comb-report.json --compiler "$(which clang)"`
Expected: FAIL（FEATURES 仍为五组，守卫不存在）。

- [ ] **Step 2: 实现翻转**

features.py：FEATURES 元组末尾加 `custom-shutter-sound`；`selected_features()` 加守卫（选择不等于 set(FEATURES) 即抛错，消息写明唯一支持的组合，compose、build、compatibility 全部经过它）；加分支，照 precapture 分支的形态：

```python
code, meta = load('shuttersound', code_source, compiler)
entries = {k: int(v['va'], 16) for k, v in meta['symbols'].items()}
record('shuttersound', len(code), entries)
z8shuttersound.patcher.build_main(eg, bytearray(code), entries, img, detail)
```

loader 调用把 custom-shutter-sound 传入组列表。

- [ ] **Step 3: 重冻结配方**

review_recipes.py 改单档案模式（只生成六组全选一条），跑出 combinations.json，check_repository.py 的 REVIEWED_RECIPES_SHA 同步。旧 31 档案删除。

- [ ] **Step 4: verify 接线、测试改写与 SP 适配二阶段**

verify.py 与 verify_contract 固定事实段按 spec 4.4 的清单接入（洞零、单元 sha、filled sha、callback_slots 64 qword 指向单元内、十条钩子分支解码进洞、BSS 尺寸字、五条镜像编辑、三子窗、loader 地板不低于 0x40990000）。verify.py 删除 --features 参数，CLI 只走自动检测。test_videoorientation 的九处子集配方测试按 Files 块改写为六组全选断言加子集拒绝负控，改用 prebuilt 模式。validate_prebuilt_cli 改六组全选（仍传 --features）。SP 二阶段按 spec 4.10 与本任务 Files 块改造 z8spaf/overlay.py 与两个 SP 测试，boot 前缀豁免按 Review Focus 6 配负控（改坏 0x80E8 以外的前缀字节必须被拒）。sp_af 的基底经 list(FEATURES) 自动变为六组全选。

- [ ] **Step 5: 运行确认通过**

Run: `uv run --with capstone==5.0.7 python3 -B tests/validate_combinations.py --stock firmware/Z_8_0311.bin --report /tmp/opencode/comb-report.json --compiler "$(which clang)" && uv run --with capstone==5.0.7 python3 -B tests/validate_prebuilt_cli.py --stock firmware/Z_8_0311.bin && uv run --with capstone==5.0.7 python3 -B tests/test_videoorientation.py && uv run --with capstone==5.0.7 python3 -B tests/test_shuttersound_patcher.py && uv run --with capstone==5.0.7 python3 -B tests/test_spaf_repoint.py && uv run --with capstone==5.0.7 python3 -B tests/validate_spaf.py --stock firmware/Z_8_0311.bin`
Expected: 全 PASS（validate_spaf 缺 vendor 或固件时 SKIP）。

- [ ] **Step 6: 提交**

```bash
git add -A
git commit -m "feat: the six-group all-on compose with the single frozen recipe"
```

### Task 7: patch.py CLI

**Files:**
- Modify: `patch.py`（删交互式组选择菜单、`--features`、`--interactive`；加 `--keep`）
- Modify: `tests/validate_combinations.py`、`tests/validate_distribution.py`（去掉 CLI 调用里的 --features 传参）
- Test: `tests/test_patch_cli.py`（新建）

**Interfaces:**
- Produces: `python3 patch.py <stock> --version NN.NN --tag xx --output DIR` 直接构建六组全选产物，无参数特征选择。`--keep DIR` 落盘 payload.bin、symbols.txt、record-layouts.txt 三件。T8 的验证脚本消费这三件。

- [ ] **Step 1: 写失败测试**

```python
def test_default_builds_all_six_without_interaction(self):
    # 子进程跑 patch.py（stdin 关闭），退出码 0，输出目录含
    # Z_8_0000.bin/manifest.json/SHA256SUMS.txt，模块 2 长度 81807711

def test_features_flag_removed(self):
    # --features video-recording 退出码非零（argparse unrecognized arguments）

def test_keep_artifacts(self):
    # --keep 目录含 payload.bin/symbols.txt/record-layouts.txt；
    # symbols.txt 首行匹配 nm -n 三列格式（地址 制 类型 符号），
    # 类型列接受 T/D/R/t 等真实字母与 `?`（shuttersound 钉表来自
    # compile_unit，不报绑定类型，Ruling 见台账）
```

- [ ] **Step 2: 运行确认失败**

Run: `uv run --with capstone==5.0.7 python3 -B tests/test_patch_cli.py`
Expected: FAIL。

- [ ] **Step 3: 实现 CLI 改造**

删交互菜单、`--features`、`--interactive`（spec 4.7：应用移除后无调用方；validate_combinations 与 validate_distribution 的调用同步去参数）；无参数即全选；`--keep` 从构建产物与钉定配方落盘三件（symbols.txt 用 nm -n 文本，record-layouts.txt 在 prebuilt 态取 resources/shuttersound.json，source 态由构建期转储写同一路径）。

- [ ] **Step 4: 运行确认通过**

Run: `uv run --with capstone==5.0.7 python3 -B tests/test_patch_cli.py`
Expected: PASS。

- [ ] **Step 5: 提交**

```bash
git add patch.py tests/test_patch_cli.py tests/validate_combinations.py tests/validate_distribution.py
git commit -m "feat: the single-product patch cli without feature selection"
```

### Task 8: unicorn 重接

**Files:**
- Create: `tests/validate_shuttersound.py`（原生版：构建 --keep 后跑 Lab）
- Test: 自身（即 Files 里的脚本）

**Interfaces:**
- Consumes: T7 的 `--keep` 三件产物；`z8shuttersound/verify_integration.py` 与 `verify_staged.py` 调用（verify_integration 的 import 事件键改为 m2_import 入口，两行键控级修正，依据 spec 2.7 的内联裁定）。注意 verify_integration.py:6 在导入时读 sys.argv[1]，脚本先设好 sys.argv 再导入（27 加 13 项是一次调用完成）。

- [ ] **Step 1: 写验证脚本**

脚本流程：设 sys.argv 后导入 Lab；调 patch.py 构建六组全选到临时输出目录加 `--keep`；把 keep 目录交给 verify_integration 的 Lab 跑 27 项；跑 verify_staged 的 13 项；汇总 PASS/FAIL 与退出码。

- [ ] **Step 2: 运行**

Run: `uv run --with capstone==5.0.7 --with unicorn==2.1.4 python3 -B tests/validate_shuttersound.py`
Expected: 27 项与 13 项全 PASS。若 Lab 因地址或结构偏移崩坏，按 spec 2.7 的预期是零行修改；有出入则修 Lab 并在提交信息记录原因。

- [ ] **Step 3: 提交**

```bash
git add tests/validate_shuttersound.py
git commit -m "test: rewire the unicorn shutter sound suites onto the native build"
```

### Task 9: macOS 应用移除与发布链

**Files:**
- Delete: `macos/`（整目录，30 个文件）、`docs/macos-app.md`、`resources/gui-catalog.json`、`tests/validate_gui_catalog.py`、`docs/images/macos-app-*.png`（8 张）
- Modify: `tools/check_release.py`（删 macos 与 gui-catalog 的 SOURCE_FILES 及截图归类；manifest schema 升 4，删 shuttersound_unit 段；CODE_FILES 与 SOURCE_FILES 白名单定稿，含 SP 合并带进的 19 个未归类文件与本分支文档，docs/superpowers/ 整目录入仅仓库清单）
- Modify: `tools/check_repository.py`（SCREENSHOTS 集合去掉 8 张应用截图）
- Modify: `tools/build_release.py`（删 `--shutter-unit` 参数；shuttersound.bin 按普通单元资源读入；manifest schema 升 4；git 跟踪文件核对名单同步）
- Modify: `tests/validate_distribution.py`（CLI 调用不再传 --features；schema-3 拒绝负控：旧归档记录必须被明确拒绝）
- Modify: `.github/workflows/host-checks.yml`（删 validate_gui_catalog 一步）
- Modify: `docs/releases.md`（工具包构成去掉应用源码条款，改为应用已移除）、`CHANGELOG.md`（新增条目记录应用移除与本变更）
- Test: `tests/validate_distribution.py`

**Interfaces:**
- Consumes: T6 的 FEATURES 六组与单配方。
- Produces: 无 macOS 应用的仓库与 schema-4 发布工具包。

- [ ] **Step 1: 删除应用与目录链**

删除 Files 块列出的全部文件。check_release 与 check_repository 的清单同步删条目（check_release 有约 30 处 macos 路径引用）。保留 host-checks 的 macos-latest 矩阵（Python 宿主回归，与应用无关），删 validate_gui_catalog 一步。

- [ ] **Step 2: 发布链改造**

build_release/check_release 按 Interfaces 改造（spec 4.5，含 21 个文件的归类与 schema-4）；validate_distribution 的 schema-3 拒绝负控按 Review Focus 3 落地。

- [ ] **Step 3: 实跑发布链验证**

Run: `uv run --with capstone==5.0.7 python3 tools/build_release.py --output /tmp/opencode/release-candidate && uv run --with capstone==5.0.7 python3 tools/check_release.py /tmp/opencode/release-candidate && uv run --with capstone==5.0.7 python3 -B tests/validate_distribution.py --report /tmp/opencode/dist-report.json --stock firmware/Z_8_0311.bin`
Expected: build_release 产出工具包，check_release 逐项通过，validate_distribution PASS（以脚本实际参数为准，参数名在实现时按 argparse 现状对齐）。

- [ ] **Step 4: 提交**

```bash
git add -A
git commit -m "feat: remove the macos app and ship the schema-4 release chain"
```

### Task 10: 文档、全量验证与冒烟

**Files:**
- Modify: `docs/feature-groups.md`、`docs/custom-shutter-sound.md`、`README.md`、`CHANGELOG.md`、`NOTICE.md`、`docs/validation.md`、`docs/validation-summary.json`（随工具包发布的验证记录，删 validate_shuttersound 与 shutter_sound 过期条目）、`docs/sp-af.md`（SP 产物的基底从五组加叠加快门声改为六组原生）、十份功能指南（`docs/anamorphic.md`、`h265.md`、`log-colour.md`、`opengate-nraw.md`、`photo-crop.md`、`pixelshift.md`、`prores.md`、`raw-precapture.md`、`sdr-heif.md`、`video-orientation.md`，全部含 --features 示例）
- Modify: `.github/workflows/host-checks.yml`（validate_prebuilt_cli 的 --all-version 与 --all-sha256 默认值同步新参考哈希）
- Test: 全量离线套件与 z8-qemu 冒烟

**Interfaces:**
- Consumes: T6 到 T9 的全部产物。

- [ ] **Step 1: 改写文档**

feature-groups.md 与 README 改为六组、唯一组合、31 到 1 的口径，示例命令不再带 --features；custom-shutter-sound.md 从叠加指南改成组指南；十份功能指南的单组示例改为六组全选口径；CHANGELOG 补充本变更的完成记录；validation.md 预留新参考哈希段。releases.md 已在 T9 随应用移除更新，本任务复核。

- [ ] **Step 2: 全量离线验证**

Run: `uv run --with capstone==5.0.7 --with unicorn==2.1.4 python3 -B tests/validate_combinations.py --stock firmware/Z_8_0311.bin --report /tmp/opencode/comb-report.json --compiler "$(which clang)" && uv run --with capstone==5.0.7 --with unicorn==2.1.4 python3 -B tests/validate_shuttersound.py && uv run --with capstone==5.0.7 python3 -B tests/validate_prebuilt_cli.py --stock firmware/Z_8_0311.bin && uv run --with capstone==5.0.7 python3 -B tests/test_spaf_overlay.py && uv run --with capstone==5.0.7 python3 -B tests/test_spaf_repoint.py && uv run --with capstone==5.0.7 python3 -B tests/validate_spaf.py --stock firmware/Z_8_0311.bin && uv run --with capstone==5.0.7 python3 -B tests/validate_distribution.py --report /tmp/opencode/dist-report.json --stock firmware/Z_8_0311.bin && uv run python3 tools/check_repository.py --all`
Expected: 全 PASS（SP 项缺 vendor 或固件时按仓库惯例 SKIP）。

- [ ] **Step 3: 记录参考哈希**

构建六组全选 04.47.p0（示例身份）到临时目录，把包 sha256 与载荷 EG sha256 写进 docs/validation.md 的新版本段，并同步到 host-checks 的默认输入。同批跑一次 validate_spaf 的产物构建，记录其身份与哈希。

- [ ] **Step 4: z8-qemu 冒烟**

按主仓 docs/z8-qemu 的部署与拍摄就绪流程，以六组全选载荷做全系统原生会话：到达拍摄就绪、运行检查全过、干净关停。载荷为 stock 长度，不需要 experimental-grown-main 分支。sp_af 产物同批做一次冒烟（等长载荷，同流程）。会话脚本化启动与结束，不做菜单交互核验；交互核验按主仓规范先报方案征得用户同意。

- [ ] **Step 5: 真机清单交接**

把 spec 4.9 的真机清单交给用户执行，结论回填 docs/validation.md 后才谈发布。

- [ ] **Step 6: 提交**

```bash
git add -A
git commit -m "docs: the native shutter sound group release record"
```
