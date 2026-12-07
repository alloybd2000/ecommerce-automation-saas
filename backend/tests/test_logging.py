import json

from tests.conftest import BOT_TOKEN, LogLines, RunJobs, Webhook
from tests.fake_telegram import FakeTelegram
from tests.updates import forwarded_post


async def test_logs_about_a_forward_carry_its_draft_and_operator(
    operator: int,
    send_update: Webhook,
    run_jobs: RunJobs,
    fake_telegram: FakeTelegram,
    log_lines: LogLines,
) -> None:
    await send_update(forwarded_post(operator, text="Deal!"))
    await run_jobs()

    lines = log_lines()
    recorded = next(line for line in lines if line["message"] == "forward recorded")
    previewed = next(line for line in lines if line["message"] == "preview sent")
    assert recorded["draft_id"] and recorded["operator_id"]
    assert (previewed["draft_id"], previewed["operator_id"]) == (
        recorded["draft_id"],
        recorded["operator_id"],
    )
    assert previewed["level"] == "INFO"


async def test_logs_never_contain_the_bot_token(
    operator: int,
    send_update: Webhook,
    run_jobs: RunJobs,
    fake_telegram: FakeTelegram,
    log_lines: LogLines,
) -> None:
    fake_telegram.fail_next("sendMessage", status=502, description="Bad Gateway")

    await send_update(forwarded_post(operator, text="Deal!"))
    await run_jobs()

    lines = log_lines()
    assert any(line["message"] == "preview sent" for line in lines)
    assert not [line for line in lines if BOT_TOKEN in json.dumps(line)]
