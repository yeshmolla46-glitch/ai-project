# Backend

## Admin account setup

Admin registration no longer requires a bootstrap token by default. If you do set `ADMIN_BOOTSTRAP_TOKEN` in the backend environment, it is still checked during registration; otherwise the form works without it. Passwords are stored as salted scrypt hashes, not plaintext. Do not put credentials or any bootstrap token in frontend code or commit them.

For PowerShell:

```powershell
cd path\to\sentiment-project3\sentiment-project\backend
$env:ADMIN_BOOTSTRAP_TOKEN = "generate-a-long-random-secret"
uvicorn main:app --reload
```

If the API is already running, stop it with `Ctrl+C` in its terminal before starting it with the command above. Without `--reload`, code changes do not appear in the running API until it is restarted.

The admin form's **Create Account** action submits a username, email, and password to `POST /admin/register`. If `ADMIN_BOOTSTRAP_TOKEN` is configured, it is validated during registration; otherwise the setup works without it. Only the first admin account can be registered through this setup flow. A legacy built-in demo account, if present, is replaceable by registering your own account. Admin sign-in uses `POST /admin/login`. Optionally, `ADMIN_EMAIL` and `ADMIN_PASSWORD` can configure a server-side admin login; these values are not required for accounts registered through the setup flow. There are no built-in default login credentials.

Keep the API running while using the frontend. A connection error means the API is stopped or unavailable; start it from this backend directory. A `404` in the admin form means the running API has not loaded the current routes; restart it from this backend directory.
