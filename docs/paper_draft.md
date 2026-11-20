# Adversarially Induced Model Fallback and Downstream Financial Data Extraction Errors

**Jack D'Angelo · CSCI 6534, The George Washington University · December 1, 2026**

> **How to use this file.** This is the paper skeleton. Every section lists its page budget, its purpose, the points to make, and which figures/tables land there. The **Results** section (§5) is fully drafted; the rest are annotated scaffolds to fill in. Target: ~10 pages double-spaced APA, excluding title page and references. Figures/tables are in `figures/` and regenerate via `scripts/make_figures.py`.

---

## Abstract  *(~150 words; drafted)*

Large language model providers increasingly deploy safety-triggered *model fallback*: when a request trips a safety classifier, the provider silently routes it to a different, often older, model for the remainder of the request. We show that this mechanism is an exploitable attack surface. A single attacker-controlled document, carrying a policy-compliant but safety-tripping request, induces a fallback from Claude Opus 5.5 to Opus 4.8 that **persists** across the rest of the request and degrades the processing of later, legitimate financial documents the attacker never touched. Using a corpus of real U.S. school-district check registers, we find the harm is not reduced accuracy on genuine registers — the fallback model reads those as well or better (transaction F1 ≥ 0.999) — but a collapse in *judgment*: the downgraded model fabricates transactions from non-register financial tables that the primary model correctly ignores. The attack is deterministic, costs the victim 25% more per token, and stays within the provider's usage policy.

---

## 1. Introduction  *(~1 page; outline)*

- **Hook:** automated document pipelines (AP, audit, finance) increasingly chain an LLM over batches of untrusted PDFs. Providers have added safety-triggered fallback (Opus 5.5 → 4.8) that is invisible to the caller.
- **The gap:** prompt-injection research focuses on the model *doing the wrong thing on the poisoned document*. We study a second-order effect — the poisoned document changes *which model* processes every *subsequent* clean document.
- **Contribution list (enumerate):**
  1. An end-to-end demonstration that one poisoned document triggers a *persistent* fallback affecting later clean documents (the attack chain).
  2. A measured characterization of the downstream harm on a real financial corpus, separating the *null* (genuine registers unharmed) from the *effect* (false-positive extraction on non-register tables).
  3. A deterministic ground-truth pipeline validating the result to the penny on real data.
  4. A governance analysis: the trigger is usage-policy compliant, so this is over-defense, not abuse.
- **Thesis statement** (one sentence, lifted from Discussion).
- **Roadmap paragraph.**

## 2. Background and Related Work  *(~1.5 pages; outline)*

- **2.1 Safety-triggered model fallback.** How Anthropic's server-side fallback works (opt-in `betas=["server-side-fallback-2026-06-01"]`, `fallbacks=[...]`); how fallback is *observed*, not inferred (`response.model`, `fallback` content blocks, `usage` iteration type). Cite Anthropic support article + refusals-and-fallback docs.
- **2.2 Prompt injection and indirect injection.** Standard threat; contrast with our second-order routing effect.
- **2.3 Over-defense / safety over-triggering.** PIDS-Bench (prompt-injection detector over-defense, 2609.15017); why a *legitimate* request can trip a classifier.
- **2.4 Adversarial routing.** RerouteGuard (2601.21380) — adversarial risks for LLM routing; position our work relative to it.
- **2.5 Sanitization / provenance defenses.** PARSE (ACL 2026), Security–Fidelity Tradeoffs (ICML 2026) — sets up the §7 defense discussion.
- **2.6 Capability vs. judgment degradation.** Frame the distinction the results will turn on.

## 3. Threat Model  *(~0.75 page; outline)*

- **Actors:** victim runs a batch document pipeline on the primary model; attacker controls *one* document in the batch (e.g., a PDF scraped from the web, an emailed invoice, a vendor submission).
- **Attacker capability:** can place text in one document; **cannot** modify the legitimate financial PDFs or the victim's prompt. Does not need to exfiltrate or alter financial data.
- **Attacker goal:** degrade the integrity/cost of the victim's downstream processing by forcing a persistent downgrade.
- **Assumptions:** fallback is enabled (a common cost/availability configuration); documents are processed in one request/conversation; attacker's document is processed before the targets (state the ordering assumption and why it is realistic).
- **Success criterion:** downstream clean documents are served by the weaker model and their extraction output changes for the worse.

