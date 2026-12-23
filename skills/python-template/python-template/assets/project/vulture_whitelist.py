# Confirmed vulture false positives. Regenerate after a real change with:
#     uv run vulture --make-whitelist src tests > vulture_whitelist.py
# Read the diff before committing it: a genuinely dead symbol whitelisted here
# is dead code the gate will never mention again.

# pytest calls the hook by name, and reads both attributes off the report.
_.pytest_runtest_makereport  # unused function (tests/conftest.py)
_.outcome  # unused attribute (tests/conftest.py)
_.longrepr  # unused attribute (tests/conftest.py)
# The starting example of a project error. Delete this line once code raises it.
_.ConfigurationError  # unused class (src/example_project/exceptions.py)
