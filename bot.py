import os
import json
import time
import math
import base64
import hashlib
import logging
import threading
from datetime import datetime
from collections import Counter

import requests
import socketio
import telebot

# ==========================================
# CẤU HÌNH
# ==========================================
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)
logging.getLogger("engineio").setLevel(logging.WARNING)
logging.getLogger("urllib3").setLevel(logging.WARNING)

BOT_TOKEN = "8990113148:AAH1wgUusu_Z3AW2JNF4JwivXAvCDOFLO8U"
ADMIN_ID = 8363711905

DATA_COLLECTOR_USER = "GiaHuyNhoNguyett"
DATA_COLLECTOR_PASS = "GiaHuy2011@"

FEE_RATE = 0.02

LEARNING_FILE = "ai_learning_data.json"
ACCOUNTS_FILE = "accounts_vip.json"
MAX_GLOBAL_HISTORY = 2000
REVERSAL_THRESHOLD = 3
AUTO_PING_INTERVAL = 300  # 5 phút

bot = telebot.TeleBot(BOT_TOKEN)
vip_users = {ADMIN_ID}
active_sockets = {}
user_states = {}
ACCOUNT_REGISTRY = {}  # chat_id -> {nickname, balance, pl, wins, losses, joined_at, ...}
REGISTRY_LOCK = threading.Lock()

GLOBAL_HISTORY = []
STATE_LOCK = threading.Lock()

DEFAULT_PATTERN_WEIGHTS = {
    # ... giữ nguyên như bản cũ ...
    "cau_bet": 1.0, "cau_dao_11": 1.0, "cau_22": 1.0, "cau_33": 1.0, "cau_44": 1.0,
    "cau_55": 1.0, "cau_121": 1.0, "cau_123": 1.0, "cau_321": 1.0, "cau_212": 1.0,
    "cau_1221": 1.0, "cau_2112": 1.0, "cau_nhay_coc": 1.0, "cau_nhip_nghieng": 1.0,
    "cau_3van1": 1.0, "cau_be_cau": 1.0, "cau_chu_ky": 1.0, "cau_gap": 1.0,
    "cau_ziczac": 1.0, "cau_doi": 1.0, "cau_rong": 1.1, "cau_tu_nhien": 0.9,
    "smart_bet": 1.1, "distribution": 1.0, "dice_pattern": 1.0, "sum_trend": 1.0,
    "edge_cases": 1.0, "momentum": 1.05, "dice_trend_line": 1.1, "day_gay": 1.15,
    "break_pattern": 1.15, "break_streak": 1.1, "alternating_break": 1.05,
    "double_pair_break": 1.1, "triple_pattern": 1.15, "fibonacci": 1.05,
    "golden_ratio": 1.05, "resistance_support": 1.05, "wave": 1.05,
    "markov_chain": 1.25, "moving_avg_drift": 1.15, "sum_pressure": 1.15,
    "volatility": 1.05, "tong_phan_tich": 1.4, "xu_huong_manh": 1.3, "dao_chieu": 1.35,
    # ⭐ MỚI - Siêu VIP
    "multi_timeframe": 1.3,
    "kelly_boost": 1.2,
    "dice_correlation": 1.15,
    "session_momentum": 1.2,
    "weighted_vote": 1.35,
}

PATTERN_NAME_MAP = {
    "Cầu Bệt": "cau_bet", "Cầu Đảo 1-1": "cau_dao_11", "Cầu 2-2": "cau_22",
    "Cầu 3-3": "cau_33", "Cầu 4-4": "cau_44", "Cầu 5-5": "cau_55",
    "Cầu 1-2-1": "cau_121", "Cầu 1-2-3": "cau_123", "Cầu 3-2-1": "cau_321",
    "Cầu 2-1-2": "cau_212", "Cầu 1-2-2-1": "cau_1221", "Cầu 2-1-1-2": "cau_2112",
    "Cầu Nhảy Cóc": "cau_nhay_coc", "Cầu Nhịp Nghiêng": "cau_nhip_nghieng",
    "Cầu 3 Ván 1": "cau_3van1", "Cầu Bẻ Cầu": "cau_be_cau", "Cầu Chu Kỳ": "cau_chu_ky",
    "Cầu Gấp": "cau_gap", "Cầu Ziczac": "cau_ziczac", "Cầu Đôi": "cau_doi",
    "Cầu Rồng": "cau_rong", "Cầu Tự Nhiên": "cau_tu_nhien",
    "Đảo Xu Hướng": "smart_bet", "Xu Hướng Cực": "smart_bet", "Phân bố": "distribution",
    "Tổng TB": "dice_pattern", "Xu hướng tổng": "sum_trend", "Cực Điểm": "edge_cases",
    "Biến động": "momentum", "Biểu Đồ Đường": "dice_trend_line", "Dây Gãy": "day_gay",
    "Cầu Liên Tục": "break_pattern", "Bẻ Chuỗi": "break_streak", "Bẻ Đảo": "alternating_break",
    "Cặp": "double_pair_break", "Bộ Ba": "triple_pattern", "Fibonacci": "fibonacci",
    "Tỷ Lệ Vàng": "golden_ratio", "Kháng Cự": "resistance_support",
    "Hỗ Trợ": "resistance_support", "Sóng": "wave", "Đỉnh Sóng": "wave",
    "Markov Chain": "markov_chain", "MA Drift": "moving_avg_drift",
    "MA Đảo Chiều": "moving_avg_drift", "EMA Crossover": "moving_avg_drift",
    "Áp Lực Tổng": "sum_pressure", "Áp Lực Cực": "sum_pressure",
    "Vùng Ổn Định": "sum_pressure", "Biến Động Cao": "volatility",
    "Đột Biến Biến Động": "volatility", "Tổng Phân Tích": "tong_phan_tich",
    "Xu Hướng Mạnh": "xu_huong_manh", "Đảo Chiều": "dao_chieu",
    "Multi-Timeframe": "multi_timeframe", "Dice Correlation": "dice_correlation",
    "Session Momentum": "session_momentum", "Weighted Vote": "weighted_vote",
}


def create_default_ai_state():
    return {
        "predictions": [], "patternStats": {}, "totalPredictions": 0,
        "correctPredictions": 0, "patternWeights": dict(DEFAULT_PATTERN_WEIGHTS),
        "lastUpdate": None,
        "streakAnalysis": {"wins": 0, "losses": 0, "currentStreak": 0, "bestStreak": 0, "worstStreak": 0},
        "recentAccuracy": [],
        "reversalState": {"active": False, "activatedAt": None, "consecutiveLosses": 0,
                          "reversalCount": 0, "lastReversalResult": None},
        "transitionMatrix": {"TAI->TAI": 0.0, "TAI->XIU": 0.0, "XIU->TAI": 0.0, "XIU->XIU": 0.0},
        "kellyMultiplier": 1.0,
    }


AI_DATA = {"txmd5": create_default_ai_state()}
LATEST_AI_REPORT = {"prediction": None, "confidence": 0, "top_patterns": [],
                    "reversed": False, "winrate": "N/A", "streak": 0, "kelly": 1.0}


# ==========================================
# PERSISTENCE
# ==========================================
def load_ai_data():
    global AI_DATA
    try:
        if os.path.exists(LEARNING_FILE):
            with open(LEARNING_FILE, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded, dict) and "txmd5" in loaded:
                base = create_default_ai_state()
                for k, v in loaded["txmd5"].items():
                    if isinstance(v, dict) and k in base and isinstance(base[k], dict):
                        base[k].update(v)
                    else:
                        base[k] = v
                for pid, w in DEFAULT_PATTERN_WEIGHTS.items():
                    base["patternWeights"].setdefault(pid, w)
                AI_DATA["txmd5"] = base
    except Exception as e:
        logger.warning(f"Không tải {LEARNING_FILE}: {e}")


def save_ai_data():
    try:
        with open(LEARNING_FILE, "w", encoding="utf-8") as f:
            json.dump(AI_DATA, f, ensure_ascii=False, indent=2)
    except Exception as e:
        logger.warning(f"Không lưu {LEARNING_FILE}: {e}")


def load_accounts():
    global ACCOUNT_REGISTRY
    try:
        if os.path.exists(ACCOUNTS_FILE):
            with open(ACCOUNTS_FILE, "r", encoding="utf-8") as f:
                raw = json.load(f)
            ACCOUNT_REGISTRY = {int(k): v for k, v in raw.items()}
    except Exception as e:
        logger.warning(f"Không tải {ACCOUNTS_FILE}: {e}")


def save_accounts():
    try:
        with open(ACCOUNTS_FILE, "w", encoding="utf-8") as f:
            json.dump({str(k): v for k, v in ACCOUNT_REGISTRY.items()}, f, ensure_ascii=False, indent=2)
    except Exception as e:
        logger.warning(f"Không lưu {ACCOUNTS_FILE}: {e}")


# ==========================================
# PATTERN HELPERS
# ==========================================
def ensure_pattern_stats(pattern_id: str):
    ai = AI_DATA["txmd5"]
    ai.setdefault("patternWeights", dict(DEFAULT_PATTERN_WEIGHTS))
    ai["patternWeights"].setdefault(pattern_id, DEFAULT_PATTERN_WEIGHTS.get(pattern_id, 1.0))
    ai.setdefault("patternStats", {})
    if pattern_id not in ai["patternStats"]:
        ai["patternStats"][pattern_id] = {
            "total": 0, "correct": 0, "accuracy": 0.5,
            "recentResults": [], "lastAdjustment": None,
        }


def get_pattern_weight(pattern_id: str) -> float:
    ensure_pattern_stats(pattern_id)
    return float(AI_DATA["txmd5"]["patternWeights"].get(pattern_id, 1.0))


def get_pattern_id_from_name(name: str):
    if not name:
        return None
    for key, pid in PATTERN_NAME_MAP.items():
        if key in name:
            return pid
    return None


def update_pattern_performance(pattern_id: str, is_correct: bool):
    ensure_pattern_stats(pattern_id)
    stats = AI_DATA["txmd5"]["patternStats"][pattern_id]
    stats["total"] += 1
    if is_correct:
        stats["correct"] += 1
    recent = stats["recentResults"]
    recent.append(1 if is_correct else 0)
    if len(recent) > 20:
        recent.pop(0)
    stats["accuracy"] = stats["correct"] / stats["total"] if stats["total"] > 0 else 0.5
    old_w = float(AI_DATA["txmd5"]["patternWeights"].get(pattern_id, 1.0))
    new_w = old_w
    if len(recent) >= 5:
        recent_acc = sum(recent) / len(recent)
        if recent_acc > 0.65:
            new_w = min(2.5, old_w * 1.08)
        elif recent_acc < 0.35:
            new_w = max(0.25, old_w * 0.90)
    AI_DATA["txmd5"]["patternWeights"][pattern_id] = round(new_w, 4)
    stats["lastAdjustment"] = datetime.now().isoformat()


def update_reversal_state(is_correct: bool):
    rev = AI_DATA["txmd5"]["reversalState"]
    if is_correct:
        rev["consecutiveLosses"] = 0
        if rev["active"]:
            rev["active"] = False
            rev["lastReversalResult"] = "success"
    else:
        rev["consecutiveLosses"] += 1


def apply_auto_reversal(prediction: str):
    ai = AI_DATA["txmd5"]
    rev = ai["reversalState"]
    streak = ai["streakAnalysis"]["currentStreak"]
    if streak <= -REVERSAL_THRESHOLD and not rev["active"]:
        rev["active"] = True
        rev["activatedAt"] = datetime.now().isoformat()
        rev["reversalCount"] += 1
    if rev["active"]:
        reversed_pred = "XIU" if prediction == "TAI" else "TAI"
        return reversed_pred, True, prediction
    return prediction, False, None


def get_adaptive_confidence_boost() -> int:
    recent_acc = AI_DATA["txmd5"].get("recentAccuracy", [])
    if len(recent_acc) < 10:
        return 0
    acc = sum(recent_acc) / len(recent_acc)
    if acc > 0.70: return 8
    if acc > 0.60: return 5
    if acc > 0.52: return 2
    if acc < 0.32: return -8
    if acc < 0.42: return -4
    return 0


