-- OrbiScout migration: one account per email (case-insensitive) + meeting automation columns.
-- Applied automatically on startup by app/db/init_db.py (idempotent).

UPDATE users SET email = lower(trim(email)) WHERE email <> lower(trim(email));
CREATE UNIQUE INDEX IF NOT EXISTS ux_users_email_lower ON users (lower(email));

ALTER TABLE meetings ADD COLUMN IF NOT EXISTS agenda TEXT;
ALTER TABLE meetings ADD COLUMN IF NOT EXISTS minutes TEXT;
ALTER TABLE meetings ADD COLUMN IF NOT EXISTS template VARCHAR(40);
ALTER TABLE meetings ADD COLUMN IF NOT EXISTS invite_sent_at TIMESTAMP WITH TIME ZONE;
ALTER TABLE meetings ADD COLUMN IF NOT EXISTS auto_completed BOOLEAN DEFAULT FALSE;
