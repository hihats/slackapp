"""Unit tests for unanswered_mentions module"""

import time
from unittest.mock import MagicMock, patch

import pytest

from slack_sdk.errors import SlackApiError

from unanswered_mentions import (
    check_user_reactions_and_replies,
    format_message_data,
    get_messages_with_mentions,
    search_mentions_by_channel,
)


def _thread(*messages):
    return [{"ts": ts, "user": user, "text": "t"} for ts, user in messages]


# --- check_user_reactions_and_replies ---


@patch("unanswered_mentions.fetch_channel_history", return_value=[])
@patch("unanswered_mentions.fetch_all_thread_replies")
class TestCheckUserReactionsAndReplies:
    def test_reply_only_before_mention_is_unanswered(self, replies, _history):
        """メンションより前にだけ本人の返信があるスレッドは未回答"""
        replies.return_value = _thread(("100.0", "U2"), ("150.0", "U1"), ("200.0", "U2"))
        mention = {"ts": "200.0", "thread_ts": "100.0", "user": "U2", "text": "<@U1> 教えて"}

        answered, _, _ = check_user_reactions_and_replies(MagicMock(), "C1", mention, "U1")

        assert answered is False

    def test_reply_after_mention_is_answered(self, replies, _history):
        """メンションより後に本人の返信があれば回答済み"""
        replies.return_value = _thread(("100.0", "U2"), ("200.0", "U2"), ("250.0", "U1"))
        mention = {"ts": "200.0", "thread_ts": "100.0", "user": "U2", "text": "<@U1> 教えて"}

        answered, kind, _ = check_user_reactions_and_replies(MagicMock(), "C1", mention, "U1")

        assert (answered, kind) == (True, "reply")

    @pytest.mark.parametrize("name", ["done", "done3", "white_check_mark", "heavy_check_mark",
                                      "ballot_box_with_check", "white_check_mark::skin-tone-2"])
    def test_closing_reaction_is_answered(self, _replies, _history, name):
        """終止符系のリアクションは返信がなくても回答済み"""
        mention = {"ts": "200.0", "user": "U2", "text": "<@U1> 教えて",
                   "reactions": [{"name": name, "users": ["U1"]}]}

        answered, kind, _ = check_user_reactions_and_replies(MagicMock(), "C1", mention, "U1")

        assert (answered, kind) == (True, "reaction")

    def test_non_closing_reaction_only_is_unanswered_with_reaction_name(self, _replies, _history):
        """終止符系でないリアクションだけなら未回答とし、リアクション名を返す（肌色指定は除く）"""
        mention = {"ts": "200.0", "user": "U2", "text": "<@U1> 教えて",
                   "reactions": [{"name": "ok_hand::skin-tone-2", "users": ["U1"]}]}

        result = check_user_reactions_and_replies(MagicMock(), "C1", mention, "U1")

        assert result == (False, "reaction_only", "ok_hand")

    def test_others_closing_reaction_is_ignored(self, _replies, _history):
        """他人が付けた done は本人の対応にならない"""
        mention = {"ts": "200.0", "user": "U2", "text": "<@U1> 教えて",
                   "reactions": [{"name": "done", "users": ["U3"]}]}

        answered, kind, _ = check_user_reactions_and_replies(MagicMock(), "C1", mention, "U1")

        assert (answered, kind) == (False, None)

    def test_reply_check_failure_is_not_reported_as_reaction_only(self, replies, _history):
        """返信の確認に失敗したら、返信済みかもしれないので「リアクションのみ」とは言わない"""
        replies.side_effect = SlackApiError("failed", {"error": "ratelimited"})
        mention = {"ts": "200.0", "thread_ts": "200.0", "user": "U2", "text": "<@U1> 教えて",
                   "reactions": [{"name": "ok_hand", "users": ["U1"]}]}

        result = check_user_reactions_and_replies(MagicMock(), "C1", mention, "U1")

        assert result == (False, "check_failed", None)

    def test_non_closing_reaction_with_reply_is_answered(self, replies, _history):
        """非終止符系のリアクションがあっても、後に返信があれば回答済み"""
        replies.return_value = _thread(("200.0", "U2"), ("250.0", "U1"))
        mention = {"ts": "200.0", "thread_ts": "200.0", "user": "U2", "text": "<@U1> 教えて",
                   "reactions": [{"name": "ok_hand", "users": ["U1"]}]}

        answered, kind, _ = check_user_reactions_and_replies(MagicMock(), "C1", mention, "U1")

        assert (answered, kind) == (True, "reply")


