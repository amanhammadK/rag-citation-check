const CATEGORIES = {
    billing: { keywords: ["refund", "charge", "payment", "invoice", "subscription", "cancel", "billing", "price", "cost", "money", "credit", "debit", "overcharge", "double charge", "prorate", "upgrade", "downgrade", "plan", "tier"], weight: 1.0 },
    technical: { keywords: ["bug", "error", "crash", "broken", "not working", "fail", "issue", "glitch", "freeze", "slow", "timeout", "404", "500", "exception", "stacktrace", "regression", "api", "integration", "webhook", "hook"], weight: 1.0 },
    account: { keywords: ["password", "login", "account", "access", "locked", "verify", "email", "profile", "settings", "mfa", "2fa", "sso", "permission", "role", "admin", "user"], weight: 1.0 },
    feature_request: { keywords: ["feature", "add", "suggest", "wish", "would be nice", "request", "improvement", "enhancement", "roadmap", "integrate", "support for", "addition"], weight: 1.0 },
    onboarding: { keywords: ["getting started", "setup", "install", "configure", "documentation", "guide", "tutorial", "help me", "how do i", "how to", "new to", "first time", "onboard"], weight: 1.0 },
    general: { keywords: [], weight: 0.5 }
};

const URGENCY_SIGNALS = {
    critical: { keywords: ["urgent", "asap", "emergency", "down", "outage", "production", "critical", "blocking", "cannot access", "all users", "security breach", "data loss", "data leak", "compromised"], weight: 1.5 },
    high: { keywords: ["broken", "not working", "error", "crash", "lost data", "refund", "angry", "terrible", "worst", "furious", "unacceptable", "fuming", "livid", "disgusted"], weight: 1.2 },
    medium: { keywords: ["issue", "problem", "help", "stuck", "confused", "frustrated", "annoyed", "bothered"], weight: 1.0 },
    low: { keywords: ["question", "wondering", "curious", "suggestion", "when", "how", "possible", "fyi", "feedback"], weight: 0.7 }
};

function scoreCategory(text) {
    const lower = text.toLowerCase();
    let best = { category: "general", score: 0 };
    for (const [cat, config] of Object.entries(CATEGORIES)) {
        if (cat === "general") continue;
        const hits = config.keywords.filter(k => lower.includes(k)).length;
        const score = hits * config.weight;
        if (score > best.score) best = { category: cat, score };
    }
    return best.category;
}

function scoreUrgency(text) {
    const lower = text.toLowerCase();
    let maxWeight = 0;
    let urgency = "low";
    for (const [level, config] of Object.entries(URGENCY_SIGNALS)) {
        const hits = config.keywords.filter(k => lower.includes(k));
        const weight = hits.length * config.weight;
        if (weight > maxWeight) {
            maxWeight = weight;
            urgency = level;
        }
    }
    return urgency;
}

function scoreSentiment(text) {
    const lower = text.toLowerCase();
    const positive = ["thank", "thanks", "love", "great", "amazing", "awesome", "perfect", "excellent", "happy", "wonderful", "best", "appreciate", "helpful", "impressed", "pleased"];
    const negative = ["angry", "terrible", "worst", "hate", "broken", "furious", "unacceptable", "disgusted", "awful", "horrible", "frustrated", "annoyed", "fuming", "livid", "outraged"];
    const frustrated = ["frustrated", "stuck", "annoyed", "confused", "lost", "help", "bothered", "confounded"];

    const posHits = positive.filter(k => lower.includes(k)).length;
    const negHits = negative.filter(k => lower.includes(k)).length;
    const frustHits = frustrated.filter(k => lower.includes(k)).length;

    if (negHits > posHits) return { sentiment: "negative", confidence: Math.min(0.5 + negHits * 0.15, 0.95) };
    if (frustHits > 0 && posHits === 0) return { sentiment: "frustrated", confidence: Math.min(0.4 + frustHits * 0.15, 0.85) };
    if (posHits > negHits) return { sentiment: "positive", confidence: Math.min(0.5 + posHits * 0.15, 0.95) };
    return { sentiment: "neutral", confidence: 0.6 };
}

export function triageTicket(ticketText) {
    const category = scoreCategory(ticketText);
    const urgency = scoreUrgency(ticketText);
    const { sentiment, confidence } = scoreSentiment(ticketText);

    return { category, urgency, sentiment, confidence };
}

const CONVERSATION_HISTORY = [];

function trackConversationTurn(ticketId, message, triage) {
    const turn = { ticketId, message, triage, timestamp: Date.now() };
    CONVERSATION_HISTORY.push(turn);

    const ticketHistory = CONVERSATION_HISTORY.filter(t => t.ticketId === ticketId);
    return ticketHistory;
}

