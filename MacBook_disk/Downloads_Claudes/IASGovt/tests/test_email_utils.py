import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import project_paths  # noqa: F401

from email_utils import deobfuscate_email, title_text


def test_deobfuscate_bracket_form():
    assert deobfuscate_email("secy-mopr[at]nic[dot]in") == "secy-mopr@nic.in"


def test_deobfuscate_word_form():
    assert deobfuscate_email("secy-mopr at nic dot in") == "secy-mopr@nic.in"


def test_deobfuscate_plain():
    assert deobfuscate_email("secy-mopr@nic.in") == "secy-mopr@nic.in"


def test_title_text_dict():
    assert title_text({"en": "Secretary"}) == "Secretary"
