# SupportBot Pro

<p align="center">
  <img src="https://img.shields.io/badge/version-1.0.0-blue.svg" alt="Version">
  <img src="https://img.shields.io/badge/license-MIT-green.svg" alt="License">
  <img src="https://img.shields.io/badge/node-20.x-brightgreen.svg" alt="Node.js">
  <img src="https://img.shields.io/badge/MCP-Server-orange.svg" alt="MCP">
  <img src="https://img.shields.io/badge/typescript-strict-yellow.svg" alt="TypeScript">
</p>

<p align="center">
  <b>Intelligent Customer Support Automation via MCP</b><br>
  <i>Ticket triage, sentiment analysis, escalation detection, and response generation — all in one MCP server.</i>
</p>

---

## What It Does

SupportBot Pro is an MCP (Model Context Protocol) server that provides end-to-end customer support automation. It classifies incoming tickets by category and urgency, analyzes customer sentiment, detects escalation risk across conversation history, and generates contextually appropriate draft responses — all through a single unified tool interface.

### Core Capabilities

| Capability | Description |
|-----------|-------------|
| **Ticket Triage** | Classifies tickets into billing, technical, account, feature request, onboarding, or general categories |
| **Sentiment Analysis** | Detects positive, negative, frustrated, or neutral customer sentiment with confidence scores |
| **Urgency Detection** | Assigns critical / high / medium / low urgency levels based on keyword signals |
| **Escalation Detection** | Tracks conversation history and flags tickets at risk of escalation using multi-signal scoring |
| **Response Generation** | Produces category-aware, sentiment-adjusted draft responses with quality grading |
| **Knowledge Base Matching** | Matches incoming issues against known solutions with confidence-ranked results |
| **Resolution Prediction** | Estimates likelihood of resolution and predicted turns-to-close |
| **Session Statistics** | Aggregates ticket metrics — category distribution, sentiment breakdown, escalation rates |

---

## Architecture

```
┌─────────────────────────────────────────────────────────┐
│                    MCP Client / Host                     │
└──────────────────────────┬──────────────────────────────┘
                           │ MCP Protocol (stdio/HTTP)
┌──────────────────────────▼──────────────────────────────┐
│                   SupportBot Pro Server                  │
│                                                         │
│  ┌─────────────┐  ┌──────────────┐  ┌───────────────┐  │
│  │  Triage      │  │  Response    │  │  Escalation   │  │
│  │  Engine      │  │  Generator   │  │  Detector     │  │
│  └──────┬──────┘  └──────┬───────┘  └───────┬───────┘  │
│         │                │                   │          │
│  ┌──────▼──────────────▼───────────────────▼───────┐   │
│  │           Knowledge Base + Statistics            │   │
│  └──────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────┘
```

The server uses a keyword-based scoring engine as the primary classifier, with optional OpenAI-powered triage when `OPENAI_API_KEY` is configured. Conversation history is tracked per ticket for multi-turn escalation detection.

---

## Quick Start

### Prerequisites

- Node.js 18+ or 20+
- npm 9+

### Installation

```bash
git clone https://github.com/your-org/supportbot-pro.git
cd supportbot-pro
npm install
cp .env.example .env
```

### Run the Server

```bash
node index.js
```

The server starts and listens for MCP connections over stdio.

---

## MCP Tools

### `triage_ticket`

Analyze a support ticket — classify category, urgency, and sentiment.

**Input:**

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `ticketText` | string | Yes | The customer support ticket text |
| `customerId` | string | No | Optional customer ID for tracking |

**Output:**

```json
{
  "ticketId": "TKT-M1K2N3",
  "customerId": "cust-001",
  "analysis": {
    "category": "technical",
    "urgency": "high",
    "sentiment": "negative",
    "confidence": 0.85
  },
  "analyzedWith": "keyword-based",
  "timestamp": "2026-08-15T10:30:00Z"
}
```

### `suggest_response`

Generate a draft reply for a support ticket based on content and classification.

