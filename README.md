# Veyra — Personal Style Intelligence System

Veyra is a personal style intelligence platform designed to understand an individual's wardrobe, preferences, context, and body proportions to suggest explainable, cohesive outfit combinations.

---

## 🔒 Privacy & Data Storage Guarantees

1. **Local Storage & Biometric Security:**
   - All body measurements (`height_cm`, `shoulder_cm`, `chest_bust_cm`, `waist_cm`, `hips_cm`), style quiz answers, constraints, and styling preferences are stored strictly in your database.
   - No biometric data or quiz responses are sent to external third parties.

2. **Wardrobe Photograph Privacy & Security (Phase 4C):**
   - **Strictly Private Bucket**: Wardrobe photos are uploaded directly to a private Supabase Storage bucket (`"wardrobe"`), or git-ignored local storage (`backend/uploads/`) during local development. The bucket is **never made public**.
   - **Short-Lived Signed URLs**: Garment images are served exclusively via short-lived signed URLs (1-hour default) generated on-demand by the authenticated backend. Direct unauthenticated access is strictly prevented.
   - **Per-User Folder Isolation**: Object paths follow `{auth_user_id}/{uuid}.webp`. User-supplied filenames are never used. Supabase Storage Row Level Security (RLS) policies guarantee that each user can only access objects within their designated folder.
   - **EXIF & Geolocation Stripped**: All EXIF metadata (including GPS coordinates, device models, camera serial numbers, and timestamps) is stripped from every upload before saving or converting to WebP.
   - **Single Purpose**: Photos are used solely to auto-tag garments (color extraction, silhouette, neckline, category, pattern) and display your curated collection.
   - **Permanent Deletion Cascade**: Deleting a garment permanently deletes both the full photograph and thumbnail. Deleting your account permanently deletes all files stored under your account.

3. **Permanent Right to Deletion:**
   - You can permanently delete all stored body measurements at any time via `DELETE /api/v1/measurements`.
   - You can delete style archetype quiz results at any time via `DELETE /api/v1/style-quiz/result`.
   - You can delete individual wardrobe items and their associated photos via `DELETE /api/v1/wardrobe/{id}`.
   - You can permanently delete your entire account and all associated wardrobe images via `DELETE /api/v1/account`.

4. **Heuristic Styling Guidance Disclaimer:**
   - All personalization calculations, body proportion classifications, archetype matches, and color harmony ratings are **heuristic styling guidance and mathematical approximations**, not rigid fashion dogma or psychological diagnoses.
   - Styling suggestions use suggestive framing (*"may suit"*, *"tends to balance proportions"*, *"could read as"*) to celebrate individual expression.

---

## 🧭 Phase 3A Architecture & Features

### 1. Style Archetype Quiz
- **Sartorial Framing**: Exclusively framed as an aesthetic style scenario quiz, never as a psychological diagnosis.
- **5 Continuous Dimensions**:
  1. `classic_expressive` (0.0: Classic / Heritage ↔ 1.0: Expressive / Avant-Garde)
  2. `comfort_polish` (0.0: Comfort / Ease ↔ 1.0: High Sartorial Polish)
  3. `subtle_bold` (0.0: Subtle / Tonal ↔ 1.0: Bold / High-Contrast)
  4. `timeless_trend` (0.0: Timeless / Capsule ↔ 1.0: Trend-Forward)
  5. `structured_relaxed` (0.0: Structured / Crisp ↔ 1.0: Relaxed / Fluid Drape)
- **Scoring & Normalization**: Versioned scenario choices add points to dimensions and normalize to a 5D vector in `[0.0, 1.0]`.
- **Dynamic Weight Redistribution**: When present, `style_archetype_match` receives a 0.10 base weight. When absent, its weight is proportionally redistributed so total active weight always equals 1.0 (100%).

### 2. Include / Avoid Constraints
- **Model (`OutfitConstraint`)**:
  - `constraint_type`: `must_include` or `avoid`
  - `target_type`: `item_id`, `category`, `color`, or `accessory_type`
  - `strength`: `hard` or `soft`
  - `is_saved_default`: Persist as a saved default constraint across recommendation sessions.
- **Execution**:
  - **Hard Constraints**: Strictly filter candidate generation.
  - **Impossible Constraints Fallback**: If no outfit satisfies all hard constraints, the closest combinations are returned alongside a clear explanation of which constraint caused the block. Wardrobe items are **never fabricated**.
  - **Soft Constraints**: Adjust score via the configurable `soft_constraint_score` component (0.10 base weight).

### 3. Gentle Fit Notes
- Triggered when a user-requested piece lowers occasion suitability, color harmony, or personal-attribute match.
- **5-Step Psychological Safety Pattern**:
  1. Acknowledge intent (*"We love that you want to style..."*)
  2. Name the shared goal (*"...to create an ensemble that feels both personal and polished."*)
  3. State one factual mismatch using gentle modal language (*"A piece with relaxed formality tends to read as more casual than formal settings typically anticipate."*)
  4. Offer one bridge (*"Layering a tailored jacket over it could bridge the formality, or you could swap to your Oxford Shirt."*)
  5. Leave the decision to the user (*"The choice is entirely yours to keep it anyway or try the alternative."*)
