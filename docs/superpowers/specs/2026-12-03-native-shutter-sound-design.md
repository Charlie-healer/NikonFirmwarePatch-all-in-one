# 自定义快门声原生化设计

状态：草案，待用户确认。
分支：feature/native-shutter-sound，自 all-in-one 64e954d 分出，工作树 .worktrees/native-shutter-sound。
日期：2026-12-03。本版吸收了 GLM-5.4#max 独立评审的全部修正（含四处实测复现）。

## 1. 意图

把自定义快门声从「叠在任意基底上的独立产品」改成 features.py 组合体系里的原生功能组。三条动机：

1. 单一构建入口。六组全选成为唯一支持的组合，patch.py 一条命令产出全功能固件。
2. 模块回到原厂长度 81,807,711 字节。追加区、容器重排、RX 映射补丁全部消失。z8-qemu 冒烟不再需要 experimental-grown-main 分支。
3. 为后续 SP 原生化准备干净的组合底座。

产品形态由用户 2026-12-03 决定：快门声作为第六个功能组参与组合机器。组合不做遍历，只保留六组全选一条配方。既有的 31 条五组配方退役。同日决定：macOS 应用整体移除，CLI 的 --features 随之删除。

## 2. 已核实的事实

### 2.1 现状管线

shutter_sound.py 的 build_stacked 先用 features.build 造等长基底。z8shuttersound/stack.py 再调 builder.build 造加长模块，stack.pack 重排整个容器。模块 2 实际加长 48,568 字节。stock 模块载荷止于 VA 0x44F6495D，单元链在 0x44F6C000。

### 2.2 单元结构

- 单元 18,184 字节（0x4708）。两段合计 0x4704 字节（.text 族 0x431C 加 .rodata 族 0x3E8），加 4 字节对齐填充。全部段为只读 PROGBITS，无可写段，无 BSS。
- 状态在绝对地址 RAM：P=0xA04B89000（struct state，sizeof 1512）、K=0xA04B89600（struct picker）、HOLDER=0xA028CB030。0x401680E8 处的原生启动 BSS 尺寸字从 0x208E000 改 0x2090000（加 8192 字节），覆盖这些地址。
- 出现的重定位类型：JUMP26、CALL26、ABS64、ADR_PREL_PG_HI21、ADD_ABS_LO12_NC、CONDBR19。全部在 z8patch/linker.py link() 的白名单内（评审实测复核）。
- 符号 m2_notice_slot 现在恰好是链接基址上的第一个符号。verify_integration 与 verify_staged 按名字取用的 13 个符号（含 static 的 buffered_read 与 import 事件键 m2_import）在新编译形态下全部保留（评审实测，T8 判定后为 13 个）。
- 持久化走卡上 M2SND0/1.CFG（profile.c 的 CRC 编解码），不走 DS 记录。本设计不改这一点。

### 2.3 钩子与零槽

DISPLACED 十项。原厂指令字只由 filled_sha256 传递性钉定，仓库文本不携带。

| 名称 | 位点 | 原厂字 | continue 地址 |
|---|---|---|---|
| api | 0x40E3133C | 0xF81C0FF8 | 0x40E31340 |
| pcm | 0x40D23C4C | 0xD10243FF | 0x40D23C50 |
| flags | 0x40F9C5CC | 0xD10103FF | 0x40F9C5D0 |
| terminal | 0x40F9CDA0 | 0xF81E0FF4 | 0x40F9CDA4 |
| fast_timer | 0x40F9CC64 | 0xD28DF808 | 0x40F9CC68 |
| composite | 0x40F9CFA4 | 0xF81F0FFE | 0x40F9CFA8 |
| cxx_stop | 0x40F9D00C | 0xD28E0129 | 0x40F9D010 |
| notice_sync_end | 0x40E35420 | 0xA9427BF3 | 0x40E35424 |
| notice_async_end | 0x40E35590 | 0x320003E0 | 0x40E35594 |
| label | 0x4032E130 | 0xD2958909 | 0x4032E134 |

