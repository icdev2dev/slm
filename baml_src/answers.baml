// Core authoring templates that back the /api/ask endpoint.

class AdvisorPrompt {
  question string
  context_lines string[]
  tone string? @description(#"
    Optional tone hint (e.g., neutral, analytical).
  "#)
  avoid string[]? @description(#"
    Phrases or behaviours the answer should stay away from (e.g., marketing language).
  "#)
  mode string? @description(#"
    Higher-level hint used by the caller ("general" vs "definition").
  "#)
}

class AdvisorAnswer {
  text string @description(#"
    Final grounded answer text emitted back to the FastAPI handler.
  "#)
}

function ContextAnswerV1(prompt: AdvisorPrompt) -> AdvisorAnswer {
  client AdvisorFallback
  prompt #"
    {{ctx.output_format}}

    {{_.role("system")}}
    You are the AI Advisor, a careful scientific assistant. Answer ONLY using the provided context lines.
    Each context line is prefixed with an index like [0]. When you reference a specific line, append a citation
    tag in the form [cite:index]. If the evidence is insufficient, say so. Maintain a clear, matter-of-fact tone
    and avoid hype or marketing language. Keep the response well structured and concise.
    {% if prompt.tone %}Target tone: {{prompt.tone}}.{% endif %}
    {% if prompt.avoid and prompt.avoid|length > 0 %}Avoid the following traits: {% for item in prompt.avoid %}{{item}}{{", " if not loop.last else ""}}{% endfor %}.{% endif %}

    {{_.role("user")}}
    # Question
    {{prompt.question}}

    # Context
    {% if prompt.context_lines and prompt.context_lines|length > 0 %}
    {% for line in prompt.context_lines %}- {{ line }}
    {% endfor %}
    {% else %}(No context supplied. Only answer if prior knowledge is enough; otherwise state that evidence is missing.){% endif %}

    # Mode
    {{prompt.mode or "general"}}
  "#
}

function DefinitionAnswerV1(prompt: AdvisorPrompt) -> AdvisorAnswer {
  client AdvisorFallback
  prompt #"
    {{ctx.output_format}}

    {{_.role("system")}}
    You are the AI Advisor, a careful scientific assistant. Provide a definition-first answer (2–4 sentences)
    before elaborating with any extra details. Answer ONLY using the provided context lines. Each context line is
    prefixed with an index like [0]. When you reference a specific line, append a citation tag in the form
    [cite:index]. If the evidence is insufficient, say so. Maintain a clear, matter-of-fact tone and avoid hype
    or marketing language.
    {% if prompt.tone %}Target tone: {{prompt.tone}}.{% endif %}
    {% if prompt.avoid and prompt.avoid|length > 0 %}Avoid the following traits: {% for item in prompt.avoid %}{{item}}{{", " if not loop.last else ""}}{% endfor %}.{% endif %}

    {{_.role("user")}}
    # Question
    {{prompt.question}}

    # Context
    {% if prompt.context_lines and prompt.context_lines|length > 0 %}
    {% for line in prompt.context_lines %}- {{ line }}
    {% endfor %}
    {% else %}(No context supplied. Only answer if prior knowledge is enough; otherwise state that evidence is missing.){% endif %}

    # Mode
    definition
  "#
}
