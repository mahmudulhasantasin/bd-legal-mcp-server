# 🇧🇩 Bangladesh Legal MCP Server

[![Python 3.11](https://img.shields.io/badge/Python-3.11-blue.svg)](https://www.python.org/)
[![FastMCP](https://img.shields.io/badge/Protocol-FastMCP-brightgreen.svg)](https://github.com/modelcontextprotocol)
[![Vector DB](https://img.shields.io/badge/Vector_DB-Qdrant_Cloud-red.svg)](https://qdrant.tech/)
[![License](https://img.shields.io/badge/License-Proprietary-yellow.svg)]()

A production-grade **Model Context Protocol (MCP)** server engineered to provide AI agents, LLMs, and legal copilots (e.g., Claude, Cursor, LangChain/LangGraph backends) with verified, hallucination-free access to **Bangladesh Statutory Law**, **Repeal Status**, and **Supreme Court Precedents**.

This server serves as the legal ground-truth backend for downstream systems such as [legal-copilot-backend](https://github.com/mahmudulhasantasin/legal-copilot-backend).

---

## 📑 Table of Contents

- [System Architecture](#-system-architecture)
- [Live Endpoints & Deployment Status](#-live-endpoints--deployment-status)
- [Key Features](#-key-features)
- [Complete MCP Tools Catalog](#-complete-mcp-tools-catalog)
- [MCP Resources & Prompt Templates](#-mcp-resources--prompt-templates)
- [Anti-Hallucination & Legal Normalization Engine](#-anti-hallucination--legal-normalization-engine)
- [Corpus & Search Technology](#-corpus--search-technology)
- [Client Integration Guide](#-client-integration-guide)
  - [1. Cursor IDE](#1-cursor-ide)
  - [2. Claude Desktop](#2-claude-desktop)
  - [3. LangChain / Custom Python Backend](#3-langchain--custom-python-backend)
- [Local Setup & Development](#-local-setup--development)
- [Docker Deployment](#-docker-deployment)
- [Environment Variables](#-environment-variables)
- [Host Rotation & Maintenance SOP](#-host-rotation--maintenance-sop)

---

## 🏛️ System Architecture

The server bridges AI assistants with deterministic statutory databases, vector indexes, and verified legal web search:

```mermaid
flowchart TD
    Client[AI Client: Claude / Cursor / Copilot Backend] <-->|HTTP POST JSON / MCP Protocol| FastMCP[FastMCP Server / Uvicorn]
    
    subgraph Core Engine
        FastMCP --> Router[Transport & Security Gateway]
        Router --> Normalizer[Legal Normalizer & Alias Engine]
        Normalizer --> Tools[8 Specialized MCP Tools]
    end

    subgraph Data Sources & Vector Search
        Tools -->|Exact Section Lookup| QdrantExact[(Qdrant Cloud: Payload Filtering)]
        Tools -->|Semantic Search e5-small| QdrantDense[(Qdrant Cloud: Dense Embeddings)]
        Tools -->|Repeal Audit & TOC| LocalIndex[bdlaws_index.json & act_aliases.json]
        Tools -->|Live Case Law| TavilySearch[Tavily & DDGS Tier 1 Gov Search]
    end
```

### Protocol Design (Stateless Inline JSON)
* **`json_response=True` + `stateless_http=True`**: Standard Render-to-Render SSE streams frequently suffer from proxy buffering and dropping disconnects. By delivering responses directly inline via HTTP POST JSON bodies, every tool call is atomic, stateless, and proxy-resilient.
* **Transport Security**: Built-in DNS-rebinding protection with an explicit whitelist of trusted hosts and origins.

---

## 🌐 Live Endpoints & Deployment Status

| Endpoint | URL | Description |
| :--- | :--- | :--- |
| **Active MCP Endpoint** | `https://bd-legal-mcp-server-z1ea.onrender.com/mcp` | Main streamable HTTP endpoint for AI clients |
| **Health Check** | `https://bd-legal-mcp-server-z1ea.onrender.com/health` | Lightweight GET/HEAD health probe (UptimeRobot friendly) |

> ⚠️ **Note on Host Rotation:** Older domains (`bd-legal-mcp-server.onrender.com`, `bd-legal-mcp-server-6qo6.onrender.com`) are retained in the security allowlist for failover and backward compatibility.

---

## ✨ Key Features

1. **Anti-Hallucination Verbatim Retrieval:** Retrieves exact statutory text word-for-word from verified government gazettes (`bdlaws.minlaw.gov.bd`).
2. **Semantic Search across 35,700+ Sections:** Finds statutory provisions by legal meaning and intent even when exact section numbers or act titles are unknown.
3. **Repeal Shield (Anti-Repealed-Citation):** Detects repealed laws (e.g., Cyber Security Act 2023, Digital Security Act 2018, Copyright Act 2000) and supplies successor statutes so models never cite dead law.
4. **Bilingual Normalization:** Automatically maps Bengali numbers (`ধারা ২৬ক` ➔ `Section 26A`), transliterated names, spelling variants, and informal nicknames to canonical statutes.
5. **Live Supreme Court Case-Law Search:** Real-time search of High Court and Appellate Division rulings restricted strictly to Tier-1 government domains (`supremecourt.gov.bd`, `minlaw.gov.bd`) and reputable legal news.

---

## 🧰 Complete MCP Tools Catalog

The server exposes **8 comprehensive tools** registered via `@mcp.tool()`:

### 1. `search_statutes`
* **Purpose:** Semantic search across the verified Bangladesh legal corpus (35,000+ sections, 1,200+ acts) using multilingual dense vector retrieval.
* **Parameters:**
  * `query` *(string, required)*: Natural language legal question or topic.
  * `act_name` *(string, optional)*: Specific act name to restrict search (e.g., `"The Contract Act, 1872"`).
  * `max_results` *(int, default: 5)*: Maximum number of provisions to return.
* **Output:** List of matched sections with act name, section number, title, verbatim snippet, and similarity score.

### 2. `get_statute_by_section`
* **Purpose:** Directly retrieves the verbatim statutory text of a specific section from the Qdrant database.
* **Parameters:**
  * `act_name` *(string, required)*: Canonical or colloquial name of the act.
  * `section_number` *(string, required)*: Section number in English or Bengali (e.g., `"73"`, `"53A"`, `"২৬ক"`).
* **Output:** JSON object with `found`, `act`, `section`, `title`, `verbatim_text`, and verification stamp.

### 3. `verify_legal_citation`
* **Purpose:** Validates whether a cited legal section actually exists in recognized Bangladeshi statutory records.
* **Parameters:**
  * `statute_act` *(string, required)*: Act title.
  * `cited_section` *(string, required)*: Cited section number.
* **Output:** `{"valid": true/false, "act": "...", "section": "...", "confidence": 1.0}`.

### 4. `check_act_status`
* **Purpose:** Anti-repeal shield. Checks whether an act is currently **IN FORCE** or **REPEALED**.
* **Detection Mechanism:**
  * Inspects curated replacement chains (e.g., *Cyber Security Act 2023* ➔ *সাইবার সুরক্ষা আইন, ২০২৬*).
  * Evaluates chronological index `[রহিত]` / `[Repealed]` markers from `bdlaws_index.json`.
  * Verifies presence in the active statutory database.
* **Parameters:**
  * `act_name` *(string, required)*: Name of the act to audit.
* **Output:** Status (`in_force`, `repealed`, `unknown`), canonical name, replacement act (if repealed), and strict citation warnings.

### 5. `list_act_sections`
* **Purpose:** Act Table of Contents (TOC). Returns all sections belonging to a statute sorted in logical sequence.
* **Parameters:**
  * `act_name` *(string, required)*: Act to browse.
  * `limit` *(int, default: 60)*: Number of sections to retrieve.
* **Output:** Array of section numbers and titles (`[{"section": "1", "title": "Short title..."}, ...]`).

### 6. `search_live_bd_judgements`
* **Purpose:** Searches the live web for recent Bangladesh High Court / Supreme Court verdicts and rulings.
* **Parameters:**
  * `query` *(string, required)*: Case name, legal issue, or citation.
  * `max_results` *(int, default: 4)*: Max search hits.
* **Output:** Array containing verdict titles, sanitized snippets, reference URLs, and source domain tier.

### 7. `search_case_law_by_topic`
* **Purpose:** Pre-engineered topic-driven case-law search. Maps high-frequency legal topics directly to optimized search queries.
* **Supported Topics:** `bail`, `cheque dishonor`, `non-compete`, `divorce`, `maintenance`, `termination`, `contract penalty`, `land dispute`, `cybercrime`, `worker rights`.
* **Parameters:**
  * `topic` *(string, required)*: Legal issue/topic keyword.
  * `extra_keywords` *(string, optional)*: Additional context or specific details.
  * `max_results` *(int, default: 4)*: Result limit.

### 8. `get_corpus_stats`
* **Purpose:** Returns scale metrics of the active corpus (total sections, distinct acts, collection name). Cached for 10 minutes for optimal performance.

---

## 📦 MCP Resources & Prompt Templates

### Resources
Clients can directly inspect and read system resources:
* **`legal://corpus`**: Returns total counts of statute sections, indexed acts, and active tool capabilities.
* **`legal://acts/{act_name}`**: Provides on-demand browsable summary of any statute, including in-force status, successor acts (if repealed), and its complete table of contents.

### Prompt Templates
Standardized legal workflows built into the server:
* **`legal_research_prompt(topic)`**: Guiding prompt for structured research on Bangladesh law (semantic discovery ➔ verbatim extraction ➔ repeal validation ➔ case-law synthesis).
* **`audit_contract_prompt(contract_text)`**: Multi-step contract audit under Bangladeshi statutes (Contract Act 1872, Arbitration Act 2001, Labour Act 2006, etc.) to flag unenforceable clauses (e.g. s.27 restraint of trade).

---

## 🔍 Anti-Hallucination & Legal Normalization Engine

Downstream LLMs frequently make typographical errors or use Bengali script when citing laws. The server includes **`legal_normalizer.py`** to handle:

1. **Bengali Numeral Conversion:**
   ```
   ০, ১, ২, ৩, ৪, ৫, ৬, ৭, ৮, ৯  ===>  0, 1, 2, 3, 4, 5, 6, 7, 8, 9
   ```
2. **Bengali Sub-Section Mapping:**
   ```
   ধারা ২৬ক  ===>  26A
   ধারা ১৩৮খ ===>  138B
   ```
3. **Comprehensive Alias Resolution (`act_aliases.json` - 500KB+):**
   * Handles missing `"The "` prefixes (e.g., `"penal code"` ➔ `"The Penal Code, 1860"`).
   * Resolves common short names (`"CrPC"` ➔ `"The Code of Criminal Procedure, 1898"`, `"NI Act"` ➔ `"The Negotiable Instruments Act, 1881"`).
   * Tolerates Bengali phonetic spelling variations (`ণ ↔ ন`, `ূ ↔ ু`, `ী ↔ ি`, `শ ↔ স`).

---

## 📊 Corpus & Search Technology

* **Statutory Corpus:** Over **35,700 sections** across **1,270 enactments** sourced directly from Bangladesh Government Law Gazette (`bdlaws.minlaw.gov.bd`).
* **Vector Store:** Qdrant Cloud Collection `bd_laws_e5_small`.
* **Embedding Model:** `intfloat/multilingual-e5-small` executed via Qdrant Cloud Inference.
* **Live Search Restrictions:**
  * **Tier 1 (Gov/Judiciary):** `supremecourt.gov.bd`, `bdlaws.minlaw.gov.bd`, `minlaw.gov.bd`, `lawjustic.gov.bd`, `barcouncil.gov.bd`
  * **Tier 2 (Reputable Legal Press):** `thedailystar.net`, `dhakatribune.com`, `tbsnews.net`, `newagebd.net`
  * Strict signal filtering discards political commentary and non-legal articles.

---

## 🔌 Client Integration Guide

Anyone in the world can connect to this public MCP server in **under 1 minute** without downloading or hosting any code:

### 1. Cursor IDE / Codex (Recommended • 30 Seconds)

1. Open **Cursor** and navigate to **Settings** (`Ctrl + ,` or `Cmd + ,`) > **Features** > **MCP**.
2. Click **"+ Add New MCP Server"**.
3. Fill in:
   * **Name:** `bd-legal`
   * **Type:** `http` (or `sse`)
   * **URL:** `https://bd-legal-mcp-server-z1ea.onrender.com/mcp`
4. Click **Save**. A green indicator (🟢) will light up and register all 8 legal tools immediately.
5. In Cursor Chat / Composer, query directly with `@bd-legal`:
   ```text
   @bd-legal search_statutes for non-compete clauses under Bangladesh Contract Act
   ```

*(Alternatively, add to your project's `.cursor/mcp.json` or `~/.cursor/mcp.json`):*
```json
{
  "mcpServers": {
    "bd-legal": {
      "url": "https://bd-legal-mcp-server-z1ea.onrender.com/mcp"
    }
  }
}
```

---

### 2. Claude Desktop

1. Open **Claude Desktop** on Windows or Mac.
2. Go to **Settings** > **Developer** > click **"Edit Config"** (opens `claude_desktop_config.json`).
3. Add the server using `mcp-remote` (or `@modelcontextprotocol/server-fetch`):

```json
{
  "mcpServers": {
    "bd-legal": {
      "command": "npx",
      "args": [
        "-y",
        "mcp-remote",
        "https://bd-legal-mcp-server-z1ea.onrender.com/mcp"
      ]
    }
  }
}
```
4. Restart Claude Desktop. A **hammer (🔨) icon** will appear in the chat bar listing all 8 legal tools!

---

### 3. Quick cURL / Terminal Smoke Test (5 Seconds)

Test the live server directly from your terminal:
```bash
curl -s -X POST "https://bd-legal-mcp-server-z1ea.onrender.com/mcp" \
  -H "Content-Type: application/json" \
  -d '{"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "get_statute_by_section", "arguments": {"act_name": "The Contract Act, 1872", "section_number": "27"}}}'
```

---

### 4. LangChain / Custom Python Backend

Because the server runs in `stateless_http=True` and `json_response=True`, you can call MCP tools over standard HTTP POST requests:

```python
import httpx

MCP_SERVER_URL = "https://bd-legal-mcp-server-z1ea.onrender.com/mcp"

async def call_mcp_tool(tool_name: str, arguments: dict):
    payload = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {
            "name": tool_name,
            "arguments": arguments
        }
    }
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(MCP_SERVER_URL, json=payload)
        response.raise_for_status()
        return response.json()

# Example: Verify Section 27 of The Contract Act
# result = await call_mcp_tool("get_statute_by_section", {"act_name": "The Contract Act, 1872", "section_number": "27"})
```

---

## 💻 Local Setup & Development

### 1. Clone & Environment Setup

```bash
git clone https://github.com/mahmudulhasantasin/bd-legal-mcp-server.git
cd bd-legal-mcp-server

# Create virtual environment
python -m venv venv

# Activate virtual environment
# Windows:
.\venv\Scripts\activate
# Linux/macOS:
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

### 2. Configure Environment Variables

Create a `.env` file in the root directory:

```env
PORT=8000
QDRANT_URL=https://your-cluster.qdrant.io
QDRANT_API_KEY=your_qdrant_api_key
QDRANT_COLLECTION_NAME=bd_laws_e5_small
TAVILY_API_KEY=tvly-your_tavily_key
```

### 3. Run the Server

```bash
python mcp_server.py
```
The server will bind to `http://0.0.0.0:8000` with the MCP route at `/mcp` and health probe at `/health`.

---

## 🐳 Docker Deployment

The repository includes a ready-to-deploy `Dockerfile`:

```bash
# Build Docker image
docker build -t bd-legal-mcp-server .

# Run container
docker run -d -p 8000:8000 --env-file .env --name bd-legal-mcp bd-legal-mcp-server
```

---

## ⚙️ Environment Variables

| Variable | Required | Default | Description |
| :--- | :---: | :---: | :--- |
| `PORT` | No | `8000` | Port for Uvicorn server |
| `QDRANT_URL` | **Yes** | — | Qdrant Cloud cluster endpoint |
| `QDRANT_API_KEY` | **Yes** | — | Qdrant Cloud API Key with read permissions |
| `QDRANT_COLLECTION_NAME` | No | `bd_laws_e5_small` | Target collection name in Qdrant |
| `TAVILY_API_KEY` | No | — | Optional but strongly recommended for live High Court verdict search |

---

## 🛡️ Host Rotation & Maintenance SOP

Whenever Render redeploys the service under a **new host name** (e.g. during service rotation):

1. **Update Transport Security Allowlist in `mcp_server.py`:**
   Add the new host to both `allowed_hosts` and `allowed_origins` in `TransportSecuritySettings`. Failure to do so results in `HTTP 421 ("Invalid Host header")` due to FastMCP DNS-rebinding protection.
2. **Preserve Legacy Hosts:** Never remove past hostnames from the list to avoid breaking existing clients during gradual transitions.
3. **Commit & Push:** Deploy changes to GitHub (`Render auto-deploys within ~2.5 mins`).
4. **Smoke Test:**
   ```bash
   curl -s -X POST "https://<NEW_HOST>.onrender.com/mcp" \
     -H "Content-Type: application/json" \
     -d '{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "test", "version": "1.0"}}}'
   ```
5. **Update Backend Consumers:** Update `MCP_SERVER_URL` in `legal-copilot-backend` (`app/config.py`, `app/agents/qa_graph.py`, and `app/services/verifier.py`). Ensure the Render Dashboard environment variable for the backend service is updated if manually set.

---

## 📄 License & Maintainer

* **Repository:** Private / Proprietary
* **Maintainer:** [Mahmudul Hasan Tasin](https://github.com/mahmudulhasantasin)
* **Connected Ecosystem:** [Legal Copilot Bangladesh](https://github.com/mahmudulhasantasin/legal-copilot-backend)
