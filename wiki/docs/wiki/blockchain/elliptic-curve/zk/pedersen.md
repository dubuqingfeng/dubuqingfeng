---
title: "Pedersen 承诺"
slug: "/wiki/blockchain/elliptic-curve/zk/pedersen/"
description: "Pedersen 承诺的隐藏性、绑定性、同态性、生成元选择，以及 Monero、Mimblewimble、Bulletproofs 的用法。"
---

# Pedersen 承诺

Pedersen 承诺是最常用的同态承诺：

```text
C = v·G + r·H
```

- `v`：要承诺的值（金额、余额、票据）。
- `r`：盲因子。
- `G, H`：群中两个生成元，且没人知道 `H` 相对于 `G` 的离散对数。

一句话：

> 承诺后不能改值（binding），但别人看不出值是多少（hiding）。

---

## 1. 隐藏性与绑定性

### 隐藏性

给定 `C`，如果 `r` 是均匀随机、且攻击者不知道 `v`，那么 `C` 在群上看起来是随机的。

### 绑定性

如果攻击者能找到两组 `(v, r)` 和 `(v', r')` 使：

```text
v·G + r·H = v'·G + r'·H
```

那么：

```text
(v − v')·G = (r' − r)·H
```

这等价于知道 `H` 相对于 `G` 的离散对数。只要 `H` 的离散对数未知，承诺就是绑定的。

所以 `H` 的生成方式很关键：必须用“nothing-up-my-sleeve”方法，确保没人知道 `log_G(H)`。

---

## 2. 同态性

Pedersen 承诺支持加法：

```text
C₁ + C₂ = (v₁ + v₂)·G + (r₁ + r₂)·H
```

所以可以：

- 把多笔金额承诺相加，得到总额承诺；
- 在不暴露金额的情况下检查“输入 = 输出”；
- 配合范围证明，防止负数/溢出。

这就是 confidential transactions 的基础。

---

## 3. 向量 Pedersen

对向量 `v = (v₁, …, vₙ)`：

```text
C = Σ vᵢ·Gᵢ + r·H
```

用于：

- Bulletproofs 的内积论证；
- 范围证明；
- 多项式/向量承诺的简化版本。

---

## 4. 区块链里的用法

### Monero

- 金额用 Pedersen 承诺隐藏。
- 配合 Bulletproofs 证明金额在合法范围。
- 环签名/CLSAG 隐藏发送方。

### Mimblewimble / Grin

- 交易输入输出用 Pedersen 承诺。
- 同态相加检查余额。
- 范围证明防止负值。

### Bulletproofs

- 范围证明：证明 `v ∈ [0, 2ⁿ)`，不泄露 `v`。
- 用于 confidential transactions、Monero、部分隐私协议。

### 其他

- 隐私投票、密封竞价、承诺-揭示（commit-reveal）。
- 零知识证明中的辅助承诺。

---

## 5. 常见坑

1. **H 的离散对数未知**：如果项目方知道 `log_G(H)`，承诺可被伪造。
2. **盲因子复用**：同一 `r` 承诺不同值会泄露关系。
3. **没有范围证明**：Pedersen 只隐藏值，不证明值合法；负数/溢出会破坏余额检查。
4. **曲线/编码不统一**：不同实现的点编码、生成元不同，承诺不兼容。
5. **把承诺当加密**：承诺不能解密；需要揭示时提供 `(v, r)`。
6. **量子迁移**：Pedersen 依赖离散对数，Shor 可破；后量子承诺要用哈希/格方案。

---

## 6. 代码直觉

```text
# 伪代码
r = random_scalar()
C = v*G + r*H

# 揭示
verify(C == v*G + r*H)
```

生产实现要用经过审计的库：

- Monero/Ristretto 实现；
- secp256k1 库；
- Bulletproofs 库。

---

## 7. 参考

- Pedersen, *Non-Interactive and Information-Theoretic Secure Verifiable Secret Sharing*, 1991.
- Bünz et al., *Bulletproofs: Short Proofs for Confidential Transactions and More*, 2018.
- Monero 文档：Pedersen commitments 与 Bulletproofs.
- Mimblewimble 文档.
