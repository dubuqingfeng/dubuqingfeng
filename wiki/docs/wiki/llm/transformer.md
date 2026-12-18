---
title: "Transformer"
slug: "/wiki/llm/transformer/"
description: "Decoder-only Transformer 的注意力、RoPE、RMSNorm、SwiGLU、GQA、MoE、参数估算和 KV cache。"
---

# Transformer

主流 LLM 都是 **decoder-only Transformer**：把 token 序列映射成下一个 token 的概率分布。

一句话：

> 每一层都在做“看前面的 token（attention）+ 逐个 token 变换（FFN）”，残差连接把信息一路带下去。

---

## 1. 整体结构

```text
token ids
  → embedding
  → N × Transformer block
       ├─ RMSNorm → self-attention → residual
       └─ RMSNorm → FFN/MoE     → residual
  → final norm
  → LM head
  → logits
```

一个 block：

```text
u = h + Attn(Norm(h))
h' = u + FFN(Norm(u))
```

- **Pre-norm**：先 Norm 再进子层，训练更稳定。
- **Residual**：给梯度一条直通路，也让信息可以“跳过”某些层。
- **Causal mask**：第 `t` 个 token 只能看 `≤ t` 的位置。

---

## 2. 注意力

输入 `h ∈ R^{n×d}`，`n` 是序列长度，`d` 是模型维度。

投影：

```text
Q = h·W_Q
K = h·W_K
V = h·W_V
```

分成 `H` 个头，每个头维度 `d_head = d/H`：

```text
Attention(Q, K, V) =
    softmax( Q·Kᵀ / sqrt(d_head) + mask ) · V
```

- `Q·Kᵀ`：每个位置对前面位置的“相关性”。
- `sqrt(d_head)`：防止点积过大导致 softmax 饱和。
- `mask`：未来位置设为 `−∞`。
- `·V`：按权重加权聚合信息。

多头把不同子空间的关系拼起来：

```text
head_i = Attention(Q_i, K_i, V_i)
output = Concat(head_1, …, head_H)·W_O
```

### 复杂度

```text
注意力计算：O(n²·d)
FFN：       O(n·d²)
```

短序列时 FFN 占主导；长上下文时注意力占比上升。

---

## 3. GQA / MQA

标准多头注意力（MHA）每个头都有独立的 K、V。

推理时 KV cache 很大，于是有：

- **MQA**：所有 query 头共享一组 K/V。
- **GQA**：把 query 头分组，每组共享一组 K/V。

```text
H_q = query 头数
H_kv = KV 头数
H_kv < H_q
```

GQA 把 KV cache 降低到 `H_kv/H_q`，对长上下文和吞吐非常关键。

---

## 4. 位置编码：RoPE

Attention 本身对顺序不敏感，需要位置信息。

RoPE（Rotary Position Embedding）把 Q/K 按位置旋转：

```text
q_m = R_m·q
k_n = R_n·k
q_mᵀ·k_n 只依赖 (m − n)
```

直觉：旋转角度随位置变化，点积自然带相对位置。

工程点：

- RoPE base frequency 影响长上下文外推；
- 常见扩展方法：NTK-aware、YaRN、位置插值；
- 长上下文不是“改个参数”就行，还要数据和评测。

---

## 5. FFN 与 SwiGLU

Transformer 的 FFN 通常是：

```text
FFN(x) = W_down · activation(W_up·x)
```

Llama 系常用 SwiGLU：

```text
FFN(x) = ( SiLU(x·W_gate) ⊙ (x·W_up) ) · W_down
```

- `W_gate`、`W_up`：把维度从 `d` 升到 `d_ff`；
- `W_down`：降回 `d`；
- `⊙`：逐元素乘。

`d_ff` 通常是 `d` 的 2.5–4 倍。SwiGLU 有三个矩阵，所以 `d_ff` 会相应调小。

---

## 6. 参数估算

稠密模型每层大约：

```text
attention: 4·d²        # Q, K, V, O
FFN:       3·d·d_ff    # SwiGLU
```

如果 `d_ff ≈ 4d`，每层约 `16d²`；如果 `d_ff ≈ 8/3 d`，每层约 `12d²`。

