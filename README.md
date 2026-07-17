# S-Index backend

FastAPI service for calculating S-index scores from OpenAlex data.

## Local setup

Create and activate a virtual environment, then install the runtime dependencies:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

The service works with local frontend defaults out of the box. To configure an
OpenAlex API key, contact email, production CORS origins, or logging, copy the
tracked example and edit it without committing secrets:

```bash
cp .env.example .env
```

Run the development server from the repository root:

```bash
uvicorn src.main:app --reload
```

The API is available at `http://127.0.0.1:8000`, with interactive documentation
at `http://127.0.0.1:8000/docs`.

## Primary endpoints

- `GET /` — health check
- `GET /api/openalex/authors/search?q={name}` — author search
- `GET /api/openalex/authors/id/{openalex_id}/detail` — complete author calculation
- `GET /api/openalex/authors/orcid/{orcid}/detail` — complete author calculation by ORCID
- `GET /api/openalex/works/{work_id}/dataset-detail` — complete dataset calculation
- `GET /api/openalex/works/{work_id}/cited-by` — bounded citation browser with
  `total_count`, `returned_count`, and `truncated` metadata
- `GET /api/openalex/authors/random` — random author
- `GET /api/openalex/works/random-dataset` — random dataset

See `/docs` for the full set of compatibility and data-export endpoints.

## Result completeness

Successful S-index responses are complete. OpenAlex basic pagination supports up
to 10,000 works; records above that limit return a structured
`result_set_too_large` error instead of a partial score. Browse-only citation
responses may be partial and always state whether they were truncated.

## Checks

```bash
python -m pip install -r requirements-dev.txt
python -m compileall -q src
python -m unittest discover -v
ruff check src tests
```
