# 示例文件说明

- `sample_computer_org.doc`：由 `../scripts/generate_sample.py` 生成的**纯合成**示例文件。
  - 外层是合法的 OLE2/CDFV2 二进制容器（magic bytes: `D0 CF 11 E0 A1 B1 1A E1`）。
  - 内部 `WordDocument` 数据流实际存放的是一段原创的《计算机组成原理》HTML 题库源码（包含单选、判断、简答 3 个大题分区，共 7 道题）。
  - 不包含任何个人邮箱、账号或隐私信息。

如需重新生成示例文件，请在项目根目录运行：

```bash
python3 scripts/generate_sample.py
```
