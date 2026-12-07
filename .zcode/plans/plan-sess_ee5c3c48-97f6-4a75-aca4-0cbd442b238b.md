**Context**
电流声修复已经在代码与验证中完成，但仍处于 `Unreleased`，主程序、README 和安装启动器的版本号停在 `1.5.31`。GitHub Actions 仅对推送 `v*` 标签打包并创建 Release，单独推 `main` 不会生成安装包。因此需要把这批修复正式化为新版本，并确保所有入口与安装元数据一致，再推送代码和版本标签。

**实施方案**
1. 将应用版本从 `1.5.31` 升至 `1.5.32`，更新 `README.md` 最新更新区和底部版本，移动现有电流声 `Unreleased` 条目为 `CHANGELOG.md` 的 `Version 1.5.32` 发布说明。
2. 同步更新所有固定写死的可执行文件版本引用：PyQt 启动提示、Python/VBS 启动器、桌面快捷方式脚本、环境检查脚本、README 文件名示例，以及 `installer.nsi` 的版本号与 EXE 文件名。保留已有 CI 自动同步 NSIS 版本步骤。
3. 运行语法、合成电流声 FFmpeg 回归、依赖预检、凭据检查、版本资源检查和 `git diff --check`；确认只暂存本次发布文件，排除现有 `.video_agent/` 与 `.zcode/`。
4. 创建 Conventional Commit 发布提交并推送 `main`。随后创建并推送 `v1.5.32` 标签，因为该标签是当前打包工作流的触发方式。监控对应 SHA 的 Actions run，确认 EXE、NSIS 安装包和 GitHub Release 均已成功生成。

**关键文件**
- 版本/功能说明：`Super_Hi_Vision_PyQt.py`、`README.md`、`CHANGELOG.md`。
- 打包与安装入口：`.github/workflows/build-release.yml`、`installer.nsi`、`SuperHiVision.spec`、启动器及环境检查脚本。
- 电流声处理与回归测试继续沿用 `audio_processing.py` 和 `tools/verify_audio_processing.py`。

**验证**
本地运行现有验证套件并检查版本引用；推送 `v1.5.32` 标签后，按工作流、分支和完整提交 SHA 匹配运行，等待其成功并核对 Release 中绿色版 EXE 和安装包资产。