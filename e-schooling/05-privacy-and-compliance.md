# 5. Privacy and compliance

**Important note**: this is a factual summary to understand the
terrain, not legal advice. Before turning this into a product that
other families use, a lawyer specializing in children's/educational
privacy is needed — above all because the figures in this document
(fines, deadlines) change and should be verified at launch time, rather
than relying on this snapshot from 2026.

## The distinction that matters most: personal use vs. a product

This is the difference that determines whether this needs worrying about
now or later:

- **Personal use** (you generating curriculum for your own children, with
  the system running on your own infrastructure): you are not a
  "commercial operator" collecting data from other people's minors — you are
  a parent using a tool on your own children's data.
  Child protection regulations (COPPA in particular) are
  designed to regulate companies that collect data from children who are not
  their own, not this scenario. The care to take here is more a matter of
  common sense (where the data is stored, which external AI providers
  see that information) than of formal legal compliance.
- **A product for other families**: the moment other families
  create accounts and their children generate data inside the system, you do
  enter regulated territory — and there the rules are strict, with real
  fines.

## If it ever becomes a product (US)

Three layers apply in parallel:

- **COPPA** (Children's Online Privacy Protection Act): applies to
  any operator that collects data from children under 13.
  The 2025 update of the rule took effect on 23 June
  2025, with full mandatory compliance from 22 April
  2026 — that is, it is already fully in force as of the date of this
  document. It requires: verifiable parental consent before
  collecting data, *separate* consent if that data is
  shared with third parties, written data retention policies
  with defined time limits, and it treats biometric identifiers
  as personal data. Fines reach around 51,000-53,000 USD
  *per violation*.
- **FERPA** (Family Educational Rights and Privacy Act): protects the
  "education records" kept by institutions that receive federal
  funding. It applies directly to schools, much less to a
  tool used privately by a family — as long as the
  product is not sold to schools or school districts, it carries
  less weight. It becomes relevant the moment a school or district
  adopts the tool.
- **State laws**: more than 100 additional state laws in the
  US restrict profiling, targeted advertising and automated
  decisions about minors — another layer to review if the
  US market is targeted seriously.

## If Spain/the EU is targeted

The applicable equivalent would be the GDPR with its specific provisions
for protecting minors (parental consent below a certain
age, which varies by country — 14 in Spain), plus the national
data protection law (LOPDGDD). The underlying principle is the
same as in COPPA: verifiable consent from the responsible adult,
data minimization, and transparency about what is collected and
why.

## Product practices recommended from now on (regardless of legal status)

These are not legal requirements for personal use, but they are good
practice from day one, precisely because moving from "just for
me" to "a product for others" should be a configuration change, not a
rebuild:

- **No generated content reaches the child directly without the
  adult's review** — we already set this out as a design principle in document 3.
- **Minimize which data about the child is sent to external AI providers**
  (name, exact age) — use internal identifiers instead of real
  personal data in the prompts whenever possible.
- **Real per-family authentication** from the moment there is more
  than one adult using the system — see document 2; Open Notebook does not
  ship it out of the box.
- **A written retention policy**, even if it is informal at
  first — decide how long conversations and generated content are kept,
  and be able to delete them.
