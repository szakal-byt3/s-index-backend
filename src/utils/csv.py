import csv
import io

from fastapi.responses import StreamingResponse


def construct_csv(data: list[dict], filename: str = "openalex_data.csv") -> StreamingResponse:
    buf = io.StringIO()
    fieldnames = list(dict.fromkeys(key for row in data for key in row))
    if fieldnames:
        writer = csv.DictWriter(buf, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(data)
    buf.seek(0)

    return StreamingResponse(
        buf,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
