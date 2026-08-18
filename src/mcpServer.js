import { Server } from "@modelcontextprotocol/sdk/server/index.js";
import { CallToolRequestSchema, ListToolsRequestSchema } from "@modelcontextprotocol/sdk/types.js";
import { triageTicketSchema, suggestResponseSchema, ticketStatsSchema } from "./schemas.js";
import { triageTicket, suggestResponse, getTicketStats, recordTicket } from "./supportbot.js";

async function triageWithOpenAI(ticketText) {
    if (!process.env.OPENAI_API_KEY) return null;

    const resp = await fetch("https://api.openai.com/v1/chat/completions", {
        method: "POST",
        headers: {
            "Content-Type": "application/json",
            "Authorization": `Bearer ${process.env.OPENAI_API_KEY}`
        },
        body: JSON.stringify({
            model: process.env.OPENAI_MODEL || "gpt-4o-mini",
            messages: [
                {
                    role: "system",
                    content: `You are an expert customer support triage system. Analyze the ticket and return JSON:
{
  "category": "billing|technical|account|feature_request|general",
  "urgency": "critical|high|medium|low",
  "sentiment": "positive|negative|frustrated|neutral",
  "confidence": 0.0-1.0,
  "summary": "one-line summary of the issue",
  "keyIssues": ["list of specific issues mentioned"],
  "suggestedResponse": "draft reply to the customer"
}
Be precise and base classifications on actual content.`
                },
                {
                    role: "user",
                    content: `Customer ticket:\n\n${ticketText}`
                }
            ],
            temperature: 0.2,
            response_format: { type: "json_object" }
        })
    });

    if (!resp.ok) return null;
    const data = await resp.json();
    try {
        return JSON.parse(data.choices[0].message.content);
    } catch {
        return null;
    }
}

export class SupportBotServer {
    constructor() {
        this.server = new Server(
            { name: "supportbot-pro", version: "1.0.0" },
            { capabilities: { tools: {} } }
        );
        this.setupHandlers();
    }

    setupHandlers() {
        this.server.setRequestHandler(ListToolsRequestSchema, async () => ({
            tools: [
                {
                    name: "triage_ticket",
                    description: "Analyze a support ticket: classify urgency, category, and sentiment. Uses OpenAI when available, falls back to keyword-based scoring.",
                    inputSchema: {
                        type: "object",
                        properties: {
                            ticketText: { type: "string", description: "The customer support ticket text" },
                            customerId: { type: "string", description: "Optional customer ID" }
                        },
                        required: ["ticketText"]
                    }
                },
                {
                    name: "suggest_response",
                    description: "Generate a draft reply for a support ticket based on its content and classification.",
                    inputSchema: {
                        type: "object",
                        properties: {
                            ticketText: { type: "string", description: "The customer support ticket text" },
                            customerId: { type: "string", description: "Optional customer ID" }
                        },
                        required: ["ticketText"]
                    }
                },
                {
                    name: "get_ticket_stats",
                    description: "Get aggregate statistics for all tickets processed in this session.",
                    inputSchema: { type: "object", properties: {} }
                }
            ]
        }));

        this.server.setRequestHandler(CallToolRequestSchema, async (request) => {
            try {
                if (request.params.name === "triage_ticket") {
                    const args = triageTicketSchema.parse(request.params.arguments);

                    const aiResult = await triageWithOpenAI(args.ticketText);
                    let result;

                    if (aiResult) {
                        result = {
                            customerId: args.customerId || null,
                            analysis: {
                                category: aiResult.category,
                                urgency: aiResult.urgency,
                                sentiment: aiResult.sentiment,
                                confidence: aiResult.confidence,
                                summary: aiResult.summary,
                                keyIssues: aiResult.keyIssues || []
                            },
                            analyzedWith: "openai"
                        };
                    } else {
                        const fallback = triageTicket(args.ticketText);
                        result = {
                            customerId: args.customerId || null,
                            analysis: fallback,
                            analyzedWith: "keyword-based"
                        };
                    }

                    result.ticketId = `TKT-${Date.now().toString(36).toUpperCase()}`;
                    result.timestamp = new Date().toISOString();

                    recordTicket(result.ticketId, result.analysis);

                    return {
                        content: [{ type: "text", text: JSON.stringify(result, null, 2) }]
                    };
                }

                if (request.params.name === "suggest_response") {
                    const args = suggestResponseSchema.parse(request.params.arguments);
                    const aiResult = await triageWithOpenAI(args.ticketText);

                    let result;
                    if (aiResult && aiResult.suggestedResponse) {
                        result = {
                            suggestedResponse: aiResult.suggestedResponse,
                            category: aiResult.category,
                            urgency: aiResult.urgency,
                            sentiment: aiResult.sentiment,
                            analyzedWith: "openai"
                        };
                    } else {
                        result = {
                            ...suggestResponse(args.ticketText),
                            analyzedWith: "keyword-based"
                        };
                    }

                    result.customerId = args.customerId || null;
                    result.timestamp = new Date().toISOString();

                    return {
                        content: [{ type: "text", text: JSON.stringify(result, null, 2) }]
                    };
                }

                if (request.params.name === "get_ticket_stats") {
                    ticketStatsSchema.parse(request.params.arguments || {});
                    const stats = getTicketStats();
                    return {
                        content: [{ type: "text", text: JSON.stringify(stats, null, 2) }]
                    };
                }

                throw new Error(`Unknown tool: ${request.params.name}`);
            } catch (error) {
                if (error.name === "ZodError") {
                    throw new Error(`Validation Error: ${error.message}`, { cause: error });
                }
                throw error;
            }
        });
    }

    getServer() {
        return this.server;
    }
}
