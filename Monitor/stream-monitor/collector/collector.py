# Copyright 2022 Adobe. All rights reserved.
# This file is licensed to you under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License. You may obtain a copy
# of the License at http://www.apache.org/licenses/LICENSE-2.0

# Unless required by applicable law or agreed to in writing, software distributed under
# the License is distributed on an "AS IS" BASIS, WITHOUT WARRANTIES OR REPRESENTATIONS
# OF ANY KIND, either express or implied. See the License for the specific language
# governing permissions and limitations under the License.
import os
import sys
import re
import time
import json
import requests
import schedule
from datetime import datetime, timedelta, timezone
from dateutil import parser as dtparse
from influxdb_client import InfluxDBClient, Point, WriteOptions
from influxdb_client.client.write_api import SYNCHRONOUS
from urllib.parse import urlencode, urlunparse
from typing import Optional, List, Dict, Set
import jwt

# ---------- Logging: make stdout line-buffered ----------
try:
    sys.stdout.reconfigure(line_buffering=True)  # Python 3.7+
except Exception:
    pass

# ========================= AEP SERVICE ACCOUNT AUTH =========================
class AEPAuthenticator:
    """
    Handles Adobe Experience Platform authentication.
    Supports two modes:
    1. OAuth Server-to-Server (recommended, modern)
    2. JWT Service Account (legacy)
    """
    
    def __init__(self):
        # OAuth Server-to-Server credentials (modern approach)
        self.client_id = os.getenv("AEP_CLIENT_ID")
        self.client_secret = os.getenv("AEP_CLIENT_SECRET")
        self.scopes = os.getenv("AEP_SCOPES", "openid,AdobeID,read_organizations,additional_info.projectedProductContext,additional_info.job_function")
        self.token_url = os.getenv("AEP_TOKEN_URL", "https://ims-na1.adobelogin.com/ims/token/v3")
        
        # JWT Service Account credentials (legacy)
        self.technical_account_id = os.getenv("AEP_TECHNICAL_ACCOUNT_ID")
        self.org_id = os.getenv("AEP_ORG_ID")
        self.private_key = os.getenv("AEP_PRIVATE_KEY")
        self.private_key_file = os.getenv("AEP_PRIVATE_KEY_FILE")
        self.jwt_token_url = os.getenv("AEP_JWT_TOKEN_URL", "https://ims-na1.adobelogin.com/ims/exchange/jwt")
        self.jwt_metascopes = os.getenv("AEP_JWT_METASCOPES", "ent_dataservices_sdk")
        
        # Manual token (existing approach)
        self.manual_token = os.getenv("AEP_BEARER_TOKEN")
        
        # Token cache
        self.access_token = None
        self.token_expires_at = 0
        
        # Determine auth mode
        self.auth_mode = self._determine_auth_mode()
        
    def _determine_auth_mode(self) -> str:
        """Determine which authentication mode to use based on available credentials."""
        if self.manual_token:
            print("[auth] Using manual bearer token")
            return "manual"
        elif self.client_id and self.client_secret:
            print("[auth] Using OAuth Server-to-Server authentication")
            return "oauth"
        elif self.technical_account_id and (self.private_key or self.private_key_file):
            print("[auth] Using JWT Service Account authentication (legacy)")
            return "jwt"
        else:
            raise ValueError(
                "No valid AEP authentication credentials found. Please provide either:\n"
                "1. AEP_BEARER_TOKEN (manual token), or\n"
                "2. AEP_CLIENT_ID + AEP_CLIENT_SECRET (OAuth Server-to-Server), or\n"
                "3. AEP_TECHNICAL_ACCOUNT_ID + AEP_PRIVATE_KEY (JWT Service Account)"
            )
    
    def _load_private_key(self) -> str:
        """Load private key from env var or file."""
        if self.private_key:
            return self.private_key
        elif self.private_key_file:
            with open(self.private_key_file, 'r') as f:
                return f.read()
        else:
            raise ValueError("No private key found. Set AEP_PRIVATE_KEY or AEP_PRIVATE_KEY_FILE")
    
    def _get_oauth_token(self) -> str:
        """Get access token using OAuth Server-to-Server (modern method)."""
        print(f"[auth] Requesting OAuth token from {self.token_url}")
        
        payload = {
            'grant_type': 'client_credentials',
            'client_id': self.client_id,
            'client_secret': self.client_secret,
            'scope': self.scopes
        }
        
        try:
            response = requests.post(self.token_url, data=payload, timeout=30)
            response.raise_for_status()
            data = response.json()
            
            self.access_token = data['access_token']
            # OAuth tokens typically expire in 24 hours, but we'll refresh earlier
            expires_in = data.get('expires_in', 86400)  # default 24h
            self.token_expires_at = time.time() + (expires_in - 300)  # refresh 5 min early
            
            print(f"[auth] OAuth token obtained successfully (expires in {expires_in}s)")
            return self.access_token
            
        except requests.exceptions.RequestException as e:
            raise RuntimeError(f"Failed to obtain OAuth token: {e}")
    
    def _get_jwt_token(self) -> str:
        """Get access token using JWT Service Account (legacy method)."""
        print(f"[auth] Generating JWT token for technical account {self.technical_account_id}")
        
        # Load private key
        private_key_text = self._load_private_key()
        
        # JWT payload
        jwt_payload = {
            "exp": int(time.time()) + 86400,  # 24 hours
            "iss": self.org_id,
            "sub": self.technical_account_id,
            "aud": f"https://ims-na1.adobelogin.com/c/{self.client_id}",
            f"https://ims-na1.adobelogin.com/s/{self.jwt_metascopes}": True
        }
        
        # Sign JWT
        try:
            encoded_jwt = jwt.encode(
                jwt_payload,
                private_key_text,
                algorithm='RS256'
            )
        except Exception as e:
            raise RuntimeError(f"Failed to generate JWT: {e}")
        
        # Exchange JWT for access token
        print(f"[auth] Exchanging JWT for access token at {self.jwt_token_url}")
        
        payload = {
            'client_id': self.client_id,
            'client_secret': self.client_secret,
            'jwt_token': encoded_jwt
        }
        
        try:
            response = requests.post(self.jwt_token_url, data=payload, timeout=30)
            response.raise_for_status()
            data = response.json()
            
            self.access_token = data['access_token']
            expires_in = data.get('expires_in', 86400)
            self.token_expires_at = time.time() + (expires_in - 300)
            
            print(f"[auth] JWT access token obtained successfully (expires in {expires_in}s)")
            return self.access_token
            
        except requests.exceptions.RequestException as e:
            raise RuntimeError(f"Failed to exchange JWT for access token: {e}")
    
    def get_access_token(self) -> str:
        """
        Get a valid access token, refreshing if necessary.
        Returns the token to use for API calls.
        """
        # If using manual token, return it directly
        if self.auth_mode == "manual":
            return self.manual_token
        
        # Check if we have a cached token that's still valid
        if self.access_token and time.time() < self.token_expires_at:
            return self.access_token
        
        # Token expired or doesn't exist, get a new one
        print("[auth] Token expired or missing, obtaining new token...")
        
        if self.auth_mode == "oauth":
            return self._get_oauth_token()
        elif self.auth_mode == "jwt":
            return self._get_jwt_token()
        else:
            raise RuntimeError(f"Unknown auth mode: {self.auth_mode}")

# Global authenticator instance
_authenticator = None

