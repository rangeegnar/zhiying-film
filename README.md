# 知映 · ZhiYing Film

**在 DeepSeek Harness 的原生对话框里输入 `/film`，从文档或一句话开始制作视频。**

桌面预览版 **0.1.7** · Film **1.3** · Windows x64 / Linux x64 / macOS（Intel、Apple Silicon）· [MIT](LICENSE)

知映把 DeepSeek Harness 的原版前端和 OpenMontage 工作流接到同一个桌面窗口。面向华东师范大学用户，属于社区项目，不是学校或上游的官方客户端。不修改两个上游项目的源码。

![在 DSH 输入 /film，右侧打开视频制作参数](docs/screenshots/film.png)

默认启用两个独立外观插件。按 **Ctrl+Alt+P**（macOS：**⌘⌥P**）分别切换，重启生效。选择「恢复 DSH 原生外观」即可同时停用，Film 仍可用。

## 从源码启动

先退出已在运行的客户端。在本机磁盘上克隆，然后按系统运行**一条**启动命令：

```sh
git clone https://github.com/rangeegnar/zhiying-film.git
cd zhiying-film
```

| 系统 | 启动命令 | 首次准备 |
| --- | --- | --- |
| Windows x64 | `.\start.cmd`（或双击） | 本地 NTFS 盘、系统 PowerShell、curl 和 tar；不用 WSL |
| macOS Intel / Apple Silicon | `bash start.sh` | 使用对应架构的系统终端和 sandbox-exec；不用 Docker |
| Linux x64 | `bash start.sh --native` | 图形桌面、GTK 等系统库、Landlock ABI 3+；不用 Docker |

第一次联网下载并校验依赖，在本机装配后打开 **DeepSeek Harness**。建议预留 15 GB；不必预装 Node、Python 或 OpenMontage。再次启动仍用上面的命令。进入会话输入 `/film` 即可看到插件；真实制作需要自行配置服务。