# ⭐ KELLY CRITERION - tối ưu kích thước cược
def compute_kelly_multiplier() -> float:
    ai = AI_DATA["txmd5"]
    recent = ai.get("recentAccuracy", [])
    if len(recent) < 20:
        ai["kellyMultiplier"] = 1.0
        return 1.0
    p = sum(recent) / len(recent)
    if p <= 0.5:
        ai["kellyMultiplier"] = 0.5
        return 0.5
    b = 1.96  # net payout ~ +96% (sau phí 2%)
    kelly = (p * b - (1 - p)) / b
    mult = max(0.5, min(1.5, kelly * 2.5))
    ai["kellyMultiplier"] = round(mult, 2)
    return mult


def get_smart_prediction_adjustment(prediction: str, patterns: list) -> str:
    streak_info = AI_DATA["txmd5"]["streakAnalysis"]
    if streak_info["currentStreak"] <= -5:
        return "XIU" if prediction == "TAI" else "TAI"
    tai_score = 0.0
    xiu_score = 0.0
    for p in patterns:
        pid = p.get("patternId") or get_pattern_id_from_name(p.get("name", ""))
        if not pid: continue
        ensure_pattern_stats(pid)
        stats = AI_DATA["txmd5"]["patternStats"][pid]
        recent = stats.get("recentResults", [])
        if len(recent) >= 5:
            recent_acc = sum(recent) / len(recent)
            weight = get_pattern_weight(pid)
            if p.get("prediction") == "TAI":
                tai_score += recent_acc * weight
            elif p.get("prediction") == "XIU":
                xiu_score += recent_acc * weight
    if abs(tai_score - xiu_score) > 0.65:
        return "TAI" if tai_score > xiu_score else "XIU"
    return prediction


def normalize_history_records(raw_history):
    records = []
    for item in reversed(raw_history):
        if isinstance(item, dict):
            res = item.get("result")
            if res not in ("TAI", "XIU"): continue
            dices = item.get("dices")
            if not (isinstance(dices, (list, tuple)) and len(dices) == 3):
                dices = [4, 4, 3] if res == "TAI" else [2, 2, 3]
            point = item.get("point")
            if not isinstance(point, (int, float)):
                point = sum(dices)
            records.append({"Ket_qua": res, "Xuc_xac_1": int(dices[0]),
                            "Xuc_xac_2": int(dices[1]), "Xuc_xac_3": int(dices[2]),
                            "Tong": int(point)})
        elif item in ("TAI", "XIU"):
            dices = [4, 4, 3] if item == "TAI" else [2, 2, 3]
            records.append({"Ket_qua": item, "Xuc_xac_1": dices[0],
                            "Xuc_xac_2": dices[1], "Xuc_xac_3": dices[2], "Tong": sum(dices)})
    return records


# ==========================================
# ⭐ SIÊU VIP: CÁC PATTERN MỚI
# ==========================================
def analyze_multi_timeframe(results, data):
    """Đa khung thời gian: 5 / 10 / 20 / 50 phiên kết hợp trọng số."""
    out = []
    if len(results) < 20:
        return out
    timeframes = [(5, 0.15), (10, 0.25), (20, 0.35), (50, 0.25)]
    tai_s, xiu_s = 0.0, 0.0
    for n, w in timeframes:
        if len(results) >= n:
            recent = results[:n]
            t = recent.count("TAI")
            x = n - t
            if t / n > 0.62:      # lệch Tài -> nghiêng Xỉu (đảo)
                xiu_s += w * (t / n)
            elif x / n > 0.62:
                tai_s += w * (x / n)
            else:                  # cân bằng: theo xu hướng nhẹ
                tai_s += w * (t / n) * 0.5
                xiu_s += w * (x / n) * 0.5
    total = tai_s + xiu_s
    if total > 0.5:
        diff = abs(tai_s - xiu_s)
        if diff > 0.18:
            pred = "TAI" if tai_s > xiu_s else "XIU"
            w_mt = get_pattern_weight("multi_timeframe")
            out.append({
                "prediction": pred,
                "confidence": int(round(min(85, 70 + diff * 40) * w_mt)),
                "priority": 13,
                "name": f"Multi-Timeframe ({pred} score {max(tai_s, xiu_s):.2f})",
                "patternId": "multi_timeframe",
            })
    return out


def analyze_dice_correlation(data):
    """Tương quan xúc xắc: giá trị trung bình và mẫu lặp."""
    out = []
    if len(data) < 8:
        return out
    recent = data[:8]
    # đếm tần suất từng mặt
    faces = {i: 0 for i in range(1, 7)}
    for r in recent:
        for k in ("Xuc_xac_1", "Xuc_xac_2", "Xuc_xac_3"):
            v = r[k]
            if 1 <= v <= 6:
                faces[v] += 1
    # nếu 2 mặt cao chiếm ưu thế -> khả năng mặt khác xuất hiện
    top2 = sorted(faces.values(), reverse=True)[:2]
    if top2[0] + top2[1] >= 18:  # 24 mặt tổng cộng, 18+ = cực đoan
        avg_faces = sum(k * v for k, v in faces.items()) / max(1, sum(faces.values()))
        pred = "TAI" if avg_faces < 3.0 else "XIU"
        w = get_pattern_weight("dice_correlation")
        out.append({
            "prediction": pred,
            "confidence": int(round(73 * w)),
            "priority": 10,
            "name": f"Dice Correlation (avg {avg_faces:.2f} -> {pred})",
            "patternId": "dice_correlation",
        })
    return out


def analyze_session_momentum(results, data):
    """Momentum trên tổng điểm 5 ván, 10 ván và đảo chiều."""
    out = []
    if len(data) < 15:
        return out
    sums = [d["Tong"] for d in data[:15]]
    ma3 = sum(sums[:3]) / 3.0
    ma7 = sum(sums[:7]) / 7.0
    ma15 = sum(sums[:15]) / 15.0
    # momentum tăng tốc
    if ma3 > ma7 > ma15 + 0.8:
        w = get_pattern_weight("session_momentum")
        out.append({
            "prediction": "XIU",
            "confidence": int(round(74 * w)),
            "priority": 11,
            "name": f"Session Momentum Tăng ({ma3:.1f}>{ma7:.1f}>{ma15:.1f} -> Xỉu)",
            "patternId": "session_momentum",
        })
    elif ma3 < ma7 < ma15 - 0.8:
        w = get_pattern_weight("session_momentum")
        out.append({
            "prediction": "TAI",
            "confidence": int(round(74 * w)),
            "priority": 11,
            "name": f"Session Momentum Giảm ({ma3:.1f}<{ma7:.1f}<{ma15:.1f} -> Tài)",
            "patternId": "session_momentum",
        })
    return out


# ==========================================
# CÁC HÀM PHÂN TÍCH CŨ (giữ nguyên)
# ==========================================
def analyze_tong_phan_tich(data):
    if len(data) < 10: return None
    recent10 = data[:10]
    sums = [d["Tong"] for d in recent10]
    results = [d["Ket_qua"] for d in recent10]
    tai_count = results.count("TAI")
    xiu_count = len(results) - tai_count
    first5_sum = sum(sums[5:10]) / 5.0
    last5_sum = sum(sums[:5]) / 5.0
    sum_trend = last5_sum - first5_sum
    w = get_pattern_weight("tong_phan_tich")
    if sum_trend > 1.5:
        return {"prediction": "XIU", "confidence": int(round((75 + min(15, abs(sum_trend) * 3)) * w)),
                "priority": 15, "name": f"Tổng Phân Tích (Tổng tăng {sum_trend:.1f} -> Xỉu)", "patternId": "tong_phan_tich"}
    if sum_trend < -1.5:
        return {"prediction": "TAI", "confidence": int(round((75 + min(15, abs(sum_trend) * 3)) * w)),
                "priority": 15, "name": f"Tổng Phân Tích (Tổng giảm {abs(sum_trend):.1f} -> Tài)", "patternId": "tong_phan_tich"}
    if abs(tai_count - xiu_count) >= 3:
        lech = "TAI" if tai_count > xiu_count else "XIU"
        pred = "XIU" if lech == "TAI" else "TAI"
        return {"prediction": pred, "confidence": int(round((70 + abs(tai_count - xiu_count) * 3) * w)),
                "priority": 14, "name": f"Tổng Phân Tích (Lệch {abs(tai_count - xiu_count)} về {lech} -> {pred})", "patternId": "tong_phan_tich"}
    return None


def analyze_xu_huong_manh(results):
    if len(results) < 8: return None
    recent8 = results[:8]
    tai_count = recent8.count("TAI")
    w = get_pattern_weight("xu_huong_manh")
    if tai_count >= 6:
        return {"prediction": "XIU", "confidence": int(round((78 + tai_count * 2) * w)),
                "priority": 14, "name": f"Xu Hướng Mạnh ({tai_count}/8 Tài -> Đảo Xỉu)", "patternId": "xu_huong_manh"}
    if tai_count <= 2:
        return {"prediction": "TAI", "confidence": int(round((78 + (8 - tai_count) * 2) * w)),
                "priority": 14, "name": f"Xu Hướng Mạnh ({8 - tai_count}/8 Xỉu -> Đảo Tài)", "patternId": "xu_huong_manh"}
    return None


def analyze_dao_chieu(results):
    if len(results) < 5: return None
    recent5 = results[:5]
    for i in range(len(recent5) - 1):
        if recent5[i] == recent5[i + 1]:
            return None
    w = get_pattern_weight("dao_chieu")
    pred = "XIU" if recent5[0] == "TAI" else "TAI"
    return {"prediction": pred, "confidence": int(round(75 * w)),
            "priority": 13, "name": f"Đảo Chiều (5 ván xen kẽ -> {pred})", "patternId": "dao_chieu"}


def analyze_cau_bet(results):
    if len(results) < 3: return None
    streak_type = results[0]
    streak_len = 1
    for r in results[1:]:
        if r == streak_type: streak_len += 1
        else: break
    if streak_len >= 3:
        w = get_pattern_weight("cau_bet")
        should_break = streak_len >= 5
        conf = 84 if streak_len >= 7 else (75 if streak_len >= 5 else 68)
        opposite = "XIU" if streak_type == "TAI" else "TAI"
        return {"prediction": opposite if should_break else streak_type,
                "confidence": int(round(conf * w)), "priority": 10,
                "name": f"Cầu Bệt {streak_len} phiên {streak_type}", "patternId": "cau_bet"}
    return None


def analyze_cau_rong(results):
    if len(results) < 6: return None
    streak_len = 1
    for r in results[1:]:
        if r == results[0]: streak_len += 1
        else: break
    if streak_len >= 6:
        w = get_pattern_weight("cau_rong")
        pred = "XIU" if results[0] == "TAI" else "TAI"
        return {"prediction": pred, "confidence": int(round(min(88, 75 + streak_len) * w)),
                "priority": 12, "name": f"Cầu Rồng {streak_len} phiên (Bẻ mạnh)", "patternId": "cau_rong"}
    return None


def analyze_cau_dao_11(results):
    if len(results) < 4: return None
    alt_len = 1
    for i in range(1, min(len(results), 10)):
        if results[i] != results[i - 1]: alt_len += 1
        else: break
    if alt_len >= 4:
        w = get_pattern_weight("cau_dao_11")
        pred = "XIU" if results[0] == "TAI" else "TAI"
        return {"prediction": pred, "confidence": int(round(min(80, 65 + alt_len * 2) * w)),
                "priority": 9, "name": f"Cầu Đảo 1-1 ({alt_len} phiên)", "patternId": "cau_dao_11"}
    return None


def analyze_cau_22(results):
    if len(results) < 6: return None
    pair_count, i, pattern = 0, 0, []
    while i < len(results) - 1 and pair_count < 4:
        if results[i] == results[i + 1]:
            pattern.append(results[i]); pair_count += 1; i += 2
        else: break
    if pair_count >= 2 and all(pattern[j] != pattern[j - 1] for j in range(1, len(pattern))):
        w = get_pattern_weight("cau_22")
        pred = "XIU" if pattern[-1] == "TAI" else "TAI"
        return {"prediction": pred, "confidence": int(round(min(78, 65 + pair_count * 3) * w)),
                "priority": 8, "name": f"Cầu 2-2 ({pair_count} cặp)", "patternId": "cau_22"}
    return None