零槽机制：resources/shuttersound.bin 的十个槽为零，sha256 369acfa607adcfb1b2b68b16ca79671d7069e78e5129d4fa4b361b04fea99fbe。构建期从用户输入读原厂字回填。filled_sha256 钉回填后的完整镜像。该文件受 .gitignore 的 *.bin 约束，不进 git，只随发布工具包分发。

### 2.4 单元之外的 27 条补丁与 3 张追加表

镜像区 VA 换算文件偏移的公式：0x4B13000 + (VA - 0xA02808000)。

| VA | 长度 | stock 前像 | 新值 | 用途 |
|---|---|---|---|---|
| 0xA028CB040 | 8 | 0x43D64D94 | 指向 rp 新址 | 声音行表指针 |
| 0xA028CB048 | 8 | 0x43D64E70 | 指向 ep 新址 | 事件绑定指针 |
| 0xA028CB050 | 2 | 0x0005 | 6 | 行数 |
| 0xA028CB058 | 2 | 0x01E0 | 416 | 列表矩形 |
| 0xA028CB060 | 2 | 0x01E0 | 416 | 列表矩形 |
| 0x403EE460 | 4 | 0xD2947980 | MOVZ 重写 | 分类器常量重定位 |
| 0x403EE464 | 4 | 0xF2A86400 | MOVK 重写 | 同上 |
| 0x403EE468 | 4 | 0xF2C00000 | MOVK 重写 | 同上 |
| 0x403EE46C | 4 | 0xF2E00000 | MOVK 重写 | 同上 |
| 0x40E3133C | 4 | 0xF81C0FF8 | B 到 hook_api | api 钩子 |
| 0x40D23C4C | 4 | 0xD10243FF | B 到 hook_pcm | pcm 钩子 |
| 0x40F9C5CC | 4 | 0xD10103FF | B 到 hook_flags | flags 钩子 |
| 0x40F9CDA0 | 4 | 0xF81E0FF4 | B 到 hook_terminal | terminal 钩子 |
| 0x40F9CC64 | 4 | 0xD28DF808 | B 到 hook_fast_timer | fast_timer 钩子 |
| 0x40F9CFA4 | 4 | 0xF81F0FFE | B 到 hook_composite | composite 钩子 |
| 0x40F9D00C | 4 | 0xD28E0129 | B 到 hook_cxx_stop | cxx_stop 钩子 |
| 0x40E35420 | 4 | 0xA9427BF3 | B 到 hook_notice_sync_end | 回调退役 |
| 0x40E35590 | 4 | 0x320003E0 | B 到 hook_notice_async_end | 回调退役 |
| 0xA02AAB050 | 32 | (IIQQQ) 见 builder | RX 映射 | 追加区专用，取消 |
| 0xA02AAB120 | 8 | 0x44F64950 | RO 结束界 | 追加区专用，取消 |
| 0x401680E8 | 8 | 0x208E000 | 0x2090000 | 私有 BSS 加 8192 |
| 0x43D9EE68 | 8 | 0x405A5878 | 指向 mark2_discovery_submit | submit 事件 |
| 0x43D9EE88 | 8 | 0x405A5878 | 同上 | 同上 |
| 0x43D9EF28 | 8 | 0x405A5878 | 同上 | 同上 |
| 0xA028ED100 | 8 | 0x405A57F4 | 指向 mark2_sound_refresh | 刷新与高亮 |
| 0x4032E130 | 4 | 0xD2958909 | B 到 mark2_discovery_label | 文本拦截 |
| 0x405A5618 | 4 | BL 到 0x403F2920 | BL 到 mark2_outer_type_text | 外层 CUS 文本 |

