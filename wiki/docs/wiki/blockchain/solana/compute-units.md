---
slug: "/Wiki/blockchain/solana/compute-units"
title: Solana Compute Unit：CU 与 CU limit（Agave v4.5.1）
description: 以 Agave v4.5.1 源码为基线，解释 CU limit 的显式/默认计算、MAX 与 heap/price/loaded accounts 预算、ComputeMeter 扣减、syscall/CPI/heap 成本、executed_units 与 priority fee。
---

## 1. 具体问题与结论 {#question}

Solana 里常说的“CU”其实混了四个不同概念：

- **CU limit（预算上限）**：这笔交易最多能消耗多少 compute units；
- **CU consumed（实际消耗）**：执行过程中真正扣掉的 compute units；
- **priority fee**：按**请求的 CU limit** 和 `computeUnitPrice` 计算，不是按实际消耗；
- **costUnits / block cost**：调度和区块成本模型里的交易成本，和 `computeUnitsConsumed` 不是同一个字段。

读完应能回答：

- 为什么没有 `SetComputeUnitLimit` 时，默认 limit 有时是 3,000、有时是 203,000、有时是 1,400,000；
- ComputeBudget 指令本身算不算 CU、算不算 builtin 默认额度；
- 为什么 `sol_log_` 200 字节的日志是 200 CU 而不是 300 CU；
- 为什么失败交易有时 `computeUnitsConsumed` 等于请求的 limit；
- 为什么 `SetComputeUnitLimit` 设太高会让 priority fee 变贵；
- `SetComputeUnitPrice`、`RequestHeapFrame`、`SetLoadedAccountsDataSizeLimit` 各自影响什么。

