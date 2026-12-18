---
slug: "/Wiki/blockchain/solana/transaction"
title: Solana Transaction：Legacy、v0 与 v1
description: Solana 交易的签名与消息结构、legacy/v0/v1 三种格式、v1 transactionConfig、资源限制、RPC 读取与常见错误。以 Agave v4.5.1 源码为基线。
---

## 1. 结构总览 {#overview}

Solana 交易由两部分组成：

```text
Transaction = Signatures + Message
```

- **Signatures**：对消息字节的签名，通常是 Ed25519 64 字节签名；数量由消息 header 的 `num_required_signatures` 决定。
- **Message**：账户列表、最近 blockhash、指令列表，以及版本相关的元数据。

Solana 目前有三种交易/消息格式：

| | Legacy | v0 | v1 |
|---|---|---|---|
| 消息版本前缀 | 无（首字节是 header） | `0x80` | `0x81`（129） |
| 最大序列化大小 | 1,232 B | 1,232 B | **4,096 B** |
| Address Lookup Table | 不支持 | 支持 | **不支持** |
| 账户地址 | 内联 | 静态 + ALT 加载 | **全部内联** |
| 资源限制 | ComputeBudget 指令 | ComputeBudget 指令 | **message `TransactionConfig`** |
| 最大顶层指令数 | 64 | 64 | 64 |
| 单指令账户数上限 | 255 | 255 | 255 |
| 最大签名数 | header 决定（受大小限制） | 同左 | 12 |
| 最大账户数（runtime 锁定） | 64 | 64 | 96（v4.5.1 源码） |
| 重复账户 | 允许 | 允许 | **拒绝**（`AccountLoadedTwice`） |
| 最大 priority fee | 按 CU 单价计算 | 按 CU 单价计算 | **总 lamports** |

