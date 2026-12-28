# Rich in Ink — 100% Free GitHub Actions Auto-Uploader Setup Guide

මේ package එකෙන් ඔයාගේ Google Drive **`Stick Man`** folder එකේ හැමදාම රෑ හැදෙන **Reels 5 (9:16)** සහ **Long Videos 2 (16:9)** — මුළු **වීඩියෝ 7ම** කිසිම Make.com limit එකක් නැතුව **Facebook Page (`Rich in Ink`)** සහ **YouTube Channel** දෙකටම **Global Peak Audience Times (UTC)** අනුව auto-upload වෙනවා.

---

## Global Posting Schedule (Foreign Audience Peak Times)

| # | Video Type | UTC Time | US East (EST) | UK (GMT) | Sri Lanka (IST) |
|---|------------|----------|---------------|----------|-----------------|
| 1 | Reel 1 (9:16, 45–60s) | `12:00 UTC` | 7:00 AM | 12:00 PM | 5:30 PM |
| 2 | Reel 2 (9:16, 45–60s) | `14:00 UTC` | 9:00 AM | 2:00 PM | 7:30 PM |
| 3 | **Long Video 1 (16:9, 5–10 min)** | `16:00 UTC` | 11:00 AM | 4:00 PM | 9:30 PM |
| 4 | Reel 3 (9:16, 45–60s) | `18:00 UTC` | 1:00 PM | 6:00 PM | 11:30 PM |
| 5 | Reel 4 (9:16, 45–60s) | `20:00 UTC` | 3:00 PM | 8:00 PM | 1:30 AM (+1 day) |
| 6 | **Long Video 2 (16:9, 5–10 min)** | `22:00 UTC` | 5:00 PM | 10:00 PM | 3:30 AM (+1 day) |
| 7 | Reel 5 (9:16, 45–60s) | `00:00 UTC` | 7:00 PM | 12:00 AM | 5:30 AM |

---

## One-Time Setup (විනාඩි 10–15ක් පමණයි)

### Step 1: Private GitHub Repo එකක් හදලා මේ files upload කරන්න
1. GitHub එකේ **Private repository** එකක් හදන්න (උදා: `rich-in-ink-uploader`).
2. `E:\My\FB PAGE` folder එකේ තියෙන files ඔක්කොම (`.github/workflows/daily_upload.yml` ඇතුළුව) repo එකට upload/push කරන්න.

### Step 2: Google Drive Read Access (Service Account)
1. [Google Cloud Console](https://console.cloud.google.com/) එකේ project එකක් හදලා **Google Drive API** සහ **YouTube Data API v3** enable කරන්න.
2. **IAM & Admin → Service Accounts → Create Service Account** ගිහින් JSON key එක download කරගන්න.
3. ඒ Service Account email එකට (`...@...iam.gserviceaccount.com`) ඔයාගේ Google Drive **`Stick Man`** folder එක **Viewer** විදිහට Share කරන්න.

### Step 3: YouTube OAuth Refresh Token එක ගන්න
1. Google Cloud Console → **Credentials → Create Credentials → OAuth Client ID → Desktop App** download කරලා `client_secret.json` නමින් මේ folder එකේ save කරන්න.
2. Terminal එකේ run කරන්න:
   ```bash
   pip install -r requirements.txt
   python get_youtube_token.py
   ```
3. Browser එකෙන් **Rich in Ink** YouTube Channel එක select කරලා allow කරන්න. Terminal එකේ පෙන්වන `YT_CLIENT_ID`, `YT_CLIENT_SECRET`, `YT_REFRESH_TOKEN` තුන copy කරගන්න.

### Step 4: Facebook Page Token (Meta Developer)
1. [Meta for Developers](https://developers.facebook.com/) → Business App එකක් හදන්න (`pages_show_list`, `pages_read_engagement`, `pages_manage_posts` permissions).
2. Graph API Explorer එකෙන් **Rich in Ink** Page එකේ **Long-Lived Page Access Token** එක සහ `FB_PAGE_ID` එක ලබාගන්න.

### Step 5: GitHub Secrets Add කරන්න
GitHub Repo → **Settings → Secrets and variables → Actions → New repository secret** යටතේ මේ 7 add කරන්න:

| Secret Name | Value |
|-------------|-------|
| `GOOGLE_SERVICE_ACCOUNT_JSON` | Step 2 JSON file එකේ සම්පූර්ණ content එක |
| `DRIVE_ROOT_FOLDER_ID` | `15pvEHM-QLVZxds70w7DegdNq9yFuv04T` |
| `FB_PAGE_ID` | Rich in Ink Facebook Page ID |
| `FB_PAGE_ACCESS_TOKEN` | Long-Lived Facebook Page Token |
| `YT_CLIENT_ID` | Step 3 වලින් ලැබුණු Client ID |
| `YT_CLIENT_SECRET` | Step 3 වලින් ලැබුණු Client Secret |
| `YT_REFRESH_TOKEN` | Step 3 වලින් ලැබුණු Refresh Token |

### Step 6: Test Run (`dry_run`)
1. GitHub Repo → **Actions** tab → **Rich in Ink Daily FB & YT Auto-Uploader** → **Run workflow**.
2. `dry_run = true` දාලා run කරලා Drive folder එක හරියටම read වෙනවද බලන්න.
3. ඊට පස්සේ හැමදාම Global UTC peak වේලාවන් 7දීම **100% Free** විදිහට auto-upload වෙනවා! `upload_state.json` නිසා එකම video එක දෙපාරක් upload වෙන්නේ නැහැ.
