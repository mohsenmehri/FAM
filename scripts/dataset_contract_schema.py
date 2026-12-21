"""Ground-truth FAM v9.243 (7adff72) Dataset Contract Schema (Versioned: Phase 2.1.2, Phase 2.2, Phase 2.3, Phase 2.3.1, Phase 2.3.2, Phase 2.3.3).

Independent schema authority for scripts/verify_dataset_contract.py and
scripts/compare_backtest_runs.py.
Never blindly trust FAM_RunManifest_<RunID>.json — every mandatory dataset,
exact 219 EA input names, versioned Profiler contracts (Phase 2.1.2 V1:
17 FUNCTION + 6 OP; Phase 2.2 V2: 26 FUNCTION + 6 OP + 9 COUNTER;
Phase 2.3 V3: 37 FUNCTION + 6 OP + 25 COUNTER;
Phase 2.3.1/2.3.2/2.3.3 V3_1: 45 FUNCTION + 6 OP + 25 COUNTER),
exact run_completion_status allowlist, CSV dialects, and exact column names +
column order for all CSV datasets (14 prior + DS-10 TradingDivergenceSignals in 2.3.3)
are verified against this independent contract.
"""

SCHEMA_VERSION = "FAM_RUN_MANIFEST_V1"
EA_BASE_COMMIT = "7adff724d5d3a3fca39da28beaf4cd96a6a43180"

# Strict closed allowlist for run_completion_status
VALID_PASS_RUN_COMPLETION_STATUSES = frozenset({
    "UNKNOWN",
    "UNKNOWN_END_OF_RANGE_ZERO_TRADES",
})
KNOWN_NONPASS_RUN_COMPLETION_STATUSES = frozenset({
    "IN_PROGRESS",
    "INIT_FAILED",
    "NO_BARS_PROCESSED",
    "MANUAL_STOP_OR_REMOVED",
    "INTERRUPTED_BY_TERMINAL_EVENT",
})
ALL_VALID_RUN_COMPLETION_STATUSES = (
    VALID_PASS_RUN_COMPLETION_STATUSES | KNOWN_NONPASS_RUN_COMPLETION_STATUSES
)

# Phase 2.1.1 / 2.1.2 (PERF_AUDIT_V1): Exact 17 FUNCTION + 6 OP rows (7adff72 L17-64)
PERF_AUDIT_FUNCTION_NAMES = (
    "OnTick",
    "ProcessNewBar",
    "ReferenceProcessNewBar",
    "ReferenceProcessClosedBar",
    "ReferenceResearchProcessClosedBar",
    "ReferenceResearchFindBest",
    "ReferenceResearchLogCandidates",
    "GannResearchExportAtSignal",
    "GannComputeFanForRates",
    "GetNetBasketCostData",
    "GetObservedCloseCostPerLot",
    "ManageReferenceSetup",
    "ReferenceSyncLegs",
    "ReferenceCancelFutureLegOrders",
    "CopyIndicatorBuffers",
    "CalculateVARSI",
    "GannFanUpdateChartOverlay",
)
# Phase 2.2 (PERF_AUDIT_V2): 9 additional DivStream independent timers
# (first 8 are mutually disjoint exclusive leaves; 9th is inclusive parent in OnDeinit)
PERF_AUDIT_DIVSTREAM_FUNCTION_NAMES = (
    "DivStream_FormatCandidate",
    "DivStream_StringToUTF8",
    "DivStream_FileOpen",
    "DivStream_FileSeek",
    "DivStream_BufferAppend",
    "DivStream_FileWriteArray",
    "DivStream_FileFlush",
    "DivStream_FileClose",
    "DivStream_FinalBufferDrain",
)
# Phase 2.3 (PERF_AUDIT_V3): 11 additional MarketEdge & MEStream independent timers
PERF_AUDIT_ME_FUNCTION_NAMES = (
    "ME_RegisterCandidate",
    "ME_UpdateOnNewClosedBar",
    "ME_CaptureGannM1AsOf",
    "MEStream_FormatRow",
    "MEStream_StringToUTF8",
    "MEStream_FileOpen",
    "MEStream_BufferAppend",
    "MEStream_FileWriteArray",
    "MEStream_FileFlush",
    "MEStream_FileClose",
    "MEStream_FinalBufferDrain",
)
PERF_AUDIT_FUNCTION_NAMES_V2 = (
    PERF_AUDIT_FUNCTION_NAMES + PERF_AUDIT_DIVSTREAM_FUNCTION_NAMES
)
PERF_AUDIT_FUNCTION_NAMES_V3 = (
    PERF_AUDIT_FUNCTION_NAMES_V2 + PERF_AUDIT_ME_FUNCTION_NAMES
)
# Phase 2.3.1 (PERF_AUDIT_V3_1): 8 additional isolated subsystem timers (Tick OHLC, RX, Screenshots, PositionOpen)
PERF_AUDIT_SUBSYSTEM_V3_1_FUNCTION_NAMES = (
    "ME_TickOHLCUpdate",
    "RX_CaptureStep1Snapshot",
    "RX_TrackTargetTouchesOnTick",
    "RX_ExportAll",
    "CaptureStopScreenshotForSetup",
    "CaptureWinScreenshotForSetup",
    "RecordPositionOpenBySetup",
    "ExportPositionOpenDatasetCSV",
)
PERF_AUDIT_FUNCTION_NAMES_V3_1 = (
    PERF_AUDIT_FUNCTION_NAMES_V3 + PERF_AUDIT_SUBSYSTEM_V3_1_FUNCTION_NAMES
)
PERF_AUDIT_OP_NAMES = (
    "CopyBuffer",
    "CopyRates",
    "HistorySelect",
    "FileOpen",
    "FileWrite",
    "FileClose",
)
PERF_AUDIT_COUNTER_NAMES_V2 = (
    "DivStream_RowsGenerated",
    "DivStream_RowsBuffered",
    "DivStream_RowsSuccessfullyWritten",
    "DivStream_RowsFailed",
    "DivStream_BytesGenerated",
    "DivStream_BytesWritten",
    "DivStream_FlushCount",
    "DivStream_PeakBufferUsageBytes",
    "DivStream_MaxRowSizeBytes",
)
PERF_AUDIT_ME_COUNTER_NAMES = (
    "ME_CandidatesRegistered",
    "ME_CandidatesCompleted",
    "ME_CandidatesCensored",
    "ME_CandidatesExecuted",
    "ME_CandidatesRejected",
    "ME_ActivePeak",
    "ME_PeakMemoryBytes",
    "MEStream_RowsGenerated",
    "MEStream_RowsBuffered",
    "MEStream_RowsSuccessfullyWritten",
    "MEStream_RowsFailed",
    "MEStream_BytesGenerated",
    "MEStream_BytesWritten",
    "MEStream_FlushCount",
    "MEStream_PeakBufferUsageBytes",
    "MEStream_MaxRowSizeBytes",
)
PERF_AUDIT_COUNTER_NAMES_V3 = (
    PERF_AUDIT_COUNTER_NAMES_V2 + PERF_AUDIT_ME_COUNTER_NAMES
)
PERF_AUDIT_COUNTER_TO_MANIFEST_KEY = {
    "DivStream_RowsGenerated": "rows_generated",
    "DivStream_RowsBuffered": "rows_buffered",
    "DivStream_RowsSuccessfullyWritten": "rows_successfully_written",
    "DivStream_RowsFailed": "rows_failed",
    "DivStream_BytesGenerated": "bytes_generated",
    "DivStream_BytesWritten": "bytes_written",
    "DivStream_FlushCount": "flush_count",
    "DivStream_PeakBufferUsageBytes": "peak_buffer_usage_bytes",
    "DivStream_MaxRowSizeBytes": "max_row_size_bytes",
}
PERF_AUDIT_ME_COUNTER_TO_MANIFEST_KEY = {
    "ME_CandidatesRegistered": "candidates_registered",
    "ME_CandidatesCompleted": "candidates_completed",
    "ME_CandidatesCensored": "candidates_censored",
    "ME_CandidatesExecuted": "candidates_executed",
    "ME_CandidatesRejected": "candidates_rejected",
    "ME_ActivePeak": "active_peak",
    "ME_PeakMemoryBytes": "peak_memory_bytes",
    "MEStream_RowsGenerated": "rows_generated",
    "MEStream_RowsBuffered": "rows_buffered",
    "MEStream_RowsSuccessfullyWritten": "rows_successfully_written",
    "MEStream_RowsFailed": "rows_failed",
    "MEStream_BytesGenerated": "bytes_generated",
    "MEStream_BytesWritten": "bytes_written",
    "MEStream_FlushCount": "flush_count",
    "MEStream_PeakBufferUsageBytes": "peak_buffer_usage_bytes",
    "MEStream_MaxRowSizeBytes": "max_row_size_bytes",
}
DIV_STREAM_MANIFEST_KEYS = (
    "enabled",
    "buffer_threshold_bytes",
    "max_batch_rows",
    "rows_generated",
    "rows_buffered",
    "rows_successfully_written",
    "rows_failed",
    "bytes_generated",
    "bytes_written",
    "flush_count",
    "peak_buffer_usage_bytes",
    "max_row_size_bytes",
)
ME_STREAM_MANIFEST_KEYS = (
    "enabled",
    "schema_version",
    "buffer_threshold_bytes",
    "max_batch_rows",
    "candidates_registered",
    "candidates_completed",
    "candidates_censored",
    "candidates_executed",
    "candidates_rejected",
    "active_peak",
    "peak_memory_bytes",
    "rows_generated",
    "rows_buffered",
    "rows_successfully_written",
    "rows_failed",
    "bytes_generated",
    "bytes_written",
    "flush_count",
    "peak_buffer_usage_bytes",
    "max_row_size_bytes",
)
ME_STREAM_MANIFEST_KEYS_V3_1 = ME_STREAM_MANIFEST_KEYS + (
    "tick_ohlc_bars_captured",
    "tick_ohlc_fallback_bars",
    "tick_variable_spread_observed",
)
ME_STREAM_MANIFEST_KEYS_V3_3 = ME_STREAM_MANIFEST_KEYS_V3_1 + (
    "research_candidates_registered",
    "trading_pattern_independent_rows",
)
PERF_AUDIT_HIST_BINS = 18

PERF_AUDIT_PROFILES = {
    "V1": {
        "version": "V1",
        "functions": PERF_AUDIT_FUNCTION_NAMES,
        "ops": PERF_AUDIT_OP_NAMES,
        "counters": (),
        "allowed_record_types": frozenset({"FUNCTION", "OP"}),
        "expected_rows": len(PERF_AUDIT_FUNCTION_NAMES) + len(PERF_AUDIT_OP_NAMES),
    },
    "V2": {
        "version": "V2",
        "functions": PERF_AUDIT_FUNCTION_NAMES_V2,
        "ops": PERF_AUDIT_OP_NAMES,
        "counters": PERF_AUDIT_COUNTER_NAMES_V2,
        "allowed_record_types": frozenset({"FUNCTION", "OP", "COUNTER"}),
        "expected_rows": (
            len(PERF_AUDIT_FUNCTION_NAMES_V2)
            + len(PERF_AUDIT_OP_NAMES)
            + len(PERF_AUDIT_COUNTER_NAMES_V2)
        ),
    },
    "V3": {
        "version": "V3",
        "functions": PERF_AUDIT_FUNCTION_NAMES_V3,
        "ops": PERF_AUDIT_OP_NAMES,
        "counters": PERF_AUDIT_COUNTER_NAMES_V3,
        "allowed_record_types": frozenset({"FUNCTION", "OP", "COUNTER"}),
        "expected_rows": (
            len(PERF_AUDIT_FUNCTION_NAMES_V3)
            + len(PERF_AUDIT_OP_NAMES)
            + len(PERF_AUDIT_COUNTER_NAMES_V3)
        ),
    },
    "V3_1": {
        "version": "V3_1",
        "functions": PERF_AUDIT_FUNCTION_NAMES_V3_1,
        "ops": PERF_AUDIT_OP_NAMES,
        "counters": PERF_AUDIT_COUNTER_NAMES_V3,
        "allowed_record_types": frozenset({"FUNCTION", "OP", "COUNTER"}),
        "expected_rows": (
            len(PERF_AUDIT_FUNCTION_NAMES_V3_1)
            + len(PERF_AUDIT_OP_NAMES)
            + len(PERF_AUDIT_COUNTER_NAMES_V3)
        ),
    },
}


