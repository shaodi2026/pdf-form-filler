# pdf-form-filler

零依赖的 PDF 表单批量填充工具：先定义字段与校验规则，再喂入 CSV/JSON 数据表，一行数据生成一份填充好的、可直接打印的 PDF，并附一份逐行说明成功与失败原因的报告。

纯 Python 3.11+ 标准库实现，PDF 文件由内置的 PDF 1.4 写入器从零生成（目录、页面树、内容流、交叉引用表全部真实构造），不依赖任何第三方包。

## 使用场景

- 批量生成证书、合同、付款通知单、送货单：数据在表格里，成品是一人一份 PDF。
- 办公自动化流水线：把系统导出的 CSV/JSON 转成逐人文档，坏数据被拦截并报告，而不是默默生成错文件。
- 表单批量处理：先校验（必填、类型、长度、正则、数值范围），合格才出文件，不合格逐行给出原因。
- 已有 PDF 表单模板时，可先扫描出字段名，快速搭出字段定义。

## 安装

要求 Python 3.11 或更高版本，无第三方依赖。

```bash
pip install pdf-form-filler
```

从源码直接运行（不安装）：

```bash
PYTHONPATH=src python3 examples/demo.py
PYTHONPATH=src python3 -m pdf_form_filler --help
```

## 快速开始

### 作为库使用

```python
from pdf_form_filler import Field, load_rows, run_batch

fields = [
    Field(name="name", label="Name", required=True, max_length=30),
    Field(name="amount", label="Amount", type="number", required=True, min_value=0),
    Field(name="date", label="Date", type="date", required=True),
    Field(name="code", label="Code", pattern=r"[A-Z]{2}-\d{4}"),
]

rows = load_rows("data.csv")  # 或 data.json
report = run_batch(fields, rows, "output",
                   name_template="{name}_{date}.pdf",
                   title="Payment Notice")
print(report.format_text())
```

### 命令行使用

```bash
python -m pdf_form_filler \
  --fields fields.json \
  --data data.csv \
  --out output \
  --template "{name}_{date}.pdf" \
  --title "Payment Notice"
```

`fields.json` 是字段定义列表，或 `{"fields": [...], "title": "..."}` 结构。扫描已有 PDF 的表单字段名：

```bash
python -m pdf_form_filler --scan template.pdf
```

### 字段与校验规则

每个字段可配置：`type`（`text` / `number` / `date`）、`required`（必填）、`min_length` / `max_length`（长度，按去除首尾空白后的值计算）、`pattern`（正则，须整串匹配）、`min_value` / `max_value`（数字字段的数值范围，含边界）、`label`（打印标签）、`x` / `y`（固定打印位置，单位为 PDF 点，原点在左上角）、`font_size`。

校验语义：

- 值先做 `str(value).strip()` 归一化；缺失或 `None` 视为空。
- 空值仅在 `required` 时报错；可选字段为空时跳过其余检查。
- `number` 只接受普通十进制与科学计数法写法，`nan`、`inf` 等会被拒绝。
- `date` 必须是 `YYYY-MM-DD` 形式且为真实存在的日期（如 2026-02-30 会被拒绝）。
- 一行内的所有问题会一次性收集报告，不会只报第一个。

### 批量命名

命名模板如 `{name}_{date}.pdf`：变量取自数据行本身，另有 `{index}`（行号，从 1 开始）与 `{date}`（行内有 `date` 值时用该值，否则用当天日期）。未知变量渲染为 `unnamed`。渲染结果会做文件名安全化（路径分隔符等危险字符替换为 `_`、空白折叠为 `_`），同名冲突自动追加 `-2`、`-3` 后缀避让，不会覆盖已有文件。

## 真实示例输出

运行 `PYTHONPATH=src python3 examples/demo.py`（3 行数据，其中 1 行金额故意填错、2 行同名同日期触发冲突避让），输出逐字如下：

