"""Tests for the ``io`` module."""

from __future__ import annotations

import json
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode

import pytest

import ialirt_data_access


@pytest.fixture
def mock_urlopen():
    """Mock urlopen to return a file-like object."""
    mock_data = b"Mock file content"
    with patch("urllib.request.urlopen") as mock_urlopen:
        mock_response = mock_urlopen.return_value.__enter__.return_value
        mock_response.read.return_value = mock_data
        yield mock_urlopen


def _set_mock_data(mock_urlopen: unittest.mock.MagicMock, data: bytes):
    """Set the data returned by the mock urlopen."""
    mock_response = mock_urlopen.return_value.__enter__.return_value
    mock_response.read.return_value = data


def test_request_errors(mock_urlopen: unittest.mock.MagicMock):
    """Test that invalid URLs raise an appropriate HTTPError or URLError."""
    # Set up the mock to raise an HTTPError
    mock_urlopen.side_effect = HTTPError(
        url="http://example.com", code=404, msg="Not Found", hdrs={}, fp=BytesIO()
    )
    query_params = {"year": "2024", "doy": "045", "instance": "1"}
    with pytest.raises(ialirt_data_access.io.IALIRTDataAccessError, match="HTTP Error"):
        ialirt_data_access.log_query(**query_params)

    # Set up the mock to raise an URLError
    mock_urlopen.side_effect = URLError(reason="Not Found")
    mock_urlopen.side_effect = URLError(reason="Not Found")
    with pytest.raises(ialirt_data_access.io.IALIRTDataAccessError, match="URL Error"):
        ialirt_data_access.log_query(**query_params)


def test_log_query(mock_urlopen: unittest.mock.MagicMock):
    """Test a basic call to the Query API."""
    filename = "flight_iois_1.log.2024-045T16-54-46_123456.txt"
    query_params = {"year": "2024", "doy": "045", "instance": "1"}
    _set_mock_data(mock_urlopen, json.dumps([filename]).encode("utf-8"))
    response = ialirt_data_access.log_query(**query_params)
    assert response == ["flight_iois_1.log.2024-045T16-54-46_123456.txt"]

    # Should have only been one call to urlopen
    mock_urlopen.assert_called_once()
    # Assert that the correct URL was used for the query
    urlopen_call = mock_urlopen.mock_calls[0].args[0]
    called_url = urlopen_call.full_url
    expected_url_encoded = (
        f"https://ialirt.test.com/ialirt-log-query?{urlencode(query_params)}"
    )
    assert called_url == expected_url_encoded


def test_packet_query(mock_urlopen: unittest.mock.MagicMock):
    """Test a basic call to the Packet Query API."""
    filename = "iois_1_packets_2025_148_16_24_27.bin"
    query_params = {"year": "2025", "doy": "148", "hh": "16", "mm": "24"}
    _set_mock_data(mock_urlopen, json.dumps([filename]).encode("utf-8"))

    response = ialirt_data_access.packet_query(**query_params)
    assert response == [filename]

    # Should have only been one call to urlopen
    mock_urlopen.assert_called_once()
    # Assert that the correct URL was used for the query
    urlopen_call = mock_urlopen.mock_calls[0].args[0]
    called_url = urlopen_call.full_url
    expected_url_encoded = (
        f"https://ialirt.test.com/ialirt-packet-query?{urlencode(query_params)}"
    )
    assert called_url == expected_url_encoded


def test_packet_query_utc_range(mock_urlopen: unittest.mock.MagicMock):
    """Test packet_query in UTC range mode."""
    filename = "iois_1_packets_2025_302_18_55_02"
    _set_mock_data(mock_urlopen, json.dumps([filename]).encode("utf-8"))

    response = ialirt_data_access.packet_query(
        time_utc_start="2025-10-29T18:55:02",
        time_utc_end="2025-10-29T19:05:00",
    )
    assert response == [filename]

    mock_urlopen.assert_called_once()
    urlopen_call = mock_urlopen.mock_calls[0].args[0]
    called_url = urlopen_call.full_url
    expected_url_encoded = "https://ialirt.test.com/ialirt-packet-query?" + urlencode(
        {
            "time_utc_start": "2025-10-29T18:55:02",
            "time_utc_end": "2025-10-29T19:05:00",
        }
    )
    assert called_url == expected_url_encoded