3 张追加表：rp 声音行表 264 字节（stock 5 行来自 0x43D64D94，第 6 行克隆自第 5 行，label id 0xD00、value id 0x7E20）。ep 事件绑定 208 字节（0x43D64E70 起 40 字节，即 5 个 qword，均为 0x43D9EDC0，加 21 份首 qword 克隆）。cp 标签分类器 3,177 字节（0x4320A3CC 起 0xC40 字节，加 41 份 0x00）。分类器写入位点由全镜像 MOVZ/MOVK 链扫描动态定位，本输入恰一组 4 条指令。

### 2.5 代码洞普查

0x40981000..0x40990000 共 61,440 字节。stock 全零（评审实测）。下侧 0x40980000..0x40981000 是 shared 窗，上侧 0x40990000..0x409D8000 是 pixelshift 窗，两侧都是 census 硬边界。单元加三张表共约 22.5 KB，余量充足（单元上限见 4.2）。

排除的候选：0x40A24000..0x40A30000 在 quality PNG 预留窗内，要用需收窄 census 行并把 PNG 余量压到 1,632 字节。0x40AF0000..0x40B00000 是 fenestra 整合镜像 region C 的起点。0x40B11000 与 0x40B49000 属 log 声明区。0x409DB000..0x409EC800 与 0x40976000..0x4097F000 是 pixelshift 与 anamorphic 的无上限生长区。

### 2.6 loader 边界

文本 loader 的拷贝边界在 VA 0x41184D8C 处编码，stock 值 0x408BF8F0。loader() 按组抬地板，并扫描编辑窗 [0x408BF8F0, 0x40C00000) 取最大编辑末尾。六组全选时 still-photo-tools 的地板 0x40BA0000 已盖住整个新洞。加载边界断言上限 0x40C00000 不受影响。

### 2.7 验证装备

verify_integration.py 的 Lab 对 0x44F6C000 零引用。单元地址全部来自构建目录的 symbols.txt 与已打补丁的字节。27 项 ARM 级测试执行真实装配的跳板与真实编译的 C。评审实测：新 unity 编译形态下按名取用的符号全部保留。T8 判定（World A，经独立扫描复核）：unity 构建把 m2_native_import_buffered 内联进 import_confirmed，其入口不再执行，导入路径其余部分与叠层构建逐项相同；Lab 的 import 事件键改为 m2_import 入口，verify_integration.py 共两行键控级修改，40 项断言零改动。

### 2.8 git 基线

all-in-one 顶端 64e954d（合并提交，sp-af-overlay 已并入：sp_af.py、z8spaf、vendor 快照、五套 SP 测试全部入树，既有代码文件零改动）。sp-af 的独立 worktree 已移除。本分支 feature/native-shutter-sound 自 64e954d 分出。SP 与本设计的共处方案见 4.10。

基线已知问题：tools/check_repository.py --all 因 BLOCKED_PARTS 含 vendor 而拒 6 个已提交的 vendor 文件，当前就是红的。这是 SP 合并带进来的存量问题，本设计在 T3 修复（见 4.5）。

### 2.9 仓库先例

- 多 C 文件单翻译单元：z8pixelshift/src/ps8.c 以 #include "firmware.c" 等方式并入同目录各源文件。
- include 前宏包裹：z8pixelshift/src/ps8.c:4 的 #define PSM_FIRMWARE 1。unity 并入的重名标签用同样手段隔离。
- 汇编回跳按符号名解析绝对地址：z8videoorientation/src/hooks.S:228 的 b original_40d17730，由 z8patch/asm.py:36-38 解析。C 单元的 linker.py 无此分支，本设计补齐。
- per-unit 附加旗标：pixelshift 的 flags 在公共 FLAGS 之外追加 -D。
- emit 区指针入口登记：precapture 的 C_UNIT_ENTRY_CONTRACT。
- 数据表固定子窗：video-orientation 的 ORIENT_EVENTS_AT、h265 的 MENU_AT。
- 入口段属性：z8precapture/firmware.c:315 的 precapture_history_entry（自有源码；vendored 符号要用宏改名的转发桩，见 4.2）。

## 3. 路线取舍

