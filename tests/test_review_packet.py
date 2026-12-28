"""The registration reviewer's packet (PLAN §17 topic 30): one entry's text, cut
at the next entry, and nothing after it."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import review_packet  # noqa: E402

PLAN = """## §17 Next steps

7. **Seven** *(registered)*

    body of seven

8. **Eight** *(registered)*

    body of eight
    **Results:** eight's numbers

## §18 Other
"""


def test_topic_text_is_one_entry_and_stops_at_the_next():
    t = review_packet.topic_text(PLAN, 7)
    assert t.startswith("7. **Seven**") and "body of seven" in t
    assert "Eight" not in t


def test_the_last_entry_stops_at_the_next_section():
    t = review_packet.topic_text(PLAN, 8)
    assert "eight's numbers" in t and "§18" not in t


def test_the_packet_is_prompt_then_registration_then_code():
    p = review_packet.build(30, ["tools/review_packet.py"], None)
    assert p.index("VERDICT: DEFECT FOUND | NONE FOUND") < p.index("# The registration") \
        < p.index("30. **") < p.index("# The code") < p.index("def topic_text")
