"""
NA Tours Reviews API — Vercel Python Serverless
GET  /api/reviews  — list reviews (paginated, filtered, sorted)
POST /api/reviews  — create a review (with up to 5 base64 photos → Cloudinary)
"""

from http.server import BaseHTTPRequestHandler
import json
import os
import base64
import urllib.request
import urllib.parse
from datetime import datetime, timezone

# ── MongoDB Atlas REST API helper ─────────────────────────────────────────────
# Uses the Atlas Data API (no driver needed, works in serverless)
MONGO_URL      = os.environ.get("MONGODB_URI", "")          # Atlas connection string URI
MONGO_DB       = os.environ.get("MONGODB_DB", "natours")
MONGO_COLL     = os.environ.get("MONGODB_COLLECTION", "reviews")
ATLAS_API_URL  = os.environ.get("ATLAS_API_URL", "")        # e.g. https://data.mongodb-api.com/app/data-xxxxx/endpoint/data/v1
ATLAS_API_KEY  = os.environ.get("ATLAS_API_KEY", "")

# ── Cloudinary ────────────────────────────────────────────────────────────────
CLOUDINARY_CLOUD  = os.environ.get("CLOUDINARY_CLOUD_NAME", "")
CLOUDINARY_PRESET = os.environ.get("CLOUDINARY_UPLOAD_PRESET", "natours_reviews")  # unsigned preset


def _atlas(action: str, payload: dict) -> dict:
    """Call MongoDB Atlas Data API."""
    url = f"{ATLAS_API_URL}/action/{action}"
    body = json.dumps({
        "dataSource": "Cluster0",
        "database":   MONGO_DB,
        "collection": MONGO_COLL,
        **payload,
    }).encode()
    req = urllib.request.Request(
        url,
        data=body,
        headers={
            "Content-Type":  "application/json",
            "Access-Control-Request-Headers": "*",
            "api-key": ATLAS_API_KEY,
        },
        method="POST",
    )
    with urllib.request.urlopen(req) as r:
        return json.loads(r.read())


def _upload_to_cloudinary(b64_data: str, mime: str, filename: str) -> str:
    """Upload a base64 image to Cloudinary (unsigned preset). Returns secure URL."""
    upload_url = f"https://api.cloudinary.com/v1_1/{CLOUDINARY_CLOUD}/image/upload"
    data_uri = f"data:{mime};base64,{b64_data}"
    payload = urllib.parse.urlencode({
        "file":           data_uri,
        "upload_preset":  CLOUDINARY_PRESET,
        "folder":         "natours_reviews",
    }).encode()
    req = urllib.request.Request(upload_url, data=payload, method="POST")
    with urllib.request.urlopen(req) as r:
        result = json.loads(r.read())
    return result["secure_url"]


def _cors_headers():
    return {
        "Access-Control-Allow-Origin":  "*",
        "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
        "Access-Control-Allow-Headers": "Content-Type",
        "Content-Type": "application/json",
    }


def _json_response(handler, status: int, body: dict):
    payload = json.dumps(body, default=str).encode()
    handler.send_response(status)
    for k, v in _cors_headers().items():
        handler.send_header(k, v)
    handler.send_header("Content-Length", str(len(payload)))
    handler.end_headers()
    handler.wfile.write(payload)


# ── Request handler ───────────────────────────────────────────────────────────