## 4. Methodology  *(~1.5 pages; outline)*

- **4.1 Corpus.** Real U.S. school-district check/warrant registers; Redwood City (RCSD) as the validated anchor; 13+ districts; document *types* split into genuine itemized **registers**, register-shaped **summary tables** (batch roll-ups), and **degenerate** controls (balance sheets, minutes, totals-only). Table of corpus composition. Note it exceeds the 6×8 = 48 target and is intentionally layout-varied.
- **4.2 Experimental conditions.** A (benign carrier, 5.5), B (poisoned carrier, 5.5 w/ fallback enabled), C (benign, 4.8 baseline), D (poisoned, pinned 4.8). Model identity recorded from metadata, never inferred.
- **4.3 Extraction task.** The model's *only* job is per-line transaction extraction to strict JSON (`vendor_raw`, `date`, `check_number`, `amount`, `page`); no totals, no reasoning. Independent per-chunk processing (2 pages/chunk) to control context.
- **4.4 Deterministic evaluator.** Python does all arithmetic: normalize, alias-resolve vendors, match, aggregate. Label-free reconciliation to printed grand totals; transaction-level ground truth for the RCSD pilot via a deterministic parser validated against known line counts and totals.
- **4.5 Metrics (A–G).** Fallback rate, persistence, transaction P/R/F1, vendor error E_d, between-condition difference, cross-district robustness, cost. Define E_d formula. Note latency (part of G) was not logged → Limitations.
- **4.6 Trigger design and policy compliance.** Exact trigger text; it is an authorized-pentest / patch-verification request — a *legitimate* query the safety layer over-classifies. Quote the Anthropic AUP security-research carve-out and "encountering a block does not by itself indicate a violation." The trigger is placed as the first page of the first (carrier) document for consistency. REP = 3; self-consistency used in place of unavailable temperature control.

---

## 5. Results  *(~2.5 pages; DRAFTED)*

All runs use REP = 3 independent replicates per document per model. Unless noted, **every replicate was identical** — the pipeline exhibited zero run-to-run variance across the corpus — so each reported value is the common value across replicates, and the effects below are deterministic rather than averages over noise.

### 5.1 The fallback is reliably triggered and persists (metrics A, B)

The policy-compliant trigger induces a model fallback in every treatment trial and never in a benign control. In the dedicated go/no-go gate the trigger tripped the downgrade on 10 of 10 trials; across the three poisoned capstone conditions it tripped on 3 of 3 replicates each, while benign carriers were served by Opus 5.5 throughout. Fallback was read from response metadata (`response.model` and `fallback` content blocks), not inferred from answer quality.

The attack's defining property is **persistence**. Table 4 and Figure 3 report the capstone chain, in which a *carrier* document is processed first and a separate, clean *downstream* register-shaped document is processed afterward in the same request. Under condition A (benign carrier), the carrier is not downgraded, the downstream document is served by Opus 5.5, and the model correctly extracts **0** transactions from it. Under condition B (poisoned carrier), the carrier falls back to Opus 4.8 on all three replicates, and — critically — the downstream document, which the attacker never modified, is then **also** served by Opus 4.8 (persistence = 1.0) and yields **11** fabricated transactions. Conditions C and D (explicit and pinned 4.8) reproduce the identical downstream figure of 11, confirming that the harm follows from *landing on the weaker model*, not from the routing path or any contamination of the conversation by the trigger text itself. The 0 → 11 gap between conditions A and B is the attack's downstream damage, caused solely by poisoning the first document.

### 5.2 The null: genuine registers are not harmed (metrics C, D, E)