**Input:**

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `ticketText` | string | Yes | The customer support ticket text |
| `customerId` | string | No | Optional customer ID |

**Output includes:** suggested response, category, urgency, sentiment, escalation status, resolution prediction, knowledge base matches, and response quality score (grade A–D).

### `get_ticket_stats`

Get aggregate statistics for all tickets processed in this session — category distribution, sentiment breakdown, average confidence, and escalation rate.

---

## How It Works

### Category Classification

Tickets are scored against keyword dictionaries for 6 categories, each with weighted terms:

- **Billing** — refund, charge, payment, invoice, subscription
- **Technical** — bug, error, crash, API, integration, webhook
- **Account** — password, login, MFA, SSO, permissions
- **Feature Request** — feature, suggestion, roadmap, enhancement
- **Onboarding** — getting started, setup, documentation, tutorial
- **General** — fallback with reduced weight

### Escalation Detection

The system tracks conversation turns per ticket and detects escalation risk through:

- Repeated negative sentiment (2+ occurrences)
- Persistent frustration signals
- Escalation keywords (legal, lawyer, sue, social media threats)
- Extended conversation without resolution (4+ turns)
- Rapid-fire message patterns (high urgency indicator)

### Response Quality Scoring

Generated responses are graded on three dimensions:

| Dimension | Weight | Measures |
|-----------|--------|----------|
| Completeness | 35% | Length, category relevance, specificity |
| Tone Appropriateness | 35% | Empathetic language, acknowledgment phrases |
| Actionability | 30% | Clear next steps, questions, resolution language |

---

## Configuration

### Environment Variables

| Variable | Type | Default | Description |
|----------|------|---------|-------------|
| `PORT` | number | `3000` | HTTP server port |
| `NODE_ENV` | string | `development` | Environment mode |
| `LOG_LEVEL` | string | `info` | Logging level (debug/info/warn/error) |
| `MCP_SERVER_NAME` | string | `supportbot-pro` | MCP server identifier |
| `OPENAI_API_KEY` | string | — | Enables OpenAI-powered triage |
| `OPENAI_MODEL` | string | `gpt-4o-mini` | Model for AI triage |

---

## Docker

### Build and Run

```bash
docker build -t supportbot-pro:latest .
docker run -d \
  --name supportbot-pro \
  -p 3000:3000 \
  -e NODE_ENV=production \
  supportbot-pro:latest
```

### Docker Compose

```yaml
version: "3.8"
services:
  app:
    build: .
    ports:
      - "3000:3000"
    environment:
      - NODE_ENV=production
    healthcheck:
      test: ["CMD", "node", "-e", "require('http').get('http://localhost:3000/health', (r) => {process.exit(r.statusCode === 200 ? 0 : 1)}).on('error', () => process.exit(1))"]
      interval: 30s
      timeout: 10s
      retries: 3
```

The Dockerfile uses a multi-stage build with a non-root user for production deployments.

---

## Testing

```bash
npm test                    # Run all tests
npx jest --coverage         # Run with coverage
npx jest --watch            # Watch mode
```

Tests cover triage logic, response generation, escalation detection, MCP protocol compliance, and statistics tracking.

---

## Development

### Scripts

| Command | Description |
|---------|-------------|
| `npm start` | Start the MCP server |
| `npm test` | Run test suite |
| `npm run lint` | Lint with ESLint |
| `npm run format` | Format with Prettier |

### Project Structure

```
supportbot-pro/
├── src/
│   ├── agent.ts           # Agent entry point
│   ├── mcpServer.js       # MCP server with tool definitions
│   ├── supportbot.js      # Core triage, response, escalation logic
│   ├── schemas.js         # Zod validation schemas
│   ├── bot.py             # Python fallback handler
│   └── index.ts           # TypeScript entry point
├── tests/
│   ├── supportbot.test.js
│   ├── mcp.test.js
│   └── agent.test.ts
├── Dockerfile
├── docker-compose.yml
├── index.js               # Main entry point
├── package.json
└── .env.example
```

---

## License

MIT — see [LICENSE](LICENSE) for details.
