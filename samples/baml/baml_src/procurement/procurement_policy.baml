enum PolicyModality { 
  OBLIGATION 
  PROHIBITION 
  PERMISSION 
  RECOMMENDATION 
}


enum PolicySeverity {   
  LOW
  MEDIUM
  HIGH
  BLOCKING 
}


enum PolicyExprOp { 
  AND 
  OR 
  NOT 
  GT
  GTE
  LT
  LTE
  EQ
  NEQ
  IN
  CONTAINS 
}



class PolicyExpr {
  op PolicyExprOp? @description(#"Operator. Use EQ with b=true/false for boolean flags; GT/GTE/LT/LTE with n for numbers; IN with args for membership."# )
  field VarName? @description(#"Canonical scenario variable name. Use the VarName enum; do not invent variants."#)
  s string? @description(#"String literal for non-boolean comparisons."#)
  n float? @description(#"Numeric literal for comparisons."#)
  b bool? @description(#"Boolean literal for comparisons (prefer over string 'true'/'false')."#)
  args PolicyExpr[]? @description(#"Sub-expressions (AND/OR/NOT) or list elements for IN."#)
}



class PolicyRequiredInput {
  label string @description(#"Human-readable label for UI."#)
  type string @description(#"'text' | 'textarea' | 'number' | 'boolean' | 'date' | 'file' | 'select' | 'multiselect'."#)
  options  string []? @description(#"Enumerated choices for select inputs, when applicable."#)
  required_condition PolicyExpr? @description(#"Condition under which this input is required."#)
  citations string[] @description(#"Citations supporting this input; include the same chunk id. Must not be empty."#)
}

class PolicyException {
  condition PolicyExpr @description(#"'unless/except' condition that alters or bypasses the norm (e.g., legal_hold == true)."#)
  required_inputs PolicyRequiredInput[] @description(#"Inputs to collect when the exception applies."#)
}



template_string Generic_Policy_Sub_Prompt() #"
  You extract scenario-agnostic policy norms from policy text.

        Rules:
        - Detect modality from normative language: shall/must/required => OBLIGATION; prohibited/forbidden => PROHIBITION; may => PERMISSION; should => RECOMMENDATION.
        - Choose the best-matching Action enum value.
        - Do NOT emit norms from scope/intro sections without explicit normative cues.
        - Extract numeric parameters: use 'value' for single thresholds.         
        - Conditions and exception triggers MUST use the recursive Expr AST (no free-form strings):
        - GT/GTE/LT/LTE/EQ/NEQ with field+number/string/bool.
        - AND/OR/NOT using args[].
        - Example: Bcr_approved == true => { op: EQ, field: Bcr_approved, b: true }.
        - Example: Transfer_mechanism == 'BCR' => { op: EQ, field: Transfer_mechanism, s: "BCR" }.

        - if "unless/except" is mentioned, populate an PolicyExceptionPath.

        - For every RequiredInput under an exception, `required_condition` MUST equal the exception's `condition` (no placeholders).
        - Be conservative: don't invent exceptions when none exist

   
        - Be conservative; skip description that is not normative. 
        - CONTRAST: Do NOT emit a norm for a "Scope" bullet like "Exports from the EU/EEA are in scope" — this is contextual, not an action.

"#




enum Procurement_Policy_Action {
    PPA_1 @alias("Require_director_approval") @description(#"
        director approval 
    "#)
    PPA_2 @alias("Require_VP_approval") @description(#"
        vice president approval
    "#)

}


// Canonical variable and value enums
enum VarName {
  @@dynamic
}


class Procurement_Policy_Norm {

    modality PolicyModality @description(#"Detected from normative language of policy text."#)
    severity PolicySeverity @description(#"Risk/priority hint; default MEDIUM unless text indicates otherwise. PROHIBITION often BLOCKING."#)
        
    
    action Procurement_Policy_Action @description(#"identify the specific action required"#)
    subject string? @description(#" the subject required to conduct the action. Could be role, system etc"#)

    conditions PolicyExpr[]? @description(#"Trigger conditions using Expr nodes (b for booleans, n for numbers, s for strings)."#)
    exceptions PolicyException[]? @description(#"Model 'unless/except' with condition, required inputs, approvals; keep citations."#)
    

}

function ExtractPolicyNorm (description: string) -> Procurement_Policy_Norm {
    client CustomGPT4o
    prompt #"
        {{Generic_Policy_Sub_Prompt}}
        ---- policy text ----
        {{description}}
        ---- end policy ----


        {{ctx.output_format}}
    "#
}