只安装不打开窗口：加 `--setup`。离线检查：加 `--doctor`。改完 Film 插件或公开主题，退出并重新运行即可重新装配，无需重下引擎。见 [前置条件、缓存和排错](BUILDING.md#源码启动与排错)。

> **原生预览版与旧版 0.1.7 安装包不同。** Windows 由本仓库的 `start.cmd` 或原生在线安装器创建的快捷方式启动，旧版快捷方式不会自动升级。在「打开运行日志」里看最后一条 `Start`，`native` 表示原生，`wsl` 表示回退。原生模式使用独立数据目录，不导入 WSL 或 Docker 版会话、模型和项目。退出后可用 `.\start.cmd --wsl`（Ubuntu）、`bash start.sh --docker`（Mac）或 `bash start.sh`（Linux 原有 bubblewrap 模式）回到旧环境。不会静默切换。

[贡献与本地验收](CONTRIBUTING.md) · [测试和性能基线](docs/engineering.md) · [发行流程](docs/releasing.md) · [更新日志](CHANGELOG.md)

## 华师大主题与花狮开场

| [花狮开场动画 1.0.0](themes/intro) | [华东师大主题 1.1.2](themes/ecnu) |
| --- | --- |
| ![火箭花狮与 ECNU 开场动画](docs/screenshots/intro.png) | ![丽娃河插画、华师红与校训](docs/screenshots/clean.png) |
| 每次加载播放一次，系统设置「减少动态效果」时跳过。 | 在「设置 → 通用设置 → 知映外观」调整校徽校名、校训、插画、字体和动效。 |

两个插件均随源码提供，可[单独打包](BUILDING.md#独立外观插件)。不需要旧版安装目录。开关只保存在本机，不改变会话、模型、项目或视频的视觉主题。更新前已运行的客户端需完整退出并重新启动。

## 安装与资料

**原生在线安装包**：[从干净提交构建](BUILDING.md#原生在线安装包)。Windows 运行 `Film-native-…-windows.exe`；Mac 解压运行 `Install.command`；Linux 解压执行 `bash install.sh`。首次需要联网，不随包分发第三方引擎。原生模式的会话、项目和成片保存在用户目录，与程序分开；当前不读取旧版资料库路径。

**仅旧版打包方案**：

先结束制作并退出旧版。Windows 运行 Setup.exe（需要 WSL 2 Ubuntu），Linux x64 运行 `sh DSH-0.1.7-linux-x64.run`，macOS 解压后运行 `DSH-Install/Install.command`（需要 Docker Desktop 支持 linux/amd64）。这些是本地构建方式，不是上游官方安装包。

分别选择**软件目录**和**项目资料目录**。后者须为空目录或已有的 DSH 资料库，保存项目附件副本、脚本、分镜、素材和工作文件。受保护的成片另存于独立版本库，不会随项目目录迁移。不要直接选整个“文档”目录。运行环境、缓存、账户和会话不在项目库内。

Windows / Linux 同一安装配置首次切换资料库时，复制旧库中缺少的 Film 项目并校验文件；原件不动，已有同名项目不会被覆盖或合并。不要删掉原库直到确认所需资料齐全。换电脑或跨系统不自动同步。

## 怎么用

1. 在任一可用的 DSH 工作区打开会话，输入 `/film`。不用先切换到 `mon5`。右侧会立即打开「视频制作」，不需要先发送。
2. 写下要求，可以添加图片、PDF 或 Office 附件。例如：
   > /film 根据附件做一段 60 秒的横屏讲解，面向第一次接触这个概念的同学。
3. 在右侧选择文本模型、时长、画面宽高比和风格。默认自动选择主题与配色、开启推理、**无配音**。制作模式默认为**全自动制作**，提交只授权本项目按流程推进；选择**人工确认**可在关键节点审阅并决定是否继续。启用配音时先选语音模型，再选音色。
4. 在侧栏点击「提交制作」。参数收起，侧栏显示制作过程及成片。按 `Ctrl+Alt+O`（Mac 为 `Cmd+Option+O`）打开项目资料目录。Windows 和 Linux 可按 `Ctrl+Shift+O` 打开独立成片库；macOS 在侧栏下载归档版本。

输入 `/film` 时，当前编辑框的原生发送和模型选择会被暂时禁用。提交前删除该命令，面板关闭，原生控件恢复。删除命令不是取消已提交任务的操作。

**修改后看哪一版？** 制作中，看板跟随最新输出。终审通过后，默认播放终审选定的归档版本，即使它不是编号最高的一版。找不到该版本时不会自动换成别的归档。正在播放或手动选中的旧版不会被强制切走。

若项目中有比片库更新的完整导出（例如 `hyperframes/render-v3.mp4`、项目根的 `cut-v3-refined.mp4` 或 `renders/` 下的导出），看板优先显示「工作预览」。它可以播放和下载，但不是正式版本，也不继承审片结果。正式归档仍由 Film 工具完成。

## 项目结构

| 目录 | 职责 |
| --- | --- |
| [app](app) | Electron 主进程、桌面菜单、协议与预加载 |
| [host](host) | 启动隔离运行环境、挂载项目库、DesktopBoot 握手、模型网关 |
| [plugins/film](plugins/film) | Film 1.3.0：统一的 `/film` 入口、制作面板和执行引擎 |
| [plugins/dsh-openmontage](plugins/dsh-openmontage) | 调用外部 OpenMontage 工具的适配层 |
| [plugins/dsh-film-guard](plugins/dsh-film-guard) | 仅在制作模式接管发送和模型控件 |
| [profiles/web](profiles/web) | 首次启动使用的配置示例，不是用户配置的备份 |

### Film 插件

只需在对话框输入 `/film`。下列三个模块随客户端一起安装和更新，不需要分别安装或选择版本。

| 模块 | 职责 |
| --- | --- |
| [dsh-film-command](plugins/film/dsh-film-command) | 注册命令，读取模型和音色设置，校验并提交参数 |
| [dsh-film-studio](plugins/film/dsh-film-studio) | 显示制作面板、进度和成片预览，提供模型设置入口 |
| [dsh-film-engine](plugins/film/dsh-film-engine) | 调用 OpenMontage 工具，处理阶段确认、配音与时长校验 |

**已有安装**：首次启动新版前，按[默认配置](profiles/web/cordis.patch.yml)核对个人 `profiles/web/cordis.patch.yml` 中三个 Film 模块的 `name`，把带版本号的目录统一改为 `local-plugins/film/`。保留原有模型设置，不要用示例覆盖整个文件。全新安装无需操作。

后续将三个模块一起更新，目录名不再带版本号。历史版本见 [Git 标签](https://github.com/rangeegnar/zhiying-film/tags)。

## 模型与数据

- 「推理等级」只列出 DSH 为所选提供商和模型提供的档位。默认「自动开启」先沿用同一模型当前已开启的档位，其次取模型的非关闭默认档，最后取第一个开启档。未提供可用等级时不强制推理。提交前会重新校验，手动选的档位被删除后需要重选。
- 已有配置不会被示例文件覆盖。可在 DSH 的「设置 → 模型」中展开模型选项，按[华东师大接入教程](https://developer.ecnu.edu.cn/vitepress/llm/agent/deepseek-harness.html)配置提供商的 `compat.thinkingFormat` 和各模型的 `reasoningEfforts`，保存后在制作面板刷新。菜单使用等级 ID，实际请求值由 DSH 适配器映射。
- 每次打开下拉框会重新读取当前实例的 DSH 设置和可用模型目录，也可点「模型配置」旁的刷新按钮。按提供商和模型 ID 区分同名项；不会扫描其他安装的账号或导入服务商的全部型号。
- 语音下拉框合并原生设置中可识别的 TTS 型号和「设置 → 模型」里单独登记的语音模型。音色取自同一提供商、同一型号的设置；没有音色列表时可填服务商的音色 ID。名称无法识别的型号可在语音设置中显式登记。不会自动切换到本地配音。
- 模型出现在列表里不等于具有调用权限。默认隔离环境仅接通 ChatECNU 网关，文本和语音请求按当前配置校验；新增其他厂商仍需相应的网络和账户接入。
- 未配置凭证即可做离线界面测试。真实生成会把必要的提示词、附件内容或配音文本发送至模型服务，可能消耗额度。请先确认材料允许外发。
- 公开版使用独立的数据目录，不会导入原 DSH 会话或其他客户端的凭证。退出应用会中断正在运行的任务。
- 从旧配置迁移推理等级时，使用[本地迁移工具](BUILDING.md#可选迁移推理等级)生成新文件。升级不会自动改写已有配置。

## 快速测试

只需 Node.js 24，在仓库根目录执行，不下载模型、不调用云端：

```bash
node --test tests/*.test.mjs
```

更多步骤：[准备运行时、配置账号、桌面验证与打包](BUILDING.md)。

## 许可

本项目原创代码采用 [MIT](LICENSE)。DeepSeek Harness、OpenMontage、Electron 等独立组件保留各自许可，详见 [第三方说明](THIRD_PARTY_NOTICES.md)。

## 单导演制片与耗时定位

入口仍为 `/film`。不增加第二个 Agent。Film 的阶段确认独立于 DSH 的工具权限；两种模式都保留检查点、技术检查和成片审查。新配置中 `film-command-v13.config.preferredText` 为 `chatecnu/ecnu-plus`，仅作为 Film 的首选路由。旧配置不自动覆盖；在制作面板选择已启用的文本模型即可。删除该配置或选择「跟随会话」可沿用会话模型。面板和提交时都检查设置；没有可用配置时不静默换厂商。推理等级仍来自模型目录，配音须主动选择。

- 准备：缓存本地能力清单 10 分钟，元数据变化或 `openmontage_prepare(refresh=true)` 重新预检。缓存不是远端权限证明。每阶段用 `openmontage_stage` 获取当前流程的完整技能与字段约束。
- 制片：`openmontage_save` 按原生 schema 校验。错误稿只存项目内 `.film-drafts`，不覆盖正式产物。`openmontage_patch` 传上次 revision 和 changes；如 `[{"issue":1,"value":"measured"}]` 仅修正该次报告中同值同约束的错误，或用具体 JSON Pointer 逐处处理。遇到 conflict 先核对版本。只有真实审查通过后才用 `openmontage_checkpoint` 补充检查点。模型不得代签；确认由 Film 根据提交时的模式处理，不传 manual。
- 编排：`openmontage_assemble` 原样拼接自主设计的块。复用重复结构时，source 的 `{{0}}`、`{{1}}` 由 rows 各行字符串**原样**填充，不做 HTML 转义，不直接插入外部文本。修改只传变动块与 revision。draft=true 暂存，最后关闭 draft；不接管已有手写文件。配音工具返回的 timing 为无间隔实测基准，不自动裁剪。
- 自由画面只复用配音：启用配音时，可在合成容器内放一个空块 `{"id":"voice","source":""}`，本批 `openmontage_assemble` 传 `voiceBlock:"voice"`。按已确认的脚本时窗引用本轮已核验的音频，不重录、不添加画面或字幕。无需初稿；不要和 `fromRough`、已有配音叠用，后续沿用该块。也可自行接入本地音轨；素材放在项目 `hyperframes/` 内，使用相对路径，不引用 `../assets/`。
- 审片：`openmontage_preview` 和 `openmontage_render` 都先核对配音要求与可静态识别的素材。预览还会做 lint、validate 与 1–24 个时间点的抽帧；入口或已核对素材变化后需重新预览。静态检查不推断脚本动态生成的资源，不能代替成片的完整解码、听审或终审。`openmontage_review` 可额外传入 focus 秒数数组，批量核对成片的 1–12 个细节。
- Film 动画解说项目已确认的内容变动后可以暂存，但旧检查点不再为新内容放行。误改可用当前 revision 恢复原批准字段；保留修订需要重新审查和确认。若当前流程不支持重开该阶段，请保留原项目与成片，停止交付，不删除或代签检查点。

在 WSL 下用 Node 24 执行 `node tools/film-trace.mjs "$SESSION_FILE" --follow`，输入单个本地 JSONL 或 .jsonl.zstd 会话。只输出计时、调用计数、慢轮次和错误统计，不输出正文、路径或参数。模型耗时从 step/start 到 assistant/message，包含排队、网络与推理；没有新事件不等于死锁。去掉 --follow 可看一次快照。原始会话仅应在本机读取。

离线检查：`node --test tests/*.test.mjs`、`python3 -IB tests/gateway_test.py`、`python3 -IB tests/film_tools_test.py`。安装原生依赖后用 `FILM_TEST_ROOT="$OM" "$OM/.venv/bin/python" -IB tests/film_tools_test.py -v` 覆盖真实 schema 和检查点，OM 指 OpenMontage 根目录。

### 渐进版本：初稿、精修与审片

从提交开始计时，目标是 8 分钟内可预览初稿，20 分钟内完成精修、审片及交付。这是优化目标，并非服务时限。超时后继续制作，质量优先。不能为达标跳过审批、删减内容或把初稿标成最终成片。网络、素材复杂度、时长、配音、模型速度和人工等待都会影响总耗时。

1. 新项目 prepare 一次返回引擎指南、原生预检、流程清单和当前阶段约束。主产物保存时可附真实 review，校验成功后同步记录检查点；全自动按本次授权推进，人工模式在确认卡等待；未通过检查不放行。附带 PDF 时默认只提取正文。需要原图时，提交前在右侧「制作参数 → 论文找图」打开开关，本次制作将生成[候选图索引和预览拼图](docs/film-paper-visuals.md)。导演可选用原图、标注、重绘或不用；找不到图不阻断正文。
2. 在原生脚本、分镜等前置阶段审批通过后，用 openmontage_draft 提交按镜头设计的配色、运动路径和标注。可用 `shots[].figure` 指定核对过的图 ID，与原创图层混排。数字人声只复用已选云端模型已生成的匹配段落，缺失、超长或文本变化会阻止配音初稿。默认无配音。草图不是最终审片。
3. HyperFrames 首次编排可传 `fromRough`（如 rough-v1.mp4）沿用时间轴、字幕和配音。每镜可保留画面、用 `detailN` 增强或用 `rebuildN` 重构，允许全片重做。全局样式和动画用 `look` 和 `motion`；后续只传 `revision` 和局部改动。不想继承初稿时仍可自由编排，不覆盖手写工程。
4. 桌面 Host 与插件需一同更新。Host 独立保存归档版本，仅开放追加接口。原生模式启动时实测项目可写、归档不可写，旧版采用只读挂载或 Docker 独立卷。同内容重复提交去重。保护对象为已归档 MP4，不含项目里的可写素材、源文件和外部工具的临时文件。外部渲染后应立即用 openmontage_review 归档。不同版本可切换、下载，新版不会打断当前预览。
