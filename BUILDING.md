# 从源码验证与构建

## 源码启动与排错

使用 [README 的启动命令](README.md#从源码启动) 即可，**不必再执行下方的手工装配步骤**。启动器不会创建系统快捷方式，不要求管理员身份启动 Electron，不修改 DSH 和 OpenMontage 源码。普通启动会读取本机同一用户已有的 Film 设置；`--setup` 和 `--doctor` 不启动 Host、不连接模型、不迁移配置。首次进入后请自行配置模型。先退出旧客户端，避免争用同一工作区。

| 原生模式 | Windows | macOS / 全新 Linux |
| --- | --- | --- |
| 初始化并启动 | `.\start.cmd` | `bash start.sh` |
| 只准备依赖和本地构建 | `.\start.cmd --setup` | `bash start.sh --setup` |
| 离线核对 Electron 下载包、运行时记录和关键文件哈希 | `.\start.cmd --doctor` | `bash start.sh --doctor` |
| 测试 Host、插件、技术审片与归档 | `.\start.cmd --smoke` | `bash start.sh --smoke` |
| 在图形桌面上测试隐藏窗口及合成附件 | `.\start.cmd --verify` | `bash start.sh --verify` |

Linux 的旧构建（`build/.clone.json`、`host/archives.json`）、旧资料库配置（`film-library.txt`）或旧工作区（`~/.local/share/zhiying-film/user`）任一存在时，裸命令保留 bubblewrap。此时使用原生模式需在 `start.sh` 后加 `--native`，如 `bash start.sh --native --verify`。原生在线安装器始终明确指定原生模式。没有图形会话时可先用 `--setup`。

**启动慢时先区分三个阶段：**

1. 首次安装：终端显示运行时准备进度。桌面与引擎并行获取，使用固定版本和哈希；全部成功才激活。再次启动复用缓存，`--doctor` 仍完整检查下载包和关键文件。
2. 启动反馈：应用菜单「打开运行日志」中的 `Desktop startup page ms` 是本地等待页就绪，不是工作区就绪。此页不接收账户和会话数据。
3. 工作区：`Desktop handshake ms` 和 `Desktop document loaded ms` 分别是握手和主文档就绪；`--verify` 的 `METRIC startup-editor-observed-ms` 是测试发现输入框的时间，包含轮询和测试开销。这些时间从 Electron 主进程入口累计计算，不包含下载或启动脚本。对比性能请固定机器、版本、缓存和用户目录条件，区分初次运行与热启动。

Windows 使用支持本地脚本的系统 PowerShell、本地 NTFS 短路径（如 `D:\Film`）和系统 curl、tar。Mac 需正常的系统终端、ditto、sandbox-exec。Linux x86_64 需 glibc、Landlock ABI 3 或更高、curl、tar、sha256sum、字体及 Electron 的 GTK、NSS、ALSA、GBM 等系统库。Linux 在线安装包另需 `unzip` 或系统 Python 3 来解开内层 ZIP；从 Git 克隆则无需此步骤。使用普通账户，不要关闭操作系统或浏览器的沙箱。旧 Linux 桌面仍可用下方 bubblewrap 方案。

需要联网访问 GitHub、Astral、Node.js、npm、PyPI 和 Chromium 下载站。按 [通用清单](tools/bootstrap/manifest.json) 与 [平台清单](tools/native/manifest.json) 检查下载；在程序目录内构建 `cache/native` 和 `cache/clone`，不全局安装 npm、pip 包。中断可重复运行；迁移程序目录后需移走原缓存再装配，虚拟环境包含绝对路径。安装后测试不要求密钥。冒烟测试只处理临时合成信号，不验证实际模型质量、服务额度或完整创作。

| 平台 | 原生用户数据根目录 |
| --- | --- |
| Windows | `%LOCALAPPDATA%\ZhiYingFilm\Native` |
| macOS | `~/Library/Application Support/ZhiYingFilm/Native` |
| Linux | `~/.local/share/ZhiYingFilm/Native` |

同一用户的原生版本共用上表目录，**不能并行运行**。其中 `Desktop` 放外观与启动日志，`home/.dsh` 放会话和配置，`studio/projects` 放项目，`studio/film-library` 放归档。正常更新仅重新装配代码，不拿配置模板覆盖设置。不要把用户目录复制到仓库。旧版资料和工作区不会自动迁入；测试会话单独使用临时目录。

校内路由由 Host 读取当前系统的 `CHATECNU_API_KEY`，或当前用户主目录的 `.config/zhiying-film/ecnu.env` 中的 `OPENAI_API_KEY`，无需把密钥写进启动脚本。回环网关使用 18783 端口和每次启动的临时令牌，端口占用请先退出其他实例。原生写限制分别用 Windows 低完整性进程、macOS sandbox-exec 和 Linux Landlock 实现。仅对制片进程验证归档拒写，**不提供虚拟机级读隔离或网络隔离**。仅运行可信插件，不要导入不可信脚本；需要原隔离策略时使用回退入口。

### 原生渲染与验收边界

DSH 继续使用受限写入权限。Chrome 的沙箱需要独立初始化：原生模式的 HyperFrames 校验、快照、渲染由普通用户权限的 Host 在每次新建的临时目录运行。接口只接受受限的静态文件、操作类型和抽帧时间，不接收系统命令、环境变量或宿主机路径。使用固定的 CLI 和浏览器，强制开启 Chrome 沙箱，不传入模型凭证。仅处理可信来源的编排；这不是针对恶意 HTML 的虚拟机。

将素材放在项目的 `hyperframes/` 下。脚本内联到 HTML，独立 JS 文件只支持与自带版本逐字节匹配的 `gsap.min.js`。目录不支持软链接、Node 模块、可执行文件或任意配置脚本；一次最多 2048 个输入文件、合计 2 GiB。原始工作目录与归档路径不会交给渲染命令。

原生 `--smoke` 在 Windows、Mac 以及有图形会话的 Linux 上还会截取空白测试页并输出 1 秒空白 MP4，检查浏览器与编码器能否协同工作。Linux 无桌面时明确报告跳过浏览器；在支持 Chromium 沙箱的主机可用 `FILM_BROWSER_PROBE=1 bash start.sh --native --smoke` 强制检查。这与生成真实影片、测试模型权限是不同的验收项。

## 原生在线安装包

在干净 Git 提交上使用 Python 3.11+：`python -IB tools/native/build.py windows macos linux`。Windows EXE 需在 Windows x64 上用 .NET Framework 编译器生成；其他系统可单独指定 `macos linux`。输出 `dist/native/` 下以提交号命名的安装器及同名 `.sha256`。这些是未签名的本地预览包，不是 Release。Mac 和 Linux 解压后执行安装脚本；加 `--setup` 可只安装不打开。Windows 的 `--test` 只在安装器旁解包到新目录，不创建快捷方式。解包和安装不覆盖同名目标。

Windows 交互安装可选择程序父目录，成功后添加桌面快捷方式；Mac 安装到 `~/Applications`，Linux 安装到 `~/.local/share/zhiying-film/native-提交号` 并写入当前用户的应用菜单。首次仍需联网。卸载时先退出，移走对应程序目录及其快捷方式即可保留个人数据。回退不会迁移配置或成片。

**Mac / Linux 安装中断：** 如果解包或入口校验失败，请换用完整的安装包重试，安装器不会提前占用版本目录。如果已经进入依赖安装或诊断，请恢复网络后运行提示中的 `…/start --setup`（Mac 为 `…/Contents/MacOS/DSH --setup`），也可直接打开该版本的启动入口。它会在原目录完成安装、诊断和 Linux 菜单创建。不要搬动已有运行时；重新运行下载包里的安装脚本不会覆盖或代为执行已存在的目录。

## 保留的旧启动方式

Windows 用 `.\start.cmd --wsl`，Mac 用 `bash start.sh --docker`，Linux 用 `bash start.sh --bubblewrap`。可分别再加 `--setup` 或 `--doctor`。以下说明只适用于旧运行时。

- **Windows**：在本地盘克隆，不放在 UNC 路径。若缺 WSL，按系统要求在管理员终端执行 `wsl --install -d Ubuntu`，必要时重启，打开 Ubuntu 完成用户初始化。在 `wsl -l -v` 确认 Ubuntu 使用版本 2，主目录应为 `/home/<用户名>`。启动在 Windows 终端执行，不需要 PowerShell 7、WSLg 或 Windows Python。
- **Linux / WSL 后端**：推荐 Ubuntu 24.04+、Debian 12+ x86_64，普通用户，系统 `/usr/bin/python3` 3.11+、PyYAML、curl、CA 证书、GNU tar、gzip、dpkg、fontconfig、bubblewrap。脚本只在交互终端得到同意后才调用 sudo 安装缺失包；非交互环境会打印所需命令。若旧系统 Python 版本不足，请换用受支持的发行版。Linux 还需要图形会话及 GTK、NSS、ALSA、GBM 等库。若命名空间或 Electron 沙箱受限，请让系统管理员配置相应权限，不要禁用沙箱。
- **macOS**：Docker Desktop 需可用，Apple Silicon 需启用 amd64 模拟；不要在路径中使用逗号。原生 Electron 使用与本地预览包相同的 `python:3.11` 容器后端。源码版默认创建 `~/DSH Film/Projects`，不会接管没有标记的已有目录。位置记录在未跟踪的 `film-library.txt`；保留资料库、标记及 Docker 的数据和成片卷。系统包、Docker 镜像标签由本机环境管理，不属于下述哈希锁。
- **下载与恢复**：需要能访问 GitHub 及其下载域、npm、PyPI、Astral、Remotion、Ubuntu 软件源。[清单](tools/bootstrap/manifest.json) 固定上游归档与 SHA-256，Python 依赖锁定 x64 wheel，JS 使用锁文件和 `npm ci --ignore-scripts`。中断后重新执行原命令；下载器会尝试续传并复核，校验错误时不解包。不要关闭 TLS 或跳过哈希。详见 [第三方说明](THIRD_PARTY_NOTICES.md)。
- **缓存与开发**：Electron 在 `cache/clone`，后端安装缓存位于 Linux 的 `~/.cache/zhiying-bootstrap` 或 Mac 的 `film-bootstrap-cache` Docker 卷。初次装配的四个归档、前端和版本标记在 `build/`，哈希表为 `host/archives.json`。平时重启检查版本标记和插件输入；`--doctor` 才全量复核归档。修改现有的 Film 源文件或主题后重启即可；新增插件文件须加入 `tools/prepare.py` 白名单。已有用户配置不会被新模板覆盖。
- **重新装配或撤销**：不覆盖手工构建。若检测到旧构建、清单不一致或依赖版本变更，退出客户端，将 `build/` 和 `host/archives.json` 一起移到仓库外备份，必要时也移走 `cache/clone`，再运行 `--setup`。还原时移走新构建并将原文件放回。不要删除用户目录、模型配置、项目库、归档或 Docker 数据卷。源码版不是独立于已安装客户端的测试账户。

离线回归：在 Linux / WSL 仓库根目录执行 `python3 -IB tests/bootstrap_test.py`。这不会下载依赖或启动桌面。装配成功后可按下文运行 Host 握手与引擎预检，不需要真实模型。

## 手工装配（已有完整离线依赖时）

桌面端用各平台的 Electron；DSH Host 与 OpenMontage 使用 Linux x64 运行时。Windows 通过 WSL 2 Ubuntu、Linux 本机通过 bubblewrap、macOS 通过 Docker Desktop 运行后端。下面以 Windows + WSL 为例装配三个包。请将本仓库克隆到 Windows 本地 NTFS 盘，并从 WSL 的 `/mnt/<盘符>/...` 访问同一目录。以下命令分别在标明的终端、仓库根目录执行。

```powershell
git clone https://github.com/rangeegnar/zhiying-film.git
cd zhiying-film
node --test tests/*.test.mjs
```

## 1. 完整桌面需要的外部输入

- Windows x64、PowerShell 7、Node.js 24、npm、.NET Framework 4.x 的 C# 编译器。WSL 发行版名需为 `Ubuntu`，用户主目录为 `/home/<用户名>`，启用本机端口转发。
- Ubuntu x86_64：Python 3.11+、bash、git、GNU tar、gzip、bubblewrap（需可用的用户和网络命名空间）、字体和 Chromium 系统库。组装、缓存、解压、安装测试需要额外磁盘空间，建议至少预留 15 GB。
- 完整构建是**离线装配流程**。需要自己准备下述两个依赖目录；仅克隆上游源码还缺 Python 虚拟环境、浏览器和渲染工具。不要使用未经检查的第三方快照。脚本中的 SHA-256 用于检查本地输入在装配后是否变化，不证明来源可信。

### DSH_RUNNER

指向专用 npm 前缀，其中应有 `node_modules/.bin/dsh`、`node_modules/@deepseek-ai/dsh-web-frontend/dist/index.html` 和配套插件。验证基线为 0.4.0-rc.1，可从单独的空目录准备：

```bash
export DSH_RUNNER="$HOME/film-deps/harness"
mkdir -p "$DSH_RUNNER"
npm install --prefix "$DSH_RUNNER" --save-exact @deepseek-ai/dsh@0.4.0-rc.1 @deepseek-ai/dsh-web-frontend@0.4.0-rc.1
```

### MONTAGE

指向可信的 [OpenMontage](https://github.com/OpenMontageInc/OpenMontage) 工作副本；Git 对象库中需包含 `cdf36a075870201b164c1d865c00dbf7243c9ac0`。主程序只打包这个提交的 Git 归档，不打包其他工作区文件。另需准备这些本地依赖（可在专用副本中完成）：

```text
$MONTAGE/
  .venv/                            # Python 3.11.18，安装引擎 requirements.txt 等依赖
  remotion-composer/node_modules/   # npm ci，包含 Remotion 安装的 Chrome Headless Shell
  .local-setup/
    node/bin/node                   # Linux x64 Node 24.22.3
    npm/                            # 含 bin/npm-cli.js 和 bin/npx-cli.js
    bin/                            # ffmpeg、ffprobe、chrome、hyperframes、node、npm、npx
    cache/npm/_npx/                 # 预装 HyperFrames CLI（验证版 0.10.81）
    lib/usr/                        # 字体、NSS、NSPR、ALSA 等所需动态库

$HOME/.local/share/
  uv/python/cpython-3.11.18-linux-x86_64-gnu/
  mon5-tools/unzip-6.0-29ubuntu1/usr/bin/unzip
```

若设置了 `XDG_DATA_HOME`，最后两项从该目录读取。建议用 uv 管理对应的 Python，`.venv/bin/python` 可为指向它的符号链接。工具链接应为归档内可解析的相对链接，例如 `bin/node -> ../node/bin/node`；不要写死宿主机路径。桌面会在独立工作区挂载 [env.sh](host/env.sh) 与 [fonts.conf](host/fonts.conf)。不会读取上游工作区的 `.env` 或 DSH 个人目录。

## 2. 装配与测试（WSL Ubuntu）

本机网关使用系统 Python 的 PyYAML 按请求读取生效的模型设置。请确认 `python3 -I -c "import yaml"` 可用（Ubuntu 包名 `python3-yaml`）。

基础 CI、完整引擎测试和本地桌面验收见 [CONTRIBUTING.md](CONTRIBUTING.md)。普通 PR 不需要运行时归档或模型密钥。

### 可选：迁移推理等级

在仓库根目录运行以下命令。输入是旧配置的副本，第二个参数是新版本的干净模板，输出必须是尚不存在的本地文件。不会自动替换正在使用的设置。

```bash
python3 -IB host/model_profile.py /path/to/old.yml profiles/web/cordis.patch.yml /path/to/new.yml
python3 -IB tests/model_profile_test.py -v
```

只迁移同一提供商、同一模型 ID 的 `reasoningEfforts`，以及匹配提供商的 `compat.maxTokensField`。不导入旧提供商的地址、账号、密钥或额外模型。模板中其余配置保持模板值，**不要直接用生成文件覆盖个人配置**。迁移会保留字符串 `off`，将推理等级内旧版误写的 `false: null` 恢复为 `'off': null`；如与现有 `off` 冲突则拒绝输出。将本机配置及迁移结果放在仓库之外。

```bash
export MONTAGE="$HOME/film-deps/OpenMontage"  # 改为已备好依赖的路径
export DSH_RUNNER="$HOME/film-deps/harness"
bash tools/runtime.sh
python3 -I -B tests/gateway_test.py
python3 -I -B tests/library_test.py
python3 -I -B host/start.py --test --prepare
python3 -I -B tools/smoke.py
python3 -I -B tools/engine-test.py
```

- `runtime.sh` 生成本地 `build/frontend` 和 runtime、engine、montage 归档，并调用 `tools/prepare.py` 按白名单归档插件与示例配置，生成 `host/archives.json`。已有运行时不会被直接覆写。只改插件时重新运行 `python3 -I -B tools/prepare.py` 并重启即可。
- 先做 smoke，再做 engine-test。预期桌面握手返回 HTTP 200，随后列出 OpenMontage 流程和渲染工具版本。这不是实际出片测试。
- 所有运行时文件仅限本地。不要提交构建目录、打包文件、个人设置或测试截图。

## 3. 验证与启动（Windows PowerShell 7）

```powershell
pwsh -NoProfile -File tools/electron.ps1
.\cache\electron\electron.exe app --film-wsl --verify-zhiying
```

脚本校验并解压 Electron 45.8.3。测试实例使用 `qa-library017`，不请求真实模型，结果见 `checks/ui.log`，最后一行应为 `PASS VERIFY`。若要测试附件，可在 `tools/fixtures/` 放入一张测试 PNG 和一个测试 DOCX。没有该目录时跳过附件检查。

启动正常窗口：

```powershell
.\cache\electron\electron.exe app --film-wsl
```

首次启动会初始化独立配置。后续修改 `profiles/web` 不会自动覆盖已有设置。源码版 Windows 数据目录为 `%APPDATA%\ZhiYingFilm`，WSL 用户目录为 `~/.local/share/zhiying-film/user`。未配置资料目录的开发环境使用其中的 `projects`；安装版从安装器写入的 `resources/film-library.txt` 读取项目位置。按 Ctrl+Alt+O 打开实际项目资料目录，Ctrl+Shift+O 打开独立的只读成片归档目录。会话的工作区路径和引擎内的挂载路径不是一回事。

## 4. 真实模型调用（可选）

在 WSL 自己的账户下创建仅本人可读的 `~/.config/zhiying-film/ecnu.env`，文件内用一行 `OPENAI_API_KEY=你的密钥`。也可向外层 Host 进程提供 `CHATECNU_API_KEY` 环境变量。不要把真实密钥放入仓库、配置模板或聊天。未设置时，界面可测试，真实调用会失败。

## 5. 本地打包与还原

```powershell
npm ci --prefix tools/vendor --ignore-scripts
pwsh -NoProfile -File tools/build.ps1 -Label local016
$setup = (Resolve-Path .\dist\DSH-0.1.7-win-x64-Setup.exe).Path
(Start-Process -FilePath $setup -ArgumentList '--test' -WindowStyle Hidden -Wait -PassThru).ExitCode
```

返回 0 表示安装器已在 `dist/install-check` 的独立目录完成校验，不会替换桌面快捷方式。构建脚本从本地前端清单读取图标，不下载或提交图标素材。正式安装需手动运行自建的未签名安装包。默认安装到 `%LOCALAPPDATA%\Programs\DSH Film\0.1.7`，资料默认在“文档/DSH/Projects”。两项都能调整，须选独立的本地目录。快捷方式为「DSH」。

还原时先退出程序，备份项目与配置，移走上述版本目录以及指向它的桌面和开始菜单快捷方式即可。不要删除原 DSH 安装、其他知映版本或 WSL 用户数据。分发前请阅读 [第三方说明](THIRD_PARTY_NOTICES.md)。

## 6. Linux 和 macOS 本地预览包

完成第 2 节后，把官方 Electron 45.8.3 的 `electron-v45.8.3-{linux-x64,darwin-arm64,darwin-x64}.zip` 放入 `cache/`，保留原始压缩包。在 WSL 执行：

```bash
python3 -IB tools/build-unix.py linux mac
bash -n tools/Install.command
bash -n tools/launch-mac.sh
```

脚本核对 Electron、运行时归档的 SHA-256，输出到 `dist/`，拒绝覆盖已有同名包。可只传入其中一个平台参数。

- Linux x64：使用支持用户及网络命名空间的桌面环境，需 Python 3.11+、PyYAML、bubblewrap 和 Electron 的 GTK 等依赖。用普通用户执行 `sh dist/DSH-0.1.7-linux-x64.run`。有 Zenity 则弹窗选目录，否则在终端输入。也可以传 `--prefix "$HOME/Apps" --projects "$HOME/Documents/DSH/Projects" --no-shortcut`，启动安装子目录下的 `DSH`。
- macOS：解压后运行 `DSH-Install/Install.command`，选择软件的上级目录和独立项目库。先启动 Docker Desktop 并允许挂载所选路径。首次可能联网拉取 linux/amd64 的 `python:3.11`；Apple Silicon 需要 amd64 模拟。启动所安装的 `DSH Film.app`。运行时与会话位于 Docker 卷 `dsh-film-storage`，成片另存于 `dsh-film-storage-archive`。请从侧栏下载成片，备份时保留两个卷，升级不需要删除它们。此预览包未签名、未公证；在 Mac 真机测试前不要视为已验证的发行版。

切换库时，请先结束任务。Windows 和 Linux 在首次打开新位置时复制同一用户配置下缺少的 `film-<12 位十六进制>` 项目，不覆盖同名目录；不要手动移除资料库标记。还原时可重新打开原版本，旧项目原件保留，新版新增资料需要单独备份。

## 独立外观插件

标准启动和 `python3 -IB tools/prepare.py` 会从仓库内的源文件分别构建华东师大主题与花狮开场，无需旧版资源目录或 `--legacy-campus`。运行以下命令可不依赖桌面环境生成标准插件包：

```sh
python3 -IB tools/campus.py theme  # dist/addons/dsh-ecnu-design-1.1.2.tgz
python3 -IB tools/campus.py intro  # dist/addons/dsh-ecnu-intro-1.0.0.tgz
```

两个插件默认预装并启用，不要重复安装。按 Ctrl+Alt+P（Mac：⌘⌥P）管理外观，选择单个插件、恢复 DSH 原生外观或启用全部。设置写入 Electron 用户目录的 `appearance.json`，不写 DSH 配置；待当前任务完成后退出并重启。手动在旧 DSH 配置重复注册过这两个插件时，请先移除自行添加的重复注册。仅本次禁用可在源码版 Electron 的 `app` 参数后添加 `--without-theme` 和/或 `--without-intro`。

用 `python3 -IB tests/campus_test.py` 和 `node --test tests/appearance.test.mjs` 检查两个包及开关。素材校验值在 `tools/campus.py`，变更时应审查来源、许可和哈希。分发边界见 [第三方说明](THIRD_PARTY_NOTICES.md)。

新安装使用独立的 zhiying-film 数据目录，旧目录保持不变。模型服务凭证请按上方「真实模型调用」单独配置，不要提交到 Git。
