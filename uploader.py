#!/usr/bin/env python3
"""
Rich in Ink — Automated Google Drive -> Facebook & YouTube Uploader
Supports:
  - 5 Vertical Reels/Shorts (9:16, 45-60s) -> FB Reels + YouTube Shorts
  - 2 Horizontal Long Videos (16:9, 5-10 min) -> FB Videos + YouTube Videos
Peak Global Audience UTC Schedule (default):
  12:00 UTC -> Reel_01 | 14:00 UTC -> Reel_02 | 16:00 UTC -> Long_01
  18:00 UTC -> Reel_03 | 20:00 UTC -> Reel_04 | 22:00 UTC -> Long_02
  00:00 UTC -> Reel_05
"""

import argparse
import io
import json
import os
import re
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import requests
from google.oauth2 import service_account
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload, MediaIoBaseDownload

# Default "Stick Man" root folder in Google Drive
DEFAULT_DRIVE_ROOT_FOLDER_ID = "15pvEHM-QLVZxds70w7DegdNq9yFuv04T"
STATE_FILE = Path("upload_state.json")
GRAPH_API_VERSION = "v21.0"

GLOBAL_SLOTS_UTC = [
    ("12:00", "reel", 0),
    ("14:00", "reel", 1),
    ("16:00", "long", 0),
    ("18:00", "reel", 2),
    ("20:00", "reel", 3),
    ("22:00", "long", 1),
    ("00:00", "reel", 4),
]


def load_state() -> dict:
    if STATE_FILE.exists():
        try:
            return json.loads(STATE_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"uploaded": {}}


def save_state(state: dict) -> None:
    STATE_FILE.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")


def get_drive_service():
    raw = os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON", "").strip()
    if not raw:
        raise RuntimeError("Missing GOOGLE_SERVICE_ACCOUNT_JSON environment variable.")
    info = json.loads(raw)
    creds = service_account.Credentials.from_service_account_info(
        info, scopes=["https://www.googleapis.com/auth/drive.readonly"]
    )
    return build("drive", "v3", credentials=creds, cache_discovery=False)


def get_youtube_service():
    client_id = os.environ.get("YT_CLIENT_ID", "").strip()
    client_secret = os.environ.get("YT_CLIENT_SECRET", "").strip()
    refresh_token = os.environ.get("YT_REFRESH_TOKEN", "").strip()
    if not (client_id and client_secret and refresh_token):
        return None
    creds = Credentials(
        token=None,
        refresh_token=refresh_token,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=client_id,
        client_secret=client_secret,
        scopes=["https://www.googleapis.com/auth/youtube.upload"],
    )
    return build("youtube", "v3", credentials=creds, cache_discovery=False)


DATE_FOLDER_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def list_date_folders(drive, root_folder_id: str) -> list[dict]:
    resp = (
        drive.files()
        .list(
            q=(
                f"'{root_folder_id}' in parents and "
                "mimeType = 'application/vnd.google-apps.folder' and trashed = false"
            ),
            fields="files(id, name, createdTime)",
            pageSize=50,
            orderBy="name desc",
        )
        .execute()
    )
    return [f for f in resp.get("files", []) if DATE_FOLDER_RE.match(f.get("name", ""))]


def list_files_in_folder(drive, folder_id: str) -> list[dict]:
    resp = (
        drive.files()
        .list(
            q=f"'{folder_id}' in parents and trashed = false",
            fields="files(id, name, mimeType, size)",
            pageSize=100,
            orderBy="name asc",
        )
        .execute()
    )
    return resp.get("files", [])


def download_drive_file(drive, file_id: str, dest_path: Path) -> Path:
    request = drive.files().get_media(fileId=file_id)
    with io.FileIO(dest_path, "wb") as fh:
        downloader = MediaIoBaseDownload(fh, request, chunksize=8 * 1024 * 1024)
        done = False
        while not done:
            status, done = downloader.next_chunk()
            if status:
                print(f"  Download progress: {int(status.progress() * 100)}%")
    return dest_path


