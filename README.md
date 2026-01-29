# S-Index

Repo for the s-index API thingy. 

## Set up

Clone the repo, then make a virtual environment for it where you please; perhaps in the project directory or the parent of it.

```bash
python3 -m venv path/to/venv
```

Next, use `pip` to install the dependencies.

```bash
python3 -m pip install -r requirements.txt
```

Once installed, you can run the server. If not already there, `cd` into the project directory. Then run:
```bash
fastapi dev main.py
``` 

## Available Endpoints

`/api/openalex/orcid` | Has ORCID, names, and OpenAlex ID (if available) -- no randomization

`/api/openalex/orcid/randomized` | Has ORCID, names, and OpenAlex ID (if available) -- randomized with the constraint of authors with an ORCID

`/api/openalex/id/randomized` | Has OpenAlex ID, names, ORCID (if available) -- randomized by choosing a random index

`/api/openalex/id/{openalex_id}` | Fetches more info on a specific author when given their OpenAlex ID

`/api/openalex/data?sample_size=10&seed=0&csv=false` | **Main endpoint** - Calculates S-index for a random sample of authors. Returns JSON by default, or CSV if `csv=true`. 