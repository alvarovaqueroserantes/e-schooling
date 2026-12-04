# 028 — Getting back in, and knowing what is going on

**Date:** 2026-09-10 · **Status:** accepted · **Stage:** cross-cutting

## Context

The last two in the table, and both are the same kind of problem: the product
works, and it leaves whoever is using it on their own when something goes wrong.

Since phase E, `account.py` had been saying that the product "still cannot
recover a password" and that a forgotten one locks whoever created the account
out of their own material. And a task that fails because Ollama is not running
shows this:

    Could not finish: <urlopen error [Errno 61] Connection refused>

True, and of no use at all.

## Decision

### 1. Recovering without email, because email is unnecessary here

Email is still with the lawyer, and it turns out it is not needed. **This is
self-hosted: whoever is locked out owns the machine.** Running something on your
own computer proves it is you **better** than receiving a message in an inbox
that could be open in three other places. It is not a detour around email: it is
a stronger proof of ownership.

`account.py --reset` issues a single-use link, and the password is set in the
browser, which is where a password field belongs.

The `/forgot` screen **has no form**, and that is the decision. An email field
there would look like something is going to arrive.

### 2. The link behaves like a recovery link

  * **stored as sha256 and never in plain text**, like sessions: a stolen
    database must not carry inside it the keys to get in;
  * **single-use**, and issuing a new one kills the previous ones — otherwise the
    one left in the terminal history three weeks ago would still be valid;
  * **it expires in half an hour**, and a date that cannot be understood is
    treated as expired and not as eternal;
  * a short password is rejected **without using the link up**, because punishing
    a typo with another trip to the terminal is gratuitous;
  * and changing the password **closes every session of that account**. That is
    the one that matters: a recovery that leaves whoever was already inside still
    inside has recovered nothing.

Whether the link is valid is asked **before** showing the form: someone arriving
with an expired one has to find out before thinking up a password, not after
typing it twice.

### 3. A failure is translated into something you can do

In the style of `doctor.py`: never a problem without a remedy.

And with the rule the other way around from what you would expect: **a failure
it does not recognize comes out exactly as it came in.** A friendly, wrong
message is worse than a technical, true one — the technical one, at least, can
be pasted into a search. The `SystemExit` messages this project writes pass
through whole: they are already written for a person.

### 4. It does not guess which one went down: it asks

The first version looked for the port inside the message. **The test knocked it
down with the real failure:** a urllib `URLError` carries the URL nowhere — not
in the text, not in `.url`, not in `.filename` — so all that arrives is
"connection refused", without saying to what.

So, faced with a refused connection, it knocks on the four doors of this house
and says which one does not open. It comes out better anyway: it is the truth of
that moment instead of a deduction from a string. From the bottom up, because if
the database is down, the API being down is not a second problem.

**And a refused connection is not a timeout.** Watching it fail against the real
installation earned that distinction: the probe declared down an API that was up
and **busy**, and said with complete confidence that it needed starting. Refused
means nobody is there; timed out means somebody is there and is slow, which,
with a task running behind it, is normal. When in doubt, it says the service is
up: getting it wrong in that direction accuses nobody, and getting it wrong in
the other accuses the one that did not do it.

## Consequences

- Whoever forgets the password gets back in without anyone touching the database
  by hand.
- A model failure reads as "the model is not running on this machine. open
  Ollama, or run it: ollama serve".
- `/forgot` and `/reset` join the `--check` walkthrough, and they are among the
  few screens that **no** session leads to: if they stop rendering, nobody finds
  out until the day somebody is locked out.
- **What has not been run here:** the actual password change. The link was
  issued, and it was checked that it is valid, that a made-up one is not, that a
  short password is rejected without using the link up, and that with a bad link
  the screen does not show the form. Completing it would have changed the
  family's password, which is not mine.