# --- followup: スレッド外のメンションに、直後のスレッド外の投稿で答えた場合 ---


def _post(ts, user, thread_ts=None):
    post = {"ts": ts, "user": user, "text": "p"}
    if thread_ts:
        post["thread_ts"] = thread_ts
    return post


@patch("unanswered_mentions.fetch_all_thread_replies", return_value=[])
class TestFollowup:
    def test_next_top_level_post_by_user_answers_top_level_mention(self, _replies):
        """スレッド外のメンションの次のスレッド外の投稿が本人なら回答済み"""
        mention = {"ts": "200.0", "user": "U2", "text": "<@U1> 教えて"}
        history = [[_post("260.0", "U1"), _post("230.0", "U1")]]

        with patch("unanswered_mentions.fetch_channel_history", return_value=history):
            answered, kind, _ = check_user_reactions_and_replies(MagicMock(), "C1", mention, "U1")

        assert (answered, kind) == (True, "followup")

    def test_other_users_post_in_between_leaves_top_level_mention_unanswered(self, _replies):
        """間に他の人の投稿が挟まったら、後の本人の投稿は返答とみなさない"""
        mention = {"ts": "200.0", "user": "U2", "text": "<@U1> 教えて"}
        history = [[_post("260.0", "U1"), _post("230.0", "U3")]]

        with patch("unanswered_mentions.fetch_channel_history", return_value=history):
            answered, _, _ = check_user_reactions_and_replies(MagicMock(), "C1", mention, "U1")

        assert answered is False

    def test_thread_reply_in_between_is_not_a_next_post(self, _replies):
        """スレッド内の返信（ブロードキャスト）は「次の投稿」に数えない"""
        mention = {"ts": "200.0", "user": "U2", "text": "<@U1> 教えて"}
        history = [[_post("260.0", "U1"), _post("230.0", "U3", thread_ts="100.0")]]

        with patch("unanswered_mentions.fetch_channel_history", return_value=history):
            answered, kind, _ = check_user_reactions_and_replies(MagicMock(), "C1", mention, "U1")

        assert (answered, kind) == (True, "followup")

    def test_top_level_post_does_not_answer_mention_inside_thread(self, _replies):
        """スレッド内のメンションは、本人のスレッド外の投稿では回答済みにならない"""
        mention = {"ts": "200.0", "thread_ts": "100.0", "user": "U2", "text": "<@U1> 教えて"}
        history = [[_post("260.0", "U1")]]

        with patch("unanswered_mentions.fetch_channel_history", return_value=history):
            answered, _, _ = check_user_reactions_and_replies(MagicMock(), "C1", mention, "U1")

        assert answered is False


# --- search_mentions_by_channel ---


