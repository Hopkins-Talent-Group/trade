# Google sign-in (frontend)

The frontend sign-in screen is available at `/login` and uses Google's Identity Services authorization-code popup flow.

## Frontend configuration

Copy `.env.example` to `.env.local` in this directory and set:

- `NEXT_PUBLIC_GOOGLE_CLIENT_ID`: OAuth 2.0 **Web application** client ID from Google Cloud Console. This value is public.
- `NEXT_PUBLIC_API_BASE_URL`: base URL of the FastAPI service (defaults to `http://localhost:8000`).

In Google Cloud Console, configure the OAuth consent screen and add each development/production frontend origin under **Authorized JavaScript origins**. Do not put a client secret in any `NEXT_PUBLIC_*` variable or commit it to the repository.

## Backend contract still required

The frontend expects the backend to implement:

`POST /api/v1/auth/google`

Request JSON:

```json
{ "code": "<one-time authorization code>", "redirect_uri": "postmessage" }
```

The backend must exchange the one-time code with Google using the **client secret stored server-side**, validate the returned identity (issuer, audience, expiry, verified email), create or locate the local user, and issue the application's own session. Prefer a secure, HttpOnly, Secure (in production), SameSite cookie and enable credentialed CORS for the frontend origin. The endpoint should return a 2xx response only after the session cookie is set.

The frontend sends requests with `credentials: "include"`; it does not persist Google tokens or client secrets in browser storage. The current backend does not yet expose this auth endpoint, so the sign-in flow will display a service error until you implement it.

## Local run

```bash
cp .env.example .env.local
npm install
npm run dev
```

Open `http://localhost:3000/login`.
