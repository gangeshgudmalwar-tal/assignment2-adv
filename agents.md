# SwiftEats - AI Agents Configuration

> **Version**: 3.0 (Modular Industry-Standard)  
> **Last Updated**: December 30, 2025  
> **Compliance**: [agents.md v1.1](https://github.com/agentsmd/agents.md) + [awesome-claude-skills](https://github.com/ComposioHQ/awesome-claude-skills)

---

## 📋 Documentation Structure

**Core Files**:
- **`agents.md`** (this file) - Agent registry and configuration
- **[`skills.md`](./skills.md)** - Skill definitions and capabilities
- **[`workflows.md`](./workflows.md)** - Orchestration patterns and triggers
- **[`.github/instructions/modules/`](./.github/instructions/modules/)** - Module-specific instructions

**Quick Links**:
- [Model Selection Strategy](#model-selection-strategy)
- [Agent Registry](#agent-registry)
- [Orchestration Patterns](#orchestration-patterns)
- [Context Optimization](#context-optimization)

---

## 🎯 Project Context

**Project**: SwiftEats - High-Performance Food Delivery Platform  
**Stack**: Python 3.12+ | FastAPI | PostgreSQL | Redis | RabbitMQ | Kafka  
**Deployment**: Local Docker Compose (MVP)

**Performance Targets**:
- 500 orders/minute peak capacity
- 10,000 concurrent drivers
- <200ms P99 menu fetch latency
- <3s order placement end-to-end

**Context Priority** (for agent search):
1. [`technical_prd.md`](./technical_prd.md) - Technical specification
2. [`PRD.md`](./PRD.md) - Product requirements  
3. [`.github/copilot-instructions.md`](./.github/copilot-instructions.md) - Implementation patterns
4. [`.github/instructions/modules/`](./.github/instructions/modules/) - Module-specific instructions
5. [`skills.md`](./skills.md) - Skill library

**Critical Constraints**:
- ✅ Local Docker Compose only (no cloud)
- ✅ Python 3.12+ with FastAPI
- ✅ 0-cost models for 70%+ of tasks
- ✅ Reasoning models for complex/architectural work
- ❌ NO ML recommendations in MVP

---

## 🧠 Model Selection Strategy

### Default Model Hierarchy

```yaml
tier_1_free:  # 70% of tasks
  primary: gpt-5-mini  # 0-cost, fast, parallel-friendly
  fallback: grok-beta   # 0-cost, infrastructure tasks
  use_for: [CRUD, tests, configs, docs, standard patterns]

tier_2_balanced:  # 25% of tasks  
  primary: claude-3.5-haiku  # $, fast reasoning
  use_for: [security, resilience, moderate complexity]

tier_3_reasoning:  # 5% of tasks
  primary: gpt-5-mini  # $$$, deep analysis
  fallback: o1                # $$$$, multi-step reasoning
  use_for: [architecture, performance optimization, complex debugging]
```

### Automatic Model Selection Rules

```python
def select_model(task: str, complexity: str, context_size: int) -> str:
    # Architecture & complex debugging
    if task in ["architecture", "performance", "complex_bug"]:
        return "gpt-5-mini"
    
    # Security & resilience (needs reasoning but fast)
    if task in ["security", "resilience", "auth"]:
        return "claude-3.5-haiku"
    
    # Standard dev (parallelizable, 0-cost preferred)
    if task in ["api", "crud", "test", "config"]:
        return "gpt-5-mini"  # FREE
    
    # Infrastructure & data
    if task in ["docker", "migration", "query"]:
        return "grok-beta"  # FREE
    
    return "gpt-5-mini"  # Default to free tier
```

**Target Distribution**: 70% free | 25% haiku | 5% sonnet  
**Budget Alert**: If sonnet usage >10% daily → review delegation rules

---

## 🤖 Agent Registry

### Primary Agents

| Agent | Model | Cost | Specialization | Detailed Spec |
|-------|-------|------|----------------|---------------|
| **@architect** | gpt-5-mini | $$$ | Architecture, performance | [.github/instructions/modules/architect.instructions.md](.github/instructions/modules/architect.instructions.md) |
| **@backend-engineer** | gpt-5-mini | FREE | CRUD, APIs, business logic | [.github/instructions/modules/backend-engineer.instructions.md](.github/instructions/modules/backend-engineer.instructions.md) |
| **@data-engineer** | grok-beta | FREE | Migrations, queries, schema | [.github/instructions/modules/data-engineer.instructions.md](.github/instructions/modules/data-engineer.instructions.md) |
| **@test-engineer** | gpt-5-mini | FREE | Tests, coverage, validation | [.github/instructions/modules/test-engineer.instructions.md](.github/instructions/modules/test-engineer.instructions.md) |
| **@security-engineer** | claude-3.5-haiku | $ | Auth, validation, scanning | [.github/instructions/modules/security-engineer.instructions.md](.github/instructions/modules/security-engineer.instructions.md) |
| **@reliability-engineer** | claude-3.5-haiku | $ | Resilience, error handling | [.github/instructions/modules/reliability-engineer.instructions.md](.github/instructions/modules/reliability-engineer.instructions.md) |
| **@devops-engineer** | grok-beta | FREE | Docker, CI/CD, monitoring | [.github/instructions/modules/devops-engineer.instructions.md](.github/instructions/modules/devops-engineer.instructions.md) |
| **@simulator-engineer** | gpt-5-mini | FREE | Load gen, mocks, test data | [.github/instructions/modules/simulator-engineer.instructions.md](.github/instructions/modules/simulator-engineer.instructions.md) |
| **@story-engineer** | gpt-5-mini | FREE | User stories, acceptance criteria | [.github/instructions/modules/story-engineer.instructions.md](.github/instructions/modules/story-engineer.instructions.md) |

**Total Agents**: 9  
**Free Models**: 67% (6/9 agents)  
**Paid Models**: 33% (2 haiku, 1 sonnet when needed)

---

### Sub-Agents (Specialized)

| Sub-Agent | Parent | Model | Specialization |
|-----------|--------|-------|----------------|
| **@api-designer** | backend-engineer | gpt-5-mini | OpenAPI specs, REST patterns |
| **@query-optimizer** | data-engineer | claude-3.5-haiku | EXPLAIN ANALYZE, indexes |
| **@cache-specialist** | reliability-engineer | gpt-5-mini | Redis patterns, invalidation |
| **@load-tester** | test-engineer | gpt-5-mini | k6 scripts, benchmarks |
| **@story-refiner** | story-engineer | gpt-5-mini | Story refinement, estimate |

**Sub-Agent Pattern**: Sub-agents handle specialized sub-tasks delegated by primary agents.  
**Execution**: Can run in parallel when independent.

---

### Agent Escalation Matrix

```yaml
escalation_rules:
  backend-engineer:
    escalate_to: architect
    conditions:
      - performance_issue: "query_time > 200ms"
      - complexity: "endpoints > 5 in single module"
      - schema_change: "database migration required"
  
  data-engineer:
    escalate_to: architect
    conditions:
      - query_optimization: "P99 > 50ms after indexing"
      - schema_refactor: "breaking changes to API"
  
  gpt-5-mini:
    escalate_to: claude-3.5-haiku
    conditions:
      - context_overflow: "tokens > 100K"
      - task_failure: "retries > 2"
      - complexity_detected: "requires multi-step reasoning"
  
  claude-3.5-haiku:
    # Note: automated escalations are limited. When a delegated subagent exhausts
    # its automated retries, the orchestrator will return control to the calling
    # agent in 'plan' mode and set a human-review flag. Manual invocation of
    # higher-cost models (e.g., gpt-5-mini or sonnet-tier models) requires
    # explicit human approval.
    escalate_to: gpt-5-mini
    conditions:
      - architectural_decision: "system design change"
      - performance_critical: "optimization needed"

# New failure contract for delegated subagents:
on_subagent_exhaust_retries:
  action: return_to_caller
  return_mode: plan
  require_human_review: true
  message: "Subagent exhausted automated retries — return to caller in Plan mode and request human feedback."
```

---

## 🎯 Orchestration Patterns

**See**: [`workflows.md`](./workflows.md) for complete orchestration patterns

### Common Workflows

| Workflow | Trigger | Agents | Execution | Duration |
|----------|---------|--------|-----------|----------|
| **new-api-endpoint** | User request | backend → test → security | Parallel | ~30s |
| **optimize-performance** | P99 > target | architect → data+backend | Sequential→Parallel | ~5min |
| **implement-feature** | PRD requirement | Multi-phase (design→impl→test) | Mixed | ~30min |
| **validate-pr** | PR created | backend+test+security | Parallel | ~3min |

**Orchestration Scripts**: See [`scripts/orchestrate_agents.py`](scripts/orchestrate_agents.py)

---

## 🔄 Context Optimization

### Context Priority for Agents

**Tier 1 (Always Load)**:
- `technical_prd.md` - Technical spec
- `.github/instructions/modules/[module-name].instructions.md` - Module-specific instructions
- `skills.md` - Available skills

**Tier 2 (Task-Dependent)**:
- `PRD.md` - Product requirements (for feature work)
- `.github/copilot-instructions.md` - Patterns (for implementation)
- `src/app/config.py` - Configuration (for setup tasks)

**Tier 3 (On-Demand)**:
- Database schema files (for data tasks)
- Existing code (for refactoring)
- Test files (for debugging)

### Context Window Management

```python
max_context_tokens = {
    "gpt-5-mini": 128_000,
    "grok-beta": 128_000,
    "claude-3.5-haiku": 200_000,
    "gpt-5-mini": 200_000
}

# Auto-truncate strategy
if context_size > max_tokens * 0.8:
    prioritize(["technical_prd.md", "agent_spec", "task_context"])
    summarize(["historical_context", "related_files"])
```

---

## 📚 Quick Reference

### Agent Selection Decision Tree

```
Is task architectural or complex debugging?
├─ YES → @architect (gpt-5-mini)
└─ NO → Is it security or resilience related?
    ├─ YES → @security-engineer OR @reliability-engineer (haiku)
    └─ NO → Is it standard development (CRUD/test/config)?
        ├─ YES → @backend-engineer OR @test-engineer (gpt-5-mini)
        └─ NO → @data-engineer OR @devops-engineer (grok-beta)
```

### Usage Examples

```bash
# Simple endpoint
@backend-engineer Create GET /api/v1/health endpoint

# With complexity → escalates
@backend-engineer Implement order placement (escalates to @architect if complex)

# Parallel workflow
@orchestrator Execute: new-api-endpoint --parallel
# Runs: backend-engineer + test-engineer + security-engineer simultaneously

# Sequential with delegation
@architect Review performance (delegates to @data-engineer for query optimization)
```

---

## 📊 Success Metrics

**Track Weekly**:
```yaml
metrics:
  model_usage:
    gpt-5-mini: 70%  # Target: >60%
    grok-beta: 15%
    claude-3.5-haiku: 12%
    gpt-5-mini: 3%  # Target: <5%
  
  cost_per_developer_day: <$2.00
  time_saved_per_week: >6 hours
  test_coverage: >80%
  parallel_speedup: >2.5x vs sequential
```

---

## 🔗 Related Documentation

- **Skills Library**: [`skills.md`](./skills.md)
- **Workflows**: [`workflows.md`](./workflows.md)
- **Agent Specifications**: [`.github/instructions/modules/`](./.github/instructions/modules/)
- **Usage Guide**: [`AGENTS_GUIDE.md`](./AGENTS_GUIDE.md)
- **MCP Servers**: [`mcp-servers/`](./mcp-servers/)

---

**Document Version**: 3.0 (Modular)  
**Last Updated**: 2025-12-30  
**Compliance**: agents.md v1.1 + awesome-claude-skills patterns  
**Line Count**: ~250 lines (modular structure)
