

from typing import List, Dict, Any, Optional, Tuple, Union

from baml_client.types import ImplicationRule, FieldName, Operator  # assumes you added these in BAML

# Operators supported by the engine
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

SET_OPS = {_OP_IN, _OP_NOT_IN, _OP_HAS_ANY, _OP_HAS_ALL}
ORDER_OPS = {_OP_GT, _OP_GTE, _OP_LT, _OP_LTE}
STRING_MATCH_OPS = {_OP_CONTAINS, _OP_NOT_CONTAINS}




FIELD_SPEC: Dict[str, str] = {
    # Region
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
    "ContextOAuthConnected": "keyed-bool",  # facts should be a dict[str,bool]
    # Agent (aggregated by host; e.g., all agents must satisfy)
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



def _enum_val(x: Any) -> Any:
    # Safely unwrap BAML enums (Operator, FieldName) to their string value
    try:
        return x.value
    except AttributeError:
        return x

def _field_key(f: Union[str, FieldName]) -> str:
    return str(_enum_val(f))




def _pick(o: Any, names: List[str]) -> Any:
    # Try attributes, then dict keys, in order
    for n in names:
        if hasattr(o, n): return getattr(o, n)
        if isinstance(o, dict) and n in o: return o[n]
    return None

def _list(o: Any, names: List[str]) -> List[Any]:
    v = _pick(o, names)
    if v is None: return []
    return list(v)


def _expect_type(field: str) -> str:
    t = FIELD_SPEC.get(field)
    if not t:
        raise KeyError(f"Unknown FieldName: {field}")
    return t

def _get_fact(facts: Dict[Any, Any], field: str, k: Optional[str]) -> Any:
    # Accept facts keyed by either the enum or the string
    # Prefer exact string key; else scan enum keys whose value matches.
    if field in facts:
        left = facts[field]
    else:
        # Try enum keys
        left = None
        for key in facts.keys():
            if _field_key(key) == field:
                left = facts[key]
                break
    if left is None:
        return None
    # Keyed fields: resolve by k
    if _expect_type(field) == "keyed-bool":
        if not isinstance(left, dict):
            return None
        if not k:
            return None
        return bool(left.get(k))
    return left



def _normalize_rhs(cond: Any, field_type: str) -> Any:
    s = _pick(cond, ["s"])
    n = _pick(cond, ["n"])
    b = _pick(cond, ["b"])
    ss = _pick(cond, ["ss"])
    if field_type in ("bool","keyed-bool"):
        if b is None: 
            raise TypeError("Condition requires boolean 'b'")
        return bool(b)
    if field_type == "int":
        if n is None: 
            raise TypeError("Condition requires numeric 'n'")
        return int(n)
    if field_type == "string":
        if s is None: 
            raise TypeError("Condition requires string 's'")
        return str(s)
    if field_type == "string[]":
        if ss is None: 
            raise TypeError("Condition requires list 'ss'")
        return list(ss)
    raise TypeError(f"Unsupported field type: {field_type}")

def _cmp(op: str, left: Any, right: Any) -> bool:
    # Handle lists vs strings for CONTAINS/NOT_CONTAINS
    if op == _OP_EQ:   return left == right
    if op == _OP_NEQ:  return left != right
    if op == _OP_GT:   return isinstance(left, (int, float)) and left >  right
    if op == _OP_GTE:  return isinstance(left, (int, float)) and left >= right
    if op == _OP_LT:   return isinstance(left, (int, float)) and left <  right
    if op == _OP_LTE:  return isinstance(left, (int, float)) and left <= right
    if op == _OP_IN:       return left in (right or [])
    if op == _OP_NOT_IN:   return left not in (right or [])
    if op == _OP_HAS_ANY:  return bool(set(left or []).intersection(set(right or [])))
    if op == _OP_HAS_ALL:  return set(right or []).issubset(set(left or []))
    if op == _OP_CONTAINS:
        if isinstance(left, str) and isinstance(right, str):
            return right in left
        if isinstance(left, list):
            return right in left
        return False
    if op == _OP_NOT_CONTAINS:
        if isinstance(left, str) and isinstance(right, str):
            return right not in left
        if isinstance(left, list):
            return right not in left
        return False
    raise ValueError(f"Unsupported operator {op}")

def _eval_condition(cond: Any, facts: Dict[Any, Any]) -> Tuple[bool, str]:
    field = _field_key(getattr(cond, "field"))
    op = _enum_val(getattr(cond, "op"))
    k = getattr(cond, "k", None)
    ftype = _expect_type(field)
    left = _get_fact(facts, field, k)
    if left is None:
        return False, f"Missing fact for {field}" if k is None else f"Missing fact for {field}[{k}]"
    # Type sanity for order ops
    if op in ORDER_OPS and ftype != "int":
        return False, f"Operator {op} requires numeric field, got {ftype} for {field}"
    # Prepare RHS and compare
    right = _normalize_rhs(cond, ftype)
    ok = _cmp(op, left, right)
    if ok:
        return True, ""
    # Friendly mismatch reason
    return False, f"{field} {op} failed (left={left}, right={right}, key={k})"



def _eval_predicate(pred: Optional[Any], facts: Dict[Any, Any]) -> Tuple[bool, List[str]]:
    if pred is None: 
        return True, []
    
    reasons: List[str] = []
    all_list = _list(pred, ["allOf","all_of"])
    any_list = _list(pred, ["anyOf","any_of"])
    # allOf: all must pass (or empty → True)
    all_ok = True
    for c in all_list:
        ok, r = _eval_condition(c, facts)
        if not ok:
            all_ok = False
            reasons.append(r or "allOf condition failed")
    # anyOf: at least one must pass (empty → True)
    any_ok = True
    if any_list:
        any_ok = False
        any_reasons: List[str] = []
        for c in any_list:
            ok, r = _eval_condition(c, facts)
            if ok:
                any_ok = True
                any_reasons = []
                break
            any_reasons.append(r or "anyOf condition failed")
        if not any_ok:
            reasons.extend(any_reasons)
    return (all_ok and any_ok), reasons





# ---- The engine ----

class GenericPolicyEngine:
    """
    Deterministic evaluator for compiled ImplicationRule[].
    Usage:
        engine = GenericPolicyEngine(compiled_rules)
        result = engine.evaluate(facts)
    """
    def __init__(self, rules: List[ImplicationRule], strict: bool = True, include_trace: bool = True):
        self.rules = rules
        self.strict = strict
        self.include_trace = include_trace

    def evaluate(self, facts: Dict[Any, Any]) -> Dict[str, Any]:
        matched: List[int] = []
        violated: List[int] = []
        reasons: List[str] = []
        trace: List[Dict[str, Any]] = [] if self.include_trace else None

        print(self.rules)
        
        for idx, r in enumerate(self.rules):
            when_pred = getattr(r.rule, "when", None)
            require_pred = getattr(r.rule, "require", None)
            original = getattr(r.rule, "original", "")


            when_ok, when_reasons = _eval_predicate(when_pred, facts)
            if not when_ok:
                if self.include_trace:
                    trace.append({
                        "index": idx, "applies": False, "original": original,
                        "when_reasons": when_reasons
                    })
                continue  # rule not applicable

            req_ok, req_reasons = _eval_predicate(require_pred, facts)
            if req_ok:
                matched.append(idx)
                if self.include_trace:
                    trace.append({
                        "index": idx, "applies": True, "satisfied": True,
                        "original": original, "require_reasons": []
                    })
            else:
                violated.append(idx)
                reasons.append(f"Rule {idx} violated: {original or 'requirement failed'}; details: { '; '.join(req_reasons) }")
                if self.include_trace:
                    trace.append({
                        "index": idx, "applies": True, "satisfied": False,
                        "original": original, "require_reasons": req_reasons
                    })

        result: Dict[str, Any] = {
            "valid": len(violated) == 0,
            "matchedRuleIndexes": matched,
            "violatedRuleIndexes": violated,
            "reasons": reasons,
        }
        if self.include_trace:
            result["trace"] = trace
        return result