function detectEscalation(ticketHistory) {
    if (ticketHistory.length <= 1) {
        return { escalated: false, reasons: [], riskScore: 0 };
    }

    const reasons = [];
    let riskScore = 0;

    const negativeCount = ticketHistory.filter(t => t.triage.sentiment === "negative").length;
    const frustratedCount = ticketHistory.filter(t => t.triage.sentiment === "frustrated").length;
    if (negativeCount >= 2) {
        reasons.push(`Repeated negative sentiment (${negativeCount} times)`);
        riskScore += negativeCount * 0.2;
    }
    if (frustratedCount >= 2) {
        reasons.push(`Persistent frustration (${frustratedCount} times)`);
        riskScore += frustratedCount * 0.15;
    }

    const urgencyCounts = {};
    for (const t of ticketHistory) {
        urgencyCounts[t.triage.urgency] = (urgencyCounts[t.triage.urgency] || 0) + 1;
    }
    if (urgencyCounts.critical >= 2 || urgencyCounts.high >= 3) {
        reasons.push("Repeated high/critical urgency signals");
        riskScore += 0.3;
    }

    const allText = ticketHistory.map(t => t.message.toLowerCase()).join(" ");
    const escalationKeywords = [
        "legal", "lawyer", "attorney", "sue", "lawsuit", "threat", "report", "bbb", "trustpilot",
        "social media", "twitter", "public", "viral", "media", "news", "cancel subscription",
        "demand", "manager", "supervisor", "escalate", "ceo", "executive"
    ];
    const escalationHits = escalationKeywords.filter(k => allText.includes(k));
    if (escalationHits.length > 0) {
        reasons.push(`Escalation keywords detected: ${escalationHits.join(", ")}`);
        riskScore += escalationHits.length * 0.25;
    }

    if (ticketHistory.length >= 4) {
        reasons.push(`Extended conversation (${ticketHistory.length} turns) without resolution`);
        riskScore += 0.1;
    }

    const timeSpan = ticketHistory[ticketHistory.length - 1].timestamp - ticketHistory[0].timestamp;
    if (timeSpan < 60000 && ticketHistory.length >= 3) {
        reasons.push("Rapid-fire messages indicate high urgency/frustration");
        riskScore += 0.2;
    }

    return {
        escalated: riskScore >= 0.5,
        reasons: reasons.slice(0, 5),
        riskScore: Math.min(1.0, riskScore),
    };
}

function scoreResponseQuality(response, ticketText, category) {
    let completeness = 0;
    let toneAppropriateness = 0;
    let actionability = 0;

    if (response.length > 50) completeness += 0.3;
    if (response.length > 150) completeness += 0.3;
    if (response.length > 300) completeness += 0.2;

    const lower = response.toLowerCase();
    const ticketLower = ticketText.toLowerCase();

    const categoryTerms = Object.keys(CATEGORIES).filter(c => c !== "general");
    for (const term of categoryTerms) {
        if (CATEGORIES[term].keywords.some(k => lower.includes(k))) {
            completeness += 0.2;
            break;
        }
    }

    const empatheticPhrases = ["understand", "sorry", "apologize", "appreciate", "thank you", "help", "assist", "resolve"];
    const empatheticHits = empatheticPhrases.filter(p => lower.includes(p)).length;
    toneAppropriateness = Math.min(1, empatheticHits * 0.2);

    const actionPhrases = ["please", "could you", "can you", "will", "let me", "i'll", "we'll", "steps", "solution", "fix", "resolve", "update"];
    const actionHits = actionPhrases.filter(p => lower.includes(p)).length;
    actionability = Math.min(1, actionHits * 0.15);

    const questionCount = (response.match(/\?/g) || []).length;
    if (questionCount >= 1 && questionCount <= 3) actionability += 0.1;

    const overall = (completeness * 0.35 + toneAppropriateness * 0.35 + actionability * 0.3);
    const grade = overall > 0.8 ? "A" : overall > 0.6 ? "B" : overall > 0.4 ? "C" : "D";

    return {
        score: Math.round(overall * 100),
        grade,
        completeness: Math.round(completeness * 100),
        tone_appropriateness: Math.round(toneAppropriateness * 100),
        actionability: Math.round(actionability * 100),
    };
}

