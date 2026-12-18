---
title: "ECDSA"
slug: "/wiki/blockchain/elliptic-curve/signature/ecdsa/"
description: "ECDSA 的密钥生成、签名、验证、low-s、recoverable 签名、nonce 复用风险，以及 Bitcoin/Ethereum 的具体用法。"
---

# ECDSA

ECDSA（Elliptic Curve Digital Signature Algorithm）是区块链里最常见的签名算法。Bitcoin 在 Taproot 之前、Ethereum、Cosmos、Tron 等都用它。

一句话：

> 用椭圆曲线上的标量乘法证明“我知道私钥”，签名是 `(r, s)` 两个标量。

---

## 1. 曲线参数

ECDSA 可以跑在任何素数阶椭圆曲线上。区块链最常用两条：

### secp256k1

```text
y² = x³ + 7  (mod p)
p = 2²⁵⁶ − 2³² − 977
n = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141
h = 1
```

- Bitcoin、Ethereum、Cosmos、Tron 使用。
- 公钥压缩 33 B，未压缩 65 B。
- 签名 `(r, s)` 各 32 B，共 64 B；Ethereum 再加 1 B 的 `v`。

### P-256（secp256r1）

```text
y² = x³ − 3x + b  (mod p)
p = 2²⁵⁶ − 2²²⁴ + 2¹⁹² + 2⁹⁶ − 1
h = 1
```

- WebAuthn/passkey、部分链、TLS 使用。
- 公钥压缩 33 B，未压缩 65 B。
- 签名 64 B。

---

## 2. 密钥生成

```text
d ← [1, n−1]         # 私钥
Q = d·G              # 公钥
```

`G` 是曲线的基点，`n` 是 `G` 的阶。公钥是曲线上的点 `(x, y)`。

---

## 3. 签名

给定消息 `m`，先做哈希并截断到 `n` 的位长：

```text
z = leftmost_n_bits(H(m))
```

然后：

```text
k ← [1, n−1]                  # 一次性随机数
R = k·G
r = x_R mod n
if r == 0: 重来

s = k⁻¹ · (z + r·d)  mod n
if s == 0: 重来

签名 = (r, s)
```

关键点：

- `k` 必须是一次性、不可预测的。
- `k` 泄露或复用，私钥就泄露。
- `r` 是 `R` 的 x 坐标模 `n`，不是完整点。

---

## 4. 验证

验证者拿到 `(r, s)` 和公钥 `Q`：

```text
if r, s ∉ [1, n−1]: 拒绝

w  = s⁻¹ mod n
u₁ = z·w mod n
u₂ = r·w mod n

R' = u₁·G + u₂·Q

接受当且仅当 x_{R'} mod n == r
```

正确性：

```text
u₁G + u₂Q
= (z/s)G + (r/s)Q
= (z/s)G + (r/s)(dG)
= ((z + r·d)/s)G
= kG
= R
```

所以 `R'` 的 x 坐标应该等于 `r`。

---

## 5. low-s 与可延展性

ECDSA 天然可延展：如果 `(r, s)` 是有效签名，那么 `(r, n−s)` 也是有效签名。

Bitcoin 的 standardness 规则（源自 BIP-62）和 Ethereum 的 EIP-2 要求：

```text
s ≤ n/2
```

如果 `s > n/2`，就把它替换成 `n−s`，并相应调整 recovery id。这叫 **low-s**。

为什么重要：

- 防止交易 ID 被篡改（Bitcoin）。
- 防止签名可延展导致重放/双花（Ethereum）。
- 让签名编码唯一。

---

## 6. recoverable ECDSA

普通 ECDSA 验证需要公钥。Ethereum 想在交易里只放签名，不想放公钥，于是用 **recoverable ECDSA**：

```text
签名 = (r, s, v)
```

`v` 是 recovery id，用来从 `(r, s, z)` 恢复公钥：

