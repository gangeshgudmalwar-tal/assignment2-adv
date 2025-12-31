# Subagent Failure Contract

When a delegated subagent exhausts automated retries the orchestrator will return a structured failure payload to the calling agent. Calling agents should detect this payload and switch to Plan mode to solicit human feedback.

YAML contract (example):

```yaml
on_subagent_exhaust_retries:
  action: return_to_caller
  return_mode: plan
  require_human_review: true
  message: "Subagent exhausted automated retries — return to caller in Plan mode and request human feedback."
```

Recommended usage:
- Include this file or paste the YAML snippet into `.github/agents/<agent>.md` files to document the failure contract.
- Orchestrator returns `task.result` with fields: `require_human_review`, `return_to_mode`, `message`, `error`, `retries`, `max_retries`.
- Caller agents must detect `return_to_mode == 'plan'` and present the `message` + error context to a human operator for guidance before proceeding.
