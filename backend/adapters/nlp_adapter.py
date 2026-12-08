"""Adapter for existing telecaller_audit 14-point RoBERTa + DeBERTa-v3 NLP Auditor."""
from __future__ import annotations

import copy
import json
import threading
import uuid
from typing import Any, Dict, List, Optional

from backend import result_cache
from config.audit_rules import COMPANY_POLICIES, COMPLIANCE_RULES, SCRIPT_STEPS
from utils.transcript_parser import DialogueTurn, parse_transcript

_AUDITOR_LOCK = threading.Lock()
_AUDITOR_INSTANCE = None
NLP_CACHE_VERSION = 1
NLP_CACHE_MODEL = "roberta+deberta-v3-14-point"


def _get_auditor():
    global _AUDITOR_INSTANCE
    if _AUDITOR_INSTANCE is None:
        with _AUDITOR_LOCK:
            if _AUDITOR_INSTANCE is None:
                from models.auditor_engine import TelecallerAuditor
                from models.model_loader import load_audit_models

                _AUDITOR_INSTANCE = TelecallerAuditor(load_audit_models())
    return _AUDITOR_INSTANCE


def get_status() -> Dict[str, Any]:
    return {
        "id": "nlp",
        "status": "completed" if _AUDITOR_INSTANCE is not None else "idle",
        "last_run": None,
        "indicator": "RoBERTa + DeBERTa-v3 14-point auditor ready (lazy-loaded)",
        "models": ["RoBERTa (sentiment/emotion)", "DeBERTa-v3 (NLI/zero-shot)"],
    }


def _map_rule_status(raw_status: str) -> str:
    low = (raw_status or "").lower()
    if low in ("followed", "met"):
        return "followed"
    if "partial" in low or "unclear" in low:
        return "partially_followed"
    if "violation" in low or "violated" in low or "not" in low:
        return "not_followed"
    return "insufficient_evidence"


def _effective_policies(extra_policies: Optional[List[str]]) -> List[str]:
    policies = list(COMPANY_POLICIES)
    if extra_policies:
        for policy in extra_policies:
            if policy not in policies:
                policies.append(policy)
    return policies


def _result_fingerprint(transcript_text: str, policies: List[str]) -> str:
    payload = json.dumps(
        {
            "version": NLP_CACHE_VERSION,
            "transcript": transcript_text,
            "policies": policies,
            "script_steps": SCRIPT_STEPS,
            "compliance_rules": COMPLIANCE_RULES,
        },
        ensure_ascii=True,
        sort_keys=True,
        separators=(",", ":"),
    )
    return result_cache.content_fingerprint(payload.encode("utf-8"))


def _reidentify_cached_result(result: Dict[str, Any], call_id: str) -> Dict[str, Any]:
    call_result = copy.deepcopy(result)
    for collection, fallback_category in (
        ("findings", "finding"),
        ("policy_matches", "pol"),
        ("risk_findings", "risk"),
    ):
        for item in call_result.get(collection, []):
            category = item.get("category") if collection == "findings" else fallback_category
            category = category or fallback_category
            item["finding_id"] = f"{call_id}_{category}_{uuid.uuid4().hex[:6]}"
    return call_result


