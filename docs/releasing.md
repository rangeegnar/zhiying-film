# 源码与插件发行

本流程只处理受信任维护者推送的版本标签。正常 PR 和 main 都会试打包及校验，不创建 Release。正式发布不是工作流的一部分。

## 为什么不在云端打桌面安装包

- Windows 需要本地 Electron、图标、WSL Ubuntu、资源编辑器和编译工具；Linux 需要对应的 Electron 及可用的用户命名空间、bubblewrap；macOS 需要两种架构的 Electron 和 Docker Desktop，且没有完成真机验收。构建一个空壳不能证明运行时可用。
- [第三方清单](../THIRD_PARTY_NOTICES.md) 记录上游、版本和许可边界。源码的 MIT 许可不覆盖 OpenMontage、Electron、模型服务、字体或校园素材。开放二进制分发前需逐项复核许可、声明、源码提供义务、品牌素材与签名要求，并完成对应平台验收；暂不向 CI 注入个人安装路径、账号或签名材料。
- 使用与桌面构建相同的 Film 文件白名单和公开主题。不会执行个人主题导入参数、收集本地模型配置或归档 build/、cache/、checks/。提交前仍须人工审查，模式扫描不是密钥审计的替代品。

## 发布顺序

1. 在 PR 更新 app/package.json、平台安装器版本（保留对旧版的识别）、文档和 CHANGELOG.md。把本版内容移入独立的 `## v主.次.修订` 标题。合并前通过 **Film offline** 并检查本机验收结果。
2. 在干净的 Linux 源码目录运行下方预演，确认源码、公开插件和校验值。预演不需要标签、完整运行时或 GitHub 凭证。输出路径必须不存在。工作目录不能与 HEAD 中的已跟踪文件不同。

   ```bash
   python3 -IB tools/package_release.py --preview --output dist/preview
   (cd dist/preview && sha256sum -c SHA256SUMS.txt)
   ```

3. 维护者核对 main 上的目标提交，再推送新的数字版本标签。不要重推、移动或删除已发布标签。建议先在 GitHub 把 `v*` 标签创建权限限定给维护者。流程只接受与 app/package.json 一致、指向当前构建提交且属于 origin/main 历史的标签。历史标签不会因合并工作流而重新运行。
4. `Film release draft` 先用只读权限复跑 CI，再从 Git 跟踪文件构建并校验。仅最后的 draft job 拥有 contents: write；该 job 不检出仓库，不运行项目代码。跨 job 工件保留 7 天。草稿附源码 ZIP、Film TGZ、SHA256SUMS.txt，更新说明仅作为 Release 正文。若同名 Release 已存在，创建应失败而不是覆盖。
5. **人工确认**：在 GitHub Releases 检查草稿标签、提交、变更条目、附件名称、内容和散列。下载至同一目录运行 `sha256sum -c SHA256SUMS.txt`，确认没有个人数据或第三方运行时后，由维护者明确点击发布。失败或中断时先检查是否已有部分上传的草稿，不要强推或盲目重跑。

如果组织禁止写入 Release，保留已有只读构建，维护者可下载工件并手工创建草稿，不要上传个人 PAT。需要回退时撤销引入问题的 PR 并发布新的修订版，不改写旧标签。