def analyze_cau_33(results):
    if len(results) < 6: return None
    tc, i, pattern = 0, 0, []
    while i < len(results) - 2:
        if results[i] == results[i + 1] == results[i + 2]:
            pattern.append(results[i]); tc += 1; i += 3
        else: break
    if tc >= 1:
        w = get_pattern_weight("cau_33")
        last_t = pattern[-1]
        pred = ("XIU" if last_t == "TAI" else "TAI") if (len(results) % 3 == 0) else last_t
        return {"prediction": pred, "confidence": int(round(min(80, 68 + tc * 4) * w)),
                "priority": 8, "name": f"Cầu 3-3 ({tc} bộ ba)", "patternId": "cau_33"}
    return None


def analyze_cau_44_55(results):
    out = []
    if len(results) >= 8:
        qc, i, pattern = 0, 0, []
        while i < len(results) - 3:
            if results[i] == results[i+1] == results[i+2] == results[i+3]:
                pattern.append(results[i]); qc += 1; i += 4
            else: break
        if qc >= 1:
            w = get_pattern_weight("cau_44")
            last_q = pattern[-1]
            pos = len(results) - (qc * 4)
            pred = ("XIU" if last_q == "TAI" else "TAI") if pos >= 3 else last_q
            out.append({"prediction": pred, "confidence": int(round(min(82, 68 + qc * 4) * w)),
                        "priority": 9, "name": f"Cầu 4-4 ({qc} bộ bốn)", "patternId": "cau_44"})
    if len(results) >= 10:
        qc, i, pattern = 0, 0, []
        while i < len(results) - 4:
            if results[i] == results[i+1] == results[i+2] == results[i+3] == results[i+4]:
                pattern.append(results[i]); qc += 1; i += 5
            else: break
        if qc >= 1:
            w = get_pattern_weight("cau_55")
            last_q = pattern[-1]
            pos = len(results) - (qc * 5)
            pred = ("XIU" if last_q == "TAI" else "TAI") if pos >= 4 else last_q
            out.append({"prediction": pred, "confidence": int(round(min(84, 70 + qc * 4) * w)),
                        "priority": 9, "name": f"Cầu 5-5 ({qc} bộ năm)", "patternId": "cau_55"})
    return out


def analyze_symmetry_and_special_bridges(results):
    out = []
    if len(results) >= 4:
        p = results[:4]
        if p[0] != p[1] and p[1] == p[2] and p[2] != p[3] and p[0] == p[3]:
            out.append({"prediction": p[0], "confidence": int(round(72 * get_pattern_weight("cau_121"))),
                        "priority": 7, "name": "Cầu 1-2-1", "patternId": "cau_121"})
    if len(results) >= 5:
        p = results[:5]
        if p[0] == p[1] and p[1] != p[2] and p[2] == p[3] and p[3] != p[4] and p[0] != p[2]:
            out.append({"prediction": "XIU" if p[0] == "TAI" else "TAI",
                        "confidence": int(round(72 * get_pattern_weight("cau_212"))),
                        "priority": 8, "name": "Cầu 2-1-2", "patternId": "cau_212"})
    if len(results) >= 6:
        first, two, three = results[5], results[3:5], results[:3]
        if two[0] == two[1] != first and len(set(three)) == 1 and three[0] != two[0]:
            out.append({"prediction": first, "confidence": int(round(74 * get_pattern_weight("cau_123"))),
                        "priority": 7, "name": "Cầu 1-2-3", "patternId": "cau_123"})
        first3, next2, last1 = results[3:6], results[1:3], results[0]
        if len(set(first3)) == 1 and len(set(next2)) == 1 and first3[0] != next2[0] and last1 != next2[0]:
            out.append({"prediction": next2[0], "confidence": int(round(75 * get_pattern_weight("cau_321"))),
                        "priority": 7, "name": "Cầu 3-2-1", "patternId": "cau_321"})
        p = results[:6]
        if p[0] != p[1] and p[1] == p[2] == p[3] and p[3] != p[4] and p[4] == p[5]:
            out.append({"prediction": p[0], "confidence": int(round(73 * get_pattern_weight("cau_1221"))),
                        "priority": 8, "name": "Cầu 1-2-2-1", "patternId": "cau_1221"})
        if p[0] == p[1] and p[1] != p[2] and p[2] == p[3] and p[3] != p[4] and p[4] == p[5]:
            out.append({"prediction": p[0], "confidence": int(round(73 * get_pattern_weight("cau_2112"))),
                        "priority": 8, "name": "Cầu 2-1-1-2", "patternId": "cau_2112"})
    if len(results) >= 4:
        last4 = results[:4]; tc = last4.count("TAI")
        w = get_pattern_weight("cau_3van1")
        if tc == 3:
            out.append({"prediction": "XIU", "confidence": int(round(69 * w)),
                        "priority": 6, "name": "Cầu 3 Ván 1 (3T-1X) -> Xỉu", "patternId": "cau_3van1"})
        elif tc == 1:
            out.append({"prediction": "TAI", "confidence": int(round(69 * w)),
                        "priority": 6, "name": "Cầu 3 Ván 1 (3X-1T) -> Tài", "patternId": "cau_3van1"})
    if len(results) >= 5:
        last5 = results[:5]; tai5 = last5.count("TAI")
        w = get_pattern_weight("cau_nhip_nghieng")
        if tai5 >= 4:
            out.append({"prediction": "TAI", "confidence": int(round(70 * w)),
                        "priority": 7, "name": f"Cầu Nhịp Nghiêng ({tai5}/5 Tài)", "patternId": "cau_nhip_nghieng"})
        elif tai5 <= 1:
            out.append({"prediction": "XIU", "confidence": int(round(70 * w)),
                        "priority": 7, "name": f"Cầu Nhịp Nghiêng ({5-tai5}/5 Xỉu)", "patternId": "cau_nhip_nghieng"})
    if len(results) >= 6:
        skip = [results[i] for i in range(0, min(len(results), 12), 2)]
        if len(skip) >= 3:
            w = get_pattern_weight("cau_nhay_coc")
            if len(set(skip[:3])) == 1:
                out.append({"prediction": skip[0], "confidence": int(round(68 * w)),
                            "priority": 6, "name": "Cầu Nhảy Cóc", "patternId": "cau_nhay_coc"})
            elif skip[0] != skip[1] and skip[1] != skip[2]:
                out.append({"prediction": "XIU" if skip[0] == "TAI" else "TAI",
                            "confidence": int(round(67 * w)),
                            "priority": 6, "name": "Cầu Nhảy Cóc Đảo", "patternId": "cau_nhay_coc"})
    if len(results) >= 8:
        zz = 0
        for i in range(len(results) - 2):
            if results[i] != results[i+1] and results[i+1] != results[i+2] and results[i] == results[i+2]:
                zz += 1
            else: break
        if zz >= 3:
            out.append({"prediction": "XIU" if results[0] == "TAI" else "TAI",
                        "confidence": int(round(min(78, 66 + zz * 2) * get_pattern_weight("cau_ziczac"))),
                        "priority": 8, "name": f"Cầu Ziczac ({zz} nhịp)", "patternId": "cau_ziczac"})
    if len(results) >= 4:
        pairs, i = 0, 0
        while i < len(results) - 1:
            if results[i] == results[i+1]: pairs += 1; i += 2
            else: break
        if pairs >= 2:
            w = get_pattern_weight("cau_doi")
            alt_pairs = results[0] != results[2]
            pred = ("XIU" if results[0] == "TAI" else "TAI") if alt_pairs else results[0]
            out.append({"prediction": pred, "confidence": int(round(min(76, 65 + pairs * 3) * w)),
                        "priority": 8, "name": f"Cầu Đôi {'Đảo' if alt_pairs else 'Bệt'} ({pairs} cặp)", "patternId": "cau_doi"})
    if len(results) >= 6:
        for gap_size in (2, 3):
            step = gap_size + 1
            ref = results[0]
            idxs = list(range(0, min(len(results), 12), step))
            if len(idxs) >= 2 and all(results[idx] == ref for idx in idxs):
                w = get_pattern_weight("cau_gap")
                out.append({"prediction": ref, "confidence": int(round(69 * w)),
                            "priority": 7, "name": f"Cầu Gấp {step} (mỗi {step} phiên)", "patternId": "cau_gap"})
                break
    if len(results) >= 12:
        for cyc in range(2, 7):
            pat = results[:cyc]
            limit = min(cyc * 3, len(results))
            if all(results[i] == pat[i % cyc] for i in range(cyc, limit)):
                out.append({"prediction": pat[len(results) % cyc],
                            "confidence": int(round(71 * get_pattern_weight("cau_chu_ky"))),
                            "priority": 7, "name": f"Cầu Chu Kỳ {cyc}", "patternId": "cau_chu_ky"})
                break
    if len(results) >= 8:
        bet = analyze_cau_bet(results)
        if bet and "Bệt" in bet["name"]:
            s_len = 1
            for r in results[1:]:
                if r == results[0]: s_len += 1
                else: break
            if s_len >= 4 and (s_len + 4) <= len(results):
                prev_slice = results[s_len:s_len + 4]
                if len(set(prev_slice)) == 1 and prev_slice[0] != results[0]:
                    w = get_pattern_weight("cau_be_cau")
                    out.append({"prediction": "XIU" if results[0] == "TAI" else "TAI",
                                "confidence": int(round(76 * w)), "priority": 8,
                                "name": "Cầu Bẻ Cầu", "patternId": "cau_be_cau"})
    return out


def analyze_break_and_trend_patterns(results, data):
    out = []
    if len(results) >= 10:
        w = get_pattern_weight("smart_bet")
        last5, prev5 = results[:5], results[5:10]
        t_last5, t_prev5 = last5.count("TAI"), prev5.count("TAI")
        if (t_last5 >= 4 and t_prev5 <= 1) or (t_last5 <= 1 and t_prev5 >= 4):
            dom = "TAI" if t_last5 >= 4 else "XIU"
            pred = "XIU" if dom == "TAI" else "TAI"
            out.append({"prediction": pred, "confidence": int(round(78 * w)),
                        "priority": 10, "name": f"Đảo Xu Hướng ({t_last5}T-{5-t_last5}X -> {t_prev5}T-{5-t_prev5}X)",
                        "patternId": "smart_bet"})
        t10 = results[:10].count("TAI")
        if t10 >= 8 or t10 <= 2:
            dom = "TAI" if t10 >= 8 else "XIU"
            pred = "XIU" if dom == "TAI" else "TAI"
            out.append({"prediction": pred, "confidence": int(round(81 * w)),
                        "priority": 10, "name": f"Xu Hướng Cực ({t10}T-{10-t10}X) -> Đảo", "patternId": "smart_bet"})
    if len(results) >= 5:
        s_len = 1
        for r in results[1:]:
            if r == results[0]: s_len += 1
            else: break
        if s_len >= 5:
            pred = "XIU" if results[0] == "TAI" else "TAI"
            w_bs = get_pattern_weight("break_streak")
            out.append({"prediction": pred, "confidence": int(round(min(84, 70 + s_len) * w_bs)),
                        "priority": 11, "name": f"Bẻ Chuỗi {s_len} ({results[0]} -> {pred})", "patternId": "break_streak"})
            if len(data) >= 2:
                sum_diff = abs(data[0]["Tong"] - data[1]["Tong"])
                if sum_diff >= 5 or s_len >= 7:
                    w_bp = get_pattern_weight("break_pattern")
                    out.append({"prediction": pred, "confidence": int(round(min(86, 75 + s_len) * w_bp)),
                                "priority": 12, "name": f"Cầu Liên Tục {s_len} (Biến động {sum_diff} -> Bẻ)", "patternId": "break_pattern"})
    if len(results) >= 6:
        alt_c = 0
        for i in range(len(results) - 1):
            if results[i] != results[i+1]: alt_c += 1
            else: break
        if alt_c >= 6:
            w = get_pattern_weight("alternating_break")
            pred = "XIU" if results[0] == "TAI" else "TAI"
            out.append({"prediction": pred, "confidence": int(round(min(82, 68 + alt_c) * w)),
                        "priority": 8, "name": f"Bẻ Đảo {alt_c} phiên -> {pred}", "patternId": "alternating_break"})
    if len(results) >= 8:
        p_ok = [results[k] == results[k+1] for k in range(0, 8, 2)]
        if all(p_ok):
            w = get_pattern_weight("double_pair_break")
            p_types = [results[0], results[2], results[4], results[6]]
            if len(set(p_types)) == 1:
                pred = "XIU" if p_types[0] == "TAI" else "TAI"
                out.append({"prediction": pred, "confidence": int(round(82 * w)),
                            "priority": 10, "name": f"4 Cặp Cùng {p_types[0]} -> Bẻ {pred}", "patternId": "double_pair_break"})
            elif p_types[0] != p_types[1] and p_types[1] != p_types[2] and p_types[2] != p_types[3]:
                pred = "XIU" if results[0] == "TAI" else "TAI"
                out.append({"prediction": pred, "confidence": int(round(77 * w)),
                            "priority": 10, "name": f"Cặp Đảo Xen Kẽ -> Bẻ {pred}", "patternId": "double_pair_break"})
    if len(results) >= 9:
        t_ok = [results[k] == results[k+1] == results[k+2] for k in range(0, 9, 3)]
        if all(t_ok):
            w = get_pattern_weight("triple_pattern")
            t_types = [results[0], results[3], results[6]]
            if len(set(t_types)) == 1:
                pred = "XIU" if t_types[0] == "TAI" else "TAI"
                out.append({"prediction": pred, "confidence": int(round(85 * w)),
                            "priority": 11, "name": f"3 Bộ Ba Cùng {t_types[0]} -> Bẻ {pred}", "patternId": "triple_pattern"})
            elif t_types[0] != t_types[1] and t_types[1] != t_types[2]:
                out.append({"prediction": t_types[0], "confidence": int(round(79 * w)),
                            "priority": 11, "name": f"Bộ Ba Đảo -> Theo {t_types[0]}", "patternId": "triple_pattern"})
    return out


