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

### OpenAlex API Key (Recommended)

The OpenAlex API requires an API key for full access:
- **Without a key:** 100 credits/day 
- **With a free key:** 100,000 credits/day

**Setup:**

1. Create a free account at [openalex.org](https://openalex.org)
2. Get your API key at [openalex.org/settings/api](https://openalex.org/settings/api)
3. Create a `.env` by copying the example file `env.example` or renaming it to `.env`:
4. Open `.env` and replace `your_api_key_here` with your actual API key
5. Save the file - the app loads it automatically on startup

> **Note:** The `.env` file is gitignored and will NOT be committed to version control, keeping your key private.

Once installed, you can run the server. If not already there, `cd` into the project directory. Then run:
```bash
fastapi dev main.py
``` 

## Available Endpoints

`/api/openalex/orcid` | Has ORCID, names, and OpenAlex ID (if available) -- no randomization

`/api/openalex/orcid/randomized` | Has ORCID, names, and OpenAlex ID (if available) -- randomized with the constraint of authors with an ORCID

`/api/openalex/id/randomized` | Has OpenAlex ID, names, ORCID (if available) -- randomized by choosing a random index

`/api/openalex/id/{openalex_id}` | Fetches more info on a specific author when given their OpenAlex ID

`/api/openalex/data?sample_size=10&seed=0&csv=false` | **Main endpoint** - Calculates S-index for a random sample of authors. Returns JSON by default, or CSV if `csv=true`. In either case, a csv file is also saved in the data folder as we calculate. 