# CivicPulse – documentation

Municipal Grievance Intelligence & Preventive Decision-Support System
B.Tech CSE final year project, ANITS Visakhapatnam (2023–27).

| Document | What it covers |
|---|---|
| [architecture.md](architecture.md) | Layers, modules, scheduled jobs, deployment, technology choices, security |
| [data-model.md](data-model.md) | ER diagram, tables, complaint life cycle |
| [api.md](api.md) | How the REST API works, role matrix, main endpoints |
| [sequences.md](sequences.md) | Sequence diagrams: submit, repair verification, forecast job, CSV import |
| [backend-chapter.md](backend-chapter.md) | Backend chapter for the project report (design, algorithms, testing, results) |
| [demo-script.md](demo-script.md) | 10-minute live demo, role by role, with preparation checklist |
| [../deploy/README.md](../deploy/README.md) | Production deployment with HTTPS |
| [runbooks/](runbooks/README.md) | Operations: deploy, roll back, restore, rotate secrets, incidents, add a ward or department |
| [../civicpulse-frontend/docs/](../civicpulse-frontend/docs/) | Frontend modules, synthetic dataset, demo-mode script |

## Diagrams

Every diagram is in [`diagrams/`](diagrams/) three times: the Mermaid source (`.mmd`, edit this), an SVG for the web
and a PNG at double resolution for Word or PowerPoint.

| Diagram | File |
|---|---|
| System architecture | `diagrams/architecture.png` |
| Deployment | `diagrams/deployment.png` |
| ER diagram (main tables) | `diagrams/er-overview.png` |
| Complaint life cycle (state diagram) | `diagrams/complaint-states.png` |
| Sequence – submit a complaint | `diagrams/seq-submit.png` |
| Sequence – repair evidence and verification | `diagrams/seq-verification.png` |
| Sequence – weekly forecast job | `diagrams/seq-forecast-job.png` |
| Sequence – CSV import | `diagrams/seq-import.png` |

To redraw after editing a `.mmd` file: `npx -p @mermaid-js/mermaid-cli mmdc -i x.mmd -o x.png -s 2 -b white`.

## Generated from the code

`docker compose exec backend python manage.py export_docs` writes three files to [`generated/`](generated/):

* `openapi.yaml` – the full OpenAPI 3 schema (import it into Postman or view it in https://editor.swagger.io)
* `api-endpoints.md` – every endpoint in one table
* `er-diagram.md` – the complete ER diagram with every column, built from the Django models

Run it again after changing models or endpoints, so the documents never drift from the code.
The interactive version of the API docs is at `/api/docs/` on any running server.