def is_phase_2_3_3(contract_phase: str) -> bool:
    p = (contract_phase or "").strip()
    return p == "2.3.3" or p.startswith("2.3.3.")


def is_phase_2_3_2(contract_phase: str) -> bool:
    p = (contract_phase or "").strip()
    return p == "2.3.2" or p.startswith("2.3.2.") or is_phase_2_3_3(p)


def is_phase_2_3_1(contract_phase: str) -> bool:
    p = (contract_phase or "").strip()
    return p == "2.3.1" or p.startswith("2.3.1.") or is_phase_2_3_2(p)


def is_phase_2_3(contract_phase: str) -> bool:
    p = (contract_phase or "").strip()
    return p == "2.3" or p.startswith("2.3.")


def get_catalog_dataset_ids(contract_phase: str = None) -> tuple:
    base = tuple(k for k in DATASET_CATALOG.keys() if k != "DS-10")
    if is_phase_2_3_3(contract_phase):
        return base + ("DS-10",)
    return base


def resolve_perf_audit_profile(contract_phase: str):
    """Return the versioned PERF_AUDIT profile for a given contract_phase string."""
    p = (contract_phase or "").strip()
    if is_phase_2_3_1(p):
        return PERF_AUDIT_PROFILES["V3_1"]
    if p == "2.3" or p.startswith("2.3."):
        return PERF_AUDIT_PROFILES["V3"]
    if p == "2.2" or p.startswith("2.2."):
        return PERF_AUDIT_PROFILES["V2"]
    return PERF_AUDIT_PROFILES["V1"]


# Complete 17-dataset catalog emitted by FAM v9.243 (Phase 2.1.x & Phase 2.2)
DATASET_CATALOG = {
    "DS-02":  {"name": "DivergenceCandidates",            "kind": "csv",  "delimiter": ";", "bom": False, "excel_sep": False, "cols": 55,  "runid_col": "RunId",  "runid_mode": "exact"},
    "DS-03":  {"name": "GannSignal",                      "kind": "csv",  "delimiter": ";", "bom": False, "excel_sep": False, "cols": 31,  "runid_col": "RunId",  "runid_mode": "exact"},
    "DS-04":  {"name": "MarketEdge",                      "kind": "csv",  "delimiter": ",", "bom": True,  "excel_sep": True,  "cols": 303, "runid_col": None,     "runid_mode": None},
    "DS-05a": {"name": "RX_Features",                     "kind": "csv",  "delimiter": ",", "bom": True,  "excel_sep": False, "cols": 463, "runid_col": "RunID",  "runid_mode": "rx_prefix"},
    "DS-05b": {"name": "RX_Labels",                       "kind": "csv",  "delimiter": ",", "bom": True,  "excel_sep": False, "cols": 33,  "runid_col": "RunID",  "runid_mode": "rx_prefix"},
    "DS-05c": {"name": "RX_SetupLifecycleEvents",         "kind": "csv",  "delimiter": ",", "bom": True,  "excel_sep": False, "cols": 8,   "runid_col": "RunID",  "runid_mode": "rx_prefix"},
    "DS-05d": {"name": "RX_Manifest",                     "kind": "json", "delimiter": "",  "bom": False, "excel_sep": False, "cols": 0,   "runid_col": None,     "runid_mode": "rx_prefix"},
    "DS-05e": {"name": "RX_DatasetQualityReport",         "kind": "html", "delimiter": "",  "bom": False, "excel_sep": False, "cols": 0,   "runid_col": None,     "runid_mode": None},
    "DS-06":  {"name": "PositionOpenDataset",             "kind": "csv",  "delimiter": ",", "bom": True,  "excel_sep": True,  "cols": 483, "runid_col": None,     "runid_mode": None},
    "DS-07":  {"name": "StepPlacementResearch",           "kind": "csv",  "delimiter": ",", "bom": True,  "excel_sep": True,  "cols": 76,  "runid_col": None,     "runid_mode": None},
    "DS-06b": {"name": "Step1_OutcomeComparison",         "kind": "csv",  "delimiter": ",", "bom": True,  "excel_sep": True,  "cols": 279, "runid_col": None,     "runid_mode": None},
    "DS-06c": {"name": "Step1_OutcomeComparison_Summary", "kind": "csv",  "delimiter": ",", "bom": True,  "excel_sep": True,  "cols": 7,   "runid_col": None,     "runid_mode": None},
    "DS-06d": {"name": "PositionOpenIndicatorStats",      "kind": "csv",  "delimiter": ",", "bom": True,  "excel_sep": True,  "cols": 11,  "runid_col": None,     "runid_mode": None},
    "DS-06e": {"name": "PositionOpenSummary",             "kind": "txt",  "delimiter": "",  "bom": False, "excel_sep": False, "cols": 0,   "runid_col": None,     "runid_mode": None},
    "DS-06f": {"name": "ProfileStats",                    "kind": "csv",  "delimiter": ",", "bom": True,  "excel_sep": True,  "cols": 20,  "runid_col": None,     "runid_mode": None},
    "DS-08":  {"name": "CF_Events",                       "kind": "csv",  "delimiter": ";", "bom": False, "excel_sep": False, "cols": 28,  "runid_col": None,     "runid_mode": None},
    "DS-09":  {"name": "PerformanceAudit",                "kind": "csv",  "delimiter": ",", "bom": False, "excel_sep": False, "cols": 11,  "runid_col": None,     "runid_mode": None},
    "DS-10":  {"name": "TradingDivergenceSignals",        "kind": "csv",  "delimiter": ";", "bom": False, "excel_sep": False, "cols": 54,  "runid_col": "RunId",  "runid_mode": "exact"},
}

# Exact 219 EA input declarations from 7adff72 in source order
REQUIRED_INPUT_NAMES = (
    "inp_s2d_run_mode", "inp_s2b_alignment_audit_only", "inp_s2b_stop_d2024_run_mode", "inp_s2b_fu_run_mode",
    "inp_s2b_phase_b_threshold_only", "inp_use_ema200_counter_step12_target", "inp_reference_show_bull", "inp_reference_show_bear",
    "inp_reference_use_major", "inp_reference_use_mid_major", "inp_reference_use_minor", "inp_reference_use_super_minor",
    "inp_reference_pivot_right", "inp_reference_match_bars", "inp_reference_rsi_period", "inp_reference_rsi_source",
    "inp_reference_min_gap", "inp_reference_max_gap", "inp_reference_max_span", "inp_reference_search_depth",
    "inp_reference_price_wick", "inp_reference_line_uses_close", "inp_reference_check_line", "inp_reference_price_tolerance_atr",
    "inp_reference_rsi_tolerance", "inp_reference_show_pivot_name", "inp_reference_pivot_name_offset", "inp_reference_keep_patterns",
    "inp_reference_ma1_tf", "inp_reference_ma1_period", "inp_reference_ma1_mode", "inp_reference_ma2_tf",
    "inp_reference_ma2_period", "inp_reference_ma2_mode", "inp_reference_ma3_tf", "inp_reference_ma3_period",
    "inp_reference_ma3_mode", "inp_reference_ma_order_check", "inp_reference_check_higher", "inp_reference_higher_tf",
    "inp_reference_min_signal_bars", "inp_reference_atr_period", "inp_reference_atr_multiplier", "inp_reference_base_lot",
    "inp_reference_entry_fee_percent", "inp_reference_exit_fee_percent", "inp_reference_extra_ticks", "inp_reference_pause_entries_without_target",
    "inp_reference_emergency_stop_dollars", "inp_reference_be_use_real_costs", "inp_dollar_stop_include_close_cost", "inp_close_on_sl_install_fail",
    "inp_reference_tester_replay", "inp_div_research_export", "inp_div_research_hidden", "inp_gann_research_export",
    "inp_magic_number", "inp_slippage_points", "inp_use_spread_filter", "inp_max_spread_points",
    "inp_min_pivot_gap_between", "inp_max_pivot_span_p1_p3", "inp_ob_touch_precision_pct", "inp_use_session_filter",
    "inp_trade_london", "inp_trade_newyork", "inp_trade_asia", "inp_london_start",
    "inp_london_end", "inp_newyork_start", "inp_newyork_end", "inp_asia_start",
    "inp_asia_end", "inp_rsi_oversold", "inp_rsi_middle", "inp_rsi_overbought",
    "TestProfile", "inp_enable_research_protocol", "inp_research_protocol_tag", "inp_enable_market_edge_collector",
    "inp_market_edge_version", "inp_use_rsi_pivot_gate_filter", "inp_recovery50_final_handoff_enabled", "inp_rsi_high_gate",
    "inp_rsi_low_gate", "inp_max_pivot_distance", "inp_pivot_zone_config_1", "inp_pivot_zone_config_2",
    "inp_pivot_zone_config_3", "inp_max_loss_dollars", "inp_account_stop_dollars", "inp_account_stop_ea_only",
    "inp_broker_protection_sl_atr", "inp_atr_period", "inp_atr_multiplier", "inp_cf_mode",
    "inp_cf_q75_atr_pct_34", "inp_cf_q75_adx_34", "inp_cf_q75_atr_pct_23", "inp_c2m2_collect_shift1_m0",
    "inp_rsi_period", "inp_adx_period", "inp_cci_period", "inp_show_divergence_lines",
    "inp_show_level_labels", "inp_show_planned_targets", "inp_show_target_labels", "inp_show_breakeven_levels",
    "inp_signals_to_display", "inp_line_length_bars", "inp_show_position_panel", "inp_show_last_closed_panel",
    "inp_panel_corner", "inp_bullish_color", "inp_bearish_color", "inp_breakeven_color",
    "inp_target_color", "inp_active_tp_color", "inp_level_line_width", "inp_divergence_line_width",
    "inp_screenshot_on_stop", "inp_stop_ema_mtf_screenshot", "inp_stop_screenshot_folder", "inp_stop_screenshot_width",
    "inp_stop_screenshot_height", "inp_stop_screenshot_copy_common", "inp_stop_screenshot_show_trades", "inp_win_screenshot_enable",
    "inp_win_screenshot_folder", "inp_win_screenshot_every_n", "inp_win_screenshot_max_step", "inp_gann_enable",
    "inp_gann_draw_on_chart", "inp_gann_preset", "inp_gann_anchor_mode", "inp_gann_dir_mode",
    "inp_gann_lookback_bars", "inp_gann_pivot_len", "inp_gann_atr_mult", "inp_gann_p2_time_ratio",
    "inp_gann_use_wicks", "inp_gann_show_upper", "inp_gann_show_lower", "inp_gann_show_grid",
    "inp_use_dynamic_step_sizing", "inp_use_stability_based_sizing", "inp_use_factor_based_sizing", "inp_step1_factor",
    "inp_step2_factor", "inp_step3_factor", "inp_step4_factor", "inp_step_size_weak_mult",
    "inp_step_size_strong_mult", "inp_min_stability_for_trade", "inp_trade_long_positions", "inp_trade_short_positions",
    "inp_use_dynamic_lot_size", "inp_fixed_lot_size", "inp_balance_tier_1", "inp_balance_tier_2",
    "inp_balance_tier_3", "inp_balance_tier_4", "inp_balance_tier_5", "inp_balance_tier_6",
    "inp_balance_tier_7", "inp_lot_for_tier_1", "inp_lot_for_tier_2", "inp_lot_for_tier_3",
    "inp_lot_for_tier_4", "inp_lot_for_tier_5", "inp_lot_for_tier_6", "inp_lot_for_tier_7",
    "inp_use_custom_step_lots", "inp_step1_lot", "inp_step2_lot", "inp_step3_lot",
    "inp_step4_lot", "inp_step5_lot", "inp_max_ob_age_bars", "inp_show_stats_table",
    "inp_dashboard_mode", "inp_stats_update_seconds", "inp_mtf_minutes_1", "inp_mtf_minutes_2",
    "inp_mtf_minutes_3", "inp_mtf_minutes_4", "inp_mtf_minutes_5", "inp_enable_export",
    "inp_export_file_name", "inp_export_on_signal", "inp_export_on_close", "inp_chart_hotkeys_enabled",
    "inp_export_position_open_dataset", "inp_enable_reject_tracking", "inp_enable_shadow_tracking", "inp_shadow_track_only_rejected",
    "inp_enable_lifecycle_tracking", "inp_export_reject_stats_csv", "inp_enable_excel_export", "inp_export_main_csv",
    "inp_export_csv_pro_dashboard_html", "inp_export_dashboard_html", "inp_export_flat_dashboard_html", "inp_export_mtf_html",
    "inp_use_persian_language", "inp_reset_setup_id", "inp_min_sample_display", "inp_min_sample_reliable",
    "inp_min_sample_confident", "inp_dominance_gap", "inp_dominance_min_pct", "inp_polarized_sum",
    "inp_force_close_at_target", "inp_enable_state_persistence", "inp_load_state_on_init", "inp_autosave_state_on_close",
    "inp_autosave_state_on_timer", "inp_fast_backtest_mode", "inp_tester_screenshot_enable",
)

