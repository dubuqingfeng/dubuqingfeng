#!/usr/bin/env python3
"""Source assertions for Solana getBlock (Agave v4.5.1).

Usage:
    python3 get_block_source_assert.py /path/to/agave

This is a static source check. It does not start a validator or call RPC.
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

    rpc = read(root, "rpc/src/rpc.rs")
    tss = read(root, "rpc/src/transaction_status_service.rs")
    validator = read(root, "core/src/validator.rs")
    blockstore = read(root, "ledger/src/blockstore.rs")
    tx_status = read(root, "transaction-status/src/lib.rs")
    tx_client = read(root, "transaction-status-client-types/src/lib.rs")
    config = read(root, "rpc-client-types/src/config.rs")
    errors = read(root, "rpc-client-api/src/custom_error.rs")
    components = read(root, "entry/src/block_component.rs")

    # (group, description, condition)
    checks = [
        ("gate", "getBlock 先检查 enable_rpc_transaction_history", "check_if_transaction_history_enabled" in rpc),
        ("gate", "交易历史未开启映射 TransactionHistoryNotAvailable", "TransactionHistoryNotAvailable" in rpc),
        ("defaults", "默认 encoding = Json", "unwrap_or(UiTransactionEncoding::Json)" in rpc),
        ("defaults", "默认 rewards = true", "config.rewards.unwrap_or(true)" in rpc),
        ("defaults", "commitment 使用 unwrap_or_default()", "config.commitment.unwrap_or_default()" in rpc),
        ("defaults", "拒绝低于 confirmed 的 commitment", "check_is_at_least_confirmed(commitment)?" in rpc),
        ("finalized", "以 highest_super_majority_root 分界", "highest_super_majority_root()" in rpc),
        ("finalized", "finalized 分支水位用 max_complete_and_rooted", "max_complete_and_rooted_transaction_status_slot" in rpc),
        ("finalized", "调用 blockstore.get_rooted_block(slot, true)", "blockstore.get_rooted_block(slot, true)" in rpc),
        ("finalized", "本地失败可回退 BigTable", "get_confirmed_block(slot)" in rpc and "check_bigtable_result" in rpc),
        ("finalized", "slot 0 特判 block_time/block_height", "genesis_creation_time()" in rpc and "encoded_block.block_height = Some(0)" in rpc),
        ("confirmed", "确认分支要求 commitment.is_confirmed()", ".is_confirmed()" in rpc),
        ("confirmed", "用 status_cache_ancestors 判断 confirmed 可见", "status_cache_ancestors().contains(&slot)" in rpc),
        ("confirmed", "Alpenglow 开关决定 confirmed 水位", "is_alpenglow_enabled()" in rpc),
        ("confirmed", "调用 blockstore.get_complete_block(slot, true)", "blockstore.get_complete_block(slot, true)" in rpc),
        ("confirmed", "缺失 block_time/height 从 bank 回填", "r_bank_forks.get(slot)" in rpc),
        ("errors", "水位未到映射 BlockStatusNotAvailableYet", "BlockStatusNotAvailableYet" in rpc and "JSON_RPC_SERVER_ERROR_BLOCK_STATUS_NOT_AVAILABLE_YET" in errors),
        ("errors", "root 检查失败映射 BlockNotAvailable / SlotSkipped", "RpcCustomError::BlockNotAvailable" in rpc and "RpcCustomError::SlotSkipped" in rpc),
        ("errors", "cleaned up 映射 BlockCleanedUp", "RpcCustomError::BlockCleanedUp" in rpc),
        ("errors", "base58 + maxSupportedTransactionVersion >= 1 拒绝", "base58 encoding is not supported with maxSupportedTransactionVersion >= 1" in rpc),
        ("errors", "错误码覆盖 -32001/-32004/-32011/-32014/-32015", all(x in errors for x in ["-32001", "-32004", "-32011", "-32014", "-32015"])),
        ("tss", "RootedTransactionStatusTracker 记录 frozen/rooted", "struct RootedTransactionStatusTracker" in tss and "fn record_frozen" in tss and "fn record_rooted" in tss),
        ("tss", "frozen 写入后推进 max_complete", "max_complete_transaction_status_slot.fetch_max" in tss),
        ("tss", "rooted 消息参与 rooted 水位", "TransactionStatusMessage::Rooted" in tss),
        ("validator", "两个水位初始化为 blockstore.max_root()", validator.count("AtomicU64::new(blockstore.max_root())") >= 2),
        ("blockstore", "get_rooted_block 要求 is_root", "Err(BlockstoreError::SlotNotRooted)" in blockstore),
        ("blockstore", "get_complete_block 使用 allow_dead_slots=false", "allow_dead_slots" in blockstore and "/* allow_dead_slots */ false" in blockstore),
        ("blockstore", "components 从 replay_fec_set_index 开始", "slot_meta.replay_fec_set_index" in blockstore),
        ("blockstore", "缺父块报 ParentEntriesUnavailable", "BlockstoreError::ParentEntriesUnavailable" in blockstore),
        ("blockstore", "缺交易状态报 MissingTransactionMetadata", "BlockstoreError::MissingTransactionMetadata" in blockstore),
        ("blockstore", "blockhash 取最后一个 EntryBatch 的 entry.hash", "entries.last().map(|entry| entry.hash)" in blockstore),
        ("blockstore", "build 阶段读取 rewards / blocktime / block_height", all(x in blockstore for x in ["read_rewards(slot)", "blocktime_cf.get(slot)", "block_height_cf.get(slot)"])),
        ("encode", "encode_with_options 覆盖 Full/Signatures/None/Accounts", all(x in tx_status for x in ["TransactionDetails::Full", "TransactionDetails::Signatures", "TransactionDetails::None", "TransactionDetails::Accounts"])),
        ("encode", "版本化交易缺 maxSupportedTransactionVersion 报错", "EncodeError::UnsupportedTransactionVersion" in tx_status),
        ("encode", "JsonParsed 走 parse_ui_transaction_status_meta", "parse_ui_transaction_status_meta" in tx_status),
        ("types", "RpcBlockConfig 字段齐全", all(x in config for x in ["pub struct RpcBlockConfig", "transaction_details", "rewards", "max_supported_transaction_version"])),
        ("types", "UiConfirmedBlock 含 transactions/signatures/rewards/block_time/block_height", all(x in tx_client for x in ["pub struct UiConfirmedBlock", "pub transactions", "pub signatures", "pub rewards", "pub block_time", "pub block_height"])),
        ("types", "BlockComponent 包含 EntryBatch 与 BlockMarker", "EntryBatch(Vec<Entry>)" in components and "BlockMarker(VersionedBlockMarker)" in components),
    ]

    failed = 0
    for group, desc, ok in checks:
        print(f"[{'PASS' if ok else 'FAIL'}] {group:10s} {desc}")
        if not ok:
            failed += 1
    print(f"\n{len(checks) - failed} PASS / {failed} FAIL (total {len(checks)})")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