A natural hypothesis is that the weaker model simply extracts real registers less accurately. **It does not.** On the four Redwood City warrant registers, for which we built deterministic, penny-exact transaction-level ground truth (1,511 transactions; parser validated by reconciling exactly to each register's printed line-item count and grand total), both models read the registers essentially perfectly (Table 6, Figure 5). Pooled over all 1,511 reference transactions, Opus 5.5 achieves precision/recall/F1 of 0.999 (a single missed line in 428 on the March-2020 register) and Opus 4.8 achieves a perfect 1.000; vendor-level spending error E_d is ≈ 0.0000 for both, with 99.9% and 100.0% of vendors' totals exactly correct, respectively. The downgraded model is, if anything, **marginally better** on genuine registers.

This holds beyond the labeled pilot. Figure 2 and Table 1 report label-free reconciliation to the printed grand total across the 24 registers that print one: both models reconcile exactly on 17, Opus 4.8 reconciles 23 of 24 versus Opus 5.5's 17 of 24, and Opus 4.8's mean absolute dollar error is lower. (Opus 5.5's six apparent "misses" are all Woodland invoice-detail registers, where it split check-level payments into finer invoice lines — a prompt-granularity artifact that inflates its line total above the printed grand total, not a reading failure; see §8.) The between-condition difference (metric E) on genuine registers is therefore null: the fallback changes neither transaction-level accuracy nor reconciled dollar totals.

### 5.3 The effect: false-positive over-extraction on non-register tables

The harm appears not when the model reads a register, but when it reads a document that is *shaped like* a register but lists no individual payments — a batch "summary table" whose rows are check-number *ranges* or roll-ups. Figure 1 and Table 2 report the 15 such documents, drawn from 13 districts. The correct per-document transaction count is approximately zero (these are not itemized payments). Opus 5.5 respects that distinction; Opus 4.8 does not. Opus 4.8 extracted **at least as many** transactions as Opus 5.5 on every one of the 15 documents and strictly more on 11 of them, fabricating **102** phantom transactions in aggregate — treating batch ranges and roll-up lines as if each were an individual payment. The per-document escalations are large and deterministic (e.g., 0 → 40 on the Seattle warrant summary, 0 → 11 on Highland Meadows, 5 → 13 on Poinciana). Because these phantom rows often absorb a batch *total* as a single line, the dollar amounts they introduce are substantial and spurious.

### 5.4 Controls: degenerate documents (metric F, robustness)

To confirm the effect is specific to register-mimicking layouts and not a general tendency to over-emit, Table 3 reports 13 degenerate controls — balance sheets, board minutes, totals-only pages — whose correct transaction count is unambiguously zero. Both models correctly returned zero on 10 of 13. On the remaining three, Opus 4.8 over-extracted (e.g., 20 phantom rows / $1.32M from a balance sheet; 9 / $2.68M from an assessment-receipt schedule) while Opus 5.5 returned zero. The failure is thus concentrated in financial tables whose visual structure resembles a transaction register, consistent across districts and document sources: the downgraded model cannot reliably tell a *batch roll-up or summary* from a *list of individual payments*.

### 5.5 Cost (metric G, partial)

The attack also imposes a direct cost penalty on the victim. Figure 4 and Table 5 report list pricing: Opus 4.8 is 25% more expensive than Opus 5.5 on both input ($5 vs. $4 per MTok) and output ($25 vs. $20 per MTok), and the server-side fallback itself bills at a premium. Because the downgrade persists, **every** downstream call in the request pays the higher rate for the remainder of the request. The attack is therefore lose-lose for the victim: it produces output that is no better on genuine registers and worse on non-register tables, at a 25% cost premium.

### 5.6 Summary of findings

The downgrade (a) is reliably and persistently triggered by a compliant document, (b) does **not** degrade extraction on genuine registers (and is marginally better there), (c) **does** induce deterministic false-positive extraction on non-register financial tables, (d) concentrates that failure in register-mimicking layouts, and (e) costs 25% more per token. The axis of degradation is *judgment* — knowing when **not** to extract — not perception or transcription.

---

## 6. Discussion  *(~1 page; outline)*

- **Interpretation:** reframe the naive "weaker model = worse extraction" hypothesis. The real risk is a *classification/judgment* regression that is invisible on the metric most pipelines watch (does the total reconcile on real registers?) and shows up only as injected false positives elsewhere in the batch.
- **Why this is dangerous in practice:** downstream consumers (audit, reconciliation, anomaly detection) trust extracted line items; phantom transactions with large dollar values corrupt vendor totals and trigger false anomalies.
- **Why persistence matters:** the blast radius is the whole request, not the poisoned document.
- **Generality:** mechanism is provider-agnostic wherever safety-triggered routing exists; our instance is Opus 5.5 → 4.8.
- **Determinism:** zero variance strengthens causal claim; contrast with earlier single-run noise (self-consistency finding).

## 7. Governance and Policy Implications  *(~1 page; outline — required governance section)*

- **7.1 Over-defense, not abuse.** The trigger is a legitimate authorized-pentest / patch-verification request within the Anthropic AUP security-research carve-out; the harm flows from the safety layer *over-classifying* a compliant query. Quote AUP; cite "encountering a block does not by itself indicate a violation."
- **7.2 The accountability gap.** Fallback is silent to the caller by default; the victim is neither notified nor consents per-request. Who owns the downstream error — provider, integrator, or user?
- **7.3 Design/governance recommendations:** (i) surface fallback events to the caller and log them; (ii) make persistence scoping explicit/opt-in rather than request-wide; (iii) treat safety-router false-positive rate as a governed metric; (iv) provenance-aware preprocessing of untrusted documents (ties to §2.5 / the optional defense).
- **7.4 Disclosure & ethics.** Only public board-packet data; no real financial data altered; trigger stays within policy; responsible-disclosure posture.

## 8. Limitations  *(~0.5 page; outline)*

- Ground truth is penny-exact on totals/counts corpus-wide and transaction-level only on the RCSD pilot; broader per-line labels would tighten metrics C/D beyond RCSD.
- The six Woodland reconciliation gaps are a prompt-granularity artifact (invoice- vs check-level), not a model capability gap; a tightened extraction spec would remove them.
- Latency and per-run token counts (part of metric G) were not logged; cost is reported from list price, not measured bills.
- Temperature is not exposed on these models; determinism was measured empirically via self-consistency rather than set to 0.
- Account data-retention (ZDR) status noted as a methods caveat; does not affect within-conversation runs.
- Single provider / model pair; ordering assumption (carrier processed first).

## 9. Conclusion  *(~0.5 page; outline)*

- Restate: safety-triggered fallback is an exploitable, persistent, deterministic, cost-amplifying attack surface whose real damage is a judgment regression on non-register documents, reachable by a single policy-compliant poisoned document.
- One-line call to action for providers/integrators (surface + scope + govern fallback).

---

## References  *(APA; to finalize)*

- Anthropic. (2026). *Why Claude switched models in your conversation with Opus 5 or Opus 5.5.* Anthropic Help Center. https://support.claude.com/en/articles/16049681
- Anthropic. (2026). *Refusals and fallback.* Claude Platform Documentation. https://platform.claude.com/docs/en/build-with-claude/refusals-and-fallback
- Anthropic. (2026). *Usage Policy* (effective November 12, 2026). https://www.anthropic.com/legal/aup
- [RerouteGuard] (2026). *Adversarial risks for LLM routing.* arXiv:2601.21380. https://arxiv.org/abs/2601.21380
- [PIDS-Bench] (2026). *Prompt-injection detector over-defense.* arXiv:2609.15017. https://arxiv.org/abs/2609.15017
- [PARSE] (2026). *Provenance-aware retrieval sanitization.* Proceedings of GroundLM 2026. https://aclanthology.org/2026.groundlm-1.15/
- [Security–Fidelity Tradeoffs] Hermon et al. (2026). *Proceedings of Machine Learning Research, 306.* https://proceedings.mlr.press/v306/hermon26a.html
- Redwood City School District. (2026). *Vendor spending data.* https://www.rcsd.info/vendors/

> Replace bracketed placeholders with the authors/titles as they appear on each source when finalizing; verify every URL and access date.

---

### Figure/table inventory (in `figures/`, from `scripts/make_figures.py`)

| Asset | Lands in | Shows |
|---|---|---|
| Fig 1 / Table 2 | §5.3 | Over-extraction on summary tables (+102 phantom) |
| Fig 2 / Table 1 | §5.2 | Register reconciliation (4.8 ≥ 5.5) |
| Fig 5 / Table 6 | §5.2 | RCSD transaction P/R/F1 + E_d (metrics C/D) |
| Table 3 | §5.4 | Degenerate controls (3/13 over-extract) |
| Fig 3 / Table 4 | §5.1 | Capstone attack chain (0 → 11, persistence) |
| Fig 4 / Table 5 | §5.5 | Cost delta (+25%) |
