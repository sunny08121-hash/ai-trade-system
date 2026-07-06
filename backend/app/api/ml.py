"""神经网络实验室 API。

端点：
- GET    /api/ml/algos                       算法元信息
- POST   /api/ml/train                       提交异步训练任务
- GET    /api/ml/train/tasks/{tid}           查询任务进度
- GET    /api/ml/train/tasks                 列出近期任务
- GET    /api/ml/models                      已保存模型列表
- GET    /api/ml/models/{mid}                单个模型详情
- DELETE /api/ml/models/{mid}                删除模型
- POST   /api/ml/predict                     用已保存模型预测（历史拟合 + 未来 N 日）
"""
from __future__ import annotations

import json
import logging
import threading
import time
from datetime import datetime
from typing import Any, Dict, List, Optional

import numpy as np
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import SessionLocal, get_db
from app.models import DailyBar, NeuralModel, Stock
from app.ml.features import build_next_window, make_dataset
from app.ml.models import build_model, load_model_from_state
from app.ml.registry import (
    REGISTRY,
    compute_metrics,
    load_model_artifact,
    remove_model_artifact,
    save_model_artifact,
)

router = APIRouter(prefix="/api/ml", tags=["ml"])

logger = logging.getLogger(__name__)


# ============================================================
# 算法元信息
# ============================================================
ALGO_META = [
    {
        "key": "linear",
        "name": "线性回归",
        "icon": "📈",
        "color": "#94a3b8",
        "tagline": "经典最小二乘 · 闭式解 · 秒级训练",
        "description": "y = Wx + b 的岭回归（带 L2）。可解释性最强，作为深度模型的对照基线。",
        "default_hyper": {"l2": 1e-4},
        "epochs_default": 1,
        "lr_default": 0.0,
        "supports_seq": False,
    },
    {
        "key": "ar",
        "name": "AR 自回归",
        "icon": "📉",
        "color": "#64748b",
        "tagline": "金融经典 · 仅用 close 滞后阶 · 秒级",
        "description": "经济学经典 AR(p) 模型：用最近 p 期的收盘价线性预测下一期。"
                       "对趋势性强的股票效果意外不错，常作为 sanity check。",
        "default_hyper": {"p": 5, "l2": 1e-4},
        "epochs_default": 1,
        "lr_default": 0.0,
        "supports_seq": False,
    },
    {
        "key": "mlp",
        "name": "MLP 神经网络",
        "icon": "🧠",
        "color": "#60a5fa",
        "tagline": "多层感知机 · ReLU/Adam · 通用拟合器",
        "description": "标准前馈神经网络，用滑动窗口特征 (window×features) 平铺为输入。"
                       "默认 [64,32] 两层隐藏层，表达力远超线性。",
        "default_hyper": {"hidden": [64, 32], "activation": "relu", "l2": 1e-5, "batch_size": 32},
        "epochs_default": 80,
        "lr_default": 1e-3,
        "supports_seq": False,
    },
    {
        "key": "lstm",
        "name": "LSTM 长短时记忆",
        "icon": "🔁",
        "color": "#a78bfa",
        "tagline": "循环神经网络 · 时序建模 · 抓取趋势",
        "description": "经典 LSTM 单元，逐日喂入特征序列，最后时刻 hidden 接全连接输出。"
                       "对时间依赖最敏感，训练略慢但适合捕捉趋势。",
        "default_hyper": {"hidden_size": 32, "batch_size": 16, "clip": 5.0},
        "epochs_default": 30,
        "lr_default": 5e-3,
        "supports_seq": True,
    },
    {
        "key": "gru",
        "name": "GRU 门控循环单元",
        "icon": "🔄",
        "color": "#22d3ee",
        "tagline": "LSTM 简化版 · 速度快 30% · 效果接近",
        "description": "比 LSTM 少一个门（合并遗忘+输入门为更新门），参数减少、训练更快，"
                       "在中短序列上表现常常优于 LSTM。",
        "default_hyper": {"hidden_size": 32, "batch_size": 16, "clip": 5.0},
        "epochs_default": 30,
        "lr_default": 5e-3,
        "supports_seq": True,
    },
    {
        "key": "cnn1d",
        "name": "CNN-1D 卷积",
        "icon": "🌊",
        "color": "#34d399",
        "tagline": "K 线形态识别 · 卷积捕捉局部突破/反转",
        "description": "把 W 长度 F 通道的窗口当作一维信号做卷积，能学到局部 K 线形态。"
                       "速度快、并行性好，作为深度模型新世代代表。",
        "default_hyper": {"channels": 16, "kernel": 3, "dense": 32, "batch_size": 32, "l2": 1e-5},
        "epochs_default": 50,
        "lr_default": 1e-3,
        "supports_seq": True,
    },
    {
        "key": "transformer",
        "name": "Transformer-Tiny",
        "icon": "⚡",
        "color": "#f472b6",
        "tagline": "自注意力 · 长程依赖 · LLM 同源架构",
        "description": "极简版 Transformer：可学习位置编码 + 单头自注意力 + FFN。"
                       "捕获长程时间依赖，是 GPT/BERT 同源架构的最小可用版本。",
        "default_hyper": {"d_model": 16, "ff": 32, "batch_size": 32},
        "epochs_default": 30,
        "lr_default": 5e-4,
        "supports_seq": True,
    },
    {
        "key": "rf",
        "name": "Random Forest",
        "icon": "🌲",
        "color": "#84cc16",
        "tagline": "随机森林 · 多树投票 · 抗过拟合",
        "description": "由多棵决策树组成的集成模型。每棵树用随机抽样数据 + 随机抽样特征训练，"
                       "最终取平均。鲁棒性强，对特征噪声不敏感。",
        "default_hyper": {"n_trees": 30, "max_depth": 8, "min_samples": 5,
                          "feature_frac": 0.6, "sample_frac": 0.8},
        "epochs_default": 1,
        "lr_default": 0.0,
        "supports_seq": False,
    },
    {
        "key": "gbdt",
        "name": "GBDT 梯度提升树",
        "icon": "🚀",
        "color": "#f59e0b",
        "tagline": "Boosting · 顺序拟合残差 · 金融特征王者",
        "description": "经典 Gradient Boosting：每棵新树拟合前面所有树的残差，逐步逼近真实值。"
                       "Kaggle 表格数据冠军算法的简化版，金融特征预测极强。",
        "default_hyper": {"n_trees": 50, "max_depth": 4, "learning_rate": 0.05, "min_samples": 5},
        "epochs_default": 1,
        "lr_default": 0.0,
        "supports_seq": False,
    },
    {
        "key": "quantile",
        "name": "Quantile 分位数回归",
        "icon": "📊",
        "color": "#06b6d4",
        "tagline": "区间预测 · 上下界 · 风险控制利器",
        "description": "同时预测 0.1/0.5/0.9 三个分位数（pinball loss），输出价格的"
                       "上界/中位/下界。能给出预测的不确定性区间，便于风险管理。",
        "default_hyper": {"hidden": [64, 32], "quantiles": [0.1, 0.5, 0.9], "l2": 1e-5, "batch_size": 32},
        "epochs_default": 80,
        "lr_default": 1e-3,
        "supports_seq": False,
    },
]


