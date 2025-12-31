# SwiftEats - Workflows & Orchestration

> **Version**: 3.0  
> **Last Updated**: December 30, 2025  
> **Reference**: [agents.md](./agents.md) + [skills.md](./skills.md)

---

## 📋 Overview

**Workflows** define multi-agent orchestration patterns with specific trigger conditions, execution sequences, and validation checkpoints.

**Workflow Types**:
1. [Development Workflows](#development-workflows) - Feature implementation, refactoring
2. [Validation Workflows](#validation-workflows) - Testing, reviews, quality gates
3. [Operations Workflows](#operations-workflows) - Deployment, monitoring, incidents
4. [Optimization Workflows](#optimization-workflows) - Performance tuning, cost reduction

---

## 🔧 Development Workflows

### Workflow: `new-api-endpoint`
**Trigger**: User requests new REST endpoint  
**Orchestrator**: GitHub Copilot Coding Agent  
**Execution**: Parallel (independent tasks)  
**Duration**: ~30 seconds

**Flow Diagram**:
```mermaid
graph TD
    A[User Request] --> B{Complexity?}
    B -->|Simple CRUD| C[Backend-Engineer]
    B -->|Complex Logic| D[Architect Review]
    D --> C
    C --> E[Test-Engineer: Unit Tests]
    C --> F[Security-Engineer: Validation]
    E --> G[Parallel Merge]
    F --> G
    G --> H[DevOps: Update OpenAPI]
    H --> I[Validation: Run Tests]
    I --> J{Pass?}
    J -->|No| K[Reliability-Engineer: Debug]
    K --> I
    J -->|Yes| L[Done]
```

**Steps**:
```yaml
phases:
  - phase: Parse Request
    agent: orchestrator
    model: gpt-5-mini
    output: endpoint_spec
    
  - phase: Complexity Check
    agent: orchestrator
    decision:
      simple_crud: delegate to backend-engineer
      complex: escalate to architect first
    
  - phase: Implementation (Parallel)
    agents:
      - agent: backend-engineer
        model: gpt-5-mini
        skill: implement-api-endpoint
        output: [route, schema, queries]
        
      - agent: test-engineer
        model: gpt-5-mini
        skill: write-unit-tests
        output: test_file
        
      - agent: security-engineer
        model: claude-3.5-haiku
        skill: add-input-validation
        output: validators
    
  - phase: Merge & Validate
    agent: orchestrator
    tasks:
      - Merge code changes
      - Update OpenAPI schema
      - Run tests (pytest + coverage)
    
  - phase: Retry on Failure
    condition: test_failures > 0
    agent: reliability-engineer
    model: claude-3.5-haiku
    max_attempts: 3
```

**Success Criteria**:
- [ ] Endpoint implemented with correct HTTP method
- [ ] Test coverage >80%
- [ ] Input validation present
- [ ] OpenAPI schema updated
- [ ] All tests passing

**Cost**: ~$0.03 (mostly free models)

---

### Workflow: `implement-feature`
**Trigger**: New feature from PRD  
**Orchestrator**: Multi-agent coordination  
**Execution**: Mixed (sequential design → parallel implementation)  
**Duration**: ~30 minutes

**Steps**:
```yaml
phases:
  - phase: Design
    execution: sequential
    agents:
      - agent: architect
        model: gpt-5-mini
        tasks:
          - Review PRD requirements
          - Design API contracts
          - Plan database schema
          - Identify performance risks
        outputs:
          - api_contract.yaml
          - schema_design.md
          - sequence_diagrams.mermaid
    
  - phase: Implementation (Parallel)
    execution: parallel
    agents:
      - agent: backend-engineer
        model: gpt-5-mini
        skills: [implement-api-endpoint, add-caching]
        
      - agent: data-engineer
        model: grok-beta
        skills: [create-migration, optimize-query]
        
      - agent: reliability-engineer
        model: claude-3.5-haiku
        skills: [add-circuit-breaker, implement-retry-logic]
        
      - agent: security-engineer
        model: claude-3.5-haiku
        skills: [add-input-validation, implement-jwt-auth]
    
  - phase: Testing (Parallel)
    execution: parallel
    agents:
      - agent: test-engineer
        model: gpt-5-mini
        skills: [write-unit-tests, write-integration-tests]
        
      - agent: simulator-engineer
        model: gpt-5-mini
        skills: [create-load-test, generate-test-data]
    
  - phase: Validation
    execution: sequential
    agents:
      - agent: architect
        model: gpt-5-mini
        checks:
          - Performance targets met (<200ms P99)
          - Test coverage >80%
          - Security checklist complete
          - No architectural violations
```

**Success Criteria**:
- [ ] All acceptance criteria met
- [ ] Performance targets validated
- [ ] Security review passed
- [ ] Load test successful (500 orders/min)
- [ ] Documentation updated

**Cost**: ~$0.50 (includes sonnet for design/review)

---

## ✅ Validation Workflows

### Workflow: `validate-pr`
**Trigger**: Pull request created  
**Orchestrator**: GitHub Actions  
**Execution**: Parallel (all checks independent)  
**Duration**: ~3 minutes

**Steps**:
```yaml
trigger:
  event: pull_request
  branches: [main, develop]

jobs:
  lint:
    agent: backend-engineer
    model: gpt-5-mini
    tasks:
      - Run black formatter
      - Run flake8 linter
      - Check import order (isort)
      - Validate type hints (mypy)
    
  test:
    agent: test-engineer
    model: gpt-5-mini
    tasks:
      - Run pytest suite
      - Generate coverage report
      - Fail if coverage <80%
    
  security:
    agent: security-engineer
    model: claude-3.5-haiku
    tasks:
      - Bandit security scan
      - Dependency vulnerability check (safety)
      - SQL injection detection
    
  cost_check:
    agent: devops-engineer
    model: grok-beta
    tasks:
      - Estimate deployment cost impact
      - Check if Sonnet usage within limits
      - Report model usage breakdown

execution: parallel
fail_fast: true  # Stop all jobs if one fails
```

**Success Criteria**:
- [ ] All linters pass
- [ ] Test coverage ≥80%
- [ ] No critical security vulnerabilities
- [ ] Cost impact acceptable

**Cost**: ~$0.02 (mostly free models, haiku for security)

---

### Workflow: `nightly-validation`
**Trigger**: Scheduled (2 AM daily)  
**Orchestrator**: GitHub Actions  
**Execution**: Sequential (order matters)  
**Duration**: ~15 minutes

**Steps**:
```yaml
schedule: "0 2 * * *"  # 2 AM UTC daily

jobs:
  integration_tests:
    agent: test-engineer
    model: gpt-5-mini
    tasks:
      - Spin up Docker Compose
      - Run full integration test suite
      - Generate HTML coverage report
      - Upload artifacts
    
  load_testing:
    agent: simulator-engineer
    model: gpt-5-mini
    depends_on: integration_tests
    tasks:
      - Start GPS simulator (50 drivers)
      - Run k6 load test (500 orders/min, 10 min)
      - Capture P99 latencies
      - Generate performance report
    
  health_check:
    agent: devops-engineer
    model: grok-beta
    depends_on: load_testing
    tasks:
      - Check docker-compose health
      - Analyze Prometheus metrics
      - Validate Redis cache hit rate >80%
      - Check RabbitMQ queue depths
    
  performance_review:
    agent: architect
    model: gpt-5-mini
    depends_on: health_check
    condition: performance_regressions_detected
    tasks:
      - Analyze P99 latency trends
      - Identify bottlenecks
      - Recommend optimizations
      - Create GitHub issues

execution: sequential
notify_on_failure: true  # Slack/email notification
```

**Success Criteria**:
- [ ] All integration tests pass
- [ ] Load test meets targets (500 orders/min)
- [ ] No performance regressions (>10% slower)
- [ ] Health checks pass

**Cost**: ~$0.15 (includes sonnet if regressions detected)

---

## 🔧 Operations Workflows

### Workflow: `deploy-to-staging`
**Trigger**: Push to `develop` branch  
**Orchestrator**: GitHub Actions  
**Execution**: Sequential (build → test → deploy)  
**Duration**: ~8 minutes

**Steps**:
```yaml
trigger:
  event: push
  branches: [develop]

jobs:
  build:
    agent: devops-engineer
    model: grok-beta
    tasks:
      - docker build -t swifteats:staging .
      - docker-compose build
      - Validate docker-compose.yml
    
  smoke_tests:
    agent: test-engineer
    model: gpt-5-mini
    depends_on: build
    tasks:
      - Start services
      - Wait for health checks
      - Run smoke tests (critical paths)
      - Shutdown services
    
  deploy:
    agent: devops-engineer
    model: grok-beta
    depends_on: smoke_tests
    tasks:
      - docker-compose up -d (staging env)
      - Verify all services healthy
      - Run post-deployment checks
      - Update deployment status

execution: sequential
rollback_on_failure: true
```

**Success Criteria**:
- [ ] Docker build succeeds
- [ ] Smoke tests pass
- [ ] All services healthy post-deployment
- [ ] No error logs in first 5 minutes

**Cost**: ~$0.01 (all free models)

---

## ⚡ Optimization Workflows

### Workflow: `optimize-performance`
**Trigger**: P99 latency exceeds target (>200ms)  
**Orchestrator**: Architect (sequential reasoning)  
**Execution**: Sequential analysis → Parallel fixes  
**Duration**: ~20 minutes

**Steps**:
```yaml
trigger:
  condition: p99_latency > 200ms
  alert_source: prometheus

phases:
  - phase: Profile Application
    agent: architect
    model: gpt-5-mini
    tasks:
      - Analyze APM data (Prometheus metrics)
      - Review slow query logs
      - Identify top 3 bottlenecks
      - Prioritize fixes
    output: optimization_plan.md
    
  - phase: Implement Fixes (Parallel)
    execution: parallel
    tasks:
      - task: Optimize Database Queries
        agent: data-engineer
        model: grok-beta
        skills: [optimize-query, add-indexes]
        
      - task: Add Caching
        agent: backend-engineer
        model: gpt-5-mini
        skills: [implement-caching, add-cache-invalidation]
        
      - task: Tune Connection Pools
        agent: devops-engineer
        model: grok-beta
        tasks:
          - Adjust PostgreSQL pool size
          - Tune Redis connection limits
          - Update gunicorn workers
    
  - phase: Validate Performance
    agent: test-engineer
    model: gpt-5-mini
    depends_on: implement_fixes
    tasks:
      - Run load test (500 orders/min)
      - Measure P99 latency
      - Compare before/after
    validation:
      - p99_latency < 200ms
      - throughput >= 500 orders/min
    
  - phase: Retry if Failed
    condition: validation_failed
    agent: architect
    model: gpt-5-mini
    max_attempts: 3
    backoff: exponential
```

**Success Criteria**:
- [ ] P99 latency <200ms
- [ ] Throughput maintained (≥500 orders/min)
- [ ] No regressions on other endpoints
- [ ] Changes documented

**Cost**: ~$0.40 (sonnet for analysis + free for fixes)

---

## 🤖 Orchestration Scripts

### Script: `orchestrate_agents.py`
**Location**: [`scripts/orchestrate_agents.py`](scripts/orchestrate_agents.py)

**Usage**:
```bash
# Execute workflow by name
python scripts/orchestrate_agents.py --workflow new-api-endpoint --context '{"endpoint": "GET /api/v1/health"}'

# Parallel execution with max concurrency
python scripts/orchestrate_agents.py --workflow implement-feature --parallel --max-workers 4

# Dry-run mode (show plan without execution)
python scripts/orchestrate_agents.py --workflow optimize-performance --dry-run
```

**Implementation Outline**:
```python
import asyncio
from typing import Dict, List
from agents import invoke_agent
from skills import invoke_skill

class WorkflowOrchestrator:
    def __init__(self, workflow_name: str, context: Dict):
        self.workflow = load_workflow(workflow_name)
        self.context = context
        
    async def execute_parallel(self, tasks: List[Dict]):
        """Execute tasks in parallel with asyncio.gather"""
        coroutines = [
            invoke_agent(
                agent=task['agent'],
                model=task['model'],
                skill=task['skill'],
                context=self.context
            )
            for task in tasks
        ]
        results = await asyncio.gather(*coroutines, return_exceptions=True)
        return self.merge_results(results)
    
    async def execute_sequential(self, tasks: List[Dict]):
        """Execute tasks one at a time"""
        results = []
        for task in tasks:
            result = await invoke_agent(
                agent=task['agent'],
                model=task['model'],
                skill=task['skill'],
                context=self.context
            )
            results.append(result)
            # Update context with result for next task
            self.context.update(result)
        return results
    
    def execute(self):
        """Main orchestration loop"""
        for phase in self.workflow['phases']:
            if phase['execution'] == 'parallel':
                results = asyncio.run(self.execute_parallel(phase['tasks']))
            else:
                results = asyncio.run(self.execute_sequential(phase['tasks']))
            
            # Validate phase
            if not self.validate_phase(phase, results):
                if phase.get('retry_on_failure'):
                    self.retry_phase(phase)
                else:
                    raise WorkflowError(f"Phase {phase['name']} failed")
```

---

## 📊 Workflow Metrics

**Track Per Workflow**:
```yaml
metrics:
  - workflow_name: String
  - execution_count: Number
  - success_rate: Percentage
  - avg_duration_seconds: Number
  - avg_cost_usd: Number
  - parallel_efficiency: Ratio  # parallel_time / sequential_estimate
  - retry_rate: Percentage
```

**Optimization Targets**:
- Success rate >95%
- Cost per workflow <$0.50 for complex, <$0.05 for simple
- Parallel efficiency <0.4 (2.5x speedup)
- Retry rate <5%

---

## 🔗 Related Documentation

- **Agent Registry**: [`agents.md`](./agents.md)
- **Skills Library**: [`skills.md`](./skills.md)
- **Agent Specifications**: [`.github/instructions/modules/`](./.github/instructions/modules/)
- **Usage Guide**: [`AGENTS_GUIDE.md`](./AGENTS_GUIDE.md)

---

**Document Version**: 3.0  
**Last Updated**: 2025-12-30  
**Workflow Count**: 7 core workflows  
**Line Count**: ~450 lines
