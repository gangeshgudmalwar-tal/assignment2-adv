import asyncio
from scripts.orchestrate_agents import AgentOrchestrator, AgentTask, WorkflowPhase, ExecutionMode, AgentStatus


def test_subagent_exhaust_retries_sets_human_review():
    orch = AgentOrchestrator()
    # Create a failing task that has already exhausted retries
    task = AgentTask(
        agent="simulator-engineer",
        model="gpt-5-mini",
        skill="simulate-gps",
        context={},
        status=AgentStatus.FAILED,
        error="simulated",
        retries=3,
        max_retries=3,
    )

    phase = WorkflowPhase(
        name="test-phase",
        execution_mode=ExecutionMode.SEQUENTIAL,
        tasks=[task],
        retry_on_failure=True,
    )

    # Prevent actual invoke_agent calls by stubbing execution methods so task stays FAILED
    async def _noop(tasks):
        return []

    orch.execute_sequential = _noop
    orch.execute_parallel = _noop

    # Run the phase
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    success = loop.run_until_complete(orch.execute_phase(phase))

    # execute_phase returns a boolean success; since task failed, should be False
    assert success is False
    # Task should have a result with require_human_review True
    assert task.result is not None
    assert task.result.get("require_human_review") is True
    assert task.result.get("return_to_mode") == "plan"
