# Weather (Open-Meteo) & Flight Assistant (Ignav) MCP Server

An MCP (Model Context Protocol) server built with **FastMCP** and **FastAPI** that connects AI assistants to real-time flight search via the **Ignav API** and arrival weather forecasts via **Open-Meteo**, secured with **Scalekit OAuth 2.1**.



## Architecture Rationale: Why MCP, Authentication & Authorization, and Cloudflare Tunnel?
- Why MCP? MCP allows the flight search and weather services to work with different AI platforms, such as Claude Desktop, Cursor, and custom AI agents. It also lets us combine flight searches and weather forecasts into a single tool call.

- Why Authentication and Authorization? We use OAuth 2.1 with Scalekit to ensure that only authorized users and applications can access the MCP server. It verifies access tokens and permissions, preventing unauthorized access and misuse of API resources.

- Why Cloudflare Tunnel? Our MCP server runs locally on port 3003, but external services need a public HTTPS address to connect to it. Cloudflare Tunnel provides a secure connection without exposing local ports or requiring additional cloud infrastructure.


## End-to-End OAuth & Demo
### 1. Integrating the MCP Server with Claude (MCP Client) & Automatic OAuth Discovery
<img width="619" height="544" alt="Ignav_claude" src="https://github.com/user-attachments/assets/4b4d2526-466e-4219-82db-8ea7a407dec3" />

*Adding the remote Cloudflare Tunnel endpoint (`https://<subdomain>://`) into Claude Desktop (acting as the **MCP Client**) automatically detects **OAuth** via the server's `/.well-known/oauth-protected-resource` metadata and selects **Claude's OAuth client (CIMD)** for dynamic OAuth 2.1 authentication.*

### 2. OAuth 2.1 Login Redirect (Scalekit)
<img width="856" height="581" alt="Ignav_auth" src="https://github.com/user-attachments/assets/8966633d-e8cc-4788-9ea1-ebb195db0a25" />

*Claude Desktop discovers the `.well-known` OAuth metadata via the Cloudflare Tunnel URL and redirects to Scalekit's hosted login page to authenticate with PKCE before issuing a scoped Bearer JWT (`search:read`).*

### 3. Authenticated Tool Execution (Claude Desktop)
<img width="621" height="601" alt="Screenshot from 2026-12-03 22-59-20" src="https://github.com/user-attachments/assets/60856d5a-a216-4c2e-b5d7-b2a1d97d3962" />

*Once authenticated, Claude Desktop connects to `/mcp/` and invokes `search_flights`, returning live Ignav flight options enriched with Open-Meteo arrival weather forecasts.*





## Features

- **Airport Lookup**: Search airports by city, airport name, or IATA code.
- **Flight Search + Arrival Weather**: Search one-way flights and automatically enrich each itinerary with the destination's weather forecast on the arrival date.
- **Round-Trip Search & Booking Links**: Search return flights and generate direct booking URLs for selected itineraries.
- **Destination Weather Forecasts**: Fetch up to 16 days of daily temperature forecasts for any destination city.
- **OAuth 2.1 Protected Resource Metadata**: Exposes `.well-known/oauth-protected-resource` endpoints and Bearer token middleware for secure remote MCP connections.



## Available Tools

| Tool | Description | Key Parameters |
| :--- | :--- | :--- |
| `search_airports` | Find airports by city, name, or IATA code | `query`, `limit` (default: `5`) |
| `search_flights` | Search one-way flights and attach arrival-date weather | `origin`, `destination`, `departure_date`, `adults`, `cabin_class`, `max_stops`, `market` (default: `"SG"`) |
| `search_return_flights` | Search round-trip flights between two airports | `origin`, `destination`, `departure_date`, `return_date`, `adults`, `cabin_class`, `max_stops`, `market` |
| `get_booking_links` | Retrieve booking links for a flight itinerary | `ignav_id` |
| `get_destination_weather` | Get daily min/max temperature forecast (°C) for a city | `city`, `days` (`1–16`, default: `3`) |


## Prerequisites

