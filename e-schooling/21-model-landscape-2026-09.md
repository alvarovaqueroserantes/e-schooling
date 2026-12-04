# 21. The model landscape on 13 September 2026

Stage 3B of the hosting, English and models plan: which models this product
should test locally on the current laptop (free tier), and which hosted models
make sense for a medium and a pro tier. Research only: nothing was downloaded,
installed or changed.

**How to read this document**

- `[n]` points to the numbered source list in section 10. Every source was
  accessed on 13 September 2026; page dates are given where the page shows one.
- **Estimate** marks my own arithmetic or extrapolation. Anything that is not
  marked as an estimate is a cited fact or a measurement on this PC.
- **UNVERIFIED** marks a claim I could not confirm on a primary page.
- *Community* marks a measurement published by a user, not by the vendor.
- Artificial Analysis changed its Intelligence Index several times in 2026 and
  scores moved a lot between versions (Muse Glimmer went from 35 at launch to 18
  under v4.3) [53]. Every index number here is **v4.3**, published 7 September
  2026 [53]. A `*` means the index value is marked by Artificial Analysis as an
  estimate pending full evaluation.

**Context in this repository**

- The fifteen prompts: [prompts/](prompts/)
- Where the model choice lives: [ADR 031](decisions/031-model-choice-lives-outside-the-prompts.md)
- Document 12, how the material is produced: [12-how-the-material-is-produced.md](12-how-the-material-is-produced.md)
- Document 13, what it cost to learn: [13-what-it-cost-to-learn.md](13-what-it-cost-to-learn.md)
- Document 18, models and tools: [18-models-mcp-and-tools.md](18-models-mcp-and-tools.md)
- Document 20, the move to this PC and the Groq measurement: [20-moving-to-another-machine.md](20-moving-to-another-machine.md)
- ADR 023, the context window: [023-the-context-window-that-never-opened.md](decisions/023-the-context-window-that-never-opened.md)

---

## 1. Executive summary

**gpt-oss-20b is now a weak baseline for this work.** It scores 9 on the
Artificial Analysis Intelligence Index v4.3 [54]. Several open-weight models
that run on this laptop score 14–19 (one of them only with more RAM freed). They
lead it by wide margins on the signals closest to eSchooling's tasks:

- long-context reasoning: AA-LCR 64–72% against 35% [56];
- creative writing: EQ-Bench Elo 1,286–1,302 for the Gemma 4 models against
  664 [59];
- LMArena's instruction-following category: Gemma 4 26B-A4B ranks 71st,
  gpt-oss-20b 270th [57].

That is evidence, not proof: none of these benchmarks runs eSchooling's prompts,
which is what the Stage 3C bake-off is for.

### Local shortlist for the bake-off (free tier, this PC)

| # | Ollama tag | Download | One-line reason |
|---|---|---|---|
| 1 | `gpt-oss:20b` | 14 GB [26] | Baseline: the same weights as Groq's `openai/gpt-oss-20b`, so runtime effects can be separated from model effects. |
| 2 | `gemma4:26b-a4b-it-qat` | 16 GB [37] | Primary challenger: beats the baseline on every task-relevant independent signal, fits with Docker running, thinks only when asked, Apache 2.0. |
| 3 | `qwen3.6:35b` | 23 GB [32] | Strongest small MoE (index 19; AA-LCR 72%), but it needs 3–5 GB more RAM than the plan allows and its thinking must be switched off. |
| 4 | `qwen3.5:9b` | 6.6 GB [31] | Nearly all on the GPU, so the fastest option: index 14, AA-LCR 70%. Tests whether a small model is enough for Ask and short strict formats. |
| 5 (optional) | `muse-glimmer:30b` | 18 GB [39] | Quality ceiling for child-facing writing (EQ-Bench Creative Writing Elo 1790 against 664). Dense, so an estimated 2–4 tokens/s here. |

Remove `qwen3-coder:30b` (18 GB, a coding model eSchooling never calls) after
using it for one free speed check. `bge-m3` stays.

### Medium tier (hosted, cheap, open weights)

- **Recommended: GLM-5.3-Flash on Fireworks.** MIT licence, 320B total / 18B
  active, index 42 [93][94]. $0.15 / $0.50 per million input / output tokens
  [95], no prompt logging for open models by default [96]. The best quality per
  dollar found; a US provider whose serving region is not documented.
- **EU-hosted alternative: Qwen3.8-27B on IONOS**, Germany, prompts never logged
  [99]. €0.40 / €2.70 excluding VAT [98]; index 34 at maximum effort and 22\*
  without reasoning.
- **Lowest-risk step: gpt-oss-120b on Scaleway**, Paris, zero retention by
  default [100]. €0.15 / €0.60; index 12. Same family and prompt behaviour as
  today, but only a modest gain.

### Pro tier (hosted frontier)

- **Recommended default: GPT-5.6 Sol on Azure OpenAI in the EU Data Zone.** It
  is served in nine European regions [116], Open Notebook's `azure` provider
  supports it natively, and data is not used for training [117]. Index 47 [112];
  OpenAI list price $4 (promotional) / $20 [113].
- **Quality alternative: Claude Opus 5.** Index 51 [111], $5 / $25 [106], native
  `anthropic` provider. The first-party API offers no EU residency [107]; the EU
  routes (Bedrock, Google Cloud) cost 10% more [106] and are not wired into Open
  Notebook.
- **Cost option: GPT-5.6 Terra** ($2 / $12, also in the EU Data Zone) or
  **Claude Sonnet 5** ($2 / $10) [106][113].
- **Excluded: the Gemini API**, whose terms forbid services "likely to be accessed
  by individuals under the age of 18" [118].

### Embeddings, speech and cost

- **Embeddings:** keep `bge-m3`. A/B-test `qwen3-embedding:0.6b` (639 MB; MMTEB
  retrieval 64.6 against 54.6) [62][63] before any re-index. A reranker needs a
  llama.cpp sidecar, because Ollama has no rerank endpoint [73].
- **Transcription:** keep faster-whisper `large-v3-turbo`. A/B-test
  `parakeet-tdt-0.6b-v2` on the CPU: better short-form English WER (4.70 against
  6.36) but no long-form gain (11.18 against 11.01) [75].
- **Read-aloud:** keep Kokoro-82M. Chunk the text better and decide on its GPL
  espeak-ng fallback [83][84].
- **Cost (estimate):** a family with two children generates about 0.28M input and
  0.04–0.25M output tokens a month. At the assumed reasoning level that costs
  about $0.06 on today's Groq baseline, 0.05–0.42 (dollars or euros) on the
  medium options and $1.9–5.5 on the pro options; three times more reasoning
  roughly doubles the hosted figures (section 8).

### Decisions this needs from the owner

1. **Approve the downloads** listed in section 4.
2. **Lower the WSL2 memory cap temporarily** to test `qwen3.6:35b`, or drop it
   from the list.
3. **Restate the child-profile rule for hosted tiers.** Documents 17 and 18 say
   the child's profile never leaves the machine. `profile_block()` sends age,
   language, description and interests (never the name), and the P3
   configuration already generates on Groq.

---

## 2. Constraints and how they were applied

### 2.1 This PC, measured on 13 September 2026

| Component | Value | How it was read |
|---|---|---|
| GPU | NVIDIA GeForce RTX 5070 Laptop, 8,151 MiB; 575 MiB already in use at idle; driver 592.19 | `nvidia-smi` |
| CPU | AMD Ryzen AI 9 365, 10 cores / 20 threads | `Win32_Processor` |
| RAM | 2 × 16 GB Samsung DDR5-5600 SO-DIMM, dual channel, 5,600 MT/s configured | `Win32_PhysicalMemory` |
| Memory bandwidth | ≈89.6 GB/s theoretical (2 channels × 5,600 MT/s × 8 bytes) | Estimate |
| Ollama | 0.32.15; the latest release is 0.34.0 of 5 September 2026 [1] | `ollama --version` |
| Installed models | `bge-m3` 1.2 GB, `qwen3-coder:30b` 18 GB | `ollama list` |

### 2.2 Memory budget

- **VRAM for a model:** 8,151 MiB, minus the 575 MiB in use, minus llama-server's
  default 1,024 MiB fitting margin [4], leaves ≈6.5 GiB for weights, KV cache
  and compute buffers (estimate). Ollama adds the vision projector's size to that
  margin for multimodal tags [3]. Most 2026 tags accept images, so the usable
  VRAM is smaller still; one 8 GB laptop log shows a 1,364 MiB margin [14].