def get_aep_token() -> str:
    """Get current valid AEP access token."""
    global _authenticator
    if _authenticator is None:
        _authenticator = AEPAuthenticator()
    return _authenticator.get_access_token()

# ========================= AEP AUTH / HEADERS =========================
AEP_URL = os.getenv("AEP_API_URL")
AEP_ORG = os.getenv("AEP_ORG_ID")
AEP_KEY = os.getenv("AEP_API_KEY")
AEP_SANDBOX = os.getenv("AEP_SANDBOX")
# AEP_TOKEN is now obtained dynamically via get_aep_token()

# ========================= METRICS (unlimited, grouped) =========================
# Read all metrics from environment (supports unlimited via numbering)
def _load_all_metrics():
    """Load all configured metrics from environment variables."""
    metrics = []
    # First 4 with backward compatibility
    if os.getenv("AEP_METRIC_NAME"):
        metrics.append(os.getenv("AEP_METRIC_NAME"))
    if os.getenv("AEP_METRIC_NAME_2"):
        metrics.append(os.getenv("AEP_METRIC_NAME_2"))
    
    # METRIC_3 and METRIC_4 with defaults for backward compatibility
    metrics.append(os.getenv(
    "AEP_METRIC_NAME_3",
    "timeseries.profileservice.streaming.segmentation.segment.profiles.disqualified"
    ))
    metrics.append(os.getenv(
    "AEP_METRIC_NAME_4",
    "timeseries.profileservice.streaming.segmentation.segment.timers.profiles.qualified"
    ))
    
    # Support unlimited metrics (METRIC_5, METRIC_6, etc.)
    i = 5
    while True:
        metric = os.getenv(f"AEP_METRIC_NAME_{i}")
        if not metric:
            break
        metrics.append(metric)
        i += 1
    
    # Remove None values and return
    return [m for m in metrics if m]

ALL_METRICS = _load_all_metrics()

# Separate metrics into groups (segmentation vs ingestion vs dataflow)
SEGMENTATION_METRICS = [m for m in ALL_METRICS if "segmentation" in m.lower()]
INGESTION_METRICS = [m for m in ALL_METRICS if "ingestion" in m.lower()]
DATAFLOW_METRICS = [m for m in ALL_METRICS if "dataflow" in m.lower() or "rps" in m.lower()]

print(f"[config] Loaded {len(ALL_METRICS)} total metrics:")
print(f"[config]   - Segmentation: {len(SEGMENTATION_METRICS)} metrics")
print(f"[config]   - Ingestion: {len(INGESTION_METRICS)} metrics")
print(f"[config]   - Dataflow/RPS: {len(DATAFLOW_METRICS)} metrics")

# Keep old variable names for backward compatibility
AEP_METRIC  = ALL_METRICS[0] if len(ALL_METRICS) > 0 else None
AEP_METRIC2 = ALL_METRICS[1] if len(ALL_METRICS) > 1 else None
AEP_METRIC3 = ALL_METRICS[2] if len(ALL_METRICS) > 2 else None
AEP_METRIC4 = ALL_METRICS[3] if len(ALL_METRICS) > 3 else None

AEP_AGG = os.getenv("AEP_AGGREGATOR", "sum")
AEP_GRAN = os.getenv("AEP_GRANULARITY", "hour")
AEP_METRIC_GROUPBY = os.getenv("AEP_METRIC_GROUPBY", "true").lower() == "true"

# ========================= FILTER (manual mode) =========================
FLT_NAME   = os.getenv("AEP_FILTER_NAME")   # e.g., "segmentId"
FLT_VALUE  = os.getenv("AEP_FILTER_VALUE")  # newline-separated IDs
FLT_GROUPBY = os.getenv("AEP_FILTER_GROUPBY", "true").lower() == "true"

# ========================= AUTO-DISCOVER AUDIENCES =========================
AEP_DISCOVER_SEGMENTS = os.getenv("AEP_DISCOVER_SEGMENTS", "false").lower() == "true"

# Verbose discovery & body dump (to file)
AEP_DISCOVERY_VERBOSE   = os.getenv("AEP_DISCOVERY_VERBOSE", "true").lower() == "true"
AEP_DISCOVERY_DUMP_BODY = os.getenv("AEP_DISCOVERY_DUMP_BODY", "false").lower() == "true"

# Pagination mode: auto (default), offset, pageindex
AEP_PAGINATION_MODE = os.getenv("AEP_PAGINATION_MODE", "auto").lower()

# Build the default list URL via a function to avoid HTML-escaped '&' and guarantee property= usage
def default_segments_list_url() -> str:
    base = "https://platform.adobe.io/data/core/ups/audiences"
    q = [
        ("property", "evaluationInfo.continuous.enabled==true"),
        ("property", "lifecycleState==published"),
        ("limit", "100"),
        ("start", "0"),
        ("sort", "updateTime:desc"),
    ]
    return f"{base}?{urlencode(q, doseq=True)}"

AEP_SEGMENTS_LIST_URL = os.getenv("AEP_SEGMENTS_LIST_URL") or default_segments_list_url()

AEP_SEGMENTS_INCLUDE_IDS = os.getenv("AEP_SEGMENTS_INCLUDE_IDS") or ""
AEP_SEGMENTS_NAME_INCLUDE_REGEX = os.getenv("AEP_SEGMENTS_NAME_INCLUDE_REGEX") or ""
AEP_SEGMENTS_NAME_EXCLUDE_REGEX = os.getenv("AEP_SEGMENTS_NAME_EXCLUDE_REGEX") or ""
AEP_SPLIT_SEGMENTS = os.getenv("AEP_SPLIT_SEGMENTS", "true").lower() == "true"
AEP_MAX_SEGMENTS_PER_CALL = int(os.getenv("AEP_MAX_SEGMENTS_PER_CALL", "50"))
AEP_SEGMENTS_CACHE_TTL = int(os.getenv("AEP_SEGMENTS_CACHE_TTL", "1800"))  # seconds

# Force logical filtering client-side (as safety net)
AEP_AUDIENCES_REQUIRE_CONTINUOUS = os.getenv("AEP_AUDIENCES_REQUIRE_CONTINUOUS", "true").lower() == "true"
AEP_AUDIENCES_REQUIRE_PUBLISHED  = os.getenv("AEP_AUDIENCES_REQUIRE_PUBLISHED",  "true").lower() == "true"

# ========================= SCHEDULING / TZ =========================
TZ = os.getenv("AEP_TIMEZONE", "UTC")
SCHEDULE_MIN = os.getenv("SCHEDULE_AT_MINUTE", "05")

# ========================= INFLUX =========================
INFLUX_URL   = os.getenv("INFLUX_URL")
INFLUX_ORG   = os.getenv("INFLUX_ORG")
INFLUX_BUCKET= os.getenv("INFLUX_BUCKET")
INFLUX_TOKEN = os.getenv("INFLUX_TOKEN")

# Backfill controls
BACKFILL_ON_START = os.getenv("AEP_BACKFILL_ON_START", "true").lower() == "true"
BACKFILL_HOURS = int(os.getenv("AEP_BACKFILL_HOURS", "24"))

# ========================= HTTP SESSION =========================
session = requests.Session()

def update_session_headers():
    """Update session headers with current access token."""
    token = get_aep_token()
    session.headers.update({
        "Authorization": f"Bearer {token}",
        "x-gw-ims-org-id": AEP_ORG,
        "x-api-key": AEP_KEY,
        "x-sandbox-name": AEP_SANDBOX,
        "Accept": "application/json",
        "Content-Type": "application/json",
    })
    session.timeout = 60

