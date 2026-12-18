---
title: "后量子密码学：从量子威胁到 ML-DSA"
slug: "/wiki/security/pqc/post-quantum-cryptography/"
description: "从 Shor 算法、格密码基础讲到 ML-DSA 的密钥生成、签名、验证与压缩技巧，并附 ML-KEM、其他 PQC 路线和迁移现状。"
---

# 后量子密码学：从量子威胁到 ML-DSA

> 本文是学习笔记，不是标准文本。具体参数、编码和测试向量以 FIPS 203/204/205 为准。

阅读路线：

1. 第 1 节讲“为什么”：量子计算如何打破 RSA/ECC。
2. 第 2–3 节讲“用什么数学”：PQC 的六条路线、格密码、LWE/MLWE、Fiat-Shamir with aborts。
3. 第 4 节是核心：ML-DSA 的逐步推导。
4. 第 5–7 节讲 ML-KEM、其他路线和工程迁移。

---

## 1. 起源：量子计算为什么能杀死 RSA/ECC

### 1.1 三个关键节点

- **1982，Feynman**：提出用量子系统模拟量子系统，量子计算的思想起点。
- **1994，Shor**：给出量子多项式时间的**整数分解**和**离散对数**算法。这不是“快一点”，而是复杂度类的改变。
- **1996，Grover**：无序搜索的平方加速。对称密码不会“被破”，但安全强度减半。

Shor 算法真正打击的是三类公钥密码：

| 方案 | 困难问题 | 量子后果 |
|---|---|---|
| RSA | 大整数分解 | 多项式时间可破 |
| DH / DSA | 有限域离散对数 | 多项式时间可破 |
| ECDH / ECDSA / EdDSA | 椭圆曲线离散对数 | 多项式时间可破 |

所以 PQC 要换掉的不是 AES、SHA 这些对称原语，而是**公钥密码的数学基础**。对称侧只需把密钥和输出长度往上提：AES-128 在 Grover 下约等于 64-bit 安全，因此用 AES-256；SHA-256 做抗碰撞仍可用，但高安全场景用 SHA-384/512。

### 1.2 威胁模型：不是“明天量子计算机就来”

真正让迁移紧迫的是两件事：

1. **CRQC 时间不确定**：可能 10 年，也可能 20 年，但密码迁移本身要 5–15 年。
2. **Harvest Now, Decrypt Later**：今天抓包，等量子计算机成熟再解密。长期机密数据（身份证件、医疗、能源、源代码、情报）现在就必须考虑。

Mosca 不等式：

```text
x + y > z  →  必须现在开始迁移
x = 数据需要保密的时间
y = 迁移所需时间
z = 量子计算机可用的时间
```

### 1.3 标准化时间线

| 时间 | 事件 |
|---|---|
| 1978 | RSA、McEliece 提出 |
| 1985 | Koblitz/Miller 提出 ECC |
| 1994 | Shor 算法 |
| 1996 | Grover 算法；Ajtai 的格最坏情况/平均情况归约 |
| 1998 | NTRU |
| 2005 | Regev 提出 LWE |
| 2009 | Lyubashevsky 的 Fiat-Shamir with aborts |
| 2010 | Ring-LWE |
| 2015 | Module-LWE |
| 2016 | NIST 启动 PQC 标准化 |
| 2017 | 69 个提交进入第一轮 |
| 2022 | 选定 Kyber、Dilithium、Falcon、SPHINCS+ |
| 2023 | FIPS 203/204/205 草案 |
| **2024-08-13** | **FIPS 203/204/205 正式发布** |
| 2025-03-11 | HQC 被选为第二个 KEM |
| 2026-05 | 额外签名方案第三轮，9 个候选 |
| 2026-10-27 | NIST IR 8547 最终版：2030 弃用、2035 禁止 RSA/ECC |
| 2026-12 | ML-KEM/ML-DSA/SLH-DSA 已可用；FN-DSA、HQC 仍在标准化 |

:::note
FIPS 203 = ML-KEM（原 Kyber），FIPS 204 = ML-DSA（原 Dilithium），FIPS 205 = SLH-DSA（原 SPHINCS+）。FN-DSA（原 Falcon）计划 FIPS 206，HQC 计划 FIPS 207。
:::

:::tip
经典椭圆曲线签名（ECDSA、EdDSA、Schnorr、BLS）的细节见 [椭圆曲线与签名](../../blockchain/elliptic-curve/README.md)。
:::

---

## 2. 背景：PQC 的六条技术路线

PQC 不是“一种算法”，而是一组用不同数学困难问题替代 RSA/ECC 的方案。

| 路线 | 困难问题 | 代表 | 现状 |
|---|---|---|---|
| **格** | SVP/CVP、LWE、SIS | ML-KEM、ML-DSA、FN-DSA | 主力，3 个已标准化 |
| **哈希** | 哈希函数的第二原像/抗碰撞 | SLH-DSA、LMS/XMSS | 保守，签名大，已标准化 |
| **编码** | 随机线性码译码 | Classic McEliece、HQC | McEliece 很老但公钥巨大；HQC 将成 FIPS 207 |
| **多变量** | 解多变量二次方程组 | UOV、MAYO、SNOVA | 签名小、公钥大；Rainbow 已被攻破 |
| **同源** | 同源路径问题 | SQIsign | 签名极紧凑，但慢；SIDH/SIKE 已被攻破 |
| **MPC-in-the-head** | 对称原语 + 零知识 | FAEST、MQOM、SDitH | 额外签名第三轮候选 |