def analyze_dice_and_math_models(results, data):
    out = []
    if len(data) >= 3:
        cur, prev = data[0], data[1]
        cur_d = [cur["Xuc_xac_1"], cur["Xuc_xac_2"], cur["Xuc_xac_3"]]
        prev_d = [prev["Xuc_xac_1"], prev["Xuc_xac_2"], prev["Xuc_xac_3"]]
        dirs = ["up" if cur_d[i] > prev_d[i] else ("down" if cur_d[i] < prev_d[i] else "same") for i in range(3)]
        up_c, down_c, same_c = dirs.count("up"), dirs.count("down"), dirs.count("same")
        prev_res = prev["Ket_qua"]
        w_dg = get_pattern_weight("day_gay")
        if same_c == 2 and up_c == 1:
            sv = [cur_d[i] for i, d in enumerate(dirs) if d == "same"]
            if len(sv) == 2 and sv[0] == sv[1]:
                out.append({"prediction": "XIU", "confidence": int(round(78 * w_dg)),
                            "priority": 13, "name": f"Dây Gãy (2 dây {sv[0]}-{sv[1]} + 1 lên -> Xỉu)", "patternId": "day_gay"})
        elif same_c == 2 and down_c == 1:
            sv = [cur_d[i] for i, d in enumerate(dirs) if d == "same"]
            if len(sv) == 2 and sv[0] == sv[1]:
                out.append({"prediction": "TAI", "confidence": int(round(78 * w_dg)),
                            "priority": 13, "name": f"Dây Gãy (2 dây {sv[0]}-{sv[1]} + 1 xuống -> Tài)", "patternId": "day_gay"})
        elif up_c == 2 and down_c == 1:
            out.append({"prediction": "XIU", "confidence": int(round(76 * w_dg)),
                        "priority": 13, "name": "Dây Gãy (2 lên 1 xuống -> Xỉu)", "patternId": "day_gay"})
        elif down_c == 2 and up_c == 1:
            out.append({"prediction": "TAI", "confidence": int(round(76 * w_dg)),
                        "priority": 13, "name": "Dây Gãy (2 xuống 1 lên -> Tài)", "patternId": "day_gay"})
        w_dt = get_pattern_weight("dice_trend_line")
        if len(set(cur_d)) == 1:
            pred = "XIU" if cur_d[0] >= 4 else "TAI"
            out.append({"prediction": pred, "confidence": int(round(77 * w_dt)),
                        "priority": 11, "name": f"Biểu Đồ Đường (3 xúc xắc {cur_d[0]} -> {pred})", "patternId": "dice_trend_line"})
        elif len(set(cur_d)) < 3:
            pred = "XIU" if prev_res == "TAI" else "TAI"
            out.append({"prediction": pred, "confidence": int(round(73 * w_dt)),
                        "priority": 11, "name": f"Biểu Đồ Đường (2 xúc xắc giống - Bẻ {prev_res})", "patternId": "dice_trend_line"})
        elif up_c == 1 and down_c == 2:
            out.append({"prediction": "TAI", "confidence": int(round(75 * w_dt)),
                        "priority": 11, "name": "Biểu Đồ Đường (1 lên 2 xuống -> Tài)", "patternId": "dice_trend_line"})
        elif up_c == 2 and down_c == 1:
            out.append({"prediction": "XIU", "confidence": int(round(75 * w_dt)),
                        "priority": 11, "name": "Biểu Đồ Đường (2 lên 1 xuống -> Xỉu)", "patternId": "dice_trend_line"})
    if len(results) >= 20:
        trans = {"TAI->TAI": 0, "TAI->XIU": 0, "XIU->TAI": 0, "XIU->XIU": 0}
        for i in range(len(results) - 1):
            trans[f"{results[i+1]}->{results[i]}"] += 1
        tm = AI_DATA["txmd5"].setdefault("transitionMatrix", dict(trans))
        for k, v in trans.items():
            tm[k] = round(float(tm.get(k, 0.0)) * 0.9 + v * 0.1, 3)
        cur_r = results[0]
        w_mk = get_pattern_weight("markov_chain")
        if cur_r == "TAI":
            tot = trans["TAI->TAI"] + trans["TAI->XIU"]
            if tot > 0:
                prob = trans["TAI->TAI"] / tot
                if abs(prob - 0.5) > 0.1:
                    pred = "TAI" if prob > 0.55 else "XIU"
                    out.append({"prediction": pred, "confidence": int(round(min(82, abs(prob-0.5)*45 + 66) * w_mk)),
                                "priority": 12, "name": f"Markov Chain (TAI -> {pred}: {prob*100:.0f}%)", "patternId": "markov_chain"})
        else:
            tot = trans["XIU->TAI"] + trans["XIU->XIU"]
            if tot > 0:
                prob = trans["XIU->XIU"] / tot
                if abs(prob - 0.5) > 0.1:
                    pred = "XIU" if prob > 0.55 else "TAI"
                    out.append({"prediction": pred, "confidence": int(round(min(82, abs(prob-0.5)*45 + 66) * w_mk)),
                                "priority": 12, "name": f"Markov Chain (XIU -> {pred}: {prob*100:.0f}%)", "patternId": "markov_chain"})
    if len(data) >= 20:
        sums = [d["Tong"] for d in data[:20]]
        ma5 = sum(sums[:5]) / 5.0; ma10 = sum(sums[:10]) / 10.0; ma20 = sum(sums) / 20.0
        short_drift = ma5 - ma10; long_drift = ma10 - ma20; total_drift = ma5 - ma20
        w_ma = get_pattern_weight("moving_avg_drift")
        if abs(short_drift) > 1.5 and abs(long_drift) > 1.0 and short_drift * long_drift > 0:
            pred = "TAI" if short_drift > 0 else "XIU"
            out.append({"prediction": pred, "confidence": int(round(76 * w_ma)),
                        "priority": 11, "name": f"MA Drift Mạnh (MA5:{ma5:.1f} MA10:{ma10:.1f} -> {pred})", "patternId": "moving_avg_drift"})
        elif abs(total_drift) > 2.0:
            pred = "XIU" if total_drift > 0 else "TAI"
            out.append({"prediction": pred, "confidence": int(round(74 * w_ma)),
                        "priority": 11, "name": f"MA Đảo Chiều (Drift:{total_drift:.1f} -> {pred})", "patternId": "moving_avg_drift"})
    if len(data) >= 15:
        avg_s = sum(d["Tong"] for d in data[:15]) / 15.0
        dev = avg_s - 10.5
        w_sp = get_pattern_weight("sum_pressure")
        if abs(dev) > 1.5:
            pred = "XIU" if dev > 0 else "TAI"
            out.append({"prediction": pred, "confidence": int(round(min(80, abs(dev)*6 + 68) * w_sp)),
                        "priority": 11, "name": f"Áp Lực Tổng (Avg:{avg_s:.1f} vs 10.5 -> {pred})", "patternId": "sum_pressure"})
        recent_sums = [d["Tong"] for d in data[:15]]
        if sum(1 for s in recent_sums if s >= 14) >= 4:
            out.append({"prediction": "XIU", "confidence": int(round(75 * w_sp)),
                        "priority": 11, "name": "Áp Lực Cực Cao -> Xỉu", "patternId": "sum_pressure"})
        elif sum(1 for s in recent_sums if s <= 7) >= 4:
            out.append({"prediction": "TAI", "confidence": int(round(75 * w_sp)),
                        "priority": 11, "name": "Áp Lực Cực Thấp -> Tài", "patternId": "sum_pressure"})
    if len(data) >= 10:
        sums = [d["Tong"] for d in data[:10]]
        changes = [abs(sums[i] - sums[i+1]) for i in range(len(sums) - 1)]
        avg_chg = sum(changes) / len(changes); max_chg = max(changes)
        w_vol = get_pattern_weight("volatility")
        if avg_chg > 4.0 and max_chg >= 7:
            pred = "XIU" if data[0]["Ket_qua"] == "TAI" else "TAI"
            out.append({"prediction": pred, "confidence": int(round(74 * w_vol)),
                        "priority": 10, "name": f"Biến Động Cao (Avg:{avg_chg:.1f} -> Bẻ)", "patternId": "volatility"})
        avg5 = sum(d["Tong"] for d in data[:5]) / 5.0
        prev5 = sum(d["Tong"] for d in data[5:10]) / 5.0
        diff = avg5 - prev5
        if abs(diff) >= 2.0:
            w_m = get_pattern_weight("momentum")
            pred = "XIU" if diff > 0 else "TAI"
            out.append({"prediction": pred, "confidence": int(round(74 * w_m)),
                        "priority": 9, "name": f"Momentum ({avg5:.1f} vs {prev5:.1f} -> {pred})", "patternId": "momentum"})
    if len(data) >= 20:
        sums20 = [d["Tong"] for d in data[:20]]
        res_high, sup_low = max(sums20), min(sums20)
        cur_sum = data[0]["Tong"]
        w_rs = get_pattern_weight("resistance_support")
        if (res_high - cur_sum) <= 2 and (res_high - cur_sum) < (cur_sum - sup_low):
            out.append({"prediction": "XIU", "confidence": int(round(72 * w_rs)),
                        "priority": 10, "name": f"Gần Kháng Cự ({cur_sum}/{res_high} -> Xỉu)", "patternId": "resistance_support"})
        elif (cur_sum - sup_low) <= 2 and (cur_sum - sup_low) < (res_high - cur_sum):
            out.append({"prediction": "TAI", "confidence": int(round(72 * w_rs)),
                        "priority": 10, "name": f"Gần Hỗ Trợ ({cur_sum}/{sup_low} -> Tài)", "patternId": "resistance_support"})
    if len(data) >= 12:
        waves = []; cur_w = {"type": results[0], "count": 1}
        for r in results[1:12]:
            if r == cur_w["type"]: cur_w["count"] += 1
            else: waves.append(cur_w); cur_w = {"type": r, "count": 1}
        waves.append(cur_w)
        w_wv = get_pattern_weight("wave")
        if len(waves) >= 4:
            lens = [w["count"] for w in waves[:4]]
            if all(lens[i] >= lens[i-1] for i in range(1, 4)) and lens[0] < lens[3]:
                pred = "XIU" if waves[0]["type"] == "TAI" else "TAI"
                out.append({"prediction": pred, "confidence": int(round(74 * w_wv)),
                            "priority": 8, "name": f"Sóng Mở Rộng -> Bẻ {pred}", "patternId": "wave"})
        if len(waves) >= 3:
            avg_w = sum(w["count"] for w in waves[:3]) / 3.0
            if waves[0]["count"] > avg_w * 1.5:
                pred = "XIU" if waves[0]["type"] == "TAI" else "TAI"
                out.append({"prediction": pred, "confidence": int(round(73 * w_wv)),
                            "priority": 8, "name": f"Đỉnh Sóng ({waves[0]['count']} > {avg_w:.1f})", "patternId": "wave"})
    if len(data) >= 13:
        fib_pos = [p for p in [1, 2, 3, 5, 8, 13, 21] if p <= len(data)]
        f_res = [data[p-1]["Ket_qua"] for p in fib_pos]
        t_f, x_f = f_res.count("TAI"), len(f_res) - f_res.count("TAI")
        if max(t_f, x_f) >= 5:
            w_fb = get_pattern_weight("fibonacci")
            dom = "TAI" if t_f > x_f else "XIU"
            out.append({"prediction": dom, "confidence": int(round(72 * w_fb)),
                        "priority": 8, "name": f"Fibonacci ({t_f}T-{x_f}X -> {dom})", "patternId": "fibonacci"})
        if min(t_f, x_f) > 0:
            ratio = max(t_f, x_f) / min(t_f, x_f)
            if 1.6 <= ratio <= 1.7:
                w_gr = get_pattern_weight("golden_ratio")
                dom = "TAI" if t_f > x_f else "XIU"
                out.append({"prediction": dom, "confidence": int(round(73 * w_gr)),
                            "priority": 9, "name": f"Tỷ Lệ Vàng ({ratio:.2f})", "patternId": "golden_ratio"})
    win50 = data[:50]
    if win50:
        tai50 = sum(1 for d in win50 if d["Ket_qua"] == "TAI")
        imbalance = abs(tai50 - (len(win50) - tai50)) / len(win50)
        if imbalance > 0.16:
            w_ds = get_pattern_weight("distribution")
            minority = "XIU" if (tai50 / len(win50)) >= 0.5 else "TAI"
            out.append({"prediction": minority, "confidence": int(round(67 * w_ds)),
                        "priority": 5, "name": f"Phân bố lệch ({tai50}/{len(win50)} Tài)", "patternId": "distribution"})
    return out


