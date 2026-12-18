---
title: "KZG 承诺"
slug: "/wiki/blockchain/elliptic-curve/zk/kzg/"
description: "KZG 多项式承诺的 setup、commit、open、verify、批量证明、可信设置，以及以太坊 EIP-4844 中的用法。"
---

# KZG 承诺

KZG（Kate–Zaverucha–Goldberg）是配对曲线上的多项式承诺：

> 对多项式 `p` 做一个 48 B 的承诺；之后可以证明 `p(z) = y`，证明也是 48 B。

以太坊 EIP-4844（Proto-Danksharding）用 KZG 承诺 blob 数据，是它最重要的区块链应用。

---

## 1. 可信设置

选择一个秘密 `τ`，生成：

```text
G₁, τG₁, τ²G₁, …, τᵈG₁
G₂, τG₂
```

`τ` 必须被销毁（toxic waste）。如果任何人知道 `τ`，就能伪造证明。

这就是 KZG 的代价：**需要可信设置**。以太坊的 KZG ceremony 通过多方计算生成这些参数，只要有一个参与者诚实销毁 `τ`，设置就是安全的。

---

## 2. 承诺

多项式：

```text
p(X) = a₀ + a₁X + … + a_dXᵈ
```

承诺：

```text
C = p(τ)·G₁
```

用 setup 中的 `τⁱG₁` 线性组合：

```text
C = Σ aᵢ·(τⁱG₁)
```

承诺是一个 G₁ 点，压缩后 48 B。

---

## 3. 打开与验证

要证明 `p(z) = y`：

构造商多项式：

```text
q(X) = (p(X) − y) / (X − z)
```

因为 `p(z) = y`，所以 `q` 是多项式。

证明：

```text
π = q(τ)·G₁
```

验证：

```text
e(C − y·G₁, G₂) == e(π, τG₂ − z·G₂)
```

正确性来自：

```text
C − yG₁ = (p(τ) − y)G₁ = q(τ)(τ − z)G₁
π = q(τ)G₁
```

两边配对都等于 `q(τ)(τ − z)·e(G₁, G₂)`。

---

## 4. 批量与多点

KZG 可以批量打开多个点：

- 用随机挑战把多个求值合并成一个多项式；
- 生成一个聚合证明；
- 验证一次配对。

以太坊的 blob 场景会批量验证多个承诺/证明。

---

## 5. 以太坊 EIP-4844

EIP-4844 引入 blob 交易：

- blob 数据不进入 EVM 执行，只用于数据可用性；
- 每个 blob 有 KZG 承诺；
- 承诺 48 B，证明 48 B；
- 版本化哈希：

```text
versioned_hash = 0x01 || sha256(commitment)[1:]
```

- 点求值预编译（`0x0a`）验证 `p(z) = y`。

好处：

- rollup 把数据放到 blob，比 calldata 便宜；
- 数据可用性由 KZG 承诺保证；
- 后续 Danksharding 用数据可用性采样（DAS）。

---

## 6. 安全要点

- **可信设置**：`τ` 必须销毁；ceremony 要可验证。
- **q-SDH 假设**：KZG 的绑定性依赖配对群上的 q-SDH 类假设。
- **Fiat-Shamir**：非交互证明的挑战要绑定承诺、点、值、上下文。
- **子群检查**：配对曲线点要在正确子群。
- **批量验证**：随机线性组合要不可预测。
- **量子**：配对会被 Shor 打破；KZG 不是后量子方案。

---

## 7. KZG vs Pedersen vs IPA

| | Pedersen | KZG | IPA |
|---|---|---|---|
| 配对 | 否 | 是 | 否 |
| 可信设置 | 不需要 | 需要 | 不需要 |
| 承诺大小 | 32–48 B | 48 B | 32 B |
| 证明大小 | 取决于协议 | 48 B | 对数级 |
| 验证成本 | 低 | 配对 | 中等 |
| 典型用途 | 金额隐藏 | EIP-4844、DA | Halo2、Mina |

---

## 8. 参考

- Kate, Zaverucha, Goldberg, *Constant-Size Commitments to Polynomials and Their Applications*, 2010.
- EIP-4844: Shard Blob Transactions.
- Ethereum KZG ceremony 文档.
- `c-kzg-4844`、`blst` 实现.
- Dan Boneh 的 KZG 讲义.