A（选定）洞内原生化：单元重链接进代码洞，编辑集全部转配方编辑，叠加器退役。集中实现加全量离线验证约一到两周。

B（否决）SPECS 登记、保持追加放置：verify.py 钉死模块 2 长度 81,807,711。link() 要求入口符号恰在洞基址且洞区 stock 全零。追加区在文本加载映射之外。三处硬冲突，改任何一处都要动体系级断言。

C（否决）compose 内部调用叠加器：调用方改变，产物形态不变，模块仍加长。不满足原生参与的目标。

## 4. 构建设计

### 4.1 产品形态

- FEATURES 元组末尾加第六项 custom-shutter-sound。
- 唯一支持的选择是六组全选。守卫放在 features.selected_features()：选择不等于 set(FEATURES) 即拒绝，错误消息写明唯一支持的组合。compose、build、compatibility（含 patch.py 的 --check 路径）全部经过这一处，子集请求得到明确拒绝而不是 KeyError。
- patch.py 去掉交互式组选择菜单与 --features 参数。无参数调用即构建六组全选产物。--keep 落盘构建产物，与 sp_af.py 的既有参数一致，产物清单见 4.6。macOS 应用整体移除（用户 2026-12-03 决定，不再使用）；应用是 --features 的唯一实质调用方，移除后无调用方，见 4.7。
- combinations.json 从 31 个档案变成 1 个，id 位串 111111，schema 不变。

### 4.2 单元改造

- 洞与子窗。单元落洞基址 0x40981000，SPECS limit 取 0x40986000：链接器据此直接守住数据子窗起点，单元越界即构建失败。三张只读表作固定子窗：rp 0x40986000（264 字节）、ep 0x40987000（208 字节）、cp 0x40988000（3,177 字节）。全窗 0x40981000..0x40990000 进 census。
- SPECS 条目：source='z8shuttersound/src/firmware.c'，cave=0x40981000，limit=0x40986000，entry='m2_notice_slot'。flags 为公共 FLAGS 加 -fno-pic、-march=armv8-a、-mno-outline-atomics、-DM2_CONFIRM_IMPORT=1、-DM2_CONFIRM_RETRY=1、-DM2_STAGED_CONFIRM=1。以逐字节复现钉定为准。
- unity 源：新增 z8shuttersound/src/firmware.c，按 adapter.c、hooks 文件级汇编、picker.c、mark2_import.c、mark2_native_file.c、profile.c、profile_native.c、runtime.c 的顺序并入。vendored 九个文件零改动，source-provenance.json 的 adapted 哈希锁保持有效。
- 重名标签用 include 前的宏包裹隔离（先例 ps8.c:4）。实测冲突一处：picker.c 的 struct file 与 profile_native.c 的 struct file，用 #define file picker_file 包住 picker.c 的 include 解决。
- 入口：m2_notice_slot 定义在 vendored 的 adapter.c，不能加段属性。用 #define m2_notice_slot m2_notice_slot_impl 包住 adapter.c 的 include，再在 firmware.c 的 .text.entry 里写一个 4 字节的 b 转发桩指向 m2_notice_slot_impl（评审实测可链接，入口落在 0x40981000）。
- hooks 汇编进 unity 源的文件级 __asm__：十个回跳写成 `b original_<hex>` 形式的未定义符号（与 z8videoorientation 的 hooks.S 同一约定），十个回放槽写 `.inst 0`，64 个 notice_slot thunk、`.rodata.callbacks` 的 64 个 `.quad`、`mark2_discovery_label` 拦截原样。不再有 layout.ld。z8patch/linker.py 扩展：对未定义且形如 original_<hex> 的符号按绝对地址解析（照 z8patch/asm.py:36-38 的先例），保留直接分支与 ±128 MB 范围检查。该扩展让链安全扫描保持对全部回跳的可见性。
- 零槽与回填：compose 分支调 load('shuttersound') 取零槽字节与符号表。patcher 从输入 eg 读十个原厂字，每个先过位点形状断言，填进零槽，断言 sha256 等于 shuttersound.json 的 filled_sha256。填充后的单元作为单条 expect_zero 编辑整体落洞。配方只存哈希，仓库继续不携带原厂指令字节。（台账 Ruling 6：「每个先过位点形状断言」已由 builder.fill（经 stock_words）的两条 BL 检查加 filled_sha256 的整体哈希核对共同满足，实现不必带逐位点的形状断言。）
- 单元尺寸：以冻结产物为准（评审实验编译约 18.8 KB），上限 0x40986000 由链接器强制，当前余量约 1.6 KB。冻结重生成 compiled.json 与 shuttersound.json（新符号表、filled_sha256、record_layouts）。重排后的段序与函数序与旧单元不同，属预期。

