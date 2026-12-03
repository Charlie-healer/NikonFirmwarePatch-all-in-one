# SP 单点 AF 叠加层实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 一条命令从官方 Z_8_0311.bin 构建全功能固件：五组全选、SP v36-lite 单点 AF 拍摄对象侦测、自定义快门声，各层独立核验。

**Architecture:** 叠加层路线。进程内四步：Package 解包 → features.build 五组全选基底 → z8spaf 叠加 SP 层（含钩子重定点与链补丁）→ z8shuttersound 原样叠加。z8shuttersound 与 features.py 一行不改。

**Tech Stack:** Python 3 标准库（struct、binascii、hashlib、json）。单元测试零依赖，可在 CI 的 `python -B` 流程跑。集成验证需要 capstone、unicorn、官方固件与本地 vendor 二进制。

**Spec:** `docs/superpowers/specs/2026-12-03-sp-af-overlay-design.md`。计划从 spec 取值，实施者须同时读 spec。

## Global Constraints

- 唯一产物形态：五组全选加 SP 加快门声。不提供功能子集、不提供无快门声变体。
- 开工时从 all-in-one 建分支 sp-af-overlay（或按执行技能用隔离 worktree）。既有文件零修改：features.py、z8patch/、z8shuttersound/、patch.py、shutter_sound.py 不动。
- 版本格式 `NN.NN`，tag 格式 `[a-z][0-9]`（照 shutter_sound.py 的 identity() 规则）。
- vendor 许可 GPL-3.0：SP 的 LICENSE 与 NOTICE 随快照进 git，二进制不进 git（仓库 *.bin 惯例），锁值一律实算。
- 所有断言失败即构建失败，宁可拒绝不可静默盖写。
- 常量（全部来自 spec 第 2 与 4.2 节，实施时逐字使用）：
  - `BASE = 0x40160000`，载荷长 81,807,709。
  - 丢弃清单：span `va` 属于 `{0x410129fc, 0x4164aa90, 0x44f64954, 0x4327c6b8, 0x4032e130}`；hook `va == 0x4032e130`；patch `name` 属于 `{public_version, identity_runtime, identity_trailer}`。
  - 重定点：`HOOK_VA=0x40F3E78C`，`MOVED_VA=0x40F3D814`，`RET_VA=0x40F3E790`，`MOVED_STR_WORD=0xB9037A60`，opengate 单元区 `(0x40950000, 0x40A00000)`。
  - 链补丁：`CHAIN_VA=0x4032E134`，`CHAIN_TARGET=0x401A0040`；安全扫描唯一允许命中 `0x40F41290`（值取自 span JSON 内大 span 偏移 0x8174 处）。
  - 身份位 `(0xEB29FC, 12)`、`(0x14EAA90, 8)`、`(0x4E04954, 8)`；boot 前缀 `0x40000`。

## Review Focus

- NFP 配方演进触碰 SP 窗口：span 前像断言必须拒绝。测试：Task 2 在合成基底某 span 区内改一字节（非例外字），`apply` 抛错。
- SP 上游数据漂移：0x40F3D814 断言与 0x40F41290 安全扫描必须拒绝。测试：Task 3 篡改 vendor span 一字节，`apply` 抛错。
- 身份字段双写：丢弃清单回归时身份断言必须拒绝。测试：Task 2 清空丢弃清单跑 `apply`，身份断言抛错。
- 第二个指向 0x4032E134 的分支出现：安全扫描必须拒绝。测试：Task 3 在合成镜像注入第二条指向分支，扫描抛错。
- vendor 二进制缺失或损坏：loader 必须给出带期望哈希的指引。测试：Task 1 用缺 bin 与改字节的临时 vendor 目录分别触发。

---

### Task 1: vendor 快照、哈希锁与加载器

