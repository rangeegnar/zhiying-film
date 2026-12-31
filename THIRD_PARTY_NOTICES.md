# 第三方组件与项目边界

原生在线安装器只封装仓库白名单内的适配代码、配置模板、启动器、插件和主题（含原许可）。运行时按 [公共清单](tools/bootstrap/manifest.json) 和 [各平台清单](tools/native/manifest.json) 从上游获取，包括独立 CPython、Node、Electron、Chrome Headless Shell、imageio-ffmpeg 及 FFprobe；另按依赖锁安装第三方包。安装缓存、生成的虚拟环境和下载后的应用目录不属于公开安装器内容，不能据此推定可再次分发。

本仓库的 MIT 许可证仅针对本项目原创的桌面端、插件、适配层、配置示例和工具。这里不分发以下软件的源码副本、运行时归档、模型或账号。自行组装的本地安装包不等同于本仓库；对外分发前请分别核对组件的许可、声明、源码提供和服务使用要求。

| 依赖 | 本地验证基线 | 关系 |
| --- | --- | --- |
| [DeepSeek Harness](https://github.com/deepseek-ai/deepseek-harness) | 0.4.0-rc.1 · MIT · © 2026 DeepSeek | 使用原前端和插件接口；桌面构建从本地前端读取图标，仓库不附带图标文件。模型与产品标识不在本项目授权范围内。 |
| [OpenMontage](https://github.com/OpenMontageInc/OpenMontage/tree/cdf36a075870201b164c1d865c00dbf7243c9ac0) | cdf36a0 · GNU AGPL v3 | 由工具进程调用。plugins/dsh-openmontage 是本项目的适配器，不是上游引擎。 |
| [Electron](https://github.com/electron/electron/releases/tag/v45.8.3) | 45.8.3 | 保留其 LICENSE 和 LICENSES.chromium.html。 |
| [Node.js](https://nodejs.org/) / [Python](https://www.python.org/) | 24.22.3 / 3.11.18 | 运行时。 |
| [rcedit](https://github.com/electron/rcedit) | 5.0.2 | 仅在构建时改写 Windows 程序的产品信息。 |

其他自备依赖包括 Chromium、FFmpeg、FFprobe、HyperFrames、Remotion、办公文档组件、字体和各自的库。具体内容与许可取决于本地构建输入。ChatECNU 为独立的第三方服务，本项目不提供凭证或额度，亦不代表 DeepSeek、OpenMontage 或华东师范大学。

仓库包含华东师大主题 dsh-ecnu-design 1.1.2、花狮开场 dsh-ecnu-intro 1.0.0 及其使用的图形、动画和截图。校园标识、校名、校训题字、插画、花狮及其他品牌素材归各自权利人，未随项目代码重新授权。社区项目不代表学校官方发行或认可。思源宋体 CN 可变字体按 [SIL Open Font License 1.1](themes/ecnu/assets/LICENSE.txt) 分发，字体和许可随主题包一起提供。