### 2.1 安全模型

- **KEM**：IND-CCA2。攻击者拿到封装密文，不能区分共享密钥和随机值。
- **签名**：EUF-CMA。攻击者不能伪造新消息上的有效签名。
- **ROM/QROM**：随机预言机模型；Fiat-Shamir 类方案的安全性通常在这里证明。
- **紧归约**：很多 PQC 方案的归约不紧，所以参数要留安全余量。

“可证明安全”是设计指南，不是免死金牌。PQC 的历史反复说明：**结构越特殊，越容易被新的代数攻击打穿**（Rainbow、SIKE 都是例子）。

---

## 3. 格密码基础：从 SVP 到 MLWE

### 3.1 什么是格

一句话：格是“由一个向量组的所有整数线性组合出来的、离散的点集”。可以把它想成一张向整个空间无限延伸、但只在格点上有点的“斜网格”。

![二维格：基向量 b₁/b₂、基本平行四边形、最短向量 v 与 CVP 目标 t](/img/pqc/lattice-2d.svg)

给定 `Rⁿ` 中 `m` 个线性无关的向量 `b₁, …, bₘ`：

```text
L = { z₁b₁ + z₂b₂ + … + zₘbₘ | zᵢ ∈ Z }
```

矩阵写法 `L = B·Zᵐ`，其中 `B = [b₁ … bₘ]`。若 `m = n`，称为满秩格；若 `m < n`，格只落在一个低维子空间里。

几个容易忽略的点：

**基不是唯一的。** 同一个格可以由无穷多组基生成。例如：

```text
B  = [(1,0), (0,1)]
B' = [(1,0), (1,1)]
```

两者都生成 `Z²`，因为 `z₁(1,0) + z₂(1,1) = (z₁+z₂, z₂)`。一般地，`B' = B·U`，`U` 是行列式为 `±1` 的整数矩阵（幺模矩阵），两者生成同一个格。反过来，`[(2,0), (0,2)]` 生成的是所有坐标都为偶数的子格，和 `Z²` 不同。

**行列式衡量密度。**

```text
det(L) = |det(B)|          （方阵）
det(L) = sqrt(det(BᵀB))    （一般情形）
```

`det(L)` 等于基本平行四边形的面积（高维是体积）。`det` 越小，格点越密；越大，格点越稀。图中蓝色平行四边形就是一个基本域，面积等于 `|det B|`。

**密码学里常见的是 q-ary 格。** 给定 `A ∈ Z_q^{n×m}`：

```text
L_q(A) = { x ∈ Z^m | A·x ≡ 0 (mod q) }
```

SIS 问题就是在这个格里找短的非零向量。LWE 也可以看成格问题：`b = A·s + e` 中，`A·s` 是格点，`e` 是小噪声；已知 `A` 和 `b` 恢复 `s`，相当于找“离 `b` 最近的格点”。

**两个核心困难问题：**

- **SVP**（最短向量问题）：找 `L` 中最短的非零向量。
- **CVP**（最近向量问题）：给定 `t`，找 `L` 中离 `t` 最近的向量。

精确 SVP 是 NP-hard 的（在随机归约下）；近似 SVP 的难度随近似因子变化。格密码的安全性通常建立在**近似因子为多项式**的 GapSVP/SIVP 上。

**基的“好坏”决定了问题好不好解。** 短且接近正交的基是“好基”，SVP/CVP 容易；长而倾斜的基是“坏基”，问题很难。格密码的陷门设计（如 Falcon/NTRU）就是“公钥是坏基，私钥是好基”。ML-DSA 不走陷门路线，而是直接用 LWE 的噪声隐藏秘密：

```text
t = A·s₁ + s₂
```

`t` 是格点 `A·s₁` 加上小噪声 `s₂`；公钥只给 `t` 和 `A`，不给 `s₁`。

### 3.2 为什么格能抗量子

目前没有已知的量子多项式时间算法解 SVP/CVP。量子算法能做的加速主要是**筛法**：

- 经典筛法：约 `2^{0.292n}`。
- 量子筛法：约 `2^{0.265n}`（Laarhoven 等）。

这仍然是指数级。相比之下，Shor 对分解/离散对数是多项式级。所以格问题被认为是“post-quantum”的。

### 3.3 SIS：短整数解

给定 `A ∈ Z_q^{n×m}`，找一个非零短向量 `z ∈ Z^m`，使得：

```text
A·z = 0  (mod q),   0 < ‖z‖ ≤ β
```

Ajtai 1996 的里程碑结果：**最坏情况下的 SIVP/SVP 可以归约到平均情况下的 SIS**。这意味着“随机生成的 SIS 实例”与“最坏情况的格问题”一样难。这是格密码学的理论基石。

### 3.4 LWE：带误差的学习

Regev 2005。给定：

```text
A ∈ Z_q^{m×n},  s ∈ Z_q^n,  e ← χ^m
b = A·s + e  (mod q)
```

- **Search-LWE**：恢复 `s`。
- **Decision-LWE**：区分 `(A, b)` 和均匀随机。

Regev 证明了：**最坏情况下的 GapSVP 可以（量子地）归约到 LWE**。后来也有经典归约的版本。Search 和 Decision 在多数参数下等价。

LWE 的妙处在于：它把“格问题”变成了“带噪声的线性方程组”。加密很自然：

