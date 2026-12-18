---
title: "椭圆曲线密钥交换"
slug: "/wiki/blockchain/elliptic-curve/key-exchange/contents/"
---

# 椭圆曲线密钥交换

签名证明“谁授权”，密钥交换解决“怎么安全地协商一个共享秘密”。区块链里 ECDH 常见于：

- Lightning 的 Noise 握手；
- 钱包、节点、P2P 的加密通信；
- 加密备注、stealth address；
- TLS 1.3 的 `X25519`；
- 门限签名/DKG 的内部安全通道。

## 两条路线

### ECDH

只做“协商共享点”，不直接加密：

```text
S = d_A·Q_B = d_A·d_B·G = d_B·Q_A
K = KDF(S)
```

`K` 怎么用，由上层协议决定。ECDH 本身**不认证**对方，必须配合签名、证书或预共享密钥。

### ECIES

ECDH + KDF + AEAD，是一个完整的公钥加密方案：

```text
R = r·G
S = r·Q
K = KDF(S, context)
c = AEAD(K, m)
输出 = R || c
```

HPKE（RFC 9180）是更标准化的“ECIES 2.0”，把 KEM、KDF、AEAD 分开，适合新协议。

## 对比

| 方案 | 曲线 | 输出 | 是否认证 | 典型用途 |
|---|---|---|---|---|
| ECDH | X25519、secp256k1、P-256 | 共享点/密钥 | 否（需上层） | TLS、Noise、P2P |
| ECDHE | 同上 | 临时共享密钥 | 否（需签名） | TLS 1.3 前向安全 |
| ECIES | secp256k1、P-256 | 密文 | 否（需绑定公钥） | 加密消息、备注 |
| HPKE | X25519、P-256、X448 | 密文 | 可选 | 新协议、钱包 |

## 工程注意

1. **认证**：裸 ECDH 不防中间人；必须绑定身份签名或证书。
2. **无效曲线攻击**：验证对方公钥在正确曲线上、属于正确子群。
3. **cofactor**：X25519 有 cofactor 8，必须检查全零输出。
4. **KDF**：共享点不能直接当密钥；用 HKDF 并加协议上下文。
5. **nonce/临时密钥**：ECDH 的临时私钥必须一次性；复用会泄露。
6. **量子迁移**：ECDH 会被 Shor 打破；现在主流迁移是混合 `X25519MLKEM768`。

## 分篇阅读

- [ECDH](./ecdh.md)：X25519、secp256k1、无效曲线攻击、Noise/TLS 用法。
- [ECIES 与 HPKE](./ecies.md)：完整公钥加密、KDF/AEAD、协议设计。

## 和 PQC 的关系

ECDH/ECIES 都依赖椭圆曲线离散对数，Shor 算法可以多项式时间破解。后量子密钥建立用 ML-KEM，工程上通常先用混合模式：

- [后量子密码学：从量子威胁到 ML-DSA](../../../security/pqc/post-quantum-cryptography.md)
- [Falcon 与 FN-DSA](../../../security/pqc/falcon.md)

## 本级目录 {#directory-index}

### 本级文章 {#directory-articles}

- [ECDH](./ecdh.md)
- [ECIES 与 HPKE](./ecies.md)

返回[上一级：椭圆曲线密码学](./../README.md)。