- **Empathy Guarantee**: Never uses banned language (*"wrong"*, *"doesn't suit you"*, *"flattering"*, *"unflattering"*, *"bad"*, *"ugly"*, or body-negative terms). Always provides real wardrobe alternative IDs.

---

## 🚀 Quickstart

### 1. Installation
```bash
pip install -r backend/requirements.txt
```

### 2. Database & Alembic Migrations
Veyra supports SQLite for offline local development and PostgreSQL (Supabase) for production/staging:
- **Default (Local SQLite)**: `DATABASE_URL=sqlite:///instance/veyra.db`
- **Supabase PostgreSQL**: Set `DATABASE_URL=postgresql://postgres:[PASSWORD]@db.[PROJECT-REF].supabase.co:5432/postgres` in `.env`

To apply schema migrations safely without deleting existing data:
```bash
# Run migrations up to latest revision
python -m alembic upgrade head
```

To create new migrations after model changes:
```bash
python -m alembic revision --autogenerate -m "description_of_change"
```

### 3. Authentication & Supabase Configuration
Veyra uses Supabase Auth with JWKS asymmetric token verification:
1. **Frontend**: Supabase JS client handles email/password sign-up, sign-in, password reset, and Google OAuth.
2. **Backend**: Flask verifies access tokens on every protected request using Supabase's JWKS endpoint (`{SUPABASE_URL}/auth/v1/.well-known/jwks.json`), deriving `auth_user_id` and ensuring strict multi-tenant data isolation.
3. **Local Dev Bypass**: `X-User-ID` is strictly ignored unless `ALLOW_DEV_AUTH_OVERRIDE=true` is set in local development. In production, this bypass is permanently disabled.

To run the full test suite:
```bash
# Backend pytest suite (includes token verification and user isolation tests)
python -m pytest

# Frontend vitest suite (includes route protection and auth tests)
cd frontend && npm test -- --run
```

---

## 📐 API Overview

### Core & Account (Phase 4A)
- `GET /api/v1/health` — API health check (Public)
- `GET /api/v1/account/me` — Current authenticated user profile summary (Protected)
- `DELETE /api/v1/account` — Permanently delete user account and all personal data (Protected)

### Profile & Styling Attributes
- `GET /api/v1/meta` — Supported categories, slots, occasions, shapes, undertones (Public)
- `GET /api/v1/profile` & `PUT /api/v1/profile` — User style profile & preferences (Protected)
- `GET /api/v1/profile/preferences` & `PUT /api/v1/profile/preferences` — Style preferences (Protected)

### Wardrobe Management
- `GET /api/v1/wardrobe` & `POST /api/v1/wardrobe` — Digital wardrobe items (Protected)
- `GET /api/v1/wardrobe/<id>`, `PATCH /api/v1/wardrobe/<id>`, `DELETE /api/v1/wardrobe/<id>` — Item operations (Protected)

### Body Measurements (Phase 1.5)
- `GET /api/v1/measurements` — Retrieve body measurements, ratios, derived body shape (Protected)
- `POST /api/v1/measurements` — Save/update body measurements (Protected)
- `DELETE /api/v1/measurements` — Permanently delete all body measurements (Protected)
- `PATCH /api/v1/measurements/shape-override` — Override derived body shape (Protected)

### Style Archetype Quiz (Phase 3)
- `GET /api/v1/style-quiz` — Retrieve versioned style scenario questions (Public)
- `POST /api/v1/style-quiz/answers` — Submit answers and calculate 5D archetype vector (Protected)
- `GET /api/v1/style-quiz/result` & `DELETE /api/v1/style-quiz/result` — Quiz results (Protected)

### Recommendations & Constraints
- `POST /api/v1/recommendations` & `GET /api/v1/recommendations` — Outfits & history (Protected)
- `POST /api/v1/recommendations/<id>/feedback` — Submit feedback on recommendation (Protected)
- `GET /api/v1/constraints` & `POST /api/v1/constraints` — Saved outfit constraints (Protected)
- `GET /api/v1/constraints/<id>` & `DELETE /api/v1/constraints/<id>` — Constraint operations (Protected)
- `POST /api/v1/style-quiz` — Submit answers; returns 5D normalized vector and archetype
- `GET /api/v1/style-quiz/result` — Retrieve latest style quiz result
- `DELETE /api/v1/style-quiz/result` — Delete style quiz result

### Constraints & Recommendations (Phase 3A)
- `POST /api/v1/constraints` — Create or save default outfit constraint (`must_include`/`avoid`)
- `GET /api/v1/constraints` — List saved constraints (`?is_saved_default=true`)
- `DELETE /api/v1/constraints/{id}` — Delete a saved constraint
- `POST /api/v1/recommendations` — Generate recommendations with inline constraints, archetype matching, fallback diagnostics, and gentle fit notes
- `POST /api/v1/recommendations/{id}/feedback` — Submit feedback (`like`, `dislike`, `skip`, `worn`)