# Initialize session headers
update_session_headers()

# In-process cache of discovered audiences
_SEG_CACHE: Dict[str, object] = {"ts": 0.0, "entries": []}  # entries: list of dicts

# ========================= TIME HELPERS =========================
def compute_prev_full_hour_utc(now_utc: datetime):
    end = now_utc.replace(minute=0, second=0, microsecond=0) - timedelta(seconds=1)
    start = end.replace(minute=0, second=0, microsecond=0)
    return start, end

def compute_prev_hour_start(now_utc: datetime) -> datetime:
    return now_utc.replace(minute=0, second=0, microsecond=0) - timedelta(hours=1)

def compute_backfill_range_ending_prev_hour(now_utc: datetime, hours: int):
    prev_hour = compute_prev_hour_start(now_utc)
    start_utc = prev_hour - timedelta(hours=hours - 1)
    end_utc = prev_hour + timedelta(hours=1) - timedelta(seconds=1)
    return start_utc, end_utc

# ========================= AUDIENCE JSON HELPERS =========================
def _find_audience_items(resp_json):
    if isinstance(resp_json, list):
        return resp_json
    if isinstance(resp_json, dict):
        for key in ("items", "children", "audiences", "results", "data", "content"):
            v = resp_json.get(key)
            if isinstance(v, list):
                return v
    return None

def _extract_entries(obj):
    """Extract audience-like dicts from typical UPS response: looks under common list keys and filters by shape."""
    items = _find_audience_items(obj) or []
    out = []
    for o in items:
        if not isinstance(o, dict):
            continue
        _id = o.get("id")
        if not isinstance(_id, str):
            continue
        typ = (o.get("type") or "").strip()
        ls  = o.get("lifecycleState")
        ei  = o.get("evaluationInfo")
        looks = (typ in ("SegmentDefinition", "ExternalSegment")) or (ls is not None) or isinstance(ei, dict)
        if looks:
            out.append({
                "id": _id,
                "name": o.get("name",""),
                "lifecycleState": ls if ls is not None else o.get("lifecycle_state",""),
                "evaluationInfo": ei if isinstance(ei, dict) else o.get("evaluation_info", {}),
            })
    return out

def _client_side_keep(entry: Dict[str, object]) -> bool:
    """Apply logical filters: continuous==true and lifecycleState==published (if configured)."""
    if AEP_AUDIENCES_REQUIRE_PUBLISHED:
        ls = (entry.get("lifecycleState") or "").lower()  # type: ignore[attr-defined]
        if ls != "published":
            return False
    if AEP_AUDIENCES_REQUIRE_CONTINUOUS:
        ev = entry.get("evaluationInfo") or {}  # type: ignore[attr-defined]
        cont = None
        if isinstance(ev, dict):
            c = ev.get("continuous")
            if isinstance(c, dict):
                cont = c.get("enabled")
        return bool(cont is True)
    return True

def _apply_id_and_name_filters(entries: List[Dict[str, object]]) -> List[str]:
    by_id: Dict[str, str] = {e["id"]: (e.get("name") or "") for e in entries if "id" in e}  # type: ignore[index]
    if AEP_SEGMENTS_INCLUDE_IDS:
        allow: Set[str] = {s for s in AEP_SEGMENTS_INCLUDE_IDS.split("\n") if s}
        by_id = {i: n for i, n in by_id.items() if i in allow}
    if AEP_SEGMENTS_NAME_INCLUDE_REGEX:
        inc = re.compile(AEP_SEGMENTS_NAME_INCLUDE_REGEX, re.IGNORECASE)
        by_id = {i: n for i, n in by_id.items() if inc.search(n)}
    if AEP_SEGMENTS_NAME_EXCLUDE_REGEX:
        exc = re.compile(AEP_SEGMENTS_NAME_EXCLUDE_REGEX, re.IGNORECASE)
        by_id = {i: n for i, n in by_id.items() if not exc.search(n)}
    return sorted(by_id.keys())

# ========================= URL NORMALIZATION / BUILDERS =========================
def _audiences_base_and_query(url_or_none: Optional[str]):
    """
    Returns (base, query_dict) always using property= filters for lifecycle/continuous.
    If user supplied a URL, we parse and correct it; otherwise use defaults.
    """
    # We prefer property-based filters
    base = "https://platform.adobe.io/data/core/ups/audiences"
    q: List[tuple] = [
        ("property", "evaluationInfo.continuous.enabled==true"),
        ("property", "lifecycleState==published"),
        ("limit", "100"),
        ("start", "0"),
        ("sort", "updateTime:desc"),
    ]
    # If user-supplied URL exists, we keep additional params but correct lifecycle/continuous
    if url_or_none:
        # naive parse of query by splitting on '?'
        try:
            path, query = url_or_none.split("?", 1)
        except ValueError:
            path, query = url_or_none, ""
        if path.strip():
            base = path.strip()
        # parse pairs
        pairs = []
        for part in query.split("&"):
            if not part:
                continue
            kv = part.split("=", 1)
            key = kv[0]
            val = kv[1] if len(kv) > 1 else ""
            pairs.append((key, val))
        # Build dict-like but keep duplicates
        # Remove any plain lifecycleState param (undocumented equality) and use property= instead
        out = []
        saw_cont = False
        saw_life = False
        for k, v in pairs:
            kl = k.lower()
            if kl == "lifecyclestate":
                # drop, we will enforce via property=
                continue
            if kl == "property" and v.startswith("evaluationInfo.continuous.enabled"):
                saw_cont = True
            if kl == "property" and v.startswith("lifecycleState"):
                saw_life = True
            out.append((k, v))
        pairs = out
        if not saw_cont:
            pairs.append(("property", "evaluationInfo.continuous.enabled==true"))
        if not saw_life:
            pairs.append(("property", "lifecycleState==published"))
        # ensure limit/start/sort exist
        keys = [k for k,_ in pairs]
        if "limit" not in keys: pairs.append(("limit", "100"))
        if "start" not in keys: pairs.append(("start", "0"))
        if "sort"  not in keys: pairs.append(("sort", "updateTime:desc"))
        q = pairs
    return base, q