```text
c = (a, a·s + e + m·q/2)
解密：b - a·s ≈ m·q/2，四舍五入即可
```

但朴素 LWE 的公钥是 `O(n²)` 个元素，太大、太慢。于是有了 Ring-LWE 和 Module-LWE。

### 3.5 Ring-LWE 与 Module-LWE

**Ring-LWE**（Lyubashevsky–Peikert–Regev 2010）：

```text
R_q = Z_q[X] / (Xⁿ + 1),  n = 256
a, s, e ∈ R_q
b = a·s + e
```

一个环元素就是 256 个系数，密钥从 `O(n²)` 降到 `O(n)`。乘法可以用 NTT 加速。代价是引入了环的代数结构，理论上更“特殊”。

**Module-LWE**（Langlois–Stehlé 2015）：

```text
A ∈ R_q^{k×l},  s ∈ R_q^l,  e ∈ R_q^k
b = A·s + e
```

它是 LWE 和 RLWE 的中间地带：

- `k = l = 1` 附近接近 RLWE；
- 增大 `k, l` 可以更接近一般 LWE；
- 安全性和尺寸可以通过 `(k, l)` 连续调节。

Kyber 用 `k×k` 矩阵，Dilithium 用 `k×l` 矩阵。ML-KEM 和 ML-DSA 都建立在 Module-LWE 上。

### 3.6 NTRU

NTRU（Hoffstein–Pipher–Silverman 1998）用两个短多项式 `f, g`，公钥是：

```text
h = g / f  (mod q)
```

它的格是 NTRU 格，Falcon/FN-DSA 就基于它。NTRU 的特点是公钥和签名都比较紧凑，但解密/签名需要处理浮点或复杂的采样，工程上更难做常数时间。

### 3.7 Fiat-Shamir with aborts：Dilithium 的骨架

先看一个 Schnorr 风格的协议。公钥 `t = A·s`，私钥 `s`：

```text
Prover:   y ← 随机
          w = A·y
          c ← 挑战
          z = y + c·s
Verifier: 检查 A·z = w + c·t
```

因为：

```text
A·z = A(y + c·s) = A·y + c·A·s = w + c·t
```

问题在于：`z = y + c·s` 的分布被 `s` 平移了。攻击者收集很多 `z`，就能估计出 `s`。这就是“泄露”。

**拒绝采样（rejection sampling）**：只接受落在某个“盒子”里的 `z`，否则重来。这样被接受的 `z` 的分布与 `s` 无关。代价是签名会多次重试。

一维直觉：

```text
y ~ Uniform[-B, B]
z = y + c·s
如果无条件输出 z，分布中心被 c·s 平移
如果只接受 z ∈ [-B+β, B-β]，条件分布又变回近似均匀
```

这就是 **Fiat-Shamir with aborts**（Lyubashevsky 2009）。Dilithium 在此之上又加了两层压缩：

1. 不发送完整的 `w`，只发送它的**高位** `w₁`。
2. 用 **hint** 修正被丢掉的低位。

---

## 4. ML-DSA 的完整推导

### 4.1 参数与环

ML-DSA 使用：

```text
n = 256
q = 8380417 = 2²³ - 2¹³ + 1
R_q = Z_q[X] / (X²⁵⁶ + 1)
```

为什么是这组参数：

- `q ≡ 1 (mod 512)`，存在 512 次单位根 `ζ = 1753`，可以做长度 256 的 NTT。
- `q` 是 23-bit，系数运算可以放在 32-bit 整数里。
- `q = 2²³ - 2¹³ + 1` 让 `q` 接近 `2²³`，同时支持 NTT。

公共参数：

| 符号 | 含义 |
|---|---|
| `k, l` | 矩阵 `A` 的维度，`A ∈ R_q^{k×l}` |
| `η` | 私钥系数范围 `[-η, η]` |
| `τ` | 挑战多项式 `c` 中 ±1 的个数 |
| `γ₁` | 掩码 `y` 的系数范围 |
| `γ₂` | 舍入区间 |
| `β = τ·η` | `c·s₁` 的无穷范数上界 |
| `ω` | hint 中 1 的最大个数 |
| `d = 13` | 公钥丢弃的低位数 |

三组参数（FIPS 204 Table 1 / Table 2）：

| | ML-DSA-44 | ML-DSA-65 | ML-DSA-87 |
|---|---|---|---|
| NIST 类别 | 2 | 3 | 5 |
| `(k, l)` | (4, 4) | (6, 5) | (8, 7) |
| `η` | 2 | 4 | 2 |
| `τ` | 39 | 49 | 60 |
| `γ₁` | `2¹⁷` | `2¹⁹` | `2¹⁹` |
| `γ₂` | `(q−1)/88` | `(q−1)/32` | `(q−1)/32` |
| `β` | 78 | 196 | 120 |
| `ω` | 80 | 55 | 75 |
| 公钥 | 1312 B | 1952 B | 2592 B |
| 私钥 | 2560 B | 4032 B | 4896 B |
| 签名 | 2420 B | 3309 B | 4627 B |
| 预期重试次数 | 4.25 | 5.1 | 3.85 |

:::note
ML-DSA-65 的 `τ` 是 49，不是 60；ML-DSA-44 的 `γ₂` 在 FIPS 204 中改成了 `(q−1)/88`，这是标准化阶段的调整。
:::

