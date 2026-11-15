import os
import re
import logging
import asyncio
from typing import List, Dict, Any, Optional
from urllib.parse import urlparse

from dotenv import load_dotenv
load_dotenv()

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from duckduckgo_search import DDGS
from qdrant_client import QdrantClient, models
from tavily import TavilyClient

from legal_normalizer import resolve_act_robust, get_section_variants

logger = logging.getLogger("legal_mcp_server")
logging.basicConfig(level=logging.INFO)

# ✅ DNS Rebinding Protection allowlist setup
security = TransportSecuritySettings(
    enable_dns_rebinding_protection=True,
    allowed_hosts=[
        "bd-legal-mcp-server.onrender.com",
        "localhost:*",
        "127.0.0.1:*",
        "0.0.0.0:*"
    ],
    allowed_origins=[
        "https://bd-legal-mcp-server.onrender.com",
        "http://localhost:*",
        "http://127.0.0.1:*"
    ]
)

# ✅ Initialize FastMCP with security settings
# json_response=True + stateless_http=True (2026-11-15):
# Render-to-Render proxy buffers/disconnects the SSE GET stream, so tool responses
# delivered via "202 Accepted + SSE" never reached the backend (verified in both
# services' logs: server processed CallToolRequest + ran Qdrant, client never got it).
# Inline JSON responses make every call self-contained in the POST body — no SSE
# dependency, proxy-safe. Stateless mode drops session pinning (proxy-safe too).
mcp = FastMCP(
    "Bangladesh-Legal-MCP",
    transport_security=security,
    json_response=True,
    stateless_http=True,
)
from starlette.responses import JSONResponse

# ✅ UptimeRobot-এর জন্য হালকা Health Check Endpoint
@mcp.custom_route("/health", methods=["GET", "HEAD"])
async def health_check(request):
    return JSONResponse({"status": "ok", "service": "MCP Server"})

TAVILY_API_KEY = os.getenv("TAVILY_API_KEY")
QDRANT_URL = os.getenv("QDRANT_URL")
QDRANT_API_KEY = os.getenv("QDRANT_API_KEY")
COLLECTION_NAME = os.getenv("QDRANT_COLLECTION_NAME", "bd_laws_e5_small")

if not QDRANT_URL or not QDRANT_API_KEY:
    raise ValueError("Missing QDRANT_URL or QDRANT_API_KEY in .env")

_tavily_client = TavilyClient(api_key=TAVILY_API_KEY) if TAVILY_API_KEY else None

qdrant_client = QdrantClient(
    url=QDRANT_URL,
    api_key=QDRANT_API_KEY,
    cloud_inference=True
)

TIER1_DOMAINS = ["supremecourt.gov.bd", "bdlaws.minlaw.gov.bd", "minlaw.gov.bd", "lawjustic.gov.bd", "barcouncil.gov.bd"]
TIER2_DOMAINS = ["thedailystar.net", "dhakatribune.com", "tbsnews.net", "newagebd.net"]
ALLOWED_DOMAINS = set(TIER1_DOMAINS + TIER2_DOMAINS)

LEGAL_SIGNALS = ("court", "verdict", "judgment", "ruling", "appeal", "writ", "supreme court", "section", "act", "statute", "আদালত", "রায়", "মামলা", "আইন")

def _is_allowed(href: str) -> bool:
    try:
        host = (urlparse(href).hostname or "").lower()
        return any(host == d or host.endswith("." + d) for d in ALLOWED_DOMAINS)
    except Exception:
        return False

def _looks_legal(*parts: str) -> bool:
    text = " ".join(p for p in parts if p).lower()
    return any(k in text for k in LEGAL_SIGNALS)

def _tavily_search_sync(query: str, domains: List[str], n: int) -> List[Dict[str, Any]]:
    if not _tavily_client:
        return []
    try:
        resp = _tavily_client.search(query=query, include_domains=domains, search_depth="basic", max_results=n)
        return resp.get("results", [])
    except Exception as exc:
        logger.warning(f"[Tavily] Search failed: {exc}")
        return []

def _ddg_one_site_sync(query: str, site: str, n: int) -> List[Dict[str, Any]]:
    try:
        with DDGS() as ddgs:
            return list(ddgs.text(f"{query} site:{site}", max_results=n, region="bd-en"))
    except Exception as exc:
        return []