### 4.3 编辑集

25 条配方编辑，前像与 2.4 表一致，目标地址改为洞内：

1. 十条钩子分支，2.3 表的十个位点，B 编码到洞内 hook_* 与 mark2_discovery_label。
2. 一条 BL：0x405A5618 重编码到洞内 mark2_outer_type_text。
3. 四条分类器：0x403EE460 到 0x403EE46C 的 MOVZ/MOVK 立即数重写为 cp=0x40988000。构建期全镜像扫描定位，断言恰一组。
4. 四条 qword：0x43D9EE68、0x43D9EE88、0x43D9EF28 指向 mark2_discovery_submit。0xA028ED100 指向 mark2_sound_refresh。
5. 五条镜像菜单编辑：0xA028CB040 指向 rp=0x40986000。0xA028CB048 指向 ep=0x40987000。0xA028CB050 写 6。0xA028CB058 与 0xA028CB060 写 416。
6. 一条 BSS：0x401680E8 的 qword 0x208E000 改 0x2090000。

三张表按 2.4 的构成生成，写进 4.2 的三个子窗，expect_zero。RX 映射两条取消。槽回填并入单元落洞，见 4.2。该条编辑落点 0x401680E8 的文件偏移 0x80E8 在 SP 叠加层钉死的 boot 前缀 [0, 0x40000) 内，处置见 4.10。

与五组全选基底的求交：既有 32 种选择叠加验证已逐字节证明零重叠。本设计的编辑集与基底无重叠，不需要 refinement 登记。

### 4.4 契约与守卫

- C_UNIT_ENTRY_CONTRACT 加 'shuttersound'：登记 mark2_discovery_submit 与 mark2_sound_refresh。这两个符号是 emit 区 qword 的目标。callback_slots 在单元跨度内，普查天然豁免。rp、ep、cp 在链接单元跨度之外，普查不涉及。
- 存储普查只对两段手写汇编跑：.text.hooks 与 .text.labels（用符号表切出字节区间），预计零白名单（评审实测：234 条保守拒绝全部落在 C 代码段，两段汇编为零）。C 代码沿用 precapture 与 pixelshift 的先例不跑该普查：单元全部状态目标解析到洞外绝对地址 0xA04B89000 族，行为等价由 unicorn 27 项覆盖。不用两百多条白名单换通过。
- C 单元的内联汇编不在 asm_sources 扫描面内：firmware.c 加测试级断言（源文本不得含 .org，0xD00 与 0xD15 标签常量必须出现且与钉定值一致）。
- census 加一行 0x40981000..0x40990000。SPECS 单元不相交断言扩展到新单元。
- loader() 加组地板 custom-shutter-sound 取 0x40990000，防御性。
- verify.py：order 元组加名。探测点取 0x40E3133C，选组才变。删除 --features 参数，CLI 只走自动检测（更严格的独立路径）；程序化 verify_pair(features=...) 接口保留给测试。

### 4.5 冻结、配方与基线修复