@patch("unanswered_mentions.time.sleep")
@patch("unanswered_mentions.get_user_info", return_value=None)
@patch("unanswered_mentions.fetch_channel_history", return_value=[])
@patch("unanswered_mentions.get_messages_with_mentions")
class TestSearchMentionsByChannel:
    def test_reaction_only_mention_carries_reaction_to_output(self, mentions, _history, _user, _sleep):
        """リアクションだけの件は、未回答一覧の出力に reaction が入る"""
        mentions.return_value = [{"ts": "200.0", "user": "U2", "text": "<@U1> 教えて",
                                  "reactions": [{"name": "ok_hand", "users": ["U1"]}]}]

        unanswered, _ = search_mentions_by_channel(
            MagicMock(), [{"id": "C1", "name": "general"}], "U1", 1, None)

        assert [(m["reaction"], m["check_failed"]) for m in unanswered] == [("ok_hand", False)]

    @patch("unanswered_mentions.fetch_all_thread_replies",
           side_effect=SlackApiError("failed", {"error": "ratelimited"}))
    def test_check_failure_is_carried_to_output(self, _replies, mentions, _history, _user, _sleep):
        """返信の確認に失敗した件は、未回答一覧で reaction が None、check_failed が True になる"""
        mentions.return_value = [{"ts": "200.0", "thread_ts": "100.0", "user": "U2",
                                  "text": "<@U1> 教えて",
                                  "reactions": [{"name": "ok_hand", "users": ["U1"]}]}]

        unanswered, _ = search_mentions_by_channel(
            MagicMock(), [{"id": "C1", "name": "general"}], "U1", 1, None)

        assert [(m["reaction"], m["check_failed"]) for m in unanswered] == [(None, True)]


# --- format_message_data ---


class TestFormatMessageData:
    def test_thread_reply_has_thread_ts(self):
        """スレッド内の投稿は thread_ts を出す"""
        message = {"ts": "200.0", "thread_ts": "100.0", "user": "U2", "text": "<@U1> 教えて"}

        data = format_message_data(message, "C1", "#general", None, None)

        assert data["thread_ts"] == "100.0"

    def test_reaction_is_output_and_defaults_to_none(self):
        """リアクションのみで拾った件は reaction を出し、なければ None"""
        message = {"ts": "200.0", "user": "U2", "text": "<@U1> 教えて"}

        with_reaction = format_message_data(message, "C1", "#general", None, None, reaction="ok_hand")
        without = format_message_data(message, "C1", "#general", None, None)

        assert (with_reaction["reaction"], without["reaction"]) == ("ok_hand", None)


# --- get_messages_with_mentions ---


def _ts(days_ago):
    return f"{time.time() - days_ago * 86400:.6f}"


def _slack(thread, matches):
    """期間内に親がないチャンネルと、検索結果・スレッドを返す偽の Slack クライアント"""
    client = MagicMock()
    client.conversations_history.return_value = {"ok": True, "messages": []}
    client.search_messages.return_value = {
        "ok": True,
        "messages": {"matches": matches, "pagination": {"page": 1, "page_count": 1}},
    }
    client.conversations_replies.return_value = {"ok": True, "messages": thread}
    return client


class TestGetMessagesWithMentions:
    def test_mention_in_thread_started_before_period_is_returned(self):
        """期間より前に始まったスレッドの中の、期間内のメンションも返す"""
        parent_ts, mention_ts = _ts(days_ago=100), _ts(days_ago=1)
        thread = [
            {"ts": parent_ts, "user": "U2", "text": "相談です", "reply_count": 1},
            {"ts": mention_ts, "thread_ts": parent_ts, "user": "U2", "text": "<@U1> 教えて"},
        ]
        permalink = ("https://example.slack.com/archives/C1/p"
                     f"{mention_ts.replace('.', '')}?thread_ts={parent_ts}")
        client = _slack(thread, [{"ts": mention_ts, "permalink": permalink}])

        messages = get_messages_with_mentions(client, "C1", "U1", 7)

        assert [m["ts"] for m in messages] == [mention_ts]
        assert messages[0]["thread_ts"] == parent_ts

    def test_mention_before_period_is_not_returned(self):
        """検索に入っても、期間より前のメンションは返さない"""
        old_ts = _ts(days_ago=7.5)
        message = {"ts": old_ts, "user": "U2", "text": "<@U1> 教えて"}
        permalink = f"https://example.slack.com/archives/C1/p{old_ts.replace('.', '')}"
        client = _slack([message], [{"ts": old_ts, "permalink": permalink}])

        messages = get_messages_with_mentions(client, "C1", "U1", 7)

        assert messages == []