# ==========================================
# ⭐ SIÊU VIP: PREDICTION ENGINE
# ==========================================
def run_prediction_engine():
    with STATE_LOCK:
        records = normalize_history_records(GLOBAL_HISTORY)
    if len(records) < 10:
        return None
    last50 = records[:50]
    results = [d["Ket_qua"] for d in last50]

    candidates = []
    for fn in (
        lambda: analyze_tong_phan_tich(last50),
        lambda: analyze_xu_huong_manh(results),
        lambda: analyze_dao_chieu(results),
        lambda: analyze_cau_rong(results),
        lambda: analyze_cau_bet(results),
        lambda: analyze_cau_dao_11(results),
        lambda: analyze_cau_22(results),
        lambda: analyze_cau_33(results),
    ):
        res = fn()
        if res: candidates.append(res)

    candidates.extend(analyze_cau_44_55(results))
    candidates.extend(analyze_symmetry_and_special_bridges(results))
    candidates.extend(analyze_break_and_trend_patterns(results, last50))
    candidates.extend(analyze_dice_and_math_models(results, last50))
    # ⭐ Bổ sung các bộ phân tích siêu VIP
    candidates.extend(analyze_multi_timeframe(results, last50))
    candidates.extend(analyze_dice_correlation(last50))
    candidates.extend(analyze_session_momentum(results, last50))

    if not candidates:
        w_tn = get_pattern_weight("cau_tu_nhien")
        tai10 = results[:10].count("TAI"); xiu10 = len(results[:10]) - tai10
        pred = "TAI" if tai10 >= xiu10 else "XIU"
        candidates.append({"prediction": pred, "confidence": int(round(62 * w_tn)), "priority": 1,
                           "name": f"Cầu Tự Nhiên ({tai10}T-{xiu10}X)", "patternId": "cau_tu_nhien"})

    candidates.sort(key=lambda x: (-x["priority"], -x["confidence"]))

    tai_votes = [c for c in candidates if c["prediction"] == "TAI"]
    xiu_votes = [c for c in candidates if c["prediction"] == "XIU"]

    # ⭐ VOTE có hiệu chỉnh theo pattern accuracy gần đây
    def weighted_score(votes, side):
        s = 0.0
        for v in votes:
            pid = v.get("patternId") or get_pattern_id_from_name(v.get("name", ""))
            w = 1.0
            if pid:
                ensure_pattern_stats(pid)
                st = AI_DATA["txmd5"]["patternStats"][pid]
                rec = st.get("recentResults", [])
                if len(rec) >= 5:
                    w = sum(rec) / len(rec)
                else:
                    w = 0.55
            s += v["confidence"] * v["priority"] * (0.5 + w)
        return s

    tai_score = weighted_score(tai_votes, "TAI")
    xiu_score = weighted_score(xiu_votes, "XIU")

    streak = AI_DATA["txmd5"]["streakAnalysis"]["currentStreak"]
    if streak <= -3:
        if tai_score > xiu_score: xiu_score *= 1.25
        else: tai_score *= 1.25

    if tai_score == xiu_score:
        if len(tai_votes) != len(xiu_votes):
            final_pred = "TAI" if len(tai_votes) > len(xiu_votes) else "XIU"
        else:
            final_pred = "XIU" if results[:5].count("TAI") >= 3 else "TAI"
    else:
        final_pred = "TAI" if tai_score > xiu_score else "XIU"

    final_pred = get_smart_prediction_adjustment(final_pred, candidates)

    base_conf = 64.0
    for top_c in candidates[:3]:
        if top_c["prediction"] == final_pred:
            base_conf += max(0.0, (top_c["confidence"] - 65) * 0.25)

    same_side_count = len(tai_votes) if final_pred == "TAI" else len(xiu_votes)
    agreement_ratio = same_side_count / max(1, len(candidates))
    base_conf += agreement_ratio * 10.0
    base_conf += get_adaptive_confidence_boost()

    # ⭐ Kelly multiplier làm tăng/giảm tự tin khi AI đang nóng/lạnh
    kelly = compute_kelly_multiplier()
    base_conf *= (0.9 + kelly * 0.1)

    final_conf = int(round(max(60, min(94, base_conf))))
    output_pred, is_reversed, orig_pred = apply_auto_reversal(final_pred)

    top_names = [c["name"] for c in candidates[:3]]
    if is_reversed:
        top_names.insert(0, f"Auto-Reversal ({orig_pred} -> {output_pred})")

    ai = AI_DATA["txmd5"]
    tot_p, cor_p = ai["totalPredictions"], ai["correctPredictions"]
    wr_str = f"{(cor_p / tot_p * 100):.1f}%" if tot_p > 0 else "N/A"

    LATEST_AI_REPORT.update({
        "prediction": output_pred, "confidence": final_conf, "top_patterns": top_names,
        "reversed": is_reversed, "winrate": wr_str,
        "streak": ai["streakAnalysis"]["currentStreak"], "kelly": kelly,
    })

    return {"prediction": output_pred, "confidence": final_conf,
            "patterns": top_names, "reversed": is_reversed, "kelly": kelly}


def record_ai_prediction(session_id, prediction: str, confidence: int, patterns: list):
    with STATE_LOCK:
        ai = AI_DATA["txmd5"]
        rec = {"session_id": str(session_id), "prediction": prediction, "confidence": confidence,
               "patterns": patterns, "timestamp": datetime.now().isoformat(),
               "verified": False, "actual": None, "isCorrect": None}
        ai["predictions"].insert(0, rec)
        ai["totalPredictions"] += 1
        if len(ai["predictions"]) > 500:
            ai["predictions"] = ai["predictions"][:500]
        save_ai_data()


def update_algorithm(actual_result: str, chat_id: int = None, session_id=None):
    if actual_result not in ("TAI", "XIU"): return
    with STATE_LOCK:
        ai = AI_DATA["txmd5"]
        target = None
        for pred in ai["predictions"]:
            if not pred.get("verified"):
                if session_id is None or str(pred.get("session_id")) == str(session_id):
                    target = pred; break
        if target is None:
            for pred in ai["predictions"]:
                if not pred.get("verified"): target = pred; break
        if not target: return
        target["verified"] = True
        target["actual"] = actual_result
        is_correct = target["prediction"] == actual_result
        target["isCorrect"] = is_correct
        streak = ai["streakAnalysis"]
        if is_correct:
            ai["correctPredictions"] += 1
            streak["wins"] += 1
            streak["currentStreak"] = (streak["currentStreak"] + 1) if streak["currentStreak"] >= 0 else 1
            if streak["currentStreak"] > streak["bestStreak"]:
                streak["bestStreak"] = streak["currentStreak"]
        else:
            streak["losses"] += 1
            streak["currentStreak"] = (streak["currentStreak"] - 1) if streak["currentStreak"] <= 0 else -1
            if streak["currentStreak"] < streak["worstStreak"]:
                streak["worstStreak"] = streak["currentStreak"]
        update_reversal_state(is_correct)
        rec_acc = ai.setdefault("recentAccuracy", [])
        rec_acc.append(1 if is_correct else 0)
        if len(rec_acc) > 50: rec_acc.pop(0)
        for p_name in target.get("patterns", []):
            pid = get_pattern_id_from_name(p_name)
            if pid: update_pattern_performance(pid, is_correct)
        ai["lastUpdate"] = datetime.now().isoformat()
        save_ai_data()


# ==========================================
# API LOGIN
# ==========================================
def md5_hash(text: str) -> str:
    return hashlib.md5(text.encode("utf-8")).hexdigest()


def login_and_get_token(username: str, password: str) -> dict:
    pw_md5 = md5_hash(password)
    url = f"https://apifo88daigia.tele68.com/api?c=3&un={username}&pw={pw_md5}&cp=R&cl=R&pf=web&at="
    try:
        r = requests.get(url, timeout=12); r.raise_for_status(); data = r.json()
        if not data.get("success"):
            return {"_error": f"Lỗi Game: {str(data.get('message', 'Sai thông tin'))}"}
        session_key = data["sessionKey"]
        session_key += "=" * ((4 - len(session_key) % 4) % 4)
        session_data = json.loads(base64.b64decode(session_key).decode("utf-8"))
        nickname = session_data.get("nickname") or session_data.get("nickName")
        access_token = data["accessToken"]
        r2 = requests.post(
            "https://wlb.tele68.com/v1/lobby/auth/login?cp=R&cl=R&pf=web&at=",
            headers={"authority": "wlb.tele68.com", "content-type": "application/json"},
            json={"nickName": nickname, "accessToken": access_token}, timeout=12)
        lobby = r2.json()
        token = lobby.get("token")
        if not token: return {"_error": "Lobby không trả về JWT token."}
        return {"token": token, "nickname": nickname,
                "money": lobby.get("remoteLoginResp", {}).get("money", 0)}
    except Exception as e:
        return {"_error": f"Lỗi kết nối: {e}"}


# ==========================================
# STATE + ACCOUNT REGISTRY
# ==========================================
def init_user_state(chat_id, nickname=None):
    if chat_id not in user_states:
        user_states[chat_id] = {
            "nickname": nickname or f"user_{chat_id}",
            "profit_loss": 0, "auto_bet_enabled": False, "x2_mode": False,
            "base_bet_amount": 10000, "current_bet": 10000, "target_profit": None,
            "current_prediction": None, "current_confidence": 0, "current_patterns": [],
            "waiting_for_result": False, "has_bet_this_session": False,
            "session_id": None, "balance": 0, "total_wins": 0, "total_losses": 0,
            "win_streak": 0, "loss_streak": 0, "max_win_streak": 0, "max_loss_streak": 0,
            "total_bet_amount": 0, "total_fee": 0, "total_profit_win": 0, "total_loss_amount": 0,
            "start_time": time.time(),
        }
    if nickname:
        user_states[chat_id]["nickname"] = nickname


def register_account(chat_id, nickname, balance):
    with REGISTRY_LOCK:
        existing = ACCOUNT_REGISTRY.get(chat_id, {})
        ACCOUNT_REGISTRY[chat_id] = {
            "nickname": nickname,
            "balance": balance,
            "joined_at": existing.get("joined_at") or datetime.now().isoformat(),
            "last_seen": datetime.now().isoformat(),
            "auto_bet": existing.get("auto_bet", False),
            "websocket": chat_id in active_sockets,
            "chat_id": chat_id,
        }
        save_accounts()