**Files:**
- Create: `vendor/SP-z8-spd-v36lite/data/patches-lite.json`、`data/af0447-spans-lite.json`、`data/core-lite-hooks.json`、`LICENSE`、`NOTICE`（从 refs/Fenestra-Z8-C311-source/vendor/SP-z8-spd-v36lite 复制，与 /tmp/opencode/z8-spsd 逐字节一致，此前已核对）
- Create: `vendor/SP-z8-spd-v36lite.lock.json`（锁 7 个文件：上述 5 个加 `data/core_lite.bin`、`data/arena_v35.bin`）
- Create: `tools/prepare_sp_af_vendor.py`（按锁从 GitHub v36-lite 标签拉取校验）
- Create: `z8spaf/__init__.py`、`z8spaf/vendor.py`
- Test: `tests/test_spaf_vendor.py`

**Interfaces:**
- Produces: `z8spaf.vendor.load_vendor(root: Path) -> VendorData`。`VendorData` 属性：`spans: list[dict]`、`hooks: list[dict]`、`patches: list[dict]`、`core: bytes`（1,552）、`arena: bytes`（7,600）。锁文件 schema 照 refs/Fenestra-Z8-C311-source/vendor/SP-z8-spd-v36lite.lock.json（`schema` 用 `nfp.sp-af-vendor/v1`，`source_commit` 用 `f1f6ac97fc7eff3b04bfbce72c23597a351f88f0`，`release_tag` 用 `v36-lite`）。

- [ ] **Step 1: 写失败测试**

```python
# tests/test_spaf_vendor.py 顶部照 tests/test_shuttersound_ids.py：sys.dont_write_bytecode、ROOT、sys.path.insert
def make_tampered(tmp: Path, which: str, mutate) -> Path: ...  # 复制 vendor 目录到 tmp 后按 which 篡改
def make_missing(tmp: Path) -> Path: ...  # 复制 vendor 目录到 tmp 后删掉两个 .bin

def main():
    v = load_vendor(ROOT)
    assert len(v.spans) == 39 and len(v.hooks) == 33 and len(v.patches) == 26
    assert len(v.core) == 1552 and len(v.arena) == 7600
    assert v.hooks[0]['va'] == '0x403db694' and v.patches[0]['name'] == 'entry_S2_dualbox_E'
    # 三条必备失败路径：
    for which in ('data/core_lite.bin', 'data/arena_v35.bin'):
        with_dir = make_tampered(tmp, which, lambda b: b'X' + b[1:])
        try: load_vendor(with_dir); raise AssertionError('tampered accepted')
        except ValueError: pass
    missing = make_missing(tmp)
    try: load_vendor(missing); raise AssertionError('missing accepted')
    except ValueError as e:
        assert 'prepare_sp_af_vendor' in str(e)  # 指引里点名脚本与期望哈希
    print('test_spaf_vendor: PASS')
```

- [ ] **Step 2: 跑测试确认失败**

Run: `python -B tests/test_spaf_vendor.py`
Expected: FAIL，`No module named z8spaf` 或 `FileNotFoundError`。

- [ ] **Step 3: 实现 vendor 快照与加载器**

复制快照文件与两进制（来源同为 refs/Fenestra-Z8-C311-source/vendor/SP-z8-spd-v36lite/data/，二进制放 vendor 目录同位置，不进 git）。`tools/prepare_sp_af_vendor.py` 照 Fenestra 的 `scripts/prepare_sp_af_toolkit.py`：逐文件 `urllib.request` 拉 `https://raw.githubusercontent.com/South-Bridge/z8-single-point-subject-detection/v36-lite/<path>`，哈希对锁，全过才落盘。`z8spaf/vendor.py`：读锁、逐文件算 SHA-256 比对；JSON 解析出 spans/hooks/patches；`core_lite.bin` 长度与 hooks JSON 的 `code_bytes`、`code_sha256` 三方核对。缺失或失配抛 `ValueError`，消息含文件名、期望哈希、`tools/prepare_sp_af_vendor.py` 用法。

- [ ] **Step 4: 跑测试确认通过**

Run: `python -B tests/test_spaf_vendor.py`
Expected: `test_spaf_vendor: PASS`