```text
Batch report
Total rows: 3
Succeeded: 2
Failed: 1
Outputs:
  - examples/output/Alice_2026-01-15.pdf
  - examples/output/Alice_2026-01-15-2.pdf
Failures:
  - row 2: amount: not a valid number: 'abc'
PDF check: Alice_2026-01-15.pdf starts with %PDF: True
PDF check: Alice_2026-01-15.pdf contains (Alice): True
PDF check: Alice_2026-01-15.pdf contains (120.50): True
```

生成的 PDF 位于 `examples/output/`，可直接打开打印。

## 能力边界

本工具采用「生成可打印填充页」的方案：为每行数据生成一份全新的 PDF，把标签与字段值按版式排到页面上。它不修改原始模板 PDF。

支持：

- 从字段定义（流式排版自动分页换行，或用 `x`/`y` 固定到第一页指定位置）生成 A4 填充页。
- CSV / JSON 数据表批量驱动，一行一份，含校验、命名、冲突避让与完整报告。
- 扫描未压缩对象的 PDF，提取 AcroForm 字段名（`/T` 条目，含十六进制与 UTF-16 形式），用于从模板反推字段定义。
- 拉丁文字（WinAnsi 编码范围）以 Helvetica / Helvetica-Bold 打印。

不支持：

- 不编辑已有 PDF 内的交互式 AcroForm 字段（不回写 `/V`、不重建字段外观流）；需要保留可填写交互字段的场景请用专业 PDF 库处理后再分发。
- 不解析加密 PDF，也不解析压缩对象流（object stream）中隐藏的字段；`--scan` 对这类文件可能扫不到字段。
- 不嵌入字体：WinAnsi 之外的字符（如中文）会被替换为 `?`，并在报告的 Warnings 中逐行计数提示；中文文档请等路线图中的字体嵌入支持，或先用英文/拼音内容。
- 不做图片、表格线、签章等复杂版式；当前版式是标题加标签与值的文本排版。

## 变现对接

这个工具本身是办公自动化服务的一块积木，适合打包成以下付费服务：

- 批量证书 / 合同 / 通知单生成：客户给表格，本工具出逐人 PDF，附失败清单供客户补数。
- 表单批量处理代办：把纸质表单流程搬到「表格进、PDF 出」的流水线，含校验规则定制。
- 内部工具集成：把 `run_batch` 接进现有脚本或定时任务，按天自动出单。

需要按你的表格与版式定制字段、命名与输出流程，可以在此仓库提 issue 说明需求。

## 路线图

- 嵌入 TrueType 字体子集，支持中文等非 WinAnsi 文本打印。
- 表格线与多列版式、页眉页脚、页码。
- 回写简单 AcroForm 字段值（未压缩、非加密模板），保留交互填写能力。
- 校验失败行导出为可回填的修正 CSV。
- 更多页面尺寸与横向排版选项。

## FAQ

**支持加密的 PDF 吗？**

不支持。本工具生成的是全新 PDF，不解密也不解析加密文件；`--scan` 字段扫描同样只适用于未加密、对象未压缩的 PDF。加密模板请先用有权限的工具解密并导出字段清单，再把字段定义喂给本工具。

**一次能批量生成多少份？**

没有硬性上限。批量是逐行流式处理的，内存占用主要取决于数据表本身的大小；几千到几万行都是常规用法。生成速度取决于机器，一般每行一份小 PDF 的开销很低。

**字段填错会怎样？**

该行校验失败，不生成文件，报告里会写明行号、字段与原因（例如 `row 2: amount: not a valid number: 'abc'`）。其他合格行照常生成，不受影响。改好数据后重跑即可，已有同名文件会自动避让不会被覆盖。

**中文内容能打印吗？**

暂时不能完整打印。内置字体是 WinAnsi 编码的 Helvetica，中文等字符会被替换成 `?` 并在报告中警告。嵌入字体支持已在路线图中；在那之前，中文场景建议用英文或拼音字段值，或等字体版发布。

## 测试

```bash
PYTHONPATH=src python3 -m unittest discover -s tests
```

测试包含随机对照：随机生成字段规则与数据表，与独立实现的暴力参考逐项比对校验结果、成功失败计数与输出命名，并用真实临时目录验证生成文件存在且内容标记正确。

## 许可证

MIT，见 [LICENSE](LICENSE)。
