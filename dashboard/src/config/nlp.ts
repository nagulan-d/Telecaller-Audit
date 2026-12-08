export interface NlpCapability { id: string; label: string; description: string }
// The 14 capabilities of the combined NLP layer. They share one pipeline but are reported separately.
export const NLP_CAPABILITIES: NlpCapability[] = [
  { id: 'policy_detection', label: 'Company Policy & Rules Detection', description: 'Statements that touch company policies or rules.' },
  { id: 'customer_intent', label: 'Customer Intent', description: 'What the customer is trying to achieve.' },
  { id: 'sentiment', label: 'Sentiment', description: 'Polarity of the words used.' },
  { id: 'customer_emotion', label: 'Customer Emotion', description: 'Possible emotion expressed in text (not a proven state).' },
  { id: 'customer_satisfaction', label: 'Customer Satisfaction', description: 'Estimated satisfaction with the interaction.' },
  { id: 'customer_frustration', label: 'Customer Frustration', description: 'Signals of frustration, kept separate from sentiment.' },
  { id: 'objection_detection', label: 'Objection Detection', description: 'Objections raised by the customer.' },
  { id: 'objection_handling', label: 'Objection Handling', description: 'How the telecaller responded to each objection.' },
  { id: 'topic', label: 'Topic Classification', description: 'Topics discussed in the call.' },
  { id: 'script_adherence', label: 'Script Adherence', description: 'Whether required script elements were delivered.' },
  { id: 'compliance', label: 'Compliance Detection', description: 'Regulatory / policy compliance, separate from script adherence.' },
  { id: 'contradiction', label: 'Contradiction Detection', description: 'Statements that conflict with each other or with policy.' },
  { id: 'professional_language', label: 'Professional Language', description: 'Tone and professionalism of language.' },
  { id: 'risk_statement', label: 'Risk-Related Statements', description: 'Statements that may need risk review.' },
]
