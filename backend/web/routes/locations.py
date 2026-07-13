"""Location and location-area API routes."""
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from services import location_policies as loc_policies
from web.auth_helpers import parse_json, require_admin, require_login

router = APIRouter(tags=["locations"])


@router.get("/api/locations")
def api_locations_get(request: Request):
    err = require_login(request)
    if err is not None:
        return err
    return loc_policies.get_locations()


@router.post("/api/locations")
async def api_locations_post(request: Request):
    err = require_admin(request)
    if err is not None:
        return err
    data = await parse_json(request)
    loc_id = (data.get("id") or "").strip() or None
    name = (data.get("name") or "").strip()
    try:
        new_id = loc_policies.save_location(loc_id, name=name)
    except ValueError as e:
        return JSONResponse({"error": str(e)}, status_code=400)
    from services import live_sync
    live_sync.bump_revision("location-save")
    return {"ok": True, "id": new_id}


@router.delete("/api/locations/{location_id}")
def api_delete_location(request: Request, location_id: str):
    err = require_admin(request)
    if err is not None:
        return err
    if not loc_policies.delete_location(location_id or ""):
        return JSONResponse({"error": "Location not found"}, status_code=404)
    from services import live_sync
    live_sync.bump_revision("location-delete")
    return {"ok": True}


@router.get("/api/locations/{location_id}/areas")
def api_location_areas(request: Request, location_id: str):
    err = require_login(request)
    if err is not None:
        return err
    return loc_policies.get_location_areas(location_id or "")


@router.get("/api/locations/areas/by-name")
def api_location_areas_by_name(request: Request):
    err = require_login(request)
    if err is not None:
        return err
    name = (request.query_params.get("location_name") or request.query_params.get("name") or "").strip()
    return {
        "location": loc_policies.find_location_by_name(name),
        "areas": loc_policies.get_location_areas_by_name(name),
    }


@router.post("/api/locations/areas")
async def api_save_location_area(request: Request):
    err = require_admin(request)
    if err is not None:
        return err
    data = await parse_json(request)
    area_id = (data.get("id") or "").strip() or None
    location_id = (data.get("location_id") or "").strip()
    name = (data.get("name") or "").strip()
    try:
        new_id = loc_policies.save_location_area(
            area_id, location_id=location_id, name=name,
        )
    except ValueError as e:
        return JSONResponse({"error": str(e)}, status_code=400)
    from services import live_sync
    live_sync.bump_revision("zone-save")
    return {"ok": True, "id": new_id}


@router.delete("/api/locations/areas/{area_id}")
def api_delete_location_area(request: Request, area_id: str):
    err = require_admin(request)
    if err is not None:
        return err
    if not loc_policies.delete_location_area(area_id or ""):
        return JSONResponse({"error": "Area not found"}, status_code=404)
    from services import live_sync
    live_sync.bump_revision("zone-delete")
    return {"ok": True}
