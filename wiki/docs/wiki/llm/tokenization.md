---
title: "Tokenizer"
slug: "/wiki/llm/tokenization/"
description: "BPE、byte-level、SentencePiece、特殊 token、chat template、token 数估算和常见 tokenizer 坑。"
---

# Tokenizer

LLM 不直接读字符，而是读 **token**。Tokenizer 决定文本怎么切、词表多大、上下文能装多少内容，也影响成本、延迟和多语言表现。

一句话：

> Tokenizer 是文本和模型之间的“编译前端”；它的选择会一路影响训练、推理和产品。

---

## 1. 为什么需要 tokenizer

如果按字符建模：

- 序列太长，注意力成本高；
- 字符级语义弱，模型要学更多组合。

如果按词建模：

- 词表爆炸；
- 未登录词、拼写变体、代码标识符很难处理。

Token 是折中：常见片段合并成一个 token，罕见片段拆成更小的子词或字节。

---

## 2. BPE

BPE（Byte Pair Encoding）是最常见的子词算法：

1. 从字符/字节开始。
2. 统计相邻 pair 的频率。
3. 合并频率最高的 pair，加入词表。
4. 重复直到达到目标词表大小。

直觉：

```text
low, lower, lowest
→ low, er, est
```

Byte-level BPE（GPT-2 起常用）：

- 先把文本转成 UTF-8 字节；
- 在字节上做 BPE；
- 任何字符串都能表示，不会有“未登录字符”。

代价：

- 一个中文字符可能被拆成多个字节 token；
- 不同 tokenizer 的切法差异很大。

---

## 3. 其他算法

| 算法 | 代表 | 特点 |
|---|---|---|
| BPE | GPT、Llama 系 | 合并高频 pair，简单可控 |
| WordPiece | BERT | 基于似然，`##` 表示子词 |
| Unigram | SentencePiece、T5 | 从大词表剪枝，概率模型 |
| SentencePiece | Llama、T5、多语言 | 直接处理原始文本，支持 BPE/Unigram |

多语言模型通常用更大的词表（32k–256k），让中文、日文、阿拉伯文等少被拆成字节。

---

## 4. 特殊 token 与 chat template

Tokenizer 不只是切词，还带：

- `BOS` / `EOS`：序列开始/结束；
- `PAD`：批处理填充；
- `UNK`：未知 token（byte-level 通常不需要）；
- 角色 token：`<|system|>`、`<|user|>`、`<|assistant|>`；
- 工具调用 token：`<|tool_call|>`、`<|tool_result|>`。

Chat template 把多轮对话拼成一条序列：

```text
<|system|>你是助手<|end|>
<|user|>问题<|end|>
<|assistant|>回答<|end|>
```

常见坑：

- 训练和推理的 template 不一致；
- 手动拼字符串漏掉特殊 token；
- 不同模型的角色 token 不兼容；
- 对 assistant 之外的 token 计算 loss，导致模型学“用户的话”。

---

## 5. Token 数怎么估

粗略经验（具体看 tokenizer）：

| 内容 | 大约 token 数 |
|---|---|
| 英文单词 | 1–1.5 token/word |
| 中文 | 1–2 token/字（差 tokenizer 可能更多） |
| 代码 | 2–4 token/行，取决于语言和格式 |
| JSON | 标点、引号、括号都占 token |
| URL/ID/哈希 | 很容易被拆得很碎 |

工程上不要用字符数估算成本，直接用 tokenizer 计数：

```python
# 伪代码
ids = tokenizer.encode(text)
print(len(ids))
```

上下文窗口、计费、RAG 切块、max_tokens 都应该按 token 算。

---

## 6. 常见 tokenizer 坑

1. **训练/推理 tokenizer 不一致**：词表或 merges 不同，模型输出乱码。
2. **特殊 token 被转义**：用户输入里出现 `<|end|>`，可能破坏对话结构。
3. **Unicode 规范化**：NFC/NFD 不同，同一段文字 token 数不同。
4. **数字切分**：长数字被拆成不规则片段，影响算术。
5. **Glitch token**：某些罕见 token 在训练中几乎没出现，模型行为异常。
6. **Token healing**：补全边界上，前一个 token 的切法会影响后续生成。
7. **多语言不公平**：英文一个 token，中文可能要 2–3 个，导致同样内容更贵、更占上下文。
8. **代码缩进**：空格/制表符的 token 化会影响代码生成。

---

## 7. 词表大小与模型

词表 `V` 影响：

- Embedding 矩阵：`V × d_model`；
- 输出层：`d_model × V`（常与 embedding 共享权重）；
- Softmax 计算量；
- 稀有 token 的训练充分程度。

词表太小：序列变长，注意力成本高。
词表太大：embedding 变大，长尾 token 学不好。

这就是为什么多语言模型、代码模型、数学模型的 tokenizer 设计不同。

---

## 8. 和上下文窗口的关系

上下文窗口按 token 计：

```text
128k context ≈ 96k 英文单词 ≈ 几十万中文字符（取决于 tokenizer）
```

但“能装下”不等于“能用好”：

- 长上下文中间的信息容易被忽略（lost in the middle）；
- KV cache 随 token 数线性增长；
- 检索/RAG 仍然重要。

---

## 9. 参考

- Sennrich et al., *Neural Machine Translation of Rare Words with Subword Units*, 2016.
- Kudo, Richardson, *SentencePiece: A simple and language independent subword tokenizer*, 2018.
- GPT-2 tokenizer（byte-level BPE）.
- Hugging Face `tokenizers` 文档.
- OpenAI `tiktoken`.