1. 由 `r` 恢复出两个候选点 `R`（`y` 和 `−y`）。
2. 用 `Q = r⁻¹(sR − zG)` 算出候选公钥。
3. `v` 选择哪一个候选。

Ethereum 的 `v`：

- 早期：`27` 或 `28`。
- EIP-155 之后：`v = chainId·2 + 35 + recoveryId`。
- 这样签名绑定链 ID，防止跨链重放。

Ethereum 地址：

```text
address = last_20_bytes(Keccak-256(uncompressed_pubkey_without_0x04))
```

所以 Ethereum 交易可以从 `(r, s, v)` 恢复发送者地址。

---

## 7. nonce 复用：最致命的坑

如果同一个 `k` 签了两条不同消息 `m₁, m₂`：

```text
s₁ = k⁻¹(z₁ + r·d)
s₂ = k⁻¹(z₂ + r·d)
```

两式相减：

```text
s₁ − s₂ = k⁻¹(z₁ − z₂)
k = (z₁ − z₂) / (s₁ − s₂)
```

有了 `k`，私钥直接算出：

```text
d = (s₁·k − z₁) / r
```

历史上 Sony PS3、部分 Bitcoin 钱包、以及一些硬件钱包都栽在 nonce 复用或弱随机数上。

防护：

- 用 RFC 6979 的确定性 `k`（HMAC-DRBG，输入私钥和消息哈希）。
- 或者用“hedged”签名：确定性 `k` 再混入新鲜随机数。
- 硬件钱包应使用经过审计的 nonce 生成。

---

## 8. Bitcoin 里的 ECDSA

Bitcoin 的 ECDSA 有几个特殊点：

- **DER 编码**：签名在脚本里是 DER 编码的 `(r, s)`，不是固定 64 B。
- **SIGHASH**：签名覆盖哪些输入/输出由 sighash 类型决定。
- **low-s**：BIP-62 后要求 low-s。
- **SegWit**：P2WPKH 把签名和公钥放到 witness，修复 txid 可延展性。
- **P2PKH**：`OP_DUP OP_HASH160 <pubkeyhash> OP_EQUALVERIFY OP_CHECKSIG`。

Taproot 之后，Bitcoin 新增了 Schnorr 签名（BIP-340），但旧地址仍然用 ECDSA。

---

## 9. Ethereum 里的 ECDSA

Ethereum 交易签名：

```text
(r, s, v)
```

- `r, s` 各 32 B。
- `v` 1 B（或 EIP-155 的链 ID 编码）。
- 交易类型（Legacy、EIP-2930、EIP-1559、EIP-4844）都带签名。
- `ecrecover` 预编译（地址 `0x01`）可以从签名恢复地址。

EIP-2 要求 low-s；EIP-155 加入链 ID；EIP-1271 允许合约验证签名（不是曲线运算，但常和 ECDSA 一起用）。

---

## 10. 安全清单

- [ ] 曲线参数正确，基点阶为素数。
- [ ] `k` 一次性、不可预测；优先 RFC 6979 或 hedged。
- [ ] 验证 `r, s ∈ [1, n−1]`。
- [ ] 强制 low-s（Bitcoin/Ethereum）。
- [ ] 检查公钥在曲线上，且不是无穷远点。
- [ ] 签名编码严格（DER 或固定 64 B），拒绝非规范编码。
- [ ] 防侧信道：标量乘法常数时间、盲化。
- [ ] 防故障攻击：签名后自验证或冗余。
- [ ] 量子迁移：ECDSA 会被 Shor 打破，长期系统要规划 ML-DSA/FN-DSA。

---

## 11. 参考

- SEC 1: Elliptic Curve Cryptography.
- FIPS 186-5: Digital Signature Standard.
- RFC 6979: Deterministic ECDSA.
- BIP-62: Dealing with malleability.
- EIP-2: Homestead hard-fork changes.
- EIP-155: Simple replay attack protection.
- EIP-1271: Standard signature validation method for contracts.
