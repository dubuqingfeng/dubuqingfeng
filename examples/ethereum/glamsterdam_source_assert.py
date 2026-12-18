#!/usr/bin/env python3
"""Source assertions for Ethereum Glamsterdam (Reth v2.12.1 + evm2 v1.0.0 + consensus-specs).

Usage:
    python3 glamsterdam_source_assert.py <reth-root> <evm2-root> <consensus-specs-root>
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
    if len(sys.argv) != 4:
        raise SystemExit(__doc__)
    reth, evm2, specs = (Path(p).resolve() for p in sys.argv[1:4])

    r_evm_lib = read(reth, "crates/ethereum/evm/src/lib.rs")
    r_exec = read(reth, "crates/ethereum/evm/src/executor.rs")
    r_chainspec = read(reth, "crates/chainspec/src/spec.rs")
    r_validator = read(reth, "crates/payload/validator/src/amsterdam.rs")
    r_bal_exec = read(reth, "crates/engine/tree/src/tree/payload_processor/bal/execute.rs")
    r_bal_mod = read(reth, "crates/engine/tree/src/tree/payload_processor/bal/mod.rs")
    r_wire = read(reth, "crates/net/eth-wire-types/src/block_access_lists.rs")
    r_snap = read(reth, "crates/net/downloaders/src/snap/block_access_list.rs")
    r_provider = read(reth, "crates/storage/provider/src/bal.rs")
    r_rpc = read(reth, "crates/rpc/rpc-eth-api/src/helpers/bal.rs")
    r_bal_types = read(reth, "crates/evm/execution-types/src/bal.rs")

    e_const = read(evm2, "crates/evm2/src/constants.rs")
    e_version = read(evm2, "crates/evm2/src/version/mod.rs")
    e_features = read(evm2, "crates/evm2/src/version/features.rs")
    e_gas = read(evm2, "crates/evm2/src/interpreter/gas.rs")
    e_gas_params = read(evm2, "crates/evm2/src/version/gas_params.rs")
    e_eth_mod = read(evm2, "crates/evm2/src/ethereum/mod.rs")
    e_block_mod = read(evm2, "crates/evm2/src/block/ethereum/mod.rs")
    e_block_exec = read(evm2, "crates/evm2/src/block/ethereum/execution.rs")
    e_ix_block = read(evm2, "crates/evm2/src/interpreter/instructions/block.rs")
    e_ix_system = read(evm2, "crates/evm2/src/interpreter/instructions/system.rs")
    e_bal_mod = read(evm2, "crates/evm2/src/evm/bal/mod.rs")
    e_bal_account = read(evm2, "crates/evm2/src/evm/bal/account.rs")
    e_bal_list = read(evm2, "crates/evm2/src/evm/bal/list.rs")
    e_bal_context = read(evm2, "crates/evm2/src/evm/bal/bal_context.rs")

    s_beacon = read(specs, "specs/gloas/beacon-chain.md")
    s_builder = read(specs, "specs/gloas/builder.md")

    checks = [
        ("reth", "Amsterdam 已接入 chainspec；genesis 填 BAL hash 与 slot number",
         "EthereumHardfork::Amsterdam" in r_chainspec and "EMPTY_BLOCK_ACCESS_LIST_HASH" in r_chainspec and "genesis.slot_number.unwrap_or(0)" in r_chainspec),
        ("reth", "Amsterdam payload 必须有 BAL hash / slot number，之前必须没有",
         "PostAmsterdamBlockWithoutBlockAccessList" in r_validator and "PostAmsterdamBlockWithoutSlotNumber" in r_validator and "PreAmsterdamBlockWithBlockAccessList" in r_validator and "PreAmsterdamBlockWithSlotNumber" in r_validator),
        ("reth", "slot_number 进入 EthBlockExecutionCtx 与 payload v4",
         "pub slot_number: Option<u64>" in r_evm_lib and "payload.payload.as_v4().map(|v4| v4.slot_number)" in r_evm_lib),
        ("reth", "EIP-8037 决定 separate block gas；tx gas cap 为 AMSTERDAM 值",
         "self.version.feature(evm2::EvmFeatures::EIP8037)" in r_evm_lib and "MAX_TX_TOTAL_GAS_LIMIT_AMSTERDAM" in r_evm_lib),
        ("reth", "BlockExecutor 的 BlockAccessList = evm2::Bal；可 set/build/finish",
         "type BlockAccessList = Bal;" in r_exec and "fn set_block_access_list" in r_exec and "fn enable_block_access_list_builder" in r_exec and "fn finish_with_prepared_block_access_list" in r_exec),
        ("reth", "BAL 并行执行：worker 推测执行 + canonical 按序提交 + 重建 BAL",
         "worker::spawn_worker" in r_bal_exec and "canonical_executor" in r_bal_exec and "finish_with_block_access_list" in r_bal_exec and "BAL-driven parallel block execution" in r_bal_mod),
        ("reth", "eth/71 的 GetBlockAccessLists / BlockAccessLists 原始 RLP 类型",
         "pub struct GetBlockAccessLists" in r_wire and "pub struct BlockAccessLists" in r_wire and "EIP-8159" in r_wire and "EMPTY_STRING_CODE" in r_wire),
        ("reth", "snap BAL 下载按 header 中的 BAL hash 认证",
         "BlockAccessListDownloader" in r_snap and "block_access_list_hash" in r_snap and "EIP-8189" in r_snap),
        ("reth", "BAL 有内存/rocksdb store 与保留窗口",
         "InMemoryBalStore" in r_provider and "RocksDBBalStore" in r_provider and "BAL_RETENTION_PERIOD_SLOTS" in r_provider),
        ("reth", "RPC 未命中缓存时重放 block 构建 BAL，并可缓存",
         "get_block_access_list" in r_rpc and "enable_block_access_list_builder" in r_rpc and "finish_with_prepared_block_access_list" in r_rpc and "cache_computed_bals" in r_rpc),
        ("reth", "Reth 使用 evm2 的 Bal 作为执行类型",
         "DecodedEvmBal" in r_bal_types and "evm2::evm::Bal" in r_bal_types),
        ("evm2", "EIP-7954：code 64KiB / initcode 128KiB",
         "MAX_CODE_SIZE_AMSTERDAM: usize = 0x10000" in e_const and "MAX_INITCODE_SIZE_AMSTERDAM: usize = 2 * MAX_CODE_SIZE_AMSTERDAM" in e_const),
        ("evm2", "EIP-8037：tx.gas 上限 2^32-1",
         "MAX_TX_TOTAL_GAS_LIMIT_AMSTERDAM: u64 = (1 << 32) - 1" in e_const),
        ("evm2", "EIP-7708 Transfer topic 常量",
         "EIP7708_TRANSFER_TOPIC" in e_const and "ddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef" in e_const),
        ("evm2", "AMSTERDAM 启用 8037/7708/8246/2780 与 SLOTNUM/DUPN/SWAPN/EXCHANGE",
         all(x in e_version for x in ["AMSTERDAM {", "EIP8037", "EIP7708", "EIP8246", "EIP2780", "SLOTNUM: BASE", "DUPN: VERYLOW", "SWAPN: VERYLOW", "EXCHANGE: VERYLOW"])),
        ("evm2", "EIP-8037 CPSB = 1530；state gas = bytes × CPSB",
         "AMSTERDAM_CPSB: u32 = 1530" in e_version and "SstoreSetState: 64 * AMSTERDAM_CPSB" in e_version and "NewAccountState: 120 * AMSTERDAM_CPSB" in e_version and "CodeDepositState: AMSTERDAM_CPSB" in e_version and "CreateState: 120 * AMSTERDAM_CPSB" in e_version),
        ("evm2", "EIP-8038 关键重定价常量",
         all(x in e_gas for x in ["EIP8038_COLD_ACCOUNT_ACCESS: u32 = 3000", "EIP8038_COLD_STORAGE_ACCESS: u32 = 2100", "EIP8038_ACCOUNT_WRITE: u32 = 9000", "EIP8038_STORAGE_WRITE: u32 = 10000", "EIP8038_STORAGE_CLEAR_REFUND", "EIP8038_CREATE_ACCESS", "EIP8038_CALL_VALUE"])),
        ("evm2", "EIP-2780：base 12000、value 6000、EIP-7702 per-auth base",
         "EIP2780_TX_BASE_COST: u32 = 12_000" in e_gas and "EIP2780_TX_VALUE_COST: u32 = 6_000" in e_gas and "EIP8038_EIP7702_PER_AUTH_BASE_REGULAR" in e_gas),
        ("evm2", "EIP-7976/7981：calldata floor token 16、access list 64/B、floor multiplier 4",
         "TOTAL_COST_FLOOR_PER_TOKEN_AMSTERDAM: u32 = 16" in e_gas and "EIP7981_ACCESS_LIST_DATA_COST_PER_BYTE: u32 = 64" in e_gas and "EIP7981_ACCESS_LIST_FLOOR_BYTE_MULTIPLIER: u32 = 4" in e_gas),
        ("evm2", "EIP-8037 初始 execution gas / reservoir 分离",
         "pub fn initial_gas_and_reservoir" in e_eth_mod and "reservoir" in e_eth_mod and "spend_state" in e_eth_mod),
        ("evm2", "dual block gas：header gasUsed = max(regular, state)，否则 receipt cumulative",
         "final_block_gas_used" in e_block_mod and "block_regular_gas_used" in e_block_mod and "block_state_gas_used" in e_block_mod and "pub const fn final_block_gas_used" in e_block_mod),
        ("evm2", "交易 gas limit 校验同时检查 regular 与 state 可用量",
         "validate_transaction_gas_limit" in e_block_mod and "regular_available" in e_block_mod and "state_available" in e_block_mod),
        ("evm2", "EIP-8282：post-execution 增加 builder deposit/exit 系统调用（0x03/0x04）",
         "BUILDER_DEPOSIT_REQUEST_TYPE: u8 = 0x03" in e_block_exec and "BUILDER_EXIT_REQUEST_TYPE: u8 = 0x04" in e_block_exec and "BUILDER_DEPOSIT_REQUEST_ADDRESS" in e_block_exec and "BUILDER_EXIT_REQUEST_ADDRESS" in e_block_exec and "spec_id.enables(SpecId::AMSTERDAM)" in e_block_exec),
        ("evm2", "EIP-7843：SLOTNUM 读取 block_env.slot_num",
         "pub fn slotnum" in e_ix_block and "block_env().slot_num" in e_ix_block and "SLOTNUM" in e_ix_block),
        ("evm2", "BAL 构建：BlockAccessIndex + AccountBal + storage reads/changes",
         "AccountBal" in e_bal_account and "BlockAccessIndex" in e_bal_mod and "storage_reads" in e_bal_account and "storage_changes" in e_bal_account and "balance_changes" in e_bal_account and "nonce_changes" in e_bal_account and "code_changes" in e_bal_account),
        ("evm2", "BAL 变更按 block access index 排序",
         "sort_unstable_by_key(|change| change.block_access_index" in e_bal_account and "BlockAccessIndex" in e_bal_list),
        ("evm2", "BAL context 有 builder 开关与 alloy BAL 输出",
         "enable_bal_builder" in e_bal_context and "take_alloy_bal" in e_bal_context and "commit_pending" in e_bal_context),
        ("evm2", "EIP-8246 在 selfdestruct 收尾保留余额",
         "EIP8246" in e_features and "reset_selfdestructed_for_finalization" in read(evm2, "crates/evm2/src/evm/state/mod.rs")),
        ("evm2", "EIP-8037 在 CALL/CREATE 路径扣 state gas 并可退回 reservoir",
         "spend_state" in e_ix_system and "refill_reservoir" in e_ix_system and "EIP8037" in e_ix_system),
        ("evm2", "EIP-2780 在 address 空且带 value 时收费 state gas",
         "EIP2780" in e_eth_mod and "recipient_is_empty" in e_eth_mod and "new_account_state_gas" in e_eth_mod),
        ("consensus", "EIP-7732 新类型：ExecutionPayloadBid / SignedExecutionPayloadBid / ExecutionPayloadEnvelope",
         all(x in s_beacon for x in ["class ExecutionPayloadBid", "class SignedExecutionPayloadBid", "class ExecutionPayloadEnvelope", "class SignedExecutionPayloadEnvelope"])),
        ("consensus", "BeaconBlockBody 移除 execution_payload/execution_requests，加入 signed_execution_payload_bid/payload_attestations/parent_execution_requests",
         "Removed `execution_payload`" in s_beacon and "signed_execution_payload_bid: SignedExecutionPayloadBid" in s_beacon and "payload_attestations: PayloadAttestations" in s_beacon and "parent_execution_requests: ExecutionRequests" in s_beacon),
        ("consensus", "PTC：PayloadAttestationData 含 payload_present / blob_data_available",
         "class PayloadAttestationData" in s_beacon and "payload_present: Boolean" in s_beacon and "blob_data_available: Boolean" in s_beacon),
        ("consensus", "process_execution_payload_bid：active builder、资金覆盖、pending payment、self-build",
         "def process_execution_payload_bid" in s_beacon and "is_active_builder" in s_beacon and "can_builder_cover_bid" in s_beacon and "builder_pending_payments" in s_beacon and "BUILDER_INDEX_SELF_BUILD" in s_beacon),
        ("consensus", "process_payload_attestation 绑定 parent beacon block / previous slot",
         "def process_payload_attestation" in s_beacon and "data.slot + 1 == state.slot" in s_beacon and "latest_block_header.parent_root" in s_beacon),
        ("consensus", "builder 注册 / 退出 / bid / payload 流程在 builder.md",
         "Becoming a builder" in s_builder and "Constructing the `SignedExecutionPayloadBid`" in s_builder and "Constructing the `SignedExecutionPayloadEnvelope`" in s_builder),
    ]

    failed = 0
    for group, desc, ok in checks:
        print(f"[{'PASS' if ok else 'FAIL'}] {group:9s} {desc}")
        if not ok:
            failed += 1
    print(f"\n{len(checks) - failed} PASS / {failed} FAIL (total {len(checks)})")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
