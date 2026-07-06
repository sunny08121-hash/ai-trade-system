"""LLM 客户端：硅基流动（SiliconFlow），OpenAI 兼容协议。"""
from __future__ import annotations

import json
import logging
import re
from typing import Any, Dict, List, Optional

from openai import OpenAI

from app.config import get_settings

logger = logging.getLogger(__name__)


class LLMNotConfigured(Exception):
    pass


# 模型回退链：主模型被禁用 / 不可用时，依次尝试以下备选
# 顺序：高质量 → 中等质量 → 兜底（小而稳）
_FALLBACK_MODELS: List[str] = [
    "Qwen/Qwen3-235B-A22B-Instruct-2507",
    "Qwen/Qwen2.5-72B-Instruct",
    "deepseek-ai/DeepSeek-V2.5",
    "Qwen/Qwen2.5-32B-Instruct",
    "Qwen/Qwen2.5-7B-Instruct",
    "THUDM/glm-4-9b-chat",
]


def _candidate_models(primary: Optional[str]) -> List[str]:
    """生成模型尝试顺序：primary 排首，其余去重补齐。"""
    seen, out = set(), []
    for m in [primary] + _FALLBACK_MODELS:
        if not m or m in seen:
            continue
        seen.add(m)
        out.append(m)
    return out


def _is_model_unavailable(err: Exception) -> bool:
    """判断异常是否属于"模型不可用/禁用/不存在"，应触发回退。"""
    msg = str(err).lower()
    keywords = ["model disabled", "model_not_found", "model not found",
                "no such model", "unsupported model", "30003"]
    if any(k in msg for k in keywords):
        return True
    # 403 / 404 通常代表模型层面的拒绝
    if " 403" in msg or " 404" in msg or "code: 403" in msg or "code: 404" in msg:
        return True
    return False


def _client() -> OpenAI:
    s = get_settings()
    if not s.llm_api_key:
        raise LLMNotConfigured("未配置 LLM_API_KEY，请在 backend/.env 中填入硅基流动 API Key")
    return OpenAI(api_key=s.llm_api_key, base_url=s.llm_base_url)


def chat_json(
    system_prompt: str,
    user_prompt: str,
    model: Optional[str] = None,
    temperature: float = 0.1,
) -> Dict[str, Any]:
    """让 LLM 输出严格 JSON 对象。失败时回退手动提取；模型不可用时自动切换备选模型。"""
    s = get_settings()
    cli = _client()
    last_err: Optional[Exception] = None

    for mdl in _candidate_models(model or s.llm_model):
        # 优先尝试 response_format=json_object
        try:
            rsp = cli.chat.completions.create(
                model=mdl,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=temperature,
                response_format={"type": "json_object"},
            )
        except Exception as e:
            if _is_model_unavailable(e):
                logger.warning("模型 %s 不可用，尝试下一个: %s", mdl, e)
                last_err = e
                continue
            logger.warning("json_object mode failed on %s, fallback to text: %s", mdl, e)
            try:
                rsp = cli.chat.completions.create(
                    model=mdl,
                    messages=[
                        {"role": "system", "content": system_prompt + "\n\n务必只输出一个 JSON 对象，不要任何额外文本或 markdown 代码块。"},
                        {"role": "user", "content": user_prompt},
                    ],
                    temperature=temperature,
                )
            except Exception as e2:
                if _is_model_unavailable(e2):
                    logger.warning("模型 %s 不可用（text 回退也失败），尝试下一个: %s", mdl, e2)
                    last_err = e2
                    continue
                raise

        text = rsp.choices[0].message.content or ""
        if mdl != (model or s.llm_model):
            logger.info("LLM JSON 调用最终使用回退模型: %s", mdl)
        return _extract_json(text)

    # 所有模型都失败
    raise last_err or RuntimeError("所有候选模型均不可用")


def chat_text(
    system_prompt: str,
    user_prompt: str,
    model: Optional[str] = None,
    temperature: float = 0.4,
) -> str:
    """让 LLM 输出自由文本（如 Markdown 报告）；模型不可用时自动切换备选模型。"""
    s = get_settings()
    cli = _client()
    last_err: Optional[Exception] = None

    for mdl in _candidate_models(model or s.llm_model):
        try:
            rsp = cli.chat.completions.create(
                model=mdl,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=temperature,
            )
            if mdl != (model or s.llm_model):
                logger.info("LLM 文本调用最终使用回退模型: %s", mdl)
            return (rsp.choices[0].message.content or "").strip()
        except Exception as e:
            if _is_model_unavailable(e):
                logger.warning("模型 %s 不可用，尝试下一个: %s", mdl, e)
                last_err = e
                continue
            raise

    raise last_err or RuntimeError("所有候选模型均不可用")


def _extract_json(text: str) -> Dict[str, Any]:
    text = text.strip()
    # 直接 parse
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    # 去 ```json ... ``` 包裹
    m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.S)
    if m:
        return json.loads(m.group(1))
    # 提取第一个 {...}
    m = re.search(r"\{.*\}", text, re.S)
    if m:
        return json.loads(m.group(0))
    raise ValueError(f"无法从 LLM 输出中提取 JSON: {text[:200]}")