### 4.2 密钥生成

#### 第一步：种子扩展

输入 32 字节随机种子 `ξ`，用 SHAKE256 扩展出：

```text
(ρ, ρ', K) ← H(ξ, 32 + 64 + 32)
```

- `ρ`：生成矩阵 `A` 的公共种子。
- `ρ'`：生成私钥 `s₁, s₂` 的种子。
- `K`：签名时生成掩码 `y` 的密钥材料。

#### 第二步：生成矩阵 A

```text
Â ← ExpandA(ρ)
```

`Â` 是 `k×l` 的矩阵，每个元素是 `R_q` 中的多项式。展开方式是：对每个 `(i, j)`，用 SHAKE128 以 `ρ || j || i` 为输入，拒绝采样出 256 个 `[0, q)` 的系数。

#### 第三步：采样短私钥

```text
s₁ ← S_η^l
s₂ ← S_η^k
```

每个系数独立均匀地取自 `[-η, η]`。`s₁` 是 `l` 个多项式，`s₂` 是 `k` 个多项式。

#### 第四步：计算公钥

```text
t = Â·ŝ₁ + s₂   (在 NTT 域计算，再逆变换)
```

展开写：

```text
t = A·s₁ + s₂  (mod q)
```

这是一个标准的 Module-LWE 样本：`A` 均匀，`s₁, s₂` 小，`t` 是公钥。

#### 第五步：Power2Round 压缩

把 `t` 拆成高位和低位：

```text
t = t₁·2^d + t₀,   d = 13
t₀ ∈ (-2¹², 2¹²]
t₁ = (t - t₀) / 2¹³
```

- `t₁` 只有约 10 bit/系数，放进公钥。
- `t₀` 是 13 bit/系数，留在私钥里。

为什么只公开 `t₁`：公钥从 `k·256·23` bit 降到 `k·256·10` bit，显著变小；`t₀` 在签名时用来计算 hint。

#### 第六步：组装密钥

```text
pk = ρ || t₁
tr = H(pk, 64)
sk = ρ || K || tr || s₁ || s₂ || t₀
```

`tr` 是公钥的哈希，签名时用来绑定公钥和消息。

### 4.3 签名：从 sigma 协议到 ML-DSA

先明确目标：签名者知道 `(s₁, s₂)`，满足 `t = A·s₁ + s₂`。要证明“我知道这个解”，但不能泄露它。

#### 第一步：消息编码

```text
M' = 0x00 || len(ctx) || ctx || M          # 纯 ML-DSA
M' = 0x01 || len(ctx) || ctx || PH(M)      # HashML-DSA
```

`ctx` 是可选上下文串（0–255 字节），用于域分离，防止跨协议重放。

#### 第二步：计算消息代表

```text
μ = H(tr || M', 64)
```

`tr` 绑定公钥，`M'` 绑定消息和上下文。

#### 第三步：生成掩码 y

```text
ρ'' = H(K || rnd || μ, 64)     # hedged 模式，rnd 是 32 字节随机数
ρ'' = H(K || μ, 64)            # deterministic 模式，rnd = 0
y = ExpandMask(ρ'', κ)          # y 的每个系数在 [-γ₁+1, γ₁]
```

`y` 是 `l` 个多项式，系数范围由 `γ₁` 控制。

#### 第四步：承诺

```text
w = A·y
```

把 `w` 拆成高位和低位：

```text
w = w₁·2γ₂ + w₀
w₀ ∈ (-γ₂, γ₂]
w₁ = HighBits(w, 2γ₂)
```

`w₁` 是承诺的高位，`w₀` 是低位。

#### 第五步：挑战

```text
c̃ = H(μ || w₁, λ/4)
c = SampleInBall(c̃)
```

- `λ/4`：ML-DSA-44 是 32 字节，65 是 48 字节，87 是 64 字节。
- `SampleInBall` 把 `c̃` 扩展成一个多项式 `c`，其中恰好有 `τ` 个系数是 `±1`，其余为 0。

为什么挑战要稀疏：`‖c‖₁ = τ`，所以：

```text
‖c·s₁‖∞ ≤ τ·η = β
```

这保证了响应 `z = y + c·s₁` 不会膨胀太多，也让安全性归约中的提取更干净。

#### 第六步：响应

```text
z = y + c·s₁
```

此时 `z` 的分布被 `c·s₁` 平移了。如果直接输出，会泄露 `s₁`。所以进入拒绝采样。

#### 第七步：三个拒绝条件

**条件 1：响应不能太大**

```text
if ‖z‖∞ ≥ γ₁ - β: restart
```

这保证被接受的 `z` 落在与 `s₁` 无关的盒子里。

**条件 2：低位不能溢出**

```text
r₀ = LowBits(w - c·s₂, 2γ₂)
if ‖r₀‖∞ ≥ γ₂ - β: restart
```

这保证 `w - c·s₂` 和 `w` 有相同的高位 `w₁`。

**条件 3：`c·t₀` 不能太大**

```text
if ‖c·t₀‖∞ ≥ γ₂: restart
```

这保证 hint 只需要修正“一个单位”的进位，不会出现多级溢出。

#### 第八步：生成 hint

```text
h = MakeHint(-c·t₀, w - c·s₂ + c·t₀)
if weight(h) > ω: restart
```

`MakeHint(z, r)` 的定义是：对每个系数，如果 `HighBits(r) ≠ HighBits(r + z)`，就置 1，否则置 0。这里：

