from __future__ import annotations

from pathlib import Path

import pytest


@pytest.fixture
def sample_project(tmp_path: Path) -> Path:
    """Create a realistic mini Python project for testing."""

    # .gitignore
    (tmp_path / ".gitignore").write_text("*.pyc\n__pycache__\n")

    # .codesurfignore
    (tmp_path / ".codesurfignore").write_text("secret/\n")

    # requirements.txt
    (tmp_path / "requirements.txt").write_text("fastapi\nsqlalchemy\npydantic\n")

    # main.py
    (tmp_path / "main.py").write_text(
        '''"""Application entry point."""

from src.auth import authenticate
from src.db import get_db
from src.api.routes import router


def main():
    """Start the application."""
    db = get_db()
    print("Starting app...")


if __name__ == "__main__":
    main()
'''
    )

    # src/
    src = tmp_path / "src"
    src.mkdir()
    (src / "__init__.py").write_text('"""Source package."""\n')

    # src/auth/
    auth = src / "auth"
    auth.mkdir()
    (auth / "__init__.py").write_text(
        '''"""Authentication module."""

from src.auth.jwt import create_token, verify_token

def authenticate(username: str, password: str) -> bool:
    """Authenticate a user with username and password."""
    return True
'''
    )

    (auth / "jwt.py").write_text(
        '''"""JWT token handling."""

from src.models.user import User


SECRET_KEY = "supersecret"


def create_token(user: User) -> str:
    """Create a JWT token for the given user."""
    return f"token-{user.name}"


def verify_token(token: str) -> bool:
    """Verify a JWT token and return validity."""
    return token.startswith("token-")


class TokenConfig:
    """Configuration for token generation."""

    algorithm: str = "HS256"
    expire_minutes: int = 30

    def __init__(self, algorithm: str = "HS256", expire_minutes: int = 30):
        self.algorithm = algorithm
        self.expire_minutes = expire_minutes
'''
    )

    (auth / "oauth.py").write_text(
        '''"""OAuth authentication provider."""

from src.auth.jwt import create_token, TokenConfig


class OAuthProvider:
    """Handles OAuth2 authentication flow."""

    def __init__(self, client_id: str, client_secret: str):
        self.client_id = client_id
        self.client_secret = client_secret
        self.config = TokenConfig()

    def authorize(self, code: str) -> str:
        """Exchange authorization code for access token."""
        return create_token(code)

    def refresh(self, refresh_token: str) -> str:
        """Refresh an expired token."""
        return create_token(refresh_token)
'''
    )

    # src/models/
    models = src / "models"
    models.mkdir()
    (models / "__init__.py").write_text('"""Data models."""\n')

    (models / "user.py").write_text(
        '''"""User model and related types."""

from enum import Enum


class UserRole(Enum):
    """User role enumeration."""
    ADMIN = "admin"
    USER = "user"
    GUEST = "guest"


class User:
    """Represents an application user."""

    def __init__(self, name: str, email: str, role: UserRole = UserRole.USER):
        self.name = name
        self.email = email
        self.role = role

    def is_admin(self) -> bool:
        """Check if user has admin privileges."""
        return self.role == UserRole.ADMIN

    def __repr__(self) -> str:
        return f"User(name={self.name!r}, role={self.role})"
'''
    )

    # src/db.py
    (src / "db.py").write_text(
        '''"""Database connection and session management."""

DATABASE_URL = "sqlite:///app.db"


class DatabaseEngine:
    """Wraps database engine lifecycle."""

    def __init__(self, url: str = DATABASE_URL):
        self.url = url
        self._connected = False

    def connect(self) -> None:
        """Establish database connection."""
        self._connected = True

    def disconnect(self) -> None:
        """Close database connection."""
        self._connected = False


engine = DatabaseEngine()


def get_db():
    """Get database session."""
    if not engine._connected:
        engine.connect()
    return engine
'''
    )

    # src/api/
    api = src / "api"
    api.mkdir()
    (api / "__init__.py").write_text('"""API package."""\n')

    (api / "routes.py").write_text(
        '''"""API route definitions."""

from src.auth import authenticate
from src.models.user import User, UserRole
from src.db import get_db


router = {}


def get_users():
    """Retrieve all users from the database."""
    db = get_db()
    return []


def create_user(name: str, email: str) -> User:
    """Create a new user."""
    db = get_db()
    return User(name=name, email=email)


def login(username: str, password: str) -> dict:
    """Handle user login."""
    if authenticate(username, password):
        return {"status": "ok"}
    return {"status": "error"}
'''
    )

    (api / "schemas.py").write_text(
        '''"""Request/response schemas for the API."""


class UserCreate:
    """Schema for creating a new user."""

    def __init__(self, name: str, email: str):
        self.name = name
        self.email = email


class UserResponse:
    """Schema for user API responses."""

    def __init__(self, id: int, name: str, email: str, role: str):
        self.id = id
        self.name = name
        self.email = email
        self.role = role


class LoginRequest:
    """Schema for login requests."""

    def __init__(self, username: str, password: str):
        self.username = username
        self.password = password
'''
    )

    # tests/
    tests_dir = tmp_path / "tests"
    tests_dir.mkdir()
    (tests_dir / "test_auth.py").write_text(
        '''"""Tests for authentication module."""

from src.auth.jwt import create_token, verify_token


def test_create_token():
    assert create_token("user1") is not None


def test_verify_token():
    assert verify_token("token-test") is True
    assert verify_token("invalid") is False
'''
    )

    # secret dir (should be ignored via .codesurfignore)
    secret = tmp_path / "secret"
    secret.mkdir()
    (secret / "keys.py").write_text("API_KEY = 'super-secret'\n")

    # __pycache__ (should be ignored)
    pycache = tmp_path / "__pycache__"
    pycache.mkdir()
    (pycache / "main.cpython-39.pyc").write_bytes(b"\x00\x00")

    return tmp_path