# ========================= DISCOVERY (robust pagination) =========================
def _fetch_audiences_all_pages(url: str) -> List[Dict[str, object]]:
    """
    Robust pager:
    - Try offset mode first (start is offset; next page start += count).
    - If we get count=0 on a follow-up page with no 'total'/'_page.next', retry using page-index (start = page_index).
    """
    base, q_pairs = _audiences_base_and_query(url)
    # Start mode
    mode = AEP_PAGINATION_MODE  # auto | offset | pageindex
    page_index_mode = (mode == "pageindex")
    offset_mode      = (mode == "offset")
    auto_mode        = (mode == "auto" or mode not in ("offset", "pageindex"))

    # current positions
    # We'll keep a separate 'start' value per mode
    def build_url(start_value: int) -> str:
        pairs = []
        seen_start = False
        for k, v in q_pairs:
            if k.lower() == "start":
                pairs.append(("start", str(start_value)))
                seen_start = True
            else:
                pairs.append((k, v))
        if not seen_start:
            pairs.append(("start", str(start_value)))
        return urlunparse(("https", base.replace("https://","").replace("http://",""),
                           "", "", urlencode(pairs, doseq=True), ""))

    # Aggregate
    all_entries: List[Dict[str, object]] = []
    seen_ids: Set[str] = set()

    # initial starts
    offset_start = 0
    page_index   = 0
    active_mode  = "offset" if offset_mode else ("pageindex" if page_index_mode else "offset")  # auto starts in offset

    # safety
    max_pages = 500

    for _ in range(max_pages):
        if active_mode == "offset":
            url_page = build_url(offset_start)
        else:
            url_page = build_url(page_index)

        # Log prepared URL & headers like Postman
        if AEP_DISCOVERY_VERBOSE:
            mk = (AEP_KEY[:6] + '...') if AEP_KEY else 'MISSING'
            current_token = get_aep_token()
            mt = (current_token[:6] + '...') if current_token else 'MISSING'
            print(f"[discover] GET {url_page}")
            print(f"[discover] Headers: x-gw-ims-org-id={AEP_ORG} x-sandbox-name={AEP_SANDBOX} x-api-key={mk} Authorization=Bearer {mt}")

        # Refresh token if needed
        update_session_headers()
        r = session.get(url_page)
        if r.status_code >= 400:
            print(f"[discover] {r.status_code} on {url_page} :: {r.text[:300]}")
            r.raise_for_status()
        data = r.json()

        meta = data.get("_page") or data.get("page") or {}
        total = data.get("total") or meta.get("total")
        limit_resp = data.get("limit") or meta.get("limit")
        start_resp = data.get("start") or meta.get("start")
        items = _find_audience_items(data)
        entries = _extract_entries(data)
        count = len(entries)

        # Postman-like response meta line
        pages_total = None
        try:
            if total is not None and limit_resp is not None:
                pages_total = (int(total) + int(limit_resp) - 1) // int(limit_resp)
        except Exception:
            pages_total = None

        if AEP_DISCOVERY_VERBOSE:
            sr = start_resp if start_resp is not None else (offset_start if active_mode=="offset" else page_index)
            print(f"[discover] RESP status={r.status_code} count={count} total={total} start={sr} limit={limit_resp} pages={pages_total}")

        if AEP_DISCOVERY_DUMP_BODY:
            fname = f"last_audiences_page_{sr}.json"
            try:
                with open(fname, "w", encoding="utf-8") as fh:
                    fh.write(r.text)
                print(f"[discover] Saved response body to {fname} ({len(r.text)} bytes)")
            except Exception as e:
                print(f"[discover] Could not save response body: {e}")

        # aggregate
        for e in entries:
            eid = e.get("id")
            if eid and eid not in seen_ids:
                all_entries.append(e)
                seen_ids.add(eid)

        # termination checks
        if count == 0:
            # In auto mode, if we’re in offset and the server gave no total/next, try page-index
            if auto_mode and active_mode == "offset" and total is None and meta.get("next") is None and (offset_start >= (int(limit_resp) if limit_resp else 1)):
                # switch and retry with page-index starting at 1 (second page)
                active_mode = "pageindex"
                page_index = 1  # we already fetched page 0
                continue
            # otherwise we’re done
            break

        # advance page
        if active_mode == "offset":
            # advance by items length OR 'limit' if items not exposed
            step = len(items) if isinstance(items, list) and len(items) > 0 else count
            if step <= 0:
                break
            offset_start += step
            # If we have total and consumed it, stop
            try:
                if total is not None and offset_start >= int(total):
                    break
            except Exception:
                pass
            # If fewer than limit returned and no total, we assume last page
            try:
                if limit_resp is not None and count < int(limit_resp):
                    break
            except Exception:
                pass
        else:
            # page-index mode
            page_index += 1
            # If server sent total and we can infer page count, stop when page_index reaches pages_total
            try:
                if pages_total is not None and page_index >= int(pages_total):
                    break
            except Exception:
                pass

    return all_entries

def _strip_property_filter_from_url(url: str) -> str:
    # not used in the main path anymore, but keep for parity
    try:
        base, q_pairs = _audiences_base_and_query(url)
        # drop only property filters (client-side filter will apply), keep limit/start/sort
        out = []
        for k, v in q_pairs:
            if k.lower() == "property":
                continue
            out.append((k, v))
        return urlunparse(("https", base.replace("https://","").replace("http://",""), "", "", urlencode(out, doseq=True), ""))
    except Exception:
        return url

# ========================= AUDIENCE DISCOVERY =========================
def discover_audiences() -> List[str]:
    """
    GET audiences from UPS endpoint with robust pagination and client-side filtering.
    Also logs exact request URL and response meta like Postman.
    """
    try:
        entries = _fetch_audiences_all_pages(AEP_SEGMENTS_LIST_URL)
        if AEP_DISCOVERY_VERBOSE:
            print(f"[discover] Found {len(entries)} audience-like objects before client filters")
        kept_stage1 = [e for e in entries if _client_side_keep(e)]
        if AEP_DISCOVERY_VERBOSE:
            print(f"[discover] After client-side continuous/published filters: {len(kept_stage1)} kept")
        ids = _apply_id_and_name_filters(kept_stage1)
        if AEP_DISCOVERY_VERBOSE:
            print(f"[discover] After ID/name regex filters: {len(ids)} kept")
        if ids:
            print(f"[{datetime.utcnow().isoformat()}Z] Audiences discovered={len(entries)} kept={len(ids)} (direct).")
            return ids
        raise RuntimeError("Audience discovery yielded zero IDs after filtering.")
    except Exception as e:
        raise RuntimeError(f"Audience discovery failed: {e}")

def get_segment_ids() -> List[str]:
    # Return the list of segment IDs to query (discovery or manual).
    if AEP_DISCOVER_SEGMENTS:
        now = time.time()
        if (now - _SEG_CACHE["ts"] > AEP_SEGMENTS_CACHE_TTL) or not _SEG_CACHE["entries"]:
            ids = discover_audiences()
            _SEG_CACHE["entries"] = [{"id": seg_id} for seg_id in ids]
            _SEG_CACHE["ts"] = now
            if AEP_DISCOVERY_VERBOSE:
                print(f"[discover] Cache refreshed with {len(ids)} IDs")
        return [e["id"] for e in _SEG_CACHE["entries"]]  # type: ignore[index]
    # Manual mode (newline-separated)
    if (FLT_NAME or "segmentId") and FLT_VALUE:
        manual = [s for s in FLT_VALUE.split('|') if s]
        if AEP_DISCOVERY_VERBOSE:
            print(f"[manual] Using {len(manual)} IDs from FLT_VALUE")
        return manual
    return []

def _segment_chunks(ids: List[str]) -> List[str]:
    if not ids:
        return []
    sep = '|'  # AEP expects newline-separated for multi-select filters
    if not AEP_SPLIT_SEGMENTS or len(ids) <= AEP_MAX_SEGMENTS_PER_CALL:
        return [sep.join(ids)]
    out: List[str] = []
    for i in range(0, len(ids), AEP_MAX_SEGMENTS_PER_CALL):
        out.append(sep.join(ids[i:i + AEP_MAX_SEGMENTS_PER_CALL]))
    return out

# ========================= EFFICIENT DATASET DISCOVERY (FLOWSPEC-FIRST APPROACH) =========================
_streaming_datasets_cache = {}
_last_dataset_discovery_time = 0
DATASET_CACHE_TTL = 3600  # 1 hour

