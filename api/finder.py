
import re
from assist_api import institution_names

# Words that do not count when making initials: "University OF California".
_SMALL_WORDS = {"of", "the", "at", "and", "in", "for", "with", "a"}

# Common ways people shorten school names, spelled out the way ASSIST does.
_SHORTHAND = [
    (r"^uc\b", "university of california"),
    (r"^csu\b", "california state university"),
    (r"^cal state\b", "california state university"),
    (r"^cal poly\b", "california polytechnic university"),
    (r"\bslo\b", "san luis obispo"),
    (r"\bla\b", "los angeles"),
    (r"\bsd\b", "san diego"),
    (r"\bsf\b", "san francisco"),
    (r"\bsb\b", "santa barbara"),
    (r"\bsc\b", "santa cruz"),
    (r"\bcc\b", "community college"),
]

# The degree at the end of a major's name: ", B.S."  "/B.A."  " B.S."
_DEGREE = r"(b\s?s|b\s?a|b\s?f\s?a|b\s?m|b\s?arch|b\s?s\s?n|b\s?a\s?s)"

# make everything lower case, no punc -> check for match (e.g. 'U.C.  Berkeley' -> 'u c berkeley')
def _plain(text):
    text = (text or "").lower().replace("&", " and ")
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", text)).strip()

# get initials, skip _SMALL_WORDS -> check for match (e.g. University of California, Los Angeles' -> 'ucla'
def _initials(text):
    return "".join(word[0] for word in _plain(text).split() if word not in _SMALL_WORDS)

# checks whether every word you type is the start of some word in the major -> check for match (e.g. econ -> ec)
def _contains_words(haystack, needle):
    words = haystack.split()
    return all(any(word.startswith(part) for word in words) for part in needle.split())

#Run the tests from strictest to loosest; return the first non-empty result -> check for match
def _first_that_matches(tests):
    for test in tests:
        found = test()
        if found:
            return found
    return []


# Schools --------------------------------------------------
def find_schools(institutions, text, community_college):
    """
    Find the school(s) matching what the user typed.

    institutions       the list from AssistClient.institutions()
    text               what the user typed, e.g. "DVC" or "UC Berkeley"
    community_college  True to look only among community colleges (the
                       "from" school), False to look only among universities

    Returns a list: one entry when the match is clear, several when it is
    ambiguous, none when nothing fits.
    """
    pool = [i for i in institutions if bool(i.get("isCommunityCollege")) == community_college]
    typed = _plain(text)
    if not typed:
        return []
    spelled_out = typed
    for pattern, replacement in _SHORTHAND:
        spelled_out = re.sub(pattern, replacement, spelled_out)

    def names(institution):
        return [_plain(name) for name in institution_names(institution)]

    def code(institution):
        return _plain(institution.get("code"))

    return _first_that_matches([
        lambda: [i for i in pool if typed in names(i) or spelled_out in names(i)],                        # 1. The exact name: "Diablo Valley College"
        lambda: [i for i in pool if code(i) == typed.replace(" ", "")],                                   # 2. ASSIST's own short code: "UCB", "UCLA", "SJSU"
        lambda: [i for i in pool if typed.replace(" ", "") in [_initials(n) for n in names(i)]],          # 3. The initials of the name: "DVC", "LPC"
        lambda: [i for i in pool if any(_contains_words(n, spelled_out) for n in names(i))],              # 4. Every word you typed appears in the name: "berkeley", "uc davis"
        lambda: [i for i in pool if any(_contains_words(n, typed) for n in names(i))],
    ])


# MAJORS --------------------------------------------------
def _core(label): 
    label = re.sub(r"^[A-Z]{2,6}:\s*", "", label or "")
    return re.sub(rf"\s{_DEGREE}$", "", _plain(label)).strip()                      # strip CSE: Computer Science B.S.  -> 'computer science'


# find majors that match what the user types -> returns a list (either 1 entry when clear, multiple if ambigous, or none)
def find_majors(majors, text):
    typed = _plain(text)
    if not typed:
        return []
    typed_core = re.sub(rf"\s{_DEGREE}$", "", typed).strip()

    def label(major):
        return major.get("label", "")

    return _first_that_matches([
        lambda: [m for m in majors if _plain(label(m)) == typed],                   # 1. The full official name: "Computer Science/B.S."
        lambda: [m for m in majors if _core(label(m)) == typed_core],               # 2. The name without the degree:   "Computer Science"
        lambda: [m for m in majors if _initials(_core(label(m))) == typed.replace(" ", "") and len(typed) >= 3],  # 3. Its initials: "EECS"
        lambda: [m for m in majors if _contains_words(_plain(label(m)), typed)],    # 4. Every word you typed appears:  "electrical computer"

    ])


"""
finder.py  --  turn what you type into what ASSIST calls it.

WHAT THIS FILE DOES (plain English)
-----------------------------------
ASSIST knows schools and majors by exact official names and id numbers:
"University of California, Berkeley" (id 79), "Electrical Engineering &
Computer Sciences, B.S.". Nobody wants to type those. This file lets you type
"UC Berkeley", "berkeley", "UCB", "DVC" or "EECS" and works out which official
entry you meant.

If what you typed fits exactly one entry, that entry is used. If it fits
several (for example "san diego" fits UC San Diego, San Diego State and the
University of San Diego), ALL of them are returned and the program asks you
which one. It never silently picks one of several plausible answers.

Nothing in this file talks to the internet; it only compares text.
"""
