# REST API Reference (`docs/API.md`)

Base URL (local default): `http://127.0.0.1:8000`

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/api/health` | Service status, offline mode indicator, MCP server name |
| `GET` | `/api/projects` | List all available sample, evaluation, and uploaded projects |
| `GET` | `/api/projects/{project_id}` | Ingested `ProjectBundle`, persisted jobs, and human review states |
| `POST` | `/api/projects/{project_id}/analyze` | Run or retrieve idempotent checkpointed ECMR assessment job |
| `POST` | `/api/projects/{project_id}/delta` | Independently invoke Delta Intelligence |
| `POST` | `/api/projects/{project_id}/impact` | Independently invoke Impact Intelligence |
| `POST` | `/api/projects/{project_id}/recovery` | Independently invoke Recovery Intelligence |
| `POST` | `/api/projects/{project_id}/simulate` | Run Counterfactual Simulator (`CounterfactualRequest` JSON body) |
| `GET` | `/api/jobs/{job_id}` | Inspect persistent SQLite job checkpoints and outputs |
| `GET` | `/api/projects/{project_id}/documents/{filename}` | Inspect canonical PDF pages, CSV rows, or raw file download (`?raw=true`) |
| `POST` | `/api/projects/{project_id}/reviews` | Persist human acknowledgement or RFI dispatch authorization |
| `GET` | `/api/projects/{project_id}/reviews` | List persisted human review decisions |
| `POST` | `/api/upload` | Bring-Your-Own-Documents multipart upload + immediate assessment |
| `GET` | `/api/projects/{project_id}/certificate.pdf` | Download audit-ready **Procurement Change Decision Certificate** (PDF) |
| `GET` | `/api/projects/{project_id}/certificate.json` | Retrieve machine-readable Decision Certificate (JSON) |
| `GET` | `/api/templates/{template_name}` | Download CSV templates (`purchase_orders.csv`, `schedule.csv`, `recovery_catalog.csv`) |
| `GET` | `/api/benchmarks` | Retrieve authoritative evaluation results from `results/RESULTS.json` |
