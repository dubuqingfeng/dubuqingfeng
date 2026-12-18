---
title: "椭圆曲线密码学"
slug: "/wiki/blockchain/elliptic-curve/contents/"
---

# 椭圆曲线密码学

区块链里的椭圆曲线主要做四件事：

1. **签名**：证明“这笔交易/这个区块是我授权的”。
2. **密钥交换**：协商共享密钥（ECDH/ECIES）。
3. **承诺与零知识**：Pedersen 承诺、KZG、递归证明。
4. **地址派生**：公钥经过哈希/编码变成地址。

本目录按用途拆分：**签名**、**密钥交换**、**门限签名**、**零知识**，曲线参数单独放。同一个算法可以换曲线，同一条曲线也可以承载不同算法。

## 算法地图

| 签名算法 | 常见曲线 | 签名大小 | 是否可聚合 | 典型链 |
|---|---|---|---|---|
| ECDSA | secp256k1、P-256 | 64 B（+1 B recovery id） | 否 | Bitcoin、Ethereum、Cosmos |
| EdDSA | Ed25519 | 64 B | 否 | Solana、Sui、Aptos、Cardano |
| Schnorr | secp256k1 | 64 B | MuSig2 / FROST | Bitcoin Taproot、Lightning |
| BLS | BLS12-381 | 96 B（G2） | 是 | Ethereum 共识层、Filecoin、Chia |

这四类不是互斥的“链的属性”，而是**签名方案**：

- ECDSA 可以跑在 secp256k1 或 P-256 上；
- EdDSA 通常跑在 Ed25519 上；
- Schnorr 可以跑在 secp256k1 上，也可以有 Ed25519 风格的变体；
- BLS 需要配对友好曲线，常用 BLS12-381。

## 其他用途

| 用途 | 方案 | 目录 |
|---|---|---|
| 密钥交换 | ECDH、ECDHE、ECIES、HPKE | `key-exchange/` |
| 门限签名 | FROST、GG20/CGGMP21、BLS threshold | `threshold/` |
| 承诺与零知识 | Pedersen、KZG、IPA、Bulletproofs | `zk/` |

## 子目录

### 签名 {#signatures}

- [签名总览：ECDSA、EdDSA、Schnorr、BLS](./signature/README.md)
- [ECDSA](./signature/ecdsa.md)
- [EdDSA / Ed25519](./signature/eddsa.md)
- [Schnorr / BIP-340](./signature/schnorr.md)
- [BLS](./signature/bls.md)

### 密钥交换 {#key-exchange}

- [密钥交换总览](./key-exchange/README.md)
- [ECDH](./key-exchange/ecdh.md)
- [ECIES 与 HPKE](./key-exchange/ecies.md)

### 门限签名 {#threshold}

- [门限签名总览](./threshold/README.md)
- [FROST](./threshold/frost.md)
- [GG20 / CGGMP21](./threshold/gg20.md)

### 零知识 {#zk}

- [椭圆曲线与零知识总览](./zk/README.md)
- [Pedersen 承诺](./zk/pedersen.md)
- [KZG 承诺](./zk/kzg.md)

### 曲线 {#curves}

- [曲线参数与用途对照](./curves/README.md)

## 建议阅读顺序

- **Bitcoin / Ethereum**：先读 [ECDSA](./signature/ecdsa.md)，再读 [Schnorr](./signature/schnorr.md)（Taproot），最后读 [BLS](./signature/bls.md)（共识层聚合签名）。
- **Solana / Sui / Aptos**：先读 [EdDSA](./signature/eddsa.md)，再对照 [曲线](./curves/README.md) 看 Ed25519 的参数和编码。
- **共识层 / DA / 存储**：直接读 [BLS](./signature/bls.md)，重点看聚合签名和 rogue-key 防护；再读 [KZG](./zk/kzg.md) 看 EIP-4844。
- **钱包 / 账户抽象**：读 [ECDSA](./signature/ecdsa.md) 的 recoverable 签名和 P-256 部分，再读 [EdDSA](./signature/eddsa.md) 的确定性 nonce。
- **P2P / 加密通信**：读 [ECDH](./key-exchange/ecdh.md) 和 [ECIES/HPKE](./key-exchange/ecies.md)，重点看认证、无效曲线攻击和 KDF。
- **托管 / 多签 / 桥**：读 [门限签名总览](./threshold/README.md)，再按签名类型选 [FROST](./threshold/frost.md) 或 [GG20](./threshold/gg20.md)。
- **隐私 / 证明**：读 [Pedersen](./zk/pedersen.md) 和 [KZG](./zk/kzg.md)，区分“金额隐藏”和“多项式承诺”。

## 和 PQC 的关系

椭圆曲线签名在量子计算机面前会被 Shor 算法打破。后量子迁移的签名标准是 ML-DSA、SLH-DSA，以及仍在制定中的 FN-DSA。相关笔记放在安全目录：

- [后量子密码学：从量子威胁到 ML-DSA](../../security/pqc/post-quantum-cryptography.md)
- [Falcon 与 FN-DSA](../../security/pqc/falcon.md)

本目录只讨论**经典椭圆曲线**；PQC 的格、哈希签名不放在这里。

## 本级目录 {#directory-index}

### 子目录 {#directory-children}

- [签名](./signature/README.md)
- [密钥交换](./key-exchange/README.md)
- [门限签名](./threshold/README.md)
- [零知识](./zk/README.md)
- [曲线](./curves/README.md)

返回[上一级：区块链](./../README.md)。