- **Python 3.10+** and **[uv](https://astral.sh)** (or `pip`)
- **Node.js 18+** *(optional, for running MCP Inspector via `npx`)*
- **[cloudflared](https://cloudflare.com)** *(optional, for exposing a public HTTPS URL during remote OAuth testing)*
- An **Ignav API Key**
- A **Scalekit** OAuth environment (for Bearer token authentication)


## Setup & Installation

1. **Clone the repository**
   ```bash
   git clone <your-repo-url>
   cd <your-repo-folder>
   ```

2. **Install Python dependencies**
   ```bash
   uv sync
   ```
   *(Or install manually with `pip install fastapi fastmcp httpx python-dotenv uvicorn scalekit-sdk-python`)*

3. **Configure environment variables**
   Create a `.env` file in the project root:
   ```env
   IGNAV_API_KEY=your_ignav_api_key_here

   # Server Configuration
   SERVER_NAME="Ignav Weather Flight Assistant"
   SERVER_VERSION="1.0.0"
   PORT=3003
   LOG_LEVEL=INFO

   # Scalekit OAuth / Protected Resource Settings
   SK_ENV_URL=https://scalekit.dev
   SK_CLIENT_ID=skc_xxxx
   SK_CLIENT_SECRET=your_scalekit_client_secret
   MCP_SERVER_ID=your_mcp_server_id
   EXPECTED_AUDIENCE=http://localhost:3003/mcp
   PROTECTED_RESOURCE_METADATA='{"resource":"http://localhost:3003/mcp","authorization_servers":["https://scalekit.dev/resources/your_mcp_server_id"],"scopes_supported":["search:read"],"bearer_methods_supported":["header"]}'
   ```


## Running the Server

Start the FastAPI + FastMCP server:

```bash
uv run python main.py
```

Once running:
- **MCP Streamable HTTP Endpoint**: `http://localhost:3003/mcp/`
- **Health Check**: `http://localhost:3003/health`
- **OAuth Protected Resource Metadata**: `http://localhost:3003/.well-known/oauth-protected-resource`


## Exposing Locally via Cloudflare Tunnel (Optional)

Hosted MCP clients and external OAuth flows require a public HTTPS endpoint. Use **Cloudflare Tunnel** to expose local port `3003`:

```bash
cloudflared tunnel --url http://localhost:3003
```
**How this works:** `cloudflared tunnel --url http://localhost:3003` creates a temporary public HTTPS address (`https://<random>.trycloudflare.com`) that routes external requests directly to the MCP server running on your local machine—allowing OAuth providers (like Scalekit) and remote MCP clients to reach your local server without cloud deployment.
localhost:3003 is private to your laptop and invisible to the outside world; Cloudflare Tunnel creates a secure bridge so external services (like Scalekit or other users) can reach your local machine over HTTPS without you deploying to the cloud or opening router ports.

1. Copy the generated `https://<subdomain>.trycloudflare.com` URL.
2. Update `EXPECTED_AUDIENCE` and `PROTECTED_RESOURCE_METADATA` in your `.env` file (and your Scalekit MCP resource configuration) to match the tunnel URL:
   ```env
   EXPECTED_AUDIENCE=https://<subdomain>://
   PROTECTED_RESOURCE_METADATA='{"resource":"https://<subdomain>://","authorization_servers":["https://scalekit.dev/resources/your_mcp_server_id"],"scopes_supported":["search:read"],"bearer_methods_supported":["header"]}'
   ```
3. Restart the server so the updated audience and metadata are served.

## Exposing the Server Locally for OAuth Testing

When setting up the project for the first time—or whenever the `cloudflared` process stops and the old temporary URL expires—expose your local server (`localhost:3003`) over a public HTTPS tunnel:

1. **Start a Cloudflare Quick Tunnel** in a separate terminal:
   ```bash
   cloudflared tunnel --url http://localhost:3003
   ```
   **How this works:** `cloudflared` establishes an outbound-only encrypted tunnel that gives your local machine a temporary, publicly reachable `https://<subdomain>.trycloudflare.com` URL without opening router ports or deploying to the cloud.

2. **Copy the generated `https://<subdomain>.trycloudflare.com` URL** from the terminal output (keep this terminal open so the tunnel stays active).
3. **Update `.env` and restart the server:** Replace the old tunnel URL in `PROTECTED_RESOURCE_METADATA` (and `EXPECTED_AUDIENCE`) with your new URL, then restart your MCP server.
4. **Update your Identity Provider:** Register the new `https://<subdomain>about:sanitized` URI as your Resource Identifier in the [Scalekit Dashboard](https://scalekit.com) before connecting via MCP Inspector.



## Authentication & Verification

This server protects `/mcp/` with Bearer JWT validation while keeping `/health` and `/.well-known/oauth-protected-resource` public for client discovery.

```mermaid
sequenceDiagram
    participant Client as MCP Client / Inspector
    participant Server as FastAPI + FastMCP (/mcp)
    participant Auth as Scalekit OAuth Server

    Client->>Server: POST /mcp/ (No Token)
    Server-->>Client: 401 Unauthorized + WWW-Authenticate
    Client->>Server: GET /.well-known/oauth-protected-resource
    Server-->>Client: Resource Metadata + Authorization Server URL
    Client->>Auth: Authenticate & Request Access Token
    Auth-->>Client: Bearer JWT Token
    Client->>Server: POST /mcp/ (Authorization: Bearer <token>)
    Server-->>Client: 200 OK (MCP Tools & Flight/Weather Data)
```

### Obtaining an Access Token

To call the protected `/mcp/` endpoint, obtain a Bearer JWT scoped to your MCP resource (`search:read`) from Scalekit using one of the following methods:

1. **Interactive OAuth Flow (Recommended for MCP Inspector / Clients)**
   - In **MCP Inspector**, leave the `Authorization` header blank, enter `http://localhost:3003/mcp/` (or your Cloudflare Tunnel URL), and click **Connect**.
   - MCP Inspector automatically reads `/.well-known/oauth-protected-resource`, redirects you to Scalekit's login screen, and attaches the issued Bearer token for you.

2. **Via Scalekit Dashboard or Token Endpoint (For `curl` Testing)**
   - Generate a test token directly from your **Scalekit Dashboard** under **MCP Servers → Your Server → Test Token**, or request one via OAuth `client_credentials` / `authorization_code` against `${SK_ENV_URL}/oauth/token`:
   ```bash
   curl -X POST "\${SK_ENV_URL}/oauth/token" \
     -H "Content-Type: application/x-www-form-urlencoded" \
     -d "grant_type=client_credentials" \
     -d "client_id=\${SK_CLIENT_ID}" \
     -d "client_secret=\${SK_CLIENT_SECRET}" \
     -d "audience=\${EXPECTED_AUDIENCE}" \
     -d "scope=search:read"
   ```


### 1. Test with MCP Inspector

Launch MCP Inspector via `npx`:

```bash
npx @modelcontextprotocol/inspector
```

- **Transport Type**: Streamable HTTP
- **URL**: `http://localhost:3003/mcp/` *(or your `https://<subdomain>:///` URL)*
- **Authentication / Headers**: Add `Authorization: Bearer <YOUR_ACCESS_TOKEN>`

### 2. Verify via `curl`

**Check OAuth Protected Resource Discovery (Public):**
```bash
curl -s http://localhost:3003/.well-known/oauth-protected-resource | jq
```

**Verify Unauthenticated Rejection (`401 Unauthorized`):**
```bash
curl -i -X POST http://localhost:3003/mcp/ \
  -H "Content-Type: application/json" \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}'
```

## Connecting an MCP Client

Add the server to your MCP client configuration (e.g., Claude Desktop or Cursor):

```json
{
  "mcpServers": {
    "ignav-flight-assistant": {
      "url": "http://localhost:3003/mcp/",
      "headers": {
        "Authorization": "Bearer <YOUR_ACCESS_TOKEN>"
      }
    }
  }
}
```

## Project Structure

```text
├── main.py                  # FastAPI app, OAuth discovery routes, and MCP tool definitions
├── src/
│   ├── config.py            # Environment & server configuration
│   └── lib/
│       ├── auth.py          # OAuth resource handlers
│       ├── logger.py        # Application logger
│       └── middleware.py    # HTTP Bearer authentication middleware
├── .env                     # Local environment variables (ignored by Git)
├── .gitignore               # Git ignore rules
└── pyproject.toml           # Python project dependencies
```


## Tech Stack

- **[FastMCP](https://gofastmcp.com)** — MCP server & Streamable HTTP transport
- **[FastAPI](https://fastapi.tiangolo.com/)** — ASGI web framework, CORS, and `.well-known` OAuth routes
- **[Scalekit](https://scalekit.com)** — OAuth 2.1 authorization server for MCP
- **[Ignav API](https://ignav.com)** — Flight search, airport lookup, and booking links
- **[Open-Meteo API](https://open-meteo.com)** — Geocoding and 16-day weather forecasts


## Reference

- [Scalekit MCP Auth Demos (`greeting-mcp-python`)](https://github.com/scalekit-inc/mcp-auth-demos/tree/main/greeting-mcp-python) — Official Scalekit OAuth 2.1 middleware and `.well-known` metadata integration pattern used in this project.
