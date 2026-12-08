from typing import List, Dict, Any, Tuple, Iterator
import numpy as np
import torch
import torch.nn.functional as F

from utils.transcript_parser import DialogueTurn
from config.audit_rules import (
    COMPANY_POLICIES,
    SCRIPT_STEPS,
    COMPLIANCE_RULES,
    INTENT_LABELS,
    TOPIC_LABELS,
    OBJECTION_LABELS,
    OBJECTION_HANDLING_LABELS,
    SATISFACTION_LABELS,
    FRUSTRATION_LABELS,
    PROFESSIONALISM_LABELS,
    RISK_LABELS,
)
from models.model_loader import AuditModels


class TelecallerAuditor:
    """
    Unified RoBERTa + DeBERTa Auditing Engine.

    Latency strategy:
      * premise tokenized once per unique text (not per hypothesis)
      * all label hypotheses for a text scored in one batched forward pass
      * hypothesis token ids cached within a call
      * sequence lengths capped per task
    """

    # Tune these if you want more accuracy vs. speed.
    NLI_MAX_LEN = 384      # rule / contradiction checks
    ZS_MAX_LEN = 320       # zero-shot category checks
    TURN_MAX_LEN = 128     # per-turn sentiment/emotion
    BATCH_SIZE = 16

    def __init__(self, models: AuditModels):
        self.models = models
        self._ent_idx: int | None = None
        self._con_idx: int | None = None
        self._neu_idx: int | None = None

    # ------------------------------------------------------------------
    # Core batched scorer
    # ------------------------------------------------------------------
    def _resolve_label_indices(self) -> None:
        if self._ent_idx is not None:
            return
        id2label = self.models.deberta_nli_model.config.id2label
        for idx, label in id2label.items():
            low = str(label).lower()
            if "entail" in low:
                self._ent_idx = int(idx)
            elif "contra" in low:
                self._con_idx = int(idx)
            elif "neutral" in low:
                self._neu_idx = int(idx)
        self._ent_idx = 0 if self._ent_idx is None else self._ent_idx
        self._con_idx = 2 if self._con_idx is None else self._con_idx
        if self._neu_idx is None:
            self._neu_idx = next(
                (i for i in id2label if i not in (self._ent_idx, self._con_idx)), 1
            )

    def _score_pairs(
        self,
        pairs: List[Tuple[str, str]],
        max_length: int | None = None,
        batch_size: int | None = None,
    ) -> np.ndarray:
        """Return raw model logits (n_pairs, n_labels) for (premise, hypothesis) pairs.

        transformers v5 removed ``prepare_for_model`` / ``build_inputs_with_special_tokens``,
        so we build the [CLS] premise [SEP] hypothesis [SEP] ids directly.
        """
        if not pairs:
            return np.empty((0, 3), dtype=np.float32)

        max_length = max_length or self.NLI_MAX_LEN
        batch_size = batch_size or self.BATCH_SIZE
        tokenizer = self.models.deberta_nli_tokenizer
        model = self.models.deberta_nli_model
        device = self.models.torch_device

        cls_id = tokenizer.cls_token_id
        sep_id = tokenizer.sep_token_id
        if sep_id is None:
            sep_id = tokenizer.eos_token_id
        pad_id = tokenizer.pad_token_id if tokenizer.pad_token_id is not None else 0

        # [CLS] + premise + [SEP] + hypothesis + [SEP]
        n_special = 2 + (1 if cls_id is not None else 0)
        budget = max(8, max_length - n_special)

        prem_cache: Dict[str, List[int]] = {}
        hyp_cache: Dict[str, List[int]] = {}

        def _ids(text: str, cache: Dict[str, List[int]], cap: int) -> List[int]:
            cached = cache.get(text)
            if cached is None:
                cached = tokenizer(
                    text or " ",
                    add_special_tokens=False,
                    truncation=True,
                    max_length=cap,
                )["input_ids"]
                if len(cache) < 2048:
                    cache[text] = cached
            return cached

        all_ids: List[List[int]] = []
        for premise, hypothesis in pairs:
            p_ids = _ids(premise, prem_cache, budget)
            h_ids = _ids(hypothesis, hyp_cache, max(8, budget // 2))

            # keep hypothesis <= half the budget, give the rest to the premise
            h = h_ids[: max(1, budget // 2)]
            p = p_ids[: max(1, budget - len(h))]

            ids: List[int] = []
            if cls_id is not None:
                ids.append(int(cls_id))
            ids.extend(int(i) for i in p)
            if sep_id is not None:
                ids.append(int(sep_id))
            ids.extend(int(i) for i in h)
            if sep_id is not None:
                ids.append(int(sep_id))
            all_ids.append(ids[:max_length])

        chunks: List[np.ndarray] = []
        for start in range(0, len(all_ids), batch_size):
            chunk = all_ids[start : start + batch_size]
            width = max(len(ids) for ids in chunk)

            input_ids = torch.full((len(chunk), width), pad_id, dtype=torch.long)
            attention_mask = torch.zeros((len(chunk), width), dtype=torch.long)
            for i, ids in enumerate(chunk):
                input_ids[i, : len(ids)] = torch.tensor(ids, dtype=torch.long)
                attention_mask[i, : len(ids)] = 1

            input_ids = input_ids.to(device)
            attention_mask = attention_mask.to(device)

            with torch.inference_mode():
                logits = model(
                    input_ids=input_ids,
                    attention_mask=attention_mask,
                ).logits
            chunks.append(logits.float().cpu().numpy())

        return np.concatenate(chunks, axis=0)

    @staticmethod
    def _softmax_rows(x: np.ndarray) -> np.ndarray:
        if x.size == 0:
            return x
        x = x - x.max(axis=1, keepdims=True)
        e = np.exp(x)
        return e / e.sum(axis=1, keepdims=True)

    # ------------------------------------------------------------------
    # NLI
    # ------------------------------------------------------------------
    def _nli_batch(
        self,
        pairs: List[Tuple[str, str]],
        batch_size: int | None = None,
        max_length: int | None = None,
    ) -> List[Dict[str, float]]:
        if not pairs:
            return []
        self._resolve_label_indices()
        logits = self._score_pairs(pairs, max_length=max_length, batch_size=batch_size)
        probs = self._softmax_rows(logits)
        e, c, n = self._ent_idx, self._con_idx, self._neu_idx
        return [
            {
                "entailment": round(float(row[e]), 4),
                "contradiction": round(float(row[c]), 4),
                "neutral": round(float(row[n]), 4),
            }
            for row in probs
        ]

    def _nli_scores(self, premise: str, hypothesis: str) -> Dict[str, float]:
        return self._nli_batch([(premise, hypothesis)])[0]

    # ------------------------------------------------------------------
    # Zero-shot (custom, batched, premise-tokenized-once)
    # ------------------------------------------------------------------
    def _zeroshot_many(
        self,
        targets: List[Dict[str, Any]],
        max_length: int | None = None,
        batch_size: int | None = None,
    ) -> List[Dict[str, Any]]:
        """
        targets = [{
            "text": str,
            "labels": List[str],
            "template": "This text is about {}.",
            "multi_label": bool,
        }, ...]
        Each target gets its own softmax (or sigmoid if multi_label) group.
        """
        if not targets:
            return []
        self._resolve_label_indices()
        max_length = max_length or self.ZS_MAX_LEN

        pairs: List[Tuple[str, str]] = []
        spans: List[int] = []
        for t in targets:
            text = t.get("text") or " "
            template = t.get("template", "This text is about {}.")
            labels = t["labels"]
            spans.append(len(labels))
            pairs.extend((text, template.format(lbl)) for lbl in labels)

        logits = self._score_pairs(pairs, max_length=max_length, batch_size=batch_size)
        ent_logits = logits[:, self._ent_idx]

        results: List[Dict[str, Any]] = []
        offset = 0
        for target, count in zip(targets, spans):
            scores_raw = ent_logits[offset : offset + count].astype(np.float64)
            offset += count

            if target.get("multi_label"):
                scores = 1.0 / (1.0 + np.exp(-scores_raw))
            else:
                scores = self._softmax_rows(scores_raw.reshape(1, -1))[0]

            labels = target["labels"]
            best = int(np.argmax(scores))
            results.append(
                {
                    "top_label": labels[best],
                    "top_score": round(float(scores[best]), 4),
                    "scores": {
                        lbl: round(float(sc), 4) for lbl, sc in zip(labels, scores)
                    },
                }
            )
        return results

    def _zero_shot(
        self,
        text: str,
        labels: List[str],
        hypothesis_template: str = "This text is about {}.",
        multi_label: bool = False,
    ) -> Dict[str, Any]:
        if not text.strip():
            return {"top_label": "N/A", "top_score": 0.0, "scores": {}}
        return self._zeroshot_many(
            [
                {
                    "text": text,
                    "labels": labels,
                    "template": hypothesis_template,
                    "multi_label": multi_label,
                }
            ]
        )[0]

    def _zero_shot_batch(
        self,
        texts: List[str],
        labels: List[str],
        hypothesis_template: str = "This text is about {}.",
        multi_label: bool = False,
        batch_size: int = 16,
    ) -> List[Dict[str, Any]]:
        if not texts:
            return []
        targets = [
            {
                "text": t if t.strip() else " ",
                "labels": labels,
                "template": hypothesis_template,
                "multi_label": multi_label,
            }
            for t in texts
        ]
        return self._zeroshot_many(targets, batch_size=batch_size)

    # ------------------------------------------------------------------
    # RoBERTa utilities
    # ------------------------------------------------------------------
    def _roberta_sentiment(self, text: str) -> Dict[str, Any]:
        if not text.strip():
            return {"label": "neutral", "score": 0.0}
        res = self.models.roberta_sentiment(text[:1500], truncation=True, max_length=512)[0]
        return {"label": res["label"].lower(), "score": round(float(res["score"]), 4)}

    def _roberta_emotion(self, text: str) -> Dict[str, Any]:
        if not text.strip():
            return {"top_emotion": "neutral", "score": 0.0, "all_emotions": {}}
        res = self.models.roberta_emotion(text[:1500], truncation=True, max_length=512)[0]
        sorted_res = sorted(res, key=lambda x: x["score"], reverse=True)
        return {
            "top_emotion": sorted_res[0]["label"].lower(),
            "score": round(float(sorted_res[0]["score"]), 4),
            "all_emotions": {
                item["label"].lower(): round(float(item["score"]), 4) for item in sorted_res
            },
        }

    # ------------------------------------------------------------------
    # Rule checks
    # ------------------------------------------------------------------
    @staticmethod
    def _status_from_nli(nli: Dict[str, float], mode: str) -> str:
        if mode == "policy":
            if nli["contradiction"] >= 0.45:
                return "Violation Risk"
            if nli["entailment"] >= 0.45:
                return "Followed"
            return "Not Clearly Addressed"
        if nli["entailment"] >= 0.50:
            return "Met"
        if nli["contradiction"] >= 0.45:
            return "Violated"
        return "Missing / Unclear"

    def _nli_results(
        self, rules: List[str], scores: List[Dict[str, float]], mode: str
    ) -> List[Dict[str, Any]]:
        return [
            {
                "rule": rule,
                "status": self._status_from_nli(nli, mode),
                "entailment": nli["entailment"],
                "contradiction": nli["contradiction"],
            }
            for rule, nli in zip(rules, scores)
        ]

    def _check_nli_rules(
        self, premise_text: str, rules: List[str], mode: str = "adherence"
    ) -> List[Dict[str, Any]]:
        if not premise_text.strip() or not rules:
            return []
        premise = premise_text[:1800]
        scores = self._nli_batch([(premise, r) for r in rules])
        return self._nli_results(rules, scores, mode)

    # ------------------------------------------------------------------
    # Contradictions
    # ------------------------------------------------------------------
    def _detect_contradictions(self, turns: List[DialogueTurn]) -> List[Dict[str, Any]]:
        contradictions: List[Dict[str, Any]] = []
        agent_turns = [t for t in turns if t.speaker == "Agent"]

        # 1. Agent self-contradictions (window of 3 turns)
        agent_pairs, agent_meta = [], []
        for i in range(len(agent_turns)):
            for j in range(i + 1, min(i + 4, len(agent_turns))):
                a, b = agent_turns[i], agent_turns[j]
                if len(a.text.split()) < 6 or len(b.text.split()) < 6:
                    continue
                agent_pairs.append((a.text, b.text))
                agent_meta.append((a, b))

        for (a, b), nli in zip(agent_meta, self._nli_batch(agent_pairs)):
            if nli["contradiction"] >= 0.55:
                contradictions.append(
                    {
                        "type": "Agent Self-Contradiction",
                        "turn_a": f"Turn {a.turn_id} (Agent)",
                        "statement_a": a.text,
                        "turn_b": f"Turn {b.turn_id} (Agent)",
                        "statement_b": b.text,
                        "contradiction_score": nli["contradiction"],
                    }
                )

        # 2. Cross-speaker disagreements (adjacent turns)
        adj_pairs, adj_meta = [], []
        for idx in range(len(turns) - 1):
            t1, t2 = turns[idx], turns[idx + 1]
            if t1.speaker != t2.speaker and t1.speaker != "Unknown" and t2.speaker != "Unknown":
                adj_pairs.append((t1.text, t2.text))
                adj_meta.append((t1, t2))

        for (t1, t2), nli in zip(adj_meta, self._nli_batch(adj_pairs)):
            if nli["contradiction"] >= 0.65:
                contradictions.append(
                    {
                        "type": "Agent-Customer Disagreement",
                        "turn_a": f"Turn {t1.turn_id} ({t1.speaker})",
                        "statement_a": t1.text,
                        "turn_b": f"Turn {t2.turn_id} ({t2.speaker})",
                        "statement_b": t2.text,
                        "contradiction_score": nli["contradiction"],
                    }
                )

        return contradictions

    # ------------------------------------------------------------------
    # Objections
    # ------------------------------------------------------------------
    def _analyze_objections_and_handling(
        self, turns: List[DialogueTurn]
    ) -> List[Dict[str, Any]]:
        customer_turns = [
            (i, t) for i, t in enumerate(turns)
            if t.speaker == "Customer" and t.text.strip()
        ]
        if not customer_turns:
            return []

        obj_results = self._zero_shot_batch(
            [t.text for _, t in customer_turns],
            OBJECTION_LABELS,
            hypothesis_template="The customer's objection is: {}.",
        )

        flagged = []
        handling_inputs = []
        for (idx, turn), obj in zip(customer_turns, obj_results):
            if obj["top_label"] != "no objection raised" and obj["top_score"] >= 0.35:
                next_agent_text = ""
                next_agent_turn_id = None
                for nxt in turns[idx + 1 :]:
                    if nxt.speaker == "Agent":
                        next_agent_text = nxt.text
                        next_agent_turn_id = nxt.turn_id
                        break
                flagged.append((turn, obj, next_agent_turn_id, next_agent_text))
                if next_agent_text:
                    handling_inputs.append(
                        f"Customer: {turn.text} | Agent: {next_agent_text}"
                    )

        handling_results = self._zero_shot_batch(
            handling_inputs,
            OBJECTION_HANDLING_LABELS,
            hypothesis_template="In response to the customer, the agent {}.",
        )

        findings = []
        handling_iter = iter(handling_results)
        for turn, obj, next_agent_turn_id, next_agent_text in flagged:
            if next_agent_text:
                h = next(handling_iter)
                handling_label = h["top_label"]
                handling_score = h["top_score"]
            else:
                handling_label = "No agent follow-up found"
                handling_score = 0.0

            findings.append(
                {
                    "customer_turn": turn.turn_id,
                    "customer_text": turn.text,
                    "objection_type": obj["top_label"],
                    "objection_confidence": obj["top_score"],
                    "agent_turn": next_agent_turn_id,
                    "agent_response": next_agent_text,
                    "handling_assessment": handling_label,
                    "handling_confidence": handling_score,
                }
            )
        return findings

    # ------------------------------------------------------------------
    # Per-turn analysis
    # ------------------------------------------------------------------
    def _build_turn_analysis(self, turns: List[DialogueTurn]) -> List[Dict[str, Any]]:
        if not turns:
            return []
        texts = [t.text[:512] if t.text.strip() else "neutral" for t in turns]
        sents = self.models.roberta_sentiment(
            texts, batch_size=32, truncation=True, max_length=self.TURN_MAX_LEN
        )
        emos = self.models.roberta_emotion(
            texts, batch_size=32, truncation=True, max_length=self.TURN_MAX_LEN
        )

        rows = []
        for t, s, e in zip(turns, sents, emos):
            top = max(e, key=lambda x: x["score"])
            rows.append(
                {
                    "turn_id": t.turn_id,
                    "speaker": t.speaker,
                    "text": t.text,
                    "sentiment": s["label"].lower(),
                    "sentiment_score": round(float(s["score"]), 4),
                    "emotion": top["label"].lower(),
                    "emotion_score": round(float(top["score"]), 4),
                }
            )
        return rows

    # ------------------------------------------------------------------
    # Streamed audit
    # ------------------------------------------------------------------
    def audit_call_stream(
        self,
        turns: List[DialogueTurn],
        policies: List[str] = None,
        script_steps: List[str] = None,
        compliance_rules: List[str] = None,
    ) -> Iterator[Tuple[str, Any]]:
        policies = policies or COMPANY_POLICIES
        script_steps = script_steps or SCRIPT_STEPS
        compliance_rules = compliance_rules or COMPLIANCE_RULES

        full_text = "\n".join(f"{t.speaker}: {t.text}" for t in turns)
        agent_text = " ".join(t.text for t in turns if t.speaker == "Agent")
        customer_text = " ".join(t.text for t in turns if t.speaker == "Customer")
        if not customer_text.strip():
            customer_text = full_text
        if not agent_text.strip():
            agent_text = full_text
        agent_premise = agent_text[:1800]

        # ================= PHASE 1: RoBERTa =================
        yield "_stage", "Loading RoBERTa (sentiment & emotion)..."
        self.models.warm_roberta()

        yield "_stage", "Analysing sentiment & emotion..."
        yield "3_sentiment_analysis", {
            "overall": self._roberta_sentiment(full_text),
            "customer": self._roberta_sentiment(customer_text),
            "agent": self._roberta_sentiment(agent_text),
        }
        yield "4_customer_emotion", self._roberta_emotion(customer_text)
        yield "turn_analysis", self._build_turn_analysis(turns)

        # ================= PHASE 2: DeBERTa =================
        yield "_stage", "Loading DeBERTa-v3 (first run downloads weights)..."
        self.models.warm_deberta()

        # --- One batched pass: intent + satisfaction + frustration + topic ---
        yield "_stage", "Detecting customer intent, satisfaction, frustration & topic..."
        cust_targets = [
            {
                "key": "2_customer_intent",
                "text": customer_text,
                "labels": INTENT_LABELS,
                "template": "The customer's primary intent is {}.",
                "multi_label": False,
            },
            {
                "key": "5_customer_satisfaction",
                "text": customer_text,
                "labels": SATISFACTION_LABELS,
                "template": "Overall, the customer feels {}.",
                "multi_label": False,
            },
            {
                "key": "6_customer_frustration",
                "text": customer_text,
                "labels": FRUSTRATION_LABELS,
                "template": "The customer's tone is {}.",
                "multi_label": False,
            },
            {
                "key": "9_topic_classification",
                "text": full_text,
                "labels": TOPIC_LABELS,
                "template": "The main topic of this conversation is {}.",
                "multi_label": True,
            },
        ]
        cust_res = self._zeroshot_many(cust_targets)
        for target, result in zip(cust_targets, cust_res):
            yield target["key"], result
        customer_satisfaction = cust_res[1]

        # --- One batched pass: all policy + script + compliance rules ---
        yield "_stage", "Checking policy, script & compliance rules..."
        rule_specs = [
            ("1_company_policy_rules", policies, "policy"),
            ("10_script_adherence", script_steps, "adherence"),
            ("11_compliance_detection", compliance_rules, "adherence"),
        ]
        rule_pairs = [(agent_premise, rule) for _, rules, _ in rule_specs for rule in rules]
        rule_nli = self._nli_batch(rule_pairs)

        offset = 0
        policy_results = script_adherence = compliance_results = []
        for key, rules, mode in rule_specs:
            chunk = rule_nli[offset : offset + len(rules)]
            offset += len(rules)
            results = self._nli_results(rules, chunk, mode)
            if key == "1_company_policy_rules":
                policy_results = results
            elif key == "10_script_adherence":
                script_adherence = results
            else:
                compliance_results = results
            yield key, results

        # --- Objections ---
        yield "_stage", "Analysing objections & handling..."
        yield "7_8_objections_and_handling", self._analyze_objections_and_handling(turns)

        # --- Contradictions ---
        yield "_stage", "Detecting contradictions..."
        contradictions = self._detect_contradictions(turns)
        yield "12_contradiction_detection", contradictions

        # --- One batched pass: professionalism + every risk turn ---
        yield "_stage", "Assessing professionalism & risk statements..."
        risk_turns = [t for t in turns if len(t.text.split()) >= 4]
        prof_target = {
            "text": agent_text,
            "labels": PROFESSIONALISM_LABELS,
            "template": "The agent's language is {}.",
            "multi_label": False,
        }
        risk_targets = [
            {
                "text": t.text,
                "labels": RISK_LABELS,
                "template": "This statement contains {}.",
                "multi_label": False,
            }
            for t in risk_turns
        ]
        misc_res = self._zeroshot_many([prof_target] + risk_targets)

        professional_language = misc_res[0]
        yield "13_professional_language", professional_language

        risk_flags = []
        for t, r in zip(risk_turns, misc_res[1:]):
            if r["top_label"] != "no risk detected" and r["top_score"] >= 0.45:
                risk_flags.append(
                    {
                        "turn_id": t.turn_id,
                        "speaker": t.speaker,
                        "text": t.text,
                        "risk_type": r["top_label"],
                        "confidence": r["top_score"],
                    }
                )
        yield "14_risk_statements", risk_flags

        # ================= FINAL =================
        audit_score = self._compute_audit_score(
            policy_results=policy_results,
            script_adherence=script_adherence,
            compliance_results=compliance_results,
            contradictions=contradictions,
            professional_language=professional_language,
            customer_satisfaction=customer_satisfaction,
            risk_flags=risk_flags,
        )
        yield "audit_score", audit_score
        yield "audit_verdict", (
            "PASS" if audit_score >= 75 else ("NEEDS REVIEW" if audit_score >= 50 else "ESCALATE")
        )

    def audit_call(
        self,
        turns: List[DialogueTurn],
        policies: List[str] = None,
        script_steps: List[str] = None,
        compliance_rules: List[str] = None,
    ) -> Dict[str, Any]:
        report: Dict[str, Any] = {}
        for key, value in self.audit_call_stream(turns, policies, script_steps, compliance_rules):
            if not key.startswith("_"):
                report[key] = value
        return report

    @staticmethod
    def _compute_audit_score(
        policy_results: List[Dict[str, Any]],
        script_adherence: List[Dict[str, Any]],
        compliance_results: List[Dict[str, Any]],
        contradictions: List[Dict[str, Any]],
        professional_language: Dict[str, Any],
        customer_satisfaction: Dict[str, Any],
        risk_flags: List[Dict[str, Any]],
    ) -> int:
        score = 100

        for p in policy_results:
            if p["status"] == "Violation Risk":
                score -= 15

        for c in compliance_results:
            if c["status"] == "Violated":
                score -= 15
            elif c["status"] == "Missing / Unclear":
                score -= 5

        for s in script_adherence:
            if s["status"] != "Met":
                score -= 4

        score -= min(len(contradictions) * 10, 20)

        prof_label = professional_language.get("top_label", "")
        if "dismissive" in prof_label or "rude" in prof_label:
            score -= 20
        elif "robotic" in prof_label:
            score -= 5

        sat_label = customer_satisfaction.get("top_label", "")
        if "highly dissatisfied" in sat_label:
            score -= 12
        elif "dissatisfied" in sat_label:
            score -= 6

        score -= min(len(risk_flags) * 10, 25)

        return max(0, min(100, score))