def test_packet_query_utc_start_only(mock_urlopen: unittest.mock.MagicMock):
    """Test packet_query in UTC range mode with only time_utc_start."""
    filename = "iois_1_packets_2025_302_18_55_02"
    _set_mock_data(mock_urlopen, json.dumps([filename]).encode("utf-8"))

    response = ialirt_data_access.packet_query(time_utc_start="2025-10-29T18:55:02")
    assert response == [filename]

    urlopen_call = mock_urlopen.mock_calls[0].args[0]
    expected_url_encoded = "https://ialirt.test.com/ialirt-packet-query?" + urlencode(
        {"time_utc_start": "2025-10-29T18:55:02"}
    )
    assert urlopen_call.full_url == expected_url_encoded


def test_query_bad_params(mock_urlopen: unittest.mock.MagicMock):
    """Test a call to the Query API that has invalid parameters."""
    with pytest.raises(
        TypeError, match="got an unexpected keyword argument 'bad_param'"
    ):
        ialirt_data_access.log_query(bad_param="test")

    assert mock_urlopen.call_count == 0


def test_download(mock_urlopen: unittest.mock.MagicMock, tmp_path: Path):
    """Test the download function."""
    filename = "flight_iois_1.log.2024-045T16-54-46_123456.txt"
    filetype = "logs"
    downloaded_file = ialirt_data_access.download(
        filename, filetype, downloads_dir=tmp_path / filetype
    )

    # Assert that the file was created
    assert downloaded_file.exists()

    # Verify the file was saved to the correct location
    expected_path = tmp_path / filetype / filename
    assert downloaded_file == expected_path

    # Verify that the file contains the expected content
    with open(downloaded_file, "rb") as f:
        assert f.read() == b"Mock file content"

    # Check that urlopen was called with the correct URL
    mock_urlopen.assert_called_once()
    urlopen_call = mock_urlopen.mock_calls[0].args[0]
    called_url = urlopen_call.full_url
    expected_url = f"https://ialirt.test.com/api-key/ialirt-download/logs/{filename}"
    assert called_url == expected_url
    assert urlopen_call.method == "GET"


def test_download_already_exists(mock_urlopen: unittest.mock.MagicMock, tmp_path: Path):
    """Test that downloading a file that already exists does not make any requests."""
    filename = "flight_iois_1.log.2024-045T16-54-46_123456.txt"
    filetype = "logs"

    # Set up the destination and create the file
    downloads_dir = tmp_path / "Downloads" / filetype
    destination = downloads_dir / filename
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.touch(exist_ok=True)

    result = ialirt_data_access.download(
        filename, filetype, downloads_dir=downloads_dir
    )
    assert result == destination
    # Assert no HTTP request was made
    assert mock_urlopen.call_count == 0


def test_archive_query(mock_urlopen: unittest.mock.MagicMock):
    """Test a basic call to the Archive Query API."""
    filename = "imap_ialirt_l1_realtime_20240521_v001.cdf"
    query_params = {"year": "2024", "month": "05", "day": "21", "version": "1"}
    _set_mock_data(mock_urlopen, json.dumps([filename]).encode("utf-8"))

    response = ialirt_data_access.archive_query(**query_params)
    assert response == [filename]

    mock_urlopen.assert_called_once()
    urlopen_call = mock_urlopen.mock_calls[0].args[0]
    called_url = urlopen_call.full_url
    expected_url_encoded = (
        f"https://ialirt.test.com/ialirt-archive-query?{urlencode(query_params)}"
    )
    assert called_url == expected_url_encoded


def test_archive_query_recorded(mock_urlopen: unittest.mock.MagicMock):
    """Test that source is passed to the Archive Query API."""
    filename = "imap_ialirt_l1_recorded_20261020_v001.cdf"
    _set_mock_data(mock_urlopen, json.dumps([filename]).encode("utf-8"))

    response = ialirt_data_access.archive_query(year="2026", source="recorded")
    assert response == [filename]

    urlopen_call = mock_urlopen.mock_calls[0].args[0]
    expected_url_encoded = "https://ialirt.test.com/ialirt-archive-query?" + urlencode(
        {"year": "2026", "version": "1", "source": "recorded"}
    )
    assert urlopen_call.full_url == expected_url_encoded


