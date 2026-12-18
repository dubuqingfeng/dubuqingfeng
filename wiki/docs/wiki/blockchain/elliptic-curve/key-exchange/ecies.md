---
title: "ECIES 与 HPKE"
slug: "/wiki/blockchain/elliptic-curve/key-exchange/ecies/"
description: "ECIES 的公钥加密流程、SEC1/ISO 变体、KDF 与 AEAD、常见错误，以及 HPKE（RFC 9180）的 KEM/KDF/AEAD 组合。"
---

# ECIES 与 HPKE

ECIES（Elliptic Curve Integrated Encryption Scheme）把 ECDH 包装成一个完整的公钥加密方案：

> 用对方的公钥加密，只有对方的私钥能解密。

HPKE（Hybrid Public Key Encryption，RFC 9180）是更现代、标准化的“ECIES 2.0”。

---

## 1. ECIES 基本流程

接收方有私钥 `d`、公钥 `Q = dG`。

发送方加密消息 `m`：

```text
r ← 随机
R = r·G
S = r·Q
K = KDF(S, context)
c = AEAD(K, nonce, m, aad)
输出 = R || c
```

接收方解密：

```text
S = d·R
K = KDF(S, context)
m = AEAD_open(K, nonce, c, aad)
```

注意：

- `R` 是临时公钥，必须随密文发送。
- `K` 必须绑定 `R`、接收方公钥、协议上下文。
- `AEAD` 负责机密性和完整性；不要自己拼“加密 + HMAC”。

---

## 2. 变体

ECIES 不是单一标准，常见变体：

| 变体 | 特点 |
|---|---|
| SEC1 ECIES | 早期标准，KDF/AEAD 可配置 |
| ISO 18033-2 | 更正式的规范 |
| Ethereum ECIES | 生态库常用 secp256k1 + KDF + AES |
| HPKE | RFC 9180，模块化 KEM/KDF/AEAD |

不同实现的 KDF、曲线点编码、AEAD 可能不兼容。跨系统必须明确版本和参数。

---

## 3. HPKE

HPKE 把方案拆成三块：

```text
KEM  +  KDF  +  AEAD
```

常见组合：

- KEM：DHKEM(X25519, HKDF-SHA256)、DHKEM(P-256, HKDF-SHA256)
- KDF：HKDF-SHA256、HKDF-SHA512
- AEAD：AES-128-GCM、AES-256-GCM、ChaCha20-Poly1305

HPKE 有四种模式：

| 模式 | 认证 |
|---|---|
| Base | 无发送方认证 |
| PSK | 预共享密钥 |
| Auth | 发送方私钥认证 |
| AuthPSK | 两者都有 |

典型 API：

```text
enc, ctx = SetupBaseS(pkR, info)
ct = ctx.Seal(aad, pt)

ctx = SetupBaseR(enc, skR, info)
pt = ctx.Open(aad, ct)
```

`info` 是协议上下文，必须绑定用途，防止跨协议重放。

---

## 4. ECIES vs HPKE

| | ECIES | HPKE |
|---|---|---|
| 标准化 | 分散（SEC1/ISO/各库） | RFC 9180 |
| 组合方式 | 实现自定义 | KEM/KDF/AEAD 明确 |
| 互操作 | 差 | 好 |
| 发送方认证 | 需额外设计 | Auth 模式 |
| 适用 | 遗留系统 | 新协议 |

新协议优先 HPKE；只有必须兼容旧系统时才用具体 ECIES 变体。

---

## 5. 常见错误

1. **临时密钥复用**：`r` 复用会泄露明文关系，甚至私钥。
2. **KDF 不绑定上下文**：同一共享点在不同协议里派生出相同密钥，导致跨协议攻击。
3. **不验证公钥**：无效曲线攻击。
4. **AEAD nonce 复用**：GCM/ChaCha20-Poly1305 下会灾难性失败。
5. **把 `R` 当可信身份**：ECIES 不认证发送方；需要签名或 Auth 模式。
6. **自己实现 KDF/AEAD 拼接**：容易漏掉 AAD、长度、版本。

---

## 6. 区块链里的用法

- **加密备注/消息**：用接收方公钥加密，链上只放密文。
- **私有订单流**：把订单加密给撮合方。
- **钱包加密**：本地密钥库、备份。
- **P2P 传输**：Noise/TLS 之外的自定义加密通道。
- **门限签名/DKG**：参与者之间的安全信道。

ECIES 通常不是共识层原语，而是应用层/网络层工具。

---

## 7. 量子迁移

ECIES/HPKE 的 DHKEM 依赖 ECDH，会被 Shor 打破。后量子方向：

- 用 ML-KEM 替换 DHKEM；
- 采用混合 KEM（如 `X25519MLKEM768`）；
- 保留 HPKE 的 KDF/AEAD 结构，替换 KEM。

相关笔记：

- [后量子密码学：从量子威胁到 ML-DSA](../../../security/pqc/post-quantum-cryptography.md)

---

## 8. 安全清单

- [ ] 每次加密使用新的临时密钥。
- [ ] 验证接收方公钥在曲线上、属于正确子群。
- [ ] KDF 绑定 `R`、接收方公钥、协议名、版本。
- [ ] AEAD nonce 唯一；优先随机 96-bit 或计数器。
- [ ] 明确是否认证发送方；需要时用签名或 HPKE Auth。
- [ ] 固定曲线点编码和 KDF/AEAD 参数，写入协议版本。
- [ ] 量子迁移：规划混合 KEM。

---

## 9. 参考

- SEC 1: Elliptic Curve Cryptography（ECIES）.
- ISO/IEC 18033-2: Encryption algorithms.
- RFC 9180: Hybrid Public Key Encryption.
- RFC 5869: HKDF.
- NIST SP 800-56A: Key-establishment schemes.
