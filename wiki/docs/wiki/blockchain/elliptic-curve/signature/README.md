---
title: "椭圆曲线签名总览"
slug: "/wiki/blockchain/elliptic-curve/signature/contents/"
---

# 椭圆曲线签名总览

区块链里最常见的四类椭圆曲线签名：

- **ECDSA**：Bitcoin（Taproot 之前）、Ethereum、Cosmos。
- **EdDSA / Ed25519**：Solana、Sui、Aptos、Cardano、Stellar。
- **Schnorr / BIP-340**：Bitcoin Taproot、Lightning、MuSig2、FROST。
- **BLS**：Ethereum 共识层、Filecoin、Chia、Dfinity。

它们都在椭圆曲线群上工作，但“怎么把私钥、消息、随机数组合成签名”不同，导致签名大小、聚合能力、确定性和实现风险不同。

## 一张表对比

| | ECDSA | EdDSA | Schnorr | BLS |
|---|---|---|---|---|
| 群 | 素数阶短 Weierstrass | 扭曲 Edwards | 素数阶短 Weierstrass | 配对友好曲线 |
| 常见曲线 | secp256k1、P-256 | Ed25519 | secp256k1 | BLS12-381 |
| 困难问题 | ECDLP | ECDLP | ECDLP | co-CDH / pairing |
| 签名大小 | 64 B（+1 B v） | 64 B | 64 B | 96 B（G2） |
| 公钥大小 | 33 B | 32 B | 32 B（x-only） | 48 B（G1） |
| 随机数 | 外部 k（可确定性） | 哈希派生，确定性 | 外部 k 或 aux | 外部随机数 |
| 可聚合 | 否 | 否 | MuSig2 / FROST | 是 |
| 可批量验证 | 有限 | 是 | 是 | 是（配对批量） |
| 可延展性 | 有（需 low-s） | 严格验证下无 | 无（正确实现） | 无 |
| 典型链 | Bitcoin、Ethereum | Solana、Sui、Aptos | Bitcoin Taproot | Ethereum 共识层 |

## 怎么选

### 1. 你在 EVM / Bitcoin 旧路径上

用 **ECDSA secp256k1**。

- EVM 的 `ecrecover`、`r/s/v`、EIP-155 都是 ECDSA。
- Bitcoin 的 P2PKH、P2WPKH 也是 ECDSA。
- 注意 low-s、DER 编码、recovery id。

### 2. 你在 Solana / Sui / Aptos 上

用 **Ed25519**。

- 公钥 32 B，签名 64 B。
- 确定性 nonce，不依赖签名时的随机数。
- 严格验证要拒绝小阶公钥和非规范编码。

### 3. 你在 Bitcoin Taproot / Lightning 上

用 **Schnorr secp256k1（BIP-340）**。

- 64 B 签名，x-only 公钥。
- 原生支持 MuSig2 多签和 FROST 门限签名。
- 注意 nonce 生成和 rogue-key 防护。

### 4. 你在共识层 / 聚合签名场景

用 **BLS12-381**。

- 聚合签名固定 96 B，适合大量验证者。
- 需要配对运算，验证比 ECDSA 慢。
- 必须做 subgroup check 和 rogue-key 防护。

### 5. 你在钱包 / Passkey 场景

用 **P-256 ECDSA** 或 **Ed25519**，取决于链和 WebAuthn 支持。

- WebAuthn/passkey 通常用 P-256。
- 智能合约钱包可用 EIP-1271 验证合约签名。
- 账户抽象（ERC-4337）可以把 P-256 验证放到合约里。

## 四个常见误区

1. **“公钥就是地址”**：不是。地址是公钥经过哈希/编码后的结果，不同链规则不同。
2. **“签名大就是安全”**：不是。安全性取决于曲线、群阶、实现和随机数，不取决于签名字节数。
3. **“ECDSA 和 Schnorr 只是编码不同”**：不是。Schnorr 有线性结构，能做原生多签和聚合；ECDSA 没有。
4. **“BLS 可以随便聚合”**：不是。不同消息、rogue-key、subgroup 检查都要正确处理。

## 分篇阅读

- [ECDSA](./ecdsa.md)：secp256k1、low-s、recoverable、EIP-155。
- [EdDSA / Ed25519](./eddsa.md)：确定性 nonce、cofactor、严格验证。
- [Schnorr / BIP-340](./schnorr.md)：Taproot、MuSig2、FROST。
- [BLS](./bls.md)：配对、聚合、rogue-key、Ethereum 共识层。

## 本级目录 {#directory-index}

### 本级文章 {#directory-articles}

- [ECDSA](./ecdsa.md)
- [EdDSA / Ed25519](./eddsa.md)
- [Schnorr / BIP-340](./schnorr.md)
- [BLS](./bls.md)

返回[上一级：椭圆曲线密码学](./../README.md)。
