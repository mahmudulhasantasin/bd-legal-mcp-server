# 🇧🇩 Bangladesh Legal MCP Server

> 🔒 **Private Repository:** The source code for this server is currently private. If you require access, please contact the maintainer.

A specialized **Model Context Protocol (MCP)** server that provides AI models (like Claude, Cursor, and custom LangChain agents) with verified, hallucination-free access to Bangladesh Law.

This server acts as a bridge between AI models and a highly optimized Qdrant vector database containing statutory laws (bdlaws) and live web search for Supreme Court verdicts. 

---

## 🌐 Live Server URL
> Once deployed, the live endpoint for the AI to connect will be available here:
> `[https://your-render-app.onrender.com/sse](https://bd-legal-mcp-server.onrender.com/mcp)`

---

## ✨ Key Features & Tools

This MCP server exposes **3 core tools** to the AI:

1. **`get_statute_by_section`** 
   - **What it does:** Retrieves the exact verbatim text of a specific statutory section from the Qdrant database.
   - **Why it matters:** Prevents AI from hallucinating laws. If the AI asks for "Section 73 of Contract Act", it gets the exact legal text.
   - **Smart Matching:** Handles Bengali and English numerals, aliases, and sub-sections (e.g., "ধারা ২৬ক" -> "26A").

2. **`search_live_bd_judgements`**
   - **What it does:** Searches the live web for recent Bangladesh High Court / Supreme Court verdicts and legal news.
   - **Sources:** Prioritizes Tier-1 Government sites (`supremecourt.gov.bd`, `bdlaws.minlaw.gov.bd`) using Tavily API, with a free DuckDuckGo fallback. Filters out non-legal content automatically.

3. **`verify_legal_citation`**
   - **What it does:** Validates if a cited section actually exists in recognized Bangladeshi enactments.
   - **Why it matters:** Acts as an "Anti-Hallucination Checker" for AI-generated legal documents.

---

## 🛠️ Prerequisites

Before running this server, ensure you have:
*   **Python 3.10+** installed.
*   **Qdrant Cloud Account** (or self-hosted) with a populated collection of Bangladesh Laws.
*   **Tavily API Key** (Optional, but highly recommended for high-quality live search).

---

## 🚀 Local Setup & Installation

*(Note: Since the repository is private, ensure you have the source code files locally before proceeding.)*

1. **Create a virtual environment & install dependencies:**
   ```bash
   python -m venv venv
   # Windows:
   .\venv\Scripts\activate
   # Mac/Linux:
   source venv/bin/activate

   pip install -r requirements.txt