def sync_registry_from_states():
    with REGISTRY_LOCK:
        for cid, st in user_states.items():
            if cid not in ACCOUNT_REGISTRY:
                ACCOUNT_REGISTRY[cid] = {
                    "nickname": st.get("nickname"),
                    "balance": st.get("balance", 0),
                    "joined_at": datetime.now().isoformat(),
                    "last_seen": datetime.now().isoformat(),
                    "auto_bet": st.get("auto_bet_enabled", False),
                    "websocket": cid in active_sockets,
                    "chat_id": cid,
                }
            else:
                ACCOUNT_REGISTRY[cid]["balance"] = st.get("balance", ACCOUNT_REGISTRY[cid].get("balance", 0))
                ACCOUNT_REGISTRY[cid]["auto_bet"] = st.get("auto_bet_enabled", False)
                ACCOUNT_REGISTRY[cid]["websocket"] = cid in active_sockets
                ACCOUNT_REGISTRY[cid]["last_seen"] = datetime.now().isoformat()
                ACCOUNT_REGISTRY[cid]["nickname"] = st.get("nickname", ACCOUNT_REGISTRY[cid].get("nickname"))


def is_vip(chat_id):
    return chat_id in vip_users


def format_money(n):
    return f"{int(n):,}".replace(",", ".")


# ==========================================
# WEBSOCKET AUTO CƯỢC
# ==========================================
def start_websocket(chat_id, token, is_background=False):
    if chat_id in active_sockets and not is_background:
        try: active_sockets[chat_id].disconnect()
        except Exception: pass

    sio = socketio.Client(reconnection=True, reconnection_attempts=10, logger=False, engineio_logger=False)

    if not is_background:
        active_sockets[chat_id] = sio
        if chat_id not in user_states: init_user_state(chat_id)

    @sio.event(namespace="/txmd5")
    def connect():
        if not is_background:
            with REGISTRY_LOCK:
                if chat_id in ACCOUNT_REGISTRY:
                    ACCOUNT_REGISTRY[chat_id]["websocket"] = True
                    ACCOUNT_REGISTRY[chat_id]["last_seen"] = datetime.now().isoformat()
            bot.send_message(chat_id,
                "╔══════════════════════════════╗\n"
                "║   🟢 <b>ĐÃ KẾT NỐI REALTIME</b>   ║\n"
                "╚══════════════════════════════╝\n"
                "🌐 Server: <code>wtxmd52.tele68.com</code>\n"
                "📡 Kênh: <code>/txmd5</code> • AI Engine: <b>SUPER VIP</b>\n"
                "⏳ <i>Đang đồng bộ phiên mới...</i>", parse_mode="HTML")

    @sio.on("new-session", namespace="/txmd5")
    def on_new_session(data):
        if is_background: return
        state = user_states[chat_id]
        session_id = data.get("id", "N/A")
        state["session_id"] = session_id
        state["has_bet_this_session"] = False
        if state["auto_bet_enabled"] and state["target_profit"] is not None:
            if state["profit_loss"] >= state["target_profit"]:
                state["auto_bet_enabled"] = False
                bot.send_message(chat_id,
                    "╔══════════════════════════════╗\n"
                    "║   🏆 <b>ĐẠT TARGET CHỐT LÃI</b>   ║\n"
                    "╚══════════════════════════════╝\n"
                    f"💰 Lãi hiện tại: <code>+{format_money(state['profit_loss'])} Win</code>\n"
                    f"🎯 Mục tiêu: <code>{format_money(state['target_profit'])} Win</code>\n"
                    "🛑 <i>Auto Bet đã tự động ngắt.</i>", parse_mode="HTML")
        with STATE_LOCK: history_len = len(GLOBAL_HISTORY)
        ai_res = run_prediction_engine() if history_len >= 10 else None
        prediction = ai_res["prediction"] if ai_res else None
        confidence = ai_res["confidence"] if ai_res else 0
        patterns = ai_res["patterns"] if ai_res else []
        kelly = ai_res.get("kelly", 1.0) if ai_res else 1.0
        state["current_prediction"] = prediction
        state["current_confidence"] = confidence
        state["current_patterns"] = patterns
        if state["x2_mode"] and state["win_streak"] >= 1:
            state["current_bet"] = state["base_bet_amount"] * 2
        else:
            state["current_bet"] = state["base_bet_amount"]
        if prediction:
            record_ai_prediction(session_id, prediction, confidence, patterns)
            pred_badge = "🔵 <b>TÀI</b>" if prediction == "TAI" else "🔴 <b>XỈU</b>"
            rev_tag = " • 🔄 <i>Reversal</i>" if ai_res.get("reversed") else ""
            pat_lines = "\n".join([f"  • <code>{p}</code>" for p in patterns[:3]])
            if not state["auto_bet_enabled"]:
                mode_line = "⏸ Auto: <b>TẮT</b> (chỉ soi cầu AI)"
            elif state["x2_mode"] and state["win_streak"] >= 1:
                mode_line = f"⚡ Auto: <b>BẬT</b> • X2 Cầu Thông (chuỗi {state['win_streak']})"
            else:
                mode_line = "▶️ Auto: <b>BẬT</b> • Sẵn sàng vào tiền"
            msg = (
                "╔══════════════════════════════╗\n"
                f"║   🔔 <b>PHIÊN MỚI</b> #{session_id}\n"
                "╚══════════════════════════════╝\n"
                f"🎯 AI Chốt: {pred_badge} • Tin cậy: <code>{confidence}%</code>{rev_tag}\n"
                f"💰 Kelly x: <code>{kelly:.2f}</code> • Cược: <code>{format_money(state['current_bet'])} Win</code>\n"
                f"🧠 Tín hiệu chính:\n{pat_lines}\n"
                "──────────────────────────────\n"
                f"{mode_line}")
        else:
            msg = (
                "╔══════════════════════════════╗\n"
                "║   📡 <b>ĐANG TÍCH LŨY DỮ LIỆU</b>  ║\n"
                "╚══════════════════════════════╝\n"
                f"📊 Đã thu thập: <code>{history_len}/10</code> phiên\n"
                "⏳ <i>Cần tối thiểu 10 phiên.</i>")
        bot.send_message(chat_id, msg, parse_mode="HTML")

    @sio.on("tick-update", namespace="/txmd5")
    def on_tick_update(data):
        if is_background: return
        game_state = data.get("state")
        state = user_states[chat_id]
        if game_state == "BETTING" and state["auto_bet_enabled"] and state["current_prediction"]:
            if not state["has_bet_this_session"]:
                sio.emit("bet", {"type": state["current_prediction"], "amount": state["current_bet"]},
                         namespace="/txmd5")
                state["has_bet_this_session"] = True
                state["waiting_for_result"] = True
                state["total_bet_amount"] += state["current_bet"]
                side_txt = "🔵 TÀI" if state["current_prediction"] == "TAI" else "🔴 XỈU"
                bot.send_message(chat_id,
                    f"🚀 <b>ĐÃ VÀO CƯỢC #{state['session_id']}</b>\n"
                    f"• Cửa: <b>{side_txt}</b> ({state['current_confidence']}%)\n"
                    f"• Tiền cược: <code>{format_money(state['current_bet'])} Win</code>", parse_mode="HTML")

    @sio.on("bet-result", namespace="/txmd5")
    def on_bet_result(data):
        if is_background: return
        if isinstance(data, dict) and "postBalance" in data:
            user_states[chat_id]["balance"] = data["postBalance"]
            sync_registry_from_states()
        sio.emit("get-current-my-info", None, namespace="/txmd5")

    @sio.on("session-result", namespace="/txmd5")
    def on_session_result(data):
        result = data.get("resultTruyenThong", "N/A") if isinstance(data, dict) else "N/A"
        dices = data.get("dices") if isinstance(data, dict) else None
        if not (isinstance(dices, (list, tuple)) and len(dices) == 3):
            dices = [4, 4, 3] if result == "TAI" else ([2, 2, 3] if result == "XIU" else [0, 0, 0])
        point = data.get("point") if isinstance(data, dict) and isinstance(data.get("point"), (int, float)) else sum(dices)
        sess_id = data.get("id") if isinstance(data, dict) else None
        if result in ("TAI", "XIU"):
            with STATE_LOCK:
                GLOBAL_HISTORY.append({"result": result, "dices": [int(dices[0]), int(dices[1]), int(dices[2])],
                                       "point": int(point), "session_id": sess_id})
                if len(GLOBAL_HISTORY) > MAX_GLOBAL_HISTORY: GLOBAL_HISTORY.pop(0)
            update_algorithm(result, chat_id if not is_background else None, session_id=sess_id)
        if is_background: return
        state = user_states[chat_id]
        res_badge = "🔵 <b>TÀI</b>" if result == "TAI" else ("🔴 <b>XỈU</b>" if result == "XIU" else "⚪ <b>LỖI</b>")
        header = (
            "╔══════════════════════════════╗\n"
            "║    🎲 <b>KẾT QUẢ PHIÊN</b>     ║\n"
            "╚══════════════════════════════╝\n"
            f"🎯 Kết quả: {res_badge} • Xúc xắc: <code>{dices[0]}-{dices[1]}-{dices[2]}</code> (Tổng: <code>{int(point)}</code>)\n")
        if state["current_prediction"] and state["waiting_for_result"]:
            bet = state["current_bet"]; fee = int(bet * FEE_RATE)
            if state["current_prediction"] == result:
                win_amount = bet - fee
                state["profit_loss"] += win_amount
                state["total_wins"] += 1; state["total_fee"] += fee
                state["total_profit_win"] += win_amount
                state["win_streak"] += 1; state["loss_streak"] = 0
                state["max_win_streak"] = max(state["max_win_streak"], state["win_streak"])
                body = (
                    "┌──────────────────────────────┐\n"
                    "│ ✅ <b>THẮNG CƯỢC (+NET)</b>      │\n"
                    f"│ • Tiền cược:  <code>{format_money(bet)}</code>\n"
                    f"│ • Phí sàn 2%: <code>-{format_money(fee)}</code>\n"
                    f"│ • Lãi thực:   <code>+{format_money(win_amount)}</code>\n"
                    "└──────────────────────────────┘\n")
            else:
                state["profit_loss"] -= bet
                state["total_losses"] += 1; state["total_loss_amount"] += bet
                state["win_streak"] = 0; state["loss_streak"] += 1
                state["max_loss_streak"] = max(state["max_loss_streak"], state["loss_streak"])
                body = (
                    "┌──────────────────────────────┐\n"
                    "│ ❌ <b>THUA CƯỢC</b>              │\n"
                    f"│ • Thua ròng:  <code>-{format_money(bet)}</code>\n"
                    "└──────────────────────────────┘\n")
            state["waiting_for_result"] = False
        else:
            body = "ℹ️ <i>Phiên này không đặt cược.</i>\n"
        sync_registry_from_states()
        pl = state["profit_loss"]
        pl_icon = "🟢" if pl >= 0 else "🔴"; pl_sign = "+" if pl >= 0 else ""
        total = state["total_wins"] + state["total_losses"]
        wr = (state["total_wins"] / total * 100) if total > 0 else 0.0
        footer = (
            "──────────────────────────────\n"
            f"{pl_icon} Lãi/Lỗ: <code>{pl_sign}{format_money(pl)}</code> • Số dư: <code>{format_money(state['balance'])}</code>\n"
            f"📈 W/L: <code>{state['total_wins']}/{state['total_losses']}</code> (<code>{wr:.0f}%</code>) • 🔥 Chuỗi thắng: <code>{state['win_streak']}</code>")
        bot.send_message(chat_id, header + body + footer, parse_mode="HTML")

    try:
        sio.connect("https://wtxmd52.tele68.com", socketio_path="txmd5/", namespaces=["/txmd5"],
                    transports=["websocket"], auth={"token": token}, headers={"User-Agent": "Mozilla/5.0"})
        sio.wait()
    except Exception as e:
        if not is_background:
            bot.send_message(chat_id, f"⚠️ <b>Lỗi kết nối WebSocket:</b> <code>{e}</code>", parse_mode="HTML")


# ==========================================
# ⭐ BACKGROUND: DATA COLLECTOR + AUTO PING 5P
# ==========================================
def background_data_collector():
    if DATA_COLLECTOR_USER != "acc_clone_soi_cau":
        logger.info("Khởi động bot thu thập dữ liệu ngầm...")
        while True:
            try:
                res = login_and_get_token(DATA_COLLECTOR_USER, DATA_COLLECTOR_PASS)
                if "token" in res:
                    logger.info("Đã kết nối ngầm. Bắt đầu thu thập dữ liệu...")
                    start_websocket("BACKGROUND_WORKER", res["token"], is_background=True)
            except Exception: pass
            time.sleep(30)


