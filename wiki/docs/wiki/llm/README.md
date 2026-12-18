---
title: "LLM 技术地图"
slug: "/wiki/llm/contents/"
---

# LLM 技术地图

这里整理大语言模型（LLM）的技术背景：从 tokenizer、Transformer，到预训练、后训练、推理部署、RAG/Agent 和评测。

目标不是追新闻，而是建立一张**稳定的结构图**：知道一个模型从数据到产品要经过哪些层，每一层的核心问题和常见坑。

## 分层结构

```text
应用层     RAG · Agent · 工具调用 · 结构化输出
评测层     基准测试 · LLM-as-judge · 线上回归 · 红队
推理层     prefill/decode · KV cache · batching · 量化 · 投机解码
训练层     预训练 → SFT → 偏好优化（RLHF/DPO/RLVR）
模型层     tokenizer → Transformer → attention → FFN/MoE
数据层     网页 · 代码 · 数学 · 书籍 · 多语言 · 合成数据
```

越往下越“基础设施”，越往上越“产品行为”。很多看似是“模型能力”的问题，实际出在 tokenizer、数据、评测或上下文工程。

## 文章列表

| 文章 | 回答的问题 |
|---|---|
| [Tokenizer](./tokenization.md) | 文本怎么变成 token？为什么中文/代码/JSON 的 token 数不一样？ |
| [Transformer](./transformer.md) | 注意力、RoPE、FFN、MoE、KV cache 到底是什么？ |
| [训练](./training.md) | 预训练、SFT、RLHF/DPO/RLVR 各自在做什么？ |
| [推理与部署](./inference.md) | 为什么首 token 慢？KV cache 占多少显存？量化/投机解码怎么选？ |
| [应用：RAG 与 Agent](./applications.md) | 怎么把模型接到知识库和工具上？prompt injection 怎么防？ |
| [评测](./evaluation.md) | benchmark 怎么选？LLM-as-judge 有什么偏差？ |

## 建议阅读顺序

- **想理解模型本身**：Tokenizer → Transformer → 训练 → 推理。
- **想做应用**：Transformer（基础）→ 应用 → 评测。
- **想做部署/Infra**：Transformer（KV cache）→ 推理 → 评测。
- **想做数据/后训练**：训练 → 评测 → 应用（看真实失败案例）。

## 先记住的十个事实

1. LLM 的基本目标是**下一个 token 的预测**；后训练改变的是“怎么回答”，不是底层语言建模能力。
2. **Token 不是字/词**。同一段文本在不同 tokenizer 下的 token 数可能差很多。
3. 注意力的计算是 `O(n²)`，长上下文的主要成本在 **KV cache**，不只是算力。
4. **Prefill 是计算密集型，decode 是显存带宽密集型**；优化手段完全不同。
5. **MoE 不是“更大的稠密模型”**：总参数大，但每个 token 只激活一部分专家。
6. **量化不是免费午餐**：权重、激活、KV cache 量化对精度的影响不同。
7. **RAG 的瓶颈通常在检索和切块**，不是生成模型。
8. **Agent 的瓶颈通常在工具设计和错误恢复**，不是 prompt 写得好不好。
9. **Benchmark 会饱和、会被污染、会被“应试”**；线上任务评测更重要。
10. **Prompt injection 是应用层安全问题**，不能只靠“更强的模型”解决。

## 2026 年的几个工程趋势

这些是方向，不是具体产品结论：

- **长上下文**：128k 起步，部分场景到百万级；KV cache 压缩、分页、前缀复用成为重点。
- **MoE 稀疏化**：用总参数换容量，用激活参数控成本；专家并行和负载均衡是难点。
- **推理模型**：用更多 test-time compute 换准确率；长 CoT、过程奖励、可验证奖励。
- **Agent 化**：工具调用、MCP、沙箱、权限控制、可观测性。
- **推理优化**：FP8/INT4、投机解码、连续批处理、prefill/decode 分离。
- **评测工程化**：从“刷榜”转向任务成功率、成本、延迟、安全回归。

## 本级目录 {#directory-index}

### 本级文章 {#directory-articles}

- [Tokenizer](./tokenization.md)
- [Transformer](./transformer.md)
- [训练](./training.md)
- [推理与部署](./inference.md)
- [应用：RAG 与 Agent](./applications.md)
- [评测](./evaluation.md)

返回[上一级：知识库索引](./../README.md)。
