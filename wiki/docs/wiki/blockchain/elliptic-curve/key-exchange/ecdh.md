---
title: "ECDH"
slug: "/wiki/blockchain/elliptic-curve/key-exchange/ecdh/"
description: "ECDH 的数学、X25519 与 secp256k1 的差异、临时密钥、无效曲线攻击、KDF，以及 TLS/Noise/Lightning 的用法。"
---

# ECDH

ECDH（Elliptic Curve Diffie–Hellman）让双方在不安全信道上协商一个共享秘密。

一句话：

> 双方各有一个私钥和一个公钥；把对方的公钥乘上自己的私钥，得到同一个曲线点。

---

## 1. 数学

```text
Alice: a, A = a·G
Bob:   b, B = b·G

Alice 计算：S = a·B = a·b·G
Bob   计算：S = b·A = b·a·G
```

两边得到同一个点 `S`。通常取 `S` 的 x 坐标，再经过 KDF 得到对称密钥：

```text
K = KDF(S.x, context)
```

注意：

- `S` 是曲线点，不是字节串；编码方式要固定。
- 不能直接把 `S.x` 当 AES 密钥；必须用 KDF。
- ECDH 本身不认证对方，任何人都可以生成自己的 `(b, B)`。

---

## 2. ECDH vs ECDHE

- **静态 ECDH**：长期私钥 `a` 和 `b` 固定；没有前向安全。
- **临时 ECDHE**：每次会话生成新的 `a, b`；即使长期私钥泄露，过去的会话也安全。

TLS 1.3、Noise、Lightning 都用临时 ECDH，再配合签名/证书认证。

---

## 3. X25519

X25519 是 Curve25519 的 Diffie–Hellman 函数，RFC 7748 定义。

曲线：

```text
y² = x³ + 486662·x² + x  (mod 2²⁵⁵ − 19)
cofactor = 8
```

特点：

- 只暴露 x 坐标，公钥 32 B。
- 私钥做 clamp：
  ```text
  k[0]  &= 248
  k[31] &= 127
  k[31] |= 64
  ```
- 实现简单、快、常数时间友好。
- 有 cofactor 8，必须检查共享点不是全零。

X25519 的共享秘密：

```text
S = X25519(a, B)
if S == 0: 拒绝
K = HKDF(S, context)
```

为什么检查全零：小阶点会让共享点落到无穷远/零，攻击者可利用。

---

## 4. secp256k1 ECDH

Bitcoin/Ethereum 生态里常用 secp256k1 做 ECDH：

```text
S = d·Q
```

- `Q` 是对方公钥（压缩 33 B 或未压缩 65 B）。
- `S` 是曲线点；通常取 `S.x` 的 32 B。
- 再做 SHA-256/HKDF 得到密钥。

Bitcoin 的 BIP-324（v2 P2P 传输）用 secp256k1 ECDH + ChaCha20/Poly1305；Lightning 的 Noise 握手也用 secp256k1 ECDH。

注意事项：

- 验证 `Q` 在曲线上，且不是无穷远点。
- 验证 `Q` 属于正确的素数阶子群（secp256k1 cofactor 1，但仍要检查曲线成员关系）。
- 不接受未压缩/压缩编码混用导致的歧义。

---

## 5. 无效曲线攻击

如果实现不验证对方公钥：

- 攻击者可以发送一条弱曲线上的点；
- 受害者的标量乘法落在一个小群里；
- 通过多次交互，攻击者可以逐位恢复受害者的私钥。

防护：

1. 检查点在曲线上：`y² == x³ + ax + b mod p`。
2. 检查点不是无穷远点。
3. 检查点属于正确子群（cofactor > 1 时尤其重要）。
4. 使用标准库的 `decodePoint`，不要自己解析。

X25519 的设计避免了部分问题，但仍要检查全零输出。

---

## 6. KDF 与域分离

共享点不能直接当密钥。推荐：

```text
K = HKDF-SHA256(
      ikm = S.x,
      salt = transcript_hash,
      info = "my-protocol v1 session key"
    )
```

要点：

- 绑定协议名、版本、双方公钥、会话 ID。
- 不同用途派生不同密钥（加密、MAC、IV）。
- 不要把 ECDH 输出直接截断成 AES-128 密钥。

---

## 7. 区块链里的 ECDH

### TLS 1.3

- `X25519`、`secp256r1`、`secp384r1`。
- 临时 ECDHE + 证书签名，提供前向安全。
- 现在越来越多使用混合 `X25519MLKEM768`。

### Lightning / Noise

- BOLT #8 用 Noise_XK 握手。
- 基于 secp256k1 ECDH。
- 派生加密/认证密钥，保护 P2P 传输。

### Bitcoin P2P

- BIP-324 用 secp256k1 ECDH + ChaCha20/Poly1305。
- 防被动监听和部分主动攻击。

### 钱包 / 加密消息

- 用 ECDH 派生对称密钥，再用 AEAD 加密消息。
- 常见于 ECIES、加密备注、stealth address。

---

## 8. 代码直觉

```text
# 伪代码，不是生产实现
a = random_scalar()
A = a * G

S = a * B
if S is infinity: reject

key = HKDF(S.x, salt=transcript, info="protocol-v1")
```

生产实现要用经过审计的库：

- libsodium `crypto_scalarmult`（X25519）
- OpenSSL `EVP_PKEY_derive`
- secp256k1 库的 `ecdh`
- BoringSSL / ring

---

## 9. 安全清单

- [ ] 使用临时密钥，提供前向安全。
- [ ] 验证对方公钥在曲线上、非无穷远、属于正确子群。
- [ ] X25519 检查全零共享点。
- [ ] 用 HKDF 并绑定协议上下文。
- [ ] 认证对方身份（签名/证书/预共享密钥）。
- [ ] 防止密钥复用和跨协议重放。
- [ ] 量子迁移：规划 `X25519MLKEM768` 等混合模式。

---

## 10. 参考

- RFC 7748: Elliptic Curves for Security（X25519/X448）.
- RFC 8446: TLS 1.3.
- RFC 5869: HKDF.
- BIP-324: Version 2 P2P Encrypted Transport.
- BOLT #8: Encrypted and Authenticated Transport.
- NIST SP 800-56A: Key-establishment schemes.
