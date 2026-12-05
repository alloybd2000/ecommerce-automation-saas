"""Hand-edited drafts: a post edited in the master channel while it waits for a decision
is published as edited (master channel ticket 06)."""

from tests.conftest import (
    OPERATOR_TELEGRAM_ID,
    OTHER_OPERATOR_TELEGRAM_ID,
    LogIn,
    RunJobs,
    Webhook,
    master_channel_of,
)
from tests.fake_telegram import FakeTelegram, SentRequest
from tests.review_helpers import (
    CHANNELS,
    buttons,
    channel_posts,
    forward_and_review,
    operator_with_channels,
    press,
    summary_edits,
)
from tests.test_affiliate_conversion import WATCH, link_post
from tests.updates import edited_channel_post, forwarded_album, forwarded_post

MASTER = master_channel_of(OPERATOR_TELEGRAM_ID)
EDITED_BY_HAND = "✏️ Edited by hand: it will be published exactly as it is now."


def post_in_master_channel(fake: FakeTelegram, method: str = "sendMessage") -> SentRequest:
    """The draft's post in the master channel (not "Converting…" or its summary)."""
    [post] = [
        r
        for r in fake.requests
        if r.method == method
        and r.delivered
        and r.payload["chat_id"] == MASTER
        and "reply_markup" not in r.payload
        and r.payload.get("text") != "Converting…"
    ]
    return post


async def waiting_draft(
    log_in: LogIn, send_update: Webhook, run_jobs: RunJobs, fake: FakeTelegram, text: str = "Deal!"
) -> tuple[SentRequest, SentRequest]:
    """A text draft waiting for review: its post and its summary in the master channel."""
    await operator_with_channels(log_in, fake)
    summary = await forward_and_review(
        send_update, run_jobs, fake, forwarded_post(OPERATOR_TELEGRAM_ID, text=text)
    )
    return post_in_master_channel(fake), summary


async def test_a_post_edited_in_the_master_channel_is_published_as_edited(
    log_in: LogIn, send_update: Webhook, run_jobs: RunJobs, fake_telegram: FakeTelegram
) -> None:
    post, summary = await waiting_draft(log_in, send_update, run_jobs, fake_telegram)
    bold = [{"type": "bold", "offset": 0, "length": 6}]
    assert post.message_id is not None

    await send_update(
        edited_channel_post(MASTER, post.message_id, text="Better deal!", entities=bold)
    )
    await run_jobs()
    await press(send_update, summary, "Publish now", presser=OPERATOR_TELEGRAM_ID)
    await run_jobs()

    assert channel_posts(fake_telegram, "sendMessage") == [
        {"chat_id": chat_id, "text": "Better deal!", "entities": bold} for chat_id in CHANNELS
    ]


async def test_the_summary_says_the_post_was_edited_by_hand(
    log_in: LogIn, send_update: Webhook, run_jobs: RunJobs, fake_telegram: FakeTelegram
) -> None:
    post, summary = await waiting_draft(log_in, send_update, run_jobs, fake_telegram)
    assert post.message_id is not None

    await send_update(edited_channel_post(MASTER, post.message_id, text="Better deal!"))
    await send_update(edited_channel_post(MASTER, post.message_id, text="Best deal!"))
    await run_jobs()

    edits = summary_edits(fake_telegram, summary)
    assert edits and all(EDITED_BY_HAND in text for text in edits)
    redrawn = fake_telegram.review_summaries()[-1]
    assert redrawn.message_id == summary.message_id
    assert buttons(redrawn) == ["Publish now", "Reject"]
    # The bot never touches the post itself: what the editor wrote stays as written.
    assert [
        p for p in fake_telegram.calls("editMessageText") if p["message_id"] == post.message_id
    ] == []


