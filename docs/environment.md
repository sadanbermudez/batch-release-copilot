# Environment

| Platform | Access | Notes |
| --- | --- | --- |
| Databricks Free Edition | CLI profile `brc` (OAuth, browser login), CLI v1.30.0 | Catalog `workspace`; Serverless Starter Warehouse (2X-Small). Foundation model endpoints: gpt-oss-120b/20b, qwen3-next-80b, qwen35-122b, llama-3.3-70b, llama-4-maverick, gemma-3-12b; embeddings gte-large-en, qwen3-embedding-0.6b |
| Snowflake trial | Key-pair JWT, config in `.secrets/snowflake.toml` (gitignored) | Region AWS eu-west-3; warehouse COMPUTE_WH. Cortex AI needs a card on file (trial credits still pay) and may need cross-region inference |

No secrets are stored in this repo.
