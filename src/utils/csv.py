import io

import pandas as pd
from fastapi.responses import StreamingResponse


def construct_csv(data: list[dict], filename: str = "openalex_data.csv") -> StreamingResponse:
    df = pd.DataFrame(data)
    buf = io.StringIO()
    df.to_csv(buf, index=False)
    buf.seek(0)

    return StreamingResponse(
        buf,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
