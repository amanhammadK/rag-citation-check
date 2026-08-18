# SupportBot Pro

<p align="center">
  <img src="https://img.shields.io/badge/version-2.0.0-blue.svg" alt="Version 2.0.0">
  <img src="https://img.shields.io/badge/license-MIT-green.svg" alt="MIT License">
  <img src="https://img.shields.io/badge/node-20.x-brightgreen.svg" alt="Node 20.x">
  <img src="https://img.shields.io/badge/MCP-Server-orange.svg" alt="MCP Server">
</p>

<p align="center">
  <b>Intelligent Customer Support Ticket Processing Agent</b><br>
  An MCP server that simulates semantic analysis of customer support tickets with sentiment detection and automated response generation.
</p>

---

## Table of Contents

- [Architecture](#architecture)
- [Features](#features)
- [Quick Start](#quick-start)
- [API Reference](#api-reference)
- [Configuration](#configuration)
- [Environment Variables](#environment-variables)
- [Docker Usage](#docker-usage)
- [Development Guide](#development-guide)
- [Testing](#testing)
- [Linting and Formatting](#linting-and-formatting)
- [Project Structure](#project-structure)
- [Contributing](#contributing)
- [License](#license)

---

## Architecture

```
┌───────────────────────────────────────────────────────────────┐
│                       SupportBot Pro                            │
│                                                                 │
│  ┌──────────────┐    ┌──────────────┐    ┌────────────────┐    │
│  │   HTTP/Stdio  │    │   MCP Core   │    │   Ticket       │    │
│  │   Transport   │───▶│    Server    │───▶│   Processor    │    │
│  └──────────────┘    └──────────────┘    └────────────────┘    │
│                            │                      │             │
│                     ┌──────▼──────┐      ┌────────▼────────┐   │
│                     │   Response   │      │  Sentiment &    │   │
│                     │   Formatter  │      │  Urgency Engine │   │
│                     └─────────────┘      └─────────────────┘   │
│                                                                 │
└───────────────────────────────────────────────────────────────┘
         │                    │                    │
         ▼                    ▼                    ▼
  ┌────────────┐     ┌────────────┐     ┌──────────────────┐
  │  Client    │     │   CI/CD    │     │   Response       │
  │  (CLI/GUI) │     │  Pipeline  │     │   Generator      │
  └────────────┘     └────────────┘     └──────────────────┘
```

SupportBot Pro employs a modular MCP-based architecture. Incoming support tickets are received via stdio or HTTP transport, processed through the MCP server core, and analyzed by the ticket processor engine. The sentiment and urgency engine determines the nature of the customer inquiry, and the response generator produces an automated reply suggestion.

---

## Features

- **Intelligent Ticket Analysis** — Simulates semantic analysis of customer support messages
- **Sentiment Detection** — Identifies customer sentiment (positive, neutral, negative, frustrated)
- **Urgency Classification** — Determines ticket urgency (low, medium, high, critical)
- **Automated Response Suggestions** — Generates contextually appropriate automated replies
- **MCP Protocol Support** — Fully compliant with the Model Context Protocol standard
- **Health Check Endpoint** — Built-in health monitoring for container orchestration
- **Configurable Analysis Parameters** — Adjust analysis thresholds via environment configuration
- **Structured Logging** — Comprehensive logging with configurable levels
- **Multi-Transport Support** — Operates over stdio or HTTP transport layers
- **Lightweight & Efficient** — Minimal dependencies for fast startup and low overhead

---

## Quick Start

### Prerequisites

- [Node.js](https://nodejs.org/) 18.x or 20.x
- npm 9+

### Installation

```bash
# Clone the repository
git clone https://github.com/amanhammadK/supportbot-pro.git
cd supportbot-pro

# Install dependencies
npm install

# Copy environment file
cp .env.example .env
```

### Running

```bash
# Start the server
npm start

# Or with explicit Node.js
node index.js
```

The server will start and listen for MCP connections over stdio.

---

## API Reference

### Tool: `process_ticket`

Processes a customer support ticket and generates an automated response.

| Parameter    | Type   | Required | Description                              |
|-------------|--------|----------|------------------------------------------|
| `customerId`| string | Yes      | Unique identifier for the customer       |
| `message`   | string | Yes      | Customer support message content         |

**Example Request:**

```json
{
  "customerId": "cust-001",
  "message": "I've been waiting for a response for 3 days and my issue is critical!"
}
```

**Example Response:**

```json
{
  "ticketId": "tkt-456def",
  "sentiment": "frustrated",
  "urgency": "high",
  "response": "We sincerely apologize for the delay. A senior support agent will be assigned to your case immediately.",
  "customerId": "cust-001",
  "processedAt": "2026-07-16T12:00:00Z"
}
```

### Health Check

```
GET /health
```

| Response Code | Description     |
|--------------|-----------------|
| 200          | Service is healthy |
| 503          | Service is unavailable |

---

## Configuration

### Environment Variables

| Variable          | Type    | Default                | Description                              |
|-------------------|---------|------------------------|------------------------------------------|
| `PORT`            | number  | `3000`                 | HTTP server port                         |
| `NODE_ENV`        | string  | `development`          | Environment mode (development/production)|
| `LOG_LEVEL`       | string  | `info`                 | Logging level (debug/info/warn/error)    |
| `MCP_SERVER_NAME` | string  | `supportbot-pro`       | MCP server identifier                    |

---

## Docker Usage

### Building the Image

```bash
docker build -t supportbot-pro:latest .
```

### Running the Container

```bash
docker run -d \
  --name supportbot-pro \
  -p 3000:3000 \
  -e NODE_ENV=production \
  -e LOG_LEVEL=info \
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
      - LOG_LEVEL=info
    healthcheck:
      test: ["CMD", "node", "-e", "require('http').get('http://localhost:3000/health', (r) => {process.exit(r.statusCode === 200 ? 0 : 1)}).on('error', () => process.exit(1))"]
      interval: 30s
      timeout: 10s
      retries: 3
      start_period: 5s
```

### Multi-Stage Build

The Dockerfile uses a multi-stage build strategy:

1. **Builder Stage** — Installs production dependencies using `npm ci`
2. **Runner Stage** — Creates a non-root user, copies only the necessary artifacts

This results in a smaller, more secure final image suitable for production deployments.

---

## Development Guide

### Prerequisites

- Node.js 18.x or 20.x
- npm 9+
- Git

### Setup

```bash
# Fork and clone the repository
git clone https://github.com/amanhammadK/supportbot-pro.git
cd supportbot-pro

# Install all dependencies (including dev)
npm install

# Copy environment file
cp .env.example .env
```

### Available Scripts

| Script          | Description                              |
|-----------------|------------------------------------------|
| `npm start`     | Start the MCP server                     |
| `npm test`      | Run the test suite with Jest             |
| `npm run lint`  | Lint the codebase with ESLint            |
| `npm run format`| Format code with Prettier                |

### Code Style

- **ESLint** — Configured for ES2022+ with recommended rules
- **Prettier** — Consistent code formatting
- **ES Modules** — Uses `import`/`export` syntax (type: module in package.json)

### Branch Strategy

- `master` — Production-ready code
- Feature branches — `feat/description`
- Fix branches — `fix/description`

---

## Testing

The project uses Jest for unit and integration testing.

```bash
# Run all tests
npm test

# Run with coverage
npx jest --coverage

# Run in watch mode
npx jest --watch
```

---

## Linting and Formatting

```bash
# Run linter
npm run lint

# Format code
npm run format
```

---

## Project Structure

```
supportbot-pro/
├── .github/
│   └── workflows/
│       └── ci.yml                    # CI/CD pipeline
├── src/
│   ├── mcpServer.js                  # MCP server setup
│   └── tools/
│       └── processTicket.js          # Ticket processing tool
├── tests/
│   └── processTicket.test.js         # Unit tests
├── .env.example                      # Environment variable template
├── .gitignore                        # Git ignore rules
├── .prettierrc                       # Prettier configuration
├── Dockerfile                        # Multi-stage Docker build
├── eslint.config.js                  # ESLint configuration
├── index.js                          # Application entry point
├── jest.config.js                    # Jest configuration
├── package.json                      # Node.js manifest
└── README.md                         # This file
```

---

## Contributing

1. Fork the repository
2. Create a feature branch (`git checkout -b feat/amazing-feature`)
3. Commit your changes (`git commit -m 'feat: add amazing feature'`)
4. Push to the branch (`git push origin feat/amazing-feature`)
5. Open a Pull Request

Please ensure your code passes linting and all tests before submitting.

---

## License

```
MIT License

Copyright (c) 2026 Aman Hammad

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

---

<p align="center">
  Built with ❤️ for the AI community
</p>