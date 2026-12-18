---
title: "区块链常用椭圆曲线"
slug: "/wiki/blockchain/elliptic-curve/curves/contents/"
description: "secp256k1、Ed25519、P-256、BLS12-381、BN254、Pasta、Jubjub 等曲线的参数、编码、安全性和典型用途。"
---

# 区块链常用椭圆曲线

签名算法和曲线是两层：

- **算法**：ECDSA、EdDSA、Schnorr、BLS，决定“怎么签”。
- **曲线**：secp256k1、Ed25519、BLS12-381，决定“在哪个群里算”。

同一条曲线可以承载不同算法：secp256k1 既能做 ECDSA，也能做 Schnorr；Ed25519 主要做 EdDSA。

---

## 1. 一张表

| 曲线 | 类型 | 基础域/群阶 | 约安全级别 | 压缩公钥 | 典型用途 |
|---|---|---|---|---|---|
| secp256k1 | 短 Weierstrass | 256-bit | 128-bit | 33 B | Bitcoin、Ethereum、Cosmos |
| Ed25519 | 扭曲 Edwards | 255-bit | 128-bit | 32 B | Solana、Sui、Aptos、Cardano |
| P-256 | 短 Weierstrass | 256-bit | 128-bit | 33 B | WebAuthn、TLS、部分链 |
| BLS12-381 | 配对友好 | 381-bit | 128-bit | G1 48 B / G2 96 B | Ethereum 共识层、Filecoin、Chia |
| BN254 | 配对友好 | 254-bit | 约 100-bit | G1 32 B / G2 64 B | Ethereum zkSNARK 预编译 |
| Grumpkin | 2-cycle 伴生曲线 | 254-bit | 约 100-bit | 32 B | BN254 的递归证明伴生曲线 |
| Pasta（Pallas/Vesta） | 2-cycle 曲线 | 255-bit | 128-bit | 32 B | Mina、Halo2 |
| Jubjub / BabyJubjub | 扭曲 Edwards | 255-bit | 128-bit | 32 B | Zcash、Circom |
| Stark 曲线 | 短 Weierstrass | 252-bit | 128-bit | 32 B | StarkNet |

“约安全级别”是粗略的经典安全估计，具体要看算法、参数和攻击模型。

---

## 2. secp256k1

```text
y² = x³ + 7  (mod p)
p = 2²⁵⁶ − 2³² − 977
n = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141
h = 1
```

- Bitcoin、Ethereum、Cosmos、Tron 使用。
- 公钥压缩 33 B，未压缩 65 B。
- ECDSA 签名 64 B；Schnorr/BIP-340 签名 64 B。
- 参数简单（`a = 0`, `b = 7`），实现成熟。

---

## 3. Ed25519

```text
−x² + y² = 1 + d·x²·y²  (mod p)
p = 2²⁵⁵ − 19
d = −121665 / 121666  (mod p)
L = 2²⁵² + 27742317777372353535851937790883648493
h = 8
```

- Solana、Sui、Aptos、Near、Cardano、Stellar、TON 使用。
- 公钥 32 B，签名 64 B。
- 统一群运算公式，适合常数时间实现。
- 注意 cofactor 8、严格验证、小阶点。

---

## 4. P-256（secp256r1）

```text
y² = x³ − 3x + b  (mod p)
p = 2²⁵⁶ − 2²²⁴ + 2¹⁹² + 2⁹⁶ − 1
h = 1
```

- WebAuthn/passkey、TLS、部分链和硬件安全模块使用。
- 公钥压缩 33 B，未压缩 65 B。
- 与 secp256k1 不兼容：曲线参数、基点、签名编码都不同。
- Ethereum 上可通过 RIP-7212 预编译或合约验证 P-256。

---

## 5. BLS12-381

```text
配对：e: G₁ × G₂ → G_T
基础域：381-bit
群阶：255-bit
G₁ 压缩：48 B
G₂ 压缩：96 B
```

- Ethereum 共识层、Filecoin、Chia、Dfinity 使用。
- 支持 BLS 聚合签名。
- 需要配对、hash-to-curve、子群检查。
- 与 BN254 相比，安全余量更大，但运算更慢。

---

## 6. BN254（alt_bn128）

```text
配对：e: G₁ × G₂ → G_T
基础域：254-bit
G₁ 压缩：32 B
G₂ 压缩：64 B
```

- Ethereum 的 `0x06`、`0x07`、`0x08` 预编译支持 BN254 配对/标量乘法。
- 主要用于 zkSNARK 验证，不是 BLS 签名。
- 安全性约 100-bit，不适合作为长期高安全签名曲线。
- 常与 Grumpkin 组成 2-cycle，用于递归证明。

---

## 7. ZK 友好曲线

### Grumpkin

BN254 的 **2-cycle 伴生曲线**。BN254 的标量域是 Grumpkin 的基础域，反之亦然，方便递归证明。它不是配对曲线，配对仍在 BN254 上做。

### Pasta（Pallas / Vesta）

Mina 和 Halo2 使用的 **2-cycle 曲线**，配合内积论证（IPA），不需要配对，也不需要可信设置。

### Jubjub / BabyJubjub

Zcash 和 Circom 生态常用的 Edwards 曲线，适合电路内的椭圆曲线运算。

### Stark 曲线

StarkNet 使用的曲线，配合 STARK 证明。

这些曲线主要服务于零知识证明，不是通用区块链签名。把它们和 secp256k1/Ed25519 区分开，避免“看到椭圆曲线就以为是签名”。

---

## 8. 怎么选

| 场景 | 曲线 | 算法 |
|---|---|---|
| Bitcoin / Ethereum 交易 | secp256k1 | ECDSA |
| Bitcoin Taproot | secp256k1 | Schnorr/BIP-340 |
| Solana / Sui / Aptos | Ed25519 | EdDSA |
| WebAuthn / passkey | P-256 | ECDSA |
| Ethereum 共识层 | BLS12-381 | BLS |
| Ethereum zkSNARK | BN254 | 配对/承诺 |
| Mina / Halo2 | Pasta | 配对/承诺 |
| Zcash / Circom | Jubjub/BabyJubjub | 电路内运算 |

---

## 9. 常见坑

1. **把曲线名当算法名**：secp256k1 是曲线，ECDSA/Schnorr 是算法。
2. **混用编码**：压缩/未压缩公钥、SEC1/DER、x-only、Ed25519 压缩，不能混。
3. **忽略 cofactor**：Ed25519、BLS12-381 都有 cofactor，验证要做子群/小阶点检查。
4. **把 BN254 当 128-bit**：BN254 约 100-bit，适合 zkSNARK，不适合长期高安全签名。
5. **把地址当公钥**：地址是公钥的哈希/编码，不能反推公钥。
6. **量子迁移**：以上曲线都会被 Shor 打破；PQC 见 [后量子密码学](../../../security/pqc/post-quantum-cryptography.md)。

---

## 10. 参考

- SEC 2: Recommended Elliptic Curve Domain Parameters.
- RFC 7748: Elliptic Curves for Security（X25519/Ed25519）.
- RFC 8032: EdDSA.
- BLS12-381 specification.
- EIP-196/197: BN254 precompiles.
- EIP-2537: BLS12-381 precompiles（提案）.
- RIP-7212: P-256 precompile（提案）.

返回[上一级：椭圆曲线密码学](./../README.md)。