总参数粗略：

```text
params ≈ 12·L·d² + V·d
```

`L` 是层数，`V` 是词表大小。

例子：`d=4096`, `L=32`, `V=128k`：

```text
12 × 32 × 4096² ≈ 6.4B
embeddings ≈ 128k × 4096 ≈ 0.5B
合计约 7B
```

实际还要看 GQA、bias、MoE、tie weights 等。

---

## 7. MoE

MoE（Mixture of Experts）把 FFN 换成多个“专家”，每个 token 只激活其中几个：

```text
router = softmax(x·W_r)
topk = 选分数最高的 k 个专家
y = Σ softmax(score_i)·Expert_i(x)
```

关键指标：

- **总参数**：所有专家加起来，决定容量和显存。
- **激活参数**：每个 token 实际用的专家，决定计算量。
- **专家并行**：专家分布在不同 GPU 上，通信是瓶颈。
- **负载均衡**：防止所有 token 挤到少数专家。
- **容量因子**：每个专家最多处理多少 token，溢出会 drop 或 reroute。

MoE 的吸引力：

```text
总参数很大（容量高），但每 token 计算量接近小模型（成本低）
```

代价：

- 显存占用大；
- 路由和通信复杂；
- 负载不均衡会浪费算力；
- 微调/量化更麻烦。

---

## 8. 训练 vs 推理

### 训练

- 输入完整序列，并行计算所有位置；
- 用 teacher forcing，目标是下一个 token；
- 需要保存激活值做反向传播。

### 推理

分两段：

1. **Prefill**：一次处理整个 prompt，计算所有位置的 Q/K/V，填充 KV cache。
2. **Decode**：每次生成一个 token，只算新 token 的 Q，读取 KV cache。

```text
prefill：计算密集（大矩阵乘）
decode： 显存带宽密集（读 KV cache 和权重）
```

这就是为什么首 token 延迟（TTFT）和每 token 延迟（TPOT）要分开看。

---

## 9. KV cache

自回归生成时，前面 token 的 K/V 可以复用：

```text
KV cache 大小 =
    2 × L × H_kv × d_head × seq_len × batch × bytes
```

例子：`L=32`, `H_kv=32`, `d_head=128`, `seq=4096`, `batch=1`, FP16：

```text
2 × 32 × 32 × 128 × 4096 × 2 ≈ 2 GB
```

如果用 GQA `H_kv=8`，降到约 0.5 GB；8k 上下文再翻倍。

这还没算：

- 模型权重（7B FP16 ≈ 14 GB）；
- 激活值、临时 buffer；
- 多 batch、多并发。

长上下文服务的显存瓶颈通常不是权重，而是 KV cache。

---

## 10. 长上下文与注意力变体

- **FlashAttention**：不改变数学，减少显存读写，训练/推理都常用。
- **滑动窗口**：只关注最近 `w` 个 token，成本从 `O(n²)` 降到 `O(n·w)`。
- **稀疏/块状注意力**：按模式跳过低权重区域。
- **线性注意力/状态空间模型**：用循环状态替代完整 KV cache，但表达力和工程成熟度不同。
- **KV cache 压缩**：量化、淘汰、共享、分页。

长上下文的能力不只取决于结构，还取决于训练数据里是否有长距离依赖。

---

## 11. 输出层

最后：

```text
logits = h·W_lm
probs = softmax(logits / T)
```

- `T` 是温度；`T→0` 接近贪心。
- 采样策略见 [推理与部署](./inference.md)。
- 词表越大，输出层矩阵越大；常与 embedding 共享权重。

---

## 12. 参考

- Vaswani et al., *Attention Is All You Need*, 2017.
- Su et al., *RoFormer: Enhanced Transformer with Rotary Position Embedding*, 2021.
- Shazeer, *Fast Transformer Decoding: One Write-Head is All You Need*, 2019（MQA）.
- Ainslie et al., *GQA: Training Generalized Multi-Query Transformer Models*, 2023.
- Shazeer, *GLU Variants Improve Transformer*, 2020.
- Dao et al., *FlashAttention*, 2022.
- Fedus et al., *Switch Transformers*, 2021（MoE）.
