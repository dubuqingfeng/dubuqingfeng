---
title: "Schnorr / BIP-340"
slug: "/wiki/blockchain/elliptic-curve/signature/schnorr/"
description: "Schnorr 签名的线性结构、BIP-340 的 x-only 公钥与 tagged hash、Taproot、MuSig2 和 FROST。"
---

# Schnorr / BIP-340

Schnorr 签名比 ECDSA 更“数学干净”：它是线性的，天然支持多签、聚合和门限签名。Bitcoin 在 Taproot 升级中通过 **BIP-340** 引入了 secp256k1 上的 Schnorr 签名。

一句话：

> 签名是 `(R, s)`，验证方程是 `sG = R + eX`；因为线性，多个签名可以相加。

---

## 1. 通用 Schnorr

群生成元 `G`，阶为素数 `n`。

密钥：

```text
x ← [1, n−1]      # 私钥
X = x·G           # 公钥
```

签名：

```text
k ← [1, n−1]
R = k·G
e = H(R || X || m) mod n
s = (k + e·x) mod n

签名 = (R, s)
```

验证：

```text
e = H(R || X || m) mod n
检查：s·G == R + e·X
```

正确性：

```text
sG = (k + e·x)G = kG + e·(xG) = R + eX
```

和 ECDSA 的区别：

- Schnorr 的 `s` 是线性组合，ECDSA 的 `s` 里有 `k⁻¹`。
- Schnorr 的线性结构让多签和聚合成为可能。
- Schnorr 的安全性证明更干净（ROM 下基于 DL）。

---

## 2. BIP-340 的具体设计

Bitcoin 的 BIP-340 不是“教科书 Schnorr”，做了很多工程化选择。

### x-only 公钥

```text
公钥 = X.x   （32 B）
```

只存 x 坐标，隐含选择 even-y 的那个点。这样 Taproot 的密钥和脚本路径可以更紧凑。

### tagged hash

```text
tagged_hash(tag, msg) =
    SHA256( SHA256(tag) || SHA256(tag) || msg )
```

不同用途用不同 tag，做域分离：

- `BIP0340/aux`
- `BIP0340/nonce`
- `BIP0340/challenge`

### 签名

```text
d' = d            if P = dG has even y
d' = n − d        otherwise

t = bytes(d') XOR tagged_hash("BIP0340/aux", aux)
rand = tagged_hash("BIP0340/nonce", t || bytes(P) || m)
k' = int(rand) mod n
if k' == 0: 失败

R = k'G
k = k'            if R has even y
k = n − k'        otherwise

e = int(tagged_hash("BIP0340/challenge",
                    bytes(R.x) || bytes(P) || m)) mod n
s = (k + e·d') mod n

签名 = (R.x, s)    # 64 B
```

### 验证

```text
P = lift_x(pubkey)          # even-y
if P is None: 拒绝

e = int(tagged_hash("BIP0340/challenge",
                    sig_R.x || pubkey || m)) mod n
R' = sG − eP

接受当且仅当：
  R' 不是无穷远点
  R'.y 是偶数
  R'.x == sig_R.x
```

---

## 3. Taproot

BIP-340 是 Taproot（BIP-341）的签名基础。

Taproot 输出是一个 x-only 公钥 `Q`：

```text
Q = P + t·G
t = tagged_hash("TapTweak", P || merkle_root)
```

- **key path**：直接用 `Q` 的私钥签名，链上看起来像普通单签。
- **script path**：揭示脚本和 Merkle 证明，用 Tapscript（BIP-342）执行。

好处：

- 复杂脚本在未花费时看起来和普通支付一样。
- Schnorr 签名 64 B，比 ECDSA DER 签名更小。
- 多签可以用 MuSig2 聚合成一个公钥和一个签名。

---

## 4. MuSig2

MuSig2 把多个签名者聚合成一个 Schnorr 签名。

### 密钥聚合

```text
L = H(X₁ || X₂ || … || Xₙ)
aᵢ = H(L || Xᵢ)
X = Σ aᵢ·Xᵢ
```

系数 `aᵢ` 防止 rogue-key 攻击：攻击者不能通过构造 `X₂ = X' − X₁` 来抵消别人的公钥。

### 签名

两轮：

1. **nonce 承诺**：每个签名者生成两个 nonce `Rᵢ₁, Rᵢ₂`，广播承诺。
2. **签名**：聚合 nonce，计算挑战，输出部分签名。

```text
R = Σ Rᵢ
c = H(R || X || m)
sᵢ = rᵢ + c·aᵢ·xᵢ
s = Σ sᵢ
```

验证：

```text
sG == R + c·X
```

效果：链上只看到一个 64 B 签名和一个 32 B 公钥，和单签无法区分。

---

## 5. FROST

FROST（Flexible Round-Optimized Schnorr Threshold）是 Schnorr 的门限签名：

- `t-of-n`：任意 `t` 个参与者可以签名。
- 不需要重构私钥。
- 两轮签名（含 nonce 承诺）。
- 适合托管、DAO、跨链桥。

FROST 的安全性依赖：

- 分布式密钥生成（DKG）正确。
- nonce 承诺不可重用。
- 聚合者不能篡改参与者集合。

---

## 6. 区块链里的 Schnorr

### Bitcoin

- BIP-340：Schnorr 签名。
- BIP-341：Taproot。
- BIP-342：Tapscript。
- MuSig2 用于多签；FROST 用于门限托管。
- Lightning 的 Taproot 通道也会用 Schnorr。

### Polkadot

- 用 **sr25519**（Schnorrkel，Ristretto 群），不是 BIP-340。
- 它支持分层确定性派生和聚合，但编码/曲线不同。

### 其他链

- 一些链用 Schnorr 变体做聚合签名或隐私协议。
- Ed25519 本身也是 Schnorr 风格，但 nonce 派生和编码是 EdDSA 规范。

---

## 7. Schnorr vs ECDSA

| | ECDSA | Schnorr |
|---|---|---|
| 签名方程 | `s = k⁻¹(z + rd)` | `s = k + e·x` |
| 线性 | 否 | 是 |
| 原生多签 | 否 | MuSig2 |
| 门限签名 | 复杂 | FROST |
| 签名大小 | 64 B（DER 可变） | 64 B |
| 批量验证 | 有限 | 是 |
| Bitcoin | 旧路径 | Taproot |

---

## 8. 安全清单

- [ ] nonce 一次性，不能复用；BIP-340 用 aux 随机数增强。
- [ ] 验证 `R` 不是无穷远点、y 为偶数、x 匹配。
- [ ] 多签使用 MuSig2 的系数聚合，防 rogue-key。
- [ ] nonce 承诺不能重用；签名失败要重新生成。
- [ ] FROST 的 DKG 和签名轮次严格按规范。
- [ ] 域分离：不同协议用不同 tag/context。
- [ ] 量子迁移：Schnorr 也会被 Shor 打破。

---

## 9. 参考

- BIP-340: Schnorr Signatures for secp256k1.
- BIP-341: Taproot.
- BIP-342: Tapscript.
- MuSig2: Simple Two-Round Schnorr Multi-Signatures.
- FROST: Flexible Round-Optimized Schnorr Threshold Signatures.