@router.get("/algos")
def list_algos():
    return {"algos": ALGO_META}


# ============================================================
# 训练
# ============================================================
class TrainRequest(BaseModel):
    name: str = Field(..., description="模型名")
    algo: str = Field(..., description="linear / mlp / lstm / ...")
    ts_code: str
    start_date: str   # YYYY-MM-DD or YYYYMMDD
    end_date: str
    window_size: int = 20
    train_ratio: float = 0.8
    epochs: int = 50
    lr: float = 1e-3
    feature_set: str = Field("tech", description="basic(5维) / tech(25维技术指标)")
    hyper: Dict[str, Any] = Field(default_factory=dict)
    note: Optional[str] = None


def _norm_date(s: str) -> str:
    s = (s or "").replace("-", "").replace("/", "")
    return f"{s[:4]}-{s[4:6]}-{s[6:8]}"


def _load_bars(db: Session, ts_code: str, start: str, end: str) -> List[Dict]:
    """读取日线（自动选择有数据的复权类型）。"""
    candidates = ["qfq", "none", "hfq"]
    for adj in candidates:
        rows = (
            db.query(DailyBar)
            .filter(DailyBar.ts_code == ts_code, DailyBar.adj_type == adj)
            .filter(DailyBar.trade_date >= start)
            .filter(DailyBar.trade_date <= end)
            .order_by(DailyBar.trade_date.asc())
            .all()
        )
        if rows:
            return [
                {
                    "trade_date": r.trade_date.isoformat() if r.trade_date else None,
                    "close": r.close, "high": r.high, "low": r.low,
                    "vol": r.vol, "pct_chg": r.pct_chg,
                }
                for r in rows
            ]
    return []


