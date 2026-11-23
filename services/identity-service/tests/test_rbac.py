"""
Role-Based Access Control (RBAC) Tests
Validates role normalization, hierarchy, redirect URLs, and endpoint enforcement.
"""

from src.rbac import RoleEnum, normalize_roles, has_role, require_role, get_role_redirect_url


def test_canonical_roles():
    """Verifies the four canonical system roles are present."""
    all_roles = RoleEnum.all_roles()
    assert "PATIENT" in all_roles
    assert "DOCTOR" in all_roles
    assert "ADMIN" in all_roles
    assert "RECEPTIONIST" in all_roles
    assert len(all_roles) == 4


def test_role_normalization():
    """Ensures single strings and iterables are correctly normalized to uppercase sets."""
    assert normalize_roles("doctor") == {"DOCTOR"}
    assert normalize_roles(["patient", RoleEnum.ADMIN]) == {"PATIENT", "ADMIN"}


def test_role_matching_and_admin_override():
    """Verifies that ADMIN satisfies general authorization checks."""
    # Patient cannot access Doctor role
    assert has_role(["PATIENT"], ["DOCTOR"], allow_admin=True) is False

    # Doctor can access Doctor role
    assert has_role(["DOCTOR"], ["DOCTOR"], allow_admin=True) is True

    # Admin satisfies Doctor role when allow_admin=True
    assert has_role(["ADMIN"], ["DOCTOR"], allow_admin=True) is True

    # Admin is isolated when allow_admin=False
    assert has_role(["ADMIN"], ["DOCTOR"], allow_admin=False) is False


def test_role_redirect_urls():
    """Preserves post-login redirect hierarchy."""
    assert get_role_redirect_url(["ADMIN"]) == "/admin/dashboard/"
    assert get_role_redirect_url(["ADMIN", "DOCTOR"]) == "/admin/dashboard/"
    assert get_role_redirect_url(["DOCTOR"]) == "/doctor/dashboard/"
    assert get_role_redirect_url(["PATIENT"]) == "/patient/dashboard/"
    assert get_role_redirect_url(["RECEPTIONIST"]) == "/receptionist/dashboard/"
    assert get_role_redirect_url([]) == "/login/"


def test_api_rbac_forbidden_for_insufficient_role(client, patient_user):
    """Patient attempting to access admin endpoints must receive 403 Forbidden."""
    response = client.get("/api/v1/admin/users", headers=patient_user["headers"])
    assert response.status_code == 403
    assert "Access denied" in response.json()["detail"]


def test_api_rbac_allowed_for_admin(client, admin_user):
    """Admin accessing admin endpoints must receive 200 OK."""
    response = client.get("/api/v1/admin/users", headers=admin_user["headers"])
    assert response.status_code == 200
    assert isinstance(response.json(), list)

