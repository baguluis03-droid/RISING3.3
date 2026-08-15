"""Economy Agent foundation.

The agent evaluates affordability, risk and economic explanations. It is pure:
it never mutates a save or pays money. Services remain responsible for ledger
writes. Final price calibration follows the dedicated economy QA evidence.
"""
from __future__ import annotations
from typing import Any, Dict, Mapping
from economy_catalog import category_exists, get_economy_catalog, stage_band

ECONOMY_AGENT_VERSION = "3.0D5.5F5C-economy-agent-v3"

def _num(value: Any) -> float:
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0

def assess_transaction(*, balance: Any, amount: Any, category: str, income: bool, context: Mapping[str, Any] | None = None) -> Dict[str, Any]:
    balance_n=max(0.0,_num(balance)); amount_n=max(0.0,_num(amount)); context=dict(context or {})
    valid=category_exists(category,income=income)
    after=balance_n + amount_n if income else balance_n-amount_n
    ratio=(amount_n/max(1.0,balance_n)) if not income else 0.0
    if income: risk="none"
    elif amount_n>balance_n: risk="unaffordable"
    elif ratio>=0.80: risk="critical"
    elif ratio>=0.45: risk="high"
    elif ratio>=0.20: risk="moderate"
    else: risk="low"
    stage=str(context.get("career_stage") or context.get("stage") or "unknown").lower()
    band=stage_band(stage)
    premium=(band.get("premium_single_budget") or [0,0])
    normal=(band.get("normal_single_budget") or [0,0])
    stage_scale="not_applicable"
    if not income:
        if amount_n <= float((normal+[0,0])[-1] or 0): stage_scale="normal_for_stage"
        elif amount_n <= float((premium+[0,0])[-1] or 0): stage_scale="premium_for_stage"
        else: stage_scale="transformational_for_stage"
    reasons=[]
    if not valid: reasons.append("Categoria econômica fora do catálogo canônico.")
    if risk=="unaffordable": reasons.append("O saldo atual não cobre a operação.")
    elif risk in {"critical","high"}: reasons.append("A operação compromete parcela elevada do caixa disponível, mas continua permitida se houver saldo.")
    if not income and risk != "unaffordable": reasons.append("Risco é informativo: o jogador pode confirmar qualquer gasto que consiga pagar.")
    if not income and stage_scale=="transformational_for_stage": reasons.append("O gasto está acima do orçamento premium de referência do estágio; isso não bloqueia a compra.")
    if context.get("expected_return") is not None and not income:
        expected=_num(context.get("expected_return")); roi=(expected-amount_n)/max(1.0,amount_n)
    else: roi=None
    return {"agent_version":ECONOMY_AGENT_VERSION,"valid_category":valid,"category":category,"income":income,"amount":round(amount_n,2),"balance_before":round(balance_n,2),"balance_after":round(after,2),"affordable":income or after>=0,"risk":risk,"stage":stage,"stage_scale":stage_scale,"stage_reference":band,"projected_roi":None if roi is None else round(roi,4),"reasons":reasons,"debug":{"catalog_version":get_economy_catalog()["version"],"cash_commitment_ratio":round(ratio,4)}}