def test_download_recorded_archive(
    mock_urlopen: unittest.mock.MagicMock, tmp_path: Path
):
    """Test that recorded archive files download from the public route."""
    filename = "imap_ialirt_l1_recorded_20261020_v001.cdf"
    _set_mock_data(mock_urlopen, b"Mock file content")

    ialirt_data_access.download(filename, "recorded_archive", downloads_dir=tmp_path)

    urlopen_call = mock_urlopen.mock_calls[0].args[0]
    expected_url = (
        f"https://ialirt.test.com/ialirt-download/recorded_archive/{filename}"
    )
    assert urlopen_call.full_url == expected_url


def test_archive_query_invalid_date_order(mock_urlopen: unittest.mock.MagicMock):
    """Test that archive_query raises ValueError for out-of-order date parts."""
    with pytest.raises(ValueError, match="Date parts must be specified in order"):
        ialirt_data_access.archive_query(month="05")

    with pytest.raises(ValueError, match="Date parts must be specified in order"):
        ialirt_data_access.archive_query(day="21")

    assert mock_urlopen.call_count == 0


def test_archive_query_since(mock_urlopen: unittest.mock.MagicMock):
    """Test archive_query with the since parameter."""
    filename = "imap_ialirt_l1_realtime_20240521_v001.cdf"
    query_params = {"since": "20240521", "version": "1"}
    _set_mock_data(mock_urlopen, json.dumps([filename]).encode("utf-8"))

    response = ialirt_data_access.archive_query(since="20240521")
    assert response == [filename]

    mock_urlopen.assert_called_once()
    urlopen_call = mock_urlopen.mock_calls[0].args[0]
    called_url = urlopen_call.full_url
    expected_url_encoded = (
        f"https://ialirt.test.com/ialirt-archive-query?{urlencode(query_params)}"
    )
    assert called_url == expected_url_encoded


def test_archive_query_since_with_date_parts(mock_urlopen: unittest.mock.MagicMock):
    """Test that archive_query raises ValueError when since is combined with date."""
    with pytest.raises(ValueError, match="since cannot be combined with"):
        ialirt_data_access.archive_query(since="20240521", year="2024")

    with pytest.raises(ValueError, match="since cannot be combined with"):
        ialirt_data_access.archive_query(since="20240521", month="05")

    with pytest.raises(ValueError, match="since cannot be combined with"):
        ialirt_data_access.archive_query(since="20240521", day="21")

    assert mock_urlopen.call_count == 0


def test_ssr_data_product_query(mock_urlopen: unittest.mock.MagicMock):
    """Test a call to the SSR data product query API."""
    expected_response = {"meta": {"count": 0}, "data": []}
    _set_mock_data(mock_urlopen, json.dumps(expected_response).encode("utf-8"))

    response = ialirt_data_access.ssr_data_product_query(
        instrument="mag", version="v001", time_utc_start="2026-09-01T05:30:00"
    )

    assert response == expected_response
    urlopen_call = mock_urlopen.mock_calls[0].args[0]
    expected_query = urlencode(
        {
            "instrument": "mag",
            "version": "v001",
            "time_utc_start": "2026-09-01T05:30:00",
        }
    )
    expected_url = f"https://ialirt.test.com/space-weather-ssr?{expected_query}"
    assert urlopen_call.full_url == expected_url


def test_data_product_query(mock_urlopen: unittest.mock.MagicMock):
    """Test a call to the data product query API with multiple query parameters."""
    query_params = {
        "time_utc_start": "2025-11-22T05:30:00",
        "time_utc_end": "2025-11-23T05:30:00",
    }
    # Test that data_product_query retrieves, decodes, and returns the JSON data
    expected_response = [{"last_modified": "2025-06-19T21:30:00Z"}]
    _set_mock_data(mock_urlopen, json.dumps(expected_response).encode("utf-8"))

    response = ialirt_data_access.data_product_query(
        time_utc_start="2025-11-22T05:30:00", time_utc_end="2025-11-23T05:30:00"
    )
    assert response == expected_response

    # Should have only been one call to urlopen
    mock_urlopen.assert_called_once()

    urlopen_call = mock_urlopen.mock_calls[0].args[0]
    expected_query = urlencode(query_params)
    expected_url = f"https://ialirt.test.com/space-weather?{expected_query}"
    assert urlopen_call.full_url == expected_url