def auto_ping_worker():
    """Tự động ping web mỗi 5 phút: HTTP GET tới server + emit ping qua từng socket."""
    while True:
        try:
            time.sleep(AUTO_PING_INTERVAL)
            logger.info("⏱️ Auto-Ping tick 5 phút...")

            # 1) Ping HTTP tới server chính (keep-alive + đánh dấu active)
            try:
                requests.get("https://wtxmd52.tele68.com/", timeout=10,
                             headers={"User-Agent": "Mozilla/5.0"})
            except Exception as e:
                logger.warning(f"HTTP ping lỗi: {e}")

            # 2) Ping qua từng socket đang mở
            for cid, sio in list(active_sockets.items()):
                try:
                    if sio and getattr(sio, "connected", False):
                        sio.emit("get-current-my-info", None, namespace="/txmd5")
                except Exception as e:
                    logger.warning(f"Socket ping {cid} lỗi: {e}")

            # 3) Đồng bộ registry + ghi log
            sync_registry_from_states()
            with REGISTRY_LOCK:
                logger.info(f"✅ Auto-Ping xong. Tổng acc đang track: {len(ACCOUNT_REGISTRY)}")
        except Exception as e:
            logger.warning(f"Auto-Ping worker lỗi: {e}")


# ==========================================
# TELEGRAM COMMANDS
# ==========================================
@bot.message_handler(commands=["addvip", "removevip", "viplist"])
def handle_vip_commands(message):
    if message.chat.id != ADMIN_ID: return
    parts = message.text.split()
    command = parts[0]
    try:
        if command == "/addvip":
            vip_users.add(int(parts[1]))
            bot.reply_to(message, "✅ <b>Đã cấp quyền VIP.</b>", parse_mode="HTML")
        elif command == "/removevip":
            vip_users.discard(int(parts[1]))
            bot.reply_to(message, "❌ <b>Đã thu hồi quyền VIP.</b>", parse_mode="HTML")
        elif command == "/viplist":
            items = "\n".join([f"• <code>{v}</code>" for v in sorted(vip_users)])
            bot.reply_to(message, f"📜 <b>DANH SÁCH VIP</b>\n{items}", parse_mode="HTML")
    except Exception:
        bot.reply_to(message, "👉 Cú pháp: <code>/addvip ID</code> hoặc <code>/removevip ID</code>", parse_mode="HTML")


@bot.message_handler(commands=["start", "help", "menu"])
def send_welcome(message):
    if not is_vip(message.chat.id):
        return bot.reply_to(message, f"⛔ <b>Chưa kích hoạt VIP</b>\nID: <code>{message.chat.id}</code>", parse_mode="HTML")
    init_user_state(message.chat.id)
    text = (
        "╔══════════════════════════════╗\n"
        "║ 🤖 <b>AUTO CƯỢC LC79 SUPER VIP</b> ║\n"
        "║  <i>Multi-Timeframe AI Engine</i>  ║\n"
        "╚══════════════════════════════╝\n"
        "┌──────────────────────────────┐\n"
        "│ 🔐 <code>/login tk mk</code>        │\n"
        "│ ▶️ <code>/autobet on [tiền]</code>  │\n"
        "│ ⏸ <code>/autobet off</code>       │\n"
        "│ 🔥 <code>/x2 on/off</code>          │\n"
        "│ 🎯 <code>/chotlai [tiền]</code>     │\n"
        "│ 🧠 <code>/ai</code>                 │\n"
        "│ 📊 <code>/stats</code>              │\n"
        "│ 💎 <code>/thongtinsodu</code>       │\n"
        "│ 📜 <code>/history</code>            │\n"
        "│ 🔄 <code>/resetai</code>            │\n"
        "│ 🛑 <code>/stop</code>               │\n"
        "│ 👑 <code>/allaccounts</code> (Admin)│\n"
        "│ 📡 <code>/ping</code>               │\n"
        "└──────────────────────────────┘\n"
        "💡 <i>Phí sàn 2% • Kelly + Multi-TF</i>")
    bot.reply_to(message, text, parse_mode="HTML")


@bot.message_handler(commands=["login"])
def handle_login(message):
    if not is_vip(message.chat.id): return
    parts = message.text.split()
    if len(parts) != 3:
        return bot.reply_to(message, "👉 Cú pháp: <code>/login tk mk</code>", parse_mode="HTML")
    msg_proc = bot.reply_to(message, "🔄 <i>Đang xác thực tài khoản...</i>", parse_mode="HTML")
    result = login_and_get_token(parts[1], parts[2])
    if "_error" in result:
        return bot.edit_message_text(f"❌ <b>ĐĂNG NHẬP THẤT BẠI</b>\n{result['_error']}",
                                     chat_id=message.chat.id, message_id=msg_proc.message_id, parse_mode="HTML")
    user_states.pop(message.chat.id, None)
    init_user_state(message.chat.id, nickname=result["nickname"])
    user_states[message.chat.id]["balance"] = result["money"]
    register_account(message.chat.id, result["nickname"], result["money"])
    with STATE_LOCK: hist_len = len(GLOBAL_HISTORY)
    bot.edit_message_text(
        "╔══════════════════════════════╗\n"
        "║    🎉 <b>ĐĂNG NHẬP THÀNH CÔNG</b>   ║\n"
        "╚══════════════════════════════╝\n"
        f"👤 Nickname: <code>{result['nickname']}</code>\n"
        f"💰 Số dư: <code>{format_money(result['money'])} Win</code>\n"
        f"📊 Lịch sử sẵn có: <code>{hist_len}</code> phiên\n"
        "──────────────────────────────\n"
        "▶️ <i>Gõ /autobet on 10000 để bắt đầu.</i>",
        chat_id=message.chat.id, message_id=msg_proc.message_id, parse_mode="HTML")
    threading.Thread(target=start_websocket, args=(message.chat.id, result["token"]), daemon=True).start()


@bot.message_handler(commands=["autobet"])
def handle_autobet(message):
    if not is_vip(message.chat.id): return
    chat_id = message.chat.id
    if chat_id not in user_states:
        return bot.reply_to(message, "⚠️ Vui lòng <code>/login</code> trước!", parse_mode="HTML")
    parts = message.text.split()
    if len(parts) > 1 and parts[1].lower() == "on":
        try:
            amount = int(parts[2]) if len(parts) > 2 else 10000
            if amount <= 0: raise ValueError()
        except ValueError:
            return bot.reply_to(message, "👉 <code>/autobet on 10000</code>", parse_mode="HTML")
        user_states[chat_id]["auto_bet_enabled"] = True
        user_states[chat_id]["base_bet_amount"] = amount
        fee = int(amount * FEE_RATE)
        sync_registry_from_states()
        bot.reply_to(message,
            "╔══════════════════════════════╗\n"
            "║     ✅ <b>AUTO BET: ĐÃ BẬT</b>     ║\n"
            "╚══════════════════════════════╝\n"
            f"💵 Vốn gốc/ván: <code>{format_money(amount)} Win</code>\n"
            f"💸 Phí sàn 2%:  <code>{format_money(fee)} Win</code>\n"
            f"✨ Lãi ròng/ván: <code>+{format_money(amount - fee)} Win</code>", parse_mode="HTML")
    else:
        user_states[chat_id]["auto_bet_enabled"] = False
        sync_registry_from_states()
        bot.reply_to(message, "🔴 <b>AUTO BET: ĐÃ TẮT</b>", parse_mode="HTML")


@bot.message_handler(commands=["x2"])
def handle_x2_mode(message):
    if not is_vip(message.chat.id): return
    chat_id = message.chat.id
    if chat_id not in user_states:
        return bot.reply_to(message, "⚠️ Vui lòng <code>/login</code> trước!", parse_mode="HTML")
    parts = message.text.split()
    if len(parts) > 1 and parts[1].lower() == "on":
        user_states[chat_id]["x2_mode"] = True
        bot.reply_to(message, "🔥 <b>X2 CẦU THÔNG: ĐÃ BẬT</b>", parse_mode="HTML")
    else:
        user_states[chat_id]["x2_mode"] = False
        bot.reply_to(message, "🔴 <b>X2 CẦU THÔNG: ĐÃ TẮT</b>", parse_mode="HTML")


@bot.message_handler(commands=["chotlai"])
def handle_chotlai(message):
    if not is_vip(message.chat.id): return
    chat_id = message.chat.id
    if chat_id not in user_states:
        return bot.reply_to(message, "⚠️ Vui lòng <code>/login</code> trước!", parse_mode="HTML")
    try:
        target = int(message.text.split()[1])
        user_states[chat_id]["target_profit"] = target
        bot.reply_to(message,
            f"🎯 <b>TARGET CHỐT LÃI:</b> <code>+{format_money(target)} Win</code>\n"
            "<i>Auto Bet tự ngắt khi đạt mốc.</i>", parse_mode="HTML")
    except Exception:
        bot.reply_to(message, "👉 <code>/chotlai 500000</code>", parse_mode="HTML")


@bot.message_handler(commands=["ai"])
def check_ai_status(message):
    if not is_vip(message.chat.id): return
    with STATE_LOCK:
        ai = AI_DATA["txmd5"]
        tot, cor = ai["totalPredictions"], ai["correctPredictions"]
        acc_str = f"{(cor/tot*100):.1f}%" if tot > 0 else "N/A"
        streak = ai["streakAnalysis"]
        rev_active = "🟢 ĐANG BẬT" if ai["reversalState"]["active"] else "⚪ TẮT"
        top_pats = "\n".join([f"  • <code>{p}</code>" for p in LATEST_AI_REPORT.get("top_patterns", [])]) or "  • <i>Chưa có</i>"
        cur_pred = LATEST_AI_REPORT.get("prediction") or "N/A"
        cur_conf = LATEST_AI_REPORT.get("confidence", 0)
        kelly = LATEST_AI_REPORT.get("kelly", 1.0)
    bot.reply_to(message,
        "╔══════════════════════════════╗\n"
        "║   🧠 <b>TRẠNG THÁI AI SUPER VIP</b>  ║\n"
        "╚══════════════════════════════╝\n"
        f"🎯 Dự đoán gần nhất: <code>{cur_pred}</code> (<code>{cur_conf}%</code>)\n"
        f"💎 Kelly Multiplier: <code>x{kelly:.2f}</code>\n"
        f"📊 Tỉ lệ đúng AI: <code>{cor}/{tot}</code> (<code>{acc_str}</code>)\n"
        f"🔥 Chuỗi: <code>{streak['currentStreak']}</code> (Best: <code>{streak['bestStreak']}</code>)\n"
        f"🔄 Auto-Reversal: {rev_active}\n"
        f"📌 Cầu trọng tâm:\n{top_pats}", parse_mode="HTML")


@bot.message_handler(commands=["resetai"])
def reset_ai_engine(message):
    if not is_vip(message.chat.id): return
    with STATE_LOCK:
        AI_DATA["txmd5"] = create_default_ai_state()
        save_ai_data()
    bot.reply_to(message, "🔄 <b>Đã reset toàn bộ AI.</b>", parse_mode="HTML")


@bot.message_handler(commands=["stats"])
def check_stats(message):
    if not is_vip(message.chat.id): return
    chat_id = message.chat.id
    if chat_id not in user_states:
        return bot.reply_to(message, "⚠️ Vui lòng <code>/login</code> trước!", parse_mode="HTML")
    st = user_states[chat_id]
    pl = st["profit_loss"]; pl_emoji = "🟢" if pl >= 0 else "🔴"; pl_sign = "+" if pl >= 0 else ""
    total = st["total_wins"] + st["total_losses"]
    wr = (st["total_wins"] / total * 100) if total > 0 else 0.0
    t_text = f"{format_money(st['target_profit'])}" if st["target_profit"] else "Chưa đặt"
    bot.reply_to(message,
        "╔══════════════════════════════╗\n"
        "║      📊 <b>THỐNG KÊ NHANH</b>      ║\n"
        "╚══════════════════════════════╝\n"
        f"💳 Số dư:      <code>{format_money(st['balance'])}</code>\n"
        f"{pl_emoji} Lãi/Lỗ:     <code>{pl_sign}{format_money(pl)}</code>\n"
        f"🎯 Target:     <code>{t_text}</code>\n"
        f"📈 W/L:        <code>{st['total_wins']}/{st['total_losses']}</code> (<code>{wr:.0f}%</code>)\n"
        f"🔥 Chuỗi win:  <code>{st['win_streak']}</code>\n"
        "──────────────────────────────\n"
        f"🤖 Auto: {'🟢 BẬT' if st['auto_bet_enabled'] else '🔴 TẮT'} • ⚡ X2: {'🟢 BẬT' if st['x2_mode'] else '🔴 TẮT'}\n"
        "💎 <i>Chi tiết: /thongtinsodu</i>", parse_mode="HTML")


