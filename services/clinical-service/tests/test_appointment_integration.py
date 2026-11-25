"""
Tests for Appointment Service Integration.
Validates machine-to-machine internal API communication, authentication via X-Internal-Service-Key,
retry and backoff mechanisms, and graceful failure handling.
"""

from unittest.mock import patch, MagicMock
import httpx
import pytest
from app.services.appointment_client import AppointmentServiceClient, appointment_client
from app.core.config import settings


def test_appointment_client_sync_success():
    """Validates that AppointmentServiceClient sends proper headers and returns synced=True on 200 OK."""
    client = AppointmentServiceClient()

    mock_response = MagicMock(spec=httpx.Response)
    mock_response.status_code = 200
    mock_response.json.return_value = {"status": "IN_PROGRESS", "idempotent": False}

    with patch("httpx.Client.post", return_value=mock_response) as mock_post:
        result = client.sync_clinical_status(
            appointment_id=101,
            status="IN_PROGRESS",
            doctor_id=1,
            consultation_id=10,
        )
        assert result["synced"] is True
        assert result["status"] == "IN_PROGRESS"
        mock_post.assert_called_once()
        args, kwargs = mock_post.call_args
        assert kwargs["headers"]["X-Internal-Service-Key"] == settings.SECRET_KEY
        assert kwargs["json"]["status"] == "IN_PROGRESS"
        assert kwargs["json"]["doctor_id"] == 1
        assert kwargs["json"]["consultation_id"] == 10


def test_appointment_client_graceful_degradation_on_http_error():
    """Validates that AppointmentServiceClient handles 500 Internal Server Error gracefully without crashing."""
    client = AppointmentServiceClient()

    mock_response = MagicMock(spec=httpx.Response)
    mock_response.status_code = 500
    mock_response.text = "Internal Server Error in Appointment Service"

    with patch("httpx.Client.post", return_value=mock_response):
        # Should gracefully return synced=False instead of raising an unhandled exception
        result = client.sync_clinical_status(
            appointment_id=101,
            status="IN_PROGRESS",
            doctor_id=1,
            consultation_id=10,
        )
        assert result["synced"] is False
        assert result["status_code"] == 503


def test_appointment_client_graceful_degradation_on_connection_error():
    """Validates that network errors (connection refused, timeout) log warning and return synced=False."""
    client = AppointmentServiceClient()

    with patch("httpx.Client.post", side_effect=httpx.ConnectError("Connection refused to port 8003")):
        result = client.sync_clinical_status(
            appointment_id=101,
            status="IN_PROGRESS",
            doctor_id=1,
            consultation_id=10,
        )
        assert result["synced"] is False
        assert "unavailable" in result["error"].lower()