def seed_completed_call(
    call_data: Dict[str, Any],
    transcript_text: str,
    extra_policies: Optional[List[str]] = None,
) -> bool:
    nlp = call_data.get("nlp_intelligence", {})
    policy = call_data.get("policy_analysis", {})
    quality = call_data.get("quality_evaluation", {})
    risk = call_data.get("risk_analysis", {})
    if (
        nlp.get("status") != "completed"
        or policy.get("status") != "completed"
        or quality.get("status") != "completed"
        or risk.get("status") != "completed"
        or not isinstance(nlp.get("findings"), list)
        or not isinstance(policy.get("matches"), list)
        or not isinstance(risk.get("findings"), list)
        or not all(isinstance(item, dict) for item in nlp.get("findings", []))
        or not all(isinstance(item, dict) for item in policy.get("matches", []))
        or not all(isinstance(item, dict) for item in risk.get("findings", []))
        or not isinstance(call_data.get("call_summary"), dict)
        or not isinstance(call_data.get("performance_insights"), dict)
    ):
        return False

    policies = _effective_policies(extra_policies)
    findings = copy.deepcopy(nlp["findings"])
    policy_matches = copy.deepcopy(policy["matches"])
    risk_findings = copy.deepcopy(risk["findings"])
    quality_evaluation = copy.deepcopy(quality)
    performance_insights = copy.deepcopy(call_data["performance_insights"])
    for collection in (findings, policy_matches, risk_findings):
        for item in collection:
            item["review_status"] = "pending"
    quality_evaluation["review_status"] = "pending"
    performance_insights["review_status"] = "pending"
    result = {
        "status": "completed",
        "findings": findings,
        "policy_matches": policy_matches,
        "quality_evaluation": quality_evaluation,
        "risk_findings": risk_findings,
        "call_summary": call_data["call_summary"],
        "performance_insights": performance_insights,
        "turns": [
            {"turn_id": turn.turn_id, "speaker": turn.speaker, "text": turn.text}
            for turn in parse_transcript(transcript_text)
        ],
    }
    fingerprint = _result_fingerprint(transcript_text, policies)
    return result_cache.save_result("nlp", NLP_CACHE_MODEL, fingerprint, result)


