# Huawei Exercise MCP

面向 Windows 和 Codex 的个人运动数据项目。从本人授权的 [华为 Training Camp](https://health.cloud.huawei.com/TrainingCamp#/dashboard) 读取活动记录和逐点训练数据，用本地 MCP 提供查询与分析。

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

## 本地试用

需要 Windows、Python 3.12 或更新版本，以及 Microsoft Edge。以下命令在仓库根目录运行。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m scripts.mcp_smoke
```

上面的烟雾测试通过 STDIO 启动服务、列出工具并执行健康检查。第一次读取真实数据时，运行下面的网页登录入口。它会打开独立的 Edge 配置。在该窗口里进入 [Training Camp](https://health.cloud.huawei.com/TrainingCamp#/dashboard)，用本人帐号完成验证并打开「运动记录」。列表加载后，在启动脚本的终端按 Enter。

```powershell
.\.venv\Scripts\python.exe -m scripts.auth_login
```

验证完整的单次训练详情，或按 12 个自然月检查活动列表与续跑。将 `YYYY-MM` 换成最后一个完整月份，例如 `2026-11`。月度试验保存查询检查点和用于去重的活动 ID 哈希，输出月份、记录数量和耗时。

```powershell
.\.venv\Scripts\python.exe -m scripts.mcp_smoke --wide-full
.\.venv\Scripts\python.exe -m scripts.monthly_probe --last-month 2026-11 --windows 12
```

### 接入 Codex

在 Codex 的 MCP 设置中添加 STDIO 服务。使用项目虚拟环境中的 `python.exe` 作为启动命令，参数为 `-m src.huawei_health_mcp.server`，工作目录为仓库根目录。需要延长 Codex 对单次工具调用的等待时，可在对应的服务器配置中设置 `tool_timeout_sec = 300`。 [Codex MCP 配置文档](https://learn.chatgpt.com/docs/extend/mcp?surface=cli)

## 本地数据

网页登录生成的浏览器配置、加密会话和月度试验数据库保存在当前 Windows 用户的本地应用数据目录。仓库发布范围包含源码和合成测试样例，试运行环境、本地项目记录、导出文件和数据库由 [.gitignore](.gitignore) 排除。
