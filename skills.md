# SwiftEats - Skills Library

> **Version**: 3.0  
> **Last Updated**: December 30, 2025  
> **Reference**: [awesome-claude-skills](https://github.com/ComposioHQ/awesome-claude-skills)

---

## 📋 Overview

**Skills** are reusable, composable units of work that agents can execute. Each skill has:
- **Input Context**: Required and optional inputs
- **Output**: Expected deliverables
- **Validation**: Success criteria
- **Parallelizable**: Can run simultaneously with other skills

**Skill Categories**:
1. [Development Skills](#development-skills) - Code generation, refactoring
2. [Data Skills](#data-skills) - Database, migrations, queries
3. [Testing Skills](#testing-skills) - Unit, integration, load tests
4. [Security Skills](#security-skills) - Auth, validation, scanning
5. [Infrastructure Skills](#infrastructure-skills) - Docker, CI/CD, monitoring
6. [Orchestration Skills](#orchestration-skills) - Workflows, automation

---

## 🔧 Development Skills

### Skill: `implement-api-endpoint`
**Agent**: @backend-engineer  
**Model**: gpt-5-mini  
**Parallel**: ✅ (independent endpoints)

**Input Context**:
```yaml
required:
  - endpoint_spec: String  # "GET /api/v1/restaurants"
  - request_schema: Object  # Pydantic models
  - response_schema: Object
  - business_logic: String  # Requirements from PRD
optional:
  - similar_endpoints: Array  # For pattern matching
  - cache_strategy: String  # Redis pattern to use
```

**Output**:
- FastAPI route implementation (`src/app/api/v1/{module}.py`)
- Pydantic request/response models (`src/app/schemas/{module}.py`)
- SQLAlchemy queries (if needed)
- Basic error handling
- Unit test skeleton (`tests/unit/api/test_{module}.py`)

**Validation**:
- [ ] OpenAPI schema updated
- [ ] Input validation present (Pydantic)
- [ ] Error handling for 4xx/5xx
- [ ] Test coverage >80%
- [ ] P99 latency <target (if specified)

**Usage Example**:
```
@backend-engineer implement-api-endpoint
endpoint: "GET /api/v1/restaurants/:id/menu"
cache_strategy: "cache-aside, TTL 1h"
response: { data: MenuItem[], cached_at: ISO8601 }
```

---

### Skill: `refactor-for-performance`
**Agent**: @architect  
**Model**: gpt-5-mini  
**Parallel**: ❌ (requires holistic analysis)

**Input Context**:
```yaml
required:
  - file_path: String
  - performance_issue: String  # "P99 latency 450ms, target <200ms"
  - profiling_data: Object  # APM/EXPLAIN ANALYZE results
optional:
  - related_files: Array
  - constraints: String  # "Must maintain API contract"
```

**Output**:
- Refactored code
- Performance analysis report
- Before/after benchmarks
- Migration plan (if breaking changes)

**Validation**:
- [ ] Performance target met
- [ ] No regressions on other endpoints
- [ ] Test coverage maintained
- [ ] Documentation updated

---

### Skill: `add-input-validation`
**Agent**: @security-engineer  
**Model**: claude-3.5-haiku  
**Parallel**: ✅ (per endpoint)

**Input Context**:
```yaml
required:
  - endpoint: String
  - input_schema: Object
  - validation_rules: Array  # ["email format", "max length 500"]
```

**Output**:
- Pydantic validator functions
- Custom validation logic
- Error messages (user-friendly)
- Test cases for validation

**Validation**:
- [ ] All inputs validated
- [ ] Malicious inputs rejected
- [ ] Error messages don't leak internals
- [ ] Tests cover edge cases

---

## 🗄️ Data Skills

### Skill: `create-migration`
**Agent**: @data-engineer  
**Model**: grok-beta  
**Parallel**: ❌ (sequential by nature)

**Input Context**:
```yaml
required:
  - schema_changes: Object  # Table/column changes
  - constraints: Array  # FKs, indexes, uniqueness
optional:
  - data_migration: Boolean  # Requires data transformation
  - rollback_strategy: String
```

**Output**:
- Alembic migration script (`alembic/versions/{timestamp}_{name}.py`)
- Upgrade and downgrade functions
- Index creation statements
- Performance validation query

**Validation**:
- [ ] Migration runs successfully
- [ ] Rollback works
- [ ] Indexes created correctly
- [ ] Query performance meets target (<50ms)

**Usage Example**:
```
@data-engineer create-migration
table: "orders"
add_columns:
  - name: "estimated_delivery_time"
    type: "TIMESTAMP"
    nullable: false
add_index: "orders(customer_id, created_at DESC)"
```

---

### Skill: `optimize-query`
**Agent**: @query-optimizer (sub-agent of data-engineer)  
**Model**: claude-3.5-haiku  
**Parallel**: ✅ (per query)

**Input Context**:
```yaml
required:
  - query: String  # SQL or SQLAlchemy query
  - explain_analyze: String  # Output from EXPLAIN ANALYZE
  - target_latency: Number  # e.g., 50ms
optional:
  - table_schemas: Array
  - existing_indexes: Array
```

**Output**:
- Optimized query
- Index recommendations
- Before/after comparison
- Explanation of changes

**Validation**:
- [ ] Query time meets target
- [ ] Index usage confirmed (EXPLAIN)
- [ ] No full table scans
- [ ] Results unchanged (correctness)

---

## 🧪 Testing Skills

### Skill: `write-unit-tests`
**Agent**: @test-engineer  
**Model**: gpt-5-mini  
**Parallel**: ✅ (per module/function)

**Input Context**:
```yaml
required:
  - file_path: String
  - function_or_class: String
optional:
  - test_cases: Array  # Specific scenarios to cover
  - mock_dependencies: Array
```

**Output**:
- pytest test file (`tests/unit/{module}/test_{name}.py`)
- Test fixtures (if needed)
- Mocked dependencies
- Parametrized tests for edge cases

**Validation**:
- [ ] Coverage >80% for target code
- [ ] Happy path tested
- [ ] Error cases tested
- [ ] Edge cases covered

**Usage Example**:
```
@test-engineer write-unit-tests
target: "src/modules/orders/service.py::OrderService.create_order"
mock: [database, redis, payment_gateway]
test_cases:
  - happy_path
  - restaurant_closed
  - payment_failure
  - invalid_items
```

---

### Skill: `create-load-test`
**Agent**: @load-tester (sub-agent of test-engineer)  
**Model**: gpt-5-mini  
**Parallel**: ✅ (per scenario)

**Input Context**:
```yaml
required:
  - endpoint: String
  - target_rps: Number  # Requests per second
  - duration: String  # "5m"
  - thresholds: Object  # {p99: "3s", error_rate: "1%"}
optional:
  - payload_template: Object
  - ramp_up: String  # "2m"
```

**Output**:
- k6 load test script (`tests/load/k6-{name}.js`)
- Test scenarios (ramp-up, sustained, spike)
- Metrics collection config
- HTML report generator

**Validation**:
- [ ] Reaches target RPS
- [ ] Thresholds captured
- [ ] Report generated
- [ ] Runnable in CI/CD

---

## 🔐 Security Skills

### Skill: `implement-jwt-auth`
**Agent**: @security-engineer  
**Model**: claude-3.5-haiku  
**Parallel**: ❌ (affects multiple endpoints)

**Input Context**:
```yaml
required:
  - token_expiry: String  # "1h" for access, "7d" for refresh
  - roles: Array  # ["CUSTOMER", "RESTAURANT", "DRIVER"]
optional:
  - custom_claims: Array
  - refresh_strategy: String
```

**Output**:
- JWT middleware (`src/app/middleware/auth.py`)
- Token generation/validation functions
- RBAC decorator
- Auth endpoints (login, refresh)
- Unit tests

**Validation**:
- [ ] Tokens properly signed
- [ ] Expiry enforced
- [ ] RBAC working
- [ ] Refresh flow secure
- [ ] Tests for auth failures

---

### Skill: `security-audit`
**Agent**: @security-engineer  
**Model**: claude-3.5-haiku  
**Parallel**: ✅ (per module)

**Input Context**:
```yaml
required:
  - scope: String  # "entire_codebase" or specific module
optional:
  - focus_areas: Array  # ["sql_injection", "xss", "auth"]
```

**Output**:
- Vulnerability report (severity, location, fix)
- Bandit scan results
- Dependency vulnerability check (safety)
- Remediation recommendations

**Validation**:
- [ ] All critical issues identified
- [ ] Remediation plan provided
- [ ] Automated scan passed

---

## 🏗️ Infrastructure Skills

### Skill: `configure-docker-compose`
**Agent**: @devops-engineer  
**Model**: grok-beta  
**Parallel**: ❌ (single compose file)

**Input Context**:
```yaml
required:
  - services: Array  # ["app", "postgres", "redis", ...]
optional:
  - volumes: Object
  - networks: Object
  - health_checks: Boolean
```

**Output**:
- `docker-compose.yml`
- Service health checks
- Volume mounts
- Environment variable template (`.env.example`)

**Validation**:
- [ ] All services start
- [ ] Health checks pass
- [ ] Networks connected
- [ ] Volumes persist data

---

### Skill: `create-github-action`
**Agent**: @devops-engineer  
**Model**: grok-beta  
**Parallel**: ✅ (per workflow)

**Input Context**:
```yaml
required:
  - workflow_name: String
  - trigger: String  # "pull_request", "push", "schedule"
  - jobs: Array  # ["lint", "test", "build"]
optional:
  - matrix: Object  # For parallel jobs
  - secrets: Array
```

**Output**:
- Workflow file (`.github/workflows/{name}.yml`)
- Job definitions
- Artifact uploads (if needed)
- Notification steps (if needed)

**Validation**:
- [ ] Workflow syntax valid
- [ ] Runs successfully
- [ ] Artifacts accessible
- [ ] Notifications working

---

## 🎭 Orchestration Skills

### Skill: `execute-parallel-workflow`
**Agent**: @orchestrator  
**Model**: gpt-5-mini (coordination) + mixed (workers)  
**Parallel**: ✅ (core capability)

**Input Context**:
```yaml
required:
  - workflow_type: String  # "new-api-endpoint", "implement-feature"
  - context: Object  # Task-specific context
optional:
  - max_parallelism: Number  # Default: no limit
  - retry_policy: Object
```

**Execution Pattern**:
```python
async def execute_parallel_workflow(workflow, context):
    # Example: new-api-endpoint
    if workflow == "new-api-endpoint":
        tasks = [
            invoke_skill("implement-api-endpoint", agent="backend-engineer"),
            invoke_skill("write-unit-tests", agent="test-engineer"),
            invoke_skill("add-input-validation", agent="security-engineer")
        ]
        results = await asyncio.gather(*tasks)
        return merge_results(results)
```

**Output**:
- Execution report (duration, cost, status per agent)
- Merged deliverables
- Conflict resolution (if overlapping changes)

**Validation**:
- [ ] All agents completed successfully
- [ ] No merge conflicts
- [ ] Total time < sequential time
- [ ] Cost within budget

---

### Skill: `escalate-to-specialist`
**Agent**: Any  
**Model**: N/A (delegation logic)  
**Parallel**: ❌ (decision-making)

**Input Context**:
```yaml
required:
  - reason: String  # "performance_issue", "complexity_detected"
  - current_agent: String
  - task_context: Object
```

**Execution Logic**:
```python
def escalate(reason, current_agent, context):
    if reason == "performance_issue":
        return delegate_to("@architect", model="gpt-5-mini")
    elif reason == "context_overflow":
        return switch_model("claude-3.5-haiku", expand_context=True)
    elif reason == "security_concern":
        return delegate_to("@security-engineer", model="claude-3.5-haiku")
```

**Output**:
- Escalation notification
- Specialist agent invocation
- Updated task status

---

## 📊 Skill Execution Metrics

**Track Per Skill**:
```yaml
metrics:
  - skill_name: String
  - execution_count: Number
  - avg_duration_seconds: Number
  - success_rate: Percentage
  - avg_cost_usd: Number
  - parallelism_efficiency: Ratio  # parallel_time / sequential_time
```

**Optimization Targets**:
- Success rate >95%
- Cost per skill <$0.10
- Parallelism efficiency <0.4 (2.5x speedup)

---

## 🔗 Skill Dependencies

**Dependency Graph**:
```
implement-api-endpoint
├── write-unit-tests (parallel)
├── add-input-validation (parallel)
└── create-migration (if schema change) → optimize-query

implement-feature
├── design-api-contract (sequential first)
└── [implement-api-endpoint, write-unit-tests, security-audit] (parallel)
```

---

## 📚 Related Documentation

- **Agent Registry**: [`agents.md`](./agents.md)
- **Workflows**: [`workflows.md`](./workflows.md)
- **Agent Specifications**: [`.github/instructions/modules/`](./.github/instructions/modules/)
- **Usage Guide**: [`AGENTS_GUIDE.md`](./AGENTS_GUIDE.md)

---

**Document Version**: 3.0  
**Last Updated**: 2025-12-30  
**Skill Count**: 15 core skills + 4 sub-skills  
**Line Count**: ~400 lines