# Exact column names and exact column order for all 14 CSV datasets (default M1..H4 layout)
CSV_COLUMN_SCHEMAS = {
    "DS-02": (
        "SchemaVersion", "RunId", "Symbol", "ChartTF", "P3PivotTime", "ConfirmationTime",
        "Side", "PatternType", "PivotScale", "LeftBars", "RightBars", "PriceWick",
        "RSISource", "RSIPeriod", "MatchBars", "PriceToleranceATR", "RSITolerance", "MinGap",
        "MaxGap", "MaxSpan", "P1Time", "P2Time", "P3Time", "P1RSITime",
        "P2RSITime", "P3RSITime", "P1Price", "P2Price", "P3Price", "P1RSI",
        "P2RSI", "P3RSI", "RSILag1", "RSILag2", "RSILag3", "Gap12",
        "Gap23", "Span", "PriceSpreadATR4", "PriceSpreadATR14", "RSISpread", "PromP1ATR14",
        "PromP2ATR14", "PromP3ATR14", "MinPromATR14", "GapSymmetry", "LineClearPass", "LegacyFiltersPass",
        "LegacyZonePass", "QualityScore", "PriceScore", "RSIScore", "ProminenceScore", "SymmetryScore",
        "ZoneScore",
    ),
    "DS-03": (
        "SchemaVersion", "RunId", "Symbol", "SignalTime", "AsOfTime", "Side",
        "Timeframe", "Valid", "Reason", "AnchorMode", "Preset", "DirectionMode",
        "LookbackBars", "PivotLen", "ATRMult", "P2TimeRatio", "UseWicks", "Anchor1Time",
        "Anchor1Price", "Anchor2Time", "Anchor2Price", "AnchorAgeBars", "SlopePricePerBar", "ATR14",
        "SignedDistance1x1ATR", "Above1x1", "PrimaryFanBullish", "Zone", "WaveBars", "SignalClose",
        "Main1x1",
    ),
    "DS-04": (
        "MarketSignalID", "MarketSignalKey", "Symbol", "Timeframe", "Direction", "PriceSource",
        "P1Time", "P2Time", "P3Time", "SignalTime", "ConfirmationTime", "DetectorEvaluationTime",
        "T0BarTime", "T0Close", "T0ATR", "T0ATRPeriod", "T0ATRTimeframe", "T0ATRShift",
        "T0ATRValid", "HorizonBars", "CompletedFutureBars", "HorizonComplete", "FutureMFE", "FutureMAE",
        "FutureMFE_ATR", "FutureMAE_ATR", "TargetVersion", "TargetATRMultiple", "TargetHit", "BarsToTarget",
        "DataGapDetected", "MaxInterBarGapSeconds", "CensorReason", "ExecutionQCAvailableAtT0", "ExecutionQCPassAtT0", "EventualProfileStatus",
        "EventualWasExecuted", "EventualExecutedSetupID", "WasExecuted", "ExecutedSetupID", "ActualOutcomeJoinStatus", "StrategyOutcomeComplete",
        "StrategyStep4Plus", "StrategyStopFlag", "StrategyFinalPnL", "BaselineCommit", "BaselineSHA256", "ResearchProtocolVersion",
        "SchemaVersion", "FeatureSnapshotVersion", "FeatureSnapshotCapturedAt", "FeatureSnapshotComplete", "FeatureMissingMask", "FeatureCaptureError",
        "T0Year", "T0Month", "T0DayOfWeek", "T0Hour", "T0Minute", "T0Session",
        "Gap12Bars", "Gap23Bars", "PivotSpanBars", "Gap12Minutes", "Gap23Minutes", "PivotSpanMinutes",
        "GapRatio23To12", "GapRatioValid", "P1Price", "P2Price", "P3Price", "PriceLeg12",
        "PriceLeg23", "PriceLegRatio23To12", "PriceSpan", "PriceSpanATR", "P3ToT0Close", "P3ToT0CloseATR",
        "PivotPriceGeometryValid", "PriceLegRatioValid", "P1RSI", "P2RSI", "P3RSI", "RSILeg12",
        "RSILeg23", "RSILegRatio23To12", "RSISpan", "RSISlope12PerBar", "RSISlope23PerBar", "PivotRSIGeometryValid",
        "RSILegRatioValid", "T0Open", "T0High", "T0Low", "T0CloseFeature", "T0Range",
        "T0Body", "T0BodyToRange", "T0CloseLocationValue", "T0UpperWickToRange", "T0LowerWickToRange", "T0CandleValid",
        "T0ATRFeature", "T0ATRPercentOfClose", "T0SpreadPoints", "T0SpreadPrice", "T0SpreadToATR", "T0TickAvailable",
        "T0VolatilitySpreadValid", "FeatureBarTime_M1", "FeatureShift_M1", "FeatureValid_M1", "RSI_M1", "ATR_M1",
        "ATRPercentOfClose_M1", "ADX_M1", "DIPlus_M1", "DIMinus_M1", "DIGap_M1", "CCI_M1",
        "EMA20_M1", "EMA50_M1", "EMA100_M1", "EMA200_M1", "CloseToEMA20ATR_M1", "CloseToEMA50ATR_M1",
        "CloseToEMA200ATR_M1", "EMAGap20To50ATR_M1", "EMAGap50To200ATR_M1", "EMAOrder_M1", "TrendRegime_M1", "MACDMain_M1",
        "MACDSignal_M1", "MACDHistogram_M1", "StochasticK_M1", "StochasticD_M1", "WPR_M1", "BBWidthATR_M1",
        "BBPosition_M1", "BBSqueeze_M1", "FeatureBarTime_M5", "FeatureShift_M5", "FeatureValid_M5", "RSI_M5",
        "ATR_M5", "ATRPercentOfClose_M5", "ADX_M5", "DIPlus_M5", "DIMinus_M5", "DIGap_M5",
        "CCI_M5", "EMA20_M5", "EMA50_M5", "EMA100_M5", "EMA200_M5", "CloseToEMA20ATR_M5",
        "CloseToEMA50ATR_M5", "CloseToEMA200ATR_M5", "EMAGap20To50ATR_M5", "EMAGap50To200ATR_M5", "EMAOrder_M5", "TrendRegime_M5",
        "MACDMain_M5", "MACDSignal_M5", "MACDHistogram_M5", "StochasticK_M5", "StochasticD_M5", "WPR_M5",
        "BBWidthATR_M5", "BBPosition_M5", "BBSqueeze_M5", "FeatureBarTime_M15", "FeatureShift_M15", "FeatureValid_M15",
        "RSI_M15", "ATR_M15", "ATRPercentOfClose_M15", "ADX_M15", "DIPlus_M15", "DIMinus_M15",
        "DIGap_M15", "CCI_M15", "EMA20_M15", "EMA50_M15", "EMA100_M15", "EMA200_M15",
        "CloseToEMA20ATR_M15", "CloseToEMA50ATR_M15", "CloseToEMA200ATR_M15", "EMAGap20To50ATR_M15", "EMAGap50To200ATR_M15", "EMAOrder_M15",
        "TrendRegime_M15", "MACDMain_M15", "MACDSignal_M15", "MACDHistogram_M15", "StochasticK_M15", "StochasticD_M15",
        "WPR_M15", "BBWidthATR_M15", "BBPosition_M15", "BBSqueeze_M15", "FeatureBarTime_M30", "FeatureShift_M30",
        "FeatureValid_M30", "RSI_M30", "ATR_M30", "ATRPercentOfClose_M30", "ADX_M30", "DIPlus_M30",
        "DIMinus_M30", "DIGap_M30", "CCI_M30", "EMA20_M30", "EMA50_M30", "EMA100_M30",
        "EMA200_M30", "CloseToEMA20ATR_M30", "CloseToEMA50ATR_M30", "CloseToEMA200ATR_M30", "EMAGap20To50ATR_M30", "EMAGap50To200ATR_M30",
        "EMAOrder_M30", "TrendRegime_M30", "MACDMain_M30", "MACDSignal_M30", "MACDHistogram_M30", "StochasticK_M30",
        "StochasticD_M30", "WPR_M30", "BBWidthATR_M30", "BBPosition_M30", "BBSqueeze_M30", "FeatureBarTime_H1",
        "FeatureShift_H1", "FeatureValid_H1", "RSI_H1", "ATR_H1", "ATRPercentOfClose_H1", "ADX_H1",
        "DIPlus_H1", "DIMinus_H1", "DIGap_H1", "CCI_H1", "EMA20_H1", "EMA50_H1",
        "EMA100_H1", "EMA200_H1", "CloseToEMA20ATR_H1", "CloseToEMA50ATR_H1", "CloseToEMA200ATR_H1", "EMAGap20To50ATR_H1",
        "EMAGap50To200ATR_H1", "EMAOrder_H1", "TrendRegime_H1", "MACDMain_H1", "MACDSignal_H1", "MACDHistogram_H1",
        "StochasticK_H1", "StochasticD_H1", "WPR_H1", "BBWidthATR_H1", "BBPosition_H1", "BBSqueeze_H1",
        "FeatureBarTime_H4", "FeatureShift_H4", "FeatureValid_H4", "RSI_H4", "ATR_H4", "ATRPercentOfClose_H4",
        "ADX_H4", "DIPlus_H4", "DIMinus_H4", "DIGap_H4", "CCI_H4", "EMA20_H4",
        "EMA50_H4", "EMA100_H4", "EMA200_H4", "CloseToEMA20ATR_H4", "CloseToEMA50ATR_H4", "CloseToEMA200ATR_H4",
        "EMAGap20To50ATR_H4", "EMAGap50To200ATR_H4", "EMAOrder_H4", "TrendRegime_H4", "MACDMain_H4", "MACDSignal_H4",
        "MACDHistogram_H4", "StochasticK_H4", "StochasticD_H4", "WPR_H4", "BBWidthATR_H4", "BBPosition_H4",
        "BBSqueeze_H4", "MTFValidCount", "MTFEMA200Align", "MTFDIAlign", "MTFSqueezeCount", "MTFBullTrendCount",
        "MTFBearTrendCount", "MTFConflictCount", "MTFAggregateValid",
    ),
    "DS-05a": (
        "RunID", "SetupID", "PositionID", "SignalTime", "Step1FillTime", "FeatureAsOfTime",
        "Direction", "SignalSource", "FillPrice", "PlannedEntry", "SpreadPoints", "Balance",
        "Equity", "ATRDistance", "Step2Level", "Step3Level", "Step4Level", "Step5Level",
        "BE2", "BE3", "BE4", "BE5Nominal", "TP1", "TP2",
        "TP3", "EMA200AtEntry", "UseEMA200Target", "CounterEMA200", "P1Time", "P2Time",
        "P3Time", "P1Price", "P2Price", "P3Price", "P1RSI", "P2RSI",
        "P3RSI", "DivGap12", "DivGap23", "DivSpan", "DivGapRatio", "PriceDivStrength",
        "RSIDivStrength", "DivPriceSlope", "DivRSISlope", "DivergenceAngle", "ConfirmationAfterP3", "RSIReclaimAfterP3",
        "MTFValid", "MTFEMA200Align", "MTFDIAlign", "M1_BarTime", "M1_Shift", "M1_Forming",
        "M1_Valid", "M1_RSI", "M1_ADX", "M1_CCI", "M1_ATR", "M1_DIPlus",
        "M1_DIMinus", "M1_DIGap", "M1_EMA20", "M1_EMA50", "M1_EMA100", "M1_EMA200",
        "M1_EMA200DistATR", "M1_RSISlope5", "M1_CCISlope5", "M1_ADXSlope5", "M1_ATRRegime", "M1_EMA20Slope5ATR",
        "M1_EMA50Slope5ATR", "M1_EMA200Slope5ATR", "M1_EMAGap2050ATR", "M1_EMAGap50200ATR", "M1_EMACompressionATR", "M1_DIStatus",
        "M1_EMAOrder", "M1_TrendRegime", "M1_PriceAboveEMA200", "M1_FormingBarTime", "M1_RSIForming", "M1_ADXForming",
        "M1_CCIForming", "M1_ATRForming", "M1_DIPlusForming", "M1_DIMinusForming", "M1_EMA20Forming", "M1_EMA50Forming",
        "M1_EMA100Forming", "M1_EMA200Forming", "M1_DI_Signed", "M1_DI_Aligned", "M1_ROC5_ATR", "M1_ROC10_ATR",
        "M1_MACD_Main", "M1_MACD_Signal", "M1_MACD_Hist", "M1_BB_Upper", "M1_BB_Lower", "M1_BB_Middle",
        "M1_BB_Width_ATR", "M1_BB_Position", "M1_Stoch_K", "M1_Stoch_D", "M1_WPR", "M5_BarTime",
        "M5_Shift", "M5_Forming", "M5_Valid", "M5_RSI", "M5_ADX", "M5_CCI",
        "M5_ATR", "M5_DIPlus", "M5_DIMinus", "M5_DIGap", "M5_EMA20", "M5_EMA50",
        "M5_EMA100", "M5_EMA200", "M5_EMA200DistATR", "M5_RSISlope5", "M5_CCISlope5", "M5_ADXSlope5",
        "M5_ATRRegime", "M5_EMA20Slope5ATR", "M5_EMA50Slope5ATR", "M5_EMA200Slope5ATR", "M5_EMAGap2050ATR", "M5_EMAGap50200ATR",
        "M5_EMACompressionATR", "M5_DIStatus", "M5_EMAOrder", "M5_TrendRegime", "M5_PriceAboveEMA200", "M5_FormingBarTime",
        "M5_RSIForming", "M5_ADXForming", "M5_CCIForming", "M5_ATRForming", "M5_DIPlusForming", "M5_DIMinusForming",
        "M5_EMA20Forming", "M5_EMA50Forming", "M5_EMA100Forming", "M5_EMA200Forming", "M5_DI_Signed", "M5_DI_Aligned",
        "M5_ROC5_ATR", "M5_ROC10_ATR", "M5_MACD_Main", "M5_MACD_Signal", "M5_MACD_Hist", "M5_BB_Upper",
        "M5_BB_Lower", "M5_BB_Middle", "M5_BB_Width_ATR", "M5_BB_Position", "M5_Stoch_K", "M5_Stoch_D",
        "M5_WPR", "M15_BarTime", "M15_Shift", "M15_Forming", "M15_Valid", "M15_RSI",
        "M15_ADX", "M15_CCI", "M15_ATR", "M15_DIPlus", "M15_DIMinus", "M15_DIGap",
        "M15_EMA20", "M15_EMA50", "M15_EMA100", "M15_EMA200", "M15_EMA200DistATR", "M15_RSISlope5",
        "M15_CCISlope5", "M15_ADXSlope5", "M15_ATRRegime", "M15_EMA20Slope5ATR", "M15_EMA50Slope5ATR", "M15_EMA200Slope5ATR",
        "M15_EMAGap2050ATR", "M15_EMAGap50200ATR", "M15_EMACompressionATR", "M15_DIStatus", "M15_EMAOrder", "M15_TrendRegime",
        "M15_PriceAboveEMA200", "M15_FormingBarTime", "M15_RSIForming", "M15_ADXForming", "M15_CCIForming", "M15_ATRForming",
        "M15_DIPlusForming", "M15_DIMinusForming", "M15_EMA20Forming", "M15_EMA50Forming", "M15_EMA100Forming", "M15_EMA200Forming",
        "M15_DI_Signed", "M15_DI_Aligned", "M15_ROC5_ATR", "M15_ROC10_ATR", "M15_MACD_Main", "M15_MACD_Signal",
        "M15_MACD_Hist", "M15_BB_Upper", "M15_BB_Lower", "M15_BB_Middle", "M15_BB_Width_ATR", "M15_BB_Position",
        "M15_Stoch_K", "M15_Stoch_D", "M15_WPR", "M30_BarTime", "M30_Shift", "M30_Forming",
        "M30_Valid", "M30_RSI", "M30_ADX", "M30_CCI", "M30_ATR", "M30_DIPlus",
        "M30_DIMinus", "M30_DIGap", "M30_EMA20", "M30_EMA50", "M30_EMA100", "M30_EMA200",
        "M30_EMA200DistATR", "M30_RSISlope5", "M30_CCISlope5", "M30_ADXSlope5", "M30_ATRRegime", "M30_EMA20Slope5ATR",
        "M30_EMA50Slope5ATR", "M30_EMA200Slope5ATR", "M30_EMAGap2050ATR", "M30_EMAGap50200ATR", "M30_EMACompressionATR", "M30_DIStatus",
        "M30_EMAOrder", "M30_TrendRegime", "M30_PriceAboveEMA200", "M30_FormingBarTime", "M30_RSIForming", "M30_ADXForming",
        "M30_CCIForming", "M30_ATRForming", "M30_DIPlusForming", "M30_DIMinusForming", "M30_EMA20Forming", "M30_EMA50Forming",
        "M30_EMA100Forming", "M30_EMA200Forming", "M30_DI_Signed", "M30_DI_Aligned", "M30_ROC5_ATR", "M30_ROC10_ATR",
        "M30_MACD_Main", "M30_MACD_Signal", "M30_MACD_Hist", "M30_BB_Upper", "M30_BB_Lower", "M30_BB_Middle",
        "M30_BB_Width_ATR", "M30_BB_Position", "M30_Stoch_K", "M30_Stoch_D", "M30_WPR", "H1_BarTime",
        "H1_Shift", "H1_Forming", "H1_Valid", "H1_RSI", "H1_ADX", "H1_CCI",
        "H1_ATR", "H1_DIPlus", "H1_DIMinus", "H1_DIGap", "H1_EMA20", "H1_EMA50",
        "H1_EMA100", "H1_EMA200", "H1_EMA200DistATR", "H1_RSISlope5", "H1_CCISlope5", "H1_ADXSlope5",
        "H1_ATRRegime", "H1_EMA20Slope5ATR", "H1_EMA50Slope5ATR", "H1_EMA200Slope5ATR", "H1_EMAGap2050ATR", "H1_EMAGap50200ATR",
        "H1_EMACompressionATR", "H1_DIStatus", "H1_EMAOrder", "H1_TrendRegime", "H1_PriceAboveEMA200", "H1_FormingBarTime",
        "H1_RSIForming", "H1_ADXForming", "H1_CCIForming", "H1_ATRForming", "H1_DIPlusForming", "H1_DIMinusForming",
        "H1_EMA20Forming", "H1_EMA50Forming", "H1_EMA100Forming", "H1_EMA200Forming", "H1_DI_Signed", "H1_DI_Aligned",
        "H1_ROC5_ATR", "H1_ROC10_ATR", "H1_MACD_Main", "H1_MACD_Signal", "H1_MACD_Hist", "H1_BB_Upper",
        "H1_BB_Lower", "H1_BB_Middle", "H1_BB_Width_ATR", "H1_BB_Position", "H1_Stoch_K", "H1_Stoch_D",
        "H1_WPR", "H4_BarTime", "H4_Shift", "H4_Forming", "H4_Valid", "H4_RSI",
        "H4_ADX", "H4_CCI", "H4_ATR", "H4_DIPlus", "H4_DIMinus", "H4_DIGap",
        "H4_EMA20", "H4_EMA50", "H4_EMA100", "H4_EMA200", "H4_EMA200DistATR", "H4_RSISlope5",
        "H4_CCISlope5", "H4_ADXSlope5", "H4_ATRRegime", "H4_EMA20Slope5ATR", "H4_EMA50Slope5ATR", "H4_EMA200Slope5ATR",
        "H4_EMAGap2050ATR", "H4_EMAGap50200ATR", "H4_EMACompressionATR", "H4_DIStatus", "H4_EMAOrder", "H4_TrendRegime",
        "H4_PriceAboveEMA200", "H4_FormingBarTime", "H4_RSIForming", "H4_ADXForming", "H4_CCIForming", "H4_ATRForming",
        "H4_DIPlusForming", "H4_DIMinusForming", "H4_EMA20Forming", "H4_EMA50Forming", "H4_EMA100Forming", "H4_EMA200Forming",
        "H4_DI_Signed", "H4_DI_Aligned", "H4_ROC5_ATR", "H4_ROC10_ATR", "H4_MACD_Main", "H4_MACD_Signal",
        "H4_MACD_Hist", "H4_BB_Upper", "H4_BB_Lower", "H4_BB_Middle", "H4_BB_Width_ATR", "H4_BB_Position",
        "H4_Stoch_K", "H4_Stoch_D", "H4_WPR", "EntryHour", "EntryDayOfWeek", "EntryMonth",
        "EntryWeekOfMonth", "Session", "SessionID", "IsLondon", "IsNewYork", "IsAsia",
        "IsOverlap", "MinFromSessionOpen", "BarsSinceSignal", "MinutesSinceSignal", "CandleOpen", "CandleHigh",
        "CandleLow", "CandleClose", "CandleRange", "CandleBody", "CandleUpperWick", "CandleLowerWick",
        "SignalCLV", "SignalBodyRatio", "CandleATRNorm", "SpreadEntry", "SpreadATRNorm", "TickVolume",
        "IsBullCandle", "IsBearCandle", "IsPinBar", "IsLongBody", "IsInsideBar", "QCValid",
        "QCAllTFValid", "QCSpreadNormal", "QCAllIndicatorsOK", "QCNoFutureLeak", "QCHasEMAData", "QCHasRSIData",
        "QCHasADXData", "QCHasCCIData", "QCHasMACDData", "QCHasBBData", "QCHasStochData", "QCHasWilliamsData",
        "OBDistPct", "OBInTol", "BreakOfStructureFlag", "ChangeOfCharacterFlag", "BarsSinceBOS", "BarsSinceCHoCH",
        "LastStructureEventType", "StructureEventDirectionMatch", "BOSBreakDistanceATR", "CHoCHBreakDistanceATR", "BarsBetweenSwingAndBOS", "RangePositionSinceBOS",
        "RSIGateEnabled", "RSIHighGate", "RSILowGate", "RSIGatePassed", "TrendAgainstCount", "TrendWithCount",
        "DI_AgainstCount", "DI_WithCount", "SpreadToLadderD", "RoomAgainstATR_H1", "RoomWithATR_H1", "RoomAgainstATR_H4",
        "RoomWithATR_H4", "H1_EntryCandleDir", "H1_EntryCandleBodyATR", "H1_EntryCandleCLV", "H4_EntryCandleDir", "H4_EntryCandleBodyATR",
        "H4_EntryCandleCLV",
    ),
    "DS-05b": (
        "RunID", "SetupID", "PositionID", "Step1FillTime", "MaxStep", "ReachedStep2",
        "ReachedStep3", "ReachedStep4", "ReachedStep5", "HitTP1", "HitTP2", "HitTP3",
        "HitEMA200", "Step2Time", "Step3Time", "Step4Time", "Step5Time", "TP1Time",
        "TP2Time", "TP3Time", "EMA200Time", "CloseTime", "FinalEvent", "EventPath",
        "FinalProfit", "MFEMoney", "MAEMoney", "MaxDDMoney", "MaxDDPct", "IsFinalized",
        "IsCensored", "CensorReason", "IsExternalClose",
    ),
    "DS-05c": (
        "RunID", "SetupID", "Sequence", "EventName", "EventTime", "EventPrice",
        "Step", "Source",
    ),
    "DS-06": (
        "RecordID", "SetupID", "ResearchSignalID", "ResearchP3Time", "ResearchJoinStatus", "ActualOutcomeSource",
        "ActualOutcomeJoinKey", "PositionID", "StepNo", "OpenTime", "Signal", "SignalSource",
        "IndicatorShiftUsed", "FillPrice", "PlannedEntryLevel", "DollarStopUSD", "TP1", "TP2",
        "TP3", "TP4", "TP5", "EMA200_At_Open", "UseEMA200Target", "OpenHour",
        "OpenDayOfWeek", "OpenMonth", "SessionName", "SessionID", "SetupFinalEvent", "StrategyOutcomeComplete",
        "SetupFinalStop", "SetupFinalTarget", "SetupReachedStep5", "SetupProfitPositive", "SetupMaxStep", "SetupFinalProfit",
        "SetupMaxDDMoney", "SetupMaxDDPct", "SetupDurationMin", "SetupHitTP1", "SetupHitTP2", "SetupHitEMA200",
        "PositionRealizedProfit", "DIV_P1_Price", "DIV_P2_Price", "DIV_P3_Price", "DIV_P1_RSI", "DIV_P2_RSI",
        "DIV_P3_RSI", "DIV_P1_Shift", "DIV_P2_Shift", "DIV_P3_Shift", "DIV_Gap12", "DIV_Gap23",
        "DIV_Span", "DIV_GapRatio", "DIV_RSISpread", "DIV_PriceSpreadATR", "DIV_ProminenceATR_P3", "DIV_DistToEntry",
        "MTF_EMA200_Align", "MTF_DI_Align", "MTF_Squeeze_Count", "MTF_Valid_Count", "BaseATRDistance", "RemainingSteps",
        "LadderProgressRatio", "AdverseFillVsPlannedPoints", "AdverseFillVsPlannedATR", "StepGapFromPrevPoints", "StepGapFromPrevATR", "StepGapFromStep1Points",
        "StepGapFromStep1ATR", "ActualBasketBE", "NominalPrevBE", "RecoveryToActualBEPoints", "RecoveryToActualBEATR", "RecoveryToPrevBEPoints",
        "RecoveryToPrevBEATR", "CurrentTargetPrice", "RecoveryToCurrentTargetPoints", "RecoveryToCurrentTargetATR", "NextStepPrice", "AdverseToNextStepPoints",
        "AdverseToNextStepATR", "FillVsPlannedLadderRatio", "SignalAgeMinutes", "MinutesSincePrevStep", "BarsSinceSignalLive", "FillBarOpen",
        "FillBarHigh", "FillBarLow", "FillBarClose", "FillBarRange", "FillBarBody", "FillBarUpperWick",
        "FillBarLowerWick", "FillBarCLV", "FillBarBodyRatio", "FillBarATRNorm", "FillBarTickVolume", "FillBarTickVolumeRatio20",
        "FillBarTickVolumeZ20", "FillBarBull", "FillBarBear", "FillBarPin", "FillBarLongBody", "FillBarInside",
        "FillBarOutside", "BarsSinceSwingHigh", "BarsSinceSwingLow", "DistToSwingHighATR", "DistToSwingLowATR", "SweptPriorHigh",
        "SweptPriorLow", "SweepDepthATR", "CloseBackInsidePriorRange", "SweepRejectionWickRatio", "DistToPriorDayHighATR", "DistToPriorDayLowATR",
        "BreakOfStructureFlag", "ChangeOfCharacterFlag", "BarsSinceBOS", "BarsSinceCHOCH", "RangePositionLastN", "BOSBreakDistanceATR",
        "CHOCHBreakDistanceATR", "BarsBetweenSwingAndBOS", "LastStructureEventType", "StructureEventDirectionMatch", "OBDistPct", "OBInTol",
        "OBAgeBars", "OBWidthATR", "RSIGateEnabled", "RSIHighGate", "RSILowGate", "RSIGatePassed",
        "M1_RSI", "M1_ADX", "M1_CCI", "M1_DI_PLUS", "M1_DI_MINUS", "M1_DI_GAP",
        "M1_ATR", "M1_ATR_PCT_PRICE", "M1_EMA20", "M1_EMA50", "M1_EMA100", "M1_EMA200",
        "M1_EMA200_DIST_POINTS", "M1_EMA200_DIST_ATR", "M1_DI_STATUS", "M1_EMA_ORDER", "M1_POSITION_STATUS", "M1_TREND_REGIME",
        "M1_PRICE_ABOVE_EMA200", "M1_MACD_MAIN", "M1_MACD_SIGNAL", "M1_MACD_HIST", "M1_STOCH_K", "M1_STOCH_D",
        "M1_WPR", "M1_BB_UPPER", "M1_BB_LOWER", "M1_BB_MIDDLE", "M1_BB_WIDTH", "M1_BB_WIDTH_ATR",
        "M1_BB_POSITION", "M1_BB_DIST_MIDDLE_ATR", "M1_BB_SQUEEZE", "M1_RSI_SLOPE5", "M1_RSI_DIST50", "M1_CCI_SLOPE5",
        "M1_ADX_SLOPE5", "M1_ATR_SLOPE5", "M1_ATR_REGIME", "M1_EMA20_SLOPE5_ATR", "M1_EMA50_SLOPE5_ATR", "M1_EMA200_SLOPE5_ATR",
        "M1_EMA_GAP_20_50_ATR", "M1_EMA_GAP_50_200_ATR", "M1_EMA_COMPRESSION_ATR", "M1_EMA20_DIST_ATR", "M1_EMA50_DIST_ATR", "M1_HAS_MACD",
        "M1_HAS_STOCH", "M1_HAS_BB", "M1_HAS_WPR", "M1_DI_SIGNED", "M1_DI_ALIGNED", "M1_ROC5_ATR",
        "M1_ROC10_ATR", "M5_RSI", "M5_ADX", "M5_CCI", "M5_DI_PLUS", "M5_DI_MINUS",
        "M5_DI_GAP", "M5_ATR", "M5_ATR_PCT_PRICE", "M5_EMA20", "M5_EMA50", "M5_EMA100",
        "M5_EMA200", "M5_EMA200_DIST_POINTS", "M5_EMA200_DIST_ATR", "M5_DI_STATUS", "M5_EMA_ORDER", "M5_POSITION_STATUS",
        "M5_TREND_REGIME", "M5_PRICE_ABOVE_EMA200", "M5_MACD_MAIN", "M5_MACD_SIGNAL", "M5_MACD_HIST", "M5_STOCH_K",
        "M5_STOCH_D", "M5_WPR", "M5_BB_UPPER", "M5_BB_LOWER", "M5_BB_MIDDLE", "M5_BB_WIDTH",
        "M5_BB_WIDTH_ATR", "M5_BB_POSITION", "M5_BB_DIST_MIDDLE_ATR", "M5_BB_SQUEEZE", "M5_RSI_SLOPE5", "M5_RSI_DIST50",
        "M5_CCI_SLOPE5", "M5_ADX_SLOPE5", "M5_ATR_SLOPE5", "M5_ATR_REGIME", "M5_EMA20_SLOPE5_ATR", "M5_EMA50_SLOPE5_ATR",
        "M5_EMA200_SLOPE5_ATR", "M5_EMA_GAP_20_50_ATR", "M5_EMA_GAP_50_200_ATR", "M5_EMA_COMPRESSION_ATR", "M5_EMA20_DIST_ATR", "M5_EMA50_DIST_ATR",
        "M5_HAS_MACD", "M5_HAS_STOCH", "M5_HAS_BB", "M5_HAS_WPR", "M5_DI_SIGNED", "M5_DI_ALIGNED",
        "M5_ROC5_ATR", "M5_ROC10_ATR", "M15_RSI", "M15_ADX", "M15_CCI", "M15_DI_PLUS",
        "M15_DI_MINUS", "M15_DI_GAP", "M15_ATR", "M15_ATR_PCT_PRICE", "M15_EMA20", "M15_EMA50",
        "M15_EMA100", "M15_EMA200", "M15_EMA200_DIST_POINTS", "M15_EMA200_DIST_ATR", "M15_DI_STATUS", "M15_EMA_ORDER",
        "M15_POSITION_STATUS", "M15_TREND_REGIME", "M15_PRICE_ABOVE_EMA200", "M15_MACD_MAIN", "M15_MACD_SIGNAL", "M15_MACD_HIST",
        "M15_STOCH_K", "M15_STOCH_D", "M15_WPR", "M15_BB_UPPER", "M15_BB_LOWER", "M15_BB_MIDDLE",
        "M15_BB_WIDTH", "M15_BB_WIDTH_ATR", "M15_BB_POSITION", "M15_BB_DIST_MIDDLE_ATR", "M15_BB_SQUEEZE", "M15_RSI_SLOPE5",
        "M15_RSI_DIST50", "M15_CCI_SLOPE5", "M15_ADX_SLOPE5", "M15_ATR_SLOPE5", "M15_ATR_REGIME", "M15_EMA20_SLOPE5_ATR",
        "M15_EMA50_SLOPE5_ATR", "M15_EMA200_SLOPE5_ATR", "M15_EMA_GAP_20_50_ATR", "M15_EMA_GAP_50_200_ATR", "M15_EMA_COMPRESSION_ATR", "M15_EMA20_DIST_ATR",
        "M15_EMA50_DIST_ATR", "M15_HAS_MACD", "M15_HAS_STOCH", "M15_HAS_BB", "M15_HAS_WPR", "M15_DI_SIGNED",
        "M15_DI_ALIGNED", "M15_ROC5_ATR", "M15_ROC10_ATR", "M30_RSI", "M30_ADX", "M30_CCI",
        "M30_DI_PLUS", "M30_DI_MINUS", "M30_DI_GAP", "M30_ATR", "M30_ATR_PCT_PRICE", "M30_EMA20",
        "M30_EMA50", "M30_EMA100", "M30_EMA200", "M30_EMA200_DIST_POINTS", "M30_EMA200_DIST_ATR", "M30_DI_STATUS",
        "M30_EMA_ORDER", "M30_POSITION_STATUS", "M30_TREND_REGIME", "M30_PRICE_ABOVE_EMA200", "M30_MACD_MAIN", "M30_MACD_SIGNAL",
        "M30_MACD_HIST", "M30_STOCH_K", "M30_STOCH_D", "M30_WPR", "M30_BB_UPPER", "M30_BB_LOWER",
        "M30_BB_MIDDLE", "M30_BB_WIDTH", "M30_BB_WIDTH_ATR", "M30_BB_POSITION", "M30_BB_DIST_MIDDLE_ATR", "M30_BB_SQUEEZE",
        "M30_RSI_SLOPE5", "M30_RSI_DIST50", "M30_CCI_SLOPE5", "M30_ADX_SLOPE5", "M30_ATR_SLOPE5", "M30_ATR_REGIME",
        "M30_EMA20_SLOPE5_ATR", "M30_EMA50_SLOPE5_ATR", "M30_EMA200_SLOPE5_ATR", "M30_EMA_GAP_20_50_ATR", "M30_EMA_GAP_50_200_ATR", "M30_EMA_COMPRESSION_ATR",
        "M30_EMA20_DIST_ATR", "M30_EMA50_DIST_ATR", "M30_HAS_MACD", "M30_HAS_STOCH", "M30_HAS_BB", "M30_HAS_WPR",
        "M30_DI_SIGNED", "M30_DI_ALIGNED", "M30_ROC5_ATR", "M30_ROC10_ATR", "H1_RSI", "H1_ADX",
        "H1_CCI", "H1_DI_PLUS", "H1_DI_MINUS", "H1_DI_GAP", "H1_ATR", "H1_ATR_PCT_PRICE",
        "H1_EMA20", "H1_EMA50", "H1_EMA100", "H1_EMA200", "H1_EMA200_DIST_POINTS", "H1_EMA200_DIST_ATR",
        "H1_DI_STATUS", "H1_EMA_ORDER", "H1_POSITION_STATUS", "H1_TREND_REGIME", "H1_PRICE_ABOVE_EMA200", "H1_MACD_MAIN",
        "H1_MACD_SIGNAL", "H1_MACD_HIST", "H1_STOCH_K", "H1_STOCH_D", "H1_WPR", "H1_BB_UPPER",
        "H1_BB_LOWER", "H1_BB_MIDDLE", "H1_BB_WIDTH", "H1_BB_WIDTH_ATR", "H1_BB_POSITION", "H1_BB_DIST_MIDDLE_ATR",
        "H1_BB_SQUEEZE", "H1_RSI_SLOPE5", "H1_RSI_DIST50", "H1_CCI_SLOPE5", "H1_ADX_SLOPE5", "H1_ATR_SLOPE5",
        "H1_ATR_REGIME", "H1_EMA20_SLOPE5_ATR", "H1_EMA50_SLOPE5_ATR", "H1_EMA200_SLOPE5_ATR", "H1_EMA_GAP_20_50_ATR", "H1_EMA_GAP_50_200_ATR",
        "H1_EMA_COMPRESSION_ATR", "H1_EMA20_DIST_ATR", "H1_EMA50_DIST_ATR", "H1_HAS_MACD", "H1_HAS_STOCH", "H1_HAS_BB",
        "H1_HAS_WPR", "H1_DI_SIGNED", "H1_DI_ALIGNED", "H1_ROC5_ATR", "H1_ROC10_ATR", "H4_RSI",
        "H4_ADX", "H4_CCI", "H4_DI_PLUS", "H4_DI_MINUS", "H4_DI_GAP", "H4_ATR",
        "H4_ATR_PCT_PRICE", "H4_EMA20", "H4_EMA50", "H4_EMA100", "H4_EMA200", "H4_EMA200_DIST_POINTS",
        "H4_EMA200_DIST_ATR", "H4_DI_STATUS", "H4_EMA_ORDER", "H4_POSITION_STATUS", "H4_TREND_REGIME", "H4_PRICE_ABOVE_EMA200",
        "H4_MACD_MAIN", "H4_MACD_SIGNAL", "H4_MACD_HIST", "H4_STOCH_K", "H4_STOCH_D", "H4_WPR",
        "H4_BB_UPPER", "H4_BB_LOWER", "H4_BB_MIDDLE", "H4_BB_WIDTH", "H4_BB_WIDTH_ATR", "H4_BB_POSITION",
        "H4_BB_DIST_MIDDLE_ATR", "H4_BB_SQUEEZE", "H4_RSI_SLOPE5", "H4_RSI_DIST50", "H4_CCI_SLOPE5", "H4_ADX_SLOPE5",
        "H4_ATR_SLOPE5", "H4_ATR_REGIME", "H4_EMA20_SLOPE5_ATR", "H4_EMA50_SLOPE5_ATR", "H4_EMA200_SLOPE5_ATR", "H4_EMA_GAP_20_50_ATR",
        "H4_EMA_GAP_50_200_ATR", "H4_EMA_COMPRESSION_ATR", "H4_EMA20_DIST_ATR", "H4_EMA50_DIST_ATR", "H4_HAS_MACD", "H4_HAS_STOCH",
        "H4_HAS_BB", "H4_HAS_WPR", "H4_DI_SIGNED", "H4_DI_ALIGNED", "H4_ROC5_ATR", "H4_ROC10_ATR",
        "TrendAgainstCount", "TrendWithCount", "DI_AgainstCount", "DI_WithCount", "SpreadToLadderD", "RoomAgainstATR_H1",
        "RoomWithATR_H1", "RoomAgainstATR_H4", "RoomWithATR_H4", "H1_EntryCandleDir", "H1_EntryCandleBodyATR", "H1_EntryCandleCLV",
        "H4_EntryCandleDir", "H4_EntryCandleBodyATR", "H4_EntryCandleCLV",
    ),
    "DS-07": (
        "RecordID", "SetupID", "StepNo", "OpenTime", "Signal", "SignalSource",
        "FillPrice", "PlannedEntryLevel", "BaseATRDistance", "AdverseFillVsPlannedPoints", "AdverseFillVsPlannedATR", "StepGapFromPrevPoints",
        "StepGapFromPrevATR", "StepGapFromStep1Points", "StepGapFromStep1ATR", "ActualBasketBE", "RecoveryToActualBEPoints", "RecoveryToActualBEATR",
        "NominalPrevBE", "RecoveryToPrevBEPoints", "RecoveryToPrevBEATR", "CurrentTargetPrice", "RecoveryToCurrentTargetPoints", "RecoveryToCurrentTargetATR",
        "NextStepPrice", "AdverseToNextStepPoints", "AdverseToNextStepATR", "FillVsPlannedLadderRatio", "SignalAgeMinutes", "MinutesSincePrevStep",
        "BarsSinceSignalLive", "FillBarATRNorm", "FillBarBodyRatio", "FillBarCLV", "FillBarTickVolumeRatio20", "FillBarTickVolumeZ20",
        "BarsSinceSwingHigh", "BarsSinceSwingLow", "DistToSwingHighATR", "DistToSwingLowATR", "SweptPriorHigh", "SweptPriorLow",
        "SweepDepthATR", "CloseBackInsidePriorRange", "SweepRejectionWickRatio", "DistToPriorDayHighATR", "DistToPriorDayLowATR", "BreakOfStructureFlag",
        "ChangeOfCharacterFlag", "BarsSinceBOS", "BarsSinceCHOCH", "RangePositionLastN", "BOSBreakDistanceATR", "CHOCHBreakDistanceATR",
        "BarsBetweenSwingAndBOS", "LastStructureEventType", "StructureEventDirectionMatch", "OBDistPct", "OBInTol", "OBAgeBars",
        "OBWidthATR", "RSIGateEnabled", "RSIHighGate", "RSILowGate", "RSIGatePassed", "M1_RSI",
        "M1_ADX", "M1_ATR", "M1_EMA200DistATR", "SetupFinalEvent", "SetupMaxStep", "SetupFinalProfit",
        "SetupFinalStop", "SetupFinalTarget", "SetupReachedStep5", "PositionRealizedProfit",
    ),
    "DS-06b": (
        "RecordID", "SetupID", "OpenTime", "Side", "SignalSource", "OutcomeGroup",
        "FinalMaxStep", "FinalPnL", "FinalEvent", "EntryHour", "EntryDay", "EntryMonth",
        "Session", "FillPrice", "PlannedLevel", "DivP1Price", "DivP2Price", "DivP3Price",
        "DivP1RSI", "DivP2RSI", "DivP3RSI", "DivGap12", "DivGap23", "DivSpan",
        "DivGapRatio", "DivRSISpread", "DivPriceSpreadATR", "DivPromATR_P3", "DivDistToEntry", "Valid_M1",
        "RSI_M1", "ATR_M1", "ATRPct_M1", "ADX_M1", "PlusDI_M1", "MinusDI_M1",
        "DIGap_M1", "CCI_M1", "EMA20_M1", "EMA50_M1", "EMA100_M1", "EMA200_M1",
        "EMA200DistATR_M1", "EMA20DistATR_M1", "EMA50DistATR_M1", "RSISlope5_M1", "CCISlope5_M1", "ADXSlope5_M1",
        "ATRSlope5_M1", "ATRRegime_M1", "EMA20Slope5_M1", "EMA50Slope5_M1", "EMA200Slope5_M1", "EMAGap20_50_M1",
        "EMAGap50_200_M1", "EMACompression_M1", "DIStatus_M1", "EMAOrder_M1", "Position_M1", "Trend_M1",
        "AboveEMA200_M1", "MACDMain_M1", "MACDSignal_M1", "MACDHist_M1", "StochK_M1", "StochD_M1",
        "WPR_M1", "BBWidthATR_M1", "BBPosition_M1", "BBSqueeze_M1", "Valid_M5", "RSI_M5",
        "ATR_M5", "ATRPct_M5", "ADX_M5", "PlusDI_M5", "MinusDI_M5", "DIGap_M5",
        "CCI_M5", "EMA20_M5", "EMA50_M5", "EMA100_M5", "EMA200_M5", "EMA200DistATR_M5",
        "EMA20DistATR_M5", "EMA50DistATR_M5", "RSISlope5_M5", "CCISlope5_M5", "ADXSlope5_M5", "ATRSlope5_M5",
        "ATRRegime_M5", "EMA20Slope5_M5", "EMA50Slope5_M5", "EMA200Slope5_M5", "EMAGap20_50_M5", "EMAGap50_200_M5",
        "EMACompression_M5", "DIStatus_M5", "EMAOrder_M5", "Position_M5", "Trend_M5", "AboveEMA200_M5",
        "MACDMain_M5", "MACDSignal_M5", "MACDHist_M5", "StochK_M5", "StochD_M5", "WPR_M5",
        "BBWidthATR_M5", "BBPosition_M5", "BBSqueeze_M5", "Valid_M15", "RSI_M15", "ATR_M15",
        "ATRPct_M15", "ADX_M15", "PlusDI_M15", "MinusDI_M15", "DIGap_M15", "CCI_M15",
        "EMA20_M15", "EMA50_M15", "EMA100_M15", "EMA200_M15", "EMA200DistATR_M15", "EMA20DistATR_M15",
        "EMA50DistATR_M15", "RSISlope5_M15", "CCISlope5_M15", "ADXSlope5_M15", "ATRSlope5_M15", "ATRRegime_M15",
        "EMA20Slope5_M15", "EMA50Slope5_M15", "EMA200Slope5_M15", "EMAGap20_50_M15", "EMAGap50_200_M15", "EMACompression_M15",
        "DIStatus_M15", "EMAOrder_M15", "Position_M15", "Trend_M15", "AboveEMA200_M15", "MACDMain_M15",
        "MACDSignal_M15", "MACDHist_M15", "StochK_M15", "StochD_M15", "WPR_M15", "BBWidthATR_M15",
        "BBPosition_M15", "BBSqueeze_M15", "Valid_M30", "RSI_M30", "ATR_M30", "ATRPct_M30",
        "ADX_M30", "PlusDI_M30", "MinusDI_M30", "DIGap_M30", "CCI_M30", "EMA20_M30",
        "EMA50_M30", "EMA100_M30", "EMA200_M30", "EMA200DistATR_M30", "EMA20DistATR_M30", "EMA50DistATR_M30",
        "RSISlope5_M30", "CCISlope5_M30", "ADXSlope5_M30", "ATRSlope5_M30", "ATRRegime_M30", "EMA20Slope5_M30",
        "EMA50Slope5_M30", "EMA200Slope5_M30", "EMAGap20_50_M30", "EMAGap50_200_M30", "EMACompression_M30", "DIStatus_M30",
        "EMAOrder_M30", "Position_M30", "Trend_M30", "AboveEMA200_M30", "MACDMain_M30", "MACDSignal_M30",
        "MACDHist_M30", "StochK_M30", "StochD_M30", "WPR_M30", "BBWidthATR_M30", "BBPosition_M30",
        "BBSqueeze_M30", "Valid_H1", "RSI_H1", "ATR_H1", "ATRPct_H1", "ADX_H1",
        "PlusDI_H1", "MinusDI_H1", "DIGap_H1", "CCI_H1", "EMA20_H1", "EMA50_H1",
        "EMA100_H1", "EMA200_H1", "EMA200DistATR_H1", "EMA20DistATR_H1", "EMA50DistATR_H1", "RSISlope5_H1",
        "CCISlope5_H1", "ADXSlope5_H1", "ATRSlope5_H1", "ATRRegime_H1", "EMA20Slope5_H1", "EMA50Slope5_H1",
        "EMA200Slope5_H1", "EMAGap20_50_H1", "EMAGap50_200_H1", "EMACompression_H1", "DIStatus_H1", "EMAOrder_H1",
        "Position_H1", "Trend_H1", "AboveEMA200_H1", "MACDMain_H1", "MACDSignal_H1", "MACDHist_H1",
        "StochK_H1", "StochD_H1", "WPR_H1", "BBWidthATR_H1", "BBPosition_H1", "BBSqueeze_H1",
        "Valid_H4", "RSI_H4", "ATR_H4", "ATRPct_H4", "ADX_H4", "PlusDI_H4",
        "MinusDI_H4", "DIGap_H4", "CCI_H4", "EMA20_H4", "EMA50_H4", "EMA100_H4",
        "EMA200_H4", "EMA200DistATR_H4", "EMA20DistATR_H4", "EMA50DistATR_H4", "RSISlope5_H4", "CCISlope5_H4",
        "ADXSlope5_H4", "ATRSlope5_H4", "ATRRegime_H4", "EMA20Slope5_H4", "EMA50Slope5_H4", "EMA200Slope5_H4",
        "EMAGap20_50_H4", "EMAGap50_200_H4", "EMACompression_H4", "DIStatus_H4", "EMAOrder_H4", "Position_H4",
        "Trend_H4", "AboveEMA200_H4", "MACDMain_H4", "MACDSignal_H4", "MACDHist_H4", "StochK_H4",
        "StochD_H4", "WPR_H4", "BBWidthATR_H4", "BBPosition_H4", "BBSqueeze_H4", "MTFValid",
        "MTFEMA200Align", "MTFDIAlign", "MTFSqueezeCount",
    ),
    "DS-06c": (
        "TF", "Feature", "SingleStepN", "Deep45N", "SingleStepMean", "Deep45Mean",
        "DeepMinusSingle",
    ),
    "DS-06d": (
        "Group", "Side", "TF", "Indicator", "N", "Mean",
        "Median", "Q25", "Q75", "Min", "Max",
    ),
    "DS-06f": (
        "Profile", "Selected", "LiveArmed", "TotalSignals", "Entries", "RejectedStructure",
        "RejectedRSI", "RejectedRegime", "RejectedVolatility", "Step1", "Step2", "Step3",
        "Step4", "Step5", "Completed", "Stops", "StopRate", "Deep4Plus",
        "DeepRate", "TotalPnL",
    ),
    "DS-08": (
        "Event", "SetupID", "DecisionTime", "StepFrom", "StepTo", "Direction",
        "Bid", "Ask", "SpreadPoints", "ATR", "ATRPct100", "ATRRegime",
        "ADX", "DIPlus", "DIMinus", "RSI", "MACDHist", "EMA200DistATR",
        "EMA200Slope5ATR", "FloatingPnLNoCost", "OpenPositions", "BasketBE", "Session", "OpenHour",
        "Mode", "Rule", "FillPrice", "FillTime",
    ),
    "DS-09": (
        "record_type", "name", "calls", "total_us", "avg_us", "max_us",
        "hist_bins_us", "hist_counts", "symbol", "timeframe", "deinit_reason",
    ),
    "DS-10": (
        "SchemaVersion", "RunId", "Symbol", "ChartTF",
        "TradingPatternID", "SignalID", "CandidateID", "NearestCandidateID",
        "MatchType", "TradingPatternExactMatch", "SetupID", "PositionID",
        "WasExecuted", "SignalAccepted", "RejectionReason",
        "ConfirmationTime", "ConfirmationAvailableTime", "DetectorEvaluationTime",
        "SignalTimestamp", "ExecutionFillTime",
        "Side", "PatternType", "PivotScale", "LeftBars", "RightBars",
        "P1Time", "P2Time", "P3Time", "P1RSITime", "P2RSITime", "P3RSITime",
        "P1Price", "P2Price", "P3Price", "P1RSI", "P2RSI", "P3RSI",
        "RSILag1", "RSILag2", "RSILag3", "Gap12", "Gap23", "Span",
        "PriceSpreadATR4", "PriceSpreadATR14", "RSISpread",
        "PromP1ATR14", "PromP2ATR14", "PromP3ATR14", "MinPromATR14",
        "GapSymmetry", "PriceSlope12PerBar", "PriceSlope23PerBar", "SignalBarClose",
    ),
}

