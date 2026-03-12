"""Test script for Phase 5: Comment fetching and intention analysis."""

import asyncio
import sys
from pathlib import Path

# Add backend to path
sys.path.insert(0, str(Path(__file__).parent))

from app.core.arq_tasks import (
    fetch_and_analyze_comments_task,
    enqueue_comments_fetch,
    WorkerSettings
)


async def test_task_registration():
    """Test that new task is registered in WorkerSettings."""
    print("Testing task registration...")

    task_names = [f.__name__ for f in WorkerSettings.functions]
    print(f"Registered tasks: {task_names}")

    assert 'fetch_and_analyze_comments_task' in task_names, "Task not registered!"
    print("✓ Task is registered in WorkerSettings")


async def test_enqueue_function():
    """Test that enqueue function exists."""
    print("\nTesting enqueue function...")

    # Just check the function exists and has correct signature
    import inspect
    sig = inspect.signature(enqueue_comments_fetch)
    params = list(sig.parameters.keys())

    assert 'aweme_id' in params, "Missing aweme_id parameter"
    print(f"✓ enqueue_comments_fetch signature: {sig}")


async def test_task_structure():
    """Test task function structure."""
    print("\nTesting task structure...")

    import inspect
    sig = inspect.signature(fetch_and_analyze_comments_task)
    params = list(sig.parameters.keys())

    assert 'ctx' in params, "Missing ctx parameter"
    assert 'aweme_id' in params, "Missing aweme_id parameter"
    print(f"✓ fetch_and_analyze_comments_task signature: {sig}")

    # Check it's async
    assert inspect.iscoroutinefunction(fetch_and_analyze_comments_task), "Task must be async"
    print("✓ Task is async function")


async def main():
    """Run all tests."""
    print("=" * 60)
    print("Phase 5 Implementation Test")
    print("=" * 60)

    try:
        await test_task_registration()
        await test_enqueue_function()
        await test_task_structure()

        print("\n" + "=" * 60)
        print("✓ All tests passed!")
        print("=" * 60)

    except AssertionError as e:
        print(f"\n✗ Test failed: {e}")
        sys.exit(1)
    except Exception as e:
        print(f"\n✗ Unexpected error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