def run_nlp_audit(
    call_id: str,
    transcript_text: str,
    extra_policies: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Run the untouched TelecallerAuditor on transcript_text and map to CallAnalysis sections."""
    turns: List[DialogueTurn] = parse_transcript(transcript_text)
    if not turns:
        return {
            "status": "failed",
            "findings": [],
            "policy_matches": [],
            "quality_evaluation": {"status": "failed", "overall": None, "criteria": [], "review_status": "pending"},
            "risk_findings": [],
            "call_summary": None,
            "performance_insights": None,
            "turns": [],
        }

    policies = _effective_policies(extra_policies)
    fingerprint = _result_fingerprint(transcript_text, policies)
    cached_result = result_cache.load_result("nlp", NLP_CACHE_MODEL, fingerprint)
    if cached_result:
        return _reidentify_cached_result(cached_result, call_id)

    auditor = _get_auditor()
    report = auditor.audit_call(
        turns=turns,
        policies=policies,
        script_steps=SCRIPT_STEPS,
        compliance_rules=COMPLIANCE_RULES,
    )

    findings: List[Dict[str, Any]] = []

    def add_finding(category: str, result: str, confidence: Optional[float], evidence: Optional[str], speaker: Optional[str] = None, explanation: Optional[str] = None):
        findings.append({
            "finding_id": f"{call_id}_{category}_{uuid.uuid4().hex[:6]}",
            "category": category,
            "result": result,
            "confidence": round(float(confidence), 4) if confidence is not None else None,
            "evidence": evidence,
            "timestamp": None,
            "speaker_id": speaker,
            "explanation": explanation,
            "review_status": "pending",
            "source": {"module": "nlp", "model": "RoBERTa+DeBERTa-v3", "version": "1.0"},
        })

    # 1. Policy detection
    policy_matches: List[Dict[str, Any]] = []
    for item in report.get("1_company_policy_rules", []):
        fid = f"{call_id}_pol_{uuid.uuid4().hex[:6]}"
        status_mapped = _map_rule_status(item.get("status", ""))
        policy_matches.append({
            "finding_id": fid,
            "document_id": "DEFAULT_POLICY",
            "document_name": "Company Policy & Audit Rules",
            "section": "Company Policy",
            "requirement": item.get("rule", ""),
            "evidence": item.get("evidence"),
            "status": status_mapped,
            "timestamp": None,
            "review_status": "pending",
        })
        add_finding("policy_detection", item.get("status", "Unknown"), item.get("confidence"), item.get("rule"), "Agent")

    # 2. Customer intent
    intent = report.get("2_customer_intent", {})
    add_finding("customer_intent", intent.get("top_label", "unknown"), intent.get("top_score"), None, "Customer")

    # 3. Sentiment
    sent = report.get("3_sentiment_analysis", {}).get("overall", {})
    add_finding("sentiment", sent.get("label", "neutral"), sent.get("score"), None)

    # 4. Customer emotion
    emo = report.get("4_customer_emotion", {})
    add_finding("customer_emotion", emo.get("top_label", "neutral"), emo.get("top_score"), None, "Customer")

    # 5. Customer satisfaction
    sat = report.get("5_customer_satisfaction", {})
    add_finding("customer_satisfaction", sat.get("top_label", "neutral"), sat.get("top_score"), None, "Customer")

    # 6. Customer frustration
    frust = report.get("6_customer_frustration", {})
    add_finding("customer_frustration", frust.get("top_label", "calm"), frust.get("top_score"), None, "Customer")

    # 7 & 8. Objections & handling
    for obj in report.get("7_8_objections_and_handling", []):
        add_finding("objection_detection", obj.get("objection", "none"), obj.get("objection_score"), obj.get("customer_text"), "Customer")
        if obj.get("handling"):
            add_finding("objection_handling", obj.get("handling", ""), obj.get("handling_score"), obj.get("agent_response"), "Agent")

    # 9. Topics
    topics = report.get("9_topic_classification", {})
    top_topics = topics.get("top_labels") or ([topics.get("top_label")] if topics.get("top_label") else [])
    for tp in top_topics:
        if tp:
            add_finding("topic", tp, topics.get("top_score"), None)

    # 10. Script adherence
    for s in report.get("10_script_adherence", []):
        add_finding("script_adherence", s.get("status", "Unknown"), s.get("confidence"), s.get("rule"), "Agent")
        policy_matches.append({
            "finding_id": f"{call_id}_scr_{uuid.uuid4().hex[:6]}",
            "document_id": "DEFAULT_SCRIPT",
            "document_name": "Expected Script Steps",
            "section": "Script Adherence",
            "requirement": s.get("rule", ""),
            "script_requirement": s.get("rule", ""),
            "evidence": s.get("evidence"),
            "status": _map_rule_status(s.get("status", "")),
            "timestamp": None,
            "review_status": "pending",
        })

    # 11. Compliance
    for c in report.get("11_compliance_detection", []):
        add_finding("compliance", c.get("status", "Unknown"), c.get("confidence"), c.get("rule"), "Agent")
        policy_matches.append({
            "finding_id": f"{call_id}_cmp_{uuid.uuid4().hex[:6]}",
            "document_id": "DEFAULT_COMPLIANCE",
            "document_name": "Compliance Rules",
            "section": "Compliance",
            "requirement": c.get("rule", ""),
            "evidence": c.get("evidence"),
            "status": _map_rule_status(c.get("status", "")),
            "timestamp": None,
            "review_status": "pending",
        })

    # 12. Contradictions
    for con in report.get("12_contradiction_detection", []):
        add_finding("contradiction", "Contradiction detected", con.get("contradiction_score"), f"{con.get('turn_a', '')} <-> {con.get('turn_b', '')}", "Agent")

    # 13. Professional language
    prof = report.get("13_professional_language", {})
    add_finding("professional_language", prof.get("top_label", "professional"), prof.get("top_score"), None, "Agent")

    # 14. Risk statements
    risk_findings: List[Dict[str, Any]] = []
    for rf in report.get("14_risk_statements", []):
        fid = f"{call_id}_risk_{uuid.uuid4().hex[:6]}"
        conf = float(rf.get("confidence", 0.5))
        sev = "critical" if conf >= 0.8 else ("high" if conf >= 0.65 else "medium")
        risk_item = {
            "finding_id": fid,
            "category": "risk_statement",
            "result": rf.get("risk_type", "risk"),
            "confidence": round(conf, 4),
            "evidence": rf.get("text"),
            "timestamp": None,
            "speaker_id": rf.get("speaker"),
            "explanation": f"Detected {rf.get('risk_type')} with confidence {conf:.2f}",
            "review_status": "pending",
            "severity": sev,
            "source": {"module": "nlp", "model": "DeBERTa-v3", "version": "1.0"},
        }
        risk_findings.append(risk_item)
        add_finding("risk_statement", rf.get("risk_type", "risk"), conf, rf.get("text"), rf.get("speaker"))

    score = report.get("audit_score", 0)
    verdict = report.get("audit_verdict", "NEEDS REVIEW")
    quality_evaluation = {
        "status": "completed",
        "overall": score,
        "rating": verdict,
        "review_status": "pending",
        "criteria": [
            {"id": "policy", "label": "Policy Adherence", "weight": 0.25, "score": 100 if all(p["status"] == "followed" for p in policy_matches if p["section"] == "Company Policy") else 65, "evidence": [], "explanation": "Evaluated via DeBERTa-v3 NLI."},
            {"id": "script", "label": "Script Adherence", "weight": 0.20, "score": 100 if all(p["status"] == "followed" for p in policy_matches if p["section"] == "Script Adherence") else 70, "evidence": [], "explanation": "Evaluated against expected script steps."},
            {"id": "compliance", "label": "Compliance", "weight": 0.25, "score": 100 if all(p["status"] == "followed" for p in policy_matches if p["section"] == "Compliance") else 60, "evidence": [], "explanation": "Evaluated against compliance rules."},
            {"id": "professionalism", "label": "Professionalism", "weight": 0.15, "score": round((prof.get("top_score") or 0.8) * 100), "evidence": [], "explanation": prof.get("top_label", "")},
            {"id": "satisfaction", "label": "Customer Satisfaction", "weight": 0.15, "score": round((sat.get("top_score") or 0.7) * 100), "evidence": [], "explanation": sat.get("top_label", "")},
        ],
    }

    call_summary = {
        "short": f"Intent: {intent.get('top_label', 'N/A')} | Verdict: {verdict} ({score}/100)",
        "detailed": f"Customer intent detected as '{intent.get('top_label', 'N/A')}' with {sat.get('top_label', 'neutral')} satisfaction and {frust.get('top_label', 'calm')} tone. Overall audit score: {score}/100 ({verdict}).",
        "customer_needs": [intent.get("top_label")] if intent.get("top_label") else [],
        "concerns": [o.get("objection") for o in report.get("7_8_objections_and_handling", []) if o.get("objection")],
        "objections": [o.get("objection") for o in report.get("7_8_objections_and_handling", []) if o.get("objection")],
        "commitments": [],
        "follow_ups": [],
        "outcome": verdict,
        "unresolved": [m["requirement"] for m in policy_matches if m["status"] == "not_followed"],
        "timeline": [],
    }

    strengths = [m["requirement"] for m in policy_matches if m["status"] == "followed"][:3]
    improvements = [m["requirement"] for m in policy_matches if m["status"] != "followed"][:3]
    performance_insights = {
        "strengths": strengths,
        "improvements": improvements,
        "recommendations": [f"Address: {imp}" for imp in improvements],
        "practice": [],
        "supervisor_notes": f"Automated 14-point audit verdict: {verdict} ({score}/100).",
        "review_status": "pending",
    }

    result = {
        "status": "completed",
        "findings": findings,
        "policy_matches": policy_matches,
        "quality_evaluation": quality_evaluation,
        "risk_findings": risk_findings,
        "call_summary": call_summary,
        "performance_insights": performance_insights,
        "turns": [{"turn_id": t.turn_id, "speaker": t.speaker, "text": t.text} for t in turns],
    }
    result_cache.save_result("nlp", NLP_CACHE_MODEL, fingerprint, result)
    return result
