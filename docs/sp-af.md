# SP 单点 AF 拍摄对象侦测 / SP Single-point AF Subject Detection

简体中文 · [English](#english)

## 功能

`patch.py` 一条命令把官方 Z_8_0311.bin 构建成**全功能固件**：七个功能组全选，第六组之后是第七组 **SP 单点 AF 拍摄对象侦测**（`sp-af`）。产物形态唯一：不提供功能子集，也没有不含 SP 的变体。SP 与另外六组一起安装，模块 2 保持原厂长度 81,807,711 字节。构建命令与参数见[功能组指南](feature-groups.md)。

SP 带来三样东西。第一，照片拍摄菜单 A（photo A）a16 行之后新增一组复选框菜单，每个拍摄对象类型一行，逐项控制该类型的侦测掩码。第二，单点 AF 取景时出现拍摄对象检测框，与原厂 AF 框共存。第三，勾选立即生效：掩码字当场翻转，基址 0xA03D49D04，+4 是照片字、+8 是视频字；持久化走 SP 原有的设置事务（acquire、record、push），记录位属设置块 group 0x12，干净关机重启后保持，叠加版已真机验证。这族地址与功能组自己的 DS 记录族（0xA03D5Cxxx）互不重叠。

数据与出处：四个构建输入直接提交在 `z8spaf/data/` 下，`tests/test_spaf_data.py` 钉住每个文件的字节数与 sha256，`tools/check_repository.py` 的钉表再对 git 索引核一遍。`page-data.bin`（5,564 B）、`rows96.bin`（4,224 B）、`events96.bin`（768 B）是冻结的菜单记录，`z9-slice.bin`（6,224 B）是 Z9 5.30 的 producer 切片。出处记录在 `z8spaf/NOTICE`：菜单记录提取自 [South-Bridge/z8-single-point-subject-detection](https://github.com/South-Bridge/z8-single-point-subject-detection) 的 **v36-lite** 标签（commit f1f6ac97，GPL-3.0-only），producer 切片提取自该快照里的 Z9 5.30 派生段。差分测试的三个对照文件（`oracle/core-lite.bin`、`oracle/arena-v35.bin`、`oracle/tail-region.bin`）同样提交并钉哈希，所以裸 checkout 上差分层可跑。没有 vendor 下载步骤，构建不联网。

实现路线是原生化：**数据保真、代码重写、入口原位**。v36-lite 快照里 SP 的改写分两类处理。大 span 0x40F3911C..0x40F433EC（stock AF 缓存分发器，10,420 字）与 1,448 项跳表 0x44EC94B0..0x44ECC1F0 整体还原为原厂字节，原样执行。叠加时代在这两区的全部改写（压缩分发器、表基址链、跳表重定向）随叠加层退役；Q3 钩子重定点机制整体退役，0x40F3E78C 上只剩基底 opengate 自己的那笔既有编辑。尾区新代码、core 与 arena 提为六个原生汇编单元，放在原厂全零区 0x40195408..0x40200000 内，构建期断言前像为零：

| 单元 | 窗口 | 内容 |
|---|---|---|
| `spaf-core` | 0x401A0000..0x401A8000 | 菜单观察者核心（1,552 B），九个入口按原偏移固定 |
| `spaf-text` | 0x401A8000..0x401AA000 | 九个标题查找跳板 |
| `spaf-menu` | 0x401AA000..0x401B2000 | 勾选页入口、行填充、切换与保存流程、刷新包装器 |
| `spaf-gate` | 0x401B2000..0x401B4000 | 引擎门（原 65 条指令）加门内播种 |
| `spaf-arena` | 0x401E4000..0x401E4500 | producer 前端 shim（924 B） |
| `spaf-dualbox` | 0x401E5D50..0x401E5DB0 | 双框存根（96 B） |

Z9 切片 6,224 B 按数据编辑放置 0x401E4500..0x401E5D50，同样断言前像为零、sha256 固定。切片是可执行字节，但按编辑放置，不进单元。

外部接线走两类编辑。逐字节保留类（与叠加版相同的地址与字节）：32 个 core 钩子字，目标为九个原偏移入口；链补丁 0x4032E134 写 `b 0x401A0040`，全镜像指向这个地址的分支恰一处，即快门声单元在 0x40985724 的回跳；两条 arena 入口补丁 0x40DFF688（`bl 0x401E4000`）与 0x403852C4（`b 0x401E5D50`）；10 条 AF 模式掩码立即数补丁；3 条小补丁；18 条小数据 span；96 行表（0x43A99DD8，4,224 B）；事件指针表（0x43A9AE58，768 B）。重编码类（地址不变，字节按新目标生成，全部带 stock 前像断言）：引擎门位点 0x40F18DDC 改指 spaf-gate 入口；九个标题位点（0x4032DB6C、0x4032E19C、0x4032E258、0x4032E2A0、0x4032E364、0x4032E458、0x4032E4B0、0x4032E554、0x4032E618）改指 spaf-text 的九个入口；页数据 span 0x43279498（5,564 B）里 12 个代码指针字段改指 spaf-menu 入口；页记录槽 0x44D54FE8 改指刷新包装器。切换流程（原切换函数、保存存根、返回点、有效类型刷新）整体搬进 spaf-menu，调用与返回全部单元内闭环。0x4032E130 归快门声单元，SP 不触碰。叠加版还写过的两处掩码字面量（0x40F41208、0x40F414F8，值 0xA03D49D04 移入单元字面量池）、四条 carrier 遗留字、孤儿代码 0x40F41254..0x40F41294 与切换流程的镜像补丁点 0x40F414DC 都不再写。这四条字不写，证据是：把切换事务放进原厂设置核心里完整跑一遍，acquire、record、push 全由原厂指令执行，两个 carrier 的存储字 0xA03D702F4 与 0xA03D481C8 上没有任何写入。这次动态复现于 2026-12-05 执行，固化为常驻测试 `tests/test_spaf_toggle_unmocked.py`。用户同日真机核验了 DX 裁切提醒一项（0x0200054B），SP 勾选与它互不影响。另一个 carrier 0x02001D76 没有真机记录，静态追踪没有发现订阅方写它的存储字。描述字保持原厂值，两项设置的读写照原厂接线走。身份字段继续由 features.build 唯一写入。完整台账（每条编辑的前像与用途）是 `z8spaf/patcher.py` 的常量表，由测试固定。

标题消息 id 已迁移（2026-12-06 真机发现并修复，2026-12-08 补齐第四触点）。SP 页标题原先用消息 id 0xC41（十进制 3137），这个数同时是 opengate N-RAW 字符串表的首个 id。带 SP 的固件里，整合镜像画幅尺寸页（0x408C2000）首行请求 id 3137，spaf 分类器的 `cmp w1, #0xc41` 先命中，首行文本被替换成 SP 标题「活动拍摄对象侦测选项」；视频 i 菜单主拨盘条第一个 3:2 档的 strip32 标签同用 id 3137，受同一影响。修复把标题 id 改为 0xCB3（十进制 3251），超过七组字符串表的最大 id 3250，六组与七组形态都空闲，cmp 的 12 位立即数可直接编码。触点同步改动：core.S 分类器的 cmp、text.S 九个跳板的 cmp、core.S 数据尾的消息 id 字、page-data.bin 里请求标题的两行（偏移 3268 与 4468 各一个小端字）。2026-12-08 补上行表残留：`rows96.bin` 里行 17（photo item 0x33A5）与行 95（video g6 item 0x31F3）的两个 id 字段（44 字节行的行内偏移 0 与 8，即文件偏移 748、756、4180、4188）仍请求 0xC41，真机上「活动拍摄对象侦测选项」菜单这两行的标签命中字符串表行 3137，显示分辨率文本「[FX] 8256×5504  30p」；四个小端字改为 0xCB3。0xC40（十进制 3136，原厂空串，无人请求）与 0xC42 保持原值。常驻守护 `tests/test_spaf_message_ids.py` 收集两个拦截单元的全部 cmp 12 位立即数，与 `z8patch/shared.py` STRING_IDS 注册的字符串 id 求交集，要求交集为空；`tests/test_spaf_data_message_ids.py` 以 u16/u32 两种宽度扫描 `z8spaf/data/` 下全部 `.bin`（四个构建输入加三个 oracle），断言除白名单外无 0xC41 残留——白名单仅 oracle/core-lite.bin 偏移 1484 一处，那是原版 v36-lite 参照字节里数据尾的 {0xC40, 0xC41, 0xC42} 消息 id 块，参照字节不进镜像。差分测试改为配对场景，oracle 用 0xC41、单元用 0xCB3，断言两侧下游行为一致，交叉输入两侧都按 miss 处理。

## 构建与核验

```sh
python patch.py Z_8_0311.bin --version 04.47 --tag n1 --output build/spaf
```

版本 `NN.NN` 与标签（一位小写字母加一位数字，默认 p0）由用户自选。示例用 04.47 / n1；叠加版参考产物用的是 a1，两种身份对应不同字节。依赖与全部参数见[功能组指南](feature-groups.md)：构建必需 capstone，差分套件另需 unicorn。输出 `Z_8_<NNNN>.bin`、`manifest.json`、`SHA256SUMS.txt`，manifest 状态 `BUILT_AND_LOCALLY_VERIFIED`。

核验分三层：

- 构建期断言（进程内，任何一条失败即构建失败）：台账逐条前像断言，字与 span 编辑钉 stock 前像，三个大数据 span（页数据、96 行表、事件表）钉 stock 区的 sha256，单元与切片放置断言前像为零；每条编辑先过禁写区守卫，分发器与跳表两区不得出现任何 SP 编辑；存储普查要求单元的数据写入目标落在自己的只读窗口之外，0xA03D49D04 族等白名单逐条带书面证据；spaf-core 九入口与 arena、dualbox 的基址入口按偏移钉定；spaf-gate 必须含 magic 字面量；页数据的代码指针字段必须指向登记过的单元入口，跨区指针普查强制这一点。
- 独立核验（每次构建后自动执行）：`verify.py` 独立解封装，核对原始输入、声明编辑、未修改字节、其他模块、身份和校验值，sp-af 由链字 0x4032E134 自动识别。`verify_contract` 另有一组 sp-af 契约事实：分发器区逐字等于 stock，唯一豁免 0x40F3E78C，须解码为指向 opengate 单元窗的无条件分支；跳表区逐字等于 stock；0x4032E130 等于基底快门声分支；0x4032E134 等于 `b 0x401A0040`，且全镜像恰一处分支指向它；32 个钩子字逐一解码为指向九个固定 core 入口的分支；arena 两条镜像补丁的目标为 0x401E4000 与 0x401E5D50；切片区 sha256 等于固定值；gate 窗内存在 magic 0x3146415A 与播种常量 0x5F0、0x6F0 的 MOVZ 字。
- 确定性：同一输入两次构建逐字节一致。

预编译单元与配方冻结在仓库里。`resources/compiled.json` 记 28 个单元，六个 spaf 单元各带六个 `.S` 源文件的指纹，编译器钉 LLVM 19.1.7。`resources/combinations.json` 有两个档案：`z8-c311-groups-v2-1111111`（七组全选，1,445 行）与 `z8-c311-groups-v2-1111011`（六组生成形态，复用前者的共享行，另加 41 行重发行，共 1,486 行条目）。两次冻结都做过增量审计：旧六组配方的 1,358 行一行未删、一行未改写；新增 87 行全部属于 sp-af，其中 69 行逐字节保留、12 行重编码（携带 12 个重编码指针字段的页数据 span 计作一行）、6 行是单元放置。2026-12-06 的标题 id 迁移触发再冻结：两个档案各只有 3 行变化（spaf-core、spaf-text 单元与页数据 span），三行都只改 new_sha256，其余 1,483 行逐行不变。2026-12-08 的 rows96 迁移触发第二次再冻结：共享数组只有 96 行表 span 一行变化（只改 new_sha256，两档案共用该行），其余 1,485 行逐行不变；compiled.json 不动——六个单元源未改，源码指纹与预编译字节逐一复核不变。

本地测试共 16 个套件：`test_spaf_data.py` 数据钉（任何环境可跑）、`test_spaf_message_ids.py` 消息 id 碰撞守护（任何环境可跑）、`test_spaf_data_message_ids.py` 数据文件残留 id 守护（任何环境可跑）、八个 `test_spaf_diff_*.py` 差分套件（需要 unicorn）、`test_spaf_compose.py`、`test_spaf_contract.py`、`test_spaf_freeze.py`、`test_spaf_patcher.py` 与 `test_spaf_toggle_unmocked.py`（切换事务不 mock，原厂设置核心直跑）。后五个的完整形态需要真固件与钉定的 clang 19.1.7，其中 `test_spaf_toggle_unmocked.py` 还需要 unicorn。缺件时相关类按仓库惯例跳过。

## 默认值播种与自愈

叠加版有两项缺口：掩码没有默认值兜底，新刷机或清零后菜单显示全部未勾选，勾一次才写入；A/B 设置库切换与恢复出厂可能丢掩码。本版按用户 2026-12-05 的裁定改为**门内播种**。这是与叠加版仅有的两个行为差异，其余场景的对齐目标不变：

- spaf-gate 入口先读 [0xA03D49D04]。等于 magic 0x3146415A 时直接进门。不等时先写 [+4]=0x5F0（照片默认集合）与 [+8]=0x6F0（视频默认集合），最后写 [基址]=0x3146415A。数据在前、标记在后：中断至多留下「标记缺失」，下次进门重播，幂等自愈。
- 0x5F0 与 0x6F0 复现上游 v36-lite 模板的默认侦测集合。新刷机后第一次进 AF 引擎门即播种，勾选页按默认集合出框，不需要先勾一次。
- 任何把记录位清零的场景（A/B 库切换、恢复出厂）在下一个 AF 周期回默认勾选。真保留跨库勾选需要先逆向设置块记录位的复制例程，这个例程两个仓库都还没有逆向，本轮不做。
- 用户主动全关以「标记在场加零掩码」保持，播种不会覆盖它。自叠加版（04.47.a1 等旧叠加产物）升级后，因旧版从不写标记字，首次对焦（引擎门首跑）会把勾选一次性重置为默认集合。重置仅此一次；此后标记在场，原生版自身的勾选保持（含主动全关）不受影响。
- 播种写的是设置块 RAM，不经设置事务；值随下一次事务或干净关机落盘。即使丢失，下一周期重播。
- 勾选路径的事务持久化（acquire 0x41014524、record 0x4101438C、push 0x41014200）在 spaf-menu 的保存存根里原样保留，断电保留行为与叠加版一致。

## 已知限制

- HUD 拍摄对象类型图标未实现：上游 SP 六次尝试均失败，列为非目标。
- 视频侧 g6 页：上游已接线，未真机验证。
- 跨库不保留用户勾选：库切换后回默认（见上一节）。
- 断电取电池属于不干净断电：设置事务机制原样保留，与叠加版同状态，干净关机重启不受影响。
- SP 上游升级没有自动通道：上游每次改进需要人工移植，差分 oracle 钉的是 v36-lite 的语义。

## 维护规则

- 携带字节改动必须连同更新 `tests/test_spaf_data.py` 与 `tools/check_repository.py` 的 SP_DATA 钉，两处注释都写明了这一点。
- SP 的拦截 id（core.S 与 text.S 的全部 cmp 12 位立即数）不得落入功能组字符串表 id 范围（3137 起到 STRING_IDS 注册表最大 id）。`tests/test_spaf_message_ids.py` 静态守护；新增或改动拦截 id 时先跑它，改后必须全绿。2026-12-06 的 0xC41 撞 3137 即是这条规则缺守护造成的真机 bug。
- 携带数据里的 id 字段不得残留已迁移的旧 id。id 迁移要盘点全部触点：源码 cmp、数据尾字、页数据行、行表行。`tests/test_spaf_data_message_ids.py` 以 u16/u32 两种宽度扫描 `z8spaf/data/` 下全部 `.bin` 守护这一点（oracle/core-lite.bin 偏移 1484 的原版消息 id 块是唯一白名单）。2026-12-08 的 rows96 残留即是 2026-12-06 迁移漏扫数据文件造成的延续 bug。
- 禁写区（分发器 0x40F3911C..0x40F433EC、跳表 0x44EC94B0..0x44ECC1F0）由契约事实强制，任何落入两区的编辑会让独立核验失败。不得为了让断言成立改动 Q3 钩子 0x40F3E78C，那会砍掉 opengate 的快照归一化。
- 播种常量（magic 0x3146415A 与默认值 0x5F0、0x6F0）是契约事实。改值要先改 `z8spaf/patcher.py` 的台账与 gate 源码，再同步契约。
- Fenestra 公开源码版 `sp_af` 在 PR #4 合并时把写路径改成了 `LDAXR`/`STLXR` 独占合并写：写方只改选中行的位，独占存储失败由前端重读重试，修的是 WLM 前端跨服务往返的读、写窗口里设置块整块恢复被旧值盖掉的竞态。本移植不移植这个写法。`spaf_toggle` 的翻转读与写之间只隔一条 `eor`，窗口小数个量级，且这组 `ldr`/`eor`/`str` 照录 v36-lite 原生代码，剩下的风险与上游 SP 自身相同；持久化随后走原厂设置事务（acquire、record、push 全原厂指令）。将来若要跟进，把翻转改成独占读改写加重试即可，代价是 `resources/compiled.json` 的单元指纹变动，需要重走带增量审计的再冻结。
- 上游 SP 升级按「数据保真、代码重写、入口原位」重走一轮：新快照先重提取数据件与差分 oracle，测试对着新字节重钉。

## 验证范围

**未发布版，原生七组（2026-12-05 冻结）。** 离线证据三层全绿：

- 单元差分（unicorn，对照 v36-lite 原始字节）：`spaf-dualbox` 与 `spaf-arena` 的 shim 与 oracle 逐字节一致；`spaf-core` 与 oracle 逐字节一致，仅 +0xD0 与 +0xDC 两个 adrp 字换成算出同一寄存器值的 movz（汇编链只做分支重定位，adrp 需要页重定位，被拒绝）；`spaf-text` 与九个原版岛逐指令一致，仅分支立即数随新地址变化，等价性由差分运行证明；`spaf-gate` 是原 65 条引擎门指令加 11 条播种前缀（标记检查与播种共 10 条，另 1 条是为存储普查兼容重装记录基址的 ldr）；`spaf-menu`（切换流程与页面机器合并重写）不追求字节一致，等价性由差分场景证明，寄存器、调用、存储、出口与分支目标逐字段对拍。差分合计 57 项（lab 5、dualbox 5、text 5、gate 8、shim 4、menu_toggle 5、menu_page 7、core 18）。
- 契约与冻结：`test_spaf_contract.py` 18 项、`test_spaf_compose.py` 19 项、`test_spaf_freeze.py` 9 项、`test_spaf_patcher.py` 38 项、`test_spaf_data.py` 2 项、`test_spaf_toggle_unmocked.py` 2 项全部通过；`check_repository.py --all` 0 findings（351 个索引文件）。
- 全链路：`tests/validate_combinations.py` 在真固件上 PASS，档案 `z8-c311-groups-v2-1111111`。

验证链条已于 2026-12-05 跑完并全部通过：离线全量电池在七组产物上的门禁重跑全绿，含 04.47.n1 门禁构建（固件包 SHA-256 `f628ae146613e4b415e6f056bf0084b059c6dfdefb977ddf53034c85bc10ce19`）；原生产物的 z8-qemu 冒烟两个会话全过（208/208 加 57/57 项检查，证据在主仓 `docs/z8-qemu/sp-af-native-smoke.md`）；用户经 web 控制口完成菜单交互核验并报告通过；真机八项清单由用户核验，八项全过。对照对象是叠加版产物 04.47.a1（同机同场景）。产物为用户核验状态，未发布。仍待做：脚本化 RAW 采集与 Record/Stop 视频冒烟，以及回归参考的切换与发布裁定（`validate_prebuilt_cli` 与 host-checks 的默认参考按裁定钉在六组 04.47.p0）。细节与逐项结论见[验证记录](validation.md)。

真机核验清单（设计文档 4.9 节，八项）：

1. 菜单项存在（photo A a16 后新页）
2. 勾选即时刷新
3. 单点 AF 双框共存
4. 干净关机重启勾选保持
5. 六组功能回归（opengate 快照归一化单独核验）
6. C1/动态/自动区域回归
7. 默认播种态：新刷机未勾选时按默认集合出框
8. 库切换自愈：切换库后下一个 AF 周期回默认勾选

前六项重跑叠加版已真机通过的六项清单，后两项核验本版的新行为。用户已于 2026-12-05 执行，八项全部通过。被测相机自 04.47.a1 升级而来，升级后首次对焦把勾选一次性重置为默认集合，与升级路径的预期一致；第 4 项在这场重置之后执行，先重新设好勾选，再做干净关机重启核对。执行与逐项结论记录在[验证记录](validation.md)。

**历史基线，叠加版（2026-12-04）。** 叠加版产物 04.47.a1（固件包 SHA-256 `24a9326c2912d03e38c3317425964e011e2dadb059b33dc6b95c79fb52739eae`）是真机验证过的语义基准：六项清单、z8-qemu 冒烟（210 项运行检查）与用户交互核验都在 2026-12-04 通过，记录见[验证记录](validation.md)。本版的行为目标与它一致，两项裁定的偏差（默认值播种与清零自愈）除外。更早的五组加叠加快门声形态（2026-12-03）也记录在[验证记录](validation.md)。本工具不写卡、不操作相机；实验固件风险见 `NOTICE.md`。

## English

`patch.py` builds the **all-features firmware** from the official Z_8_0311.bin in one command: all seven feature groups together, with **SP single-point AF subject detection** (`sp-af`) as the seventh. This is the only product shape: no feature subsets and no SP-free variant exist. SP installs with the other six groups, and module 2 keeps its stock length of 81,807,711 bytes. See the [feature-group guide](feature-groups.md#english) for the command and its options.

The SP feature adds three things. First, a checkbox menu page after row a16 of photo shooting menu A, one row per subject type, each toggle controlling that type's detection mask. Second, in single-point AF a subject-detection frame appears and coexists with the stock AF frame. Third, a toggle takes effect at once: the mask word flips in place, base 0xA03D49D04 with the photo word at +4 and the video word at +8, and persistence goes through the SP settings transaction (acquire, record, push) into the settings-block record group 0x12, kept across a clean shutdown and restart, real-camera verified in the overlay era. This record family does not overlap the DS record family of the feature groups (0xA03D5Cxxx).

Data and provenance: four build inputs are committed under `z8spaf/data/`, pinned by size and sha256 in `tests/test_spaf_data.py` and checked a second time against the git index by the pin table of `tools/check_repository.py`. `page-data.bin` (5,564 B), `rows96.bin` (4,224 B) and `events96.bin` (768 B) are the frozen menu records, and `z9-slice.bin` (6,224 B) is the Z9 5.30 producer slice. `z8spaf/NOTICE` records the provenance: the menu records were extracted from the **v36-lite** tag (commit f1f6ac97, GPL-3.0-only) of [South-Bridge/z8-single-point-subject-detection](https://github.com/South-Bridge/z8-single-point-subject-detection), and the producer slice from the Z9 5.30-derived part of that snapshot. The three differential-test oracles (`oracle/core-lite.bin`, `oracle/arena-v35.bin`, `oracle/tail-region.bin`) are committed and pinned the same way, so the differential layer runs on a bare checkout. There is no vendor fetch step, and the build touches no network.

The implementation route is native: **data kept, code rewritten, entries in place**. The v36-lite snapshot's changes fall into two classes. The big span 0x40F3911C..0x40F433EC (the stock AF cache dispatcher, 10,420 words) and the 1,448-entry jump table 0x44EC94B0..0x44ECC1F0 go back to their stock bytes and run as stock. Every overlay-era write in those two regions (the compressed dispatcher, the table-base chain, the jump-table redirect) retired with the overlay, and so did the Q3 re-pointing mechanism: 0x40F3E78C keeps only the base opengate's own pre-existing edit. The tail-island code, the core and the arena became six native assembly units placed in the stock zero region 0x40195408..0x40200000, with a stock-zero preimage asserted at build time:

| Unit | Window | Contents |
|---|---|---|
| `spaf-core` | 0x401A0000..0x401A8000 | the menu observer core (1,552 B), nine entries pinned at their original offsets |
| `spaf-text` | 0x401A8000..0x401AA000 | the nine title-lookup trampolines |
| `spaf-menu` | 0x401AA000..0x401B2000 | page entries, row fill, the toggle and save flow, the refresh wrapper |
| `spaf-gate` | 0x401B2000..0x401B4000 | the engine gate (the original 65 instructions) plus in-gate seeding |
| `spaf-arena` | 0x401E4000..0x401E4500 | the producer front-end shim (924 B) |
| `spaf-dualbox` | 0x401E5D50..0x401E5DB0 | the dual-box stub (96 B) |

The 6,224 B Z9 slice is placed as a data edit at 0x401E4500..0x401E5D50, also with a stock-zero preimage and a pinned sha256. The slice is executable bytes, but it is placed as an edit and is not a unit.

The external wiring uses two edit classes. Kept byte-identical, same addresses and bytes as the overlay product: the 32 core hook words, each targeting one of the nine pinned entries; the chain patch at 0x4032E134 writing `b 0x401A0040`, with exactly one branch in the whole image pointing at that address, the back-jump of the shutter-sound unit at 0x40985724; the two arena entry patches 0x40DFF688 (`bl 0x401E4000`) and 0x403852C4 (`b 0x401E5D50`); ten AF mode-mask immediate patches; three small patches; 18 small data spans; the 96-row table (0x43A99DD8, 4,224 B); the event pointer table (0x43A9AE58, 768 B). Re-encoded, address unchanged and bytes generated from the unit entry tables, every one with a stock-preimage assertion: the mode-gate word 0x40F18DDC to the spaf-gate entry; the nine title sites (0x4032DB6C, 0x4032E19C, 0x4032E258, 0x4032E2A0, 0x4032E364, 0x4032E458, 0x4032E4B0, 0x4032E554, 0x4032E618) to the nine spaf-text entries; the twelve code-pointer fields of the page-data span 0x43279498 (5,564 B) to spaf-menu entries; the page-record slot 0x44D54FE8 to the refresh wrapper. The toggle flow (the original toggle function, the save stub, the return point and the effective-type refresh) moved into spaf-menu as one piece, with every call and return closed inside the unit. 0x4032E130 belongs to the shutter-sound unit, and SP never touches it. The two mask literals the overlay wrote (0x40F41208 and 0x40F414F8, value 0xA03D49D04 moved into unit pools), the four carrier words, the orphan code 0x40F41254..0x40F41294 and the toggle flow's mirror patch site 0x40F414DC are no longer written. Leaving the four carrier words unwritten rests on evidence: a toggle transaction run through the genuine stock settings core, with acquire, record and push executing as stock instructions, writes nothing on either carrier storage word 0xA03D702F4 or 0xA03D481C8. The dynamic reproduction ran on 2026-12-05 and is frozen as the permanent test `tests/test_spaf_toggle_unmocked.py`. The user verified the DX crop alert (0x0200054B) on the camera the same day, and the SP ticks and that setting do not affect each other. The other carrier, 0x02001D76, has no on-camera record, and static tracing found no subscriber writing its storage. The descriptors keep their stock values, so both settings stay fully stock-wired. The identity fields stay written by features.build alone. The full ledger, each edit with its preimage and purpose, is the constant tables of `z8spaf/patcher.py`, pinned by tests.

The title message id moved (found on a real camera and fixed on 2026-12-06, with the fourth touchpoint completed on 2026-12-08). The SP page title rode message id 0xC41 (decimal 3137), which is also the first opengate N-RAW string id. On a camera with sp-af, the image-size page of the composed menu (0x408C2000) requested id 3137 for its first row, the spaf classifier's `cmp w1, #0xc41` hit first, and the row's text became the SP title; the first 3:2 entry of the video i-menu main-dial strip carries the same id 3137 and was affected the same way. The fix moves the title id to 0xCB3 (decimal 3251), past the seven-group string table's highest id 3250, free in both the six-group and the seven-group shapes, and encodable as a cmp 12-bit immediate. The touchpoints changed together: the classifier cmp of core.S, the nine trampoline cmps of text.S, the data-tail message id word of core.S, and the two page-data.bin rows that request the title (one little-endian word each at offsets 3268 and 4468). The 2026-12-08 completion adds the row-table residue: in rows96.bin, rows 17 (photo item 0x33A5) and 95 (video g6 item 0x31F3) still requested 0xC41 at their two id fields (in-row offsets 0 and 8 of the 44-byte row, file offsets 748, 756, 4180 and 4188), so on a real camera the two rows of the「活动拍摄对象侦测选项」menu hit string table row 3137 and showed the resolution text「[FX] 8256×5504  30p」; the four little-endian words became 0xCB3. 0xC40 (decimal 3136, the stock empty string, requested by no feature group) and 0xC42 keep their values. The permanent guard `tests/test_spaf_message_ids.py` collects every cmp 12-bit immediate of the two intercept units and requires an empty intersection with the string ids registered in `z8patch/shared.py` STRING_IDS; `tests/test_spaf_data_message_ids.py` scans every `.bin` under `z8spaf/data/` (the four build inputs and the three oracles) at both u16 and u32 widths and requires no 0xC41 outside the whitelist -- whose single entry is oracle/core-lite.bin offset 1484, the data-tail {0xC40, 0xC41, 0xC42} message id block of the unmodified v36-lite reference bytes, which never enter an image. The differential tests became paired scenarios, the oracle running 0xC41 and the unit 0xCB3 with the downstream behavior asserted equal, and each crossed input treated as a miss on both sides.

### Build and verification

```sh
python patch.py Z_8_0311.bin --version 04.47 --tag n1 --output build/spaf
```

The version `NN.NN` and the tag (one lowercase letter plus one digit, default p0) are user-chosen; the example uses 04.47 / n1, while the overlay-era reference product used a1, so the two identities name different bytes. Dependencies and every option are in the [feature-group guide](feature-groups.md#english): the build needs capstone, the differential suites also need unicorn. Outputs are `Z_8_<NNNN>.bin`, `manifest.json` and `SHA256SUMS.txt`, with the manifest status `BUILT_AND_LOCALLY_VERIFIED`.

The checks come in three layers:

- Build-time assertions, in process, and any failure fails the build: per-edit preimage assertions over the whole ledger, word and span edits pinning their stock bytes, the three big data spans (page data, the 96-row table, the event table) pinning the sha256 of their stock regions, and the unit and slice placements asserting stock-zero windows; a forbidden-region guard in front of every edit, so no sp-af edit may land in the dispatcher or jump-table regions; a store census requiring each unit's data stores to resolve outside its own read-only window, with whitelists like the 0xA03D49D04 family carrying written evidence; the nine spaf-core entries and the arena and dualbox base entries pinned at their offsets; a magic-literal check on spaf-gate; and every page-data code-pointer field naming a registered unit entry, enforced by the cross-region pointer sweep.
- The independent audit after every build: `verify.py` unpacks on its own and checks the exact input, the declared edits, the untouched bytes, the other modules, the identities and the checksums, detecting sp-af from the chain word 0x4032E134. `verify_contract` adds a set of sp-af contract facts: the dispatcher region equals stock word for word, the sole exemption 0x40F3E78C decoding as an unconditional branch into the opengate unit window; the jump-table region equals stock word for word; 0x4032E130 equals the base shutter-sound branch; 0x4032E134 equals `b 0x401A0040`, with exactly one branch in the whole image pointing at it; the 32 hook words decoding one by one as branches to the nine pinned core entries; the two arena mirror patches targeting 0x401E4000 and 0x401E5D50; the slice region's sha256 equal to its pin; and the gate window carrying the magic 0x3146415A and the MOVZ words of the seeding constants 0x5F0 and 0x6F0.
- Determinism: two builds of one input give the same bytes.

The prebuilt units and the recipes are frozen in the repository. `resources/compiled.json` pins 28 units, the six spaf units each carrying the fingerprint of the six `.S` sources, with the compiler pinned to LLVM 19.1.7. `resources/combinations.json` holds two profiles: `z8-c311-groups-v2-1111111` (all seven groups, 1,445 rows) and `z8-c311-groups-v2-1111011` (the six-group generation mode, reusing the shared rows of the first plus 41 re-emitted rows, 1,486 row entries in total). Both freezes carried an incremental audit: all 1,358 rows of the old six-group recipe survive unchanged, no row dropped and no row rewritten, and exactly 87 new rows appear, every one an sp-af row: 69 kept byte-identical, 12 re-encoded (the page-data span carrying the twelve re-encoded pointer fields counts as one row) and 6 unit placements. The title id move of 2026-12-06 triggered a refreeze: exactly 3 rows changed in each profile (the spaf-core and spaf-text units and the page-data span), each row changing only its new_sha256, with the other 1,483 rows unchanged row for row. The rows96 move of 2026-12-08 triggered a second refreeze: exactly one row of the shared array changed (the 96-row table span, new_sha256 only, indexed by both profiles), with the other 1,485 rows unchanged row for row; compiled.json stays put -- the six unit sources are untouched, and the source fingerprints and the prebuilt bytes were re-verified identical.

The local suites number sixteen: `test_spaf_data.py` (the data pins, runnable anywhere), `test_spaf_message_ids.py` (the message id collision guard, runnable anywhere), `test_spaf_data_message_ids.py` (the data-file residual id guard, runnable anywhere), the eight `test_spaf_diff_*.py` differential suites (unicorn), and `test_spaf_compose.py`, `test_spaf_contract.py`, `test_spaf_freeze.py`, `test_spaf_patcher.py` and `test_spaf_toggle_unmocked.py` (the toggle transaction unmocked, the stock settings core running for real). The last five need the real firmware and the pinned clang 19.1.7 for their full form, `test_spaf_toggle_unmocked.py` also needs unicorn, and the fixture classes skip without them.

### Default seeding and self-healing

The overlay product had two gaps: no default-value fallback for the masks, so a fresh flash or a wiped record showed every row unchecked until the first toggle, and A/B settings-bank switches or factory resets could drop the masks. This version adopts **in-gate seeding** by the user's ruling of 2026-12-05. These are the only two behaviour differences from the overlay product; everything else aims to match it:

- On entry the spaf-gate reads [0xA03D49D04]. When it equals the magic 0x3146415A, the gate proceeds. Otherwise it first writes [+4]=0x5F0 (the photo default set) and [+8]=0x6F0 (the video default set), and writes [base]=0x3146415A last. Data before the marker: an interruption leaves at most a missing marker, the next gate entry replays the seeding, and the sequence is idempotent.
- 0x5F0 and 0x6F0 reproduce the default detection sets of the upstream v36-lite template. After a fresh flash, the first pass through the AF engine gate seeds the masks, the checkbox page shows the default set, and no first toggle is needed.
- Any scenario that zeroes the record bits (an A/B bank switch, a factory reset) returns to the default ticks at the next AF cycle. Truly keeping the ticks across a bank switch needs the copy routine of the settings-block record bits reverse engineered first; neither repository has it, and this round does not include it.
- A deliberate all-off selection stays as marker present plus zero masks, and the seeding never overwrites it. A camera upgraded from an overlay-era build (04.47.a1 and the earlier overlay products) starts with a missing marker, because the overlay never wrote the marker word. The first focus run after such an upgrade (the first run of the engine gate) resets the ticks to the default set once. From then on the marker is present, and the native build keeps the user's ticks, including a deliberate all-off.
- The seeding writes settings-block RAM and bypasses the settings transaction; the values reach disk with the next transaction or a clean shutdown. If they are lost, the next cycle replays them.
- The toggle path's transaction persistence (acquire 0x41014524, record 0x4101438C, push 0x41014200) stays as it was inside the save stub of spaf-menu, so the power-loss behaviour matches the overlay product.

### Known limits

- No HUD subject-type icon: upstream failed six attempts, and it stays a non-goal.
- The video-side g6 page: wired upstream, not verified on a real camera.
- Ticks do not carry across a settings-bank switch: the masks return to the defaults (see the previous section).
- Pulling the battery is an unclean shutdown: the settings-transaction mechanism is preserved, the same state as the overlay product, and a clean shutdown and restart is unaffected.
- No automatic channel for upstream SP upgrades: each upstream improvement needs a manual port, and the differential oracles pin the v36-lite semantics.

### Maintenance rules

- A change to the carried bytes must update the pins of `tests/test_spaf_data.py` and the SP_DATA table of `tools/check_repository.py` together; the comments at both places say so.
- The SP intercept ids (every cmp 12-bit immediate of core.S and text.S) must stay off the feature string id range (3137 up to the registry's highest id in STRING_IDS). `tests/test_spaf_message_ids.py` guards this statically; run it first when adding or moving an intercept id, and it must pass after the change. The 0xC41-versus-3137 collision of 2026-12-06 was a real-camera bug caused by this guard being missing.
- Id fields in the carried data must not keep a migrated old id. An id move must sweep every touchpoint: the source cmps, the data-tail word, the page-data rows and the row-table rows. `tests/test_spaf_data_message_ids.py` guards this with a u16/u32 byte-level scan of every `.bin` under `z8spaf/data/` (the one whitelist entry is the original message id block of oracle/core-lite.bin at offset 1484). The rows96 residue of 2026-12-08 was the continuation bug of the 2026-12-06 move missing the data files.
- The forbidden regions (the dispatcher 0x40F3911C..0x40F433EC and the jump table 0x44EC94B0..0x44ECC1F0) are contract facts, and any edit landing in either region fails the independent audit. Do not change the Q3 hook 0x40F3E78C to make an assertion pass: that would cut opengate's snapshot normalisation.
- The seeding constants (the magic 0x3146415A and the defaults 0x5F0, 0x6F0) are contract facts. Changing them means changing the ledger of `z8spaf/patcher.py` and the gate source first, then the contract.
- The Fenestra public-source `sp_af` switched its write path to an `LDAXR`/`STLXR` exclusive merge at the merge of PR #4: the writer changes only the selected row's bits and the frontend re-reads and retries a failed exclusive store, closing a race where a whole-record settings restore lands inside the WLM frontend's read-to-write window across a service round trip. This port keeps its own form. The flip in `spaf_toggle` has one `eor` between its read and its write, a window orders of magnitude smaller, and the `ldr`/`eor`/`str` sequence reproduces the v36-lite native code, so the residual exposure matches upstream SP itself; persistence then runs through the stock settings transaction (acquire, record, push all stock instructions). Taking the change later means an exclusive read-modify-write with retry in the flip, a changed unit fingerprint in `resources/compiled.json`, and a re-freeze with the incremental audit.
- An upstream SP upgrade reruns the whole route, data kept, code rewritten, entries in place: extract the data files and the differential oracles from the new snapshot first, then re-pin the tests against the new bytes.

### Validation scope

**Unreleased, the native seven groups (frozen 2026-12-05).** The offline evidence is green at three layers:

- Unit differentials (unicorn, against the original v36-lite bytes): `spaf-dualbox` and the `spaf-arena` shim are byte-identical to their oracles; `spaf-core` is byte-identical to its oracle except the two adrp words at +0xD0 and +0xDC, replaced by movz encodings that compute the same register values (the assembly chain relocates branches only and refuses the page relocation adrp needs); `spaf-text` matches the nine original islands instruction for instruction, with only the branch immediates changed by the new address, and the differential run is the proof; `spaf-gate` is the original 65 engine-gate instructions plus the 11-instruction seeding prefix (ten of marker check and seeding, plus one ldr that reloads the record base for store-census compatibility); `spaf-menu` (the toggle flow and the page machinery rewritten as one unit) does not aim at byte identity, and the differential scenarios prove equivalence field by field over registers, calls, stores, exits and branch targets. The differentials total 57 tests (lab 5, dualbox 5, text 5, gate 8, shim 4, menu_toggle 5, menu_page 7, core 18).
- Contract and freeze: `test_spaf_contract.py` 18, `test_spaf_compose.py` 19, `test_spaf_freeze.py` 9, `test_spaf_patcher.py` 38, `test_spaf_data.py` 2 and `test_spaf_toggle_unmocked.py` 2 all pass; `check_repository.py --all` reports 0 findings over 351 indexed files.
- Full chain: `tests/validate_combinations.py` passes on the real firmware with the profile `z8-c311-groups-v2-1111111`.

The verification chain ran to its end on 2026-12-05 and passed in full: the full offline battery reran green on the seven-group product at the gate, including the 04.47.n1 gate build (package SHA-256 `f628ae146613e4b415e6f056bf0084b059c6dfdefb977ddf53034c85bc10ce19`); the z8-qemu smoke of the native product passed both sessions (208/208 plus 57/57 checks, with the evidence in `docs/z8-qemu/sp-af-native-smoke.md` of the parent repository); the user completed the menu-level interactive verification over the web control port and reported a pass; and the user verified the on-camera checklist, with all eight items passing. The comparison target is the overlay product 04.47.a1, same camera and same scenes. The product is user-verified and unreleased. Still open: the scripted RAW capture and the Record/Stop movie smoke, together with the regression-reference switch and the release decision (the default reference of `validate_prebuilt_cli` and host-checks stays pinned to the six-group 04.47.p0 by the ruling). The details and the item-level verdicts are in the [validation record](validation.md).

The on-camera checklist (design document section 4.9, eight items):

1. The menu item is present, as a new page after a16 of photo A
2. The immediate refresh after a toggle
3. The coexistence of the subject-detection frame and the stock AF frame in single-point AF
4. The persistence of the toggles across a clean shutdown and a restart
5. The regression of the six feature groups, with the opengate snapshot normalisation checked on its own
6. The regression of C1, dynamic-area AF and auto-area AF
7. The default seeding state: on a fresh flash with nothing ticked, the frames follow the default set
8. The self-heal after a bank switch: after switching banks, the next AF cycle returns the default ticks

The first six rerun the six-item checklist the overlay product passed on the real camera, and the last two verify this version's new behaviour. The user ran the checklist on 2026-12-05, and all eight items passed. The camera under test was upgraded from 04.47.a1, and the first focus run after the upgrade reset the ticks to the default set once, as the upgrade path expects. Item 4 ran after that reset, with the ticks set again first, then the clean shutdown, the restart and the persistence check. The runs and the item-level verdicts are recorded in the [validation record](validation.md).

**Historical baseline, the overlay product (2026-12-04).** The overlay product 04.47.a1 (package SHA-256 `24a9326c2912d03e38c3317425964e011e2dadb059b33dc6b95c79fb52739eae`) is the real-camera-verified semantic baseline: the six-item checklist, the z8-qemu smoke (210 runtime checks) and the user's interactive verification all passed on 2026-12-04, recorded in the [validation record](validation.md). This version aims at the same behaviour, except the two ruled deviations (default seeding and self-healing after a wipe). The earlier shape, five groups plus SP plus the stacked shutter sound (2026-12-03), is also in the [validation record](validation.md). The tool never writes a card or operates a camera; see `NOTICE.md` for the experimental-firmware risks.