def download_drive_json(drive, file_id: str) -> dict:
    request = drive.files().get_media(fileId=file_id)
    buf = io.BytesIO()
    downloader = MediaIoBaseDownload(buf, request)
    done = False
    while not done:
        _, done = downloader.next_chunk()
    return json.loads(buf.getvalue().decode("utf-8"))


def load_folder_manifest(drive, folder: dict) -> list[dict]:
    """Read manifest.json from Drive folder, or build fallback list from MP4 filenames."""
    files = list_files_in_folder(drive, folder["id"])
    by_name = {f["name"]: f for f in files}

    if "manifest.json" in by_name:
        manifest = download_drive_json(drive, by_name["manifest.json"]["id"])
        videos = manifest.get("videos", [])
        for v in videos:
            if not v.get("drive_file_id") and v.get("filename") in by_name:
                v["drive_file_id"] = by_name[v["filename"]]["id"]
            if (
                v.get("type", "").lower() == "long"
                and not v.get("thumbnail_drive_file_id")
                and v.get("thumbnail_filename") in by_name
            ):
                v["thumbnail_drive_file_id"] = by_name[v["thumbnail_filename"]]["id"]
            v["date"] = manifest.get("date", folder["name"])
        return videos

    # Fallback: auto-detect Reel_*.mp4 and Long_*.mp4 if manifest.json is missing
    reels = [f for f in files if f["name"].lower().endswith(".mp4") and f["name"].lower().startswith("reel")]
    longs = [f for f in files if f["name"].lower().endswith(".mp4") and f["name"].lower().startswith("long")]
    videos = []
    reel_slots = ["12:00", "14:00", "18:00", "20:00", "00:00"]
    long_slots = ["16:00", "22:00"]

    for i, f in enumerate(reels):
        clean_title = Path(f["name"]).stem.replace("_", " ").strip()
        videos.append({
            "id": f"{folder['name']}_reel_{i+1:02d}",
            "date": folder["name"],
            "type": "reel",
            "filename": f["name"],
            "drive_file_id": f["id"],
            "title": f"{clean_title} #Shorts",
            "description": f"{clean_title}\n\nSimple money, business & success lessons in 60 seconds.\nFollow Rich in Ink for daily tips!",
            "hashtags": "#RichInInk #MoneyTips #Finance #Business #Success #Shorts #Reels",
            "tags": ["Rich in Ink", "money tips", "personal finance", "business", "success"],
            "schedule_utc": reel_slots[i % len(reel_slots)],
        })

    for i, f in enumerate(longs):
        clean_title = Path(f["name"]).stem.replace("_", " ").strip()
        videos.append({
            "id": f"{folder['name']}_long_{i+1:02d}",
            "date": folder["name"],
            "type": "long",
            "filename": f["name"],
            "drive_file_id": f["id"],
            "title": clean_title,
            "description": f"{clean_title}\n\nIn this video, Rich in Ink breaks down money, business, and success habits in simple, easy-to-follow steps.",
            "hashtags": "#RichInInk #Money #PersonalFinance #BusinessTips #SuccessMindset",
            "tags": ["Rich in Ink", "money", "personal finance", "business tips", "financial freedom"],
            "schedule_utc": long_slots[i % len(long_slots)],
        })

    return videos


