"""Tests for scripts/check_unicode_safety.py (D250): what it flags and what it must leave alone.

The forbidden characters are built with chr() so this file itself stays free of them (the check scans it too).
"""

from scripts.check_unicode_safety import find_hits

RLO, LRI, PDI = chr(0x202E), chr(0x2066), chr(0x2069)  # bidirectional controls
ZWSP, ZWJ, BOM = chr(0x200B), chr(0x200D), chr(0xFEFF)


def test_plain_text_and_project_symbols_pass():
    # Typography and the assumption flags the docs use every day must never be flagged.
    assert find_hits("ROS — 7.9 ch/h × 3.34 ≥ 7 m/s 🔴 🟡 é\n") == []


def test_bidi_override_is_flagged():
    # The classic Trojan Source pattern: a right-to-left override inside a comment.
    hits = find_hits(f"x = 1  # {RLO}}} {LRI}if admin:{PDI}\n")
    assert [cp for _, _, cp in hits] == [0x202E, 0x2066, 0x2069]
    assert hits[0][:2] == (1, 10)


def test_zero_width_space_in_a_name_is_flagged():
    assert find_hits(f"value{ZWSP}_lost = 0\n") == [(1, 6, 0x200B)]


def test_joiner_inside_emoji_passes_but_between_letters_fails():
    assert find_hits(f"team 👩{ZWJ}💻 here\n") == []
    assert find_hits(f"ad{ZWJ}min\n") == [(1, 3, 0x200D)]


def test_bom_only_allowed_at_file_start():
    assert find_hits(f"{BOM}name: x\n") == []
    assert find_hits(f"name: x\n{BOM}more\n") == [(2, 1, 0xFEFF)]
