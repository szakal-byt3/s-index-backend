async def get_datacite_orcids():
    url = "https://api.test.datacite.org/dois?random=true&page[size]=1000"
    client = app.state.http
    res = await client.get(url)