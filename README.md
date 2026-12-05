# Zynu-Websearch

Universal keyless web-search and page-fetch MCP server. Works with any AI agent that supports the Model Context Protocol.

## Why Zynu-Websearch

- **Universal**: Works with Claude, Cursor, Continue, Zed, Codeium, GitHub Copilot, and any MCP-compatible client
- **Keyless**: 27 search engines, zero API keys required
- **Fast**: Parallel fan-out, reciprocal rank fusion, 5-minute caching
- **Safe**: SSRF protection, circuit breakers, rate limiting, redirect validation
- **Flexible**: stdio, HTTP, and SSE transports; engine groups; site filters; query-focused reading

## Quick Start

### Install

```bash
pip install zynu-websearch
# or with optional PDF support
pip install zynu-websearch[pdf]
```

### Run as MCP Server (stdio)

```bash
zynu-websearch
```

### Register with Your Agent

**Claude Code**
```bash
claude mcp add zynu-websearch --scope user -- zynu-websearch
```

**Cursor** (`.cursor/mcp.json`)
```json
{
  "mcpServers": {
    "zynu-websearch": {
      "command": "zynu-websearch"
    }
  }
}
```

**Continue** (`~/.continue/config.json`)
```json
{
  "mcpServers": {
    "zynu-websearch": {
      "command": "zynu-websearch"
    }
  }
}
```

**Zed** (`~/.config/zed/settings.json`)
```json
{
  "mcp": {
    "servers": {
      "zynu-websearch": {
        "command": "zynu-websearch"
      }
    }
  }
}
```

**Any MCP Client**
```json
{
  "mcpServers": {
    "zynu-websearch": {
      "command": "zynu-websearch"
    }
  }
}
```

### Run as HTTP/SSE Server

```bash
zynu-websearch --transport http --port 8000
# or SSE
zynu-websearch --transport sse --port 8000
```

## Tools Exposed

| Tool | Description |
|------|-------------|
| `web_search` | Multi-engine search with RRF fusion |
| `search_engine` | Single engine raw results |
| `fetch_url` | Fetch page → markdown/text/HTML |
| `multi_fetch` | Concurrent fetch up to 12 URLs |
| `list_engines` | Enabled engines, groups, disabled reasons |
| `check_engines` | Live health check with timings |
| `suggest` | Query autocomplete |
| `expand_query` | Routing + query variants |
| `server_info` | Version, cache stats, limits |

## Search Engines (27, All Keyless)

### Web (HTML)
- **brave** — Independent index, best quality
- **bing** — Broad coverage
- **yahoo** — Bing backend
- **duckduckgo** — Lite HTML, no JS
- **wiby** — Independent/small sites
- **marginalia** — Small web focus

### Web (API)
- **wikipedia** — Article search
- **wikinews** — News articles
- **wikidata** — Structured entities
- **mwmbl** — Open search API

### News (RSS)
- **bingnews** — Structured XML, decoded redirects
- **gnews** — Google News RSS, publisher URLs extracted

### Code
- **github** — Code search (rate limited)
- **gitlab** — Global search
- **stackexchange** — Stack Overflow
- **npm** — Package registry
- **crates** — Rust crates

### Social
- **hn** — Hacker News via Algolia
- **lemmy** — Federated search

### Groups
Use `engines="group"` to search a category:
`web`, `news`, `code`, `academic`, `social`, `media`, `reference`, `indie`, `all`, `fast`, `api`

## Configuration

All settings via environment variables:

| Variable | Default | Description |
|----------|---------|-------------|
| `ZYNU_WEBSEARCH_TIMEOUT` | 20 | Request timeout (seconds) |
| `ZYNU_WEBSEARCH_FETCH_TIMEOUT` | 30 | Page fetch timeout |
| `ZYNU_WEBSEARCH_RETRIES` | 2 | Retry attempts |
| `ZYNU_WEBSEARCH_CONCURRENCY` | 8 | Parallel workers |
| `ZYNU_WEBSEARCH_CACHE` | 1 | Enable TTL cache |
| `ZYNU_WEBSEARCH_SEARCH_TTL` | 300 | Search cache TTL (seconds) |
| `ZYNU_WEBSEARCH_FETCH_TTL` | 900 | Fetch cache TTL |
| `ZYNU_WEBSEARCH_MAX_RESULTS` | 50 | Result limit cap |
| `ZYNU_WEBSEARCH_MAX_DOWNLOAD` | 5MB | Max download per fetch |
| `ZYNU_WEBSEARCH_ALLOW_PRIVATE` | 0 | Allow private IPs (SSRF risk) |
| `ZYNU_WEBSEARCH_RELEVANCE_FILTER` | 1 | Drop off-topic results |
| `ZYNU_WEBSEARCH_PROXY` | — | Proxy URL |

## CLI Usage

```bash
zynu-websearch --version
zynu-websearch --list [--verbose]
zynu-websearch --selftest [--query "..."] [--timeout 15]
zynu-websearch --search "query" [--engines web,news] [--limit 10] [--site github.com]
zynu-websearch --fetch URL [--max-chars 20000] [--fmt markdown|text|html]
zynu-websearch --transport http --host 0.0.0.0 --port 8000
```

## Architecture

```
┌─────────────┐     ┌──────────────┐     ┌─────────────┐
│ MCP Client  │────▶│  MCP Server  │────▶│  Engines    │
│ (Any Agent) │     │  (stdio/HTTP)│     │  (27 total) │
└─────────────┘     └──────┬───────┘     └──────┬──────┘
                           │                    │
                    ┌──────▼──────┐     ┌───────▼───────┐
                    │  Fusion     │     │  Safety       │
                    │  (RRF +     │     │  (SSRF,       │
                    │  Agreement) │     │  Circuit      │
                    └─────────────┘     │  Breakers)    │
                                        └───────────────┘
```

### Reciprocal Rank Fusion
Results from multiple engines fused by `score = Σ 1/(k + rank)`. Agreement tracked per index family (Bing/Yahoo/DDG = 1 independent signal).

### Off-Topic Filtering
Results sharing no significant terms with query dropped before fusion. If all engines return off-topic, call errors instead of returning junk.

### SSRF Protection
- Only HTTP/HTTPS, ports 80/443/8080/8443
- Hostname resolved; all addresses must be public
- Redirects followed manually with re-validation at each hop
- Streamed with 5MB limit

## Testing

```bash
# Unit tests (offline)
pytest tests/ -q

# Live network tests
pytest tests/ -q -m live

# Full engine health check
zynu-websearch --selftest
```

## License

MIT — see [LICENSE](LICENSE)

## Links

- **Documentation**: https://izynu.github.io/Zynu-Websearch
- **Repository**: https://github.com/izynu/Zynu-Websearch
- **Issues**: https://github.com/izynu/Zynu-Websearch/issues
