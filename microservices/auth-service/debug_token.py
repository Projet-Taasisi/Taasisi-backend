import os
import sys
from datetime import datetime, timezone, timedelta
from jose import jwt

# Ajouter app au path
sys.path.append(os.getcwd())

from app.core.config import settings
from app.core.enhanced_security import TokenManager, AuthSecurityError


def test_token():
    print(f"DEBUG: settings.JWT_SECRET_KEY = {settings.JWT_SECRET_KEY[:8]}...")
    print(f"DEBUG: settings.JWT_ALGORITHM = {settings.JWT_ALGORITHM}")

    token_data = {
        "sub": "1",
        "user_id": 1,
        "username": "admin",
        "email": "admin@example.com",
        "role": "admin",
        "roles": ["admin", "SUPERADMIN"],
        "type": "access",
    }

    # Simuler creer_jeton de security.py
    to_encode = token_data.copy()
    now = int(datetime.now(timezone.utc).timestamp())
    to_encode["iat"] = now
    to_encode["nbf"] = now
    to_encode["exp"] = now + 3600

    token = jwt.encode(
        to_encode, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM
    )
    print(f"DEBUG: Token généré = {token[:20]}...")

    try:
        payload = TokenManager.validate_token_strict(token)
        print("SUCCESS: Token validé par EnhancedSecurityMiddleware")
        print(f"Payload: {payload}")
    except AuthSecurityError as e:
        print(f"FAILURE: {e}")
    except Exception as e:
        print(f"ERROR: {e}")


if __name__ == "__main__":
    test_token()
