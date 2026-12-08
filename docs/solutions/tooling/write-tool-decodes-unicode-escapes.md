---
title: A test file written by an agent contained real bidi/zero-width characters instead of \u escapes
date: 2026-12-08
component: repo
problem_type: security
tags: [unicode, trojan-source, agents, pre-commit]
---

## Symptom

The new pre-commit hook (`scripts/check_unicode_safety.py`, D250) refused a commit:

```text
tests/test_unicode_safety.py:13:32 U+202E RIGHT-TO-LEFT OVERRIDE
tests/test_unicode_safety.py:19:28 U+200B ZERO WIDTH SPACE
```

## Cause

The agent wrote Python string literals such as `"\u202e"` through a file-writing tool whose JSON input decoded the
escape, so the file held the invisible character itself. In an editor it looked identical to the intended source.

## Fix

It happened twice the same day: the first draft of THIS note held the real character where it meant to show
the escape text, and the unicode check refused it too.

Build such characters at run time (`chr(0x202E)`), never as literals; the test file now does. The hook and the `Lint /
Unicode safety` check catch any recurrence. When an agent writes a file containing escapes, read the bytes back
(`python -c "print(open(f, encoding='utf-8').read().encode('unicode_escape'))"`) if in doubt.