DEFAULT_MTF_LAYOUT = ("M1", "M5", "M15", "M30", "H1", "H4")

# Phase 2.3 (V924_MARKET_EDGE_SCHEMA_V3) & Phase 2.3.1 (V924_MARKET_EDGE_SCHEMA_V3_1)
MARKET_EDGE_HORIZONS_MIN = (5, 10, 15, 30, 60, 120, 240)
MARKET_EDGE_HORIZONS_MIN_V3_1 = (5, 10, 15, 30, 60, 120, 180, 240)
VALID_TOUCH_ORDER_TOKENS = frozenset({"FAV_FIRST", "ADV_FIRST", "SAME_BAR_BOTH", "NONE"})
VALID_REF_PRICE_TYPES = frozenset({"ASK_ENTRY_BID_EXIT", "BID_ENTRY_ASK_EXIT"})
VALID_PRICE_SOURCES_V3_1 = frozenset({
    "ONTICK_BID_ASK_OHLC",
    "MIXED_ONTICK_AND_APPROX",
    "BAR_BID_OHLC_PLUS_SPREAD_APPROX",
    "BID_OHLC_NO_FUTURE_BARS",
})
VALID_TICK_DATA_QUALITY_V3_1 = frozenset({
    "LIVE_TICKS",
    "TESTER_TICKS_VARIABLE_SPREAD",
    "TESTER_TICKS_CONST_OR_4PT_SPREAD",
    "MIXED_TICKS_AND_APPROX",
    "APPROX_BAR_SPREAD",
    "UNKNOWN",
})