```text
z = -c·t₀
r = w - c·s₂ + c·t₀
r + z = w - c·s₂
```

所以 `h` 标记的是：**减去 `c·t₀` 后，哪些系数的高位会变**。验证者不知道 `c·t₀`，但可以通过 `h` 做修正。

`weight(h) ≤ ω` 是为了让 hint 的编码足够小。签名中的 hint 占 `ω + k` 字节。

#### 第九步：输出签名

```text
sig = c̃ || z || h
```

### 4.4 验证：为什么能恢复 w₁

验证者拿到 `sig = (c̃, z, h)`，先检查：

```text
‖z‖∞ < γ₁ - β
weight(h) ≤ ω
```

然后重算：

```text
μ = H(H(pk, 64) || M', 64)
c = SampleInBall(c̃)
w₁' = UseHint(h, A·z - c·t₁·2^d)
```

最后检查：

```text
c̃ == H(μ || w₁', λ/4)
```

核心恒等式：

```text
A·z - c·t₁·2^d
= A(y + c·s₁) - c(t - t₀)
= A·y + c·A·s₁ - c(A·s₁ + s₂) + c·t₀
= w - c·s₂ + c·t₀
= w₁·2γ₂ + (w₀ - c·s₂ + c·t₀)
```

验证者算出的 `r = A·z - c·t₁·2^d` 等于 `w - c·s₂ + c·t₀`。如果：

- `‖w₀ - c·s₂‖∞ < γ₂ - β`（条件 2 保证），
- `‖c·t₀‖∞ < γ₂`（条件 3 保证），

那么 `w - c·s₂` 的高位仍然是 `w₁`，而 `c·t₀` 只会造成至多一次进位。hint `h` 正好记录了这些进位的位置，`UseHint` 就能把 `r` 修正回 `w₁`。

所以验证者不需要知道 `s₁, s₂, t₀`，只需要公钥 `(ρ, t₁)` 和签名 `(c̃, z, h)`。

### 4.5 `HighBits` / `LowBits` / `Power2Round` 的关系

三个函数容易混：

| 函数 | 作用 | 用途 |
|---|---|---|
| `Power2Round(t, d)` | `t = t₁·2^d + t₀` | 密钥生成，压缩公钥 |
| `HighBits(w, 2γ₂)` | 取 `w` 的高位 `w₁` | 签名承诺 |
| `LowBits(w, 2γ₂)` | 取 `w` 的低位 `w₀` | 签名检查 |
| `MakeHint` | 标记进位位置 | 签名 |
| `UseHint` | 根据 hint 修正高位 | 验证 |

`Power2Round` 用的是 `2^13`，`HighBits/LowBits` 用的是 `2γ₂`。前者压缩公钥，后者压缩签名承诺。

### 4.6 签名大小是怎么算出来的

#### 公钥

```text
pk = ρ (32 B) + k 个多项式 × 256 系数 × 10 bit / 8
```

- ML-DSA-44：`32 + 4×320 = 1312`
- ML-DSA-65：`32 + 6×320 = 1952`
- ML-DSA-87：`32 + 8×320 = 2592`

#### 私钥

```text
sk = ρ (32) + K (32) + tr (64)
     + l 个 s₁ + k 个 s₂（η=2 时 3 bit/系数，η=4 时 4 bit/系数）
     + k 个 t₀（13 bit/系数）
```

- ML-DSA-44：`128 + 4×96 + 4×96 + 4×416 = 2560`
- ML-DSA-65：`128 + 5×128 + 6×128 + 6×416 = 4032`
- ML-DSA-87：`128 + 7×96 + 8×96 + 8×416 = 4896`

#### 签名

```text
sig = c̃ (λ/4 B)
      + l 个 z（每个系数 1 + log₂γ₁ bit）
      + h（ω + k B）
```

- ML-DSA-44：`32 + 4×576 + 84 = 2420`
- ML-DSA-65：`48 + 5×640 + 61 = 3309`
- ML-DSA-87：`64 + 7×640 + 83 = 4627`

其中 `z` 的每个系数需要 `log₂(2γ₁) = 1 + log₂γ₁` bit：`γ₁=2¹⁷` 是 18 bit，`γ₁=2¹⁹` 是 20 bit。

### 4.7 安全性归约

ML-DSA 的安全性建立在两个问题上：

1. **MLWE**：从公钥 `(A, t = A·s₁ + s₂)` 恢复 `s₁, s₂`，或者区分它和均匀随机。
2. **MSIS / SelfTargetMSIS**：伪造签名需要找到短的 `z` 和挑战 `c`，使得验证等式成立。这本质上是一个 module-SIS 实例。

FIPS 204 的原话是：安全性基于 **MLWE** 和 **SelfTargetMSIS**。直观理解：

- 公钥是 MLWE 样本，所以公钥不泄露私钥。
- 签名是 Fiat-Shamir 变换后的 sigma 协议；伪造者要么破坏特殊可靠性（提取出 `s₁`），要么解决 MSIS 型问题。
- 归约不是紧的，所以参数留了余量。

安全类别：

| 参数集 | NIST 类别 | 大致经典安全 | 说明 |
|---|---|---|---|
| ML-DSA-44 | 2 | ~128 bit | 最小，适合短生命周期 |
| ML-DSA-65 | 3 | ~192 bit | 常用默认 |
| ML-DSA-87 | 5 | ~256 bit | CNSA 2.0 要求 |

