# 参与贡献

从最新 main 创建短期分支，变更通过 PR 审查。使用最小、虚构的复现样例；不要提交本地配置、模型密钥、完整日志、原始会话、项目或运行时。默认不改变 DSH 或 OpenMontage 上游源码。谁开发谁在同一 PR 补测试；不为尚未实现的能力预建空用例。

## 提交前：无模型检查

Linux / WSL，Node.js 24、Python 3.12。依赖安装需要软件包源，之后测试不需要联网、账号、桌面程序、模型或私有路径。

```bash
python3 -m venv .venv
.venv/bin/python -m pip install --only-binary=:all: -r tests/requirements-ci.txt
.venv/bin/python -IB tools/check_offline.py
```

入口分别发现 `tests/*.test.mjs`、`tests/*_test.py`。基础模式忽略本机引擎环境变量，缺少 OpenMontage 时仅允许清单里的 6 项集成测试跳过。其他跳过、错误、零用例、低于基线的用例数均不通过。新增引擎依赖测试时同步审查清单和数量下限，不用普遍跳过来消除失败。GitHub Actions 在 PR、main 推送和手动触发时运行 **Film offline**，仅授予读取源码权限。

## 可信本机验收

原生预览按 [启动表](README.md#从源码启动) 分别追加 `--doctor`、`--smoke` 和 `--verify`。后两者使用临时目录，只有界面验证需要图形会话，合成附件由脚本生成。不要用真实模型验证引导程序。原生入口、依赖或安装包改动需在相应 OS 核对安装、握手和归档拒写，报告平台、测试范围及跳过原因。下方手工装配方式适用于旧运行时。

只对已审查的代码执行下列命令，不能把 fork 的工作流交给带个人数据或密钥的机器。依赖按 [BUILDING.md](BUILDING.md) 准备；使用公开配置。不要把运行时、日常会话截图或完整日志上传到 PR。

1. **完整测试**：设置 `FILM_TEST_ROOT` 指向已安装依赖并包含测试样本的 OpenMontage 源码根，在 Linux / WSL 执行 `"$FILM_TEST_ROOT/.venv/bin/python" -IB tools/check_offline.py --full`。需要 PyYAML 和 jsonschema。缺失根目录或仍有跳过均失败。
2. **桌面 Host 和引擎**：准备好本地 runtime、engine、montage 和前端，执行 `python3 -IB tools/prepare.py`，再执行 `python3 -IB tools/qa_runtime.py --runs 3`。临时 HOME 首次解包一次，复用 smoke.py 和 engine-test.py；检查 HTTP 握手、注入清单及非空流程和风格。仅用 --test 网关。结果在 `checks/runtime.json`。缺运行时视为未验收，不是成功。
3. **Windows 界面**：在已构建的源码根目录，清除 `FILM_TEST_LIBRARY`，原生运行 `.\start.cmd --verify`；旧版 WSL 入口为 `.\cache\electron\electron.exe app --film-wsl --verify-zhiying`。检查本次 `checks/ui.log` 最后一行是 `PASS VERIFY`，确认 /film 开关、参数、模式切换、模型与音色选择；没有两份合成附件时不得宣称附件已验证。测试不提交视频。不要把真实记录放进 QA 目录。
4. **修改预览**：`node --test tests/film-preview.test.mjs` 覆盖工作预览与正式归档的区分、改写同名文件、延迟封装和播放器选择。手动验收使用合成测试项目，保留 V1、V2 并写入 `hyperframes/render-v3.mp4`，确认工作预览出现且不显示终审通过；待 Film 正式归档后检查新版、旧版和下载。

## UI 变更必须同步 README 截图

修改启动页、主题、开场或 Film 界面时，在同一 PR 自动重截受影响的 README 图片，不使用手工拼图或个人工作区。Windows 在仓库根目录执行：

```powershell
.\start.cmd --setup
.\cache\clone\win32-x64\electron.exe app --verify-zhiying --update-readme
```

Linux 使用 `bash start.sh --native --setup`，再运行 `./cache/clone/linux-x64/electron app --film-native --verify-zhiying --update-readme`。需开启系统动画，清除 `FILM_TEST_LIBRARY`。命令使用临时工作区、两个默认插件和固定示例，跳过个人附件，不提交制作。原生验收通过后自动写入 `docs/screenshots/{startup,intro,clean,film}.png`。核对本次 `checks/ui.log` 出现 `PASS README screenshots` 和 `PASS VERIFY`，审阅图片、确认无个人信息，只提交受影响的图片；不要提交整个 checks 目录。

## 谁审查什么

当前只有一名有写权限的维护者，CODEOWNERS 由仓库所有者统一分派，下表是审查职责，不是假设已有 GitHub 团队。

| 范围 | 作者提供 | 审查重点 |
| --- | --- | --- |
| Film 插件与 UI | 新旧草稿、界面状态、失败用例 | 提交、审批、旧版兼容、是否意外调用模型 |
| 桌面、网关与配置 | 本地握手、迁移回归 | 权限边界、路径、密钥隔离、数据保留 |
| 打包、工作流与版本 | 附件清单、校验和、回退方法 | 最小权限、许可、版本一致性、正式发布由人确认 |

先观察多个独立 PR 和 main 上的成功运行，再由管理员决定是否把 **Film offline** 设为必需检查。先验证失败能拦住，准备应急回退权限，再启用规则。没有第二位实际可审查者之前，不要求第二人批准；不把本机 UI、耗时基线或发行任务设为合并条件。