def _build_market_edge_v3_extension_cols():
    cols = [
        "CandidateID", "SignalID", "SetupID", "PositionID", "RunID",
        "PatternType", "PivotScale", "PriceSlope12PerBar", "PriceSlope23PerBar",
        "PriceSpreadATR4", "QualityScore", "LineClearPass", "LegacyFiltersPass",
        "LegacyZonePass", "ReferencePriceType", "RefEntryBid", "RefEntryAsk",
        "RefEntryPrice", "SignalAccepted", "RejectionReason",
        "GannM1Valid", "GannM1PrimaryBull", "GannM1Above1x1",
        "GannM1SignedDist1x1ATR", "GannM1Zone", "GannM1SlopePricePerBar",
        "GannM1AnchorAgeBars", "GannM1Main1x1",
    ]
    for hm in MARKET_EDGE_HORIZONS_MIN:
        hs = f"{hm}m"
        cols.extend([
            f"MFE_{hs}", f"MAE_{hs}", f"MFE_ATR_{hs}", f"MAE_ATR_{hs}",
            f"TimeToMFE_{hs}", f"TimeToMAE_{hs}", f"TouchOrder_1ATR_{hs}",
            f"Return_{hs}", f"Complete_{hs}",
        ])
    cols.extend(["MaxHorizonComplete", "IsCensored"])
    return tuple(cols)


