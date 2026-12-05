from app.chat.followups import FollowupFilter, split_followups


def test_split_returns_clean_answer_and_capped_deduped_questions():
    text = "Hi\n<followups>\n- A?\n- B?\n- A?\n- C?\n- D?\n</followups>"
    assert split_followups(text) == ("Hi", ["A?", "B?", "C?"])


def test_split_without_block_is_unchanged():
    assert split_followups("Just an answer.") == ("Just an answer.", [])


def test_split_unclosed_block_is_hidden_and_gives_no_questions():
    assert split_followups("Hi\n<followups>\n- A?") == ("Hi", [])


def test_split_keeps_a_lone_angle_bracket():
    assert split_followups("stock < 10 items") == ("stock < 10 items", [])


def test_split_block_only_gives_empty_answer():
    assert split_followups("<followups>\n- A?\n</followups>") == ("", ["A?"])


def run_filter(chunks):
    f = FollowupFilter()
    return "".join(f.feed(c) for c in chunks) + f.flush()


def test_filter_hides_a_tag_split_across_chunks():
    assert run_filter(["Hi <foll", "owups>\n- A?\n</followups>"]) == "Hi"


def test_filter_shows_a_lone_angle_bracket_split_across_chunks():
    assert run_filter(["stock <", " 10"]) == "stock < 10"


def test_filter_streams_plain_text_through_immediately():
    f = FollowupFilter()
    assert f.feed("Hello ") == "Hello"  # the trailing space is held until more text follows
    assert f.feed("world") == " world"


def test_filter_unclosed_block_shows_nothing_after_the_tag():
    assert run_filter(["Hi\n<followups>\n- A", "?"]) == "Hi"