function predictResolution(category, sentiment, urgency, escalationRisk) {
    let likelihood = 0.7;

    const categoryModifiers = {
        billing: -0.1,
        technical: 0.0,
        account: 0.1,
        feature_request: -0.05,
        onboarding: 0.15,
        general: 0.1,
    };
    likelihood += categoryModifiers[category] || 0;

    const sentimentModifiers = { positive: 0.15, neutral: 0, frustrated: -0.1, negative: -0.2 };
    likelihood += sentimentModifiers[sentiment] || 0;

    const urgencyModifiers = { critical: -0.15, high: -0.1, medium: 0, low: 0.05 };
    likelihood += urgencyModifiers[urgency] || 0;

    likelihood -= escalationRisk * 0.3;

    likelihood = Math.max(0.05, Math.min(0.95, likelihood));

    let estimatedTurns;
    if (likelihood > 0.8) estimatedTurns = 1;
    else if (likelihood > 0.6) estimatedTurns = 2;
    else if (likelihood > 0.4) estimatedTurns = 3;
    else estimatedTurns = 4;

    return {
        likelihood: Math.round(likelihood * 100) / 100,
        estimated_turns_to_resolve: estimatedTurns,
        factors: [
            `Category: ${category}`,
            `Sentiment: ${sentiment}`,
            `Urgency: ${urgency}`,
            `Escalation risk: ${Math.round(escalationRisk * 100)}%`,
        ],
    };
}

const KB_PATTERNS = [
    {
        category: "billing",
        patterns: [
            { issue: /refund|money back/i, solution: "Process refund per policy. Check purchase date (30-day window). Escalate to billing team if outside window." },
            { issue: /cancel.*subscription|unsubscribe/i, solution: "Offer to cancel with retention offer. Provide data export before cancellation. Confirm cancellation via email." },
            { issue: /overcharg|double.*charge|wrong.*amount/i, solution: "Verify billing records. Process adjustment if confirmed. Offer credit or refund as appropriate." },
            { issue: /invoice|receipt|billing.*statement/i, solution: "Provide invoice link from billing portal. Offer to resend via email. Verify billing email is correct." },
        ]
    },
    {
        category: "technical",
        patterns: [
            { issue: /crash|error.*500|internal.*server/i, solution: "Collect error details (stack trace, browser, OS). Check status page for known issues. File bug report with reproduction steps." },
            { issue: /slow|performance|timeout|latency/i, solution: "Check system status. Collect performance metrics. Recommend clearing cache, trying different network. Escalate if persistent." },
            { issue: /integration|api|webhook|hook/i, solution: "Verify API credentials and permissions. Check rate limits. Review webhook logs. Provide debugging steps from docs." },
        ]
    },
    {
        category: "account",
        patterns: [
            { issue: /password|reset.*password|forgot.*password/i, solution: "Send password reset link. Verify email on file. Check for failed login attempts. Recommend 2FA." },
            { issue: /locked|suspended|disabled/i, solution: "Check for security flags. Verify identity. Review account activity. Unlock if no security concerns." },
            { issue: /permission|access|role|admin/i, solution: "Verify current role. Check org permissions. Request admin approval if needed. Document access request." },
        ]
    },
    {
        category: "onboarding",
        patterns: [
            { issue: /getting.?started|first.?time|new.*user/i, solution: "Provide getting started guide. Link to quickstart tutorial. Offer 15-min onboarding call. Send welcome checklist." },
            { issue: /setup|install|configure|config/i, solution: "Link to installation docs. Provide environment requirements. Offer screen-share for setup assistance." },
        ]
    }
];

function matchKnowledgeBase(text, category) {
    const matches = [];

    for (const kbCategory of KB_PATTERNS) {
        for (const pattern of kbCategory.patterns) {
            if (pattern.issue.test(text)) {
                matches.push({
                    category: kbCategory.category,
                    matched_pattern: pattern.issue.source,
                    suggested_solution: pattern.solution,
                    confidence: 0.85,
                });
            }
        }
    }

    const categoryMatches = KB_PATTERNS.find(kb => kb.category === category);
    if (categoryMatches) {
        for (const pattern of categoryMatches.patterns) {
            if (!matches.some(m => m.matched_pattern === pattern.issue.source)) {
                matches.push({
                    category: categoryMatches.category,
                    matched_pattern: pattern.issue.source,
                    suggested_solution: pattern.solution,
                    confidence: 0.5,
                });
            }
        }
    }

    return matches.sort((a, b) => b.confidence - a.confidence).slice(0, 3);
}