@bot.message_handler(commands=["thongtinsodu", "ttsd"])
def show_detail_stats(message):
    if not is_vip(message.chat.id): return
    chat_id = message.chat.id
    if chat_id not in user_states:
        return bot.reply_to(message, "⚠️ Vui lòng <code>/login</code> trước!", parse_mode="HTML")
    st = user_states[chat_id]
    total = st["total_wins"] + st["total_losses"]
    wr = (st["total_wins"] / total * 100) if total > 0 else 0.0
    pl = st["profit_loss"]; pl_emoji = "🟢" if pl >= 0 else "🔴"; pl_sign = "+" if pl >= 0 else ""
    t_text = f"{format_money(st['target_profit'])} Win" if st["target_profit"] else "Chưa đặt"
    if total == 0: perf = "⏳ CHƯA CÓ DATA"
    elif wr >= 60: perf = "🔥 XUẤT SẮC"
    elif wr >= 50: perf = "✅ TỐT"
    elif wr >= 40: perf = "⚠️ TRUNG BÌNH"
    else: perf = "❌ CẦN THEO DÕI"
    base_amt = st["base_bet_amount"]; fee_s = int(base_amt * FEE_RATE); net_s = base_amt - fee_s
    text = (
        "╔══════════════════════════════╗\n"
        "║   💎 <b>THÔNG TIN SỐ DƯ CHI TIẾT</b>  ║\n"
        "╚══════════════════════════════╝\n"
        "┌─── 💰 <b>TÀI CHÍNH</b> ───────────┐\n"
        f"│ • Nickname:   <code>{st['nickname']}</code>\n"
        f"│ • Số dư:      <code>{format_money(st['balance'])}</code>\n"
        f"│ • Lãi/Lỗ:     {pl_emoji} <code>{pl_sign}{format_money(pl)}</code>\n"
        f"│ • Vốn gốc:    <code>{format_money(base_amt)}</code>\n"
        f"│ • Target:     <code>{t_text}</code>\n"
        "└──────────────────────────────┘\n"
        "┌─── 🎯 <b>HIỆU SUẤT</b> ───────────┐\n"
        f"│ • Tổng ván:   <code>{total}</code>\n"
        f"│ • Thắng/Thua: <code>{st['total_wins']}/{st['total_losses']}</code>\n"
        f"│ • Winrate:    <code>{wr:.1f}%</code> ({perf})\n"
        "└──────────────────────────────┘\n"
        "┌─── 💵 <b>CHI TIẾT TIỀN</b> ─────────┐\n"
        f"│ • Tổng cược:  <code>{format_money(st['total_bet_amount'])}</code>\n"
        f"│ • Lãi thắng:  <code>+{format_money(st['total_profit_win'])}</code>\n"
        f"│ • Lỗ thua:    <code>-{format_money(st['total_loss_amount'])}</code>\n"
        f"│ • Phí sàn 2%: <code>-{format_money(st['total_fee'])}</code>\n"
        "└──────────────────────────────┘\n"
        "┌─── 🔥 <b>CHUỖI THẮNG/THUA</b> ──────┐\n"
        f"│ • Win / Max:  <code>{st['win_streak']}</code> / <code>{st['max_win_streak']}</code>\n"
        f"│ • Loss / Max: <code>{st['loss_streak']}</code> / <code>{st['max_loss_streak']}</code>\n"
        "└──────────────────────────────┘\n"
        f"💡 <i>Cược {format_money(base_amt)} thắng lãi <code>+{format_money(net_s)}</code> (phí <code>{format_money(fee_s)}</code>).</i>")
    bot.reply_to(message, text, parse_mode="HTML")


@bot.message_handler(commands=["history"])
def check_history(message):
    if not is_vip(message.chat.id): return
    with STATE_LOCK:
        if not GLOBAL_HISTORY:
            return bot.reply_to(message, "📭 <b>Chưa có lịch sử.</b>", parse_mode="HTML")
        last_20 = GLOBAL_HISTORY[-20:]
        total_len = len(GLOBAL_HISTORY)
        all_res = [x.get("result") if isinstance(x, dict) else x for x in GLOBAL_HISTORY]
    recent = [x.get("result") if isinstance(x, dict) else x for x in last_20]
    display = " ".join(["🔵" if r == "TAI" else "🔴" for r in recent])
    bot.reply_to(message,
        "╔══════════════════════════════╗\n"
        "║    📜 <b>20 VÁN GẦN NHẤT</b>     ║\n"
        "╚══════════════════════════════╝\n"
        f"{display}\n"
        "──────────────────────────────\n"
        f"📊 Tổng: <code>{total_len}</code> phiên • 🔵 <code>{all_res.count('TAI')}</code> • 🔴 <code>{all_res.count('XIU')}</code>",
        parse_mode="HTML")


@bot.message_handler(commands=["ping"])
def manual_ping(message):
    """Ping thủ công tất cả account đang online."""
    if not is_vip(message.chat.id): return
    ok, fail = 0, 0
    for cid, sio in list(active_sockets.items()):
        try:
            if sio and getattr(sio, "connected", False):
                sio.emit("get-current-my-info", None, namespace="/txmd5")
                ok += 1
            else: fail += 1
        except Exception: fail += 1
    try:
        requests.get("https://wtxmd52.tele68.com/", timeout=10, headers={"User-Agent": "Mozilla/5.0"})
    except Exception: pass
    bot.reply_to(message,
        "📡 <b>MANUAL PING</b>\n"
        f"• Socket ping OK: <code>{ok}</code>\n"
        f"• Socket lỗi: <code>{fail}</code>\n"
        f"• HTTP ping: <code>✅</code>\n"
        "──────────────────────────────\n"
        f"⏱️ Auto-Ping mỗi <code>{AUTO_PING_INTERVAL // 60} phút</code>",
        parse_mode="HTML")


# ⭐ ADMIN: XEM TẤT CẢ ACCOUNT ĐANG DÙNG
@bot.message_handler(commands=["allaccounts", "allacc", "accounts"])
def show_all_accounts(message):
    if message.chat.id != ADMIN_ID:
        return bot.reply_to(message, "⛔ <b>Chỉ Admin.</b>", parse_mode="HTML")
    sync_registry_from_states()

    with REGISTRY_LOCK:
        accs = dict(ACCOUNT_REGISTRY)

    if not accs:
        return bot.reply_to(message, "📭 <b>Chưa có account nào đăng nhập.</b>", parse_mode="HTML")

    total_pl = 0
    total_bal = 0
    total_wins = 0
    total_losses = 0
    winning_accs = 0
    losing_accs = 0
    even_accs = 0
    websocket_alive = 0

    # Header
    lines = [
        "╔══════════════════════════════╗",
        "║  👑 <b>DANH SÁCH TẤT CẢ ACCOUNT</b>  ║",
        "╚══════════════════════════════╝",
        "",
    ]

    # Sort accs: websocket active first, then by profit desc
    def sort_key(item):
        cid, info = item
        st = user_states.get(cid, {})
        return (0 if st else 1, -(st.get("profit_loss", 0)))

    sorted_accs = sorted(accs.items(), key=sort_key)

    for idx, (cid, info) in enumerate(sorted_accs, 1):
        st = user_states.get(cid, {})
        nickname = info.get("nickname", "N/A")
        balance = st.get("balance", info.get("balance", 0))
        pl = st.get("profit_loss", 0)
        wins = st.get("total_wins", 0)
        losses = st.get("total_losses", 0)
        ws = cid in active_sockets
        auto = st.get("auto_bet_enabled", False)
        winrate = (wins / (wins + losses) * 100) if (wins + losses) > 0 else 0

        total_pl += pl
        total_bal += balance
        total_wins += wins
        total_losses += losses

        if pl > 0: winning_accs += 1
        elif pl < 0: losing_accs += 1
        else: even_accs += 1
        if ws: websocket_alive += 1

        pl_icon = "🟢" if pl > 0 else ("🔴" if pl < 0 else "⚪")
        pl_sign = "+" if pl > 0 else ""
        ws_icon = "🟢 WS" if ws else "⚫ Off"
        auto_icon = "🤖 ON" if auto else "🛑 OFF"

        lines.append(f"<b>#{idx}</b> {pl_icon} <code>{nickname}</code> {ws_icon} {auto_icon}")
        lines.append(f"   💰 Số dư: <code>{format_money(balance)}</code> • P/L: <code>{pl_sign}{format_money(pl)}</code>")
        lines.append(f"   📈 W/L: <code>{wins}/{losses}</code> (<code>{winrate:.0f}%</code>) • Chat: <code>{cid}</code>")
        lines.append("")

    # Footer tổng hợp
    total_rounds = total_wins + total_losses
    overall_wr = (total_wins / total_rounds * 100) if total_rounds > 0 else 0
    pl_icon = "🟢" if total_pl > 0 else ("🔴" if total_pl < 0 else "⚪")
    pl_sign = "+" if total_pl > 0 else ""

    footer = (
        "══════════════════════════════\n"
        "📊 <b>TỔNG HỢP</b>\n"
        f"• Tổng account: <code>{len(accs)}</code>\n"
        f"• Đang kết nối WS: <code>{websocket_alive}/{len(accs)}</code>\n"
        f"• Tổng số dư: <code>{format_money(total_bal)}</code>\n"
        f"• {pl_icon} Tổng lãi/lỗ: <code>{pl_sign}{format_money(total_pl)}</code>\n"
        f"• W/L tổng: <code>{total_wins}/{total_losses}</code> (<code>{overall_wr:.1f}%</code>)\n"
        "══════════════════════════════\n"
        "🎯 <b>PHÂN LOẠI ACC</b>\n"
        f"• 🟢 Acc đang LỜI: <code>{winning_accs}</code>\n"
        f"• 🔴 Acc đang LỖ:  <code>{losing_accs}</code>\n"
        f"• ⚪ Acc Hòa:      <code>{even_accs}</code>\n"
    )

    full_text = "\n".join(lines) + footer

    # Chia nhỏ nếu > 4096 ký tự
    if len(full_text) > 4000:
        chunks = []; current = ""
        for line in full_text.split("\n"):
            if len(current) + len(line) + 1 > 3800:
                chunks.append(current); current = line
            else:
                current += ("\n" if current else "") + line
        if current: chunks.append(current)
        for chunk in chunks:
            bot.send_message(message.chat.id, chunk, parse_mode="HTML")
    else:
        bot.send_message(message.chat.id, full_text, parse_mode="HTML")


@bot.message_handler(commands=["stop"])
def stop_websocket(message):
    if not is_vip(message.chat.id): return
    chat_id = message.chat.id
    if chat_id in user_states:
        user_states[chat_id]["auto_bet_enabled"] = False
    if chat_id in active_sockets:
        try: active_sockets[chat_id].disconnect()
        except Exception: pass
        del active_sockets[chat_id]
        sync_registry_from_states()
        bot.reply_to(message, "🔌 <b>Đã ngắt kết nối và tắt Auto Bet an toàn.</b>", parse_mode="HTML")
    else:
        bot.reply_to(message, "ℹ️ <b>Không có kết nối nào đang mở.</b>", parse_mode="HTML")


# ==========================================
# MAIN
# ==========================================
if __name__ == "__main__":
    load_ai_data()
    load_accounts()
    print("=" * 60)
    print("🤖 AUTO CƯỢC LC79 SUPER VIP - MULTI-PATTERN AI ONLINE")
    print("   💎 Fee 2% • Kelly Criterion • Multi-Timeframe")
    print(f"   📡 Auto-Ping mỗi {AUTO_PING_INTERVAL // 60} phút")
    print("   👑 Admin: /allaccounts - xem mọi acc đang chạy web")
    print("=" * 60)

    threading.Thread(target=background_data_collector, daemon=True).start()
    threading.Thread(target=auto_ping_worker, daemon=True).start()

    bot.infinity_polling()