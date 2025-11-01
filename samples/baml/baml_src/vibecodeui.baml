enum RegionType {
    ListAgents @description(#"
        When unknown or ambiguous, prefer ListAgents
    "#)

    SpecificAgent @description(#"
        if there's only one agent in description.this is sometimes suffixed with agent instead of agents.
    "#)

    MultiAgent @description(#"
        if there is reference to multiple agents. only choose MultiAgent when the instruction clearly references multiple distinct agents or a set.
    "#)
    
    @@dynamic
}

enum Mode {
    Chat
    List
    History
    Detail
    EvaluationBoard
    @@dynamic
}

enum Layout {
    Compact
    Expanded
    Grid
    TimeLine
    Card
    Table
    @@dynamic
}

enum Vibe {
    Conversational
    Clean
    Corporate
    NightDark
    Reflective
    Festive
    Retro
    Minimalist 
    @@dynamic
}

enum Modality {
    Chat
    Audio
    Video
    OneShot
    @@dynamic
}

enum OutputFormat {
    Text
    JSON
    Table
    Chart
    Map
    Media
    @@dynamic
}

enum Action {
    Reply
    Assign
    Flag
    Organize 
    @@dynamic
}

enum PresentationHint {
    PreferTimeline
    PreferCards
    PreferGrid
    @@dynamic
}


class AuxGenericAgents {
    agentNames string[]? @description(#"
        a singular agent is sometimes prefixed with agent. for example a 'ship and post' agent is a singular agent. ship and post without 'agent' are multiple agents 
    "#)
}

class AuxRegionTypeAndAgentNames {
    regionType  RegionType
    genericAgentNames AuxGenericAgents

}

class Region {
    regionId string?
    regionType RegionType
    mode Mode?
    layout Layout?
    vibe Vibe?
    modality Modality?
    requestedOutput OutputFormat?
    agentId string?          
    agentIds string[]?       
    requestedToolIds string[]?
    presentation_hints PresentationHint[]?
    actions Action[]?
}





function ResolveRegionTypeAndAgentNames(instructions: string) -> AuxRegionTypeAndAgentNames {
    client CustomGPT4oMini
    prompt #"
        Given the natural language vibe coded instruction, figure out the region types and generic agent types if any.

        {{ctx.output_format}}


        -- INSTRUCTIONS --
        {{instructions}}
        -- END INSTRUCTIONS --       
    "#
}



function IsValidRegionTypeAndAgentNames (regionType:string, numAgents: int, rules: string[]) -> bool {
    client CustomGPT4oMini
    prompt #"


        You are given a RegionType and number of agents.
        -- Region Type: {{regionType}}, Number of Agents :  {{numAgents}}

        The function detects whether the combination of RegionTypes and number of agents is valid or not.

        Please return the values here 
        {{ctx.output_format}}
        
        Generally the function returns false unless ANY ONE of following conditions are met. 

            {% for rule in rules %}
            
             {{ rule }}

            {% endfor %}



    "#
}


function GetRegions (existingRegions: Region[], instructions: string) -> Region[] {
    client CustomGPT4oMini
    prompt #"

        You are given a set of existing regions (which can be a set of 0 regions) and instructions. Your job is to return a set of regions 
        that adds to existing regions, modifies/deletes  from existing regions or combinations thereof. 

        First copy all the existing regions into working memory. 
        Then, if required

        - modifies/deletes  from existing regions
        - adds to existing regions
        -- The defaults for actions is no action. 

        Please return the entire set of regions after add/modify/delete 
        
        {{ctx.output_format}}

        {{_.role("user")}}

        -- EXISTING REGIONS -- 
            {% for r in existingRegions %}
            
             {{ r }}

            {% endfor %}

        -- END EXISTING REGIONS -- 

        -- Instructions -- 
        {{instructions}}

        -- End Instructions -- 

    "#
}


enum ComparisonOp { 
    EQ 
    GT 
    GTE 
    LT 
    LTE 
    @@dynamic 
}

class CountConstraint { op ComparisonOp value int }

class RegionRule { 
    appliesTo RegionType 
    count CountConstraint 
    original string  
}
class RegionTypeValidity { 
    valid bool 
    reason string? 
    matchedRuleIndexes int[]? 
}

 

function CompileRegionRules (rules: string[]) -> RegionRule[] {
    client CustomGPT4oMini
    prompt #"

        You translate English policy rules about RegionType and agent count into strictly typed objects.

        Output format:
        {{ctx.output_format}}

        Allowed enumerations:
        - RegionType: ListAgents, SpecificAgent, MultiAgent
        - ComparisonOp: EQ, GT, GTE, LT, LTE

        Input:
        - rules: an ordered array of English strings. Each rule describes:
        - which RegionType it applies to (must be exactly one of the allowed values)
        - a count constraint about the number of agents

        Requirements:
        - Produce exactly one output item per input rule, in the same order, with field `index` matching the input index (0-based).
        - For each rule:
        - If you can parse it, set ok=true and return a RegionRule in `rule`.
        - If you cannot parse it or it refers to unknown RegionType, set ok=false and put a short message in `error`. Leave `rule` null.
        - Copy the exact English input into rule.original for traceability (when ok=true).
        - Never invent enum values. Only use the allowed RegionType and ComparisonOp values.
        - Do not add any extra keys anywhere.

        Normalization guidelines:
        - “zero”, “no agents”, “none” => count.op=EQ, count.value=0
        - “exactly 1”, “only one”, “a single agent”, “one agent” => EQ 1
        - “more than one” => GT 1
        - “more than N”, “> N” => GT N
        - “at least N”, “>= N”, “no fewer than N”, “N or more” => GTE N
        - “no more than N”, “at most N”, “<= N”, “N or fewer” => LTE N
        - “fewer than N”, “less than N”, “< N” => LT N
        - Accept numbers written as words for small integers (zero, one, two, three).
        - If the sentence includes multiple quantities, pick the one clearly tied to agents; otherwise mark ok=false.

        Examples:
        - Input: “If it is ListAgents, there should be 0 agents”
        => appliesTo=ListAgents, count={op: EQ, value: 0}
        - Input: “If it is SpecificAgent, there should be exactly 1 agent”
        => appliesTo=SpecificAgent, count={op: EQ, value: 1}
        - Input: “If it is MultiAgent, there should be MORE THAN ONE agent.”
        => appliesTo=MultiAgent, count={op: GT, value: 1}

        Now compile all input rules.

        -- RULES START --
        {% for r in rules %}
        {{ loop.index0 }}: {{ r }}
        {% endfor %}
        -- RULES END --

    "#
}


enum Operator { 
    EQ 
    NEQ 
    GT 
    GTE 
    LT 
    LTE 
    IN 
    NOT_IN 
    HAS_ANY 
    HAS_ALL 
    CONTAINS 
    NOT_CONTAINS 
    @@dynamic 
}

enum Scope { 
    Region 
    Context 
    Agent 
    @@dynamic 
}

enum FieldName { 
    RegionRegionType 
    RegionMode 
    RegionLayout 
    RegionModality 
    RegionRequestedOutput 
    RegionAgentCount 
    RegionPresentationHints 
    ContextDeviceType 
    ContextMicAvailable 
    ContextCameraAvailable 
    ContextRole 
    ContextFeatureTimelineEnabled 
    ContextPolicyExternalToolsAllowed 
    ContextPolicyGeo 
    ContextThemeVibeOverride 
    ContextOAuthConnected 
    AgentCanChat 
    AgentCanAudioIn 
    AgentCanAudioOut 
    AgentCanVideoIn 
    AgentCanVideoOut 
    AgentSupportsOneShot 
    AgentHasHistoryEvents 
    AgentSupportedModalities 
    AgentSupportedOutputFormats 
    AgentSupportedMimeTypes 
    @@dynamic 
}

class Condition { 
    field FieldName 
    op Operator 
    s string? // for string right-hand values 
    n int? // for numeric comparisons 
    b bool? // for booleans 
    ss string[]? // for set membership 
    k string? // optional key for keyed fields (e.g., toolId for ContextOAuthConnected) 
}
class Predicate { 
    allOf Condition[]? 
    anyOf Condition[]? 
}

class ImplicationRule { 
    when Predicate? 
    require Predicate 
    original string 
}

class ImplicationRuleCompilation { 
    ok bool 
    index int 
    rule ImplicationRule?
    error string? 
}

function CompileGenericPolicy(rules: string[]) -> ImplicationRuleCompilation[] {
    client CustomGPT4o
    prompt #"
        You translate English policy rules into strictly typed implication rules.

        Output format:
        {{ctx.output_format}}

        Shape and semantics
        - Produce exactly one output item per input rule, in the same order.
        - Each item: { ok bool; index int; rule ImplicationRule?; error string? }.
        - If parseable: ok=true; fill rule; error=null.
        - If not parseable: ok=false; rule=null; set a short error.
        - Copy the exact English input into rule.original when ok=true.
        - Never invent enum values or field names. Do not output any extra keys.

        Rule model (ImplicationRule)
        - when Predicate?   // optional trigger; if absent, rule applies unconditionally
        - require Predicate // mandatory consequence that must hold when 'when' is true
        - original string   // exact English input

        Predicate
        - { allOf Condition[]?, anyOf Condition[]? }
        - allOf: every condition must be true.
        - anyOf: at least one condition must be true.
        - If both are present, they are ANDed: allOf must pass AND anyOf must pass.

        Condition (right‑hand value typing)
        - { field FieldName, op Operator, s string?, n int?, b bool?, ss string[]?, k string? }
        - Exactly one of s, n, b, ss must be set per condition (based on the field type).
        - k is optional and only used for keyed checks (e.g., ContextOAuthConnected for a specific provider/tool).

        Allowed enumerations
        - FieldName (PascalCase, no dots):
        RegionRegionType, RegionMode, RegionLayout, RegionModality, RegionRequestedOutput, RegionAgentCount, RegionPresentationHints, RegionRequestedToolIds,
        ContextDeviceType, ContextMicAvailable, ContextCameraAvailable, ContextRole, ContextFeatureTimelineEnabled, ContextPolicyExternalToolsAllowed, ContextPolicyGeo, ContextThemeVibeOverride, ContextOAuthConnected,
        AgentCanChat, AgentCanAudioIn, AgentCanAudioOut, AgentCanVideoIn, AgentCanVideoOut, AgentSupportsOneShot, AgentHasHistoryEvents, AgentSupportedModalities, AgentSupportedOutputFormats, AgentSupportedMimeTypes
        - Operator:
        EQ, NEQ, GT, GTE, LT, LTE, IN, NOT_IN, HAS_ANY, HAS_ALL, CONTAINS, NOT_CONTAINS

        Allowed RHS values for specific fields
        - RegionRegionType.s: ListAgents | SpecificAgent | MultiAgent
        - RegionMode.s: Chat | List | History | Detail | EvaluationBoard
        - RegionLayout.s: Compact | Expanded | Grid | TimeLine | Card | Table
        - RegionModality.s: Chat | Audio | Video | OneShot
        - RegionRequestedOutput.s and AgentSupportedOutputFormats.ss: Text | JSON | Table | Chart | Map | Media
        - RegionPresentationHints.ss: PreferTimeline | PreferCards | PreferGrid
        - AgentSupportedModalities.ss: Chat | Audio | Video | OneShot
        - AgentSupportedMimeTypes.ss: MIME strings like application/json, text/markdown, image/png (freeform)
        - ContextDeviceType.s: values like mobile, desktop, tablet (freeform)
        - ContextRole.s: values like admin, user (freeform)
        - ContextPolicyGeo.s: region codes like EU, US (freeform)
        - RegionRequestedToolIds.ss: tool IDs like weather.getCurrent (freeform)
        - ContextOAuthConnected.b with k: provider/tool key (e.g., k=\"weather\")

        Normalization guidelines (map English → typed ops)
        - “is/equals/exactly/should be/must be” → op=EQ with s/b/n
        - “is not/must not/be different than” → op=NEQ (or NOT_IN for sets)
        - “one of/in” → op=IN with ss
        - “not in/none of” → op=NOT_IN with ss
        - “includes/contains/has” (set membership) → op=HAS_ANY with ss
        - “includes all/must include all” → op=HAS_ALL with ss
        - “contains substring” (strings) → op=CONTAINS with s
        - “does not contain substring” → op=NOT_CONTAINS with s
        - “more than N/greater than N” → GT N
        - “at least N/no fewer than N/N or more” → GTE N
        - “less than N/fewer than N” → LT N
        - “at most N/no more than N/N or fewer” → LTE N
        - number words (zero, one, two, three) → map to integers
        - If there is no explicit “if/when/only if/whenever”, treat the sentence as unconditional: omit when, place all conditions under require.

        Keyed checks
        - OAuth/tool connection: use { field=ContextOAuthConnected, op=EQ, b=true, k=\"<provider_or_tool_key>\" }.
        - Requested tool gating: use RegionRequestedToolIds with HAS_ANY/NOT_IN as appropriate.

        Ambiguity and errors
        - If a rule mixes unrelated intents or references fields/operators not in the allowed sets, set ok=false with a short error.
        - If you cannot identify which side is the trigger vs requirement, prefer: put environmental/contextual clauses in 'when' and enforce outcomes in 'require'. If still unclear, set ok=false.

        Examples (input → output sketch)
        1) “If it is MultiAgent, there must be more than one agent.”
        when:    allOf=[{field: RegionRegionType, op: EQ, s: \"MultiAgent\"}]
        require: allOf=[{field: RegionAgentCount, op: GT, n: 1}]
        2) “If modality is Audio, require mic available and the agent supports audio input.”
        when:    allOf=[{field: RegionModality, op: EQ, s: \"Audio\"}]
        require: allOf=[{field: ContextMicAvailable, op: EQ, b: true},
                        {field: AgentCanAudioIn, op: EQ, b: true}]
        3) “Timeline view requires history events and the feature flag.”
        when:    allOf=[{field: RegionMode, op: EQ, s: \"History\"},
                        {field: RegionLayout, op: EQ, s: \"TimeLine\"}]
        require: allOf=[{field: AgentHasHistoryEvents, op: EQ, b: true},
                        {field: ContextFeatureTimelineEnabled, op: EQ, b: true}]
        4) “If requested output is JSON, the agent must support JSON outputs.”
        when:    allOf=[{field: RegionRequestedOutput, op: EQ, s: \"JSON\"}]
        require: allOf=[{field: AgentSupportedOutputFormats, op: HAS_ANY, ss: [\"JSON\"]}]
        5) “Weather tool must be connected when requested.”
        when:    anyOf=[{field: RegionRequestedToolIds, op: HAS_ANY, ss: [\"weather.getCurrent\"]}]
        require: allOf=[{field: ContextOAuthConnected, op: EQ, b: true, k: \"weather\"}]
        6) “On mobile, video is not allowed.”
        when:    allOf=[{field: ContextDeviceType, op: EQ, s: \"mobile\"}]
        require: allOf=[{field: RegionModality, op: NEQ, s: \"Video\"}]

        Now compile all input rules.

        -- RULES START --
        {% for r in rules %}
        {{ loop.index0 }}: {{ r }}
        {% endfor %}
        -- RULES END --
            
    "#
}



enum RendererId {
    AgentChatRenderer
    AudioChatRenderer
    VideoChatRenderer
    OneShotRenderer
    AgentHistoryTimelineRenderer
    AgentHistoryListRenderer
    HistoryUnavailableRenderer
    CompareRenderer
    MultiAgentChatRenderer
    CardGridRenderer
    OrchestrationUnavailableRenderer
    @@dynamic
}

enum ChatComposerMode {
    Text
    Voice
    @@dynamic
}

enum TimelineDensity {
    Compact
    Comfortable
    Detailed
    @@dynamic
}

enum ViewerId {
    JSONViewer
    TableViewer
    ChartViewer
    MapViewer
    MediaViewer
    CodeViewer
    @@dynamic
}

class ViewerOverride {
    mime string
    viewerId ViewerId
}

class StrategyPatch {
    composerModes ChatComposerMode[]?         // e.g., ["Text","Voice"]
    gridColumns int?                          // host bounds check (e.g., 2..4)
    timelineDensity TimelineDensity?
    viewerOverrides ViewerOverride[]?         // MIME → viewer mapping
    quickActionToolIds string[]?              // hints only; never execution
}


class RnaRule {
    id string?
    priority int                 // 0..100; default 50 if omitted by compiler
    when Predicate?              // if absent → unconditional
    targets RendererId[]?        // scope to specific renderers; null = any eligible
    require Predicate?           // extra hard gates (ANDed)
    prefer Predicate?            // soft signal; if true, add scoreDelta
    scoreDelta int               // bounded (e.g., −50..+50)
    strategyPatch StrategyPatch? // safe knobs; last-wins merge
    prohibit Predicate?          // if true, mark target(s) ineligible
    original string
}

class RnaRuleCompilation {
    ok bool
    index int
    rule RnaRule?
    error string?
}

function CompileRnaRules(rules: string[]) -> RnaRuleCompilation[] {
    client CustomGPT4o
    prompt #"
        Translate English RNA selection/config rules into typed RnaRule objects.

        Output format:
        {{ctx.output_format}}

        Allowed enums:
        - RendererId: AgentChatRenderer, AudioChatRenderer, VideoChatRenderer, OneShotRenderer,
                    AgentHistoryTimelineRenderer, AgentHistoryListRenderer, HistoryUnavailableRenderer,
                    CompareRenderer, MultiAgentChatRenderer, CardGridRenderer, OrchestrationUnavailableRenderer
        - FieldName: RegionRegionType, RegionMode, RegionLayout, RegionModality, RegionRequestedOutput,
                    RegionAgentCount, RegionPresentationHints, RegionRequestedToolIds,
                    ContextDeviceType, ContextMicAvailable, ContextCameraAvailable, ContextRole,
                    ContextFeatureTimelineEnabled, ContextPolicyExternalToolsAllowed, ContextPolicyGeo,
                    ContextThemeVibeOverride, ContextOAuthConnected,
                    AgentCanChat, AgentCanAudioIn, AgentCanAudioOut, AgentCanVideoIn, AgentCanVideoOut,
                    AgentSupportsOneShot, AgentHasHistoryEvents, AgentSupportedModalities,
                    AgentSupportedOutputFormats, AgentSupportedMimeTypes
        - Operator: EQ, NEQ, GT, GTE, LT, LTE, IN, NOT_IN, HAS_ANY, HAS_ALL, CONTAINS, NOT_CONTAINS
        - ChatComposerMode: Text, Voice
        - TimelineDensity: Compact, Comfortable, Detailed

        Constraints:
        - Produce exactly one RnaRuleCompilation per input rule (same order). Set index accordingly.
        - If parseable: ok=true; fill rule; error=null. Copy exact input into rule.original.
        - If not parseable or unknown enums: ok=false; rule=null; set a short error.
        - Never invent enum values or extra keys.
        - Default priority to 50 if unspecified. Clamp scoreDelta to [-50, 50].
        - If a rule names a specific renderer (e.g., “prefer AudioChatRenderer”), set targets=[that renderer].
        - Hard gates belong in 'require' (ANDed). Soft preferences belong in 'prefer' with scoreDelta.
        - Use 'prohibit' when the English forbids a renderer in certain contexts.

        Predicate typing:
        - Booleans → b; integers → n; strings/enums → s; sets → ss.
        - Keyed checks (OAuth/tool): ContextOAuthConnected with k="<provider_or_tool_key>" and b=true/false.

        Normalization guidance:
        - “If/when/whenever” → put conditions under 'when'.
        - “must/require/cannot” → 'require' (or 'prohibit' when forbidding).
        - “prefer/favor/better” → 'prefer' + scoreDelta (suggest +10 unless specified).
        - “increase priority by N” → scoreDelta=N (clamp to [-50,50]).
        - If both 'when' and 'require' appear: 'when' guards applicability; 'require' enforces eligibility.

        Examples (sketches):
        1) “If modality is Audio, require mic and agent audio input; prefer AudioChatRenderer by +20.”
        when:    allOf=[{field: RegionModality, op: EQ, s: "Audio"}]
        require: allOf=[{field: ContextMicAvailable, op: EQ, b: true},
                        {field: AgentCanAudioIn, op: EQ, b: true}]
        targets: ["AudioChatRenderer"]
        prefer:  allOf=[{field: RegionModality, op: EQ, s: "Audio"}]
        scoreDelta: 20

        2) “On mobile, do not use VideoChatRenderer.”
        when:     allOf=[{field: ContextDeviceType, op: EQ, s: "mobile"}]
        targets:  ["VideoChatRenderer"]
        prohibit: anyOf=[{field: ContextDeviceType, op: EQ, s: "mobile"}]
        scoreDelta: 0

        3) “Prefer timeline for History on desktop (+10); otherwise prefer HistoryList (+5).”
        when:    allOf=[{field: RegionMode, op: EQ, s: "History"}]
        targets: ["AgentHistoryTimelineRenderer"]
        prefer:  allOf=[{field: ContextDeviceType, op: EQ, s: "desktop"}]
        scoreDelta: 10

        4) “If JSON is requested, add a JSON viewer override.”
        when:         allOf=[{field: RegionRequestedOutput, op: EQ, s: "JSON"}]
        strategyPatch:{ viewerOverrides: [{ mime: "application/json", viewerId: "JSONViewer" }] }
        scoreDelta: 0

        -- RULES START --
        {% for r in rules %}
        {{ loop.index0 }}: {{ r }}
        {% endfor %}
        -- RULES END --
       "#
}

