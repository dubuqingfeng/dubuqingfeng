---
title: "推理与部署"
slug: "/wiki/llm/inference/"
description: "Prefill/decode、KV cache、采样、连续批处理、量化、投机解码、并行策略和 LLM 服务指标。"
---

# 推理与部署

训练决定模型“能做什么”，推理决定“用起来多快、多贵、多稳”。

一句话：

> Prefill 是计算密集型，decode 是显存带宽密集型；LLM 服务的大部分优化都在围绕这两件事。

---

## 1. 两阶段：Prefill 与 Decode

### Prefill

- 一次处理整个 prompt；
- 计算所有位置的 Q/K/V；
- 填充 KV cache；
- 输出第一个 token。

指标：**TTFT**（Time To First Token）。

### Decode

- 每次生成一个 token；
- 只算新 token 的 Q；
- 读取历史 KV cache；
- 采样下一个 token。

指标：**TPOT**（Time Per Output Token）或 **ITL**（Inter-Token Latency）。

```text
总延迟 ≈ TTFT + 输出 token 数 × TPOT
吞吐 ≈ 并发请求数 × 输出 token 数 / 时间
```

Prefill 吃算力，decode 吃显存带宽。两者优化手段不同，所以有 **prefill/decode 分离** 的部署架构。

---

## 2. 采样

模型输出 logits，采样决定下一个 token。

| 方法 | 作用 |
|---|---|
| greedy | 取最大概率，确定但单调 |
| temperature | `logits / T`，T 高更随机 |
| top-k | 只在前 k 个 token 里采样 |
| top-p / nucleus | 累积概率到 p 的集合里采样 |
| min-p | 低于最大概率一定比例的 token 丢弃 |
| repetition penalty | 惩罚重复 token |
| beam search | 保留多条候选，翻译/结构化任务常用 |
| constrained decoding | 用语法/JSON schema 限制输出 |

温度不是“创造力开关”：它改变分布，但不改变模型知道什么。

---

## 3. KV cache

自回归生成复用历史 K/V：

```text
KV cache =
    2 × L × H_kv × d_head × seq_len × batch × bytes
```

例子：`L=32`, `H_kv=8`（GQA）, `d_head=128`, `seq=8192`, `batch=1`, FP16：

```text
2 × 32 × 8 × 128 × 8192 × 2 ≈ 1 GB
```

同样的 MHA `H_kv=32` 是 4 GB。

优化：

- **PagedAttention**：像操作系统分页一样管理 KV，减少碎片。
- **Prefix caching**：相同 system prompt/前缀复用 KV。
- **KV 量化**：FP8/INT8，降低显存。
- **淘汰/压缩**：只保留重要 token 的 KV。
- **GQA/MQA**：从结构上减少 KV 头数。

---

## 4. 批处理

### 静态批处理

凑齐一批请求一起跑，等待最慢的请求；GPU 利用率低。

### 连续批处理（continuous batching）

请求完成就立刻换出新请求，不用等整批结束。vLLM、TensorRT-LLM、SGLang 都用这类调度。

好处：

- 提高吞吐；
- 降低排队延迟；
- 适合长短请求混合。

代价：

- 调度复杂；
- KV cache 管理复杂；
- 公平性和超时更难。

---

## 5. 量化

| 类型 | 说明 | 常见方法 |
|---|---|---|
| 权重量化 | 权重 INT8/INT4，激活 FP16 | GPTQ、AWQ |
| 权重+激活 | W8A8、FP8 | SmoothQuant、FP8 |
| KV cache 量化 | KV 存 FP8/INT8 | 按 channel/token |
| 混合精度 | 关键层保留高精度 | 分层策略 |

注意：

- 量化会改变输出分布，数学/代码/长上下文更敏感；
- 需要在自己的评测集上验证，不只看 perplexity；
- 4-bit 权重 + FP16 激活（W4A16）是常见折中；
- 量化后的 kernel 支持很关键，不是“存成 INT4”就会快。

---

## 6. 投机解码

用小模型/额外头先“猜”多个 token，再用大模型一次验证：

```text
draft 模型生成 k 个 token
目标模型并行打分
接受最长匹配前缀
拒绝后从分歧处重新采样
```

收益取决于**接受率**：

- 接受率高 → 接近 k 倍加速；
- 接受率低 → 额外开销。

变体：

- **Medusa**：多个解码头并行预测；
- **EAGLE**：用隐藏状态做 draft；
- **lookahead decoding**：利用 Jacobi 迭代；
- **self-speculative**：跳过部分层。

投机解码不改变模型输出分布（严格实现下），但会增加显存和实现复杂度。

---

## 7. 并行与部署架构

| 策略 | 切什么 | 适用 |
|---|---|---|
| 张量并行（TP） | 单层矩阵 | 单机多卡，低延迟 |
| 流水线并行（PP） | 层 | 多机，大模型 |
| 专家并行（EP） | MoE 专家 | MoE 服务 |
| 数据并行（DP） | 副本 | 提高吞吐 |

**Prefill/decode 分离**：

- Prefill 节点算力强；
- Decode 节点显存带宽高；
- KV cache 通过高速网络传输；
- 适合长 prompt + 高并发。

---

## 8. 显存估算

```text
总显存 ≈ 权重 + KV cache + 激活/临时 buffer + 框架开销
```

例子：7B 模型

| 精度 | 权重 |
|---|---|
| FP16/BF16 | ~14 GB |
| FP8 | ~7 GB |
| INT4 | ~3.5 GB |

再加 KV cache（见上）和并发 batch。长上下文、高并发时，KV cache 可能超过权重。

---

## 9. 服务指标

- **TTFT**：首 token 延迟。
- **TPOT/ITL**：每 token 延迟。
- **吞吐**：tokens/s，或 requests/s。
- **并发**：同时处理的请求数。
- **成本**：每百万 token 的 GPU 成本。
- **可用性**：错误率、超时、限流。
- **公平性**：长短请求、优先级。

优化目标不是“最快”，而是**在 SLA 下成本最低**。

---

## 10. 常见服务栈

- **vLLM**：PagedAttention、连续批处理，生态广。
- **TensorRT-LLM**：NVIDIA 深度优化，编译/kernel 强。
- **SGLang**：结构化生成、前缀复用、调度优化。
- **TGI**：Hugging Face 生态。
- **llama.cpp**：CPU/边缘、量化。
- **Ollama**：本地开发体验。

选型看：

- 模型支持；
- 量化/kernel；
- 多卡/多机；
- 结构化输出；
- 可观测性；
- 许可和运维成本。

---

## 11. 可靠性

- 超时、重试、熔断；
- 限流和配额；
- 多模型 fallback；
- 结果缓存（相同 prompt/前缀）；
- 流式输出与断线恢复；
- 日志、trace、token 计量；
- 灰度发布和回滚。

---

## 12. 参考

- Kwon et al., *PagedAttention / vLLM*, 2023.
- Leviathan et al., *Fast Inference from Transformers via Speculative Decoding*, 2022.
- Chen et al., *Accelerating Large Language Model Decoding with Speculative Sampling*, 2023.
- Frantar et al., *GPTQ*, 2022.
- Lin et al., *AWQ*, 2023.
- Xiao et al., *SmoothQuant*, 2022.
- NVIDIA TensorRT-LLM 文档.
- SGLang 文档.