[`transaction_limits.rs`][A-tx-limits]、[`transaction_meta.rs`][A-tx-meta]、[SIMD-0385](https://github.com/solana-foundation/solana-improvement-documents/blob/main/proposals/0385-transaction-v1.md)、[SIMD-0596](https://github.com/solana-foundation/solana-improvement-documents/blob/main/proposals/0596-increase-txv1-account-lock-limit-to-96.md)

> 本文以 Agave `v4.5.1` 的源码和 feature set 为准；v1 由 `enable_tx_v1`（SIMD-0385）控制，账户上限提升相关的 feature 是 `increase_tx_v1_account_lock_limit`（SIMD-0596）。[`feature-set/src/lib.rs`][A-feature-v1]

## 2. Legacy 与 v0 {#legacy-v0}

### 2.1 共同结构

```text
Message:
  header: {
    num_required_signatures,
    num_readonly_signed_accounts,
    num_readonly_unsigned_accounts
  }
  account_keys: [Pubkey]
  recent_blockhash: Hash
  instructions: [CompiledInstruction]
```

`CompiledInstruction`：

```text
program_id_index: u8
accounts: [u8]        # 索引到 account_keys / loaded addresses
data: [u8]
```

签名顺序和 `account_keys` 前 `num_required_signatures` 个账户一一对应。

### 2.2 Legacy

- 无地址表；所有账户都在消息里。
- 大小上限 1,232 字节。
- 资源限制通过 ComputeBudget 程序指令设置：

```text
SetComputeUnitLimit(units)
SetComputeUnitPrice(micro_lamports_per_cu)
RequestHeapFrame(bytes)
SetLoadedAccountsDataSizeLimit(bytes)
```

### 2.3 v0

- 消息首字节是 `0x80`（版本前缀），后面是 header。
- 支持 Address Lookup Table（ALT）：消息里可以引用地址表，按表展开只读/可写账户。
- 大小仍为 1,232 字节。
- 资源限制仍通过 ComputeBudget 指令设置。
- 版本化交易的 RPC 读取需要 `maxSupportedTransactionVersion`（v0 对应 `0`）。

## 3. v1：消息自带 TransactionConfig {#v1}

v1 的目标有两点：把交易大小上限提高到 4,096 字节，并把资源/费用配置从 ComputeBudget 指令移到消息的固定位置，方便网络在不解码整条指令流的情况下按 priority fee 排序。[SIMD-0385](https://github.com/solana-foundation/solana-improvement-documents/blob/main/proposals/0385-transaction-v1.md)

### 3.1 Wire 布局

```text
VersionByte              u8 = 0x81 (129)
LegacyHeader             [u8; 3]
TransactionConfigMask    u32 LE
LifetimeSpecifier        [u8; 32]        # 近期 blockhash
NumInstructions          u8              # 最多 64
NumAddresses             u8              # 最多 96（v4.5.1）
Addresses                [ [u8; 32] ; NumAddresses ]
ConfigValues             [ [u8; 4] ; popcount(mask) ]
InstructionHeaders       [ (u8, u8, u16) ; NumInstructions ]
InstructionPayloads      [ InstructionPayload ; NumInstructions ]
Signatures               [ [u8; 64] ; num_required_signatures ]
```

InstructionHeader/Payload：

```text
InstructionHeader:
  program_id_index: u8
  num_accounts: u8
  data_len: u16 LE

InstructionPayload:
  account_indices: [u8; num_accounts]
  data: [u8; data_len]
```

和 legacy/v0 的关键差异：

- **签名在尾部**，没有长度前缀，数量由 header 里的 `num_required_signatures` 决定；legacy/v0 的签名在消息前。
- **指令有固定宽度 header**，不再是 compact-u16 的长度前缀。
- **账户全部内联**，没有 address table lookup 字段。
- **资源限制在消息头部的 `TransactionConfigMask` + `ConfigValues`**，不再从 ComputeBudget 指令读取。

### 3.2 TransactionConfigMask

`TransactionConfigMask` 是 `u32` 位图，每个置位/置位对对应 `ConfigValues` 中的 4 字节槽：

| 位 | 字段 | 编码 |
|---|---|---|
| `[0, 1]` | `priority_fee` | 两位都必须置位；占 8 字节 u64 LE（**总 lamports**） |
| `[2]` | `compute_unit_limit` | 4 字节 u32 LE |
| `[3]` | `loaded_accounts_data_size_limit` | 4 字节 u32 LE |
| `[4]` | `heap_size` | 4 字节 u32 LE |

[`UiTransactionConfig`][A-tx-client]、[`TransactionConfig` 解析][A-tx-meta]

如果只设置了 `[0, 1]` 中的一位，按 SIMD-0385 是无效交易。v1 的 `ConfigValues` 按置位顺序排列，不是固定偏移的大结构体。

### 3.3 未设置时的默认值（重点）

v1 的“未设置”**不是** legacy/v0 的 200k/64MiB 默认：

| 字段 | legacy/v0 未设置 | v1 未设置 |
|---|---|---|
| `compute_unit_limit` | 按指令类型默认累加（3k/200k，clamp 1.4M） | **0 CU** |
| `loaded_accounts_data_size_limit` | 64 MiB | **0 bytes** |
| `heap_size` | 32 KiB | **32 KiB**（唯一有默认值的字段） |
| `priority_fee` | 0 | 0 |

[`VersionedTransactionConfiguration` 默认值][A-tx-meta]

因此发送 v1 交易时必须显式设置：

```text
computeUnitLimit             # 否则 0 CU，执行即 ComputationalBudgetExceeded
loadedAccountsDataSizeLimit  # 否则 0 bytes，加载账户数据会失败
```

`heapSize` 可以不设（默认 32 KiB）；`priorityFee` 可以不设（0）。

### 3.4 v1 的限制与 clamp

[`try_into_config`][A-tx-meta]：

- `compute_unit_limit`：`min(value, 1_400_000)`；
- `loaded_accounts_data_size_limit`：`min(value, 64 MiB)`；
- `heap_size`：必须在 `32 KiB..=256 KiB` 且是 1024 的倍数，否则 `SanitizeFailure`；
- `priority_fee`：**总 lamports**，不乘 CU limit。

[`transaction_limits.rs`][A-tx-limits] 还检查：

- 序列化大小 ≤ `v1::MAX_TRANSACTION_SIZE`（4,096 B）；
- 签名数 ≤ 12；
- 静态账户数 ≤ 96；
- 顶层指令数 ≤ 64；
- 单指令账户数 ≤ 255；
- 账户不能重复（`validate_unique_account_keys` → `AccountLoadedTwice`）。

### 3.5 v1 里的 ComputeBudget 指令

**v1 的配置路径不扫描 ComputeBudget 指令。** `VersionedTransactionConfiguration::try_from_sanitized_message` 对 `VersionedMessage::V1` 直接读取 `message.config`；只有 Legacy/V0 才调用 `ComputeBudgetInstructionDetails::try_from`。[`try_from_sanitized_message`][A-tx-meta]

这意味着：

- 在 v1 里放 `SetComputeUnitLimit` / `SetComputeUnitPrice` / `RequestHeapFrame` / `SetLoadedAccountsDataSizeLimit` **不会改变** v1 的配置；
- 它们仍会作为指令执行：ComputeBudget 程序的 `Entrypoint` 是固定 150 CU 的 no-op，并占一个指令位置；[`compute-budget` 程序][A-cb-program]
- 不要用 ComputeBudget 指令给 v1 配预算，应在消息的 `transactionConfig` 里设置。

### 3.6 v1 的 priority fee

legacy/v0：

```text
priority_fee = ceil(compute_unit_price_micro_lamports * compute_unit_limit / 1_000_000)
```

v1：

```text
priority_fee = config.priority_fee   # 直接是总 lamports
```

[`TransactionConfiguration`][A-tx-meta]、[`get_fee_for_message_with_configuration`][A-bank-fee]

`getFeeForMessage` 的 v1 测试直接验证了这一点：`response = TEST_SIGNATURE_FEE + PRIORITY_FEE`，没有乘 CU limit。[`getFeeForMessage` v1 测试][A-rpc-fee-test]

`compute_unit_price_in_microlamports()` 只是为了展示/比较而反算：

```text
effective_price = priority_fee_lamports * 1_000_000 / compute_unit_limit
```

它不是 v1 的输入字段；v1 记录的是总费用，不是单价。

### 3.7 v1 的账户与地址表

- **不支持 ALT**：`address_table_lookups` 固定为 `None`，所有账户直接内联在 `Addresses` 中；[`UiMessage` 编码][A-tx-client]
- **账户上限 96**：v4.5.1 的 `transaction_limits.rs` 写的是 `MAX_V1_ACCOUNTS = 96`，测试覆盖 96 合法、97 非法；SIMD-0596 的 feature `increase_tx_v1_account_lock_limit` 也在 feature set 中，主网是否已激活以 feature 状态为准；[`transaction_limits.rs`][A-tx-limits]、[`feature-set`][A-feature-96]
- **重复地址拒绝**：`validate_unique_account_keys` 返回 `AccountLoadedTwice`；
- 因为所有地址内联，v1 不再需要从 ALT 解析 `loaded_addresses`；`RuntimeTransaction` 的 `ResolvedTransactionView` 路径仍会做账户去重检查。

### 3.8 RPC 读取 v1

读取 v1 交易/区块时要设置 `maxSupportedTransactionVersion: 1`（或者更大的上限）：

- `getTransaction` / `getBlock` 的 `VersionedTransactionWithStatusMeta::validate_version` 在 `maxSupportedTransactionVersion` 未设置且交易是版本化交易时返回 `UnsupportedTransactionVersion`；[`validate_version`][A-tx-version]
- `getBlock` 的 `maxSupportedTransactionVersion` 只影响 `transactionDetails=full/accounts` 的解码路径；`signatures`/`none` 不解码交易；[getBlock 文档](./get-block.md)
- `getFeeForMessage` 可以直接对 v1 消息的 base64 序列化做估算；[`getFeeForMessage` v1 测试][A-rpc-fee-test]

RPC 的编码大小上限也有版本差异：[`decode_wire`][A-rpc-v1-size]

| 编码 | v1 上限 | legacy/v0 上限 |
|---|---|---|
| base64 | 5,464 编码字节 / 4,096 原始字节 | 1,644 / 1,232 |
| base58 | 保持 1,683 编码字节（不为 v1 扩容） | 1,683 / 1,232 |

base64 路径通过前缀 `gQ`（`0x81` 的 base64 高 6 位特征）判断可能是 v1+，再选 4,096 上限；base58 仍是旧的 1,232 限制。

### 3.9 JSON 中的 v1 配置

v1 消息在 JSON 里包含 `transactionConfig`，位置在 `message` 内；字段为：[`UiTransactionConfig`][A-tx-client]

```json
{
  "message": {
    "transactionConfig": {
      "priorityFee": 42,
      "computeUnitLimit": 200000,
      "loadedAccountsDataSizeLimit": 1048576,
      "heapSize": null
    }
  }
}
```

- `priorityFee` 是总 lamports；
- `computeUnitLimit` 是 v1 的 CU limit；
- `loadedAccountsDataSizeLimit` 是 v1 的账户数据预算；
- `heapSize` 为 null 表示默认 32 KiB。

他处不要再用 `transactionDetails` 里的 ComputeBudget 指令去推算这些字段；v1 的权威来源是 `message.transactionConfig`。

## 4. 计算单元与优先费（跨版本） {#compute}

详细公式见 [Solana Compute Unit：CU 与 CU limit](./compute-units.md)。这里只列和交易格式相关的差异：

| | Legacy / v0 | v1 |
|---|---|---|
| CU limit 来源 | `SetComputeUnitLimit` 指令；未设置按指令类型累加 | `config.computeUnitLimit`；未设置 = 0 |
| CU 默认 | builtin 3,000 / 非 builtin 200,000，clamp 1.4M | 无默认；必须显式设置 |
| Priority fee 来源 | `SetComputeUnitPrice` 的 micro-lamports/CU | `config.priorityFee` 总 lamports |
| Priority fee 计算 | `ceil(price * limit / 1e6)` | 直接使用 `priorityFee` |
| heap 默认 | 32 KiB | 32 KiB |
| loaded accounts 默认 | 64 MiB | 0（必须显式设置） |

[`TransactionConfiguration`][A-tx-meta]、[`check_compute_budget_and_limits`][A-bank-check]

## 5. 构建示例 {#examples}

### 5.1 Legacy / v0（web3.js）

```ts
import {
  Connection, Keypair, SystemProgram, PublicKey, LAMPORTS_PER_SOL,
  TransactionMessage, VersionedTransaction,
} from '@solana/web3.js'

const conn = new Connection('https://api.mainnet-beta.solana.com')
const from = Keypair.fromSecretKey(/* 64 bytes */)
const to = new PublicKey('...')

const ix = SystemProgram.transfer({
  fromPubkey: from.publicKey,
  toPubkey: to,
  lamports: 0.01 * LAMPORTS_PER_SOL,
})

const { blockhash } = await conn.getLatestBlockhash()
const msg = new TransactionMessage({
  payerKey: from.publicKey,
  recentBlockhash: blockhash,
  instructions: [ix],
}).compileToV0Message()

const tx = new VersionedTransaction(msg)
tx.sign([from])
const sig = await conn.sendTransaction(tx)
console.log('sig', sig)
```

### 5.2 v1（@solana/kit 示意）

```ts
import {
  createTransactionMessage, pipe,
  setTransactionMessageFeePayerSigner,
  setTransactionMessageLifetimeUsingBlockhash,
  setTransactionMessageConfig,
  appendTransactionMessageInstruction,
} from '@solana/kit'

const message = pipe(
  createTransactionMessage({ version: 1 }),
  (m) => setTransactionMessageFeePayerSigner(payer, m),
  (m) => setTransactionMessageLifetimeUsingBlockhash(latestBlockhash, m),
  (m) => setTransactionMessageConfig({
    computeUnitLimit: 1_000,              // 必须显式设置
    loadedAccountsDataSizeLimit: 64 * 1024, // 必须显式设置
    priorityFeeLamports: 1_000n,          // 总 lamports
  }, m),
  (m) => appendTransactionMessageInstruction(instruction, m),
)
```

> API 名称以所用 `@solana/kit` 版本为准；核心是：v1 用 `message.config` 设置资源，不追加 ComputeBudget 指令。

## 6. 常见错误与排查 {#pitfalls}

1. **v1 没设 `computeUnitLimit`**：默认 0 CU，执行即 `ComputationalBudgetExceeded`。
2. **v1 没设 `loadedAccountsDataSizeLimit`**：默认 0 bytes，加载账户数据失败。
3. **v1 还在追加 ComputeBudget 指令**：不会改变 v1 配置，只浪费指令位置和 150 CU/条。
4. **把 v1 的 `priorityFee` 当单价**：它是总 lamports；legacy/v0 的 `SetComputeUnitPrice` 才是 micro-lamports/CU。
5. **v1 里引用 ALT**：v1 不支持地址表；v0 才支持。
6. **v1 账户重复**：返回 `AccountLoadedTwice`，需要去重。
7. **v1 交易超过 4,096 B 或签名超过 12/账户超过 96/指令超过 64**：sanitize 失败。
8. **读取 v1 没设 `maxSupportedTransactionVersion: 1`**：`getTransaction`/`getBlock` 返回 `UnsupportedTransactionVersion`。
9. **用 base58 返回 v1 大交易**：base58 仍受 1,232 字节限制；v1 大交易用 `base64`。
10. **以为 `getFeeForMessage` 在 v1 也按 `price * limit` 算**：v1 直接加总 `priorityFee`。

## 7. 从发送到可消费数据 {#pipeline}

签名返回之后，Leader 执行、Entry 与 shred 广播、跟随节点重放，以及 Geyser、Yellowstone、RPC 的观察边界，见[交易执行与数据路径](./data-path.md)。其中包含[已执行的只读对账实验](./data-path.md#experiment)，并说明确认等级、重复事件、分叉与历史账户状态的限制。

相关接口与机制：

- [getBlock 源码路径](./get-block.md)：区块读取、`maxSupportedTransactionVersion`、`computeUnitsConsumed` 的返回路径。
- [Compute Unit：CU 与 CU limit](./compute-units.md)：v1/legacy 的预算与消耗差异。
- [Solana AccountsDB](./accounts-db.md)：账户状态与交易执行结果的落盘。

## 8. 参考 {#sources}

- [SIMD-0385: Transaction V1](https://github.com/solana-foundation/solana-improvement-documents/blob/main/proposals/0385-transaction-v1.md)
- [SIMD-0596: Increase transaction v1 account lock limit](https://github.com/solana-foundation/solana-improvement-documents/blob/main/proposals/0596-increase-txv1-account-lock-limit-to-96.md)
- [SIMD-0296: Larger transactions](https://github.com/solana-foundation/solana-improvement-documents/blob/main/proposals/0296-larger-transactions.md)
- Agave 仓库：[anza-xyz/agave](https://github.com/anza-xyz/agave)
- 本文固定提交：[`71c3b6a`](https://github.com/anza-xyz/agave/commit/71c3b6a03aa6cb829635b3a1b57c5be3a4352250)

[A-tx-limits]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/runtime-transaction/src/transaction_limits.rs#L16-L85
[A-tx-meta]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/runtime-transaction/src/transaction_meta.rs#L60-L215
[A-tx-view]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/runtime-transaction/src/transaction_view.rs#L45-L112
[A-bank-fee]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/runtime/src/bank.rs#L3585-L3615
[A-bank-check]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/runtime/src/bank/check_transactions.rs#L168-L210
[A-rpc-v1-size]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/rpc/src/rpc.rs#L4724-L4775
[A-rpc-fee-test]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/rpc/src/rpc.rs#L10990-L11025
[A-feature-v1]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/feature-set/src/lib.rs#L1493-L1497
[A-feature-96]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/feature-set/src/lib.rs#L1604-L1608
[A-cb-program]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/programs/compute-budget/src/lib.rs#L1-L9
[A-tx-client]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/transaction-status-client-types/src/lib.rs#L100-L260
[A-tx-version]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/transaction-status/src/lib.rs#L498-L520