def _train_worker(req: TrainRequest, task_id: str):
    """后台线程：完整训练 + 评估 + 保存。"""
    task = REGISTRY.get(task_id)
    if not task:
        return
    db = SessionLocal()
    try:
        task.status = "running"
        task.started_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        task.progress_msg = "加载行情数据..."
        task.progress = 0.05

        s_date = _norm_date(req.start_date)
        e_date = _norm_date(req.end_date)
        bars = _load_bars(db, req.ts_code, s_date, e_date)
        if len(bars) < req.window_size + 5:
            raise RuntimeError(f"数据不足：仅 {len(bars)} 条，需要至少 {req.window_size + 5} 条")

        task.progress_msg = f"构造特征（{len(bars)} 条 → 滑动窗口 {req.window_size}）..."
        task.progress = 0.10

        flatten = (req.algo.lower() not in {"lstm", "gru", "cnn1d", "transformer"})
        ds = make_dataset(bars, window_size=req.window_size,
                          train_ratio=req.train_ratio, flatten=flatten,
                          feature_set=req.feature_set)
        n_train, n_test = ds["n_train"], ds["n_test"]
        if n_test < 1:
            raise RuntimeError("测试样本数为 0，请扩大时间段或减小 train_ratio")

        task.progress_msg = f"构建 {req.algo.upper()} 模型..."
        task.progress = 0.15

        input_dim = req.window_size * ds["n_features"]
        model = build_model(
            req.algo,
            input_dim=input_dim,
            n_features=ds["n_features"],
            window_size=req.window_size,
            hyper=req.hyper or {},
        )

        task.progress_msg = "训练中..."

        def _on_epoch(ep: int, loss: float):
            task.epochs_done = ep
            task.losses.append(loss)
            # 测试集 loss（每 epoch 一次）
            try:
                X_te, y_te = ds["X_test"], ds["y_test"]
                if X_te.shape[0] > 0:
                    pred = model.predict(X_te)
                    val_loss = float(np.mean((pred - y_te) ** 2))
                    task.val_losses.append(val_loss)
            except Exception:
                pass
            ratio = ep / max(req.epochs, 1)
            task.progress = 0.15 + 0.75 * ratio
            task.progress_msg = f"训练 epoch {ep}/{req.epochs} · loss={loss:.6f}"

        model.fit(ds["X_train"], ds["y_train"],
                  epochs=req.epochs, lr=req.lr, on_epoch_end=_on_epoch)

        # 评估（用测试集）
        task.progress_msg = "评估测试集..."
        task.progress = 0.92
        pred_test_norm = model.predict(ds["X_test"])
        pred_test_real = ds["scaler"].inverse_close(pred_test_norm)
        metrics = compute_metrics(ds["real_test_y"], pred_test_real,
                                  prev_close=ds.get("prev_test_close"))
        task.metrics = metrics

        # 训练集拟合（用于历史曲线展示）
        pred_train_norm = model.predict(ds["X_train"])
        pred_train_real = ds["scaler"].inverse_close(pred_train_norm)

        # 写 DB
        task.progress_msg = "保存模型..."
        task.progress = 0.96
        stock = db.query(Stock).filter(Stock.ts_code == req.ts_code).first()
        nm = NeuralModel(
            name=req.name,
            algo=req.algo.lower(),
            ts_code=req.ts_code,
            stock_name=stock.name if stock else None,
            start_date=datetime.strptime(s_date, "%Y-%m-%d").date(),
            end_date=datetime.strptime(e_date, "%Y-%m-%d").date(),
            window_size=req.window_size,
            train_ratio=req.train_ratio,
            epochs=req.epochs,
            lr=req.lr,
            hyper_json=json.dumps(req.hyper or {}, ensure_ascii=False),
            n_train=n_train,
            n_test=n_test,
            train_loss=float(task.losses[-1]) if task.losses else None,
            val_loss=float(task.val_losses[-1]) if task.val_losses else None,
            mae=metrics["mae"],
            rmse=metrics["rmse"],
            mape=metrics["mape"],
            r2=metrics["r2"],
            dir_acc=metrics["dir_acc"],
            up_precision=metrics.get("up_precision"),
            up_recall=metrics.get("up_recall"),
            big_move_acc=metrics.get("big_move_acc"),
            pct_mae=metrics.get("pct_mae"),
            strategy_return=metrics.get("strategy_return"),
            buyhold_return=metrics.get("buyhold_return"),
            alpha=metrics.get("alpha"),
            feature_set=req.feature_set,
            note=req.note,
        )
        db.add(nm)
        db.commit()
        db.refresh(nm)

        # 保存 artifact
        artifact = {
            "model_state": model.state_dict(),
            "scaler": ds["scaler"].to_dict(),
            "window_size": req.window_size,
            "n_features": ds["n_features"],
            "feature_names": ds["feature_names"],
            "feature_set": ds.get("feature_set", "tech"),
            "flatten": flatten,
            # 缓存训练/测试预测值，预测时无需重训
            "history": {
                "dates_train": ds["dates_train"],
                "dates_test": ds["dates_test"],
                "real_train_y": ds["real_train_y"].tolist(),
                "real_test_y": ds["real_test_y"].tolist(),
                "prev_test_close": ds["prev_test_close"].tolist(),
                "pred_train": pred_train_real.tolist(),
                "pred_test": pred_test_real.tolist(),
            },
        }
        nm.artifact_path = save_model_artifact(nm.id, artifact)
        db.commit()

        task.model_id = nm.id
        task.status = "succeeded"
        task.progress = 1.0
        task.progress_msg = f"完成 · MAE={metrics['mae']:.4f} · 方向准确率={metrics['dir_acc']:.1f}%"
        task.finished_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    except Exception as e:
        logger.exception("训练失败：%s", e)
        task.status = "failed"
        task.error = str(e)
        task.progress_msg = "失败"
        task.finished_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    finally:
        db.close()


