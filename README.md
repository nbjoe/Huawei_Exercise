# Huawei Exercise MCP

面向 Windows 和 Codex 的个人运动数据项目。从本人授权的 [华为 Training Camp](https://health.cloud.huawei.com/TrainingCamp#/dashboard) 读取活动记录和逐点训练数据，用本地 MCP 提供查询与分析。

## 如何使用

需要 Windows x64、Microsoft Edge、Codex 桌面版，以及能在 Training Camp 查看运动记录的本人华为帐号。首次安装需要联网下载运行环境。

1. 从 [v1.2 Release](https://github.com/nbjoe/Huawei_Exercise/releases/tag/v1.2) 下载 `Huawei_Exercise-v1.2-windows-x64.zip`，解压并双击 `Install.cmd`。安装器会准备 Python 和依赖，并在本机 Codex 注册 `huawei-exercise`。
2. 首次连接时，在安装器打开的专用 Edge 窗口完成华为帐号验证，然后打开「运动记录」。列表加载后回到安装窗口按 Enter，登录凭据和 Cookie 会在本机加密保存。
3. 重启 Codex，在对话输入框输入 `/mcp`，确认 `huawei-exercise` 已连接。

### 通过 Codex 对话安装

把 ZIP 拖进本机 Codex 对话后，发送「请解压这个 ZIP，并运行 `Install.cmd --no-pause --no-login` 安装 Huawei Exercise MCP」。按 Codex 提示批准本机安装操作。注册完成后，可以双击 `SignIn.cmd` 首次登录，再重启 Codex。 [Codex 本地 MCP 配置文档](https://learn.chatgpt.com/docs/extend/mcp?surface=cli)

### 在对话中查数据

- 「用 Huawei Exercise MCP 列出我最近 5 次运动的日期、距离和时长。」
- 「获取我最近一次跑步的完整逐点数据，帮我看后半程的心率和配速变化。」
- 「列出我过去 7 天的睡眠记录和每天的睡眠时长。」

MCP 收到 HTTP 401 后会打开专用 Edge，先补回浏览器中缺少且未到期的 Cookie，再尝试打开「运动记录」刷新接口凭据。手动运行 `SignIn.cmd` 时也会先恢复 Cookie。浏览器按域名和路径使用这些 Cookie。

**登录会话能维持多久尚未确认。** Cookie 已保存并随请求发送时，华为服务仍可能拒绝原会话，因此过一段时间可能需要重新登录。华为要求验证时，请在专用 Edge 窗口重新登录，打开「运动记录」，等列表加载后按提示操作。也可以双击 `SignIn.cmd` 主动重新登录。

从 v1.0 或 v1.1 升级时，直接运行新版 `Install.cmd`，然后重启 Codex。v1.2 兼容原有的加密凭据和专用 Edge 配置。

## 安全声明

**登录 Cookie 仅保存在本机。** MCP 将 Cookie 备份和接口登录凭据用 Windows DPAPI 加密，存入 `%LOCALAPPDATA%\HuaweiTrainingCampMCP\credentials.dpapi`，并绑定当前 Windows 用户。专用 Edge 的浏览器配置 `browser-profile` 也保存在同一目录。

Cookie 只随匹配的华为服务请求发送，不上传到 GitHub 或项目服务器，不写入日志，也不包含在发布 ZIP 中。

## 当前状态

仓库包含可运行的 MCP 服务、月度查询试验和 STDIO 验收脚本。真实账号试跑覆盖了网页登录、会话跨进程复用、运动列表、睡眠记录，以及一次返回单场训练的完整逐点数据。月度查询试验已验证活动 ID 去重和按月续跑。年度全量详情落盘和按活动续传是下一阶段的开发目标。

## 上游项目与区别

MCP 服务基于 [yinxu-xiong / huawei-training-camp-mcp-connector](https://github.com/yinxu-xiong/huawei-training-camp-mcp-connector) 的 [固定版本 `3de94b6`](https://github.com/yinxu-xiong/huawei-training-camp-mcp-connector/commit/3de94b6a70e82855dc33a368b476d2f75c36677f)。上游提供 Training Camp 接入、Windows Edge 登录、本机凭据存储，以及活动、逐点详情、睡眠和运动表现等查询工具。本仓库保留上游的 [MIT 许可和版权声明](LICENSE)。 [上游工具说明](https://github.com/yinxu-xiong/huawei-training-camp-mcp-connector/blob/3de94b6a70e82855dc33a368b476d2f75c36677f/README.md#L195)

| 方面 | 上游连接器 | Huawei Exercise MCP |
| --- | --- | --- |
| 登录会话 | 在本机加密保存接口认证请求头，并复用专用 Edge 配置。 | 额外加密备份适用于 Training Camp 网页和运动接口的浏览器 Cookie。v1.2 在自动恢复和手动登录时，均在打开网页前补回缺少且未到期的 Cookie。 |
| 历史列表 | 按指定回看范围在线查询，工具的列表请求上限为 100。 | 已增加按北京时间自然月查询的试验脚本，每窗最多请求 100 条，跨月按活动 ID 去重。 |
| 查询与续跑 | 工具调用时获取所需数据。 | 已实现月度列表试验的本地检查点。正式同步计划按月提交清单、按活动提交完整详情，重新启动后继续未完成项。 |
| 单次训练详情 | `get_activity_detail` 提供逐点数据，另有独立统计摘要工具。 | 已用同一个详情工具完成整场采样的 STDIO 验收。正式同步计划完整保存源响应与逐点采样，并默认交付完整详情。 |
| 超时与验收 | 提供连接状况和工具验证脚本。 | 增加一条宽松超时的真机验收路径。上游读取超时为 120 秒，测试客户端的单次 MCP 调用等待上限为 300 秒。 |

## 试跑与开发验证

从源码验证时，在仓库根目录使用 Python 3.12 创建独立环境。完成网页登录后，可以验证单次训练的完整逐点响应，或按自然月检查活动列表与续跑。月度命令中的日期是最后一个要查询的完整月份。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m scripts.mcp_smoke
.\.venv\Scripts\python.exe -m scripts.auth_login
.\.venv\Scripts\python.exe -m scripts.mcp_smoke --wide-full
.\.venv\Scripts\python.exe -m scripts.monthly_probe --last-month 2026-11 --windows 12
```

月度试验保存查询检查点和用于去重的活动 ID 哈希，输出月份、记录数量和耗时。

## 本地数据

月度试验数据库保存在本地应用数据目录。仓库发布范围包含源码和合成测试样例，试运行环境、本地项目记录、导出文件和数据库由 [.gitignore](.gitignore) 排除。