async def test_a_replaced_photo_and_caption_are_published(
    log_in: LogIn, send_update: Webhook, run_jobs: RunJobs, fake_telegram: FakeTelegram
) -> None:
    await operator_with_channels(log_in, fake_telegram)
    summary = await forward_and_review(
        send_update,
        run_jobs,
        fake_telegram,
        forwarded_post(OPERATOR_TELEGRAM_ID, photo_file_ids=["old"], caption="Sale"),
    )
    post = post_in_master_channel(fake_telegram, "sendPhoto")
    assert post.message_id is not None

    await send_update(
        edited_channel_post(MASTER, post.message_id, photo_file_id="new", caption="Big sale")
    )
    await run_jobs()
    await press(send_update, summary, "Publish now", presser=OPERATOR_TELEGRAM_ID)
    await run_jobs()

    assert [
        (p["chat_id"], p["photo"], p["caption"]) for p in channel_posts(fake_telegram, "sendPhoto")
    ] == [(chat_id, "new", "Big sale") for chat_id in CHANNELS]


async def test_an_albums_items_are_edited_one_by_one(
    log_in: LogIn, send_update: Webhook, run_jobs: RunJobs, fake_telegram: FakeTelegram
) -> None:
    await operator_with_channels(log_in, fake_telegram)
    for update in forwarded_album(OPERATOR_TELEGRAM_ID, ["a", "b", "c"], captions={0: "Three"}):
        await send_update(update)
    await run_jobs()
    [summary] = fake_telegram.review_summaries()
    [album] = [r for r in fake_telegram.requests if r.method == "sendMediaGroup"]
    assert album.message_id is not None
    first, second = album.message_id, album.message_id + 1

    # The second item's photo is replaced; then the caption, on the first item.
    await send_update(edited_channel_post(MASTER, second, photo_file_id="b2", media_group_id="g"))
    await send_update(
        edited_channel_post(
            MASTER, first, photo_file_id="a", caption="Three deals", media_group_id="g"
        )
    )
    await run_jobs()
    await press(send_update, summary, "Publish now", presser=OPERATOR_TELEGRAM_ID)
    await run_jobs()

    published = [p for p in fake_telegram.calls("sendMediaGroup") if p["chat_id"] in CHANNELS]
    assert [p["chat_id"] for p in published] == list(CHANNELS)
    for sent in published:
        assert [item["media"] for item in sent["media"]] == ["a", "b2", "c"]
        assert sent["media"][0]["caption"] == "Three deals"


async def test_editing_a_draft_with_a_failed_link_leaves_publish_now_and_reject(
    log_in: LogIn, send_update: Webhook, run_jobs: RunJobs, fake_telegram: FakeTelegram
) -> None:
    await operator_with_channels(log_in, fake_telegram)
    failed = await forward_and_review(
        send_update, run_jobs, fake_telegram, link_post(OPERATOR_TELEGRAM_ID, WATCH)
    )
    post = post_in_master_channel(fake_telegram)
    assert buttons(failed) == ["Retry", "Publish anyway", "Reject"]
    assert post.message_id is not None
    fixed = "Deal: https://s.daraz.com.bd/s.mine"

    await send_update(edited_channel_post(MASTER, post.message_id, text=fixed))
    await run_jobs()
    redrawn = fake_telegram.review_summaries()[-1]
    # A Retry button still on someone's screen does nothing now.
    await press(send_update, failed, "Retry", presser=OPERATOR_TELEGRAM_ID)
    await run_jobs()
    await press(send_update, redrawn, "Publish now", presser=OPERATOR_TELEGRAM_ID)
    await run_jobs()

    assert buttons(redrawn) == ["Publish now", "Reject"]
    assert EDITED_BY_HAND in redrawn.payload["text"]
    assert "failed" not in redrawn.payload["text"]
    assert [a.get("text") for a in fake_telegram.calls("answerCallbackQuery")] == [
        "Nothing to retry.",
        "Publishing…",
    ]
    # Published exactly as written: nothing is converted again.
    assert [p["text"] for p in channel_posts(fake_telegram, "sendMessage")] == [fixed] * len(
        CHANNELS
    )


