# 18. Models, MCP and tools

What gets connected, what for, and when a paid service is worth it. The rule
that governs the whole document:

> **Local by default, cloud optional and per service.** Each integration is
> switched on separately, saying what leaves and where it goes. The minor's
> profile never travels, and their name does not leave the machine even with the
> cloud switched on.

That is not purism. It is that "your data stays at home" is on the landing page,
in document 05 and in the value proposition of document 14. A global "use the
cloud" switch would turn a promise into fine print.

---

## Models: which task needs what

| Task | Today | Why | Cloud alternative |
|---|---|---|---|
| Guide, story, quiz, syllabus | `gemma4:26b-a4b-it-qat`, the free tier of [document 25](25-model-tiers.md), with the per-task reasoning and budgets of [document 24](24-model-bakeoff-2026-09.md) §6. Before 14 September 2026: `gpt-oss-eschooling` (gpt-oss:20b with a 32k context, set by `tools/context_window.py`: the Modelfile's `num_ctx` never gets through) | gemma4 won the blind review on this material (document 24); gpt-oss kept the structure and used the tags with judgment, where `llama3.1:8b` returned zero tags | The medium and pro tiers of document 25 |
| Chat and tools | `llama3.1:8b` | Cheap and good enough | — |
| Index embeddings | `nomic-embed-text` | It is the one Open Notebook ships with | — |
| Citation anchoring | `bge-m3` | Genuinely multilingual; the anchoring compares Spanish with English | — |
| Voice | *not configured* | — | Kokoro or Chatterbox, both local |

### The index problem, which is worth fixing

`nomic-embed-text` is weak across languages, and this product has its interface
in one language and its material in another. Measured:

| Query | First result | Similarity |
|---|---|---|
| "¿por qué las pirámides no eran tumbas?" | a video about Rome | 0.47 |
| "why the pyramids were not tombs" | *The Pyramids Were Never Tombs* | 0.76 |

Today this is worked around by translating the query before searching, which
costs one small call. **The real fix is to reindex with `bge-m3`**, which is
already used for anchoring precisely because of this. It costs re-embedding the
sources and changing the inherited configuration, but it removes a step and
improves every search.

> **Done, and with a measured nuance.** Reindexed: 1,547 chunks, the distance
> between languages drops from 0.24 to 0.05, and the question in Spanish finds
> the right video. But **it does not remove a step**: the search-terms step did
> two jobs, and only one of them was translating. The other — asking for the
> same idea phrased several ways — still finds five sources the question alone
> does not, so it stays. And the threshold had to be recalibrated, because it
> had been measured against `nomic`'s distribution. Details in
> [`decisions/021`](decisions/021-reindexing-and-the-step-that-was-not-redundant.md).

---

## MCP servers that fit

Of the lists reviewed, these are the ones that solve a real problem for this
product. Most are ruled out as beside the point.

### Ingestion (milestone 1)

| Server | What it brings |
|---|---|
| **[`lfnovo/content-core`](https://github.com/lfnovo/content-core)** | The one by Open Notebook's author, already a dependency of ours. Extracts from URLs, documents, video and audio. **Starting point.** |
| [`microsoft/markitdown`](https://github.com/microsoft/markitdown) | Office and PDF to Markdown, locally. A second opinion when Docling fails |
| [`MinerU`](https://github.com/opendatalab/MinerU-Ecosystem) | State-of-the-art PDF parsing, self-hostable |
| [`mcp-pandoc`](https://github.com/vivekVells/mcp-pandoc) | Conversion between formats, for exporting |

### Where a family's material lives

| Server | For whom |
|---|---|
| [`isaacphi/mcp-gdrive`](https://github.com/isaacphi/mcp-gdrive) | Half the homeschool community keeps its PDFs there |
| [`mcp-obsidian`](https://github.com/MarkusPfundstein/mcp-obsidian) | Whoever keeps their notes that way |
| [`kaliaboi/mcp-zotero`](https://github.com/kaliaboi/mcp-zotero) | Bibliography, for someone from the academic world |

### Voice (milestone 3)

| Server | What it brings |
|---|---|
| [`mberg/kokoro-tts-mcp`](https://github.com/mberg/kokoro-tts-mcp) | Open-weights TTS, runs on CPU |
| [`mbailey/voice-mcp`](https://github.com/mbailey/voice-mcp) | Full voice: text to speech and speech to text |

### What we do NOT take from those lists

- **The YouTube MCPs.** We already have our own, and ours keeps the timestamps.
  The ones on the list do not.
- **The education MCPs.** They are LMS connectors (Canvas, Brightspace): for a
  school, not a family.
- **The AI service aggregators.** They put a third-party dependency between us
  and the model, which is exactly what we avoid.

---

## Skills worth writing

A *skill* is a repeatable procedure written down once. The candidates come from
things that have already been done by hand more than twice in this project:

- **Auditing the quality of a syllabus** — goes through the weeks, measures
  anchored and unsupported ideas, and returns the ones that need redoing. Already
  done by hand three times.
- **Calibrating a threshold** — what `calibrate_threshold.py` does, generalized
  to any decision with a cutoff.
- **Adding a transformation** — the procedure of writing the prompt, declaring
  the model, installing it and testing it on a real source.
- **Diagnosing the stack** — what is `dev-stack.sh gpu` today, plus the checks I
  always end up repeating when something is slow.

---

## Paid services, and when they are worth it

None is needed today. Here is when that would stop being true.

| Service | What for | When it pays off | Rough cost |
|---|---|---|---|
| **Mistral OCR / Gemini** | Scanned or handwritten PDFs that Docling cannot read | When a family uploads scanned books and the local result is unreadable | per page |
| **ElevenLabs** | Studio-quality voice | If audio becomes the main surface and Chatterbox is not up to it | per character |
| **Gemini / Claude** | Higher-quality stories and guides, very long context | When the syllabus goes past 30 weeks and the local model falls short | per token |
| **Firecrawl** | Crawling websites at scale | If someone wants to load an entire site as a source | per page |
| **Polar.sh** | Recurring billing with taxes included | Only if it opens to other families. Already recommended in document 08 | ~4% + 0.40 USD |

### How they are integrated without breaking the promise

1. **Off by default.** Without a credential, the whole product works.
2. **One at a time.** Turning on cloud OCR does not turn on the cloud model.
3. **Said on screen**, at the moment it happens: "this will send this PDF to
   Mistral".
4. **Never the minor's profile**, not even anonymized. It is a line, not a
   preference.
5. **Logged**: what left, where it went and when, so that document 05 can keep
   telling the truth.

---

## What does not get connected

- **Google Classroom.** It is for schools; our audience does not have it.
- **Third-party analytics in the product.** Minors' data.
- **Paid content libraries.** The proposition is that the family brings the
  material; adding a catalog would contradict it.

---

Next: [19. Roadmap](19-product-roadmap.md).
