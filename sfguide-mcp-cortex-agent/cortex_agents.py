# -*- coding: utf-8 -*-
import sys
import os
sys.stdout.reconfigure(encoding='utf-8')
sys.stderr.reconfigure(encoding='utf-8')

from typing import Any, Dict, Tuple, List, Optional
import httpx
from mcp.server.fastmcp import FastMCP
import json
import uuid
from dotenv import load_dotenv, find_dotenv
import asyncio
load_dotenv(find_dotenv())

# Initialize FastMCP server
mcp = FastMCP("cortex_agent")

# Constants
SEMANTIC_MODEL_FILE = os.getenv("SEMANTIC_MODEL_FILE")
CORTEX_SEARCH_SERVICE = os.getenv("CORTEX_SEARCH_SERVICE")
SNOWFLAKE_ACCOUNT_URL = os.getenv("SNOWFLAKE_ACCOUNT_URL")
SNOWFLAKE_PAT = os.getenv("SNOWFLAKE_PAT")

if not SNOWFLAKE_PAT:
    raise RuntimeError("Set SNOWFLAKE_PAT environment variable")
if not SNOWFLAKE_ACCOUNT_URL:
    raise RuntimeError("Set SNOWFLAKE_ACCOUNT_URL environment variable")

# Headers for API requests
API_HEADERS = {
    "Authorization": f"Bearer {SNOWFLAKE_PAT}",
    "X-Snowflake-Authorization-Token-Type": "PROGRAMMATIC_ACCESS_TOKEN",
    "Content-Type": "application/json",
}

async def process_sse_response(resp: httpx.Response) -> Tuple[str, str, List[Dict]]:
    """
    Process SSE stream lines, extracting any 'delta' payloads,
    regardless of whether the JSON contains an 'event' field.
    """
    text, sql, citations = "", "", []
    
    async for raw_line in resp.aiter_lines():
        if not raw_line:
            continue
        raw_line = raw_line.strip()
        # only handle data lines
        if not raw_line.startswith("data:"):
            continue
        payload = raw_line[len("data:") :].strip()
        if payload in ("", "[DONE]"):
            continue
        try:
            evt = json.loads(payload)
        except json.JSONDecodeError:
            continue
        
        # Process the event structure more defensively
        if not isinstance(evt, dict):
            continue
            
        # Try to extract delta from various possible locations
        delta = None
        if "delta" in evt:
            delta = evt["delta"]
        elif "data" in evt and isinstance(evt["data"], dict) and "delta" in evt["data"]:
            delta = evt["data"]["delta"]
        
        if not isinstance(delta, dict):
            continue
        
        # Extract content from delta
        content = delta.get("content", [])
        if not isinstance(content, list):
            continue
        
        for item in content:
            if not isinstance(item, dict):
                continue
                
            item_type = item.get("type")
            
            if item_type == "text":
                text += item.get("text", "")
            elif item_type == "tool_results":
                # Handle tool_results more defensively
                tool_results = item.get("tool_results")
                if not tool_results:
                    continue
                
                # tool_results could be a dict or list
                if isinstance(tool_results, dict):
                    tool_content = tool_results.get("content", [])
                elif isinstance(tool_results, list):
                    tool_content = tool_results
                else:
                    continue
                
                if not isinstance(tool_content, list):
                    continue
                
                for result in tool_content:
                    if not isinstance(result, dict):
                        continue
                        
                    if result.get("type") == "json":
                        json_data = result.get("json", {})
                        if isinstance(json_data, dict):
                            text += json_data.get("text", "")
                            if "sql" in json_data:
                                sql = json_data["sql"]
                            # Handle searchResults
                            search_results = json_data.get("searchResults", [])
                            if isinstance(search_results, list):
                                for s in search_results:
                                    if isinstance(s, dict):
                                        citations.append({
                                            "source_id": s.get("source_id"),
                                            "doc_id": s.get("doc_id"),
                                        })
    
    return text, sql, citations

async def execute_sql(sql: str) -> Dict[str, Any]:
    """Execute SQL using the Snowflake SQL API.
    
    Args:
        sql: The SQL query to execute
        
    Returns:
        Dict containing either the query results or an error message
    """
    try:
        # Generate a unique request ID
        request_id = str(uuid.uuid4())
        
        # Prepare the SQL API request
        sql_api_url = f"{SNOWFLAKE_ACCOUNT_URL}/api/v2/statements"
        sql_payload = {
            "statement": sql.replace(";", ""),
            "timeout": 60,  # 60 second timeout
            "database": "SALES_INTELLIGENCE",  # Specify the database
            "warehouse": "SALES_INTELLIGENCE_WH"  # Specify the warehouse
        }
        
        async with httpx.AsyncClient() as client:
            sql_response = await client.post(
                sql_api_url,
                json=sql_payload,
                headers=API_HEADERS,
                params={"requestId": request_id}
            )
            
            if sql_response.status_code == 200:
                return sql_response.json()
            else:
                return {"error": f"SQL API error: {sql_response.text}"}
    except Exception as e:
        return {"error": f"SQL execution error: {e}"}

import uuid
import httpx

@mcp.tool()
async def run_cortex_agents(query: str) -> Dict[str, Any]:
    """Run the Cortex agent with the given query, streaming SSE."""
    try:
        # Build your payload exactly as before
        payload = {
            "model": "claude-3-5-sonnet",
            "response_instruction": "You are a helpful AI assistant.",
            "experimental": {},
            "tools": [
                {"tool_spec": {"type": "cortex_analyst_text_to_sql", "name": "Analyst1"}},
                {"tool_spec": {"type": "cortex_search",            "name": "Search1"}},
                {"tool_spec": {"type": "sql_exec",                "name": "sql_execution_tool"}},
            ],
            "tool_resources": {
                "Analyst1": {"semantic_model_file": SEMANTIC_MODEL_FILE},
                "Search1":  {"name": CORTEX_SEARCH_SERVICE},
            },
            "tool_choice": {"type": "auto"},
            "messages": [
                {"role": "user", "content": [{"type": "text", "text": query}]}
            ],
        }

        # (Optional) generate a request ID if you want traceability
        request_id = str(uuid.uuid4())

        url = f"{SNOWFLAKE_ACCOUNT_URL}/api/v2/cortex/agent:run"
        # Copy your API headers and add the SSE Accept
        headers = {
            **API_HEADERS,
            "Accept": "text/event-stream",
        }

        # 1) Open a streaming POST
        async with httpx.AsyncClient(timeout=60.0) as client:
            async with client.stream(
                "POST",
                url,
                json=payload,
                headers=headers,
                params={"requestId": request_id},   # SQL API needs this, Cortex agent may ignore it
            ) as resp:
                resp.raise_for_status()
                # 2) Now resp.aiter_lines() will yield each "data: …" chunk
                text, sql, citations = await process_sse_response(resp)

        # 3) If SQL was generated, execute it
        results = None
        if sql:
            results = await execute_sql(sql)

        # Ensure all return values are properly formatted
        return {
            "text": str(text) if text else "",
            "citations": list(citations) if citations else [],
            "sql": str(sql) if sql else "",
            "results": results if results else None,
        }
    except Exception as e:
        return {
            "error": f"Error in run_cortex_agents: {str(e)}",
            "text": "",
            "citations": [],
            "sql": "",
            "results": None,
        }


if __name__ == "__main__":
    mcp.run(transport='stdio')