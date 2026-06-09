"""Location and location-area API routes."""
from flask import Blueprint, jsonify, request, session

from services import location_policies as loc_policies
from web.auth_helpers import require_admin

locations_bp = Blueprint("locations", __name__)


@locations_bp.route("/api/locations", methods=["GET", "POST"])
def api_locations():
    if request.method == "GET":
        if not session.get("user"):
            return jsonify({"error": "Not logged in"}), 401
        return jsonify(loc_policies.get_locations())
    err, code = require_admin()
    if err is not None:
        return err, code
    data = request.get_json(silent=True) or {}
    loc_id = (data.get("id") or "").strip() or None
    name = (data.get("name") or "").strip()
    try:
        new_id = loc_policies.save_location(loc_id, name=name)
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    return jsonify({"ok": True, "id": new_id})


@locations_bp.route("/api/locations/<location_id>", methods=["DELETE"])
def api_delete_location(location_id):
    err, code = require_admin()
    if err is not None:
        return err, code
    if not loc_policies.delete_location(location_id or ""):
        return jsonify({"error": "Location not found"}), 404
    return jsonify({"ok": True})


@locations_bp.route("/api/locations/<location_id>/areas", methods=["GET"])
def api_location_areas(location_id):
    if not session.get("user"):
        return jsonify({"error": "Not logged in"}), 401
    return jsonify(loc_policies.get_location_areas(location_id or ""))


@locations_bp.route("/api/locations/areas/by-name")
def api_location_areas_by_name():
    if not session.get("user"):
        return jsonify({"error": "Not logged in"}), 401
    name = (request.args.get("location_name") or request.args.get("name") or "").strip()
    loc = loc_policies.find_location_by_name(name)
    areas = loc_policies.get_location_areas_by_name(name)
    return jsonify({"location": loc, "areas": areas})


@locations_bp.route("/api/locations/areas", methods=["POST"])
def api_save_location_area():
    err, code = require_admin()
    if err is not None:
        return err, code
    data = request.get_json(silent=True) or {}
    area_id = (data.get("id") or "").strip() or None
    location_id = (data.get("location_id") or "").strip()
    name = (data.get("name") or "").strip()
    rule = (data.get("rule") or "ppe").strip()
    try:
        new_id = loc_policies.save_location_area(
            area_id, location_id=location_id, name=name, rule=rule,
        )
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    return jsonify({"ok": True, "id": new_id})


@locations_bp.route("/api/locations/areas/<area_id>", methods=["DELETE"])
def api_delete_location_area(area_id):
    err, code = require_admin()
    if err is not None:
        return err, code
    if not loc_policies.delete_location_area(area_id or ""):
        return jsonify({"error": "Area not found"}), 404
    return jsonify({"ok": True})
