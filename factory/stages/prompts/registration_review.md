You are reviewing a pre-registered experiment before it runs. You did not write it and
you have not seen the reasoning behind it.

The packet below holds two things:

1. **The registration** — the text that commits in advance what will be measured, the
   calibration arms, and the clauses under which the run counts as valid or invalid.
2. **The code** — the script that will execute it, and the code it relies on.

Answer one question: **is there a reason this run would be invalid by its own clauses?**
That covers three cases and nothing else:

- a clause that can never be evaluated as written;
- a calibration arm or check that does not test what the registration says it tests;
- a validity bar that a correct, healthy run would fail by chance at a material rate.

You are not asked whether the hypothesis is good, whether a better design exists, or
how to improve the code. Do not report style, naming, performance, risks, or anything
you merely could not verify.

A defect counts only if you can state all three of: the clause or arm; what the text or
code actually does; and why the two disagree, with the line or the arithmetic.

"None found" is an acceptable and common answer. A wrong alarm costs as much as a miss.

Reply in exactly this form:

```
VERDICT: DEFECT FOUND | NONE FOUND
```

then, for each defect (at most three, most certain first):

```
CLAUSE: <the clause or arm, quoted or named>
WHAT HAPPENS: <what the text or code actually does>
WHY: <the line or the arithmetic>
CONFIDENCE: high | medium | low
```

or, if none, one sentence on what you checked.

Read only the packet. Do not open any other file and do not run anything.

---