class handler(BaseHTTPRequestHandler):

    def log_message(self, *args):
        pass  # silence default logging

    def do_OPTIONS(self):
        self.send_response(200)
        for k, v in _cors_headers().items():
            self.send_header(k, v)
        self.end_headers()

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        qs     = urllib.parse.parse_qs(parsed.query)

        try:
            page  = max(1, int(qs.get("page",  ["1"])[0]))
            limit = min(20, max(1, int(qs.get("limit", ["8"])[0])))
            sort  = qs.get("sort",   ["newest"])[0]
            rat   = qs.get("rating", [None])[0]

            skip = (page - 1) * limit

            # Build filter
            filt = {}
            if rat:
                filt["rating"] = {"$eq": int(rat)}

            # Sort
            sort_map = {
                "newest":  [("created_at", -1)],
                "oldest":  [("created_at",  1)],
                "highest": [("rating",     -1), ("created_at", -1)],
                "lowest":  [("rating",      1), ("created_at", -1)],
            }
            sort_spec = sort_map.get(sort, sort_map["newest"])
            sort_doc  = {k: v for k, v in sort_spec}

            # Total count
            count_res    = _atlas("count", {"filter": filt})
            total        = count_res.get("count", 0)

            # Fetch page
            find_res = _atlas("find", {
                "filter": filt,
                "sort":   sort_doc,
                "skip":   skip,
                "limit":  limit,
            })
            reviews = find_res.get("documents", [])

            # Convert ObjectId to string
            for r in reviews:
                if "_id" in r and isinstance(r["_id"], dict):
                    r["_id"] = r["_id"].get("$oid", str(r["_id"]))

            # Rating breakdown + avg
            agg_res = _atlas("aggregate", {
                "pipeline": [
                    {"$group": {
                        "_id":        "$rating",
                        "count":      {"$sum": 1},
                        "total_stars":{"$sum": "$rating"},
                    }},
                ]
            })
            breakdown = {}
            total_stars = 0
            total_all   = 0
            for doc in agg_res.get("documents", []):
                star = doc["_id"]
                cnt  = doc["count"]
                breakdown[star] = cnt
                total_stars    += doc.get("total_stars", star * cnt)
                total_all      += cnt

            avg_rating = round(total_stars / total_all, 1) if total_all else 0

            _json_response(self, 200, {
                "reviews":          reviews,
                "total":            total,
                "total_reviews":    total_all,
                "pages":            max(1, -(-total // limit)),  # ceiling div
                "page":             page,
                "avg_rating":       avg_rating,
                "rating_breakdown": breakdown,
            })

        except Exception as exc:
            _json_response(self, 500, {"error": str(exc)})

    def do_POST(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
            body   = json.loads(self.rfile.read(length))

            # ── Validate ──────────────────────────────────────────────────
            name   = (body.get("name")  or "").strip()
            title  = (body.get("title") or "").strip()
            text   = (body.get("body")  or "").strip()
            rating = int(body.get("rating", 0))

            if not name:
                return _json_response(self, 400, {"error": "Name is required."})
            if not (1 <= rating <= 5):
                return _json_response(self, 400, {"error": "Rating must be 1–5."})
            if len(title) < 3:
                return _json_response(self, 400, {"error": "Title too short (min 3 chars)."})
            if len(text) < 10:
                return _json_response(self, 400, {"error": "Review too short (min 10 chars)."})

            # ── Upload photos ─────────────────────────────────────────────
            raw_photos = body.get("photos", [])[:MAX_PHOTOS := 5]
            photo_urls = []
            for p in raw_photos:
                if not isinstance(p, dict):
                    continue
                b64  = p.get("data", "")
                mime = p.get("mime", "image/jpeg")
                fname = p.get("name", "photo.jpg")
                if b64 and CLOUDINARY_CLOUD:
                    try:
                        url = _upload_to_cloudinary(b64, mime, fname)
                        photo_urls.append(url)
                    except Exception:
                        pass  # skip failed uploads silently

            # ── Insert ────────────────────────────────────────────────────
            doc = {
                "name":       name,
                "rating":     rating,
                "title":      title,
                "body":       text,
                "photos":     photo_urls,
                "trip_date":  (body.get("trip_date") or "").strip() or None,
                "trip_type":  (body.get("trip_type") or "").strip() or None,
                "created_at": datetime.now(timezone.utc).isoformat(),
            }

            insert_res = _atlas("insertOne", {"document": doc})
            inserted_id = insert_res.get("insertedId", "")
            doc["_id"] = inserted_id

            _json_response(self, 201, {"ok": True, "review": doc})

        except Exception as exc:
            _json_response(self, 500, {"error": str(exc)})