def discover_streaming_datasets_via_flowspecs():
    """
    Efficient discovery: Start with streaming flowSpecs, then get flows for each.
    
    Flow:
    1. GET /flowSpecs?property=attributes.frequency==streaming (get ~5-10 streaming flowSpecs)
    2. For each flowSpecId: GET /flows?property=flowSpec.id=={flowSpecId} (get flows using it)
    3. For each flow: extract targetConnectionIds
    4. For each targetConnectionId: GET /targetConnections/{id} to get dataSetId
    """
    global _streaming_datasets_cache, _last_dataset_discovery_time
    
    # Return cached results if still valid
    if time.time() - _last_dataset_discovery_time < DATASET_CACHE_TTL and _streaming_datasets_cache:
        print(f"[dataset-discovery] Using cached streaming datasets ({len(_streaming_datasets_cache)} datasets)")
        return _streaming_datasets_cache
    
    print(f"[dataset-discovery] Discovering streaming datasets (flowSpec-first approach)...")
    
    datasets = {}
    
    try:
        # Step 1: Get all streaming flowSpecs
        print(f"[dataset-discovery] Step 1: GET /flowSpecs with frequency==streaming")
        flowspecs_url = f"https://platform.adobe.io/data/foundation/flowservice/flowSpecs?property=attributes.frequency==streaming"
        
        response = session.get(flowspecs_url)
        response.raise_for_status()
        flowspecs_data = response.json()
        flowspecs = flowspecs_data.get("items", [])
        
        print(f"[dataset-discovery] Found {len(flowspecs)} streaming flowSpecs")
        
        # Step 2: Build comma-separated list of all flowSpecIds
        flowspec_ids = [fs.get("id") for fs in flowspecs if fs.get("id")]
        flowspec_ids_str = ",".join(flowspec_ids)
        
        print(f"[dataset-discovery] Step 2: GET /flows with {len(flowspec_ids)} flowSpecIds AND time filter")
        
        # Calculate 24 hours ago in epoch milliseconds
        now_ms = int(time.time() * 1000)
        cutoff_ms = now_ms - (24 * 60 * 60 * 1000)
        
        print(f"[dataset-discovery] Filtering flows: flowSpec.id in [{len(flowspec_ids)} IDs] AND lastRunDetails.startedAtUTC > {cutoff_ms}")
        
        # Get ALL flows for ALL streaming flowSpecs in ONE call, filtered by last 24h
        flows_url = f"https://platform.adobe.io/data/foundation/flowservice/flows?property=flowSpec.id=={flowspec_ids_str}&property=lastRunDetails.startedAtUTC>{cutoff_ms}&limit=100"
        
        flows_response = session.get(flows_url)
        flows_response.raise_for_status()
        flows_data = flows_response.json()
        flows = flows_data.get("items", [])
        
        print(f"[dataset-discovery] Found {len(flows)} flows (active in last 24h, using streaming flowSpecs)")
        
        # Step 3: For each flow, get targetConnectionIds and datasets
        print(f"[dataset-discovery] Step 3: Processing {len(flows)} flows to extract datasets")
        
        for flow_idx, flow in enumerate(flows, 1):
            try:
                flow_id = flow.get("id")
                flow_name = flow.get("name", "Unknown")
                
                if flow_idx % 10 == 0:
                    print(f"[dataset-discovery]   [{flow_idx}/{len(flows)}] Processing flows...")
                
                # Get full flow details to get targetConnectionIds
                flow_detail_url = f"https://platform.adobe.io/data/foundation/flowservice/flows/{flow_id}"
                flow_detail_response = session.get(flow_detail_url)
                flow_detail_response.raise_for_status()
                flow_detail_data = flow_detail_response.json()
                
                flow_detail = flow_detail_data["items"][0] if "items" in flow_detail_data else flow_detail_data
                
                # Get flowSpecId for reference
                flow_spec = flow_detail.get("flowSpec", {})
                flowspec_id = flow_spec.get("id") if isinstance(flow_spec, dict) else flow_spec
                
                target_connection_ids = flow_detail.get("targetConnectionIds", [])
                if not target_connection_ids:
                    continue
                
                # Step 4: Get dataset ID from each target connection
                for target_conn_id in target_connection_ids:
                    try:
                        target_url = f"https://platform.adobe.io/data/foundation/flowservice/targetConnections/{target_conn_id}"
                        target_response = session.get(target_url)
                        target_response.raise_for_status()
                        target_data = target_response.json()
                        
                        target_detail = target_data["items"][0] if "items" in target_data else target_data
                        dataset_id = target_detail.get("params", {}).get("dataSetId")
                        
                        if dataset_id and dataset_id not in datasets:
                            datasets[dataset_id] = {"name": flow_name, "flowId": flow_id, "flowSpecId": flowspec_id}
                            print(f"[dataset-discovery]     ✓ Dataset: {dataset_id} ({flow_name[:40]})")
                    except Exception as e:
                        continue
            
            except Exception as e:
                continue
        
        print(f"[dataset-discovery] ✅ Found {len(datasets)} unique streaming datasets")
        
        # Step 4: Filter to only profile-enabled datasets
        if datasets:
            print(f"[dataset-discovery] Step 4: Filtering for profile-enabled datasets...")
            dataset_ids_str = ",".join(datasets.keys())
            
            catalog_url = f"https://platform.adobe.io/data/foundation/catalog/dataSets?property=tags.unifiedProfile&id={dataset_ids_str}"
            
            try:
                catalog_response = session.get(catalog_url)
                catalog_response.raise_for_status()
                catalog_data = catalog_response.json()
                
                # Catalog API returns an object where keys are dataset IDs
                profile_enabled_ids = list(catalog_data.keys())
                
                print(f"[dataset-discovery] Profile-enabled datasets: {len(profile_enabled_ids)}/{len(datasets)}")
                
                # Filter datasets to only keep profile-enabled ones
                filtered_datasets = {ds_id: ds_info for ds_id, ds_info in datasets.items() if ds_id in profile_enabled_ids}
                
                # Log which datasets were filtered out
                excluded_count = len(datasets) - len(filtered_datasets)
                if excluded_count > 0:
                    print(f"[dataset-discovery] ℹ️  Excluded {excluded_count} datasets (not profile-enabled)")
                    if excluded_count <= 5:  # Only log if few excluded
                        excluded_ids = set(datasets.keys()) - set(filtered_datasets.keys())
                        for ex_id in excluded_ids:
                            print(f"[dataset-discovery]     ✗ Excluded: {ex_id} ({datasets[ex_id]['name'][:40]})")
                
                # Log profile-enabled datasets
                for ds_id in profile_enabled_ids:
                    if ds_id in datasets:
                        print(f"[dataset-discovery]     ✓ Profile-enabled: {ds_id} ({datasets[ds_id]['name'][:40]})")
                
                print(f"[dataset-discovery] ✅ Final count: {len(filtered_datasets)} profile-enabled streaming datasets")
                datasets = filtered_datasets
                
            except Exception as e:
                print(f"[dataset-discovery] ⚠️  Failed to filter by profile status: {e}")
                print(f"[dataset-discovery] ℹ️  Continuing with all {len(datasets)} datasets")
        
        _streaming_datasets_cache = datasets
        _last_dataset_discovery_time = time.time()
        
        return datasets
    
    except Exception as e:
        print(f"[dataset-discovery] ❌ Error: {e}")
        import traceback
        traceback.print_exc()
        return {}

