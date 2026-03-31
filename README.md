# NA Tours Reviews API — Vercel + MongoDB Atlas + Cloudinary

## What this does
- **GET  /api/reviews** — returns paginated reviews with avg rating + breakdown
- **POST /api/reviews** — creates a review (name, stars, title, text, up to 5 photos)
- Photos are uploaded to **Cloudinary** (free tier, 25GB storage)
- Reviews are stored in **MongoDB Atlas** (free M0 cluster)
- Runs as a **Python serverless function** on Vercel (zero cost)

---

## Step 1 — MongoDB Atlas (free)

1. Go to https://cloud.mongodb.com → create a free M0 cluster
2. Create a database user (Settings → Database Access)
3. Whitelist all IPs: 0.0.0.0/0 (Network Access)
4. Enable the **Atlas Data API**:
   - Go to Data API (left sidebar)
   - Enable it for your cluster
   - Create an API Key → copy it
   - Copy the API endpoint URL (looks like: `https://data.mongodb-api.com/app/data-xxxxx/endpoint/data/v1`)

---

## Step 2 — Cloudinary (free)

1. Go to https://cloudinary.com → sign up free
2. Dashboard → copy your **Cloud name**
3. Settings → Upload → Add upload preset:
   - Name: `natours_reviews`
   - Signing mode: **Unsigned**
   - Folder: `natours_reviews`
   - Save

---

## Step 3 — Deploy to Vercel

1. Install Vercel CLI:  `npm i -g vercel`
2. In this folder:  `vercel`
3. Follow prompts (link to your account, create new project)
4. Add environment variables in Vercel dashboard (Settings → Environment Variables):

| Variable                  | Value                                                          |
|---------------------------|----------------------------------------------------------------|
| `ATLAS_API_URL`           | `https://data.mongodb-api.com/app/data-xxxxx/endpoint/data/v1`|
| `ATLAS_API_KEY`           | Your Atlas Data API key                                        |
| `MONGODB_DB`              | `natours`                                                      |
| `MONGODB_COLLECTION`      | `reviews`                                                      |
| `CLOUDINARY_CLOUD_NAME`   | Your Cloudinary cloud name                                     |
| `CLOUDINARY_UPLOAD_PRESET`| `natours_reviews`                                              |

5. Redeploy:  `vercel --prod`
6. Copy your deployment URL, e.g. `https://natours-api.vercel.app`

---

## Step 4 — Update reviews.html

Open `reviews.html` and find this line near the bottom:

```js
const API = 'https://YOUR-PROJECT.vercel.app/api';
```

Replace with your actual Vercel URL:

```js
const API = 'https://natours-api.vercel.app/api';
```

---

## API Reference

### GET /api/reviews

Query params:
- `page` (default: 1)
- `limit` (default: 8, max: 20)
- `sort`: `newest` | `highest` | `lowest` (default: `newest`)
- `rating`: 1–5 (filter by star count)

Response:
```json
{
  "reviews": [...],
  "total": 42,
  "pages": 6,
  "page": 1,
  "avg_rating": 4.7,
  "total_reviews": 42,
  "rating_breakdown": { "5": 30, "4": 8, "3": 3, "2": 1, "1": 0 }
}
```

### POST /api/reviews

Body (JSON):
```json
{
  "name":      "John Silva",
  "rating":    5,
  "title":     "Amazing trip!",
  "body":      "The driver was professional and punctual...",
  "trip_date": "March 2026",
  "trip_type": "Airport Transfer",
  "photos": [
    { "data": "<base64>", "mime": "image/jpeg", "name": "photo1.jpg" }
  ]
}
```

Response `201`:
```json
{
  "ok": true,
  "review": { "_id": "...", "name": "John Silva", ... }
}
```

---

## Local testing

```bash
vercel dev
```

Then visit: http://localhost:3000/api/reviews
