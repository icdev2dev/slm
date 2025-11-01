
from typing import Any, Dict, List, Optional, Tuple, Union
import copy

FIELD_SPEC: Dict[str, str] = {
    # Region (must be provided by host facts)
    "RegionRegionType": "string",
    "RegionMode": "string",
    "RegionLayout": "string",
    "RegionModality": "string",
    "RegionRequestedOutput": "string",
    "RegionAgentCount": "int",
    "RegionPresentationHints": "string[]",
    "RegionRequestedToolIds": "string[]",
    # Context
    "ContextDeviceType": "string",
    "ContextMicAvailable": "bool",
    "ContextCameraAvailable": "bool",
    "ContextRole": "string",
    "ContextFeatureTimelineEnabled": "bool",
    "ContextPolicyExternalToolsAllowed": "bool",
    "ContextPolicyGeo": "string",
    "ContextThemeVibeOverride": "string",
    "ContextOAuthConnected": "keyed-bool",  # dict[str,bool]
    # Agent (aggregated by host; for multi-agent, AND by default)
    "AgentCanChat": "bool",
    "AgentCanAudioIn": "bool",
    "AgentCanAudioOut": "bool",
    "AgentCanVideoIn": "bool",
    "AgentCanVideoOut": "bool",
    "AgentSupportsOneShot": "bool",
    "AgentHasHistoryEvents": "bool",
    "AgentSupportedModalities": "string[]",
    "AgentSupportedOutputFormats": "string[]",
    "AgentSupportedMimeTypes": "string[]",
}



GRID_COLUMNS_MIN = 1
GRID_COLUMNS_MAX = 6
SCORE_DELTA_MIN  = -50
SCORE_DELTA_MAX  = 50
PRIORITY_MIN     = 0
PRIORITY_MAX     = 100


_OP_EQ        = "EQ"
_OP_NEQ       = "NEQ"
_OP_GT        = "GT"
_OP_GTE       = "GTE"
_OP_LT        = "LT"
_OP_LTE       = "LTE"
_OP_IN        = "IN"
_OP_NOT_IN    = "NOT_IN"
_OP_HAS_ANY   = "HAS_ANY"
_OP_HAS_ALL   = "HAS_ALL"
_OP_CONTAINS  = "CONTAINS"
_OP_NOT_CONTAINS = "NOT_CONTAINS"

ORDER_OPS = {_OP_GT, _OP_GTE, _OP_LT, _OP_LTE}


def clamp(v: int, lo: int, hi: int) -> int:
    return max(lo, min(hi, v))

def _enum_val(x: Any) -> Any:
    try:
        return x.value
    except Exception:
        return x

def _field_key(f: Any) -> str:
    return str(_enum_val(f))

def _pick(o: Any, names: List[str]) -> Any:
    for n in names:
        if hasattr(o, n):
            return getattr(o, n)
        if isinstance(o, dict) and n in o:
            return o[n]
    return None

def _list(o: Any, names: List[str]) -> List[Any]:
    v = _pick(o, names)
    if v is None:
        return []
    return list(v)


def _expect_type(field: str) -> str:
    t = FIELD_SPEC.get(field)
    if not t:
       raise KeyError(f"Unknown FieldName: {field}")
    return t



def _get_fact(facts: Dict[Any, Any], field: str, k: Optional[str]) -> Any:
    if field in facts:
        left = facts[field]
    else:
        left = None
        for key in facts.keys():
            if _field_key(key) == field:
                left = facts[key]
                break
            if left is None:
                return None
            if _expect_type(field) == "keyed-bool":
                if not isinstance(left, dict) or not k:
                    return None
        return bool(left.get(k))
    return left




ef _normalize_rhs(cond: Any, field_type: str) -> Any:
s  = _pick(cond, ["s"])
n  = _pick(cond, ["n"])
b  = _pick(cond, ["b"])
ss = _pick(cond, ["ss"])
if field_type in ("bool","keyed-bool"):
if b is None: raise TypeError("Condition requires boolean 'b'")
return bool(b)
if field_type == "int":
if n is None: raise TypeError("Condition requires numeric 'n'")
return int(n)
if field_type == "string":
if s is None: raise TypeError("Condition requires string 's'")
return str(s)
if field_type == "string[]":
if ss is None: raise TypeError("Condition requires list 'ss'")
return list(ss)
raise TypeError(f"Unsupported field type: {field_type}")