const RESPONSE_TEMPLATES = {
    billing: {
        positive: "Thank you for reaching out! We'd be happy to help with your billing question. Could you provide your account email so we can look into this?",
        negative: "We're sorry to hear about this billing issue. We understand how important this is and will prioritize reviewing your account. A billing specialist will follow up shortly.",
        frustrated: "We understand your frustration with the billing issue. Let us look into this right away. Could you share your order number or account email?",
        neutral: "Thanks for contacting us about your billing question. Could you provide more details about the specific charge or invoice you're asking about?"
    },
    technical: {
        positive: "Thanks for reporting this! We'll investigate the technical issue. Could you share the steps to reproduce and your environment (browser, OS, app version)?",
        negative: "We sincerely apologize for this technical issue. This is being escalated to our engineering team as a priority. We'll keep you updated on the resolution.",
        frustrated: "We understand how frustrating technical issues can be. Let's get this sorted â€” could you provide any error messages or screenshots?",
        neutral: "Thank you for bringing this to our attention. Could you provide more details about what you're experiencing, including any error messages?"
    },
    account: {
        positive: "Happy to help with your account! Could you verify the email address associated with your account so we can assist you?",
        negative: "We understand the urgency of account access issues. We'll help you regain access as quickly as possible. Please verify your identity via the email on file.",
        frustrated: "We're sorry you're having trouble with your account. Let us help you get back in â€” could you share the email address linked to your account?",
        neutral: "Thanks for reaching out about your account. Could you provide more details about what you need help with?"
    },
    feature_request: {
        positive: "That's a great suggestion! We love hearing ideas from our users. We'll share this with our product team for consideration.",
        negative: "We appreciate your feedback and understand this feature would be important to you. We'll prioritize reviewing this request.",
        frustrated: "We hear you and understand the need for this feature. Your feedback has been logged and will be reviewed by our product team.",
        neutral: "Thank you for the feature suggestion! We've logged it for our product team to review. Is there anything else we can help with?"
    },
    onboarding: {
        positive: "Welcome! We're excited to have you on board. Check out our quickstart guide to get started in minutes.",
        negative: "We understand getting started can be overwhelming. Let me walk you through the setup step by step. What platform are you setting up on?",
        frustrated: "Sorry for the confusion with the setup. Let's take this one step at a time. What specific part are you stuck on?",
        neutral: "Welcome! Here are some resources to help you get started: [Quickstart Guide], [Documentation]. Need hands-on help?"
    },
    general: {
        positive: "Thank you for reaching out! How can we help you today?",
        negative: "We're sorry to hear you're having trouble. Could you provide more details so we can assist you better?",
        frustrated: "We understand this is frustrating. Let us help â€” could you describe what's happening in more detail?",
        neutral: "Thanks for contacting us! Could you provide more details about your question or concern?"
    }
};

export function suggestResponse(ticketText, params = {}) {
    const triage = triageTicket(ticketText);
    const ticketId = params.ticketId || "anonymous";

    const ticketHistory = trackConversationTurn(ticketId, ticketText, triage);
    const escalation = detectEscalation(ticketHistory);
    const kbMatches = matchKnowledgeBase(ticketText, triage.category);
    const resolutionPrediction = predictResolution(triage.category, triage.sentiment, triage.urgency, escalation.riskScore);

    let template = RESPONSE_TEMPLATES[triage.category]?.[triage.sentiment]
        || RESPONSE_TEMPLATES.general.neutral;

    if (escalation.escalated) {
        template = `We sincerely apologize for the continued difficulty. Your case has been flagged for priority handling. ${template} A senior support specialist will be in touch within the hour.`;
    }

    if (kbMatches.length > 0) {
        template += `\n\nBased on similar cases: ${kbMatches[0].suggested_solution}`;
    }

    const responseQuality = scoreResponseQuality(template, ticketText, triage.category);

    return {
        suggestedResponse: template,
        category: triage.category,
        urgency: triage.urgency,
        sentiment: triage.sentiment,
        confidence: triage.confidence,
        escalation,
        resolution_prediction: resolutionPrediction,
        knowledge_base_matches: kbMatches,
        response_quality: responseQuality,
        conversation_turns: ticketHistory.length,
    };
}

const statsStore = { tickets: [] };

export function recordTicket(ticketId, triage) {
    statsStore.tickets.push({ ticketId, ...triage, timestamp: Date.now() });
}

export function getTicketStats() {
    const tickets = statsStore.tickets;
    if (tickets.length === 0) {
        return {
            totalTickets: 0,
            message: "No tickets processed yet in this session."
        };
    }

    const byCategory = {};
    const byUrgency = {};
    const bySentiment = {};

    for (const t of tickets) {
        byCategory[t.category] = (byCategory[t.category] || 0) + 1;
        byUrgency[t.urgency] = (byUrgency[t.urgency] || 0) + 1;
        bySentiment[t.sentiment] = (bySentiment[t.sentiment] || 0) + 1;
    }

    const avgConfidence = +(tickets.reduce((s, t) => s + (t.confidence || 0), 0) / tickets.length).toFixed(3);

    const escalationRate = tickets.filter(t => {
        const history = CONVERSATION_HISTORY.filter(h => h.ticketId === t.ticketId);
        return detectEscalation(history).escalated;
    }).length / tickets.length;

    return {
        totalTickets: tickets.length,
        byCategory,
        byUrgency,
        bySentiment,
        avgConfidence,
        escalation_rate: Math.round(escalationRate * 100) / 100,
        avg_ticket_age_ms: tickets.length > 1
            ? tickets[tickets.length - 1].timestamp - tickets[0].timestamp
            : 0,
    };
}
