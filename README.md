# 知映 · ZhiYing Film

**在 DeepSeek Harness 的原生对话框里输入 `/film`，从文档或一句话开始制作视频。**

Windows 桌面预览版 **0.1.1** · Film **1.3** · [MIT](LICENSE)

知映把 DeepSeek Harness 的原版前端和 OpenMontage 工作流接到同一个桌面窗口。应用名为「知映」，不替换 DSH 首页、欢迎语或标识，不修改两个上游项目的源码。它是独立项目，不是上游或学校的官方客户端。

> 这是源码仓库，不包含安装包、第三方运行环境、模型密钥、个人会话或校园启动素材。完整启动需要 Windows x64 和 WSL 2 Ubuntu，不能只运行 `npm install`。见 [构建与验证](BUILDING.md)。

## 怎么用

1. 打开会话，输入 `/film`。右侧会立即打开「视频制作」，不需要先发送。
2. 写下要求，可以添加图片、PDF 或 Office 附件。例如：
   > /film 根据附件做一段 60 秒的横屏讲解，面向第一次接触这个概念的同学。
3. 在右侧选择文本模型、时长、画面宽高比和风格。默认自动选择主题与配色、开启推理、**无配音**。启用配音时先选语音模型，再选音色。
4. 在侧栏点击「提交制作」。参数收起，侧栏显示制作过程及成片。按 `Ctrl+Shift+O` 打开项目目录。

输入 `/film` 时，当前编辑框的原生发送和模型选择会被暂时禁用。提交前删除该命令，面板关闭，原生控件恢复。删除命令不是取消已提交任务的操作。

## 项目结构

| 目录 | 职责 |
| --- | --- |
| [app](app) | Electron 主进程、桌面菜单、协议与预加载 |
| [host](host) | 启动 WSL 工作区、DesktopBoot 握手、模型网关 |
| [plugins/film-v1.3](plugins/film-v1.3) | 命令、参数面板、进度与预览、模型配置 |
| [plugins/film-v1.2](plugins/film-v1.2) | Film 1.3 沿用的 1.2 执行插件 |
| [plugins/dsh-openmontage](plugins/dsh-openmontage) | 调用外部 OpenMontage 工具的适配层 |
| [plugins/dsh-film-guard](plugins/dsh-film-guard) | 仅在制作模式接管发送和模型控件 |
| [profiles/web](profiles/web) | 首次启动使用的配置示例，不是用户配置的备份 |

## 模型与数据

- 示例网关只放行 ChatECNU 的指定模型和接口。模型列表来自配置，音色来自已保存的提供商配置；**不承诺每家服务都支持实时枚举音色**，也不自动切换到本地配音。
- 未配置凭证即可做离线界面测试。真实生成会把必要的提示词、附件内容或配音文本发送至模型服务，可能消耗额度。请先确认材料允许外发。
- 公开版使用独立的数据目录，不会导入原 DSH 会话或其他客户端的凭证。退出应用会中断正在运行的任务。

## 快速测试

只需 Node.js 24，在仓库根目录执行，不下载模型、不调用云端：

```bash
node --test tests/models.test.mjs
```

更多步骤：[准备运行时、配置账号、桌面验证与打包](BUILDING.md)。

## 许可

本项目原创代码采用 [MIT](LICENSE)。DeepSeek Harness、OpenMontage、Electron 等独立组件保留各自许可，详见 [第三方说明](THIRD_PARTY_NOTICES.md)。
