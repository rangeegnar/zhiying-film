# 从源码验证与构建

桌面端运行在 Windows，DSH Host 和 OpenMontage 工具运行在 WSL 2 内。请将本仓库克隆到 Windows 本地 NTFS 盘，并从 WSL 的 `/mnt/<盘符>/...` 访问同一目录。以下命令分别在标明的终端、仓库根目录执行。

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

```bash
export MONTAGE="$HOME/film-deps/OpenMontage"  # 改为已备好依赖的路径
export DSH_RUNNER="$HOME/film-deps/harness"
bash tools/runtime.sh
python3 -I -B tests/gateway_test.py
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
.\cache\electron\electron.exe app --verify-zhiying
```

脚本校验并解压 Electron 45.8.3。测试实例使用 `qa-native`，不请求真实模型，结果见 `checks/ui.log`，最后一行应为 `PASS VERIFY`。若要测试附件，可在 `tools/fixtures/` 放入一张测试 PNG 和一个测试 DOCX。没有该目录时跳过附件检查。

启动正常窗口：

```powershell
.\cache\electron\electron.exe app
```

首次启动会初始化独立配置。后续修改 `profiles/web` 不会自动覆盖已有设置。Windows 数据目录为 `%APPDATA%\ZhiYingFilm`，WSL 用户目录为 `~/.local/share/zhiying-film/user`，成片和项目在它的 `projects` 下。

## 4. 真实模型调用（可选）

在 WSL 自己的账户下创建仅本人可读的 `~/.config/zhiying-film/ecnu.env`，文件内用一行 `OPENAI_API_KEY=你的密钥`。也可向外层 Host 进程提供 `CHATECNU_API_KEY` 环境变量。不要把真实密钥放入仓库、配置模板或聊天。未设置时，界面可测试，真实调用会失败。

## 5. 本地打包与还原

```powershell
npm ci --prefix tools/vendor --ignore-scripts
pwsh -NoProfile -File tools/build.ps1 -Label local015
$setup = (Resolve-Path .\dist\DSH-0.1.5-win-x64-Setup.exe).Path
(Start-Process -FilePath $setup -ArgumentList '--test' -WindowStyle Hidden -Wait -PassThru).ExitCode
```

返回 0 表示安装器已在 `dist/install-check` 的独立目录完成校验，不会替换桌面快捷方式。构建脚本从本地前端清单读取图标，不下载或提交图标素材。正式安装需手动运行自建的未签名安装包。安装目录为 `%LOCALAPPDATA%\Programs\ZhiYingFilm\0.1.5`，快捷方式为「DSH」。安装器不会覆盖指向其他程序的同名快捷方式。

还原时先退出程序，备份项目与配置，移走上述版本目录以及指向它的桌面和开始菜单快捷方式即可。不要删除原 DSH 安装、其他知映版本或 WSL 用户数据。分发前请阅读 [第三方说明](THIRD_PARTY_NOTICES.md)。

外层 Host 默认直连。仅在 Codex Cloud 中明确接受平台代理可读取请求内容后，可设置 FILM_ECNU_TRANSPORT=codex-cloud。仅接受平台提供的 HTTPS_PROXY=http://proxy:8080，固定连接 chat.ecnu.edu.cn，保留 TLS 校验并拒绝重定向。不要把密钥写入启动命令或日志。