- **RAM for offload:** 12–14 GB while Docker Desktop's WSL2 VM holds up to
  ~15.5 GB (owner's planning figure).
- **Together:** about 18–20 GB for weights plus KV cache (estimate). In practice:
  - downloads up to ~17 GB fit comfortably;
  - 18–20 GB is borderline;
  - 23 GB and more needs RAM freed or a 3-bit build.
- **`bge-m3` (1.2 GB) shares the same pool** every time Ask runs, because Ask
  embeds and generates in one request (document 13).
- **When the pool runs short, speed collapses.** A llama.cpp report shows decode
  falling from 25–27 to 7.55 tokens/s once the operating system paged out expert
  weights held in RAM [19].

**KV cache at 32k.** Bytes = 32,768 × Σ over layers that keep a full cache of
(2 × KV heads × head dimension) × bytes per element. Use 2 bytes for f16 and
1.0625 for q8_0. Sliding-window layers only keep their window. q8_0 needs flash
attention to be on [6]. The per-model figures below are derived from each
model's `config.json` [25][28][29][30][36][38]; they are estimates.

| Model (tag) | Download | KV at 32k, q8_0 (estimate) | Weights + KV (estimate) | Placement on this PC (estimate) |
|---|---|---|---|---|
| `gpt-oss:20b` | 14 GB | ~0.4 GiB: 12 of 24 layers are full attention, 8 KV heads × 64 | ~15 GB; llama.cpp's own guide totals 15.5 GB at 32k [8] | ~6.5 GB GPU, ~9 GB RAM |
| `gemma4:26b-a4b-it-qat` | 16 GB | ~0.5–0.8 GiB: 5–6 global layers plus 1,024-token windows | ~17 GB | ~6.5 GB GPU, ~10.5 GB RAM |
| `qwen3.6:35b` | 23 GB | ~0.4 GiB: 10 of 40 layers attend, 2 KV heads × 256, plus DeltaNet state | ~23.5 GB | Needs ~17 GB RAM, more than planned |
| `qwen3.5:9b` | 6.6 GB | ~0.6 GiB: 8 of 32 layers attend, 4 × 256 | ~7.2 GB | Mostly GPU; the projector and a few layers spill |
| `muse-glimmer:30b` | 18 GB | ~0.3 GiB: 13 global layers, 2 × 128, plus 2,048-token windows | ~18.3 GB | Borderline; dense, so slow |
| `qwen3.8:27b` | 18 GB | ~1.2 GiB: 16 of 64 layers attend, 4 × 256 | ~19 GB | Borderline; dense, so slow |
| `gemma4:12b` | 7.6 GB | ~0.5 GiB | ~8 GB | ~1.5–2.5 GB spills; dense |
| `nemotron-3.5-lightning:30b` | 25 GB [41] | ~0.1 GiB: 6 attention layers | ~25 GB | Does not fit |
| `glm-4.7-flash` | 19 GB [43] | ~0.9 GiB: compressed MLA latent | ~20 GB | Borderline |
| `ministral-3:14b` | 9.1 GB | ~2.7 GiB: 40 layers × 8 × 128 | ~12 GB | Half in RAM; dense, so slow |

### 2.3 How Ollama places a model that does not fit

- **The engine changed in 0.30.** Since 0.30.0 (13 May 2026), Ollama runs
  llama.cpp's `llama-server` on NVIDIA [1][2].
- **Placement is automatic.** With the default `num_gpu`, Ollama passes no
  `-ngl` [3] and leaves placement to llama-server's `--fit`. Fitting is on by
  default [4]: dense tensors stay on the GPU, MoE expert tensors overflow to
  system RAM, and a context size the user set is never reduced [5].
- **In practice this is expert-level offload with no flags.** On an RTX 5070 Ti
  Laptop (12 GB), `qwen3-coder:30b` at 32k ran at 42.8 tokens/s with about 11 GB
  of its weights in RAM (*community*, 6 September 2026) [7].
- **Placement is worth a factor of five.** On one RTX 5070 12 GB desktop, a
  30B-A3B model ran at 11.1 tokens/s with naive placement and 54.0 with the
  experts of 12 layers moved to the CPU (*community*) [9].
- **Setting `num_gpu` probably switches this off**, because it passes `-ngl` and
  fitting then leaves user-set allocations alone [3][5]. That comes from reading
  the source; in practice it is UNVERIFIED.
- **Known risks on this hardware:**
  - With flash attention on, Ollama 0.33.3 crashed at warm-up on an RTX 5070 Ti
    Laptop running a partly offloaded MoE. Turning flash attention off avoids
    it [7], but also turns off the q8_0 KV cache. Whether 0.32.15 is affected is
    UNVERIFIED.
  - Model loads have read at ~600 MB/s since 0.30 [18]. At that rate a 16–23 GB
    model takes about 30–40 s to swap in (estimate).

### 2.4 Expected speed with partial offload

No published measurement exists for any candidate on an RTX 5070 Laptop 8 GB.
The table gives the nearest *community* measurements, then my estimate for this
PC. Decode speed is limited by how many bytes are read from RAM for each token.
The bandwidth ceiling works out at ~70–150 tokens/s for these MoE models (the
more experts active per token, the lower the ceiling; estimate), and real runs
reach 30–50% of it.

| Model | Nearest measurement (*community*) | Estimate for this PC: decode tokens/s |
|---|---|---|
| gpt-oss-20b | 56 tokens/s at 32k with 3 expert layers in RAM, RTX 3060 12 GB [8] | 20–35 |
| Qwen3.6-35B-A3B | 27 (15.6 in real use) on RTX 3070 8 GB [12]; 32.4 for a 3-bit fine-tune of the same architecture on RTX 4060 Laptop 8 GB [10]; 15–26 at 32k and 2-bit on an 8 GB AMD card, varying by build [11] | 20–30, if memory allows |
| Gemma 4 26B-A4B | 30.1 decode and 577 prefill with every expert on a 16-core laptop CPU (RTX 5070 Ti 16 GB) [13] | 18–28 |
| Qwen3.5-9B | ~35–40 on RTX 3060 8 GB (secondary guide) [17] | 30–40 |
| Gemma 4 12B | 13.0 decode and 217 prefill on RTX 4060 Laptop 8 GB with Ollama 0.30.6, 38 of 49 layers on the GPU [14] | 12–16 |
| Dense 27–31B (Qwen3.8-27B, Muse Glimmer, Gemma 4 31B) | 6.4–7.7 for Qwen3.8-27B on a 16 GB card at 3-bit [15]; 3.8–5.6 for 14B models spilling out of 8 GB [16] | 2–4 |

**Prefill.** For large batches, llama.cpp copies CPU-held weights to the GPU, so
prompt processing stays in the hundreds of tokens/s even with experts in RAM
(577 tokens/s measured with every expert in RAM [13]).

**What that means per document (estimates):**

| Model | Teaching guide (6.4k tokens in, ~1.3k visible out) | Family lesson (~22k tokens in) |
|---|---|---|
| Gemma 4 26B-A4B, thinking off | ~1–1.5 min | ~0.5–1.5 min of prefill before the first word |
| gpt-oss-20b, which always reasons (~2k extra tokens assumed) | ~2–3 min | – |
| Muse Glimmer, low reasoning | ~8–15 min | – |

For comparison, document 20's two-week guide test took 91 s on Groq, against
14 min and two failures with local gpt-oss on the previous Mac.

**An alternative runtime, not validated here.** FastFlowLM, now published under
AMD's ROCm organisation, runs models on the XDNA2 NPU that this CPU family
includes [23]:
- On a Ryzen AI 7 350 it measured gpt-oss-20b at 16.3 tokens/s decode and
  477 tokens/s prefill at 8k context [21], and Qwen3.6-35B-A3B at
  15.6 / 246 on a 96 GB machine [22].
- Its OpenAI-compatible server covers chat, Whisper and EmbeddingGemma [23].
- The weights sit in system RAM, which competes with Docker, but the GPU stays
  free.
- Worth a later look; it is not part of this shortlist.

### 2.5 Context length and output budget

- **The pipeline sends a 32,768-token window** (ADR 023).
- **Every transformation has a hard-coded `max_tokens=8192`**
  (`open_notebook/graphs/transformation.py`), shared by hidden reasoning and
  visible output.
- **The longest inputs** are the teaching guide excerpt (20,000 characters,
  ≈5,000 tokens at the corpus's measured 3.98 characters per token, noted in
  `context_window.py`) and the family lesson transcript (up to ~22k tokens).
- **Verbosity decides whether a model fits the budget.** Artificial Analysis
  reports output tokens per task on its own, harder, evaluations (source: [54],
  and the model pages listed under [56]):

| Model | Output tokens per task |
|---|---|
| Gemma 4 31B | 13k |
| Muse Glimmer (high) | 14k |
| gpt-oss-20b (high) | 18k |
| Qwen3.6-35B-A3B | 35k |
| Nemotron 3.5 Lightning | 37k |
| Qwen3.8-27B (low) | 45k |
| Qwen3.8-27B (xhigh) | 67k |

**So the verbose models run with thinking off** until the plan opens reasoning
controls, and are compared on their non-reasoning scores.

### 2.6 Licences for a commercial product

| Licence | Models | Note |
|---|---|---|
| Apache 2.0 | gpt-oss (plus its usage policy) [25], Qwen3.5/3.6/3.8 up to 35B [28][29][30], Gemma 4 [35], Muse Glimmer [38], Granite 4.2 [44], Ministral 3 [45] | Permissive |
| MIT | GLM-4.7-Flash [42], GLM-5.3-Flash [94] | Permissive |
| OpenMDW-1.1 | Nemotron 3.5 Lightning [40][48] | Permissive; keep the notices |
| LFM Open License v1.0 | LFM2 / LFM2.5 [47] | Companies with US$10M or more in annual revenue are not licensed for commercial use |
| minimax-community | MiniMax-M3 [104] | Terms not reviewed |

---

## 3. Local LLM candidates

### 3.1 Identity and fit

All sizes come from the Ollama tag pages. "Fits" applies the budget in section
2.2.

| Model | Released | Params (total / active), architecture | Ollama tag · download | Fits this PC? | Decode tokens/s (estimate) | Native context | Licence |
|---|---|---|---|---|---|---|---|
| gpt-oss-20b (baseline) | 5 Aug 2025 [54] | 20.9B / 3.6B MoE; half the layers use sliding windows [24] | `gpt-oss:20b` · 14 GB [26] | Yes, offload | 20–35 | 131k | Apache 2.0 |
| Qwen3.5-9B | 2 Mar 2026 [27] | 9B dense, hybrid Gated DeltaNet (1 attention layer in 4) [28] | `qwen3.5:9b` · 6.6 GB [31] | Yes, mostly GPU | 30–40 | 262k | Apache 2.0 |
| Qwen3.6-35B-A3B | 16 Apr 2026 [27] | 35B / 3B MoE, hybrid [29] | `qwen3.6:35b` · 23 GB [32] | Only with 3–5 GB more RAM | 20–30 | 262k | Apache 2.0 |
| Qwen3.8-27B | 14 Aug 2026 [27] | 27B dense, hybrid [30] | `qwen3.8:27b` · 18 GB [33] | Borderline, slow | 2–4 | 262k | Apache 2.0 |
| Gemma 4 12B | 3 Jun 2026 [34] | 12B dense, 1 global layer in 6 | `gemma4:12b` · 7.6 GB; `12b-it-qat` 7.2 GB [37] | Yes, partial offload | 12–16 | 256k | Apache 2.0 |
| Gemma 4 26B-A4B | 31 Mar 2026 [34] | 25.2B / 3.8B MoE [36] | `gemma4:26b-a4b-it-qat` · 16 GB; `-q4_K_M` 18 GB [37] | Yes, offload | 18–28 | 256k | Apache 2.0 |
| Gemma 4 31B | 31 Mar 2026 [34] | 30.7B dense | `gemma4:31b` · 20 GB [37] | No: ~22 GB with KV | 2–4 | 256k | Apache 2.0 |
| Muse Glimmer 30B (Meta) | Aug 2026 [38] | ~29.6B dense plus ~1.8B vision encoder [38] | `muse-glimmer:30b` · 18 GB [39] | Borderline, slow | 2–4 | 131k | Apache 2.0 |
| Nemotron 3.5 Lightning | 11 Aug 2026 [40] | 30B / 3B hybrid Mamba-2 MoE | `nemotron-3.5-lightning:30b` · 25 GB [41] | No | – | up to 1M | OpenMDW-1.1 |
| GLM-4.7-Flash | Jan 2026 [42] | 30B / 3B MoE with MLA attention | `glm-4.7-flash` · 19 GB [43] | Borderline | 15–25 | 200k | MIT |
| Granite 4.2 8B | 25 Aug 2026 [44] | 8B dense | `granite4.2:8b` · 5.3 GB | Partial offload (2.7 GB KV cache at 32k) | 20–35 | 131k | Apache 2.0 |
| Ministral 3 14B | Dec 2025 [45] | 13.5B dense | `ministral-3:14b` · 9.1 GB | Half in RAM | 4–8 | 256k | Apache 2.0 |
| LFM2.5-8B-A1B | May 2026 [46] | 8.3B / 1.5B hybrid | `lfm2.5:8b` · 5.2 GB | Yes, GPU | 40+ | 128k | LFM Open License (revenue cap) |

Also checked and dropped, all at index 5–10 or no better than the baseline [56]:
- Qwen3-30B-A3B-2507 (index 10);
- Nemotron 3 Nano 30B-A3B (9);
- Magistral Small 1.2 (9\*);
- Mistral Small 3.2 (7);
- Olmo 3.1 32B Think (7\*);
- Phi-4 (6\*);
- LFM2-24B-A2B (6\*).

These are coding-only: Laguna XS 2.1, Ornith, North Mini Code. SmolLM3 has no
Ollama page. OpenAI has released no general-purpose successor to gpt-oss (its
Hugging Face organisation, checked on 13 September 2026); the 2025
`gpt-oss-safeguard` models are safety classifiers.

### 3.2 Evidence against gpt-oss-20b

**Independent sources:**
- **Index, AA-LCR and hallucination rate:** Artificial Analysis v4.3
  [54][55][56].
- **Arena:** LMArena text leaderboard of 11 September 2026, score and (#rank)
  for overall, creative writing and instruction following [57].
- **EQ-Bench:** Creative Writing v3 Elo, and the Longform score out of 100 [59].
- **Vectara:** HHEM-2.3 hallucination rate on summaries, 11 May 2026 [58].

**Vendor-run:** IFBench, taken from a model card that also measured gpt-oss-20b
in the same table.

**Symbols:** `*` is an Artificial Analysis estimate; `†` is a leaderboard value
I read only once (lower confidence); "n/l" means not listed. The hallucination
rates marked (S) come from an Artificial Analysis-derived secondary page [60].

| Model | Index: reasoning / no reasoning | AA-LCR | Hallucination rate | LMArena: overall / creative / instruction following | EQ-Bench: Elo / longform | Vectara | IFBench (gpt-oss-20b, same table) |
|---|---|---|---|---|---|---|---|
| **gpt-oss-20b** | **9** / 10\* (low effort) | **35%** | 94.1% (S) | 1317 (#251) / 1240 (#289) / 1281 (#270) | **664** / 21.2 | n/l | 65.1 in Qwen's table [28]; 68.5 in NVIDIA's [40] |
| Qwen3.5-9B | 14\* / 13† | 70% | – | n/l | n/l | n/l | 64.5 (65.1) [28] |
| Qwen3.6-35B-A3B | 19 / 15\* | 72% | 50.5% (S) | n/l; Qwen3.5-35B: 1395 (#155) / 1344 (#173) / 1388 (#148) | Qwen3.5-35B longform: 44.5 | Qwen3.5-35B: 10.5% | 63.7 (68.5) [40] |
| Qwen3.8-27B | 34 xhigh; 26 low / 22\* | 82% (69% without reasoning) | 30.3% (S) | 1438 (#88) / 1363 (#150) / 1424 (#93) | 1668 / 53.3 | n/l | 79.5, no gpt-oss column [30] |
| Gemma 4 12B | 14\* / 9† | 64% | 81.0% (S) | n/l | 1286 / 48.7 | n/l | – |
| **Gemma 4 26B-A4B** | **17\*** / 13† | **66%** | 86.4% (S) | **1438 (#87) / 1404 (#93) / 1438 (#71)** | **1302** / 50.7 | **5.2%** | **77.3 (68.5)** [40] |
| Gemma 4 31B | 15 / 14\* | 70% | 85.0% (S) | 1451 (#67) / 1420 (#75) / 1452 (#54) | 1366 / 56.5 | 7.4% | – |
| Muse Glimmer 30B | 18 (high) | 83% | 82% | 1427 (#103) / 1374 (#137) / 1416 (#107) | **1790** / n/l | n/l | 77.0, no gpt-oss column [38] |
| Nemotron 3.5 Lightning | 14 | 60% | 37.6% (S) | 1353 (#200) / 1271 (#260) / 1344 (#197) | 1277 / n/l | n/l | 71.9 (68.5) [40] |
| GLM-4.7-Flash | 15\* | 42% | – | 1366 (#185) / 1306 (#213) / 1349 (#191) | 1123 / n/l | 9.3% | – |
| Granite 4.2 8B | 12† | – | – | n/l (Granite 4.2 30B: 1342 (#219)) | n/l | n/l | 79.3, no gpt-oss column [44] |
| Ministral 3 14B | 6 | 26% | – | n/l | n/l / 31.9 | 19.4% | – |

**How to read it:**

- **Index v4.3 is weighted to agents and coding** (50% of the score) [53], which
  is not this product's work. The more relevant columns are AA-LCR, the
  hallucination figures, the creative-writing and instruction-following
  categories, and Vectara's summarisation test.
- **The same model scores differently in different vendors' tables.** gpt-oss-20b
  gets 58.7 on IFBench in Liquid's card [46] and 68.5 in NVIDIA's [40], so only
  compare numbers inside one table.
- **Gemma 4 26B-A4B is the one model that fits comfortably, runs at a usable
  speed and leads gpt-oss-20b on every column where both have data.** The dense
  Qwen3.8-27B and Muse Glimmer lead too, but at an estimated 2–4 tokens/s.
  gpt-oss-20b is not on Vectara's leaderboard; Gemma 4 26B-A4B's 5.2% there
  compares with 14.2% for the larger gpt-oss-120b [58].
- **gpt-oss-20b's AA-LCR of 35% matches this product's own experience.** Longer
  inputs thinned out the reliability tags (document 12), even after the
  truncation bug was fixed (ADR 023).

### 3.3 Fit per task

| Task group (prompts) | What the prompts demand | Best-supported candidate | Thinking to test |
|---|---|---|---|
| **Long grounded documents**: teaching guide, family lesson, debate | A reliability tag on every idea; up to 20,000 characters (guide) or ~22k tokens (family lesson); 800–1,700 visible tokens; no invented disputes; timestamps come from anchoring, not the model | Gemma 4 26B-A4B: AA-LCR 66%, Vectara 5.2%, IFBench 77.3 against 68.5. Qwen3.6-35B-A3B as the long-context specialist (AA-LCR 72%), if RAM allows | Off, then low |
| **Strict line formats**: curriculum sequencer (`BLOCK`/`WEEK` regex), timeline (`<date> \| <event>`, literal dates), subject namer, search terms | Exact line shapes, nothing before or after, only catalogue numbers that exist | Qwen3.5-9B for speed; Gemma 4 26B-A4B where the sequencer has to match objectives to sources | Off |
| **Grounded answer (Ask)** | Numbered citations only from the 12 given passages (up to 900 characters each); the refusal sentence word for word; interactive latency | Qwen3.5-9B if its quality holds; otherwise the long-document model | Off |
| **Child-facing writing**: story, narration, levelled quiz, hands-on activity | Age-appropriate prose; no answer key leaking into the child's part; materials only from the allowed list; facts only from the source | Gemma 4 26B-A4B: EQ-Bench 1302 against 664, LMArena creative 1404 against 1240. Muse Glimmer as the quality ceiling (1790) | Off or low |

**Writing benchmarks use adult prompts.** They are judged by crowds or by an LLM
(Claude Sonnet 4.6 for EQ-Bench [59]); none measures age-appropriateness, so
the bake-off needs a human read.

**Reasoning controls and structured output:**

- **Ollama's `think`** accepts true/false or "low"/"medium"/"high"/"max"; the
  thinking text comes back separately from the content [49].
  - gpt-oss ignores true/false and **cannot switch thinking off**; it only takes
    a level [49].
  - Qwen3.5/3.6 think by default; `enable_thinking` turns it off [28][29].
  - Qwen3.8-27B adds reasoning effort (xhigh by default, medium or low) [30].
  - Gemma 4 thinks only when the system prompt starts with its think token [36].
  - Muse Glimmer takes low/medium/high/xhigh in the system prompt [38].
  - Nemotron 3.5 Lightning has `enable_thinking` [40].
- **Hosted-style `reasoning_effort`:** Ollama's OpenAI-compatible endpoint
  accepts high, medium, low, max or none [49].
- **Structured output:** Ollama's `format` takes a JSON schema and constrains
  sampling with a grammar [50]. It could make the sequencer, timeline and subject
  namer formats deterministic. Two caveats:
  - An open issue reports `qwen3.6:35b` crashing (CUDA illegal memory access)
    with a schema and thinking off [51].
  - Whether the grammar is enforced while a model is thinking is UNVERIFIED.
- **The eSchooling transformation path passes none of these controls today.**
  Until it does, only models whose default is non-thinking (Gemma 4) are safe to
  drop in. Qwen models need a template or Modelfile default, and whether that
  works under the llama.cpp engine is UNVERIFIED.

---

## 4. Local shortlist for the bake-off

| # | Role | Tag (exact) | Download | Why | Watch for |
|---|---|---|---|---|---|
| 1 | Baseline | `gpt-oss:20b` | 14 GB | Same weights as Groq; it was not installed on this PC (`ollama list`). Also the base of the committed `gpt-oss-eschooling` default | Reasoning cannot be switched off: set the level explicitly and record it |
| 2 | Primary challenger | `gemma4:26b-a4b-it-qat` | 16 GB | Best evidence across all task groups; fits with Docker running; Apache 2.0 | QAT against `26b-a4b-it-q4_K_M` (18 GB) is a quantisation question worth one side test; the vision projector costs VRAM |
| 3 | Long-context challenger | `qwen3.6:35b` | 23 GB | Highest small-MoE index and AA-LCR; hallucination rate 50.5% against 86.4% for Gemma 4 26B-A4B and 94.1% for gpt-oss-20b (secondary figures) [60] | Needs RAM freed; thinking on by default; open crash with JSON schema [51] |
| 4 | Fast small model | `qwen3.5:9b` | 6.6 GB | Near-full GPU; AA-LCR 70%; decides whether Ask and the short formats can move to a small model | Thinking on by default; no independent writing data |
| 5 | Optional quality ceiling | `muse-glimmer:30b` | 18 GB | Best writing evidence (EQ-Bench 1790, AA-LCR 83%), Apache 2.0 | Dense: an estimated 8–15 min per guide. Run it on a subset only |

**Disk and memory management.**
- **Disk:** the five downloads add up to ~78 GB against 585 GB free, so disk is
  not the constraint.
- **Removal:** `qwen3-coder:30b` (18 GB) is not used by eSchooling. Before
  removing it, use it once for a no-download measurement of 30B-A3B offload
  speed on this PC. `bge-m3` stays until an embedding swap and re-index are
  done (section 5).
- **During the tests:**
  - load one generation model at a time (`OLLAMA_MAX_LOADED_MODELS=1`,
    `ollama stop` between runs);
  - leave `num_gpu` unset so expert offload stays automatic (section 2.3);
  - record the split from `ollama ps` and the tag digest, because Ollama updates
    tags in place (several of these were "updated 2 weeks ago" [32][37]).
- **For `qwen3.6:35b`:** Docker's WSL2 VM needs to be capped at about 8 GB
  during that run (a `.wslconfig` change, so it is the owner's call). The
  alternative is an Unsloth 3-bit build (16.6 GB, community quantisation,
  quality loss unmeasured).

### Downloads proposed for approval

Nothing below has been downloaded.

| When | What | Source | Size | Purpose |
|---|---|---|---|---|
| Stage 3C | `gpt-oss:20b` | Ollama library [26] | 14 GB | Local baseline |
| Stage 3C | `gemma4:26b-a4b-it-qat` | Ollama library [37] | 16 GB | Primary challenger |
| Stage 3C | `qwen3.5:9b` | Ollama library [31] | 6.6 GB | Fast small model |
| Stage 3C, if RAM is freed | `qwen3.6:35b` | Ollama library [32] | 23 GB | Long-context challenger |
| Stage 3C, optional | `muse-glimmer:30b` | Ollama library [39] | 18 GB | Quality ceiling on a subset |
| After the LLM bake-off | `qwen3-embedding:0.6b` | Ollama library [63] | 639 MB | Embedding A/B (section 5) |
| After the LLM bake-off | `istupakov/parakeet-tdt-0.6b-v2-onnx`, int8 files, plus the `onnx-asr` package | Hugging Face [123]; package documented at [78] | ~0.66 GB (3.2 GB for the whole repo) | Transcription A/B (section 6) |
| After the LLM bake-off | `vectara/hallucination_evaluation_model` (HHEM-2.1-Open), plus the `google/flan-t5-base` tokenizer | Hugging Face [121] | 439 MB of weights | Automatic faithfulness pre-screen (section 9). Needs `trust_remote_code`: review its two Python files first |

---

## 5. Embeddings and reranking

**Today:** `bge-m3` (568M parameters, 1,024 dimensions, 8,192 tokens, MIT) [61]
serves both retrieval over 1,547 chunks and citation anchoring, with a 0.50
floor in Ask. Document 12 records that no threshold separates hits (0.61–0.78)
from misses (0.57–0.72) cleanly, which is why the similarity score informs the
adult rather than deciding.

The MTEB leaderboard itself did not render, so every score below comes from a
model card or paper. MTEB English v2 and multilingual MMTEB are not comparable
with the older v1 numbers.

| Model | Released | Dimensions · max tokens | Licence | Ollama | MTEB English v2 retrieval | MMTEB retrieval |
|---|---|---|---|---|---|---|
| **bge-m3** (current) | Jan 2024 | 1,024 · 8,192 | MIT | `bge-m3:567m` · 1.2 GB | UNVERIFIED | 54.60 [62] |
| **Qwen3-Embedding-0.6B** | 5 Jun 2025 | 1,024 (32–1,024 with MRL) · 32k | Apache 2.0 | `qwen3-embedding:0.6b` · 639 MB [63] | 61.83 [62] | 64.64 [62] |
| Qwen3-Embedding-4B | 5 Jun 2025 | 2,560 · 32k | Apache 2.0 | `qwen3-embedding:4b` · 2.5 GB [63] | 68.46 [62] | 69.60 [62] |
| EmbeddingGemma-300m | Sep 2025 | 768 · 2,048 | Gemma terms | `embeddinggemma:300m` · 622 MB [65] | UNVERIFIED (English v2 mean 69.67 [64]) | 62.49 [64] |
| harrier-oss-v1-0.6b (Microsoft) | Apr 2026 | 1,024 · 32k | MIT | Not in the library (community GGUF) | UNVERIFIED | MMTEB mean 69.0 [66] |
| granite-embedding-311m-multilingual-r2 | 29 Apr 2026 | 768 · 32k | Apache 2.0 | Not supported (ModernBERT) [67] | 52.6 [67] | 65.2 [67] |
| Nemotron-3-Embed-1B | 16 Jul 2026 | 2,048 · 32k | OpenMDW-1.1 | No GGUF listed | – | 71.04 [68] |
| jina-embeddings-v5-text-small | 18 Feb 2026 | 1,024 · 32k | **CC BY-NC 4.0**, excluded | – | 60.07 [69] | 64.88 [69] |

**Is a swap worth a re-index? Not yet: an A/B test first.**

- **The re-index itself is cheap.** 1,547 chunks is about 0.6M tokens, minutes on
  the GPU with the LLM unloaded (estimate). The work lies elsewhere:
  - The 0.50 floor and any anchoring cut-off must be re-derived, because absolute
    cosine values depend on the model.
  - Qwen3 embeddings expect an instruction prefix on queries.
- **A fair test** runs `qwen3-embedding:0.6b` against `bge-m3` on two sets:
  - ~50 real Ask questions with judged relevance (recall at 12 passages);
  - the 39 hand-labelled idea-to-block pairs behind `calibrate_threshold.py`.
- **Swap only if** recall improves and hits separate better from misses. The
  corpus is now mostly English, so bge-m3's cross-lingual strength matters less
  than when the choice was made.
- **Check every vector's norm during a bulk re-index.** An open Ollama issue
  reports all-zero vectors returned with HTTP 200 under sustained load [74].

**Reranking.**
- **Ollama cannot serve a reranker.** The official library has no reranker
  models and there is no rerank endpoint; the feature request is still open
  [73].
- **The practical route** is a llama.cpp `llama-server --embedding --pooling
  rank` sidecar exposing `/v1/rerank` [4], running Qwen3-Reranker-0.6B (Apache
  2.0) [70] or bge-reranker-v2-m3 (Apache 2.0) [71].
- **Gains vary by study:**
  - Qwen reports +4.0 on MTEB English v2 retrieval over Qwen3-Embedding-0.6B's
    top 100 [70].
  - An independent evaluation across six first-stage embedders found +14 points
    for Qwen3-Reranker-4B and +6 for bge-reranker-v2-m3 [72].
  - Vendors disagree on the ranking.
- **Where to try it:** Ask's 12-passage retrieval first. Reranker scores could
  also give anchoring a better-calibrated score than raw cosine.

---

## 6. Speech

### 6.1 Transcription

Current setup: faster-whisper `large-v3-turbo`, int8 on the CPU and float16 on
the GPU, using segment timestamps for the `[mm:ss]` marks.

The WER columns are the Hugging Face Open ASR Leaderboard averages [75]. The
English short-form CSV was last updated about 11 September 2026; the long-form
track, about July 2026.

| Model | Params | Licence | Short-form WER | Long-form WER | Timestamps | Runs on this PC |
|---|---|---|---|---|---|---|
| **whisper-large-v3-turbo** (current) | 809M | MIT | 6.36 | 11.01 | Segment and word | Yes: CTranslate2 on CPU or GPU. On Blackwell, CTranslate2 4.6.3 disabled INT8, so keep float16 on the GPU [79] |
| **parakeet-tdt-0.6b-v2** (English) | 600M | CC-BY-4.0 (attribution) | **4.70** | 11.18 | Word and segment, with punctuation; up to 24 min in one pass [76] | CPU through ONNX: onnx-asr (maintainer measured 36× real time on a desktop Ryzen) [78] or sherpa-onnx |
| parakeet-tdt-0.6b-v3 (25 languages) | 600M | CC-BY-4.0 | 4.86 | **10.72** | Word and segment [77] | Same routes |
| Qwen3-ASR-1.7B | 2.0B | Apache 2.0 | **4.31** | – | Needs a second model (ForcedAligner) in windows of 5 min or less [80] | GPU-oriented |
| cohere-transcribe-03-2026 | 2B | Apache 2.0 | 4.67 | **9.73** | **None** [81], so it cannot make `[mm:ss]` marks | GPU-oriented |
| granite-speech-4.1-2b-plus | 2B | Apache 2.0 | – | – | Inline word timestamps, up to 3.5 min [82] | GPU-oriented |

**Recommendation:**
- **Keep faster-whisper turbo as the default.**
- **A/B-test Parakeet TDT 0.6B v2 on the CPU** on this project's own lesson and
  audiobook recordings. It wins clearly on short-form English but not on
  long-form, which is what families upload. Its CPU speed would keep
  transcription off the GPU while an LLM is loaded.
- **Child speech is untested:** none of the leaderboard's test sets contains
  children's speech.

### 6.2 Read-aloud

Current setup: Kokoro-82M, Apache 2.0, voice `af_heart`. `read_aloud.py` records
1.2 s of compute for 8.7 s of speech on the CPU.

| Model | Params | Licence | Quality evidence | Fit for children's stories |
|---|---|---|---|---|
| **Kokoro-82M** (current) | 82M | Apache 2.0; its phonemiser falls back to GPL-3.0 espeak-ng for unknown words, which can be turned off [84] | Artificial Analysis speech arena Elo 1061, 5th of 16 open-weight models [85]; TTS Arena V2 #30 [86] | Good. It has no voice cloning (low misuse risk), and `af_heart` is its only grade-A voice. It rushes above ~400 tokens and is best at 100–200 tokens per chunk [83] |
| Pocket TTS (Kyutai) | 100M | CC-BY-4.0; gated download | Not in either arena | ~6× real time on 2 CPU cores of an M4 Air; streams long text [87]. Cloning is built in, so ship preset voices only |
| Chatterbox (Resemble AI) | 350–500M | MIT | Elo 1019 [85] | Expressive, but cloning is its core feature and long-text instability is reported [88] |
| Step-Audio-EditX | 3B | Apache 2.0 | Elo 1099, the best permissive open model [85] | Needs a 12 GB GPU and is limited to under 30 s per inference [90] |
| VibeVoice (Microsoft) | 0.5–1.5B | MIT, but "research and development purposes only" | – | Excluded: every file carries an audible AI disclaimer [89] |

Excluded for non-commercial or research licences: F5-TTS, OpenAudio and Fish,
Voxtral TTS, Breeze TTS 2 and Higgs TTS 3.

**Recommendation:**
- **Keep Kokoro.**
- **Split stories into chunks of 100–200 tokens.**
- **Decide on the espeak-ng fallback** with legal advice, or disable it.
- **Blind-test Pocket TTS** against it on two stories.
- **Add a round-trip check** (the TTS audio transcribed back and compared with the
  text) to catch skipped words; neither arena tests long-text stability.

---

## 7. Hosted tiers

### 7.0 A policy point before any tier

Documents 17 and 18 state that the child's profile never leaves the machine. The
generation prompts start with a STUDENT PROFILE block, and `SENT` in
`generate_guide.py` declares what it carries: age, language, description and
interests, never the name. The P3 configuration already sends that block to Groq
(document 20).

Hosted tiers therefore need the rule restated: for example, "the name never; age
and learner description only when a hosted tier is switched on, disclosed and
logged". Provider terms also treat minors specially:

- **OpenAI:** API data is not used for training unless the customer opts in
  [114], and zero data retention is required before processing personal data of
  children under 13 or under the local age of digital consent [115].
- **Anthropic:** extra safeguards apply when minors use the model directly [109].
- **Google:** the Gemini API excludes services likely to be accessed by under-18s
  [118].

### 7.1 Medium tier: cheap, open weights

| Option | Provider (where) | $ or € per 1M in / out | Context | Retention and training | Index v4.3 | Open Notebook |
|---|---|---|---|---|---|---|
| Baseline today | Groq `openai/gpt-oss-20b` (US) | $0.075 / $0.30 [91] | 131k, 65k max output | Not retained by default, but logged up to 30 days for troubleshooting or abuse unless ZDR is switched on (a self-serve toggle); stored in US buckets [92] | 9 | Native `groq` |
| **GLM-5.3-Flash** (MIT, 320B/18B, 26 Aug 2026) | Fireworks (region not documented) | $0.15 / $0.50 [95] | ~1M [93] | "Fireworks has Zero Data Retention by default" for open models [96] | **42** [93] | `openai_compatible` |
| same model | DeepInfra (region not documented) | $0.075 / $0.25, promotional [97] | 1M | Inputs kept in memory only [97] | 42 | `openai_compatible` |
| **Qwen3.8-27B** (Apache 2.0) | IONOS (Germany) | €0.40 / €2.70 excluding VAT [98] | 262k | "never logged", not used for training, inference only in German data centres [99] | 34 xhigh; 22\* without reasoning | `openai_compatible` |
| same model | Groq, preview (US) | $0.80 / $4.00 [91] | 131k, 16k max output | As for Groq above | 34 / 22\* | Native `groq` |
| **gpt-oss-120b** (Apache 2.0) | Scaleway (Paris) | €0.15 / €0.60 [100] | 128k, 32k max output | Zero retention by default [100] | 12 | `openai_compatible` |

**Recommendation:**
1. **GLM-5.3-Flash first.** Index 42 at about twice today's baseline price per
   token; Artificial Analysis also lists AA-LCR 0.80 and a 0.28 hallucination
   rate [105]. It is very verbose (180M output tokens to run the index, against a
   130M median) [93], and its `reasoning_effort` defaults to `max` [94], so run
   it at `low` inside the 8,192-token budget.
2. **Qwen3.8-27B on IONOS when EU hosting is required.** Whether IONOS passes a
   reasoning-effort or thinking switch through is UNVERIFIED. At its default
   (xhigh) it would exhaust the output budget, so this has to be checked before
   adoption.
3. **gpt-oss-120b** only as a fallback: the smallest change, the smallest gain.

**Considered and not recommended:**
- **MiniMax-M3:** non-standard "minimax-community" licence [104].
- **DeepSeek V4 / V4.1 Flash:** Artificial Analysis hallucination rates of
  0.92–0.97 [105].
- **Mistral Medium 3.5:** $1.50 / $7.50 for index 15 [103][105].

**Providers to avoid for minors' data unless reconfigured:**
- **Together** stores prompts and responses by default [101].
- **Nebius** collects inputs and outputs by default to train speculative-decoding
  models, with an opt-out [102].
- **Groq:** switch ZDR on.

### 7.2 Pro tier: hosted frontier

| Option | Route | $ per 1M in / out | Context | Data terms | EU residency | Index v4.3 · creative writing (Arena) | Open Notebook |
|---|---|---|---|---|---|---|---|
| **GPT-5.6 Sol** | Azure OpenAI, Data Zone Standard (EU) | OpenAI list $4 until at least 21 Nov 2026 (promotional) / $20 [113]; Azure price UNVERIFIED | 1.05M | Not used for training; abuse monitoring can be modified on application [117] | Yes: nine European regions [116] | 47 [112] · 1472, #12 [120] | Native `azure` |
| **Claude Opus 5** | Anthropic API | $5 / $25; cache hits $0.50; Batch API 50% off [106] | 1M | Deleted within 30 days [108]; ZDR by arrangement; minors guidance [109] | No first-party EU option ("us" or global) [107]. Bedrock (Ireland, Stockholm) and Google Cloud `eu` cost +10% [106][110] | 51 [111] · 1474, #11 [120] | Native `anthropic`; Bedrock only through `anthropic_compatible` (UNVERIFIED with long-lived keys) |
| GPT-5.6 Terra | Azure EU Data Zone | $2 / $12 [113] | 1.05M | As for Sol | Yes [116] | 42 · 1427, #68 | Native `azure` |
| Claude Sonnet 5 | Anthropic API | $2 / $10, now permanent [106] | 1M | As for Opus 5 | As for Opus 5 | 38 · 1437, #54 | Native `anthropic` |
| *Excluded:* Gemini 3.8 Flash | Gemini API | $0.75 / $3.75 until 31 Dec 2026 [119] | 1M | – | – | 41 · 1495, #4 | Excluded by the under-18 clause [118] |

**Why GPT-5.6 Sol on Azure is the default:**
- **Quality is a tie within measurement noise.** Sol and Opus 5 are one place
  apart in Arena creative writing and 4 index points apart.
- **So the deciding factors are data location and integration.** Only the Azure
  route keeps processing in the EU *and* works through a provider Open Notebook
  already has.

**Why Claude Opus 5 stays in play:**
- It has the higher index.
- Open Notebook's native `anthropic` provider reaches it immediately.
- The bake-off costs a few dollars.

**Anthropic tokenizer note:** Claude 4.7 and later models produce about 30% more
tokens for the same text [106]. The cost model below accounts for it.

---

## 8. Cost model

**Assumptions** (estimates unless cited):

- **Characters per token:** 3.98, measured on this corpus with `o200k_base`
  (`context_window.py`).
- **Prompt bodies** (estimate: characters ÷ 4):
  - teaching guide 1,214 tokens;
  - story 465;
  - levelled quiz 823;
  - sequencer 1,197;
  - grounded answer 442;
  - search terms 300.
- **Student profile and objective:** ~200 tokens.
- **Source input:**
  - excerpt of 20,000 characters (5,025 tokens) for the guide, story and quiz;
  - sequencer catalogue of 36 items × (260-character excerpt + title) ≈ 80
    tokens each (12 weeks × 3 candidates, `sequence_curriculum.py`);
  - Ask: 12 passages × 900 characters.
- **Visible output:**
  - guide 1,300 tokens (middle of the measured 800–1,700);
  - story 900;
  - quiz 1,100;
  - syllabus 650;
  - search terms plus answer: 290.
- **Hidden reasoning at r = 1:**
  - guide 2,000 tokens;
  - story 1,000;
  - quiz 1,500;
  - syllabus 2,000;
  - Ask 800.

  Reasoning is scaled by a factor r: 0 = thinking off, 1 = the assumption above,
  3 = a verbose model at high effort.
- **Monthly volume:**
  - 2 children × 4 weeks = 8 week packages (guide + story + quiz);
  - 2 syllabi;
  - 20 Ask questions;
  - × 1.25 for regenerations after a guard abstains.

| Unit | Input tokens | Visible output | Reasoning (r = 1) |
|---|---|---|---|
| One week package (guide + story + quiz) | 18,177 | 3,300 | 4,500 |
| One 12-week syllabus | 4,277 | 650 | 2,000 |
| One Ask (search terms + grounded answer) | 3,574 | 290 | 800 |
| One family lesson (optional) | 22,468 | 1,000 | 2,000 |
| **Month** (formula below) | **281,812** | **41,875** | 70,000 × r |

**Formula:**

    C_month = 1.25 × Σ_units n_u × [ in_u × P_in + (vis_u + r × reas_u) × P_out ] × k / 10^6
            ≈ (0.282 × P_in + (0.042 + 0.070 × r) × P_out) × k

`P_in` and `P_out` are prices per million tokens. `k` is the tokenizer factor:
1.3 for Claude 4.7 and later [106], 1 otherwise. Prices are list prices, without
batch or cache discounts.

| Tier · option | Currency | One week package (r = 1) | Month, r = 0 | Month, r = 1 | Month, r = 3 |
|---|---|---|---|---|---|
| Free · local model | – | electricity only | – | – | – |
| Baseline · Groq gpt-oss-20b | USD | 0.004 | 0.03 | 0.06 | 0.10 |
| Medium · GLM-5.3-Flash on Fireworks | USD | 0.007 | 0.06 | 0.10 | 0.17 |
| Medium · GLM-5.3-Flash on DeepInfra (promotional) | USD | 0.003 | 0.03 | 0.05 | 0.08 |
| Medium · Qwen3.8-27B on IONOS | EUR, excl. VAT | 0.03 | 0.23 | 0.42 | 0.79 |
| Medium · gpt-oss-120b on Scaleway | EUR | 0.007 | 0.07 | 0.11 | 0.19 |
| Pro · GPT-5.6 Terra | USD | 0.13 | 1.07 | 1.91 | 3.59 |
| Pro · Claude Sonnet 5 (k = 1.3) | USD | 0.15 | 1.28 | 2.19 | 4.01 |
| Pro · GPT-5.6 Sol (promotional input price) | USD | 0.23 | 1.97 | 3.37 | 6.17 |
| Pro · Claude Opus 5 (k = 1.3) | USD | 0.37 | 3.19 | 5.47 | 10.02 |

**Reading the table:**

- **API cost per family is small in every tier;** reasoning verbosity (r) moves it
  more than the choice of provider.
- **The local tier costs electricity** and, at the estimated speeds of section
  2.4, roughly 3–7 minutes of generation per week package with the MoE
  candidates on this laptop, and 30–60 minutes with a dense 27–30B model
  (estimate).
- **For a hosted product serving many families,** multiply the monthly figure by
  the number of families. Rate limits, retries and data-protection add-ons such as
  the +10% EU surcharges [106] then matter more than the headline price.

---

## 9. Evaluation plan inputs for Stage 3C

### 9.1 Metrics per task

Most of the automatic checks already exist in `tools/quality.py`, the output
guards and the anchoring step.

| Task | Automatic metrics | Human or judged metrics |
|---|---|---|
| Teaching guide | 4–8 ideas; share of ideas with a valid `[VERIFIED]` / `[DISPUTED: reason]` tag; share anchored above threshold; `[UNSUPPORTED]` count; sections 1–7 present in order; session minutes within the profile's limit; vocabulary terms found literally in the source; no timestamps; English only; visible and reasoning tokens; truncation rate | Whether each DISPUTED tag is justified; fit to the profile |
| Family lesson | Shared part within the youngest child's minutes; no letters in the running text; no timestamps; youngest first; one block per child | Different kind of work per child; runs as one lesson, not three |
| Debate | `NOT REALLY DISPUTED` rate on seeded settled claims; points traceable to the transcript | No manufactured controversy |
| Curriculum sequencer | `BLOCK`/`WEEK` parse rate; invalid source numbers; `AFTER` refers only to earlier weeks; unit count per the rule; banned verbs absent | Objective matches its source; progression is not simply 1, 2, 3 |
| Grounded answer | Citations limited to the given numbers; share of sentences cited; exact refusal sentence on seeded unanswerable questions | Faithfulness. HHEM-2.1-Open (Apache 2.0, 0.1B, runs on CPU) [121] can pre-screen it; Bespoke-MiniCheck-7B is CC BY-NC [122], so research use only |
| Search terms, subject namer | 2–4 lines, no questions; numbered lines; `unclear` on seeded mixed groups | Retrieval recall with the terms against the question alone |
| Story, narration | Word count 300–600 by age; readability grade against age; no timestamps or adult notes; narration has no options and no answer in the child's part | Blind preference and age-appropriateness by an adult reader |
| Levelled quiz | 6 questions (4 multiple choice + 2 open); nothing above "Answers" reveals the key (`for_the_child`); key parses; options quoted word for word; letter spread | Distractors believable; answers supported by the source |
| Timeline | Every date literally present in its passage (already enforced); share of entries discarded | – |
| Hands-on activity | All materials on the allowed list; forbidden items absent; step count by age | Does it make one idea from the source concrete? |

**Latency and cost:**
- time to first token and total wall time per document;
- decode and prefill tokens/s;
- the GPU/RAM split from `ollama ps`;
- abstention and failure rates.

### 9.2 A fair baseline

- **Two baselines, same weights.**
  - Groq `openai/gpt-oss-20b`, the P3 configuration.
  - Local `gpt-oss:20b` through Ollama at an explicit, identical reasoning
    level.

  The difference between them is the runtime and serving stack (including any
  quantisation), not the weights. Document 20 already has one data point: 14 of 14 ideas anchored on
  Groq against 12 of 15 locally on the Mac. It also notes that run-to-run noise
  was never measured.
- **Same inputs for every model:**
  - a fixed set of sources, including at least one excerpt near 20,000
    characters and one full transcript near 22k tokens for the family lesson;
  - at least two student profiles (for example 9 and 14);
  - the same prompts, `max_tokens=8192` and a 32,768-token context.
- **Several runs per item** (three or more), so that noise is measured this time.
- **Reasoning recorded explicitly** for every model. Thinking off is the primary
  arm until the transformation path exposes controls.
- **A control for quantisation loss:** run the primary challenger's same weights
  at full precision on a hosted endpoint (Gemma 4 26B-A4B is served at $0.07 /
  $0.34 on DeepInfra [97]).
- **Blind human reading** for the child-facing documents.

### 9.3 Risks

1. **Quantisation loss.**
   - gpt-oss is natively MXFP4, so it loses nothing.
   - The Gemma and Qwen tags are 4-bit, and QAT versus post-training Q4 is
     untested here.
   - Long-context instruction following is where 4-bit losses usually show.
2. **Output budget.** Thinking-by-default models (Qwen) can spend the 8,192
   tokens before the document ends, and the transformation path cannot switch
   thinking off yet.
3. **Model swaps on 8 GB.**
   - Routing tasks to different models means a 30–40 s load per switch at the
     read speeds reported since 0.30 [18].
   - Ask adds `bge-m3` to the same pool.
   - Mitigation: generate a batch per model (all guides, then all stories), or
     keep one model for every long task.
4. **Runtime maturity on new architectures and Blackwell.**
   - The flash-attention warm-up crash [7].
   - The `qwen3.6` schema crash [51].
   - Corrupted GLM-4.7-Flash output under partial offload [52].
   - Speed swings of up to 40% between llama.cpp builds on the same 8 GB card
     [11].
   - So pin the Ollama version for the whole bake-off, and consider 0.34.0 first
     [1].
5. **Memory pressure from Docker.** Once experts are paged out, decode speed
   drops by a factor of 3–4 [19].
6. **Benchmarks may not transfer.** Index v4.3 is half agents and coding, and
   index versions have halved some scores within weeks [53]. Only the product's
   own metrics decide.
7. **Laptop thermals.** Sustained generation on a 50–100 W-class laptop GPU
   (the range depends on the laptop maker) [20] may throttle over a long
   batch. Log temperatures.
8. **Licences and data terms.**
   - Re-check licences before shipping (the LFM revenue cap, non-commercial
     speech models).
   - Re-check hosted terms for minors (section 7.0).

---

## 10. Sources

All accessed 13 September 2026. Dates in parentheses are the page's own date
where it shows one. *Community* and *secondary* sources are labelled.

**Runtime, hardware and speed**

1. Ollama releases, v0.30.0 (13 May 2026) to v0.34.0 (5 Sep 2026): https://github.com/ollama/ollama/releases
2. Ollama blog, llama.cpp engine and GGUF support: https://ollama.com/blog/improved-performance-and-model-support-with-gguf
3. Ollama source, llama-server launch arguments: https://github.com/ollama/ollama/blob/main/llm/llama_server.go
4. llama.cpp server README (`--fit` on by default, 1,024 MiB margin; rerank endpoint): https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md
5. llama.cpp discussion on automatic fitting (15 Dec 2025): https://github.com/ggml-org/llama.cpp/discussions/18049
6. Ollama FAQ (KV cache types, flash attention, loaded models): https://docs.ollama.com/faq
7. Ollama issue 18276, RTX 5070 Ti Laptop (community, 6 Sep 2026): https://github.com/ollama/ollama/issues/18276
8. llama.cpp gpt-oss guide (community): https://github.com/ggml-org/llama.cpp/discussions/15396
9. llama.cpp PR 15952, RTX 5070 12 GB placement comparison (community): https://github.com/ggml-org/llama.cpp/pull/15952
10. llama.cpp issue 26025, RTX 4060 Laptop 8 GB (community, 23 Jul 2026): https://github.com/ggml-org/llama.cpp/issues/26025
11. llama.cpp issue 25224, 8 GB AMD card at 32k (community): https://github.com/ggml-org/llama.cpp/issues/25224
12. RTX 3070 8 GB with Qwen3.6-35B-A3B (community, 13 May 2026): https://note.com/ripe_hosta6920/n/nb81b72d54ad7
13. ik_llama.cpp issue 1765, Gemma 4 26B-A4B with experts on CPU (community, 9 May 2026): https://github.com/ikawrakow/ik_llama.cpp/issues/1765
14. Ollama issue 16617, Gemma 4 12B on RTX 4060 Laptop 8 GB (community, 7 Jun 2026): https://github.com/ollama/ollama/issues/16617
15. llama.cpp PR 26622, Qwen3.8-27B offload (community, 27 Aug 2026): https://github.com/ggml-org/llama.cpp/pull/26622
16. LocalScore, 14B on 8 GB GPUs (community): https://www.localscore.ai/model/2
17. Qwen3.5-9B setup guide (secondary): https://insiderllm.com/guides/qwen-3-5-9b-setup-guide/
18. Ollama issue 18373, load-time regression (community): https://github.com/ollama/ollama/issues/18373
19. llama.cpp issue 26110, experts paged out (community): https://github.com/ggml-org/llama.cpp/issues/26110
20. Notebookcheck, RTX 5070 Laptop specifications (secondary): https://www.notebookcheck.net/Nvidia-GeForce-RTX-5070-Laptop-Benchmarks-and-Specs.934942.0.html
21. FastFlowLM gpt-oss benchmarks: https://fastflowlm.com/docs/benchmarks/gpt-oss_results/
22. FastFlowLM Qwen3.6 benchmarks: https://fastflowlm.com/docs/benchmarks/qwen3.6_results/
23. FastFlowLM repository: https://github.com/FastFlowLM/FastFlowLM

**Local model cards and Ollama tags**

24. gpt-oss model card (arXiv): https://arxiv.org/abs/2508.10925
25. gpt-oss-20b: https://huggingface.co/openai/gpt-oss-20b
26. Ollama gpt-oss tags: https://ollama.com/library/gpt-oss/tags
27. Qwen release news (Qwen3.5, 3.6, 3.8 dates): https://github.com/QwenLM/Qwen3.6
28. Qwen3.5-9B: https://huggingface.co/Qwen/Qwen3.5-9B
29. Qwen3.6-35B-A3B: https://huggingface.co/Qwen/Qwen3.6-35B-A3B
30. Qwen3.8-27B: https://huggingface.co/Qwen/Qwen3.8-27B
31. Ollama qwen3.5 tags: https://ollama.com/library/qwen3.5/tags
32. Ollama qwen3.6 tags: https://ollama.com/library/qwen3.6/tags
33. Ollama qwen3.8 tags: https://ollama.com/library/qwen3.8/tags
34. Gemma releases (Gemma 4 on 31 Mar 2026; 12B on 3 Jun 2026): https://ai.google.dev/gemma/docs/releases
35. Gemma 4 launch post: https://blog.google/innovation-and-ai/technology/developers-tools/gemma-4/
36. Gemma 4 26B-A4B: https://huggingface.co/google/gemma-4-26B-A4B-it
37. Ollama gemma4 tags: https://ollama.com/library/gemma4/tags
38. Muse Glimmer 30B: https://huggingface.co/meta-models/Muse-Glimmer-30B
39. Ollama muse-glimmer tags: https://ollama.com/library/muse-glimmer/tags
40. Nemotron 3.5 Lightning (includes a gpt-oss-20b column): https://huggingface.co/nvidia/NVIDIA-Nemotron-3.5-Lightning-30B-A3B-BF16
41. Ollama nemotron-3.5-lightning tags: https://ollama.com/library/nemotron-3.5-lightning/tags
42. GLM-4.7-Flash: https://huggingface.co/zai-org/GLM-4.7-Flash
43. Ollama glm-4.7-flash tags: https://ollama.com/library/glm-4.7-flash/tags
44. Granite 4.2 8B: https://huggingface.co/ibm-granite/granite-4.2-8b
45. Ministral 3 14B: https://huggingface.co/mistralai/Ministral-3-14B-Instruct-2512
46. LFM2.5-8B-A1B: https://huggingface.co/LiquidAI/LFM2.5-8B-A1B
47. LFM Open License v1.0: https://huggingface.co/LiquidAI/LFM2.5-2.6B/raw/main/LICENSE
48. OpenMDW-1.1 licence: https://openmdw.ai/license/1-1/
49. Ollama thinking capability: https://docs.ollama.com/capabilities/thinking
50. Ollama structured outputs: https://docs.ollama.com/capabilities/structured-outputs
51. Ollama issue 17434, qwen3.6 schema crash: https://github.com/ollama/ollama/issues/17434
52. llama.cpp issue 19200, GLM-4.7-Flash corrupted output: https://github.com/ggml-org/llama.cpp/issues/19200

**Benchmarks**

53. Artificial Analysis Intelligence Index v4.3 (7 Sep 2026): https://artificialanalysis.ai/articles/artificial-analysis-intelligence-index-v4-3
54. Artificial Analysis, gpt-oss-20b (high): https://artificialanalysis.ai/models/gpt-oss-20b
55. Artificial Analysis, small open-source models: https://artificialanalysis.ai/models/open-source/small
56. Artificial Analysis per-evaluation comparisons (pattern `gpt-oss-20b-vs-<slug>`), for example: https://artificialanalysis.ai/models/comparisons/gpt-oss-20b-vs-gemma-4-26b-a4b
57. LMArena text leaderboard (11 Sep 2026) and its dataset: https://arena.ai/leaderboard/text · https://huggingface.co/datasets/lmarena-ai/leaderboard-dataset
58. Vectara hallucination leaderboard, HHEM-2.3 (11 May 2026): https://github.com/vectara/hallucination-leaderboard
59. EQ-Bench Creative Writing v3 and Longform: https://eqbench.com/creative_writing.html
60. Hallucination rates derived from Artificial Analysis (secondary, 10 Sep 2026): https://benchlm.ai/benchmarks/omnisciencehallucinationrate

**Embeddings and reranking**

61. bge-m3: https://huggingface.co/BAAI/bge-m3
62. Qwen3-Embedding-0.6B (score table, including bge-m3): https://huggingface.co/Qwen/Qwen3-Embedding-0.6B
63. Ollama qwen3-embedding tags: https://ollama.com/library/qwen3-embedding/tags
64. EmbeddingGemma-300m: https://huggingface.co/google/embeddinggemma-300m
65. Ollama embeddinggemma tags: https://ollama.com/library/embeddinggemma/tags
66. harrier-oss-v1-0.6b: https://huggingface.co/microsoft/harrier-oss-v1-0.6b
67. granite-embedding-311m-multilingual-r2: https://huggingface.co/ibm-granite/granite-embedding-311m-multilingual-r2
68. Nemotron-3-Embed-1B: https://huggingface.co/nvidia/Nemotron-3-Embed-1B-BF16
69. jina-embeddings-v5-text-small: https://huggingface.co/jinaai/jina-embeddings-v5-text-small
70. Qwen3-Reranker-0.6B: https://huggingface.co/Qwen/Qwen3-Reranker-0.6B
71. bge-reranker-v2-m3: https://huggingface.co/BAAI/bge-reranker-v2-m3
72. Ettin reranker evaluation: https://huggingface.co/blog/ettin-reranker
73. Ollama issue 3368, rerank support (open): https://github.com/ollama/ollama/issues/3368
74. Ollama issue 17878, all-zero embeddings under load: https://github.com/ollama/ollama/issues/17878

**Speech**

75. Open ASR Leaderboard: https://huggingface.co/spaces/hf-audio/open_asr_leaderboard
76. parakeet-tdt-0.6b-v2: https://huggingface.co/nvidia/parakeet-tdt-0.6b-v2
77. parakeet-tdt-0.6b-v3: https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3
78. onnx-asr: https://github.com/istupakov/onnx-asr
79. CTranslate2 changelog: https://github.com/OpenNMT/CTranslate2/blob/master/CHANGELOG.md
80. Qwen3-ASR-1.7B: https://huggingface.co/Qwen/Qwen3-ASR-1.7B
81. Cohere Transcribe: https://huggingface.co/CohereLabs/cohere-transcribe-03-2026
82. granite-speech-4.1-2b-plus: https://huggingface.co/ibm-granite/granite-speech-4.1-2b-plus
83. Kokoro-82M: https://huggingface.co/hexgrad/Kokoro-82M
84. misaki phonemiser (espeak-ng fallback): https://github.com/hexgrad/misaki
85. Artificial Analysis speech arena: https://artificialanalysis.ai/text-to-speech/leaderboard
86. TTS Arena V2: https://huggingface.co/spaces/TTS-AGI/TTS-Arena-V2
87. Kyutai Pocket TTS: https://huggingface.co/kyutai/pocket-tts
88. Chatterbox: https://github.com/resemble-ai/chatterbox
89. VibeVoice-1.5B: https://huggingface.co/microsoft/VibeVoice-1.5B
90. Step-Audio-EditX: https://huggingface.co/stepfun-ai/Step-Audio-EditX

**Hosted: medium tier**

91. Groq models and prices: https://console.groq.com/docs/models
92. Groq data handling: https://console.groq.com/docs/your-data
93. Artificial Analysis, GLM-5.3-Flash: https://artificialanalysis.ai/models/glm-5-3-flash
94. GLM-5.3-Flash: https://huggingface.co/zai-org/GLM-5.3-Flash
95. Fireworks serverless pricing: https://docs.fireworks.ai/serverless/pricing
96. Fireworks data handling: https://docs.fireworks.ai/guides/security_compliance/data_handling
97. DeepInfra pricing and data privacy: https://deepinfra.com/pricing · https://docs.deepinfra.com/account/data-privacy
98. IONOS AI Model Hub prices: https://cloud.ionos.de/managed/ai-model-hub
99. IONOS data handling: https://docs.ionos.com/cloud/ai/ai-model-hub/governance-and-compliance/data-handling.md
100. Scaleway Generative APIs pricing and data privacy: https://www.scaleway.com/en/pricing/model-as-a-service/ · https://www.scaleway.com/en/docs/generative-apis/reference-content/data-privacy/
101. Together privacy and security: https://docs.together.ai/docs/privacy-and-security
102. Nebius Token Factory terms of service: https://docs.tokenfactory.nebius.com/legal/terms-of-service.md
103. Mistral API pricing: https://mistral.ai/pricing/api
104. MiniMax-M3: https://huggingface.co/MiniMaxAI/MiniMax-M3
105. Artificial Analysis leaderboard: https://artificialanalysis.ai/leaderboards/models

**Hosted: pro tier**

106. Claude pricing: https://platform.claude.com/docs/en/about-claude/pricing
107. Claude data residency: https://platform.claude.com/docs/en/manage-claude/data-residency
108. Anthropic data retention (1 Jul 2026): https://privacy.claude.com/en/articles/7996866-how-long-do-you-store-my-organization-s-data
109. Anthropic guidance for organisations serving minors (16 Mar 2026): https://support.claude.com/en/articles/9307344-responsible-use-of-anthropic-s-models-guidelines-for-organizations-serving-minors
110. Claude in Amazon Bedrock: https://platform.claude.com/docs/en/build-with-claude/claude-in-amazon-bedrock
111. Artificial Analysis, Claude Opus 5: https://artificialanalysis.ai/models/claude-opus-5
112. Artificial Analysis, GPT-5.6 Sol: https://artificialanalysis.ai/models/gpt-5-6-sol
113. OpenAI API pricing: https://developers.openai.com/api/docs/pricing
114. OpenAI API data controls: https://developers.openai.com/api/docs/guides/your-data
115. OpenAI guidance on under-18 users: https://developers.openai.com/api/docs/guides/safety-checks/under-18-api-guidance
116. Azure Foundry region availability, Data Zone Standard (3 Sep 2026): https://learn.microsoft.com/en-us/azure/foundry/foundry-models/concepts/models-sold-directly-by-azure-region-availability
117. Azure OpenAI data privacy: https://learn.microsoft.com/en-us/azure/foundry/responsible-ai/openai/data-privacy
118. Gemini API terms (effective 23 Mar 2026): https://ai.google.dev/gemini-api/terms
119. Gemini API pricing (11 Sep 2026): https://ai.google.dev/gemini-api/docs/pricing
120. LMArena creative writing (11 Sep 2026): https://arena.ai/leaderboard/text/creative-writing

**Evaluation tooling**

121. HHEM-2.1-Open: https://huggingface.co/vectara/hallucination_evaluation_model
122. Bespoke-MiniCheck-7B: https://huggingface.co/bespokelabs/Bespoke-MiniCheck-7B
123. Parakeet TDT 0.6B v2 in ONNX format (CC-BY-4.0): https://huggingface.co/istupakov/parakeet-tdt-0.6b-v2-onnx