def _cmp(op: str, left: Any, right: Any) -> bool:
if op == _OP_EQ:   return left == right
if op == _OP_NEQ:  return left != right
if op == _OP_GT:   return isinstance(left, (int,float)) and left >  right
if op == _OP_GTE:  return isinstance(left, (int,float)) and left >= right
if op == _OP_LT:   return isinstance(left, (int,float)) and left <  right
if op == _OP_LTE:  return isinstance(left, (int,float)) and left <= right
if op == _OP_IN:       return left in (right or [])
if op == _OP_NOT_IN:   return left not in (right or [])
if op == _OP_HAS_ANY:  return bool(set(left or []).intersection(set(right or [])))
if op == _OP_HAS_ALL:  return set(right or []).issubset(set(left or []))
if op == _OP_CONTAINS:
if isinstance(left, str) and isinstance(right, str): return right in left
if isinstance(left, list): return right in left
return False
if op == _OP_NOT_CONTAINS:
if isinstance(left, str) and isinstance(right, str): return right not in left
if isinstance(left, list): return right not in left
return False
raise ValueError(f"Unsupported operator {op}")

def _eval_condition(cond: Any, facts: Dict[Any, Any]) -> Tuple[bool, str, int]:
field = _field_key(getattr(cond, "field", _pick(cond, ["field"])))
op    = _enum_val(getattr(cond, "op", _pick(cond, ["op"])))
k     = _pick(cond, ["k"])
ftype = _expect_type(field)
left  = _get_fact(facts, field, k)
if left is None:
return False, (f"Missing fact for {field}" if k is None else f"Missing fact for {field}[{k}]"), 0
if op in ORDER_OPS and ftype != "int":
return False, f"Operator {op} requires numeric field, got {ftype} for {field}", 0
right = _normalize_rhs(cond, ftype)
ok = _cmp(op, left, right)
return ok, ("" if ok else f"{field} {op} failed (left={left}, right={right}, key={k})"), 1

def _eval_predicate(pred: Optional[Any], facts: Dict[Any, Any]) -> Tuple[bool, List[str], int, int]:
if pred is None:
return True, [], 0, 0
reasons: List[str] = []
all_list = _list(pred, ["allOf","all_of"])
any_list = _list(pred, ["anyOf","any_of"])
matched = 0
total   = 0
# allOf
all_ok = True
for c in all_list:
ok, r, t = _eval_condition(c, facts)
total += t
if ok:
matched += 1
else:
all_ok = False
if r: reasons.append(r)
# anyOf
any_ok = True
if any_list:
any_ok = False
any_reasons: List[str] = []
for c in any_list:
ok, r, t = _eval_condition(c, facts)
total += t
if ok:
matched += 1
any_ok = True
any_reasons = []
break
else:
if r: any_reasons.append(r)
if not any_ok:
reasons.extend(any_reasons)
return (all_ok and any_ok), reasons, matched, total


