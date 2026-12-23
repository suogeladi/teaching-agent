# Python 列表的 append 和 extend · 试卷

共 2 道简答题，每题 5 分。请先独立作答。

## 试题

**第 1 题**　从 `scores = [85, 90]` 开始。 写出追加单个分数 98 的语句和修改后的列表。

**第 2 题**　从 `scores = [85, 90]` 开始。 执行 `scores.extend([88, 92])` 后结果是什么？改用 append 时有什么不同？

## 参考答案

**第 1 题**　`scores.append(98)` 得到 `[85, 90, 98]`。原列表末尾多出一项。 [1]

**第 2 题**　extend 得到 `[85, 90, 88, 92]`。append 整体追加一项，得到 `[85, 90, [88, 92]]`。 [2]

## 参考来源

[1] 本地资料　python.md，第 1 页，字符偏移 98

[2] 本地资料　python.md，第 1 页，字符偏移 213

**延伸阅读**　网络资料　[Python 官方教程《数据结构》5.1 列表详解](https://docs.python.org/zh-cn/3/tutorial/datastructures.html#more-on-lists)