- [ ] **Step 5: 提交**

```bash
git add vendor/SP-z8-spd-v36lite/ vendor/SP-z8-spd-v36lite.lock.json tools/prepare_sp_af_vendor.py z8spaf/ tests/test_spaf_vendor.py
git commit -m "feat: vendor the SP v36-lite snapshot with a hash lock"
```

### Task 2: overlay 基础层（丢弃清单、前像写入、审计）

**Files:**
- Create: `z8spaf/overlay.py`
- Test: `tests/test_spaf_overlay.py`

**Interfaces:**
- Consumes: Task 1 的 `load_vendor` 与 `VendorData`。
- Produces: `z8spaf.overlay.apply(base: bytes, stock: bytes, vendor: VendorData, drop_overrides=None) -> tuple[bytearray, dict]`。`base` 为五组全选基底载荷（81,807,709 B，无 CRC），`stock` 为官方 EG 载荷。report 至少含：`windows`（`list[tuple[int, int]]` 文件偏移区间，含 core 与 arena）、`drops`（实际丢弃清单）、`spans_applied`、`hooks_applied`、`patches_applied`。

- [ ] **Step 1: 写失败测试**

测试自带合成基底构造器（fixture 数据用真实 vendor JSON 与二进制，环境零固件依赖）：

```python
def build_synth(vendor) -> tuple[bytes, bytes]:
    # stock = 81,807,709 字节零图；对每条未丢弃 hook 在其 va 写 before；每条未丢弃 patch 写 old_hex；
    # 每条未丢弃 span 的区间填 0xEE 图案（须与 span 新字节可区分）。
    # base = copy(stock)；唯一差异：0xDDE78C 处放编码好的 b 0x40960000（假 NFP 钩子，目标在 opengate 区）。
def encode_b(src: int, dst: int) -> bytes: ...  # 0x14000000 | ((dst-src)//4 & 0x3FFFFFF)

def main():
    v = load_vendor(ROOT); base, stock = build_synth(v)
    image, report = apply(base, stock, v)
    assert report['spans_applied'] == 34 and report['hooks_applied'] == 32 and report['patches_applied'] == 19
    assert image[:0x40000] == stock[:0x40000]
    assert bytes(image[0x40000:0x40000+1552]) == v.core
    for va, ln in [(0xEB29FC,12),(0x14EAA90,8),(0x4E04954,8)]:
        assert image[va-BASE:va-BASE+ln] == base[va-BASE:va-BASE+ln]
    # 分层审计：diff 全在 windows 内
    diffs = [j for j in range(len(image)) if image[j] != base[j]]
    assert all(in_windows(j, report['windows']) for j in diffs)
    # Review Focus 三条负路径：
    broken = bytearray(base); broken[0xDDA000] ^= 1   # 大 span 区内非例外字
    try: apply(bytes(broken), stock, v); raise AssertionError('stale preimage accepted')
    except ValueError: pass
    try: apply(base, stock, v, drop_overrides=set()); raise AssertionError('identity double-write accepted')
    except ValueError: pass
    print('test_spaf_overlay: PASS')
```

- [ ] **Step 2: 跑测试确认失败**

Run: `python -B tests/test_spaf_overlay.py`
Expected: FAIL，`apply` 未定义。

- [ ] **Step 3: 实现 apply 的基础层**

顺序照 spec 4.3 第 3 步：spans（前像 `base == stock`，例外仅 0xDDE78C 这 4 字节且须解码为 opengate 区内的无条件分支）→ hooks 与 patches（已应用跳过，否则前像）→ core 与 arena（基底零区断言）→ 身份位断言 → 分层审计断言（image 与 base 的差异全部落在 windows 内）。丢弃清单与全部常量按 Global Constraints 写成模块常量。`drop_overrides` 参数供测试注入空清单做负路径。

- [ ] **Step 4: 跑测试确认通过**

Run: `python -B tests/test_spaf_overlay.py`
Expected: `test_spaf_overlay: PASS`

- [ ] **Step 5: 提交**