@router.post("/train")
def submit_train(req: TrainRequest):
    valid_algos = {a["key"] for a in ALGO_META}
    if req.algo.lower() not in valid_algos:
        raise HTTPException(400, f"不支持的算法：{req.algo}（有效：{', '.join(sorted(valid_algos))}）")
    if req.epochs < 1:
        raise HTTPException(400, "epochs 必须 >= 1")
    if not (0.5 <= req.train_ratio <= 0.95):
        raise HTTPException(400, "train_ratio 应在 [0.5, 0.95]")

    task = REGISTRY.create(req.model_dump(), total_epochs=req.epochs)
    th = threading.Thread(target=_train_worker, args=(req, task.task_id), daemon=True)
    th.start()
    return {"success": True, "task_id": task.task_id, "status": task.status}


@router.get("/train/tasks/{tid}")
def get_train_task(tid: str):
    task = REGISTRY.get(tid)
    if not task:
        raise HTTPException(404, f"任务不存在：{tid}")
    return task.to_dict()


@router.get("/train/tasks")
def list_train_tasks(limit: int = 30):
    return {"items": [t.to_dict() for t in REGISTRY.list(limit)]}


# ============================================================
# 模型管理
# ============================================================
def _model_to_dict(m: NeuralModel) -> Dict:
    return {
        "id": m.id,
        "name": m.name,
        "algo": m.algo,
        "ts_code": m.ts_code,
        "stock_name": m.stock_name,
        "start_date": m.start_date.isoformat() if m.start_date else None,
        "end_date": m.end_date.isoformat() if m.end_date else None,
        "window_size": m.window_size,
        "train_ratio": m.train_ratio,
        "epochs": m.epochs,
        "lr": m.lr,
        "hyper": json.loads(m.hyper_json) if m.hyper_json else {},
        "n_train": m.n_train,
        "n_test": m.n_test,
        "train_loss": m.train_loss,
        "val_loss": m.val_loss,
        "mae": m.mae,
        "rmse": m.rmse,
        "mape": m.mape,
        "r2": m.r2,
        "dir_acc": m.dir_acc,
        "up_precision": m.up_precision,
        "up_recall": m.up_recall,
        "big_move_acc": m.big_move_acc,
        "pct_mae": m.pct_mae,
        "strategy_return": m.strategy_return,
        "buyhold_return": m.buyhold_return,
        "alpha": m.alpha,
        "feature_set": m.feature_set or "tech",
        "note": m.note,
        "created_at": m.created_at.strftime("%Y-%m-%d %H:%M:%S") if m.created_at else None,
    }