def evaluate_rna(region_id: str, facts: Dict[str, Any], manifests: List[Any], rules: List[Any], include_trace: bool = True,) -> Dict[str, Any]:
    """
        Returns:
        {
        "plan": {
        "regionId": str,
        "chosenRendererId": str,
        "strategy": dict,
        "fallbacksTried": [str],
        "matchedRuleIndexes": [int],
        "reasons": [str],
        },
        "trace": { ... detailed per-candidate trace ... }
        }
    """
    # Normalize commonly used facts to strings
    for k in ["RegionRegionType","RegionMode","RegionLayout","RegionModality","RegionRequestedOutput","ContextDeviceType","ContextRole","ContextPolicyGeo","ContextThemeVibeOverride"]:

        if k in facts and facts[k] is not None:
            facts[k] = _enum_val(facts[k])

    # Build initial candidates from manifests (support checks)
    candidates: Dict[str, Dict[str, Any]] = {}
    for m in manifests:
        rid = str(_enum_val(_pick(m, ["rendererId"])))
        support_ok, support_reasons = _supports_manifest(m, facts)
        defaults = _pick(m, ["defaults"]) or {}
        requires = _pick(m, ["requires"])
        fallbacks = [_enum_val(x) for x in _list(m, ["fallbacks"])]
        candidates[rid] = {
            "rendererId": rid,
            "manifest": m,
            "eligible": support_ok,   # will AND with requires + rules
            "reasons": [] + support_reasons,
            "score": 0,
            "strategy": _merge_strategy({}, defaults),
            "matchedRules": [],
            "matchedPreferPriorities": 0,
            "matchedSpecificity": 0,  # sum of matched conditions from applicable rules
            "fallbacks": fallbacks,
        }

    # Apply manifest.requires (hard gate, fail-closed)
    for rid, c in candidates.items():
        if not c["eligible"]:
            continue
        req = _pick(c["manifest"], ["requires"])
        if req:
            ok, reasons, matched, total = _eval_predicate(req, facts)
            if not ok:
                c["eligible"] = False
                c["reasons"].append(f"{rid}: manifest.requires failed: { '; '.join(reasons) }")
            c["matchedSpecificity"] += matched

    # Sort rules by (priority asc, index asc) for deterministic strategy merging,
    # but scoring uses their scoreDelta regardless of order.
    indexed_rules = list(enumerate(rules))

    def _rule_priority(r: Any) -> int:
        p = _pick(r, ["priority"])
        if p is None:
            return 50
        return clamp(int(p), PRIORITY_MIN, PRIORITY_MAX)

    indexed_rules.sort(key=lambda it: (_rule_priority(it[1]), it[0]))

    # Evaluate rules
    for idx, r in indexed_rules:
        # Guard by 'when'
        when_ok, when_reasons, when_matched, when_total = _eval_predicate(_pick(r, ["when"]), facts)
        if not when_ok:
            continue

        # Determine targets (None means all candidates)
        targets = [_enum_val(x) for x in _list(r, ["targets"])]
        targeted = set(targets) if targets else set(candidates.keys())

        # Evaluate rule components
        prohibit_pred = _pick(r, ["prohibit"])
        require_pred  = _pick(r, ["require"])
        prefer_pred   = _pick(r, ["prefer"])
        score_delta   = clamp(int(_pick(r, ["scoreDelta"]) or 0), SCORE_DELTA_MIN, SCORE_DELTA_MAX)
        strat_patch   = _pick(r, ["strategyPatch"])
        prio          = _rule_priority(r)

        for rid, c in candidates.items():
            if rid not in targeted:
                continue

            # If already ineligible, still allow adding reasons for visibility but skip further merging
            # Apply prohibit
            if prohibit_pred:
                ph_ok, ph_reasons, ph_matched, ph_total = _eval_predicate(prohibit_pred, facts)
                if ph_ok:
                    c["eligible"] = False
                    c["reasons"].append(f"{rid}: prohibited by rule {idx}")
                c["matchedSpecificity"] += ph_matched

            # Additional hard requires
            if c["eligible"] and require_pred:
                rq_ok, rq_reasons, rq_matched, rq_total = _eval_predicate(require_pred, facts)
                if not rq_ok:
                    c["eligible"] = False
                    c["reasons"].append(f"{rid}: rule {idx} require failed: { '; '.join(rq_reasons) }")
                c["matchedSpecificity"] += rq_matched

            # Preferences (soft)
            if c["eligible"] and prefer_pred:
                pf_ok, pf_reasons, pf_matched, pf_total = _eval_predicate(prefer_pred, facts)
                if pf_ok:
                    c["score"] += score_delta
                    c["matchedRules"].append(idx)
                    c["matchedPreferPriorities"] += prio
                    c["matchedSpecificity"] += pf_matched

            # Strategy patch (applies when 'when' holds, regardless of prefer)
            if c["eligible"] and strat_patch:
                c["strategy"] = _merge_strategy(c["strategy"], strat_patch)

    # Pick winner among eligible candidates
    eligible = [c for c in candidates.values() if c["eligible"]]
    trace: Dict[str, Any] = {}
    if include_trace:
        trace["candidates"] = []
        for c in candidates.values():
            trace["candidates"].append({
                "rendererId": c["rendererId"],
                "eligible": c["eligible"],
                "score": c["score"],
                "matchedRuleIndexes": list(c["matchedRules"]),
                "matchedPreferPrioritySum": c["matchedPreferPriorities"],
                "matchedSpecificity": c["matchedSpecificity"],
                "strategy": c["strategy"],
                "reasons": c["reasons"],
                "fallbacks": c["fallbacks"],
            })

    if not eligible:
        # No eligible renderers → choose a minimal safe renderer if present, otherwise report failure
        # You can hardcode a global safe renderer id here, e.g., "AgentChatRenderer" or "HistoryUnavailableRenderer"
        plan = {
            "regionId": region_id,
            "chosenRendererId": "HistoryUnavailableRenderer",
            "strategy": {},
            "fallbacksTried": [],
            "matchedRuleIndexes": [],
            "reasons": ["No eligible renderer; fell back to global safe default"],
        }
        return {"plan": plan, "trace": trace} if include_trace else {"plan": plan}

    # Tie-breakers: score desc, matchedPreferPriorities desc, matchedSpecificity desc, stable rendererId asc
    eligible.sort(key=lambda c: (-c["score"], -c["matchedPreferPriorities"], -c["matchedSpecificity"], c["rendererId"]))

    winner = eligible[0]
    plan = {
        "regionId": region_id,
        "chosenRendererId": winner["rendererId"],
        "strategy": winner["strategy"],
        "fallbacksTried": list(winner["fallbacks"]),
        "matchedRuleIndexes": list(winner["matchedRules"]),
        "reasons": list(winner["reasons"]),
    }
    return {"plan": plan, "trace": trace} if include_trace else {"plan": plan}
        