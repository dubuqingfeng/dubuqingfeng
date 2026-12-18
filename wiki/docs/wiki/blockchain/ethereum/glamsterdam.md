---
slug: "/Wiki/blockchain/ethereum/glamsterdam"
title: Ethereum Glamsterdam 升级：源码分析（Reth v2.12.1 + evm2 v1.0.0）
description: 从执行客户端与共识规范源码看 Glamsterdam：ePBS（EIP-7732）、Block-Level Access Lists（EIP-7928）、EIP-8037/8038/2780/7778 等 Gas 重定价、EVM 新指令与 RPC/P2P 变化。
---

## 1. 具体问题与结论 {#question}

Glamsterdam 是 Fusaka 之后的下一个以太坊网络升级，名字来自：

- 共识层 **Gloas**：ePBS（EIP-7732）等；
- 执行层 **Amsterdam**：Block-Level Access Lists（EIP-7928）、Gas 重定价、EVM 变更等。

它同时改了三层：

1. **共识层**：区块不再直接携带 execution payload，而是先提交 builder bid，builder 稍后揭示 payload；引入 PTC（Payload Timeliness Committee）和 builder 注册/支付。
2. **执行层数据**：区块头新增 `blockAccessListHash` 与 `slotNumber`；执行时构建 BAL，作为并行执行、快照读取和 RPC 查询的基础。
3. **Gas / EVM**：EIP-8037 引入 state gas reservoir 和双 gas 记账；EIP-8038 重定价状态访问；EIP-2780 拆解 intrinsic gas；EIP-7778 去掉区块 gas 记账里的 refund；EIP-7954/7843/8024/7708/8246 等调整 EVM 行为。

读完应能回答：

- Glamsterdam 的 20 个左右 EIP 分别落在 Reth、evm2 还是 consensus-specs；
- `blockAccessListHash` 和 `slotNumber` 在 Reth 哪里校验、从哪里来；
- EIP-7928 BAL 长什么样、Reth 如何用它做并行执行、P2P/snap/RPC 如何交换；
- EIP-8037 的 state gas、reservoir 和 `gasUsed = max(regular, state)` 在源码里如何实现；
- EIP-8038/2780/7778/7976/7981 具体改了哪些 gas 常量；
- ePBS 的 `ExecutionPayloadBid` / `ExecutionPayloadEnvelope` / Builder 支付如何改共识数据结构；
- 对钱包、合约、索引器、RPC 用户和节点运维的实际影响。

### 结论先行 {#conclusions}

1. **Reth v2.12.1 已实现 Amsterdam 执行层。** `EthereumHardfork::Amsterdam` 接入 chainspec；`SpecId::AMSTERDAM` 在 evm2 中启用 EIP-8037/7708/8246/2780 和 SLOTNUM/DUPN/SWAPN/EXCHANGE。[`chainspec`][R-chainspec]、[`evm2 AMSTERDAM`][E-amsterdam]
2. **Amsterdam 后区块头必须带 `blockAccessListHash` 和 `slotNumber`。** Reth 的 payload validator 对 Amsterdam 激活前后做 presence/absence 校验，错误类型包括 `PostAmsterdamBlockWithoutBlockAccessList`、`PostAmsterdamBlockWithoutSlotNumber` 等。[`amsterdam.rs`][R-validator]
3. **Genesis 在 Amsterdam 激活时也会填这两个字段。** `chainspec` 把 `block_access_list_hash` 设为 `EMPTY_BLOCK_ACCESS_LIST_HASH`，`slot_number` 设为 genesis 的 `slot_number` 或 0。[`chainspec`][R-chainspec]
4. **`slotNumber` 贯通 Engine payload → Header → EVM BlockEnv → SLOTNUM。** Reth 的 `EthBlockExecutionCtx.slot_number` 从 payload v4/header 取值；evm2 的 `SLOTNUM`（0x4b，BASE=2）读取 `block_env.slot_num`。[`eth_evm_lib`][R-eth-lib]、[`slotnum`][E-ixblock]
5. **EIP-7928 BAL 在 evm2 中是按 `BlockAccessIndex` 记录的状态变更集合。** `AccountBal` 包含 storage_reads、storage_changes、balance/nonce/code changes；变更按 index 排序；Reth 的 `BlockExecutor::BlockAccessList = evm2::evm::Bal`。[`Bal`][E-bal-account]、[`BlockExecutor`][R-exec]
6. **Reth 已有 BAL 驱动的并行执行路径。** Engine 收到 BAL 后，worker 用 BAL 状态推测执行交易，canonical executor 按交易顺序提交，重建 BAL 并校验；当前模块只记录 divergence，尚未实现 per-tx fragment 的完整校验。[`engine bal execute`][R-bal-exec]
7. **BAL 的配套设施也已接入：** eth/71（EIP-8159）的 `GetBlockAccessLists` / `BlockAccessLists`、snap BAL 下载（按 header BAL hash 认证）、内存/RocksDB BAL store、`eth_blockAccessList` RPC（未命中缓存会重放 block 构建 BAL）。[`eth_wire`][R-wire]、[`snap`][R-snap]、[`RPC`][R-rpc]
8. **EIP-8037 是双 Gas 记账。** `CPSB = 1530`；state gas 按状态字节计费：SSTORE 新 slot 64×1530、新账户/CREATE 120×1530、代码部署 1530/byte；execution gas 与 reservoir 分开；区块 `gasUsed = max(regular_gas, state_gas)`；交易总 gas 上限 2³²−1。[`AMSTERDAM`][E-amsterdam]、[`GasTracker`][E-gas]、[`block gas`][E-block-gas]
9. **EIP-8038 重定价状态访问：** cold account 3000、account write 9000、storage write 10000、storage clear refund 11616、CREATE access 12000、access list address 2900+20×64、storage key 2000+32×64 等。[`interpreter/gas.rs`][E-gas]
10. **EIP-2780 拆解 intrinsic gas：** base 从 21000 改为 12000，非 create/非 self 的 value 交易再加 6000；新账户/CREATE/EIP-7702 的其余部分在 runtime 按状态计费。首次向空地址转账约 204,600 gas（测试网观察）。[`EIP-2780 常量`][E-gas]
11. **EIP-7778 让区块 `gasUsed` 不再等于最后一张 receipt 的 `cumulativeGasUsed`。** Reth/evm2 中 header/block gas 用 `max(regular, state)`（EIP-8037 下），receipt 用 `tx_gas_used` 累加；Reth 有测试直接断言两者不同。[`final_block_gas_used`][E-block-gas]、[`Reth 测试`][R-exec-tests]
12. **ePBS 主要改共识层，执行层只承接少量接口。** `BeaconBlockBody` 用 `signed_execution_payload_bid` 替换 `execution_payload`；builder 稍后发布 `ExecutionPayloadEnvelope`；PTC 对 payload 是否出现/数据是否可用做 attestation；EL 侧新增 EIP-8282 builder deposit/exit 系统调用（request type 0x03/0x04）与 `slot_number` 字段。[`Gloas BeaconChain`][C-types]、[`builder 系统调用`][E-block-exec]
13. **EIP-7954 放大合约大小：** code 24 KiB→64 KiB，initcode 48 KiB→128 KiB；EIP-8024 加 DUPN/SWAPN/EXCHANGE；EIP-7708 给非零 ETH 转账发 Transfer topic 日志；EIP-8246 移除 SELFDESTRUCT 余额燃烧。[`evm2 constants`][E-const]、[`AMSTERDAM ops`][E-amsterdam]
14. **主网激活是目标而非已完成事实。** 截至 2026-12-18：Sepolia（2026-10-06）、Hoodi（2026-12-15）已激活；开发者目标主网 2027-01-26（epoch 505,600），客户端主网发布与 EF 最终公告需以官方为准。

