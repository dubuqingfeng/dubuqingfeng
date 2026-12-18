---
title: "椭圆曲线与零知识"
slug: "/wiki/blockchain/elliptic-curve/zk/contents/"
---

# 椭圆曲线与零知识

椭圆曲线除了签名和密钥交换，还大量用于**承诺**和**零知识证明**：

- **Pedersen 承诺**：隐藏金额、余额、票据；
- **KZG 承诺**：以太坊 EIP-4844 blob、数据可用性；
- **IPA / Bulletproofs**：范围证明、 confidential transactions；
- **配对**：zkSNARK 的验证。

这类用途和“签名”不同：它们不是证明“谁授权”，而是证明“某个值满足某个关系”，同时不泄露值本身。

## 一张表

| 方案 | 需要配对 | 承诺大小 | 证明大小 | 可信设置 | 典型用途 |
|---|---|---|---|---|---|
| Pedersen | 否 | 32–48 B | 取决于协议 | 不需要 | 金额隐藏、承诺 |
| KZG | 是 | 48 B | 48 B | 需要 | EIP-4844、DA |
| IPA | 否 | 32 B | 对数级 | 不需要 | Halo2、Mina |
| Bulletproofs | 否 | 32–48 B | 对数级 | 不需要 | 范围证明、Monero |

“承诺大小”和“证明大小”取决于曲线和具体协议，表中是常见量级。

## 三类曲线

- **签名曲线**：secp256k1、Ed25519、P-256。
- **配对曲线**：BLS12-381、BN254，用于 KZG、zkSNARK。
- **电路友好曲线**：Pasta、Jubjub、BabyJubjub、Grumpkin，用于递归证明和电路内运算。

不要把“能签名”的曲线拿去做配对，也不要把 BN254 当长期高安全签名曲线。

## 分篇阅读

- [Pedersen 承诺](./pedersen.md)：隐藏金额、同态、Bulletproofs/Monero。
- [KZG 承诺](./kzg.md)：多项式承诺、EIP-4844、可信设置。

## 和 PQC 的关系

Pedersen/KZG 都依赖离散对数或配对，Shor 算法可以破解。后量子承诺和证明是另一个活跃研究方向（哈希承诺、格承诺等），不在本目录展开。

相关笔记：

- [后量子密码学：从量子威胁到 ML-DSA](../../../security/pqc/post-quantum-cryptography.md)

## 本级目录 {#directory-index}

### 本级文章 {#directory-articles}

- [Pedersen 承诺](./pedersen.md)
- [KZG 承诺](./kzg.md)

返回[上一级：椭圆曲线密码学](./../README.md)。