```bash
git add z8spaf/overlay.py tests/test_spaf_overlay.py
git commit -m "feat: apply the SP overlay with preimage audits"
```

### Task 3: 钩子重定点、链补丁与安全扫描

**Files:**
- Modify: `z8spaf/overlay.py`
- Modify: `tests/test_spaf_overlay.py`（apply 签名扩展后同步其调用，保持全绿）
- Test: `tests/test_spaf_repoint.py`

**Interfaces:**
- Consumes: Task 2 的 `apply`。
- Produces: `apply(base, stock, vendor, unit_ranges: list[tuple[int, int]])`（签名扩展：`unit_ranges` 为必填参数，Task 2 的测试同步补传），`unit_ranges` 为 NFP 配方写入区文件偏移区间；report 新增 `repoint`（含 T、R 两个地址）。另产出 `z8spaf.overlay.unit_ranges(root: Path) -> list[tuple[int, int]]`：读 `resources/combinations.json` 的全五组 profile（键 `video-recording+log-colour+still-photo-tools+raw-precapture+video-orientation`），展开其 patch 序号为 `(offset, offset+bytes)` 区间。

- [ ] **Step 1: 写失败测试**

fixture 复用 Task 2 的 `build_synth`，另在合成基底 0x55000 处放一条编码好的 `b 0x40F3E790`（假烤死返回字），`unit_ranges=[(0x50000, 0x60000)]`。

```python
def main():
    v = load_vendor(ROOT); base, stock = build_synth(v); base = plant_return_word(base)  # 0x55000 处放 b 0x40F3E790
    image, report = apply(base, stock, v, unit_ranges=[(0x50000, 0x60000)])
    T, R = report['repoint']['T'], report['repoint']['R']
    assert T == 0x40960000 and R == 0x401B5000      # 0x55000 文件偏移对应的 VA
    assert decode_b(image, MOVED_VA) == T
    assert decode_b(image, R) == 0x40F3D818
    assert image[MOVED_VA-BASE:MOVED_VA-BASE+4] != struct.pack('<I', 0xB9037A60)  # str 已被分支替换
    assert decode_b(image, 0x4032E134) == 0x401A0040
    # Review Focus 两条负路径：
    bad_span = tamper_span_copy(v, 0x46F8)   # 篡改大 span 被搬 str 处一字节，MOVED_STR 断言必须拒绝
    try: apply(base, stock, bad_span, unit_ranges=[(0x50000, 0x60000)]); raise AssertionError('SP drift accepted')
    except ValueError: pass
    injected = bytearray(base); injected[0x60000:0x60004] = encode_b(0x401C0000, 0x4032E134)  # 第二条指向链位的分支
    try: apply(bytes(injected), stock, v, unit_ranges=[(0x50000, 0x61000)]); raise AssertionError('second pointer accepted')
    except ValueError: pass
    print('test_spaf_repoint: PASS')
```

- [ ] **Step 2: 跑测试确认失败**

Run: `python -B tests/test_spaf_repoint.py`
Expected: FAIL，`apply` 不接受 `unit_ranges` 或 report 无 `repoint`。

- [ ] **Step 3: 实现重定点与链补丁**

按 spec 4.2.1 五步与 4.2.3：应用 spans 前取 T（形状断言）；span 后断言 0x40F3D814 处为 `MOVED_STR_WORD`；写 `b T`；在 `unit_ranges` 内逐字扫「按地址反推编码为 b 0x40F3E790」，断言恰一条，改写为 `b 0x40F3D818`；复核两处解码。随后写链补丁 `CHAIN_VA → CHAIN_TARGET`（前像：基底等于 stock）。最后对整个镜像做分支族安全扫描（b、bl、b.cond、cbz、cbnz、tbz、tbnz 解码照纯 struct 位运算，不引依赖），断言指向 `CHAIN_VA` 的字恰为 0x40F41290 一处且其值等于 vendor 大 span 偏移 0x8174 处的字。全部新写入区间进 report 的 windows。

