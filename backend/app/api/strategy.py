"""策略 API：解析、保存、列出、模板、LLM 解析。"""
from __future__ import annotations

import json
import re
from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.llm.strategy_llm import parse_via_llm, parse_multi_via_llm
from app.llm.client import LLMNotConfigured
from app.models import Strategy as StrategyModel
from app.schemas import (
    StrategyOut,
    StrategyParseRequest,
    StrategyParseResponse,
    StrategyRule,
    StrategySaveRequest,
)
from app.strategy.parser import parse as parse_strategy
from app.strategy.templates import list_templates, get_template

router = APIRouter(prefix="/api/strategy", tags=["strategy"])


@router.get("/templates")
def templates() -> List[Dict[str, Any]]:
    """默认策略模板列表。"""
    return list_templates()


@router.get("/templates/{key}")
def template_one(key: str):
    t = get_template(key)
    if not t:
        raise HTTPException(status_code=404, detail="模板不存在")
    return t


@router.post("/parse", response_model=StrategyParseResponse)
def parse(req: StrategyParseRequest):
    """关键词规则解析（不调用 LLM，零延迟）。"""
    ok, rule, msg = parse_strategy(req.description)
    return StrategyParseResponse(success=ok, rule=rule, message=msg)


@router.post("/parse_llm", response_model=StrategyParseResponse)
def parse_llm(req: StrategyParseRequest):
    """使用 LLM（硅基流动）解析复杂策略描述。"""
    try:
        rule = parse_via_llm(req.description)
        return StrategyParseResponse(success=True, rule=rule, message="LLM 解析成功")
    except LLMNotConfigured as e:
        return StrategyParseResponse(success=False, message=str(e))
    except Exception as e:
        return StrategyParseResponse(success=False, message=f"LLM 解析失败：{e}")


# === V0.6.2：多策略解析 ===
class MultiParseResponse(BaseModel):
    success: bool
    rules: List[StrategyRule] = []
    message: str = ""
    used_llm: bool = False


# 多策略分隔符：；;\n 或编号"策略1：" "1) " "1." 或顿号、逗号
_SPLIT_RE = re.compile(r"[\n；;]+|(?:策略\s*\d+[：:.\s])|(?:^|\s)\d+[\)\.\s]")


def _split_segments(text: str) -> List[str]:
    """启发式切分：按；;\n 分号 + "策略N：" + "1)/1." 等，落到一个个子描述。"""
    if not text:
        return []
    # 先粗切
    parts = re.split(r"[\n；;]+", text)
    # 再对每段处理"策略1："/"1)"前缀
    out: List[str] = []
    for p in parts:
        p = p.strip()
        if not p:
            continue
        # 拆分 "策略1：xxx 策略2：yyy"
        sub_parts = re.split(r"策略\s*\d+\s*[：:．\.]\s*", p)
        sub_parts = [sp.strip() for sp in sub_parts if sp.strip()]
        if len(sub_parts) > 1:
            out.extend(sub_parts)
            continue
        # 拆分 "1) xxx 2) yyy"
        sub_parts = re.split(r"(?:^|\s)\d+[\)）\.]\s*", p)
        sub_parts = [sp.strip() for sp in sub_parts if sp.strip()]
        if len(sub_parts) > 1:
            out.extend(sub_parts)
        else:
            out.append(p)
    return out


@router.post("/parse_multi", response_model=MultiParseResponse)
def parse_multi(req: StrategyParseRequest):
    """关键词解析多策略：按分隔符切分后逐段解析。"""
    text = (req.description or "").strip()
    if not text:
        return MultiParseResponse(success=False, message="策略描述不能为空")
    segments = _split_segments(text)
    if not segments:
        return MultiParseResponse(success=False, message="未识别到任何策略段")

    rules: List[StrategyRule] = []
    fail_msgs: List[str] = []
    for seg in segments:
        ok, rule, msg = parse_strategy(seg)
        if ok and rule:
            rules.append(rule)
        else:
            fail_msgs.append(f"「{seg[:30]}」: {msg}")

    if not rules:
        return MultiParseResponse(
            success=False,
            message="关键词解析未识别任何策略，请改用 LLM 解析。" + ("；".join(fail_msgs) if fail_msgs else ""),
        )
    msg = f"识别出 {len(rules)} 个策略"
    if fail_msgs:
        msg += f"（{len(fail_msgs)} 段无法识别，已忽略）"
    return MultiParseResponse(success=True, rules=rules, message=msg, used_llm=False)


@router.post("/parse_multi_llm", response_model=MultiParseResponse)
def parse_multi_llm(req: StrategyParseRequest):
    """LLM 多策略解析。"""
    try:
        rules = parse_multi_via_llm(req.description)
        return MultiParseResponse(
            success=True,
            rules=rules,
            message=f"LLM 解析成功，识别出 {len(rules)} 个策略",
            used_llm=True,
        )
    except LLMNotConfigured as e:
        return MultiParseResponse(success=False, message=str(e))
    except Exception as e:
        return MultiParseResponse(success=False, message=f"LLM 解析失败：{e}")


@router.post("/save", response_model=StrategyOut)
def save(req: StrategySaveRequest, db: Session = Depends(get_db)):
    s = StrategyModel(
        name=req.name,
        description=req.description,
        parsed_json=json.dumps(req.rule.model_dump(), ensure_ascii=False),
    )
    db.add(s)
    db.commit()
    db.refresh(s)
    return s


@router.get("/list", response_model=List[StrategyOut])
def list_strategies(db: Session = Depends(get_db)):
    return db.query(StrategyModel).order_by(StrategyModel.created_at.desc()).all()


@router.delete("/{sid}")
def delete_strategy(sid: int, db: Session = Depends(get_db)):
    s = db.query(StrategyModel).filter(StrategyModel.id == sid).first()
    if not s:
        raise HTTPException(status_code=404, detail="not found")
    db.delete(s)
    db.commit()
    return {"success": True}