@mcp.tool()
async def search_live_bd_judgements(query: str, max_results: int = 4) -> List[Dict[str, Any]]:
    """Searches for recent Bangladesh High Court / Supreme Court verdicts."""
    if not query or not query.strip():
        return []

    # ✅ ULTIMATE FIX: Extract ONLY English words from the messy hybrid query
    # This guarantees we send a short, clean query to Tavily/DDGS
    english_words = re.findall(r'[a-zA-Z0-9]+', query)
    
    if english_words:
        # Take only the first 8 English words to avoid token/search overload
        clean_query = " ".join(english_words[:8])
    else:
        # If for some reason there are NO English words (pure Bengali fallback)
        stop_words = ["এর", "সাথে", "সম্পৃক্ত", "সাম্প্রতিক", "কোনো", "রায়", "বা", "লাইভ", "কেস", "ল", "খুঁজে", "দাও", "আইন", "ধারা", "অনুচ্ছেদ"]
        clean_q = query
        for w in stop_words:
            clean_q = clean_q.replace(w, "")
        clean_query = " ".join(clean_q.split()[:8])

    clean_query = f"Bangladesh Supreme Court verdict {clean_query}".strip()
    logger.info(f"[MCP Search] Formatted Query: {clean_query}")

    seen = set()
    merged = []

    def _add_results(results, tier, source_name):
        for r in results:
            if len(merged) >= max_results:
                return
            url = r.get("url") or r.get("href") or ""
            title = r.get("title") or "Legal Update"
            snippet = r.get("content") or r.get("body") or ""
            
            # ✅ Clean snippet (Remove markdown headers, newlines, and sidebar junk)
            snippet = re.sub(r'#+\s*', '', snippet)   
            snippet = re.sub(r'[\r\n]+', ' ', snippet).strip() 
            snippet = re.sub(r'\s+', ' ', snippet)    

            if not url or url in seen or not _is_allowed(url):
                continue
            if not _looks_legal(title, snippet):
                continue
            seen.add(url)
            # ✅ Limit snippet length to avoid AI token overload
            merged.append({"title": title, "snippet": snippet[:500], "reference_url": url, "source": source_name, "tier": tier})

    if _tavily_client:
        t1_res = await asyncio.to_thread(_tavily_search_sync, clean_query, TIER1_DOMAINS, max_results)
        _add_results(t1_res, tier=1, source_name="Tavily/Gov")

    if _tavily_client and len(merged) < max_results:
        t2_res = await asyncio.to_thread(_tavily_search_sync, clean_query, TIER2_DOMAINS, max_results)
        _add_results(t2_res, tier=2, source_name="Tavily/News")

    if not merged:
        for site in TIER1_DOMAINS[:4]:
            d_res = await asyncio.to_thread(_ddg_one_site_sync, clean_query, site, 2)
            _add_results(d_res, tier=1, source_name="DDGS/Gov")

    return merged[:max_results]

@mcp.tool()
def get_statute_by_section(act_name: str, section_number: str) -> Dict[str, Any]:
    """Directly retrieves the verbatim text of an exact statutory section from Qdrant."""
    act_stored = resolve_act_robust(act_name)
    sec_variants = get_section_variants(section_number) or [section_number.strip()]

    must_conditions = [models.FieldCondition(key="metadata.section_norm", match=models.MatchAny(any=sec_variants))]
    if act_stored:
        must_conditions.insert(0, models.FieldCondition(key="metadata.act_norm", match=models.MatchValue(value=act_stored)))

    try:
        scroll_result, _ = qdrant_client.scroll(
            collection_name=COLLECTION_NAME,
            scroll_filter=models.Filter(must=must_conditions),
            limit=5,
            with_payload=True,
            with_vectors=False
        )

        for point in scroll_result:
            payload = point.payload or {}
            metadata = payload.get("metadata", {})
            if not act_stored and act_name and act_name.lower() not in metadata.get("act", "").lower():
                continue

            return {
                "found": True,
                "act": metadata.get("act", ""),
                "section": metadata.get("section", f"Section {section_number}"),
                "title": metadata.get("title", ""),
                "verbatim_text": payload.get("text", "") or payload.get("content", ""),
                "status": "Verified against Bangladesh Statutory Gazette"
            }
    except Exception as exc:
        logger.error(f"[MCP] Statute lookup failed: {exc}")

    return {"found": False, "message": f"Section {section_number} not found under {act_name}.", "status": "Unverified"}

@mcp.tool()
def verify_legal_citation(statute_act: str, cited_section: str) -> Dict[str, Any]:
    """Validates whether a cited section actually exists in recognized Bangladeshi enactments."""
    lookup = get_statute_by_section(act_name=statute_act, section_number=cited_section)
    if lookup.get("found"):
        return {"valid": True, "act": lookup["act"], "section": lookup["section"], "title": lookup["title"], "confidence": 1.0}
    return {"valid": False, "reason": f"No authentic statutory record found for {cited_section} of {statute_act}.", "confidence": 0.0}

if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("PORT", 8000))
    
    app = mcp.streamable_http_app()
    
    uvicorn.run(app, host="0.0.0.0", port=port)