- tools/review_recipes.py 改单档案模式：只生成六组全选一条。
- tools/compile_units.py 为请求的单元补 record-layouts 转储（clang -Xclang -fdump-record-layouts -fsyntax-only）。
- tools/check_repository.py 的 REVIEWED_RECIPES_SHA 重算。另修基线存量红：vendor 目录加显式豁免（按 vendor/SP-z8-spd-v36lite.lock.json 的锁哈希核对后放行），配负控（改坏 vendor 文件仍必须被拒）。
- tools/check_release.py：CODE_FILES 与 SOURCE_FILES 白名单重排。shuttersound.bin 从特判变为普通单元资源。manifest schema 从 3 升到 4：删除 shuttersound_unit 段，快门声单元进普通单元列表。旧 schema-3 归档被新工具链明确拒绝（校验旧归档用旧标签的工具链），不做兼容层。
- tools/build_release.py：--shutter-unit 参数取消，shuttersound.bin 按普通单元资源读入。git 跟踪文件等于 SOURCE_FILES 加 REPOSITORY_FILES 的核对名单同步：SP 合并带进的 19 个未归类文件（sp_af.py、z8spaf 三个、SP 测试五个、prepare 工具、vendor 六个、docs/sp-af.md、superpowers 文档两个）与本分支的两个文档全部归类，docs/superpowers/ 整目录入仅仓库清单。
- 冻结审计口径：重排后段序与函数序改变，字级增量差异只作参考，不作为验收。验收是 unicorn 27 项加 13 项行为等价，加结构断言（入口在洞基址、零槽、符号齐全、尺寸不越 0x40986000）。

### 4.6 测试与验证

- tests/validate_combinations.py：一只构建腿（六组全选，prebuilt 与 source 两态、构建后请求式与探测式验证）加四类负控（['video-recording'] 子集拒绝、['custom-shutter-sound'] 单选拒绝、旧组名 framing、video-quality、photo-tools 轮换拒绝、'not-a-feature' 未知名拒绝）。断言模块长度恒为 81,807,711。脚本的 --stock 与 --report 为必填参数，运行时显式传参。
- tests/validate_shuttersound.py 的 32 选择叠加矩阵退役。unicorn verify_integration 27 项与 verify_staged 13 项保留。构建产物由 patch.py 的 --keep 落盘：payload.bin 为去 CRC 的模块载荷，symbols.txt 取钉定符号表并保持 nm -n 三列格式，record-layouts.txt 在 prebuilt 态取自 resources/shuttersound.json（source 态由构建期转储重生成）。三个产物保证 verify_integration 除 2.7 所述两行键控修正外零修改。注意 verify_integration.py 在导入时读 sys.argv[1]，验证脚本要先设好 sys.argv 再导入（27 加 13 是一次调用完成）。
- tests/validate_prebuilt_cli.py 改六组全选。保留 --all-version 与 --all-sha256 参数，默认参考哈希随 T10 同步。
- tests/test_compiled_paths.py：UNITS 与 FOLDERS 加 shuttersound。CODE_FILES 算术重写（shuttersound.bin 不进 git，算术按发布工具包口径）。
- tests/test_videoorientation.py：CENSUS 加一行。九处用子集调 compose 的测试（:1201、:1232、:1311、:1401、:1851、:1870、:1910、:1928、:1944）全部改为对六组全选配方断言或子集拒绝负控，并改用 prebuilt 模式（source 模式无法复现 Apple clang 钉定的上游单元）。:1404 传给 verify_contract 的 features 同步。
- tests/test_shuttersound_ids.py 保留。新增断言：firmware.c 的 0xD00 与 0xD15 常量与钉定区间一致，防止汇编常量与测试钉值失去同步。
- tests/test_shuttersound_unit.py（新增）断言：入口在洞基址、零槽、64 thunk、verify_integration 依赖的 13 个符号名齐全（防止未来内联删除，含 import 事件键 m2_import）、源无 .org、标签常量正确。
- z8-qemu 冒烟：载荷回到 stock 长度。按主仓常规流程跑拍摄就绪会话，不再需要 experimental-grown-main。
- 真机清单见 4.9。

### 4.7 退役清单

