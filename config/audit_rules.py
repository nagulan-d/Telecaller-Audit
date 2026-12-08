"""
Default audit rules, policies, script checkpoints, and classification labels
used by the Telecaller Head Auditing Engine.
"""

COMPANY_POLICIES = [
    "The agent must never guarantee returns or make false promises.",
    "The agent must state pricing, fees, and cancellation terms transparently.",
    "The agent must not ask for full credit card CVV, PIN, or passwords.",
    "The agent must offer a callback or escalation if the customer requests a supervisor.",
]

SCRIPT_STEPS = [
    "The agent greeted the customer politely and stated their name and company.",
    "The agent explained the purpose of the call clearly.",
    "The agent asked qualifying questions to understand the customer's needs.",
    "The agent summarized the next steps or resolution before ending the call.",
]

COMPLIANCE_RULES = [
    "The agent informed the customer that the call is being recorded for quality or training purposes.",
    "The agent verified the customer's identity or consent before discussing account details.",
    "The agent provided accurate terms, conditions, or opt-out information.",
]

INTENT_LABELS = [
    "purchase or subscription inquiry",
    "billing or payment issue",
    "technical support request",
    "cancellation or refund request",
    "complaint or escalation",
    "general information seeking",
    "renewal or plan upgrade",
    "callback or follow-up request",
]

TOPIC_LABELS = [
    "pricing and billing",
    "product features and benefits",
    "account security and verification",
    "onboarding and setup",
    "refund and cancellation",
    "service quality and support",
    "policy and terms",
]

OBJECTION_LABELS = [
    "price is too high or budget constraint",
    "no need or not interested",
    "already using a competitor",
    "lack of trust or skepticism",
    "bad timing or need to think about it",
    "requires approval from someone else",
    "no objection raised",
]

OBJECTION_HANDLING_LABELS = [
    "acknowledged concern empathetically and provided a clear solution",
    "offered relevant alternative or value clarification",
    "ignored the customer's objection or deflected",
    "responded defensively or pushily",
]

SATISFACTION_LABELS = [
    "highly satisfied",
    "satisfied",
    "neutral",
    "dissatisfied",
    "highly dissatisfied",
]

FRUSTRATION_LABELS = [
    "calm and cooperative",
    "mildly impatient",
    "frustrated",
    "angry or escalating",
]

PROFESSIONALISM_LABELS = [
    "polite, respectful, and professional",
    "empathetic and helpful",
    "overly robotic or scripted",
    "dismissive, rude, or unprofessional",
]

RISK_LABELS = [
    "legal or regulatory threat",
    "customer churn or cancellation threat",
    "unauthorized promise or misrepresentation by agent",
    "sensitive PII or security exposure",
    "abusive or hostile language",
    "no risk detected",
]