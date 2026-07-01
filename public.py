from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel
from urllib.error import HTTPError, URLError
from urllib.parse import quote_plus
from urllib.request import Request, urlopen

from rag import router as rag_router

router = APIRouter(tags=["linkedin"])
router.include_router(rag_router)

@router.get("/linkedin/search")
def linkedin_search(
    first_name: str = Query(..., description="Employee first name"),
    last_name: str = Query(..., description="Employee last name")
):
    first_name = first_name.strip() if isinstance(first_name, str) else ""
    last_name = last_name.strip() if isinstance(last_name, str) else ""

    if not first_name or not last_name:
        raise HTTPException(
            status_code=400,
            detail="first_name and last_name are required"
        )

    name = f"{first_name} {last_name}"
    keywords = quote_plus(name)

    return {
        "name": name,
        "linkedin_search_url": (
            f"https://www.linkedin.com/search/results/people/?keywords={keywords}"
        )
    }

class ProfileSelection(BaseModel):
    linkedin_url: str

@router.post("/linkedin/download")
def download_linkedin_profile(profile: ProfileSelection):
    linkedin_url = profile.linkedin_url.strip() if isinstance(profile.linkedin_url, str) else ""

    if not linkedin_url:
        raise HTTPException(status_code=400, detail="linkedin_url cannot be empty")

    request = Request(
        linkedin_url,
        headers={
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/126.0.0.0 Safari/537.36"
            ),
            "Accept-Language": "en-US,en;q=0.9",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        },
    )

    try:
        with urlopen(request, timeout=20) as response:
            page_bytes = response.read()
            media_type = response.headers.get_content_type() or "text/html"
    except HTTPError as exc:
        raise HTTPException(
            status_code=exc.code if 400 <= exc.code < 600 else 502,
            detail=f"Unable to fetch LinkedIn profile: {exc.reason}",
        )
    except URLError as exc:
        raise HTTPException(status_code=502, detail=f"Unable to fetch LinkedIn profile: {exc.reason}")
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Error fetching LinkedIn profile: {exc}")

    return Response(
        content=page_bytes,
        media_type=media_type,
        headers={"Content-Disposition": 'attachment; filename="linkedin-profile.html"'},
    )

