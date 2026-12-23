# teaching-agent（AI 教学助手）

安徽工业大学软件工程企业项目实训项目。已覆盖模型调用、提示词模板、工具调用、结构化输出及文档向量检索。

## 第九天　部署、异常处理和质量评测

先阅读[部署与使用手册](docs/部署与使用手册.md)。[异常处理清单](docs/异常处理清单.md)说明各类错误的恢复方式。运行 `python -m examples.day9` 对同一批问题比较原策略与改进策略，附加 `--answers` 会调用两次对话模型。结果会覆盖本地评测 JSON。

## 第七、八天　从主题生成教学文档

在项目根目录执行。第一条命令需要第三天的样例库、Milvus 和模型配置。第二条只在本机转换已有 Markdown。

```powershell
.\.venv\Scripts\python.exe -m examples.day7 "Python 列表的 append 和 extend" --chapters 2 --web data/day3/python-web.json
.\.venv\Scripts\python.exe -m examples.day8 outputs/Python列表讲义.md
```

默认写入 outputs，同名文件会被覆盖。可通过 `--out 新目录` 保留不同版本。章节数可选 2 到 6。
系统按主题检索并生成大纲，再逐章检索和生成。首次运行就加上 `--resume` 可保存进度，重跑相同命令会复用校验通过的结果。讲义、教案和附答案试卷共用章节数据。
题目、教材片段及选填的网络摘要会发送给模型。网络资料采用人工核验的 JSON 清单，每条包含 title、url、text；程序不自动搜索网页。

[交付样例](outputs/) 已人工校订。[R2 中期评审](docs/R2中期评审.md) 包含演示顺序、进度看板和缺陷清单。另见 [Skill 与 MCP 定义](docs/Skill与MCP定义.md)。

## 第五、六天：MCP 工具与教学 Skill

使用项目虚拟环境安装更新后的依赖，启动本机 Milvus，确保第三天样例已入库。
参阅 [MCP 服务清单](docs/MCP服务清单.md) 和 [知识库构建说明](docs/知识库构建说明.docx)。

```powershell
.\.venv\Scripts\python.exe -m examples.day5
.\.venv\Scripts\python.exe -m examples.day5 --agent "平时85分，期末90分，算总成绩"
.\.venv\Scripts\python.exe -m examples.day6 "生成讲义" "Python 列表"
.\.venv\Scripts\python.exe -m examples.day6 "提取知识点" "数据库事务"
.\.venv\Scripts\python.exe -m examples.day6 "生成试卷" "Python 列表 append 和 extend"
```

第六天入口按任务关键词选择 `skills/<名称>/SKILL.md`，读取前置条件、步骤和约束。
第一个参数只写任务，第二个写章节或主题。匹配多个任务或没有匹配时要求重新选择。
每次调用通过 MCP 获取最多两段原文，资料不足时拒答。结果输出 Markdown，来源由程序追加。

## 第四天 · 带来源的检索问答

在 Milvus 运行且第三天样例已入库时，从项目根目录执行：

```powershell
.\.venv\Scripts\python.exe -m examples.day4 "append 和 extend 有什么区别？"
.\.venv\Scripts\python.exe -m examples.day4 --eval
```

第一条向配置的嵌入服务发送问题，并把问题和入选片段交给对话模型。仅使用允许外发的资料。
自建知识库可追加 `--collection 集合名`，需采用第三天的结构和相同嵌入模型。
第二条只批量计算十个问题的向量，更新[召回记录](docs/第四天召回测试记录.md)，不生成十次回答。
缺少默认集合时先运行 `.\.venv\Scripts\python.exe -m examples.day3 --index`。

## 第三天 · 文档入库和检索

运行 `.\.venv\Scripts\python.exe -m examples.day3` 可在本地预览切片。加上 `--index` 会向配置的嵌入服务发送文本和问题，并写入本机 Milvus。详见[切片方案与检索自测](docs/第三天向量检索.md)。

## 第二天 · 成绩计算与结构化输出

在项目根目录运行 `.\.venv\Scripts\python.exe -m examples.day2`，需要两次模型请求。
模型先生成工具名和参数，Python 校验分数范围后执行 `calculate_grade`，再通过
`ToolMessage` 回传结果。`PydanticOutputParser` 校验返回的 JSON，程序核对总分并用实际权重展示公式。

实测平时 85 分、期末 90 分，加权总分 88.5 分。调用记录追加到本机 `logs/tool_call.log`，Git 默认忽略该文件。
离线检查可运行 `.\.venv\Scripts\python.exe -m pytest tests/test_day2.py -q`。

> 当前状态（2026-12-22）：除需要有效 API Key 的真实 LLM 调用、真实 Embedding 语义验证外，
> 其余可独立完成的任务均已实现并实际运行验证。详细证据见
> [测试报告](docs/测试报告.md)。

## 技术栈与实测版本

