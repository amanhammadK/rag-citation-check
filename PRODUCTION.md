# supportbot-pro

AI agent for support ticket triage and response generation

## Quick Start

```bash
npm install
cp .env.example .env
# Edit .env with your credentials
npm run dev
```

## Environment Variables

| Variable | Required |
|----------|----------|
| `OPENAI_API_KEY` | Required |

Copy `.env.example` to `.env` and fill in values.


## Tools

- **triage_ticket** — Classify ticket by category, urgency, and sentiment
- **suggest_response** — Generate draft reply for a support ticket

## Docker

```bash
docker build -t supportbot-pro .
docker run -p 8080:8080 --env-file .env supportbot-pro
```

## Health Check

```bash
curl http://localhost:8080/health
```

## API

Connect via MCP protocol:
- **SSE endpoint:** `http://localhost:8080/sse`
- **Message endpoint:** `http://localhost:8080/message`

## License

MIT