def upload_facebook_reel(page_id: str, token: str, video_path: Path, caption: str) -> str:
    """Publish a vertical 9:16 video as a Facebook Page Reel (3-step Graph API)."""
    base = f"https://graph.facebook.com/{GRAPH_API_VERSION}/{page_id}/video_reels"
    # Step 1: Initialize upload session
    start_resp = requests.post(
        base,
        data={"upload_phase": "start", "access_token": token},
        timeout=60,
    )
    start_resp.raise_for_status()
    start_data = start_resp.json()
    video_id = start_data["video_id"]
    upload_url = start_data["upload_url"]

    # Step 2: Upload binary bytes
    file_size = video_path.stat().st_size
    with open(video_path, "rb") as vf:
        up_resp = requests.post(
            upload_url,
            headers={
                "Authorization": f"OAuth {token}",
                "offset": "0",
                "file_size": str(file_size),
            },
            data=vf,
            timeout=300,
        )
    up_resp.raise_for_status()

    # Step 3: Publish Reel
    finish_resp = requests.post(
        base,
        data={
            "upload_phase": "finish",
            "video_id": video_id,
            "video_state": "PUBLISHED",
            "description": caption,
            "access_token": token,
        },
        timeout=120,
    )
    finish_resp.raise_for_status()
    return str(video_id)


def upload_facebook_video(page_id: str, token: str, video_path: Path, title: str, description: str) -> str:
    """Publish a horizontal 16:9 long video to a Facebook Page."""
    url = f"https://graph-video.facebook.com/{GRAPH_API_VERSION}/{page_id}/videos"
    with open(video_path, "rb") as vf:
        resp = requests.post(
            url,
            data={
                "title": title,
                "description": description,
                "access_token": token,
            },
            files={"source": (video_path.name, vf, "video/mp4")},
            timeout=600,
        )
    resp.raise_for_status()
    return str(resp.json().get("id", ""))


def upload_facebook_thumbnail(video_id: str, token: str, thumb_path: Path) -> str:
    """Upload and set a custom preferred thumbnail on a Facebook Page video."""
    url = f"https://graph.facebook.com/{GRAPH_API_VERSION}/{video_id}/thumbnails"
    mimetype = "image/png" if thumb_path.suffix.lower() == ".png" else "image/jpeg"
    with open(thumb_path, "rb") as tf:
        resp = requests.post(
            url,
            data={
                "is_preferred": "true",
                "access_token": token,
            },
            files={"source": (thumb_path.name, tf, mimetype)},
            timeout=120,
        )
    resp.raise_for_status()
    return str(resp.json().get("id", ""))


def upload_youtube_thumbnail(youtube, video_id: str, thumb_path: Path) -> None:
    """Set a custom thumbnail on an uploaded YouTube video."""
    mimetype = "image/png" if thumb_path.suffix.lower() == ".png" else "image/jpeg"
    media = MediaFileUpload(str(thumb_path), mimetype=mimetype)
    youtube.thumbnails().set(videoId=video_id, media_body=media).execute()


def upload_youtube_video(
    youtube,
    video_path: Path,
    title: str,
    description: str,
    tags: list[str],
    is_short: bool,
) -> str:
    final_title = title.strip()
    if is_short and "#shorts" not in final_title.lower():
        if len(final_title) <= 92:
            final_title = f"{final_title} #Shorts"
    final_title = final_title[:100]

    body = {
        "snippet": {
            "title": final_title,
            "description": description[:4900],
            "tags": tags[:15] if tags else ["Rich in Ink", "finance", "money tips"],
            "categoryId": "27",  # Education
            "defaultLanguage": "en",
        },
        "status": {
            "privacyStatus": os.environ.get("YT_PRIVACY_STATUS", "public"),
            "selfDeclaredMadeForKids": False,
        },
    }
    media = MediaFileUpload(str(video_path), mimetype="video/mp4", chunksize=8 * 1024 * 1024, resumable=True)
    req = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
    response = None
    while response is None:
        status, response = req.next_chunk()
        if status:
            print(f"  YouTube upload progress: {int(status.progress() * 100)}%")
    return str(response.get("id", ""))