def _build_market_edge_v3_1_extension_cols():
    cols = [
        "CandidateID", "SignalID", "SetupID", "PositionID", "RunID",
        "PatternType", "PivotScale", "PriceSlope12PerBar", "PriceSlope23PerBar",
        "PriceSpreadATR4", "QualityScore", "LineClearPass", "LegacyFiltersPass",
        "LegacyZonePass",
        "ValidComboCountOnPivot", "CandidateRankOnPivot", "RunnerUpQualityScore",
        "TradingPatternExactMatch",
        "ReferencePriceType", "RefEntryBid", "RefEntryAsk", "RefEntryPrice",
        "SpreadApproximation", "SpreadApproxBarCount", "TickDataQuality",
        "SignalTimestamp", "ExecutionFillTime", "SignalAccepted", "RejectionReason",
        "GannM1Valid", "GannM1PrimaryBull", "GannM1Above1x1",
        "GannM1SignedDist1x1ATR", "GannM1Zone", "GannM1SlopePricePerBar",
        "GannM1AnchorAgeBars", "GannM1Main1x1",
    ]
    for hm in MARKET_EDGE_HORIZONS_MIN_V3_1:
        hs = f"{hm}m"
        cols.extend([
            f"MFE_{hs}", f"MAE_{hs}", f"MFE_ATR_{hs}", f"MAE_ATR_{hs}",
            f"TimeToMFE_{hs}", f"TimeToMAE_{hs}", f"TouchOrder_1ATR_{hs}",
            f"Return_{hs}", f"Complete_{hs}",
            f"BarsObserved_{hs}", f"ElapsedSec_{hs}", f"MaxGapSec_{hs}", f"GapContaminated_{hs}",
        ])
    cols.extend(["MaxHorizonComplete", "IsCensored"])
    return tuple(cols)


