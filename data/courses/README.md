# 知课内置计算机课程

在「知识库」中选择「计算机课程 · 全部」跨课程查找，或选择单科后按篇阅读。工作台可用 @ 引用学科，用 /search 搜索资料。内置库只读，个人资料请上传到自建库。

## 计算机专业课程

共 464 篇独立资料。「课堂教案」汇集原有 24 份及新增 56 份教案。新增教案也在对应学科下展示，总数不重复计算。

[专业专题](core/)参考安徽工业大学[计算机科学与技术专业本科指导性培养方案](https://jwc.ahut.edu.cn/__local/D/C9/F6/BB05CC8B9251AE0EDE1B1417A30_12D61119_61B4C.pdf#page=6)第五节所列 12 门核心课程，另补算法设计与分析、软件工程。每门选取 4 个专题，每个专题包含一份例题讲义和一份 45 分钟教案。内容为本项目编写的教学草案，未覆盖完整教学大纲，各年级必修范围以对应培养方案为准。

| 学科 | 专题 |
| --- | --- |
| [离散数学](core/discrete/) | 逻辑、容斥、等价类、握手定理 |
| [C 语言程序设计](core/cprog/) | 整数除法、数组、指针、字符串 |
| [数据结构](core/ds/) | 栈、循环队列、二叉树、哈希表 |
| [面向对象程序设计](core/oop/) | 封装、多态、接口、异常处理 |
| [数字逻辑](core/logic/) | 布尔代数、加法器、触发器、状态机 |
| [计算机组成原理](core/arch/) | 补码、缓存、流水线、CPU 性能 |
| [操作系统](core/os/) | 调度、死锁、分页、页面置换 |
| [数据库原理与应用](core/db/) | 连接、范式、事务、索引 |
| [计算机网络](core/net/) | TCP、子网、DNS、时延 |
| [嵌入式系统](core/embedded/) | GPIO、定时器、PWM、中断 |
| [Linux 系统内核分析](core/linux/) | 系统调用、写时复制、文件描述符、VFS |
| [编译原理](core/compiler/) | 词法、语法树、预测分析、中间代码 |
| [算法设计与分析](core/algo/) | 二分、归并、背包、最短路径 |
| [软件工程](core/se/) | 需求、模块设计、测试、关键路径 |

## 操作系统实践

[rCore 教程](https://github.com/rcore-os/rCore-Tutorial-Book-v3/tree/fe16ac12feea76333a6d189bbabf09594ff94cef/source)第 1 至 9 章选取 70 篇正文、练习及参考答案。© 2020–2022 Yu Chen, Yifan Wu，按上游 [GNU GPL v3](rcore/LICENSE) 单独分发。保留原始 RST 文本，文件名前加章号，逐篇链接见目录索引。阅读和检索时简化部分排版指令，未打包配图、外部代码与完整构建环境，图文对照请打开原文。

## 原有课程

| 目录 | 来源 | 教材章节或讲义 | 作业或实验 | 许可 |
| --- | --- | ---: | ---: | --- |
| web | [Microsoft Web Development for Beginners](https://github.com/microsoft/Web-Dev-For-Beginners) | 24 | 23 | [MIT](web/LICENSE.txt) |
| data | [Microsoft Data Science for Beginners](https://github.com/microsoft/Data-Science-For-Beginners) | 20 | 20 | [MIT](data/LICENSE.txt) |
| ai | [Microsoft AI for Beginners](https://github.com/microsoft/AI-For-Beginners) | 27 | 17 | [MIT](ai/LICENSE.txt) |
| ml | [Microsoft Machine Learning for Beginners](https://github.com/microsoft/ML-For-Beginners) | 27 | 27 | [MIT](ml/LICENSE.txt) |
| rust | [Rust 程序设计语言中文翻译项目](https://github.com/rust-lang-cn/book-cn) | 73 | 0 | [MIT](rust/LICENSE.txt) |

[目录索引](catalog.json)记录各篇的本地路径、标题和带版本号的原文地址。Microsoft 各课程版权归 Microsoft Corporation。Rust 教材版权归 Rust 中文翻译项目组、Rust 中文社区及 The Rust Project Developers，详见各目录许可文件。分发时保留相应许可声明。

本库选取中文 Markdown 正文，清理了部分图片标记、注释、链接和排版。部分中文课程使用机器翻译。教材中引用的插图、数据集、配套代码、测验、Notebook 等未一并打包，请从原文获取并查看相应许可。课文中的操作步骤供阅读，不会自动运行。

[课堂教案](plans/)另含 24 份为本项目编写的中文授课草案，面向本科入门课程，每课 45 分钟。包含学习目标、问题导入、探究活动、练习、讲评和离堂检测。使用前请按班级基础与课程要求调整。

本目录是初始数据。首次部署时在项目根目录运行 `python course_import.py`，之后通过 Attu 管理 Milvus 的 `builtin_courses` 集合。目录和正文直接从数据库读取。检索先用中文 BM25 全文索引召回，再按双字词、英文标识符和标题加权排序。更新数据后刷新工作台即可。模型问答和教学创作仍可能把检索到的片段发送至已配置的模型服务。