def is_slot_due(video: dict, current_hour_utc: int, tolerance_hours: int = 2) -> bool:
    slot = video.get("schedule_utc", "")
    if ":" not in slot:
        return True
    try:
        slot_hour = int(slot.split(":")[0])
    except ValueError:
        return True
    diff = min((current_hour_utc - slot_hour) % 24, (slot_hour - current_hour_utc) % 24)
    return diff <= tolerance_hours


def main():
    parser = argparse.ArgumentParser(description="Rich in Ink Auto-Uploader")
    parser.add_argument("--mode", choices=["due", "all"], default="due", help="Upload only the current UTC slot ('due') or all pending videos ('all').")
    parser.add_argument("--date", default="", help="Optional specific YYYY-MM-DD folder in Drive.")
    parser.add_argument("--dry-run", action="store_true", help="List what would be uploaded without posting.")
    args = parser.parse_args()

    root_folder_id = os.environ.get("DRIVE_ROOT_FOLDER_ID", DEFAULT_DRIVE_ROOT_FOLDER_ID).strip()
    fb_page_id = os.environ.get("FB_PAGE_ID", "").strip()
    fb_token = os.environ.get("FB_PAGE_ACCESS_TOKEN", "").strip()

    now_utc = datetime.now(timezone.utc)
    print(f"[Rich in Ink] Running at {now_utc.strftime('%Y-%m-%d %H:%M UTC')} (mode={args.mode}, dry_run={args.dry_run})")

    drive = get_drive_service()
    youtube = get_youtube_service()
    state = load_state()

    folders = list_date_folders(drive, root_folder_id)
    if not folders:
        print("No dated folders found in Drive root folder.")
        return

    if args.date:
        target_folders = [f for f in folders if f["name"] == args.date]
    else:
        target_folders = folders[:2]

    if not target_folders:
        print(f"No matching folder found for date={args.date or 'latest'}.")
        return

    uploaded_count = 0
    failures: list[str] = []
    for folder in target_folders:
        print(f"\nChecking Drive folder: {folder['name']}")
        videos = load_folder_manifest(drive, folder)
        if not videos:
            print("  No MP4 videos found.")
            continue

        for v in videos:
            vid_key = v.get("drive_file_id") or f"{folder['name']}/{v.get('filename')}"
            rec = state["uploaded"].get(vid_key, {})
            fb_done = bool(rec.get("facebook_id"))
            yt_done = bool(rec.get("youtube_id"))

            if fb_done and yt_done:
                continue

            if args.mode == "due" and not is_slot_due(v, now_utc.hour):
                continue

            v_type = v.get("type", "reel").lower()
            is_reel = v_type == "reel"
            title = v.get("title", Path(v.get("filename", "video.mp4")).stem)
            hashtags = v.get("hashtags", "").strip()
            base_desc = v.get("description", "").strip()
            full_desc = f"{base_desc}\n\n{hashtags}".strip() if hashtags and hashtags not in base_desc else base_desc
            fb_caption = f"{title}\n\n{full_desc}".strip() if is_reel else full_desc

            print(f"\n-> Target [{v_type.upper()}] slot={v.get('schedule_utc', 'any')} UTC: {v.get('filename')}")
            print(f"   Title: {title}")

            if args.dry_run:
                thumb_info = f", Thumb={v.get('thumbnail_filename')}" if (not is_reel and v.get("thumbnail_drive_file_id")) else ""
                print(f"   [DRY RUN] Would upload -> FB={'pending' if not fb_done else 'done'}, YT={'pending' if not yt_done else 'done'}{thumb_info}")
                uploaded_count += 1
                continue

            with tempfile.TemporaryDirectory() as tmpdir:
                local_path = Path(tmpdir) / v["filename"]
                print(f"   Downloading from Drive ({v['drive_file_id']})...")
                download_drive_file(drive, v["drive_file_id"], local_path)

                rec.setdefault("filename", v.get("filename"))
                rec.setdefault("type", v_type)
                rec.setdefault("date", folder["name"])

                thumb_file_id = v.get("thumbnail_drive_file_id") if not is_reel else None
                thumb_path: Path | None = None

                def ensure_thumbnail_downloaded() -> Path | None:
                    nonlocal thumb_path
                    if thumb_path is not None:
                        return thumb_path
                    if not thumb_file_id:
                        return None
                    t_name = v.get("thumbnail_filename") or f"{Path(v['filename']).stem}_thumb.jpg"
                    dest = Path(tmpdir) / t_name
                    print(f"   Downloading thumbnail from Drive ({thumb_file_id})...")
                    download_drive_file(drive, thumb_file_id, dest)
                    thumb_path = dest
                    return thumb_path

                if not fb_done and fb_page_id and fb_token:
                    print("   Uploading to Facebook...")
                    try:
                        if is_reel:
                            fb_id = upload_facebook_reel(fb_page_id, fb_token, local_path, fb_caption)
                        else:
                            fb_id = upload_facebook_video(fb_page_id, fb_token, local_path, title, full_desc)
                        rec["facebook_id"] = fb_id
                        rec["facebook_uploaded_at"] = now_utc.isoformat()
                        print(f"   Facebook OK: {fb_id}")

                        if not is_reel and thumb_file_id:
                            try:
                                tp = ensure_thumbnail_downloaded()
                                if tp:
                                    fb_thumb_id = upload_facebook_thumbnail(fb_id, fb_token, tp)
                                    rec["facebook_thumbnail"] = "ok"
                                    if fb_thumb_id:
                                        rec["facebook_thumbnail_id"] = fb_thumb_id
                                    print(f"   Facebook thumbnail OK: {fb_thumb_id or tp.name}")
                            except Exception as t_exc:
                                rec["facebook_thumbnail"] = f"warning: {t_exc}"
                                print(f"   Facebook thumbnail WARNING: {t_exc}", file=sys.stderr)
                    except Exception as exc:
                        print(f"   Facebook FAILED: {exc}", file=sys.stderr)
                        failures.append(f"Facebook [{folder['name']}/{v.get('filename')}]: {exc}")
                elif not fb_done:
                    print("   Facebook skipped (FB_PAGE_ID / FB_PAGE_ACCESS_TOKEN not configured).")

                if not yt_done and youtube is not None:
                    print("   Uploading to YouTube...")
                    try:
                        yt_id = upload_youtube_video(
                            youtube,
                            local_path,
                            title=title,
                            description=full_desc,
                            tags=v.get("tags", []),
                            is_short=is_reel,
                        )
                        rec["youtube_id"] = yt_id
                        rec["youtube_uploaded_at"] = now_utc.isoformat()
                        print(f"   YouTube OK: {yt_id}")

                        if not is_reel and thumb_file_id:
                            try:
                                tp = ensure_thumbnail_downloaded()
                                if tp:
                                    upload_youtube_thumbnail(youtube, yt_id, tp)
                                    rec["youtube_thumbnail"] = "ok"
                                    print(f"   YouTube thumbnail OK: {tp.name}")
                            except Exception as t_exc:
                                rec["youtube_thumbnail"] = f"warning: {t_exc}"
                                print(f"   YouTube thumbnail WARNING: {t_exc}", file=sys.stderr)
                    except Exception as exc:
                        print(f"   YouTube FAILED: {exc}", file=sys.stderr)
                        failures.append(f"YouTube [{folder['name']}/{v.get('filename')}]: {exc}")
                elif not yt_done:
                    print("   YouTube skipped (YT OAuth secrets not configured).")

                state["uploaded"][vid_key] = rec
                save_state(state)
                uploaded_count += 1

    print(f"\nDone. Processed {uploaded_count} video(s).")
    if failures:
        print(f"\n=== UPLOAD FAILURES ({len(failures)}) ===", file=sys.stderr)
        for item in failures:
            print(f"  - {item}", file=sys.stderr)


if __name__ == "__main__":
    main()
