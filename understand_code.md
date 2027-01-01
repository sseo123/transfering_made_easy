
1. transfer_plan.py, aka main():
    • takes what user inputs, asks other files to do each step in order
    • handles output errors

    • if __name__ calls main and tries code in a try / except block in case of errors
    • uses pythons argparse to read any flags you passed

    • creates an AssistClient from file assist_api.py -> asks ASSIST or the cache for two master lists
    • every school, every year -> splits into cc vs uni -> calls find_schools() from finder.py + choose_one() to lock in cc
    • choose one 
        a. 1 match: use it
        b. 0 match: use difflib.get_close_matches to suggest
        c. multiple matches: prints a numbered list and asks which one?
    
    • if you didn't pass in year, it just calls the most recent one
        -> assit sometimes posts year before actual data goes up, so it falls back to check previous years (up to 4)

    • loops through each (university, major) pair you asked for, matched uni and major, downloads raw json, and hands jason to parser

    
2. finder.py:
    • Helper functions for matching and finding schools/majors.
    • _plain(text): Normalizes text by lowercasing and removing punctuation.
    • _initials(text): Creates an acronym from the first letters of words (e.g., 'University of California, Los Angeles' -> 'ucla').
    • _contains_words(haystack, needle): Checks if every word in `needle` is the start of some word in `haystack`.
    • _first_that_matches(tests): Runs a list of test functions and returns the first non-empty result.
    • prob won't need once dropdown menu comes for ui, but is useful for typing in cli

    