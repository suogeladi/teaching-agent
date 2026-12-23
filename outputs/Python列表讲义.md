# Python 列表的 append 和 extend · 讲义

## 引言

两位同学的成绩分别是 85 和 90 分。要补录一个分数，或一次补录一组分数，应该怎样选择列表方法？

## 1. append 追加单项 [1]

即使参数是列表，`append` 也只增加一项。方法返回 `None`，不要把返回值重新赋给原列表。

```python
scores = [85, 90]
scores.append(95)  # [85, 90, 95]
```

**随堂练习**　从 `scores = [85, 90]` 开始。 写出追加单个分数 98 的语句和修改后的列表。

## 2. extend 逐项追加 [2]

`extend` 依次加入参数中的所有元素。下面一次补录两项，列表长度从 2 变为 4。

```python
scores = [85, 90]
scores.extend([95, 100])  # [85, 90, 95, 100]
```

**随堂练习**　从 `scores = [85, 90]` 开始。 执行 `scores.extend([88, 92])` 后结果是什么？改用 append 时有什么不同？

## 结论

把参数整体当作一项时用 `append`，把参数中的每一项依次加入时用 `extend`。两者都直接修改原列表。

## 参考来源

[1] 本地资料　python.md，第 1 页，字符偏移 98

[2] 本地资料　python.md，第 1 页，字符偏移 213

**延伸阅读**　网络资料　[Python 官方教程《数据结构》5.1 列表详解](https://docs.python.org/zh-cn/3/tutorial/datastructures.html#more-on-lists)