### 版本与证据边界 {#versions}

| 对象 | 基线 | 用途 |
| --- | --- | --- |
| Reth | `v2.12.1`，[`749867f`](https://github.com/paradigmxyz/reth/commit/749867fecaafa39bdc1b176976df0cee2c8f8f37) | 执行层客户端：BAL 执行、P2P/snap/RPC、payload 校验、Evm 配置 |
| evm2 | `v1.0.0`，[`6ebb434`](https://github.com/alloy-rs/evm2/commit/6ebb43443d0c93853dd94d1b9cfd6a5ee6a97e69) | EVM 实现：Amsterdam 特性、gas 常量、BAL 构建、block gas |
| consensus-specs | `v1.7.0-beta.6`，[`dbc6c68`](https://github.com/ethereum/consensus-specs/commit/dbc6c68e3607c217009fcec8ef56db3461978ff7) | Gloas / ePBS 类型与状态转换 |
| EIP 范围 | EIP-7773 | 20 个 Scheduled for Inclusion + 支撑网络 EIP |
| 实验 E1 | 2026-12-18，源码断言 | 36 项 Reth / evm2 / consensus-specs 断言；不是节点运行测试 |
| 实验 E2 | 未执行 | 需要支持 Glamsterdam 的 devnet/testnet 节点 |

## 2. 最小心智模型 {#model}

![Glamsterdam：ePBS（CL）+ BAL / Gas 重定价（EL）](/img/blockchain/ethereum-glamsterdam.svg)

```text
CL（Gloas）:
  Proposer 选 SignedExecutionPayloadBid（builder 的承诺）
    → BeaconBlock 先上链
  Builder 稍后广播 SignedExecutionPayloadEnvelope（真正的 payload）
    → PTC 对 payload_present / blob_data_available 投票
    → 满足条件后结算 builder payment / 应用 execution requests

EL（Amsterdam）:
  Header: blockAccessListHash + slotNumber
  Execution: 构建 BlockAccessList（按 BlockAccessIndex 记录账户/存储变化）
  Gas: execution gas + state gas reservoir → block gasUsed = max(regular, state)
  P2P/RPC/存储: eth/71、snap BAL、BAL store、eth_blockAccessList
```

| 对象 | 层 | 作用 | 不能由它推出的结论 |
|---|---|---|---|
| `SignedExecutionPayloadBid` | CL | 提案者对 builder 承诺的签名 | 不是完整 payload |
| `SignedExecutionPayloadEnvelope` | CL | builder 稍后揭示的 payload + requests | 不是普通 BeaconBlockBody 字段 |
| `PayloadAttestation` | CL | PTC 对 payload 时刻/数据可用性的投票 | 不是普通 attestation |
| `block_access_list_hash` | EL header | BAL 的承诺哈希 | 不是 BAL 本体；BAL 可单独通过 P2P/RPC/snap 获取 |
| `slot_number` | EL header | 当前 beacon slot | 不是 block number |
| `Bal` / `AccountBal` | EL / evm2 | 按 `BlockAccessIndex` 记录的状态变化 | 不是 state root 本身 |
| `GasTracker` / reservoir | EL / evm2 | execution gas 与 state gas 分开记账 | 不是简单扣一个 `gas_left` |
| `block_regular_gas_used` / `block_state_gas_used` | EL / evm2 | 区块级 regular/state gas 累计 | 不是 `cumulativeGasUsed` 的副本 |

## 3. 升级范围：EIP 分布 {#scope}

按 EIP-7773 的 Scheduled for Inclusion，Glamsterdam 的核心 EIP 可以按层分组：

| 层 | EIP | 内容 | 本文源码落点 |
|---|---|---|---|
| CL / ePBS | EIP-7732 | Enshrined Proposer-Builder Separation | consensus-specs Gloas；EL 仅 EIP-8282 + slotNumber |
| CL / 数据 | EIP-7495、EIP-7688、EIP-7916 | SSZ ProgressiveContainer / ProgressiveList / 前向兼容数据结构 | consensus-specs 的容器定义 |
| CL / 验证者 | EIP-8045、EIP-8061 | 排除被 slash 的提案者；扩大 exit/consolidation churn | consensus-specs（不在 Reth） |
| CL+EL | EIP-8282 | Builder deposit/exit execution requests | evm2 系统调用；consensus-specs builder registry |
| EL / BAL | EIP-7928 | Block-Level Access Lists | evm2 BAL builder；Reth header / 并行执行 / P2P / RPC |
| EL / Gas | EIP-2780、EIP-7778、EIP-7976、EIP-7981、EIP-8037、EIP-8038 | intrinsic gas、区块 gas 记账、calldata/access list 成本、state creation/access 重定价 | evm2 version/gas、eth_mod、block/ethereum |
| EL / EVM | EIP-7708、EIP-7843、EIP-7954、EIP-7997、EIP-8024、EIP-8246 | Transfer 日志、SLOTNUM、代码大小、确定性工厂、新栈指令、SELFDESTRUCT | evm2 constants / version / instructions |
| 网络 | EIP-7975、EIP-8159、EIP-8070、EIP-8136 | eth/70 部分 receipt、eth/71 BAL 交换、eth/72 sparse blobpool、cell-level deltas | Reth eth-wire / snap / BAL downloader |

> 不是所有 EIP 都落在 Reth：EIP-7495/7688/7916/8045/8061 主要改共识层；EIP-7997 属于系统合约/部署层。本文对执行层做源码级分析，对共识层只追踪与执行层接口相关的部分。

## 4. 共识层：ePBS 的数据结构变化 {#epbs}

### 4.1 BeaconBlockBody 的变化

在 Gloas 的 `beacon-chain.md` 中，`BeaconBlockBody` 变成 `ProgressiveContainer`，并移除三个字段：[`BeaconBlockBody`][C-body]

```text
移除：
  execution_payload
  blob_kzg_commitments
  execution_requests

新增：
  signed_execution_payload_bid: SignedExecutionPayloadBid
  payload_attestations: PayloadAttestations
  parent_execution_requests: ExecutionRequests
```

也就是说，beacon block 本身不再包含执行 payload，而是包含提案者选中的 **builder bid 签名**。真正的 payload 由 builder 在之后通过 `SignedExecutionPayloadEnvelope` 揭示。

### 4.2 Bid 与 Envelope

[`ExecutionPayloadBid`][C-types]：

```python
class ExecutionPayloadBid(ProgressiveContainer):
    parent_block_hash: Hash32
    parent_block_root: Root
    block_hash: Hash32
    prev_randao: Bytes32
    fee_recipient: ExecutionAddress
    gas_limit: Uint64
    builder_index: BuilderIndex
    slot: Slot
    value: Gwei
    execution_payment: Gwei
    blob_kzg_commitments: BlobKZGCommitments
    execution_requests_root: Root
```

[`ExecutionPayloadEnvelope`][C-types]：

```python
class ExecutionPayloadEnvelope(ProgressiveContainer):
    payload: ExecutionPayload
    execution_requests: ExecutionRequests
    builder_index: BuilderIndex
    beacon_block_root: Root
    parent_beacon_block_root: Root
```

`SignedExecutionPayloadBid` 是 bid + builder 签名；`SignedExecutionPayloadEnvelope` 是 envelope + builder 签名。

### 4.3 `process_execution_payload_bid`

[`process_execution_payload_bid`][C-bid] 在状态里校验并记录：

- 如果 `builder_index == BUILDER_INDEX_SELF_BUILD`：`value == 0`，签名必须是 G2 无穷远点（自建块）；
- 否则：
  - builder 必须是 active builder，且 `version == PAYLOAD_BUILDER_VERSION`；
  - builder 必须能覆盖 `value`；
  - 校验 builder 对 bid 的 BLS 签名；
- `blob_kzg_commitments` 数量不超过当前 epoch 的 `max_blobs_per_block`；
- bid 的 `slot` 等于当前 slot，`parent_block_hash` / `parent_block_root` / `prev_randao` 匹配；
- 写入 `builder_pending_payments`（weight=0，记录 proposer 和 withdrawal），并缓存 `latest_execution_payload_bid`。

因此，proposer 不是在区块里直接执行 payload，而是先提交一个“可支付的承诺”。Builder 的支付通过 `builder_pending_payments` / `builder_pending_withdrawals` 在后续流程结算。

### 4.4 Payload Timeliness Committee（PTC）

Gloas 新增 `PayloadAttestationData`：[`PayloadAttestationData`][C-pta]

```python
class PayloadAttestationData(Container):
    beacon_block_root: Root
    slot: Slot
    payload_present: Boolean
    blob_data_available: Boolean
```

`process_payload_attestation` 检查：

- `data.beacon_block_root == state.latest_block_header.parent_root`（针对父 beacon block）；
- `data.slot + 1 == state.slot`（针对上一 slot）；
- 校验索引后的 PTC attestation 签名。

[`process_payload_attestation`][C-pa]

这使 CL 可以在不立即拿到 execution payload 的情况下，对“builder 是否按时揭示 payload”和“blob 数据是否可用”形成共识信号；fork-choice 再根据这些信号决定是否接受 / 权重。

### 4.5 EIP-8282：builder 的 EL 注册/退出

Builder 不是 validator；它通过执行层合约注册：

- EIP-8282 新增 `BUILDER_DEPOSIT_REQUEST_TYPE = 0x03`、`BUILDER_EXIT_REQUEST_TYPE = 0x04`；
- builder deposit 请求包含 pubkey / withdrawal credentials / amount / signature；
- builder exit 请求包含 source_address / pubkey；
- consensus-specs 用 `process_builder_deposit_request` / `process_builder_exit_request` 处理，流程见 [`builder.md`][C-builder]；
- evm2 在 block post-execution system calls 中调用 `BUILDER_DEPOSIT_REQUEST_ADDRESS` 和 `BUILDER_EXIT_REQUEST_ADDRESS`，仅在 `AMSTERDAM` 激活时执行，并把输出推入 EIP-7685 requests。[`builder 系统调用`][E-block-exec]

### 4.6 SSZ 前向兼容：ProgressiveContainer / ProgressiveList

EIP-7495/7688/7916 让 CL 容器可以向前兼容地加字段/列表元素：

- `ExecutionPayloadBid(ProgressiveContainer)`、`PayloadAttestation(ProgressiveContainer)`；
- `PayloadAttestations(ProgressiveList[PayloadAttestation])`；
- 容器里有 `ACTIVE_FIELDS = active_fields(width=...)`，新字段可以在后续 fork 中按规则加入。

这些主要影响 consensus-specs / CL 客户端，Reth 不实现 SSZ 容器本身，只消费 Engine API 的 payload 字段。

## 5. 执行层：头部字段与 payload 校验 {#header}

### 5.1 两个新头部字段

Amsterdam 的执行区块头包含：

```text
block_access_list_hash: Option<B256>
slot_number: Option<u64>
```

Reth 的 `payload_validator/src/amsterdam.rs` 在验证新 payload 时做严格的存在性检查：[`amsterdam.rs`][R-validator]

```rust
if is_amsterdam_active {
    if block.block_access_list_hash().is_none() {
        return Err(PayloadError::PostAmsterdamBlockWithoutBlockAccessList)
    }
    if block.slot_number().is_none() {
        return Err(PayloadError::PostAmsterdamBlockWithoutSlotNumber)
    }
} else {
    if block.block_access_list_hash().is_some() {
        return Err(PayloadError::PreAmsterdamBlockWithBlockAccessList)
    }
    if block.slot_number().is_some() {
        return Err(PayloadError::PreAmsterdamBlockWithSlotNumber)
    }
}
```

也就是说：

- **激活前**的块不能带这两个字段；
- **激活后**的块必须带这两个字段；
- 没有“可选兼容”的模糊地带。

Genesis 例外在 chainspec 构造中处理：如果 Amsterdam 在 genesis 就激活，则 `block_access_list_hash = EMPTY_BLOCK_ACCESS_LIST_HASH`，`slot_number = genesis.slot_number.unwrap_or(0)`。[`chainspec_spec`][R-chainspec]

### 5.2 `slot_number` 的数据流

Reth 中：

```text
Engine ExecutionPayload v4（slot_number）
  → EthBlockExecutionCtx.slot_number
  → BlockEnvExt.slot_num
  → evm2 的 SLOTNUM 指令读取
```

具体落点：

- `EthBlockExecutionCtx` 有 `pub slot_number: Option<u64>`；[`eth_evm_lib`][R-eth-lib]
- `context_for_payload` 从 `payload.payload.as_v4().map(|v4| v4.slot_number)` 读取；[`payload v4`][R-eth-lib-payload]
- `evm2` 的 `slotnum` 指令直接返回 `block_env().slot_num`。[`slotnum`][E-ixblock]
- `BlockHeader` 在 RLP/JSON/RPC 层也会暴露 `slotNumber`。

### 5.3 Amsterdam 的 EVM 配置

Reth 的 `EthEvmConfig` 从 evm2 取得 Amsterdam 能力和 gas 规则：

```rust
fn uses_separate_block_gas(&self) -> bool {
    self.version.feature(evm2::EvmFeatures::EIP8037)
}

fn regular_gas_limit_cap(&self) -> u64 {
    self.version.tx_gas_limit_cap
}
```

[`eth_evm_lib` `EvmEnv` 实现][R-eth-lib]

交易校验 gas 上限在 Amsterdam 下使用 `MAX_TX_TOTAL_GAS_LIMIT_AMSTERDAM`（2³²−1），而 Osaka 使用 `MAX_TX_GAS_LIMIT_OSAKA`。[`Reth 测试`][R-eth-lib-test]

## 6. EIP-7928：Block Access List 源码路径 {#bal}

### 6.1 BAL 的数据模型

evm2 的 BAL 构建器在 `crates/evm2/src/evm/bal/`：[`bal/mod.rs`][E-bal-mod]、[`bal/account.rs`][E-bal-account]、[`bal/list.rs`][E-bal-list]

核心类型：

```text
BlockAccessIndex        # 0 = pre-execution；每个 tx 递增（可含 segment 偏移）
AccountBal {
    storage_reads, storage_changes,
    balance_changes, nonce_changes, code_changes
}
Bal                     # 以 address 为键的 AccountBal 集合
```

每个 change 都带 `BlockAccessIndex`：

- `balance_changes`: `(BlockAccessIndex, post_balance)`
- `nonce_changes`: `(BlockAccessIndex, new_nonce)`
- `code_changes`: `(BlockAccessIndex, (code_hash, bytecode))`
- `storage_changes`: 每个 slot 对应 `(BlockAccessIndex, new_value)` 列表
- `storage_reads`: 被读取但未修改的 storage slot（也要记录，供并行预取/验证）

构建时按 `BlockAccessIndex` 排序；`BalContext` 在交易提交时 `commit_pending(pending)` 把暂存的状态变化合并进 BAL。[`bal/bal_context.rs`][E-bal-context]

交易 index 在 evm2 block executor 中设置：[`block/ethereum/mod.rs`][E-block]

```rust
fn set_transaction_block_access_index(&mut self) {
    if self.block_access_list_builder_enabled() {
        let index = self.receipts.len() as u64 + 1 + self.bal_index_offset;
        self.set_block_access_index(BlockAccessIndex::new(index));
    }
}
```

也就是说：pre-execution 用索引 0；第一笔交易用 1，第二笔用 2，以此类推；big-block segment 还会加 `bal_index_offset`。

### 6.2 Reth 的 BlockExecutor 接口

Reth 把 BAL 纳入通用的 `BlockExecutor` trait：

```rust
type BlockAccessList = Bal;

fn convert_block_access_list(...) -> Result<Self::BlockAccessList, ...>;
fn set_block_access_list(&mut self, bal: Arc<Self::BlockAccessList>);
fn set_block_access_index(&mut self, index: BlockAccessIndex);
fn enable_block_access_list_builder(&mut self);
fn take_block_access_list(&mut self) -> Option<BlockAccessList>;
fn finish_with_block_access_list(...)
```

[`Reth executor.rs`][R-exec]

`EthBlockExecutor` 内部包装 evm2 的 `EthBlockExecutor`；`finish_with_prepared_block_access_list` 返回可选的 `Bal`，转成 `alloy_eip7928::BlockAccessList` 供 RPC/P2P/校验使用。Reth 还用 `DecodedEvmBal` 类型把解码后的 BAL 与原始 RLP 一起缓存、在 RPC 和校验间共享。[`eth_evm_executor`][R-exec]、[`DecodedEvmBal`][R-baltypes]

### 6.3 Reth 的 BAL 并行执行路径

Reth v2.12.1 在 `crates/engine/tree/src/tree/payload_processor/bal/` 下实现了 BAL 驱动的并行执行：[`bal/mod.rs`][R-bal-mod]、[`bal/execute.rs`][R-bal-exec]

模块注释概括了整个流程：

```text
received BAL
  → worker pool：每个 worker 用 BAL 状态推测执行交易（不提交）
  → canonical executor：按交易顺序校验 gas limit / commit worker 结果
  → 重建本执行实际产生的 BAL
  → 比较 received BAL 与 rebuilt BAL；日志记录 divergence
  → 外层 payload validator 做共识级 post-execution 校验（BAL hash）
```

关键细节（源码注释和实现）：

- Worker 使用 `make_db(true)` 的独立 cache-filling DB，注入收到的 BAL；
- `BlockAccessIndex` 按 tx index 设置；
- Worker 的 `execute_transaction_without_commit` 返回未提交结果；
- Canonical executor 先 `validate_transaction_gas_limit(tx_gas_limit)`，再 `commit_transaction`；块 gas 准入优先于交易执行失败；
- 收到的 BAL 如果缺少声明访问，worker 执行会在该交易处失败/短路；失败交易不重放；
- 模块当前**只记录** received BAL 与 rebuilt BAL 的第一处 divergence，**还没做** per-transaction fragment 的完整检查与更丰富的 undeclared-access 诊断；
- 外层 payload validator 校验最终 BAL hash。

这说明 Reth 已经把 BAL 当作“并行执行的调度输入 + 共识验证输出”两用，而不是只做一个 RPC 辅助数据结构。

### 6.4 BAL 的 P2P、Snap、存储与 RPC

| 组件 | 源码 | 作用 |
|---|---|---|
| eth/71 交换 | `crates/net/eth-wire-types/src/block_access_lists.rs` | `GetBlockAccessLists` / `BlockAccessLists`；按 EIP-8159 交换原始 RLP BAL；不可用的条目编码为 RLP 空字符串 `0x80`；[`源码`][R-wire] |
| Snap 下载 | `crates/net/downloaders/src/snap/block_access_list.rs` | `BlockAccessListDownloader` 按 header 中的 BAL hash 认证每一条响应；hash 不匹配会惩罚 peer 并重试；[`源码`][R-snap] |
| 存储 | `crates/storage/provider/src/bal.rs` | `InMemoryBalStore`（默认按 `BAL_RETENTION_PERIOD_SLOTS` 保留）和 `RocksDBBalStore`；[`源码`][R-provider] |
| RPC | `crates/rpc/rpc-eth-api/src/helpers/bal.rs` | `eth_blockAccessList`；先查缓存，未命中时从父状态重放 block 并构建 BAL；可返回原始 RLP；[`源码`][R-rpc] |

RPC 的代价要特别注意：未命中缓存时，`get_block_access_list` 会重新执行整个 block 来重建 BAL；因此 Reth 有 `cache_computed_bals` 开关，节点也可以从 P2P/snap 下载 BAL 并缓存。

### 6.5 Big-Block 分段执行

Reth v2.12.1 还新增了 `EthBigBlockExecutor` / `EthBigBlockPlan` / `EthBigBlockSegment`：[`Reth executor`][R-exec]

- 一个 merged big-block payload 可以包含多个 segment；
- 每个 segment 有自己的 `EvmEnv`、`EthBlockExecutionCtx` 和 `start_tx`；
- 跨 segment 时，`BlockAccessIndex` 用 `raw_index + segment_idx * 2` 偏移；
- 每个 segment 结束后合并 `requests`、gas 累计，并重置 segment receipt start；
- 测试 `amsterdam_header_uses_bottleneck_gas_dimension` 验证 header gas 取 regular/state 的瓶颈维度；`amsterdam_segment_receipts_use_transaction_gas` 验证 segment receipt 用交易 gas，而 block gas 用 segment 的 regular/state 维度。

## 7. Gas 重定价与 EVM 变更 {#gas}

### 7.1 EIP-8037：双 Gas 与 state gas

evm2 在 `AMSTERDAM` 版本中启用 `EvmFeatures::EIP8037`。[`AMSTERDAM`][E-amsterdam]

核心常量：[`version/mod.rs`][E-amsterdam]

```text
AMSTERDAM_CPSB = 1530       # cost per state byte

SstoreSetState   = 64  * 1530 =  97,920
NewAccountState  = 120 * 1530 = 183,600
CreateState      = 120 * 1530 = 183,600
CodeDepositState = 1 * 1530 per byte
TxEip7702PerAuthState = 23 * 1530 = 35,190
```

执行模型：

- 交易有 `execution gas` 和 `state gas reservoir` 两个部分；
- `initial_gas_and_reservoir` 把 `tx.gas_limit - intrinsic` 分成 execution gas limit 与 reservoir；初始 state gas 先从 reservoir 扣，reservoir 不够会溢出到 execution budget；[`eth_mod.rs`][E-eth-mod]
- `GasTracker` 分别记录 execution gas 和 state gas；`spend_state` / `refill_reservoir` 管理 reservoir；[`interpreter/gas.rs`][E-gas]
- CALL/CREATE 路径在满足条件时扣 `new_account_state_gas` / `create_state_gas`，失败时退回 reservoir；[`ix_system.rs`][E-ixsystem]、[`CREATE 路径`][E-ixsystem-create]
- SSTORE 0→x→0 的 state gas 恢复也会 refill reservoir；[`gas_params.rs`][E-gas-params]
- 交易总 gas 上限：`MAX_TX_TOTAL_GAS_LIMIT_AMSTERDAM = 2^32 - 1`。[`constants.rs`][E-const]

区块级：

```rust
pub const fn final_block_gas_used(
    separate_block_gas: bool,
    cumulative_gas_used: u64,
    block_regular_gas_used: u64,
    block_state_gas_used: u64,
) -> u64 {
    if separate_block_gas {
        max(block_regular_gas_used, block_state_gas_used)
    } else {
        cumulative_gas_used
    }
}
```

[`block/ethereum/mod.rs`][E-block]

- `separate_block_gas = version.feature(EIP8037)`；
- 交易 gas limit 校验同时检查 `regular_available` 和 `state_available`；
- 区块头 `gasUsed = max(regular, state)`（EIP-8037 下）；
- receipt 的 `cumulativeGasUsed` 继续按 `tx_gas_used` 累加，所以它与区块头 `gasUsed` 可以不同。

### 7.2 EIP-8038：状态访问系数

evm2 的 `interpreter/gas.rs` 和 `version/mod.rs` 中，Amsterdam 的 EIP-8038 值：[`interpreter/gas.rs`][E-gas]、[`version/mod.rs`][E-amsterdam]

| 项目 | 旧值（参考） | Amsterdam |
|---|---|---|
| cold account access | 2,600 | **3,000**（warm 100 + cold premium 2,900） |
| cold storage access | 2,100 | 2,100（总成本不变，但把 warm base 折进 cold 表） |
| account write | 6,700 | **9,000** |
| storage write | 2,800 | **10,000** |
| storage clear refund | 4,800 | **11,616** |
| create access | 7,000 | **12,000**（account write + cold account） |
| access list address | 2,400 | **2,900 + 20×64** |
| access list storage key | 1,900 | **2,000 + 32×64** |
| CALL value transfer | 9,000 | **11,300**（account write + 2,300 stipend） |
| EXTCODESIZE / EXTCODECOPY | 100 | **200**（两次 warm access） |
| BALANCE / SLOAD / CALL warm base | 100 | 100（不变） |

EIP-8038 的测试还固定了 `TxEip7702PerEmptyAccountCost = 7,816`（EIP-2780 的 per-auth regular 部分）和 `TxAccessList...` 的组合值。[`gas_params` 测试][E-gas-params-test]

### 7.3 EIP-2780：intrinsic gas 拆解

`interpreter/gas.rs` 中的常量：[`interpreter/gas.rs`][E-gas]

```text
EIP2780_TX_BASE_COST  = 12,000     # 原 21,000
EIP2780_TX_VALUE_COST =  6,000     # 非 create、非 self 的 value 交易
```

`eth_mod.rs` 的 intrinsic gas 计算：

- base 使用 `EIP2780_TX_BASE_COST`（12,000）；
- 非 create、非 self 的 value 交易加 `EIP2780_TX_VALUE_COST`（6,000）；
- create 交易加 `TxCreateCost`（EIP-8038 的 12,000）；
- EIP-7702 authorization 的 per-auth regular 成本 = 7,816，state gas 部分在 runtime 按 authority 收取；
- 空 recipient 且带 value 的交易，在 `prepare_initial_frame` 阶段收 `new_account_state_gas = 120 × 1530 = 183,600`；
- 合计一个首次向空地址转账的常见成本：`12,000 + 6,000 + 183,600 + 3,000 = 204,600 gas`（测试网观察值）。

[`eth_mod.rs` intrinsic / prepare_initial_frame][E-eth-mod], [`intrinsic gas`][E-intrinsic]

这也解释了为什么很多写死 `gas: 21000` 的转账会失败：Amsterdam 下 `TX_BASE` 只有 12,000，但新账户/状态/冷访问费用另行计入。

### 7.4 EIP-7778：区块 gas 记账不含 refund

EIP-7778 的核心是：区块的 gas accounting 不再用“交易退款后的净 gas”，而是用更接近实际资源消耗的口径。evm2/Reth 的源码表现：

- 每笔交易记录 `tx_gas_used`（receipt 的 cumulative 用它）；
- 另一路累计 `block_regular_gas_used` 和 `block_state_gas_used`；
- EIP-8037 下 block header 的 `gasUsed = max(regular, state)`；
- Reth 测试 `amsterdam_segment_receipts_use_transaction_gas` 明确断言 `gas.tx_gas_used() != segment_block_gas`，且 receipt cumulative 与 block gas 是两套数。[`Reth 测试`][R-exec-tests]

因此客户端、索引器、区块浏览器不能假设：

```text
header.gasUsed == lastReceipt.cumulativeGasUsed
```

在 Amsterdam 后不再成立。

### 7.5 EIP-7976 / EIP-7981：calldata 与 access list floor

evm2 的常量：[`interpreter/gas.rs`][E-gas]

```text
TOTAL_COST_FLOOR_PER_TOKEN_AMSTERDAM = 16      # 原 10
EIP7981_ACCESS_LIST_DATA_COST_PER_BYTE = 64
EIP7981_ACCESS_LIST_FLOOR_BYTE_MULTIPLIER = 4
```

- EIP-7976 把 calldata floor 的 token 单价提高，并且 zero-byte 在 floor 计算中按非零 byte 的倍率计（`TxFloorZeroByteMultiplier = NON_ZERO_BYTE_MULTIPLIER_ISTANBUL = 4`）；
- EIP-7981 把 access list 的每个地址/存储键按数据字节计入 floor，同时 EIP-8038 调整 address/key 的基础成本。

### 7.6 EVM 指令与限制变更

| EIP | 变更 | 源码 |
|---|---|---|
| EIP-7843 | 新增 `SLOTNUM`（0x4b，BASE=2），返回 beacon slot | [`AMSTERDAM ops`][E-amsterdam]、[`slotnum`][E-ixblock] |
| EIP-8024 | 新增 `DUPN`、`SWAPN`、`EXCHANGE`，均为 VERYLOW | [`AMSTERDAM ops`][E-amsterdam] |
| EIP-7954 | `MAX_CODE_SIZE` 24 KiB→64 KiB；initcode 48 KiB→128 KiB | [`constants.rs`][E-const] |
| EIP-7708 | 非零 ETH 转账发出 `Transfer` topic 日志；log address 为 `SYSTEM_ADDRESS`，topic0 为 ERC-20 Transfer hash | [`constants.rs`][E-const]、[`features`][E-features] |
| EIP-8246 | `SELFDESTRUCT` 不再燃烧剩余 ETH；finalization 保留余额但清理账户代码/存储状态 | [`features`][E-features]、[`state/mod.rs`][E-state-mod] |
| EIP-7997 | 在固定地址预置确定性工厂合约 | 在 spec/genesis/系统合约层；不在 Reth 的 EVM gas 代码里 |
| EIP-8282 | builder deposit/exit 请求（0x03/0x04） | [`builder 系统调用`][E-block-exec] |

EIP-7708 的 log 地址和 topic 常量在 evm2：

```rust
pub const EIP7708_TRANSFER_TOPIC: B256 =
    b256!("ddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef");
```

[`constants.rs`][E-const]

## 8. 激活与测试网 {#activation}

根据 2026-12 的以太坊官方与客户端资料：

| 网络 | epoch | slot | 时间（UTC） | 状态 |
| --- | --- | --- | --- | --- |
| Sepolia | 353,024 | 11,296,768 | 2026-10-06 13:53:36 | 已激活 |
| Hoodi | 143,616 | 4,595,712 | 2026-12-15 19:12:24 | 已激活 |
| Mainnet | 505,600 | — | 目标 2027-01-26 14:40:23 | 开发者确认目标，最终以 EF/客户端发布为准 |

Reth v2.12.0/v2.12.1 是面向 Amsterdam/Hoodi 的发布线；`chainspec` 已包含 Sepolia / Hoodi 的 Amsterdam timestamp 常量与 fork 测试。[`chainspec_spec`][R-chainspec]

> 注意：测试网激活不等于主网已升级，也不等于所有合约已兼容新 gas 规则；EIP-8037/8038 曾因合约兼容性问题推迟过 Hoodi fork，最终以不改协议的方式继续。

## 9. 工程影响 {#impact}

### 9.1 对 RPC / 索引器

- 区块头新增 `blockAccessListHash`、`slotNumber`，旧索引器要显式解析；
- `eth_blockAccessList` / raw BAL 是新接口；BAL 可能很大，客户端需要分页/限流；
- EIP-7708 后，ETH 转账也会出现在 `eth_getLogs` 的 `Transfer` 日志里，索引器要区分 `SYSTEM_ADDRESS` 的系统日志与 ERC-20 合约日志；
- EIP-7778 后，`header.gasUsed` 与最后 receipt 的 `cumulativeGasUsed` 不再必然相等；
- `getTransactionReceipt` 的 gas 相关字段与 block gas 需要按新规则解释；
- EIP-7843 提供 `SLOTNUM`，链上合约可直接读 beacon slot（不用再通过 block number 近似）。

### 9.2 对合约 / 钱包 / 交易构建

- 首次向空地址转账从 21,000 提高到约 204,600 gas；硬编码 `gas: 21000` 会失败；
- 合约中硬编码 gas stipend / 固定 gas 预算的逻辑需要重新评估；EIP-8038 后 cold account / storage write / access list 成本变化；
- 状态创建（SSTORE 新 slot、CREATE 新账户、代码部署）更贵；EIP-8037 引入双 gas 与 reservoir，交易 gas limit 要按总预算设置；
- 交易 `tx.gas` 总上限提升到 2³²−1（EIP-8037），但区块 gas limit 与状态 gas 限制仍然生效；
- 大合约可以到 64 KiB，initcode 到 128 KiB，部署工具要更新大小检查；
- EIP-8024 给编译器优化的新栈操作；EIP-7954 之后合约大小限制变了；
- EIP-8246 之后 `SELFDESTRUCT` 不再燃烧余额，依赖旧 burn 行为的测试/合约要检查。

### 9.3 对 Reth 节点 / 客户端

- `BlockAccessList` 成为 `BlockExecutor` 的一等类型；Reth 节点需要 BAL 存储与保留策略（`BAL_RETENTION_PERIOD_SLOTS`）；
- 并行 BAL 执行路径增加 worker pool、BAL 缓存、dedup/DB 设置；未命中缓存时 `eth_blockAccessList` 可能很贵；
- P2P 需要支持 eth/71（EIP-8159），snap sync 需要支持 BAL 下载（EIP-8189 认证）；
- 节点升级到 Reth v2.12.x 才能验证 Amsterdam 区块；旧版本会把新头部字段/新 gas 规则视为未知/不兼容。

### 9.4 对共识层 / 区块生产

- ePBS 把 payload 承诺与揭示分离：proposer 只提交 `SignedExecutionPayloadBid`，builder 稍后发布 `SignedExecutionPayloadEnvelope`；
- 需要 builder 注册（EIP-8282）与 builder 支付/退出流程；
- PTC 的 `payload_present` / `blob_data_available` 成为 fork-choice 的输入；
- 执行层需要支持 EIP-8282 系统调用与 `slot_number` 传递，否则无法配合新的 CL 流程。

## 10. 复现实验 {#experiments}

### E1：源码断言（已执行） {#e1}

环境：2026-12-18，本地下载 Reth v2.12.1 / evm2 v1.0.0 / consensus-specs v1.7.0-beta.6 源码；不启动节点。脚本：[`glamsterdam_source_assert.py`](/examples/ethereum/glamsterdam_source_assert.py)。

```bash
python3 glamsterdam_source_assert.py /path/to/reth /path/to/evm2 /path/to/consensus-specs
```

结果：**36 PASS / 0 FAIL**。

| 组 | 覆盖 | 结果 |
|---|---|---|
| Reth | Amsterdam chainspec/genesis、payload validator、slot_number、EIP-8037、BlockExecutor BAL、BAL 并行、eth/71、snap、BAL store、RPC | PASS |
| evm2 | EIP-7954/8037/7708/8246/2780 特性、CPSB/state gas、EIP-8038/2780/7976/7981 常量、reservoir、dual block gas、EIP-8282、SLOTNUM、BAL 模型 | PASS |
| consensus-specs | ePBS 类型、BeaconBlockBody 改动、PTC 字段、process_execution_payload_bid、process_payload_attestation、builder 流程 | PASS |

### E2：devnet / testnet 运行（未执行） {#e2}

1. 在支持 Glamsterdam 的 Reth v2.12.x + CL 客户端上启动本地 devnet；
2. 构造普通转账、首次向空地址转账、SSTORE 新 slot、CREATE 新账户、EIP-7702 交易，观察 `gasUsed`、`computeUnits` 与 receipt 差异；
3. 调用 `eth_blockAccessList` 与 raw 版本，检查 BAL hash 是否匹配 header；
4. 用 `eth_getLogs` 查询 EIP-7708 的 ETH Transfer 日志；
5. 开启 BAL 并行路径，对比 serial 与 BAL 执行的输出、gas 和 state root；
6. 测试缺失 `blockAccessListHash` / `slotNumber` 的 Amsterdam payload 是否被 Reth 拒绝；
7. 观察 builder deposit/exit request 在 EL 的 system call 和 CL 的 builder registry 中如何落地。

预期现象：与源码断言一致；实际数值受具体测试网/客户端版本与 EIP-8037/8038 最终参数影响，以运行期结果为准。

## 11. 参考 {#sources}

- [EIP-7773: Hardfork Meta - Glamsterdam](https://eips.ethereum.org/EIPS/eip-7773)
- [EIP-7732: Enshrined Proposer-Builder Separation](https://eips.ethereum.org/EIPS/eip-7732)
- [EIP-7928: Block-Level Access Lists](https://eips.ethereum.org/EIPS/eip-7928)
- [EIP-8037: State Creation Gas Cost Increase](https://eips.ethereum.org/EIPS/eip-8037)
- [EIP-8038: State-Access Gas Cost Update](https://eips.ethereum.org/EIPS/eip-8038)
- [EIP-2780: Resource-Based Intrinsic Transaction Gas](https://eips.ethereum.org/EIPS/eip-2780)
- [EIP-7778: Block Gas Accounting without Refunds](https://eips.ethereum.org/EIPS/eip-7778)
- [EIP-7708: ETH transfers emit a log](https://eips.ethereum.org/EIPS/eip-7708)
- [EIP-7843: SLOTNUM opcode](https://eips.ethereum.org/EIPS/eip-7843)
- [EIP-7954: Increase Maximum Contract Size](https://eips.ethereum.org/EIPS/eip-7954)
- [EIP-8024: Backward Compatible SWAPN, DUPN, EXCHANGE](https://eips.ethereum.org/EIPS/eip-8024)
- [EIP-8246: Remove SELFDESTRUCT Burn](https://eips.ethereum.org/EIPS/eip-8246)
- [EIP-8282: Builder Execution Requests](https://eips.ethereum.org/EIPS/eip-8282)
- [EIP-8159: eth/71 - Block Access List Exchange](https://eips.ethereum.org/EIPS/eip-8159)
- Reth 仓库：[paradigmxyz/reth](https://github.com/paradigmxyz/reth)，基线 [`749867f`](https://github.com/paradigmxyz/reth/commit/749867fecaafa39bdc1b176976df0cee2c8f8f37)
- evm2 仓库：[alloy-rs/evm2](https://github.com/alloy-rs/evm2)，基线 [`6ebb434`](https://github.com/alloy-rs/evm2/commit/6ebb43443d0c93853dd94d1b9cfd6a5ee6a97e69)
- consensus-specs 仓库：[ethereum/consensus-specs](https://github.com/ethereum/consensus-specs)，基线 [`dbc6c68`](https://github.com/ethereum/consensus-specs/commit/dbc6c68e3607c217009fcec8ef56db3461978ff7)

[R-chainspec]: https://github.com/paradigmxyz/reth/blob/749867fecaafa39bdc1b176976df0cee2c8f8f37/crates/chainspec/src/spec.rs#L78-L90
[R-validator]: https://github.com/paradigmxyz/reth/blob/749867fecaafa39bdc1b176976df0cee2c8f8f37/crates/payload/validator/src/amsterdam.rs#L1-L30
[R-eth-lib]: https://github.com/paradigmxyz/reth/blob/749867fecaafa39bdc1b176976df0cee2c8f8f37/crates/ethereum/evm/src/lib.rs#L168-L220
[R-eth-lib-payload]: https://github.com/paradigmxyz/reth/blob/749867fecaafa39bdc1b176976df0cee2c8f8f37/crates/ethereum/evm/src/lib.rs#L520-L575
[R-eth-lib-test]: https://github.com/paradigmxyz/reth/blob/749867fecaafa39bdc1b176976df0cee2c8f8f37/crates/ethereum/evm/src/lib.rs#L622-L633
[R-exec]: https://github.com/paradigmxyz/reth/blob/749867fecaafa39bdc1b176976df0cee2c8f8f37/crates/ethereum/evm/src/executor.rs#L130-L560
[R-exec-tests]: https://github.com/paradigmxyz/reth/blob/749867fecaafa39bdc1b176976df0cee2c8f8f37/crates/ethereum/evm/src/executor.rs#L1050-L1140
[R-bal-exec]: https://github.com/paradigmxyz/reth/blob/749867fecaafa39bdc1b176976df0cee2c8f8f37/crates/engine/tree/src/tree/payload_processor/bal/execute.rs#L1-L205
[R-bal-mod]: https://github.com/paradigmxyz/reth/blob/749867fecaafa39bdc1b176976df0cee2c8f8f37/crates/engine/tree/src/tree/payload_processor/bal/mod.rs#L1-L15
[R-wire]: https://github.com/paradigmxyz/reth/blob/749867fecaafa39bdc1b176976df0cee2c8f8f37/crates/net/eth-wire-types/src/block_access_lists.rs#L1-L105
[R-snap]: https://github.com/paradigmxyz/reth/blob/749867fecaafa39bdc1b176976df0cee2c8f8f37/crates/net/downloaders/src/snap/block_access_list.rs#L1-L90
[R-provider]: https://github.com/paradigmxyz/reth/blob/749867fecaafa39bdc1b176976df0cee2c8f8f37/crates/storage/provider/src/bal.rs#L1-L70
[R-rpc]: https://github.com/paradigmxyz/reth/blob/749867fecaafa39bdc1b176976df0cee2c8f8f37/crates/rpc/rpc-eth-api/src/helpers/bal.rs#L1-L105
[R-baltypes]: https://github.com/paradigmxyz/reth/blob/749867fecaafa39bdc1b176976df0cee2c8f8f37/crates/evm/execution-types/src/bal.rs#L1-L10
[E-version]: https://github.com/alloy-rs/evm2/blob/6ebb43443d0c93853dd94d1b9cfd6a5ee6a97e69/crates/evm2/src/version/mod.rs#L440-L475
[E-amsterdam]: https://github.com/alloy-rs/evm2/blob/6ebb43443d0c93853dd94d1b9cfd6a5ee6a97e69/crates/evm2/src/version/mod.rs#L440-L947
[E-intrinsic]: https://github.com/alloy-rs/evm2/blob/6ebb43443d0c93853dd94d1b9cfd6a5ee6a97e69/crates/evm2/src/ethereum/mod.rs#L900-L940
[E-block-gas]: https://github.com/alloy-rs/evm2/blob/6ebb43443d0c93853dd94d1b9cfd6a5ee6a97e69/crates/evm2/src/block/ethereum/mod.rs#L490-L620
[E-const]: https://github.com/alloy-rs/evm2/blob/6ebb43443d0c93853dd94d1b9cfd6a5ee6a97e69/crates/evm2/src/constants.rs#L15-L55
[E-gas]: https://github.com/alloy-rs/evm2/blob/6ebb43443d0c93853dd94d1b9cfd6a5ee6a97e69/crates/evm2/src/interpreter/gas.rs#L25-L140
[E-gas-params]: https://github.com/alloy-rs/evm2/blob/6ebb43443d0c93853dd94d1b9cfd6a5ee6a97e69/crates/evm2/src/version/gas_params.rs#L380-L440
[E-gas-params-test]: https://github.com/alloy-rs/evm2/blob/6ebb43443d0c93853dd94d1b9cfd6a5ee6a97e69/crates/evm2/src/version/gas_params.rs#L600-L625 https://github.com/alloy-rs/evm2/blob/6ebb43443d0c93853dd94d1b9cfd6a5ee6a97e69/crates/evm2/src/version/gas_params.rs#L380-L440
[E-eth-mod]: https://github.com/alloy-rs/evm2/blob/6ebb43443d0c93853dd94d1b9cfd6a5ee6a97e69/crates/evm2/src/ethereum/mod.rs#L500-L690
[E-block]: https://github.com/alloy-rs/evm2/blob/6ebb43443d0c93853dd94d1b9cfd6a5ee6a97e69/crates/evm2/src/block/ethereum/mod.rs#L175-L220
[E-block-exec]: https://github.com/alloy-rs/evm2/blob/6ebb43443d0c93853dd94d1b9cfd6a5ee6a97e69/crates/evm2/src/block/ethereum/execution.rs#L380-L445
[E-ixblock]: https://github.com/alloy-rs/evm2/blob/6ebb43443d0c93853dd94d1b9cfd6a5ee6a97e69/crates/evm2/src/interpreter/instructions/block.rs#L80-L90
[E-ixsystem]: https://github.com/alloy-rs/evm2/blob/6ebb43443d0c93853dd94d1b9cfd6a5ee6a97e69/crates/evm2/src/interpreter/instructions/system.rs#L100-L145
[E-ixsystem-create]: https://github.com/alloy-rs/evm2/blob/6ebb43443d0c93853dd94d1b9cfd6a5ee6a97e69/crates/evm2/src/interpreter/instructions/system.rs#L450-L550 https://github.com/alloy-rs/evm2/blob/6ebb43443d0c93853dd94d1b9cfd6a5ee6a97e69/crates/evm2/src/interpreter/instructions/system.rs#L100-L145
[E-bal-mod]: https://github.com/alloy-rs/evm2/blob/6ebb43443d0c93853dd94d1b9cfd6a5ee6a97e69/crates/evm2/src/evm/bal/mod.rs#L1-L40
[E-bal-account]: https://github.com/alloy-rs/evm2/blob/6ebb43443d0c93853dd94d1b9cfd6a5ee6a97e69/crates/evm2/src/evm/bal/account.rs#L1-L180
[E-bal-list]: https://github.com/alloy-rs/evm2/blob/6ebb43443d0c93853dd94d1b9cfd6a5ee6a97e69/crates/evm2/src/evm/bal/list.rs#L1-L120
[E-bal-context]: https://github.com/alloy-rs/evm2/blob/6ebb43443d0c93853dd94d1b9cfd6a5ee6a97e69/crates/evm2/src/evm/bal/bal_context.rs#L35-L225
[E-features]: https://github.com/alloy-rs/evm2/blob/6ebb43443d0c93853dd94d1b9cfd6a5ee6a97e69/crates/evm2/src/version/features.rs#L230-L260
[E-state-mod]: https://github.com/alloy-rs/evm2/blob/6ebb43443d0c93853dd94d1b9cfd6a5ee6a97e69/crates/evm2/src/evm/state/mod.rs#L950-L1040
[C-body]: https://github.com/ethereum/consensus-specs/blob/dbc6c68e3607c217009fcec8ef56db3461978ff7/specs/gloas/beacon-chain.md#L895-L935
[C-types]: https://github.com/ethereum/consensus-specs/blob/dbc6c68e3607c217009fcec8ef56db3461978ff7/specs/gloas/beacon-chain.md#L773-L860
[C-pta]: https://github.com/ethereum/consensus-specs/blob/dbc6c68e3607c217009fcec8ef56db3461978ff7/specs/gloas/beacon-chain.md#L773-L810
[C-bid]: https://github.com/ethereum/consensus-specs/blob/dbc6c68e3607c217009fcec8ef56db3461978ff7/specs/gloas/beacon-chain.md#L2198-L2260
[C-pa]: https://github.com/ethereum/consensus-specs/blob/dbc6c68e3607c217009fcec8ef56db3461978ff7/specs/gloas/beacon-chain.md#L2514-L2525
[C-beacon]: https://github.com/ethereum/consensus-specs/blob/dbc6c68e3607c217009fcec8ef56db3461978ff7/specs/gloas/beacon-chain.md#L740-L950
[C-builder]: https://github.com/ethereum/consensus-specs/blob/dbc6c68e3607c217009fcec8ef56db3461978ff7/specs/gloas/builder.md#L1-L200
