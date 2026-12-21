import pytest

from app.services.llm import RequestTooLarge, SlidingWindowLimiter
from tests.fakes import FakeClock


def limiter(clock: FakeClock, rpm: int = 10, tpm: int = 10_000) -> SlidingWindowLimiter:
    return SlidingWindowLimiter(rpm, tpm, clock=clock, sleep=clock.sleep)


async def test_requests_per_minute_cap_makes_the_next_call_wait() -> None:
    clock = FakeClock()
    lim = limiter(clock, rpm=2)
    await lim.acquire(10)
    await lim.acquire(10)
    assert clock.sleeps == []
    r = await lim.acquire(10)
    assert r.waited_s == pytest.approx(60.0, abs=0.1)


async def test_tokens_per_minute_cap_makes_the_next_call_wait() -> None:
    clock = FakeClock()
    lim = limiter(clock, tpm=1000)
    await lim.acquire(600)
    clock.now += 10
    r = await lim.acquire(600)
    assert r.waited_s == pytest.approx(50.0, abs=0.1)


async def test_settling_real_tokens_frees_room() -> None:
    clock = FakeClock()
    lim = limiter(clock, tpm=1000)
    first = await lim.acquire(900)
    lim.settle(first, 100)
    r = await lim.acquire(800)
    assert r.waited_s == 0


async def test_block_for_delays_the_next_call() -> None:
    clock = FakeClock()
    lim = limiter(clock)
    lim.block_for(5)
    r = await lim.acquire(10)
    assert r.waited_s == pytest.approx(5.05, abs=0.01)


async def test_window_slides() -> None:
    clock = FakeClock()
    lim = limiter(clock, rpm=1)
    await lim.acquire(10)
    clock.now += 61
    r = await lim.acquire(10)
    assert r.waited_s == 0


async def test_request_bigger_than_tpm_is_refused() -> None:
    lim = limiter(FakeClock(), tpm=1000)
    with pytest.raises(RequestTooLarge):
        await lim.acquire(1001)


async def test_on_wait_is_told_how_long() -> None:
    clock = FakeClock()
    lim = limiter(clock, rpm=1)
    waits: list[float] = []
    await lim.acquire(10)
    await lim.acquire(10, waits.append)
    assert waits and waits[0] == pytest.approx(60.05, abs=0.01)


async def test_output_tokens_per_minute_window() -> None:
    clock = FakeClock()
    lim = SlidingWindowLimiter(10, 10_000, otpm=1000, clock=clock, sleep=clock.sleep)
    first = await lim.acquire(1000, out_tokens=900)
    lim.settle(first, 600, 400)
    r = await lim.acquire(1000, out_tokens=600)  # 400 + 600 fits
    assert r.waited_s == 0
    r = await lim.acquire(1000, out_tokens=600)  # 1000 + 600 does not
    assert r.waited_s == pytest.approx(60.0, abs=0.1)


async def test_output_bigger_than_otpm_is_refused() -> None:
    lim = SlidingWindowLimiter(10, 10_000, otpm=500, clock=FakeClock())
    with pytest.raises(RequestTooLarge):
        await lim.acquire(100, out_tokens=501)


async def test_waiting_call_wakes_early_when_an_earlier_call_settles_small() -> None:
    clock = FakeClock()
    lim = SlidingWindowLimiter(10, 1000, clock=clock, sleep=clock.sleep)
    first = await lim.acquire(900)

    async def settle_soon(seconds: float) -> None:
        await clock.sleep(seconds)
        if clock.now >= 1004:  # four seconds in, the first call turns out small
            lim.settle(first, 100)

    lim._sleep = settle_soon
    r = await lim.acquire(800)
    assert r.waited_s == pytest.approx(4.0, abs=0.1)
