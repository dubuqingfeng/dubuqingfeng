---
slug: "/Wiki/blockchain/solana/get-block"
title: Solana RPC：getBlock 源码路径（Agave v4.5.1）
description: 以 Agave v4.5.1 为基线，追踪 getBlock 的参数默认值、commitment 分支、交易状态水位、Blockstore 构建、编码压缩和错误/null 边界。
---

## 1. 具体问题与结论 {#question}

`getBlock` 看起来只是“按 slot 取一个区块”，但它同时回答了几个不同的问题：

- 这个 slot 在当前节点眼里**是否已经足够 final/confirmed**；
- 这个节点的**交易历史服务**是否已经写完这笔块所需的元数据；
- Blockstore 里是否还有这个块的**完整 entries、父块哈希、奖励、时间和交易状态**；
- 返回时要不要带完整交易、只带签名、带账户，还是不带交易；
- 版本化交易（v0/v1）在当前请求配置下能不能解码。

读完应能回答：

- 为什么默认 `commitment` 是 `finalized`，而 `processed` 会被直接拒绝；
- 为什么开了 RPC 但没开 `--enable-rpc-transaction-history` 时 `getBlock` 报错；
- `max_complete_transaction_status_slot` 与 `max_complete_and_rooted_transaction_status_slot` 分别在等什么；
- Agave v4.5.1 中 Alpenglow 开关怎样改变 `confirmed` 的 `getBlock` 行为；
- `transactionDetails: "none"` 为什么没有省掉服务端的块读取；
- 什么时候返回 JSON-RPC 错误，什么时候返回 `null`；
- `maxSupportedTransactionVersion` 在什么情况下必须设置；
- v4.4.1 到 v4.5.1 在 `getBlock` 上具体改了什么。