:::note
ML-DSA-44 在 NIST IR 8547 中注明了：如果随机比特生成器（RBG）少于 192 bit 安全，类别会降到 1。
:::

### 4.8 实现层面的坑

- **拒绝循环的时序**：签名会重试，重试次数与私钥有关。实现要么做常数时间拒绝，要么用掩码/固定轮数策略。
- **NTT 的常数时间**：Montgomery 乘法、蝶形运算、模约减都要避免数据相关分支。
- **采样**：`ExpandA`、`ExpandS`、`ExpandMask`、`SampleInBall` 都要严格按规范做拒绝采样，否则会引入偏差。
- **故障攻击**：对一个签名做故障注入，可能恢复私钥。常见对策是“签名后自验证”或冗余计算。
- **随机数**：FIPS 204 默认 hedged 签名，`rnd` 混入 `K` 和 `μ`，降低 RNG 故障风险；deterministic 模式可复现，但更依赖 `K` 的保密性。

### 4.9 FIPS 204 与 Dilithium 3.1 的差异

标准化不是简单改名，主要有这些变化：

- **默认 hedged 签名**：Dilithium 3.1 默认确定性；FIPS 204 默认加入 32 字节 `rnd`。
- **上下文串 `ctx`**：支持 0–255 字节域分离。
- **HashML-DSA**：允许预哈希，适合大消息和流式场景。
- **外部 μ 接口**：RFC 9881 定义了 X.509 中的算法标识和外部 μ。
- **私钥可用 32 字节种子存储**：从 `ξ` 重新生成全部私钥材料。
- **编码和参数微调**：例如 ML-DSA-44 的 `γ₂` 改为 `(q−1)/88`。
- **名称**：标准里不再出现 “Dilithium”。

:::note
ML-DSA 不是唯一的格签名。Falcon 走 NTRU + hash-and-sign 路线，签名更小（约 0.65–1.46 KB），但签名端依赖浮点采样和 NTRU 陷门，实现更复杂。详见 [Falcon 与 FN-DSA](./falcon.md)。
:::

---

## 5. ML-KEM：同一套格工具的“加密侧”

ML-DSA 是签名，ML-KEM 是密钥封装。两者都基于 Module-LWE，但构造不同。

### 5.1 K-PKE

参数：`n=256`, `q=3329`, `k ∈ {2,3,4}`。

密钥生成：

```text
A ∈ R_q^{k×k}          # 由种子 ρ 展开
s, e ∈ R_q^k           # 小系数
t = A·s + e
pk = (t, ρ)
sk = s
```

加密：

```text
r, e₁, e₂ ← 小系数
u = Aᵀ·r + e₁
v = tᵀ·r + e₂ + Decompress(m)
ct = (Compress(u), Compress(v))
```

解密：

```text
m = Compress(v - sᵀ·u)
```

因为：

```text
v - sᵀu = tᵀr + e₂ + m - sᵀ(Aᵀr + e₁)
        = (As + e)ᵀr + e₂ + m - sᵀAᵀr - sᵀe₁
        = eᵀr + e₂ - sᵀe₁ + m
        ≈ m
```

误差项很小，压缩后可以恢复 `m`。

### 5.2 Fujisaki–Okamoto 变换

K-PKE 只是 IND-CPA 的。ML-KEM 用 FO 变换把它变成 IND-CCA 的 KEM：

```text
KeyGen:
  (pk, sk) = K-PKE.KeyGen(d)
  sk = (sk_PKE, pk, H(pk), z)

Encaps(pk):
  m ← 随机 32 字节
  (K, r) = G(m || H(pk))
  c = K-PKE.Encrypt(pk, m, r)
  return (K, c)

Decaps(sk, c):
  m' = K-PKE.Decrypt(sk, c)
  (K', r') = G(m' || H(pk))
  c' = K-PKE.Encrypt(pk, m', r')
  if c ≠ c':
      K' = J(z || H(c))     # 隐式拒绝
  return K'
```

关键点：

- 解密后重新加密，比较密文；不匹配就输出一个伪随机密钥，而不是报错。
- 这就是“隐式拒绝”，避免攻击者利用解密 oracle。
- `H(pk)` 做域分离，`z` 是私钥中的随机值。

### 5.3 尺寸

| | ML-KEM-512 | ML-KEM-768 | ML-KEM-1024 |
|---|---|---|---|
| NIST 类别 | 1 | 3 | 5 |
| `k` | 2 | 3 | 4 |
| 封装公钥 | 800 B | 1184 B | 1568 B |
| 解封装私钥 | 1632 B | 2400 B | 3168 B |
| 密文 | 768 B | 1088 B | 1568 B |
| 共享密钥 | 32 B | 32 B | 32 B |

ML-KEM-768 是 NIST IR 8547 推荐的默认参数集。

### 5.4 ML-KEM 与 Kyber 的差异

FIPS 203 相对 Kyber round 3 做了一些调整：

- KDF 中加入 `H(pk)`，做域分离。
- 增加公钥/密文的模数检查。
- 移除 90s 模式。
- 明确隐式拒绝的输入。
- 编码和压缩的细节固定。

这些改动不影响核心的 Module-LWE + FO 结构。

---

## 6. 其他路线：为什么 NIST 要“多样化”

格密码很强，但 NIST 不想把鸡蛋放在一个篮子里。于是有：