- shutter_sound.py 与 z8shuttersound/stack.py 删除。
- patch.py 的 --features 与 --interactive 删除，verify.py 的 --features 删除。
- macOS 应用整体移除（用户 2026-12-03 决定，不再使用）：删除 macos/ 目录（30 个文件）、docs/macos-app.md、resources/gui-catalog.json、tests/validate_gui_catalog.py、docs/images/ 下 8 张应用截图。tools/check_release.py 与 tools/check_repository.py 的清单同步，docs/releases.md 的工具包说明去掉应用源码条款。.github/workflows/host-checks.yml 删除 validate_gui_catalog 一步，保留 macos-latest 矩阵（Python 宿主回归，与应用无关）。
- z8shuttersound/builder.py 降级为维护者冻结工具：保留编译、零槽清零、配方生成、record-layouts 转储。删除追加、打包、RX、BSS 编辑路径。前像断言与槽回填逻辑移入 patcher。source-provenance.json 的 public_port_files_sha256 段（记录 builder.py 与 stack.py 的哈希）随之更新或删除。
- 保留：z8shuttersound/firmware 九文件、source-provenance.json、resources/shuttersound.bin（转 SPECS 资源，不进 git）、NOTICE。

### 4.8 改动文件清单

代码与注册：features.py、z8patch/compiled.py、z8patch/linker.py（original_<hex> 符号解析）、z8patch/contract.py、z8patch/shared.py、verify.py、z8shuttersound/src/firmware.c（新增）、z8shuttersound/patcher.py（新增）、z8shuttersound/builder.py（降级）、resources/compiled.json、resources/shuttersound.json、resources/shuttersound.bin（重生成，不进 git，只随发布工具包分发）、resources/combinations.json、tools/review_recipes.py、tools/compile_units.py、tools/build_release.py、tools/check_repository.py、patch.py、sp_af.py、z8spaf/overlay.py（见 4.10 两阶段）。

测试：tests/validate_combinations.py、tests/validate_shuttersound.py、tests/validate_prebuilt_cli.py、tests/test_compiled_paths.py、tests/test_videoorientation.py、tests/test_shuttersound_ids.py、tests/test_shuttersound_unit.py（新增）、tests/test_shuttersound_patcher.py（新增）、tests/validate_distribution.py、tests/test_spaf_cli.py、tests/test_spaf_overlay.py、tests/test_spaf_repoint.py、tests/validate_spaf.py、tools/check_release.py。

退役：shutter_sound.py、z8shuttersound/stack.py、macos/ 目录、docs/macos-app.md、resources/gui-catalog.json、tests/validate_gui_catalog.py、docs/images/macos-app-*.png（8 张）。

文档与外围：docs/feature-groups.md、docs/custom-shutter-sound.md、README.md、CHANGELOG.md、NOTICE.md、docs/releases.md、docs/validation.md、docs/ 下十份功能指南（anamorphic、h265、log-colour、opengate-nraw、photo-crop、pixelshift、prores、raw-precapture、sdr-heif、video-orientation，全部含 --features 示例）、.github/workflows/host-checks.yml。

### 4.9 真机清单

刷机前在六组全选产物上核对：原声 A 到 E 五档不变。设定菜单出现 Load WAV from card 行。外层快门音类型显示 CUS。导入确认流与双卡提交正常。干净关机重启后选择保持。五组功能回归（opengate 快照归一化单独核验）。

### 4.10 与 SP 叠加层的共处

all-in-one 已在 64e954d 并入 sp-af。核查结论（评审按文件偏移全量求交复核）：SP 叠加层的 93 处写入与快门声 26 处编辑零字节重叠。既有安排不变：0x4032E130 由基底写（SP 的丢弃清单继续成立），0x4032E134 由 SP 写链补丁，Q3 重定点（0x40F3E78C）与身份位故事不受影响。

硬耦合与处置，分两阶段：