@router.get("/models")
def list_models(
    algo: Optional[str] = None,
    ts_code: Optional[str] = None,
    keyword: Optional[str] = None,
    db: Session = Depends(get_db),
):
    q = db.query(NeuralModel)
    if algo:
        q = q.filter(NeuralModel.algo == algo)
    if ts_code:
        q = q.filter(NeuralModel.ts_code == ts_code)
    if keyword:
        kw = f"%{keyword.strip()}%"
        from sqlalchemy import or_
        q = q.filter(or_(NeuralModel.name.like(kw), NeuralModel.ts_code.like(kw),
                         NeuralModel.stock_name.like(kw)))
    rows = q.order_by(NeuralModel.created_at.desc()).limit(200).all()
    return {"total": len(rows), "items": [_model_to_dict(r) for r in rows]}


@router.get("/models/{mid}")
def get_model(mid: int, db: Session = Depends(get_db)):
    m = db.query(NeuralModel).filter(NeuralModel.id == mid).first()
    if not m:
        raise HTTPException(404, f"模型不存在：{mid}")
    out = _model_to_dict(m)
    # 附带训练/测试历史曲线
    try:
        art = load_model_artifact(mid)
        out["history"] = art.get("history", {})
    except FileNotFoundError:
        out["history"] = None
    return out


@router.delete("/models/{mid}")
def delete_model(mid: int, db: Session = Depends(get_db)):
    m = db.query(NeuralModel).filter(NeuralModel.id == mid).first()
    if not m:
        raise HTTPException(404, f"模型不存在：{mid}")
    remove_model_artifact(mid)
    db.delete(m)
    db.commit()
    return {"success": True, "deleted": mid}


# ============================================================
# 推理
# ============================================================
class PredictRequest(BaseModel):
    model_config = {"protected_namespaces": ()}

    model_id: int
    test_start: Optional[str] = None    # 可选：指定一段历史区间做对比
    test_end: Optional[str] = None
    future_days: int = 10               # 未来预测多少日（递归滚动）


