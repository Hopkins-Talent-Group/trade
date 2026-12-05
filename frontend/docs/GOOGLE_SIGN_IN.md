# Google sign-in setup

The `/login` route and Google sign-in UI are already integrated with the account and workspace flow. This implementation uses Google Identity Services **ID tokens**, not the authorization-code popup flow from the downstream branch.

## Configuration

Set the following variables in the backend deployment environment:

```dotenv
GOOGLE_CLIENT_ID=your-google-oauth-web-client-id
AUTH_FRONTEND_ORIGIN=https://your-frontend-domain.example
CORS_ORIGINS=["https://your-frontend-domain.example"]
```

Use the actual deployed frontend origin. Keep the Google client ID consistent with the OAuth Web application configured in Google Cloud Console.

In Google Cloud Console:

1. Create or select an OAuth 2.0 Client ID of type **Web application**.
2. Add the deployed frontend origin under **Authorized JavaScript origins** (and your local frontend origin for development).
3. Set the client ID as `GOOGLE_CLIENT_ID` in the backend environment.
4. Do not put a Google client secret in frontend variables or commit it to the repository.

## Existing sign-in flow

1. The frontend requests a one-time nonce challenge from `POST /api/v1/auth/google/challenge`.
2. Google Identity Services returns a signed Google ID credential.
3. The frontend posts that credential to `POST /api/v1/auth/google`.
4. The backend validates the signature, issuer, audience, expiry, nonce, and verified email, then issues the application's HttpOnly session cookie.
5. The account flow supports first-time workspace setup and subsequent session restoration.

The backend performs token verification and session creation. The browser does not store a Google refresh token or client secret.

## Important compatibility note

Do not replace `frontend/app/login/page.tsx`, `frontend/app/account/google-sign-in.tsx`, or `backend/app/api/v1/endpoints/account.py` with the downstream branch's authorization-code implementation without changing the backend contract and its tests. That branch posts an authorization code to `POST /api/v1/auth/google`, while this repository expects an ID token and uses a separate nonce-challenge endpoint.

## Verification

The frontend end-to-end account tests cover Google sign-in, initial workspace setup, session handling, and logout. After configuring the backend client ID and frontend origin, run the repository's frontend checks and account E2E tests against the configured backend.
