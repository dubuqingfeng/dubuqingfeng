---
title: "训练：从预训练到后训练"
slug: "/wiki/llm/training/"
description: "LLM 的数据、预训练目标、Scaling Laws、并行策略、SFT、RLHF/DPO/RLVR 和常见失败模式。"
---

# 训练：从预训练到后训练

一个 LLM 的训练通常分三段：

```text
预训练（pretraining）
  → 监督微调（SFT）
  → 偏好优化 / 强化学习（RLHF、DPO、RLVR）
```

预训练学“语言和世界知识”，SFT 学“怎么听指令”，偏好优化学“怎么更符合人类偏好”。

---

## 1. 数据

预训练数据通常混合：

- 网页文本；
- 代码；
- 数学；
- 书籍/论文；
- 多语言；
- 合成数据；
- 领域数据（法律、医疗、金融）。

关键处理：

1. **去重**：精确去重 + 近似去重（MinHash/SimHash）。
2. **质量过滤**：语言识别、困惑度、规则、分类器。
3. **安全过滤**：PII、毒性、违法内容。
4. **去污染**：从训练集移除评测集/基准题。
5. **配比**：代码/数学/多语言的比例会显著影响能力。
6. **课程**：先短后长、先通用后领域，或按质量分层。

数据质量往往比“多喂一点”更重要。

---

## 2. 预训练目标

标准 next-token prediction：

```text
L = −(1/N)·Σ log p(x_t | x_<t)
```

模型在每个位置预测下一个 token，损失是交叉熵。

训练细节：

- 序列打包（packing）：把多条短文本拼进一个上下文，减少 padding。
- 注意力 mask：packing 时要防止跨样本注意。
- 学习率：warmup + cosine/linear decay。
- 混合精度：BF16/FP16，主权重可能是 FP32。
- 梯度裁剪、权重衰减、z-loss 等稳定性技巧。

---

## 3. Scaling Laws

经验规律：损失随参数 `N`、数据 `D`、算力 `C` 呈幂律下降。

Chinchilla 的关键结论：

```text
计算最优时，训练 token 数约为参数量的 20 倍
C ≈ 6·N·D
```

但“训练最优”不等于“推理最优”：

- 训练算力有限时，按 Chinchilla 配比；
- 如果模型要服务很久，**过度训练**（更多 token、更小模型）可能更划算；
- 推理成本低的小模型，可以通过更多训练数据提升能力。

实际配比还受数据质量、架构、MoE、任务影响。

---

## 4. 并行策略

大模型训练需要多种并行：

| 策略 | 切什么 | 特点 |
|---|---|---|
| 数据并行（DP） | batch | 简单，梯度 all-reduce |
| 张量并行（TP） | 单层矩阵 | 通信频繁，通常节点内 |
| 流水线并行（PP） | 层 | 气泡，需要 micro-batch |
| 序列并行（SP） | 序列维度 | 长上下文常用 |
| 专家并行（EP） | MoE 专家 | 路由通信，负载均衡难 |

显存优化：

- **ZeRO/FSDP**：分片优化器状态、梯度、参数。
- **Activation checkpointing**：用计算换显存。
- **混合精度**：BF16 参数/激活，FP32 主权重。
- **Offload**：把优化器状态放到 CPU/NVMe，速度换容量。

---

## 5. SFT

SFT（Supervised Fine-Tuning）用“指令 → 回答”数据教模型听指令。

数据形态：

```text
<|system|>你是一个助手<|end|>
<|user|>问题<|end|>
<|assistant|>回答<|end|>
```

要点：

- 只对 assistant token 计算 loss；
- 使用和推理一致的 chat template；
- 数据质量 > 数量；
- 覆盖拒答、工具调用、结构化输出、多轮对话；
- 防止过拟合和“模板化回答”。

参数高效微调：

- **LoRA**：低秩适配器，只训练小矩阵；
- **QLoRA**：4-bit 量化基座 + LoRA；
- **全参微调**：效果上限高，成本高。

---

## 6. 偏好优化

### RLHF

1. 用 SFT 模型生成多个回答；
2. 人类标注偏好，训练奖励模型（RM）；
3. 用 PPO 优化策略，同时加 KL 惩罚，防止偏离参考模型太远。

优点：可以直接优化“人类喜欢什么”。
缺点：流程复杂、奖励模型可能被 hack、PPO 不稳定。

### DPO

DPO 直接用偏好对优化策略，不需要显式奖励模型：

```text
L_DPO = −log σ(
    β·log π(y_w)/π_ref(y_w)
  − β·log π(y_l)/π_ref(y_l)
)
```

- `y_w`：偏好回答；`y_l`：被拒回答；
- `π_ref`：参考模型；
- `β`：偏离参考的强度。

优点：简单、稳定、不需要 RL。
缺点：依赖偏好数据质量，可能过度优化。

### RLVR / 可验证奖励

对数学、代码等有标准答案的任务，用**可验证奖励**：

- 答案对不对；
- 单测过不过；
- 格式是否符合。

GRPO 等算法用组内相对优势，减少对 critic 的依赖。推理模型的长 CoT 常用这类训练。

---

## 7. 蒸馏

把大模型的能力迁移到小模型：

- **logit 蒸馏**：匹配 teacher 的输出分布；
- **序列蒸馏**：用 teacher 生成数据，再 SFT；
- **拒绝采样**：只保留 teacher 的优质回答；
- **on-policy 蒸馏**：学生生成，teacher 评分/修正。

蒸馏能显著降低推理成本，但会损失长尾能力和多样性。

---

## 8. 常见失败模式

1. **奖励 hacking**：模型学会骗奖励模型，而不是真正变好。
2. **讨好（sycophancy）**：一味迎合用户，不敢纠错。
3. **灾难性遗忘**：后训练把预训练能力覆盖掉。
4. **数据污染**：评测题进了训练集，分数虚高。
5. **模板过拟合**：只会按固定格式回答。
6. **长度偏置**：偏好优化后回答越来越长。
7. **模式坍塌**：输出多样性下降。
8. **安全对齐税**：过度拒答，正常问题也不答。

---

## 9. 一张表

| 阶段 | 数据 | 目标 | 成本 | 主要风险 |
|---|---|---|---|---|
| 预训练 | 海量无标注文本 | next-token | 最高 | 数据质量、污染 |
| SFT | 指令/对话 | 模仿回答 | 中 | 模板过拟合 |
| RLHF | 偏好对 + RM | 人类偏好 | 高 | 奖励 hacking |
| DPO | 偏好对 | 相对偏好 | 中 | 过度优化 |
| RLVR | 可验证任务 | 正确性 | 高 | 奖励设计 |
| 蒸馏 | teacher 输出 | 能力迁移 | 中 | 长尾损失 |

---

## 10. 参考

- Kaplan et al., *Scaling Laws for Neural Language Models*, 2020.
- Hoffmann et al., *Training Compute-Optimal Large Language Models*, 2022（Chinchilla）.
- Ouyang et al., *Training language models to follow instructions with human feedback*, 2022（InstructGPT）.
- Rafailov et al., *Direct Preference Optimization*, 2023.
- Shao et al., *DeepSeekMath: Pushing the Limits of Mathematical Reasoning in Open Language Models*, 2024（GRPO）.
- Hu et al., *LoRA: Low-Rank Adaptation of Large Language Models*, 2021.
- Dettmers et al., *QLoRA*, 2023.