@router.post("/predict")
def predict(req: PredictRequest, db: Session = Depends(get_db)):
    m = db.query(NeuralModel).filter(NeuralModel.id == req.model_id).first()
    if not m:
        raise HTTPException(404, f"模型不存在：{req.model_id}")
    try:
        art = load_model_artifact(req.model_id)
    except FileNotFoundError:
        raise HTTPException(404, "模型权重文件丢失")

    from app.ml.features import FeatureScaler, _build_feature_matrix
    from app.ml.models import load_model_from_state

    model = load_model_from_state(art["model_state"])
    scaler = FeatureScaler.from_dict(art["scaler"])
    window_size = int(art["window_size"])
    n_features = int(art["n_features"])
    flatten = bool(art.get("flatten", True))
    feature_set = str(art.get("feature_set", "basic"))   # 兼容旧模型默认 basic

    out: Dict[str, Any] = {
        "model": _model_to_dict(m),
        "history": art.get("history", {}),       # 原训练区间的拟合曲线
        "test_segment": None,
        "future": None,
    }

    # ============ A. 自定义历史区间对比（可选）============
    if req.test_start and req.test_end:
        s_date = _norm_date(req.test_start)
        e_date = _norm_date(req.test_end)
        bars = _load_bars(db, m.ts_code, s_date, e_date)
        if len(bars) >= window_size + 1:
            feat, dates, _ = _build_feature_matrix(bars, feature_set=feature_set)
            feat_n = scaler.transform(feat)
            T = feat_n.shape[0]
            X_list, dates_target, y_real, prev_real = [], [], [], []
            for t in range(window_size, T):
                X_list.append(feat_n[t - window_size : t])
                dates_target.append(dates[t])
                y_real.append(feat[t, 0])
                prev_real.append(feat[t - 1, 0])
            X_arr = np.array(X_list, dtype=np.float64)
            if not flatten:
                X_arr = X_arr.reshape(-1, window_size, n_features)
            else:
                X_arr = X_arr.reshape(-1, window_size * n_features)
            pred_norm = model.predict(X_arr)
            pred_real = scaler.inverse_close(pred_norm).tolist()
            metrics = compute_metrics(np.array(y_real), np.array(pred_real),
                                      prev_close=np.array(prev_real))
            out["test_segment"] = {
                "dates": dates_target,
                "actual": y_real,
                "predicted": pred_real,
                "prev_close": prev_real,
                "metrics": metrics,
                "n": len(dates_target),
            }

    # ============ B. 未来 N 日递归预测 ============
    if req.future_days and req.future_days > 0:
        # 取最近足够多的真实日线（多取一些便于算指标）
        need_bars = max(window_size + 80, 120)   # 算 MA60/RSI 等需要的历史
        recent_bars = (
            db.query(DailyBar)
            .filter(DailyBar.ts_code == m.ts_code, DailyBar.adj_type == "qfq")
            .order_by(DailyBar.trade_date.desc())
            .limit(need_bars)
            .all()
        )
        if not recent_bars:
            recent_bars = (
                db.query(DailyBar)
                .filter(DailyBar.ts_code == m.ts_code)
                .order_by(DailyBar.trade_date.desc())
                .limit(need_bars)
                .all()
            )
        recent_bars = list(reversed(recent_bars))
        if len(recent_bars) >= window_size + 1:
            bars_dict = [
                {"trade_date": r.trade_date.isoformat(), "close": r.close, "high": r.high,
                 "low": r.low, "vol": r.vol, "pct_chg": r.pct_chg}
                for r in recent_bars
            ]
            feat, dates, _ = _build_feature_matrix(bars_dict, feature_set=feature_set)
            anchor_close = float(feat[-1, 0])
            anchor_date = dates[-1]

            from datetime import timedelta
            future_dates: List[str] = []
            future_preds: List[float] = []
            last_date = datetime.strptime(anchor_date, "%Y-%m-%d").date()
            sim_bars = list(bars_dict)   # 拷贝，逐步追加预测

            for step in range(req.future_days):
                # 用当前完整 sim_bars 重新构特征 → 取末尾 window 行
                feat_step, _, _ = _build_feature_matrix(sim_bars, feature_set=feature_set)
                feat_step_n = scaler.transform(feat_step)
                X_in = feat_step_n[-window_size:]
                if flatten:
                    X_in_arr = X_in.reshape(1, -1)
                else:
                    X_in_arr = X_in.reshape(1, window_size, n_features)
                pred_n = float(model.predict(X_in_arr)[0])
                pred_real = float(scaler.inverse_close(np.array([pred_n]))[0])
                future_preds.append(pred_real)

                # 推下一交易日
                last_date += timedelta(days=1)
                while last_date.weekday() >= 5:
                    last_date += timedelta(days=1)
                future_dates.append(last_date.isoformat())

                # 把预测追加为新 bar，用前一日值近似 high/low/vol
                last_bar = sim_bars[-1]
                last_close = float(last_bar.get("close") or pred_real)
                pct_chg_est = (pred_real - last_close) / max(abs(last_close), 1e-9) * 100
                sim_bars.append({
                    "trade_date": last_date.isoformat(),
                    "close": pred_real,
                    "high": max(pred_real, last_close),   # 简化估算
                    "low": min(pred_real, last_close),
                    "vol": last_bar.get("vol") or 0,
                    "pct_chg": pct_chg_est,
                })

            out["future"] = {
                "anchor_date": anchor_date,
                "anchor_close": anchor_close,
                "dates": future_dates,
                "predicted": future_preds,
                "days": req.future_days,
            }

    return out


