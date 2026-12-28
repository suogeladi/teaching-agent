# teaching-agent（AI 教学助手）

内置 [计算机课程资料库](data/courses/README.md) 共 464 篇，含 80 份课堂教案、56 份配套专题讲义、70 篇 rCore 教程与习题，以及原有 258 篇教材、练习与实验。在工作台用 @ 选择课程，或在「知识库」中按课程浏览。个人上传的资料仍单独保存在自建知识库。

## 知课 AI 本地网页

本机已安装依赖时，双击「启动知课.cmd」或运行以下命令。浏览器打开 [工作台](http://127.0.0.1:8000)。在启动终端用 Ctrl+C 停止服务。

```powershell
.\.venv\Scripts\python.exe workbench.py --open
```

新环境先按[部署手册](docs/部署与使用手册.md)准备 Python、.env、Milvus 和样例集合。安装 Node.js 22.12+，在根目录运行以下命令。修改前端后重新执行最后一条命令并刷新页面。

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe course_import.py
ollama pull bge-m3
.\.venv\Scripts\python.exe course_vectors.py
npm.cmd ci --prefix web
npm.cmd run build --prefix web
```

网页只监听本机。首次启动会复制 outputs 顶层的 Markdown 样例到 .teaching/local.db。网页里的文档、对话和调用记录保存在此处。个人文件请上传到自建知识库，切片预览在本机进行，确认入库后将文本发给嵌入服务。问答和教学创作会发送问题和有关片段到配置的模型。接口密钥在项目 .env 中维护。

### 在 Attu 管理内置教材

启动 Milvus 后运行一次 `course_import.py`。脚本从 `data/courses` 导入 464 篇资料，逐条核对 3608 个切片后发布到 `default / builtin_courses`。已有同名集合时跳过导入。之后目录、阅读和检索均以数据库为准，修改本地文件或重启工作台不会覆盖数据库。

在 Attu「数据」页按 `course == "操作系统"` 筛选操作系统课程，按 `file == "core/os/02-notes.md"` 查看单篇。每行是一个切片，`id` 唯一，`file` 是文档标识。同一篇的课程、标题（`source`）、类型（`kind`）和链接应保持一致，阅读顺序由 `page` 和 `start_index` 决定。刷新页面即可查看正文改动。删除或批量修改前请先备份数据库。

### 长文档与图片识字

- 在对话里上传附件后，可用 `/search 死锁` 查找段落，也可以追问“第 81 页讲了什么”或“总结附件最后一页”。PDF 保留原页码，PPTX 按幻灯片编号。聊天附件在本机按页码和关键词选取最多 5 段，长文概览采用分散抽样，可能遗漏细节。旧附件如曾被截断，需重新上传。
- 对话附件和知识库都支持 JPG、JPEG、PNG 和扫描版 PDF。PDF 优先提取文字层，对疑似扫描页调用本机 RapidOCR。识别结果可用于问答或入库，图形含义和复杂公式仍需人工核对。识别在本地完成，后续问答或向量化会把相关文字发给配置的模型服务。
- 对话单文件上限 20 MB，知识库导入单文件上限 15 MB。单张图片最多 3200 万像素，PDF 最多 1000 页，提取正文最多 300 万字符。扫描页较多时，建议分章节上传。

### 技能中心与插件管理

在「工具中心 → 技能中心」新建技能，或复制内置的试卷、讲义、知识点技能。个人技能可以编辑、停用和删除。名称是固定标识，可使用汉字、字母、数字、下划线和短横线。

例如，创建「启发式辅导」，触发词填「给我提示，带我思考」，指令填「先问我试过哪些方法，每次只给一条提示」。保存后可直接在聊天中输入「给我提示，两个线程互相等锁怎么办？」。

- 每轮最多使用一个技能。手动指定优先，其次按最长触发词匹配，长度相同时优先用个人技能。触发词留空时仅手动使用。
- 在聊天框输入 `/` 选择技能，也可输入 `/skill 启发式辅导 帮我理解死锁`。可以与文档命令组合，如 `/skill lecture /word 讲义 Python 列表`。原文检索 `/search` 和成绩计算 `/grade` 不使用写作技能。
- 个人技能保存在 `.teaching/skills/<名称>/SKILL.md`。配置了 `TEACHING_STORE_DIR` 时使用该目录下的 `skills`。文件头包含 `name`、`description` 和可选的 `metadata.triggers`，正文是 Markdown 指令。请勿在指令中写入密钥，匹配的正文会交给当前对话模型。
- 「工具中心 → 插件管理」可分别开关三项 MCP 工具和四项文档工具。设置保存在本地工作台，从下一次请求生效。停用教材原文检索会影响按教材创作，知识库页面仍可独立查阅资料。技能无法启用已停用的工具。

### 内置教材语义检索

内置教材使用本机 [Ollama 的 bge-m3](https://ollama.com/library/bge-m3)。新机器请先安装并启动 Ollama，按上面的命令下载模型并建立索引。默认模型目录中已安装 bge-m3 时，双击「启动知课.cmd」会在需要时启动本机 Ollama。直接运行 Python 时请先确认 Ollama 在 `127.0.0.1:11434` 运行。

- 只在 `builtin_courses` 编辑教材。`builtin_courses_vectors` 通过相同的 `id` 关联切片，保存本机算出的 1024 维 `embedding`、课程和类型筛选字段以及内容校验值 `fingerprint`。
- 在 Attu 增删或修改资料后，进入工作台「知识库」，选任一内置课程，点击「同步语义索引」。也可运行 `.\.venv\Scripts\python.exe course_vectors.py`。同步覆盖所有内置课程，只重算变更切片并清理失效向量。中断后可继续运行。原文变更后，旧向量会被跳过，BM25 会检索新正文。
- 知识库检索、`/search`、`/knowledge` 和按教材创作共用两路检索。向量检索使用完整问题查找语义接近的片段，BM25 补充精确术语。同一篇资料只展示一条，最多返回四篇。界面显示匹配方式及余弦相似度，相似度不代表答案正确率。模型离线或索引尚未建立时仍可使用关键词检索。
- 本机嵌入无需调用外部模型。自建库沿用 `.env` 嵌入服务，聊天与生成仍使用配置的对话服务。

要在本机验证语义检索，可在 PowerShell 运行以下命令。测试直接查询已有索引，检查四道情境题的目标教材是否出现在前四篇中，并确认有向量匹配。

```powershell
$env:TEACHING_TEST_SEMANTIC = "1"
.\.venv\Scripts\python.exe -m pytest tests/test_course_vectors.py -q
```

安徽工业大学软件工程企业项目实训项目。已覆盖模型调用、提示词模板、工具调用、结构化输出及文档向量检索。

## v0.4.0　统一 Agent 与对话内文档生成

继续使用「启动知课.cmd」或 `.\.venv\Scripts\python.exe workbench.py --open` 启动，访问 `http://127.0.0.1:8000/`。本版未改动 `.env` 读取方式，保留历史对话、课程空间、已有文档、模型切换、嵌入服务隔离、主题、双语和紧凑布局；SQLite 仅增量创建 `files` 表，不改动既有 `items` / `spaces` 数据。

- **统一 Agent 入口**：工作台和智能问答共用 `POST /api/chat` 流式请求；移除「通用问答 / 知识库」选择器和关键词强制跳页。模型通过受限工具注册表调用工具，执行循环有最大步骤与每轮工具次数上限；参数由 Pydantic 严格校验，结果以工具消息回传，支持超时、停止、错误反馈、同轮去重缓存，以及不支持函数调用模型的 JSON 工具协议兼容路径。只注册白名单工具（MCP 的 `search_knowledge`、`ask_knowledge`、`calculate_grade` 与文档工具），不提供任意命令或任意路径读写。
- **问答与资料选择**：普通聊天和知识问题直接回答，不自动检索；用户要求依据教材（或显式 `@` 引用知识库/文档/文件）时才选择资料并保留来源，无命中明确说明证据不足。课程空间绑定默认资料库，显式引用优先；资料和上传内容仅作为数据。保留 MCP 检索、问答、成绩计算，动态发现工具后按白名单调用；上下文按轮数和字符上限截断，可引用上一轮生成文件的访问 ID。
- **真实文档生成**：支持 Word（DOCX）、PPT（PPTX）、Excel（XLSX）、PDF；复用原有教案、讲义、试卷、知识点生成逻辑，并支持通用 Word 文档。PPT 按主题、页数和教材生成封面、分节、案例、练习、总结页，16:9 统一版式并限制文字溢出；Excel 生成可编辑表格、公式、样式和成绩统计，可读取上传的 XLSX/CSV 成绩表，并把不可信公式样单元格强制按文本保存；PDF 支持文档生成及将已有 DOCX/PPTX/XLSX 转换为 PDF，自动检测本机 LibreOffice（`LIBREOFFICE_PATH` 可覆盖）。所有生成文件落盘前都会校验真实 ZIP/XML 结构或 PDF 内容，拒绝空文件、损坏文件和改后缀冒充。
- **对话内操作**：输入框支持附件上传（DOCX/PPTX/XLSX/PDF/TXT/MD/CSV/JPG/JPEG/PNG，最大 20 MB）、`@` 引用资料/文档/文件、`/` 快捷命令（`word`、`ppt`、`excel`、`pdf`、`lesson`、`lecture`、`quiz`、`knowledge`、`grade`、`search`）；显示真实阶段进度、失败原因、停止按钮、文件卡片与下载，同轮可返回多个文件。文件按会话与课程保存到 `.teaching/files/`，使用 32 位访问 ID 与数据库元数据下载，刷新后仍可获取；拒绝路径越界、覆盖原件与跨会话访问。未指定格式的教学文档默认 Word。保留教学创作、文档中心和工具中心入口，文档中心新增生成文件列表与 PDF 导出。
- **依赖与 PDF 转换**：新增 `python-pptx==1.0.2`、`openpyxl==3.1.5`、`et-xmlfile==2.0.0`、`Pillow==13.0.0`、`XlsxWriter==3.3.7`；PDF 转换需要本机安装 LibreOffice（Windows 默认路径自动检测，也可通过 `LIBREOFFICE_PATH` 指定 `soffice.exe`）。

相关新增代码：`agent/`（统一运行时、工具注册表、快捷命令与工具实现）、`artifact_store.py`（文件持久化与访问控制）、`generator/ppt.py`、`generator/excel.py`、`generator/pdf.py`、`generator/validation.py`、`generator/text_extract.py`、`generator/workspace.py`。按模块落盘后的复核命令：

```powershell
.\.venv\Scripts\python.exe -m pytest tests\test_v04_documents.py tests\test_v04_agent.py -q
npm.cmd run build --prefix web
```

上述定向测试使用临时目录、临时数据库、本地假模型与假 MCP 服务，不调用真实模型、不读取或输出 `.env` 与真实用户数据；其中 PDF 转换使用本机 LibreOffice 和临时文档。完整验收清单见 [docs/v0.4.0-checklist.md](docs/v0.4.0-checklist.md)。

## v0.3.0　系统设置、共享模型选择与界面偏好

继续使用「启动知课.cmd」或 `.\.venv\Scripts\python.exe workbench.py --open` 启动，访问 `http://127.0.0.1:8000/`。未提交和未跟踪的本地改动均保留，本版未改动 `.env` 读取方式和原有 CLI/知识库/教学创作/MCP 入口。

- **系统设置**：侧栏本地教师上方新增带齿轮图标的「系统设置」，包含 API 服务、系统语言、外观设置、数据管理、关于系统。窄屏分类改为横向滚动标签。
- **API 服务**：支持硅基流动、DeepSeek、OpenAI、Ollama、自定义 OpenAI 兼容地址；初次打开继承 `.env` 基线，密钥输入时遮挡，保存后仅显示已配置，可更换但无法回显；可获取模型列表、手填未列出的模型 ID、选择默认对话模型并测试连接（测试仅发送一次最小对话请求）。对话覆盖配置单独写入 `.teaching/web_settings.json`，每次智能问答开始时读取；嵌入、教材入库、教学创作、MCP 和 CLI 继续使用 `.env` 基线。切换服务商或地址后不会把旧密钥发往新地址，探测请求不跟随重定向；设置接口与导出配置均不返回密钥，请妥善保护本地配置文件。
- **共享模型选择器**：工作台和智能问答输入框右下角、发送按钮左侧共用向上弹出的模型面板，支持搜索、按服务地址隔离的最近使用置顶、当前模型高亮、滚动、点击外部或 Esc 关闭和「管理模型」跳转；切换立即保存，失败回退并提示，刷新或重启保留，未发送输入和当前会话不被清空。
- **系统语言**：默认简体中文，可切换 English，统一词典覆盖导航、页面、按钮、弹窗与提示，即时保存并更新页面标题和 `html lang`；用户内容、模型名称和原始资料不翻译，`Creation.kind` 等后端协议值仍使用原有中文枚举。
- **外观设置**：浅色/深色/跟随系统预览卡片与右上角快捷开关同步；提供星云紫 `#6C5CE7`（默认）、天空蓝、翡翠绿、活力橙、玫瑰红、石墨灰六种主题色，统一 CSS 变量应用到按钮、选中态、图标、焦点和模型面板；全局字号 10/11/12/14（默认）/16/18 px 与实时预览；五个界面开关（启动展开侧栏、最近对话、最近文档、工作台快捷工具、界面动画）默认开启，即时保存；「恢复默认外观」只重置外观偏好。
- **数据管理**：分别清空对话或文档记录，显示范围与数量并二次确认，按 `kind` 删除且不影响 `outputs` 原文件、知识库或其他类型记录；SQLite `user_version` 首次导入标记避免重启后重新导入已清空记录。支持带版本号的 JSON 配置导出/导入（仅白名单非敏感字段，导入前校验并确认覆盖范围，失败保留原配置，不把已有密钥绑定到新地址）和带二次确认的「恢复默认设置」（保留 `.env`、对话、文档和知识库）。
- **关于系统**：显示知课 AI、v0.3.0 和从本地 Git origin 提取、去除凭据后的公开 GitHub 链接（无法确认时显示未配置）；展示 API、Milvus、MCP 的未检查/检查中/正常/失败状态，支持一键诊断，单项失败不影响其他项，诊断不发起付费生成。

相关新增代码：根目录 `web_settings.py`（设置持久化、模型探测、导入导出校验与 GitHub 地址解析）、`web/src/i18n.ts`、`web/src/prefs.ts`、`web/src/settings.ts`、`web/src/components/ModelPicker.vue`、`Settings*.vue`。前端仍使用 `npm.cmd run build --prefix web` 构建。定向验证可运行：

```powershell
.\.venv\Scripts\python.exe -m pytest tests\test_web_settings.py tests\test_workbench_v03.py -q
```

这两组测试只使用临时目录和本机模拟 HTTP 服务，不调用真实模型、不读取或输出真实密钥；真实服务商、真实 Milvus/MCP 诊断及浏览器桌面/窄屏交互需在正常环境补充验证。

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
| python-pptx | 1.0.2 | 可编辑 PPTX 生成 |
| openpyxl | 3.1.5 | 可编辑 XLSX、公式与样式 |
| Pillow / XlsxWriter | 13.0.0 / 3.3.7 | python-pptx 依赖 |
| LibreOffice | 本机安装版本 | DOCX/PPTX/XLSX 转 PDF（非 pip 依赖） |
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
├── web_settings.py           # 网页问答覆盖配置、模型探测、导入导出校验
├── prompts.py                # PromptTemplate 与 ChatPromptTemplate
├── llm.py                    # ChatOpenAI、Embedding 与 LCEL 辅助函数
├── examples/
│   ├── __init__.py
│   ├── prompt_demo.py        # Prompt 格式化演示（默认离线）
│   ├── llm_demo.py           # ChatOpenAI.invoke() 演示
│   ├── milvus_demo.py        # PyMilvus 原生接入演示
│   └── langchain_milvus_demo.py # LangChain + Milvus 集成演示
├── agent/                    # v0.4.0 统一 Agent、工具注册表、命令与文档工具
├── artifact_store.py         # v0.4.0 文件持久化、访问 ID 与格式校验
├── generator/                # Word / PPT / Excel / PDF 生成与校验
├── tests/
│   ├── __init__.py
│   ├── test_prompt.py        # 模板与 LCEL 离线测试
│   ├── test_llm.py           # 配置与真实 LLM 测试
│   ├── test_milvus.py        # Milvus 接入与清理测试
│   ├── test_web_settings.py  # v0.3.0 设置隔离与模拟服务测试
│   ├── test_workbench_v03.py # v0.3.0 设置/数据接口与诊断隔离测试
│   ├── test_v04_documents.py # v0.4.0 Excel/PPT/PDF 模拟验证
│   └── test_v04_agent.py     # v0.4.0 统一 Agent 与对话文件操作验证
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
| `OPENAI_EMBEDDING_MODEL` | 可选 | 自建库、命令行入库及 `--real-embeddings` 使用。内置教材使用本机 BGE-M3 |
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
## 教学文档制作与修订

工作台可以直接描述要求，也可以用快捷命令。教学创作页的「制作计划」可在请求模型之前检查题量、分值或时长。题量和时间建议使用中文或阿拉伯数字，教学要求中未结构化的部分由模型执行。

- `/quiz 计算机网络 TCP 周测，10 道选择题每题 3 分，5 道判断题每题 2 分，3 道简答题每题 20 分，满分 100 分`。选择题默认单选。要求「学生卷」可隐藏参考答案及来源。每批最多 6 题，单份最多 100 题。内容校验失败时只重试当前批次一次，可能增加模型用量。
- `/lesson TCP 三次握手，45 分钟，4 个教学环节`。教学创作页可给各环节自定义标题并逐行填写分钟数，如「导入（5分钟）」「演示（25分钟）」「练习（15分钟）」。不指定环节时长时平均分配，余数分给前几个环节。
- `/lecture Python 列表，3 章，含随堂练习`。讲义支持自定义章节名称与顺序。教案和讲义支持 1 至 20 个环节或章节。
- `/grade 85 90`。平时占 30%，期末占 70%，两项均为 0 至 100 分。也可输入 `/grade 期末90 平时85`。
- `/excel 成绩统计`。上传或引用一份 UTF-8 CSV 或 XLSX，首个非空行为表头，最多 1000 条数据、30 列。XLSX 读取当前活动工作表。平时和期末两列请填数值，导出后可核对实际读取行数。生成样表时请明确写“示例”或“模板”。
- `/knowledge 栈的特点是什么？`。优先使用当前引用的文档和上传资料。严格问答及依教材撰写的通用 Word、PDF 正文会检查来源编号，仍需核对引用内容。

“重新生成”会沿用上一轮的课程、附件和引用，保留输入框中的新草稿。原件失效或旧会话缺少必要的引用标识时，原回答不变，请重新上传或选择资料后发送。

在教学创作页「保存为教学模板」中填写名称保存，按类型复用。模板存放于当前浏览器的本地存储，包含制作要求、学段、课程、结构与选项，不保存本次主题。请勿在模板中保存敏感信息。

新生成的教学 Word 和直接生成的教学 PDF 可在文件卡片预览底稿。文档中心支持 Markdown 与实时预览并排编辑，可另存副本，或在编辑框选中片段、填写指令后点「AI 修改」。未选中时将发送整篇草稿给当前配置的对话模型。采纳、保存后从文档页重新导出，原始附件不会被覆盖。手工和 AI 修订不自动重新组卷，请复核题号与答案。

教学创作页按所选资料生成。对话中明确要求依据教材或引用资料时限制依据范围，普通创作允许模型结合通用知识。程序检查数量、必填项、选择题选项、明显重复、模板顺序与引用编号，不能替代教师对知识点、答案和难度的审校。旧版命令行教学示例仍使用原有生成流程。

### 在对话中批卷

输入 `/mark`，在同一条消息中多选上传一份文件名含“参考答案”的文件和每位学生各一份答卷。每条消息最多 10 个附件。也可以上传答卷后输入 `/mark 参考答案：` 并粘贴答案。请用不同的匿名编号命名答卷。可在工具中心停用“试卷批改”。原有的 `/grade 85 90` 仍用于计算加权成绩。

参考答案应有唯一题号、每题分值、标准答案，主观题还应附题干和评分细则。普通文档或扫描件提取出的文本会交给当前对话模型处理，请先去除个人信息并检查 OCR 结果。选择题按选项集合完全匹配，判断题按对错匹配。主观题的分数和评语供教师复核。报告中的未评分题留空，已评小计不代表最终成绩。Excel 包含成绩汇总和逐题批改两张表，修改明细后需自行更新汇总。

纯客观题可用以下 UTF-8 文本格式在本地比对，无需对话模型。每行一题，不加表头，题号为数字。支持 A–H 选项及对、错。其他格式会使用当前模型。

**参考答案.txt**

```text
1|5|A
2|5|BC
3|2|对
```

**学生01.txt**

```text
1|A
2|CB
3|错
```

此示例的已评小计为 10 分，满分 12 分。第 3 题会标为错误。
