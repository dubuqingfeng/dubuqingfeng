---
title: "EdDSA / Ed25519"
slug: "/wiki/blockchain/elliptic-curve/signature/eddsa/"
description: "Ed25519 的曲线、密钥生成、确定性签名、验证、cofactor 与严格验证，以及 Solana、Sui、Aptos 等链的用法。"
---

# EdDSA / Ed25519

EdDSA 是“Edwards 曲线 + Schnorr 风格签名”的总称。区块链里最常见的是 **Ed25519**：Solana、Sui、Aptos、Near、Cardano、Stellar、TON 都用它。

一句话：

> 私钥派生确定性的 nonce，签名 `(R, S)` 只有 64 B，不需要签名时抽随机数。

---

## 1. Ed25519 曲线

```text
−x² + y² = 1 + d·x²·y²  (mod p)
p = 2²⁵⁵ − 19
d = −121665 / 121666  (mod p)
```

基点 `B` 的阶：

```text
L = 2²⁵² + 27742317777372353535851937790883648493
```

cofactor：

```text
h = 8
```

Ed25519 是**扭曲 Edwards 曲线**，群运算可以用统一公式，效率高，且天然适合常数时间实现。

公钥压缩成 32 B：

```text
encode(P) = y || sign(x)
```

签名 64 B：

```text
sig = (R, S)
```

---

## 2. 密钥生成

输入 32 B 种子 `seed`：

```text
h = SHA-512(seed)
a = clamp(h[0..31])
A = a·B
pk = encode(A)
```

`clamp` 的规则：

```text
h[0]  &= 248      # 清低 3 位
h[31] &= 127      # 清最高位
h[31] |= 64       # 设置第二高位
```

这样 `a` 落在 `[2²⁵⁴, 2²⁵⁵)` 且是 8 的倍数，避免小阶子群问题。

注意：私钥不是直接存 `a`，而是存 32 B 种子；`a` 和 `prefix` 每次从种子派生。

---

## 3. 签名

```text
h = SHA-512(seed)
a = clamp(h[0..31])
prefix = h[32..63]

r = SHA-512(prefix || M) mod L
R = r·B

k = SHA-512(encode(R) || encode(A) || M) mod L
S = (r + k·a) mod L

sig = (encode(R), S)
```

特点：

- `r` 由 `prefix` 和消息哈希派生，**确定性**，不需要外部随机数。
- 相同消息 + 相同私钥 → 相同签名。
- 不会因为 RNG 故障导致 nonce 复用。

---

## 4. 验证

```text
if S ≥ L: 拒绝
k = SHA-512(encode(R) || encode(A) || M) mod L

检查：S·B == R + k·A
```

正确性：

```text
S·B = (r + k·a)·B = r·B + k·(a·B) = R + k·A
```

### cofactor 与严格验证

Ed25519 的群阶是 `8·L`，存在小阶点。验证时有几种做法：

- **cofactored verification**：检查 `8·S·B == 8·R + 8·k·A`。
- **strict verification**：拒绝小阶 `A`/`R`、非规范编码、`S ≥ L`。

区块链实现通常要求严格验证，避免小阶点攻击和签名可延展性。

### 批量验证

Ed25519 支持批量验证：把多个签名方程随机线性组合，一次多标量乘法验证。Solana 等高性能链会利用这一点。

---

## 5. Ed25519ph / Ed25519ctx

RFC 8032 定义了三种模式：

| 模式 | 用途 |
|---|---|
| Ed25519 | 纯签名，消息直接进哈希 |
| Ed25519ph | 预哈希（SHA-512），适合大消息 |
| Ed25519ctx | 带上下文串，域分离 |

区块链大多用纯 Ed25519；跨协议时要注意上下文分离，避免签名被搬到别的协议里重放。

---

## 6. 区块链里的 Ed25519

### Solana

- 交易签名是 Ed25519，64 B。
- 公钥 32 B，直接作为账户地址的一部分。
- 交易里每个签名对应一个账户公钥。
- 验证在 runtime 里做，要求严格编码。

### Sui / Aptos

- 原生支持 Ed25519。
- Sui 还支持 secp256k1 和 zkLogin（OAuth + 零知识）。
- Aptos 支持 Ed25519 和 secp256k1。

### Near / Cardano / Stellar / TON

- Near：Ed25519。
- Cardano：Ed25519（扩展密钥，支持 HD 派生）。
- Stellar：Ed25519。
- TON：Ed25519。

### Polkadot

- 用 **sr25519**（Schnorrkel，Ristretto 群），不是 Ed25519。
- 它也是 Schnorr 风格，但曲线和编码不同，不要混用。

### Monero

- 用 Ed25519 的变体做环签名/CLSAG，不是普通 Ed25519 签名。

---

## 7. EdDSA vs ECDSA

| | ECDSA | EdDSA / Ed25519 |
|---|---|---|
| 曲线 | 短 Weierstrass | 扭曲 Edwards |
| nonce | 外部随机 `k` | 哈希派生，确定性 |
| 签名 | `(r, s)` | `(R, S)` |
| 大小 | 64 B | 64 B |
| 公钥 | 33 B（压缩） | 32 B |
| 可延展性 | 需 low-s | 严格验证下无 |
| 批量验证 | 有限 | 支持 |
| 实现难度 | 中 | 较低（统一公式） |

Ed25519 的确定性 nonce 是很大的工程优势：不怕 RNG 故障，不需要 RFC 6979 那种额外逻辑。

---

## 8. 安全清单

- [ ] 使用 RFC 8032 的标准参数，不要自创曲线。
- [ ] 严格验证：`S < L`，拒绝非规范编码和小阶点。
- [ ] 公钥解码后检查在曲线上、不是小阶点。
- [ ] 签名中的 `R` 也要做同样的检查。
- [ ] 批量验证时保留随机线性组合，防止恶意签名抵消。
- [ ] 域分离：不同协议用不同上下文，避免跨协议重放。
- [ ] 私钥种子安全存储；`a` 和 `prefix` 不要泄露。
- [ ] 量子迁移：Ed25519 会被 Shor 打破，长期系统规划 ML-DSA/FN-DSA。

---

## 9. 参考

- RFC 8032: Edwards-Curve Digital Signature Algorithm (EdDSA).
- RFC 8446: TLS 1.3（Ed25519 用法）.
- Bernstein et al., *High-speed high-security signatures*.
- Solana docs: Transaction signatures.
- Sui docs: Signatures and zkLogin.
