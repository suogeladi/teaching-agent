# 第五天 MCP 服务清单

本项目提供一个名为 teaching-agent 的本地服务。客户端用同一 Python 解释器启动
`python -m mcp_service.server`，通过标准输入输出通信，不占用监听端口。会话关闭时子进程退出。

| 工具 | 输入 | 返回字段 | 依赖 |
| --- | --- | --- | --- |
| calculate_grade | usual、final 均为 0 到 100 的数值 | total，加权总成绩 | 本地计算 |
| search_knowledge | question，1 到 1000 字符 | chunks，含 text、source、page、start_index、score | Milvus、嵌入模型 |
| ask_knowledge | question，1 到 1000 字符 | answer，含参考片段或资料不足提示 | 检索服务、对话模型 |

## 从项目根目录调用

激活项目虚拟环境后在 PowerShell 中执行。第一条列出服务公开的工具及参数结构。

```powershell
python -m examples.day5
python -m examples.day5 --call calculate_grade '{"usual":85,"final":90}'
python -m examples.day5 --call search_knowledge '{"question":"Python 列表"}'
python -m examples.day5 --call ask_knowledge '{"question":"append 的作用是什么？"}'
python -m examples.day5 --agent "平时成绩85分，期末成绩90分，计算总成绩"
```

指定调用直接把 JSON 参数交给 MCP 服务。Agent 模式通过 list_tools 读取参数结构，交给模型选择一个工具，校验工具名后执行 call_tool，展示真实返回值。成绩按平时 30% 和期末 70% 计算。

## 运行边界

非法分数和空问题由服务拒绝。MCP 返回 isError 时客户端给出检查提示。检索空结果返回空数组，问答遇到资料不足会拒答。数据源默认是第三天样例集合，设置 .env 的 TEACHING_COLLECTION 后重启客户端即可切换。

直接计算成绩和列工具无需模型。Agent 模式会发送用户请求，检索会外发问题，问答和 Skill 还会外发召回片段。演示请使用虚构成绩和允许外发的资料。