async def test_an_edit_after_publish_now_changes_nothing(
    log_in: LogIn, send_update: Webhook, run_jobs: RunJobs, fake_telegram: FakeTelegram
) -> None:
    post, summary = await waiting_draft(log_in, send_update, run_jobs, fake_telegram)
    assert post.message_id is not None

    # Pressed, and not yet published when the edit arrives.
    await press(send_update, summary, "Publish now", presser=OPERATOR_TELEGRAM_ID)
    await send_update(edited_channel_post(MASTER, post.message_id, text="Too late"))
    await run_jobs()
    # And once more when it is published and gone.
    await send_update(edited_channel_post(MASTER, post.message_id, text="Much too late"))
    await run_jobs()

    assert [p["text"] for p in channel_posts(fake_telegram, "sendMessage")] == ["Deal!"] * len(
        CHANNELS
    )
    assert all(EDITED_BY_HAND not in text for text in summary_edits(fake_telegram, summary))


async def test_an_edit_that_changes_nothing_is_not_a_hand_edit(
    log_in: LogIn, send_update: Webhook, run_jobs: RunJobs, fake_telegram: FakeTelegram
) -> None:
    # As when Telegram reports the bot's own redraw of the post after a retry.
    post, summary = await waiting_draft(log_in, send_update, run_jobs, fake_telegram)
    assert post.message_id is not None

    await send_update(edited_channel_post(MASTER, post.message_id, text="Deal!"))
    await run_jobs()

    assert summary_edits(fake_telegram, summary) == []


async def test_edits_to_other_messages_are_ignored(
    log_in: LogIn, send_update: Webhook, run_jobs: RunJobs, fake_telegram: FakeTelegram
) -> None:
    post, summary = await waiting_draft(log_in, send_update, run_jobs, fake_telegram)
    assert post.message_id is not None and summary.message_id is not None

    # The summary itself, a message that isn't a draft's, and the same message ID in
    # another channel.
    edits = [
        edited_channel_post(MASTER, summary.message_id, text="Hijacked"),
        edited_channel_post(MASTER, 999_999, text="Unrelated"),
        edited_channel_post(-1001777000001, post.message_id, text="Elsewhere"),
    ]
    responses = [await send_update(update) for update in edits]
    await run_jobs()
    await press(send_update, summary, "Publish now", presser=OPERATOR_TELEGRAM_ID)
    await run_jobs()

    assert [r.status_code for r in responses] == [200, 200, 200]
    assert [p["text"] for p in channel_posts(fake_telegram, "sendMessage")] == ["Deal!"] * len(
        CHANNELS
    )


async def test_an_edit_in_one_operators_master_channel_leaves_anothers_draft_alone(
    log_in: LogIn, send_update: Webhook, run_jobs: RunJobs, fake_telegram: FakeTelegram
) -> None:
    await operator_with_channels(log_in, fake_telegram)
    await operator_with_channels(log_in, fake_telegram, OTHER_OPERATOR_TELEGRAM_ID)
    mine = await forward_and_review(
        send_update, run_jobs, fake_telegram, forwarded_post(OPERATOR_TELEGRAM_ID, text="Deal!")
    )
    post = post_in_master_channel(fake_telegram)
    assert post.message_id is not None

    await send_update(
        edited_channel_post(
            master_channel_of(OTHER_OPERATOR_TELEGRAM_ID), post.message_id, text="Not yours"
        )
    )
    await run_jobs()

    assert summary_edits(fake_telegram, mine) == []


async def test_an_edit_needs_the_webhook_secret(
    log_in: LogIn, send_update: Webhook, run_jobs: RunJobs, fake_telegram: FakeTelegram
) -> None:
    post, summary = await waiting_draft(log_in, send_update, run_jobs, fake_telegram)
    assert post.message_id is not None

    refused = await send_update(
        edited_channel_post(MASTER, post.message_id, text="Forged"), secret="wrong"
    )
    await run_jobs()

    assert refused.status_code == 401
    assert summary_edits(fake_telegram, summary) == []