### 6.1 哈希签名：SLH-DSA

- Lamport 1979 一次性签名；Merkle 1979 哈希树。
- XMSS/LMS 是有状态的，适合固件签名。
- SPHINCS+ 是无状态的，用 FORS + WOTS+ + 超树。
- SLH-DSA 只依赖哈希函数，假设最保守。
- 缺点：签名大（7–30 KB）、签名慢。

适合：根 CA、固件、长期归档、需要算法多样性的场景。

### 6.2 编码密码：Classic McEliece、HQC

- McEliece 1978，基于二进制 Goppa 码的译码困难。
- 公钥巨大（256 KB–1 MB），但密文很小（96–208 B），解密快。
- HQC 用准循环码，公钥/密文几 KB，2025 年被选为第二 KEM，FIPS 207 在制定中。

适合：需要非格假设的密钥建立备份。

### 6.3 多变量：UOV、MAYO、SNOVA

- 基于解多变量二次方程组的困难性。
- 签名小、验证快，但公钥大。
- Rainbow 在 2022 年被 Beullens 用笔记本攻破，说明结构设计必须非常小心。
- UOV 是较老的方案，仍然稳健；MAYO、SNOVA、QR-UOV 在额外签名第三轮。

### 6.4 同源：SQIsign

- 基于同源路径问题。
- SIDH/SIKE 在 2022 年被 Castryck–Decru 攻破，但 CSIDH、SQIsign 等别的构造仍在。
- SQIsign 签名极紧凑（约 200 B），但签名慢、实现复杂。

### 6.5 MPC-in-the-head：FAEST、MQOM、SDitH

- 用对称原语构造零知识证明，再转成签名。
- 公钥小，签名较大，验证速度不错。
- 属于“额外签名”第三轮，尚未标准化。

---

## 7. 迁移：现在到底该做什么

### 7.1 密钥交换先走：X25519MLKEM768

目前最成熟的部署是 **混合密钥交换**：

```text
X25519 + ML-KEM-768 → X25519MLKEM768
```

- 会话密钥同时依赖 X25519 和 ML-KEM 的秘密；只要一个没被破，会话就安全。
- RFC 10024（2026-08）定义了 TLS 1.3 的三个混合组：
  - `X25519MLKEM768`
  - `SecP256r1MLKEM768`
  - `SecP384r1MLKEM1024`
- 成本：ClientHello 大约多 1.2 KB，可能从 1 个包变成 2 个包。
- 部署现状：Chrome 131+、Firefox 132+、Safari 26+、OpenSSL 3.5+、Go 1.24+ 默认支持；OpenSSH 10.0 默认 `mlkem768x25519-sha256`。

### 7.2 签名迁移：ML-DSA 是主力

- X.509：RFC 9881 定义了 ML-DSA 的 OID 和私钥格式。
- 库支持：OpenSSL 3.5、BoringSSL、Go、Java 24（JEP 497）、.NET 10、BouncyCastle 等。
- OpenSSH 在 2026-12 加入了复合 `ML-DSA-87 + ECDSA P-384` 签名类型（尚未默认启用）。
- 证书链会明显变大：ML-DSA-44 公钥 1312 B、签名 2420 B；一张证书链可能到几 KB 到十几 KB。

### 7.3 时间表

- **NIST IR 8547 最终版（2026-10-27）**：
  - RSA、ECDSA、EdDSA、DH、ECDH、MQV 等量子脆弱算法：**2030 年后弃用，2035 年后禁止**。
  - 注意：这里的“弃用”不是立即禁用，而是“可以使用但需自担风险”。
- **美国联邦高价值系统（EO 14412 / OMB M-26-15）**：
  - 密钥建立：2030-12-31 前迁移。
  - 数字签名：2031-12-31 前迁移。
  - TLS 1.3：2030-01-02 前支持。
- **CNSA 2.0（NSA）**：
  - 国家安全系统要求 ML-KEM-1024、ML-DSA-87、AES-256、SHA-384/512。
  - 时间窗口大致 2025–2030 过渡，2030–2033 完成。

### 7.4 工程清单

1. **清点资产**：哪些协议、库、证书、固件、HSM 用了 RSA/ECC。
2. **优先 HNDL**：长期机密数据先上混合密钥交换。
3. **保持 crypto agility**：算法可配置、可灰度和回滚。
4. **容量评估**：TLS 握手、证书链、JWT、DNS、二维码、智能卡、IoT 缓冲区。
5. **HSM/固件**：确认厂商的 ML-KEM/ML-DSA 支持路线。
6. **测试**：混合组、回落、代理、负载均衡、WAF、旧客户端。
7. **侧信道与故障**：要求实现通过常数时间测试和故障注入测试。
8. **合规**：FIPS 140-3 验证、CNSA 2.0、行业监管。

### 7.5 主要风险

- **实现漏洞**：KyberSlash 之类的时序问题说明“算法安全 ≠ 实现安全”。
- **侧信道**：拒绝采样、NTT、解压缩都可能泄露。
- **故障攻击**：签名故障可能恢复私钥。
- **随机数**：hedged 签名是缓解，不是万能药。
- **协议尺寸**：大证书、大握手会撞上 MTU、DNS UDP 限制、JWT header 限制。
- **降级攻击**：混合组要正确实现，不能允许攻击者剥离 PQ 部分。
- **混合组合器的证明**：RFC 10024 的安全性分析是针对 TLS 1.3 握手的，不能随便搬到别的协议；其他协议参考 SP 800-227。

