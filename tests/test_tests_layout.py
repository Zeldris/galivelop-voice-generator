"""Nothing at module level follows the `if __name__ == "__main__":` guard in a test file.

Code after the guard still runs on import, but `python -m tests.x` defines it only after `unittest.main()`
has already collected the tests, so a class placed there silently never runs that way.
"""
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
GUARD = 'if __name__ == "__main__":'


def code_after_guard(text):
    """Line numbers of module-level code after the main guard."""
    found, after = [], False
    for number, line in enumerate(text.splitlines(), 1):
        if line.rstrip() == GUARD:
            after = True
            continue
        if after and line.strip() and not line[0].isspace() and not line.startswith("#"):
            found.append(number)
    return found


class TestsLayoutTest(unittest.TestCase):
    def test_nothing_after_main_guard(self):
        bad = ["%s:%d" % (path.name, n) for path in sorted(TESTS.glob("test_*.py"))
               for n in code_after_guard(path.read_text(encoding="utf-8"))]
        self.assertEqual(bad, [], "module-level code after the __main__ guard: " + ", ".join(bad))

    def test_detects_a_class_after_the_guard(self):
        self.assertEqual(code_after_guard(GUARD + "\n    main()\n\n# note\nclass X:\n    pass\n"), [5])


if __name__ == "__main__":
    unittest.main()