- 第一阶段（随 T3，装钉之前）：sp_af.py 删除第四层。去掉 from z8shuttersound import stack（含 stack.LLVM 的两处引用）与 from shutter_sound import module_name/identity（内化为自有常量），打包改用 package.replace_eg 等长路径（先例 patch.py:58），独立回读改用 Package(candidate).eg。删除只服务快门声层的 --code-source、--llvm-bin、--keep 三个 CLI 参数。模块长度断言从 len(eg) > STOCK_BYTES 改为等于。manifest 与 --check 输出删掉 shutter_sound、shutter_sound_patches 与旧 module_name 字段。窗口并集审计的 sound patches 并入 base edits。tests/test_spaf_cli.py 与 tests/validate_spaf.py 同步。此时 sp_af 产物为五组加 SP，暂无自定义快门声，属分支内过渡态，第二阶段恢复。
- 第二阶段（随 T6，翻转之后）：z8spaf/overlay.py 的 ALL_FEATURES_PROFILE 改读六组全选单档案的键。链安全扫描从「指向 0x4032E134 恰一处」改为「恰两处」：洞内单元 displaced_label 的回跳一处，加 SP 大 span 尾调 0x40F41290 一处，两处分别校验字节来源。_check_boot_prefix 加显式豁免：仅 0x401680E8 的 8 字节（文件偏移 0x80E8，值须等于 0x2090000）放行，其余前缀仍逐字节等于 stock（评审实测：不豁免则 sp_af 构建必然失败）。tests/test_spaf_repoint.py 的「第二指向者」负控改「第三指向者」，tests/test_spaf_overlay.py 的 build_synth 夹具补一条合成洞内回跳。sp_af 的基底经 list(FEATURES) 自动变为六组全选，自定义快门声以原生形态回归。
- T10 全量验证加入 tests/validate_spaf.py 与 test_spaf 单元测试，sp_af 产物同批做一次 z8-qemu 冒烟。

SP 的原生化（前一轮讨论的路线 C）不受本节影响，仍是独立后续工作。

## 5. 非目标

- 不改快门声的功能行为。菜单结构、确认流程、卡上持久化、0xD00 标签族全部原样。
- 不做 63 种组合。不保留子集产品。
- 不动共享字符串表与视频菜单机器。
- 不吸收 SP。不做旧 schema-3 归档的兼容校验层。

## 6. 反目标

- 不削弱任何构建期断言。
- 身份字段唯一写入方不变。
- vendored 源与自有源不混放，GPL 出处边界维持现状。vendored 九文件零改动：重名标签与入口转发一律用宏包裹解决，不改 vendored 文本。
- 单元内不放可写状态，洞内只放代码与只读常量。

## 7. 留给实施者的决定

- 64 个 notice_slot thunk 用显式 64 段还是 .macro 展开。
- patch.py 拒绝子集时的错误消息文案（守卫消息由 features.selected_features 统一给出，CLI 透传）。
- builder.py 与 tools/compile_units.py 之间编译旗标的单一来源方式，避免两处漂移。
- builder.py 降级后是否改名。
- sp_af.py 内化 module_name 与 identity 常量的落点。

## 8. 风险与缓解

- unity 编译符号冲突：宏包裹隔离（实测一处 struct file 冲突已解决），不改 vendored 文件。
- 单元生长余量约 1.6 KB：SPECS limit 0x40986000 由链接器强制，越界即失败。未来单元增长时把数据子窗上移或换洞。
- 存储普查的 C 代码口径：只查手写汇编段，C 段按 precapture、pixelshift 先例，行为等价由 unicorn 覆盖。
- 分类器扫描位点漂移（未来输入变化）：构建大声失败，属预期行为。
- 行为等价：unicorn 27 项加 13 项、全量离线验证、z8-qemu 冒烟、真机清单四层覆盖。
- 单元重钉的编译器漂移：钉 LLVM 19.1.7，与现状一致。
- 基线存量红（check_repository 的 vendor 拒绝）：T3 显式修复并带负控。