本文固定 **Agave `v4.5.1`**，提交 [`71c3b6a03aa6cb829635b3a1b57c5be3a4352250`](https://github.com/anza-xyz/agave/commit/71c3b6a03aa6cb829635b3a1b57c5be3a4352250)。

### 结论先行 {#conclusions}

1. **CU limit 在交易执行前确定。** `compute-budget-instruction` 在加载/检查阶段扫描 ComputeBudget 指令，生成 `ComputeBudgetLimits`，再转成 `SVMTransactionExecutionBudget`。[`process_compute_budget_instructions`][A-cb-process]、[`ComputeBudgetLimits`][A-limits]
2. **有 `SetComputeUnitLimit` 就用它，并 clamp 到 `1_400_000`。** 例如请求 1,500,000 实际是 1,400,000；请求 0 允许，但交易几乎不能消耗任何 CU。[`sanitize_and_convert_to_compute_budget_limits`][A-cb-details]
3. **没有 `SetComputeUnitLimit` 时按指令类型求和。** 默认公式（saturating 求和后 clamp 到 1.4M）：[`calculate_default_compute_unit_limit`][A-cb-details]
   ```text
   default_limit =
       (unmigrated_builtin + not_migrated_migrating_builtin) * 3_000
     + (non_builtin + migrated_builtin) * 200_000
   ```
4. **ComputeBudget 指令自身也是 builtin。** 在默认公式里，每条 ComputeBudget 指令占 3,000 CU 额度；它运行时还会作为 builtin 程序执行，`Entrypoint` 固定消耗 150 CU。[`BuiltinProgramsFilter` 测试][A-tests-builtin]、[`compute-budget` 程序][A-cb-program]
5. **同一类型 ComputeBudget 指令只能出现一次。** 第二次出现返回 `DuplicateInstruction(index)`；未知指令返回 `InvalidInstructionData`。源码没有要求它们必须放在第一条，但推荐放前面。[`process_instruction`][A-cb-details]
6. **`MAX_COMPUTE_UNIT_LIMIT = 1_400_000`；每 SBF 指令约 1 CU。** 执行期由 `ComputeMeter` 扣减；syscall、CPI、heap、builtin 另有成本。[`execution_budget.rs` 常量][A-exec-const]、[`ComputeMeter`][A-meter]
7. **heap 成本只在创建 SBF VM 时扣。** 公式是 `(ceil(heap_size / 32KiB) - 1) * 8`；默认 32 KiB 免费，64 KiB 为 8 CU，256 KiB 为 56 CU。[`calculate_heap_cost`][A-vm-heap]、[`create_vm!`][A-vm-create]
8. **`executed_units` 是前后剩余额度之差，按顶层 instruction 累加。** 写入 `executed_units`，再写入 `TransactionStatusMeta.compute_units_consumed`；`simulateTransaction` 的 `unitsConsumed` 来自同一处。[`process_message`][A-invoke]、[`transaction_processor`][A-tx-proc]、[`TransactionStatusMeta` 赋值][A-tss]
9. **失败交易不一定只记录实际消耗。** `consume_checked` 不足时会失败并把剩余置 0；SBF VM 的非 syscall 异常在 `deplete_cu_meter_on_vm_failure` 下会消耗剩余全部 CU。因此 `executed_units` 可能等于请求的 limit。[`ComputeMeter`][A-meter]、[`vm.rs` 失败处理][A-vm-deplete]
10. **priority fee 用 requested limit，不用 consumed。** 公式：`ceil(compute_unit_price_micro_lamports * compute_unit_limit / 1_000_000)`；`compute_unit_price` 来自 `SetComputeUnitPrice`。[`get_prioritization_fee`][A-limits]
11. **`SetLoadedAccountsDataSizeLimit` 不是 CU。** 它限制交易能加载的账户数据字节数，默认 64 MiB；值 0 直接报 `InvalidLoadedAccountsDataSizeLimit`，超过 64 MiB 被 clamp。[`sanitize_and_convert...`][A-cb-details]
12. **`SetComputeUnitPrice`、`RequestHeapFrame`、`SetLoadedAccountsDataSizeLimit` 与 `SetComputeUnitLimit` 一样受“每种最多一次”约束。** 去重错误发生在交易加载阶段，不是执行到该指令时才报。[`process_instruction`][A-cb-details]

### 版本与证据边界 {#versions}

| 对象 | 固定基线 | 本文能证明什么 |
| --- | --- | --- |
| Agave 主路径 | `v4.5.1`，提交 [`71c3b6a`](https://github.com/anza-xyz/agave/commit/71c3b6a03aa6cb829635b3a1b57c5be3a4352250) | 该版本的常量、默认公式、指令处理、计量器、syscall 成本、结果与 priority fee 路径 |
| 实验 E1 | 2026-12-18，本地源码断言 | 38 项源码常量/分支/公式断言；不是 validator 运行测试 |
| 实验 E2 | 未执行 | 需要本地 validator / RPC；文中标为待验证 |

## 2. 最小心智模型 {#model}

![Compute Unit：CU limit 预算、执行扣减与 priority fee 的源码路径](/img/blockchain/solana-compute-units.svg)

一条交易从指令到 CU 结果：

```text
instructions
  → ComputeBudgetInstructionDetails
       SetComputeUnitLimit? ──yes→ requested value (clamp 1.4M)
                            └─no──→ default formula (builtin 3k / non-builtin 200k)
       SetComputeUnitPrice / RequestHeapFrame / SetLoadedAccountsDataSizeLimit
  → ComputeBudgetLimits
  → SVMTransactionExecutionBudget + TransactionContext(ComputeMeter::new(limit))
  → process_message
       每个顶层 instruction：pre_remaining - post_remaining
       SBF 1 CU/指令 + syscall + CPI + heap
  → executed_units → TransactionStatusMeta.computeUnitsConsumed
  → priority fee = ceil(price * requested_limit / 1e6)
```

| 对象 | 作用 | 不能由它推出的结论 |
|---|---|---|
| `ComputeBudgetLimits` | 指令解析后的 limit、price、heap、loaded accounts 上限 | 不是实际消耗 |
| `SVMTransactionExecutionBudget` | 执行期预算：CU limit、heap、stack depth、trace 长度等 | `compute_unit_limit` 不是 per-instruction 硬上限 |
| `SVMTransactionExecutionCost` | syscall/CPI/heap/builtin 的单价表 | 不是交易级 limit |
| `ComputeMeter` | 执行期剩余 CU 计数器，初始为 limit | 不负责计算 priority fee |
| `TransactionContext` | 持有 `compute_meter`、instruction trace、账户上下文 | 不是 Blockstore 状态 |
| `executed_units` | 实际扣掉的 CU（或失败时被耗尽的额度） | 不是 priority fee 的乘数 |
| `compute_units_consumed` | 写入交易状态 meta 的实际 CU | 不是 `costUnits` |
| `costUnits` | 成本模型字段 | 不是 CU 消耗 |

## 3. CU limit 是怎么算的 {#limit}

### 3.1 先扫描 ComputeBudget 指令

`process_compute_budget_instructions` 把交易 instructions 交给 `ComputeBudgetInstructionDetails::try_from`，逐个识别 ComputeBudget program 指令，再调用 `sanitize_and_convert_to_compute_budget_limits`：[`process_compute_budget_instructions`][A-cb-process]、[`try_from`][A-cb-details]

```text
ComputeBudgetProgram:
  RequestHeapFrame(u32)
  SetComputeUnitLimit(u32)
  SetComputeUnitPrice(u64)
  SetLoadedAccountsDataSizeLimit(u32)
```

处理规则：

- 每个字段对应 `Option<(instruction_index, value)>`；
- 同一类型第二次出现 → `TransactionError::DuplicateInstruction(index)`；
- 不能解析成上述指令 → `InvalidInstructionData`（带指令 index）；
- 扫描不要求 ComputeBudget 指令必须在最前面；只要每种最多一次即可。

```rust
// 源码结构（简化）
if self.requested_compute_unit_limit.is_some() {
    return Err(duplicate_instruction_error); // DuplicateInstruction(index)
}
self.requested_compute_unit_limit = Some((index, compute_unit_limit));
```

[`process_instruction`][A-cb-details]

### 3.2 显式 `SetComputeUnitLimit`

```text
requested = SetComputeUnitLimit(u32)
compute_unit_limit = min(requested, MAX_COMPUTE_UNIT_LIMIT)   // MAX = 1_400_000
```

- 请求 `MAX + 1` → 实际 `1_400_000`；源码测试覆盖。[`instructions_processor` 测试][A-cb-tests]
- 请求 `0` 是合法的；但交易几乎无法执行任何耗 CU 的操作。
- `SetComputeUnitLimit` 本身是一条 ComputeBudget 指令，运行时还要消耗 150 CU（见 §4.6）。

### 3.3 未设置时的默认公式

只有**完全没有 `SetComputeUnitLimit`** 时，才走默认计算：[`calculate_default_compute_unit_limit`][A-cb-details]

```text
default = saturating_sum(
    (num_unmigrated_builtin + num_migrating_not_migrated) * 3_000
  + (num_non_builtin + num_migrating_migrated)       * 200_000
)
limit = min(default, 1_400_000)
```

分类来自 `BuiltinProgramsFilter`：[`BuiltinProgramsFilter`][A-builtin-filter]

| 指令类型 | 判断 | 默认分配 |
|---|---|---|
| `Builtin` | 未迁移的 builtin（含 System、Vote、Stake、Config、ComputeBudget 等） | 3,000 CU（`MAX_BUILTIN_ALLOCATION_COMPUTE_UNIT_LIMIT`） |
| `NotBuiltin` | 用户部署的 SBF 程序 | 200,000 CU（`DEFAULT_INSTRUCTION_COMPUTE_UNIT_LIMIT`） |
| `MigratingBuiltin` | 正在迁移的 builtin：迁移 feature 未激活按 3,000；激活后按 200,000 | 3,000 / 200,000 |

[`execution_budget.rs` 常量][A-exec-const]、[`BuiltinProgramsFilter` 测试][A-tests-builtin]

几个关键点：

1. **计数是 `Saturating<u16>`，乘法/加法是 saturating，最后再 `.min(MAX_COMPUTE_UNIT_LIMIT)`。** 所以即使指令很多也不会溢出，最多 1.4M。
2. **ComputeBudget 指令自身被归类为 `Builtin`。** 因此“1 条 `RequestHeapFrame` + 1 条普通 SBF 指令”的默认 limit 是 `3,000 + 200,000 = 203,000`，源码测试就是这个期望值。[`instructions_processor` 测试][A-cb-tests]
3. **迁移 feature 生效后，迁移的 builtin 从 3,000 变成 200,000。** 同一个交易在不同 feature set 下默认 limit 可能不同。

### 3.4 默认 limit 的例子

| 交易指令（无 `SetComputeUnitLimit`） | 默认 limit |
|---|---|
| 1 条 System transfer（builtin） | 3,000 |
| 1 条 System transfer + 1 条 `SetComputeUnitPrice`（都是 builtin） | 6,000 |
| 1 条 System transfer + 1 条 SPL Token 指令（SBF） | 203,000 |
| 1 条 `RequestHeapFrame` + 1 条 SBF 指令 | 203,000（测试期望） |
| 8 条 SBF 指令 | 1,600,000 → clamp 1,400,000 |
| 1 条已迁移 builtin + 1 条 SBF 指令 | 400,000（迁移 feature 激活后） |

这也解释了为什么“不写 `SetComputeUnitLimit`”并不总是 200,000：它是**按指令类型累加**的，而且 ComputeBudget 指令自己也算 builtin。

### 3.5 其他 ComputeBudget 指令

| 指令 | 默认 | 校验 / 行为 |
|---|---|---|
| `SetComputeUnitPrice(price)` | 0 micro-lamports/CU | 每个交易最多 1 次；影响 priority fee，不影响 CU 数量；允许 0 和 `u64::MAX` |
| `RequestHeapFrame(bytes)` | 32 KiB（`MIN_HEAP_FRAME_BYTES`） | 必须在 `32 KiB..=256 KiB` 且是 1024 的倍数；否则 `InvalidInstructionData`；不会静默 clamp |
| `SetLoadedAccountsDataSizeLimit(bytes)` | 64 MiB | 0 → `InvalidLoadedAccountsDataSizeLimit`；超过 64 MiB 被 clamp 到 64 MiB |

[`sanitize_and_convert_to_compute_budget_limits`][A-cb-details]、[`sanitize_requested_heap_size`][A-cb-details]

`ComputeBudgetLimits` 最终长这样：[`ComputeBudgetLimits`][A-limits]

```rust
pub struct ComputeBudgetLimits {
    pub updated_heap_bytes: u32,
    pub compute_unit_limit: u32,
    pub compute_unit_price: u64,
    pub loaded_accounts_bytes: NonZeroU32,
}
```

`get_compute_budget_and_limits` 把它转成执行预算：[`get_compute_budget_and_limits`][A-limits]

```text
SVMTransactionExecutionBudget {
    compute_unit_limit: limits.compute_unit_limit,
    heap_size: limits.updated_heap_bytes,
    max_instruction_stack_depth: 5（SIMD-0268 激活后 9）,
    max_instruction_trace_length: 64,
    max_call_depth: 64,
    sha256_max_slices: 20_000,
    ...
}
```

`SetComputeUnitPrice` 和 `SetLoadedAccountsDataSizeLimit` 不改变 CU limit；`RequestHeapFrame` 改变的是 heap 大小与后续 heap 成本。`SIMD-0268` 只改 instruction stack depth，不改 CU limit。[`SVMTransactionExecutionBudget::new_with_defaults`][A-exec-budget]

## 4. CU 是怎么消耗的 {#consumption}

### 4.1 `ComputeMeter`

`TransactionContext` 用 `ComputeMeter::new(compute_budget.compute_unit_limit)` 初始化剩余 CU：[`transaction_processor`][A-tx-proc]、[`ComputeMeter`][A-meter]

```rust
pub struct ComputeMeter(Cell<u64>);

pub fn consume_checked(&self, amount: u64) -> Result<(), ...> {
    let compute_meter = self.0.get();
    let exceeded = compute_meter < amount;
    self.0.set(compute_meter.saturating_sub(amount));
    if exceeded {
        return Err(Box::new(InstructionError::ComputationalBudgetExceeded));
    }
    Ok(())
}
```

要点：

- **不足时仍然把剩余置 0**，然后返回 `ComputationalBudgetExceeded`；
- `consume_unchecked` 是 saturating subtract，不检查；
- `get_remaining` 返回当前剩余；
- syscall/builtin 多用 `consume_checked`；VM 的基础扣减通过 `ContextObject::consume` → `consume_unchecked`。[`InvokeContext::consume_checked`][A-invoke-consume]

### 4.2 顶层指令的 CU 统计

`process_message` 对每个顶层 instruction 执行 `process_instruction`，并把 `compute_units_consumed` 用 `saturating_add` 累加到 `accumulated_consumed_units`：[`process_message`][A-invoke]

```text
每个顶层 instruction:
  pre_remaining  = get_remaining()
  ... 执行（builtin 或 SBF）...
  post_remaining = get_remaining()
  compute_units_consumed = pre_remaining - post_remaining
  accumulated += compute_units_consumed
```

`process_executable_chain` 在 builtin 和 SBF 两条路径最后都做 `pre_remaining - post_remaining`；如果 builtin 返回成功但消耗 0 CU，会返回 `BuiltinProgramsMustConsumeComputeUnits`。[`process_executable_chain`][A-invoke-chain]

### 4.3 sBPF 指令

- 每条 sBPF 指令（基本操作）按 **1 CU** 计；JIT 可以按基本块结算，结果与逐指令一致；
- VM 通过 `ContextObject::consume` 扣减，Agave 的 `InvokeContext` 实现把它落到 `TransactionContext.compute_meter`。[`InvokeContext` 的 `ContextObject` 实现][A-invoke-consume]
- **异常路径**：当 sBPF 执行返回非 `SyscallError` 的 VM 错误，且 feature `deplete_cu_meter_on_vm_failure` 激活（源码注释说所有网络都已激活，fuzzing 关闭），会执行 `consume(get_remaining())`，把剩余 CU 全部耗尽。这就是 SIMD-0182 的“异常失败按请求 CU 计费”。[`vm.rs` 失败处理][A-vm-deplete]

> sBPF 的 1 CU/指令与 JIT 基本块记账在 `solana-sbpf` 项目中实现；Agave 侧负责把 `ContextObject::consume` 接到 `ComputeMeter`。参见 [SIMD-0182](https://github.com/solana-foundation/solana-improvement-documents/blob/main/proposals/0182-conditional-cu-metering.md)。

### 4.4 Heap 成本

每次创建 SBF VM 前，会扣 heap 成本：[`create_vm!`][A-vm-create]

```rust
let heap_cost_result = invoke_context.consume_checked(
    calculate_heap_cost(heap_size, heap_cost)
);
```

公式：[`calculate_heap_cost`][A-vm-heap]

```text
heap_cost = (ceil(heap_size / 32 KiB) - 1) * DEFAULT_HEAP_COST
DEFAULT_HEAP_COST = 8
```

| heap_size | 额外 32KiB 页数 | 成本 |
|---|---|---|
| 32 KiB（默认） | 0 | 0 CU |
| 64 KiB | 1 | 8 CU |
| 96 KiB | 2 | 16 CU |
| 256 KiB（最大） | 7 | 56 CU |

注意：

- 默认 32 KiB 不额外收费；
- 每次创建 VM 都会扣（包括通过 CPI 进入 SBF 程序的每次调用）；
- `RequestHeapFrame` 只改变 heap 大小，真正扣费在 VM 创建时。

### 4.5 Syscall 成本

执行成本表在 `SVMTransactionExecutionCost::default()`：[`execution_budget.rs` 默认成本][A-exec-cost]

| 操作 | 源码公式 | 默认例子 |
|---|---|---|
| `sol_log_` | `max(syscall_base_cost, len)` | 200 字节日志 = max(100, 200) = 200 CU，不是 100+200 |
| `sol_log_64_` | `log_64_units` | 100 CU |
| `sol_log_pubkey` | `log_pubkey_units` | 100 CU |
| `sol_log_data` | `base + 100 * fields + total_bytes` | 基础 100，每个字段再加 100，字节再按长度 |
| `sol_memcpy` / `memmove` / `memcmp` / `memset` | `max(mem_op_base_cost, n / 250)` | 1,000 字节 = max(10, 4) = 10 CU；250,000 字节 = 1,000 CU |
| 读 sysvar | `sysvar_base_cost + size_of::<T>()` | Clock 40 字节 → 140 CU |
| `sol_create_program_address` | `create_program_address_units` | 1,500 CU |
| `sol_try_find_program_address` | 1,500 CU 起，每个失败 bump 再扣 1,500 | 最坏多轮约 384,000 CU |
| `sol_sha256` / `keccak256` / `blake3` / `sha512` | `85 + Σ max(10, floor(len/2))` | 1 KiB 单 slice：85 + 512 = 597 CU |
| `secp256k1_recover` | 25,000 CU | 固定 |
| `get_remaining_compute_units` | 100 CU | 固定 |
| `set_return_data` | `100 + len / 250` | 按长度 |
| `get_return_data` | `100 + (len + 32) / 250` | 按长度 |
| Poseidon | `61 * n² + 542` | 1 input = 603 CU；2 inputs = 786 CU |
| CPI 基础 | `invoke_units = 946` + 按数据字节的 `cpi_bytes_per_unit = 250` 计费 | 另加被调用程序自身成本 |

[`syscalls/logging.rs`][A-syscall-log]、[`syscalls/mem_ops.rs`][A-syscall-mem]、[`syscalls/sysvar.rs`][A-syscall-sysvar]、[`syscalls/lib.rs` 哈希][A-syscall-hash]、[`execution_budget.rs` 成本表][A-exec-cost]

其他默认成本（v4.5.1）：

- Curve25519 Edwards：validate 159、add 473、sub 475、mul 2,177、MSM base 2,273 + 增量 758；
- Curve25519 Ristretto：validate 169、add 521、sub 519、mul 2,208、MSM base 2,303 + 增量 788；
- alt_bn128：G1 add 334、G2 add 535、G1 mul 3,840、G2 mul 15,670、pairing 首对 36,364 + 后续 12,121；
- BLS12-381：G1 add 128、G2 add 203、G1 sub 129、G2 sub 204、G1 mul 4,627、G2 mul 8,255、pairing 首对 25,445 + 后续 13,023；
- secp256r1：add/sub 520、mul 9,000、validate 20、decompress 610、MSM 9,000 + 增量 3,800；
- `big_modular_exponentiation`：base 50 + 按操作数长度/指数长度的复杂度公式（SIMD-0529）；`poseidon`：`61*n²+542`。

[`SVMTransactionExecutionCost::default`][A-exec-cost]

### 4.6 Builtin 与 ComputeBudget 指令

Builtin 程序通过 `declare_process_instruction!` 声明固定 CU 成本；例如 ComputeBudget 程序 `Entrypoint` 固定 150 CU：[`programs/compute-budget/src/lib.rs`][A-cb-program]、[`declare_process_instruction!`][A-invoke-chain]

```rust
pub const DEFAULT_COMPUTE_UNITS: u64 = 150;
declare_process_instruction!(Entrypoint, DEFAULT_COMPUTE_UNITS, |_invoke_context| {
    // Do nothing, compute budget instructions handled by the runtime
    Ok(())
});
```

因此：

- 一条 `SetComputeUnitPrice` 或 `SetComputeUnitLimit` 指令运行时也消耗 150 CU；
- 如果你设置 `SetComputeUnitLimit(200_000)`，且它放在第一条，那么后续可用约 `200_000 - 150 * N_compute_budget_instructions`；
- 无显式 limit 时，每条 ComputeBudget 指令在默认公式里按 3,000 计（不是 150）。

### 4.7 `executed_units` 的最终去向

- `process_message` 的 `accumulated_consumed_units` 写入 `ExecutedTransaction.execution_details.executed_units`；[`transaction_processor`][A-tx-proc]
- `TransactionStatusMeta.compute_units_consumed = Some(executed_units)`；[`transaction_status_service`][A-tss]
- `simulateTransaction` 的 `unitsConsumed` 也来自 `processed_tx.executed_units()`；[`bank.rs` 模拟路径][A-bank-sim]
- 不同 `TransactionProcessingResult`：
  - `Executed`：`executed_units`
  - `FeesOnly`：0
  - `NoOp`：请求的 `compute_unit_limit`

[`TransactionProcessingResult::executed_units`][A-proc-result]

## 5. Priority fee 与 CU limit {#fees}

`ComputeBudgetLimits::get_prioritization_fee` 使用 **requested limit**，不是 consumed：[`get_prioritization_fee`][A-limits]

```text
micro_lamports = compute_unit_price * compute_unit_limit
priority_fee_lamports = ceil(micro_lamports / 1_000_000)
```

源码实现用 `u128` 乘、`saturating_add(999_999)` 再 `/ 1_000_000`；溢出或无法转 `u64` 时返回 `u64::MAX`。[`get_prioritization_fee`][A-limits]

例子：

| price（micro-lamports/CU） | requested limit | priority fee |
|---|---|---|
| 0 | 任意 | 0 |
| 1,000 | 200,000 | ceil(200,000,000 / 1,000,000) = 200 lamports |
| 999,999 | 1 | ceil(999,999 / 1,000,000) = 1 lamport |
| 1,000,000 | 1 | 1 lamport |
| 1,000,001 | 1 | 2 lamports |

源码测试覆盖了这些边界：[`compute_budget_limits` 测试][A-limits]

因此：

- 把 `SetComputeUnitLimit` 设得过高，会直接抬高 priority fee；
- 只设置 `SetComputeUnitPrice` 而不设置 `SetComputeUnitLimit` 时，limit 仍走默认公式（并且 `SetComputeUnitPrice` 作为 builtin 会占 3,000 默认额度）；
- priority fee 和基础签名费是不同部分；这里只讨论 priority fee；
- `computeUnitsConsumed` 是实际执行量，`costUnits` 是成本模型字段；不要用 `computeUnitsConsumed` 反推 priority fee。[`TransactionStatusMeta` 字段][A-status-client]

## 6. 常见误区与边界 {#pitfalls}

1. **“200,000 CU 是每条指令的硬上限”**：不是。200,000 是“没有显式 limit 时，每条非 builtin 指令对交易默认额度的贡献”；交易里只有一个共享的 `ComputeMeter`。真正的执行约束还有 stack depth、instruction trace 长度、call depth、heap 等。
2. **“ComputeBudget 指令免费 / 不占额度”**：不是。运行时每条消耗 150 CU；无显式 limit 时，默认公式里每条按 builtin 3,000 计。
3. **“`sol_log_` 是 100 + 字节数”**：源码是 `max(100, len)`；200 字节 = 200 CU。
4. **“`RequestHeapFrame` 只改 heap，不扣 CU”**：改 heap 会改变 `calculate_heap_cost`，每次创建 VM 扣一次；默认 32 KiB 才免费。
5. **“失败就只扣实际消耗”**：`consume_checked` 不足会把剩余清零；VM 非 syscall 异常会耗尽剩余，`executed_units` 可能等于 limit；`NoOp` 直接报告 limit；`FeesOnly` 为 0。
6. **“没有 `SetComputeUnitLimit` 就是 200k”**：不是；可能 3k、6k、203k、1.4M，取决于指令类型和数量。
7. **“限额外还能靠堆内存绕过”**：heap 有硬上限 256 KiB，且超过 32 KiB 的部分按页计 CU；`SetLoadedAccountsDataSizeLimit` 另有 64 MiB 上限。
8. **“`computeUnitsConsumed` 就是 `costUnits`”**：不是；一个是执行扣减，一个是交易成本模型字段。

## 7. 复现实验 {#experiments}

### E1：v4.5.1 源码断言（已执行） {#e1}

环境：2026-12-18，本地下载 Agave `v4.5.1` 源码；不启动 validator。脚本：[`compute_units_source_assert.py`](/examples/solana/compute_units_source_assert.py)。

```bash
python3 compute_units_source_assert.py /path/to/agave
```

结果：**38 PASS / 0 FAIL**。

| 组 | 覆盖断言 | 结果 |
|---|---|---|
| constants | 1.4M / 200k / 3k / heap 8 / 32KiB-256KiB / 64MiB / CPI 946 / 250 bytes per unit | PASS |
| limit | 加载前扫描、重复/未知指令错误、显式 clamp、默认公式、ComputeBudget 归类 builtin、heap 对齐校验、loaded accounts 0/上限、priority fee 使用 requested limit 并向上取整 | PASS |
| budget | `ComputeBudgetLimits` → `SVMTransactionExecutionBudget`、compute-budget Entrypoint 150 CU | PASS |
| consumption | `ComputeMeter::new(limit)`、`consume_checked` 不足清 0、process_message 累加、前后差值、builtin 0 CU 错误、heap 公式、VM 异常耗尽 | PASS |
| syscall | `sol_log` max(100,len)、`log_64` 100、mem op max(10,n/250)、sysvar base+size、hash 85+bytes、CPI 946 / 250 | PASS |
| result | `executed_units` 写入 execution details 与 `TransactionStatusMeta.compute_units_consumed`；FeesOnly=0、NoOp=limit | PASS |

源码断言证明公式与分支存在，不证明某个具体交易在某个 slot 的实际 CU；后者需要运行期实验。

### E2：RPC / validator 观察（未执行） {#e2}

1. 启动本地 `solana-test-validator`，部署一个最小 SBF 程序；
2. 发一笔不含 `SetComputeUnitLimit` 的交易，读 `getTransaction` 的 `meta.computeUnitsConsumed`；
3. 发一笔含 `SetComputeUnitLimit(100_000)` 和 `SetComputeUnitPrice(1000)` 的交易，读同一字段与账户扣费；
4. 用 `simulateTransaction` 对比 `unitsConsumed` 与 `computeUnitsConsumed`；
5. 在日志里搜索 `Program ... consumed X of Y compute units`；
6. 测试重复 `SetComputeUnitLimit` / 非法 `RequestHeapFrame` / `SetLoadedAccountsDataSizeLimit(0)` 的错误；
7. 测试 64KiB heap 与 256KiB heap 的差异；
8. 测试一个 SBF 非 syscall 异常（如空指针）观察是否耗尽 limit。

预期现象（待验证）：与上述源码分支一致；实际结果还受 feature set、节点版本和交易打包影响。

## 8. 工程建议 {#tradeoffs}

1. **模拟后再设 limit**：用 `simulateTransaction` 拿到 `unitsConsumed`，按 10%–20% 余量设置 `SetComputeUnitLimit`；不要盲目设 1.4M，因为 priority fee 按 requested limit 计算。
2. **算清默认值**：如果没设 `SetComputeUnitLimit`，记住 `SetComputeUnitPrice`/`RequestHeapFrame` 等 ComputeBudget 指令自身也占 builtin 默认额度。
3. **优化大头**：syscall/CPI/日志通常比普通算术指令贵得多；优先减少 `sol_log_`、`sol_invoke`、`find_program_address` 和重加密调用。
4. **控制 heap**：默认 32 KiB 免费；确需更大 heap 时注意每创建一个 VM 都会扣页成本。
5. **失败路径**：对可能触发 VM 异常的交易留足 limit，否则 `computeUnitsConsumed` 可能直接等于 limit，成本更高。
6. **监控**：线上同时看 `computeUnitsConsumed`、`costUnits`、priority fee 与失败率，不要只用一个指标。

## 9. 相关阅读与资料 {#sources}

- [Solana RPC：getBlock 源码路径](./get-block.md)：交易状态与 `computeUnitsConsumed` 如何随块返回。
- [Solana RPC：getAccountInfo 与 getProgramAccounts 源码路径](./rpc-account-queries.md)：账户读取与 RPC 配置。
- [Solana SVM](./svm.md)：交易批处理、账户上下文与程序运行时。
- [Solana 交易与数据路径](./data-path.md)：Leader、shred、重放与 RPC 观察边界。
- Agave 仓库：[anza-xyz/agave](https://github.com/anza-xyz/agave)。
- 本文固定提交：[`71c3b6a`](https://github.com/anza-xyz/agave/commit/71c3b6a03aa6cb829635b3a1b57c5be3a4352250)。
- [SIMD-0182: Consume requested CUs for sBPF failures](https://github.com/solana-foundation/solana-improvement-documents/blob/main/proposals/0182-conditional-cu-metering.md)。
- [SIMD-0170: Builtin instruction cost and budget](https://github.com/solana-foundation/solana-improvement-documents/blob/main/proposals/0170-builtin-instruction-cost-and-budget.md)。

[A-exec-budget]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/program-runtime/src/execution_budget.rs#L1-L300
[A-exec-const]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/program-runtime/src/execution_budget.rs#L21-L40
[A-exec-cost]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/program-runtime/src/execution_budget.rs#L230-L300
[A-limits]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/compute-budget/src/compute_budget_limits.rs#L16-L107
[A-cb-details]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/compute-budget-instruction/src/compute_budget_instruction_details.rs#L53-L219
[A-cb-process]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/compute-budget-instruction/src/instructions_processor.rs#L13-L19
[A-cb-tests]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/compute-budget-instruction/src/instructions_processor.rs#L70-L160
[A-builtin-filter]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/compute-budget-instruction/src/builtin_programs_filter.rs#L1-L70
[A-tests-builtin]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/compute-budget-instruction/src/builtin_programs_filter.rs#L80-L115
[A-cb-program]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/programs/compute-budget/src/lib.rs#L1-L9
[A-vm-heap]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/program-runtime/src/vm.rs#L36-L47
[A-vm-create]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/program-runtime/src/vm.rs#L106-L134
[A-vm-deplete]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/program-runtime/src/vm.rs#L390-L415
[A-invoke]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/program-runtime/src/invoke_context.rs#L498-L535
[A-invoke-chain]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/program-runtime/src/invoke_context.rs#L599-L738
[A-invoke-consume]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/program-runtime/src/invoke_context.rs#L69-L116
[A-meter]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/transaction-context/src/transaction.rs#L28-L64
[A-tx-proc]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/svm/src/transaction_processor.rs#L1130-L1195
[A-tx-proc-result]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/svm/src/transaction_processor.rs#L1295-L1305
[A-exec-result]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/svm/src/transaction_execution_result.rs#L30-L40
[A-proc-result]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/svm/src/transaction_processing_result.rs#L108-L113
[A-tss]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/rpc/src/transaction_status_service.rs#L335-L348
[A-status-client]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/transaction-status-client-types/src/lib.rs#L390-L405
[A-syscall-log]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/syscalls/src/logging.rs#L9-L21
[A-syscall-mem]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/syscalls/src/mem_ops.rs#L3-L10
[A-syscall-sysvar]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/syscalls/src/sysvar.rs#L7-L16
[A-syscall-hash]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/syscalls/src/lib.rs#L2829-L2885
[A-bank-sim]: https://github.com/anza-xyz/agave/blob/71c3b6a03aa6cb829635b3a1b57c5be3a4352250/runtime/src/bank.rs#L4120-L4170
