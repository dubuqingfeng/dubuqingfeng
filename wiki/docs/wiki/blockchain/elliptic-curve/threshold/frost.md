---
title: "FROST"
slug: "/wiki/blockchain/elliptic-curve/threshold/frost/"
description: "FROST 门限 Schnorr 签名的 Shamir 共享、DKG、nonce 承诺、部分签名与聚合验证。"
---

# FROST

FROST（Flexible Round-Optimized Schnorr Threshold）是 Schnorr 签名的门限方案：

> `t-of-n`：任意 `t` 个参与者可以生成一个普通 Schnorr 签名，链上只看到一个公钥和一个签名。

它适合 Bitcoin Taproot、Lightning、机构托管、跨链桥。

---

## 1. 目标

普通 Schnorr：

```text
私钥 x，公钥 X = xG
签名 (R, s)，验证 sG = R + eX
```

FROST 把 `x` 拆成份额 `x_i`，让任意 `t` 个参与者合作算出 `s`，但不重构 `x`。

---

## 2. Shamir 秘密共享

群秘密 `x`，多项式：

```text
f(Z) = x + a₁Z + a₂Z² + … + a_{t−1}Z^{t−1}
```

份额：

```text
x_i = f(i)
```

任意 `t` 个份额可以插值出 `f(0) = x`；少于 `t` 个得不到信息。

拉格朗日系数：

```text
λ_i = Π_{j∈S, j≠i} j / (j − i)
```

使得：

```text
Σ_{i∈S} λ_i·x_i = x
```

---

## 3. DKG

FROST 通常配合 DKG，避免可信 dealer：

1. 每个参与者 `i` 选一个多项式 `f_i`，用 Feldman VSS 广播系数承诺。
2. 给每个参与者 `j` 发送份额 `f_i(j)`。
3. 每个人验证份额与承诺一致。
4. 群秘密 `x = Σ f_i(0)`，群公钥 `X = Σ C_{i,0}`。
5. 个人份额 `x_j = Σ f_i(j)`，公开份额 `X_j = x_jG`。
6. 对投诉/恶意参与者进行处理。

安全要求：

- 认证通道；
- 份额承诺可验证；
- 投诉轮次完整；
- 参与者集合和公钥绑定。

---

## 4. 签名

签名集合 `S`，消息 `m`。

### 第一轮：nonce 承诺

每个参与者选两个 nonce：

```text
d_i, e_i ← Z_q
D_i = d_i·G
E_i = e_i·G
```

广播 `(i, D_i, E_i)`。

### 第二轮：部分签名

绑定因子：

```text
ρ_i = H(i, m, B)
```

`B` 是所有 nonce 承诺的有序列表。群 nonce：

```text
R = Σ_{i∈S} (D_i + ρ_i·E_i)
```

挑战：

```text
c = H(R, X, m)
```

部分签名：

```text
z_i = d_i + ρ_i·e_i + λ_i·c·x_i
```

聚合：

```text
z = Σ_{i∈S} z_i
```

最终签名：

```text
(R, z)
```

### 验证

```text
z·G == R + c·X
```

正确性：

```text
Σ (d_i + ρ_i e_i) = r，其中 R = rG
Σ λ_i x_i = x
z = r + c·x
zG = R + cX
```

---

## 5. 为什么要绑定因子 ρ

如果直接把 nonce 相加：

```text
R = Σ (D_i + E_i)
```

恶意参与者可以选 `E_i` 来抵消别人的 `D_j`，制造 nonce 复用或偏差。

`ρ_i = H(i, m, B)` 把参与者、消息、承诺列表绑在一起，让 nonce 不可预测、不可重用。

---

## 6. 安全要点

- **nonce 承诺不能重用**：同一组 `(d_i, e_i)` 签两条消息，可能泄露份额。
- **消息和参与者集合要绑定**：防止跨会话重放。
- **DKG 要可验证**：恶意份额会导致签名失败或密钥偏差。
- **协调者可以不可信**：FROST 支持聚合者只转发消息，不接触秘密。
- **可识别中止**：出问题时能定位恶意参与者。
- **网络重试**：重试必须换新 nonce，不能复用承诺。

---

## 7. 区块链里的 FROST

### Bitcoin Taproot

FROST 生成一个 BIP-340 Schnorr 签名，链上看起来和单签一样：

- 公钥 32 B（x-only）；
- 签名 64 B；
- 不暴露参与人数和门限结构。

适合：多签财库、托管、DAO。

### 其他链

- 任何支持 Schnorr 的链都可以用 FROST。
- ECDSA 链（Ethereum、Bitcoin 旧路径）需要 GG20/CGGMP21 或合约多签。
- BLS 链（共识层）用 BLS threshold。

---

## 8. 实现

常见库：

- ZF `frost-secp256k1`、`frost-ed25519`、`frost-p256`、`frost-ristretto255`。
- `frost-dkg`：DKG 实现。
- 各语言的 FROST 实现要核对版本和测试向量。

生产注意：

- 使用经过审计的实现；
- 固定参与者和消息编码；
- 记录签名会话 ID；
- 处理超时、重试、恶意参与者；
- 做侧信道和故障注入测试。

---

## 9. 参考

- Komlo, Goldberg, *FROST: Flexible Round-Optimized Schnorr Threshold Signatures*, 2020.
- RFC 9591: The Flexible Round-Optimized Schnorr Threshold (FROST) Protocol for Two-Round Schnorr Signatures.
- BIP-340: Schnorr Signatures for secp256k1.
- ZF FROST 文档与测试向量.