# ========================= AEP METRICS PAYLOAD =========================
def _metric_block(name: Optional[str], filter_value: Optional[str], filter_key: Optional[str]):
    if not name:
        return None
    m = {"name": name, "aggregator": AEP_AGG}
    if AEP_METRIC_GROUPBY:
        m["groupBy"] = True
    if filter_key and (filter_value or FLT_VALUE):
        m["filters"] = [{
            "name": filter_key,
            "value": filter_value if filter_value is not None else FLT_VALUE,
            "groupBy": FLT_GROUPBY
        }]
    return m

def build_payload(start_utc: datetime, end_utc: datetime, filter_value: Optional[str], metric_list: List[str] = None, apply_filter: bool = True, granularity: str = None):
    """
    Build AEP metrics payload.
    
    Args:
        start_utc: Start time
        end_utc: End time
        filter_value: Segment IDs (pipe-separated)
        metric_list: List of metrics to include (defaults to ALL_METRICS for backward compatibility)
        apply_filter: Whether to apply segment filter (True for segmentation, False for ingestion)
        granularity: Time granularity (defaults to AEP_GRAN if not specified)
    """
    # Use provided metric list or default to legacy behavior
    if metric_list is None:
        metric_list = [AEP_METRIC, AEP_METRIC2, AEP_METRIC3, AEP_METRIC4]
    
    # Default the filter key to segmentId when discovery is on
    filter_key = FLT_NAME or ("segmentId" if AEP_DISCOVER_SEGMENTS else None)
    
    metrics = []
    for nm in metric_list:
        if not nm:
            continue
        # Only apply filter if requested (segmentation needs it, ingestion doesn't)
        mb = _metric_block(nm, filter_value if apply_filter else None, filter_key if apply_filter else None)
        if mb:
            metrics.append(mb)
    
    return {
        "start": start_utc.strftime("%Y-%m-%dT%H:%M:%S"),
        "end":   end_utc.strftime("%Y-%m-%dT%H:%M:%S"),
        "granularity": granularity or AEP_GRAN,
        "metrics": metrics,
    }

def parse_metric_responses(resp_json):
    out = []
    for mr in resp_json.get("metricResponses", []):
        metric_name = mr.get("metric")
        for dp in mr.get("datapoints", []):
            dims = dp.get("groupBy") or {}
            dps = dp.get("dps") or {}
            for ts_str, val in dps.items():
                try:
                    ts = dtparse.isoparse(ts_str)
                    if ts.tzinfo is None:
                        ts = ts.replace(tzinfo=timezone.utc)
                except Exception:
                    ts = datetime.fromisoformat(ts_str).replace(tzinfo=timezone.utc)
                out.append({
                    "metric": metric_name,
                    "ts": ts,
                    "value": float(val) if val is not None else None,
                    "dims": dims
                })
    return out

# ========================= INFLUX WRITE =========================
def write_points_influx(points):
    """Write segmentation metrics to InfluxDB (aep_metrics measurement)."""
    if not points:
        return
    with InfluxDBClient(url=INFLUX_URL, token=INFLUX_TOKEN, org=INFLUX_ORG) as client:
        write_api = client.write_api(write_options=WriteOptions(batch_size=5, flush_interval=1000))
        for p in points:
            pt = (
                Point("aep_metrics")
                .time(p["ts"])
                .tag("metric", p["metric"])
                .tag("ims_org", AEP_ORG)
                .tag("sandbox", AEP_SANDBOX)
            )
            dims = (p["dims"] or {})
            # canonical 'segmentId' tag
            seg_key = next((k for k in dims.keys() if k.lower() == "segmentid"), None)
            if seg_key:
                pt = pt.tag("segmentId", str(dims[seg_key]))
            for k, v in dims.items():
                pt = pt.tag(str(k), str(v))
            if p["value"] is not None:
                pt = pt.field("value", p["value"])
            write_api.write(bucket=INFLUX_BUCKET, org=INFLUX_ORG, record=pt)

def write_dataflow_points_influx(points):
    """Write dataflow/RPS metrics to InfluxDB (aep_ingestion_metrics measurement)."""
    if not points:
        return
    with InfluxDBClient(url=INFLUX_URL, token=INFLUX_TOKEN, org=INFLUX_ORG) as client:
        write_api = client.write_api(write_options=WriteOptions(batch_size=5, flush_interval=1000))
        for p in points:
            pt = (
                Point("aep_ingestion_metrics")  # Different measurement!
                .time(p["ts"])
                .tag("metric", p["metric"])
                .tag("ims_org", AEP_ORG)
                .tag("sandbox", AEP_SANDBOX)
            )
            dims = (p["dims"] or {})
            # Add any dimensions as tags (no segmentId for dataflow metrics)
            for k, v in dims.items():
                pt = pt.tag(str(k), str(v))
            if p["value"] is not None:
                pt = pt.field("value", p["value"])
            write_api.write(bucket=INFLUX_BUCKET, org=INFLUX_ORG, record=pt)

# ========================= FETCHERS =========================
def _post_metrics(payload):
    # Refresh token if needed before making request
    update_session_headers()
    
    r = session.post(AEP_URL, data=json.dumps(payload))
    if r.status_code == 401:
        # Try refreshing token once more on 401
        print("[metrics] Got 401, refreshing token and retrying...")
        global _authenticator
        if _authenticator:
            _authenticator.token_expires_at = 0  # Force token refresh
        update_session_headers()
        r = session.post(AEP_URL, data=json.dumps(payload))
        if r.status_code == 401:
            raise RuntimeError("Unauthorized (401) after token refresh. Check your AEP credentials.")
    if r.status_code == 400:
        print(f"[metrics-400] payload: {json.dumps(payload)[:400]}")
        print(f"[metrics-400] resp: {r.text[:400]}")
        
        # Check if it's an invalid metric error
        if "Invalid metric" in r.text:
            # Extract the invalid metric name if possible
            try:
                error_data = r.json()
                error_msg = error_data.get("title", r.text)
                print(f"[metrics-400] ❌ ERROR: {error_msg}")
                print(f"[metrics-400] ❌ One or more metrics are not available in this AEP sandbox.")
                print(f"[metrics-400] ❌ Please remove invalid metrics from your .env file.")
                print(f"[metrics-400] ⚠️  Continuing with other metrics...")
                # Return empty response to continue processing
                return {"metricResponses": []}
            except:
                pass
    r.raise_for_status()
    return r.json()

