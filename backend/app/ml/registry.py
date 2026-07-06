"""模型注册管理 + 异步训练任务调度。

模型文件保存在 backend/ml_models/<id>.pkl
DB 表 NeuralModel 记录元数据（算法、股票、时间段、指标、超参）
"""
from __future__ import annotations

import json
import os
import pickle
import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np

# 模型文件目录
ROOT = Path(__file__).resolve().parents[2]   # backend/
MODEL_DIR = ROOT / "ml_models"
MODEL_DIR.mkdir(parents=True, exist_ok=True)


def _model_path(model_id: int) -> Path:
    return MODEL_DIR / f"{model_id}.pkl"


def save_model_artifact(model_id: int, payload: Dict):
    """保存模型权重 + scaler + 元数据。"""
    p = _model_path(model_id)
    with open(p, "wb") as f:
        pickle.dump(payload, f)
    return str(p)


def load_model_artifact(model_id: int) -> Dict:
    p = _model_path(model_id)
    if not p.exists():
        raise FileNotFoundError(f"模型文件不存在：{p}")
    with open(p, "rb") as f:
        return pickle.load(f)


def remove_model_artifact(model_id: int) -> bool:
    p = _model_path(model_id)
    if p.exists():
        p.unlink()
        return True
    return False


# ============================================================
# 异步训练任务（内存队列，进程级单例）
# ============================================================
@dataclass
class TrainTask:
    task_id: str
    status: str = "pending"   # pending / running / succeeded / failed / cancelled
    progress: float = 0.0
    progress_msg: str = ""
    epochs_done: int = 0
    total_epochs: int = 0
    losses: List[float] = field(default_factory=list)
    val_losses: List[float] = field(default_factory=list)
    error: Optional[str] = None
    model_id: Optional[int] = None     # 训练完成后的 NeuralModel.id
    metrics: Dict[str, float] = field(default_factory=dict)
    created_at: str = field(default_factory=lambda: datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    started_at: Optional[str] = None
    finished_at: Optional[str] = None
    request: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict:
        return {
            "task_id": self.task_id,
            "status": self.status,
            "progress": self.progress,
            "progress_msg": self.progress_msg,
            "epochs_done": self.epochs_done,
            "total_epochs": self.total_epochs,
            "losses": self.losses,
            "val_losses": self.val_losses,
            "error": self.error,
            "model_id": self.model_id,
            "metrics": self.metrics,
            "created_at": self.created_at,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "request": self.request,
        }


class _Registry:
    def __init__(self):
        self._tasks: Dict[str, TrainTask] = {}
        self._lock = threading.Lock()

    def create(self, request: Dict, total_epochs: int) -> TrainTask:
        tid = uuid.uuid4().hex[:12]
        t = TrainTask(task_id=tid, total_epochs=total_epochs, request=request)
        with self._lock:
            self._tasks[tid] = t
        return t

    def get(self, tid: str) -> Optional[TrainTask]:
        return self._tasks.get(tid)

    def list(self, limit: int = 50) -> List[TrainTask]:
        with self._lock:
            arr = list(self._tasks.values())
        arr.sort(key=lambda x: x.created_at, reverse=True)
        return arr[:limit]


REGISTRY = _Registry()


# ============================================================
# 评估指标
# ============================================================
def compute_metrics(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    prev_close: Optional[np.ndarray] = None,
) -> Dict[str, float]:
    """计算回归 + 涨跌方向 + 收益模拟指标。

    Args:
        y_true: 真实价格 (N,)
        y_pred: 预测价格 (N,)
        prev_close: 前一日真实收盘价 (N,)；提供则使用更准确的方向评估
    """
    if len(y_true) == 0:
        return {"mae": 0.0, "rmse": 0.0, "mape": 0.0, "r2": 0.0,
                "dir_acc": 0.0, "up_precision": 0.0, "up_recall": 0.0,
                "big_move_acc": 0.0, "pct_mae": 0.0,
                "strategy_return": 0.0, "buyhold_return": 0.0, "alpha": 0.0,
                "n_up_pred": 0, "n_up_true": 0, "n_big_moves": 0}

    err = y_pred - y_true
    mae = float(np.mean(np.abs(err)))
    rmse = float(np.sqrt(np.mean(err ** 2)))
    denom = np.where(np.abs(y_true) < 1e-9, 1.0, np.abs(y_true))
    mape = float(np.mean(np.abs(err) / denom) * 100)
    ss_res = float(np.sum(err ** 2))
    ss_tot = float(np.sum((y_true - np.mean(y_true)) ** 2))
    r2 = 1.0 - ss_res / ss_tot if ss_tot > 1e-12 else 0.0

    # ============ 涨跌方向评估 ============
    out: Dict[str, float] = {"mae": mae, "rmse": rmse, "mape": mape, "r2": r2}

    if prev_close is not None and len(prev_close) == len(y_true) and len(y_true) >= 1:
        # 关键：基于"前一日真实收盘 → 当日预测/真实"的方向
        true_chg = y_true - prev_close                       # 真实涨跌额
        pred_chg = y_pred - prev_close                       # 预测涨跌额
        true_pct = true_chg / np.maximum(np.abs(prev_close), 1e-9) * 100
        pred_pct = pred_chg / np.maximum(np.abs(prev_close), 1e-9) * 100

        true_up = (true_chg > 0)
        pred_up = (pred_chg > 0)

        # 方向准确率（综合）
        dir_acc = float(np.mean(true_up == pred_up) * 100)

        # 上涨精确率（预测涨且真涨 / 预测涨）
        n_up_pred = int(pred_up.sum())
        n_up_true = int(true_up.sum())
        if n_up_pred > 0:
            up_precision = float((pred_up & true_up).sum() / n_up_pred * 100)
        else:
            up_precision = 0.0
        # 上涨召回率（预测涨且真涨 / 真涨）
        if n_up_true > 0:
            up_recall = float((pred_up & true_up).sum() / n_up_true * 100)
        else:
            up_recall = 0.0

        # 大涨大跌（|涨跌幅| > 2%）方向命中率
        big_mask = np.abs(true_pct) > 2.0
        n_big = int(big_mask.sum())
        if n_big > 0:
            big_move_acc = float(np.mean(true_up[big_mask] == pred_up[big_mask]) * 100)
        else:
            big_move_acc = 0.0

        # 涨跌幅 MAE（百分点）
        pct_mae = float(np.mean(np.abs(true_pct - pred_pct)))

        # ============ 简易策略收益模拟 ============
        # 规则：预测涨就持有 1 日（满仓），赚当日真实涨跌幅；预测跌就空仓
        # 不计交易费，仅作教学演示
        signal = pred_up.astype(np.float64)
        daily_ret = true_pct / 100.0
        strategy_daily = signal * daily_ret
        strategy_return = float((np.prod(1 + strategy_daily) - 1) * 100)
        buyhold_return = float((np.prod(1 + daily_ret) - 1) * 100)
        alpha = strategy_return - buyhold_return

        out.update({
            "dir_acc": dir_acc,
            "up_precision": up_precision,
            "up_recall": up_recall,
            "big_move_acc": big_move_acc,
            "pct_mae": pct_mae,
            "strategy_return": strategy_return,
            "buyhold_return": buyhold_return,
            "alpha": alpha,
            "n_up_pred": n_up_pred,
            "n_up_true": n_up_true,
            "n_big_moves": n_big,
        })
    else:
        # 兜底：旧的相邻预测方向（不严谨，但保证字段存在）
        if len(y_true) > 1:
            true_dir = np.sign(np.diff(y_true))
            pred_dir = np.sign(np.diff(y_pred))
            dir_acc = float(np.mean(true_dir == pred_dir) * 100)
        else:
            dir_acc = 0.0
        out.update({
            "dir_acc": dir_acc, "up_precision": 0.0, "up_recall": 0.0,
            "big_move_acc": 0.0, "pct_mae": 0.0,
            "strategy_return": 0.0, "buyhold_return": 0.0, "alpha": 0.0,
            "n_up_pred": 0, "n_up_true": 0, "n_big_moves": 0,
        })
    return out
