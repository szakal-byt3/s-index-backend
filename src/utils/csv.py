def constructCSV(data) -> StreamingResponse:
    df = pd.DataFrame(data)
    buf = io.StringIO()
    df.to_csv(buf, index=False)
    buf.seek(0)

    return StreamingResponse(
        buf,
        media_type="text/csv",
        headers={
            "Content-Disposition": 'attachment; filename="openalex_data.csv"'
        }
    )