def fetch_and_ingest_range(start_utc: datetime, end_utc: datetime):
    """
    Fetch metrics and ingest to InfluxDB.
    Makes separate API calls for segmentation and ingestion metrics.
    """
    total_points = 0
    
    # ===== SEGMENTATION METRICS (need segment filter) =====
    if SEGMENTATION_METRICS:
        print(f"[{datetime.utcnow().isoformat()}Z] Fetching {len(SEGMENTATION_METRICS)} segmentation metrics...")
        seg_ids = get_segment_ids()
        chunks = _segment_chunks(seg_ids) if seg_ids else [None]
        
        for chunk in chunks:
            payload = build_payload(start_utc, end_utc, filter_value=chunk, metric_list=SEGMENTATION_METRICS, apply_filter=True)
            data = _post_metrics(payload)
            points = parse_metric_responses(data)
            if not points:
                seg_count = 0 if not chunk else (chunk.count("|") + 1)
                print(f"[{datetime.utcnow().isoformat()}Z] No segmentation datapoints {start_utc}..{end_utc} (chunk={seg_count} segments)")
                continue
            points.sort(key=lambda p: p["ts"])
            write_points_influx(points)
            total_points += len(points)
            print(f"[{datetime.utcnow().isoformat()}Z] Wrote {len(points)} segmentation points (this call).")
    
    # ===== INGESTION METRICS (no segment filter needed) =====
    if INGESTION_METRICS:
        print(f"[{datetime.utcnow().isoformat()}Z] Fetching {len(INGESTION_METRICS)} ingestion metrics...")
        for metric_name in INGESTION_METRICS:
            print(f"[ingestion] Metric: {metric_name}")
        
        try:
            payload = build_payload(start_utc, end_utc, filter_value=None, metric_list=INGESTION_METRICS, apply_filter=False)
            data = _post_metrics(payload)
            points = parse_metric_responses(data)
            
            if not points:
                print(f"[{datetime.utcnow().isoformat()}Z] ⚠️  No ingestion datapoints {start_utc}..{end_utc} (metrics may not be available in this sandbox)")
            else:
                # Count points per metric
                metric_counts = {}
                for p in points:
                    metric_name = p.get("metric", "unknown")
                    metric_counts[metric_name] = metric_counts.get(metric_name, 0) + 1
                
                points.sort(key=lambda p: p["ts"])
                write_points_influx(points)
                total_points += len(points)
                
                print(f"[{datetime.utcnow().isoformat()}Z] ✅ Wrote {len(points)} ingestion points (this call).")
                for metric_name, count in metric_counts.items():
                    print(f"[ingestion]   - {metric_name}: {count} points")
                print(f"[ingestion] Time window: {start_utc} to {end_utc}")
        except Exception as e:
            print(f"[{datetime.utcnow().isoformat()}Z] ❌ Failed to fetch ingestion metrics: {e}")
            print(f"[ingestion] ⚠️  Continuing with other metrics...")
    
    # ===== DATAFLOW/RPS METRICS (no segment filter, separate measurement) =====
    if DATAFLOW_METRICS:
        print(f"[{datetime.utcnow().isoformat()}Z] Fetching {len(DATAFLOW_METRICS)} dataflow/RPS metrics...")
        for metric_name in DATAFLOW_METRICS:
            print(f"[dataflow] Metric: {metric_name}")
        
        try:
            # Use minute granularity for RPS metrics
            payload = build_payload(start_utc, end_utc, filter_value=None, metric_list=DATAFLOW_METRICS, apply_filter=False, granularity="minute")
            # Add fillPolicy for RPS metrics
            payload["fillPolicy"] = "zero"
            print(f"[dataflow] Payload granularity: {payload.get('granularity')}")
            print(f"[dataflow] Payload fillPolicy: {payload.get('fillPolicy')}")
            
            data = _post_metrics(payload)
            points = parse_metric_responses(data)
            
            if not points:
                print(f"[{datetime.utcnow().isoformat()}Z] ⚠️  No dataflow datapoints {start_utc}..{end_utc}")
            else:
                # Count points per metric
                metric_counts = {}
                for p in points:
                    metric_name = p.get("metric", "unknown")
                    metric_counts[metric_name] = metric_counts.get(metric_name, 0) + 1
                
                points.sort(key=lambda p: p["ts"])
                write_dataflow_points_influx(points)  # Write to separate measurement!
                total_points += len(points)
                
                print(f"[{datetime.utcnow().isoformat()}Z] ✅ Wrote {len(points)} dataflow/RPS points (this call).")
                for metric_name, count in metric_counts.items():
                    print(f"[dataflow]   - {metric_name}: {count} points")
                print(f"[dataflow] Time window: {start_utc} to {end_utc}")
        except Exception as e:
            print(f"[{datetime.utcnow().isoformat()}Z] ❌ Failed to fetch dataflow metrics: {e}")
            print(f"[dataflow] ⚠️  Continuing with other metrics...")
    
    # ===== PER-DATASET RPS METRICS (discover datasets and collect per-dataset RPS) =====
    if DATAFLOW_METRICS and "adobe.aep.dataflow.cdp.request.rps" in DATAFLOW_METRICS:
        print(f"[{datetime.utcnow().isoformat()}Z] Discovering streaming datasets for per-dataset RPS...")
        
        try:
            # Discover streaming datasets (flowSpec-first approach)
            streaming_datasets = discover_streaming_datasets_via_flowspecs()
            
            if not streaming_datasets:
                print(f"[per-dataset-rps] No streaming datasets found, skipping per-dataset RPS")
            else:
                print(f"[per-dataset-rps] Collecting RPS for {len(streaming_datasets)} streaming datasets")
                
                # Build pipe-separated list of dataset IDs (max 10 per chunk)
                dataset_ids = list(streaming_datasets.keys())
                chunk_size = 10
                
                for chunk_start in range(0, len(dataset_ids), chunk_size):
                    chunk_ids = dataset_ids[chunk_start:chunk_start + chunk_size]
                    dataset_id_filter = "|".join(chunk_ids)
                    
                    print(f"[per-dataset-rps] Chunk {chunk_start//chunk_size + 1}: {len(chunk_ids)} datasets")
                    
                    # Build custom payload with datasetId filter
                    payload = {
                        "start": start_utc.strftime("%Y-%m-%dT%H:%M:%S"),
                        "end": end_utc.strftime("%Y-%m-%dT%H:%M:%S"),
                        "granularity": "minute",
                        "fillPolicy": "zero",
                        "metrics": [
                            {
                                "name": "adobe.aep.dataflow.cdp.request.rps",
                                "aggregator": "sum",
                                "groupBy": True,
                                "filters": [
                                    {
                                        "name": "datasetId",
                                        "value": dataset_id_filter,
                                        "groupBy": True
                                    }
                                ]
                            }
                        ]
                    }
                    
                    data = _post_metrics(payload)
                    points = parse_metric_responses(data)
                    
                    if not points:
                        print(f"[per-dataset-rps]   ⚠️  No data for this chunk")
                        for ds_id in chunk_ids:
                            print(f"[per-dataset-rps]     - {ds_id}: {streaming_datasets[ds_id]['name']}")
                    else:
                        # Count points per dataset
                        dataset_point_counts = {}
                        for p in points:
                            dims = p.get("dims", {})
                            ds_id = dims.get("datasetId", "unknown")
                            dataset_point_counts[ds_id] = dataset_point_counts.get(ds_id, 0) + 1
                        
                        points.sort(key=lambda p: p["ts"])
                        write_dataflow_points_influx(points)
                        total_points += len(points)
                        
                        print(f"[per-dataset-rps]   ✅ Wrote {len(points)} per-dataset RPS points")
                        for ds_id, count in dataset_point_counts.items():
                            ds_name = streaming_datasets.get(ds_id, {}).get("name", "Unknown")
                            print(f"[per-dataset-rps]     - {ds_id} ({ds_name}): {count} points")
        
        except Exception as e:
            print(f"[{datetime.utcnow().isoformat()}Z] ❌ Failed to collect per-dataset RPS: {e}")
            import traceback
            traceback.print_exc()
            print(f"[per-dataset-rps] ⚠️  Continuing with other metrics...")
    
    print(f"[{datetime.utcnow().isoformat()}Z] Total wrote {total_points} points for window {start_utc}..{end_utc}")
    return total_points

def fetch_and_ingest():
    now_utc = datetime.now(timezone.utc)
    start_utc, end_utc = compute_prev_full_hour_utc(now_utc)
    fetch_and_ingest_range(start_utc, end_utc)

