// Learn more about clients at https://docs.boundaryml.com/docs/snippets/clients/overview

client<llm> DeepseekR1 {
  provider openai-generic
  options {
    model "deepseek-ai/DeepSeek-R1"
    base_url "https://api.kluster.ai/v1"
    api_key env.KLUSTERAI_DEEPSEEKR1
  }
}


client<llm> GroqLlama3370b {
  provider openai-generic
  options {
    model "llama3-70b-8192"
    base_url "https://api.groq.com/openai/v1"
    api_key env.GROQ_API_KEY
  }
}

client<llm> CustomO3 {
  provider openai
  options {
    model "o3-mini"
    api_key env.OPENAI_API_KEY
  }
}


client<llm> CustomGPT4o {
  provider openai
  options {
    model "gpt-4o"
    api_key env.OPENAI_API_KEY
  }
}

client<llm> CustomGPT4oMini {
  provider openai
  retry_policy Exponential
  options {
    model "gpt-4o-mini"
    api_key env.OPENAI_API_KEY
  }
}

client<llm> CustomSonnet {
  provider anthropic
  options {
    model "claude-3-5-sonnet-20241022"
    api_key env.ANTHROPIC_API_KEY
  }
}


client<llm> CustomHaiku {
  provider anthropic
  retry_policy Constant
  options {
    model "claude-3-haiku-20240307"
    api_key env.ANTHROPIC_API_KEY
  }
}

// https://docs.boundaryml.com/docs/snippets/clients/round-robin
client<llm> CustomRoundRobin {
  provider round-robin
  options {
    // This will alternate between the two clients
    strategy [CustomO3, DeepseekR1, CustomGPT4oMini, CustomO3]
  }
}

// https://docs.boundaryml.com/docs/snippets/clients/fallback
client<llm> OpenaiFallback {
  provider fallback
  options {
    // This will try the clients in order until one succeeds
    strategy [CustomGPT4oMini, CustomGPT4oMini]
  }
}

// https://docs.boundaryml.com/docs/snippets/clients/retry
retry_policy Constant {
  max_retries 3
  // Strategy is optional
  strategy {
    type constant_delay
    delay_ms 200
  }
}

retry_policy Exponential {
  max_retries 2
  // Strategy is optional
  strategy {
    type exponential_backoff
    delay_ms 300
    mutliplier 1.5
    max_delay_ms 10000
  }
}