| 组件 | 版本 | 用途 |
| --- | --- | --- |
| Python | 3.12.5 | 运行时（现有 `.venv`） |
| langchain | 1.7.1 | LangChain 入口 |
| langchain-core | 1.9.6 | Prompt、消息、LCEL、Embeddings 抽象 |
| langchain-openai | 1.8.11 | `ChatOpenAI`、`OpenAIEmbeddings` |
| openai | 3.74.1 | OpenAI 兼容 SDK |
| pymilvus | 3.0.5 | `MilvusClient` 原生接入 |
| langchain-milvus | 0.4.0 | LangChain 向量库集成 |
| python-dotenv | 1.2.4 | `.env` 配置读取 |
| pytest | 9.2.0 | 自动化测试 |
| pip | 26.3.1 | 依赖安装（仅升级了虚拟环境内的 pip） |
| Milvus | 2.6.19 | 本机已部署的向量数据库 |

所有第三方包的精确版本见 [requirements.txt](requirements.txt)。最初已有的
`langchain`、`langchain-core`、`langchain-openai`、`openai` 版本均未变动。

## 目录结构

```text
teaching-agent/
├── .env.example              # 配置模板（可提交）
├── .env                      # 本地配置，已被 .gitignore 忽略
├── .gitignore
├── requirements.txt          # 精确版本依赖锁文件
├── README.md
├── pytest.ini
├── main.py                   # 最小 LLM 调用入口
├── config.py                 # .env / 环境变量统一配置
├── prompts.py                # PromptTemplate 与 ChatPromptTemplate
├── llm.py                    # ChatOpenAI、Embedding 与 LCEL 辅助函数
├── examples/
│   ├── __init__.py
│   ├── prompt_demo.py        # Prompt 格式化演示（默认离线）
│   ├── llm_demo.py           # ChatOpenAI.invoke() 演示
│   ├── milvus_demo.py        # PyMilvus 原生接入演示
│   └── langchain_milvus_demo.py # LangChain + Milvus 集成演示
├── tests/
│   ├── __init__.py
│   ├── test_prompt.py        # 模板与 LCEL 离线测试
│   ├── test_llm.py           # 配置与真实 LLM 测试
│   └── test_milvus.py        # Milvus 接入与清理测试
└── docs/
    ├── 第一天学习记录.md
    ├── 环境配置说明.md
    ├── 分组与分工表.md
    └── 测试报告.md
```

## Python 环境与依赖

使用现有虚拟环境，不重建环境：

```powershell
.\.venv\Scripts\python.exe --version
.\.venv\Scripts\python.exe -m pip --version
.\.venv\Scripts\python.exe -m pip check
```

需要恢复依赖时，在项目根目录执行：

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
```

IDEA 2026.3.2 已启用官方 Python 插件，并配置项目解释器
`Python 3.12 (teaching-agent)`，指向
`C:\Users\abc\Desktop\软件实习\teaching-agent\.venv\Scripts\python.exe`。
详细过程见 [环境配置说明](docs/环境配置说明.md)。

## 配置 API Key

项目根目录已经有本地 `.env`（空白模板，已加入 `.gitignore`）。用 IDEA 打开它并填写；
不要把真实 Key 写入源码、README、日志或提交到 Git。

```dotenv
OPENAI_API_KEY=
OPENAI_BASE_URL=
OPENAI_MODEL=
OPENAI_EMBEDDING_MODEL=
MILVUS_URI=http://localhost:19530
MILVUS_TOKEN=
LLM_TEMPERATURE=0.2
LLM_TIMEOUT=30
```

| 环境变量 | 是否必需 | 默认值 / 说明 |
| --- | --- | --- |
| `OPENAI_API_KEY` | 调用真实 LLM / Embedding 时必需 | 无默认值，禁止写入源码或提交 |
| `OPENAI_BASE_URL` | 可选 | 留空使用 OpenAI 官方地址；也可填兼容服务地址 |
| `OPENAI_MODEL` | 可选 | 留空默认 `gpt-4o-mini`，可通过环境变量切换 |
| `OPENAI_EMBEDDING_MODEL` | 可选 | 仅 `--real-embeddings` 使用；留空只用离线模拟向量 |
| `LLM_TEMPERATURE` | 可选 | 默认 `0.2`，允许 0 到 2 |
| `LLM_TIMEOUT` | 可选 | 默认 `30` 秒，必须大于 0 |
| `MILVUS_URI` | 可选 | 默认 `http://localhost:19530` |
| `MILVUS_TOKEN` | 可选 | 本机 Milvus 默认未开启鉴权，可留空 |

`config.py` 使用 `python-dotenv` 的 `override=False`：当前 PowerShell 会话或系统里已经设置的
环境变量优先于 `.env`，因此可以临时切换模型或服务地址。

没有 API Key 时，`main.py` 和 `examples/llm_demo.py` 会输出中文配置提示并返回退出码 `2`；
不会伪造模型回复，也不会阻止离线 Prompt 测试和 Milvus 测试继续执行。