- [ ] **Step 4: 跑测试确认通过**

Run: `python -B tests/test_spaf_repoint.py`
Expected: `test_spaf_repoint: PASS`

- [ ] **Step 5: 提交**

```bash
git add z8spaf/overlay.py tests/test_spaf_repoint.py
git commit -m "feat: re-point the Q3 hook and chain the shutter-sound label path"
```

### Task 4: sp_af.py 构建与独立核验

**Files:**
- Create: `sp_af.py`
- Test: `tests/test_spaf_cli.py`（零固件依赖的参数负路径）与 `tests/validate_spaf.py`（集成，缺固件或缺 bin 时打印 SKIP 退出 0）

**Interfaces:**
- Consumes: `features.build`（签名 `build(eg, version, tag, features, compiler='clang', code_source='prebuilt')`）、`z8prores.package.Package`、`z8shuttersound.stack`（`stack(package.eg, base, llvm=..., keep=..., code_source=...)`、`pack(package, eg, name)`、`unpack(package, candidate, name)`）、`shutter_sound.identity` 与 `module_name`、Task 1 的 `load_vendor`、Task 3 的 `apply` 与 `unit_ranges`。
- Produces: `sp_af.build_spaf(raw: bytes, version: str, tag: str, code_source: str = 'prebuilt', llvm=None, keep: Path | None = None) -> tuple[bytes, dict]`；`sp_af.verify_spaf(original: bytes, candidate: bytes, version: str, tag: str) -> dict`。CLI 参数：`firmware`、`--version`（必填）、`--tag`（默认 `p0`）、`--code-source`（默认 `prebuilt`）、`--llvm-bin`、`--keep`、`--output`（必填，不得已存在）。

- [ ] **Step 1: 写失败测试**

`tests/test_spaf_cli.py` 用 subprocess 跑三条负路径（版本格式错、output 已存在、固件文件不存在），断言退出码非零且 stderr 含 ERROR 前缀（照 patch.py 的 SystemExit 风格）。`tests/validate_spaf.py` 照 `tests/validate_shuttersound.py` 的结构：固件或 vendor 二进制缺失时打印 `SKIP: ...` 返回 0；齐全时执行完整构建与核验，断言：

```python
packet, meta = build_spaf(raw, '04.47', 'a1')
verify = verify_spaf(raw, packet, '04.47', 'a1')   # 内部：解包、独立重建、逐字节对拍、并集审计、身份检查
assert verify['status'] == 'PASS'
packet2, _ = build_spaf(raw, '04.47', 'a1')        # 确定性
assert packet2 == packet
print('validate_spaf: PASS  sha256=', meta['output_sha256'])
```

- [ ] **Step 2: 跑测试确认失败**

Run: `python -B tests/test_spaf_cli.py && python -B tests/validate_spaf.py`
Expected: FAIL，`sp_af` 无法导入。

- [ ] **Step 3: 实现 sp_af.py**

`build_spaf` 照 shutter_sound.py 的 `build_stacked` 骨架：`require_official_input` → `Package` → `base_eg, base_report = features.build(package.eg, version, tag, list(FEATURES))` → `overlay.apply(base_eg[:-2], package.eg[:-2], load_vendor(ROOT), overlay.unit_ranges(ROOT))` → 重算 CRC16（`struct.pack('>H', binascii.crc_hqx(...))`，满足 stack 对基底 CRC 为零的门）→ `stack.stack(...)` → `stack.pack(...)`。`verify_spaf` 照 `verify_stacked` 改并集审计：windows 取身份位 ∪ base_report edits ∪ overlay report windows ∪ sound_report patches，合并重叠区间（SP 大 span 覆盖 features 的 0xDDE78C 编辑，此处必须允许重叠），审计范围 `[0, 81807711)` 的 stock 前缀；另做解包、独立重建、逐字节对拍与三处身份检查。CLI 与 manifest 照 shutter_sound.py 的 main 结构，meta 记录 base_sha256、overlay report、repoint 值、sound_report、output_sha256。