---

## 8. 学习路径

### 8.1 先读标准

- [FIPS 203: ML-KEM](https://csrc.nist.gov/pubs/fips/203/final)
- [FIPS 204: ML-DSA](https://csrc.nist.gov/pubs/fips/204/final)
- [FIPS 205: SLH-DSA](https://csrc.nist.gov/pubs/fips/205/final)
- [NIST IR 8547: Transition to PQC](https://csrc.nist.gov/pubs/ir/8547/final)
- [RFC 10024: Hybrid Key Agreement for TLS 1.3](https://www.rfc-editor.org/rfc/rfc10024.html)
- [RFC 9881: ML-DSA in X.509](https://www.rfc-editor.org/rfc/rfc9881.html)

### 8.2 原始论文

- Shor, *Polynomial-Time Algorithms for Prime Factorization and Discrete Logarithms on a Quantum Computer* (1994/1997).
- Ajtai, *Generating Hard Instances of Lattice Problems* (1996).
- Regev, *On Lattices, Learning with Errors, Random Linear Codes, and Cryptography* (2005).
- Lyubashevsky, Peikert, Regev, *On Ideal Lattices and Learning with Errors over Rings* (2010).
- Lyubashevsky, *Fiat-Shamir with Aborts* (2009/2012).
- Langlois, Stehlé, *Worst-Case to Average-Case Reductions for Module Lattices* (2015).
- CRYSTALS-Dilithium / CRYSTALS-Kyber 提交文档。

### 8.3 综述与教材

- Peikert, *A Decade of Lattice Cryptography* (2016).
- Regev, *The Learning with Errors Problem* (2009).
- Boneh & Shoup, *A Graduate Course in Applied Cryptography*.
- Bernstein, Buchmann, Dahmen, *Post-Quantum Cryptography*.
- NIST PQC 会议论文和候选方案评论。

### 8.4 代码

- `pq-crystals/dilithium`、`pq-crystals/kyber`：参考实现。
- `open-quantum-safe/liboqs`：多算法 C 库。
- OpenSSL 3.5+、BoringSSL、Go `crypto/mlkem`：生产级实现。
- RustCrypto `pqcrypto`、`fips204` 等社区实现。

---

## 9. 一页速查

| 问题 | 答案 |
|---|---|
| PQC 和 QKD 是一回事吗？ | 不是。PQC 是经典算法抗量子；QKD 是量子物理分发密钥。 |
| RSA/ECC 什么时候不能用？ | NIST 路线：2030 后弃用，2035 后禁止；联邦高价值系统更早（2030/2031）。 |
| 现在最该部署什么？ | TLS 1.3 混合密钥交换 `X25519MLKEM768`。 |
| 签名用什么？ | ML-DSA-65 常用默认；高安全用 ML-DSA-87；需要非格假设用 SLH-DSA。 |
| ML-DSA 的安全性基于什么？ | MLWE + SelfTargetMSIS。 |
| 为什么签名这么大？ | 需要发送 `z`（`l` 个多项式）、挑战种子 `c̃` 和 hint `h`；没有离散对数那种“一个标量”的压缩。 |
| 为什么签名会重试？ | 拒绝采样，防止 `z` 泄露私钥；重试次数 4.25/5.1/3.85。 |
| 为什么公钥要丢低 13 位？ | 压缩公钥；低位 `t₀` 留在私钥里用于 hint。 |
| 为什么挑战是稀疏的？ | 让 `‖c·s₁‖∞ ≤ τη = β`，控制响应大小，保证提取。 |
| 格密码为什么抗量子？ | 没有已知量子多项式算法解 SVP/CVP；量子筛法只给指数级的小加速。 |

---

## 10. 一条主线

如果把整篇压缩成一条线：

```text
Shor 破坏 RSA/ECC
  → 换困难问题
  → 格：SVP/CVP ← LWE ← Ring-LWE ← Module-LWE
  → MLWE 公钥：t = A·s₁ + s₂
  → Schnorr 式 sigma 协议：w = A·y, z = y + c·s₁
  → 拒绝采样：只接受“不泄露 s₁”的 z
  → Fiat-Shamir：c = H(μ, w)
  → 压缩：只发 w 的高位 w₁，用 hint 修正低位
  → ML-DSA
```

ML-DSA 的优雅之处在于：它把“证明我知道一个格上的短向量”变成了一个**几 KB 的签名**，同时把公钥压到 1–3 KB。代价是签名会重试、实现要非常小心、证书和握手会变大。

---

## 参考

- NIST FIPS 203, *Module-Lattice-Based Key-Encapsulation Mechanism Standard*, 2024.
- NIST FIPS 204, *Module-Lattice-Based Digital Signature Standard*, 2024.
- NIST FIPS 205, *Stateless Hash-Based Digital Signature Standard*, 2024.
- NIST IR 8547, *Transition to Post-Quantum Cryptography Standards*, final, October 2026.
- RFC 10024, *Post-Quantum Traditional (PQ/T) Hybrid Key Agreement Mechanisms for TLS 1.3*, August 2026.
- RFC 9881, *ML-DSA Algorithm Identifiers for X.509*, October 2025.
- CRYSTALS-Dilithium specification, version 3.1 and FIPS 204 changes.
- CRYSTALS-Kyber specification, version 3.0 and FIPS 203 changes.
