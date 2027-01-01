"""
course_codes.py  --  one way to write a course code.

ASSIST writes "MATH 193" and the DVC catalog writes "MATH-193". Everything in
this project uses the ASSIST way, so run codes from any other source through
course_code() before comparing them.
"""

import re

_SEPARATORS = re.compile(r"[\s\-\u2010-\u2015]+")


def course_code(text):
    """'MATH-193', 'math 193' and ' MATH  193 ' all become 'MATH 193'."""
    return _SEPARATORS.sub(" ", text.strip()).upper()