MARKET_EDGE_V3_EXTENSION_COLS = _build_market_edge_v3_extension_cols()
MARKET_EDGE_V3_1_EXTENSION_COLS = _build_market_edge_v3_1_extension_cols()
MARKET_EDGE_V3_2_EXTENSION_COLS = MARKET_EDGE_V3_1_EXTENSION_COLS + ("ConfirmationAvailableTime",)
MARKET_EDGE_V3_3_EXTENSION_COLS = MARKET_EDGE_V3_2_EXTENSION_COLS + (
    "TradingPatternID",
    "RecordSource",
    "NearestCandidateID",
    "MatchType",
)

VALID_MATCH_TYPES_V3_3 = frozenset({
    "EXACT",
    "SAME_PIVOTS_DIFF_SCALE",
    "SAME_P3_SAME_SCALE_DIFF_P1P2",
    "SAME_P3_DIFF_SCALE_DIFF_P1P2",
    "SAME_BAR_SAME_SCALE_DIFF_P3",
    "SAME_BAR_OTHER",
    "NO_RESEARCH_CANDIDATE_ON_BAR",
})
VALID_RECORD_SOURCES_V3_3 = frozenset({
    "RESEARCH_CANDIDATE",
    "RESEARCH_AND_TRADING_EXACT",
    "TRADING_PATTERN_INDEPENDENT",
})
VALID_CROSS_TYPES_V3_3 = frozenset({
    "NORMAL_CROSS",
    "GAP_CROSS",
    "BROKER_TP_DEAL_CROSS",
    "ALREADY_BEYOND_AT_STEP_ACTIVATION",
    "BROKER_TP_EXECUTION",
    "EA_CLOSE_CROSS",
    "NOT_APPLICABLE",
    "UNKNOWN",
})
VALID_ACTIVE_TARGET_TYPES_V3_3 = frozenset({
    "LADDER_TP",
    "EMA200_DYNAMIC",
    "NET_BE_DYNAMIC",
    "UNKNOWN",
})
VALID_BROKER_TP_TARGET_TYPES_V3_3 = frozenset({
    "LADDER_TP1", "LADDER_TP2", "LADDER_TP3", "LADDER_TP4", "LADDER_TP5",
    "EMA200_DYNAMIC",
    "NET_BE_DYNAMIC",
    "NOT_APPLICABLE",
    "UNKNOWN",
})


