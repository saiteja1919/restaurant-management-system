from io import BytesIO

import pytest
from pypdf import PdfReader

from test_attendance_api import attendance_setup, attendance_time_zone
from test_attendance_reports import add_visit, make_subject


def pdf_text(response):
    assert response.status_code == 200, response.text
    reader = PdfReader(BytesIO(response.content))
    return reader, "\n".join(page.extract_text() for page in reader.pages)


def test_pdf_exports_only_the_selected_person_and_does_not_change_attendance(client, attendance_setup):
    subject = make_subject(client, attendance_setup)
    add_visit(client, subject, "2026-12-22", "08:00", "19:30")
    add_visit(client, subject, "2026-12-23", "08:00")
    other = client.post("/attendance/roster", json={"restaurant_id": subject["branch"], "name": "PRIVATE OTHER PERSON"})
    assert other.status_code == 201
    path = f"/restaurants/{subject['branch']}/attendance/report"
    params = {"period": "month", "day": "2026-12-23", "member_id": subject["member"]["id"]}
    before = client.get(path, params=params).json()
    response = client.get(path + ".pdf", params=params)
    _, text = pdf_text(response)
    assert "Sita" in text
    assert "PRIVATE OTHER PERSON" not in text
    assert "Checkout missing" in text
    assert "Incomplete" in text
    assert "11h 30m" in text
    assert "1h 30m" in text
    assert "Assigned" in text
    assert "10h 0m" in text
    assert f"member-{subject['member']['id']}.pdf" in response.headers["content-disposition"]
    assert client.get(path, params=params).json() == before


def test_pdf_download_requires_login_and_branch_access(client, attendance_setup, anonymous):
    subject = make_subject(client, attendance_setup)
    path = f"/restaurants/{subject['branch']}/attendance/report.pdf"
    assert anonymous.get(path).status_code == 401
    assert subject["captain"].get(path).status_code == 200
    assert subject["captain"].get(f"/restaurants/{subject['other']}/attendance/report.pdf").status_code == 404
    foreign = client.post("/attendance/roster", json={"restaurant_id": subject["other"], "name": "Other branch"}).json()
    assert subject["captain"].get(path, params={"member_id": foreign["id"]}).status_code == 404


@pytest.mark.parametrize("params", [{"period": "year"}, {"day": "2026-02-30"}, {"member_id": 0}, {"member_id": "bad"}])
def test_pdf_validates_the_same_filters_as_json(client, attendance_setup, params):
    subject = make_subject(client, attendance_setup)
    assert client.get(f"/restaurants/{subject['branch']}/attendance/report.pdf", params=params).status_code == 422


def test_empty_pdf_has_zero_totals_and_a_no_data_message(client, attendance_setup):
    subject = make_subject(client, attendance_setup)
    response = client.get(f"/restaurants/{subject['branch']}/attendance/report.pdf", params={"period": "month", "day": "2026-11-15"})
    _, text = pdf_text(response)
    assert "No staff were on this restaurant's roster during the selected period." in text
    assert "0h 0m" in text
    assert "Filtered total" in text
    assert "2026-11-01" in text and "2026-11-30" in text
    assert "Sita" not in text


def test_archived_restaurant_pdf_uses_its_saved_name_and_location(client, attendance_setup):
    subject = make_subject(client, attendance_setup)
    add_visit(client, subject, "2026-12-22", "08:00", "19:30")
    assert client.delete(f"/restaurants/{subject['branch']}").status_code == 204
    response = subject["captain"].get(f"/restaurants/{subject['branch']}/attendance/report.pdf", params={"day": "2026-12-22"})
    _, text = pdf_text(response)
    assert "Riverside | Central" in text
    assert "1h 30m" in text


def test_pdf_wraps_long_names_repeats_headers_and_keeps_the_last_day(client, attendance_setup):
    branch, _, _, clock = attendance_setup
    clock(8, day=1)
    names = [f"Staff {index} " + "VeryLongUnbrokenEmployeeName" * 3 for index in range(6)]
    for name in names:
        assert client.post("/attendance/roster", json={"restaurant_id": branch, "name": name}).status_code == 201
    clock(23, 59, day=31)
    response = client.get(f"/restaurants/{branch}/attendance/report.pdf", params={"period": "month", "day": "2026-12-15"})
    reader, text = pdf_text(response)
    assert len(reader.pages) >= 3
    assert "2026-12-31" in text
    assert text.count("Assigned") >= len(names)
    for index in range(len(names)):
        assert f"Staff {index}" in text
    for index, page in enumerate(reader.pages, 1):
        assert f"Page {index}" in page.extract_text()


def test_pdf_escapes_staff_markup_and_supports_accented_names(client, attendance_setup):
    subject = make_subject(client, attendance_setup)
    name = "Élise <Kitchen> & Co"
    assert client.patch(f"/attendance/roster/{subject['member']['id']}", json={"name": name}).status_code == 200
    response = client.get(f"/restaurants/{subject['branch']}/attendance/report.pdf")
    _, text = pdf_text(response)
    assert name in text


def test_monthly_person_pdf_has_no_empty_trailing_page(client, attendance_setup):
    branch, _, _, clock = attendance_setup
    clock(8, day=1)
    member = client.post("/attendance/roster", json={"restaurant_id": branch, "name": "Sita"}).json()
    clock(23, 59, day=30)
    response = client.get(f"/restaurants/{branch}/attendance/report.pdf", params={"period": "month", "day": "2026-12-30", "member_id": member["id"]})
    reader, _ = pdf_text(response)
    for page in reader.pages:
        body = [line for line in page.extract_text().splitlines()
                if line != "Attendance report" and not line.startswith(("Attendance |", "Page "))]
        assert body, "PDF contains a page with only its running header and footer"