- [ ] **Step 4: 跑测试确认通过（本地全流程）**

Run: `uv run --with capstone==5.0.7 --with unicorn==2.1.4 python -B tests/validate_spaf.py`
Expected: `validate_spaf: PASS` 加产物 SHA-256。此时在输出目录得到 Z_8_0447.bin（命名照 patch.py 惯例：Z_8_ 加去点版本号，不含 tag）。
Run: `python -B tests/test_spaf_cli.py`
Expected: `test_spaf_cli: PASS`

- [ ] **Step 5: 提交**

```bash
git add sp_af.py tests/test_spaf_cli.py tests/validate_spaf.py
git commit -m "feat: build the all-features firmware with independent verification"
```

### Task 5: 文档与设计文档同步

**Files:**
- Create: `docs/sp-af.md`
- Modify: `docs/superpowers/specs/2026-12-03-sp-af-overlay-design.md`（状态行改为已实施）
- Test: 无新测试，跑全部新增测试回归

**Interfaces:**
- Consumes: Task 4 的 CLI 与 meta 字段。

- [ ] **Step 1: 写 docs/sp-af.md**

照 `docs/custom-shutter-sound.md` 的结构：功能来源（South-Bridge/z8-single-point-subject-detection v36-lite，GPL-3.0）、一条构建命令、验证口径（构建期断言、独立核验、qemu 冒烟与真机清单）、已知限制（照 spec 4.5 五条）、维护规则（照 spec 4.6）。

- [ ] **Step 2: 跑全部新增测试回归**

Run: `python -B tests/test_spaf_vendor.py && python -B tests/test_spaf_overlay.py && python -B tests/test_spaf_repoint.py && python -B tests/test_spaf_cli.py`
Expected: 四行 PASS。

- [ ] **Step 3: 提交**

```bash
git add docs/sp-af.md docs/superpowers/specs/2026-12-03-sp-af-overlay-design.md
git commit -m "docs: document the SP AF overlay build"
```

### Task 6: z8-qemu 冒烟（含用户确认关口）

**Files:**
- Create: 会话脚本与回执放 z8-qemu 侧 `.local/`（不进 git）
- Test: 冒烟通过的标准是会话回执

**Interfaces:**
- Consumes: Task 4 产出的 Z_8_XXXX.bin（刷入路径照 z8-qemu 文档 `firmware.md` 换载荷）。

- [ ] **Step 1: 构建 待冒烟固件**

Run: `uv run --with capstone==5.0.7 --with unicorn==2.1.4 python sp_af.py firmware/Z_8_0311.bin --version 04.47 --tag a1 --output build/spaf`
Expected: manifest 状态 BUILT_AND_LOCALLY_VERIFIED。

- [ ] **Step 2: 引导冒烟与拍摄就绪（自主部分）**

按 z8-qemu 的 `docs/z8-qemu/boot-and-ready.md` 换载荷并启动。断言：启动到拍摄就绪、`ready` 为 true、回执各检查通过。

- [ ] **Step 3: 交互核验方案报用户（关口，不得自主推进）**

把菜单核验方案（A 菜单 a16 后新页、勾选即时刷新、返回后重进、快门声页、NFP 各功能页）报给用户，得到确认后才执行。冒烟全过后，问用户是否人工核验待刷固件，同意则以拍摄就绪模式启动。真机清单照 spec 4.4。

- [ ] **Step 4: 冒烟记录写回主仓库**

按主仓库 AGENTS.md：逆向结论与验证证据写 `/home/gjk/git-repos/Nikon_Z8_RE/docs/`（照 docs/z8-qemu/ 现有文档的体例建条目），不写 Ghidra。

- [ ] **Step 5: 提交（仅当 NFP 侧文档有更新）**

若冒烟过程改了 NFP 仓库的文档（例如 docs/sp-af.md 补冒烟结果），提交：

```bash
git add docs/sp-af.md
git commit -m "docs: record the SP AF smoke result"
```

无更新则跳过本步。