# ============================================================
# Ensemble — 模型融合
# ============================================================
class EnsembleRequest(BaseModel):
    model_config = {"protected_namespaces": ()}

    model_ids: List[int] = Field(..., min_length=2, description="参与融合的模型 ID")
    weights: Optional[List[float]] = Field(None, description="权重（默认等权或按 1/MAE 加权）")
    weight_strategy: str = Field("inverse_mae", description="equal / inverse_mae / custom")
    test_start: Optional[str] = None
    test_end: Optional[str] = None
    future_days: int = 10


@router.post("/ensemble")
def ensemble_predict(req: EnsembleRequest, db: Session = Depends(get_db)):
    """融合多个已保存模型的预测：把它们对同一区间的预测加权平均。

    返回：每个子模型的预测 + 融合后的预测 + 融合指标。
    """
    if len(req.model_ids) < 2:
        raise HTTPException(400, "至少选 2 个模型做融合")

    models_ = db.query(NeuralModel).filter(NeuralModel.id.in_(req.model_ids)).all()
    if len(models_) != len(req.model_ids):
        found_ids = {m.id for m in models_}
        missing = [i for i in req.model_ids if i not in found_ids]
        raise HTTPException(404, f"模型不存在：{missing}")

    # 必须是同一标的（否则融合无意义）
    ts_codes = {m.ts_code for m in models_}
    if len(ts_codes) > 1:
        raise HTTPException(400, f"参与融合的模型必须同一标的，当前包含：{ts_codes}")
    ts_code = list(ts_codes)[0]

    # 计算权重
    if req.weight_strategy == "equal":
        weights = np.ones(len(models_)) / len(models_)
    elif req.weight_strategy == "custom" and req.weights:
        if len(req.weights) != len(models_):
            raise HTTPException(400, "权重个数必须等于模型个数")
        w = np.array(req.weights, dtype=np.float64)
        weights = w / (w.sum() + 1e-12)
    else:  # inverse_mae（默认）
        maes = np.array([m.mae or 1.0 for m in models_], dtype=np.float64)
        inv = 1.0 / np.maximum(maes, 1e-6)
        weights = inv / inv.sum()

    # 把模型 id → weight 的对应关系按 req.model_ids 重排
    id_order = {m.id: i for i, m in enumerate(models_)}
    weights_ordered = np.array([weights[id_order[mid]] for mid in req.model_ids])

    # 子模型分别预测
    sub_preds: List[Dict[str, Any]] = []
    seg_dates_ref: Optional[List[str]] = None
    seg_actual_ref: Optional[List[float]] = None
    fut_dates_ref: Optional[List[str]] = None

    for mid in req.model_ids:
        m = next(x for x in models_ if x.id == mid)
        pr = predict(PredictRequest(
            model_id=mid,
            test_start=req.test_start, test_end=req.test_end,
            future_days=req.future_days,
        ), db=db)
        seg = pr.get("test_segment")
        fut = pr.get("future")

        seg_dates = seg["dates"] if seg else (pr["history"]["dates_test"] if pr.get("history") else [])
        seg_actual = seg["actual"] if seg else (pr["history"]["real_test_y"] if pr.get("history") else [])
        seg_pred = seg["predicted"] if seg else (pr["history"]["pred_test"] if pr.get("history") else [])

        if seg_dates_ref is None and seg_dates:
            seg_dates_ref = seg_dates
            seg_actual_ref = seg_actual
        if fut_dates_ref is None and fut:
            fut_dates_ref = fut["dates"]

        sub_preds.append({
            "model_id": mid,
            "name": m.name,
            "algo": m.algo,
            "weight": float(weights_ordered[req.model_ids.index(mid)]),
            "seg_pred": seg_pred,
            "fut_pred": fut["predicted"] if fut else [],
            "fut_anchor_close": fut["anchor_close"] if fut else None,
            "fut_anchor_date": fut["anchor_date"] if fut else None,
        })

    # 加权融合（取所有子模型预测序列的最短长度）
    seg_min = min((len(s["seg_pred"]) for s in sub_preds if s["seg_pred"]), default=0)
    fut_min = min((len(s["fut_pred"]) for s in sub_preds if s["fut_pred"]), default=0)

    fused_seg = []
    if seg_min > 0:
        seg_arr = np.array([s["seg_pred"][:seg_min] for s in sub_preds])  # (M, seg_min)
        fused_seg = (weights_ordered[:, None] * seg_arr).sum(axis=0).tolist()

    fused_fut = []
    if fut_min > 0:
        fut_arr = np.array([s["fut_pred"][:fut_min] for s in sub_preds])
        fused_fut = (weights_ordered[:, None] * fut_arr).sum(axis=0).tolist()

    # 融合指标
    metrics = None
    if fused_seg and seg_actual_ref:
        n = min(len(fused_seg), len(seg_actual_ref))
        if n > 0:
            metrics = compute_metrics(np.array(seg_actual_ref[:n]), np.array(fused_seg[:n]))

    return {
        "ts_code": ts_code,
        "weight_strategy": req.weight_strategy,
        "weights": weights_ordered.tolist(),
        "models": [{"id": s["model_id"], "name": s["name"], "algo": s["algo"], "weight": s["weight"]}
                   for s in sub_preds],
        "test_segment": {
            "dates": seg_dates_ref or [],
            "actual": seg_actual_ref or [],
            "fused": fused_seg,
            "subs": [{"id": s["model_id"], "name": s["name"], "algo": s["algo"], "predicted": s["seg_pred"][:seg_min]} for s in sub_preds],
            "metrics": metrics,
        } if seg_dates_ref else None,
        "future": {
            "dates": fut_dates_ref or [],
            "fused": fused_fut,
            "subs": [{"id": s["model_id"], "name": s["name"], "algo": s["algo"], "predicted": s["fut_pred"][:fut_min]} for s in sub_preds],
            "anchor_date": next((s["fut_anchor_date"] for s in sub_preds if s["fut_anchor_date"]), None),
            "anchor_close": next((s["fut_anchor_close"] for s in sub_preds if s["fut_anchor_close"]), None),
        } if fut_dates_ref else None,
    }

