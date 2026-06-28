"""Token dashboard package.

Modules:
- extract:   read session DBs and normalize provider/model names
- aggregate: group records into chart-ready summaries
- render:    produce a standalone dark-themed HTML dashboard
- main:      orchestration pipeline (extract -> filter -> aggregate -> render)
- cli:       argparse front-end for ``python -m token_dashboard``
"""
