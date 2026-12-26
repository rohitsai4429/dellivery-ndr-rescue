"""Cross-process tests for the PostgreSQL-backed login limiter."""
import asyncio
import json
import sys
import uuid
from pathlib import Path

import pytest

pytestmark = pytest.mark.integration

_WORKER = r'''
import asyncio
import json
import sys
from app.core.database import AsyncSessionLocal
from app.core.login_limiter import LoginRateLimiter

async def main():
    limiter = LoginRateLimiter(max_attempts=10, window_seconds=60)
    allowed_count = denied_count = 0
    async with AsyncSessionLocal() as session:
        for _ in range(6):
            async with session.begin():
                allowed, retry_after = await limiter.check(session, sys.argv[1])
                if allowed:
                    await limiter.record_failure(session, sys.argv[1])
                    allowed_count += 1
                else:
                    assert retry_after >= 1
                    denied_count += 1
    print(json.dumps({"allowed": allowed_count, "denied": denied_count}))

asyncio.run(main())
'''

_VERIFY_AND_CLEAR = r'''
import asyncio
import json
import sys
from app.core.database import AsyncSessionLocal
from app.core.login_limiter import LoginRateLimiter

async def main():
    limiter = LoginRateLimiter(max_attempts=10, window_seconds=60)
    async with AsyncSessionLocal() as session, session.begin():
        allowed_before_clear, retry_after = await limiter.check(session, sys.argv[1])
    async with AsyncSessionLocal() as session, session.begin():
        await limiter.clear(session, sys.argv[1])
    async with AsyncSessionLocal() as session, session.begin():
        allowed, retry_after_after_clear = await limiter.check(session, sys.argv[1])
    print(json.dumps({"allowed_before_clear": allowed_before_clear, "retry_after": retry_after,
                      "allowed_after_clear": allowed,
                      "retry_after_after_clear": retry_after_after_clear}))

asyncio.run(main())
'''


@pytest.mark.asyncio
async def test_two_independent_processes_share_login_attempt_limit():
    key = f"integration:{uuid.uuid4()}"
    backend_dir = Path(__file__).resolve().parents[1]
    processes = await asyncio.gather(
        *(
            asyncio.create_subprocess_exec(
                sys.executable,
                "-c",
                _WORKER,
                key,
                cwd=backend_dir,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            for _ in range(2)
        )
    )
    try:
        outputs = await asyncio.gather(
            *(
                asyncio.wait_for(process.communicate(), timeout=45)
                for process in processes
            )
        )
        results = []
        for process, (stdout, stderr) in zip(processes, outputs, strict=True):
            assert process.returncode == 0, stderr.decode(errors="replace")
            results.append(json.loads(stdout))
        assert sum(result["allowed"] for result in results) == 10
        assert sum(result["denied"] for result in results) == 2

        verifier = await asyncio.create_subprocess_exec(
            sys.executable,
            "-c",
            _VERIFY_AND_CLEAR,
            key,
            cwd=backend_dir,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await asyncio.wait_for(verifier.communicate(), timeout=45)
        assert verifier.returncode == 0, stderr.decode(errors="replace")
        verification = json.loads(stdout)
        assert verification["allowed_before_clear"] is False
        assert verification["retry_after"] >= 1
        assert verification["allowed_after_clear"] is True
        assert verification["retry_after_after_clear"] == 0
    finally:
        for process in processes:
            if process.returncode is None:
                process.kill()
                await process.wait()
