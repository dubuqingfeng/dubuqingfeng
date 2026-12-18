#!/usr/bin/env python3
"""Source assertions for Solana CU / CU limit (Agave v4.5.1).

Usage:
    python3 compute_units_source_assert.py /path/to/agave

Static source check only; does not start a validator or run a transaction.
"""
from __future__ import annotations

import sys
from pathlib import Path


def read(root: Path, rel: str) -> str:
    p = root / rel
    if not p.exists():
        raise SystemExit(f"missing source file: {p}")
    return p.read_text(encoding="utf-8", errors="replace")


def main() -> int:
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    root = Path(sys.argv[1]).resolve()

    budget = read(root, "program-runtime/src/execution_budget.rs")
    limits = read(root, "compute-budget/src/compute_budget_limits.rs")
    details = read(root, "compute-budget-instruction/src/compute_budget_instruction_details.rs")
    processor = read(root, "compute-budget-instruction/src/instructions_processor.rs")
    filter_src = read(root, "compute-budget-instruction/src/builtin_programs_filter.rs")
    cb_program = read(root, "programs/compute-budget/src/lib.rs")
    vm = read(root, "program-runtime/src/vm.rs")
    invoke = read(root, "program-runtime/src/invoke_context.rs")
    tx_ctx = read(root, "transaction-context/src/transaction.rs")
    tx_proc = read(root, "svm/src/transaction_processor.rs")
    tx_result = read(root, "svm/src/transaction_processing_result.rs")
    exec_result = read(root, "svm/src/transaction_execution_result.rs")
    logging = read(root, "syscalls/src/logging.rs")
    mem_ops = read(root, "syscalls/src/mem_ops.rs")
    sysvar = read(root, "syscalls/src/sysvar.rs")
    syscalls = read(root, "syscalls/src/lib.rs")
    tss = read(root, "rpc/src/transaction_status_service.rs")

    checks = [
        ("constants", "MAX_COMPUTE_UNIT_LIMIT = 1_400_000", "pub const MAX_COMPUTE_UNIT_LIMIT: u32 = 1_400_000;" in budget),
        ("constants", "DEFAULT_INSTRUCTION_COMPUTE_UNIT_LIMIT = 200_000", "pub const DEFAULT_INSTRUCTION_COMPUTE_UNIT_LIMIT: u32 = 200_000;" in budget),
        ("constants", "MAX_BUILTIN_ALLOCATION_COMPUTE_UNIT_LIMIT = 3_000", "pub const MAX_BUILTIN_ALLOCATION_COMPUTE_UNIT_LIMIT: u32 = 3_000;" in budget),
        ("constants", "DEFAULT_HEAP_COST = 8", "pub const DEFAULT_HEAP_COST: u64 = 8;" in budget),
        ("constants", "heap 默认 32KiB、最大 256KiB", "MAX_HEAP_FRAME_BYTES: u32 = 256 * 1024" in budget and "MIN_HEAP_FRAME_BYTES: u32 = HEAP_LENGTH as u32" in budget),
        ("constants", "loaded accounts 默认上限 64MiB", "MAX_LOADED_ACCOUNTS_DATA_SIZE_BYTES" in budget and "64 * 1024 * 1024" in budget),
        ("limit", "加载前扫描 compute budget 指令", "process_compute_budget_instructions" in processor and "ComputeBudgetInstructionDetails::try_from" in processor),
        ("limit", "同一类型指令重复 → DuplicateInstruction", "duplicate_instruction_error" in details and "self.requested_compute_unit_limit.is_some()" in details),
        ("limit", "未知指令 → InvalidInstructionData", "invalid_instruction_data_error" in details),
        ("limit", "显式 limit clamp 到 MAX_COMPUTE_UNIT_LIMIT", "requested_compute_unit_limit" in details and ".min(MAX_COMPUTE_UNIT_LIMIT)" in details),
        ("limit", "默认公式：builtin 3k + non-builtin/migrated 200k", all(x in details for x in ["MAX_BUILTIN_ALLOCATION_COMPUTE_UNIT_LIMIT", "DEFAULT_INSTRUCTION_COMPUTE_UNIT_LIMIT", "num_migrated", "num_not_migrated", "saturating_mul"])),
        ("limit", "compute budget 程序被分类为 Builtin", "compute_budget::id()" in filter_src and "ProgramKind::Builtin" in filter_src),
        ("limit", "heap 必须 1KiB 对齐且在 32KiB..=256KiB", "is_multiple_of(1024)" in details and "MIN_HEAP_FRAME_BYTES..=MAX_HEAP_FRAME_BYTES" in details),
        ("limit", "loaded accounts limit 为 0 时报错", "InvalidLoadedAccountsDataSizeLimit" in details),
        ("limit", "loaded accounts 默认/上限 64MiB", "MAX_LOADED_ACCOUNTS_DATA_SIZE_BYTES" in details and ".min(MAX_LOADED_ACCOUNTS_DATA_SIZE_BYTES)" in details),
        ("limit", "priority fee 使用 requested limit", "get_prioritization_fee(self.compute_unit_price, u64::from(self.compute_unit_limit))" in limits),
        ("limit", "priority fee 除以 1e6 并向上取整", "MICRO_LAMPORTS_PER_LAMPORT: u64 = 1_000_000" in limits and "saturating_add(MICRO_LAMPORTS_PER_LAMPORT.saturating_sub(1)" in limits),
        ("budget", "ComputeBudgetLimits 转成 SVMTransactionExecutionBudget", "compute_unit_limit: u64::from(self.compute_unit_limit)" in limits and "heap_size: self.updated_heap_bytes" in limits),
        ("budget", "compute-budget Entrypoint 固定 150 CU", "DEFAULT_COMPUTE_UNITS: u64 = 150" in cb_program),
        ("consumption", "TransactionContext 用 ComputeMeter::new(limit)", "ComputeMeter::new(compute_budget.compute_unit_limit)" in tx_proc),
        ("consumption", "ComputeMeter.consume_checked 不足返回错误并把剩余置 0", "compute_meter < amount" in tx_ctx and "saturating_sub(amount)" in tx_ctx and "ComputationalBudgetExceeded" in tx_ctx),
        ("consumption", "process_message 按顶层 instruction 累加 CU", "accumulated_consumed_units" in invoke and "saturating_add(compute_units_consumed)" in invoke),
        ("consumption", "process_executable_chain 用前后剩余差计算", "pre_remaining_units" in invoke and "post_remaining_units" in invoke and "saturating_sub(post_remaining_units)" in invoke),
        ("consumption", "builtin 成功但 0 CU → BuiltinProgramsMustConsumeComputeUnits", "BuiltinProgramsMustConsumeComputeUnits" in invoke),
        ("consumption", "ContextObject::consume 落到 compute_meter", "fn consume(&mut self, amount: u64)" in invoke and "compute_meter" in invoke),
        ("consumption", "heap cost = (ceil(heap/32KiB)-1)*8", "calculate_heap_cost" in vm and "PAGE_SIZE_KB: u64 = 32" in vm and ".saturating_sub(1)" in vm and ".saturating_mul(heap_cost)" in vm),
        ("consumption", "VM 创建前扣 heap cost", "calculate_heap_cost(" in vm and "consume_checked" in vm),
        ("consumption", "VM 非 syscall 异常耗尽剩余 CU（SIMD-0182）", "deplete_cu_meter_on_vm_failure" in vm and "consume(invoke_context.get_remaining())" in vm),
        ("syscall", "sol_log 成本 = max(syscall_base_cost, len)", ".max(len)" in logging and "syscall_base_cost" in logging),
        ("syscall", "sol_log_64 成本 = log_64_units", "log_64_units" in logging),
        ("syscall", "mem op 成本 = max(mem_op_base_cost, n/250)", "mem_op_base_cost.max(" in mem_ops and "cpi_bytes_per_unit" in mem_ops),
        ("syscall", "sysvar 成本 = base + size_of<T>", "sysvar_base_cost" in sysvar and "size_of::<T>()" in sysvar),
        ("syscall", "sha256 base 85 + per-slice byte cost", "sha256_base_cost: 85" in budget and "sha256_byte_cost: 1" in budget and "hash_byte_cost.saturating_mul(" in syscalls),
        ("syscall", "CPI invoke base = 946", "DEFAULT_INVOCATION_COST: u64 = 946" in budget),
        ("syscall", "CPI 字节成本 250 bytes/unit", "cpi_bytes_per_unit: 250" in budget and "cpi_bytes_per_unit" in syscalls),
        ("result", "executed_units 写入执行结果", "pub executed_units: u64" in exec_result and "executed_units," in tx_proc),
        ("result", "executed_units 写入 TransactionStatusMeta.compute_units_consumed", "compute_units_consumed: Some(executed_units)" in tss),
        ("result", "FeesOnly 返回 0；NoOp 返回 limit", "Self::FeesOnly(_) => 0" in tx_result and "Self::NoOp(details) => details.compute_unit_limit" in tx_result),
    ]

    failed = 0
    for group, desc, ok in checks:
        print(f"[{'PASS' if ok else 'FAIL'}] {group:11s} {desc}")
        if not ok:
            failed += 1
    print(f"\n{len(checks) - failed} PASS / {failed} FAIL (total {len(checks)})")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
