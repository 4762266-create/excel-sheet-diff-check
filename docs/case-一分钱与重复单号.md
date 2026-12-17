# 用例：一分钱和重复单号，谁更该先查

对账的时候，最容易被忽略的不是差三百，是差一分钱。差一分钱说明两边数据几乎对上，问题只可能出在四舍五入、导出格式或某一行被拆成了两行。

这份用例用仓库自带的 `examples/` 跑，命令和输出都是原文，可以直接复现。

## 场景一：两张表金额差一毛，还有重复单号

```bash
python diff_check.py examples/left.csv examples/right.csv
```

实际输出：

```text
== 对账结果 ==
左表 4 个单号，右表 6 个单号
重复单号：左 1 个，右 0 个
只在左表：0 个
只在右表：2 个
金额不一致：1 个（容差 0.01 元）
因重复单号跳过金额比对：1 个

[左表重复单号]
  A003 -> 第4行 45.00, 第5行 45.00

[只在右表]
  A004
  A006

[金额不一致]
  A002  左 89.90  右 90.00  差 -0.10
```

退出码 `1`。

读这份结果有个顺序：先看重复单号，再看只在一边，最后看金额差异。

原因很直接。A003 在左表出现两次、每次 45.00，如果直接按金额比对，左表这一单会算成 90.00，正好和右表的 90.00 抵消，差异消失。工具把重复单号单独列出来、跳过金额比对，就是为了不让这种抵消把问题盖住。

A004、A006 只在右表出现，属于漏单，不是金额问题，查来源比查金额快。

A002 差 0.10 元，落在 0.01 容差外，所以报出来。如果容差设成 0.1，这行就不会出现：

```bash
python diff_check.py examples/left.csv examples/right.csv --tolerance 0.1
```

要不要放过这一毛，取决于你的口径，工具不替你决定。

## 场景二：只差一分钱

```bash
python diff_check.py examples/one_cent_left.csv examples/one_cent_right.csv
```

实际输出：

```text
== 对账结果 ==
左表 2 个单号，右表 2 个单号
重复单号：左 0 个，右 0 个
只在左表：0 个
只在右表：0 个
金额不一致：0 个（容差 0.01 元）

按当前容差，两份表没有需要报的差异。
```

退出码 `0`。

D001 左边 10.00、右边 10.01，差正好 0.01。判据是「差额绝对值大于容差才报」，等于容差不报，所以这里显示 0 个。

要把这一分钱抓出来，把容差压到 0.001：

```bash
python diff_check.py examples/one_cent_left.csv examples/one_cent_right.csv --tolerance 0.001
```

差 0.01 大于 0.001，D001 就会被报出来，退出码变成 `1`。

一分钱该不该报，看用途：出纳付款要卡到分，报表汇总通常不必。容差是口径，不是工具的对错。

## 场景三：导出时没加引号，金额被拆成两列

```bash
python diff_check.py examples/left_104.csv examples/unquoted_thousands.csv
```

第二份表里 `A001,104,000` 没有加引号，CSV 会把它读成三列，而表头只有两列。

工具不会猜你的意思，直接报列数不符并给行号，退出码 `2`。正确做法是导出时给金额加引号写成 `"104,000"`，或者导出时不要千分位。

## 什么时候别用它

- 要做退款冲抵、手续费、多币种换算，得按你自己的口径另加规则；
- 表里有合并单元格、多个 sheet，先导出成干净的两列表再跑；
- 它输出的是差异清单，不是会计凭证，别拿它当底稿。

## 复现清单

```bash
python diff_check.py examples/left.csv examples/right.csv
python diff_check.py examples/left.csv examples/right.csv --tolerance 0.1
python diff_check.py examples/one_cent_left.csv examples/one_cent_right.csv
python diff_check.py examples/one_cent_left.csv examples/one_cent_right.csv --tolerance 0.001
python diff_check.py examples/left_104.csv examples/unquoted_thousands.csv
```

五条命令对应上面五段输出，环境是 Python 3.8 以上，无第三方依赖。
