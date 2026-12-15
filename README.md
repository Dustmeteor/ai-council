# AI 会审台 · AI Council

把两份回答放在一起，定位需要人工核对的分歧，而不是让模型投票决定事实。**默认离线，Python 3.10 及以上，无第三方依赖。** 支持手工提供任何两份草稿，联网调用是可选功能。

Compare two UTF-8 drafts offline. See shared and unique references, preserve source text and document your own decision. Optional live mode calls two providers for independent drafts and a final review.

## 一分钟试用

解压到单独的文件夹，打开该文件夹，在地址栏输入 `powershell` 并回车。先执行：

```powershell
py -3 --version
py -3 council.py --manual --task "只凭累计磨损能确定日均客流吗？" --draft-a sample-a.txt --draft-b sample-b.txt --output review.md
```

第一条应显示 Python 3.10 或更新版本。没有 `py` 时可试 `python --version`；系统没有 Python 时请先从 [Python 官网](https://www.python.org/downloads/) 安装。macOS / Linux 请在终端将 `py -3` 换成 `python3`。

打开生成的 `review.md`，应看到：

- 同一个证据编号 `[E1]`；仅 A 使用 `[E2]`，仅 B 使用 `[E3]`。
- 两份完整原文、一张分歧清单和一张空白裁决表。
- 示例的陷阱：两种楼龄和客流组合对应相同累计人数，不能据此唯一反推日均人数。

再次执行请另取输出文件名。所有模式都把报告打印到终端；仅在指定 `--output` 时保存，拒绝覆盖。

## 换成自己的两份答案

1. 在不同工具中独立作答，或直接使用两份人工草稿。可参考 [手动协作提示词](手动协作.md)。
2. 将两份回答分别存成 UTF-8 纯文本，放在仓库外的私人文件夹。将上述命令里的任务和两个样本路径替换成自己的内容；包含空格的路径加双引号。
3. 核对报告中的原始证据编号，补填结论。不同来源只有沿用**同一套证据编号**才有比较意义。

每稿最多 60,000 字节且不超过 24,000 个字符，题目最多 3,000 个字符。支持 UTF-8 BOM，换行统一为 LF。拒绝空文本、控制字符和部分常见密钥格式；这不代替手工脱敏。每组引用编号最多展示 20 个，原文不会因这个展示上限被裁剪。

`--manual` 不读取 API 密钥，不发模型请求，只进行逐行与编号的**字面比较**，不会判断两句话是否同义、资料是否真实。直接运行 `py -3 council.py` 是另一种离线模式，展示固定模拟回答，不是现场生成。

## 可选：让两家 API 独立作答

仅在愿意把题目和选定材料发给 Google 与 OpenAI 时使用 `--live`。需要分别开通 API 访问并由本机环境提供 `OPENAI_API_KEY` 和 `GEMINI_API_KEY`。不需要把密钥写进代码、文件或聊天。使用 API 可能产生费用，聊天订阅不等于 API 额度。

```powershell
py -3 council.py --live --task "只用累计磨损能估算历史客流吗？" --evidence example.txt --output review-live.md
```

- 首轮 Gemini 4 Hydrogen（`HIGH`）与 GPT‑6.3 Astra（`max`）各收题目和显式选定的证据，不互看草稿。第二轮 Astra 还会收到两份草稿，输出审阅意见。其意见不代表已由人核实。
- 每次至多 3 个调用；单次默认输出上限 16,000 token（含推理），可用 `--budget` 调整。材料上限 60,000 字节。缺稿时跳过复审，不自动重试或换模型。若 API 返回错误，请检查权限、模型可用性及额度。
- API 选项与聊天界面的推理档位并非一一对应。参考 [OpenAI](https://developers.openai.com/api/docs/models/gpt-6.3-astra) 和 [Google](https://docs.cloud.google.com/gemini/platform/models/gemini/4-hydrogen) 的接口文档。
- 不要在公开终端或共享日志中运行带私人信息的任务；报告会保留全文。阅读模型返回内容时勿直接执行建议或访问陌生链接。

## 验证与维护

`py -3 -m unittest -v` 运行测试。已在 Linux 上实际运行离线比较、固定演示与模拟接口；未使用真实密钥联调，未在 Windows 真机上验收。欢迎按 [贡献指南](CONTRIBUTING.md) 反馈，或从 [路线图](ROADMAP.md) 选择一项改进。

[MIT 许可证](LICENSE) · 本项目与 OpenAI、Google 无隶属关系。
