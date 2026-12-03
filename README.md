# Huawei Exercise MCP

面向 Windows 和 Codex 的个人运动数据项目。从本人授权的 [华为 Training Camp](https://health.cloud.huawei.com/TrainingCamp#/dashboard) 读取活动记录和逐点训练数据，用本地 MCP 提供查询与分析。

## 如何使用

准备 Windows、Python 3.12 或更新版本、Microsoft Edge，以及能在 Training Camp 查看运动记录的本人华为帐号。

### 1. 下载并安装

在 GitHub 仓库首页选择 **Code → Download ZIP**，解压后进入包含 `requirements.txt` 的文件夹。在这个文件夹打开 PowerShell，执行以下命令。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 2. 登录华为 Training Camp

在同一个 PowerShell 窗口运行登录脚本。

```powershell
.\.venv\Scripts\python.exe -m scripts.auth_login
```

1. 在脚本打开的 Edge 窗口进入 [华为 Training Camp](https://health.cloud.huawei.com/TrainingCamp#/dashboard)，用本人帐号完成登录和验证。
2. 打开「运动记录」，等列表加载出来。
3. 回到 PowerShell 按 **Enter**。看到「本轮通过」后，登录状态已加密保存到当前 Windows 用户目录。

### 3. 在 Codex 里添加 MCP

在 Codex 桌面版打开 **设置 → MCP 服务器 → 添加服务器**，选择 **STDIO**。服务器名可以填 `huawei-exercise`。启动命令使用解压目录下 `.venv\Scripts\python.exe` 的完整路径，参数填 `-m src.huawei_health_mcp.server`，工作目录设为解压后的项目目录。[Codex MCP 配置文档](https://learn.chatgpt.com/docs/extend/mcp?surface=cli)

如果界面里没有工作目录字段，可以在 `%USERPROFILE%\.codex\config.toml` 中添加下面的配置。把两处 `D:\Projects\Huawei_Exercise` 换成自己的项目目录，然后保存并重启 Codex。

```toml
[mcp_servers.huawei-exercise]
command = 'D:\Projects\Huawei_Exercise\.venv\Scripts\python.exe'
args = ["-m", "src.huawei_health_mcp.server"]
cwd = 'D:\Projects\Huawei_Exercise'
tool_timeout_sec = 300
```

### 4. 在对话中查数据

重启后，在 Codex 的对话输入框输入 `/mcp`，确认 `huawei-exercise` 出现在已连接的服务器列表里。

- 「用 Huawei Exercise MCP 列出我最近 5 次运动的日期、距离和时长。」
- 「获取我最近一次跑步的完整逐点数据，帮我看后半程的心率和配速变化。」
- 「列出我过去 7 天的睡眠记录和每天的睡眠时长。」

如果取数时提示会话过期或 HTTP 401，重新执行第 2 步，再回到 Codex 重试。

## 当前状态

仓库包含可运行的 MCP 服务、月度查询试验和 STDIO 验收脚本。真实账号试跑覆盖了网页登录、会话跨进程复用、运动列表、睡眠记录，以及一次返回单场训练的完整逐点数据。月度查询试验已验证活动 ID 去重和按月续跑。年度全量详情落盘和按活动续传是下一阶段的开发目标。

## 上游项目与区别

MCP 服务基于 [yinxu-xiong / huawei-training-camp-mcp-connector](https://github.com/yinxu-xiong/huawei-training-camp-mcp-connector) 的 [固定版本 `3de94b6`](https://github.com/yinxu-xiong/huawei-training-camp-mcp-connector/commit/3de94b6a70e82855dc33a368b476d2f75c36677f)。上游提供 Training Camp 接入、Windows Edge 登录、本机凭据存储，以及活动、逐点详情、睡眠和运动表现等查询工具。本仓库保留上游的 [MIT 许可和版权声明](LICENSE)。 [上游工具说明](https://github.com/yinxu-xiong/huawei-training-camp-mcp-connector/blob/3de94b6a70e82855dc33a368b476d2f75c36677f/README.md#L195)

| 方面 | 上游连接器 | Huawei Exercise MCP |
| --- | --- | --- |
| 历史列表 | 按指定回看范围在线查询，工具的列表请求上限为 100。 | 已增加按北京时间自然月查询的试验脚本，每窗最多请求 100 条，跨月按活动 ID 去重。 |
| 查询与续跑 | 工具调用时获取所需数据。 | 已实现月度列表试验的本地检查点。正式同步计划按月提交清单、按活动提交完整详情，重新启动后继续未完成项。 |
| 单次训练详情 | `get_activity_detail` 提供逐点数据，另有独立统计摘要工具。 | 已用同一个详情工具完成整场采样的 STDIO 验收。正式同步计划完整保存源响应与逐点采样，并默认交付完整详情。 |
| 超时与验收 | 提供连接状况和工具验证脚本。 | 增加一条宽松超时的真机验收路径。上游读取超时为 120 秒，测试客户端的单次 MCP 调用等待上限为 300 秒。 |

## 试跑与开发验证

在仓库根目录运行以下命令。第一条检查服务启动和工具注册。完成网页登录后，可以用第二条验证单次训练的完整逐点响应，用第三条按自然月检查活动列表与续跑。月度命令中的日期是最后一个要查询的完整月份。

```powershell
.\.venv\Scripts\python.exe -m scripts.mcp_smoke
.\.venv\Scripts\python.exe -m scripts.mcp_smoke --wide-full
.\.venv\Scripts\python.exe -m scripts.monthly_probe --last-month 2026-11 --windows 12
```

月度试验保存查询检查点和用于去重的活动 ID 哈希，输出月份、记录数量和耗时。

## 本地数据

网页登录生成的浏览器配置、加密会话和月度试验数据库保存在当前 Windows 用户的本地应用数据目录。仓库发布范围包含源码和合成测试样例，试运行环境、本地项目记录、导出文件和数据库由 [.gitignore](.gitignore) 排除。
