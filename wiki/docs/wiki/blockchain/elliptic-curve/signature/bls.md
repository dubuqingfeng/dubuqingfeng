---
title: "BLS 签名"
slug: "/wiki/blockchain/elliptic-curve/signature/bls/"
description: "BLS 签名的配对验证、聚合、BLS12-381 参数、rogue-key 防护，以及 Ethereum 共识层、Filecoin、Chia 的用法。"
---

# BLS 签名

BLS（Boneh–Lynn–Shacham）签名最大的特点是**可聚合**：很多个签名可以压成一个固定大小的签名。Ethereum 共识层、Filecoin、Chia、Dfinity 都用它。

一句话：

> 签名是曲线上的一个点，验证用配对；聚合就是把点相加。

---

## 1. 配对与群

BLS 需要**配对友好曲线**，常见的是 BLS12-381。

配对是一个双线性映射：

```text
e: G₁ × G₂ → G_T
```

双线性：

```text
e(aP, bQ) = e(P, Q)^{a·b}
```

BLS12-381 的参数大致是：

```text
基础域：381-bit 素数 p
群阶：255-bit 素数 r
G₁：48 B（压缩）
G₂：96 B（压缩）
安全性：约 128-bit
```

为什么叫 381：基础域大约 381 bit；群阶大约 255 bit。

---

## 2. 密钥与签名

私钥：

```text
sk = x ← [1, r−1]
```

公钥放在 G₁：

```text
pk = x·G₁        # 48 B
```

签名放在 G₂：

```text
σ = x·H(m)       # 96 B
```

其中 `H` 是 **hash-to-curve**，把消息映射到 G₂ 上的点。

验证：

```text
e(pk, H(m)) == e(G₁, σ)
```

正确性：

```text
e(pk, H(m)) = e(xG₁, H(m)) = e(G₁, H(m))^x
e(G₁, σ)    = e(G₁, xH(m)) = e(G₁, H(m))^x
```

两边相等。

也可以把公钥放 G₂、签名放 G₁，验证方程相应调整；Ethereum 共识层用“公钥 G₁、签名 G₂”。

---

## 3. 聚合签名

### 同一消息

多个签名者对同一个消息 `m` 签名：

```text
σ_agg = σ₁ + σ₂ + … + σₙ
pk_agg = pk₁ + pk₂ + … + pkₙ
```

验证：

```text
e(pk_agg, H(m)) == e(G₁, σ_agg)
```

聚合签名还是 96 B，和单个签名一样大。

### 不同消息

每个签名者签不同消息 `mᵢ`：

```text
σ_agg = Σ σᵢ
```

验证：

```text
e(G₁, σ_agg) == Π e(pkᵢ, H(mᵢ))
```

这叫 **aggregate verification**，需要计算多个配对。

---

## 4. rogue-key 攻击

如果直接把公钥相加：

```text
pk_agg = pk₁ + pk₂
```

攻击者可以选：

```text
pk₂ = X − pk₁
```

让 `pk_agg = X`，从而伪造聚合签名。这叫 **rogue-key attack**。

防护方式：

1. **Proof of Possession（PoP）**：每个签名者证明自己知道对应私钥。
2. **系数化聚合**：`pk_agg = Σ aᵢ·pkᵢ`，`aᵢ = H(pk₁, …, pkₙ, pkᵢ)`。
3. **不同消息**：让每个签名者签不同消息，攻击者难以抵消。

Ethereum 共识层用 BLS 聚合 attestation，协议里对验证者注册和签名域有严格规定。

---

## 5. 子群检查

BLS12-381 的 G₁/G₂ 有 cofactor，曲线上存在不属于正确子群的点。

验证者必须：

- 检查点编码合法；
- 检查点在曲线上；
- 检查点属于正确的素数阶子群（subgroup check）；
- 拒绝无穷远点（除非协议允许）。

否则可能遭受小阶点攻击或伪造。

---

## 6. hash-to-curve

BLS 的 `H(m)` 不是普通哈希，而是 **hash-to-curve**：

1. 用 `expand_message_xmd`（SHA-256/SHAKE）扩展消息；
2. 映射到曲线；
3. 清除 cofactor，落到正确子群。

标准：RFC 9380。

域分离很重要：不同协议用不同 `DST`（domain separation tag），防止签名跨协议重放。

---

## 7. 区块链里的 BLS

### Ethereum 共识层

- 验证者用 BLS12-381 签名 attestation 和 block。
- 公钥 48 B，签名 96 B。
- 聚合签名让每个区块可以携带成百上千个验证者的签名。
- 聚合者在共识层做配对验证。

### Filecoin

- 用 BLS12-381 做签名，支持聚合。
- 存储证明里也大量使用配对和 BLS。

### Chia

- 用 BLS12-381 做签名和聚合。
- 图谱证明（Proof of Space）之外的签名部分。

### Dfinity / ICP

- 用 BLS 做门限签名和共识。

### Ethereum 执行层

- BN254（alt_bn128）的配对预编译（`0x06`、`0x07`、`0x08`）主要用于 zkSNARK，不是 BLS 签名。
- BLS12-381 预编译（EIP-2537）是提案，落地状态以主网为准。

---

## 8. BLS vs ECDSA/Schnorr

| | ECDSA | Schnorr | BLS |
|---|---|---|---|
| 配对 | 不需要 | 不需要 | 需要 |
| 聚合 | 否 | MuSig2/FROST | 原生 |
| 聚合签名大小 | 随人数增长 | 固定（MuSig2） | 固定 96 B |
| 验证成本 | 低 | 低 | 高（配对） |
| 多签交互 | 复杂 | 两轮 | 聚合者简单 |
| 典型场景 | 交易签名 | Taproot | 共识聚合 |

BLS 的代价是配对运算慢、实现复杂、子群检查容易出错；优势是聚合后签名大小恒定。

---

## 9. 安全清单

- [ ] 使用标准 BLS12-381 参数和 RFC 9380 hash-to-curve。
- [ ] 严格检查点编码、曲线成员关系、子群归属。
- [ ] 聚合前做 rogue-key 防护（PoP 或系数化）。
- [ ] 不同消息聚合时，验证所有消息和公钥的配对乘积。
- [ ] 域分离：不同协议用不同 DST。
- [ ] 防侧信道：配对和标量乘法常数时间。
- [ ] 量子迁移：BLS 也会被 Shor 打破；共识层需要规划 PQC 签名迁移。

---

## 10. 参考

- Boneh, Lynn, Shacham, *Short Signatures from the Weil Pairing*, 2001.
- RFC 9380: Hashing to Elliptic Curves.
- BLS12-381 specification（zkcrypto / IETF draft）.
- Ethereum consensus specs: BLS signatures.
- EIP-2537: BLS12-381 precompiles（提案）.
- EIP-196/197: BN254 pairing precompiles.
