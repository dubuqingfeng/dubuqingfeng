---
title: "门限签名"
slug: "/wiki/blockchain/elliptic-curve/threshold/contents/"
---

# 门限签名

门限签名（threshold signature）解决的是：

> 把一把私钥拆成 `n` 份，任意 `t` 份可以签名，少于 `t` 份不能。

它和多签（multisig）不同：

- **多签**：链上出现多个独立签名/公钥。
- **门限签名**：链上只出现一个签名/公钥，和单签无法区分。

## 方案对比

| 方案 | 底层签名 | 是否需要配对 | 典型交互 | 常见实现 |
|---|---|---|---|---|
| FROST | Schnorr | 否 | 2 轮 + DKG | `frost-secp256k1`、`frost-ed25519` |
| GG20 / CGGMP21 | ECDSA | 否 | 预处理 + 在线轮 | 机构托管、MPC 钱包 |
| BLS threshold | BLS | 是 | DKG + 聚合 | 共识、随机信标 |
| MuSig2 | Schnorr | 否 | 2 轮 | 多签，不是门限 |

注意：MuSig2 是 **n-of-n 多签聚合**，不是 t-of-n 门限；FROST 才是门限。

## 关键概念

### Shamir 秘密共享

把秘密 `s` 拆成多项式：

```text
f(X) = s + a₁X + a₂X² + … + a_{t−1}X^{t−1}
份额 sᵢ = f(i)
```

任意 `t` 个份额可以插值出 `f(0) = s`；少于 `t` 个得不到任何信息。

### DKG

分布式密钥生成（DKG）让参与者共同生成密钥，不需要可信 dealer：

- 每个参与者贡献一个多项式；
- 用 Feldman/Pedersen VSS 验证份额；
- 聚合出群公钥和各自份额；
- 处理投诉和恶意参与者。

### 签名轮次

门限签名通常有：

1. **Keygen / DKG**：生成份额和群公钥。
2. **Nonce 承诺**：参与者广播 nonce 承诺。
3. **部分签名**：用份额计算部分签名。
4. **聚合**：聚合成最终签名。

Nonce 承诺不能重用，否则可能泄露份额。

## 区块链里的用途

- **机构托管**：交易所、基金、财库。
- **跨链桥**：验证者/守护者共同签名。
- **钱包恢复**：社交恢复、分片备份。
- **验证者/共识**：BLS 门限签名。
- **Bitcoin Taproot**：FROST/MuSig2 让多签看起来像单签。

## 常见坑

1. **把多签当门限**：链上多签会暴露多个公钥和签名，隐私和手续费不同。
2. **Nonce 复用**：FROST/ECDSA 门限都对 nonce 复用极其敏感。
3. **DKG 不验证份额**：恶意参与者可以植入错误份额。
4. **参与者集合不绑定**：签名会话要绑定消息、参与者、轮次。
5. **实现复杂**：Paillier、范围证明、承诺、网络重试都容易出错。

## 分篇阅读

- [FROST](./frost.md)：Schnorr 门限签名，Taproot 友好。
- [GG20 / CGGMP21](./gg20.md)：ECDSA 门限签名，机构托管常用。

BLS 门限签名在 [BLS](../signature/bls.md) 里已经覆盖，本文不重复。

## 本级目录 {#directory-index}

### 本级文章 {#directory-articles}

- [FROST](./frost.md)
- [GG20 / CGGMP21](./gg20.md)

返回[上一级：椭圆曲线密码学](./../README.md)。