# ========================= BACKFILL =========================
def backfill_on_start(hours: int):
    now_utc = datetime.now(timezone.utc)
    start_utc, end_utc = compute_backfill_range_ending_prev_hour(now_utc, hours)
    print(f"Backfilling last {hours} hours: {start_utc} .. {end_utc} (granularity={AEP_GRAN})")
    fetch_and_ingest_range(start_utc, end_utc)

# ========================= AUX =========================
def log_heartbeat():
    print(f"[{datetime.utcnow().isoformat()}Z] Scheduler heartbeat")

def verify_time_sync():
    """
    Verify system time is reasonable and warn about potential clock drift.
    Critical for OAuth/JWT token expiry calculations.
    """
    print("[verify] Checking system time synchronization...")
    
    now_utc = datetime.now(timezone.utc)
    timestamp = now_utc.timestamp()
    
    print(f"[verify] System time: {now_utc.strftime('%Y-%m-%d %H:%M:%S %Z')}")
    print(f"[verify] Unix timestamp: {int(timestamp)}")
    
    # Sanity check: Is the year reasonable?
    current_year = now_utc.year
    if current_year < 2024 or current_year > 2035:
        print(f"[verify] ⚠️  WARNING: System year is {current_year} - this seems wrong!")
        print("[verify] ⚠️  Time synchronization issue detected in Podman VM!")
        print("[verify] ⚠️  This will cause authentication token expiry issues!")
        print("[verify] Recommendation: Restart Podman VM or sync time manually")
        print("[verify]   macOS: podman machine stop && podman machine start")
        print("[verify]   Linux: timedatectl set-ntp true")
    
    # Check if time is at least vaguely recent (after 2024-01-01)
    if timestamp < 1704067200:  # 2024-01-01 00:00:00 UTC
        print(f"[verify] ⚠️  WARNING: System clock appears to be in the past!")
        print(f"[verify] ⚠️  Authentication tokens will fail due to time mismatch!")
        print("[verify] Please sync your Podman VM time before continuing.")
    
    # Try to compare with an external time source via HTTPS headers
    try:
        import requests
        import subprocess
        response = requests.head("https://www.google.com", timeout=5)
        if 'date' in response.headers:
            server_time_str = response.headers['date']
            from email.utils import parsedate_to_datetime
            server_time = parsedate_to_datetime(server_time_str)
            time_diff = abs((now_utc - server_time).total_seconds())
            
            if time_diff > 300:  # More than 5 minutes difference
                print(f"[verify] ⚠️  WARNING: System time differs from internet time by {int(time_diff)}s")
                print(f"[verify]   Local:    {now_utc.strftime('%Y-%m-%d %H:%M:%S %Z')}")
                print(f"[verify]   Internet: {server_time.strftime('%Y-%m-%d %H:%M:%S %Z')}")
                print("[verify] ⚠️  This may cause authentication issues!")
                print("[verify] 🔧 Attempting to sync time with NTP servers...")
                
                # Try to sync time using ntpsec-ntpdate
                ntp_servers = ["time.google.com", "time.cloudflare.com", "time.apple.com"]
                synced = False
                for ntp_server in ntp_servers:
                    try:
                        print(f"[verify] Trying {ntp_server}...")
                        result = subprocess.run(
                            ["ntpsec-ntpdate", "-s", ntp_server],
                            capture_output=True,
                            text=True,
                            timeout=10
                        )
                        if result.returncode == 0:
                            print(f"[verify] ✅ Successfully synced time with {ntp_server}!")
                            # Re-check time after sync
                            now_utc_after = datetime.now(timezone.utc)
                            print(f"[verify] New system time: {now_utc_after.strftime('%Y-%m-%d %H:%M:%S %Z')}")
                            synced = True
                            break
                        else:
                            print(f"[verify] Failed to sync with {ntp_server}: {result.stderr}")
                    except Exception as sync_error:
                        print(f"[verify] Error syncing with {ntp_server}: {sync_error}")
                
                if not synced:
                    print("[verify] ⚠️  Could not sync time automatically.")
                    print("[verify] ⚠️  Please restart your Podman VM to fix time drift:")
                    print("[verify]      podman machine stop AdobeMonitoringVM && podman machine start AdobeMonitoringVM")
            else:
                print(f"[verify] ✓ Time sync OK (drift: {int(time_diff)}s)")
    except Exception as e:
        print(f"[verify] Note: Could not verify time against internet source: {e}")
    
    print("[verify] Time verification complete.")

def verify_influx_write():
    print(
        "[verify] Config:",
        f"INFLUX_URL={INFLUX_URL}",
        f"INFLUX_ORG={INFLUX_ORG}",
        f"INFLUX_BUCKET={INFLUX_BUCKET}",
        f"INFLUX_TOKEN={(INFLUX_TOKEN[:8] + '...') if INFLUX_TOKEN else 'MISSING'}"
    )
    print("[verify] Trying a test write to Influx...")
    with InfluxDBClient(url=INFLUX_URL, token=INFLUX_TOKEN, org=INFLUX_ORG) as c:
        c.write_api(write_options=SYNCHRONOUS).write(
            bucket=INFLUX_BUCKET, org=INFLUX_ORG,
            record=Point("collector_health").field("value", 1).time(datetime.utcnow())
        )
    print("...[verify] Influx write OK")

# ========================= MAIN =========================
def main():
    print("App started")
    verify_time_sync()
    verify_influx_write()
    if AEP_DISCOVER_SEGMENTS:
        try:
            ids = get_segment_ids()
            print(f"[{datetime.utcnow().isoformat()}Z] Audience list ready: {len(ids)} IDs.")
        except Exception as e:
            print(f"Audience discovery error: {e}")
    # Backfill then schedule
    if BACKFILL_ON_START and BACKFILL_HOURS > 0:
        backfill_on_start(BACKFILL_HOURS)
    else:
        fetch_and_ingest()
    schedule.every().hour.at(f":{SCHEDULE_MIN.zfill(2)}").do(fetch_and_ingest)
    schedule.every(5).minutes.do(log_heartbeat)
    while True:
        schedule.run_pending()
        time.sleep(60)

if __name__ == "__main__":
    # Core required variables
    required = [
        "AEP_API_URL", "AEP_ORG_ID", "AEP_API_KEY", "AEP_SANDBOX",
        "AEP_METRIC_NAME", "INFLUX_URL", "INFLUX_ORG", "INFLUX_BUCKET", "INFLUX_TOKEN"
    ]
    missing = [k for k in required if not os.getenv(k)]
    if missing:
        print(f"Missing required env vars: {', '.join(missing)}")
        raise SystemExit()
    
    # Check authentication - at least one method must be provided
    has_manual_token = os.getenv("AEP_BEARER_TOKEN")
    has_oauth = os.getenv("AEP_CLIENT_ID") and os.getenv("AEP_CLIENT_SECRET")
    has_jwt = os.getenv("AEP_TECHNICAL_ACCOUNT_ID") and (
        os.getenv("AEP_PRIVATE_KEY") or os.getenv("AEP_PRIVATE_KEY_FILE")
    )
    
    if not (has_manual_token or has_oauth or has_jwt):
        print("ERROR: No AEP authentication credentials found!")
        print("Please provide ONE of the following:")
        print("  1. Manual token: AEP_BEARER_TOKEN")
        print("  2. OAuth Server-to-Server: AEP_CLIENT_ID + AEP_CLIENT_SECRET")
        print("  3. JWT Service Account: AEP_TECHNICAL_ACCOUNT_ID + (AEP_PRIVATE_KEY or AEP_PRIVATE_KEY_FILE)")
        raise SystemExit(1)
    
    main()