def _build_rx_labels_v3_3_extra_cols():
    cols = ["TradingPatternID", "NearestCandidateID", "MatchType"]
    for k in range(1, 6):
        p = f"TP{k}"
        cols.extend([
            f"{p}_AlreadyBeyondTargetAtEntry",
            f"{p}_FirstDirectionalCrossAfterEntry",
            f"{p}_FirstCrossTime",
            f"{p}_FirstCrossPrice",
            f"{p}_FirstCrossType",
            f"{p}_FirstTouchAfterStepActivation",
            f"{p}_PostActTouchTime",
            f"{p}_PostActTouchPrice",
            f"{p}_PostActTouchType",
        ])
    cols.extend([
        "LastActiveTargetType",
        "LastActiveTargetPrice",
        "ActiveTargetChangedCount",
        "BrokerTPExecutionFlag",
        "BrokerTPExecutionTime",
        "BrokerTPExecutionPrice",
        "BrokerTPExecutionTargetType",
        "EMA200AtEntry_AlreadyBeyondAtEntry",
        "EMA200AtEntry_CrossType",
        "EMA200Dynamic_CrossType",
    ])
    return tuple(cols)


RX_LABELS_V3_3_EXTRA_COLS = _build_rx_labels_v3_3_extra_cols()

RX_LABELS_V3_2_EMA200_COLS = (
    "HitEMA200AtEntry",
    "EMA200AtEntryTouchTime",
    "EMA200AtEntryTouchPrice",
    "EMA200AtEntryTouchSource",
    "HitEMA200DynamicTarget",
    "EMA200DynamicTouchTime",
    "EMA200DynamicTouchPrice",
    "EMA200DynamicTouchSource",
)

CSV_COLUMN_V3_EXTENSIONS = {
    "DS-02":  ("CandidateID",),
    "DS-03":  ("CandidateID", "SignalID", "SetupID"),
    "DS-04":  MARKET_EDGE_V3_EXTENSION_COLS,
    "DS-05a": ("CandidateID", "SignalID"),
    "DS-05b": ("CandidateID", "SignalID"),
    "DS-05c": ("CandidateID", "SignalID", "PositionID"),
    "DS-06":  ("CandidateID", "SignalID"),
    "DS-07":  ("CandidateID", "SignalID", "PositionID"),
}

CSV_COLUMN_V3_1_EXTENSIONS = {
    "DS-02":  ("CandidateID", "ValidComboCountOnPivot", "CandidateRankOnPivot", "RunnerUpQualityScore"),
    "DS-03":  ("CandidateID", "SignalID", "SetupID"),
    "DS-04":  MARKET_EDGE_V3_1_EXTENSION_COLS,
    "DS-05a": ("CandidateID", "SignalID", "TP4", "TP5"),
    "DS-05b": (
        "CandidateID", "SignalID",
        "HitTP4", "HitTP5", "TP4Time", "TP5Time",
        "TP1TouchPrice", "TP2TouchPrice", "TP3TouchPrice", "TP4TouchPrice", "TP5TouchPrice",
        "EMA200TouchPrice", "ClosePrice", "CloseReasonStatus", "TouchPriceSource",
    ),
    "DS-05c": ("CandidateID", "SignalID", "PositionID"),
    "DS-06":  ("CandidateID", "SignalID"),
    "DS-07":  ("CandidateID", "SignalID", "PositionID"),
}

CSV_COLUMN_V3_2_EXTENSIONS = {
    **CSV_COLUMN_V3_1_EXTENSIONS,
    "DS-04":  MARKET_EDGE_V3_2_EXTENSION_COLS,
    "DS-05b": CSV_COLUMN_V3_1_EXTENSIONS["DS-05b"] + RX_LABELS_V3_2_EMA200_COLS,
}

CSV_COLUMN_V3_3_EXTENSIONS = {
    **CSV_COLUMN_V3_2_EXTENSIONS,
    "DS-03":  CSV_COLUMN_V3_2_EXTENSIONS["DS-03"] + ("TradingPatternID", "NearestCandidateID", "MatchType"),
    "DS-04":  MARKET_EDGE_V3_3_EXTENSION_COLS,
    "DS-05a": CSV_COLUMN_V3_2_EXTENSIONS["DS-05a"] + ("TradingPatternID", "NearestCandidateID", "MatchType"),
    "DS-05b": CSV_COLUMN_V3_2_EXTENSIONS["DS-05b"] + RX_LABELS_V3_3_EXTRA_COLS,
    "DS-05c": CSV_COLUMN_V3_2_EXTENSIONS["DS-05c"] + ("TradingPatternID",),
    "DS-06":  CSV_COLUMN_V3_2_EXTENSIONS["DS-06"] + ("TradingPatternID", "NearestCandidateID", "MatchType"),
    "DS-07":  CSV_COLUMN_V3_2_EXTENSIONS["DS-07"] + ("TradingPatternID", "NearestCandidateID", "MatchType"),
}

DATASET_CATALOG_V3_COL_OVERRIDES = {
    "DS-02":  56,
    "DS-03":  34,
    "DS-04":  396,
    "DS-05a": 465,
    "DS-05b": 35,
    "DS-05c": 11,
    "DS-06":  485,
    "DS-07":  79,
}

DATASET_CATALOG_V3_1_COL_OVERRIDES = {
    "DS-02":  59,
    "DS-03":  34,
    "DS-04":  446,
    "DS-05a": 467,
    "DS-05b": 48,
    "DS-05c": 11,
    "DS-06":  485,
    "DS-07":  79,
}

DATASET_CATALOG_V3_2_COL_OVERRIDES = {
    **DATASET_CATALOG_V3_1_COL_OVERRIDES,
    "DS-04":  447,
    "DS-05b": 56,
}

DATASET_CATALOG_V3_3_COL_OVERRIDES = {
    **DATASET_CATALOG_V3_2_COL_OVERRIDES,
    "DS-03":  37,
    "DS-04":  451,
    "DS-05a": 470,
    "DS-05b": 114,
    "DS-05c": 12,
    "DS-06":  488,
    "DS-07":  82,
    "DS-10":  54,
}


def resolve_dataset_spec(dataset_id: str, contract_phase=None) -> dict:
    """Return DATASET_CATALOG entry adjusted for contract_phase (V1/V2 vs Phase 2.3/2.3.1/2.3.2/2.3.3)."""
    spec = dict(DATASET_CATALOG[dataset_id])
    if is_phase_2_3_3(contract_phase):
        if dataset_id in DATASET_CATALOG_V3_3_COL_OVERRIDES:
            spec["cols"] = DATASET_CATALOG_V3_3_COL_OVERRIDES[dataset_id]
        if dataset_id == "DS-04":
            spec["runid_col"] = "RunID"
            spec["runid_mode"] = "exact"
    elif is_phase_2_3_2(contract_phase):
        if dataset_id in DATASET_CATALOG_V3_2_COL_OVERRIDES:
            spec["cols"] = DATASET_CATALOG_V3_2_COL_OVERRIDES[dataset_id]
        if dataset_id == "DS-04":
            spec["runid_col"] = "RunID"
            spec["runid_mode"] = "exact"
    elif is_phase_2_3_1(contract_phase):
        if dataset_id in DATASET_CATALOG_V3_1_COL_OVERRIDES:
            spec["cols"] = DATASET_CATALOG_V3_1_COL_OVERRIDES[dataset_id]
        if dataset_id == "DS-04":
            spec["runid_col"] = "RunID"
            spec["runid_mode"] = "exact"
    elif is_phase_2_3(contract_phase):
        if dataset_id in DATASET_CATALOG_V3_COL_OVERRIDES:
            spec["cols"] = DATASET_CATALOG_V3_COL_OVERRIDES[dataset_id]
        if dataset_id == "DS-04":
            spec["runid_col"] = "RunID"
            spec["runid_mode"] = "exact"
    return spec


def resolve_expected_columns(dataset_id: str, mtf_layout=None, contract_phase=None):
    """Return exact expected column tuple for dataset_id, adapting RX_Features TF prefixes and Phase 2.3/2.3.1/2.3.2/2.3.3 extensions."""
    base = CSV_COLUMN_SCHEMAS[dataset_id]
    if is_phase_2_3_3(contract_phase) and dataset_id in CSV_COLUMN_V3_3_EXTENSIONS:
        base = base + CSV_COLUMN_V3_3_EXTENSIONS[dataset_id]
    elif is_phase_2_3_2(contract_phase) and dataset_id in CSV_COLUMN_V3_2_EXTENSIONS:
        base = base + CSV_COLUMN_V3_2_EXTENSIONS[dataset_id]
    elif is_phase_2_3_1(contract_phase) and dataset_id in CSV_COLUMN_V3_1_EXTENSIONS:
        base = base + CSV_COLUMN_V3_1_EXTENSIONS[dataset_id]
    elif is_phase_2_3(contract_phase) and dataset_id in CSV_COLUMN_V3_EXTENSIONS:
        base = base + CSV_COLUMN_V3_EXTENSIONS[dataset_id]
    if dataset_id != "DS-05a" or not mtf_layout:
        return base
    if isinstance(mtf_layout, str):
        tfs = tuple(p.strip() for p in mtf_layout.split("|") if p.strip())
    else:
        tfs = tuple(mtf_layout)
    if len(tfs) != 6 or tfs == DEFAULT_MTF_LAYOUT:
        return base
    mapping = dict(zip(DEFAULT_MTF_LAYOUT, tfs))
    out = []
    for col in base:
        replaced = col
        for old_tf, new_tf in mapping.items():
            pref = old_tf + "_"
            if col.startswith(pref):
                replaced = new_tf + "_" + col[len(pref):]
                break
        out.append(replaced)
    return tuple(out)
