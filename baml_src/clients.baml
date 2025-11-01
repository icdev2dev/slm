// Client definitions for the AI Advisor production pipeline.
// These clients are referenced by the BAML programs that power the /api/ask endpoint.

// Shared retry policy used by the primary client.
retry_policy AdvisorExponentialRetry {
  max_retries 2
  strategy {
    type exponential_backoff
    delay_ms 300
    mutliplier 2.0
    max_delay_ms 5000
  }
}

// Primary OpenAI client – defaults to gpt-4o-mini (update here if you need a different model).
client<llm> AdvisorOpenAIPrimary {
  provider openai
  retry_policy AdvisorExponentialRetry
  options {
    model "gpt-4o-mini"
    api_key env.OPENAI_API_KEY
  }
}

// Single-client wrapper. If you later add more providers, update the strategy list.
client<llm> AdvisorFallback {
  provider fallback
  options {
    strategy [AdvisorOpenAIPrimary]
  }
}