本文固定 **Agave `v4.5.1`**，提交 [`71c3b6a03aa6cb829635b3a1b57c5be3a4352250`](https://github.com/anza-xyz/agave/commit/71c3b6a03aa6cb829635b3a1b57c5be3a4352250)。对照版本为 `v4.4.1`（[`5bb30402`](https://github.com/anza-xyz/agave/commit/5bb304027fe1a166b02cb26dc8c161593f416fca)）。

### 结论先行 {#conclusions}

1. **`getBlock` 是账本/Blockstore 查询，不是 Bank 账户状态查询。** 它从 Blockstore 的 entries、SlotMeta、rewards、blocktime/blockheight 和 transaction status 列构造块，而不是从某个 Bank 读账户。[`get_block`][A-rpc-get]、[`get_complete_block`][A-bs-complete]
2. **必须先开交易历史。** `check_if_transaction_history_enabled()` 在方法入口第一行执行；`enable_rpc_transaction_history` 默认 `false`，未开启直接返回 `-32011 TransactionHistoryNotAvailable`。[`check_if_transaction_history_enabled`][A-rpc-hist]、[`JsonRpcConfig` 默认值][A-rpc-default-hist]
3. **默认配置是 `finalized` + `json` + `full` + `rewards=true`。** 旧的 `getBlock(slot, "base64")` 位置参数仍被 `RpcEncodingConfigWrapper::Deprecated` 接受，其余字段走默认值。[`get_block` 配置处理][A-rpc-config]、[`RpcBlockConfig`][A-config-block]、[`RpcEncodingConfigWrapper`][A-config-wrapper]
4. **`processed` 不支持。** `check_is_at_least_confirmed()` 只允许 `confirmed` 和 `finalized`；低于 `confirmed` 返回 `-32602` invalid params。[`check_is_at_least_confirmed`][A-rpc-check-commit]
5. **两条可用性分支。** `slot ≤ highest_super_majority_root` 走 finalized 路径；否则只有请求 `commitment=confirmed` 且 `confirmed_bank.status_cache_ancestors()` 包含该 slot 时走 confirmed 路径；其他情况返回 `-32004 BlockNotAvailable`。[`get_block` 分支][A-rpc-final]、[A-rpc-confirmed]
6. **两条分支都要等交易状态写完。** `TransactionStatusService` 先推进 `max_complete_transaction_status_slot`（frozen bank 的状态写入完成），再在同一 `(slot, bank_id)` 同时 frozen + rooted 时推进 `max_complete_and_rooted_transaction_status_slot`；`slot` 超过对应水位返回 `-32014 BlockStatusNotAvailableYet`。[`RootedTransactionStatusTracker`][A-tss]、[`check_blockstore_writes_complete`][A-rpc-checks]
7. **v4.5.1 的关键变化正是水位门控。** finalized 分支改为等 `max_complete_and_rooted_transaction_status_slot`；confirmed 分支在 Alpenglow 未启用时等 `max_complete_transaction_status_slot`，Alpenglow 启用后也改为等 rooted 水位。[`get_block` v4.5.1][A-rpc-get]
8. **`getBlock` 至少构造完整 `VersionedConfirmedBlock`。** 即使 `transactionDetails` 是 `none` 或 `signatures`，Blockstore 仍会把每笔交易映射到 `transaction_status_cf`；这些选项只影响最终编码和响应体大小，不减少服务端读块/读状态的成本。[`build_versioned_confirmed_block`][A-bs-build]、[`encode_with_options`][A-tx-encode]
9. **`blockhash` 是最后一个 entry 的 hash，`previousBlockhash` 是父块最后一个 entry 的 hash。** 两者都要求父块可用且完整（`require_previous_blockhash=true`）；否则 `ParentEntriesUnavailable`。[`build_versioned_confirmed_block`][A-bs-build]
10. **版本化交易需要 `maxSupportedTransactionVersion`。** 返回完整交易或 accounts 时，若交易是版本化的且请求未设置该字段，返回 `-32015 UnsupportedTransactionVersion`；`base58`/`binary` 与 `maxSupportedTransactionVersion ≥ 1` 组合直接 invalid params。[`validate_version`][A-tx-version]、[`validate_max_supported_transaction_version_for_encoding`][A-rpc-encode-check]
11. **内部 Blockstore 错误不一定变成 JSON-RPC 错误。** 两个分支都用 `result.ok()` 把部分 `BlockstoreError` 转成 `Ok(None)`（JSON `null`）；只有 `check_blockstore_root` / `check_slot_cleaned_up` / BigTable `BlockNotFound` 等显式映射的路径才返回错误。[`get_block` finalized 分支][A-rpc-final]、[A-rpc-confirmed]

### 版本与证据边界 {#versions}

| 对象 | 固定基线 | 本文能证明什么 |
| --- | --- | --- |
| Agave 主路径 | `v4.5.1`，提交 [`71c3b6a`](https://github.com/anza-xyz/agave/commit/71c3b6a03aa6cb829635b3a1b57c5be3a4352250) | 该版本的 JSON-RPC 参数、两条分支、交易历史水位、Blockstore 构建、编码和错误映射 |
| 对照版本 | `v4.4.1`，提交 [`5bb30402`](https://github.com/anza-xyz/agave/commit/5bb304027fe1a166b02cb26dc8c161593f416fca) | 仅用于第 9 节的差异对照 |
| 实验 E1 | 2026-12-18，本地源码断言 | 38 项 v4.5.1 源码结构和分支断言；不是 RPC 运行期测试 |
| 实验 E2 | 未执行 | 需要开启交易历史的 validator；文中标为待验证 |

:::note
本文不把“主网最终性宣传语”当作接口契约。2026 年 Alpenglow 迁移背景下的协议语义变化很快；本文按 v4.5.1 源码中的 `is_alpenglow_enabled()` 分支描述。
:::

## 2. 最小心智模型 {#model}

![getBlock 的源码路径：入口校验、finalized/confirmed 分支、Blockstore 构建与编码](/img/blockchain/solana-get-block.svg)

把 `getBlock` 看成一条带门控的读取链：

```text
JSON-RPC getBlock(slot, config)
  → 交易历史开关检查
  → 配置默认值与版本/编码校验
  → commitment 至少 confirmed
  → slot 与 highest_super_majority_root 比较
      ├─ finalized 路径：等 rooted 水位 → get_rooted_block
      └─ confirmed 路径：等 confirmed bank 包含 slot → 等水位 → get_complete_block
  → Blockstore 构建 VersionedConfirmedBlock
  → ConfirmedBlock::encode_with_options
  → UiConfirmedBlock（或 BlockstoreError → 错误 / null）
```

| 对象 | 作用 | 不能由它单独推出的结论 |
| --- | --- | --- |
| `RpcBlockConfig` | encoding、transactionDetails、rewards、commitment、maxSupportedTransactionVersion | 没有 `minContextSlot`；不是历史快照选择器 |
| `RpcEncodingConfigWrapper` | 兼容旧式位置参数 `encoding` 字符串 | 旧格式下其他字段全走默认值 |
| `highest_super_majority_root` | 判断块是否“足够 finalized”的缓存根 | 不等于 Blockstore 的 `max_root`，也不是某个 Bank 的 slot |
| `max_complete_transaction_status_slot` | frozen bank 的交易状态批写入水位 | 不是 finality；不保证块已 root |
| `max_complete_and_rooted_transaction_status_slot` | 同一 `(slot, bank_id)` 同时 frozen + rooted 的水位 | 不是 `getBlock` 的分支条件本身，而是水位门控 |
| `VersionedConfirmedBlock` | Blockstore 构建出的完整块 | 不是最终 JSON；还要经过 `encode_with_options` |
| `UiConfirmedBlock` | JSON-RPC 返回结构 | `transactions` / `signatures` / `rewards` 都可能缺省 |
| `SlotMeta` | 某个 slot 的 shred/entry 元数据 | `is_full()` 不代表已 root，也不代表交易状态写完 |

## 3. 参数、默认值与兼容写法 {#params}

JSON-RPC 签名：

```text
getBlock(slot: u64, config?: RpcBlockConfig | UiTransactionEncoding)
```

`RpcBlockConfig` 的字段：[`RpcBlockConfig`][A-config-block]

| 字段 | 默认 | 行为 |
|---|---|---|
| `encoding` | `json` | `binary`、`base58`、`base64`、`json`、`jsonParsed` |
| `transactionDetails` | `full` | `full`、`signatures`、`none`、`accounts` |
| `rewards` | `true` | 是否返回块级 `rewards`；同时影响每笔交易 `meta.rewards` |
| `commitment` | `finalized` | 只允许 `confirmed` / `finalized`；`processed` → -32602 |
| `maxSupportedTransactionVersion` | 无 | 返回 full/accounts 时，版本化交易必须满足的上限 |

几个容易忽略的细节：

1. **旧式位置参数还会被接受。** `getBlock(slot, "base64")` 走 `RpcEncodingConfigWrapper::Deprecated(Some(Base64))`，`convert_to_current()` 生成只设置了 `encoding` 的 `RpcBlockConfig`，其余字段默认。[`RpcEncodingConfigWrapper`][A-config-wrapper]
2. **`commitment` 默认值是 `finalized`。** `config.commitment.unwrap_or_default()` 使用 `CommitmentConfig::default()`；不是 `confirmed`。[`get_block` 配置处理][A-rpc-config]
3. **`commitment=processed` 直接拒绝。** `check_is_at_least_confirmed()` 用 `Error::invalid_params` 返回 -32602，不会回退到 confirmed。[`check_is_at_least_confirmed`][A-rpc-check-commit]
4. **没有 `minContextSlot`。** `RpcBlockConfig` 没有该字段；不要把它和 `getAccountInfo` / `getTransaction` 的配置混用。[`RpcBlockConfig`][A-config-block]
5. **`transactionDetails: "none"` 不等于 `rewards only` 的轻量读取。** Blockstore 仍会完整构建块并读取交易状态；`none` 只是最后不输出 `transactions` 和 `signatures`。[`encode_with_options`][A-tx-encode]
6. **`rewards=false` 同时影响两个地方。** 顶层 `rewards` 变成 `None`，每笔交易的 `meta.rewards` 也被设为 `OptionSerializer::None` / `None`。[`VersionedTransactionWithStatusMeta::encode`][A-tx-txencode]、[`build_simple_ui_transaction_status_meta`][A-tx-encode]

## 4. 调用链与交易状态水位 {#flow}

### 4.1 从 JSON-RPC 到异步处理

`getBlock` 在 RPC trait 中注册为 `#[rpc(meta, name = "getBlock")]`，处理函数把请求转给 `JsonRpcRequestProcessor::get_block(slot, config).await`。[`getBlock` 注册][A-rpc-reg]、[`getBlock` handler][A-rpc-handler]

`get_block` 本身是 async 函数，但 Blockstore 读取是同步阻塞的，因此用 `runtime.spawn_blocking` 包住 `get_rooted_block` / `get_complete_block`；编码阶段也单独走 `spawn_blocking`。[`get_block`][A-rpc-get]

### 4.2 为什么需要交易状态水位

`get_rooted_block` / `get_complete_block` 在构建 `VersionedConfirmedBlock` 时，会对每笔交易执行：

```text
signature = transaction.signatures[0]
meta = transaction_status_cf.get((signature, slot))
if meta is None:
    return Err(MissingTransactionMetadata)
```

[`map_transactions_to_statuses`][A-bs-map]

交易状态不是块 entry 写入的同一时刻就有的；`TransactionStatusService` 异步消费 `TransactionStatusMessage`，把状态写入 `transaction_status_cf`。如果 RPC 在 entry 已完整、但状态还没写完时读块，就会缺元数据。

因此 v4.5.1 用两个原子水位挡住“过早读取”：

| 水位 | 何时推进 | 语义 |
|---|---|---|
| `max_complete_transaction_status_slot` | frozen bank 的交易状态批写完后 `fetch_max(bank.slot())` | 该 slot 的**交易状态**已写入 |
| `max_complete_and_rooted_transaction_status_slot` | 同一 `(slot, bank_id)` 既在 `frozen_banks` 又在 `rooted_banks` 后推进 | 该 slot 既 frozen 又 rooted，且状态已写入 |

[`RootedTransactionStatusTracker`][A-tss]、[`TransactionStatusService::write_transaction_status_batch`][A-tss-frozen]

两个原子在 validator 启动时都初始化为 `blockstore.max_root()`；所以历史块不受影响，水位只阻挡新近写入的 slot。[`initialize_rpc_transaction_history_services`][A-validator]

### 4.3 水位门控的三种场景

```text
finalized 分支：总是检查 max_complete_and_rooted_transaction_status_slot
confirmed 分支：Alpenglow 未启用 → 检查 max_complete_transaction_status_slot
                Alpenglow 已启用 → 检查 max_complete_and_rooted_transaction_status_slot
```

[`get_block` v4.5.1][A-rpc-get]

测试覆盖了这两类等待：

- `test_rooted_get_block_waits_for_transaction_history`：`max_complete` 已到但 `max_complete_and_rooted` 落后时，`confirmed` 和 `finalized` 都返回 `-32014`。[`test_rooted_get_block_waits_for_transaction_history`][A-tests-block]
- `test_confirmed_get_block_waits_for_transaction_history_under_alpenglow`：Alpenglow 未启用时 `confirmed` 可以读到；启用后同样的 `confirmed` 请求被 `-32014` 挡住，直到 `max_complete_and_rooted` 也追上。[`test_confirmed_get_block_waits_for_transaction_history_under_alpenglow`][A-tests-block]

## 5. 两条分支：finalized 与 confirmed {#branches}

### 5.1 分支选择

```text
commitment = config.commitment.unwrap_or_default()  # 默认 finalized
if slot <= block_commitment_cache.highest_super_majority_root():
    finalized 路径
else if commitment.is_confirmed():
    confirmed 路径
else:
    Err(BlockNotAvailable)
```

[`get_block` 分支][A-rpc-final]、[A-rpc-confirmed]

注意：

- `commitment=finalized` 但 `slot > highest_super_majority_root` 时不会走 confirmed 路径，直接 `-32004`。
- `commitment=confirmed` 时，如果 `slot ≤ highest_super_majority_root`，仍然走 finalized 路径（`get_rooted_block`），不是 `get_complete_block`。
- 只有在 `slot > root` 且 `commitment=confirmed` 时，才进入 confirmed 分支。

### 5.2 Finalized 路径

```text
check_blockstore_writes_complete(
    slot,
    max_complete_and_rooted_transaction_status_slot
)
result = blockstore.get_rooted_block(slot, true)
check_blockstore_root(result, slot)
if result.is_err() and bigtable configured:
    bigtable.get_confirmed_block(slot)
else:
    check_slot_cleaned_up(result, slot)
encode_with_options(...)
```

[`get_block` finalized 分支][A-rpc-final]

关键行为：

1. **水位未到**：`slot > max_complete_and_rooted_transaction_status_slot` → `-32014 BlockStatusNotAvailableYet`。[`check_blockstore_writes_complete`][A-rpc-checks]
2. **`get_rooted_block` 要求 root**：`get_rooted_block` 先 `check_lowest_cleanup_slot(slot)`，再要求 `is_root(slot)`，否则 `SlotNotRooted`；然后走 `get_complete_block`。[`get_rooted_block`][A-bs-rooted]
3. **错误映射**：`check_blockstore_root` 在 `slot ≥ blockstore.max_root()` 时返回 `-32004 BlockNotAvailable`；`is_skipped(slot)` 时返回 `-32007 SlotSkipped`；其他错误不立刻抛出，继续走后续逻辑（可能变成 `null`）。如果这里已经返回错误，不会进入 BigTable 回退。[`check_blockstore_root`][A-rpc-checks]
4. **BigTable 回退**：本地 `get_rooted_block` 失败但 `check_blockstore_root` 未拦截（通常是旧 slot 的 `SlotCleanedUp` / `SlotUnavailable`）且配置了 `bigtable_ledger_storage` 时，调用 `get_confirmed_block(slot)`；如果 BigTable 返回 `BlockNotFound` → `-32009 LongTermStorageSlotSkipped`；其他错误通过 `.ok()` 可能变成 `null`。[`get_block` finalized 分支][A-rpc-final]、[`check_bigtable_result`][A-rpc-checks]
5. **清理检查**：BigTable 分支未返回时，`check_slot_cleaned_up` 在 `result` 为 `SlotCleanedUp` 或 `slot < first_available_block` 时返回 `-32001 BlockCleanedUp`。[`check_slot_cleaned_up`][A-rpc-checks]
6. **slot 0 特判**：finalized 分支编码后把 `blockTime` 设为 `genesis_creation_time()`，`blockHeight` 设为 `0`。[`get_block` finalized 分支][A-rpc-final]

### 5.3 Confirmed 路径

```text
confirmed_bank = self.bank(Some(CommitmentConfig::confirmed()))
if confirmed_bank.status_cache_ancestors().contains(&slot):
    max_complete_slot =
        if is_alpenglow_enabled(): max_complete_and_rooted...
        else: max_complete_transaction_status_slot
    check_blockstore_writes_complete(slot, max_complete_slot)
    result = blockstore.get_complete_block(slot, true)
    result.ok().map(ConfirmedBlock::from).map(encode...)
else:
    Err(BlockNotAvailable)
```

[`get_block` confirmed 分支][A-rpc-confirmed]

关键行为：

1. **可见性来自 `confirmed_bank.status_cache_ancestors()`**：不是 `blockstore.is_root(slot)`，也不是 `block_commitment_cache` 的 root；是 confirmed commitment 对应的 Bank 的 status cache 祖先集合。
2. **水位门控随 Alpenglow 切换**：`bank_forks.migration_status().is_alpenglow_enabled()` 为 true 时使用 rooted 水位，否则使用 complete 水位。[`get_block` confirmed 分支][A-rpc-confirmed]
3. **`get_complete_block` 不要求 root**：它直接调用 `do_get_complete_block_with_components(... allow_dead_slots=false)`；confirmed 分支也没有调用 `check_blockstore_root` 或 `check_slot_cleaned_up`。[`get_complete_block`][A-bs-complete]
4. **`blockTime` / `blockHeight` 回填**：如果 Blockstore 的 `blocktime_cf` / `block_height_cf` 还没写（异步列），从 `bank_forks.get(slot)` 的 `bank.clock().unix_timestamp` 和 `bank.block_height()` 补上。[`get_block` confirmed 分支][A-rpc-confirmed]
5. **错误变成 null**：`result.ok()` 把 Blockstore 错误直接转成 `None`，所以 confirmed 分支的内部错误通常表现为 JSON `null`，而不是 `-32004` 等错误。[`get_block` confirmed 分支][A-rpc-confirmed]

### 5.4 两条分支对比

| | Finalized 分支 | Confirmed 分支 |
|---|---|---|
| 进入条件 | `slot ≤ highest_super_majority_root` | `commitment=confirmed` 且 `slot > root` 且 confirmed bank 包含 slot |
| 水位 | `max_complete_and_rooted_transaction_status_slot` | Alpenglow：rooted 水位；否则 complete 水位 |
| Blockstore 调用 | `get_rooted_block(slot, true)` | `get_complete_block(slot, true)` |
| 是否要求 `is_root` | 是 | 否 |
| root/跳过检查 | `check_blockstore_root` → -32004 / -32007 | 无；失败可成 `null` |
| 清理检查 | `check_slot_cleaned_up` → -32001 | 无；失败可成 `null` |
| BigTable 回退 | 有 | 无 |
| `blockTime`/`blockHeight` | Blockstore 列；slot 0 特判 | 缺失时从 Bank 回填 |
| 典型失败 | -32004/-32014/-32007/-32001/-32009 | -32004/-32014 或 `null` |

## 6. Blockstore 内部：块是怎么拼出来的 {#blockstore}

`get_rooted_block` 和 `get_complete_block` 最终都走 `do_get_complete_block_with_components` 和 `build_versioned_confirmed_block`。两者的区别只在入口约束：

- `get_rooted_block`：先 `check_lowest_cleanup_slot(slot)`，再 `is_root(slot)`；不是 root 返回 `SlotNotRooted`。[`get_rooted_block`][A-bs-rooted]
- `get_complete_block`：不检查 `is_root`，直接调用 `do_get_complete_block_with_components(..., allow_dead_slots=false)`。[`get_complete_block`][A-bs-complete]

### 6.1 组件读取

`do_get_complete_block_with_components` 的步骤：

1. `meta_cf.get(slot)` 取 `SlotMeta`；没有 → `SlotUnavailable`。
2. `slot_meta.is_full()` 必须为 true；`is_full` 的定义是 `last_index` 存在且 `consumed == last_index + 1`；否则 `SlotUnavailable`。[`SlotMeta::is_full`][A-meta-full]
3. `get_slot_components_with_shred_info(slot, slot_meta.replay_fec_set_index, false)` 取 `BlockComponent` 列表；为空 → `SlotUnavailable`。[`do_get_complete_block_with_components`][A-bs-do]、[`get_slot_components_with_shred_info`][A-bs-components]
4. 逆序找最后一个 `BlockComponent::EntryBatch(entries)`，取最后一条 `entry.hash` 作为 `blockhash`；找不到会 `panic!("Rooted slot {slot:?} must have blockhash")`。[`do_get_complete_block_with_components`][A-bs-do]
5. 遍历 `EntryBatch` 里的交易并 `sanitize()`；`sanitize` 失败只 `warn!`，不中断构建。[`do_get_complete_block_with_components`][A-bs-do]

`SlotMetaV3` 和 `BlockComponent` 在 v4.4.1 就已存在；当前 `BlockComponent` 有 `EntryBatch(Vec<Entry>)` 和 `BlockMarker(VersionedBlockMarker)` 两个变体，v4.5.1 把 marker 里的 `BlockId` 从 `Hash` 类型化为独立类型。`VersionedBlockMarker` 覆盖 BlockHeader、UpdateParent、BlockFooter、GenesisCertificate 等 marker；这些 marker 不进入 `getBlock` 的 entries/交易列表，也不参与 blockhash。[`SlotMetaV3`][A-meta-slot]、[`BlockComponent` / `VersionedBlockMarker`][A-bc]

`getBlock` 不使用 footer/finalization cert；blockhash 只来自最后一个 `EntryBatch` 的最后 entry。`replay_fec_set_index` 用于在发生过 UpdateParent 时跳过前面的乐观前缀。[`do_get_complete_block_with_components`][A-bs-do]

### 6.2 块头字段、父块哈希、奖励和时间

`build_versioned_confirmed_block`：[`build_versioned_confirmed_block`][A-bs-build]

- **`previous_blockhash`**：读 `slot_meta.parent_slot` 的 `SlotMeta` 和父块 components；要求父块 `is_full`，取父块最后一个 `EntryBatch` 的最后 entry hash。父块不可用且 `require_previous_blockhash=true` → `ParentEntriesUnavailable`。`getBlock` 两个分支都传 `true`。
- **`parent_slot`**：`slot_meta.parent_slot.unwrap()`；full slot 应有 parent。
- **`rewards` / `num_partitions`**：`read_rewards(slot)` 读 `rewards_cf`；没有记录时返回空 rewards、`num_partitions=None`。
- **`block_time` / `block_height`**：读 `blocktime_cf` / `block_height_cf`；源码注释明确说这两个列是异步写入的，可能为 `None`。
- **`transactions`**：`map_transactions_to_statuses(slot, iterator)`，对每笔交易以 `(signature, slot)` 查 `transaction_status_cf`；缺任何一笔 → `MissingTransactionMetadata`。[`map_transactions_to_statuses`][A-bs-map]

`VersionedConfirmedBlock` 转 `ConfirmedBlock` 时，把交易映射为 `TransactionWithStatusMeta::Complete`；然后进入 `ConfirmedBlock::encode_with_options`。[`ConfirmedBlock` / `VersionedConfirmedBlock`][A-tx-confirmed]

## 7. 编码、过滤与版本控制 {#encoding}

### 7.1 `transactionDetails`

`ConfirmedBlock::encode_with_options` 按 `options.transaction_details` 生成 `UiConfirmedBlock`：[`encode_with_options`][A-tx-encode]

| 值 | `transactions` | `signatures` | 说明 |
|---|---|---|---|
| `full`（默认） | `Some(Vec<EncodedTransactionWithStatusMeta>)` | `None` | 完整交易 + meta |
| `signatures` | `None` | `Some(Vec<String>)` | 只输出签名列表；**不做版本校验** |
| `none` | `None` | `None` | 两者都不输出；仍完整读块和状态 |
| `accounts` | `Some(...)` | `None` | 每笔交易编码成 `EncodedTransaction::Accounts`（签名 + 账户列表），meta 是简化版 `UiTransactionStatusMeta` |

`accounts` 走 `build_json_accounts`，对 legacy/v0/v1 message 分别解析账户；v0 会结合 `meta.loaded_addresses` 得到 loaded accounts。[`VersionedTransactionWithStatusMeta::build_json_accounts`][A-tx-accounts]

`rewards`：`show_rewards` 为 false 时顶层 `rewards` 为 `None`，每笔交易的 meta.rewards 也被清空；`num_reward_partitions` 来自 `self.num_partitions`，如果为 `Some` 则仍输出。[`encode_with_options`][A-tx-encode]、[`VersionedTransactionWithStatusMeta::encode`][A-tx-txencode]

### 7.2 `encoding`

`encoding` 映射到 `VersionedTransaction::encode_with_meta`：[`VersionedTransactionWithStatusMeta::encode`][A-tx-txencode]、[`VersionedTransaction::encode_with_meta`][A-tx-json]

| `encoding` | 输出 | 备注 |
|---|---|---|
| `binary` | `EncodedTransaction::LegacyBinary(base58)` | 兼容旧客户端；仍用 base58 字符串 |
| `base58` | `EncodedTransaction::Binary(base58, Base58)` | 与 `maxSupportedTransactionVersion ≥ 1` 冲突 → -32602 |
| `base64` | `EncodedTransaction::Binary(base64, Base64)` | 适合大交易；不触发 base58 限制 |
| `json` | `EncodedTransaction::Json(UiTransaction)` | 默认；message 用 JSON 结构 |
| `jsonParsed` | `EncodedTransaction::Json(UiTransaction)` + 解析后的指令/meta | 解析失败退化为 `PartiallyDecoded`；meta 走 `parse_ui_transaction_status_meta` |

`jsonParsed` 的 meta 解析在 `parse_ui_transaction_status_meta` 中做：把 inner instructions 解析成 parsed 指令，保留 logs、balances、return data、compute units 等；`rewards=false` 时把 meta.rewards 清掉。[`parse_ui_transaction_status_meta`][A-tx-encode]

### 7.3 `maxSupportedTransactionVersion`

`VersionedTransactionWithStatusMeta::validate_version` 的规则：[`validate_version`][A-tx-version]

| 请求值 | 交易版本 | 结果 |
|---|---|---|
| `None` | legacy | `Ok(None)`，响应里 `version` 省略 |
| `None` | v0/v1 | `Err(UnsupportedTransactionVersion(version))` → -32015 |
| `Some(_)` | legacy | `Ok(Some(legacy))`，响应里 `version: "legacy"` |
| `Some(max)` | vN，`N ≤ max` | `Ok(Some(N))` |
| `Some(max)` | vN，`N > max` | `Err(UnsupportedTransactionVersion(N))` → -32015 |

两个容易忽略的点：

1. **只有 `full` / `accounts` 触发版本校验。** `signatures` 只取 `transaction.signature`，`none` 不编码交易，因此即使块内有版本化交易，不设置 `maxSupportedTransactionVersion` 也不会触发 -32015。
2. **base58/binary 与 `maxSupportedTransactionVersion ≥ 1` 冲突。** `validate_max_supported_transaction_version_for_encoding` 在进入 Blockstore 之前就返回 invalid params。[`validate_max_supported_transaction_version_for_encoding`][A-rpc-encode-check]

### 7.4 响应形状

`UiConfirmedBlock` 字段：[`UiConfirmedBlock`][A-tx-client]

```json
{
  "previousBlockhash": "...",
  "blockhash": "...",
  "parentSlot": 123,
  "transactions": [],
  "rewards": [],
  "numRewardPartitions": 4,
  "blockTime": 1700000000,
  "blockHeight": 12345
}
```

`transactions` / `signatures` / `rewards` / `numRewardPartitions` / `blockTime` / `blockHeight` 都带 `skip_serializing_if = "Option::is_none"`，所以缺失时字段直接不出现；`previousBlockhash`、`blockhash`、`parentSlot` 始终存在。[`UiConfirmedBlock`][A-tx-client]

## 8. 错误与 null 的边界 {#errors}

### 8.1 JSON-RPC 错误

| 错误码 | 触发条件 | 源码位置 |
|---|---|---|
| `-32011` TransactionHistoryNotAvailable | `enable_rpc_transaction_history=false` | [`check_if_transaction_history_enabled`][A-rpc-hist] |
| `-32602` invalid params | `commitment` 低于 confirmed；base58/binary + `maxSupportedTransactionVersion ≥ 1` | [`check_is_at_least_confirmed`][A-rpc-check-commit]、[`validate...`][A-rpc-encode-check] |
| `-32014` BlockStatusNotAvailableYet | slot 超过对应交易状态水位 | [`check_blockstore_writes_complete`][A-rpc-checks] |
| `-32004` BlockNotAvailable | finalized 且 slot 超过 root；confirmed 且 slot 不在 confirmed bank 祖先；`slot ≥ blockstore.max_root()` | [`get_block`][A-rpc-get]、[`check_blockstore_root`][A-rpc-checks] |
| `-32007` SlotSkipped | `blockstore.is_skipped(slot)` | [`check_blockstore_root`][A-rpc-checks] |
| `-32001` BlockCleanedUp | `SlotCleanedUp` 或 `slot < first_available_block` | [`check_slot_cleaned_up`][A-rpc-checks] |
| `-32009` LongTermStorageSlotSkipped | BigTable 返回 `BlockNotFound` | [`check_bigtable_result`][A-rpc-checks] |
| `-32015` UnsupportedTransactionVersion | 版本化交易未设置/超过 `maxSupportedTransactionVersion` | [`validate_version`][A-tx-version] |

[`RpcCustomError` 与错误码][A-errors]

### 8.2 什么时候返回 `null`

`get_block` 返回 `Result<Option<UiConfirmedBlock>>`；以下路径可能 `Ok(None)`：

1. **Confirmed 分支的 `result.ok()`**：`get_complete_block` 返回任意 `BlockstoreError` 都变成 `None`，没有 `check_blockstore_root` / `check_slot_cleaned_up` 映射。[`get_block` confirmed 分支][A-rpc-confirmed]
2. **Finalized 分支的 `result.ok()`**：`get_rooted_block` 失败但 `check_blockstore_root` 没有报错（slot 小于 max_root 且不是 skipped），且没有 BigTable 或 BigTable 也没返回可编码块时，`None`。[`get_block` finalized 分支][A-rpc-final]
3. **BigTable 的其他错误**：`check_bigtable_result` 只映射 `BlockNotFound`；其他错误 `bigtable_result.ok()` 为 `None`。[`check_bigtable_result`][A-rpc-checks]

这意味着客户端不能把 `null` 简单地当成“这个 slot 不存在”；要结合 `commitment`、错误码、节点日志和本地 ledger 状态判断。

## 9. v4.5.1 与 v4.4.1 的变化 {#changes}

对比 [`v4.4.1`][A-441-rpc] 和 [`v4.5.1`][A-rpc-get]：

| 行为 | v4.4.1 | v4.5.1 | 影响 |
|---|---|---|---|
| Finalized 分支水位 | 检查 `max_complete_transaction_status_slot` | 检查 `max_complete_and_rooted_transaction_status_slot` | finalized 块必须等状态写且块已 root |
| Confirmed 分支水位 | 检查 `max_complete_transaction_status_slot` | Alpenglow 关闭：complete；Alpenglow 开启：rooted | Alpenglow 下 confirmed 不再能早于 rooted 水位读块 |
| 水位跟踪 | 只有 `max_complete_transaction_status_slot` | 新增 `RootedTransactionStatusTracker` 和 rooted 原子 | 需要同时追踪同一 `(slot, bank_id)` 的 frozen/rooted |
| 水位初始化 | `blockstore.max_root()` | 两个水位都初始化为 `blockstore.max_root()` | 历史块不受影响 |
| 交易序列化 | legacy `Transaction` 用 `bincode::serialize` | legacy `Transaction` 用 `wincode::serialize` | `binary`/`base58`/`base64` 的 legacy 交易序列化实现切换；是否字节等价需单独比对，本文未做运行期验证 |
| BlockMarker | `BlockId` 为 `Hash` | `BlockId` 类型化；marker 构造器仅在 dev-context 暴露 | 主要是类型和测试/API 边界 |
| getBlock 读取逻辑 | `get_rooted_block` / `get_complete_block` | 同左 | Blockstore 构建路径没有变化；`SlotMetaV3`/`BlockComponent` 在 v4.4.1 就已存在 |
| getTransaction 等相邻接口 | 部分用 `max_complete_transaction_status_slot` | 使用 `highest_complete_transaction_history_root`（root 与 rooted 水位的较小值） | 与 `getBlock` 共享“交易历史可用性”语义，但 `getBlock` 自己仍按分支检查 |

v4.5.1 新增的相关测试：

- `test_rooted_get_block_waits_for_transaction_history`：[`rpc/src/rpc.rs` 第 8708 行][A-tests-block]
- `test_confirmed_get_block_waits_for_transaction_history_under_alpenglow`：[`rpc/src/rpc.rs` 第 8736 行][A-tests-block]

## 10. 复现实验 {#experiments}

### E1：v4.5.1 源码断言（已执行） {#e1}

环境：2026-12-18，本地下载 Agave `v4.5.1` 源码文件，不启动 validator。脚本：[`get_block_source_assert.py`](/examples/solana/get_block_source_assert.py)。

```bash
python3 get_block_source_assert.py /path/to/agave
```

结果：**38 PASS / 0 FAIL**。

| 组 | 覆盖的关键断言 | 结果 |
|---|---|---|
| gate | 交易历史开关、`TransactionHistoryNotAvailable` | PASS |
| defaults | 默认 `json`、`rewards=true`、`commitment=default`、`check_is_at_least_confirmed` | PASS |
| finalized | `highest_super_majority_root` 分界、rooted 水位、`get_rooted_block(slot, true)`、BigTable 回退、slot 0 特判 | PASS |
| confirmed | `is_confirmed()`、`status_cache_ancestors`、Alpenglow 切换、`get_complete_block(slot, true)`、bank 回填 time/height | PASS |
| errors | `BlockStatusNotAvailableYet`、`BlockNotAvailable`/`SlotSkipped`、`BlockCleanedUp`、base58 限制、错误码集合 | PASS |
| tss | `RootedTransactionStatusTracker`、frozen/rooted 记录、两个原子水位 | PASS |
| validator | 两个水位都以 `blockstore.max_root()` 初始化 | PASS |
| blockstore | `is_root` 要求、`allow_dead_slots=false`、`replay_fec_set_index`、父块/状态缺失错误、blockhash 来源、rewards/time/height 读取 | PASS |
| encode | 四种 `transactionDetails`、版本校验、`JsonParsed` meta 解析 | PASS |
| types | `RpcBlockConfig`、`UiConfirmedBlock`、`BlockComponent` 字段 | PASS |

源码结构和分支存在，不等于某个具体 RPC 端点在某 slot 的返回内容；后者需要运行期实验。

### E2：RPC 观察（未执行） {#e2}

本次环境没有启动带交易历史的 validator，也没有对公共 RPC 发起运行期请求。以下步骤标为待验证：

1. 启动带 `--enable-rpc-transaction-history` 的本地 validator，生成若干 slot；
2. 调用 `getBlock(slot)`，确认默认 `finalized`、`json`、`full`、`rewards=true`；
3. 调用 `getBlock(slot, {"commitment":"confirmed"})`，对比 `slot ≤ root` 与 `slot > root` 的返回；
4. 调用 `getBlock(slot, {"transactionDetails":"signatures","rewards":false})`，确认 `transactions` 消失、`signatures` 出现、顶层 `rewards` 和 `meta.rewards` 都消失；
5. 调用 `getBlock(slot, {"encoding":"jsonParsed"})`，观察 parsed/partially decoded 指令；
6. 用版本化交易（v0/v1）测试不设置与设置 `maxSupportedTransactionVersion` 的差异；
7. 用 `base58` + `maxSupportedTransactionVersion: 1` 确认 -32602；
8. 关闭 `--enable-rpc-transaction-history`，确认 -32011；
9. 在 Alpenglow 开关开启/关闭的测试环境对比 `confirmed` 的 -32014 水位行为。

预期现象（待验证）：上述断言与源码分支一致；实际返回还受节点 ledger、BigTable、清理水位和 RPC 网关限制影响。

## 11. 工程含义与资料 {#tradeoffs}

### 11.1 `getBlock` 与其他接口的边界

| 需求 | 更合适的接口 | 说明 |
|---|---|---|
| 一个 slot 的完整块 | `getBlock` | 交易多时响应大；可用 `transactionDetails` / `encoding` 控制 |
| 一个 slot 是否在链上 | `getBlocks` / `getBlockCommitment` | `getBlocks` 只返回 slot 列表；`getBlockCommitment` 返回 stake commitment |
| 某个签名对应的交易 | `getTransaction` | 不需要拉整块；按签名查 slot，再取单笔 |
| 一个 slot 的时间 | `getBlockTime` | 只读 blocktime 列，支持 BigTable 回退 |
| 账户状态 | `getAccountInfo` / `getMultipleAccounts` | 走 Bank/AccountsDB，不是 Blockstore 块构建 |

### 11.2 设计取舍

| 选择 | 收益 | 代价 |
|---|---|---|
| 默认 `finalized` | 与“已确认账本”语义一致 | 最新 slot 需要等 final；对延迟敏感的场景要显式 `confirmed` |
| 交易历史与 RPC 分离 | 节点可以不开历史，节省磁盘/CPU | `getBlock` 等接口必须显式开启 `--enable-rpc-transaction-history` |
| 两套水位 | 避免状态未写完时 RPC 读到半成品 | 客户端会看到 -32014 的短暂窗口；Alpenglow 下窗口变长到 rooted 水位 |
| `getBlock` 总是构建完整块 | 语义统一；`transactionDetails` 只影响输出 | `none`/`signatures` 不能降低服务端读块成本 |
| 版本化交易需要显式 max version | 老客户端不会静默误解新交易 | 调用方必须设置，否则 -32015 |
| 内部错误可退化为 null | RPC 不把底层细节全部暴露 | 客户端无法仅凭 null 区分“缺失/清理/状态未完成” |

### 11.3 使用建议

- **现代块查询显式设置 `maxSupportedTransactionVersion`**（例如 `0` 或 `1`），并优先 `encoding: "jsonParsed"` 或 `"base64"`；避免大块用 `base58`/`binary`。
- **默认 `finalized`**；需要最新确认状态时显式传 `commitment: "confirmed"`，并接受可能收到 `-32014` 或 `null`。
- **`transactionDetails` 按需选择**：只要签名用 `signatures`；只要奖励用 `none` + `rewards=true`；要账户列表用 `accounts`。
- **对 `null` 做重试/降级**：区分 `-32004`（不可用）、`-32014`（状态未完成，可重试）、`-32001`（已清理，应查归档）、`-32015`（客户端修 max version）。
- **大块查询不要假设一次返回**：`getBlock` 没有分页；按 slot 循环，或先 `getBlocks` 再取需要的块；注意 RPC 网关响应大小限制。

## 12. 相关阅读与资料 {#sources}

- [Solana AccountsDB（Agave v4.4.1）](./accounts-db.md)：写缓存、索引、tombstone、快照与 LtHash。
- [Solana RPC：getAccountInfo 与 getProgramAccounts 源码路径](./rpc-account-queries.md)：账户接口的 Bank/AccountsDB 路径。
- [Solana SVM（Agave v4.4.1）](./svm.md)：交易批处理、账户上下文与程序运行时。
- [Solana 交易与数据路径](./data-path.md)：Leader、shred、重放、Geyser 与 RPC 的观察边界。
- [Solana：交易](./transaction.md)：交易结构、签名与指令。
- Agave 仓库：[anza-xyz/agave](https://github.com/anza-xyz/agave)。
- 本文固定提交：[`71c3b6a`](https://github.com/anza-xyz/agave/commit/71c3b6a03aa6cb829635b3a1b57c5be3a4352250)。

[A-rpc-get]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/rpc/src/rpc.rs#L1441-L1576
[A-rpc-reg]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/rpc/src/rpc.rs#L3921-L3928
[A-rpc-handler]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/rpc/src/rpc.rs#L4517-L4525
[A-rpc-config]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/rpc/src/rpc.rs#L1444-L1462
[A-rpc-final]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/rpc/src/rpc.rs#L1464-L1516
[A-rpc-confirmed]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/rpc/src/rpc.rs#L1517-L1575
[A-rpc-checks]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/rpc/src/rpc.rs#L1366-L1430
[A-rpc-encode-check]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/rpc/src/rpc.rs#L2817-L2833
[A-rpc-check-commit]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/rpc/src/rpc.rs#L2808-L2815
[A-rpc-hist]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/rpc/src/rpc.rs#L328-L333
[A-rpc-default-hist]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/rpc/src/rpc.rs#L199-L222
[A-config-block]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/rpc-client-types/src/config.rs#L275-L282
[A-config-wrapper]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/rpc-client-types/src/config.rs#L244-L267
[A-tx-client]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/transaction-status-client-types/src/lib.rs#L42-L118
[A-tx-encode]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/transaction-status/src/lib.rs#L332-L390
[A-tx-confirmed]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/transaction-status/src/lib.rs#L252-L300
[A-tx-version]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/transaction-status/src/lib.rs#L498-L520
[A-tx-txencode]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/transaction-status/src/lib.rs#L522-L556
[A-tx-accounts]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/transaction-status/src/lib.rs#L557-L600
[A-tx-json]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/transaction-status/src/lib.rs#L635-L715
[A-bs-rooted]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/ledger/src/blockstore.rs#L4214-L4225
[A-bs-complete]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/ledger/src/blockstore.rs#L4227-L4240
[A-bs-do]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/ledger/src/blockstore.rs#L4275-L4373
[A-bs-build]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/ledger/src/blockstore.rs#L4375-L4443
[A-bs-map]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/ledger/src/blockstore.rs#L4445-L4478
[A-bs-components]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/ledger/src/blockstore.rs#L5101-L5122
[A-meta-slot]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/ledger/src/blockstore_meta.rs#L184-L212
[A-meta-full]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/ledger/src/blockstore_meta.rs#L605-L616
[A-bc]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/entry/src/block_component.rs#L461-L540
[A-tss]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/rpc/src/transaction_status_service.rs#L80-L137
[A-tss-frozen]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/rpc/src/transaction_status_service.rs#L410-L440
[A-validator]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/core/src/validator.rs#L3033-L3045
[A-errors]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/rpc-client-api/src/custom_error.rs#L10-L92
[A-tests-block]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/rpc/src/rpc.rs#L8708-L8798
[A-441-rpc]: https://github.com/anza-xyz/agave/blob/5bb304027fe1a166b02cb26dc8c161593f416fca/rpc/src/rpc.rs#L1322-L1450
