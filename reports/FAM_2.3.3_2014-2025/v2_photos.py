"""Screenshot verification, thumbnail extraction, and cross-dataset linking (DS-03, DS-05a, DS-05b, DS-10, Journal)."""
from __future__ import annotations

import hashlib
import io
import re
from pathlib import Path
from typing import Any

from PIL import Image, ImageStat

from v2_common import GANN_TFS, cents_to_float, safe_float, to_cents


def audit_screenshots(
    root: Path,
    thumb_dir: Path,
    labels_by_sid: dict[str, dict[str, str]],
    features_by_sid: dict[str, dict[str, str]],
    sigs_exec: dict[str, dict[str, str]],
    gann_by_sid: dict[str, dict[str, dict[str, str]]],
    journal: dict[str, Any],
) -> list[dict[str, Any]]:
    """Audit all 178 PNG screenshots, save thumbnails, and link DS-03/DS-05a/DS-05b/DS-10/Journal."""
    thumb_dir.mkdir(parents=True, exist_ok=True)
    pngs = sorted(root.rglob("*.png"))
    log_shots = journal["screenshots"]

    records: list[dict[str, Any]] = []
    for idx, png_path in enumerate(pngs, 1):
        raw = png_path.read_bytes()
        Image.open(io.BytesIO(raw)).verify()
        im = Image.open(io.BytesIO(raw))
        im.load()
        w, h = im.size

        fname = png_path.name
        m_sid = re.search(r"_S(\d+)_", fname)
        if not m_sid:
            raise ValueError(f"Cannot extract SetupID from screenshot name: {fname}")
        sid = m_sid.group(1)
        kind = fname.split("_", 1)[0]  # STOP or WIN
        sign = "BUY" if "_BUY_" in fname else "SELL"
        m_dt = re.search(r"SIG(\d{8}_\d{6})", fname)
        fname_sig_dt = m_dt.group(1).replace("_", "") if m_dt else ""

        thumb = im.convert("RGB")
        thumb.thumbnail((220, 480))
        thumb_path = thumb_dir / f"thumb_{idx:03d}.jpg"
        thumb.save(thumb_path, quality=88)
        color_std = round(sum(ImageStat.Stat(thumb).stddev) / 3.0, 2)

        lbl = labels_by_sid[sid]
        feat = features_by_sid[sid]
        sig = sigs_exec[sid]
        gmap = gann_by_sid.get(sid, {})
        q = log_shots.get(fname, {})

        # Gann alignment summary from DS-03
        g_inv = any((t not in gmap or gmap[t]["Valid"] != "1") for t in GANN_TFS)
        g_aligned = -1 if g_inv else sum(1 for t in GANN_TFS if (sig["Side"] == "BUY") == (gmap[t]["PrimaryFanBullish"] == "1"))

        conf_digits = re.sub(r"[^0-9]", "", sig["ConfirmationTime"])
        log_sig_digits = re.sub(r"[^0-9]", "", q.get("SigTime", ""))
        rx_pnl = cents_to_float(to_cents(lbl["FinalProfit"])) if lbl["IsCensored"] == "0" else None
        log_pnl = safe_float(q.get("PnL"))
        log_step = int(q["Step"]) if q.get("Step", "").isdigit() else None
        rx_step = int(lbl["MaxStep"])

        # Explicit forensic audit note
        notes: list[str] = []
        if kind == "WIN":
            notes.append("باگ نمایشی: برچسب قرمز محور راست SL <exit> به‌جای EXIT نمایش داده می‌شود")
        if int(sid) == 5715:
            notes.append(
                "ستاپ ۵۷۱۵ (۲۰۲۵.۱۰.۰۹ ۱۷:۱۶:۳۱): Deal واقعی پله ۴ (#23179) قبل از عکس اجرا شد، "
                "اما ثبت داخلی پله ۴ (DIVERGENCE_TXT_LEG_FILLED) پس از عکس انجام شد → بنر عکس S3، نهایی RX پله ۴"
            )
        audit_note = " | ".join(notes) if notes else "مطابق کامل"

        records.append({
            "photo_no": idx,
            "thumb_path": str(thumb_path),
            "setup_id": int(sid),
            "kind": kind,
            "side": sign,
            "entry_time": lbl["Step1FillTime"],
            "close_time": lbl["CloseTime"],
            "max_step": rx_step,
            "final_event": lbl["FinalEvent"],
            "target_type": lbl["BrokerTPExecutionTargetType"],
            "rx_pnl_usd": rx_pnl,
            "width": w,
            "height": h,
            "color_std": color_std,
            "side_event_ok": (sign == sig["Side"]) and ((kind == "STOP") == (lbl["FinalEvent"] == "STOP")),
            "fname_sig_dt": fname_sig_dt,
            "confirm_dt": conf_digits,
            "fname_time_ok": fname_sig_dt == conf_digits,
            # DS-10 linked fields
            "pivot_scale": sig["PivotScale"],
            "pattern_type": sig["PatternType"],
            "match_type": sig["MatchType"],
            "confirm_time": sig["ConfirmationTime"],
            # DS-05a entry snapshot fields
            "session": feat.get("Session", ""),
            "spread_pts": safe_float(feat.get("SpreadPoints")),
            "m1_rsi": safe_float(feat.get("M1_RSI")),
            "m1_adx": safe_float(feat.get("M1_ADX")),
            "m1_atr": safe_float(feat.get("M1_ATR")),
            "h1_rsi": safe_float(feat.get("H1_RSI")),
            "h1_adx": safe_float(feat.get("H1_ADX")),
            # DS-03 Gann summary fields
            "gann_aligned": g_aligned,
            "gann_m1_dist": safe_float(gmap.get("M1", {}).get("SignedDistance1x1ATR")),
            "gann_h1_dist": safe_float(gmap.get("H1", {}).get("SignedDistance1x1ATR")),
            "gann_h4_dist": safe_float(gmap.get("H4", {}).get("SignedDistance1x1ATR")),
            # Journal verification fields
            "in_log": fname in log_shots,
            "log_setup_ok": q.get("Setup") == sid,
            "log_side_ok": q.get("Side") == sign,
            "log_step": log_step,
            "log_step_ok": log_step == rx_step,
            "log_pnl_usd": log_pnl,
            "log_sig_time": q.get("SigTime", ""),
            "log_time_ok": log_sig_digits == conf_digits,
            "audit_note": audit_note,
            "filename": fname,
            "sha256": hashlib.sha256(raw).hexdigest(),
        })

    assert len(records) == 178, f"Expected 178 PNG screenshots, found {len(records)}"
    return records