## Milvus 连接

- 本机地址：`http://localhost:19530`
- 健康检查：`http://localhost:9091/healthz`（检查时为 `OK`）
- 服务版本：`2.6.19`
- Compose 配置：`C:\Users\abc\Desktop\软件实习\Milvus\docker-compose.yaml`

本机 Docker、etcd、MinIO、Milvus 已经部署完成，本项目没有重新部署、重建或修改它们。
Milvus 演示只创建带随机 UUID 的临时集合，前缀分别是
`teaching_agent_pymilvus_` 和 `teaching_agent_langchain_`，并用 `try/finally` 删除、
复查后再关闭连接；不会按通配符删除集合，也不会触碰已有业务集合。

## 运行示例

所有命令均在项目根目录执行。

| 命令 | 说明 | 无 Key 时 |
| --- | --- | --- |
| `.\.venv\Scripts\python.exe main.py` | 最小中文教学问答，`ChatOpenAI` + `invoke()` | 打印中文提示，退出码 2 |
| `.\.venv\Scripts\python.exe examples\llm_demo.py` | 另一条直接调用 `ChatOpenAI.invoke()` 的示例 | 同上 |
| `.\.venv\Scripts\python.exe examples\prompt_demo.py` | 离线打印两类模板、变量和五段式要求 | 可完整运行 |
| `.\.venv\Scripts\python.exe examples\prompt_demo.py --invoke` | LCEL 管道真实生成：Prompt → ChatOpenAI → StrOutputParser | 打印中文提示 |
| `.\.venv\Scripts\python.exe examples\milvus_demo.py` | PyMilvus 版本、集合、写入、检索、清理 | 可完整运行（需 Milvus 在线） |
| `.\.venv\Scripts\python.exe examples\langchain_milvus_demo.py` | 6 条中文教学文档 + 离线模拟 Embedding + 三种检索 + 清理 | 可完整运行（需 Milvus 在线） |
| `.\.venv\Scripts\python.exe examples\langchain_milvus_demo.py --real-embeddings` | 使用 `.env` 中配置的真实 Embedding 模型验证语义检索 | 需 Key 和 Embedding 模型名 |

### 两类模板

`prompts.py` 提供：

- `build_prompt_template()`：返回 `PromptTemplate`，包含 `subject`、`topic`、
  `student_level`、`question` 四个变量；
- `build_chat_prompt()`：返回 `ChatPromptTemplate`，由 System Message 和 Human Message 组成；
- 回答统一要求五个小标题：知识点解释、通俗类比、代码示例、常见错误、课后练习；
- `llm.build_teaching_chain()` 把 `ChatPromptTemplate | ChatOpenAI | StrOutputParser`
  串成 LCEL 管道。离线测试用 LangChain 的假聊天模型验证了管道连接和字符串解析。

## 自动化测试

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

2026-12-22 最后一次完整执行结果：**17 passed, 1 skipped（约 7.8 秒）**。
跳过项是 `test_real_llm_call`，原因是没有配置 `OPENAI_API_KEY`，没有伪造调用结果。
配置有效 Key 后重新运行会实际请求模型。

`tests/test_milvus.py` 会连接本机 Milvus 做真实集成测试，因此运行 pytest 前请确认
Milvus 在线；它只操作随机命名的临时集合，并在用例中验证清理结果。

## 常见错误及解决方案

| 现象 | 原因与处理 |
| --- | --- |
| `[配置提示] 未检测到 OPENAI_API_KEY` | 在 `.env` 中填写 Key；若刚改过，确认文件在项目根目录且没有多余空格。 |
| `[调用失败]`、401、404、超时 | 检查 Key、`OPENAI_BASE_URL`、`OPENAI_MODEL`、网络和额度；不要把 Key 发到群里或贴进代码。 |
| `ModuleNotFoundError: config` | 从项目根目录用 `.venv` 的 Python 运行；示例脚本已加入项目根路径引导。 |
| `pip` 长时间没有输出且 CPU 很高 | 本机旧 pip 写 HTTP 缓存时卡住；已升级到 pip 26.3.1，必要时用 `--no-cache-dir`。 |
| `Milvus` 连接失败或超时 | 访问 `http://localhost:9091/healthz`，检查 Docker 是否运行、`MILVUS_URI` 是否为 `http://localhost:19530`；不要重建或清空数据库。 |
| `langchain-milvus` 首次写入报 `multiple values for keyword argument 'timeout'` | 当前 0.4.0 与 pymilvus 3.0.5 组合的已知现象；示例没有给 `Milvus(...)` 传 `timeout`，并已在注释中说明。 |
| 离线检索分数不高或排序不像“语义理解” | 默认是关键词计数 + 字符二元组哈希的模拟向量，只用于验证集成流程；真实语义效果需在 Key 可用后运行 `--real-embeddings`。 |
